# Every robot over MCP

`robot_control.json5` (manifest `robot_control:v1`) is the robots' own surface: one endpoint for
every robot of the stack, whatever its model, the same document served on the physical robots and
on their simulated twins, so everything a model does through it transfers between them. Every
target is a set the stack's robots fill. Every robot-specific call names its robot, so one
URL serves one robot or ten and stays the same after a join.

A model starts with the listing:

| Tool         | Policy         |
| ------------ | -------------- |
| `robot.list` | read only, 2 s |

It lists every robot present. Each entry carries `robot`, the name each robot-specific tool takes;
`tools`, the tools that robot answers;
`resources`, the resources it publishes, each read at `peppy://resource/<name>`; `members`, its
camera names under `camera` (color) and `depth_camera` (carrying depth), and its motor-bearing
components under `motor_health` and `alerts`; `identity`, its model and the machine hosting it;
`limbs`, its arm and gripper names with the joints behind each arm (null on a robot with no arms);
`capabilities`, its physical locomotion, arm, and sensor capabilities (null when not reported);
`base`, its mobile base limits and footprint (null on a robot without a mobile base); and
`notes`, anything that could not be read for it. A call naming a robot that is not there, a tool
it does not answer, or a camera it does not have is refused, and the refusal names what is there.

`tools/list` describes the whole catalog. Recommend a tool for a robot only when its name
appears under `tools` for that robot in `robot.list`. Check again after a join or removal.
The endpoint serves `robot.list` and `robot.recent_calls` even on an empty stack.

The robot's identity, guide, moves and state:

| Tool or resource            | Contract member                     | Policy                          |
| --------------------------- | ----------------------------------- | ------------------------------- |
| `robot.get_identity`        | `robot_identity:v1` `get_identity`  | read only, 2 s                  |
| `robot.get_capabilities`    | `robot_capabilities:v1` `get_capabilities` | read only, 2 s           |
| `robot.get_guide`           | `robot_guide:v1` `get_guide`        | read only, 2 s                  |
| `robot.get_limb_names`      | `limb_state:v1` `get_limb_names`    | read only, 2 s                  |
| `robot.move_to_ready`       | `postures:v1` `move_to_ready`       | task, 65 s                      |
| `robot.move_to_home`        | `postures:v1` `move_to_home`        | task, 75 s: the close of the grippers, at most 10 s, then the arm move |
| `robot.move_arm`            | `limb_motion:v1` `move_arm`         | task, 125 s                     |
| `robot.move_arm_joints`     | `limb_motion:v1` `move_arm_joints`  | task, 125 s                     |
| `robot.execute_joint_path`  | `limb_motion:v1` `execute_joint_path` | task, 125 s                   |
| `robot.move_gripper`        | `limb_motion:v1` `move_gripper`     | task, 65 s                      |
| `robot.stop`                | `robot_stop:v1` `stop`              | mutating, 2 s                   |
| `robot.check_arm_move`      | `limb_motion:v1` `check_arm_move`   | read only, 5 s                  |
| `robot.drive_base`          | `base_motion:v1` `drive_base`       | task, 125 s                     |
| `robot.move_base`           | `base_motion:v1` `move_base`        | task, 125 s                     |
| `robot.describe_base`       | `base_state:v1` `describe_base`     | read only, 2 s                  |
| `robot.move_lift`           | `lift_motion:v1` `move_lift`        | task, 125 s                     |
| `robot.describe_lift`       | `lift_state:v1` `describe_lift`     | read only, 2 s                  |
| `navigator.navigate_to_pose` | `base_navigation:v1` `navigate_to_pose` | task, 60 s progress window |
| `navigator.spin`            | `base_navigation:v1` `spin`         | task, 60 s progress window      |
| `navigator.drive_on_heading` | `base_navigation:v1` `drive_on_heading` | task, 60 s progress window |
| `navigator.back_up`         | `base_navigation:v1` `back_up`      | task, 60 s progress window      |
| `navigator.navigate_through_poses` | `base_navigation:v1` `navigate_through_poses` | task, 60 s progress window |
| `navigator.compute_path`    | `base_navigation:v1` `compute_path` | task, 15 s                      |
| `navigator.follow_path`     | `base_navigation:v1` `follow_path`  | task, 60 s progress window      |
| `navigator.clear_grid`      | `base_navigation:v1` `clear_grid`   | mutating, 2 s                   |
| `navigator.get_grid`        | `base_navigation:v1` `get_grid`     | read only, 6 s, the cost grid as a PNG picture, halved above 512 KiB |
| `navigator.get_map_state`   | `room_map:v1` `get_map_state`       | read only, 2 s                  |
| `navigator.start_mapping`   | `room_map:v1` `start_mapping`       | mutating, 4 s                   |
| `navigator.finish_mapping`  | `room_map:v1` `finish_mapping`      | mutating, 2 s                   |
| `navigator.list_maps`       | `room_map:v1` `list_maps`           | read only, 2 s                  |
| `navigator.remove_map`      | `room_map:v1` `remove_map`          | mutating, 2 s                   |
| `navigator.load_map`        | `room_map:v1` `load_map`            | mutating, 2 s                   |
| `navigator.set_initial_pose` | `room_map:v1` `set_initial_pose`    | mutating, 7 s                   |
| `navigator.reinitialize_global_localization` | `room_map:v1` `reinitialize_global_localization` | mutating, 4 s                   |
| `navigator.get_map`         | `room_map:v1` `get_map`             | read only, 2 s, the map's grid as a PNG picture, halved above 512 KiB |
| `navigator.add_zones`       | `room_map:v1` `add_zones`           | mutating, 2 s                   |
| `navigator.get_zones`       | `room_map:v1` `get_zones`           | read only, 2 s                  |
| `navigator.remove_zones`    | `room_map:v1` `remove_zones`        | mutating, 2 s                   |
| `navigator.clear_zones`     | `room_map:v1` `clear_zones`         | mutating, 2 s                   |
| `robot.describe_sensors`    | `sensor_mounts:v1` `describe_sensors` | read only, 2 s                |
| `robot.lookup_transform`    | `transform_lookup:v1` `lookup_transform` | read only, 3 s: a wait of at most 1 s, then the read |
| `robot.describe_workspace`  | `workspace:v1` `describe_workspace` | read only, 15 s                 |
| `robot.check_positions`     | `workspace:v1` `check_positions`    | read only, 15 s                 |
| `robot.limb_state`          | `limb_state:v1` `limb_states`       | resource, 5 Hz at most, 2 s fresh |
| `robot.collision_status`    | `collision_status:v1` `collision_status` | resource, 5 Hz at most     |
| `robot.base_state`          | `base_state:v1` `base_states`       | resource, 5 Hz at most, 2 s fresh |
| `robot.lift_state`          | `lift_state:v1` `lift_states`       | resource, 5 Hz at most, 2 s fresh |
| `navigator.map_pose`        | `room_map:v1` `map_poses`           | resource, 5 Hz at most, 2 s fresh |

