#!/usr/bin/env python3
"""Drive the robots of a stack through the MCP server built into peppy.

The server serves the `robot_control:v1` exposure beside this file at
http://127.0.0.1:8900/robot_control/v1/mcp whenever a launcher deploys its
`robot_control` option, every robot listed on it and driven by its moves, here
alpha, an OpenArm v2 in MuJoCo:

    peppy stack launch openarm_simulation --with mujoco,robot_control

This file talks MCP (revision 2026-07-28) over Streamable HTTP with nothing
but the standard library, in the stateless shape that server speaks: every
request is one POST carrying its own protocol version and client
capabilities, every answer is one JSON-RPC message, and a move is an MCP task
polled through `tasks/get` until it settles. Every move names its robot, one
of the names `robot_control_demo.py list` reports.

    robot_control_demo.py tools
    robot_control_demo.py list
    robot_control_demo.py move-to-ready --robot alpha --duration-s 4
    robot_control_demo.py move-gripper --robot alpha --gripper left_gripper --opening 0
    robot_control_demo.py move-gripper --robot alpha --gripper left_gripper --opening open
    robot_control_demo.py move-arm --robot alpha --arm right_arm --position 0.3 -0.2 0.4 --orientation 0 0.7071068 0 0.7071068
    robot_control_demo.py move-to-home --robot alpha --duration-s 4
    robot_control_demo.py demo --robot alpha

A move that the robot refuses, or that fails, ends its task `failed`, and the
error of the task carries the robot's failure in its data: `outcome`
(`refused` or `failed`), `failure_kind` and `message`. The script prints the
three, or the endpoint's own words for a task that failed without a failure
kind, such as a goal that the robot abandoned.

Exit codes: 0 the move completed; 1 the robot did not do it (a refused goal
or a failed move); 2 the endpoint could not be reached or refused the request;
130 the move was cancelled (Ctrl-C cancels the move in flight and waits for
the robot to settle).
"""

import argparse
import base64
import json
import math
import shlex
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_ENDPOINT = "http://127.0.0.1:8900/robot_control/v1/mcp"

# --- The protocol the server speaks -----------------------------------------

PROTOCOL_VERSION = "2026-07-28"
TASKS_EXTENSION = "io.modelcontextprotocol/tasks"
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"
# Declared on every request: the server retains nothing between requests, and
# it creates a task only for a client that declares the tasks extension.
CLIENT_CAPABILITIES = {"extensions": {TASKS_EXTENSION: {}}}

# SEP-2243: under a 2026-07-28 protocol version the server requires the
# method in a header and, for the methods below, the body value it routes on.
HEADER_PROTOCOL_VERSION = "MCP-Protocol-Version"
HEADER_METHOD = "Mcp-Method"
HEADER_NAME = "Mcp-Name"
NAME_FIELD_BY_METHOD = {
    "tools/call": "name",
    "tasks/get": "taskId",
    "tasks/update": "taskId",
    "tasks/cancel": "taskId",
}
BASE64_HEADER_PREFIX = "=?base64?"
BASE64_HEADER_SUFFIX = "?="

TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})
INPUT_REQUIRED = "input_required"
DEFAULT_POLL_INTERVAL_S = 0.5
REQUEST_TIMEOUT_S = 30.0

# --- The surface the exposure publishes --------------------------------------

TOOL_LIST = "robot.list"
TOOL_MOVE_TO_READY = "robot.move_to_ready"
TOOL_MOVE_TO_HOME = "robot.move_to_home"
TOOL_MOVE_ARM = "robot.move_arm"
TOOL_MOVE_GRIPPER = "robot.move_gripper"
TOOL_DESCRIBE_SENSORS = "robot.describe_sensors"
# The routing argument every move takes: the robot it addresses.
ROBOT_ARGUMENT = "robot"
# Openings as fractions of full jaw travel, the contract's unit.
GRIPPER_CLOSED = 0.0
GRIPPER_OPEN = 1.0
# The words that `--opening` takes for the two ends of the jaw travel.
OPENING_WORDS = {"closed": GRIPPER_CLOSED, "open": GRIPPER_OPEN}
DEMO_POSTURE_DURATION_S = 4.0
# The tolerances and settle timeout the move commands send when none is
# given, the values the tools' descriptions name for openarm_v2. Both limbs
# take the same settle timeout.
SETTLE_POSITION_TOLERANCE_M = 0.02
SETTLE_ORIENTATION_TOLERANCE_RAD = 0.15
SETTLE_TIMEOUT_S = 2.0

