# MCP Hub

A repository of Peppy **MCP exposures** (`peppy_schema: "mcp_exposure/v1"`).

An exposure selects members of the contracts in the [contracts hub](https://github.com/Peppy-bot/contracts-hub), or of the interfaces of the peppy daemon, and publishes them to [Model Context Protocol](https://modelcontextprotocol.io) clients: topics as resources, a camera topic also as a picture tool that answers with its latest frame as an image, services as tools, and actions as tools that run their goal as an MCP task for a client that declares the tasks extension and inside the call for any other. Each member gets a stable public name, prose written for a model to read, and operational policies (freshness, update rate, deadlines, result size, confirmation). Anything the document does not name is not reachable through the endpoint.

The document is the whole artifact. A launcher lists exposures under `source: { exposures: ["<name>:<tag>", ...] }`, binds each contract target to a running implementer of its contract through `links`, gives each daemon target its scope through `daemon_scopes` (see [Contract targets and daemon targets](#contract-targets-and-daemon-targets)), and the server built into `peppy` serves them: one process per deployment, each exposure at `http://127.0.0.1:<port>/<name>/<tag>/mcp`. The [launchers hub](https://github.com/Peppy-bot/launchers-hub) deploys `robot_control:v1` in `mcp/fragments/robot_control.json5`, one server for the stack that every robot is listed on with its moves, `framework_controls:v1` in `mcp/fragments/framework_controls.json5`, `workflow_controls:v1` in `mcp/fragments/workflow_control.json5`, and `task_controls:v1` in `mcp/fragments/task_control.json5`. See the [MCP exposure guide](https://docs.peppy.bot/advanced_guides/mcp/) for the document format and the [launch files guide](https://docs.peppy.bot/guides/launch_files/) for the deployment.

`peppy` configures this repository by default, so a launcher on any machine can list what it publishes.

## Repository structure

Exposures are grouped by what they publish:

```text
robot/        every robot of the stack on one endpoint, each call naming its robot: who it is, its posture, arm and gripper moves as action-backed tools, its mobile base's moves, its limb state and its base's odometry, the health and alerts of its motor-bearing components, its cameras and their depth as resources and tools, where its design lets it work, its motion planner and its navigator, with the navigator's maps of rooms and its base's place in them, its brain and its recorder, with a Python client
recording/    a camera plus an episode recorder whose confirmation-gated recording needs the tasks extension
simulation/   the simulated world's scene, its objects' controls, lighting, daylight and weather, materials, views, clock, the stand of a robot at a work surface and where a robot can work in it, the rate of its robots' sensor streams, and its worlds: the live world as a world document, the check and the apply of one, a workflow run in one, and the judges that check it, as one document; a simulation launch option only
framework/    the peppy framework's stack of nodes: the robots a client adds to the stack and removes from it, the fleet of the stack and its halt, through two interfaces of the peppy daemon, as one document
workflow/     the workflows of the stack: the robots a workflow can bind, its check, its runs with their confirmations, suspensions, resumes, jumps to a stage and aborts, and the state and the journal of each run, as one document
task/         the tasks of the stack given in words: the run of a task on one robot with its progress, the tasks and their state, and the stop of one, as one document
```

The exposures of `robot/`, `simulation/`, `framework/`, `workflow/` and `task/` are five families, grouped by where a
call goes. A simulation stack publishes one endpoint per family, so the user and the model can
always tell where a call goes:

| Family | Document | A call goes to | On the physical robots |
| --- | --- | --- | --- |
| `robot/` | [`robot/robot_control.json5`](robot/robot_control.json5) (`robot_control:v1`) | the robot itself: every robot of the stack by name, who it is, its moves and the stop that ends them, its limb state, its cameras with their controls, where it carries its sensors and where each of its frames stands, where its design lets it work, its motion planner and its navigator, with the navigator's maps of rooms and its base's place in them, its brain and its recorder, and the record of the calls that changed a robot's state | the same |
| `simulation/` | [`simulation/simulation.json5`](simulation/simulation.json5) (`simulation:v1`) | the simulated world: the scene and what stands in it, the landmarks and the state of an object, the controls of its objects, its light sources, its materials, a picture of it from any viewpoint and what a region of such a picture shows in it, its clock, the stand of a robot at a work surface and where a robot can work in it, the rate of its robots' sensor streams and the holds that keep a sensor at its own rate, its worlds with their apply, the workflow runs in them and the judges that check them, and the record of the calls that changed it | absent |
| `framework/` | [`framework/framework_controls.json5`](framework/framework_controls.json5) (`framework_controls:v1`) | the peppy framework: the stack of nodes that runs the robots, the robots a client adds to it and removes from it, the fleet of the stack, the halt of the stack and its clearance, and the record of the calls that changed the stack or its halt | the same functions; the launcher's scope decides what a client may change |
| `workflow/` | [`workflow/workflow_controls.json5`](workflow/workflow_controls.json5) (`workflow_controls:v1`) | the workflow director: the robots a workflow can bind, the check of a workflow, its runs with their confirmations, suspensions, resumes, jumps to a stage and aborts, the state and the journal of each run, and the record of the calls that changed a run | the same |
| `task/` | [`task/task_controls.json5`](task/task_controls.json5) (`task_controls:v1`) | the task director: the run of a task given in words on one robot, with its progress, the tasks and their state, the stop of one, and the record of the calls that started or stopped a task | the same |

A document is one catalog, one `instructions` block and one endpoint, so a family is a document. A model reads five preambles: the robots' says it is the robots' own surface and names no other endpoint, the simulated world's says it sets the world up and is never a way to complete a task, the framework's says it controls the stack of nodes, not the world and not the motion of a robot, and that a halt is not a motion, the workflows' says it runs workflows on the robots, not the world, and moves a robot only through a run, and the tasks' says it runs tasks given in words on the robots, not the world, and moves a robot only through a task. The bare launch of `simulation_mcp`, the simulation launcher of the launchers hub, publishes the five endpoints:

- the robots', `http://127.0.0.1:8900/robot_control/v1/mcp`;
- the simulated world's, `http://127.0.0.1:8902/simulation/v1/mcp`;
- the framework's, `http://127.0.0.1:8903/framework_controls/v1/mcp`;
- the workflows', `http://127.0.0.1:8904/workflow_controls/v1/mcp`, beside the workflow director;
- the tasks', `http://127.0.0.1:8905/task_controls/v1/mcp`, beside the task director.

`--with world_control=none` leaves the simulated world's out. The workflows' endpoint runs beside the workflow director in every launch of `simulation_mcp`, on the one option of its `workflow_control` axis. `physical` deploys the same option, which `--with workflow_control=none` switches off, and `--with workflow_control` turns it on in `so101_simulation`. The tasks' endpoint runs beside the task director in every launch of `simulation_mcp`, on the one option of its `task_control` axis.

A client that moves to the physical robots drops its `simulation` entry and keeps its `framework_controls` entry: each launcher of the launchers hub that serves the robots' endpoint deploys the framework's endpoint beside it, so a client can halt every stack. The launcher of the physical robots leaves the `stack` target vacant, so there the endpoint serves the `fleet` tools alone.

The robots' document declares itself a per-robot surface (`robots: { list, describe }`): every
target is a set the stack's robots fill, the routing argument is `robot`, which every tool but the
listing one takes, and resources are published per robot. A join adds its robot to the running
server and a removal takes it out. The exposure, its client script, and its tests have their own
guide: [`robot/README.md`](robot/README.md).

## Contract targets and daemon targets

A target names exactly one source, `contract` or `daemon`:

- A contract target names a contract of the contracts hub by `name` and `tag`, and can pin the
  contract bytes with `sha256`. A node implements the contract. The launcher binds the target to a
  running node: with `links` on a fixed surface, and with the `add_links` of each robot copy on a
  per-robot surface.
- A daemon target names an interface that is compiled into peppy, by `name` and `tag`, with no
  `sha256`. The peppy daemon that started the server serves the interface, and no node implements
  it. peppy serves one tag of each interface, the tag of its release, so a document that names an
  interface goes with the peppy release that serves that tag. A daemon target sits on a fixed
  surface: a document with a daemon target declares no `robots`.

The launcher scopes each daemon target. The instance that serves the target gives the scope under `daemon_scopes`, keyed by the target name, or an adjustment of the launcher gives it with `set_daemon_scopes`. A scope belongs to the stack, so the adjustments of a robot copy give none. The scope limits what a client may change, and the server narrows the published schemas with it. A launch refuses a daemon target with no scope, and a scope that does not parse into the type of its interface. A launcher leaves a daemon target unserved with the vacant scope `{ vacant: "<why>" }`, which needs a reason: the server then serves no tool of that target.

The members, the public names, the descriptions and every policy field are the same for the two
kinds of target. A `framework/` document names daemon targets only, and only a `framework/`
document names a daemon target: a `robot/`, `simulation/`, `workflow/`, `task/` or `recording/` document names
contract targets only. [`test_exposure_families.py`](test_exposure_families.py) fails the pull request that
breaks this rule, and names each target of the wrong kind.

## Adding an exposure

Create a `.json5` file under the directory of its family. A `robot/`, `simulation/` or
`recording/` document names contract targets:

```json5
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "<exposure_name>", tag: "<tag>" },
  server: { title: "<what a client sees>", instructions: "<prose for the model>" },
  targets: {
    "<logical_target>": {
      contract: { name: "<contract_name>", tag: "<tag>" }, // sha256 optional: pins the contract bytes
      topics:   [ /* member, resource, description, freshness, update, ... */ ],
      services: [ /* member, tool, description, operation, deadline_ms, ... */ ],
      actions:  [ /* member, tool, description, operation, deadline_ms or progress_timeout_ms, ... */ ],
    },
  },
}
```

A `framework/` document names daemon targets, and declares no `robots`:

```json5
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "<exposure_name>", tag: "<tag>" },
  server: {
    title: "<what a client sees> (peppy framework)",
    instructions: "<the opening sentence of the framework family> <prose for the model>",
  },
  targets: {
    "<logical_target>": {
      daemon: { name: "<interface_name>", tag: "<tag>" }, // no sha256: the interface is compiled into peppy
      services: [ /* member, tool, description, operation, deadline_ms, ... */ ],
      actions:  [ /* member, tool, description, operation, deadline_ms or progress_timeout_ms, ... */ ],
    },
  },
}
```

This repository publishes what `peppy_repository.json5` says it publishes, and nothing else. An
exposure that is not listed there is invisible to peppy, so after adding, moving, or renaming one,
run:

```sh
peppy repo index .
```

Commit the updated `peppy_repository.json5` alongside your change. Before pushing, check the
document against the contracts it references and read what an endpoint for it advertises:

```sh
peppy repo refresh                                      # caches the contracts hub
peppy repo index . --check --validate-mcp-exposures     # the index, then every exposure against its contracts
peppy mcp catalog <exposure_name>:<tag>                 # the derived catalog: resources, tools, tasks, picture tools, schemas
```

Generation refuses, naming both files, if your change claims a `name:tag` another one already
publishes. Rename yours: within one repository, a `name:tag` is claimed by exactly one file.

### Writing tool texts

A model reads what peppy publishes of an exposure:

- the server `title` and `instructions`;
- the name and `description` of each tool and of each resource;
- the input and output schemas of each tool, which peppy derives from the contract or from the
  daemon interface. The input schema carries the document's `restrict` bounds as its minimum and
  maximum, and the launcher's scope narrows the schemas of a daemon target. The input of
  `stack.join` takes only the robot options of the scope and the features of these options, and a
  machine by the rule of a core node name alone: it never lists the machines, because they change
  while the endpoint runs;
- the answers of the tools. The answer of `stack.list` carries the line that the launcher's scope
  gives each robot option and each of its features.

The comments of the document, of its contracts and of its daemon interfaces do not reach the model.

Each fact lives in one text. A rule that several tools of one endpoint share lives in the
endpoint's `instructions`. Examples are the units, the frames and the placement rule of the
simulated world, and what a feature and a machine are on the framework's endpoint. What one tool
does, and what follows its call, lives in that tool's `description`. Another text names the tool
or the rule, and does not say it again.

A setter is an entry of a target's `services` or `actions` whose `operation` is not `read_only`.
The description of a covered setter says four things, in this order:

1. what the call changes;
2. what holds after the call, in a sentence that begins with `After the call,`;
3. what the call refuses, with the name of the shared rule of the `instructions` that refuses it;
4. what the call does not check, where a model can think that it does.

A text states a physical fact only when a test of the code behind the tool pins it.

[`test_setter_descriptions.py`](test_setter_descriptions.py) fails the pull request in which the description of a covered setter has no sentence that begins with `After the call,`. The capital letter and the comma are part of the rule. The words must begin a sentence: "the effective value after the call" inside a sentence does not count. The covered targets are the ones in its `COVERED_TARGETS`: every target of `simulation/simulation.json5`, the `postures`, `limb_motion`, `robot_stop`, `base_motion`, `planner`, `navigator`, `room_map` and `brain_model` targets of `robot/robot_control.json5`, and the `stack` and `fleet` targets of `framework/framework_controls.json5`. Its `UNCOVERED_TARGETS` names every other target of every exposure document, each with the reason. The test fails for a target that neither list names, and for a setter of a covered target that its `COVERED_SETTERS` does not name. So a target or a setter joins the rule, or stays out of it, only when its author says so. The test checks that the sentence is there, not that it is true.

A tool whose request takes a point, a pose or a velocity takes it as a record that names its `frame`
and its `timestamp`. The endpoint's `instructions` state what the two mean, and how a call that the
provider cannot place ends, in a sentence that begins with `Frame rule:`. The description of each
such tool names `frame` and `timestamp` and the frame rule, a setter and a read alike. A call leaves
the timestamp out for the latest time: the `instructions` say that a call may leave timestamp out,
and no description of such a tool spells the time 0, as `1970-01-01` or as "time 0" or "timestamp
0". The same test fails the pull request in which a tool of its `STAMPED_TOOLS` breaks this, and a
document that holds such a tool and no frame rule. A tool joins `STAMPED_TOOLS` when its contract
member's request holds a frame and a time that the frame rule places, which `peppy mcp catalog`
shows in the tool's input schema: a record with `frame` and `timestamp`, or the two frames and the
two times of `robot.lookup_transform`.

The tests read the structure of the documents with [`exposure_json5.py`](exposure_json5.py), a
json5 reader that uses the Python standard library alone. The workflow installs pytest and nothing
else. The reader refuses each form that serde_json5, the json5 reader of peppy, refuses. It also
refuses some forms that the documents do not use:

- a hexadecimal number, Infinity and NaN;
- a `\u` or `\x` escape;
- a string continued on the next line.

So a document that it cannot read fails its test.

## Simulation contracts

An exposure is the one surface a model drives on the real robot and in simulation alike: the same
tools and resources, whatever the launcher binds behind its targets. The contracts hub's
`simulation/` category holds two kinds of contract, and this repository treats them differently.

### Ground truth and the internal camera channel, never published

A contract that reports what only a simulation can know has no real-world implementer, so a
target on it would exist only in simulation and split the two surfaces. Simulation ground truth
therefore stays inside the peppy framework, where harness tests, recorders and the evaluation of
simulated behaviour read it, and never reaches an endpoint. That is `object_state` (the pose and
velocities of every spawned object, streamed and answered on demand from the same snapshot),
`contact_state` (every contact the physics resolves, from both sides, with its normal force) and
`sensor_readout` (the reading of every sensor the simulated model declares). `sim_camera_control`
is refused the same way: it is the internal channel through which a rendered camera's relay
forwards the controls it receives to the engine, a relay drives it on a model's behalf, and the
relay's own `rgb_camera` / `rgbd_camera` surface is what an exposure publishes.
[`test_no_simulation_ground_truth.py`](test_no_simulation_ground_truth.py) reads every
`mcp_exposure/v1` document in the checkout and fails the pull request that targets such a
contract; extend its `GROUND_TRUTH_CONTRACTS` or `INTERNAL_CONTRACTS` when the contracts hub gains
another.

### What only a simulation gives, published under a wording rule

`scene_manipulation` (assets, the loading of a scene or of a template at a seed, the objects standing in the scene and their poses, the
landmarks and the state of one object, the robots and their bases), `object_controls` (what an
object lets a caller set, a desk's height), `scene_lighting` (the lamps and the environment map),
`scene_daylight` (the date, the hour, the clock rate and the weather that the sun, the moon and the
sky light it with) and `scene_materials` edit the simulated world, `scene_view` pictures it from any viewpoint, finds in it what a region of such a
picture shows, and shows the catalogue's preview of an asset and the turntable model of a robot model, `simulation_clock` holds its time (the
time now, a pause, a step), `scene_workspace` stands a robot at one side of a work surface of an
object by its stance, measures where a robot can work in it (the surfaces its arms reach and its perception
camera sees, whether given objects are workable where they stand, and where the items of a task fit
on one surface) and names the places of the task, `sim_sensor_streams` sets the rate at which it
renders the cameras of each robot's rig (1 Hz until a client application holds them, their own rate
while it does), `world_applier` applies its worlds, resets it to the world it started with, expands
its world patterns, runs workflow runs in them and judges them, and `sweep_runner` runs one
workflow revision in many worlds of its world patterns. None has a physical counterpart. A model
legitimately drives the first nine to set the world up and check it, a client application holds the sensors that it shows or records, the
application that saves and rebuilds worlds calls `world_applier`, and a test engineer who validates a
workflow calls `sweep_runner`. A robot's own answer to where it can work, from its
design alone, is the robots' `workspace` target, and a robot's task finds its items through the
robot's own perception. Exposures on them live under `simulation/`: today one document,
[`simulation/simulation.json5`](simulation/simulation.json5), holding the eleven contracts as its
`scene`, `controls`, `lighting`, `daylight`, `materials`, `view`, `clock`, `workspace`,
`sensor_streams`, `world` and `sweep` targets. Only a simulation launch option serves it: the `world_control`
axis of the [launchers hub](https://github.com/Peppy-bot/launchers-hub)'s `simulation_mcp` launcher,
deployed by the file, at `http://127.0.0.1:8902/simulation/v1/mcp`, a process of its own beside the
robots' endpoint `http://127.0.0.1:8900/robot_control/v1/mcp`. It binds the simulation alone, so it
needs nothing from a robot copy and outlives it. Waldo is the one simulation implementing the
controls, lighting, daylight, materials, view, clock, workspace and sensor streams contracts, and
the simulation world contract that the applier of worlds builds on, so the launcher requires it
beside that option. No real-robot fragment lists the document.

`scene.get_object`, the `get_object` service of `scene_manipulation`, gives one object at one
instant: its landmarks in the world frame and its state, such as whether it broke, where its
contents went, how far they cooked, whether it is crushed and how hot it and its heaters are. The
state is a fact of the simulation, as a position is. So it reaches an endpoint through
`scene_manipulation`, a contract that only a simulation gives, and never through `object_state`,
which is ground truth. It has two uses. In phase 1 of the studio chat, the world setup, it lets
the agent check an event that the user asks for in the world, such as a drop or a heating. It lets
the eval judge of the studio chat, an MCP client as the agent is, read the result of a scenario. A
robot task never reads it: phase 2 of the studio chat, the robot actions, offers no tool that
gives it, and the view of phase 2 holds no answer that gave it.

The cameras are not simulation-only. The rig the simulation renders publishes
`rgb_camera:v1` and `rgbd_camera:v1`, the contracts the physical `uvc_camera_linux` and `zed_camera`
nodes implement, at the viewpoints of the physical rig, and reading a wrist frame is what a model
does on hardware. They are targets of the robots' document, so a model never depends on the
simulated world's endpoint to see. `camera_profile:v1` and `camera_geometry:v1`, which the
rendered relays implement and the physical camera nodes do not yet, are targets of that document
too: a robot fills them where its cameras implement them, the listing names their tools in that
robot's `tools` and the cameras that fill them under `members`, and a call for a camera that does
not is refused.

A model reading one of these endpoints must never mistake it for a real-robot surface, so every
document under `simulation/` says what it is, and the same test enforces the wording:

- the server `title` ends with `(simulation only)`;
- the server `instructions` open with the exact sentence
  `This endpoint configures a simulated world. It has no effect on and no counterpart in the physical robot.`;
- every `description` of every topic, service and action contains the word `simulation` or
  `simulated` (a whole word, any case).

The test also fails an exposure that targets `scene_manipulation`, `object_controls`,
`scene_lighting`, `scene_daylight`, `scene_materials`, `scene_view`, `simulation_clock`,
`scene_workspace`, `sim_sensor_streams`, `world_applier` or `sweep_runner` from any other directory
(its `SIMULATION_ONLY_CONTRACTS`). A pull
request that adds a `simulation/` document without the suffix, the opening sentence, or the word
in one of its descriptions fails, naming the part that is missing.

## The workflows

[`workflow/workflow_controls.json5`](workflow/workflow_controls.json5) (`workflow_controls:v1`) is the document of the `workflow/` family. Its target `director` names the contract `workflow_director:v1`, which the node `workflow_director` implements:

| Tool | Contract member | Policy |
| --- | --- | --- |
| `workflow.robots` | `robots` | read only, 10 s |
| `workflow.check` | `check` | read only, 30 s |
| `workflow.runs` | `runs` | read only, 5 s |
| `workflow.status` | `status` | read only, 5 s |
| `workflow.journal` | `journal` | read only, 10 s |
| `workflow.confirm` | `confirm` | mutating, 5 s |
| `workflow.suspend` | `suspend` | mutating, 5 s |
| `workflow.judge_checks` | `judge_checks` | mutating, 5 s |
| `workflow.judge_ending` | `judge_ending` | mutating, 5 s |
| `workflow.run` | `run` | task, 20 s progress window |
| `workflow.resume` | `resume` | task, 20 s progress window |
| `workflow.jump_to_stage` | `jump_to_stage` | task, 20 s progress window |
| `workflow.abort` | `abort` | task, 20 s progress window |
| `workflow.trial` | `trial` | task, 20 s progress window |
| `workflow.next_run` | `next_run` | task, 20 s progress window |

A run and a trial report progress at each of their events and at least every 5 s, so a window of 20 s is four missed reports. The document selects every member of the contract but `replay`, which reads a journal for a program, `locations`, which teaches the skills of a robot, `forget_robot`, which an operator calls after a change of the body of a robot, and the topic `run_events`, whose events the progress of `workflow.run`, `workflow.resume`, `workflow.jump_to_stage` and `workflow.abort` gives. Every document under `workflow/` says what it is, and [`test_exposure_families.py`](test_exposure_families.py) enforces the wording:

- the server `title` ends with `(workflow runs)`;
- the server `instructions` open with the exact sentence
  `This endpoint runs workflows on the robots, not the world, and moves a robot only through a run.`;
- every `description` contains the word `workflow` or `workflows` (a whole word, any case).

## The tasks

[`task/task_controls.json5`](task/task_controls.json5) (`task_controls:v1`) is the document of the `task/` family. Its target `director` names the contract `task_director:v1`, which the node `task_director` implements:

| Tool | Contract member | Policy |
| --- | --- | --- |
| `task.tasks` | `tasks` | read only, 5 s |
| `task.status` | `status` | read only, 5 s |
| `task.stop` | `stop` | mutating, 60 s |
| `task.run` | `run` | task, 20 s progress window |

`task.run` runs one task given in words on one robot, under a closed lease of the robot that the director takes for the task, and reports progress at each of its events and at least every 5 s, so a window of 20 s is four missed reports. A cancel of the call, a lost connection and `task.stop` end the task as cancelled: the robot stops and the director releases its lease. `task.recent_calls` is the endpoint's call record: the calls that started or stopped a task. Every document under `task/` says what it is, and [`test_exposure_families.py`](test_exposure_families.py) enforces the wording:

- the server `title` ends with `(task runs)`;
- the server `instructions` open with the exact sentence
  `This endpoint runs tasks given in words on the robots, not the world, and moves a robot only through a task.`;
- every `description` contains the word `task` or `tasks` (a whole word, any case).

## The framework's stack

[`framework/framework_controls.json5`](framework/framework_controls.json5) (`framework_controls:v1`) is the document of the `framework/` family. Its target `stack` names the daemon interface `robot_membership:v1`, and its tools add robots to the stack and remove them. Its target `fleet` names the daemon interface `robot_leases:v1`, and its tools report the fleet of the stack, halt the stack and clear the halt:

| Tool | Interface member | Policy |
| --- | --- | --- |
| `stack.list` | `robot_membership:v1` `list` | read only, 5 s |
| `stack.join` | `robot_membership:v1` `join` | task, 660 s progress window |
| `stack.remove` | `robot_membership:v1` `remove` | task, 660 s progress window |
| `fleet.list` | `robot_leases:v1` `list` | read only, 5 s |
| `fleet.halt` | `robot_leases:v1` `halt` | mutating, 5 s |
| `fleet.clear_halt` | `robot_leases:v1` `clear_halt` | mutating, 5 s |

The server serves the `fleet` tools of the members that the scope of the `fleet` target gives: a launcher that leaves `clear_halt` out of the scope serves no `fleet.clear_halt`, and the halt is cleared with `peppy fleet clear-halt` on the command line.

`stack.list` reports the robot options that a client can add, with the model, the description, the features and the kind (`simulated` or `physical`) of each, the machines of the stack, the robots of these options on the stack, whether the software of each runs, the launcher of the stack, `max_copies`, the most robots of these options that the stack holds, and `change`, the addition or removal of one of these robots that runs now, from any client. A robot that is being added is in the robots of the stack only once its addition has succeeded. `stack.join` adds a robot of an option under a name, and `stack.remove` removes one, as `peppy stack remove NAME` does. A cancel of a call stops the change of the stack at the step it reached, and the stack ends the change as a failure at that step ends it. A call that closes, by a lost connection too, is cancelled, and a task outlives its connection. The endpoint cancels a change that sends no progress for one progress window, 660 s, and the call or the task fails. `stack.list` reports the change under `change` until it ends. A lease of another client refuses `stack.join` under the name of the robot that it leases, and `stack.remove` of that robot, with the failure kind `leased`. `stack.recent_calls` is the endpoint's call record: the calls that change the stack or its halt, `fleet.halt` and `fleet.clear_halt` included.

`fleet.list` reports the fleet listing: the launcher of the stack, whether the stack is halted, each robot with its kind, its clock, whether its software runs, its robot commander, its instances and their contracts, and each lease. `fleet.halt` halts the stack, with no wait for the clients: the daemon ends every lease, the transferred ones too, with no give-back, and writes the halt to disk. Until the halt is cleared, with `fleet.clear_halt` or `peppy fleet clear-halt`, the daemon refuses every lease and every move check of a call of a member that moves a robot. Each lease holder, each MCP server and `peppy node call` cancel each goal that they sent on such a member, and send no new command. A member that only stops a motion always goes through. The halt does not reach the robot commanders, the hand teleoperation or the setup calls of the simulation. `fleet.clear_halt` starts nothing again. A second halt, and a clear without a halt, succeed and change nothing. The halt stays after a restart of the daemon. A halt is not a motion, so the framework family rule holds: the endpoint controls the stack of nodes, not the world and not the motion of a robot. The leases and the halt are not a safety function: the emergency stop of the robots stays in their certified layers. The document selects `list`, `halt` and `clear_halt` of `robot_leases:v1` alone: the other members, the contract documents, the leases, the move check and the changes of the fleet, are for programs. [`test_exposure_families.py`](test_exposure_families.py) fails a document that selects another member of `robot_leases:v1`.

A feature is a choice that the launcher's scope offers on a robot option: it selects one option of
one own axis of the robot option, that option brings at least one node, and the scope gives the
feature a name and one line for the model. A robot holds a feature only when it is added with it,
so a robot with no feature is the robot of its option's launcher entry. A machine is a peppy
daemon, by its core node name: the name that `--core-node-name` sets or that the daemon generates.
A `core_node` link of a launcher file never reaches the model. A robot runs on one machine, and
each of its features runs on the robot's machine or on another one. `stack.list` gives
`this_core_node`, the machine of this stack, and `core_nodes`, this machine and the live daemons of
the same workspace or project, which it reads on every call.

Each robot that `stack.list` lists has the fields of a `stack.join` input: `name`, `option`,
`core_node`, the robot's machine, and `features`, each `{feature, core_node}`. `stack.join` adds a
robot as `peppy stack join OPTION:NAME@CORE_NODE` does with one `--with AXIS=OPTION@CORE_NODE` word
for each feature, the axis and the option that the scope gives the feature. So a listed robot that
`stack.join` added is its own recipe: its fields make the same robot on the same machines. The
listing of a robot that the command line added shows its features only, not the other words of its
join.

The launcher's scope of the `stack` target gives the options, their descriptions, their features and `max_copies`, so the document names no robot model, no option and no feature. The scope of the `fleet` target names the members that its client may call. The robots' endpoint drives a robot that `stack.join` adds, under its name. A simulated robot stands in the simulated world when `stack.join` completes, and `workspace.stand_at` on the simulated world's endpoint then stands it at a work surface.

The launchers hub serves the document through the `robot_control` option of each launcher with robots, at `http://127.0.0.1:8903/framework_controls/v1/mcp`, beside the robots' endpoint, so a client can halt every stack that serves the robots' endpoint. Its `simulation_mcp` launcher scopes the `stack` target with its robot options, under every simulation engine, and `--with robot_control=none` switches off both endpoints there. Its other launchers give the `stack` target the vacant scope: their robots join from the command line, so their endpoint serves the `fleet` tools alone.

A model reading this endpoint must never mistake it for the robots' or the simulated world's, so
every document under `framework/` says what it is, and
[`test_exposure_families.py`](test_exposure_families.py) enforces the wording:

- the server `title` ends with `(peppy framework)`;
- the server `instructions` open with the exact sentence
  `This endpoint controls the peppy framework that runs the robots: the stack of nodes, not the world and not the motion of a robot.`;
- every `description` of every topic, service and action contains the word `stack` (a whole word,
  any case).

A pull request that adds a `framework/` document without the suffix, the opening sentence, or the
word in one of its descriptions fails, naming the part that is missing. The wording of the two
families is defined once, as `SIMULATION` and `FRAMEWORK` in
[`exposure_families.py`](exposure_families.py).

## No robot model in a world or in the framework

A simulated world never names a robot model and never depends on one: a scene, its objects and
their work surfaces say nothing of which robots can work there. `workspace.stand_at` stands any
robot at one side of a work surface by its stance (a standing robot on the line out of the centre
of the side's edge, facing it, a mounted robot clamped on the edge of the top at the centre of the
side), and `workspace.describe` and `workspace.check` measure whether that
robot can work it. So the texts of a `simulation/` document describe worlds without models and
robots in general terms, by their stance. The texts of a `framework/` document name no robot model
either: the launcher's scope names the robots that a stack can add, with a description of each, so
one document serves every launcher. Nor do the texts of a `workflow/` document: a workflow names
roles and their contracts, never a robot. Nor do the texts of a `task/` document: a task names its robot
by the name the stack gives it.
[`test_no_robot_models_in_model_free_families.py`](test_no_robot_models_in_model_free_families.py)
fails a `simulation/`, `framework/`, `workflow/` or `task/` document whose title, instructions or any
description names a robot model, by its id or its label, whatever the case, or a field that lists robots
(`workable_by`). mcp-hub does not read the simulation's catalogue, so the test holds the ids and
the labels of the robot models the hubs simulate (its one `ROBOT_MODELS` list): the change that
brings a new model into the simulation's catalogue adds it there.

## The robots' endpoint names no other endpoint

A client can read the robots' endpoint alone: a client of the physical robots, where no simulated
world's endpoint runs, or a client that drives the robots for one task and is given no other
endpoint. Such a client cannot call a tool of another endpoint, and a text that names one tells it
of a world it does not have. So the texts of a `robot/` document name no other endpoint and no tool
of one. A fact that joins the robots' endpoint to another lives in the texts of the other endpoint:
the simulated world's instructions say that a robot's name there is its name on the robots'
endpoint, how its world frame maps to the robot frame, and that it never completes a task.
[`test_robot_endpoint_names_no_other_endpoint.py`](test_robot_endpoint_names_no_other_endpoint.py)
fails a `robot/` document whose title, instructions or any description names a tool of a
`simulation/`, `framework/`, `workflow/` or `task/` document of the checkout, or says "endpoint" other than as "this
endpoint" or "this one endpoint", whatever the case.

## Continuous integration

The `check-index` job of the [Tests workflow](.github/workflows/tests.yml) runs on every pull
request with the peppy and the sibling hub commits that the shared `hub-ci-peppy` action of the
peppy repository resolves: a sibling hub is pinned at its branch named like the pull request's head
branch where it has one, and at its `main` otherwise. It starts an isolated daemon, caches the
contract repositories, and runs `peppy repo index . --check --validate-mcp-exposures`, so an
exposure selecting a member that its contract or its daemon interface does not declare, breaking a
policy rule, pinning bytes the contracts hub no longer serves, or naming a daemon interface or a
tag of it that the peppy build does not serve fails the pull request that causes it. It also
refuses artifacts derived from an exposure (a `*_mcp/` directory or a `*.bundle.json` file): the
server is built into peppy and the catalog is derived on demand, so only the documents belong here.

The same workflow's `python-tests` job runs `pytest` from the repository root with no path and no
pattern: it collects every `test_*.py` and `*_test.py` under the checkout (`pytest.ini` lets it into
dot-directories such as `.github`), so a test added anywhere in the repository runs without the
workflow naming it.
