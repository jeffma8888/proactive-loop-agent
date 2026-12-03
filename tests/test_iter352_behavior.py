"""Black-box oracle for foundry iter 618 (factory iter 352): ``meta.json`` records an
absolute ``workspace_root`` and ``pla resume`` refuses (exit 2) a recorded workspace that
is no longer a directory (pm.md iter 618, Expected Behaviors):

  B1  a run started with a RELATIVE ``--workspace ws`` records
      ``os.path.abspath("ws")`` (taken from the invoking cwd) in ``meta.json``; an
      already-absolute input is recorded byte-identically (no symlink resolution).
  B2  ``meta.json`` keeps exactly its four keys.
  B3  a resume from ANOTHER cwd acts on the real workspace: the trace's ``act``
      ``list_files`` observation names ``README.md`` / ``notes`` / ``projects``,
      never only artifact names.
  B4  a non-done resume whose recorded workspace is not a directory (legacy relative
      meta from another cwd, an absolute dir that was deleted, a regular file) exits 2
      with exactly ``error: recorded workspace not found: <recorded value>`` on stderr,
      empty stdout (also under ``--json``), the checkpoint bytes unchanged, no new
      artifact -- and it is checked BEFORE the provider, so no provider config still
      yields 2.
  B5  unchanged paths: no ``workspace_root`` key / no meta resumes as today; a
      ``done`` run with a missing workspace prints the ``already done`` note, exit 0;
      an existing workspace resumes cleanly.
  B6  docs: README meta row says "absolute"; README exit-code row 2 and the
      ``--help`` epilog name the recorded-workspace refusal; ledger row #403.

ISOLATION CONTRACT (honored): written from pm.md, README.md, ROADMAP.md, tests/ and the
CLI's own ``--help``/output only -- no file under ``src/`` was read, no engineer or
reviewer notes, no ``git diff``.

The module collects NO item: the suite sits on test_iter263's binding
``MIN_BINDING_HEADROOM`` wall, so every arm is a private ``_bN_*`` helper driven by
``iter618_resume_absolute_workspace``, hosted by test_iter342's ``test_b2`` (the
resume-from-another-cwd host test_iter347 already uses). In process (``cli.main`` +
``monkeypatch``), offline, no subprocess, no wall clock. Paths are compared with
``os.path.abspath`` semantics, never ``resolve()``, so macOS ``/var`` vs
``/private/var`` cannot split an equality.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
ROADMAP = REPO / "ROADMAP.md"
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
META_KEYS = {"workspace_root", "artifacts_dir", "max_iterations", "max_llm_calls"}
WS_ENTRIES = {"README.md", "notes", "projects"}
ERR_PREFIX = "error: recorded workspace not found: "


def _call(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = main(argv)
    out, err = capsys.readouterr()
    return rc, out, err


def _files_under(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def _bounded_run(
    cwd: Path,
    workspace: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Path:
    """``run --workspace <workspace> --state-dir st --max-iterations 1`` from ``cwd``;
    returns the absolute run dir (budget_exhausted, so resume continues it)."""
    monkeypatch.chdir(cwd)
    rc, _, err = _call(
        [
            "run", "--workspace", workspace, "--state-dir", "st",
            "--scripted-responses", str(SCRIPT), "--max-iterations", "1",
        ],
        capsys,
    )
    assert rc == 0, err
    sd = cwd / "st"
    runs = sorted(p for p in sd.iterdir() if p.is_dir() and p.name.startswith("run-"))
    assert len(runs) == 1, runs
    return runs[0]


def _meta(run_dir: Path) -> dict[str, object]:
    data = json.loads((run_dir / "meta.json").read_text())
    assert isinstance(data, dict)
    return data


def _write_meta(run_dir: Path, meta: dict[str, object]) -> None:
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


def _resume(
    run_dir: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    *,
    script: bool = True,
    json_out: bool = False,
) -> tuple[int, str, str]:
    argv = ["resume", "--run-dir", str(run_dir)]
    if script:
        argv += ["--scripted-responses", str(SCRIPT)]
    if json_out:
        argv.append("--json")
    monkeypatch.setenv("PLA_MAX_ITERATIONS", "8")
    try:
        return _call(argv, capsys)
    finally:
        monkeypatch.delenv("PLA_MAX_ITERATIONS", raising=False)


def _list_files_observations(
    run_dir: Path, capsys: pytest.CaptureFixture[str]
) -> list[set[str]]:
    rc, out, err = _call(["trace", "--run-dir", str(run_dir), "--json"], capsys)
    assert rc == 0, err
    steps = json.loads(out)
    seen: list[set[str]] = []
    for i, step in enumerate(steps):
        if step["kind"] != "plan" or '"list_files"' not in step["output"]:
            continue
        nxt = steps[i + 1]
        assert nxt["kind"] == "act", nxt
        seen.append({ln.strip().rstrip("/") for ln in nxt["output"].splitlines() if ln.strip()})
    return seen


# --- B1 + B2 ---------------------------------------------------------------------------
def _b1_b2_meta_is_absolute(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    c1 = base / "b1"
    c1.mkdir(parents=True)
    shutil.copytree(FIXTURE_WS, c1 / "ws")
    run_dir = _bounded_run(c1, "ws", monkeypatch, capsys)
    meta = _meta(run_dir)
    assert set(meta) == META_KEYS, meta
    ws = meta["workspace_root"]
    assert isinstance(ws, str) and os.path.isabs(ws), ws
    monkeypatch.chdir(c1)
    assert ws == os.path.abspath("ws"), (ws, os.path.abspath("ws"))
    # artifacts_dir handling is untouched (out of scope here): still a string.
    assert isinstance(meta["artifacts_dir"], str)

    # An already-absolute input is recorded byte-identically (no resolve()).
    c2 = base / "b1abs"
    c2.mkdir()
    absws = os.path.join(os.path.abspath(str(c2)), "ws")
    shutil.copytree(FIXTURE_WS, absws)
    run_dir2 = _bounded_run(c2, absws, monkeypatch, capsys)
    assert _meta(run_dir2)["workspace_root"] == absws


# --- B3 --------------------------------------------------------------------------------
def _b3_resume_from_other_cwd_uses_workspace(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    c1, c2 = base / "b3c1", base / "b3c2"
    c1.mkdir(parents=True)
    c2.mkdir()
    shutil.copytree(FIXTURE_WS, c1 / "ws")
    run_dir = _bounded_run(c1, "ws", monkeypatch, capsys)
    monkeypatch.chdir(c2)
    rc, out, err = _resume(run_dir, capsys, monkeypatch, json_out=True)
    assert rc == 0, err
    assert json.loads(out)["status"] == "done"
    obs = _list_files_observations(run_dir, capsys)
    assert obs, "the scripted run must reach a list_files ACT step"
    artifact_names = _files_under(run_dir / "artifacts")
    for names in obs:
        assert WS_ENTRIES <= names, (names, artifact_names)
        assert not names <= artifact_names, names
    assert list(c2.iterdir()) == []


# --- B4 --------------------------------------------------------------------------------
def _assert_refused(
    run_dir: Path,
    recorded: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ckpt = (run_dir / "checkpoint.json").read_bytes()
    arts = _files_under(run_dir / "artifacts")
    for kwargs in ({}, {"json_out": True}, {"script": False}, {"script": False, "json_out": True}):
        rc, out, err = _resume(run_dir, capsys, monkeypatch, **kwargs)  # type: ignore[arg-type]
        assert rc == 2, (kwargs, rc, err)
        assert out == "", (kwargs, out)
        assert err.splitlines() == [ERR_PREFIX + recorded], (kwargs, err)
        assert "Traceback" not in err
        assert (run_dir / "checkpoint.json").read_bytes() == ckpt, kwargs
        assert _files_under(run_dir / "artifacts") == arts, kwargs


def _b4_resume_refuses_missing_workspace(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for key in list(os.environ):
        if key.startswith("PLA_"):
            monkeypatch.delenv(key, raising=False)
    # (a) legacy relative meta, resumed from another cwd where "ws" does not exist.
    c1, c2 = base / "b4c1", base / "b4c2"
    c1.mkdir(parents=True)
    c2.mkdir()
    shutil.copytree(FIXTURE_WS, c1 / "ws")
    run_a = _bounded_run(c1, "ws", monkeypatch, capsys)
    meta = _meta(run_a)
    meta["workspace_root"] = "ws"
    _write_meta(run_a, meta)
    monkeypatch.chdir(c2)
    _assert_refused(run_a, "ws", capsys, monkeypatch)
    assert list(c2.iterdir()) == []

    # (b) absolute meta whose directory was deleted.
    c3 = base / "b4c3"
    c3.mkdir()
    shutil.copytree(FIXTURE_WS, c3 / "ws")
    run_b = _bounded_run(c3, "ws", monkeypatch, capsys)
    recorded_b = _meta(run_b)["workspace_root"]
    assert isinstance(recorded_b, str)
    shutil.rmtree(recorded_b)
    monkeypatch.chdir(c2)
    _assert_refused(run_b, recorded_b, capsys, monkeypatch)

    # (c) the recorded path is a regular file.
    c4 = base / "b4c4"
    c4.mkdir()
    shutil.copytree(FIXTURE_WS, c4 / "ws")
    run_c = _bounded_run(c4, "ws", monkeypatch, capsys)
    recorded_c = _meta(run_c)["workspace_root"]
    assert isinstance(recorded_c, str)
    shutil.rmtree(recorded_c)
    Path(recorded_c).write_text("not a directory\n")
    _assert_refused(run_c, recorded_c, capsys, monkeypatch)


# --- B5 --------------------------------------------------------------------------------
def _b5_unchanged_paths(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # (a) no workspace_root key, then no meta.json at all: resumes as today (cwd ".").
    for variant in ("nokey", "nometa"):
        c = base / f"b5{variant}"
        c.mkdir(parents=True)
        shutil.copytree(FIXTURE_WS, c / "ws")
        run_dir = _bounded_run(c, "ws", monkeypatch, capsys)
        if variant == "nokey":
            meta = _meta(run_dir)
            del meta["workspace_root"]
            _write_meta(run_dir, meta)
        else:
            (run_dir / "meta.json").unlink()
        monkeypatch.chdir(c / "ws")
        rc, out, err = _resume(run_dir, capsys, monkeypatch, json_out=True)
        assert rc == 0, (variant, err)
        assert "recorded workspace" not in err, err
        assert json.loads(out)["status"] == "done", variant
        for names in _list_files_observations(run_dir, capsys):
            assert WS_ENTRIES <= names, (variant, names)  # default "." == this cwd

    # (b) a done run with a missing recorded workspace is still the documented no-op.
    c = base / "b5done"
    c.mkdir()
    shutil.copytree(FIXTURE_WS, c / "ws")
    run_dir = _bounded_run(c, "ws", monkeypatch, capsys)
    rc, _, err = _resume(run_dir, capsys, monkeypatch)
    assert rc == 0, err
    recorded = _meta(run_dir)["workspace_root"]
    assert isinstance(recorded, str)
    shutil.rmtree(recorded)
    ckpt = (run_dir / "checkpoint.json").read_bytes()
    rc, out, err = _resume(run_dir, capsys, monkeypatch, script=False)
    assert rc == 0, err
    assert "note: run already done; nothing to resume" in err + out, (out, err)
    assert "recorded workspace" not in err
    assert (run_dir / "checkpoint.json").read_bytes() == ckpt

    # (c) an existing recorded workspace resumes cleanly (no new error line).
    c = base / "b5ok"
    c.mkdir()
    shutil.copytree(FIXTURE_WS, c / "ws")
    run_dir = _bounded_run(c, "ws", monkeypatch, capsys)
    rc, out, err = _resume(run_dir, capsys, monkeypatch)
    assert rc == 0, err
    assert "error:" not in err and "recorded workspace" not in err, err
    assert "status     : done" in out, out


# --- B6 --------------------------------------------------------------------------------
def _b6_docs(capsys: pytest.CaptureFixture[str]) -> None:
    text = README.read_text()
    meta_rows = [ln for ln in text.splitlines() if ln.startswith("| `meta.json`")]
    assert len(meta_rows) == 1, meta_rows
    assert "absolute" in meta_rows[0], meta_rows[0]
    row2 = [ln for ln in text.splitlines() if ln.startswith("| 2 |")]
    assert len(row2) == 1, row2
    assert "recorded workspace is no longer a directory" in row2[0], row2[0]
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "recorded workspace is no longer a directory" in out
    rows = [ln for ln in ROADMAP.read_text().splitlines() if ln.startswith("- #403 ")]
    assert rows == ["- #403 resume: absolute workspace (foundry iter 327)"], rows


def iter618_resume_absolute_workspace(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for key in list(os.environ):
        if key.startswith("PLA_"):
            monkeypatch.delenv(key, raising=False)
    base.mkdir(parents=True, exist_ok=True)
    _b1_b2_meta_is_absolute(base, monkeypatch, capsys)
    _b3_resume_from_other_cwd_uses_workspace(base, monkeypatch, capsys)
    _b4_resume_refuses_missing_workspace(base, monkeypatch, capsys)
    _b5_unchanged_paths(base, monkeypatch, capsys)
    _b6_docs(capsys)


def test_iter618_resume_absolute_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter618_resume_absolute_workspace(tmp_path / "iter618", monkeypatch, capsys)