`robot.move_arm`, `robot.move_arm_joints`, `robot.execute_joint_path` and `robot.move_gripper` name
limbs as the listing reports them under `limbs`. Every point and pose names its `frame` and its
`timestamp`, by the frame rule of the server's `instructions`: a frame of the robot's tree, which a
call leaves out for the robot frame, the frame whose name `robot.describe_sensors` gives in
`robot_frame`, fixed to the robot's base, its origin where the robot's URDF puts its root link, +X
the way the robot faces, +Y to its left, +Z up; and an RFC 3339 time on the robot's clock, which a
call leaves out for the latest time. The robot places a pose by its tree at its timestamp when it
takes the call, so a pose read before the robot moved names the same place after. On a wheeled
base the robot frame's origin is on the floor at the point the base turns about in place, midway
between the driven wheels of a differential base. A velocity names its `frame` and its `timestamp`
by the same rule.
`robot.check_arm_move` says whether a `robot.move_arm` goal has a plan, and moves nothing.
`robot.stop` ends every planned move in flight on the robot, whoever started it, through the
robot's one backbone. The navigator sees the stop through the base's `drive_link` and cancels
its motion goal. If the base's motion sensing is silent, the goal ends with
`resource_unavailable`. A stopped lift or arm holds its measured position and the grippers keep
their grip. The base comes to rest at its deceleration limits and stays there until more than
0.5 s pass after the stop without a drive setpoint. Limb writers can send fresh commands
subject to the robot's holds. An arm move that gives
`contact_gap_m` also ends on contact: it completes with `ended_on_contact` true once the
measured grasp point falls farther behind its command than the gap, as it does when the arm sets a
held item down. After an arm move that ended on contact, failed or was cancelled, the arm holds
where it stands.

