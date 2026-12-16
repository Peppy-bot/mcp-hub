#!/usr/bin/env python3
"""Tests for robot_control_demo.py against a stand-in for the endpoint.

The stand-in is an http.server on an ephemeral port that answers the way
the server built into peppy does (peppy-mcp-runtime on rmcp's Streamable
HTTP transport, sessions off): the same HTTP refusals (406, 415, 405, 404),
the same per-request `_meta` and SEP-2243 header requirements, the same
task-handle and `tasks/get` shapes for a client that declares the tasks
extension and the same in-call tool result for one that does not, the same
error codes and HTTP statuses for them. Its tasks advance one step per
`tasks/get`, so no test waits on a clock: the script's sleep is injected and
recorded, never run.

    pytest    # from the repository root, as the pull request workflow runs it
"""

import argparse
import base64
import http.server
import io
import json
import os
import socket
import sys
import threading
import unittest
import urllib.error
import urllib.request
from collections import namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import robot_control_demo as demo  # noqa: E402

ENDPOINT_PATH = "/robot_control/v1/mcp"
TITLE = "Robots"
INSTRUCTIONS = "Every robot of the stack, addressed by name."
TIMESTAMP = "2026-08-27T12:00:00Z"
# The robot every move addresses in these tests, and the fleet the stand-in
# lists: alpha, a bimanual robot with two cameras and a depth camera, and
# charlie, a one-armed one, each entry naming the tools it answers and the
# resources it publishes, both sorted, as the server reports them.
ROBOT = "alpha"
ROBOTS = [
    {
        "robot": "alpha",
        "tools": [
            "camera.info", "camera.look", "camera.set_exposure", "camera.set_gain",
            "camera.set_white_balance",
            "depth_camera.depth_info", "depth_camera.info", "depth_camera.look",
            "depth_camera.look_depth", "depth_camera.set_exposure",
            "depth_camera.set_gain", "depth_camera.set_white_balance",
            "robot.describe_sensors", "robot.get_identity", "robot.get_limb_names", "robot.move_arm",
            "robot.move_gripper", "robot.move_to_home", "robot.move_to_ready",
        ],
        "resources": [
            "alpha/chest/depth_camera.latest_depth_picture", "alpha/chest/depth_camera.latest_depth_samples",
            "alpha/chest/depth_camera.latest_frame",
            "alpha/left_arm_inst/alerts.active", "alpha/left_arm_inst/motor_health.latest_report",
            "alpha/left_gripper_inst/alerts.active", "alpha/left_gripper_inst/motor_health.latest_report",
            "alpha/right_arm_inst/alerts.active", "alpha/right_arm_inst/motor_health.latest_report",
            "alpha/right_gripper_inst/alerts.active", "alpha/right_gripper_inst/motor_health.latest_report",
            "alpha/robot.limb_state",
            "alpha/wrist_left/camera.latest_frame", "alpha/wrist_right/camera.latest_frame",
        ],
        "members": {
            "motor_health": ["left_arm_inst", "right_arm_inst", "left_gripper_inst", "right_gripper_inst"],
            "alerts": ["left_arm_inst", "right_arm_inst", "left_gripper_inst", "right_gripper_inst"],
            "camera": ["wrist_left", "wrist_right"], "depth_camera": ["chest"],
        },
        "notes": [],
        "identity": {"robot": "alpha", "model": "openarm_v2", "core_node": "cn-lab"},
        "limbs": {
            "arm_names": ["left_arm", "right_arm"],
            "joints_per_arm": [7, 7],
            "gripper_names": ["left_gripper", "right_gripper"],
        },
    },
    {
        "robot": "charlie",
        "tools": [
            "camera.info", "camera.look", "camera.set_exposure", "camera.set_gain",
            "camera.set_white_balance",
            "robot.describe_sensors", "robot.get_identity", "robot.get_limb_names", "robot.move_arm",
            "robot.move_gripper", "robot.move_to_home", "robot.move_to_ready",
        ],
        "resources": ["charlie/wrist/camera.latest_frame", "charlie/robot.limb_state"],
        "members": {"camera": ["wrist"]},
        "notes": ["identity: deadline exceeded: the provider did not answer within 2000 ms"],
        "identity": None,
        "limbs": {"arm_names": ["arm"], "joints_per_arm": [5], "gripper_names": ["gripper"]},
    },
]
# What robot.describe_sensors answers for each robot: the name of its robot
# frame, which the arm moves place their poses in, and no sensor.
SENSORS = {
    "alpha": {"robot_frame": "base_link", "sensor_names": [], "sensor_kinds": [], "sensor_frames": [], "carried_by": []},
    "charlie": {"robot_frame": "base", "sensor_names": [], "sensor_kinds": [], "sensor_frames": [], "carried_by": []},
}

# A field of `kind` that a goal may leave out, as the contract marks it
# $optional.
OptionalField = namedtuple("OptionalField", "kind")
# The fields of a pose that names its frame and its time, as the derived
# catalog publishes a nested object: timestamp and orientation optional, as
# move_arm's target marks them.
POSE_STAMPED_FIELDS = {
    "frame": "string",
    "timestamp": OptionalField("string"),
    "position": "array",
    "orientation": OptionalField("array"),
}
# The goal fields of each tool and their JSON types, as the derived catalog
# publishes them (every field required unless an OptionalField, nothing else
# allowed): the contract's fields and the routing argument the server adds.
# A nested object's fields are a dictionary of their own.
TOOL_FIELDS = {
    demo.TOOL_MOVE_TO_READY: {"duration_s": "number", demo.ROBOT_ARGUMENT: "string"},
    demo.TOOL_MOVE_TO_HOME: {"duration_s": "number", demo.ROBOT_ARGUMENT: "string"},
    demo.TOOL_MOVE_ARM: {
        "arm_name": "string",
        "target": POSE_STAMPED_FIELDS,
        "duration_s": "number",
        "settle_position_tolerance_m": "number",
        "settle_orientation_tolerance_rad": "number",
        "settle_timeout_s": "number",
        "contact_gap_m": OptionalField("number"),
        demo.ROBOT_ARGUMENT: "string",
    },
    demo.TOOL_MOVE_GRIPPER: {
        "gripper_name": "string",
        "opening": "number",
        "max_effort": OptionalField("number"),
        "settle_timeout_s": "number",
        demo.ROBOT_ARGUMENT: "string",
    },
    # The listing tool takes nothing and answers within the call.
    demo.TOOL_LIST: {},
    # A read of one robot, which answers within the call.
    demo.TOOL_DESCRIBE_SENSORS: {demo.ROBOT_ARGUMENT: "string"},
    "brain.get_model": {demo.ROBOT_ARGUMENT: "string"},
    "task_director.get_state": {demo.ROBOT_ARGUMENT: "string"},
}
DEADLINE_MS = {
    demo.TOOL_MOVE_TO_READY: 65000,
    demo.TOOL_MOVE_TO_HOME: 75000,
    demo.TOOL_MOVE_ARM: 125000,
    demo.TOOL_MOVE_GRIPPER: 65000,
    demo.TOOL_LIST: 2000,
    demo.TOOL_DESCRIBE_SENSORS: 2000,
}
TTL_GRACE_MS = 1000
STANDARD_HEADERS_VERSION = "2026-07-28"
HTTP_STATUS_BY_CODE = {-32600: 400, -32602: 400, -32020: 400, -32021: 400, -32601: 404}
# The transport's own refusal texts, before any JSON-RPC message is read.
NOT_ACCEPTABLE = "Not Acceptable: Client must accept both application/json and text/event-stream"
UNSUPPORTED_MEDIA_TYPE = "Unsupported Media Type: Content-Type must be application/json"


