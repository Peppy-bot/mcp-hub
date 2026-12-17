"""The robots' endpoint names no other endpoint.

The robots' document is served on the physical robots and in every
simulation, and a client can read it alone: a client that drives the robots
for one task and is given no other endpoint. Such a client cannot call a tool
of another endpoint, and a text that names one tells it of a surface it does
not have. So the robots' texts name no other endpoint and no tool of one. A
fact that joins the robots' endpoint to another lives in the texts of the
other endpoint: the framework's instructions say that the robots' endpoint
drives a robot added there under its name.

So the server title, the instructions and every description of a document
under ``robot/`` (``ROBOT_DIRECTORY``) follow two rules.

Every dotted name of a text is the document's own. A dotted name is two or
more identifiers joined by full stops, such as ``robot.list``, the form of
the name of a tool: `dotted_names` parses them from a text, and its
docstring says what is one. Each is a tool or a resource of the document
(`own_names`) or a field path of an answer that ``FIELD_PATHS`` lists. The
rule reads no other document: it refuses the name of a tool that the robots'
endpoint does not serve, whichever endpoint serves it. ``FIELD_PATHS`` is
pinned both ways: a dotted name that is neither the document's own nor
listed fails, and a listed field path that no text names fails.

The texts say "endpoint" only as "this endpoint" or "this one endpoint",
whatever the case.

Every tool and every resource of every exposure of the checkout is one
dotted name, and none is a listed field path, so the first rule refuses each
tool of the other documents of this repository.

pytest collects it from the repository root without the workflow naming it.
It reads each document with `exposure_json5`, so a rule reads the document's
structure, whatever json5 form a key or a string takes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from exposure_families import FRAMEWORK, documents_under, texts, tool_names, values_of
from exposure_json5 import REPOSITORY_ROOT, document_name, exposure_documents, read_json5

# The directory of the robots' documents, and the document it holds.
ROBOT_DIRECTORY = "robot"
ROBOT_DOCUMENT = "robot/robot_control.json5"

# The field paths of an answer that the robots' texts name, each a dotted
# name that is no tool and no resource: where the header of a picture names
# its frame and how its depth is aligned, and where the listing gives the
# camera names of a robot.
FIELD_PATHS = frozenset({"header.frame", "header.align_mode", "members.camera", "members.depth_camera"})

# An identifier, and two or more whole ones joined by full stops.
# `dotted_names` is the one reader of the pattern.
_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_DOTTED_NAME = re.compile(rf"(?<![A-Za-z0-9_]){_IDENTIFIER}(?:\.{_IDENTIFIER})+")

# "endpoint" where it names this endpoint, which `named_endpoints` passes.
_THIS_ENDPOINT = re.compile(r"\bthis (?:one )?endpoint\b", re.IGNORECASE)
_ENDPOINT = re.compile(r"\bendpoints?\b", re.IGNORECASE)
# How many characters of the text a mention shows on each side of what it
# names.
_CONTEXT = 60


@dataclass(frozen=True)
class DottedName:
    """A dotted name of a text: the name, and where it starts and ends in
    the text."""

    name: str
    start: int
    end: int


def dotted_names(text: str) -> list[DottedName]:
    """Each dotted name of `text`, in text order.

    A dotted name is two or more identifiers joined by single full stops,
    taken as long as it runs. An identifier is a letter or ``_``, then
    letters, digits and ``_``, and it is a whole word: it starts and ends
    where the letters, the digits and the ``_`` do, so ``2robot.list`` holds
    no dotted name. So:

    - a word that ends a sentence, such as ``call.`` before a space, is one
      identifier and no dotted name, and the full stop that ends a sentence
      after a dotted name is not part of it: ``robot.list.`` holds
      ``robot.list``;
    - a number such as ``0.5`` and a version such as ``v1.2`` are no dotted
      names, since ``5`` and ``2`` are no identifiers;
    - a file name such as ``robot_control.json5`` is a dotted name, and so
      are an abbreviation with an inner full stop, a host name, and the two
      words around a full stop that no space follows: a text that a model
      reads holds none of them;
    - the case is kept, so ``Robot.list`` is a dotted name and not the tool
      ``robot.list``.
    """
    return [DottedName(match.group(), match.start(), match.end()) for match in _DOTTED_NAME.finditer(text)]


def robot_documents(root: Path) -> list[Path]:
    """The exposures under ``ROBOT_DIRECTORY`` in `root`."""
    return documents_under(root, ROBOT_DIRECTORY)


def own_names(document: dict) -> frozenset[str]:
    """The name of every tool and of every resource of `document`."""
    return frozenset(tool_names(document)) | frozenset(values_of("resource", document))


def checkout_names(root: Path) -> frozenset[str]:
    """The name of every tool and of every resource of the exposures of
    `root`."""
    return frozenset(name for path in exposure_documents(root) for name in own_names(read_json5(path)))


def names_in_texts(document: dict) -> frozenset[str]:
    """Each dotted name that a text of `document` holds."""
    return frozenset(found.name for _, text in texts(document) for found in dotted_names(text))


def _shown(text: str, start: int, end: int) -> str:
    """`text` from `start` to `end`, with ``_CONTEXT`` characters on each
    side."""
    return text[max(0, start - _CONTEXT) : end + _CONTEXT]


def unknown_names(text: str, known: frozenset[str]) -> list[str]:
    """Each dotted name of `text` that `known` does not hold, with the text
    around it, in text order."""
    return [
        f"{found.name}, which is no tool and no resource of the document and no field path of FIELD_PATHS: "
        f'"{_shown(text, found.start, found.end)}"'
        for found in dotted_names(text)
        if found.name not in known
    ]


def named_endpoints(text: str) -> list[str]:
    """Each "endpoint" of `text` that is not "this endpoint" or "this one
    endpoint", with the text around it."""
    this_endpoint_ends = {match.end() for match in _THIS_ENDPOINT.finditer(text)}
    return [
        f'an endpoint other than this one: "{_shown(text, match.start(), match.end())}"'
        for match in _ENDPOINT.finditer(text)
        if match.end() not in this_endpoint_ends
    ]


