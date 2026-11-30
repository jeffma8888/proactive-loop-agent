"""Black-box oracle for iteration 344 (foundry iter 609, ROADMAP #394).

Feature under test: the seven oracle arms that used to run in series inside
``tests/test_iter253_behavior.py::test_b6_...`` (the six ``_b297_*`` harnesses
plus ``tests/test_iter262_behavior.py::iter384_arms``) are each collected under
their own name, so the old ~6.5 s host stops being one serial floor and a failure
in any arm is reported under the arm's own name.

ISOLATION CONTRACT (honored): written against the iteration spec's "Expected
Behaviors" only. The subjects are test modules (inside the tester's readable
scope); they are graded structurally through ``ast``, never by re-running the
arms (they already run as their own items). No product source was read.

Offline and deterministic: pure ``ast`` over files in ``tests/``, plus the
roadmap text. Nothing here pins a commit sha, a line number or a HEAD baseline
(ship hazard H1), and nothing asserts wall time (H2). Each structural checker is
a pure function and is fed a synthetic drift so it is proven able to fail.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Final

from tests.test_iter264_behavior import EXPECTED_LEDGER_ROWS
from tests.test_iter308_behavior import ROADMAP_CEILING_BYTES

REPO: Final = Path(__file__).resolve().parents[1]
TESTS: Final = REPO / "tests"
MOD_253: Final = TESTS / "test_iter253_behavior.py"
MOD_262: Final = TESTS / "test_iter262_behavior.py"
B6: Final = "test_b6_the_flag_bounds_the_real_run_and_the_bound_is_the_flags_doing"
HELPERS: Final = (
    "_b297_1_the_effective_budget_is_recorded",
    "_b297_2_resume_obeys_the_recorded_bound",
    "_b297_2b_the_recorded_bound_is_read_not_merely_the_status",
    "_b297_3_the_environment_still_overrides_the_record",
    "_b297_4_an_absent_or_null_record_still_resumes",
    "_b297_5_a_corrupt_record_is_loud_not_silent",
)
# 253 shipped seven original tests (b1..b7); the spec's "5 original" miscounted.
ORIGINAL_253_TESTS: Final = 7
LEDGER_ROW: Final = "- #394 253 b6 arms: own tests (foundry iter 327)"


# ------------------------------------------------------------------ pure checkers


def _tree(src: str) -> ast.Module:
    return ast.parse(src)


def _top_funcs(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def _call_name(call: ast.Call) -> str:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ""


def _calls(node: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


def host_violations(src: str, host: str) -> list[str]:
    """Behavior 1: every arm call / 262 import still living inside ``host``."""
    funcs = _top_funcs(_tree(src))
    if host not in funcs:
        return [f"missing host {host}"]
    out: list[str] = []
    for call in _calls(funcs[host]):
        name = _call_name(call)
        if name.startswith("_b297_") or name == "iter384_arms":
            out.append(f"call {name}")
    for node in ast.walk(funcs[host]):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith(
            "test_iter262_behavior"
        ):
            out.append(f"import from {node.module}")
        if isinstance(node, ast.Import) and any(
            a.name.endswith("test_iter262_behavior") for a in node.names
        ):
            out.append("import test_iter262_behavior")
    return out


def wrapper_violations(src: str, helpers: tuple[str, ...]) -> list[str]:
    """Behavior 2: each helper has exactly one module-level ``test_*`` caller, named
    after it, taking ``(tmp_path, workspace)`` (never ``runs``) and forwarding them."""
    funcs = _top_funcs(_tree(src))
    out: list[str] = []
    for helper in helpers:
        callers = [
            name
            for name, fn in funcs.items()
            if name.startswith("test_") and any(_call_name(c) == helper for c in _calls(fn))
        ]
        expected = "test_" + helper.removeprefix("_")
        if callers != [expected]:
            out.append(f"{helper}: callers {callers}, want [{expected}]")
            continue
        fn = funcs[expected]
        params = [a.arg for a in fn.args.args]
        if params != ["tmp_path", "workspace"]:
            out.append(f"{expected}: params {params}")
        fwd = [
            [a.id if isinstance(a, ast.Name) else "?" for a in c.args]
            for c in _calls(fn)
            if _call_name(c) == helper
        ]
        if fwd != [["tmp_path", "workspace"]]:
            out.append(f"{expected}: forwards {fwd}")
    return out


def collected_names(src: str) -> list[str]:
    return [n for n in _top_funcs(_tree(src)) if n.startswith("test_")]


def callers_of(src: str, target: str) -> list[str]:
    """Names of top-level functions whose body calls ``target``."""
    return [
        name
        for name, fn in _top_funcs(_tree(src)).items()
        if name != target and any(_call_name(c) == target for c in _calls(fn))
    ]


def _parametrized(src: str) -> list[str]:
    out = []
    for name, fn in _top_funcs(_tree(src)).items():
        for dec in fn.decorator_list:
            if "parametrize" in ast.unparse(dec):
                out.append(name)
    return out


# ------------------------------------------------------------------ behavior 1


def test_b1_the_old_host_no_longer_runs_any_arm() -> None:
    src = MOD_253.read_text(encoding="utf-8")
    assert host_violations(src, B6) == [], host_violations(src, B6)
    # Its own assertions are kept: the five budget comparisons still live in b6.
    body = ast.unparse(_top_funcs(_tree(src))[B6])
    for key in ("iters1", "iters2", "calls1", "env_calls1", "control"):
        assert key in body, f"b6 lost its own `{key}` assertion"
    assert sum(isinstance(n, ast.Assert) for n in ast.walk(_top_funcs(_tree(src))[B6])) >= 5


def test_b1_drift_control_the_host_checker_can_fail() -> None:
    drifted = inspect.cleandoc(
        f"""
        def {B6}(runs, tmp_path, workspace):
            from tests.test_iter262_behavior import iter384_arms
            _b297_3_the_environment_still_overrides_the_record(tmp_path, workspace)
            iter384_arms(tmp_path)
        """
    )
    found = host_violations(drifted, B6)
    assert "call _b297_3_the_environment_still_overrides_the_record" in found
    assert "call iter384_arms" in found
    assert any(f.startswith("import from") for f in found)
    assert host_violations("def other(): pass\n", B6) == [f"missing host {B6}"]


# ------------------------------------------------------------------ behavior 2


def test_b2_each_b297_harness_has_exactly_one_named_wrapper() -> None:
    src = MOD_253.read_text(encoding="utf-8")
    assert wrapper_violations(src, HELPERS) == [], wrapper_violations(src, HELPERS)
    names = collected_names(src)
    assert _parametrized(src) == [], "a parametrize would change the item arithmetic"
    assert len(names) == ORIGINAL_253_TESTS + len(HELPERS), names
    for helper in HELPERS:
        assert "test_" + helper.removeprefix("_") in names


def test_b2_drift_control_the_wrapper_checker_can_fail() -> None:
    helper = HELPERS[0]
    good = f"def test_{helper[1:]}(tmp_path, workspace):\n    {helper}(tmp_path, workspace)\n"
    assert wrapper_violations(good, (helper,)) == []
    wrong_fixture = good.replace("(tmp_path, workspace):", "(tmp_path, workspace, runs):")
    assert any("params" in v for v in wrapper_violations(wrong_fixture, (helper,)))
    swapped = good.replace(f"{helper}(tmp_path, workspace)", f"{helper}(workspace, tmp_path)")
    assert any("forwards" in v for v in wrapper_violations(swapped, (helper,)))
    twice = good + f"\ndef test_other(tmp_path, workspace):\n    {helper}(tmp_path, workspace)\n"
    assert any("callers" in v for v in wrapper_violations(twice, (helper,)))
    misnamed = good.replace(f"def test_{helper[1:]}", "def test_renamed")
    assert any("callers" in v for v in wrapper_violations(misnamed, (helper,)))


# ------------------------------------------------------------------ behavior 3


def test_b3_iter384_arms_is_collected_once_under_its_own_name() -> None:
    src = MOD_262.read_text(encoding="utf-8")
    assert collected_names(src) == ["test_iter384_arms"], collected_names(src)
    fn = _top_funcs(_tree(src))["test_iter384_arms"]
    assert [a.arg for a in fn.args.args] == ["tmp_path"]
    fwd = [
        [ast.unparse(a) for a in c.args] for c in _calls(fn) if _call_name(c) == "iter384_arms"
    ]
    assert fwd == [["tmp_path"]], fwd
    elsewhere = {
        p.name: callers_of(p.read_text(encoding="utf-8"), "iter384_arms")
        for p in sorted(TESTS.glob("*.py"))
        if p != MOD_262
    }
    assert {k: v for k, v in elsewhere.items() if v} == {}


def test_b3_drift_control_the_caller_census_can_fail() -> None:
    src = "def test_x(tmp_path):\n    m.iter384_arms(tmp_path)\n"
    assert callers_of(src, "iter384_arms") == ["test_x"]
    assert collected_names("def test_a(): pass\ndef _b(): pass\n") == ["test_a"]


# ------------------------------------------------- acceptance: no stale claim


def test_ac_no_stale_zero_items_claim_survives() -> None:
    b6 = ast.get_docstring(_top_funcs(_tree(MOD_253.read_text(encoding="utf-8")))[B6]) or ""
    assert "zero new" not in b6.lower()
    tree262 = _tree(MOD_262.read_text(encoding="utf-8"))
    doc = ast.get_docstring(tree262) or ""
    if "COLLECTS ZERO ITEMS" in doc:
        assert "SUPERSEDED" in doc and "test_iter384_arms" in doc
    arms_doc = ast.get_docstring(_top_funcs(tree262)["iter384_arms"]) or ""
    assert "test_iter384_arms" in arms_doc, "iter384_arms docstring must name its collector"


# ------------------------------------------------------------------ behavior 7


def test_b7_ledger_row_and_constant_and_ceiling() -> None:
    raw = (REPO / "ROADMAP.md").read_text(encoding="utf-8")
    lines = raw.splitlines()
    assert lines.count(LEDGER_ROW) == 1, "row #394 must appear exactly once"
    assert sum(ln.startswith("- #394 ") for ln in lines) == 1
    assert EXPECTED_LEDGER_ROWS >= 183  # each later iteration appends one row
    assert len(raw.encode("utf-8")) < ROADMAP_CEILING_BYTES
