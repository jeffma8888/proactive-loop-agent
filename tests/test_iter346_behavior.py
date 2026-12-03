"""Black-box oracle for foundry iter 611 (factory iter 346): `pla --help` names the
Ctrl-C exit status 130 in an ``interrupts:`` note rendered ABOVE the ``exit codes:``
block, so the help surface finally agrees with README and `cli.main` on that code.

The 0..5 ``exit codes:`` block itself is NOT touched (test_iter341 b7a pins its sha256
header-through-EOF), so the note lives before it. The integer the note names is
cross-checked against the integer ``main`` actually returns when a handler is
interrupted, and against the README's post-table sentence, so the three surfaces
cannot drift apart silently.

The module collects NO item: ``iter611_help_interrupt_note`` is hosted by
test_iter341 ``test_b7a`` because the suite sits on test_iter270's binding item wall.
No network, no wall clock, no subprocess.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

import proactive_loop.cli as cli
from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
README = REPO / "README.md"
ROADMAP = REPO / "ROADMAP.md"
ARCHIVE = REPO / "ROADMAP_ARCHIVE.md"
ROW_PREFIX = "- #396 "


def _help(argv: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 0, exc.value.code
    return capsys.readouterr().out


def _note_section(help_text: str) -> str:
    """Lines from the ``interrupts:`` heading up to (not including) ``exit codes:``."""
    lines = help_text.splitlines()
    starts = [i for i, ln in enumerate(lines) if ln == "interrupts:"]
    assert len(starts) == 1, f"expected exactly one 'interrupts:' heading; got {starts}"
    ends = [i for i, ln in enumerate(lines) if ln == "exit codes:"]
    assert len(ends) == 1, f"expected exactly one 'exit codes:' heading; got {ends}"
    assert starts[0] < ends[0], "the interrupts note must come BEFORE the exit codes block"
    return "\n".join(lines[starts[0] : ends[0]]).strip()


def _check_note_shape(section: str) -> int:
    """Return the single exit integer the note names; assert its wording."""
    flat = " ".join(section.split())
    assert "Ctrl-C" in flat and "SIGINT" in flat, section
    assert "'interrupted'" in flat, section
    assert "traceback" in flat, section
    codes = re.findall(r"exit status (\d+)", flat)
    assert len(codes) == 1, f"the note must name exactly one exit status; got {codes}"
    for ln in section.splitlines()[1:]:
        assert ln.startswith("  "), f"note body line not indented: {ln!r}"
        assert not re.match(r"^\s*\d+\b", ln), f"note line starts with an integer: {ln!r}"
        assert len(ln) <= 78, f"note line wider than 78: {ln!r}"
    return int(codes[0])


def _interrupted_rc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> int:
    ws = tmp_path / "ws"
    shutil.copytree(FIXTURE_WS, ws)

    def boom(*_a: object, **_k: object) -> object:
        raise KeyboardInterrupt

    with monkeypatch.context() as mp:
        mp.setattr(cli, "_collect", boom)
        mp.chdir(tmp_path)
        try:
            rc = main(["signals", "--workspace", str(ws)])
        except KeyboardInterrupt:  # pragma: no cover - the defect this guards
            pytest.fail("KeyboardInterrupt escaped main()")
    _out, err = capsys.readouterr()
    assert err.strip().splitlines()[-1] == "interrupted", err
    return rc


def _readme_code() -> int:
    text = README.read_text(encoding="utf-8")
    section = text.split("### Exit codes", 1)[1].split("\n#", 1)[0]
    hits = re.findall(r"Ctrl-C \(SIGINT\).*?exits `(\d+)`", section)
    assert len(hits) == 1, hits
    return int(hits[0])


def iter611_help_interrupt_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> int:
    """Run every check; return how many ran (the host asserts the count)."""
    checks = 0
    top = _help(["--help"], capsys)
    note_code = _check_note_shape(_note_section(top))
    checks += 1
    # B2: help == runtime == README.
    assert note_code == _interrupted_rc(tmp_path, monkeypatch, capsys) == _readme_code() == 130
    checks += 1
    # B3: the note is top-level only; a subcommand's help carries no copy.
    for verb in ("scan", "watch"):
        assert "interrupts:" not in _help([verb, "--help"], capsys), verb
    checks += 1
    # B4: the source constant stays a constant (not docstring-derived, so -OO keeps it).
    assert cli._INTERRUPT_NOTE.startswith("interrupts:\n"), cli._INTERRUPT_NOTE
    assert cli._exit_code_epilog().startswith(cli._INTERRUPT_NOTE + "\n\nexit codes:\n")
    checks += 1
    # B5: drift controls -- the shape checker is not vacuous.
    good = _note_section(top)
    for drift in (
        good.replace("130", "131").replace("status 131", "status 131 or status 2"),
        good.replace("'interrupted'", "interrupted"),
        good.replace("Ctrl-C", "Ctrl+C"),
        good + "\n130 trailing",
        good.replace("\n  ", "\n", 1),  # a body line loses its 2-space indent
        good + "\n  " + "x" * 77,  # a body line wider than 78 columns
    ):
        with pytest.raises(AssertionError):
            _check_note_shape(drift)
    checks += 1
    # B4 (whole surface): EVERY verb the top-level usage advertises renders help
    # without the note, and the top-level help carries exactly one heading.
    verbs = re.findall(r"\{([a-z,]+)\}", top)
    assert len(verbs) >= 1, top[:400]
    names = verbs[0].split(",")
    assert {"scan", "watch", "signals", "run"} <= set(names), names
    for verb in names:
        sub = _help([verb, "--help"], capsys)
        assert not any(ln == "interrupts:" for ln in sub.splitlines()), verb
        assert "exit status 130" not in sub, verb
    assert top.count("interrupts:") == 1, top.count("interrupts:")
    checks += 1
    # B6: the ledger row is recorded exactly once.
    rows = [
        ln
        for path in (ROADMAP, ARCHIVE)
        if path.exists()
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.startswith(ROW_PREFIX)
    ]
    assert len(rows) == 1 and "130" in rows[0], rows
    checks += 1
    return checks


def test_iter611_help_interrupt_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    assert iter611_help_interrupt_note(tmp_path, monkeypatch, capsys) == 7
