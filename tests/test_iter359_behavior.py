"""Black-box oracle (foundry iter 626): ``--slate DIR`` resolves a ``watch`` stream.

``pla explain|verify|dispatch --slate DIR`` -- where DIR is a ``watch --out-dir``
stream directory -- must use the newest ``slate-<NNN>.json`` in it (highest
parsed integer index, never lexicographic), echo ``resolved newest slate: <path>``
on stderr, and refuse (exit 2, empty stdout, one ``error:`` line) a directory
holding no stream slate. Every file-path and default-path invocation stays as
it was. Everything runs in a SUBPROCESS against ``tmp_path`` fixtures only: the
stream is produced by a 2-tick scripted ``watch`` over a COPY of the shipped
fixture workspace, so no assertion depends on ambient state or mtimes.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "examples" / "scripted_responses.json"
FIXTURE = REPO / "examples" / "fixture_workspace"
TIMEOUT_S = 60
ECHO = "resolved newest slate: "


def _pla(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, "-m", "proactive_loop", *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
            cwd=str(cwd),
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - only on regression
        pytest.fail(f"`pla {' '.join(args)}` did not return within {TIMEOUT_S}s: {exc}")


def _echo_lines(stderr: str) -> list[str]:
    return [ln for ln in stderr.splitlines() if ln.startswith(ECHO)]


@pytest.fixture(scope="module")
def stream(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A cwd holding ``ws`` (fixture copy), stream ``S`` (2 ticks) and ``snap.json``."""
    root = tmp_path_factory.mktemp("iter359")
    shutil.copytree(FIXTURE, root / "ws")
    watch = _pla(
        ["watch", "--workspace", "ws", "--max-scans", "2", "--interval", "0",
         "--out-dir", "S", "--state-dir", "st_watch",
         "--scripted-responses", str(SCRIPT)],
        root,
    )
    assert watch.returncode == 0, (watch.returncode, watch.stderr)
    assert sorted(p.name for p in (root / "S").iterdir()) == [
        "slate-001.json", "slate-002.json"
    ], watch.stderr
    scan = _pla(
        ["scan", "--workspace", "ws", "--state-dir", "st_scan",
         "--snapshot", "snap.json", "--scripted-responses", str(SCRIPT)],
        root,
    )
    assert scan.returncode == 0, (scan.returncode, scan.stderr)
    assert (root / "snap.json").is_file()
    return root