def other_endpoint_mentions(path: Path, field_paths: frozenset[str]) -> list[str]:
    """Each text of `path` that names another endpoint, or a dotted name
    that is neither a name of the document nor one of `field_paths`, with
    what it names; an empty list is the rule holding."""
    document = read_json5(path)
    known = own_names(document) | field_paths
    return [
        f"{part} names {name}"
        for part, text in texts(document)
        for name in unknown_names(text, known) + named_endpoints(text)
    ]


def unused_field_paths(root: Path, field_paths: frozenset[str]) -> frozenset[str]:
    """Each path of `field_paths` that no text of a robots' document of
    `root` names."""
    named = frozenset(name for path in robot_documents(root) for name in names_in_texts(read_json5(path)))
    return field_paths - named


def test_the_checkout_has_the_robots_document_to_check() -> None:
    found = [document_name(path) for path in robot_documents(REPOSITORY_ROOT)]
    assert found == [ROBOT_DOCUMENT], f"the exposures under {ROBOT_DIRECTORY}/ are {found}: the walk is broken"


def test_the_robots_document_has_names_and_texts_to_check() -> None:
    document = read_json5(REPOSITORY_ROOT / ROBOT_DOCUMENT)
    served = own_names(document)
    expected = {"robot.list", "robot.recent_calls", "robot.move_arm", "camera.look", "robot.base_state"}
    assert expected <= served, sorted(served)
    parts = {part for part, text in texts(document) if text}
    assert parts == {"title", "instructions", "description"}, sorted(parts)
    named = names_in_texts(document)
    assert {"robot.list", "robot.stop", "robot.base_state"} <= named, sorted(named)


@pytest.mark.parametrize("path", robot_documents(REPOSITORY_ROOT), ids=document_name)
def test_robot_documents_name_no_other_endpoint(path: Path) -> None:
    mentions = other_endpoint_mentions(path, FIELD_PATHS)
    assert not mentions, (
        f"{document_name(path)}: a client can read the robots' endpoint alone, so its texts name its own tools and "
        "resources only. Write the name of a tool or of a resource as the document declares it, say what joins "
        "this endpoint to another in the texts of the other endpoint, or add the name to FIELD_PATHS when it is a "
        "field path of an answer: " + "; ".join(mentions)
    )


def test_every_field_path_is_named_by_a_text() -> None:
    unused = unused_field_paths(REPOSITORY_ROOT, FIELD_PATHS)
    assert not unused, f"no text under {ROBOT_DIRECTORY}/ names {sorted(unused)}: remove it from FIELD_PATHS"


@pytest.mark.parametrize("path", FRAMEWORK.documents(REPOSITORY_ROOT), ids=document_name)
def test_framework_guidance_names_only_tools_and_resources_of_this_hub(path: Path) -> None:
    unknown = names_in_texts(read_json5(path)) - checkout_names(REPOSITORY_ROOT)
    assert not unknown, f"{document_name(path)}: describe {sorted(unknown)} on the endpoint that serves them"


