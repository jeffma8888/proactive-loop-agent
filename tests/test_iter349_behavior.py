"""Black-box oracle for foundry iter 614 (factory iter 349): the five collector
content-digest memos (``todos``, ``merge_conflict``, ``syntax_error`` x2, ``broken_link``)
share ONE FIFO eviction body, ``collectors.base._remember_fifo``, instead of five
hand-copied ``while len(M) >= cap: del M[next(iter(M))]`` loops.

Behaviour is unchanged: FIFO order, ``cap <= 0`` retains nothing, each module's cap is
read at CALL time (so a monkeypatched ``*_MEMO_MAX_ENTRIES`` still takes effect), and the
per-file item skips of ``todos`` / ``broken_link`` still apply.

The module collects NO item: ``iter614_one_fifo_memo_body`` is hosted by test_iter338's
``test_b7_cap_fifo_and_zero_cap`` because the suite sits on test_iter270's binding item
wall. No network, no wall clock, no subprocess.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from proactive_loop.collectors import base, broken_link, merge_conflict, syntax_error, todos

REPO = Path(__file__).resolve().parents[1]
COLLECTORS = Path(base.__file__).resolve().parent
ROADMAP = REPO / "ROADMAP.md"
ROW_PREFIX = "- #399 "
WRAPPERS = {
    "todos.py": ("_remember_items",),
    "merge_conflict.py": ("_remember_count",),
    "syntax_error.py": ("_remember_vouch", "_remember_verdict"),
    "broken_link.py": ("_remember_refs",),
}


def _is_fifo_evict(node: ast.AST) -> bool:
    """``del X[next(iter(X))]`` -- the hand-copied eviction statement."""
    if not (isinstance(node, ast.Delete) and len(node.targets) == 1):
        return False
    target = node.targets[0]
    if not isinstance(target, ast.Subscript):
        return False
    call = target.slice
    return (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "next"
        and len(call.args) == 1
        and isinstance(call.args[0], ast.Call)
        and isinstance(call.args[0].func, ast.Name)
        and call.args[0].func.id == "iter"
    )


def _b1_exactly_one_eviction_body() -> None:
    sites: list[str] = []
    for path in sorted(COLLECTORS.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                sites += [f"{path.name}:{fn.name}" for n in ast.walk(fn) if _is_fifo_evict(n)]
    assert sites == ["base.py:_remember_fifo"], f"B1: FIFO eviction sites {sites}"


def _b2_wrappers_delegate() -> None:
    for fname, names in WRAPPERS.items():
        tree = ast.parse((COLLECTORS / fname).read_text(encoding="utf-8"))
        fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        for name in names:
            body = fns[name]
            calls = [
                n
                for n in ast.walk(body)
                if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "_remember_fifo"
            ]
            assert len(calls) == 1, f"B2: {fname}:{name} calls _remember_fifo {len(calls)}x"
            loops = any(isinstance(n, ast.While) for n in ast.walk(body))
            assert not loops, f"B2: {fname}:{name} loops"


def _b3_helper_semantics() -> None:
    memo: dict[str, int] = {}
    for i, key in enumerate("abcde"):
        base._remember_fifo(memo, key, i, 3)
    assert list(memo.items()) == [("c", 2), ("d", 3), ("e", 4)], f"B3: FIFO order {memo}"
    base._remember_fifo(memo, "c", 9, 3)
    assert list(memo.items()) == [("d", 3), ("e", 4), ("c", 9)], f"B3: re-insert {memo}"
    for cap in (0, -1):
        empty: dict[str, int] = {}
        base._remember_fifo(empty, "a", 1, cap)
        assert empty == {}, f"B3: cap {cap} retained {empty}"


def _b4_call_time_caps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(merge_conflict, "_MARKER_MEMO", {})
    monkeypatch.setattr(merge_conflict, "MERGE_CONFLICT_MEMO_MAX_ENTRIES", 1)
    merge_conflict._remember_count(b"x", 1)
    merge_conflict._remember_count(b"y", 2)
    assert merge_conflict._MARKER_MEMO == {b"y": 2}, "B4: merge_conflict cap not read at call time"
    monkeypatch.setattr(merge_conflict, "_MARKER_MEMO", {})
    monkeypatch.setattr(merge_conflict, "MERGE_CONFLICT_MEMO_MAX_ENTRIES", 2)
    for i, key in enumerate((b"x", b"y", b"z")):
        merge_conflict._remember_count(key, i)
    got = list(merge_conflict._MARKER_MEMO.items())
    assert got == [(b"y", 1), (b"z", 2)], f"B4: wrapper FIFO order {got}"

    monkeypatch.setattr(syntax_error, "_PARSE_MEMO", {})
    monkeypatch.setattr(syntax_error, "PARSE_MEMO_MAX_ENTRIES", 0)
    syntax_error._remember_verdict(b"x", None)  # type: ignore[arg-type]
    assert syntax_error._PARSE_MEMO == {}, "B4: syntax_error cap 0 retained a verdict"

    monkeypatch.setattr(todos, "_TODO_MEMO", {})
    monkeypatch.setattr(todos, "TODO_MEMO_MAX_ITEMS_PER_FILE", 1)
    todos._remember_items(b"big", ("i1", "i2"))  # type: ignore[arg-type]
    todos._remember_items(b"ok", ("i1",))  # type: ignore[arg-type]
    assert list(todos._TODO_MEMO) == [b"ok"], "B4: todos per-file skip lost"

    monkeypatch.setattr(broken_link, "_BROKEN_LINK_MEMO", {})
    monkeypatch.setattr(broken_link, "BROKEN_LINK_MEMO_MAX_LINKS_PER_FILE", 0)
    broken_link._remember_refs(b"x", ("r",))  # type: ignore[arg-type]
    assert broken_link._BROKEN_LINK_MEMO == {}, "B4: broken_link per-file skip lost"


def _b5_roadmap_row() -> None:
    lines = ROADMAP.read_text(encoding="utf-8").splitlines()
    rows = [ln for ln in lines if ln.startswith(ROW_PREFIX)]
    assert len(rows) == 1 and rows[0].endswith("(foundry iter 327)"), f"B5: rows {rows}"


def iter614_one_fifo_memo_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """B1-B5; hosted by test_iter338::test_b7_cap_fifo_and_zero_cap."""
    _b1_exactly_one_eviction_body()
    _b2_wrappers_delegate()
    _b3_helper_semantics()
    _b4_call_time_caps(monkeypatch)
    _b5_roadmap_row()


def test_iter614_one_fifo_memo_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter614_one_fifo_memo_body(monkeypatch)
