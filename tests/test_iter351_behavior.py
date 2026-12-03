"""Black-box oracle for foundry iter 617 (factory iter 351): ``pla watch --exclude-path GLOB``.

``watch`` gains scan's repeatable LOCATION filter: on every tick, a signal whose path
matches any glob is dropped from the collected snapshot BEFORE synthesis, with the
same matching as ``scan --exclude-path`` (pm.md iter 617, Expected Behaviors):

  B1  the parser accepts the flag on ``watch``, appends in order, absent -> ``None``.
  B2  an empty / whitespace-only pattern is a usage error (exit 2) before any scan.
  B3  a 2-tick ``--exclude-path 'notes/*'`` watch exits 0, ``synthesize`` sees exactly
      2 non-empty snapshots, and no recorded signal path starts with ``notes/``.
  B4  parity: a watch tick's (source, kind, path) multiset == what
      ``scan --exclude-path`` hands ``synthesize`` == ``signals --exclude-path --json``,
      also for the ``'*'`` glob (whatever ``signals`` keeps, watch keeps).
  B5  repeatable OR: ``notes/*`` + ``projects/*`` drops both trees.
  B6  absent flag: every tick sees the full ``signals --json`` set (which DOES carry
      ``notes/`` paths -- the non-vacuity control), with ``=== scan N ===`` headers.
  B7  ``--out-dir`` writes ``slate-001.json``/``slate-002.json`` with the flag, and
      ``--json`` still emits one JSON object per tick on stdout.
  B8  ``watch --help`` names ``--exclude-path GLOB`` (per tick / before synthesis,
      repeatable); the README ``watch`` CLI row names `` `--exclude-path GLOB` ``.

ISOLATION CONTRACT (honored): written from pm.md, README.md, tests/ and the CLI's own
``--help``/output only -- no file under ``src/`` was read, no engineer/reviewer notes,
no ``git diff``. The only seam is ``proactive_loop.cli.GoalSynthesizer.synthesize``,
the spec-named recorder point, wrapped (never replaced) so every verb still runs.

The module collects NO item: the suite sits on test_iter263's binding
``MIN_BINDING_HEADROOM`` wall, so every arm is a private ``_bN_*`` helper driven by
``iter617_watch_exclude_path``, hosted by test_iter212's
``test_b01_sibling_verbs_are_untouched`` (the fence this iteration narrows). In
process (``cli.main`` + ``monkeypatch``), offline, no subprocess, no wall clock; the
fixture is copied to ``tmp_path`` and every mtime is pinned to one fixed epoch with
``os.utime`` so a fresh clone and this checkout see the same time-window input.
"""

from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from proactive_loop import cli
from proactive_loop.cli import build_parser, main

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
FIXTURE_WS = REPO / "examples" / "fixture_workspace"
SCRIPT = REPO / "examples" / "scripted_responses.json"
NOTES = "notes/*"
PROJECTS = "projects/*"

Pair = tuple[str, str, str]


def _workspace(tmp_path: Path, name: str = "ws") -> Path:
    ws = tmp_path / name
    shutil.copytree(FIXTURE_WS, ws)
    # One fixed timestamp relative to "now" for every file: independent of how the
    # checkout was produced (clone resets mtimes, a long-lived tree does not).
    import time

    stamp = time.time() - 3600
    for p in [ws, *ws.rglob("*")]:
        os.utime(p, (stamp, stamp))
    return ws


def _pairs_of_snapshot(snapshot: Any) -> list[Pair]:
    return [(str(s.source), str(s.kind), str(s.path)) for s in snapshot.signals]


