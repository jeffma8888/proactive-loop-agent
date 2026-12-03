"""Black-box oracle for foundry iter 613 (factory iter 348): every paste-ready
``pla dispatch --slate ...`` command the CLI prints carries ``--state-dir <absolute>``
whenever the effective state dir is not the built-in ``.pla_runs`` default.

Before this change ``run --state-dir st`` (and ``dispatch --dry-run --state-dir st``,
whose own preview says ``run dir: st/run-<id>``) printed an approval command without the
flag, so pasting it landed the approved run in ``./.pla_runs`` -- invisible to
``runs`` / ``trace`` / ``resume`` against ``st``. A default-state-dir hint is unchanged.

The module collects NO item: ``iter613_dispatch_hints_carry_state_dir`` is hosted by
test_iter313's single item because the suite sits on test_iter270's binding item wall.
No network, no wall clock, no subprocess.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
from pathlib import Path

import pytest

from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
ROADMAP = REPO / "ROADMAP.md"
ROW_PREFIX = "- #398 "
TOP_PREFIX = "[dry-run] would auto-dispatch top goal: "


def _call(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    try:
        rc = main(argv)
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else 2
    out, err = capsys.readouterr()
    return rc, out, err


def _hints(out: str) -> list[list[str]]:
    """Every printed ``pla dispatch`` command, shlex-split exactly as a shell would."""
    return [
        shlex.split(ln.strip())
        for ln in out.splitlines()
        if ln.strip().startswith("pla dispatch ")
    ]


def _flag(argv: list[str], name: str) -> str:
    assert argv.count(name) == 1, argv
    return argv[argv.index(name) + 1]


def _run_dry(extra: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    rc, out, err = _call(
        ["run", "--workspace", "ws", "--provider", "scripted", "--scripted-responses",
         str(SCRIPT), *extra, "--dry-run"],
        capsys,
    )  # fmt: skip
    assert rc == 0, err
    return out


def iter613_dispatch_hints_carry_state_dir(
    base: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """B1-B6 of the iter-613 spec (+ tester arms B7-B9), each in its own cwd under *base*."""
    for key in list(os.environ):
        if key.startswith("PLA_"):
            monkeypatch.delenv(key, raising=False)
    c1, c2, c3, c4 = (base / n for n in ("c1", "c2", "c3", "c4"))
    for cwd in (c1, c3):
        shutil.copytree(FIXTURE_WS, cwd / "ws")
    c2.mkdir()
    c4.mkdir()
    abs_st = c1.absolute() / "st"

    # B1: a RELATIVE --state-dir -> every hint names the absolute state dir, once.
    monkeypatch.chdir(c1)
    out = _run_dry(["--state-dir", "st"], capsys)
    hints = _hints(out)
    assert len(hints) >= 2, out  # the top-goal line + at least one needs-approval line
    for argv in hints:
        assert argv[:2] == ["pla", "dispatch"], argv
        assert _flag(argv, "--slate") == str(abs_st / "slate.json"), argv
        assert _flag(argv, "--state-dir") == str(abs_st), argv
    needs = [argv for argv in hints if "--yes" in argv]
    assert needs, out

    # B2: pasting the needs-approval hint from an EMPTY other cwd lands the run in st.
    monkeypatch.chdir(c2)
    monkeypatch.setenv("PLA_SCRIPTED_RESPONSES", str(SCRIPT))
    rc, _, err = _call(needs[0][1:], capsys)
    assert rc == 0, err
    monkeypatch.delenv("PLA_SCRIPTED_RESPONSES")
    assert list(c2.iterdir()) == [], sorted(p.name for p in c2.rglob("*"))
    rc, rout, err = _call(["runs", "--state-dir", str(abs_st), "--json"], capsys)
    assert rc == 0, err
    landed = [r for r in json.loads(rout) if r["goal"] == _flag(needs[0], "--title")]
    assert len(landed) == 1 and landed[0]["status"] == "done", rout
    assert Path(landed[0]["run_dir"]).parent == abs_st, rout

    # B3: the dry-run preview's "run dir" and its "run it for real" command agree.
    monkeypatch.chdir(c1)
    top = next(ln for ln in out.splitlines() if ln.startswith(TOP_PREFIX))[len(TOP_PREFIX):]
    rc, pout, err = _call(
        ["dispatch", "--dry-run", "--slate", "st/slate.json", "--state-dir", "st",
         "--title", top],
        capsys,
    )  # fmt: skip
    assert rc == 0, err
    run_dir_line = next(ln for ln in pout.splitlines() if ln.strip().startswith("run dir:"))
    preview_run_dir = run_dir_line.split("run dir:", 1)[1].split("(would", 1)[0].strip()
    (cmd,) = _hints(pout)
    run_id = Path(preview_run_dir).name
    assert Path(_flag(cmd, "--state-dir")) / run_id == c1.absolute() / preview_run_dir, pout

    # B4: the built-in default state dir (no flag, no env) prints NO --state-dir token,
    # and the hint keeps its pre-change shape: --slate <abs> <selector> [--yes].
    monkeypatch.chdir(c3)
    out = _run_dry([], capsys)
    assert "--state-dir" not in out, out
    default_hints = _hints(out)
    assert default_hints, out
    for argv in default_hints:
        assert argv[2:4] == ["--slate", str(c3.absolute() / ".pla_runs" / "slate.json")]
        assert argv[4] in {"--title", "--goal-id"}, argv
        assert len(argv) in {6, 7}, argv

    # B5: an env-supplied state dir (with a space) is spelled too, as ONE shell argument.
    monkeypatch.chdir(c4)
    monkeypatch.setenv("PLA_STATE_DIR", "my st")
    rc, pout, err = _call(
        ["dispatch", "--dry-run", "--slate", str(abs_st / "slate.json"), "--title", top],
        capsys,
    )
    monkeypatch.delenv("PLA_STATE_DIR")
    assert rc == 0, err
    (cmd,) = _hints(pout)
    assert _flag(cmd, "--state-dir") == str(c4.absolute() / "my st"), pout
    assert _flag(cmd, "--slate") == str(abs_st / "slate.json"), pout

    # B7 (tester widening): spellings of the built-in default normalize to it, so a
    # `./.pla_runs` or `.pla_runs/` flag still prints the byte-identical default hint.
    monkeypatch.chdir(c3)
    for spelling in ("./.pla_runs", ".pla_runs/"):
        out = _run_dry(["--state-dir", spelling], capsys)
        assert _hints(out) and "--state-dir" not in out, (spelling, out)

    # B8 (tester widening): `run` shell-quotes a state dir holding a space, so the
    # --state-dir value survives shlex as ONE token on every hint (top + --yes lines).
    out = _run_dry(["--state-dir", "sp ace"], capsys)
    spaced = _hints(out)
    assert len(spaced) >= 2, out
    for argv in spaced:
        assert _flag(argv, "--state-dir") == str(c3.absolute() / "sp ace"), argv

    # B9 (tester widening): the --json document's slate_path keeps the caller's spelling.
    rc, jout, err = _call(
        ["run", "--workspace", "ws", "--provider", "scripted", "--scripted-responses",
         str(SCRIPT), "--state-dir", "jst", "--json"],
        capsys,
    )  # fmt: skip
    assert rc == 0, err
    assert json.loads(jout)["slate_path"] == str(Path("jst") / "slate.json"), jout

    # B6: exactly one ledger row for this iteration.
    rows = [ln for ln in ROADMAP.read_text(encoding="utf-8").splitlines()
            if ln.startswith(ROW_PREFIX)]  # fmt: skip
    assert len(rows) == 1 and rows[0].endswith("(foundry iter 327)"), rows


def test_iter613_dispatch_hints_carry_state_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter613_dispatch_hints_carry_state_dir(tmp_path / "iter613", monkeypatch, capsys)