def test_every_name_of_the_checkout_is_a_dotted_name() -> None:
    names = checkout_names(REPOSITORY_ROOT)
    assert {"robot.list", "robot.base_state", "stack.join", "fleet.halt", "workflow.run"} <= names, sorted(names)
    undotted = sorted(name for name in names if [dotted.name for dotted in dotted_names(name)] != [name])
    assert not undotted, f"{undotted}: the rule of the robots' texts reads a dotted name only"


def test_no_field_path_is_a_name_of_the_checkout() -> None:
    served = FIELD_PATHS & checkout_names(REPOSITORY_ROOT)
    assert not served, f"{sorted(served)}: a tool or a resource is no field path; remove it from FIELD_PATHS"


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Call robot.list first.", ["robot.list"]),
        ("Then call robot.list.", ["robot.list"]),
        ("(header.frame), 'members.camera'", ["header.frame", "members.camera"]),
        ("End the call. Then wait.", []),
        ("The brain., planner. and navigator. tools.", []),
        ("Wait 0.5 s at [1.2, 0, 0].", []),
        ("Served since v1.2.", []),
        ("Read robot_control.json5.", ["robot_control.json5"]),
        ("A camera, e.g. the head's.", ["e.g"]),
        ("The arm moves.Then it rests.", ["moves.Then"]),
        ("Robot.list names them.", ["Robot.list"]),
        ("Call robot.list_all.", ["robot.list_all"]),
        ("Call my.robot.list.", ["my.robot.list"]),
        ("Call 2robot.list.", []),
        ("At 0.5.robot.list.3 too.", ["robot.list"]),
    ],
    ids=[
        "name inside a sentence",
        "name before the full stop of a sentence",
        "names between punctuation",
        "word that ends a sentence",
        "prefix of a family of tools",
        "numbers",
        "version",
        "file name",
        "abbreviation",
        "full stop with no space after it",
        "upper case",
        "longer last identifier",
        "longer name",
        "identifier that is not whole",
        "name between numbers",
    ],
)
def test_the_dotted_names_of_a_text(text: str, names: list[str]) -> None:
    found = dotted_names(text)
    assert [dotted.name for dotted in found] == names
    assert [text[dotted.start : dotted.end] for dotted in found] == names


_ROBOT_DOCUMENT = """// A robots' exposure whose texts name its own tools, its resource and a
// listed field path.
{
  peppy_schema: "mcp_exposure/v1",
  manifest: { name: "robot_arm", tag: "v1" },
  server: {
    title: "Robots",
    instructions: "Every robot of the stack, by name on this one endpoint. Call robot.list first. This endpoint's tools take robot.",
  },
  call_record: {
    tool: "robot.recent_calls",
    description: "List the last calls of this endpoint that could change a robot's state.",
    keep: 200,
  },
  robots: {
    list: {
      tool: "robot.list",
      description: "List every robot of the stack.",
    },
  },
  targets: {
    camera: {
      contract: { name: "rgb_camera", tag: "v1" },
      topics: [
        { member: "frames", resource: "camera.latest_frame",
          description: "The newest picture of a camera of the robot, in the frame header.frame names." },
      ],
      services: [
        { member: "look", tool: "camera.look",
          description: "Look through a camera of the robot, as camera.latest_frame shows it 0.5 s later.",
          operation: "read_only", deadline_ms: 2000 },
      ],
    },
  },
}
"""

# The field paths of an answer that the texts of ``_ROBOT_DOCUMENT`` name.
_FIELD_PATHS = frozenset({"header.frame"})


def write_robot_document(root: Path, document: str) -> Path:
    """Writes `document` under ``ROBOT_DIRECTORY`` in `root`: its path."""
    (root / ROBOT_DIRECTORY).mkdir()
    path = root / ROBOT_DIRECTORY / "robot.json5"
    path.write_text(document, encoding="utf-8")
    return path


def test_a_robot_document_that_names_its_own_names_passes(tmp_path: Path) -> None:
    path = write_robot_document(tmp_path, _ROBOT_DOCUMENT)
    assert robot_documents(tmp_path) == [path]
    document = read_json5(path)
    assert own_names(document) == {"robot.recent_calls", "robot.list", "camera.latest_frame", "camera.look"}
    assert names_in_texts(document) == {"robot.list", "camera.latest_frame", "header.frame"}
    assert other_endpoint_mentions(path, _FIELD_PATHS) == []
    assert unused_field_paths(tmp_path, _FIELD_PATHS) == set()