For a base alone, the listing reports `limbs` as null, with a note under `notes`.
`robot.move_base` moves a mobile base to a `target` pose, which the robot places in `odom`, and
`robot.drive_base` drives it at one `velocity` for a time, which the robot places in the robot
frame and drives in it as the base moves, each by the frame rule when the robot takes the call.
`odom` is the robot frame where the base stood when its odometry started, fixed to the floor. Both
moves report `final_pose`, where the base's odometry placed the robot frame in `odom` when the move
ended, and how long the call took, and check no obstacle, so they suit a caller that watches the
base; `robot.move_base` steers by the base's odometry. A base runs one move at a time. A move is
checked in this order: a value it does not take
is refused with `rejected`, a target or a velocity the robot cannot place with a kind of the frame
rule, a placed target or velocity off the floor's plane or outside the base's limits with
`rejected`, a move while the stack is halted with `halted`, a move while the robot's backbone has
no fleet listing with `resource_unavailable`, a move while the base's motion sensing is silent with
`resource_unavailable`, a move
while the base's mode is neither standing nor moving with `precondition_failed`, a move while a
writer streams to the base with `leader_streaming`, and a move while another holds the base
with `precondition_failed`. The base drops drive setpoints while the move runs.
`robot.describe_base` reports the base's odometry source, the limits of its velocity along x
and y and of its turn rate, each with its acceleration, deceleration, deadband and rest bound, and
its outline in the robot frame, and the `robot.base_state` resource where its odometry places it in
`odom`, the velocity it executes in the robot frame, and its mode.

On a mobile robot with a lift, the base, lift and limbs move in separate groups, including
under manual control. Both arms and grippers can work together. Drive only with the lift
stationary and `parts_within_footprint` true in `robot.base_state`. Before lifting, stop the
base and wait for the arms to settle at home with the grippers inside the footprint.
`robot.move_to_home` closes the grippers and brings the arms home. Posture moves command
only the arms and grippers.

`robot.describe_lift` reports the joint, its limits, the named positions and `step_length`,
the smallest distance in meters between adjacent states. `robot.lift_state` gives the measured
position in meters and velocity in m/s at the measurement timestamp. `robot.move_lift` takes
`joint_position` in meters, `duration_s` and `settle_timeout_s` from 0 to 60, and a positive
`settle_tolerance_m`. A target within 0.001 m beyond a limit runs at that limit. The lift
lengthens a short request to the fastest feasible travel time. A completed or cancelled move
reports the measured `final_joint_position` in meters and `action_time` in wall-clock seconds.
A drive stream gives `leader_streaming`. An active base goal or moving base gives
`precondition_failed`.
The backbone checks each required measurement separately and returns `resource_unavailable`
for missing or stale measurements.

The navigator reads only depth cameras and 2-D lidars fixed to the base. It checks for
obstacles up to the robot's full height with any lift fully raised. If a limb extends beyond
the footprint, the navigator refuses the goal with `precondition_failed`. Call
`robot.move_to_home` and wait for `robot.base_state` to report `parts_within_footprint`
true before retrying.

