"""Black-box oracle (foundry iter 634): README ACT tool table == ``pla tools`` text.

The README section "ACT sandbox tool allowlist" must state every tool's effect in
exactly the words the runtime prints: each ``| `name` | `access` | effect |`` row's
effect cell is byte-equal to the description ``pla tools`` (human and ``--json``)
reports for that tool. ``replace_in_file`` carries the new catalog string (with the
``in place`` phrase), ``remove_file`` / ``move_file`` name the artifacts dir rather
than the sandbox, and every other description is unchanged from the pre-iteration
catalog (a fixed literal below -- no commit sha, no ``git show`` baseline, H1).

The item budget for this iteration is ONE collected test (the gauge's
``binding_headroom`` floor), so every behaviour is a sequential assert in a single
function; each message names its spec behaviour number. Written black-box: the
CLI is driven through ``main(argv)`` and the README is read as text. No network,
no subprocess, no timing (H2), and the tracked README bytes are never written.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from proactive_loop.cli import _TOOL_CATALOG, main

README = Path(__file__).resolve().parents[1] / "README.md"
SECTION = "### ACT sandbox tool allowlist"
ROW = re.compile(r"^\| `([a-z_]+)` \| `([a-z-]+)` \| (.*?) \|\s*$")

NEW_REPLACE = (
    "Edit an existing file under the artifacts dir in place, replacing every "
    "occurrence of a literal substring."
)

# (name, access, description) as printed by ``pla tools --json`` BEFORE this
# iteration; only replace_in_file's description may differ now.
BEFORE: tuple[tuple[str, str, str], ...] = (
    ("append_file", "create-update", "Extend a file under the artifacts dir, creating it if absent."),
    ("diff_files", "read-only", "Compare two files and return a bounded unified diff (read-only)."),
    ("find_files", "read-only", "Find files by basename glob across a sandbox directory."),
    ("head_file", "read-only", "Return the first N lines of a file (a bounded top-of-file peek)."),
    ("list_files", "read-only", "List the entries of one directory in the sandbox."),
    ("move_file", "move", "Atomically rename or relocate one file within the artifacts dir."),
    ("read_file", "read-only", "Return the whole contents of a file from the sandbox."),
    (
        "read_lines",
        "read-only",
        "Return an inclusive 1-based line range [start, end] of a file (a bounded interior window).",
    ),
    ("remove_file", "delete", "Remove one file under the artifacts dir."),
    (
        "replace_in_file",
        "create-update",
        "Replace all occurrences of a literal substring in a file under the artifacts dir.",
    ),
    ("search_files", "read-only", "Grep file contents for a substring across a sandbox directory."),
    ("stat_file", "read-only", "Describe one path in a line: type, byte size, line count, extension."),
    ("tail_file", "read-only", "Return the last N lines of a file (a bounded bottom-of-file peek)."),
    ("write_file", "create-update", "Create or overwrite a file under the artifacts dir."),
)


def _section(text: str) -> str:
    start = text.index(SECTION)
    rest = text[start + len(SECTION) :]
    nxt = re.search(r"^#{1,3} ", rest, flags=re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def _rows(text: str) -> dict[str, list[tuple[str, str]]]:
    """Every ``| `name` | `access` | cell |`` row of the ACT section, by name."""
    rows: dict[str, list[tuple[str, str]]] = {}
    for line in _section(text).splitlines():
        m = ROW.match(line)
        if m:
            rows.setdefault(m.group(1), []).append((m.group(2), m.group(3).strip()))
    return rows


def _drift(readme_text: str, catalog: dict[str, tuple[str, str]]) -> list[str]:
    """Pure checker: one report line per tool whose README row disagrees."""
    rows = _rows(readme_text)
    report: list[str] = []
    for name, (access, desc) in catalog.items():
        got = rows.get(name, [])
        if len(got) != 1:
            report.append(f"{name}: {len(got)} README rows (want 1)")
        elif got[0] != (access, desc):
            report.append(f"{name}: README {got[0]!r} != catalog {(access, desc)!r}")
    return report


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    rc = main(argv)
    return rc, capsys.readouterr().out


def test_act_tool_table_effect_cells_equal_pla_tools(capsys: pytest.CaptureFixture[str]) -> None:
    before_bytes = README.read_bytes()
    text = before_bytes.decode("utf-8")
    rows = _rows(text)

    # B2 (source of truth = what the runtime prints): --json and the human view.
    rc_j, out_j = _run(["tools", "--json"], capsys)
    assert rc_j == 0, "B2: pla tools --json must exit 0"
    doc = json.loads(out_j)
    tools = doc["tools"]
    shown = {t["name"]: (t["access"], t["description"]) for t in tools}
    rc_h, out_h = _run(["tools"], capsys)
    assert rc_h == 0, "B2: pla tools must exit 0"

    # B1: one row per tool, effect cell byte-equal to the catalog description.
    catalog = {name: (str(v[0]), str(v[1])) for name, v in _TOOL_CATALOG.items()}
    assert len(catalog) == 14, f"B1: expected 14 catalog tools, got {len(catalog)}"
    assert _drift(text, catalog) == [], f"B1: README drifts from catalog: {_drift(text, catalog)}"
    assert shown == catalog, "B2: pla tools --json must report the catalog verbatim"
    for name, (access, desc) in shown.items():
        cell = rows[name][0][1]
        assert desc == cell, f"B2: --json description of {name} != README cell"
        line = re.compile(rf"^\s+{re.escape(name)}\s+{re.escape(access)}\s+{re.escape(cell)}\s*$", re.M)
        assert line.search(out_h), f"B2: human pla tools line for {name} != README cell {cell!r}"

    # B3: replace_in_file carries the new string everywhere, with `in place`.
    assert "in place" in NEW_REPLACE
    assert catalog["replace_in_file"][1] == NEW_REPLACE, "B3: catalog replace_in_file string"
    assert shown["replace_in_file"][1] == NEW_REPLACE, "B3: pla tools replace_in_file string"
    assert rows["replace_in_file"][0][1] == NEW_REPLACE, "B3: README replace_in_file cell"

    # B4: delete/move name the artifacts dir, never the sandbox (README and runtime).
    for name in ("remove_file", "move_file"):
        for where, desc in (("README", rows[name][0][1]), ("pla tools", shown[name][1])):
            assert "artifacts dir" in desc, f"B4: {where} {name} must say 'artifacts dir': {desc!r}"
            assert "sandbox" not in desc, f"B4: {where} {name} must not say 'sandbox': {desc!r}"

    # B5: schema, order and access unchanged; only replace_in_file's text moved.
    assert set(doc) == {"sandbox", "tools"}, f"B5: --json top-level keys changed: {sorted(doc)}"
    assert all(set(t) == {"name", "access", "description"} for t in tools), "B5: tool object keys"
    assert [t["name"] for t in tools] == [b[0] for b in BEFORE], "B5: tool order changed"
    for name, access, desc in BEFORE:
        assert shown[name][0] == access, f"B5: access class of {name} changed"
        if name != "replace_in_file":
            assert shown[name][1] == desc, f"B5: description of {name} changed: {shown[name][1]!r}"

    # B6: the pure checker fires on an in-memory mutation and names the tool.
    good = "| `remove_file` | `delete` | Remove one file under the artifacts dir. |"
    assert good in text, "B6: shipped remove_file row not found verbatim"
    mutated = text.replace(good, "| `remove_file` | `delete` | Remove one file from the sandbox. |")
    report = _drift(mutated, catalog)
    assert len(report) == 1 and report[0].startswith("remove_file:"), f"B6: checker report {report}"

    # B7: the intro sentence says the guard binds by description too.
    intro = _section(text).split("| tool |", 1)[0]
    assert "by description" in " ".join(intro.split()), "B7: intro must say 'by description'"

    assert README.read_bytes() == before_bytes, "B6: tracked README bytes must be untouched"
