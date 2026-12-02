"""Black-box oracle for foundry iter 607 (factory iter 342): ``pla resume --run-dir`` and
``pla trace --run-dir`` accept the bare run id that ``pla runs`` prints (``run-<12 hex>``),
resolved to ``<state-dir>/<id>`` only when no such path exists from the cwd.

ISOLATION CONTRACT (honored): written from the iteration spec (``pm.md``), ``README.md``,
``ROADMAP.md`` and the conventions under ``tests/``; the product is driven only through its
public surface (``main(argv)`` and the ``--help`` text). No source read, no git history, no
sha pin, no line-number pin, no wall-clock bound, no network.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
README = REPO / "README.md"
UNKNOWN_ID = "run-000000000000"
RUN_ID_RE = re.compile(r"^run-[0-9a-f]{12}$")


def _scrub_env(mp: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("PLA_"):
            mp.delenv(key, raising=False)


def _call(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = main(argv)
    out, err = capsys.readouterr()
    return rc, out, err


@pytest.fixture(scope="module")
def template_sd(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """One budget-exhausted run built once per module (``PLA_MAX_ITERATIONS=1 pla run``)."""
    base = tmp_path_factory.mktemp("iter342_template")
    sd = base / "SD"
    with pytest.MonkeyPatch.context() as mp:
        _scrub_env(mp)
        mp.chdir(base)
        mp.setenv("PLA_MAX_ITERATIONS", "1")
        rc = main(
            [
                "run",
                "--workspace", str(FIXTURE_WS),
                "--scripted-responses", str(SCRIPT),
                "--state-dir", str(sd),
            ]
        )
        assert rc == 0
        mp.delenv("PLA_MAX_ITERATIONS")
    runs = sorted(p.name for p in sd.iterdir() if p.is_dir() and p.name.startswith("run-"))
    assert len(runs) == 1, runs
    return sd, runs[0]


@pytest.fixture
def env(
    template_sd: tuple[Path, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> tuple[Path, str, Path]:
    """Fresh copy of the state dir, cwd = an empty dir that is NOT the state dir, the
    run id taken from ``pla runs --json``."""
    src, _ = template_sd
    sd = tmp_path / "SD"
    shutil.copytree(src, sd)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    _scrub_env(monkeypatch)
    monkeypatch.chdir(cwd)
    rc, out, _ = _call(["runs", "--state-dir", str(sd), "--json"], capsys)
    assert rc == 0
    rows = json.loads(out)
    assert len(rows) == 1
    run_id = rows[0]["run_id"]
    assert RUN_ID_RE.match(run_id), run_id
    assert (sd / run_id / "checkpoint.json").is_file()
    assert not (cwd / run_id).exists()
    return sd, run_id, cwd


def _no_checkpoint(rc: int, out: str, err: str, typed: str) -> None:
    assert rc == 2, (rc, out, err)
    assert err == f"error: no checkpoint found in {typed}\n", err
    assert out == ""


# --- B1 ----------------------------------------------------------------------------------
@pytest.mark.parametrize("extra", [[], ["--json"]], ids=["human", "json"])
def test_b1_trace_bare_id_matches_full_path(env, capsys, extra):
    sd, rid, _ = env
    rc_bare, out_bare, err_bare = _call(
        ["trace", "--state-dir", str(sd), "--run-dir", rid, *extra], capsys
    )
    rc_full, out_full, _ = _call(
        ["trace", "--state-dir", str(sd), "--run-dir", str(sd / rid), *extra], capsys
    )
    assert rc_bare == 0, err_bare
    assert rc_full == 0
    assert out_bare != ""
    assert out_bare == out_full
    if extra:
        json.loads(out_bare)


# --- B2 ----------------------------------------------------------------------------------
def test_b2_resume_bare_id_reports_state_dir_run_dir(env, capsys, tmp_path, monkeypatch):
    sd, rid, _ = env
    rc, out, err = _call(
        [
            "resume", "--state-dir", str(sd), "--run-dir", rid,
            "--scripted-responses", str(SCRIPT), "--json",
        ],
        capsys,
    )
    assert rc == 0, err
    payload = json.loads(out)
    assert isinstance(payload, dict)
    assert payload["run_dir"] == str(sd / rid)
    rc2, out2, _ = _call(["runs", "--state-dir", str(sd), "--json"], capsys)
    assert rc2 == 0
    statuses = {r["run_id"]: r["status"] for r in json.loads(out2)}
    assert payload["status"] == statuses[rid] == "budget_exhausted"
    # Hosts foundry iter 612's resume-from-another-cwd oracle (no new collected item).
    from tests.test_iter347_behavior import iter612_resume_artifacts_stay_in_run_dir

    iter612_resume_artifacts_stay_in_run_dir(tmp_path / "iter612", monkeypatch, capsys)
    # Hosts foundry iter 618's absolute-workspace / refuse-missing-workspace oracle.
    from tests.test_iter352_behavior import iter618_resume_absolute_workspace

    iter618_resume_absolute_workspace(tmp_path / "iter618", monkeypatch, capsys)


# --- B3 ----------------------------------------------------------------------------------
def test_b3_resolution_via_pla_state_dir_env(env, capsys, monkeypatch):
    sd, rid, _ = env
    rc_full, out_full, _ = _call(
        ["trace", "--state-dir", str(sd), "--run-dir", str(sd / rid)], capsys
    )
    monkeypatch.setenv("PLA_STATE_DIR", str(sd))
    rc, out, err = _call(["trace", "--run-dir", rid], capsys)
    assert rc == 0, err
    assert rc_full == 0
    assert out == out_full != ""


# --- B4 ----------------------------------------------------------------------------------
def test_b4_cwd_path_wins_over_state_dir(env, capsys, template_sd, tmp_path, monkeypatch):
    sd, rid, cwd = env
    # A different, valid run under the SAME name: advance a copy by resuming it with a
    # raised iteration bound, so its transcript differs from SD's.
    other_sd = tmp_path / "OTHER"
    shutil.copytree(template_sd[0], other_sd)
    monkeypatch.setenv("PLA_MAX_ITERATIONS", "3")
    rc, _, err = _call(
        [
            "resume", "--state-dir", str(other_sd), "--run-dir", str(other_sd / rid),
            "--scripted-responses", str(SCRIPT), "--json",
        ],
        capsys,
    )
    monkeypatch.delenv("PLA_MAX_ITERATIONS")
    assert rc == 0, err
    shutil.copytree(other_sd / rid, cwd / rid)
    args = ["trace", "--state-dir", str(sd), "--json", "--run-dir"]
    rc_bare, out_bare, err_bare = _call([*args, rid], capsys)
    rc_dot, out_dot, _ = _call([*args, f"./{rid}"], capsys)
    rc_sd, out_sd, _ = _call([*args, str(sd / rid)], capsys)
    assert rc_bare == rc_dot == rc_sd == 0, err_bare
    assert out_bare == out_dot
    assert out_bare != out_sd, "bare id traced the state-dir run, not the cwd copy"


def test_b4_empty_cwd_dir_does_not_fall_back(env, capsys):
    sd, rid, cwd = env
    (cwd / rid).mkdir()
    _no_checkpoint(*_call(["trace", "--state-dir", str(sd), "--run-dir", rid], capsys), rid)


# --- B5 ----------------------------------------------------------------------------------
def test_b5_unknown_id_exits_2_with_value_as_typed(env, capsys):
    sd, _, _ = env
    _no_checkpoint(
        *_call(["trace", "--state-dir", str(sd), "--run-dir", UNKNOWN_ID], capsys), UNKNOWN_ID
    )
    _no_checkpoint(
        *_call(
            [
                "resume", "--state-dir", str(sd), "--run-dir", UNKNOWN_ID,
                "--scripted-responses", str(SCRIPT),
            ],
            capsys,
        ),
        UNKNOWN_ID,
    )


def test_b5_default_state_dir_does_not_see_other_state_dir(env, capsys):
    _, rid, cwd = env
    assert not (cwd / ".pla_runs").exists()
    _no_checkpoint(*_call(["trace", "--run-dir", rid], capsys), rid)


# --- B6 ----------------------------------------------------------------------------------
def test_b6_multi_component_value_never_falls_back(env, capsys):
    sd, rid, _ = env
    typed = f"nope/{rid}"
    _no_checkpoint(*_call(["trace", "--state-dir", str(sd), "--run-dir", typed], capsys), typed)
    _no_checkpoint(
        *_call(
            [
                "resume", "--state-dir", str(sd), "--run-dir", typed,
                "--scripted-responses", str(SCRIPT),
            ],
            capsys,
        ),
        typed,
    )


# --- B7 ----------------------------------------------------------------------------------
def test_b7_real_paths_unchanged(env, capsys):
    sd, rid, _ = env
    rc, out, err = _call(["trace", "--state-dir", str(sd), "--run-dir", str(sd / rid)], capsys)
    assert rc == 0, err
    assert "status" in out and "budget_exhausted" in out
    cp = sd / rid / "checkpoint.json"
    rc, out, err = _call(["trace", "--state-dir", str(sd), "--run-dir", str(cp)], capsys)
    assert rc == 2
    assert err == f"error: --run-dir is not a directory: {cp}\n", err
    assert out == ""


def test_b7_state_dir_entry_is_a_file_no_traceback(env, capsys):
    sd, rid, _ = env
    shutil.move(str(sd / rid), str(sd / "moved-away"))
    (sd / rid).write_text("")
    _no_checkpoint(*_call(["trace", "--state-dir", str(sd), "--run-dir", rid], capsys), rid)
    _no_checkpoint(
        *_call(
            [
                "resume", "--state-dir", str(sd), "--run-dir", rid,
                "--scripted-responses", str(SCRIPT),
            ],
            capsys,
        ),
        rid,
    )


# --- B8 ----------------------------------------------------------------------------------
def test_b8_help_and_readme_document_bare_id(capsys):
    phrase = "the bare run id `runs` prints"
    for verb in ("resume", "trace"):
        capsys.readouterr()
        with pytest.raises(SystemExit) as exc:
            main([verb, "--help"])
        assert exc.value.code == 0
        out = " ".join(capsys.readouterr().out.split())
        assert phrase in out, (verb, out)
    rows = [
        line
        for line in README.read_text(encoding="utf-8").splitlines()
        if re.match(r"^\| `(resume|trace)`\s*\|", line)
    ]
    assert {re.match(r"^\| `(\w+)`", r).group(1) for r in rows} == {"resume", "trace"}
    for row in rows:
        assert phrase in row, row