EXIT_OK = 0
EXIT_NOT_DONE = 1
EXIT_ENDPOINT = 2
EXIT_CANCELLED = 130


class EndpointError(Exception):
    """The endpoint could not be reached, or refused the HTTP request itself."""


class ProtocolError(Exception):
    """The endpoint answered the request with a JSON-RPC error."""

    def __init__(self, code, message):
        super().__init__(f"({code}) {message}")
        self.code = code
        self.message = message


def sse_events(lines):
    """Yield the data of each event of a text/event-stream, one string each.

    `lines` yields the stream's lines without their terminators. Per the
    event-stream format, `data:` lines accumulate (joined by newlines) and a
    blank line dispatches the event; comment lines (a leading colon) and the
    other fields (`id`, `event`, `retry`) carry nothing this client reads. An
    event with no data dispatches nothing.
    """
    data = []
    for line in lines:
        if line == "":
            if data:
                yield "\n".join(data)
            data = []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            data.append(value)
    if data:
        yield "\n".join(data)


def header_value(value):
    """The SEP-2243 header form of a body value: bare when it can travel as an
    HTTP header value, Base64-wrapped when it cannot (leading or trailing
    blanks, control or non-ASCII characters, or a value that already looks
    like the wrapper)."""
    needs_wrapping = (
        value.startswith((" ", "\t"))
        or value.endswith((" ", "\t"))
        or any(not 0x20 <= ord(char) <= 0x7E for char in value)
        or (value.startswith(BASE64_HEADER_PREFIX) and value.endswith(BASE64_HEADER_SUFFIX))
    )
    if not needs_wrapping:
        return value
    encoded = base64.b64encode(value.encode("utf-8")).decode("ascii")
    return f"{BASE64_HEADER_PREFIX}{encoded}{BASE64_HEADER_SUFFIX}"


