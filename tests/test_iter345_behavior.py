"""Black-box oracle for foundry iter 610 (factory iter 345): the syntax_error collector's
``_pyc_header_matches`` reads its 16-byte PEP 552 header through a raw ``os.open`` /
``os.read`` descriptor instead of a buffered ``open(..., "rb")``, with a byte-identical
verdict.

The verdict table is driven through the module-level seam directly, using forged headers
written under ``tmp_path`` (the forging mirrors test_iter333). The no-buffered-open claim
is an AST census of the function's own body. The descriptor-hygiene claim wraps
``os.open``/``os.close`` on the module's ``os`` reference. No wall-clock bound, no sha pin,
no network.

The module collects NO item: ``iter610_pyc_raw_read`` is hosted by test_iter333 (see its
docstring for why).
"""

from __future__ import annotations

import ast
import importlib.util
import os
import py_compile
import struct
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.collectors import syntax_error


def _source(root: Path) -> Path:
    src = root / "mod.py"
    src.write_text("x = 1\n", encoding="utf-8")
    return src


def _header(src: Path, *, magic: bytes | None = None, flags: int = 0,
            mtime_delta: int = 0, size_delta: int = 0) -> bytes:
    st = src.stat()
    return (
        (importlib.util.MAGIC_NUMBER if magic is None else magic)
        + struct.pack("<I", flags)
        + struct.pack(
            "<II",
            (int(st.st_mtime) + mtime_delta) & 0xFFFFFFFF,
            (st.st_size + size_delta) & 0xFFFFFFFF,
        )
    )


def _verdict(tmp_path: Path, payload: bytes | None) -> bool:
    src = _source(tmp_path)
    pyc = tmp_path / "mod.pyc"
    if payload is not None:
        pyc.write_bytes(payload)
    st = src.stat()
    return syntax_error._pyc_header_matches(str(pyc), st.st_mtime, st.st_size)


def _check_b1_matching_timestamp_header_vouches(tmp_path: Path) -> None:
    root = tmp_path / "b1"
    root.mkdir()
    src = _source(root)
    assert _verdict(root, _header(src) + b"\xe3body-ignored") is True, "b1: valid header"


_MISMATCHES: tuple[str, ...] = (
    "missing", "short", "empty", "magic", "hash_flags", "mtime", "size",
)


def _check_b2_every_mismatch_refuses(tmp_path: Path) -> None:
    refused: dict[str, bool] = {}
    for case in _MISMATCHES:
        root = tmp_path / f"b2-{case}"
        root.mkdir()
        src = _source(root)
        good = _header(src)
        payload = {
            "missing": None,
            "short": good[:15],
            "empty": b"",
            "magic": b"\x00\x00\x0d\x0a" + good[4:],
            "hash_flags": _header(src, flags=1),
            "mtime": _header(src, mtime_delta=1),
            "size": _header(src, size_delta=1),
        }[case]
        refused[case] = _verdict(root, payload) is False
    assert refused == dict.fromkeys(_MISMATCHES, True)


def _calls_in_source_of(name: str) -> list[str]:
    """Call names inside the module-level FunctionDef *name* of syntax_error.py.

    Parsed from the module FILE, never via ``inspect.getsource`` on the attribute: the
    host test wraps ``syntax_error._pyc_header_matches`` before this runs, so the live
    attribute may be the host's spy rather than the shipped function.
    """
    tree = ast.parse(Path(syntax_error.__file__).read_text(encoding="utf-8"))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(funcs) == 1, f"expected one module-level def {name}"
    names: list[str] = []
    for node in ast.walk(funcs[0]):
        if isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, ast.Name):
                names.append(target.id)
            elif isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                names.append(f"{target.value.id}.{target.attr}")
    return names


def _check_b3_body_uses_raw_descriptor_not_buffered_open() -> None:
    calls = _calls_in_source_of("_pyc_header_matches")
    assert "open" not in calls, f"buffered builtin open still called: {calls}"
    assert "os.open" in calls and "os.read" in calls and "os.close" in calls, calls


def _check_b3_descriptor_closed_on_every_path(tmp_path: Path) -> None:
    opened: list[int] = []
    closed: list[int] = []
    real_open, real_close = os.open, os.close

    def counting_open(*args: Any, **kwargs: Any) -> int:
        fd = real_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def counting_close(fd: int) -> None:
        closed.append(fd)
        real_close(fd)

    seen: dict[str, tuple[int, int]] = {}
    for kind in ("good", "short", "missing"):
        root = tmp_path / f"b3-{kind}"
        root.mkdir()
        src = _source(root)
        payload = {"good": _header(src), "short": b"\x01", "missing": None}[kind]
        opened.clear()
        closed.clear()
        # A private MonkeyPatch, so undoing it never touches the HOST test's patches.
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(os, "open", counting_open)
            mp.setattr(os, "close", counting_close)
            _verdict(root, payload)
        assert sorted(opened) == sorted(closed), kind
        seen[kind] = (len(opened), len(closed))
    assert seen == {"good": (1, 1), "short": (1, 1), "missing": (0, 0)}


