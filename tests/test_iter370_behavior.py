"""Iteration 370 oracle (foundry iter 639): ``runs`` / ``runs --prune`` / ``explain`` escape.

Iters 637/638 escaped the human ``trace`` view. A cloned workspace can also ship
its own run dirs (``<state>/run-*/checkpoint.json``) and ``slate.json``, so the
run-dir name, the goal title, and every slate goal field are untrusted bytes. The
human ``runs`` table, the ``runs --prune`` dry-run report and its ``refused:``
stderr line, and the ``explain`` block must show them through ``\\xNN`` escaping
(TAB folded to a space), so ``\\n`` is the only control character on either
stream and no forged ``[9] act`` line can appear. ``--json`` stays byte-identical
and carries the RAW values.

Black-box: every fixture is built in the test under ``tmp_path`` and the public
``main([...])`` entry point is driven. One test function (the item budget is at
its floor), table-driven, every failure collected into ``bad`` and asserted once
so one red arm does not hide another.

The ``HEAD_*`` literals were captured by running the pre-change product (git
archive of 4178108) on these exact fixtures, with the tmp state-dir path replaced
by ``<S>``. Behaviour 8 (``trace`` byte-identical) is pinned by the iter 368/369
oracles, which this module leaves untouched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.cli import main
from proactive_loop.models import CandidateGoal, GoalSlate
from tests.test_iter125_behavior import clear_pla_env

HOSTILE_DIR = "run-\x1b[2J\x1b]0;PWNED\x07"
HOSTILE_DIR_ESC = "run-\\x1b[2J\\x1b]0;PWNED\\x07"
HOSTILE_TITLE = "T\x1b]0;PWNED\x07"
HOSTILE_TITLE_ESC = "T\\x1b]0;PWNED\\x07"
HOSTILE_GOAL_ID = "x\n[9] act FORGED"
HOSTILE_GOAL = {
    "id": HOSTILE_GOAL_ID,
    "title": "A\x1b[2J\tB\x07",
    "rationale": "why\x1b]0;P\x07",
    "sources": ["s\x1b[31m"],
    "suggested_first_steps": ["st\x07"],
}
CLEAN_DIR = "run-\u00e9\u4e2d"
CLEAN_TITLE = "T\u00e9\u4e2d"
CLEAN_GOAL = {
    "id": "g\u00e9\u4e2d",
    "title": "A\u00e9\u4e2d B",
    "rationale": "why \u00e9",
    "sources": ["s\u4e2d"],
    "suggested_first_steps": ["st \u00e9"],
}

_RUNS_HEADER = (
    "RUN ID                     STATUS           ITERS ARTIFACTS  GOAL\n"
    "-----------------------------------------------------------------\n"
)
_EXPLAIN_MID = (
    "category    : project\n"
    "score       : impact * urgency * confidence / effort_weight\n"
    "              1 * 1 * 0.5 / 1 = 0.5   (auto-dispatch threshold: 4.0)\n"
    "decision    : needs_approval  (below auto-dispatch threshold)\n"
    "appropriate now: true\n"
)
PRUNE_HEAD = "would prune 1 run dir(s) (dry run -- re-run with --yes to delete):\n"

# Behaviour 6: clean human output, byte-identical to HEAD.
HEAD_CLEAN_RUNS = _RUNS_HEADER + "run-\u00e9\u4e2d                     done                 1         0  T\u00e9\u4e2d\n"
HEAD_CLEAN_PRUNE = PRUNE_HEAD + "  run-\u00e9\u4e2d\n"
HEAD_CLEAN_EXPLAIN = (
    "goal        : A\u00e9\u4e2d B  (id=g\u00e9\u4e2d)\n"
    + _EXPLAIN_MID
    + "rationale   : why \u00e9\nsources     :\n  - s\u4e2d\nsuggested first steps:\n  - st \u00e9\n"
)

# Behaviour 7: hostile --json output, byte-identical to HEAD.
HEAD_HOSTILE_RUNS_JSON = (
    '[\n  {\n    "run_id": "run-\\u001b[2J\\u001b]0;PWNED\\u0007",\n'
    '    "run_dir": "<S>/run-\\u001b[2J\\u001b]0;PWNED\\u0007",\n    "status": "done",\n'
    '    "goal": "T\\u001b]0;PWNED\\u0007",\n    "iterations": 1,\n    "artifacts": 0,\n'
    '    "workspace": "",\n    "retries": 0,\n    "parse_errors": 0,\n'
    '    "created_at": "2026-11-28T14:21:20.523708+00:00"\n  }\n]\n'
)
HEAD_HOSTILE_PRUNE_JSON = (
    '{\n  "dry_run": true,\n  "status": "done",\n  "selected": [\n'
    '    "run-\\u001b[2J\\u001b]0;PWNED\\u0007"\n  ],\n  "refused": [],\n  "deleted": 0\n}\n'
)
_HEAD_EXPLAIN_OBJ = (
    '{\n  "id": "x\\n[9] act FORGED",\n  "title": "A\\u001b[2J\\tB\\u0007",\n'
    '  "category": "project",\n  "score": 0.5,\n  "score_components": {\n'
    '    "impact": 1.0,\n    "urgency": 1.0,\n    "confidence": 0.5,\n'
    '    "effort_weight": 1.0\n  },\n  "auto_dispatch_threshold": 4.0,\n'
    '  "decision": "needs_approval",\n  "reason": "below auto-dispatch threshold",\n'
    '  "appropriate_now": true,\n  "rationale": "why\\u001b]0;P\\u0007",\n'
    '  "sources": [\n    "s\\u001b[31m"\n  ],\n  "suggested_first_steps": [\n'
    '    "st\\u0007"\n  ]\n}'
)
HEAD_HOSTILE_EXPLAIN_ONE_JSON = _HEAD_EXPLAIN_OBJ + "\n"
HEAD_HOSTILE_EXPLAIN_ALL_JSON = (
    "[\n" + "\n".join("  " + ln for ln in _HEAD_EXPLAIN_OBJ.splitlines()) + "\n]\n"
)


@pytest.fixture(autouse=True)
def _hermetic_pla_env(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_pla_env(monkeypatch)


def _is_control(ch: str) -> bool:
    cp = ord(ch)
    return cp <= 0x1F or cp == 0x7F or 0x80 <= cp <= 0x9F


def _ctrl(text: str) -> list[str]:
    return sorted({hex(ord(c)) for c in text if _is_control(c) and c != "\n"})


def _checkpoint(title: str) -> dict[str, Any]:
    goal = CandidateGoal(id="g1", title=title, rationale="r").model_dump(mode="json")
    return {
        "run_id": "abc123abc123",
        "goal": goal,
        "status": "done",
        "steps": [{"index": 0, "kind": "act", "output": "ok", "done": True, "artifacts": []}],
        "iterations_used": 1,
        "llm_calls_used": 1,
        "retries": 0,
        "parse_errors": 0,
        "artifacts_dir": "artifacts",
        "created_at": "2026-11-28T14:21:20.523708Z",
    }


def _build(state: Path, run_name: str, title: str, goal: dict[str, Any]) -> CandidateGoal:
    (state / run_name).mkdir(parents=True)
    (state / run_name / "checkpoint.json").write_text(json.dumps(_checkpoint(title)), encoding="utf-8")
    cg = CandidateGoal(**goal)
    (state / "slate.json").write_text(GoalSlate(goals=[cg]).model_dump_json(), encoding="utf-8")
    return cg


def test_runs_prune_explain_escape_control_chars(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad: list[str] = []

    def run(*argv: str) -> tuple[int, str, str]:
        capsys.readouterr()
        rc = main(list(argv))
        cap = capsys.readouterr()
        return rc, cap.out, cap.err

    hs = tmp_path / "hostile"
    hgoal = _build(hs, HOSTILE_DIR, HOSTILE_TITLE, HOSTILE_GOAL)
    h = str(hs)

    # B1: the three runs listings.
    for extra in ([], ["--status", "done"], ["--goal", "T"]):
        rc, out, err = run("runs", *extra, "--state-dir", h)
        tag = f"B1 runs {extra}"
        if rc != 0:
            bad.append(f"{tag}: rc={rc}")
        if _ctrl(out + err):
            bad.append(f"{tag}: control chars {_ctrl(out + err)} in {out!r} / {err!r}")
        rows = [ln for ln in out.splitlines() if HOSTILE_DIR_ESC in ln]
        if len(rows) != 1 or HOSTILE_TITLE_ESC not in rows[0]:
            bad.append(f"{tag}: no data row with escaped dir+title in {out!r}")

    # B2: prune dry run, exact stdout, nothing deleted.
    rc, out, err = run("runs", "--prune", "--status", "done", "--state-dir", h)
    if rc != 0:
        bad.append(f"B2: rc={rc}")
    if out != PRUNE_HEAD + "  " + HOSTILE_DIR_ESC + "\n":
        bad.append(f"B2: stdout {out!r}")
    if _ctrl(out + err):
        bad.append(f"B2: control chars {_ctrl(out + err)} in {out!r} / {err!r}")
    if not (hs / HOSTILE_DIR).is_dir():
        bad.append("B2: dry run deleted the run dir")

    # B3: refused: line for a hostile-named symlink.
    ls = tmp_path / "linkstate"
    ls.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = "run-\x1b[31mL\x07"
    (ls / link).symlink_to(outside, target_is_directory=True)
    rc, out, err = run("runs", "--prune", "--state-dir", str(ls))
    if rc != 0:
        bad.append(f"B3: rc={rc}")
    if err.splitlines() != ["refused: run-\\x1b[31mL\\x07 is a symlink, not a run dir"]:
        bad.append(f"B3: stderr {err!r}")
    if _ctrl(out + err):
        bad.append(f"B3: control chars {_ctrl(out + err)} in {out!r} / {err!r}")
    if not (ls / link).is_symlink():
        bad.append("B3: symlink removed")

    # B4: explain, whole slate and by hostile goal id.
    first = "goal        : A\\x1b[2J B\\x07  (id=x\\x0a[9] act FORGED)"
    explain_out = {}
    for extra in ([], ["--goal-id", HOSTILE_GOAL_ID]):
        rc, out, err = run("explain", *extra, "--state-dir", h)
        tag = f"B4 explain {extra!r}"
        explain_out[bool(extra)] = out
        if rc != 0:
            bad.append(f"{tag}: rc={rc}")
        if _ctrl(out + err):
            bad.append(f"{tag}: control chars {_ctrl(out + err)} in {out!r} / {err!r}")
        lines = out.splitlines()
        if any(ln.startswith("[9]") for ln in (out + err).splitlines()):
            bad.append(f"{tag}: forged [9] line in {out!r}")
        if not lines or lines[0] != first:
            bad.append(f"{tag}: first line {lines[:1]!r}")
        for want in ("rationale   : why\\x1b]0;P\\x07", "  - s\\x1b[31m", "  - st\\x07"):
            if want not in lines:
                bad.append(f"{tag}: missing line {want!r} in {out!r}")

    # B5: policy --check-goal renders identically to explain --goal-id.
    rc, out, err = run("policy", "--check-goal", hgoal.model_dump_json())
    if rc != 0 or out != explain_out[True]:
        bad.append(f"B5: rc={rc} policy {out!r} != explain {explain_out[True]!r}")

    # B7: hostile --json byte-identical to HEAD; values stay RAW.
    json_cases = [
        (("runs", "--json"), HEAD_HOSTILE_RUNS_JSON),
        (("runs", "--prune", "--json", "--status", "done"), HEAD_HOSTILE_PRUNE_JSON),
        (("explain", "--json"), HEAD_HOSTILE_EXPLAIN_ALL_JSON),
        (("explain", "--json", "--goal-id", HOSTILE_GOAL_ID), HEAD_HOSTILE_EXPLAIN_ONE_JSON),
    ]
    for argv, want in json_cases:
        rc, out, err = run(*argv, "--state-dir", h)
        if rc != 0 or out.replace(h, "<S>") != want:
            bad.append(f"B7 {argv}: rc={rc} stdout {out!r}")
    rc, out, _ = run("explain", "--json", "--goal-id", HOSTILE_GOAL_ID, "--state-dir", h)
    obj = json.loads(out)
    for key, raw in HOSTILE_GOAL.items():
        if obj.get(key) != raw:
            bad.append(f"B7: json {key}={obj.get(key)!r} not raw {raw!r}")
    rc, out, _ = run("runs", "--json", "--state-dir", h)
    if json.loads(out)[0]["goal"] != HOSTILE_TITLE or json.loads(out)[0]["run_id"] != HOSTILE_DIR:
        bad.append(f"B7: runs --json not raw: {out!r}")

    # B6: clean workspace human output byte-identical to HEAD.
    cs = tmp_path / "clean"
    _build(cs, CLEAN_DIR, CLEAN_TITLE, CLEAN_GOAL)
    c = str(cs)
    clean_cases = [
        (("runs",), HEAD_CLEAN_RUNS),
        (("runs", "--prune", "--status", "done"), HEAD_CLEAN_PRUNE),
        (("explain",), HEAD_CLEAN_EXPLAIN),
        (("explain", "--goal-id", CLEAN_GOAL["id"]), HEAD_CLEAN_EXPLAIN),
    ]
    for argv, want in clean_cases:
        rc, out, err = run(*argv, "--state-dir", c)
        if rc != 0 or out != want or err != "":
            bad.append(f"B6 {argv}: rc={rc} stdout {out!r} stderr {err!r}")
    if not (cs / CLEAN_DIR).is_dir():
        bad.append("B6: clean dry run deleted the run dir")

    assert not bad, "\n".join(bad)
