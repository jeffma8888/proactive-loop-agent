"""Black-box oracle for factory iteration 620 -- one ``_exclude_paths`` helper.

Feature under test: ``scan``, ``run`` and ``watch``'s per-tick ``scan_once`` share ONE
private helper ``proactive_loop.cli._exclude_paths(snapshot, globs)`` for the
``--exclude-path`` snapshot rebuild instead of three hand-copied comprehension +
``model_copy`` blocks. User-visible output is unchanged.

MODULE NAME (derived from the repo, never from the state dir): ``git ls-files tests``
tops out at ``test_iter353_behavior.py`` and ``git cat-file -e
HEAD:tests/test_iter354_behavior.py`` FAILED, so 354 is the next free number.

ISOLATION CONTRACT (honored). Every assertion is derived from this iteration's
``pm.md`` Expected Behaviors 1-8, the product's observable output (``main(argv)``
in-process, ``--provider scripted``), and the helper's public call signature as the
spec names it. Behavior 5 is a SOURCE-TEXT pin that the spec itself mandates (single
site); it reads text through ``inspect.getsource`` / the file, never interprets it.

ZERO COLLECTED ITEMS. The suite's binding headroom (``test_iter263::MIN_BINDING_HEADROOM``)
cannot absorb a new collected item, so this module defines no ``test_*`` function. Its
entry ``iter620_exclude_paths_helper`` is HOSTED by
``tests/test_iter225_behavior.py::test_b01_repeated_flag_means_the_union_of_both_collectors``
(``run --collector``: the sibling perception filter). It is not hosted by any of the
pre-existing ``--exclude-path`` modules, because Behavior 9 forbids editing those.
"""

from __future__ import annotations

import inspect
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from proactive_loop import cli
from proactive_loop.cli import main

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "examples" / "scripted_responses.json"
CLI_SRC = REPO / "src" / "proactive_loop" / "cli.py"
VENDOR = "vendor/*"
ANNOUNCE_RE = re.compile(r"^perception excluded (\d+) of (\d+) signals by path: (.*)$")


def _workspace(root: Path) -> Path:
    ws = root / "ws"
    (ws / "vendor").mkdir(parents=True)
    (ws / "src").mkdir(parents=True)
    (ws / "vendor" / "x.py").write_text("# TODO: drop me\nx = 1\n", encoding="utf-8")
    (ws / "vendor" / "z.py").write_text("# FIXME: drop me too\nz = 3\n", encoding="utf-8")
    (ws / "src" / "y.py").write_text("# TODO: keep me\ny = 2\n", encoding="utf-8")
    stamp = time.time() - 3600  # mtime rule: never depend on checkout time
    for p in [ws, *ws.rglob("*")]:
        os.utime(p, (stamp, stamp))
    return ws