def _slate(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data["goals"], path
    return data


def _write_titled(src: Path, dst: Path, marker: str) -> None:
    """Copy a real slate to ``dst`` with every goal title prefixed by ``marker``."""
    data = _slate(src)
    for goal in data["goals"]:
        goal["title"] = f"{marker} {goal['title']}"
    dst.write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_b1_b2_explain_dir_is_byte_identical_to_newest_file_and_echoes_once(
    stream: Path,
) -> None:
    for extra in ([], ["--json"]):
        d = _pla(["explain", "--slate", "S", *extra], stream)
        f = _pla(["explain", "--slate", "S/slate-002.json", *extra], stream)
        assert d.returncode == 0 == f.returncode, (d.stderr, f.stderr)
        assert d.stdout == f.stdout and d.stdout.strip(), extra
        # B2: exactly one echo line, path joined from the typed argument (relative).
        assert _echo_lines(d.stderr) == [ECHO + str(Path("S") / "slate-002.json")], d.stderr
        assert "Traceback" not in d.stderr
        # A file path never echoes.
        assert _echo_lines(f.stderr) == [], f.stderr
        assert ECHO not in d.stdout
    j = _pla(["explain", "--slate", "S", "--json"], stream)
    json.loads(j.stdout)  # one parseable document; the echo never reaches stdout


def test_b3_newest_is_by_integer_index_not_filename(stream: Path, tmp_path: Path) -> None:
    big = tmp_path / "bigstream"
    big.mkdir()
    src = stream / "S" / "slate-002.json"
    _write_titled(src, big / "slate-999.json", "OLDTICK999")
    _write_titled(src, big / "slate-1000.json", "NEWTICK1000")
    proc = _pla(["explain", "--slate", str(big)], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "NEWTICK1000" in proc.stdout, proc.stdout
    assert "OLDTICK999" not in proc.stdout, proc.stdout
    assert _echo_lines(proc.stderr) == [ECHO + str(big / "slate-1000.json")], proc.stderr


def test_b4_non_stream_entries_are_ignored(stream: Path, tmp_path: Path) -> None:
    mixed = tmp_path / "mixedstream"
    mixed.mkdir()
    src = stream / "S" / "slate-002.json"
    _write_titled(src, mixed / "slate-001.json", "ONLYSTREAMTICK")
    (mixed / "notes.txt").write_text("not a slate\n", encoding="utf-8")
    _write_titled(src, mixed / "slate.json", "PLAINSLATEJSON")
    (mixed / "slate-005.json").mkdir()  # a DIRECTORY named like a newer tick
    proc = _pla(["explain", "--slate", "mixedstream"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "ONLYSTREAMTICK" in proc.stdout
    assert "PLAINSLATEJSON" not in proc.stdout
    assert _echo_lines(proc.stderr) == [ECHO + str(Path("mixedstream") / "slate-001.json")]


def test_b5_directory_without_stream_slate_is_refused_by_all_three_verbs(
    stream: Path, tmp_path: Path
) -> None:
    (tmp_path / "emptydir").mkdir()
    other = tmp_path / "nomatchdir"
    other.mkdir()
    (other / "notes.txt").write_text("x\n", encoding="utf-8")
    (other / "slate.json").write_text("{}\n", encoding="utf-8")
    (other / "slate-abc.json").write_text("{}\n", encoding="utf-8")
    snap = str(stream / "snap.json")
    for name in ("emptydir", "nomatchdir"):
        argvs = [
            ["explain", "--slate", name],
            ["explain", "--slate", name, "--json"],
            ["verify", "--slate", name, "--snapshot", snap],
            ["dispatch", "--slate", name, "--goal-id", "x", "--dry-run",
             "--state-dir", "st_d"],
        ]
        for argv in argvs:
            proc = _pla(argv, tmp_path)
            assert proc.returncode == 2, (argv, proc.returncode, proc.stderr)
            assert proc.stdout == "", (argv, proc.stdout)
            lines = [ln for ln in proc.stderr.splitlines() if ln.strip()]
            assert len(lines) == 1, (argv, proc.stderr)
            assert lines[0].startswith("error: "), (argv, lines)
            assert name in lines[0] and "slate-<NNN>.json" in lines[0], (argv, lines)
            assert "Traceback" not in proc.stderr and "usage:" not in proc.stderr
            assert not _echo_lines(proc.stderr)


def test_b6_verify_dir_matches_newest_file(stream: Path) -> None:
    for extra in ([], ["--json"]):
        d = _pla(["verify", "--slate", "S", "--snapshot", "snap.json", *extra], stream)
        f = _pla(
            ["verify", "--slate", "S/slate-002.json", "--snapshot", "snap.json", *extra],
            stream,
        )
        assert d.returncode == f.returncode, (d.stderr, f.stderr)
        if extra:
            # The spec pins byte-identity for the human form only; the JSON
            # document's top-level "slate" key echoes the argument as typed, so
            # compare everything except that key.
            dj, fj = json.loads(d.stdout), json.loads(f.stdout)
            dj.pop("slate", None)
            fj.pop("slate", None)
            assert dj == fj and dj
        else:
            assert d.stdout == f.stdout and d.stdout.strip()
        assert _echo_lines(d.stderr) == [ECHO + str(Path("S") / "slate-002.json")]
        assert _echo_lines(f.stderr) == []


def test_b7_dispatch_dir_matches_newest_file_and_never_falls_back(
    stream: Path, tmp_path: Path
) -> None:
    newest = _slate(stream / "S" / "slate-002.json")
    base = ["--dry-run", "--state-dir", str(tmp_path / "st_dispatch")]
    rcs = set()
    for goal in newest["goals"]:  # auto-dispatch AND approval-gated goals alike
        gid = goal["id"]
        d = _pla(["dispatch", "--slate", "S", "--goal-id", gid, *base], stream)
        f = _pla(["dispatch", "--slate", "S/slate-002.json", "--goal-id", gid, *base], stream)
        assert d.returncode == f.returncode, (gid, d.stderr, f.stderr)
        assert d.stdout == f.stdout, gid
        assert _echo_lines(d.stderr) == [ECHO + str(Path("S") / "slate-002.json")]
        assert _echo_lines(f.stderr) == []
        rcs.add(d.returncode)
        if d.returncode == 0:
            assert gid in d.stdout
    assert 0 in rcs, rcs  # at least one goal really reached the dry-run plan

    # An id living ONLY in the older tick: build a private 2-tick stream from the
    # same run so the id is guaranteed absent from the newest tick.
    own = tmp_path / "ownstream"
    own.mkdir()
    older = _slate(stream / "S" / "slate-001.json")
    older["goals"][0]["id"] = "olderonly0001"
    (own / "slate-001.json").write_text(json.dumps(older), encoding="utf-8")
    shutil.copy(stream / "S" / "slate-002.json", own / "slate-002.json")
    assert "olderonly0001" not in (own / "slate-002.json").read_text(encoding="utf-8")
    d2 = _pla(["dispatch", "--slate", str(own), "--goal-id", "olderonly0001", *base], stream)
    f2 = _pla(
        ["dispatch", "--slate", str(own / "slate-002.json"), "--goal-id", "olderonly0001",
         *base],
        stream,
    )
    assert f2.returncode != 0, f2.stdout
    assert d2.returncode == f2.returncode, (d2.stderr, f2.stderr)
    assert d2.stdout == f2.stdout
    assert [ln for ln in d2.stderr.splitlines() if not ln.startswith(ECHO)] == [
        ln for ln in f2.stderr.splitlines()
    ]
    assert "olderonly0001" in f2.stderr


def test_b8_file_and_default_paths_are_unchanged(tmp_path: Path) -> None:
    missing = _pla(["explain", "--slate", "nope.json"], tmp_path)
    assert missing.returncode == 2 and missing.stdout == ""
    assert "error: slate file not found: nope.json" in missing.stderr.splitlines()
    assert not _echo_lines(missing.stderr)
    for verb_args in (
        ["verify", "--slate", "nope.json", "--snapshot", "snap.json"],
        ["dispatch", "--slate", "nope.json", "--goal-id", "x", "--dry-run"],
    ):
        proc = _pla(verb_args, tmp_path)
        assert proc.returncode == 2, (verb_args, proc.stderr)
        assert "error: slate file not found: nope.json" in proc.stderr, proc.stderr
        assert not _echo_lines(proc.stderr)
    (tmp_path / "emptystate").mkdir()
    default = _pla(["explain", "--state-dir", "emptystate"], tmp_path)
    assert default.returncode == 2 and default.stdout == ""
    want = "error: slate file not found: " + str(Path("emptystate") / "slate.json")
    assert want in default.stderr.splitlines(), default.stderr
    assert not _echo_lines(default.stderr)