def _snapshot_arg(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    for value in [*args, *kwargs.values()]:
        if hasattr(value, "signals"):
            return value
    raise AssertionError(f"synthesize received no snapshot-like argument: {args!r} {kwargs!r}")


def _recording(monkeypatch: pytest.MonkeyPatch) -> list[list[Pair]]:
    """Wrap (never replace) GoalSynthesizer.synthesize; return the per-call record."""
    seen: list[list[Pair]] = []
    original = cli.GoalSynthesizer.synthesize

    def recorder(self: Any, *args: Any, **kwargs: Any) -> Any:
        seen.append(_pairs_of_snapshot(_snapshot_arg(args, kwargs)))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(cli.GoalSynthesizer, "synthesize", recorder)
    return seen


def _main(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _watch(
    ws: Path,
    state: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *extra: str,
) -> tuple[int, str, str, list[list[Pair]]]:
    with monkeypatch.context() as mp:
        seen = _recording(mp)
        rc, out, err = _main(
            [
                "watch", "--workspace", str(ws),
                "--provider", "scripted", "--scripted-responses", str(SCRIPT),
                "--interval", "0", "--max-scans", "2",
                "--state-dir", str(state), *extra,
            ],
            capsys,
        )
    return rc, out, err, seen


def _signals(ws: Path, capsys: pytest.CaptureFixture[str], *extra: str) -> list[Pair]:
    rc, out, err = _main(["signals", "--workspace", str(ws), "--json", *extra], capsys)
    assert rc == 0, f"signals {extra!r} must exit 0; stderr={err!r}"
    return [(str(s["source"]), str(s["kind"]), str(s["path"])) for s in json.loads(out)["signals"]]


def _b1_parser_accepts_and_appends() -> None:
    parser = build_parser()
    one = parser.parse_args(["watch", "--workspace", "W", "--exclude-path", "x"])
    assert one.exclude_path == ["x"], f"B1 one flag: got {one.exclude_path!r}"
    two = parser.parse_args(
        ["watch", "--workspace", "W", "--exclude-path", "a", "--exclude-path", "b"]
    )
    assert two.exclude_path == ["a", "b"], f"B1 append order: got {two.exclude_path!r}"
    none = parser.parse_args(["watch", "--workspace", "W"])
    assert none.exclude_path is None, f"B1 absent must be None: got {none.exclude_path!r}"


def _b2_empty_pattern_is_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _workspace(tmp_path, "b2ws")
    for bad in ("", "   "):
        with monkeypatch.context() as mp:
            seen = _recording(mp)
            with pytest.raises(SystemExit) as exc:
                main(
                    [
                        "watch", "--workspace", str(ws),
                        "--provider", "scripted", "--scripted-responses", str(SCRIPT),
                        "--interval", "0", "--max-scans", "1",
                        "--state-dir", str(tmp_path / "b2state"),
                        "--exclude-path", bad,
                    ]
                )
        err = capsys.readouterr().err
        assert exc.value.code == 2, f"B2 {bad!r} must exit 2, got {exc.value.code!r}"
        assert "--exclude-path" in err, f"B2 usage error must name the flag: {err!r}"
        assert seen == [], f"B2 {bad!r} must fail before any scan; synthesize saw {len(seen)}"


def _b3_ticks_drop_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> list[list[Pair]]:
    ws = _workspace(tmp_path, "b3ws")
    rc, out, err, seen = _watch(ws, tmp_path / "b3state", monkeypatch, capsys, "--exclude-path", NOTES)
    assert rc == 0, f"B3 watch --exclude-path must exit 0; stderr={err!r}"
    assert len(seen) == 2, f"B3 expected exactly 2 synthesized ticks, got {len(seen)}"
    for i, tick in enumerate(seen, 1):
        assert tick, f"B3 tick {i} snapshot must not be empty (vacuous filter)"
        leaked = [p for p in tick if p[2].startswith("notes/")]
        assert leaked == [], f"B3 tick {i} still synthesizes excluded notes/ signals: {leaked}"
    assert "=== scan 1 ===" in out and "=== scan 2 ===" in out, f"B3 tick headers: {out[:400]!r}"
    return seen


def _b4_parity_with_scan_and_signals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _workspace(tmp_path, "b4ws")
    for glob in (NOTES, "*"):
        listed = Counter(_signals(ws, capsys, "--exclude-path", glob))
        rc, _, err, ticks = _watch(
            ws, tmp_path / f"b4w{len(glob)}", monkeypatch, capsys, "--exclude-path", glob
        )
        assert rc == 0, f"B4 watch {glob!r} must exit 0; stderr={err!r}"
        assert len(ticks) == 2, f"B4 watch {glob!r}: expected 2 ticks, got {len(ticks)}"
        for i, tick in enumerate(ticks, 1):
            assert Counter(tick) == listed, (
                f"B4 watch tick {i} != signals --exclude-path {glob!r}: "
                f"watch-only={Counter(tick) - listed}, signals-only={listed - Counter(tick)}"
            )
        if glob == NOTES:
            with monkeypatch.context() as mp:
                seen = _recording(mp)
                rc, _, err = _main(
                    [
                        "scan", "--workspace", str(ws),
                        "--provider", "scripted", "--scripted-responses", str(SCRIPT),
                        "--state-dir", str(tmp_path / "b4scan"),
                        "--exclude-path", glob,
                    ],
                    capsys,
                )
            assert rc == 0, f"B4 scan must exit 0; stderr={err!r}"
            assert len(seen) == 1, f"B4 scan synthesized {len(seen)} times, expected 1"
            assert Counter(seen[0]) == Counter(ticks[0]), (
                "B4 one matcher: watch tick and scan snapshot differ under the same glob"
            )
            assert 0 < sum(listed.values()), "B4 notes/* parity must not be vacuous"


def _b5_repeatable_or(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _workspace(tmp_path, "b5ws")
    full = _signals(ws, capsys)
    assert any(p[2].startswith("projects/") for p in full), "B5 fixture control: projects/ signals"
    rc, _, err, ticks = _watch(
        ws, tmp_path / "b5state", monkeypatch, capsys,
        "--exclude-path", NOTES, "--exclude-path", PROJECTS,
    )
    assert rc == 0, f"B5 must exit 0; stderr={err!r}"
    assert len(ticks) == 2, f"B5 expected 2 ticks, got {len(ticks)}"
    both = Counter(_signals(ws, capsys, "--exclude-path", NOTES, "--exclude-path", PROJECTS))
    for i, tick in enumerate(ticks, 1):
        bad = [p for p in tick if p[2].startswith(("notes/", "projects/"))]
        assert bad == [], f"B5 tick {i}: OR semantics broken, kept {bad}"
        assert Counter(tick) == both, f"B5 tick {i} != signals with the same two globs"


def _b6_absent_flag_is_unfiltered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _workspace(tmp_path, "b6ws")
    full = Counter(_signals(ws, capsys))
    assert any(p[2].startswith("notes/") for p in full), "B6 control must carry notes/ paths"
    rc, out, err, ticks = _watch(ws, tmp_path / "b6state", monkeypatch, capsys)
    assert rc == 0, f"B6 no-flag watch must exit 0; stderr={err!r}"
    assert len(ticks) == 2, f"B6 expected 2 ticks, got {len(ticks)}"
    for i, tick in enumerate(ticks, 1):
        assert Counter(tick) == full, f"B6 tick {i}: no-flag watch must see every signal"
    assert "=== scan 1 ===" in out and "=== scan 2 ===" in out, f"B6 headers: {out[:400]!r}"
    assert "slate written:" not in out + err, "B6 no --out-dir must print no trailer"
    narrowed = Counter(_signals(ws, capsys, "--exclude-path", NOTES))
    assert sum(narrowed.values()) < sum(full.values()), "B6 notes/* must actually narrow"


def _b7_out_dir_and_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _workspace(tmp_path, "b7ws")
    out_dir = tmp_path / "b7stream"
    rc, out, err, ticks = _watch(
        ws, tmp_path / "b7state", monkeypatch, capsys,
        "--exclude-path", NOTES, "--out-dir", str(out_dir),
    )
    assert rc == 0, f"B7 --out-dir must exit 0; stderr={err!r}"
    assert sorted(p.name for p in out_dir.iterdir()) == ["slate-001.json", "slate-002.json"]
    for name in ("slate-001.json", "slate-002.json"):
        assert isinstance(json.loads((out_dir / name).read_text()), dict), f"B7 {name} JSON"
    assert out.count("slate written:") == 2, f"B7 two trailers expected: {out!r}"

    rc, out, err, ticks = _watch(
        ws, tmp_path / "b7jstate", monkeypatch, capsys, "--exclude-path", NOTES, "--json"
    )
    assert rc == 0, f"B7 --json must exit 0; stderr={err!r}"
    objs: list[Any] = []
    decoder, rest = json.JSONDecoder(), out.strip()
    while rest:  # a stream of (possibly pretty-printed) JSON objects, nothing else
        obj, end = decoder.raw_decode(rest)
        objs.append(obj)
        rest = rest[end:].lstrip()
    assert len(objs) == 2 and all(isinstance(o, dict) for o in objs), (
        f"B7 --json must emit one JSON object per tick on stdout, got {out[:400]!r}"
    )
    assert all(not p[2].startswith("notes/") for t in ticks for p in t), "B7 --json leaked notes/"


def _b8_help_and_readme(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["watch", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--exclude-path GLOB" in text, "B8 watch --help must list --exclude-path GLOB"
    flag_help = text.split("--exclude-path GLOB", 2)[-1].lower()
    assert "repeatable" in flag_help, "B8 help must say the flag is repeatable"
    assert "tick" in flag_help and "synthesis" in flag_help, (
        "B8 help must say the filter applies per tick, before synthesis"
    )
    rows = [
        ln for ln in README.read_text(encoding="utf-8").splitlines()
        if ln.startswith("| `watch`")
    ]
    assert rows, "B8 README must keep its `watch` CLI-table row"
    assert any("`--exclude-path GLOB`" in r for r in rows), (
        "B8 README `watch` row must name `--exclude-path GLOB`"
    )
    marker = README.read_text(encoding="utf-8").index("PORTFOLIO INTRO")
    first_row = README.read_text(encoding="utf-8").index(rows[0])
    assert first_row > marker, "B8 the documented row must sit BELOW the human-owned marker"


def iter617_watch_exclude_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Drive every arm; hosted by test_iter212::test_b01_sibling_verbs_are_untouched."""
    monkeypatch.chdir(tmp_path)
    for var in ("PLA_MAX_LLM_CALLS", "PLA_MAX_ITERATIONS"):
        monkeypatch.delenv(var, raising=False)
    _b1_parser_accepts_and_appends()
    _b2_empty_pattern_is_usage_error(tmp_path, monkeypatch, capsys)
    _b3_ticks_drop_notes(tmp_path, monkeypatch, capsys)
    _b4_parity_with_scan_and_signals(tmp_path, monkeypatch, capsys)
    _b5_repeatable_or(tmp_path, monkeypatch, capsys)
    _b6_absent_flag_is_unfiltered(tmp_path, monkeypatch, capsys)
    _b7_out_dir_and_json(tmp_path, monkeypatch, capsys)
    _b8_help_and_readme(capsys)


def test_iter617_watch_exclude_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter617_watch_exclude_path(tmp_path, monkeypatch, capsys)
