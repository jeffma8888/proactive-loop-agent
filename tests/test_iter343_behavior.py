"""Black-box oracle for iteration 343 (foundry iter 608, ROADMAP #393).

Feature under test: ``pla runs`` (the listing) and ``pla runs --prune`` decide
``--status`` / ``--goal`` / ``--older-than`` through ONE shared predicate,
``cli._run_matches``, on ONE ``_load_run_state`` per run; the duplicate
``cli._run_older_than`` is deleted. User-visible output is byte-identical.

ISOLATION CONTRACT (honored): written against the iteration spec's "Expected
Behaviors" only. ``pla run`` / ``pla runs`` are driven in-process through
``cli.main``; the spec-named seams (``_load_run_state``, ``_run_matches``,
``_state_older_than``) are called or counted, never read. The implementation
source was not read.

Offline and deterministic: scripted provider, no subprocess, no network. The
fixture workspace is a private ``tmp_path`` copy stamped to one known age, and
the one "young" run's ``created_at`` is written relative to ``datetime.now(UTC)``
at test time, so a fresh clone (mtimes = now) reads exactly as this checkout.
Kept to a handful of collected items so the suite total does not cross the next
published floor boundary.
"""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Final

import pytest

from proactive_loop import cli

REPO: Final = Path(__file__).resolve().parents[1]
SRC: Final = REPO / "src"
CLI_PY: Final = SRC / "proactive_loop" / "cli.py"
FIXTURE: Final = REPO / "examples" / "fixture_workspace"
SCRIPT: Final = REPO / "examples" / "scripted_responses.json"
STAMP_AGE_SEC: Final = 6 * 60 * 60
RUN_IDS: Final = ("run-a1", "run-b2", "run-c3", "run-d4", "run-e5", "run-f6")


def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("PLA_"):
            monkeypatch.delenv(key, raising=False)


