"""Black-box oracle (foundry iter 624): content-reading collectors skip non-regular files.

A named pipe (FIFO) whose name a content collector scans (``*.py``, ``*.md``,
``notes/*.md``, ``pyproject.toml``, ``requirements.txt``, ``package.json``) used
to block ``open()`` forever, hanging every perceiving verb. Every CLI behaviour
here runs in a SUBPROCESS under ``timeout=`` so a regression fails instead of
hanging the suite; ``subprocess.TimeoutExpired`` is caught and turned into a
FAIL. No assertion depends on mtime-windowed kinds (``recent_file`` etc.).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(
    not hasattr(os, "mkfifo"), reason="os.mkfifo is unavailable on this platform"
)

TIMEOUT_S = 20
TODO_TEXT = "# TODO: real one\n"
CONTENT_KINDS = {"todo", "merge_conflict", "syntax_error", "broken_link"}
FIFO_NAMES = ("pipe.py", "docs.md", "conflict.py")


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


def _signals(workspace: Path, cwd: Path, *extra: str) -> list[dict[str, Any]]:
    proc = _pla(
        ["signals", "--workspace", str(workspace), "--json",
         "--state-dir", str(cwd / "state"), *extra],
        cwd,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    assert "Traceback" not in proc.stderr, proc.stderr
    payload = json.loads(proc.stdout)
    sigs = payload["signals"]
    assert isinstance(sigs, list)
    return sigs


def _names(sig: dict[str, Any], name: str) -> bool:
    return name in str(sig.get("path", "")) or name in str(sig.get("summary", ""))


def _build_b1(ws: Path, *, fifos: bool) -> Path:
    ws.mkdir(parents=True)
    (ws / "real.py").write_text(TODO_TEXT, encoding="utf-8")
    if fifos:
        for name in FIFO_NAMES:
            os.mkfifo(ws / name)
    return ws


def _has_real_todo(sigs: list[dict[str, Any]]) -> bool:
    return any(s["kind"] == "todo" and "real.py" in str(s.get("path", "")) for s in sigs)


def test_b1_text_seam_skips_fifos(tmp_path: Path) -> None:
    ws = _build_b1(tmp_path / "ws", fifos=True)
    sigs = _signals(ws, tmp_path)
    assert _has_real_todo(sigs), sigs
    for s in sigs:
        if s["kind"] in CONTENT_KINDS:
            for name in FIFO_NAMES:
                assert not _names(s, name), s


def test_b2_notes_seam_skips_fifo(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "notes").mkdir(parents=True)
    (ws / "notes" / "real.md").write_text("# Real heading\n", encoding="utf-8")
    os.mkfifo(ws / "notes" / "inbox.md")
    sigs = _signals(ws, tmp_path)
    notes = [s for s in sigs if s["kind"] == "note"]
    assert any(_names(s, "real.md") for s in notes), sigs
    assert not any(_names(s, "inbox.md") for s in notes), notes


def test_b3_dependency_seam_skips_fifo_manifests(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    for name in ("pyproject.toml", "requirements.txt", "package.json"):
        os.mkfifo(ws / name)
    sigs = _signals(ws, tmp_path)
    assert [s for s in sigs if s["kind"] == "dependency"] == []


def test_b4_symlink_to_outside_fifo_is_skipped(tmp_path: Path) -> None:
    ws = _build_b1(tmp_path / "ws", fifos=False)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.mkfifo(outside / "target.py")
    os.symlink(outside / "target.py", ws / "link.py")
    sigs = _signals(ws, tmp_path)
    assert _has_real_todo(sigs), sigs
    for s in sigs:
        if s["kind"] in CONTENT_KINDS:
            assert not _names(s, "link.py"), s


@pytest.mark.parametrize("kind", ["todo", "merge_conflict"])
def test_b5_content_kinds_equal_fifo_free_twin(tmp_path: Path, kind: str) -> None:
    with_fifo = _build_b1(tmp_path / "a" / "ws", fifos=True)
    twin = _build_b1(tmp_path / "b" / "ws", fifos=False)
    got = _signals(with_fifo, tmp_path / "a", "--kind", kind)
    want = _signals(twin, tmp_path / "b", "--kind", kind)

    def norm(sigs: list[dict[str, Any]], root: Path) -> str:
        return json.dumps(sigs, sort_keys=True).replace(str(root), "<WS>")

    assert norm(got, with_fifo) == norm(want, twin)
    if kind == "todo":
        assert _has_real_todo(got), got


def test_b6_scan_terminates_with_twin_exit_code(tmp_path: Path) -> None:
    codes = []
    for sub, fifos in (("a", True), ("b", False)):
        root = tmp_path / sub
        ws = _build_b1(root / "ws", fifos=fifos)
        proc = _pla(
            ["scan", "--workspace", str(ws), "--json", "--state-dir", str(root / "state")],
            root,
        )
        assert "Traceback" not in proc.stderr, proc.stderr
        codes.append(proc.returncode)
    assert codes[0] == codes[1], codes


def test_b8_is_regular_file_helper(tmp_path: Path) -> None:
    from proactive_loop.collectors.base import is_regular_file

    reg = tmp_path / "reg.txt"
    reg.write_text("x", encoding="utf-8")
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    d = tmp_path / "dir"
    d.mkdir()
    link_reg = tmp_path / "link_reg"
    os.symlink(reg, link_reg)
    link_fifo = tmp_path / "link_fifo"
    os.symlink(fifo, link_fifo)
    dangling = tmp_path / "dangling"
    os.symlink(tmp_path / "nowhere", dangling)

    assert is_regular_file(reg) is True
    assert is_regular_file(link_reg) is True
    for p in (fifo, link_fifo, d, dangling, tmp_path / "missing"):
        assert is_regular_file(p) is False, p
