"""Black-box oracle for factory iteration 621 -- the CHECK prompt caps its observation.

Feature under test: the L1 CHECK prompt forwards at most
``proactive_loop.loop.executor._MAX_CHECK_OBSERVATION_CHARS == 4000`` chars of the latest
tool observation; a longer observation is cut to its first 4000 chars plus the one-line
trailer ``\\n... (observation truncated: showing first 4000 of {M} chars)``. A small
observation (including exactly 4000 chars and the empty string) is byte-identical to the
pre-feature prompt. The PLAN prompt is unchanged, and the checkpoint's ACT step still
persists the FULL observation.

MODULE NAME (derived from the repo, never from the state dir): ``git ls-files tests``
tops out at ``test_iter354_behavior.py`` and ``git cat-file -e
HEAD:tests/test_iter355_behavior.py`` FAILED, so 355 is the next free number.

ISOLATION CONTRACT (honored). Every assertion is derived from this iteration's ``pm.md``
Expected Behaviors 1-5, the product's observable output (``main(argv)`` in-process,
``--provider scripted``), the on-disk checkpoint, and the method names the spec itself
names (``GoalLoop._check_prompt`` / ``_plan_prompt`` / ``_llm``). No ``src/`` was read.

ZERO COLLECTED ITEMS. The suite's binding headroom (``make readme-headroom``:
``binding_headroom=6``) is a shared, fragile wall, so this module defines no ``test_*``
function. Its entry ``iter621_check_prompt_observation_cap`` is HOSTED by
``tests/test_iter13_behavior.py::test_behavior_16_plan_prompt_advertises_search_files``
(the sibling L1 prompt-rendering test).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.cli import main
from proactive_loop.config import Settings
from proactive_loop.llm.client import ScriptedLLMClient
from proactive_loop.loop import executor
from proactive_loop.loop.executor import GoalLoop
from proactive_loop.loop.tools import ToolRegistry
from proactive_loop.models import CandidateGoal, RunState

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "examples" / "scripted_responses.json"
FIXTURE = REPO / "examples" / "fixture_workspace"
CAP = 4000
CHECK_TAIL = 'Is the goal complete? Reply with JSON: {"done": true|false, "reason": "..."}'
TITLE = "Inspect the large log file"


def _goal(title: str = TITLE) -> CandidateGoal:
    return CandidateGoal(
        title=title,
        rationale="the check step must stay bounded however large an observation is",
        suggested_first_steps=["read the file"],
    )


def _loop(tmp_path: Path) -> GoalLoop:
    ws, art = tmp_path / "pws", tmp_path / "part"
    ws.mkdir(exist_ok=True)
    art.mkdir(exist_ok=True)
    tools = ToolRegistry(workspace_root=ws, artifacts_dir=art)
    return GoalLoop(ScriptedLLMClient([]), Settings(), tools, sleep=lambda _: None)


def _head_prompt(title: str, observation: str) -> str:
    """The pre-feature (HEAD) CHECK prompt, verbatim from the spec's Behavior 2."""
    return f"GOAL: {title}\nLATEST OBSERVATION:\n{observation}\n\n" + CHECK_TAIL


def _trailer(m: int) -> str:
    return f"\n... (observation truncated: showing first {CAP} of {m} chars)"


# ---------------------------------------------------------------------------
# Behavior 1 -- the module-level constant.
# ---------------------------------------------------------------------------
def _b1_constant_is_a_4000_int() -> None:
    value = getattr(executor, "_MAX_CHECK_OBSERVATION_CHARS", None)
    assert type(value) is int, f"executor._MAX_CHECK_OBSERVATION_CHARS must be an int; got {value!r}"
    assert value == CAP, f"the CHECK observation cap must be {CAP}; got {value!r}"


# ---------------------------------------------------------------------------
# Behavior 2 -- small observations leave the prompt byte-identical.
# ---------------------------------------------------------------------------
def _b2_small_observation_is_byte_identical(tmp_path: Path) -> None:
    loop = _loop(tmp_path)
    state = RunState(goal=_goal())
    for observation in ("", "wrote learning_plan.md (312 chars)", "x" * (CAP - 1), "y" * CAP):
        got = loop._check_prompt(state, observation)
        assert got == _head_prompt(TITLE, observation), (
            f"an observation of {len(observation)} chars (<= {CAP}) must NOT be truncated; "
            f"prompt differs from HEAD:\n{got[-300:]!r}"
        )
        assert "observation truncated" not in got


# ---------------------------------------------------------------------------
# Behavior 3 -- large observations are cut to the first 4000 chars plus one trailer.
# ---------------------------------------------------------------------------
def _b3_large_observation_is_truncated(tmp_path: Path) -> None:
    loop = _loop(tmp_path)
    state = RunState(goal=_goal())
    sentinel = "Z" * 10
    for observation in ("a" * CAP + sentinel, "a" * CAP + "#", ("0123456789" * 5000) + sentinel):
        m = len(observation)
        got = loop._check_prompt(state, observation)
        expected = _head_prompt(TITLE, observation[:CAP] + _trailer(m))
        assert got == expected, (
            f"an observation of {m} chars must be cut to its first {CAP} plus the trailer;\n"
            f"got tail {got[-300:]!r}"
        )
        assert observation[:CAP] in got
        assert observation[CAP:] not in got.split("LATEST OBSERVATION:\n", 1)[1], (
            "no char from index 4000 onward may reach the CHECK prompt"
        )
        assert got.count(f"observation truncated: showing first {CAP} of {m} chars") == 1
        assert len(got) <= len(TITLE) + CAP + 200, f"CHECK prompt is {len(got)} chars"
        assert got.startswith(f"GOAL: {TITLE}\nLATEST OBSERVATION:\n")
        assert got.endswith("\n\n" + CHECK_TAIL)
    sentinel_obs = "a" * CAP + sentinel
    assert sentinel not in loop._check_prompt(state, sentinel_obs), "the sentinel tail leaked"