class McpClient:
    """One endpoint, one request at a time, no session."""

    def __init__(self, endpoint, client_capabilities=CLIENT_CAPABILITIES, timeout_s=REQUEST_TIMEOUT_S):
        self.endpoint = endpoint
        self.client_capabilities = client_capabilities
        self.timeout_s = timeout_s
        self._last_id = 0

    def request(self, method, params=None):
        """POST one JSON-RPC request and return its result.

        Raises ProtocolError for a JSON-RPC error and EndpointError when the
        endpoint cannot be reached or refuses the HTTP request itself.
        """
        self._last_id += 1
        request_id = self._last_id
        params = dict(params or {})
        params["_meta"] = {
            META_PROTOCOL_VERSION: PROTOCOL_VERSION,
            META_CLIENT_CAPABILITIES: self.client_capabilities,
        }
        body = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            HEADER_PROTOCOL_VERSION: PROTOCOL_VERSION,
            HEADER_METHOD: method,
        }
        name_field = NAME_FIELD_BY_METHOD.get(method)
        if name_field is not None:
            headers[HEADER_NAME] = header_value(str(params[name_field]))
        http_request = urllib.request.Request(self.endpoint, data=body.encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_s) as response:
                message = self._answer(response, request_id, method)
        except urllib.error.HTTPError as error:
            message = self._refusal(error)
        except (urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise EndpointError(f"cannot reach {self.endpoint}: {reason}") from error
        if "error" in message:
            error = message["error"]
            raise ProtocolError(error.get("code"), error.get("message", ""))
        return message.get("result", {})

    def _answer(self, response, request_id, method):
        """The JSON-RPC message answering `request_id` in a 2xx response: the
        server answers over an event stream, read only as far as the answer."""
        content_type = response.headers.get("Content-Type", "")
        if content_type.startswith("application/json"):
            return json.loads(response.read().decode("utf-8"))
        if not content_type.startswith("text/event-stream"):
            raise EndpointError(
                f"{self.endpoint} answered HTTP {response.status} with {content_type or 'no content type'}"
            )
        lines = (raw.decode("utf-8").rstrip("\r\n") for raw in response)
        for data in sse_events(lines):
            message = json.loads(data)
            if isinstance(message, dict) and message.get("id") == request_id:
                return message
        raise EndpointError(f"{self.endpoint} closed the stream without answering {method}")

    def _refusal(self, error):
        """The JSON-RPC error a non-2xx response carries, or an EndpointError
        when the refusal is the HTTP layer's own (a wrong header, a wrong
        method, a wrong path)."""
        content_type = error.headers.get("Content-Type", "") if error.headers else ""
        body = error.read().decode("utf-8", "replace")
        if content_type.startswith("application/json"):
            try:
                message = json.loads(body)
            except ValueError:
                message = None
            if isinstance(message, dict) and "error" in message:
                return message
        detail = body.strip() or error.reason
        raise EndpointError(f"{self.endpoint} answered HTTP {error.code}: {detail}") from error


# --- Driving one move --------------------------------------------------------


def run_move(client, tool, arguments, out, sleep):
    """Start `tool` as a task, follow it to its end, report; returns the exit
    code. Ctrl-C while the move runs asks the server to cancel it, then keeps
    following it: the robot's own terminal outcome decides."""
    handle = client.request("tools/call", {"name": tool, "arguments": arguments})
    task_id = handle["taskId"]
    print(f"{tool}: task {task_id} {handle.get('status')}", file=out)
    try:
        task = follow_task(client, task_id, handle, out, sleep)
    except KeyboardInterrupt:
        print(f"{tool}: cancelling task {task_id}", file=out)
        client.request("tasks/cancel", {"taskId": task_id})
        task = follow_task(client, task_id, handle, out, sleep)
    return report_outcome(tool, task, out)


def follow_task(client, task_id, task, out, sleep):
    """Poll `tasks/get` until the task settles, at the interval the server
    suggests, accepting a confirmation the task parks on; returns the
    terminal task."""
    seen = (task.get("status"), task.get("statusMessage"))
    while seen[0] not in TERMINAL_STATUSES:
        if seen[0] == INPUT_REQUIRED:
            answers = {key: {"action": "accept"} for key in task.get("inputRequests", {})}
            print(f"  confirming: {', '.join(answers)}", file=out)
            client.request("tasks/update", {"taskId": task_id, "inputResponses": answers})
        else:
            sleep(task.get("pollIntervalMs", DEFAULT_POLL_INTERVAL_S * 1000) / 1000)
        task = client.request("tasks/get", {"taskId": task_id})
        now = (task.get("status"), task.get("statusMessage"))
        if now != seen:
            seen = now
            print(f"  {seen[0]}" + (f": {seen[1]}" if seen[1] else ""), file=out)
    return task


def report_outcome(tool, task, out):
    """Say how the task ended, quoting the robot's own words; returns the exit
    code."""
    status = task.get("status")
    if status == "completed":
        print(f"{tool}: completed", file=out)
        print(json.dumps(task.get("result", {}).get("structuredContent", {}), indent=2), file=out)
        return EXIT_OK
    if status == "failed":
        print(f"{tool}: {failure_report(task.get('error', {}))}", file=out)
        return EXIT_NOT_DONE
    print(f"{tool}: cancelled", file=out)
    return EXIT_CANCELLED


@dataclass(frozen=True)
class ProviderFailure:
    """The failure a robot gave a goal it refused or that failed: `outcome`,
    refused or failed, `failure_kind` and the robot's `message`."""

    outcome: str
    failure_kind: str
    message: str

    @classmethod
    def of_task_error(cls, error):
        """The failure that the error of a failed task carries in its data,
        or None for a task that failed without one, such as a goal that its
        robot abandoned."""
        data = error.get("data")
        if not isinstance(data, dict) or "failure_kind" not in data:
            return None
        return cls(data.get("outcome", "failed"), data["failure_kind"], data.get("message", ""))

    def __str__(self):
        return f"{self.outcome} ({self.failure_kind}): {self.message}"


def failure_report(error):
    """What the error of a failed task says: the robot's failure when it
    carries one, else the endpoint's own words."""
    failure = ProviderFailure.of_task_error(error)
    if failure is None:
        return f"failed: {error.get('message', '')}"
    return str(failure)


# --- Subcommands -------------------------------------------------------------


def command_tools(client, args, out, sleep):
    discovered = client.request("server/discover")
    server_info = discovered.get("_meta", {}).get(META_SERVER_INFO, {})
    print(server_info.get("title") or server_info.get("name") or client.endpoint, file=out)
    tools = client.request("tools/list")["tools"]
    robots = list_robots(client)
    for tool in tools:
        name = tool["name"]
        if ROBOT_ARGUMENT in tool["inputSchema"].get("required", []):
            providers = [robot["robot"] for robot in robots if name in robot["tools"]]
            if not providers:
                continue
            name = f"{name} ({joined(providers)})"
        print(f"{name}: {tool.get('description', '')}", file=out)
    return EXIT_OK


def read_tool(client, tool, arguments):
    """The structured answer of a read-only `tool` called with `arguments`."""
    result = client.request("tools/call", {"name": tool, "arguments": arguments})
    if result.get("isError"):
        raise EndpointError(tool + ": " + " ".join(block.get("text", "") for block in result.get("content", [])))
    return result.get("structuredContent", {})


def list_robots(client):
    """The robots the endpoint lists, as `robot.list` answers them."""
    return read_tool(client, TOOL_LIST, {}).get("robots", [])


def robot_frame(client, robot):
    """The name of `robot`'s robot frame, as `robot.describe_sensors` gives it."""
    return read_tool(client, TOOL_DESCRIBE_SENSORS, addressed(robot, {}))["robot_frame"]


def joined(names):
    """`names` on one line, `-` when there are none."""
    return ", ".join(names) or "-"


def command_list(client, args, out, sleep):
    """Print every robot the endpoint lists: its name, its model, its arms,
    grippers and cameras, the tools it answers, the resources it publishes,
    and what could not be read."""
    robots = list_robots(client)
    if not robots:
        print("no robot is on the stack", file=out)
        return EXIT_OK
    for robot in robots:
        identity = robot.get("identity") or {}
        limbs = robot.get("limbs") or {}
        print(f"{robot['robot']}: model {identity.get('model', '?')} on {identity.get('core_node', '?')}", file=out)
        print(f"  arms {joined(limbs.get('arm_names', []))}; grippers {joined(limbs.get('gripper_names', []))}", file=out)
        for target, members in (robot.get("members") or {}).items():
            print(f"  {target}: {joined(members)}", file=out)
        print(f"  tools {joined(robot.get('tools') or [])}", file=out)
        print(f"  resources {joined(robot.get('resources') or [])}", file=out)
        for note in robot.get("notes", []):
            print(f"  note: {note}", file=out)
    return EXIT_OK


def addressed(robot, goal):
    """`goal` with the routing argument naming `robot`."""
    return {ROBOT_ARGUMENT: robot, **goal}


def command_move_to_ready(client, args, out, sleep):
    return run_move(client, TOOL_MOVE_TO_READY, addressed(args.robot, {"duration_s": args.duration_s}), out, sleep)


def command_move_to_home(client, args, out, sleep):
    return run_move(client, TOOL_MOVE_TO_HOME, addressed(args.robot, {"duration_s": args.duration_s}), out, sleep)


def command_move_arm(client, args, out, sleep):
    """Move the arm to a pose in the robot frame with no timestamp, which the
    robot places at the latest time; with no orientation, the grasp point
    keeps the turn it starts with, and with no contact gap, the move has no
    contact check."""
    orientation = {} if args.orientation is None else {"orientation": args.orientation}
    contact_gap = {} if args.contact_gap_m is None else {"contact_gap_m": args.contact_gap_m}
    target = {"frame": robot_frame(client, args.robot), "position": args.position, **orientation}
    goal = {
        "arm_name": args.arm,
        "target": target,
        "duration_s": args.duration_s,
        "settle_position_tolerance_m": args.settle_position_tolerance_m,
        "settle_orientation_tolerance_rad": args.settle_orientation_tolerance_rad,
        "settle_timeout_s": args.settle_timeout_s,
        **contact_gap,
    }
    return run_move(client, TOOL_MOVE_ARM, addressed(args.robot, goal), out, sleep)


def opening_value(text):
    """The value of `--opening`: one of the OPENING_WORDS for an end of the
    jaw travel, or a fraction of that travel, which the robot judges. The
    script refuses text that is neither, and a number that is not finite,
    which JSON cannot carry."""
    if text in OPENING_WORDS:
        return OPENING_WORDS[text]
    try:
        opening = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"an opening is a fraction of jaw travel or one of the words {', '.join(OPENING_WORDS)}, not {text!r}"
        ) from None
    if not math.isfinite(opening):
        raise argparse.ArgumentTypeError(f"an opening is a finite number, not {text!r}")
    return opening