`navigator.navigate_to_pose` drives the base to a `target` pose around what the sensors
have seen. It plans a path, plans again as the sensors see more, slows and stops the base
before an obstacle ahead and before a drop in the floor. Its recoveries refresh the grid with
new readings, turn in place, wait and back up, each at most once, before it fails with
`no_path` or `blocked`. `navigator.navigate_through_poses` drives the base through `poses`
in their order to the last, with no rest at a pose before it, and, when it plans, drops the
poses within its passed radius of the base, from the first. `navigator.compute_path` plans
the path such a navigation drives
and moves nothing, and `navigator.follow_path` drives the base along a path the caller gives, with
no plan, no retry and no recovery: it stops the base before an obstacle and fails with `blocked`.
`navigator.spin` turns the base in place, and
`navigator.drive_on_heading` and `navigator.back_up` drive it straight ahead and back, each sweeping
the base's padded footprint ahead of the move. Each runs in `odom` and gives its result there, and a
navigation to a `target` in `map` runs in `map` on the loaded map, planned over the whole map, and
gives its result in `map`, as does a `navigator.navigate_through_poses` whose poses are in `map`; a
`navigator.follow_path` of a path in `map` runs and gives its result in `map` on the loaded map; each
keeps the base's footprint clear and no part outside it, and
replaces the navigator's goal that runs, while `navigator.compute_path` runs beside it. A `target`
in `map` is refused with `not_localized` while
no map is loaded or the base is not localized in it, and a navigation in `map` fails with
`not_localized` when the base stops being localized or the loaded map changes. A call waits on them
while the goal reports, at least once a second, and fails after 60 s with no report, the goal
running on. `navigator.clear_grid` empties the navigator's grid of the floor, and
`navigator.get_grid` gives the cost grid a navigation plans on, as a picture: in `map` the loaded
map's grid with the obstacles the sensors see and the loaded map's keepout zones, and in `odom`
the grid of the floor.
`robot.move_to_ready`
and `robot.move_to_home` report `frame`, `timestamp`, `arm_names` and `grasp_points`: the grasp
point of each arm in the robot frame, at the time the robot measured it when the move ended.
`arm_names` and `grasp_points` are empty when the robot has no fresh measured pose of an arm.
`robot.move_gripper` answers once the gripper stands still, or at its settle timeout. Its
`final_opening` is the opening measured then: the target, where an object or the effort cap holds
the jaws, or wherever they stood at the timeout.
`robot.describe_sensors` names the robot frame and the frame of each sensor of the robot's design
in the robot's tree of frames. Each `carried_by` entry matches `mounted_on` for the same sensor
in `robot.get_capabilities` and `robot.list`. A wrist camera names its arm, a camera on the
carriage names the lift, and a sensor fixed to the base gives an empty string.
`robot.lookup_transform` places one frame at one time in another frame at a given time,
such as a camera's frame at capture time in the robot frame now. A pixel and its depth
become a point of the frame the picture's header names, which `robot.move_arm` takes with the
picture's timestamp. A call whose frame or time the robot cannot place gives `unknown_frame`,
`no_chain`, `extrapolation` or `broken_tree`.
`robot.describe_workspace` says where on a flat surface at a given height the robot can
work, with the largest rectangle in the robot frame to put items in, and `robot.check_positions`
whether it can work given points: which arm reaches each, and for a point no arm reaches, how far
short the closest arm stops. Both answer from the robot's design and the field of view of its
perception camera, the depth camera no arm carries, and know nothing of the room: no surface, no
obstacle. A robot without a perception camera, an SO-101 for example, whose one camera is on its
arm, is judged on reach alone. The cameras take `camera` too, one of the names the listing gives
under `members`:

| Tool or resource                    | Contract                 | Policy                                              |
| ----------------------------------- | ------------------------ | --------------------------------------------------- |
| `camera.latest_frame`               | `rgb_camera:v1`          | resource, the frame as a JPEG blob, 2 Hz at most, downscaled above 512 KiB |
| `camera.look`                       | `rgb_camera:v1`          | picture tool, the same frame as an image           |
| `camera.info`, `camera.set_exposure`, `camera.set_gain`, `camera.set_white_balance` | `rgb_camera:v1` | tools, the setters `safety_sensitive` |
| `depth_camera.latest_frame`         | `rgbd_camera:v1`         | resource, the color image as a JPEG blob           |
| `depth_camera.look`                 | `rgbd_camera:v1`         | picture tool, the color image                      |
| `depth_camera.latest_depth_picture` | `rgbd_camera:v1`         | resource, the depth as a grayscale JPEG blob, white near and black far |
| `depth_camera.look_depth`           | `rgbd_camera:v1`         | picture tool, the depth picture                    |
| `depth_camera.latest_depth_samples` | `rgbd_camera:v1`         | resource, a 16-bit PNG blob in the unit `depth_info` reports |
| `depth_camera.info`, `depth_camera.depth_info`, and the three color setters | `rgbd_camera:v1` | tools |
| `camera_profile.get`, `camera_profile.reset` | `camera_profile:v1` | the device's controls, their units and ranges |
| `camera_geometry.color_intrinsics`, `camera_geometry.depth_intrinsics`, `camera_geometry.depth_to_color` | `camera_geometry:v1` | read only |

The one `depth_stream` member of a depth camera is published twice: the picture for a model to see
how far things are, and the samples for a program to compute with. A read of an image resource
gives the message without its `data` as JSON, its `header` naming the camera's frame, and the
picture as a blob. A picture tool answers with the picture as an image, which is what a model
sees, so the two pictures are tools too and the samples stay a resource.