# --- Task views: what successive tasks/get calls report ---------------------


def working(message=None):
    view = {"status": "working"}
    if message is not None:
        view["statusMessage"] = message
    return view


class GoalEnd(dict):
    """The view a task settles on when its goal ends, with `call_result`, the
    tool result that the same end gives a call that runs the goal inside it,
    for a client without the tasks extension."""

    def __init__(self, view, call_result):
        super().__init__(view)
        self.call_result = call_result


def compact(value):
    """`value` as the runtime writes JSON into a text: no blank."""
    return json.dumps(value, separators=(",", ":"))


def completed(outcome):
    """A goal that completed: the tool result the runtime builds from the
    action's result, the task's result and the call's answer alike."""
    result = {
        "resultType": "complete",
        "content": [{"type": "text", "text": json.dumps(outcome)}],
        "structuredContent": outcome,
        "isError": False,
    }
    return GoalEnd({"status": "completed", "result": result}, result)


def provider_failure(outcome, kind, message):
    """A goal that the robot refused (`outcome` refused) or that ran and
    failed (`outcome` failed), with its failure kind and message: the task
    fails with the failure as the data of its error, and the call ends with
    a tool error whose structured content is the failure."""
    summary = f"the provider {outcome} the goal: {kind}: {message}"
    failure = {"outcome": outcome, "failure_kind": kind, "message": message}
    view = {"status": "failed", "error": {"code": -32603, "message": summary, "data": failure}}
    call_result = {
        "resultType": "complete",
        "content": [{"type": "text", "text": summary}],
        "structuredContent": failure,
        "isError": True,
    }
    return GoalEnd(view, call_result)


def refused(kind, message):
    return provider_failure("refused", kind, message)


def failed(kind, message):
    return provider_failure("failed", kind, message)


def failed_without_kind(detail):
    """A goal that ended with no end its robot gave, such as one it
    abandoned: the endpoint's words, and no failure kind."""
    summary = f"the action failed: {detail}"
    return GoalEnd({"status": "failed", "error": {"code": -32603, "message": summary}}, tool_error(summary))


def cancelled(reason, result):
    """A goal that ended cancelled, with its reason and the result its robot
    ended it with: the task's status message gives both, and the call ends
    with a tool error whose text gives the reason and whose structured
    content is the result."""
    summary = f"the action was cancelled: {reason}"
    view = {"status": "cancelled", "statusMessage": f"{summary}: {compact(result)}"}
    call_result = {
        "resultType": "complete",
        "content": [{"type": "text", "text": summary}, {"type": "text", "text": compact(result)}],
        "structuredContent": result,
        "isError": True,
    }
    return GoalEnd(view, call_result)


def declined():
    """The view of a task whose confirmation was declined: cancelled before
    its goal was sent, with no status message."""
    return {"status": "cancelled"}


def confirmation_required(tool):
    """The parked view of a confirmation_required tool: one elicitation under
    the runtime's `confirmation` key."""
    request = {
        "method": "elicitation/create",
        "params": {"message": f"Confirm running `{tool}`", "requestedSchema": {"type": "object", "properties": {}}},
    }
    return {"status": "input_required", "inputRequests": {"confirmation": request}}


def tool_error(message):
    """A tool result reporting an error, the runtime's shape for a goal that
    ends without a completed result inside the call."""
    return {"resultType": "complete", "content": [{"type": "text", "text": message}], "isError": True}


# Where the arms of alpha stand at its working posture: the posture result.
POSTURE_RESULT = {
    "frame": "base_link",
    "timestamp": TIMESTAMP,
    "arm_names": ["left_arm", "right_arm"],
    "grasp_points": [
        {"position": [0.3, 0.2, 0.4], "orientation": [0.0, 0.7071068, 0.0, 0.7071068]},
        {"position": [0.3, -0.2, 0.4], "orientation": [0.0, 0.7071068, 0.0, 0.7071068]},
    ],
}
# The reason the runtime gives a goal its caller cancelled.
CANCELLED_BY_ITS_CALLER = "cancelled by its caller"


def posture_done():
    return completed(POSTURE_RESULT)


def gripper_done(opening, settled=True):
    return completed({"settled": settled, "final_opening": opening, "action_time": 0.4})


class Scenario:
    """What the stand-in does with the tasks it is asked to run: the views a
    task of each tool walks through, one per tasks/get (the last one repeats),
    the view a task settles on after tasks/cancel, and the poll interval the
    handles suggest."""

    def __init__(self, steps_by_tool=None, after_cancel=None, poll_interval_ms=0, tools=None, robots=None):
        self.steps_by_tool = steps_by_tool or {}
        self.after_cancel = after_cancel or cancelled(CANCELLED_BY_ITS_CALLER, POSTURE_RESULT)
        self.poll_interval_ms = poll_interval_ms
        self.tools = tuple(TOOL_FIELDS) if tools is None else tuple(tools)
        self.robots = ROBOTS if robots is None else robots

    def steps_for(self, tool):
        return list(self.steps_by_tool.get(tool, [working(), posture_done()]))


class StandInTask:
    def __init__(self, task_id, views):
        self.task_id = task_id
        self.views = views
        self.index = -1
        self.settled = None
        self.released = False

    def current_view(self):
        if self.settled is not None:
            return self.settled
        if self.index < 0:
            return working()
        return self.views[self.index]

    def is_terminal(self):
        return self.current_view()["status"] in demo.TERMINAL_STATUSES

    def is_parked(self):
        return self.index >= 0 and self.current_view()["status"] == demo.INPUT_REQUIRED and not self.released

    def advance(self):
        if self.settled is None and self.index < len(self.views) - 1:
            self.index += 1
            self.released = False

    def next_view(self):
        """One tasks/get: a parked or settled task repeats its view, any other
        moves one step."""
        if not self.is_parked() and not self.is_terminal():
            self.advance()
        return self.current_view()

    def answer(self, key, response, after_decline):
        """One entry of tasks/update: an accepted confirmation releases the
        task, which reports the next view from the next tasks/get on; any
        other answer settles it as declined."""
        parked_on = self.current_view().get("inputRequests", {})
        if not self.is_parked() or key not in parked_on:
            return
        if response.get("action") == "accept":
            self.released = True
        else:
            self.settled = after_decline

    def cancel(self, after_cancel):
        if not self.is_terminal():
            self.settled = after_cancel