def gripper_goal(gripper_name, opening, max_effort=None, settle_timeout_s=SETTLE_TIMEOUT_S):
    """A move_gripper goal; with no max_effort, the gripper's configured
    ceiling applies."""
    effort = {} if max_effort is None else {"max_effort": max_effort}
    return {"gripper_name": gripper_name, "opening": opening, **effort, "settle_timeout_s": settle_timeout_s}


def command_move_gripper(client, args, out, sleep):
    goal = gripper_goal(args.gripper, args.opening, args.max_effort, args.settle_timeout_s)
    return run_move(client, TOOL_MOVE_GRIPPER, addressed(args.robot, goal), out, sleep)


def command_demo(client, args, out, sleep):
    """Ready, every gripper of the robot closed then opened, home; stops at
    the first move the robot did not complete. The grippers are the ones the
    listing reports for the robot."""
    listed = {robot["robot"]: robot for robot in list_robots(client)}
    if args.robot not in listed:
        print(f"`{args.robot}` is not a robot of this stack; the robots are {', '.join(listed) or 'none'}", file=out)
        return EXIT_NOT_DONE
    grippers = (listed[args.robot].get("limbs") or {}).get("gripper_names", [])
    steps = [(TOOL_MOVE_TO_READY, {"duration_s": args.duration_s})]
    steps += [(TOOL_MOVE_GRIPPER, gripper_goal(gripper, GRIPPER_CLOSED)) for gripper in grippers]
    steps += [(TOOL_MOVE_GRIPPER, gripper_goal(gripper, GRIPPER_OPEN)) for gripper in grippers]
    steps.append((TOOL_MOVE_TO_HOME, {"duration_s": args.duration_s}))
    missing = {tool for tool, _ in steps} - set(listed[args.robot]["tools"])
    if missing:
        endpoint = "" if client.endpoint == DEFAULT_ENDPOINT else f" --endpoint {shlex.quote(client.endpoint)}"
        print(
            f"{args.robot} lacks {joined(sorted(missing))}. "
            f"Run `uv run robot_control_demo.py{endpoint} tools` for available moves.",
            file=out,
        )
        return EXIT_NOT_DONE
    for number, (tool, goal) in enumerate(steps, start=1):
        print(f"demo step {number}/{len(steps)}", file=out)
        code = run_move(client, tool, addressed(args.robot, goal), out, sleep)
        if code != EXIT_OK:
            print(f"demo stopped at step {number}", file=out)
            return code
    print("demo complete", file=out)
    return EXIT_OK


