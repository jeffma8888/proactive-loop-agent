"""Black-box oracle (foundry iter 632): the human `pla signals` view escapes control chars.

Untrusted workspace text (a TODO line, a notes heading, a file name) must not be able
to drive the operator's terminal. The human view renders every C0 (except TAB), DEL
and C1 code point in a signal's ``summary`` and ``path`` as a visible ``\\xNN`` escape
(two lowercase hex digits). ``--json`` keeps the RAW strings, so ``--baseline``
identities and snapshot documents are unchanged; ``--from-snapshot`` replay is escaped
because the escaping lives in the renderer.

Hostile fixtures are built in ``tmp_path`` from ``"\\x1b"`` escapes in Python source
only, so no raw control byte ever enters a tracked file. No assertion depends on the
mtime-windowed ``recent_file`` kind (every hostile run filters ``--kind todo``/``note``).
Every CLI call runs in a subprocess under ``timeout=``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TIMEOUT_S = 30
REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "examples" / "fixture_workspace"
HOSTILE_TODO = "# TODO: hi \x1b]0;pwned\x07 \x1b[2J end\n"
ESCAPED_TODO = "TODO: hi \\x1b]0;pwned\\x07 \\x1b[2J end"
# C0 minus TAB, DEL, C1: the set the spec says must never reach stdout raw.
CONTROL = [chr(c) for c in range(0x00, 0x20) if c != 0x09] + ["\x7f"] + [
    chr(c) for c in range(0x80, 0xA0)
]
CONTROL_RE = re.compile("[" + "".join(re.escape(c) for c in CONTROL if c != "\n") + "]")


def _pla(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, "-m", "proactive_loop", *args, "--state-dir", str(cwd / "state")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=TIMEOUT_S,
            check=False,
            cwd=str(cwd),
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - only on regression
        pytest.fail(f"`pla {' '.join(args)}` did not return within {TIMEOUT_S}s: {exc}")


def _assert_no_raw_controls(stdout: str) -> None:
    hits = sorted({hex(ord(c)) for c in CONTROL_RE.findall(stdout)})
    assert hits == [], f"raw control code points on stdout: {hits}\n{stdout!r}"


def _hostile_ws(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    (ws / "notes").mkdir(parents=True)
    (ws / "t.py").write_text(HOSTILE_TODO, encoding="utf-8")
    (ws / "notes" / "n.md").write_text("# Head \x1b[31mred\n\nbody\n", encoding="utf-8")
    (ws / "a\x1bb.py").write_text("# TODO: in name\n", encoding="utf-8")
    (ws / "u.py").write_text("# TODO: uni é 日本語 🙂 plain ascii\n", encoding="utf-8")
    return ws


def _todo_lines(stdout: str) -> list[str]:
    return [ln for ln in stdout.splitlines() if ln.startswith("  todos ")]


def _snapshot_doc(tmp_path: Path, summary: str, path: str) -> Path:
    doc: dict[str, Any] = {
        "workspace_root": "ws",
        "signals": [
            {
                "source": "todos",
                "kind": "todo",
                "summary": summary,
                "detail": summary,
                "path": path,
                "weight": 1.0,
            }
        ],
    }
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "empty").mkdir(exist_ok=True)
    return snap


def test_b1_todo_line_escaped(tmp_path: Path) -> None:
    ws = _hostile_ws(tmp_path)
    proc = _pla(["signals", "--workspace", str(ws), "--kind", "todo"], tmp_path)
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    assert "\x1b" not in proc.stdout and "\x07" not in proc.stdout, repr(proc.stdout)
    _assert_no_raw_controls(proc.stdout)
    assert f"{ESCAPED_TODO} -> t.py:1" in proc.stdout, proc.stdout


def test_b2_notes_heading_escaped(tmp_path: Path) -> None:
    ws = _hostile_ws(tmp_path)
    proc = _pla(["signals", "--workspace", str(ws), "--kind", "note"], tmp_path)
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    assert "\x1b" not in proc.stdout, repr(proc.stdout)
    assert "Head \\x1b[31mred -> notes/n.md" in proc.stdout, proc.stdout


def test_b3_b5_path_suffix_escaped_printable_untouched(tmp_path: Path) -> None:
    ws = _hostile_ws(tmp_path)
    proc = _pla(["signals", "--workspace", str(ws), "--kind", "todo"], tmp_path)
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    _assert_no_raw_controls(proc.stdout)
    assert "TODO: in name -> a\\x1bb.py:1" in proc.stdout, proc.stdout
    # Behaviour 5 rides here (item budget): printable non-ASCII is untouched.
    assert "TODO: uni é 日本語 🙂 plain ascii -> u.py:1" in proc.stdout, proc.stdout


def test_b3_escape_format_tab_kept_one_line_per_signal(tmp_path: Path) -> None:
    # CR/LF cannot survive the todo collector's line split, so the arm uses a
    # recorded snapshot document (spec behaviour 6 renders replay the same way).
    summary = "A\tB\rC\nD\x7fE\x9bF\x00G\x1fH"
    snap = _snapshot_doc(tmp_path, summary, "p\x0d\x0aq.py:1")
    proc = _pla(
        ["signals", "--workspace", str(tmp_path / "empty"), "--from-snapshot", str(snap)],
        tmp_path,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    _assert_no_raw_controls(proc.stdout)
    lines = _todo_lines(proc.stdout)
    assert len(lines) == 1, proc.stdout
    assert lines[0].endswith(
        "A\tB\\x0dC\\x0aD\\x7fE\\x9bF\\x00G\\x1fH -> p\\x0d\\x0aq.py:1"
    ), repr(lines[0])


def test_b4_json_carries_raw_strings(tmp_path: Path) -> None:
    ws = _hostile_ws(tmp_path)
    proc = _pla(["signals", "--workspace", str(ws), "--json", "--kind", "todo"], tmp_path)
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    assert "\\u001b" in proc.stdout and "\\\\x1b" not in proc.stdout, proc.stdout
    sigs = {s["path"]: s for s in json.loads(proc.stdout)["signals"]}
    assert sigs["t.py:1"]["summary"] == HOSTILE_TODO.strip()[2:], sigs["t.py:1"]
    assert "a\x1bb.py:1" in sigs, sorted(sigs)


def test_b5_clean_fixture_human_view_unescaped(tmp_path: Path) -> None:
    # Clean workspace: every JSON summary/path appears verbatim and no escape is
    # introduced (the byte-identical-to-HEAD claim is checked by the red control).
    human = _pla(["signals", "--workspace", str(FIXTURE)], tmp_path)
    raw = _pla(["signals", "--workspace", str(FIXTURE), "--json"], tmp_path)
    assert human.returncode == 0 and raw.returncode == 0, (human.stderr, raw.stderr)
    assert "\\x" not in human.stdout, human.stdout
    for sig in json.loads(raw.stdout)["signals"]:
        # A path-less signal (e.g. working_tree in a clone) renders with no suffix.
        line = sig["summary"] if sig.get("path") is None else f"{sig['summary']} -> {sig['path']}"
        assert line in human.stdout, sig


def test_b6_replay_escaped_json_raw(tmp_path: Path) -> None:
    snap = _snapshot_doc(tmp_path, "TODO: replay \x1b]52;c;ZXZpbA==\x07 x", "r.py:3")
    args = ["signals", "--workspace", str(tmp_path / "empty"), "--from-snapshot", str(snap)]
    human = _pla(args, tmp_path)
    assert human.returncode == 0, (human.returncode, human.stderr)
    _assert_no_raw_controls(human.stdout)
    assert "TODO: replay \\x1b]52;c;ZXZpbA==\\x07 x -> r.py:3" in human.stdout, human.stdout
    raw = _pla([*args, "--json"], tmp_path)
    assert raw.returncode == 0, (raw.returncode, raw.stderr)
    (sig,) = json.loads(raw.stdout)["signals"]
    assert sig["summary"] == "TODO: replay \x1b]52;c;ZXZpbA==\x07 x", sig


def test_b7_pure_helper() -> None:
    from proactive_loop import cli

    f = getattr(cli, "_printable")
    assert f("a\x1bb") == "a\\x1bb"
    assert f("a\tb") == "a\tb"
    assert f("\x9b") == "\\x9b"
    assert f("é日🙂") == "é日🙂"
    assert f("") == ""
    every = "".join(CONTROL) + "\t|plain é"
    out = f(every)
    assert out == "".join(f"\\x{ord(c):02x}" for c in CONTROL) + "\t|plain é", out
    assert f(out) == out
    assert f(f("x\x1b\r\n\x85y")) == f("x\x1b\r\n\x85y") == "x\\x1b\\x0d\\x0a\\x85y"


def test_b8_fail_on_kind_gate_unchanged(tmp_path: Path) -> None:
    ws = _hostile_ws(tmp_path)
    proc = _pla(["signals", "--workspace", str(ws), "--fail-on-kind", "todo"], tmp_path)
    assert proc.returncode == 5, (proc.returncode, proc.stderr)
    assert "gate: fail-on-kind tripped -- todo=3" in proc.stderr.splitlines(), proc.stderr
    assert "\x1b" not in proc.stdout, repr(proc.stdout)
    assert f"{ESCAPED_TODO} -> t.py:1" in proc.stdout, proc.stdout


def test_b9_readme_documents_escaping_below_marker() -> None:
    text = (REPO / "README.md").read_text(encoding="utf-8")
    marker = text.index("PORTFOLIO INTRO")
    below = text[marker:]
    anchor = below.index("The content collectors (`todos`, `merge_conflict`")
    para_start = below.index("\n\n", anchor) + 2
    nxt = below[para_start:].split("\n\n", 1)[0]
    assert "`pla signals`" in nxt and "\\xNN" in nxt and "TAB" in nxt, nxt
    assert "--json" in nxt and "raw" in nxt, nxt
    assert "\\xNN" not in text[:marker]
