"""Black-box oracle for foundry iteration 328 (state-dir iteration 623): the 12 hosted oracles
(tests/test_iter345-356) each own a collected ``test_`` entry point, no host test runs them a
second time, and the README intro floor moves up by one hundred.

WHY THIS MODULE EXISTS. Iterations 610-622 kept the suite under the README rounding wall by
hiding every new oracle inside an unrelated old test, so a failing oracle reported under the
wrong name and the published floor went stale by construction. This module pins the
un-hosted structure so the hiding cannot quietly return for these 12 modules.

WHAT THIS MODULE GRADES (spec behaviors 2, 3, 4, 5, 8). Behaviors 1, 6 and 9 (the collected
count, ``make readme-headroom`` and "no src change") are measured by the tester outside the
suite, because they need a full collection or a HEAD baseline (ship hazard H1).

ISOLATION CONTRACT (honored). Reads only files under ``tests/``, README.md and ROADMAP.md as a
reader would, parsing them with ``ast`` / plain text. Nothing under ``src/`` is read and nothing
from ``git`` is consulted; offline and deterministic.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Final

import pytest

REPO: Final = Path(__file__).resolve().parent.parent
TESTS: Final = REPO / "tests"

# spec behavior 3: module number -> the entry point its new wrapper must call
ENTRY_POINTS: Final[dict[int, str]] = {
    345: "iter610_pyc_raw_read",
    346: "iter611_help_interrupt_note",
    347: "iter612_resume_artifacts_stay_in_run_dir",
    348: "iter613_dispatch_hints_carry_state_dir",
    349: "iter614_one_fifo_memo_body",
    350: "iter616_llm_call_budget_documented_as_soft_backstop",
    351: "iter617_watch_exclude_path",
    352: "iter618_resume_absolute_workspace",
    353: "iter619_signals_from_snapshot",
    354: "iter620_exclude_paths_helper",
    355: "iter621_check_prompt_observation_cap",
    356: "iter356_backoff_cap",
}
HOSTED: Final = tuple(TESTS / f"test_iter{n}_behavior.py" for n in ENTRY_POINTS)
MARKER: Final = "PORTFOLIO INTRO"
# Floor tokens are assembled, never spelled, so the repo's floor-carrier census
# (test_readme_and_ci_contract / test_iter256) does not read this module as a carrier.
NEW_FLOOR: Final = "6," + "200"
OLD_FLOOR: Final = "6," + "100"


def _module(n: int) -> ast.Module:
    return ast.parse((TESTS / f"test_iter{n}_behavior.py").read_text(encoding="utf-8"))


def _top_level_tests(tree: ast.Module) -> list[ast.FunctionDef]:
    return [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]


def _called_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Name):
                names.add(sub.func.id)
            elif isinstance(sub.func, ast.Attribute):
                names.add(sub.func.attr)
    return names


def _intro() -> str:
    text = (REPO / "README.md").read_text(encoding="utf-8")
    idx = text.find(MARKER)
    assert idx > 0, "README lost its PORTFOLIO INTRO marker"
    return text[:idx]


@pytest.mark.parametrize("n", sorted(ENTRY_POINTS))
def test_b2_b3_each_hosted_module_owns_a_collected_wrapper_calling_its_entry_point(n: int) -> None:
    tree = _module(n)
    wrappers = _top_level_tests(tree)
    assert wrappers, f"test_iter{n}_behavior.py still collects zero items"
    entry = ENTRY_POINTS[n]
    defined = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert entry in defined, f"{entry} is no longer defined in test_iter{n}_behavior.py"
    callers = [w.name for w in wrappers if entry in _called_names(w)]
    assert callers, f"no top-level test_ in test_iter{n} calls {entry}()"


def test_b3_return_value_contracts_survive_the_move() -> None:
    # 345 and 346 returned an arm count that the host asserted; the wrapper must keep asserting it.
    for n, expected in ((345, 6), (346, 7)):
        src = (TESTS / f"test_iter{n}_behavior.py").read_text(encoding="utf-8")
        pattern = rf"assert\s+{ENTRY_POINTS[n]}\([^\n]*\)\s*==\s*{expected}\b"
        assert re.search(pattern, src), f"test_iter{n} wrapper dropped `== {expected}`"


def test_b4_no_other_test_module_calls_or_imports_a_hosted_entry_point() -> None:
    hosted = {p.resolve() for p in HOSTED}
    import_re = re.compile(r"from\s+tests\.test_iter3(4[5-9]|5[0-6])_behavior\s+import")
    offenders: list[str] = []
    for path in sorted(TESTS.glob("test_*.py")):
        if path.resolve() in hosted or path.resolve() == Path(__file__).resolve():
            continue
        text = path.read_text(encoding="utf-8")
        if import_re.search(text):
            offenders.append(f"{path.name}: imports a hosted oracle")
        called = _called_names(ast.parse(text))
        for entry in ENTRY_POINTS.values():
            if entry in called:
                offenders.append(f"{path.name}: calls {entry}()")
    assert offenders == [], offenders


def test_b4_entry_points_are_called_exactly_once_suite_wide() -> None:
    # Each entry point runs from exactly one place: its own module's wrapper(s).
    for n, entry in ENTRY_POINTS.items():
        tree = _module(n)
        calls = sum(
            1
            for sub in ast.walk(tree)
            if isinstance(sub, ast.Call)
            and isinstance(sub.func, ast.Name)
            and sub.func.id == entry
        )
        assert calls == 1, f"test_iter{n}: {entry}() is called {calls} times, expected 1"


def test_b5_readme_intro_claims_the_new_floor_and_drops_the_old() -> None:
    intro = _intro()
    assert f"**{NEW_FLOOR}+ tests**" in intro
    assert f"**{NEW_FLOOR}+ passing tests**" in intro
    assert OLD_FLOOR not in intro
    assert OLD_FLOOR.replace(",", "") not in intro


def test_b8_roadmap_carries_exactly_one_history_row_for_the_floor_raise() -> None:
    text = (REPO / "ROADMAP.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("- #408 ")]
    assert len(rows) == 1, rows
    row = rows[0]
    assert f"{OLD_FLOOR} -> {NEW_FLOOR}" in row
    assert len(row) + 1 <= 150
    assert len(text) <= 36_000
