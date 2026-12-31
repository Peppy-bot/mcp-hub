"""Simulation contracts on MCP endpoints: none reaches an endpoint of this
repository.

An exposure is the one surface a model drives on the real robot and in
simulation alike: the same tools and resources, whatever the launcher binds
behind its targets. A contract that only a simulation implements has no
implementer on a real robot, so a target on it would exist only in
simulation and split the two surfaces. Two rules follow, both read from
every ``mcp_exposure/v1`` document in the checkout.

No exposure targets a contract of ``FORBIDDEN_CONTRACTS``, the contracts of
the contracts hub that only a simulation implements:

- simulation ground truth (``object_state``: the pose and velocities of
  every spawned object, streamed and answered on demand from the same
  snapshot). Ground truth stays inside the peppy framework, for harness
  tests, recorders and the evaluation of simulated behaviour;
- the internal camera channel (``sim_camera_control``), through which a
  rendered camera's relay forwards the controls it receives to the engine: a
  relay drives it, never a model, and the relay's own ``rgb_camera`` /
  ``rgbd_camera`` surface is what an exposure publishes;
- what only a simulation gives: the contracts that edit a simulated world
  (``scene_manipulation``, ``scene_lighting``, ``scene_daylight``,
  ``scene_materials``) and the one that sets the rate at which a simulation
  renders each robot's cameras (``sim_sensor_streams``).

The exposures target the contracts of ``EXPOSED_CONTRACTS``, and no other. So
a target on a contract that the list does not name fails here, whichever
repository publishes that contract, until its author lists it.

A target that names a daemon interface binds no contract, so these rules read
the contract targets only.

pytest collects it from the repository root without the workflow naming it;
the exposures it checks are discovered the same way. It reads each document
with `exposure_json5`, so a rule reads the document's structure, whatever
json5 form a key or a string takes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from exposure_families import TargetKind, target_sources
from exposure_json5 import REPOSITORY_ROOT, Json5Error, document_name, exposure_documents, parse_json5, read_json5

# Contracts whose members are simulation ground truth: an engine's report of
# what it alone can know. Nothing on a real robot implements them, so no
# exposure may select their members. Contract names, any tag. Extend it when
# the contracts hub gains another such contract.
GROUND_TRUTH_CONTRACTS = frozenset({"object_state"})

# Contracts internal to a simulation stack: a relay drives sim_camera_control
# on a model's behalf, and its members name an engine's rendered cameras, which
# no model addresses.
INTERNAL_CONTRACTS = frozenset({"sim_camera_control"})

# Contracts only a simulation gives: those that edit a simulated world, its
# daylight included, and the one that sets the rate of its robots' sensor
# streams. None has a counterpart on a physical robot.
SIMULATION_ONLY_CONTRACTS = frozenset(
    {
        "scene_manipulation",
        "scene_lighting",
        "scene_daylight",
        "scene_materials",
        "sim_sensor_streams",
    }
)

# Everything an exposure may not target.
FORBIDDEN_CONTRACTS = GROUND_TRUTH_CONTRACTS | INTERNAL_CONTRACTS | SIMULATION_ONLY_CONTRACTS

# The contracts the exposures of this repository target, and no other. A
# contract joins the list with the first target on it, when its author lists
# it, and never a contract of FORBIDDEN_CONTRACTS.
EXPOSED_CONTRACTS = frozenset(
    {
        "alert",
        "base_motion",
        "base_navigation",
        "base_state",
        "brain_model",
        "camera_geometry",
        "camera_profile",
        "collision_status",
        "episode_recording",
        "item_manipulation",
        "item_perception",
        "lift_motion",
        "lift_state",
        "limb_motion",
        "limb_state",
        "motion_planning",
        "motor_health",
        "postures",
        "rgb_camera",
        "rgbd_camera",
        "robot_capabilities",
        "robot_guide",
        "robot_identity",
        "robot_stop",
        "room_map",
        "sensor_mounts",
        "task_director",
        "transform_lookup",
        "workflow_director",
        "workspace",
    }
)


def targeted_contracts(document: dict) -> list[str]:
    """The contract names the document's contract targets bind, in document
    order. A daemon target binds no contract, so it is not in the list."""
    return [source.name for source in target_sources(document).values() if source.kind is TargetKind.CONTRACT]


def forbidden_targets(path: Path) -> list[str]:
    """The forbidden contracts `path` targets; an empty list is the rule
    holding."""
    targeted = targeted_contracts(read_json5(path))
    return [name for name in targeted if name in FORBIDDEN_CONTRACTS]


def test_the_checkout_has_exposures_to_check() -> None:
    assert exposure_documents(REPOSITORY_ROOT), "no mcp_exposure/v1 document found: the walk is broken"


@pytest.mark.parametrize("path", exposure_documents(REPOSITORY_ROOT), ids=document_name)
def test_no_exposure_targets_a_forbidden_contract(path: Path) -> None:
    offending = forbidden_targets(path)
    assert not offending, (
        f"{document_name(path)} targets {', '.join(offending)}: a contract that only a simulation implements "
        "never reaches an MCP endpoint of this repository"
    )


def test_the_exposures_target_the_listed_contracts() -> None:
    targeted = {
        name for path in exposure_documents(REPOSITORY_ROOT) for name in targeted_contracts(read_json5(path))
    }
    assert targeted == EXPOSED_CONTRACTS, (
        f"targeted but not listed {sorted(targeted - EXPOSED_CONTRACTS)}, listed but not targeted "
        f"{sorted(EXPOSED_CONTRACTS - targeted)}: EXPOSED_CONTRACTS lists each contract the exposures target, "
        "and no other"
    )


def test_no_listed_contract_is_forbidden() -> None:
    listed_and_forbidden = EXPOSED_CONTRACTS & FORBIDDEN_CONTRACTS
    assert not listed_and_forbidden, f"listed and forbidden: {sorted(listed_and_forbidden)}"


_OFFENDING = """// A target on ground truth, which this repository refuses.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "sim_objects", tag: "v1" },
  server: { title: "Objects", instructions: "Read where the objects are." },
  targets: {
    objects: {
      contract: { name: "object_state", tag: "v1" },
      topics: [
        { member: "object_states", resource: "objects.states", description: "Live poses.",
          freshness: { max_age_ms: 200 } },
      ],
    },
  },
}
"""


def test_a_target_on_simulation_ground_truth_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "sim_objects.json5"
    path.write_text(_OFFENDING, encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert forbidden_targets(path) == ["object_state"]


_OFFENDING_SNAPSHOT = """// A tool on the on-demand object snapshot, refused like the stream.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "sim_snapshot", tag: "v1" },
  server: { title: "Snapshot", instructions: "Ask where the objects are." },
  targets: {
    objects: {
      contract: { name: "object_state", tag: "v1" },
      services: [
        { member: "get_object_states", tool: "objects_snapshot", description: "Every spawned object." },
      ],
    },
  },
}
"""


_OFFENDING_CAMERA_CHANNEL = """// A tool on the relay-to-engine camera channel, refused: a relay drives it.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "sim_camera_knobs", tag: "v1" },
  server: { title: "Camera knobs", instructions: "Drive the rendered cameras." },
  targets: {
    engine: {
      contract: { name: "sim_camera_control", tag: "v1" },
      services: [
        { member: "set_camera_exposure", tool: "engine.set_exposure", description: "Exposure by camera.",
          operation: "mutating", deadline_ms: 2000 },
      ],
    },
  },
}
"""


_OFFENDING_SCENE = """// A tool on a contract that edits a simulated world, refused: only a
// simulation gives it.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "sim_lights", tag: "v1" },
  server: { title: "Scene lighting", instructions: "Read, then set." },
  targets: {
    lighting: {
      contract: { name: "scene_lighting", tag: "v1" },
      services: [
        { member: "reset_lighting", tool: "lights.reset", description: "Authored lighting back.",
          operation: "mutating", deadline_ms: 5000 },
      ],
    },
  },
}
"""


def test_a_target_on_the_object_snapshot_service_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "sim_snapshot.json5"
    path.write_text(_OFFENDING_SNAPSHOT, encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert forbidden_targets(path) == ["object_state"]


def test_a_target_on_the_internal_camera_channel_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "sim_camera_knobs.json5"
    path.write_text(_OFFENDING_CAMERA_CHANNEL, encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert forbidden_targets(path) == ["sim_camera_control"]


@pytest.mark.parametrize("contract", sorted(SIMULATION_ONLY_CONTRACTS))
@pytest.mark.parametrize("directory", ["robot", "cameras"])
def test_a_target_on_what_only_a_simulation_gives_is_refused(tmp_path: Path, directory: str, contract: str) -> None:
    # Whatever directory holds the document, the contract is refused.
    (tmp_path / directory).mkdir()
    path = tmp_path / directory / "sim_lights.json5"
    path.write_text(_OFFENDING_SCENE.replace('name: "scene_lighting"', f'name: "{contract}"'), encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert forbidden_targets(path) == [contract]


def test_each_forbidden_target_of_a_document_is_named(tmp_path: Path) -> None:
    # A second target, on ground truth, beside the one on the scene's lights.
    second = 'targets: {\n    objects: { contract: { name: "object_state", tag: "v1" }, topics: [] },'
    document = _OFFENDING_SCENE.replace("targets: {", second)
    assert document != _OFFENDING_SCENE
    path = tmp_path / "sim_lights.json5"
    path.write_text(document, encoding="utf-8")
    assert forbidden_targets(path) == ["object_state", "scene_lighting"]


def test_other_contracts_comments_and_prose_pass() -> None:
    document = """{
      peppy_schema: "mcp_exposure/v1",
      targets: {
        // contract: { name: "object_state", tag: "v1" },
        /* contract: { name: "sim_camera_control" } */
        cam: { contract: { name: "rgb_camera", tag: "v1", sha256: "ab" }, topics: [] },
        arms: { contract: { name: "postures", tag: 'v1' },
                actions: [ { member: "move_to_ready", description: "no object_state here" } ] },
      },
    }"""
    assert targeted_contracts(parse_json5(document)) == ["rgb_camera", "postures"]


def test_a_daemon_target_binds_no_contract(tmp_path: Path) -> None:
    # A daemon interface named like a forbidden contract is still no contract.
    path = tmp_path / "stack.json5"
    path.write_text(
        """{
      peppy_schema: "mcp_exposure/v1",
      targets: {
        stack: { daemon: { name: "object_state", tag: "v1" }, services: [] },
        arms: { contract: { name: "postures", tag: "v1" }, actions: [] },
      },
    }""",
        encoding="utf-8",
    )
    assert targeted_contracts(read_json5(path)) == ["postures"]
    assert forbidden_targets(path) == []


def test_documents_of_other_schemas_are_not_exposures(tmp_path: Path) -> None:
    (tmp_path / "peppy_repository.json5").write_text(
        '{ peppy_schema: "repository/v1", mcp_exposures: {} }', encoding="utf-8"
    )
    assert exposure_documents(tmp_path) == []


def test_a_quoted_key_names_a_forbidden_contract_too(tmp_path: Path) -> None:
    path = tmp_path / "sim_objects.json5"
    document = _OFFENDING.replace('contract: { name: "object_state", tag: "v1" }',
                                  '"contract": { "name": "object_state", \'tag\': "v1" }')
    assert document != _OFFENDING
    path.write_text(document, encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert forbidden_targets(path) == ["object_state"]


def test_a_document_the_reader_cannot_read_is_named(tmp_path: Path) -> None:
    path = tmp_path / "broken.json5"
    path.write_text('{ peppy_schema: "mcp_exposure/v1", manifest: { name: 007 } }', encoding="utf-8")
    with pytest.raises(Json5Error, match="broken.json5"):
        exposure_documents(tmp_path)
