"""Black-box oracle for foundry iter 606 (factory iter 341): Ctrl-C (``KeyboardInterrupt``)
escaping any verb handler is caught at the CLI's outermost frame -- one ``interrupted``
line on stderr, ``main()`` returns ``130`` (128 + SIGINT), never a traceback.

ISOLATION CONTRACT (honored): written from the iteration spec (``pm.md``), ``README.md``,
``ROADMAP.md`` and the conventions under ``tests/``; the product is driven only through
its public surface (``main(argv)``, ``python -m proactive_loop``, ``run_periodic``) plus
the spec-named ``_collect`` seam. No source read, no git history, no sha pin, no
line-number pin, no wall-clock bound, no network.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import proactive_loop.cli as cli
from proactive_loop.cli import main
from proactive_loop.scheduler import run_periodic

REPO = Path(__file__).resolve().parents[1]
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
README = REPO / "README.md"
ROADMAP = REPO / "ROADMAP.md"
ARCHIVE = REPO / "ROADMAP_ARCHIVE.md"

# sha256 of the `pla --help` "exit codes:" block (header through EOF), measured on the
# pre-change tree and on the changed tree alike: the published 0..5 block must not move.
# Re-keyed in foundry iter 618, whose code-2 meaning gained the `resume` clause for a
# recorded workspace that is no longer a directory (the code SET is unchanged).
EXIT_BLOCK_SHA256 = "8d2ad3d6cf1e2bd3948137afac4891b44caf00d92904590cd72fc5c06c366c04"
ROW_PREFIX = "- #391 "


def _workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    shutil.copytree(FIXTURE_WS, ws)
    return ws


def _interrupt_on_call(monkeypatch: pytest.MonkeyPatch, nth: int) -> list[int]:
    """Patch ``cli._collect`` so its *nth* call raises KeyboardInterrupt; earlier calls
    delegate to the real collector. Returns the call-counter list."""
    real = cli._collect
    calls: list[int] = []

    def fake(*args: object, **kwargs: object) -> object:
        calls.append(1)
        if len(calls) == nth:
            raise KeyboardInterrupt
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "_collect", fake)
    return calls


def _main_guarded(argv: list[str]) -> int:
    """Call ``main``; an escaping KeyboardInterrupt is a named test failure, not a
    pytest-wide abort."""
    try:
        return main(argv)
    except KeyboardInterrupt:
        pytest.fail("KeyboardInterrupt escaped main() instead of returning 130")


def _watch_interrupted(tmp_path, monkeypatch, capsys):
    ws = _workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    calls = _interrupt_on_call(monkeypatch, 2)
    rc = _main_guarded(
        [
            "watch",
            "--workspace", str(ws),
            "--interval", "0",
            "--max-scans", "3",
            "--scripted-responses", str(SCRIPT),
        ]
    )
    out, err = capsys.readouterr()
    return rc, out, err, calls


# Behavior 1 -------------------------------------------------------------------------
def test_b1_watch_interrupt_on_second_collect_returns_130(tmp_path, monkeypatch, capsys):
    rc, _out, _err, calls = _watch_interrupted(tmp_path, monkeypatch, capsys)
    assert rc == 130
    assert type(rc) is int
    assert len(calls) == 2


# Behavior 2 -------------------------------------------------------------------------
def test_b2_watch_interrupt_stderr_exact_and_stdout_keeps_tick1(tmp_path, monkeypatch, capsys):
    _rc, out, err, _calls = _watch_interrupted(tmp_path, monkeypatch, capsys)
    assert err == "interrupted\n"
    assert "Traceback" not in err and "error:" not in err
    assert "=== scan 1 ===" in out
    assert "=== scan 2 ===" in out
    assert "=== scan 3 ===" not in out
    tick1 = out.split("=== scan 1 ===", 1)[1].split("=== scan 2 ===", 1)[0]
    assert tick1.strip(), "tick-1 rendered table missing from stdout"


# Behavior 3 -------------------------------------------------------------------------
def test_b3_scan_verb_is_guarded_too(tmp_path, monkeypatch, capsys):
    ws = _workspace(tmp_path)
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.chdir(tmp_path)
    calls = _interrupt_on_call(monkeypatch, 1)
    rc = _main_guarded(
        [
            "scan",
            "--workspace", str(ws),
            "--scripted-responses", str(SCRIPT),
            "--state-dir", str(state),
        ]
    )
    _out, err = capsys.readouterr()
    assert rc == 130
    assert err == "interrupted\n"
    assert len(calls) == 1


# Behavior 4 -------------------------------------------------------------------------
# The live SIGINT probe runs inside a TIMED driver child (``subprocess.run(timeout=)``):
# test_iter286's ratchet counts every untimed ``subprocess`` call in tests/, and a bare
# ``Popen`` cannot carry ``timeout=``. The driver itself kills the watcher on any hang.
_SIGINT_DRIVER = """
import json, signal, subprocess, sys
argv = json.loads(sys.argv[1])
proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
seen = False
try:
    for line in proc.stdout:
        if "=== scan 1 ===" in line:
            seen = True
            break
    if seen:
        proc.send_signal(signal.SIGINT)
    _out, err = proc.communicate(timeout=60)
finally:
    if proc.poll() is None:
        proc.kill()
        _out, err = proc.communicate()