def _check_b2b3_directory_at_pyc_path_refuses_and_closes(tmp_path: Path) -> None:
    """A DIRECTORY where the pyc should be is a mismatch too: on POSIX ``os.open`` may
    succeed on it and the read then fails, so the verdict must be False, nothing may
    escape, and every descriptor that was opened must be closed."""
    root = tmp_path / "b2-dir"
    root.mkdir()
    src = _source(root)
    (root / "mod.pyc").mkdir()
    opened: list[int] = []
    closed: list[int] = []
    real_open, real_close = os.open, os.close

    def counting_open(*args: Any, **kwargs: Any) -> int:
        fd = real_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def counting_close(fd: int) -> None:
        closed.append(fd)
        real_close(fd)

    st = src.stat()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "open", counting_open)
        mp.setattr(os, "close", counting_close)
        verdict = syntax_error._pyc_header_matches(
            str(root / "mod.pyc"), st.st_mtime, st.st_size
        )
    assert verdict is False, "a directory at the pyc path must never vouch"
    assert sorted(opened) == sorted(closed), (opened, closed)


def _reference_verdict(pyc: Path, mtime: float, size: int) -> bool:
    """Independent PEP 552 reading through a BUFFERED open: the pre-change semantics the
    raw-descriptor probe must reproduce verdict-for-verdict (behavior 4)."""
    try:
        with open(pyc, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    if len(head) < 16 or head[:4] != importlib.util.MAGIC_NUMBER:
        return False
    flags, pmtime, psize = struct.unpack("<III", head[4:16])
    return flags == 0 and pmtime == (int(mtime) & 0xFFFFFFFF) and psize == (
        size & 0xFFFFFFFF
    )


def _check_b4_real_compiled_pycs_match_reference(tmp_path: Path) -> None:
    """Real ``py_compile`` output, not forged bytes: fresh timestamp pycs vouch, a source
    edited after compilation does not, and checked/unchecked hash pycs never do -- each
    verdict equal to the buffered reference reading."""
    root = tmp_path / "b4"
    root.mkdir()
    modes = {
        "fresh": py_compile.PycInvalidationMode.TIMESTAMP,
        "stale": py_compile.PycInvalidationMode.TIMESTAMP,
        "checked": py_compile.PycInvalidationMode.CHECKED_HASH,
        "unchecked": py_compile.PycInvalidationMode.UNCHECKED_HASH,
    }
    got: dict[str, tuple[bool, bool]] = {}
    for name, mode in modes.items():
        src = root / f"{name}.py"
        src.write_text(f"{name} = 1\n", encoding="utf-8")
        os.utime(src, (1_700_000_000, 1_700_000_000))
        pyc = root / f"{name}.pyc"
        py_compile.compile(str(src), cfile=str(pyc), doraise=True, invalidation_mode=mode)
        if name == "stale":
            src.write_text(f"{name} = 22\n", encoding="utf-8")
            os.utime(src, (1_700_000_100, 1_700_000_100))
        st = src.stat()
        got[name] = (
            syntax_error._pyc_header_matches(str(pyc), st.st_mtime, st.st_size),
            _reference_verdict(pyc, st.st_mtime, st.st_size),
        )
    assert got == {
        "fresh": (True, True),
        "stale": (False, False),
        "checked": (False, False),
        "unchecked": (False, False),
    }, got


def iter610_pyc_raw_read(root: Path) -> int:
    """Run behaviors 1-4 under *root*; return the number of checks that ran.

    HOSTED, uncollected: the suite sits exactly on the README floor's 6-item
    binding wall (test_iter270 b7), so this oracle spends no collected item and is
    called from ``tests/test_iter333_behavior.py::test_pyc_probe_opens_only_listed_pycs``,
    the item that already owns the ``_pyc_header_matches`` seam.
    """
    root.mkdir(parents=True, exist_ok=True)
    _check_b1_matching_timestamp_header_vouches(root)
    _check_b2_every_mismatch_refuses(root)
    _check_b3_body_uses_raw_descriptor_not_buffered_open()
    _check_b3_descriptor_closed_on_every_path(root)
    _check_b2b3_directory_at_pyc_path_refuses_and_closes(root)
    _check_b4_real_compiled_pycs_match_reference(root)
    return 6


def test_iter610_pyc_raw_read(tmp_path: Path) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    assert iter610_pyc_raw_read(tmp_path / "raw") == 6
