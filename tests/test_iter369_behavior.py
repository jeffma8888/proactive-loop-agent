"""Iteration 369 oracle (foundry iter 638): ``pla trace`` escapes goal id and run dir.

Iter 637 escaped step outputs and the goal title in the human ``trace`` render.
A workspace can ship its own ``.pla_runs/<dir>/checkpoint.json``, so the goal id
and the run-dir name are untrusted bytes as well. The human render (and the
stderr ``tracing newest run:`` line) must show them through the same ``\\xNN``
escaping, with TAB folded to a space, so ``\\n`` is the only control character on
either stream. ``trace --json`` stays byte-identical.

Black-box: checkpoints are built in the test under a tmp ``--state-dir`` and the
public ``main(["trace", ...])`` entry point is driven. One test function,
table-driven, every failure collected into ``bad`` and asserted once.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.cli import main

HOSTILE_ID = "g\x1b]0;PWNED\x07\x1b[2J\n[9] act FORGED"
HOSTILE_ID_ESCAPED = "(id=g\\x1b]0;PWNED\\x07\\x1b[2J\\x0a[9] act FORGED)"
HOSTILE_DIR = "run-\x1b[2J\x1b]0;PWNED\x07"
HOSTILE_DIR_ESCAPED = "run-\\x1b[2J\\x1b]0;PWNED\\x07"

# Captured by running the pre-change product (ea2d712) on these exact fixtures,
# with the tmp state-dir path replaced by "<D>": clean input must stay
# byte-identical (behaviour 4) and --json stdout must not move (behaviour 5).
_HEAD_BODY = (
    "status     : done\n"
    "steps      : 1    iterations: 1    llm calls: 1    retries: 0    parse errors: 0\n"
    "[0] act did a thing\n"
)
HEAD_CLEAN = {
    ("g1", "run-ok"): (
        "run dir    : run-ok\ngoal       : Clean title  (id=g1)\n" + _HEAD_BODY,
        "tracing newest run: <D>/run-ok\n",
    ),
    ("g\u00e9\u4e2d", "run-\u00e9\u4e2d"): (
        "run dir    : run-\u00e9\u4e2d\ngoal       : Clean title  (id=g\u00e9\u4e2d)\n" + _HEAD_BODY,
        "tracing newest run: <D>/run-\u00e9\u4e2d\n",
    ),
}
HEAD_JSON = (
    '[\n  {\n    "index": 0,\n    "kind": "act",\n    "output": "did a thing",\n'
    '    "done": true,\n    "artifacts": []\n  }\n]\n'
)


def _is_control(ch: str) -> bool:
    cp = ord(ch)
    return cp <= 0x1F or cp == 0x7F or 0x80 <= cp <= 0x9F


def _ctrl(text: str) -> list[str]:
    return sorted({hex(ord(c)) for c in text if _is_control(c) and c != "\n"})


def _checkpoint(goal_id: str) -> dict[str, Any]:
    return {
        "run_id": "abc123abc123",
        "goal": {
            "id": goal_id,
            "title": "Clean title",
            "rationale": "oracle fixture",
            "sources": ["a.py"],
            "category": "learning",
            "impact": 3.0,
            "urgency": 3.0,
            "confidence": 0.9,
            "effort_weight": 1.0,
            "appropriate_now": True,
            "suggested_first_steps": [],
            "score": 9.0,
        },
        "status": "done",
        "steps": [{"index": 0, "kind": "act", "output": "did a thing", "done": True, "artifacts": []}],
        "iterations_used": 1,
        "llm_calls_used": 1,
        "retries": 0,
        "parse_errors": 0,
        "artifacts_dir": "artifacts",
        "created_at": "2026-11-28T14:21:20.523708Z",
    }


def _trace(
    state: Path,
    goal_id: str,
    name: str,
    capsys: pytest.CaptureFixture[str],
    *extra: str,
    explicit: bool = False,
) -> tuple[int, str, str]:
    run = state / name
    run.mkdir(parents=True)
    (run / "checkpoint.json").write_text(json.dumps(_checkpoint(goal_id)), encoding="utf-8")
    capsys.readouterr()
    argv = ["trace", "--state-dir", str(state), *extra]
    if explicit:
        argv += ["--run-dir", str(run)]
    rc = main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_trace_escapes_goal_id_and_run_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad: list[str] = []

    # B1: hostile goal id, bare trace.
    rc, out, err = _trace(tmp_path / "a", HOSTILE_ID, "run-a", capsys)
    lines = out.splitlines()
    if rc != 0:
        bad.append(f"B1: rc={rc}")
    if _ctrl(out) or _ctrl(err):
        bad.append(f"B1: control chars out={_ctrl(out)} err={_ctrl(err)}: {out!r} {err!r}")
    if len(lines) != 5:
        bad.append(f"B1: {len(lines)} stdout lines, want 5: {out!r}")
    if any(ln.startswith("[9]") for ln in lines):
        bad.append(f"B1: forged [9] step line: {out!r}")
    goal = [ln for ln in lines if ln.startswith("goal       :")]
    if len(goal) != 1 or HOSTILE_ID_ESCAPED not in goal[0]:
        bad.append(f"B1: goal line lacks escaped id: {goal!r}")

    # B2: hostile run-dir name, bare and explicit --run-dir.
    for explicit in (False, True):
        tag = "explicit" if explicit else "bare"
        state = tmp_path / f"b-{tag}"
        rc, out, err = _trace(state, "g1", HOSTILE_DIR, capsys, explicit=explicit)
        if rc != 0:
            bad.append(f"B2[{tag}]: rc={rc}")
        if _ctrl(out) or _ctrl(err):
            bad.append(f"B2[{tag}]: control chars out={_ctrl(out)} err={_ctrl(err)}: {out!r} {err!r}")
        first = out.splitlines()[0] if out else ""
        if first != "run dir    : " + HOSTILE_DIR_ESCAPED:
            bad.append(f"B2[{tag}]: first stdout line {first!r}")
        if not explicit:
            tr = [ln for ln in err.splitlines() if ln.startswith("tracing newest run: ")]
            if len(tr) != 1 or not tr[0].endswith(HOSTILE_DIR_ESCAPED):
                bad.append(f"B2[{tag}]: stderr tracing line {tr!r}")

    # B3: TAB is folded to a space in the id and the dir name.
    rc, out, err = _trace(tmp_path / "t", "a\tb", "run-\tx", capsys)
    if rc != 0 or "\t" in out or "\t" in err:
        bad.append(f"B3: rc={rc} raw TAB in {out!r} {err!r}")
    if "(id=a b)" not in out:
        bad.append(f"B3: id TAB not folded: {out!r}")
    if not out.startswith("run dir    : run- x\n"):
        bad.append(f"B3: dir TAB not folded: {out!r}")
    if not err.rstrip("\n").endswith("run- x"):
        bad.append(f"B3: stderr TAB not folded: {err!r}")

    # B4: clean (incl. non-ASCII printable) output byte-identical to ea2d712.
    for i, ((gid, name), (want_out, want_err)) in enumerate(HEAD_CLEAN.items()):
        state = tmp_path / f"c{i}"
        rc, out, err = _trace(state, gid, name, capsys)
        if rc != 0 or out != want_out or err.replace(str(state), "<D>") != want_err:
            bad.append(f"B4[{name}]: rc={rc} out={out!r} err={err!r}")

    # B5: --json stdout byte-identical; stderr human line escaped.
    for label, gid, name in (("A", HOSTILE_ID, "run-a"), ("B", "g1", HOSTILE_DIR)):
        state = tmp_path / f"j{label}"
        rc, out, err = _trace(state, gid, name, capsys, "--json")
        if rc != 0 or out != HEAD_JSON:
            bad.append(f"B5[{label}]: rc={rc} --json stdout moved: {out!r}")
        if _ctrl(err):
            bad.append(f"B5[{label}]: control chars in stderr {_ctrl(err)}: {err!r}")
        want = "tracing newest run: <D>/" + (HOSTILE_DIR_ESCAPED if label == "B" else name) + "\n"
        if err.replace(str(state), "<D>") != want:
            bad.append(f"B5[{label}]: stderr {err!r}")

    assert not bad, "\n".join(bad)
