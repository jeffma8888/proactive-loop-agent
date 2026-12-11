"""Iteration 368 oracle (foundry iter 637): ``pla trace`` escapes control characters.

The human ``trace`` render prints what the agent observed -- untrusted workspace
bytes read through ACT tools -- plus the goal title. Every step output and the
title must be displayed through the iter-632 ``\\xNN`` escaping, so a hostile repo
cannot retitle, clear or overwrite the operator's terminal. ``trace --json`` keeps
the raw strings (JSON escaping already makes them terminal-safe).

Black-box: a checkpoint is written under a tmp ``--state-dir`` and the public
``main(["trace", ...])`` entry point is driven; ``_render_trace`` is also called
in-process on a ``RunState`` built from the same document, as the spec notation
allows. One test function, table-driven, failures collected into ``bad``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.cli import _render_trace, main
from proactive_loop.models import RunState

WIDTH = 80  # the spec's _TRACE_OUTPUT_WIDTH
HOSTILE_ACT = "read a.py: x = 1  # TODO \x1b]0;PWNED\x07\x1b[2J"
HOSTILE_TITLE = "T \x1b[2J"
OTHER_CONTROLS = "cr\rnul\x00del\x7fcsi\x9b31mosc52\x1b]52;c;SGVsbG8=\x07tab\there"
WIDE_ESC = "w" + "\x1b" * 100 + "tail"
MULTILINE = "line one\nline two\n\tindented"

_STEP_RE = re.compile(r"^\[(\d+)\] (plan|act|check) (.*?)(  done=(?:true|false))?$")


def _is_control(ch: str) -> bool:
    cp = ord(ch)
    return cp <= 0x1F or cp == 0x7F or 0x80 <= cp <= 0x9F


def _checkpoint(title: str, outputs: list[tuple[str, str]]) -> dict[str, Any]:
    steps = [
        {"index": i, "kind": kind, "output": out, "done": False, "artifacts": []}
        for i, (kind, out) in enumerate(outputs)
    ]
    return {
        "run_id": "abc123abc123",
        "goal": {
            "id": "g00000000001",
            "title": title,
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
        "steps": steps,
        "iterations_used": 1,
        "llm_calls_used": 1,
        "retries": 0,
        "parse_errors": 0,
        "artifacts_dir": "artifacts",
        "created_at": "2026-11-28T14:21:20.523708Z",
    }


def _cli(
    state_dir: Path, name: str, doc: dict[str, Any], capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, str]:
    run = state_dir / name
    run.mkdir(parents=True)
    (run / "checkpoint.json").write_text(json.dumps(doc), encoding="utf-8")
    capsys.readouterr()
    rc = main(["trace", "--state-dir", str(state_dir), "--run-dir", str(run), *extra])
    return rc, capsys.readouterr().out


HOSTILE_STEPS: list[tuple[str, str]] = [
    ("plan", "plan " + OTHER_CONTROLS),
    ("act", HOSTILE_ACT),
    ("check", "check \x1b[31mred\x1b[0m"),
    ("act", WIDE_ESC),
    ("act", MULTILINE),
    ("act", OTHER_CONTROLS),
]

CLEAN_STEPS: list[tuple[str, str]] = [
    ("plan", "plan: café 日本語 🚀 " + "x" * 90),
    ("act", "wrote 12 chars\tto  artifacts/é.md"),
    ("check", "both exist; goal complete"),
]
CLEAN_TITLE = "Café plan — 日本語 🚀"
# Captured by running the pre-change product (21edd79) on this exact fixture:
# clean text must render byte-identically after the change (behaviour 5).
CLEAN_EXPECTED_STEP_LINES = [
    "[0] plan plan: café 日本語 🚀 " + "x" * 62 + "…",
    "[1] act wrote 12 chars to artifacts/é.md",
    "[2] check both exist; goal complete  done=false",
]


def test_trace_human_render_escapes_control_chars(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad: list[str] = []
    hostile = _checkpoint(HOSTILE_TITLE, HOSTILE_STEPS)

    rc, cli_out = _cli(tmp_path / "s", "run-hostile", hostile, capsys)
    if rc != 0:
        bad.append(f"setup: trace rc={rc}")
    inproc = _render_trace(RunState.model_validate(hostile), Path("run-x"))
    renders = {"cli": cli_out, "inproc": inproc}

    for label, out in renders.items():
        lines = out.splitlines()
        step_lines = [ln for ln in lines if _STEP_RE.match(ln)]
        # B1: no ESC / BEL anywhere; the act line shows the escaped literal.
        if "\x1b" in out or "\x07" in out:
            bad.append(f"B1[{label}]: raw ESC/BEL in render: {out!r}")
        act1 = [ln for ln in lines if ln.startswith("[1] act ")]
        if not act1 or "\\x1b]0;PWNED\\x07" not in act1[0]:
            bad.append(f"B1[{label}]: act line lacks escaped literal: {act1!r}")
        # B2: \n is the only control character in the whole render.
        ctrl = sorted({hex(ord(c)) for c in out if _is_control(c) and c != "\n"})
        if ctrl:
            bad.append(f"B2[{label}]: control chars {ctrl} in render: {out!r}")
        # B2: tab / whitespace still folded to single spaces.
        act4 = [ln for ln in lines if ln.startswith("[4] act ")]
        if not act4 or "line one line two indented" not in act4[0]:
            bad.append(f"B2[{label}]: whitespace not folded on step 4: {act4!r}")
        # B3: goal header carries the escaped title.
        goal = [ln for ln in lines if ln.startswith("goal       :")]
        if not goal or "T \\x1b[2J" not in goal[0]:
            bad.append(f"B3[{label}]: goal header lacks escaped title: {goal!r}")
        # B4: one line per step; output portion <= WIDTH after escaping.
        if len(step_lines) != len(HOSTILE_STEPS):
            bad.append(f"B4[{label}]: {len(step_lines)} step lines for {len(HOSTILE_STEPS)} steps")
        for ln in step_lines:
            m = _STEP_RE.match(ln)
            assert m is not None
            if len(m.group(3)) > WIDTH:
                bad.append(f"B4[{label}]: output portion {len(m.group(3))} > {WIDTH}: {ln!r}")
        wide = [ln for ln in lines if ln.startswith("[3] act ")]
        if not wide or "\\x1b" not in wide[0] or not wide[0].endswith("…"):
            bad.append(f"B4[{label}]: wide ESC step not escaped+truncated: {wide!r}")

    # B5: clean text (non-ASCII printable included) renders byte-identically.
    clean = _checkpoint(CLEAN_TITLE, CLEAN_STEPS)
    rc, clean_out = _cli(tmp_path / "c", "run-clean", clean, capsys)
    clean_in = _render_trace(RunState.model_validate(clean), Path("run-x"))
    for label, out in {"cli": clean_out, "inproc": clean_in}.items():
        got = [ln for ln in out.splitlines() if _STEP_RE.match(ln)]
        if got != CLEAN_EXPECTED_STEP_LINES:
            bad.append(f"B5[{label}]: clean step lines changed: {got!r}")
        goal = [ln for ln in out.splitlines() if ln.startswith("goal       :")]
        if not goal or not goal[0].startswith("goal       : " + CLEAN_TITLE + "  (id="):
            bad.append(f"B5[{label}]: clean goal header changed: {goal!r}")
        if "\\x" in out:
            bad.append(f"B5[{label}]: clean render gained an escape: {out!r}")

    # B6: trace --json keeps the raw strings, ESC included.
    rc, js = _cli(tmp_path / "j", "run-json", hostile, capsys, "--json")
    try:
        doc = json.loads(js)
        outs = [s["output"] for s in doc]
        if rc != 0 or outs != [o for _, o in HOSTILE_STEPS]:
            bad.append(f"B6: --json outputs not raw (rc={rc}): {outs!r}")
    except (ValueError, KeyError, TypeError) as exc:
        bad.append(f"B6: --json not a step array: {exc!r} {js[:300]!r}")
    if "\x1b" in js:
        bad.append("B6: raw ESC byte leaked into the JSON text (must be JSON-escaped)")

    assert not bad, "\n".join(bad)
