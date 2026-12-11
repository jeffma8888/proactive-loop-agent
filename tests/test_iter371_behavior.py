"""Iteration 371 oracle (foundry iter 640): fewer ``relative_to`` calls per tick.

``todos`` must compute a file's relative path only for files that yield a todo
item, and ``test_posture`` once per walked directory holding a candidate file,
instead of once per candidate file. Every emitted signal stays byte-identical.

Black-box: the fixture is built under ``tmp_path`` and the public collectors are
driven; ``pathlib.PurePath.relative_to`` is wrapped by a scoped ``monkeypatch``
counter that delegates to the original. No timing is asserted (ship hazard H2).
One collected function (the item budget is at its floor), every failure gathered
into ``bad`` and asserted once so one red arm does not hide another.

The expected signal literals were captured by running the pre-change product
(a ``git archive`` of the parent commit) on this exact fixture. Note: spec
behaviour 4 said the ``pkg`` weight is 0.4, but the pre-change product gives 0.7
for both ``(untested)`` signals, so the measured value is pinned here.
"""

from __future__ import annotations

import inspect
from pathlib import Path, PurePath
from typing import Any

import pytest

from proactive_loop.collectors import test_posture, todos
from proactive_loop.collectors.test_posture import TestPostureCollector as PostureCollector
from proactive_loop.collectors.todos import TodoCollector, clear_todo_memo


def _build_fixture(root: Path) -> None:
    dirs = ["pkg", "pkg/sub", "tests"]
    for d in dirs:
        (root / d).mkdir(parents=True, exist_ok=True)
    for i in range(20):
        d = dirs[i % 3]
        name = f"test_m{i}.py" if d == "tests" else f"m{i}.py"
        body = f"# TODO: fix {i}\n" if i in {1, 5, 9} else f"x = {i}\n"
        (root / d / name).write_text(body, encoding="utf-8")
    (root / "top.py").write_text("y=1\n", encoding="utf-8")


def _shape(signals: Any) -> list[tuple[Any, ...]]:
    return [(s.kind, s.path, s.summary, s.source, s.weight, s.detail) for s in signals]


def test_relative_to_is_called_once_per_need_and_output_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    _build_fixture(root)
    calls = [0]
    original = PurePath.relative_to

    def counting(self: PurePath, *args: Any, **kwargs: Any) -> PurePath:
        calls[0] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PurePath, "relative_to", counting)
    bad: list[str] = []

    # B1 + B2: todos call count and unchanged output.
    clear_todo_memo()
    calls[0] = 0
    got = _shape(TodoCollector().collect(root))
    if calls[0] > 3:
        bad.append(f"B1: todos called relative_to {calls[0]} times (> 3)")
    want = [
        ("todo", f"{d}:1", f"TODO: fix {i}", "todos", 1.0, f"# TODO: fix {i}")
        for d, i in (("pkg/m9.py", 9), ("pkg/sub/m1.py", 1), ("tests/test_m5.py", 5))
    ]
    if got != want:
        bad.append(f"B2: todos output {got!r} != {want!r}")

    # B3 + B4: test_posture call count and unchanged output.
    calls[0] = 0
    got = _shape(PostureCollector().collect(root))
    if calls[0] > 4:
        bad.append(f"B3: test_posture called relative_to {calls[0]} times (> 4)")
    want_dot = (
        "test_posture", str(root), ".: 1 src, 0 test files (untested)",
        "test_posture", 0.7, "",
    )
    want = [
        want_dot,
        ("test_posture", str(root / "pkg"), "pkg: 14 src, 0 test files (untested)",
         "test_posture", 0.7, ""),
    ]
    if got != want:
        bad.append(f"B4: test_posture output {got!r} != {want!r}")

    # B5: rule (e) (test dir nested under a project) and the `.spec.` name rule.
    (root / "pkg" / "tests").mkdir()
    (root / "pkg" / "tests" / "helper.py").write_text("z=1\n", encoding="utf-8")
    (root / "pkg" / "sub" / "widget.spec.ts").write_text("1\n", encoding="utf-8")
    got = _shape(PostureCollector().collect(root))
    want = [
        want_dot,
        ("test_posture", str(root / "pkg"), "pkg: 14 src, 2 test files",
         "test_posture", 0.4, ""),
    ]
    if got != want:
        bad.append(f"B5: nested test classification {got!r} != {want!r}")

    # B6: private helper contracts.
    params = list(inspect.signature(todos._extract_todos).parameters)
    if params != ["text", "file_path", "root", "source_name"]:
        bad.append(f"B6: _extract_todos signature changed: {params}")
    outside = tmp_path / "b" / "x.py"
    items = todos._extract_todos("# TODO: t\n", outside, tmp_path / "a", "todos")
    flat = repr(items)
    if len(items) != 1 or repr(str(outside)) not in flat or repr(f"{outside}:1") not in flat:
        bad.append(f"B6: outside-root item lost its absolute path: {flat}")
    calls[0] = 0
    empty = todos._extract_todos("x = 1\n", root / "top.py", root, "todos")
    if empty != [] or calls[0] != 0:
        bad.append(f"B6: todo-free text gave {empty!r} with {calls[0]} relative_to calls")
    if list(inspect.signature(test_posture._is_test_file).parameters) != ["rel"]:
        bad.append("B6: _is_test_file signature changed")

    assert not bad, "\n".join(bad)
