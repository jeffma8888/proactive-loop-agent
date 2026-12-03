"""Black-box oracle for foundry iteration 327 (state-dir iteration 622): L0 retry backoff is capped by
the run's ``--max-seconds`` / ``PLA_MAX_SECONDS`` wall-clock ceiling.

WHY THIS MODULE EXISTS. The L1 wall-clock ceiling used to be checked only before each PLAN, while
``with_retry`` slept its full exponential backoff unconditionally -- so a throttling provider
stretched a "1 s" run to 7 s. Now, when a ceiling is set, every backoff sleep is clamped to the
time left, and a transient failure that arrives with no time left ends the run
``budget_exhausted`` with no further sleep or attempt. With no ceiling nothing changes.

WHAT THIS MODULE GRADES (spec behaviors 1-7). It collects ZERO items of its own: ``make
readme-headroom`` read ``binding_headroom=6 == MIN_BINDING_HEADROOM`` at HEAD, i.e. no free item, so
the ``_bN_*`` helpers below run through ``iter356_backoff_cap``, which
``tests/test_loop.py::test_goalloop_recovers_from_throttle_within_a_run`` calls (its retry fence):
(1)+(2) no ceiling / a roomy ceiling leave the backoff sequence ``[1, 2, 4]`` and the run's
outcome unchanged, and the retry path reads no extra clock values when no ceiling is set;
(3) a tight ceiling clamps the last sleep to the time left and the successful attempt's iteration
still completes; (4) no time left stops the run before another attempt, for both the ``plan`` and
the ``check`` tag, persisting ``budget_exhausted`` and logging one WARNING; (5) the
``with_retry(..., remaining=...)`` unit contract; (6) an end-to-end ``pla run --max-seconds 0.5``
under three throttles stops ``budget_exhausted`` with fewer retries than the three an uncapped
backoff makes (a deterministic discriminator -- no wall-clock assertion, ship hazard H2);
(7) the README configuration row and ``run --help`` document the cap.

ISOLATION CONTRACT (honored). Drives ``GoalLoop``, ``with_retry``, ``Checkpoint`` and
``proactive_loop.cli.main`` as an embedding host would, plus README.md as a reader would; no file
under ``src/`` was read, no engineer/reviewer notes, no ``git diff``. Offline and deterministic:
the only LLM is ``ScriptedLLMClient`` / the bundled ``scripted`` provider, and every loop-level
clock is a fake whose time advances only through the injected ``sleep``.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any, Final

import pytest

from proactive_loop.cli import main
from proactive_loop.config import RetryPolicy, Settings
from proactive_loop.llm.client import LLMThrottleError, ScriptedLLMClient
from proactive_loop.loop.executor import GoalLoop
from proactive_loop.loop.resilience import Checkpoint, RetryDeadlineExceeded, with_retry
from proactive_loop.loop.tools import ToolRegistry
from proactive_loop.models import CandidateGoal, RunStatus, StepKind

REPO: Final[Path] = Path(__file__).resolve().parents[1]
README: Final[Path] = REPO / "README.md"
FIXTURE: Final[Path] = REPO / "examples" / "fixture_workspace"
SCRIPT: Final[Path] = REPO / "examples" / "scripted_responses.json"
WARNING_TEXT: Final[str] = "L1 time ceiling reached during L0 backoff for"
POLICY: Final[RetryPolicy] = RetryPolicy(
    base_backoff_sec=1.0, backoff_factor=2.0, max_attempts=5, jitter_frac=0.0
)
THROTTLE: Final[dict[str, str]] = {"tag": "plan", "raise": "throttle"}


# --- shared helpers -------------------------------------------------------------------------------


def _goal() -> CandidateGoal:
    return CandidateGoal(
        title="Write a learning plan",
        rationale="capture next steps",
        suggested_first_steps=["draft learning_plan.md"],
    )


def _plan(path: str) -> dict[str, str]:
    action = {"tool": "write_file", "args": {"path": path, "content": "x"}}
    return {"tag": "plan", "text": json.dumps({"thought": "do it", "action": action})}


def _check(done: bool) -> dict[str, str]:
    return {"tag": "check", "text": json.dumps({"done": done, "reason": "r"})}


def _throttles(tag: str, k: int) -> list[dict[str, str]]:
    return [{"tag": tag, "raise": "throttle"} for _ in range(k)]


class _FakeTime:
    """A clock whose time advances only through ``sleep``; counts clock reads and records sleeps."""

    def __init__(self) -> None:
        self.t = 0.0
        self.reads = 0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        self.reads += 1
        return self.t

    def sleep(self, d: float) -> None:
        self.sleeps.append(d)
        self.t += d


class _CountingClient(ScriptedLLMClient):
    """The scripted client, plus a per-tag call counter (counts the call even when it raises)."""

    def __init__(self, entries: list[dict[str, Any]]) -> None:
        super().__init__(entries)
        self.tag_calls: dict[str, int] = {}

    def complete(self, *, system: str, prompt: str, tag: str = "") -> Any:
        self.tag_calls[tag] = self.tag_calls.get(tag, 0) + 1
        return super().complete(system=system, prompt=prompt, tag=tag)


def _run(
    tmp_path: Path,
    entries: list[dict[str, Any]],
    max_seconds: float | None,
    *,
    checkpoint: Checkpoint | None = None,
) -> tuple[Any, _FakeTime, _CountingClient]:
    tools = ToolRegistry(workspace_root=tmp_path / "ws", artifacts_dir=tmp_path / "artifacts")
    fake = _FakeTime()
    client = _CountingClient(entries)
    settings = Settings(max_iterations=3, retry=POLICY, max_seconds=max_seconds)
    loop = GoalLoop(client, settings, tools, checkpoint, sleep=fake.sleep, clock=fake.clock)
    return loop.run(_goal()), fake, client


def _three_iterations_to_done() -> list[dict[str, str]]:
    return [
        _plan("a.md"), _check(False),
        _plan("b.md"), _check(False),
        _plan("c.md"), _check(True),
    ]


# --- (1)+(2) no ceiling or a roomy ceiling = unchanged ---------------------------------------------


def _b1_b2_no_or_roomy_ceiling_leaves_the_backoff_unchanged(tmp_path: Path) -> None:
    kinds3 = [StepKind.PLAN, StepKind.ACT, StepKind.CHECK] * 3

    baseline, base_fake, _ = _run(tmp_path / "k0", _three_iterations_to_done(), None)
    assert baseline.status is RunStatus.DONE and base_fake.sleeps == []

    state, fake, _ = _run(tmp_path / "none", _throttles("plan", 3) + _three_iterations_to_done(), None)
    assert fake.sleeps == [1.0, 2.0, 4.0], f"no ceiling: the backoff is untouched, got {fake.sleeps}"
    assert state.retries == 3
    assert state.status is RunStatus.DONE
    assert [s.kind for s in state.steps] == kinds3
    assert state.iterations_used == 3 and state.llm_calls_used == 6
    assert fake.reads == base_fake.reads, (
        f"with no ceiling the retry path must not consult the clock: {fake.reads} reads with three "
        f"throttles vs {base_fake.reads} without"
    )

    roomy, roomy_fake, _ = _run(tmp_path / "roomy", _throttles("plan", 3) + _three_iterations_to_done(), 100)
    assert roomy_fake.sleeps == [1.0, 2.0, 4.0], f"a roomy ceiling clamps nothing, got {roomy_fake.sleeps}"
    assert roomy.retries == 3
    assert roomy.status is RunStatus.DONE
    assert [s.kind for s in roomy.steps] == kinds3


# --- (3) the sleep is clamped to the time left -----------------------------------------------------


def _b3_a_tight_ceiling_clamps_the_last_sleep_and_the_iteration_completes(tmp_path: Path) -> None:
    # Spare entries after the first iteration so an over-running loop fails on an assertion, not on
    # an exhausted script.
    entries = _throttles("plan", 3) + [_plan("a.md"), _check(False), _plan("b.md"), _check(False)]
    state, fake, client = _run(tmp_path, entries, 5)

    assert fake.sleeps == [1.0, 2.0, 2.0], f"the 4.0 s sleep is clamped to the 2.0 s left, got {fake.sleeps}"
    assert sum(fake.sleeps) <= 5
    assert client.tag_calls.get("plan") == 4, "the 4th attempt is made and succeeds"
    assert [s.kind for s in state.steps] == [StepKind.PLAN, StepKind.ACT, StepKind.CHECK]
    assert state.iterations_used == 1
    assert state.status is RunStatus.BUDGET_EXHAUSTED, "the next pre-PLAN check stops the run"
    assert (tmp_path / "artifacts" / "a.md").is_file()


# --- (4) no time left = stop, with no extra attempt ------------------------------------------------


def _b4_no_time_left_stops_the_run_without_another_attempt(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)

    # plan tag
    ckpt_path = tmp_path / "plan" / "runs" / "state.json"
    entries = _throttles("plan", 3) + [_plan("a.md"), _check(True)]
    state, fake, client = _run(tmp_path / "plan", entries, 1, checkpoint=Checkpoint(ckpt_path))
    assert fake.sleeps == [1.0], f"one clamped sleep, then no time is left; got {fake.sleeps}"
    assert client.tag_calls.get("plan") == 2, f"no 3rd attempt once no time is left; calls={client.tag_calls}"
    assert state.status is RunStatus.BUDGET_EXHAUSTED
    assert state.retries == 1
    assert state.llm_calls_used == 0
    assert state.iterations_used == 0
    assert ckpt_path.is_file(), "the stopped run is checkpointed"
    assert json.loads(ckpt_path.read_text())["status"] == "budget_exhausted"
    plan_warnings = [
        r for r in caplog.records
        if r.levelno == logging.WARNING and f"{WARNING_TEXT} plan" in r.getMessage()
    ]
    assert len(plan_warnings) == 1, [r.getMessage() for r in caplog.records]

    # check tag
    caplog.clear()
    entries = [_plan("a.md")] + _throttles("check", 3) + [_check(True)]
    state, fake, client = _run(tmp_path / "check", entries, 1)
    assert fake.sleeps == [1.0], f"one clamped sleep on CHECK, got {fake.sleeps}"
    assert client.tag_calls.get("check") == 2
    assert state.status is RunStatus.BUDGET_EXHAUSTED
    assert [s.kind for s in state.steps] == [StepKind.PLAN, StepKind.ACT], "PLAN+ACT stay recorded"
    assert state.iterations_used == 0
    check_warnings = [
        r for r in caplog.records
        if r.levelno == logging.WARNING and f"{WARNING_TEXT} check" in r.getMessage()
    ]
    assert len(check_warnings) == 1, [r.getMessage() for r in caplog.records]


# --- (5) with_retry unit contract ------------------------------------------------------------------


def _b5_with_retry_remaining_contract() -> None:
    def throttle_once() -> Any:
        calls = {"n": 0}

        def fn() -> str:
            calls["n"] += 1
            if calls["n"] == 1:
                raise LLMThrottleError("429")
            return "ok"

        return fn

    sleeps: list[float] = []
    retried: list[tuple[int, float]] = []
    with pytest.raises(RetryDeadlineExceeded) as excinfo:
        with_retry(
            throttle_once(),
            POLICY,
            sleep=sleeps.append,
            on_retry=lambda a, d, e: retried.append((a, d)),
            remaining=lambda: 0.0,
        )
    assert sleeps == [] and retried == [], "no sleep and no on_retry once no time is left"
    assert isinstance(excinfo.value.__cause__, LLMThrottleError)

    sleeps = []
    assert with_retry(throttle_once(), POLICY, sleep=sleeps.append, remaining=None) == "ok"
    assert sleeps == [1.0]

    sleeps = []
    assert with_retry(throttle_once(), POLICY, sleep=sleeps.append, remaining=lambda: 0.25) == "ok"
    assert sleeps == [0.25], "the delay is clamped to the time left"

    one_shot = RetryPolicy(base_backoff_sec=1.0, backoff_factor=2.0, max_attempts=1, jitter_frac=0.0)
    with pytest.raises(LLMThrottleError) as last:
        with_retry(throttle_once(), one_shot, sleep=sleeps.append, remaining=lambda: 0.0)
    assert not isinstance(last.value, RetryDeadlineExceeded), "out-of-attempts still re-raises the original"

    def boom() -> str:
        raise ValueError("not retryable")

    sleeps = []
    with pytest.raises(ValueError, match="not retryable"):
        with_retry(boom, POLICY, sleep=sleeps.append, remaining=lambda: 0.0)
    assert sleeps == []


# --- (6)+(7) end-to-end CLI + docs -----------------------------------------------------------------


def _b6_b7_cli_run_stops_under_throttle_and_the_cap_is_documented(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for key in [k for k in os.environ if k.startswith("PLA_")]:
        monkeypatch.delenv(key)
    workspace = tmp_path / "workspace"
    shutil.copytree(FIXTURE, workspace)
    stamp = time.time() - 3600
    for path in [workspace, *workspace.rglob("*")]:
        os.utime(path, (stamp, stamp))
    responses = json.loads(SCRIPT.read_text())["responses"]
    script = tmp_path / "throttled.json"
    script.write_text(json.dumps({"responses": [responses[0], THROTTLE, THROTTLE, THROTTLE, *responses[1:]]}))
    monkeypatch.chdir(tmp_path)

    rc = main(
        [
            "run", "--workspace", str(workspace), "--state-dir", str(tmp_path / "state"),
            "--provider", "scripted", "--scripted-responses", str(script),
            "--max-seconds", "0.5", "--json",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0, out
    dispatched = json.loads(out)["dispatched"]
    assert isinstance(dispatched, dict), out
    assert dispatched["status"] == "budget_exhausted"
    # An uncapped backoff retries all three throttles (1+2+4 s); a capped one stops after the clamped
    # first sleep (plus at most one microsecond-sized sleep from real sleep precision).
    assert dispatched["retries"] <= 2, f"backoff ran past the 0.5 s ceiling: {dispatched}"

    # (7) docs: README row below the marker, and run --help
    text = README.read_text(encoding="utf-8")
    marker = text.index("PORTFOLIO INTRO")
    rows = [ln for ln in text.splitlines() if ln.startswith("| `PLA_MAX_SECONDS` |")]
    assert len(rows) == 1, rows
    row = rows[0]
    assert text.index(row) > marker, "the row lives below the human-owned marker"
    assert len(row.strip().strip("|").split(" | ")) == 4, row
    for needle in ("*(none)*", "BUDGET_EXHAUSTED", "before each PLAN"):
        assert needle in row, needle
    lowered = row.lower()
    assert "backoff" in lowered and "ceiling" in lowered, row
    assert lowered.count("budget_exhausted") >= 2, "the backoff clause names the BUDGET_EXHAUSTED stop"

    with pytest.raises(SystemExit) as excinfo:
        main(["run", "--help"])
    assert excinfo.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert "an in-flight iteration always finishes" not in help_text
    assert "before each PLAN" in help_text
    assert "backoff is also capped by the ceiling" in help_text or (
        "backoff" in help_text and "capped" in help_text
    )


# --- zero-item entry point (hosted by tests/test_loop.py) ------------------------------------------


def iter356_backoff_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Run every behavior helper, each in its own private subdirectory of the host's tmp_path."""
    root = tmp_path / "iter356"
    _b1_b2_no_or_roomy_ceiling_leaves_the_backoff_unchanged(root / "b1")
    _b3_a_tight_ceiling_clamps_the_last_sleep_and_the_iteration_completes(root / "b3")
    _b4_no_time_left_stops_the_run_without_another_attempt(root / "b4", caplog)
    _b5_with_retry_remaining_contract()
    _b6_b7_cli_run_stops_under_throttle_and_the_cap_is_documented(root / "b6", monkeypatch, capsys)


def test_iter622_backoff_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter356_backoff_cap(tmp_path, monkeypatch, capsys, caplog)