def _main(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    rc = main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _offline(verb: str, ws: Path, state: Path) -> list[str]:
    return [
        verb, "--workspace", str(ws), "--state-dir", str(state),
        "--provider", "scripted", "--scripted-responses", str(SCRIPT),
    ]


def _paths(doc_path: Path) -> list[str | None]:
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    return [s.get("path") for s in doc["signals"]]


def _keys(doc_path: Path) -> Counter[tuple[str, str, str | None]]:
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    return Counter((s["source"], s["kind"], s.get("path")) for s in doc["signals"])


def _vendored(path: str | None) -> bool:
    return path is not None and path.startswith("vendor/")


def _live_snapshot(ws: Path) -> Any:
    return cli._collect(ws) if hasattr(cli, "_collect") else None


def _b1_signature() -> None:
    helper = getattr(cli, "_exclude_paths", None)
    assert callable(helper), "B1 proactive_loop.cli._exclude_paths must exist and be callable"
    sig = inspect.signature(helper)
    assert list(sig.parameters) == ["snapshot", "globs"], f"B1 signature: {sig}"
    hints = {name: str(p.annotation) for name, p in sig.parameters.items()}
    assert "WorkspaceSnapshot" in hints["snapshot"], f"B1 snapshot annotation: {hints}"
    assert "list[str]" in hints["globs"] and "None" in hints["globs"], f"B1 globs annotation: {hints}"
    assert "WorkspaceSnapshot" in str(sig.return_annotation), f"B1 return: {sig.return_annotation}"


def _snapshot_with_pathless(ws: Path) -> Any:
    snap = _live_snapshot(ws)
    assert snap is not None and isinstance(snap, cli.WorkspaceSnapshot), "B3 needs a live snapshot"
    assert snap.signals, "B3 the fixture workspace must perceive signals (vacuity guard)"
    template = snap.signals[0]
    pathless = template.model_copy(update={"path": None})
    todo_line = template.model_copy(update={"path": "pkg/a.py:12"})
    assert pathless.path is None and todo_line.path == "pkg/a.py:12"
    return snap.model_copy(update={"signals": [*snap.signals, pathless, todo_line]})


def _b2_b3_b4_helper_contract(ws: Path) -> None:
    from proactive_loop.cli import _exclude_paths, _path_excluded

    snap = _snapshot_with_pathless(ws)
    assert _exclude_paths(snap, None) is snap, "B2 globs=None must return the SAME object"
    assert _exclude_paths(snap, []) is snap, "B2 globs=[] must return the SAME object"

    before = list(snap.signals)
    for globs in ([VENDOR], ["*"], ["pkg/*"], [VENDOR, "src/*"]):
        out = _exclude_paths(snap, globs)
        want = [s for s in snap.signals if not _path_excluded(s.path, globs)]
        assert out.signals == want, f"B3 {globs!r}: signals differ from the reference filter"
        assert out.root == snap.root, f"B3 {globs!r}: root changed"
        assert out.collected_at == snap.collected_at, f"B3 {globs!r}: collected_at changed"
        assert list(snap.signals) == before, f"B3 {globs!r}: the input snapshot was mutated"
        assert any(s.path is None for s in out.signals), (
            f"B3 {globs!r}: a path-less signal must survive"
        )
    star = _exclude_paths(snap, ["*"])
    assert [s.path for s in star.signals] == [None], (
        f"B3 '*' must keep ONLY the path-less signal; kept {[s.path for s in star.signals]}"
    )
    vend = _exclude_paths(snap, [VENDOR])
    assert len(vend.signals) < len(snap.signals), "B3 vendor/* must drop something (vacuity)"
    assert not any(_vendored(s.path) for s in vend.signals), "B3 vendor/* signal leaked"

    pkg = _exclude_paths(snap, ["pkg/*"])
    assert "pkg/a.py:12" not in [s.path for s in pkg.signals], (
        "B4 a PATH:LINE path 'pkg/a.py:12' must be excluded by 'pkg/*'"
    )
    assert "pkg/a.py:12" in [s.path for s in vend.signals], "B4 control: kept under vendor/*"


def _b5_single_site() -> None:
    text = CLI_SRC.read_text(encoding="utf-8")
    assert text.count("_path_excluded(s.path, args.exclude_path)") == 0, (
        "B5 the hand-copied call text must be gone from cli.py (it occurred 3 times)"
    )
    assert "_path_excluded(" in inspect.getsource(cli._exclude_paths), "B5 helper must delegate"
    for name in ("_cmd_scan", "_cmd_run"):
        assert "_exclude_paths(" in inspect.getsource(getattr(cli, name)), f"B5 {name} must call it"
    owners = [
        name for name, obj in vars(cli).items()
        if inspect.isfunction(obj) and "def scan_once" in inspect.getsource(obj)
    ]
    assert owners, "B5 some function in cli must define scan_once (watch's tick)"
    for name in owners:
        src = inspect.getsource(getattr(cli, name))
        assert "_exclude_paths(" in src, f"B5 {name} (scan_once owner) must call the helper"
        assert 'model_copy(update={"signals"' not in src, f"B5 {name} still rebuilds by hand"


def _b6_scan(ws: Path, tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    full, cut = tmp / "full.json", tmp / "cut.json"
    rc, out_full, err = _main([*_offline("scan", ws, tmp / "s6a"), "--snapshot", str(full)], capsys)
    assert rc == 0, f"B6 unfiltered scan must exit 0; stderr={err!r}"
    rc, out_cut, err = _main(
        [*_offline("scan", ws, tmp / "s6b"), "--snapshot", str(cut), "--exclude-path", VENDOR],
        capsys,
    )
    assert rc == 0, f"B6 scan --exclude-path must exit 0; stderr={err!r}"
    assert any(_vendored(p) for p in _paths(full)), "B6 vacuity: unfiltered scan saw no vendor/"
    assert not any(_vendored(p) for p in _paths(cut)), f"B6 vendor/ leaked: {_paths(cut)}"
    assert any(p is not None and p.startswith("src/y.py") for p in _paths(cut)), "B6 lost src/y.py"
    want = Counter({k: n for k, n in _keys(full).items() if not _vendored(k[2])})
    assert _keys(cut) == want, f"B6 filtered set != unfiltered minus vendor/: {_keys(cut)} vs {want}"


def _b7_run(ws: Path, tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    full = tmp / "run_full.json"
    rc, out, err = _main(
        [*_offline("run", ws, tmp / "s7a"), "--dry-run", "--snapshot", str(full)], capsys
    )
    assert rc == 0, f"B7 bare run --dry-run must exit 0; stderr={err!r}"
    assert not [ln for ln in out.splitlines() if ln.startswith("perception excluded")], (
        "B7 no announce line without --exclude-path"
    )
    paths = _paths(full)
    rc, out, err = _main(
        [*_offline("run", ws, tmp / "s7b"), "--dry-run",
         "--exclude-path", VENDOR, "--exclude-path", VENDOR],
        capsys,
    )
    assert rc == 0, f"B7 run --exclude-path must exit 0; stderr={err!r}"
    lines = [m for ln in out.splitlines() if (m := ANNOUNCE_RE.match(ln))]
    assert len(lines) == 1, f"B7 expected exactly one announce line; stdout={out[:600]!r}"
    dropped, total, globs = int(lines[0][1]), int(lines[0][2]), lines[0][3]
    assert globs == VENDOR, f"B7 duplicate globs must be deduped in the announce: {globs!r}"
    assert dropped == sum(map(_vendored, paths)) and dropped > 0, f"B7 X={dropped} vs {paths}"
    assert total == len(paths), f"B7 Y={total} must equal the collected total {len(paths)}"


def _b8_watch(
    ws: Path, tmp: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[list[str | None]] = []
    original = cli.GoalSynthesizer.synthesize

    def recorder(self: Any, *args: Any, **kwargs: Any) -> Any:
        for value in [*args, *kwargs.values()]:
            if hasattr(value, "signals"):
                seen.append([s.path for s in value.signals])
                break
        return original(self, *args, **kwargs)

    with monkeypatch.context() as mp:
        mp.setattr(cli.GoalSynthesizer, "synthesize", recorder)
        rc, out, err = _main(
            [*_offline("watch", ws, tmp / "s8"), "--interval", "0", "--max-scans", "1",
             "--exclude-path", VENDOR],
            capsys,
        )
    assert rc == 0, f"B8 watch --exclude-path must exit 0; stderr={err!r}"
    assert len(seen) == 1 and seen[0], f"B8 expected one non-empty tick, got {seen!r}"
    assert not any(_vendored(p) for p in seen[0]), f"B8 tick leaked vendor/: {seen[0]}"
    assert any(p is not None and p.startswith("src/y.py") for p in seen[0]), "B8 lost src/y.py"
    assert "=== scan 1 ===" in out, f"B8 tick header missing: {out[:300]!r}"


def iter620_exclude_paths_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Hosted entry (zero collected items): Behaviors 1-8 of iteration 620."""
    root = tmp_path / "iter620"
    ws = _workspace(root)
    _b1_signature()
    _b2_b3_b4_helper_contract(ws)
    _b5_single_site()
    _b6_scan(ws, root, capsys)
    _b7_run(ws, root, capsys)
    _b8_watch(ws, root, monkeypatch, capsys)


def test_iter620_exclude_paths_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter620_exclude_paths_helper(tmp_path, monkeypatch, capsys)