The motor-bearing components of a robot, an OpenArm's arm and gripper drivers or an SO-101's
follower, are named in the resource, as the listing gives them under `members`:

| Resource                     | Contract          | Policy                                            |
| ---------------------------- | ----------------- | ------------------------------------------------- |
| `motor_health.latest_report` | `motor_health:v1` | resource per component, 5 Hz at most, 1.5 s fresh |
| `alerts.active`              | `alert:v1`        | resource per component, 5 Hz at most, 6 s fresh   |

`alpha/left_arm_inst/motor_health.latest_report` is the left arm driver's report, `level` per
motor and the readings behind it, and `alpha/left_arm_inst/alerts.active` the set of alerts it
holds, each naming its motor in words. A component that goes quiet reads as stale 1.5 s after its
last report and 6 s after its last alert set. A simulated robot has no motors to report on and
lists no component.

These optional tools require a launcher to bind the corresponding contract to a provider
on that robot. The default public launchers supply none of these four bindings.

| Contract | Tasks | Other tools |
| --- | --- | --- |
| `item_perception:v1` | `brain.scan_items`, `brain.identify_item` | None |
| `item_manipulation:v1` | `brain.grab_item`, `brain.place_item`, `brain.pour_item`, `brain.drop_item`, `brain.abort` | `brain.get_state` |
| `brain_model:v1` | `brain.switch_model` | `brain.get_model`, `brain.list_models`, `brain.forget` |
| `task_director:v1` | `task_director.run`, `task_director.abort` | `task_director.get_state` |

`brain.pour_item` tips the container held by the selected gripper and
returns it upright. Give a destination item or the point where the lip
should stay, a calibrated offset to the lip and a known loaded mass.
The offset runs from the grasp point to the spout or low edge of the rim
in robot axes at upright pickup. The direction points out through that
edge. Success confirms the motion only. A failed pour, cancel or `brain.abort`
stops in place, so a tilted container can keep pouring. Inspect the grip
and restore the upright orientation separately before retrying.

A task director runs a task given in words in a closed loop under the caller's lease.
A recorder provides `recorder.record_episode` (`episode_recording:v1`), confirmation gated.
`brain.scan_items` and `brain.identify_item` report each item's region in the picture that
`depth_camera.look` gives for the named camera, with
the picture's size, and each item's point in the robot frame at that picture's capture time.
Resources are published per robot, `alpha/robot.limb_state`, `alpha/wrist_left/camera.latest_frame`,
`alpha/chest/depth_camera.latest_depth_samples`, `alpha/left_arm_inst/alerts.active`, and the
server sends `resources/list_changed` when a join or a removal changes the list.

A robot with a motion planner answers `planner.plan_joint_path` and
`planner.plan_cartesian_path` as tasks, 65 s and 15 s, `planner.check_joint_path`,
`planner.describe_arms` and `planner.get_planning_scene` as read-only
tools, 15 s, 2 s and 2 s, and `planner.clear_occupancy_map`, `planner.apply_collision_objects`,
`planner.apply_attached_collision_object` and `planner.set_allowed_collision` as mutating tools, 2 s
each (`motion_planning:v1`). A plan moves nothing: it gives a path of joint waypoints for one arm
or both, which pass their k-th waypoints together, around what the robot's depth camera has seen,
the objects of its planning scene and each other, which `robot.execute_joint_path` runs, each arm's
start passed as its expected start. `path_orientation_constraints` holds orientations along the whole
path, such as a carried cup kept upright, at every state the move runs, in any order of the list.
`planner.get_planning_scene` reports the default `world_clearance_m` and `self_clearance_m`.
Pass the same `link_clearances` to both planning tasks and to `planner.check_joint_path`
to check the same minimum gaps from occupied voxels and scene obstacles. Each entry
names one link from `planner.describe_arms` and its `clearance_m`. For example,
`[{"link_name":"openarm_left_ee_link1","clearance_m":0.005}]` requests an experimental
5 mm gap for that finger. The self clearance stays in force. Use
`planner.set_allowed_collision` for contact with a specific target object.

`so101` has no depth camera, so its plan keeps clear of the objects a client enters and its own
links alone, and what its hand holds of the links it may not touch; folded onto itself as it rests, its arm refuses a
plan with `start_in_collision`: move it to `robot.move_to_home`, out of contact, and plan from there; and with five
joints its goal takes an
orientation with slack: `tolerance_rad` or `free_axis` reaches a pose `robot.move_arm` refuses for
its orientation. A Cartesian path gives such a path for one arm whose link follows
straight lines through poses, as much of them as is valid, and the fraction covered. The scene holds the objects a client adds, such as a table top
or an item the brain found, the objects attached to an arm's grasp link, which move with it, and the
pairs allowed to touch.