def build_parser():
    parser = argparse.ArgumentParser(
        description="Drive the robots of a stack through the MCP server built into peppy.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="the exposure's MCP endpoint")
    commands = parser.add_subparsers(dest="command", required=True)

    tools = commands.add_parser("tools", help="print available tools and the robots that answer them")
    tools.set_defaults(run=command_tools)

    listing = commands.add_parser("list", help="print every robot of the stack")
    listing.set_defaults(run=command_list)

    robot_help = "the robot the move addresses, one of the names `list` reports"
    duration_help = "requested move time in seconds; 0 is as fast as the joint limits allow"
    settle_timeout_help = (
        "how long after the planned end the limb may still stand outside its settle tolerance before the move fails"
    )
    ready = commands.add_parser("move-to-ready", help="bring the robot's arms to the working posture")
    ready.add_argument("--robot", required=True, help=robot_help)
    ready.add_argument("--duration-s", type=float, default=0.0, help=duration_help)
    ready.set_defaults(run=command_move_to_ready)

    home = commands.add_parser("move-to-home", help="bring the robot's arms to the rest posture")
    home.add_argument("--robot", required=True, help=robot_help)
    home.add_argument("--duration-s", type=float, default=0.0, help=duration_help)
    home.set_defaults(run=command_move_to_home)

    arm = commands.add_parser("move-arm", help="move one arm's grasp point to a pose in the robot frame")
    arm.add_argument("--robot", required=True, help=robot_help)
    arm.add_argument("--arm", required=True, help="one of the robot's arms, as `list` reports them")
    arm.add_argument("--position", type=float, nargs=3, metavar=("X", "Y", "Z"), required=True, help="meters, in the robot frame")
    arm.add_argument(
        "--orientation",
        type=float,
        nargs=4,
        metavar=("X", "Y", "Z", "W"),
        help="unit quaternion in the robot frame; left out, the move is to the position alone",
    )
    arm.add_argument("--duration-s", type=float, default=0.0, help=duration_help)
    arm.add_argument(
        "--settle-position-tolerance-m",
        type=float,
        default=SETTLE_POSITION_TOLERANCE_M,
        help="how close the measured grasp point must come to the position for the move to complete",
    )
    arm.add_argument(
        "--settle-orientation-tolerance-rad",
        type=float,
        default=SETTLE_ORIENTATION_TOLERANCE_RAD,
        help="how close the measured orientation must come to the requested one, or to where the plan ends, for the move to complete",
    )
    arm.add_argument("--settle-timeout-s", type=float, default=SETTLE_TIMEOUT_S, help=settle_timeout_help)
    arm.add_argument(
        "--contact-gap-m",
        type=float,
        help="how far the measured grasp point may fall behind its command before the move ends on contact "
        "and completes; leave it out for no contact check",
    )
    arm.set_defaults(run=command_move_arm)

    gripper = commands.add_parser("move-gripper", help="drive one gripper to an opening")
    gripper.add_argument("--robot", required=True, help=robot_help)
    gripper.add_argument("--gripper", required=True, help="one of the robot's grippers, as `list` reports them")
    gripper.add_argument(
        "--opening",
        type=opening_value,
        required=True,
        help="fraction of jaw travel: 0 closed, 1 fully open; or the word closed or open",
    )
    gripper.add_argument(
        "--max-effort", type=float, help="effort cap toward the target; leave it out for the configured ceiling"
    )
    gripper.add_argument(
        "--settle-timeout-s",
        type=float,
        default=SETTLE_TIMEOUT_S,
        help="the longest to wait, from the planned end of the commanded travel on, for the jaws to stand still",
    )
    gripper.set_defaults(run=command_move_gripper)

    demo = commands.add_parser("demo", help="ready, every gripper closed and opened, home")
    demo.add_argument("--robot", required=True, help=robot_help)
    demo.add_argument("--duration-s", type=float, default=DEMO_POSTURE_DURATION_S, help=duration_help)
    demo.set_defaults(run=command_demo)
    return parser


def main(argv=None, out=sys.stdout, err=sys.stderr, sleep=time.sleep):
    args = build_parser().parse_args(argv)
    client = McpClient(args.endpoint)
    try:
        return args.run(client, args, out, sleep)
    except ProtocolError as error:
        print(f"{client.endpoint} refused the request ({error.code}): {error.message}", file=err)
        return EXIT_ENDPOINT
    except EndpointError as error:
        print(error, file=err)
        return EXIT_ENDPOINT
    except KeyboardInterrupt:
        print("interrupted", file=err)
        return EXIT_CANCELLED


if __name__ == "__main__":
    sys.exit(main())
