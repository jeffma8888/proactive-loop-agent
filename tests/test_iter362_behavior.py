"""Black-box oracle (foundry iter 629): ``verify --slate DIR --json`` names the tick.

When ``--slate`` is a ``watch --out-dir`` stream directory, the ``verify --json``
document's top-level ``slate`` key must carry the resolved newest tick path --
the same path echoed on the ``resolved newest slate:`` stderr line -- instead of
the directory string, so an archived document says WHICH tick was verified. A
FILE argument keeps its raw as-typed echo (``./`` included), the document shape
is unchanged, and refusals / the ``--fail-on-unresolved`` gate behave as before.
Everything runs in a SUBPROCESS against ``tmp_path`` fixtures only (a 2-tick
scripted ``watch`` over a COPY of the shipped fixture workspace), so nothing
depends on ambient state or mtimes.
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
README = REPO / "README.md"
TIMEOUT_S = 60
ECHO = "resolved newest slate: "
TICK2 = str(Path("stream") / "slate-002.json")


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


def _echo_paths(stderr: str) -> list[str]:
    return [ln[len(ECHO):] for ln in stderr.splitlines() if ln.startswith(ECHO)]


def _verify(cwd: Path, slate: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return _pla(["verify", "--slate", slate, "--snapshot", "snap.json", *extra], cwd)


def _doc(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    data = json.loads(proc.stdout)
    assert isinstance(data, dict), proc.stdout
    return data


def _build(root: Path) -> Path:
    shutil.copytree(FIXTURE, root / "ws")
    watch = _pla(
        ["watch", "--workspace", "ws", "--max-scans", "2", "--interval", "0",
         "--out-dir", "stream", "--state-dir", "st_watch",
         "--scripted-responses", str(SCRIPT)],
        root,
    )
    assert watch.returncode == 0, (watch.returncode, watch.stderr)
    assert sorted(p.name for p in (root / "stream").iterdir()) == [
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


@pytest.fixture(scope="module")
def stream(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Read-only cwd: ``ws`` copy, 2-tick ``stream`` dir and ``snap.json``."""
    return _build(tmp_path_factory.mktemp("iter362"))


def test_b1_dir_form_slate_key_names_resolved_tick(stream: Path) -> None:
    proc = _verify(stream, "stream", "--json")
    assert proc.returncode == 0, proc.stderr
    echoes = _echo_paths(proc.stderr)
    assert echoes == [TICK2], proc.stderr
    doc = _doc(proc)
    assert doc["slate"] == TICK2, doc["slate"]
    assert doc["slate"] == echoes[0]


def test_b2_slate_key_follows_newest_tick(tmp_path: Path) -> None:
    root = _build(tmp_path)
    shutil.copyfile(root / "stream" / "slate-002.json", root / "stream" / "slate-003.json")
    proc = _verify(root, "stream", "--json")
    assert proc.returncode == 0, proc.stderr
    tick3 = str(Path("stream") / "slate-003.json")
    assert _echo_paths(proc.stderr) == [tick3], proc.stderr
    assert _doc(proc)["slate"] == tick3


def test_b3_integer_ordering_in_slate_key(stream: Path, tmp_path: Path) -> None:
    root = tmp_path
    shutil.copyfile(stream / "snap.json", root / "snap.json")
    (root / "big").mkdir()
    for name in ("slate-999.json", "slate-1000.json"):
        shutil.copyfile(stream / "stream" / "slate-002.json", root / "big" / name)
    proc = _verify(root, "big", "--json")
    assert proc.returncode == 0, proc.stderr
    want = str(Path("big") / "slate-1000.json")
    assert _doc(proc)["slate"] == want
    assert _echo_paths(proc.stderr) == [want], proc.stderr


@pytest.mark.parametrize("arg", ["./stream/slate-002.json", "stream/slate-002.json"])
def test_b4_file_form_echoes_raw_argument(stream: Path, arg: str) -> None:
    proc = _verify(stream, arg, "--json")
    assert proc.returncode == 0, proc.stderr
    assert _doc(proc)["slate"] == arg  # raw string, leading ./ kept
    assert _echo_paths(proc.stderr) == [], proc.stderr


def test_b5_dir_and_file_documents_fully_equal(stream: Path) -> None:
    d = _verify(stream, "stream", "--json")
    f = _verify(stream, TICK2, "--json")
    assert d.returncode == f.returncode == 0, (d.stderr, f.stderr)
    assert _doc(d) == _doc(f)


def test_b6_shape_unchanged(stream: Path) -> None:
    doc = _doc(_verify(stream, "stream", "--json"))
    assert set(doc) == {"slate", "snapshot", "goals", "source_count", "unresolved_count"}
    assert doc["snapshot"] == "snap.json"


def test_b7_human_form_untouched(stream: Path) -> None:
    d = _verify(stream, "stream")
    f = _verify(stream, TICK2)
    assert d.returncode == f.returncode == 0, (d.stderr, f.stderr)
    assert d.stdout == f.stdout
    assert d.stdout.strip(), "human verify output is empty"


@pytest.mark.parametrize("names", [[], ["slate.json", "slate-abc.json"]])
def test_b8_refusals_unchanged(stream: Path, tmp_path: Path, names: list[str]) -> None:
    shutil.copyfile(stream / "snap.json", tmp_path / "snap.json")
    (tmp_path / "d").mkdir()
    for name in names:
        shutil.copyfile(stream / "stream" / "slate-002.json", tmp_path / "d" / name)
    proc = _verify(tmp_path, "d", "--json")
    assert proc.returncode == 2, (proc.returncode, proc.stderr)
    assert proc.stdout == ""
    errs = [ln for ln in proc.stderr.splitlines() if ln.startswith("error:")]
    assert len(errs) == 1 and errs[0].startswith("error: slate file not found: "), proc.stderr


def test_b9_gate_unaffected(stream: Path) -> None:
    d = _verify(stream, "stream", "--json", "--fail-on-unresolved")
    f = _verify(stream, TICK2, "--json", "--fail-on-unresolved")
    assert d.returncode == f.returncode, (d.returncode, f.returncode, d.stderr)
    assert d.returncode in (0, 5)
    assert _doc(d)["slate"] == TICK2
    assert _doc(d) == _doc(f)


def test_b10_readme_verify_row_documents_slate_key() -> None:
    text = README.read_text(encoding="utf-8")
    marker = text.index("PORTFOLIO INTRO \u2014 human-owned")
    below = text[marker:].splitlines()
    rows = [ln for ln in below if ln.startswith("| `verify`")]
    assert len(rows) == 1, rows
    row = rows[0]
    assert "as typed" in row and "resolved newest slate" in row
    tail = row[row.index("as typed") - 200:]
    assert "`slate`" in tail and "`--json`" in tail, tail
