"""Black-box oracle for foundry iter 612 (factory iter 347): ``pla resume`` writes and
adopts a run's artifacts under ``<resolved run dir>/artifacts`` even when it runs from a
different working directory than the ``run`` that produced the run dir.

Before this change a ``run --state-dir st`` (relative) checkpointed
``artifacts_dir: "st/run-<id>/artifacts"`` as typed, and ``resume`` fed that string
straight back to the tool registry. So a supervisor resuming from another cwd exited 0
``done`` while it wrote its artifacts into a stray ``<cwd>/st/run-<id>/artifacts/`` tree
outside the state dir.

The module collects NO item: ``iter612_resume_artifacts_stay_in_run_dir`` is hosted by
test_iter342 ``test_b2`` because the suite sits on test_iter270's binding item wall.
No network, no wall clock, no subprocess.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
ROADMAP = REPO / "ROADMAP.md"
ROW_PREFIX = "- #397 "


def _call(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = main(argv)
    out, err = capsys.readouterr()
    return rc, out, err


def _files_under(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def iter612_resume_artifacts_stay_in_run_dir(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Produce a budget-exhausted run with a RELATIVE --state-dir from cwd ``c1``, then
    resume it by absolute state dir + bare run id from an empty cwd ``c2``."""
    for key in list(os.environ):
        if key.startswith("PLA_"):
            monkeypatch.delenv(key, raising=False)
    c1, c2 = base / "c1", base / "c2"
    c1.mkdir(parents=True)
    c2.mkdir()
    shutil.copytree(FIXTURE_WS, c1 / "ws")

    # 1. The producing run: relative workspace AND relative state dir, bound to 1 iteration.
    monkeypatch.chdir(c1)
    rc, _, err = _call(
        [
            "run", "--workspace", "ws", "--state-dir", "st",
            "--scripted-responses", str(SCRIPT), "--max-iterations", "1",
        ],
        capsys,
    )
    assert rc == 0, err
    sd = c1 / "st"
    runs = sorted(p.name for p in sd.iterdir() if p.is_dir() and p.name.startswith("run-"))
    assert len(runs) == 1, runs
    rid = runs[0]
    run_dir = sd / rid
    art = run_dir / "artifacts"
    before = _files_under(art)
    assert before, "the 1-iteration run must already have written an artifact"
    # The precondition that made the bug reachable: the checkpoint records it as typed.
    recorded = json.loads((run_dir / "checkpoint.json").read_text())["artifacts_dir"]
    assert not Path(recorded).is_absolute(), recorded

    # 2. The supervisor: another cwd, absolute state dir, the bound raised by env.
    monkeypatch.chdir(c2)
    monkeypatch.setenv("PLA_MAX_ITERATIONS", "8")
    rc, out, err = _call(
        [
            "resume", "--state-dir", str(sd), "--run-dir", rid,
            "--scripted-responses", str(SCRIPT), "--json",
        ],
        capsys,
    )
    monkeypatch.delenv("PLA_MAX_ITERATIONS")
    assert rc == 0, err
    payload = json.loads(out)
    assert payload["status"] == "done", payload["status"]
    assert payload["run_dir"] == str(run_dir), payload["run_dir"]

    # B1: nothing at all is created under the resuming cwd.
    assert list(c2.iterdir()) == [], sorted(p.name for p in c2.rglob("*"))
    # B2: every reported artifact is an existing file under <run_dir>/artifacts, and the
    # reported set equals what is on disk there (adopted + newly written).
    after = _files_under(art)
    assert after > before, (before, after)
    reported = [Path(a) for a in payload["artifacts"]]
    assert all(p.is_file() for p in reported), payload["artifacts"]
    assert {p.resolve().relative_to(art.resolve()).as_posix() for p in reported} == after
    # B3: `runs` (which counts <run_dir>/artifacts on disk) agrees with the resume report.
    rc, out, err = _call(["runs", "--state-dir", str(sd), "--json"], capsys)
    assert rc == 0, err
    rows = {r["run_id"]: r for r in json.loads(out)}
    assert rows[rid]["status"] == "done"
    assert rows[rid]["artifacts"] == len(after), rows[rid]

    # B4: a second resume from yet another cwd is the documented no-op and still
    # reports the same artifacts from the run dir.
    c3 = base / "c3"
    c3.mkdir()
    monkeypatch.chdir(c3)
    rc, out, err = _call(
        ["resume", "--state-dir", str(sd), "--run-dir", rid, "--json"], capsys
    )
    assert rc == 0, err
    again = json.loads(out)
    assert again["status"] == "done"
    assert sorted(again["artifacts"]) == sorted(payload["artifacts"])
    assert list(c3.iterdir()) == []

    # The ledger row this iteration ships.
    rows_md = [ln for ln in ROADMAP.read_text().splitlines() if ln.startswith(ROW_PREFIX)]
    assert len(rows_md) == 1 and "(foundry iter 327)" in rows_md[0], rows_md


def test_iter612_resume_artifacts_stay_in_run_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter612_resume_artifacts_stay_in_run_dir(tmp_path / "iter612", monkeypatch, capsys)