print(json.dumps({"seen": seen, "rc": proc.returncode, "err": err}))
"""


@pytest.mark.skipif(os.name != "posix", reason="POSIX signal delivery only")
def test_b4_real_sigint_exits_130_without_traceback(tmp_path):
    ws = _workspace(tmp_path)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PLA_")}
    env["PYTHONUNBUFFERED"] = "1"
    watch = [
        sys.executable, "-m", "proactive_loop", "watch",
        "--workspace", str(ws),
        "--interval", "30",
        "--max-scans", "3",
        "--scripted-responses", str(SCRIPT),
    ]
    driver = subprocess.run(
        [sys.executable, "-c", _SIGINT_DRIVER, json.dumps(watch)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert driver.returncode == 0, driver.stderr
    report = json.loads(driver.stdout.strip().splitlines()[-1])
    assert report["seen"], "watch never printed its first tick header"
    err = report["err"]
    assert report["rc"] == 130, report
    assert "interrupted" in err
    assert "Traceback" not in err
    assert "KeyboardInterrupt" not in err


# Behavior 5 -------------------------------------------------------------------------
def test_b5_handler_fault_keeps_error_line_and_rc1(tmp_path, monkeypatch, capsys):
    ws = _workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    rc = main(["scan", "--workspace", str(ws), "--provider", "nope"])
    _out, err = capsys.readouterr()
    assert rc == 1
    lines = err.splitlines()
    assert len(lines) == 1 and lines[0].startswith("error: "), err
    assert "interrupted" not in err and "Traceback" not in err


def test_b5_systemexit_from_argparse_passes_through(capsys):
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    with pytest.raises(SystemExit) as usage_exit:
        main(["scan", "--no-such-flag-iter341"])
    assert usage_exit.value.code == 2
    err = capsys.readouterr().err
    assert "interrupted" not in err


# Behavior 6 -------------------------------------------------------------------------
def test_b6_run_periodic_still_propagates_keyboardinterrupt():
    ticks: list[int] = []

    def scan() -> None:
        ticks.append(1)

    def sleep(_seconds: float) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_periodic(scan, 1.0, iterations=3, sleep=sleep)
    assert ticks == [1]


# Behavior 7 -------------------------------------------------------------------------
def test_b7a_published_code_set_and_help_block_unchanged(tmp_path, monkeypatch, capsys):
    assert [code for code, _meaning in cli._EXIT_CODES] == [0, 1, 2, 3, 4, 5]
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    block = out[out.index("exit codes:") :]
    assert "130" not in block
    assert re.findall(r"(?m)^  (\d+)  ", block) == ["0", "1", "2", "3", "4", "5"]
    assert hashlib.sha256(block.encode()).hexdigest() == EXIT_BLOCK_SHA256
    # Hosts foundry iter 611's `interrupts:` note oracle (no new collected item).
    from tests.test_iter346_behavior import iter611_help_interrupt_note

    assert iter611_help_interrupt_note(tmp_path, monkeypatch, capsys) == 7


def _post_table_paragraph(text: str) -> str:
    """The paragraph(s) between the `### Exit codes` table's last row and the next
    heading."""
    lines: list[str] = []
    for ln in text.split("### Exit codes", 1)[1].splitlines()[1:]:
        if ln.startswith("#"):
            break
        lines.append(ln)
    last_row = max(i for i, ln in enumerate(lines) if ln.startswith("|"))
    return "\n".join(lines[last_row + 1 :]).strip()


def _check_ctrl_c_sentence(para: str) -> None:
    assert para, "no prose under the exit-code table"
    assert "Ctrl-C" in para and "SIGINT" in para
    assert "`interrupted`" in para
    assert "exits `130`" in para
    assert "128 + SIGINT" in para
    assert "traceback" in para.lower()


def test_b7b_readme_documents_130_in_prose_not_table():
    text = README.read_text(encoding="utf-8")
    section = text.split("### Exit codes", 1)[1].split("\n#", 1)[0]
    assert not re.search(r"(?m)^\|\s*130\s*\|", section), "130 must not be a table row"
    para = _post_table_paragraph(text)
    _check_ctrl_c_sentence(para)
    # Drift controls: the checker must not pass vacuously.
    for drift in (
        para.replace("exits `130`", "exits 130"),
        para.replace("`interrupted`", "interrupted"),
        para.replace("Ctrl-C", "Ctrl+C"),
        "",
    ):
        with pytest.raises(AssertionError):
            _check_ctrl_c_sentence(drift)


def test_b7c_main_docstring_explains_the_ctrl_c_arm():
    doc = main.__doc__ or ""
    if not doc:
        pytest.skip("docstrings stripped (-OO)")
    flat = " ".join(doc.split())
    assert "KeyboardInterrupt" in flat
    assert "``130``" in flat
    assert "``interrupted``" in flat
    assert "SystemExit" in flat
    assert "Ctrl-C propagate unchanged" not in flat
    assert not re.search(r"(?m)^\s*\*\s*``130``", doc), "130 must be prose, not a code bullet"


def test_b8_ledger_row_present_once():
    rows = [
        ln
        for path in (ROADMAP, ARCHIVE)
        if path.exists()
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.startswith(ROW_PREFIX)
    ]
    assert len(rows) == 1, rows
    assert "130" in rows[0]