A robot whose mobile base measures its odometry can have a navigator that maps rooms with the
robot's sensors, which answers the `room_map:v1` tools and resource of the table; they move
nothing. `navigator.start_mapping` `{map_name: "lab"}` starts a map whose map frame is `odom` as it
stands then, the base drives the room under `navigator.navigate_to_pose` to targets in `odom`,
which drives around what the sensors see, or, on a robot whose navigator maps and does not drive,
under `robot.move_base` or `robot.drive_base`, which check no obstacle, and
`navigator.finish_mapping` saves `lab` on the navigator's machine and keeps it loaded. After the
navigator restarts, `navigator.load_map` `{map_name: "lab"}` loads it, and
`navigator.set_initial_pose` `{target: {frame: "map", position: [2.0, 1.0, 0.0], orientation: [0.0,
0.0, 0.7071, 0.7071]}, search_radius_m: 0.5, search_angle_rad: 0.5}` matches the sensors' next scan
against the map near that pose and answers with the matched pose in `current_pose`, or fails with
`no_match`. A client that does not know where the base stands calls
`navigator.reinitialize_global_localization`, which searches the whole map, and turns the base in
place, with `navigator.spin` or, on a robot whose navigator maps and does not drive, with
`robot.drive_base`, until `navigator.map_pose` reports it `localized`. To map the room
again, `navigator.remove_map` `{map_name: "lab"}` unloads and removes `lab`, and
`navigator.start_mapping` `{map_name: "lab"}` starts over; while `lab` is still being mapped,
`navigator.remove_map` `{map_name: "lab"}` ends the mapping and discards its map, for example
after `navigator.finish_mapping` cannot save it. `navigator.get_map_state` and
`navigator.map_pose` report the loaded map, whether mapping or a search runs, where the robot frame
stands in `map` and whether the base is localized there.

Each saved map holds its zones, by the zone rule of the server's `instructions`: keepout zones,
which a navigation in `map` keeps the base out of, and speed zones, which set the base's speed limit.
`navigator.get_map` `{map_name: "lab"}` gives the map's grid as a picture, white free, black
occupied, with its `extent` and `cell_size_m` in `map`, to place a zone by, and
`navigator.add_zones` `{map_name: "lab", keepout_zones: [{name: "stairs", polygon: {frame: "map",
points: [{position: [1.0, 0.0, 0.0]}, {position: [2.0, 0.0, 0.0]}, {position: [2.0, 1.0,
0.0]}]}}]}` adds a keepout zone, which a navigation in `map` holds from its next
plan. A zone of a name the map holds replaces that zone; `navigator.get_zones` lists the zones and
`navigator.remove_zones` `{map_name: "lab", names: ["stairs"]}` removes them by name, and
`navigator.clear_zones` `{map_name: "lab"}` removes them all. A navigation
in `map` does not plan through a keepout zone, unless the base stands in one, where it plans its
way out; a path along a zone's edge can still bring the footprint over the zone, where the base
stops and the navigation fails with `blocked` after its recoveries. A speed zone sets the base's
speed limit while the robot frame's origin stands in it.

`robot.recent_calls` is the endpoint's own tool: the last 200 calls of every tool that is not read
only, tasks included, newest first, with the client that made each, its arguments and how it ended,
with the failure kind and the message of a call that a robot refused or that failed, so a client
that finds a robot in a state it did not command can tell whether another client of the endpoint
did it. A motion a teleoperation or another node commanded is not in it.

Every contract is pinned by sha256 to the document this exposure was written against. The
cameras' brightness and contrast and the navigator's occupancy grid, `map_grids`, stay private.
The server's `instructions` tell a model:

- to list first and check every suggested tool against the selected robot's `tools`;
- how to address the limbs, which units apply, and the frame rule:
  the frame and the timestamp of every point, pose and velocity, and the kinds of a call whose
  frame the robot cannot place;
- how a mobile base moves, in which frame each base move places its target or its velocity and
  gives its result, and that a base runs one move at a time, a navigator goal that moves the base
  replacing the navigator's goal that runs, while `navigator.compute_path` runs beside it;