@pytest.mark.parametrize(
    ("before", "after", "mention"),
    [
        (
            "Call robot.list first.",
            "Call robot.list first; their names are the names workflow.run binds.",
            "instructions names workflow.run, ",
        ),
        (
            "Look through a camera of the robot,",
            "Look through a camera of a robot of stack.list. It shows the picture,",
            "description names stack.list, ",
        ),
        (
            "Call robot.list first.",
            "Call robot.list_all first.",
            "instructions names robot.list_all, ",
        ),
        (
            "Call robot.list first.",
            "Call Robot.list first.",
            "instructions names Robot.list, ",
        ),
        (
            "in the frame header.frame names.",
            "taken at the time header.stamp gives.",
            "description names header.stamp, ",
        ),
        (
            "Call robot.list first.",
            "Call robot.list first, as robot_control.json5 says.",
            "instructions names robot_control.json5, ",
        ),
        (
            "Call robot.list first.",
            "Call robot.list first, and prefer it over any workflow endpoint.",
            "instructions names an endpoint other than this one",
        ),
        (
            "could change a robot's state.",
            "could change a robot's state, not the calls of the framework's ENDPOINT.",
            "description names an endpoint other than this one",
        ),
        ('title: "Robots"', 'title: "Robots and their endpoints"', "title names an endpoint other than this one"),
    ],
    ids=[
        "tool of another document in the instructions",
        "tool of another document that ends a sentence of a description",
        "name longer than a tool of the document",
        "tool of the document in another case",
        "field path that is not listed",
        "file name",
        "workflow endpoint in the instructions",
        "framework endpoint in a description, upper case",
        "endpoints in the title",
    ],
)
def test_a_text_that_names_another_endpoint_is_caught(tmp_path: Path, before: str, after: str, mention: str) -> None:
    assert before in _ROBOT_DOCUMENT
    path = write_robot_document(tmp_path, _ROBOT_DOCUMENT.replace(before, after))
    mentions = other_endpoint_mentions(path, _FIELD_PATHS)
    assert len(mentions) == 1, mentions
    assert mentions[0].startswith(mention), mentions[0]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Call robot.list first.", "Call robot.list first. Then end the call. The camera. tools take camera."),
        ("Call robot.list first.", "First call robot.list."),
        ("Call robot.list first.", "Call robot.list first, 1.5 s or more after a start, since v1.2."),
        ("in the frame header.frame names.", "in the frame named in header.frame."),
    ],
    ids=[
        "words that end a sentence",
        "tool of the document that ends a sentence",
        "number and version",
        "listed field path that ends a sentence",
    ],
)
def test_a_text_that_names_no_other_endpoint_passes(tmp_path: Path, before: str, after: str) -> None:
    assert before in _ROBOT_DOCUMENT
    path = write_robot_document(tmp_path, _ROBOT_DOCUMENT.replace(before, after))
    assert other_endpoint_mentions(path, _FIELD_PATHS) == []
    assert unused_field_paths(tmp_path, _FIELD_PATHS) == set()


def test_a_listed_field_path_that_no_text_names_is_unused(tmp_path: Path) -> None:
    assert unused_field_paths(tmp_path, _FIELD_PATHS) == _FIELD_PATHS
    write_robot_document(tmp_path, _ROBOT_DOCUMENT)
    assert unused_field_paths(tmp_path, _FIELD_PATHS | {"header.stamp"}) == {"header.stamp"}


def test_each_unknown_name_is_named_in_text_order_with_its_text() -> None:
    mentions = unknown_names("Call stack.list, then workflow.run, then robot.list.", frozenset({"robot.list"}))
    assert len(mentions) == 2, mentions
    assert mentions[0].startswith("stack.list, "), mentions[0]
    assert '"Call stack.list, then workflow.run, then robot.list."' in mentions[0], mentions[0]
    assert mentions[1].startswith("workflow.run, "), mentions[1]


@pytest.mark.parametrize(
    "text",
    [
        "Every robot, on this one endpoint.",
        "This endpoint's instructions say it.",
        "The calls of THIS ENDPOINT.",
    ],
)
def test_this_endpoint_is_not_another_endpoint(text: str) -> None:
    assert named_endpoints(text) == []


def test_each_other_endpoint_is_named_once_with_its_text() -> None:
    mentions = named_endpoints("On this endpoint, not the workflows' endpoint or the framework's endpoint.")
    assert len(mentions) == 2, mentions
    assert "workflows' endpoint" in mentions[0], mentions[0]
    assert "framework's endpoint" in mentions[1], mentions[1]