class McpRefusal(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


Received = namedtuple("Received", "method params headers")


def decode_header_value(value):
    if value.startswith(demo.BASE64_HEADER_PREFIX) and value.endswith(demo.BASE64_HEADER_SUFFIX):
        inner = value[len(demo.BASE64_HEADER_PREFIX) : -len(demo.BASE64_HEADER_SUFFIX)]
        return base64.b64decode(inner).decode("utf-8")
    return value


JSON_TYPES = {"number": (int, float), "string": str, "array": list}


def field_problems(fields, arguments, prefix=""):
    """What `arguments` lacks or holds beyond `fields`, and each value of
    another JSON type, nested objects included, each named by its path."""
    problems = [f"`{prefix}{name}` is required" for name in required(fields) if name not in arguments]
    problems += [f"`{prefix}{name}` is not a field of the goal" for name in arguments if name not in fields]
    for name, value in arguments.items():
        expected = kind_of(fields.get(name))
        if isinstance(expected, dict):
            if isinstance(value, dict):
                problems += field_problems(expected, value, f"{prefix}{name}.")
            else:
                problems.append(f"`{prefix}{name}` is not an object")
        elif expected and (isinstance(value, bool) or not isinstance(value, JSON_TYPES[expected])):
            problems.append(f"`{prefix}{name}` is not a {expected}")
    return problems


def kind_of(field):
    """The JSON type, or the fields of a nested object, of `field`."""
    return field.kind if isinstance(field, OptionalField) else field


def required(fields):
    """The names of `fields` that a goal must give."""
    return [name for name, field in fields.items() if not isinstance(field, OptionalField)]


def argument_problems(tool, arguments):
    return field_problems(TOOL_FIELDS[tool], arguments)


def object_schema(fields):
    """The JSON schema of an object of `fields`, as the derived catalog
    publishes it."""
    return {
        "type": "object",
        "properties": {
            name: object_schema(kind) if isinstance(kind, dict) else {"type": kind}
            for name, kind in ((name, kind_of(field)) for name, field in fields.items())
        },
        "required": required(fields),
        "additionalProperties": False,
    }


def in_call_result(tool, steps):
    """The call's answer when the goal runs inside it, for a client without
    the tasks extension: the tool result of the end the goal settles on, and
    the runtime's deadline error for a goal that never settled."""
    settled = steps[-1]
    if isinstance(settled, GoalEnd):
        return settled.call_result
    overrun = f"deadline exceeded: the goal did not reach a terminal state within {DEADLINE_MS[tool]} ms"
    return failed_without_kind(overrun).call_result


class StandInHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self._method_not_allowed()

    def do_DELETE(self):
        self._method_not_allowed()

    def do_POST(self):
        if self.path != ENDPOINT_PATH:
            return self._text(404, "not found")
        accept = self.headers.get("Accept", "")
        if not ("application/json" in accept and "text/event-stream" in accept):
            return self._text(406, NOT_ACCEPTABLE)
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._text(415, UNSUPPORTED_MEDIA_TYPE)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        message = json.loads(body)
        if "id" not in message:
            return self._accepted()
        request_id = message["id"]
        method = message.get("method", "")
        params = message.get("params") or {}
        meta = params.get("_meta") or {}
        headers = {name.lower(): value for name, value in self.headers.items()}
        with self.server.lock:
            self.server.received.append(Received(method, params, headers))
            try:
                self._check_protocol_metadata(method, meta)
                self._check_standard_headers(method, params)
                result = self._dispatch(method, params, meta)
            except McpRefusal as refusal:
                return self._json_error(request_id, refusal)
        return self._event_stream(request_id, result)

    # The checks rmcp's server transport runs before any handler, in its order.

    def _check_protocol_metadata(self, method, meta):
        header_version = self.headers.get(demo.HEADER_PROTOCOL_VERSION)
        meta_version = meta.get(demo.META_PROTOCOL_VERSION)
        if meta_version is None:
            requires_metadata = method == "server/discover" or (
                header_version is not None and header_version >= STANDARD_HEADERS_VERSION
            )
            if requires_metadata:
                missing = [
                    key for key in (demo.META_PROTOCOL_VERSION, demo.META_CLIENT_CAPABILITIES) if key not in meta
                ]
                raise McpRefusal(
                    -32602,
                    "Invalid params: request _meta is missing or has malformed required fields: " + ", ".join(missing),
                )
            return
        if header_version is None:
            raise McpRefusal(-32020, "request _meta protocolVersion requires MCP-Protocol-Version header")
        if header_version != meta_version:
            raise McpRefusal(
                -32020,
                f"MCP-Protocol-Version header ({header_version}) does not match "
                f"request _meta protocolVersion ({meta_version})",
            )

    def _check_standard_headers(self, method, params):
        header_version = self.headers.get(demo.HEADER_PROTOCOL_VERSION)
        if header_version is None or header_version < STANDARD_HEADERS_VERSION:
            return
        header_method = self.headers.get(demo.HEADER_METHOD)
        if header_method is None:
            raise McpRefusal(-32020, "missing required Mcp-Method header")
        if header_method != method:
            raise McpRefusal(-32020, f"Mcp-Method header `{header_method}` does not match body method `{method}`")
        name_field = demo.NAME_FIELD_BY_METHOD.get(method)
        expected = params.get(name_field) if name_field else None
        if expected is None:
            return
        header_name = self.headers.get(demo.HEADER_NAME)
        if header_name is None:
            raise McpRefusal(-32020, f"missing required Mcp-Name header for `{method}`")
        if decode_header_value(header_name) != expected:
            raise McpRefusal(-32020, f"Mcp-Name header `{header_name}` does not match body value `{expected}`")

    def _dispatch(self, method, params, meta):
        handlers = {
            "server/discover": self._discover,
            "tools/list": self._tools_list,
            "tools/call": self._tools_call,
            "tasks/get": self._tasks_get,
            "tasks/update": self._tasks_update,
            "tasks/cancel": self._tasks_cancel,
        }
        handler = handlers.get(method)
        if handler is None:
            raise McpRefusal(-32601, "Method not found")
        return handler(params, meta)

    def _discover(self, params, meta):
        return {
            "resultType": "complete",
            "supportedVersions": [demo.PROTOCOL_VERSION],
            "capabilities": {"tools": {"listChanged": True}, "extensions": {demo.TASKS_EXTENSION: {}}},
            "instructions": INSTRUCTIONS,
            "ttlMs": 3600000,
            "cacheScope": "private",
            "_meta": {demo.META_SERVER_INFO: {"name": "openarm_v2", "version": "v1", "title": TITLE}},
        }

    def _tools_list(self, params, meta):
        tools = [
            {
                "name": tool,
                "description": f"Run {tool}.",
                "inputSchema": object_schema(TOOL_FIELDS[tool]),
            }
            for tool in self.server.scenario.tools
        ]
        return {"tools": tools, "ttlMs": 3600000, "cacheScope": "private"}

    def _tools_call(self, params, meta):
        tool = params.get("name")
        if tool not in self.server.scenario.tools:
            raise McpRefusal(-32602, f"`{tool}` is not a tool of this exposure")
        if tool == demo.TOOL_LIST:
            problems = argument_problems(tool, params.get("arguments") or {})
            if problems:
                raise McpRefusal(-32602, f"`{tool}` takes no arguments; it lists every robot of the stack")
            return completed({"robots": self.server.scenario.robots})["result"]
        if tool == demo.TOOL_DESCRIBE_SENSORS:
            arguments = params.get("arguments") or {}
            problems = argument_problems(tool, arguments)
            if problems:
                raise McpRefusal(-32602, f"invalid arguments for `{tool}`: " + "; ".join(problems))
            robot = self._listed_robot(arguments)
            return completed(SENSORS[robot])["result"]
        steps = self.server.scenario.steps_for(tool)
        capabilities = meta.get(demo.META_CLIENT_CAPABILITIES) or {}
        client_declared_tasks = demo.TASKS_EXTENSION in (capabilities.get("extensions") or {})
        # A tool whose goal parks for confirmation is a task's to run: a
        # client without the extension is refused, naming the tool and the
        # extension in the message and the capability in the data.
        if not client_declared_tasks and any(step["status"] == demo.INPUT_REQUIRED for step in steps):
            raise McpRefusal(
                -32021,
                f"`{tool}` asks for confirmation before it runs, which only an MCP task can carry: "
                f"declare the `{demo.TASKS_EXTENSION}` extension in the request's client capabilities to call it",
                {"requiredCapabilities": demo.CLIENT_CAPABILITIES},
            )
        problems = argument_problems(tool, params.get("arguments") or {})
        if problems:
            raise McpRefusal(-32602, f"invalid arguments for `{tool}`: " + "; ".join(problems))
        self._listed_robot(params["arguments"])
        if not client_declared_tasks:
            return in_call_result(tool, steps)
        task_id = f"task-{len(self.server.tasks) + 1}"
        task = StandInTask(task_id, steps)
        self.server.tasks[task_id] = task
        return {"resultType": "task", **self._task_fields(task, DEADLINE_MS[tool] + TTL_GRACE_MS), **working()}

    def _listed_robot(self, arguments):
        """The robot the call names. The server routes the call to it, and a
        robot that is not on the stack is refused naming the ones that are."""
        robot = arguments[demo.ROBOT_ARGUMENT]
        listed = [entry["robot"] for entry in self.server.scenario.robots]
        if robot not in listed:
            raise McpRefusal(
                -32602, f"`{robot}` is not a robot of this stack; the robots are " + ", ".join(f"`{name}`" for name in listed)
            )
        return robot

    def _task(self, params):
        task = self.server.tasks.get(params.get("taskId"))
        if task is None:
            raise McpRefusal(-32602, f"unknown task: {params.get('taskId')}")
        return task

    def _task_fields(self, task, ttl_ms):
        return {
            "taskId": task.task_id,
            "createdAt": TIMESTAMP,
            "lastUpdatedAt": TIMESTAMP,
            "ttlMs": ttl_ms,
            "pollIntervalMs": self.server.scenario.poll_interval_ms,
        }

    def _tasks_get(self, params, meta):
        task = self._task(params)
        return {"resultType": "complete", **self._task_fields(task, 61000), **task.next_view()}

    def _tasks_update(self, params, meta):
        task = self._task(params)
        for key, response in (params.get("inputResponses") or {}).items():
            task.answer(key, response, declined())
        return {"resultType": "complete"}

    def _tasks_cancel(self, params, meta):
        self._task(params).cancel(self.server.scenario.after_cancel)
        return {"resultType": "complete"}

    # Responses, in the transport's shapes.

    def _event_stream(self, request_id, result):
        payload = json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result})
        # A comment line first, as the transport's keep-alive would send.
        body = f": keep-alive\n\ndata: {payload}\n\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json_error(self, request_id, refusal):
        error = {"code": refusal.code, "message": refusal.message}
        if refusal.data is not None:
            error["data"] = refusal.data
        body = json.dumps({"jsonrpc": "2.0", "id": request_id, "error": error}).encode("utf-8")
        self.send_response(HTTP_STATUS_BY_CODE[refusal.code])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _text(self, status, text):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _accepted(self):
        self.send_response(202)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _method_not_allowed(self):
        body = b"Method Not Allowed"
        self.send_response(405)
        self.send_header("Allow", "POST")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class StandInServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, scenario):
        super().__init__(("127.0.0.1", 0), StandInHandler)
        self.scenario = scenario
        self.received = []
        self.tasks = {}
        self.lock = threading.Lock()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}{ENDPOINT_PATH}"

    def calls(self, method):
        return [received for received in self.received if received.method == method]