# ---------------------------------------------------------------------------
# Behavior 5 -- the PLAN prompt is unaffected (its own [:200] cap stays in force).
# ---------------------------------------------------------------------------
def _b5_plan_prompt_unaffected(tmp_path: Path) -> None:
    loop = _loop(tmp_path)
    state = RunState(goal=_goal())
    baseline = loop._plan_prompt(state)
    assert isinstance(baseline, str) and TITLE in baseline
    # Rendering the CHECK prompt (small or large) must not perturb PLAN rendering.
    loop._check_prompt(state, "q" * (CAP * 3))
    assert loop._plan_prompt(state) == baseline, "PLAN prompt changed after a CHECK render"
    assert "observation truncated" not in baseline


# ---------------------------------------------------------------------------
# Behavior 4 -- end to end through `pla run`: bounded CHECK prompts, same outcome,
# full ACT output persisted.
# ---------------------------------------------------------------------------
def _stamped_workspace(root: Path, big: str) -> Path:
    dest = root / "workspace"
    shutil.copytree(FIXTURE, dest)
    (dest / "big.log").write_text(big, encoding="utf-8")
    stamp = time.time() - 3600  # mtime rule: never depend on checkout time
    for path in [dest, *dest.rglob("*")]:
        os.utime(path, (stamp, stamp))
    return dest


def _script(root: Path) -> Path:
    synth = json.loads(SCRIPT.read_text(encoding="utf-8"))["responses"][0]
    assert synth["tag"] == "synthesize"
    plan = {"thought": "read the big file", "action": {"tool": "read_file", "args": {"path": "big.log"}}}
    responses = [
        synth,
        {"tag": "plan", "text": json.dumps(plan)},
        {"tag": "check", "text": json.dumps({"done": False, "reason": "read it once"})},
        {"tag": "plan", "text": json.dumps(plan)},
        {"tag": "check", "text": json.dumps({"done": True, "reason": "inspected the file"})},
    ]
    path = root / "script.json"
    path.write_text(json.dumps({"responses": responses}), encoding="utf-8")
    return path


def _b4_end_to_end_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    for key in [k for k in os.environ if k.startswith("PLA_")]:
        monkeypatch.delenv(key, raising=False)
    root = tmp_path / "b4"
    root.mkdir()
    sentinel = "END-OF-BIG-FILE-SENTINEL-621"
    big = ("line of log text 0123456789\n" * 2000)[: 50_000 - len(sentinel)] + sentinel
    assert len(big) == 50_000
    ws = _stamped_workspace(root, big)
    script = _script(root)
    state_dir = root / "state"

    prompts: list[str] = []
    original = GoalLoop._llm

    def spy(self: GoalLoop, *args: Any, **kwargs: Any) -> Any:
        prompts.extend(a for a in [*args, *kwargs.values()] if isinstance(a, str))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(GoalLoop, "_llm", spy)
    capsys.readouterr()
    rc = main(
        [
            "run",
            "--workspace",
            str(ws),
            "--provider",
            "scripted",
            "--scripted-responses",
            str(script),
            "--state-dir",
            str(state_dir),
            "--json",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0, f"a scripted run ending in done:true must exit 0; got {rc}\n{out[-2000:]}"
    dispatched = json.loads(out)["dispatched"]
    assert isinstance(dispatched, dict) and dispatched["status"] == "done", dispatched

    checks = [p for p in prompts if "LATEST OBSERVATION:" in p]
    assert len(checks) == 2, f"expected 2 CHECK prompts through GoalLoop._llm; got {len(checks)}"
    for p in checks:
        assert len(p) <= CAP + 400, f"a CHECK prompt is {len(p)} chars (> {CAP + 400})"
        assert sentinel not in p, "the file's tail (past char 4000) reached a CHECK prompt"
        assert p.count(f"observation truncated: showing first {CAP} of {len(big)} chars") == 1

    run_dirs = sorted(state_dir.glob("run-*"))
    assert len(run_dirs) == 1, run_dirs
    ckpt = json.loads((run_dirs[0] / "checkpoint.json").read_text(encoding="utf-8"))
    act_outputs = [s.get("output") for s in ckpt["steps"] if str(s.get("phase", s.get("kind", ""))).lower() == "act"]
    assert act_outputs, f"no ACT steps in checkpoint: {[sorted(s) for s in ckpt['steps']]}"
    for output in act_outputs:
        assert output == big, (
            f"the checkpoint's ACT step must keep the FULL file ({len(big)} chars); "
            f"got {len(output) if isinstance(output, str) else output!r}"
        )


def iter621_check_prompt_observation_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """Hosted entry: every Expected Behavior 1-5 arm, in spec order."""
    base = tmp_path / "iter621"
    base.mkdir()
    _b1_constant_is_a_4000_int()
    _b2_small_observation_is_byte_identical(base)
    _b3_large_observation_is_truncated(base)
    _b4_end_to_end_run(base, monkeypatch, capsys)
    _b5_plan_prompt_unaffected(base)


def test_iter621_check_prompt_observation_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter621_check_prompt_observation_cap(tmp_path, monkeypatch, capsys)
