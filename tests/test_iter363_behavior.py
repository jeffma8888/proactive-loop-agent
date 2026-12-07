"""Black-box oracle (foundry iter 630): content collectors skip escaping FILE symlinks.

PERCEIVE must honour the same workspace boundary the ACT sandbox enforces: a file
symlink inside the workspace whose target resolves OUTSIDE it must never have its
content turned into a signal (todo, merge_conflict, syntax_error, broken_link,
note, dependency). In-workspace links are still read. Every CLI call runs in a
subprocess under ``timeout=``. All fixtures live in ``tmp_path``; no assertion
depends on mtime-windowed kinds' content (``recent_file`` is only checked by name).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(
    not hasattr(os, "symlink"), reason="os.symlink unavailable on this platform"
)

TIMEOUT_S = 30
OUTSIDE_TODO = "# TODO: outside secret plan\n"
INSIDE_TODO = "# TODO: inside plan\n"
CONTENT_KINDS = {"todo", "merge_conflict", "syntax_error", "broken_link", "note", "dependency"}
CONFLICT = "<<<<<<< HEAD\na = 1\n=======\na = 2\n>>>>>>> other\n"
PYPROJECT = '[project]\nname = "x"\nversion = "0"\ndependencies = ["requests>=2"]\n'


def _pla(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, "-m", "proactive_loop", *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
            cwd=str(cwd),
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - only on regression
        pytest.fail(f"`pla {' '.join(args)}` did not return within {TIMEOUT_S}s: {exc}")


def _signals_raw(workspace: str, cwd: Path) -> str:
    proc = _pla(
        ["signals", "--workspace", workspace, "--json", "--state-dir", str(cwd / "state")],
        cwd,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    assert "Traceback" not in proc.stderr, proc.stderr
    return proc.stdout


def _signals(workspace: str, cwd: Path) -> list[dict[str, Any]]:
    sigs = json.loads(_signals_raw(workspace, cwd))["signals"]
    assert isinstance(sigs, list)
    return sigs


def _cites(sig: dict[str, Any], needle: str) -> bool:
    return needle in str(sig.get("path", "")) or needle in str(sig.get("summary", ""))


def _content(sigs: list[dict[str, Any]], kind: str | None = None) -> list[dict[str, Any]]:
    kinds = CONTENT_KINDS if kind is None else {kind}
    return [s for s in sigs if s.get("kind") in kinds]


def _todo_summaries(sigs: list[dict[str, Any]]) -> list[str]:
    # Rendered as the human `pla signals` line does: "<summary> -> <path>".
    return [f"{s.get('summary', '')} -> {s.get('path', '')}"
            for s in sigs if s.get("kind") == "todo"]


def _git_ws(ws: Path) -> Path:
    ws.mkdir(parents=True)
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    for cmd in (["git", "init", "-q"], ["git", "commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(cmd, cwd=str(ws), env=env, check=True, capture_output=True,
                       timeout=TIMEOUT_S)
    return ws


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    ws = _git_ws(tmp_path / "ws")
    out = tmp_path / "out"
    out.mkdir()
    return ws, out


def _link(link: Path, target: Path | str) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, link)


# ---- B1-B6: each content collector refuses an escaping file symlink ----------

def test_b1_todo_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "secret.py").write_text(OUTSIDE_TODO, encoding="utf-8")
    _link(ws / "link.py", out / "secret.py")
    sigs = _signals(str(ws), tmp_path)
    assert not [t for t in _todo_summaries(sigs) if "outside secret plan" in t]
    assert not [s for s in _content(sigs) if _cites(s, "outside secret plan")]


def test_b2_merge_conflict_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "c.py").write_text(CONFLICT, encoding="utf-8")
    _link(ws / "c.py", out / "c.py")
    sigs = _signals(str(ws), tmp_path)
    assert not [s for s in _content(sigs, "merge_conflict") if _cites(s, "c.py")]


def test_b3_syntax_error_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "bad.py").write_text("def (:\n", encoding="utf-8")
    _link(ws / "bad.py", out / "bad.py")
    sigs = _signals(str(ws), tmp_path)
    assert not [s for s in _content(sigs, "syntax_error") if _cites(s, "bad.py")]


def test_b4_broken_link_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "d.md").write_text("[x](missing.md)\n", encoding="utf-8")
    _link(ws / "doc.md", out / "d.md")
    sigs = _signals(str(ws), tmp_path)
    assert not [s for s in _content(sigs, "broken_link") if _cites(s, "doc.md")]


def test_b5_note_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "n.md").write_text("# Heading\n\nouter para text\n", encoding="utf-8")
    (ws / "notes").mkdir()
    _link(ws / "notes" / "n.md", out / "n.md")
    sigs = _signals(str(ws), tmp_path)
    notes = _content(sigs, "note")
    assert not [s for s in notes if _cites(s, "n.md") or _cites(s, "Heading")], notes
    assert not [s for s in _content(sigs) if _cites(s, "outer para text")]


def test_b5_control_real_note_is_read(tmp_path: Path) -> None:
    # Positive control so B5 cannot pass merely because notes are never emitted.
    ws, _ = _fixture(tmp_path)
    (ws / "notes").mkdir()
    (ws / "notes" / "n.md").write_text("# Heading\n\nouter para text\n", encoding="utf-8")
    notes = _content(_signals(str(ws), tmp_path), "note")
    assert [s for s in notes if _cites(s, "n.md")], notes


def test_b6_dependency_manifest_through_escaping_link_absent(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    _link(ws / "pyproject.toml", out / "pyproject.toml")
    linked = _content(_signals(str(ws), tmp_path), "dependency")
    assert linked == [], linked
    # Positive control: the same manifest as a real file IS a dependency signal.
    real = _git_ws(tmp_path / "real")
    (real / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    assert _content(_signals(str(real), tmp_path), "dependency")


# ---- B7-B9: in-workspace links, full resolution, root spelling --------------

def _inside_fixture(tmp_path: Path) -> tuple[Path, Path]:
    ws, out = _fixture(tmp_path)
    (ws / "real.py").write_text(INSIDE_TODO, encoding="utf-8")
    _link(ws / "alias.py", "real.py")
    (out / "secret.py").write_text(OUTSIDE_TODO, encoding="utf-8")
    _link(ws / "link.py", out / "secret.py")
    return ws, out


def test_b7_in_workspace_alias_still_read(tmp_path: Path) -> None:
    ws, _ = _inside_fixture(tmp_path)
    todos = _todo_summaries(_signals(str(ws), tmp_path))
    assert "TODO: inside plan -> real.py:1" in todos, todos
    assert "TODO: inside plan -> alias.py:1" in todos, todos
    assert not [t for t in todos if "outside secret plan" in t], todos


def test_b8_chain_resolves_fully(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "x.py").write_text("# TODO: chained outside\n", encoding="utf-8")
    _link(ws / "b.py", out / "x.py")
    _link(ws / "a.py", ws / "b.py")
    sigs = _signals(str(ws), tmp_path)
    assert not [t for t in _todo_summaries(sigs) if "chained outside" in t]
    assert not [s for s in _content(sigs) if _cites(s, "chained outside")]


def test_b9_symlinked_root_spelling(tmp_path: Path) -> None:
    ws, _ = _inside_fixture(tmp_path)
    wslink = tmp_path / "wslink"
    os.symlink(ws, wslink)
    todos = _todo_summaries(_signals(str(wslink), tmp_path))
    assert "TODO: inside plan -> real.py:1" in todos, todos
    assert "TODO: inside plan -> alias.py:1" in todos, todos
    assert not [t for t in todos if "outside secret plan" in t], todos


def test_b9_dot_and_absolute_spelling_identical_todos(tmp_path: Path) -> None:
    ws, _ = _inside_fixture(tmp_path)

    def todo_json(spelling: str) -> str:
        sigs = json.loads(_signals_raw(spelling, tmp_path))["signals"]
        return json.dumps([s for s in sigs if s.get("kind") == "todo"], sort_keys=True)

    base = todo_json("ws")
    assert "inside plan" in base
    assert todo_json("ws/.") == base
    assert todo_json(str(ws.resolve())) == base


# ---- B10: fail-open on loops and dangling links ------------------------------

def test_b10_loop_and_dangling_fail_open(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (ws / "real.py").write_text(INSIDE_TODO, encoding="utf-8")
    _link(ws / "loop.py", ws / "loop2.py")
    _link(ws / "loop2.py", ws / "loop.py")
    _link(ws / "gone.py", out / "nowhere.py")
    _link(ws / "notes" / "gone.md", out / "nowhere.md")
    _link(ws / "pyproject.toml", out / "nowhere.toml")
    sigs = _signals(str(ws), tmp_path)  # asserts rc 0 and no Traceback
    bad = [s for s in _content(sigs)
           if any(_cites(s, n) for n in ("loop.py", "loop2.py", "gone.py", "gone.md",
                                         "nowhere"))]
    assert bad == [], bad
    assert "TODO: inside plan -> real.py:1" in _todo_summaries(sigs)
    # The human renderer must fail open too.
    proc = _pla(["signals", "--workspace", str(ws), "--state-dir", str(tmp_path / "s2")],
                tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "Traceback" not in proc.stderr


# ---- B11: no stale memo across a retarget (in-process) -----------------------

def test_b11_retarget_not_cached(tmp_path: Path) -> None:
    from proactive_loop.cli import _collect

    ws, out = _fixture(tmp_path)
    (ws / "real.py").write_text(INSIDE_TODO, encoding="utf-8")
    (out / "secret.py").write_text(OUTSIDE_TODO, encoding="utf-8")
    flip = ws / "flip.py"
    os.symlink(ws / "real.py", flip)
    first = [f"{s.summary} -> {s.path}" for s in _collect(ws).signals if s.kind == "todo"]
    assert "TODO: inside plan -> flip.py:1" in first, first
    flip.unlink()
    os.symlink(out / "secret.py", flip)
    second = [f"{s.summary} -> {s.path}" for s in _collect(ws).signals if s.kind == "todo"]
    assert not [t for t in second if "outside secret plan" in t], second
    assert "TODO: inside plan -> real.py:1" in second, second


# ---- B12: helper contract ----------------------------------------------------

def test_b12_resolves_within_contract(tmp_path: Path) -> None:
    import inspect

    from proactive_loop.collectors.base import resolves_within

    params = list(inspect.signature(resolves_within).parameters)
    assert params == ["path", "root"], params
    ws, out = _fixture(tmp_path)
    (ws / "real.py").write_text("x\n", encoding="utf-8")
    (out / "o.py").write_text("x\n", encoding="utf-8")
    _link(ws / "alias.py", "real.py")
    _link(ws / "esc.py", out / "o.py")
    _link(ws / "dang.py", out / "none.py")
    _link(ws / "l1.py", ws / "l2.py")
    _link(ws / "l2.py", ws / "l1.py")
    wslink = tmp_path / "wslink"
    os.symlink(ws, wslink)

    assert resolves_within(ws / "real.py", ws) is True
    assert resolves_within(ws / "alias.py", ws) is True
    assert resolves_within(wslink / "alias.py", wslink) is True
    assert resolves_within(wslink / "real.py", wslink) is True
    assert resolves_within(ws / "esc.py", ws) is False
    assert resolves_within(wslink / "esc.py", wslink) is False
    assert resolves_within(ws / "dang.py", ws) is False
    assert resolves_within(ws / "l1.py", ws) is False


# ---- B13: name-only listings unchanged ---------------------------------------

def test_b13_name_listings_still_see_link(tmp_path: Path) -> None:
    ws, out = _fixture(tmp_path)
    (out / "secret.py").write_text(OUTSIDE_TODO, encoding="utf-8")
    _link(ws / "link.py", out / "secret.py")
    sigs = _signals(str(ws), tmp_path)
    wt = [s for s in sigs if s.get("kind") == "working_tree" and _cites(s, "link.py")]
    assert wt, [s for s in sigs if s.get("kind") == "working_tree"]
    # recent_file is mtime-windowed: a freshly created link is inside any window,
    # so it must be listed by NAME (never its content).
    rf = [s for s in sigs if s.get("kind") == "recent_file" and _cites(s, "link.py")]
    assert rf, [s for s in sigs if s.get("kind") == "recent_file"]


# ---- B14: README sentence below the human-owned marker ------------------------

def test_b14_readme_documents_boundary_below_marker() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    marker = readme.index("PORTFOLIO INTRO")
    start = readme.index("### L2 perception surface")
    assert start > marker
    nxt = readme.find("\n## ", start + 1)
    nxt3 = readme.find("\n### ", start + 1)
    ends = [i for i in (nxt, nxt3) if i != -1]
    section = readme[start: min(ends) if ends else len(readme)].lower()
    assert "symlink" in section, "L2 perception section must document the symlink boundary"
    assert "outside" in section and "workspace" in section
    head = readme[:marker].lower()
    assert "resolves outside" not in head
