"""Black-box oracle for foundry iter 616 (factory iter 350): the LLM-call budget is
documented as what it is -- a SOFT backstop checked before each PLAN, so a run can end
one iteration's PLAN+CHECK calls past N -- instead of the false "Hard cap" (README
``PLA_MAX_LLM_CALLS`` row) and "at most N LLM calls" (``pla run --help``).

Behaviours (pm.md iter 616):
  B1  ``--max-llm-calls 1`` on the fixture workspace exits 0, prints a
      ``status : budget_exhausted`` line, and its checkpoint records 1 < used <= 3.
  B2  the README row keeps flag/default cells, drops "hard cap", says
      "before each PLAN" and names CHECK.
  B3  ``pla run --help`` (whitespace-normalised) drops "at most N LLM calls", says
      "before each PLAN", and keeps the env var / default / synthesize / usage clauses.
  B4  the stated soft bound is the observed one: N <= used <= N + 2 for N in {1, 3}.

The module collects NO item: the suite sits on test_iter263's binding
``MIN_BINDING_HEADROOM`` wall (one new item reds test_iter263::test_b6 and
test_iter270::test_b7), so every arm is a private ``_bN_*`` helper driven by
``iter616_llm_call_budget_documented_as_soft_backstop``, which is hosted by
test_iter252's ``test_b05b_max_llm_calls_bounds_the_same_run_independently``. In process (``cli.main`` + ``monkeypatch.chdir``), offline, no
subprocess, no wall clock; the fixture is copied to ``tmp_path``.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
ROW_KEY = "| `PLA_MAX_LLM_CALLS` |"
STATUS_RE = re.compile(r"^status\s*:\s*(\S+)", re.MULTILINE)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _clear_budget_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("PLA_MAX_LLM_CALLS", "PLA_MAX_ITERATIONS", "PLA_MAX_SECONDS"):
        monkeypatch.delenv(var, raising=False)


def _run_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    n: int,
) -> tuple[int, str, int]:
    """Run the fixture with ``--max-llm-calls n``; return (rc, stdout, llm_calls_used)."""
    root = tmp_path / f"n{n}"
    ws = root / "ws"
    shutil.copytree(FIXTURE_WS, ws)
    state = root / "state"
    monkeypatch.chdir(root)
    capsys.readouterr()
    rc = main(
        [
            "run",
            "--workspace",
            str(ws),
            "--provider",
            "scripted",
            "--scripted-responses",
            str(SCRIPT),
            "--state-dir",
            str(state),
            "--max-llm-calls",
            str(n),
        ]
    )
    out = capsys.readouterr().out
    checkpoints = sorted(state.rglob("checkpoint.json"))
    assert len(checkpoints) == 1, f"expected one run checkpoint under {state}, got {checkpoints}"
    used = json.loads(checkpoints[0].read_text(encoding="utf-8"))["llm_calls_used"]
    assert isinstance(used, int), f"llm_calls_used must be an int, got {used!r}"
    return rc, out, used


def _b1_one_call_budget_ends_soft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rc, out, used = _run_once(tmp_path, monkeypatch, capsys, 1)
    assert rc == 0, f"a budget-exhausted run exits 0, got {rc}: {out}"
    statuses = STATUS_RE.findall(out)
    assert statuses == ["budget_exhausted"], f"expected one budget_exhausted status line: {out}"
    assert 1 < used <= 1 + 2, (
        f"--max-llm-calls 1 must finish the in-flight iteration (PLAN+CHECK): used={used}"
    )


def _readme_row_cells() -> list[str]:
    rows = [ln for ln in README.read_text(encoding="utf-8").splitlines() if ln.startswith(ROW_KEY)]
    assert len(rows) == 1, f"expected exactly one PLA_MAX_LLM_CALLS row, got {rows}"
    cells = [c.strip() for c in rows[0].strip().strip("|").split("|")]
    assert len(cells) == 4, f"row must keep 4 cells (var|flag|default|meaning): {cells}"
    return cells


def _b2_readme_row_is_truthful() -> None:
    var, flag, default, meaning = _readme_row_cells()
    assert (var, flag, default) == ("`PLA_MAX_LLM_CALLS`", "`--max-llm-calls`", "`24`"), (
        var,
        flag,
        default,
    )
    assert "hard cap" not in meaning.lower(), f"the budget is soft, not a hard cap: {meaning}"
    assert "before each PLAN" in meaning, f"row must say it is checked before each PLAN: {meaning}"
    assert "CHECK" in meaning.replace("before each PLAN", ""), (
        f"row must name the CHECK call that can run past N: {meaning}"
    )
    assert "synthesize" in meaning, f"row must keep the synthesize-not-counted clause: {meaning}"


def _b3_help_is_truthful(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("COLUMNS", "100")
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["run", "--help"])
    assert exc.value.code == 0, f"--help exits 0, got {exc.value.code!r}"
    text = _norm(capsys.readouterr().out)
    opts = text.find("options:")
    assert opts >= 0, f"run --help has no options section: {text[:200]}"
    start = text.find("--max-llm-calls", opts)
    assert start >= 0, "run --help must list --max-llm-calls under options"
    # The flag's help runs until the next option line ("--x" / "-x" preceded by a space).
    nxt = re.search(r" --(?!max-llm-calls)[a-z][a-z-]+ ", text[start + 16 :])
    block = text[start : start + 16 + nxt.start()] if nxt else text[start:]
    assert "at most n llm calls" not in block.lower(), f"false 'at most N' claim: {block}"
    assert "before each PLAN" in block, f"help must say checked before each PLAN: {block}"
    for clause in ("PLA_MAX_LLM_CALLS", "default 24", "synthesize", ">= 1", "exit 2"):
        assert clause in block, f"help lost the {clause!r} clause: {block}"


def _b4_observed_bound_matches_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for n in (1, 3):
        rc, out, used = _run_once(tmp_path, monkeypatch, capsys, n)
        assert rc == 0, f"N={n}: exit {rc}: {out}"
        assert n <= used <= n + 2, f"N={n}: llm_calls_used={used} outside [N, N+2]"
        statuses = STATUS_RE.findall(out)
        assert statuses and statuses[0] in {"budget_exhausted", "done"}, (
            f"N={n}: unexpected status {statuses}: {out}"
        )


def iter616_llm_call_budget_documented_as_soft_backstop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _clear_budget_env(monkeypatch)
    _b1_one_call_budget_ends_soft(tmp_path / "b1", monkeypatch, capsys)
    _b2_readme_row_is_truthful()
    _b3_help_is_truthful(monkeypatch, capsys)
    _b4_observed_bound_matches_docs(tmp_path / "b4", monkeypatch, capsys)


def test_iter616_llm_call_budget_documented_as_soft_backstop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter616_llm_call_budget_documented_as_soft_backstop(tmp_path / "iter616", monkeypatch, capsys)