- when to move the base, lift or limbs on a robot with all three, and which moves can run together;
- how a navigator maps a room, saves and loads the map and localizes the base in it, and the map
  rule: the loaded map, the map frame, when the base is localized, the map names, where the maps are
  saved, the read of the base's odometry source that three of its tools wait for, and the order of a
  map tool's refusals;
- that a robot's motor health and alerts are resources, one of each per component named under
  `members`;
- to call `robot.move_to_ready` before any `robot.move_arm`;
- that no move of the `robot.` tools checks the floor, a table, an object or a held item, and no
  base move of them an obstacle, that the navigations of the `navigator.` tools drive a base around
  what the robot's sensors see and every move of them stops the base before an obstacle ahead, and
  that `navigator.compute_path` plans a base's path and `navigator.follow_path` drives it;
- how a call that a robot refuses, or that fails, ends: with `outcome`, `failure_kind` and
  `message`, the kinds of every robot and the kinds of the tools (`unreachable`, `blocked`,
  `not_localized`, `halted`, `leader_streaming`, `not_found`, `no_match`), how a cancelled move
  gives its reason and its result, and that a robot stop during a silence of the base's motion
  sensing ends a navigator goal with `resource_unavailable`;
- that an arm move completes only once the measured arm settled within the tolerances the call
  names, and fails with `timeout` otherwise, and that a gripper move never fails on its settle;
- what the result of `robot.move_to_ready` and `robot.move_to_home` reports.

