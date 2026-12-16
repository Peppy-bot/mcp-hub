"""The exposures of this repository, the framework and workflow families, and
the kind of target that each family holds.

The checkout holds the exposures of ``EXPOSURES``, each at its path with the
name and the tag of its manifest, and no other document. So a walk that finds
no document fails here, and so does a document that joins or leaves the
repository without its author saying so.

A call to the framework, to the workflows and to the robot each goes to its
own endpoint, so the user and the model can always tell where a call goes.
The rules of `exposure_families` hold this, read from every
``mcp_exposure/v1`` document in the checkout:

- every document under ``framework/`` says what it is, by the wording of
  ``FRAMEWORK``: the server title ends with "(peppy framework)", the
  instructions open with its sentence, and every ``description`` of every
  topic, service and action, and of the call record, contains the word
  "stack";
- every document under ``workflow/`` says what it is, by the wording of
  ``WORKFLOW``: the server title ends with "(workflow runs)", the
  instructions open with its sentence, and every description contains the
  word "workflow" or "workflows";
- a ``framework/`` document names daemon interfaces only, and only a
  ``framework/`` document names one: a ``robot/``, ``workflow/`` or
  ``recording/`` document names contracts only;
- an exposure selects ``list``, ``halt`` and ``clear_halt`` of the daemon
  interface ``robot_leases`` alone: its other members are for programs.

pytest collects it from the repository root without the workflow naming it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from exposure_families import (
    FRAMEWORK,
    WORKFLOW,
    Family,
    TargetError,
    TargetKind,
    TargetSource,
    robot_leases_member_violations,
    target_kind_violations,
    target_sources,
)
from exposure_json5 import REPOSITORY_ROOT, document_name, exposure_documents, parse_json5, read_json5

# The exposures of this repository: the path of each document, with the name
# and the tag of its manifest.
EXPOSURES = {
    "framework/framework_controls.json5": "framework_controls:v1",
    "recording/camera_and_recording.json5": "camera_and_recording:v1",
    "robot/robot_control.json5": "robot_control:v1",
    "workflow/workflow_controls.json5": "workflow_controls:v1",
}


def manifest_id(document: dict) -> str:
    """The name and the tag of the manifest of `document`, as a launcher
    lists them."""
    manifest = document["manifest"]
    return f'{manifest["name"]}:{manifest["tag"]}'


def test_the_checkout_holds_the_exposures_of_this_repository() -> None:
    found = {document_name(path): manifest_id(read_json5(path)) for path in exposure_documents(REPOSITORY_ROOT)}
    assert found == EXPOSURES, (
        f"the checkout holds {found}, and EXPOSURES lists {EXPOSURES}: list each exposure of this repository, "
        "and no other"
    )


def test_the_manifest_of_a_document_gives_its_name_and_its_tag() -> None:
    assert manifest_id(parse_json5('{ manifest: { name: "robot_stack", tag: "v2" } }')) == "robot_stack:v2"


@pytest.mark.parametrize("family", (FRAMEWORK, WORKFLOW), ids=lambda family: family.directory)
def test_the_checkout_has_documents_of_the_family_to_check(family: Family) -> None:
    assert family.documents(REPOSITORY_ROOT), f"no exposure under {family.directory}/: the walk is broken"


@pytest.mark.parametrize(
    ("family", "path"),
    [(family, path) for family in (FRAMEWORK, WORKFLOW) for path in family.documents(REPOSITORY_ROOT)],
    ids=lambda value: document_name(value) if isinstance(value, Path) else value.directory,
)
def test_framework_and_workflow_documents_say_what_they_are(family: Family, path: Path) -> None:
    violations = family.wording_violations(path)
    assert not violations, f"{document_name(path)}: " + "; ".join(violations)


@pytest.mark.parametrize("path", exposure_documents(REPOSITORY_ROOT), ids=document_name)
def test_every_target_names_the_kind_its_family_holds(path: Path) -> None:
    violations = target_kind_violations(path, REPOSITORY_ROOT)
    assert not violations, f"{document_name(path)}: " + "; ".join(violations)


@pytest.mark.parametrize("path", exposure_documents(REPOSITORY_ROOT), ids=document_name)
def test_every_exposure_selects_only_the_robot_leases_members_for_exposures(path: Path) -> None:
    violations = robot_leases_member_violations(read_json5(path))
    assert not violations, f"{document_name(path)}: " + "; ".join(violations)


def test_the_framework_document_selects_the_fleet_listing_and_the_halt() -> None:
    document = read_json5(REPOSITORY_ROOT / "framework" / "framework_controls.json5")
    assert target_sources(document)["fleet"] == TargetSource(TargetKind.DAEMON, "robot_leases")
    fleet = document["targets"]["fleet"]
    assert [(entry["member"], entry["tool"]) for entry in fleet["services"]] == [
        ("list", "fleet.list"),
        ("halt", "fleet.halt"),
        ("clear_halt", "fleet.clear_halt"),
    ]
    assert "actions" not in fleet and "topics" not in fleet


def test_the_framework_leaves_clearing_a_halt_to_a_human() -> None:
    document = read_json5(REPOSITORY_ROOT / "framework" / "framework_controls.json5")
    instructions = document["server"]["instructions"]
    descriptions = {
        service["member"]: service["description"]
        for service in document["targets"]["fleet"]["services"]
    }
    assert "halted_by" in instructions
    assert "A human decides when to clear the halt." in instructions
    assert "fleet.clear_halt" not in instructions
    assert "the operator" not in (instructions + descriptions["halt"]).lower()
    assert "only when the user explicitly asks to clear it" in descriptions["clear_halt"]


_COMPLIANT = """// A framework exposure that follows every rule.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "robot_stack", tag: "v1" },
  server: {
    title: "Robot stack (peppy framework)",
    instructions: "This endpoint controls the peppy framework that runs the robots: the stack of nodes, not the world and not the motion of a robot. Change rule: one change at a time.",
  },
  call_record: {
    tool: "stack.recent_calls",
    description: "The last calls that could change the stack.",
    keep: 200,
  },
  targets: {
    stack: {
      daemon: { name: "robot_membership", tag: "v1" },
      services: [
        { member: "list", tool: "stack.list", description: "Report what this Stack can add and remove.",
          operation: "read_only", deadline_ms: 5000 },
      ],
      actions: [
        { member: "join", tool: "stack.join",
          description: "Add a robot to the stack. After the call, its software runs.",
          operation: "long_running", progress_timeout_ms: 660000 },
      ],
    },
  },
}
"""
_TITLE = "Robot stack (peppy framework)"
_OPENING = "This endpoint controls the peppy framework that runs the robots: the stack of nodes, not the world and not the motion of a robot. "
_LIST_DESCRIPTION = "Report what this Stack can add and remove."
_JOIN_DESCRIPTION = "Add a robot to the stack. After the call, its software runs."
_DAEMON_SOURCE = 'daemon: { name: "robot_membership", tag: "v1" }'


def test_a_framework_document_that_follows_every_rule_passes(tmp_path: Path) -> None:
    path = FRAMEWORK.write_document(tmp_path, "robot_stack.json5", _COMPLIANT)
    assert FRAMEWORK.documents(tmp_path) == [path]
    assert FRAMEWORK.wording_violations(path) == []
    assert target_kind_violations(path, tmp_path) == []


@pytest.mark.parametrize(
    ("part", "before", "after"),
    [
        ("title", _TITLE, "Robot stack"),
        ("instructions", _OPENING, "This endpoint adds robots to the stack. "),
        ("description", _JOIN_DESCRIPTION, "Add a robot. After the call, its software runs."),
    ],
    ids=["title", "instructions", "description"],
)
def test_a_framework_document_missing_a_wording_part_is_caught(
    tmp_path: Path, part: str, before: str, after: str
) -> None:
    assert before in _COMPLIANT
    path = FRAMEWORK.write_document(tmp_path, "robot_stack.json5", _COMPLIANT.replace(before, after))
    violations = FRAMEWORK.wording_violations(path)
    assert len(violations) == 1, violations
    assert violations[0].startswith(part), violations[0]


def test_a_framework_document_missing_every_wording_part_names_each(tmp_path: Path) -> None:
    document = _COMPLIANT
    document = document.replace(_TITLE, "Robot options")
    document = document.replace(_OPENING, "")
    document = document.replace("The last calls that could change the stack.", "The last calls.")
    document = document.replace(_LIST_DESCRIPTION, "Report what can be added.")
    document = document.replace(_JOIN_DESCRIPTION, "Add a robot.")
    path = FRAMEWORK.write_document(tmp_path, "robot_stack.json5", document)
    violations = FRAMEWORK.wording_violations(path)
    assert [violation.split(" ", 1)[0] for violation in violations] == [
        "title",
        "instructions",
        "description",
        "description",
        "description",
    ]
    assert violations[2] == 'description "The last calls." must contain "stack"'


def test_the_framework_word_is_matched_whole_and_case_insensitively() -> None:
    assert FRAMEWORK.has_a_description_word("Report what this Stack can add.")
    assert FRAMEWORK.has_a_description_word("THE STACK of nodes")
    assert not FRAMEWORK.has_a_description_word("a stacked tray")
    assert not FRAMEWORK.has_a_description_word("two stacks of plates")
    assert not FRAMEWORK.has_a_description_word("the field stack_name")


def test_a_contract_target_under_framework_is_caught(tmp_path: Path) -> None:
    document = _COMPLIANT.replace(_DAEMON_SOURCE, 'contract: { name: "postures", tag: "v1" }')
    path = FRAMEWORK.write_document(tmp_path, "robot_stack.json5", document)
    assert target_kind_violations(path, tmp_path) == [
        "target `stack` names the contract `postures`: a document under framework/ names daemon interfaces only"
    ]


@pytest.mark.parametrize("directory", ["robot", "workflow", "recording"])
def test_a_daemon_target_outside_framework_is_caught(tmp_path: Path, directory: str) -> None:
    (tmp_path / directory).mkdir()
    path = tmp_path / directory / "robot_stack.json5"
    path.write_text(_COMPLIANT, encoding="utf-8")
    assert exposure_documents(tmp_path) == [path]
    assert target_kind_violations(path, tmp_path) == [
        "target `stack` names the daemon interface `robot_membership`: only a document under framework/ names a "
        "daemon interface"
    ]


def test_each_target_of_the_wrong_kind_is_named_alone(tmp_path: Path) -> None:
    # A framework document with a second target, on a contract: only that one
    # breaks the rule.
    second = 'targets: {\n    arms: { contract: { name: "postures", tag: "v1" }, actions: [] },'
    document = _COMPLIANT.replace("targets: {", second)
    assert document != _COMPLIANT
    path = FRAMEWORK.write_document(tmp_path, "robot_stack.json5", document)
    assert [violation.split(":", 1)[0] for violation in target_kind_violations(path, tmp_path)] == [
        "target `arms` names the contract `postures`"
    ]


def test_each_target_is_read_by_the_kind_of_its_source() -> None:
    document = """{
      targets: {
        arms: { "contract": { name: "postures", tag: "v1", sha256: "ab" } },
        stack: { 'daemon': { "name": 'robot_membership', tag: "v1" } },
      },
    }"""
    assert target_sources(parse_json5(document)) == {
        "arms": TargetSource(TargetKind.CONTRACT, "postures"),
        "stack": TargetSource(TargetKind.DAEMON, "robot_membership"),
    }


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("{ services: [] }", "names neither a contract nor a daemon interface"),
        (
            '{ contract: { name: "postures", tag: "v1" }, daemon: { name: "robot_membership", tag: "v1" } }',
            "names both a contract and a daemon interface",
        ),
    ],
    ids=["neither", "both"],
)
def test_a_target_that_does_not_name_exactly_one_source_is_refused(target: str, message: str) -> None:
    with pytest.raises(TargetError, match=f"target `stack` {message}"):
        target_sources(parse_json5(f"{{ targets: {{ stack: {target} }} }}"))


_ROBOT_LEASES_TARGET = """{
  targets: {
    stack: { daemon: { name: "robot_membership", tag: "v1" }, services: [{ member: "list", tool: "stack.list" }] },
    fleet: {
      daemon: { name: "robot_leases", tag: "v1" },
      services: [
        { member: "list", tool: "fleet.list" },
        { member: "take", tool: "fleet.take" },
        { member: "halt", tool: "fleet.halt" },
      ],
      actions: [{ member: "lease", tool: "fleet.lease" }],
    },
    arms: { contract: { name: "robot_leases", tag: "v1" }, services: [{ member: "take", tool: "arms.take" }] },
  },
}"""


def test_a_robot_leases_member_for_programs_is_named_by_its_target_and_member() -> None:
    # Not the members for exposures, the other daemon interface, or a
    # contract that has the name of the interface.
    assert robot_leases_member_violations(parse_json5(_ROBOT_LEASES_TARGET)) == [
        "target `fleet` selects `take` of the daemon interface `robot_leases`: an exposure selects list, halt and "
        "clear_halt alone, and the other members are for programs",
        "target `fleet` selects `lease` of the daemon interface `robot_leases`: an exposure selects list, halt and "
        "clear_halt alone, and the other members are for programs",
    ]