class InterruptOnce:
    """A sleep that raises KeyboardInterrupt the first time it is called, as
    Ctrl-C during the wait between two polls would, and returns after that."""

    def __init__(self):
        self.interrupted = False

    def __call__(self, seconds):
        if not self.interrupted:
            self.interrupted = True
            raise KeyboardInterrupt


def proper_headers(method, name=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        demo.HEADER_PROTOCOL_VERSION: demo.PROTOCOL_VERSION,
        demo.HEADER_METHOD: method,
    }
    if name is not None:
        headers[demo.HEADER_NAME] = name
    return headers


def proper_params(**params):
    params["_meta"] = {
        demo.META_PROTOCOL_VERSION: demo.PROTOCOL_VERSION,
        demo.META_CLIENT_CAPABILITIES: demo.CLIENT_CAPABILITIES,
    }
    return params


def raw_request(url, headers, body, method="POST"):
    """Status, headers, and body of one HTTP exchange, refusals included."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


class StandInCase(unittest.TestCase):
    def serve(self, scenario=None):
        server = StandInServer(scenario or Scenario())
        # A short poll so shutdown returns as soon as the last request is
        # answered rather than at the next half-second tick.
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def run_script(self, server, *arguments, sleep=None):
        out, err = io.StringIO(), io.StringIO()
        sleeps = []
        code = demo.main(["--endpoint", server.url, *arguments], out=out, err=err, sleep=sleep or sleeps.append)
        return code, out.getvalue(), err.getvalue(), sleeps


class ScriptTests(StandInCase):
    def test_tools_names_the_robots_that_answer_each_tool(self):
        alpha = {"robot": "alpha", "tools": [demo.TOOL_MOVE_ARM, "brain.get_model"]}
        charlie = {"robot": "charlie", "tools": [demo.TOOL_MOVE_ARM]}
        server = self.serve(Scenario(robots=[alpha, charlie]))
        code, out, err, _ = self.run_script(server, "tools")
        self.assertEqual(code, demo.EXIT_OK, err)
        self.assertIn(TITLE, out)
        self.assertNotIn(INSTRUCTIONS, out)
        self.assertIn("robot.move_arm (alpha, charlie): Run robot.move_arm.", out)
        self.assertIn("brain.get_model (alpha): Run brain.get_model.", out)
        self.assertNotIn("task_director.get_state", out)
        methods = [received.method for received in server.received]
        self.assertEqual(methods, ["server/discover", "tools/list", "tools/call"])

    def test_tools_keeps_endpoint_tools_when_the_stack_is_empty(self):
        server = self.serve(Scenario(robots=[]))
        code, out, err, _ = self.run_script(server, "tools")
        self.assertEqual(code, demo.EXIT_OK, err)
        self.assertIn("robot.list: Run robot.list.", out)
        self.assertNotIn(demo.TOOL_MOVE_ARM, out)

    def test_a_move_completes_and_quotes_the_result(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_READY: [working(), working("planning"), posture_done()]}))
        code, out, err, sleeps = self.run_script(server, "move-to-ready", "--robot", ROBOT, "--duration-s", "3")
        self.assertEqual(code, demo.EXIT_OK, err)
        self.assertIn("robot.move_to_ready: completed", out)
        self.assertIn("planning", out)
        self.assertIn('"arm_names": [', out)
        (call,) = server.calls("tools/call")
        self.assertEqual(call.params["name"], demo.TOOL_MOVE_TO_READY)
        self.assertEqual(call.params["arguments"], {demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 3.0})
        self.assertEqual(len(server.calls("tasks/get")), 3)
        self.assertEqual(sleeps, [0.0, 0.0, 0.0])

    def test_every_request_carries_the_stateless_shape(self):
        server = self.serve()
        code, _, err, _ = self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "0")
        self.assertEqual(code, demo.EXIT_OK, err)
        for received in server.received:
            meta = received.params["_meta"]
            self.assertEqual(meta[demo.META_PROTOCOL_VERSION], demo.PROTOCOL_VERSION)
            self.assertIn(demo.TASKS_EXTENSION, meta[demo.META_CLIENT_CAPABILITIES]["extensions"])
            self.assertEqual(received.headers["mcp-protocol-version"], demo.PROTOCOL_VERSION)
            self.assertEqual(received.headers["mcp-method"], received.method)
            self.assertEqual(received.headers["accept"], "application/json, text/event-stream")
            self.assertTrue(received.headers["content-type"].startswith("application/json"))
        (call,) = server.calls("tools/call")
        self.assertEqual(call.headers["mcp-name"], demo.TOOL_MOVE_GRIPPER)
        for poll in server.calls("tasks/get"):
            self.assertEqual(poll.headers["mcp-name"], poll.params["taskId"])

    def test_a_gripper_move_sends_its_effort_cap_only_when_given(self):
        server = self.serve()
        self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "0")
        self.run_script(
            server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "0", "--max-effort", "1.5"
        )
        sent = [call.params["arguments"] for call in server.calls("tools/call")]
        self.assertEqual([arguments.get("max_effort") for arguments in sent], [None, 1.5])
        self.assertNotIn("max_effort", sent[0])

    def test_the_word_open_sends_a_fully_open_gripper(self):
        server = self.serve()
        code, _, err, _ = self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "open")
        self.assertEqual(code, demo.EXIT_OK, err)
        (call,) = server.calls("tools/call")
        self.assertEqual(call.params["arguments"]["opening"], demo.GRIPPER_OPEN)

    def test_an_opening_that_is_neither_a_word_nor_a_number_sends_nothing(self):
        server = self.serve()
        with self.assertRaises(SystemExit) as exit_:
            self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "half")
        self.assertEqual(exit_.exception.code, 2)
        self.assertEqual(server.received, [])

    def test_a_refused_goal_is_a_failed_task_quoting_its_failure_kind_and_message(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_GRIPPER: [refused("rejected", "opening 2 is outside [0, 1]")]}))
        code, out, _, _ = self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "right_gripper", "--opening", "2")
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn("robot.move_gripper: refused (rejected): opening 2 is outside [0, 1]", out)

    def test_an_abandoned_goal_is_a_failed_task(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_ARM: [working(), failed_without_kind("the provider abandoned the goal")]}))
        code, out, _, _ = self.run_script(
            server,
            "move-arm",
            "--robot",
            ROBOT,
            "--arm",
            "left_arm",
            "--position",
            "0.3",
            "0.2",
            "0.4",
            "--orientation",
            "0",
            "0",
            "0",
            "1",
        )
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn("robot.move_arm: failed: the action failed: the provider abandoned the goal", out)
        describe, call = server.calls("tools/call")
        self.assertEqual(
            (describe.params["name"], describe.params["arguments"]), (demo.TOOL_DESCRIBE_SENSORS, {demo.ROBOT_ARGUMENT: ROBOT})
        )
        self.assertEqual(
            call.params["arguments"],
            {
                demo.ROBOT_ARGUMENT: ROBOT,
                "arm_name": "left_arm",
                "target": {"frame": "base_link", "position": [0.3, 0.2, 0.4], "orientation": [0.0, 0.0, 0.0, 1.0]},
                "duration_s": 0.0,
                "settle_position_tolerance_m": demo.SETTLE_POSITION_TOLERANCE_M,
                "settle_orientation_tolerance_rad": demo.SETTLE_ORIENTATION_TOLERANCE_RAD,
                "settle_timeout_s": demo.SETTLE_TIMEOUT_S,
            },
        )

    def test_a_move_with_no_orientation_names_the_position_alone(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_ARM: [working(), failed_without_kind("the provider abandoned the goal")]}))
        self.run_script(server, "move-arm", "--robot", ROBOT, "--arm", "left_arm", "--position", "0.3", "0.2", "0.4")
        _, call = server.calls("tools/call")
        self.assertEqual(
            call.params["arguments"],
            {
                demo.ROBOT_ARGUMENT: ROBOT,
                "arm_name": "left_arm",
                "target": {"frame": "base_link", "position": [0.3, 0.2, 0.4]},
                "duration_s": 0.0,
                "settle_position_tolerance_m": demo.SETTLE_POSITION_TOLERANCE_M,
                "settle_orientation_tolerance_rad": demo.SETTLE_ORIENTATION_TOLERANCE_RAD,
                "settle_timeout_s": demo.SETTLE_TIMEOUT_S,
            },
        )

    def test_a_move_arm_names_the_robot_frame_of_the_robot_it_moves(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_ARM: [working(), failed_without_kind("the provider abandoned the goal")]}))
        self.run_script(server, "move-arm", "--robot", "charlie", "--arm", "arm", "--position", "0.2", "0.0", "0.1")
        describe, call = server.calls("tools/call")
        self.assertEqual(describe.params["arguments"], {demo.ROBOT_ARGUMENT: "charlie"})
        self.assertEqual(call.params["arguments"]["target"]["frame"], "base")

    def test_a_move_with_a_contact_gap_sends_it_and_prints_whether_a_contact_ended_it(self):
        landed = {
            "final_pose": {
                "frame": "base_link",
                "timestamp": TIMESTAMP,
                "position": [0.3, 0.2, 0.31],
                "orientation": [0.0, 0.0, 0.0, 1.0],
            },
            "ended_on_contact": True,
            "action_time": 1.2,
        }
        server = self.serve(Scenario({demo.TOOL_MOVE_ARM: [working(), completed(landed)]}))
        code, out, _, _ = self.run_script(
            server, "move-arm", "--robot", ROBOT, "--arm", "left_arm", "--position", "0.3", "0.2", "0.3",
            "--orientation", "0", "0", "0", "1", "--duration-s", "4", "--contact-gap-m", "0.01",
        )
        self.assertEqual(code, demo.EXIT_OK)
        _, call = server.calls("tools/call")
        self.assertEqual(call.params["arguments"]["contact_gap_m"], 0.01)
        self.assertIn("robot.move_arm: completed", out)
        self.assertIn('"ended_on_contact": true', out)

    def test_a_move_the_robot_did_not_finish_is_reported_with_its_failure_kind_and_message(self):
        unsettled = "still 8.0 mm / 0.02 rad from the target, 2.0 s after the planned end"
        server = self.serve(Scenario({demo.TOOL_MOVE_ARM: [working(), failed("timeout", unsettled)]}))
        code, out, _, _ = self.run_script(
            server, "move-arm", "--robot", ROBOT, "--arm", "left_arm", "--position", "0.3", "0.2", "0.4",
            "--orientation", "0", "0", "0", "1",
        )
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn(f"robot.move_arm: failed (timeout): {unsettled}", out)

    def test_a_gripper_move_that_completes_at_its_settle_timeout_is_done(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_GRIPPER: [gripper_done(0.4, settled=False)]}))
        code, out, _, _ = self.run_script(server, "move-gripper", "--robot", ROBOT, "--gripper", "left_gripper", "--opening", "1")
        self.assertEqual(code, demo.EXIT_OK)
        self.assertIn("robot.move_gripper: completed", out)
        self.assertIn('"settled": false', out)
        self.assertIn('"final_opening": 0.4', out)

    def test_a_move_that_a_stop_ends_is_cancelled_with_its_reason(self):
        reason = "stopped by robot.stop: the operator stopped the robot"
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_HOME: [working(), cancelled(reason, POSTURE_RESULT)]}))
        code, out, _, _ = self.run_script(server, "move-to-home", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_CANCELLED)
        self.assertIn(f"  cancelled: the action was cancelled: {reason}: {compact(POSTURE_RESULT)}", out)
        self.assertIn("robot.move_to_home: cancelled", out)
        self.assertEqual(server.calls("tasks/cancel"), [])

    def test_ctrl_c_cancels_the_move_in_flight_and_waits_for_it_to_settle(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_HOME: [working(), working(), posture_done()]}))
        code, out, _, _ = self.run_script(server, "move-to-home", "--robot", ROBOT, sleep=InterruptOnce())
        self.assertEqual(code, demo.EXIT_CANCELLED)
        self.assertIn("robot.move_to_home: cancelling task task-1", out)
        self.assertIn(f"  cancelled: the action was cancelled: {CANCELLED_BY_ITS_CALLER}", out)
        self.assertIn("robot.move_to_home: cancelled", out)
        (cancel,) = server.calls("tasks/cancel")
        self.assertEqual(cancel.params["taskId"], "task-1")
        self.assertEqual(cancel.headers["mcp-name"], "task-1")

    def test_a_move_that_completes_despite_the_cancel_reads_completed(self):
        server = self.serve(Scenario(after_cancel=posture_done()))
        code, out, _, _ = self.run_script(server, "move-to-ready", "--robot", ROBOT, sleep=InterruptOnce())
        self.assertEqual(code, demo.EXIT_OK)
        self.assertEqual(len(server.calls("tasks/cancel")), 1)
        self.assertIn("robot.move_to_ready: completed", out)

    def test_a_confirmation_request_is_accepted_before_the_goal_runs(self):
        steps = [confirmation_required(demo.TOOL_MOVE_TO_READY), working(), posture_done()]
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_READY: steps}))
        code, out, _, _ = self.run_script(server, "move-to-ready", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_OK)
        self.assertIn("confirming: confirmation", out)
        (update,) = server.calls("tasks/update")
        self.assertEqual(update.params["inputResponses"], {"confirmation": {"action": "accept"}})
        self.assertEqual(update.headers["mcp-name"], update.params["taskId"])
        methods = [received.method for received in server.received]
        self.assertEqual(methods, ["tools/call", "tasks/get", "tasks/update", "tasks/get", "tasks/get"])

    def test_the_poll_interval_the_server_suggests_is_honored(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_HOME: [working(), posture_done()]}, poll_interval_ms=250))
        code, _, _, sleeps = self.run_script(server, "move-to-home", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_OK)
        self.assertEqual(sleeps, [0.25, 0.25])

    def test_the_demo_runs_the_sequence_in_order(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_GRIPPER: [gripper_done(0.0)]}))
        code, out, _, _ = self.run_script(server, "demo", "--robot", ROBOT, "--duration-s", "2")
        self.assertEqual(code, demo.EXIT_OK)
        self.assertIn("demo complete", out)
        goals = [(call.params["name"], call.params["arguments"]) for call in server.calls("tools/call")]
        addressed = lambda goal: demo.addressed(ROBOT, goal)  # noqa: E731
        self.assertEqual(
            goals,
            [
                (demo.TOOL_LIST, {}),
                (demo.TOOL_MOVE_TO_READY, addressed({"duration_s": 2.0})),
                (demo.TOOL_MOVE_GRIPPER, addressed(demo.gripper_goal("left_gripper", demo.GRIPPER_CLOSED))),
                (demo.TOOL_MOVE_GRIPPER, addressed(demo.gripper_goal("right_gripper", demo.GRIPPER_CLOSED))),
                (demo.TOOL_MOVE_GRIPPER, addressed(demo.gripper_goal("left_gripper", demo.GRIPPER_OPEN))),
                (demo.TOOL_MOVE_GRIPPER, addressed(demo.gripper_goal("right_gripper", demo.GRIPPER_OPEN))),
                (demo.TOOL_MOVE_TO_HOME, addressed({"duration_s": 2.0})),
            ],
        )

    def test_the_demo_takes_the_grippers_from_the_listing(self):
        server = self.serve(Scenario({demo.TOOL_MOVE_GRIPPER: [gripper_done(0.0)]}))
        code, out, _, _ = self.run_script(server, "demo", "--robot", "charlie")
        self.assertEqual(code, demo.EXIT_OK, out)
        goals = [(call.params["name"], call.params["arguments"].get("gripper_name")) for call in server.calls("tools/call")]
        self.assertEqual(
            goals,
            [
                (demo.TOOL_LIST, None),
                (demo.TOOL_MOVE_TO_READY, None),
                (demo.TOOL_MOVE_GRIPPER, "gripper"),
                (demo.TOOL_MOVE_GRIPPER, "gripper"),
                (demo.TOOL_MOVE_TO_HOME, None),
            ],
        )
        code, out, _, _ = self.run_script(server, "demo", "--robot", "ghost")
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn("`ghost` is not a robot of this stack; the robots are alpha, charlie", out)

    def test_list_prints_every_robot_with_what_the_listing_reports(self):
        server = self.serve()
        code, out, err, _ = self.run_script(server, "list")
        self.assertEqual(code, demo.EXIT_OK, err)
        self.assertIn("alpha: model openarm_v2 on cn-lab", out)
        self.assertIn("arms left_arm, right_arm; grippers left_gripper, right_gripper", out)
        self.assertIn("motor_health: left_arm_inst, right_arm_inst, left_gripper_inst, right_gripper_inst", out)
        self.assertIn("alerts: left_arm_inst, right_arm_inst, left_gripper_inst, right_gripper_inst", out)
        self.assertIn("camera: wrist_left, wrist_right", out)
        self.assertIn("depth_camera: chest", out)
        self.assertIn("  tools " + ", ".join(ROBOTS[0]["tools"]), out)
        self.assertIn("  resources " + ", ".join(ROBOTS[0]["resources"]), out)
        self.assertIn("charlie: model ? on ?", out)
        self.assertIn("  resources charlie/wrist/camera.latest_frame, charlie/robot.limb_state", out)
        self.assertIn("note: identity: deadline exceeded", out)
        (call,) = server.calls("tools/call")
        self.assertEqual((call.params["name"], call.params["arguments"]), (demo.TOOL_LIST, {}))
        empty = self.serve(Scenario(robots=[]))
        code, out, _, _ = self.run_script(empty, "list")
        self.assertEqual(code, demo.EXIT_OK)
        self.assertIn("no robot is on the stack", out)

    def test_a_move_naming_a_robot_that_is_not_there_is_refused_naming_the_fleet(self):
        server = self.serve()
        code, _, err, _ = self.run_script(server, "move-to-ready", "--robot", "ghost")
        self.assertEqual(code, demo.EXIT_ENDPOINT)
        self.assertIn("`ghost` is not a robot of this stack; the robots are `alpha`, `charlie`", err)
        self.assertEqual(server.tasks, {})

    def test_the_demo_checks_the_whole_sequence_before_moving(self):
        alpha = {**ROBOTS[0], "tools": [demo.TOOL_MOVE_TO_READY, demo.TOOL_MOVE_GRIPPER]}
        server = self.serve(Scenario(robots=[alpha]))
        code, out, _, _ = self.run_script(server, "demo", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn("alpha lacks robot.move_to_home", out)
        self.assertIn(f"`uv run robot_control_demo.py --endpoint {server.url} tools`", out)
        self.assertEqual([call.params["name"] for call in server.calls("tools/call")], [demo.TOOL_LIST])

    def test_the_demo_stops_at_the_first_move_the_robot_did_not_do(self):
        refusal = refused("leader_streaming", "a leader streams left_gripper")
        server = self.serve(Scenario({demo.TOOL_MOVE_GRIPPER: [refusal]}))
        code, out, _, _ = self.run_script(server, "demo", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_NOT_DONE)
        self.assertIn("robot.move_gripper: refused (leader_streaming): a leader streams left_gripper", out)
        self.assertIn("demo stopped at step 2", out)
        self.assertEqual(
            [call.params["name"] for call in server.calls("tools/call")],
            [demo.TOOL_LIST, demo.TOOL_MOVE_TO_READY, demo.TOOL_MOVE_GRIPPER],
        )

    def test_a_refused_request_exits_2_with_the_endpoint_message(self):
        server = self.serve(Scenario(tools=[demo.TOOL_MOVE_GRIPPER]))
        code, _, err, _ = self.run_script(server, "move-to-ready", "--robot", ROBOT)
        self.assertEqual(code, demo.EXIT_ENDPOINT)
        self.assertIn("refused the request (-32602): `robot.move_to_ready` is not a tool of this exposure", err)
        self.assertEqual(server.tasks, {})

    def test_an_unreachable_endpoint_exits_2(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        url = f"http://127.0.0.1:{port}{ENDPOINT_PATH}"
        out, err = io.StringIO(), io.StringIO()
        code = demo.main(["--endpoint", url, "move-to-home", "--robot", ROBOT], out=out, err=err, sleep=lambda seconds: None)
        self.assertEqual(code, demo.EXIT_ENDPOINT)
        self.assertIn(f"cannot reach {url}", err.getvalue())


class ClientTests(StandInCase):
    def test_without_the_tasks_capability_the_move_runs_inside_the_call(self):
        server = self.serve()
        client = demo.McpClient(server.url, client_capabilities={})
        result = client.request("tools/call", {"name": demo.TOOL_MOVE_TO_READY, "arguments": {demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 1.0}})
        self.assertEqual(result, posture_done()["result"])
        self.assertEqual(server.tasks, {})

    def test_without_the_tasks_capability_a_goal_ending_without_a_result_is_a_tool_error(self):
        def provider_failure_result(summary, outcome, kind, message):
            return {
                "resultType": "complete",
                "content": [{"type": "text", "text": summary}],
                "structuredContent": {"outcome": outcome, "failure_kind": kind, "message": message},
                "isError": True,
            }

        cases = [
            (
                "refused",
                refused("leader_streaming", "a leader streams left_arm"),
                provider_failure_result(
                    "the provider refused the goal: leader_streaming: a leader streams left_arm",
                    "refused",
                    "leader_streaming",
                    "a leader streams left_arm",
                ),
            ),
            (
                "failed",
                failed("unreachable", "no plan reaches the pose"),
                provider_failure_result(
                    "the provider failed the goal: unreachable: no plan reaches the pose",
                    "failed",
                    "unreachable",
                    "no plan reaches the pose",
                ),
            ),
            (
                "failed without a failure kind",
                failed_without_kind("the provider abandoned the goal"),
                tool_error("the action failed: the provider abandoned the goal"),
            ),
            (
                "cancelled",
                cancelled(CANCELLED_BY_ITS_CALLER, POSTURE_RESULT),
                {
                    "resultType": "complete",
                    "content": [
                        {"type": "text", "text": f"the action was cancelled: {CANCELLED_BY_ITS_CALLER}"},
                        {"type": "text", "text": compact(POSTURE_RESULT)},
                    ],
                    "structuredContent": POSTURE_RESULT,
                    "isError": True,
                },
            ),
            (
                "never settled",
                working(),
                tool_error(
                    "the action failed: deadline exceeded: the goal did not reach a terminal state within 65000 ms"
                ),
            ),
        ]
        arguments = {demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 1.0}
        for label, end, expected in cases:
            with self.subTest(label):
                server = self.serve(Scenario({demo.TOOL_MOVE_TO_READY: [working(), end]}))
                client = demo.McpClient(server.url, client_capabilities={})
                result = client.request("tools/call", {"name": demo.TOOL_MOVE_TO_READY, "arguments": arguments})
                self.assertEqual(result, expected)
                self.assertEqual(server.tasks, {})

    def test_a_confirmation_gated_tool_without_the_tasks_capability_is_refused_naming_the_extension(self):
        steps = [confirmation_required(demo.TOOL_MOVE_TO_READY), working(), posture_done()]
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_READY: steps}))
        client = demo.McpClient(server.url, client_capabilities={})
        with self.assertRaises(demo.ProtocolError) as refused:
            client.request("tools/call", {"name": demo.TOOL_MOVE_TO_READY, "arguments": {demo.ROBOT_ARGUMENT: ROBOT, "duration_s": "soon"}})
        self.assertEqual(refused.exception.code, -32021)
        self.assertIn(f"`{demo.TOOL_MOVE_TO_READY}`", refused.exception.message)
        self.assertIn(demo.TASKS_EXTENSION, refused.exception.message)
        self.assertEqual(server.tasks, {})

    def test_an_unknown_tool_is_invalid_params_before_the_capability(self):
        server = self.serve()
        client = demo.McpClient(server.url, client_capabilities={})
        with self.assertRaises(demo.ProtocolError) as refused:
            client.request("tools/call", {"name": "robot.dance", "arguments": {}})
        self.assertEqual(refused.exception.code, -32602)
        self.assertIn("`robot.dance` is not a tool", refused.exception.message)

    def test_arguments_failing_the_schema_never_make_a_task(self):
        server = self.serve()
        client = demo.McpClient(server.url)
        with self.assertRaises(demo.ProtocolError) as refused:
            client.request(
                "tools/call", {"name": demo.TOOL_MOVE_GRIPPER, "arguments": {"gripper_name": "left_gripper"}}
            )
        self.assertEqual(refused.exception.code, -32602)
        self.assertIn("`opening` is required", refused.exception.message)
        self.assertEqual(server.tasks, {})

    def test_a_target_may_leave_out_its_timestamp_and_its_orientation_and_not_its_frame(self):
        server = self.serve()
        client = demo.McpClient(server.url)
        with self.assertRaises(demo.ProtocolError) as refused:
            client.request(
                "tools/call",
                {"name": demo.TOOL_MOVE_ARM, "arguments": {"arm_name": "left_arm", "target": {"position": [0.3, 0.2, 0.4]}}},
            )
        self.assertIn("`target.frame` is required", refused.exception.message)
        self.assertNotIn("target.timestamp", refused.exception.message)
        self.assertNotIn("target.orientation", refused.exception.message)

    def test_an_unknown_task_is_invalid_params(self):
        server = self.serve()
        client = demo.McpClient(server.url)
        for method in ("tasks/get", "tasks/cancel", "tasks/update"):
            with self.subTest(method=method), self.assertRaises(demo.ProtocolError) as refused:
                client.request(method, {"taskId": "nope"})
            self.assertEqual(refused.exception.code, -32602)

    def test_an_unknown_method_is_method_not_found(self):
        server = self.serve()
        with self.assertRaises(demo.ProtocolError) as refused:
            demo.McpClient(server.url).request("resources/list")
        self.assertEqual(refused.exception.code, -32601)

    def test_a_wrong_path_is_an_endpoint_error(self):
        server = self.serve()
        client = demo.McpClient(server.url.replace(ENDPOINT_PATH, "/mcp"))
        with self.assertRaises(demo.EndpointError) as refused:
            client.request("tools/list")
        self.assertIn("HTTP 404", str(refused.exception))


class WireTests(unittest.TestCase):
    def test_sse_events_yields_the_data_of_each_event(self):
        stream = [
            ": keep-alive",
            "",
            "id: 7",
            "retry: 3000",
            'data: {"a":',
            "data:1}",
            "",
            "",
            "event: message",
            "data: last",
        ]
        self.assertEqual(list(demo.sse_events(stream)), ['{"a":\n1}', "last"])

    def test_header_value_wraps_only_what_cannot_travel_bare(self):
        self.assertEqual(demo.header_value("robot.move_arm"), "robot.move_arm")
        self.assertEqual(demo.header_value("two words"), "two words")
        self.assertEqual(demo.header_value(""), "")
        wrapped = demo.header_value(" leading")
        self.assertTrue(wrapped.startswith(demo.BASE64_HEADER_PREFIX) and wrapped.endswith(demo.BASE64_HEADER_SUFFIX))
        self.assertEqual(decode_header_value(wrapped), " leading")
        self.assertEqual(decode_header_value(demo.header_value("café")), "café")
        self.assertEqual(decode_header_value(demo.header_value("=?base64?x?=")), "=?base64?x?=")


class OpeningTests(unittest.TestCase):
    def test_a_fraction_of_jaw_travel_is_an_opening(self):
        self.assertEqual(demo.opening_value("0"), 0.0)
        self.assertEqual(demo.opening_value("0.5"), 0.5)
        self.assertEqual(demo.opening_value("2"), 2.0)

    def test_a_word_names_an_end_of_the_jaw_travel(self):
        self.assertEqual(demo.opening_value("closed"), demo.GRIPPER_CLOSED)
        self.assertEqual(demo.opening_value("open"), demo.GRIPPER_OPEN)

    def test_text_that_is_neither_a_word_nor_a_number_is_refused(self):
        with self.assertRaisesRegex(argparse.ArgumentTypeError, "closed, open, not 'half'"):
            demo.opening_value("half")

    def test_a_number_that_is_not_finite_is_refused(self):
        for text in ("nan", "inf", "-inf"):
            with self.subTest(text=text), self.assertRaisesRegex(argparse.ArgumentTypeError, "finite"):
                demo.opening_value(text)


class StandInFidelityTests(StandInCase):
    """The request mistakes the real transport refuses, refused here the same
    way, so the tests above hold the script to the real endpoint's shape."""

    def setUp(self):
        self.server = self.serve()
        self.body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": proper_params()}).encode(
            "utf-8"
        )

    def test_a_proper_request_is_answered_over_an_event_stream(self):
        status, headers, body = raw_request(self.server.url, proper_headers("tools/list"), self.body)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/event-stream")
        self.assertTrue(body.startswith(b": keep-alive\n\ndata: "))

    def test_accept_must_name_both_media_types(self):
        for accept in ("application/json", "text/event-stream", "*/*"):
            headers = {**proper_headers("tools/list"), "Accept": accept}
            with self.subTest(accept=accept):
                status, _, body = raw_request(self.server.url, headers, self.body)
                self.assertEqual((status, body), (406, NOT_ACCEPTABLE.encode()))

    def test_the_body_must_be_json(self):
        headers = {**proper_headers("tools/list"), "Content-Type": "text/plain"}
        status, _, body = raw_request(self.server.url, headers, self.body)
        self.assertEqual((status, body), (415, UNSUPPORTED_MEDIA_TYPE.encode()))

    def test_only_post_is_allowed(self):
        for method in ("GET", "DELETE"):
            with self.subTest(method=method):
                status, headers, _ = raw_request(self.server.url, proper_headers("tools/list"), None, method=method)
                self.assertEqual((status, headers["Allow"]), (405, "POST"))

    def test_a_notification_is_accepted_and_ignored(self):
        body = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8")
        status, _, payload = raw_request(self.server.url, proper_headers("notifications/initialized"), body)
        self.assertEqual((status, payload), (202, b""))
        self.assertEqual(self.server.received, [])

    def test_the_standard_headers_are_required_under_2026_07_28(self):
        without_method = {
            name: value for name, value in proper_headers("tools/list").items() if name != demo.HEADER_METHOD
        }
        status, _, body = raw_request(self.server.url, without_method, self.body)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], {"code": -32020, "message": "missing required Mcp-Method header"})

        call = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": proper_params(name=demo.TOOL_MOVE_TO_HOME, arguments={demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 1}),
            }
        ).encode("utf-8")
        status, _, body = raw_request(self.server.url, proper_headers("tools/call"), call)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], -32020)
        self.assertIn("Mcp-Name", json.loads(body)["error"]["message"])
        self.assertEqual(self.server.tasks, {})

    def test_the_request_meta_is_required_under_2026_07_28(self):
        bare = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}}).encode("utf-8")
        status, _, body = raw_request(self.server.url, proper_headers("tools/list"), bare)
        self.assertEqual(status, 400)
        error = json.loads(body)["error"]
        self.assertEqual(error["code"], -32602)
        self.assertIn(demo.META_PROTOCOL_VERSION, error["message"])
        self.assertIn(demo.META_CLIENT_CAPABILITIES, error["message"])

    def test_the_meta_version_needs_the_matching_header(self):
        without_version = {
            name: value for name, value in proper_headers("tools/list").items() if name != demo.HEADER_PROTOCOL_VERSION
        }
        status, _, body = raw_request(self.server.url, without_version, self.body)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], -32020)
        mismatched = {**proper_headers("tools/list"), demo.HEADER_PROTOCOL_VERSION: "2025-11-25"}
        status, _, body = raw_request(self.server.url, mismatched, self.body)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], -32020)

    def test_a_missing_tasks_capability_answers_the_call_with_the_result(self):
        params = proper_params(name=demo.TOOL_MOVE_TO_HOME, arguments={demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 1})
        params["_meta"][demo.META_CLIENT_CAPABILITIES] = {}
        call = json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": params}).encode("utf-8")
        status, headers, body = raw_request(self.server.url, proper_headers("tools/call", demo.TOOL_MOVE_TO_HOME), call)
        self.assertEqual((status, headers["Content-Type"]), (200, "text/event-stream"))
        (event,) = demo.sse_events(body.decode("utf-8").splitlines())
        self.assertEqual(json.loads(event)["result"], posture_done()["result"])
        self.assertEqual(self.server.tasks, {})

    def test_a_confirmation_gated_tool_names_the_capability_in_the_error_data(self):
        steps = [confirmation_required(demo.TOOL_MOVE_TO_HOME), working(), posture_done()]
        server = self.serve(Scenario({demo.TOOL_MOVE_TO_HOME: steps}))
        params = proper_params(name=demo.TOOL_MOVE_TO_HOME, arguments={demo.ROBOT_ARGUMENT: ROBOT, "duration_s": 1})
        params["_meta"][demo.META_CLIENT_CAPABILITIES] = {}
        call = json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": params}).encode("utf-8")
        status, headers, body = raw_request(server.url, proper_headers("tools/call", demo.TOOL_MOVE_TO_HOME), call)
        self.assertEqual((status, headers["Content-Type"]), (400, "application/json"))
        error = json.loads(body)["error"]
        self.assertEqual(error["code"], -32021)
        self.assertEqual(error["data"], {"requiredCapabilities": {"extensions": {demo.TASKS_EXTENSION: {}}}})
        self.assertEqual(server.tasks, {})

    def test_an_unknown_method_is_404_json(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 5, "method": "prompts/list", "params": proper_params()}).encode(
            "utf-8"
        )
        status, headers, payload = raw_request(self.server.url, proper_headers("prompts/list"), body)
        self.assertEqual((status, headers["Content-Type"]), (404, "application/json"))
        self.assertEqual(json.loads(payload)["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