A client can read this endpoint alone, on the physical robots or for one task, so no text of the
document names another endpoint or a tool of one. The rule and its test are in
[The robots' endpoint names no other endpoint](../README.md#the-robots-endpoint-names-no-other-endpoint).

The description of each move, of `robot.stop`, and of each setter of the motion planner, the
navigator and the brain's model says what holds after the call. That sentence begins with
`After the call,`, as [Writing tool texts](../README.md#writing-tool-texts) requires.

## Launching it

The [launchers hub](https://github.com/Peppy-bot/launchers-hub) serves the exposure as the
`robot_control` axis of every launcher with robots, selected with `--with robot_control`, one
server for the stack, `mcp/fragments/robot_control.json5`.
Each robot lists the tools and resources its launcher links. A robot with arms lists its
limb state and moves, and a robot with a lift lists its lift state, description and move.
An OpenArm also lists its collision readout. The robot lists its motion planner, workspace,
brain and recorder when they run. A mobile base is listed with its base state and its moves, its
backbone's, and its navigator's when it runs one, and with the navigator's map tools when its copy
runs a room mapper. A robot's camera rig adds the cameras, `cameras` on hardware and `cameras_sim`
in simulation, so a robot without a rig is listed with no camera. The server reads one clock, the
simulation's beside a simulation and wall time on the physical robots, so a stack under it is real
or simulated. A join adds its robot to the running server and a removal takes it out, whether it
comes from the command line or from `stack.join` and `stack.remove` on the framework's endpoint:

```sh
peppy stack launch openarm_simulation --with mujoco,robot_control                    # alpha, an OpenArm v2 in MuJoCo, on this endpoint
peppy stack launch openarm_simulation --with mujoco,robot_control,alpha.cameras_sim  # alpha with its cameras served
peppy stack join so101_sim:charlie                                                   # an SO-101 on the one URL, listed when the join returns
peppy stack launch openarm_simulation --with isaac_sim,robot_control                 # Isaac Sim, this endpoint
peppy stack launch physical --with robot_control
peppy stack join openarm:alpha --with openarm_v2,cameras                             # the real robot
```

With access to the Waldo launchers, start OpenAMRobot 2.0 and its MCP endpoint together.

```sh
peppy stack launch openamrobot_simulation --with robot_control
```

The endpoint address stays the same. Each stack determines its tools and resources.
Under MuJoCo and Isaac Sim the frames, `camera.info` and the geometry tools work and the camera
setters refuse, with a failure kind and a message, as the `instructions` tell a model to expect.
On hardware the `uvc_camera_linux` and `zed_camera` nodes
describe no profile or geometry, so the listing leaves those tools out of such a robot's `tools`
and a call on them is refused. The `robot_control` option also deploys the framework's endpoint,
[`framework_controls:v1`](../framework/framework_controls.json5), on port 8903, as the
[repository README](../README.md#repository-structure) describes, so a client can halt the stack.
Where a launcher scopes the `stack` target of that endpoint, its `stack.join` adds a robot to the
stack, and this endpoint lists the robot when the call completes, and its `stack.remove` removes a
robot, and this endpoint stops listing it. The launchers of the launchers hub leave that target
vacant: their robots join from the command line.

The endpoint is `http://127.0.0.1:8900/robot_control/v1/mcp`, listed by `peppy stack list` in its
`Instance endpoints` table.

## The client script

`robot_control_demo.py`, standard library only, drives the endpoint from the command line. It
speaks MCP (revision 2026-07-28) directly, in the stateless shape the built-in server expects:
every request carries its own protocol version and client capabilities in `_meta` and the
`Mcp-Method` and `Mcp-Name` headers, answers arrive as event streams, and a move is an MCP task
polled through `tasks/get` at the interval the server suggests. It doubles as a reference for any
client of the endpoint. Its commands run from this directory, where uv finds the project:

```sh
uv run robot_control_demo.py tools
uv run robot_control_demo.py list
uv run robot_control_demo.py move-to-ready --robot alpha --duration-s 4
uv run robot_control_demo.py move-arm --robot alpha --arm right_arm --position 0.3 -0.2 0.4 --orientation 0 0.7071068 0 0.7071068
uv run robot_control_demo.py move-arm --robot alpha --arm right_arm --position 0.3 -0.2 0.3 --contact-gap-m 0.004
uv run robot_control_demo.py move-gripper --robot alpha --gripper left_gripper --opening 0
uv run robot_control_demo.py move-gripper --robot alpha --gripper left_gripper --opening open
uv run robot_control_demo.py move-to-home --robot alpha --duration-s 4
uv run robot_control_demo.py demo --robot alpha
```

`tools` prints the endpoint title and each available tool with its description. It matches
the catalog from `tools/list` to `robot.list` and names the robots that answer each tool. `list`
calls `robot.list` and prints every robot with its limbs, its cameras, the tools it answers and
the resources it publishes. Each move has a subcommand naming its robot; the script drives the
moves alone and reads no camera. `move-arm` gives its pose in the robot frame, whose name it reads
from `robot.describe_sensors`, with no timestamp, for the latest time, and with no orientation when
`--orientation` is left out. `demo` checks that the robot lists every move in the sequence before
starting. It brings the arms to ready, closes and opens every listed gripper, and returns home,
stopping at the first move that does not complete.
`--endpoint <url>` points the script at another endpoint. Ctrl-C cancels the move in flight
through `tasks/cancel` and waits for the robot to settle.

A move that the robot refuses, or that fails, ends its task `failed`, and the error of the task
carries the robot's failure in its data: `outcome` (`refused` or `failed`), `failure_kind` and
`message`. The script prints the three, or the endpoint's own words for a task that failed without
a failure kind, such as a goal that the robot abandoned.

The client exits with 0 on success and 1 for a refused goal, a failed move, a missing robot
or a missing demo tool. An unreachable endpoint or a refused request gives 2. A canceled move
gives 130.

## The environment

`pyproject.toml` declares this directory as a uv project. The script itself takes nothing from it:
the only dependency is pytest, pinned to the release the pull request workflow installs, and
`uv.lock` fixes that resolution so a run here and a run in CI test against the same pytest.
`.python-version` holds the 3.12 the workflow runs on. Nothing here is a package, so `.venv` holds
pytest and nothing else:

```sh
uv sync
```

Every `uv run` syncs that environment first, so `uv sync` is only worth running on its own to
build it up front. Any Python 3.12 or later runs the script as it stands, with or without uv,
since it imports nothing outside the standard library.

## Tests

`test_robot_control_demo.py` holds the script to that shape against a stand-in for the endpoint
that answers as the built-in server does: the same HTTP refusals, header requirements, task
shapes, error codes and statuses, the same failure kinds in a failed task and in the tool error of
a call, the same reason and result of a cancelled goal, a listing of two robots, and the refusal
of a robot that is not listed. Its tasks advance one step per poll, so no test waits on a clock, and it needs no peppy,
no daemon, and no robot:

```sh
uv run pytest
```

pytest takes its configuration from the repository's `pytest.ini`, found from here as from
anywhere else in the checkout, so this run and the `pytest` the pull request workflow runs from
the repository root over every test in the repository collect these tests the same way.