def _scripted_run(root: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """One real scripted run; returns its run dir (has checkpoint.json + artifacts)."""
    ws = root / "ws"
    shutil.copytree(FIXTURE, ws)
    stamp = time.time() - STAMP_AGE_SEC
    for path in [ws, *ws.rglob("*")]:
        os.utime(path, (stamp, stamp))
    sd = root / "src_state"
    capsys.readouterr()
    rc = cli.main(
        [
            "run", "--workspace", str(ws), "--provider", "scripted",
            "--scripted-responses", str(SCRIPT), "--state-dir", str(sd),
        ]
    )
    capsys.readouterr()
    assert rc == 0
    src = next(p for p in sd.iterdir() if (p / "checkpoint.json").is_file())
    return src


def _build_state(root: Path, src: Path) -> Path:
    """The spec's 6-dir fixture, built by copying one real scripted run."""
    young = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    specs: dict[str, object] = {
        "run-a1": ("done", "Alpha plan", "2020-01-01T00:00:00Z"),
        "run-b2": ("running", "Bravo build", "2020-02-01T00:00:00Z"),
        "run-c3": None,
        "run-d4": "corrupt",
        "run-e5": ("done", "Charlie notes", "2020-03-01T00:00:00"),
        "run-f6": ("done", "Delta", young),
    }
    base = json.loads((src / "checkpoint.json").read_text(encoding="utf-8"))
    sd = root / "state"
    sd.mkdir(parents=True)
    for name, spec in specs.items():
        d = sd / name
        shutil.copytree(src, d)
        cp = d / "checkpoint.json"
        if spec is None:
            cp.unlink()
        elif spec == "corrupt":
            cp.write_text("{not json", encoding="utf-8")
        else:
            assert isinstance(spec, tuple)
            status, title, created = spec
            doc = json.loads(json.dumps(base))
            doc.update(status=status, created_at=created)
            doc["goal"]["title"] = title
            cp.write_text(json.dumps(doc), encoding="utf-8")
    assert sorted(p.name for p in sd.iterdir()) == list(RUN_IDS)
    return sd


@pytest.fixture
def state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> Path:
    _clean_env(monkeypatch)
    src = _scripted_run(tmp_path / "seed", capsys)
    return _build_state(tmp_path / "fx", src)


def _main(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = cli.main(list(argv))
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _listed(capsys: pytest.CaptureFixture[str], sd: Path, *filters: str) -> set[str]:
    rc, out, _ = _main(capsys, "runs", "--state-dir", str(sd), "--json", *filters)
    assert rc == 0, out
    return {row["run_id"] for row in json.loads(out)}


def _prune_doc(capsys: pytest.CaptureFixture[str], sd: Path, *filters: str) -> dict[str, object]:
    rc, out, err = _main(capsys, "runs", "--state-dir", str(sd), "--prune", "--json", *filters)
    assert rc == 0, (out, err)
    doc = json.loads(out)
    assert isinstance(doc, dict)
    return doc


def _names(items: object) -> set[str]:
    assert isinstance(items, list)
    return {Path(str(x)).name for x in items}


def _counter(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    hits = [0]
    real = cli._load_run_state

    def _wrap(*a: object, **k: object) -> object:
        hits[0] += 1
        return real(*a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(cli, "_load_run_state", _wrap)
    return hits


# B1 -----------------------------------------------------------------------------------
def test_b1_prune_selection_equals_listing_over_every_combination(
    state: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    statuses: list[tuple[str, ...]] = [(), ("--status", "done"), ("--status", "running")]
    goals: list[tuple[str, ...]] = [(), ("--goal", ""), ("--goal", "a"), ("--goal", "CHARLIE")]
    ages: list[tuple[str, ...]] = [(), ("--older-than", "1"), ("--older-than", "1e6")]
    nonempty = 0
    for s, g, a in itertools.product(statuses, goals, ages):
        filters = (*s, *g, *a)
        listed = _listed(capsys, state, *filters)
        selected = _names(_prune_doc(capsys, state, *filters)["selected"])
        assert listed == selected, (filters, listed, selected)
        nonempty += bool(listed)
    assert nonempty >= 10, "vacuous sweep: too few combinations selected anything"
    # Dry runs deleted nothing.
    assert sorted(p.name for p in state.iterdir()) == list(RUN_IDS)


def test_b1_concrete_pins(state: Path, capsys: pytest.CaptureFixture[str]) -> None:
    done_old = ("--status", "done", "--older-than", "1")
    assert _names(_prune_doc(capsys, state, *done_old)["selected"]) == {"run-a1", "run-e5"}
    assert _listed(capsys, state, *done_old) == {"run-a1", "run-e5"}
    old = ("--older-than", "1")
    assert _names(_prune_doc(capsys, state, *old)["selected"]) == {"run-a1", "run-b2", "run-e5"}
    assert _listed(capsys, state, *old) == {"run-a1", "run-b2", "run-e5"}


# B2 / B3 ------------------------------------------------------------------------------
def test_b2_one_checkpoint_load_per_run(
    state: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    hits = _counter(monkeypatch)
    filters = ("--status", "done", "--older-than", "1e-8")
    doc = _prune_doc(capsys, state, *filters)
    assert _names(doc["selected"]) == {"run-a1", "run-e5", "run-f6"}
    assert hits[0] == len(RUN_IDS), hits
    hits[0] = 0
    assert _listed(capsys, state, *filters) == {"run-a1", "run-e5", "run-f6"}
    assert hits[0] == len(RUN_IDS), hits


def test_b3_unfiltered_prune_reads_no_checkpoint(
    state: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    hits = _counter(monkeypatch)
    doc = _prune_doc(capsys, state)
    assert _names(doc["selected"]) == set(RUN_IDS)
    assert hits[0] == 0, hits


# B4 -----------------------------------------------------------------------------------
def test_b4_output_shape_delete_and_symlink_refusal(
    state: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    filters = ("--status", "done", "--older-than", "1")
    doc = _prune_doc(capsys, state, *filters)
    assert set(doc) == {"dry_run", "status", "selected", "refused", "deleted"}
    # Spec text said ``deleted`` is ``[]``; the shipped contract (test_iter126/317) is an
    # int count, 0 on a dry run -- "output unchanged" means the shipped contract wins.
    assert doc["dry_run"] is True and doc["deleted"] == 0
    assert isinstance(doc["deleted"], int) and not isinstance(doc["deleted"], bool)
    assert _names(doc["selected"]) == {"run-a1", "run-e5"} and doc["refused"] == []

    # A run-* symlink to a matching run (target outside the state dir) is refused.
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "run-x9"
    shutil.copytree(state / "run-a1", target)
    link = state / "run-z9"
    link.symlink_to(target, target_is_directory=True)

    rc, _out, err = _main(capsys, "runs", "--state-dir", str(state), "--prune", "--yes", *filters)
    assert rc == 0, err
    refused = [ln for ln in err.splitlines() if "refused" in ln]
    assert refused and any("run-z9" in ln for ln in refused), err
    assert link.is_symlink() and (target / "checkpoint.json").is_file()
    assert not (state / "run-a1").exists() and not (state / "run-e5").exists()
    for name in ("run-b2", "run-c3", "run-d4", "run-f6"):
        assert (state / name).is_dir(), name
    link.unlink()
    assert _listed(capsys, state) == {"run-b2", "run-c3", "run-d4", "run-f6"}


# B5 -----------------------------------------------------------------------------------
def test_b5_duplicate_is_gone() -> None:
    assert not hasattr(cli, "_run_older_than")
    hits = [
        str(p.relative_to(REPO))
        for p in SRC.rglob("*.py")
        if "_run_older_than" in p.read_text(encoding="utf-8")
    ]
    assert hits == [], hits
    assert callable(getattr(cli, "_run_matches", None))
    text = CLI_PY.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if "_state_older_than(" in ln]
    assert len(lines) == 2, lines
    assert any(re.match(r"\s*def _state_older_than\(", ln) for ln in lines), lines
    # The non-def occurrence lives inside _run_matches.
    m = re.search(r"^def _run_matches\(.*?(?=^def |\Z)", text, re.S | re.M)
    assert m is not None and "_state_older_than(" in m.group(0)


# B6 -----------------------------------------------------------------------------------
def test_b6_predicate_unit_contract(state: Path) -> None:
    rm = cli._run_matches
    now = datetime.now(timezone.utc)
    assert rm(None, status=None, goal_lower=None, older_than=None, now=None) is True
    assert rm(None, status="done", goal_lower=None, older_than=None, now=None) is False
    assert rm(None, status=None, goal_lower="", older_than=None, now=None) is True
    assert rm(None, status=None, goal_lower=None, older_than=1.0, now=now) is False
    a1 = cli._load_run_state(state / "run-a1")
    assert a1 is not None
    assert rm(a1, status=None, goal_lower=None, older_than=1.0, now=None) is False
    assert rm(a1, status=None, goal_lower=None, older_than=1.0, now=now) is True
    assert rm(a1, status="done", goal_lower="alpha", older_than=None, now=None) is True
    assert rm(a1, status="running", goal_lower=None, older_than=None, now=None) is False
    with pytest.raises(TypeError):
        rm(None, None, None, None, None)  # type: ignore[misc]
