"""Black-box oracle for foundry iter 619 (factory iter 353): ``pla signals --from-snapshot
FILE`` replays the signals recorded in a ``scan --snapshot`` / ``signals --json``
document instead of running any collector (pm.md iter 619, Expected Behaviors 1-12).

MODULE NAME derived from the repo, never from the state-dir counter: the highest tracked
``tests/test_iterNN_behavior.py`` was 352, +1 = 353, and
``git cat-file -e HEAD:tests/test_iter353_behavior.py`` FAILED before a byte was written.

ISOLATION CONTRACT (honored): written from pm.md, README.md, ROADMAP.md, tests/ and the
CLI's own ``--help``/output only -- no file under ``src/`` was read, no engineer or
reviewer notes, no ``git diff``.

The module collects NO item: the suite sits on test_iter263's binding
``MIN_BINDING_HEADROOM`` wall, so every arm is a private ``_bN_*`` helper driven by
``iter619_signals_from_snapshot``, hosted by test_iter138's ``test_b07`` (the
``signals --baseline`` empty-document test, the snapshot-document reader this flag
siblings). Every S document is WRITTEN BY HAND into ``tmp_path`` (no fixture mtimes,
no ambient state); E is an EMPTY directory, so any signal in the output can only have
come from the replayed document. In process (``cli.main`` + ``capsys``), offline.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from proactive_loop.cli import build_parser, main

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
SIX = ("source", "kind", "summary", "detail", "path", "weight")

ENTRIES: list[dict[str, object]] = [
    {"source": "license", "kind": "license", "summary": "no license file",
     "detail": "", "path": ".", "weight": 0.7},
    {"source": "recent_files", "kind": "recent_file", "summary": "Recently modified: a.md",
     "detail": "", "path": "a.md", "weight": 1.0},
    {"source": "todos", "kind": "todo", "summary": "TODO: replayed alpha",
     "detail": "", "path": "docs/a.md:3", "weight": 0.9},
    {"source": "todos", "kind": "todo", "summary": "TODO: replayed beta",
     "detail": "ctx", "path": "src/b.py:7", "weight": 0.4},
]
RECORDED_ROOT = "/recorded/at/time/T"


def _call(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    capsys.readouterr()
    try:
        rc = main(argv)
    except SystemExit as exc:  # argparse usage errors
        rc = exc.code if isinstance(exc.code, int) else 2
    out, err = capsys.readouterr()
    return int(rc or 0), out, err


def _key(entry: dict[str, object]) -> str:
    return json.dumps({k: entry[k] for k in SIX}, sort_keys=True)


def _write(path: Path, doc: object) -> str:
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


def _err_lines(err: str) -> list[str]:
    return [ln for ln in err.splitlines() if ln.strip()]


def _sig(e: Path, s: str, capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, str, str]:
    return _call(["signals", "--workspace", str(e), "--from-snapshot", s, *extra], capsys)


# --- B1 / B2 -------------------------------------------------------------------------
def _b1_json_replay(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> list[dict]:
    rc, out, err = _sig(e, s, capsys, "--json")
    assert rc == 0, err
    doc = json.loads(out)
    assert set(doc) == {"workspace_root", "signals"}
    assert doc["workspace_root"] == RECORDED_ROOT
    assert sorted(_key(x) for x in doc["signals"]) == sorted(_key(x) for x in ENTRIES)
    for entry in doc["signals"]:
        assert set(entry) == set(SIX)
    # Order is the renderer's, not document order: a reversed copy replays identically.
    rev = _write(e.parent / "reversed.json",
                 {"workspace_root": RECORDED_ROOT, "signals": list(reversed(ENTRIES))})
    rc2, out2, _ = _sig(e, rev, capsys, "--json")
    assert rc2 == 0 and json.loads(out2)["signals"] == doc["signals"]
    return doc["signals"]


def _b2_root_fallback(e: Path, tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name, doc in (
        ("noroot.json", {"signals": ENTRIES}),
        ("introot.json", {"workspace_root": 7, "signals": ENTRIES}),
    ):
        rc, out, err = _sig(e, _write(tmp / name, doc), capsys, "--json")
        assert rc == 0, (name, err)
        assert json.loads(out)["workspace_root"] == str(e), name


# --- B3 ------------------------------------------------------------------------------
def _b3_round_trip(tmp: Path, e: Path, capsys: pytest.CaptureFixture[str]) -> None:
    w = tmp / "W"
    (w / "sub").mkdir(parents=True)
    (w / "a.md").write_text("# TODO: round trip a\n", encoding="utf-8")
    (w / "sub" / "b.py").write_text("x = 1  # TODO: round trip b\n", encoding="utf-8")
    rc, out, err = _call(["signals", "--workspace", str(w), "--json"], capsys)
    assert rc == 0, err
    live = json.loads(out)
    assert live["signals"], "non-vacuity: the live walk must perceive something"
    s = tmp / "rt.json"
    s.write_text(out, encoding="utf-8")
    rc2, out2, err2 = _sig(e, str(s), capsys, "--json")
    assert rc2 == 0, err2
    replay = json.loads(out2)
    assert replay["signals"] == live["signals"]
    assert replay["workspace_root"] == live["workspace_root"]


# --- B4 ------------------------------------------------------------------------------
def _b4_human_view(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    rc, out, err = _sig(e, s, capsys)
    assert rc == 0, err
    assert not out.lstrip().startswith("{")
    for entry in ENTRIES:
        assert str(entry["summary"]) in out


# --- B5 ------------------------------------------------------------------------------
def _b5_filters(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    def sigs(*extra: str) -> list[dict]:
        rc, out, err = _sig(e, s, capsys, "--json", *extra)
        assert rc == 0, (extra, err)
        return json.loads(out)["signals"]

    assert {x["kind"] for x in sigs("--kind", "todo")} == {"todo"}
    assert len(sigs("--kind", "todo")) == 2
    heavy = sigs("--min-weight", "0.8")
    assert sorted(x["summary"] for x in heavy) == ["Recently modified: a.md", "TODO: replayed alpha"]
    kept = sigs("--exclude-path", "*.md")
    assert {x["summary"] for x in kept} == {"no license file", "TODO: replayed beta"}
    # AND-composition: todo AND weight >= 0.5 keeps only alpha, whose docs/ path is excluded.
    assert [x["summary"] for x in sigs("--kind", "todo", "--min-weight", "0.5")] == [
        "TODO: replayed alpha"
    ]
    assert sigs("--kind", "todo", "--min-weight", "0.5", "--exclude-path", "docs") == []
    assert sigs("--baseline", s) == []
    partial = _write(e.parent / "partial.json", {"signals": ENTRIES[:2]})
    assert sorted(_key(x) for x in sigs("--baseline", partial)) == sorted(
        _key(x) for x in ENTRIES[2:]
    )
    rc, out, err = _sig(e, s, capsys, "--summary", "--json")
    assert rc == 0, err
    summ = json.loads(out)
    assert summ["total"] == len(ENTRIES) == sum(summ["summary"].values())
    assert summ["summary"] == {"license": 1, "recent_file": 1, "todo": 2}


# --- B6 / B7 -------------------------------------------------------------------------
def _b6_gates(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    k = len(ENTRIES)
    _, bare, _ = _sig(e, s, capsys)
    rc, out, err = _sig(e, s, capsys, "--fail-over", "0")
    assert rc == 5 and out == bare
    assert _err_lines(err) == [f"gate: fail-over tripped -- count={k} budget=0"]
    rc, out, err = _sig(e, s, capsys, "--fail-over", str(k))
    assert rc == 0 and out == bare and _err_lines(err) == []
    rc, out, err = _sig(e, s, capsys, "--fail-on-kind", "todo")
    assert rc == 5 and out == bare
    assert any(ln.startswith("gate: fail-on-kind tripped -- todo=2") for ln in _err_lines(err)), err
    rc, out, err = _sig(e, s, capsys, "--fail-on-kind", "secret_file")
    assert rc == 0 and out == bare, err
    _, jbare, _ = _sig(e, s, capsys, "--json")
    rc, jout, _ = _sig(e, s, capsys, "--json", "--fail-over", "0")
    assert rc == 5 and jout == jbare


def _b7_no_degraded_guard(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    # Every gate-able kind armed at once on a replay: only 0 or 5, never the exit-1
    # degraded-collector guard (no collector runs, so none can degrade).
    for kind in ("todo", "secret_file", "merge_conflict", "syntax_error", "license"):
        rc, _, err = _sig(e, s, capsys, "--fail-on-kind", kind)
        assert rc in (0, 5), (kind, rc, err)
        assert not any(ln.startswith("error: ") for ln in _err_lines(err)), err


# --- B8 / B9 / B10 / B11 -------------------------------------------------------------
def _refused(rc: int, out: str, err: str, *needles: str) -> None:
    assert rc == 2, (rc, err)
    assert out == ""
    lines = _err_lines(err)
    errs = [ln for ln in lines if ln.startswith("error: ")]
    assert len(errs) == 1, lines
    for n in needles:
        assert n in errs[0], (n, errs[0])
    assert "Traceback" not in err


def _b8_b9_refusals(e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    _refused(*_sig(e, s, capsys, "--collector", "todos"), "--from-snapshot", "--collector")
    _refused(*_sig(e, s, capsys, "--timings"), "--from-snapshot", "--timings")
    _refused(*_sig(e, s, capsys, "--json", "--timings"), "--from-snapshot", "--timings")


def _b10_malformed(e: Path, tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad_dir = tmp / "bad"
    bad_dir.mkdir()
    missing_key = dict(ENTRIES[0])
    del missing_key["detail"]
    bad_weight = dict(ENTRIES[0], weight="not-a-number")
    notjson = bad_dir / "notjson.json"
    notjson.write_text("{this is not json", encoding="utf-8")
    cases = {
        "missing": str(bad_dir / "does-not-exist.json"),
        "not_json": str(notjson),
        "non_object": _write(bad_dir / "list.json", [ENTRIES[0]]),
        "no_signals": _write(bad_dir / "nosig.json", {"workspace_root": "x", "summary": {}}),
        "missing_key": _write(bad_dir / "mk.json", {"signals": [missing_key]}),
        "bad_weight": _write(bad_dir / "bw.json", {"signals": [bad_weight]}),
    }
    for name, path in cases.items():
        rc, out, err = _sig(e, path, capsys, "--json")
        try:
            _refused(rc, out, err, "from-snapshot")
        except AssertionError as exc:
            raise AssertionError(f"case {name}: {exc}") from exc


def _b11_precedence(tmp: Path, e: Path, s: str, capsys: pytest.CaptureFixture[str]) -> None:
    ghost = str(tmp / "no-such-workspace")
    for extra in ((), ("--timings",), ("--collector", "todos")):
        rc, out, err = _call(
            ["signals", "--workspace", ghost, "--from-snapshot", s, *extra], capsys
        )
        assert rc == 2 and out == ""
        assert _err_lines(err) == [f"error: workspace not found: {ghost}"], (extra, err)
    # A missing --from-snapshot also loses to the workspace front door.
    rc, _, err = _call(
        ["signals", "--workspace", ghost, "--from-snapshot", str(tmp / "nope.json")], capsys
    )
    assert rc == 2 and _err_lines(err) == [f"error: workspace not found: {ghost}"]
    rc, out, err = _sig(e, s, capsys, "--kind", "todo", "--fail-on-kind", "license")
    assert rc == 2 and out == "", err


# --- B12 -----------------------------------------------------------------------------
def _b12_docs_and_default(e: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sub = build_parser()._subparsers._group_actions[0].choices["signals"]  # type: ignore[union-attr]
    act = next(a for a in sub._actions if "--from-snapshot" in a.option_strings)
    assert act.default is None and act.dest == "from_snapshot" and act.metavar == "FILE"
    rc, out, _ = _call(["signals", "--help"], capsys)
    assert rc == 0
    assert "--from-snapshot FILE" in out[out.index("options:"):]
    # Default absent: the empty workspace still walks live (its root is E, not recorded).
    rc, out, err = _call(["signals", "--workspace", str(e), "--json"], capsys)
    assert rc == 0, err
    assert json.loads(out)["workspace_root"] == str(e)
    text = README.read_text(encoding="utf-8")
    below = text[text.index("PORTFOLIO INTRO"):]
    row = next(ln for ln in below.splitlines() if ln.startswith("| `signals` |"))
    assert "--from-snapshot FILE" in row


def iter619_signals_from_snapshot(
    tmp: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp.mkdir(parents=True, exist_ok=True)
    e = tmp / "E"
    e.mkdir()
    monkeypatch.delenv("PLA_STATE_DIR", raising=False)
    s = _write(tmp / "S.json", {"workspace_root": RECORDED_ROOT, "signals": ENTRIES})
    _b1_json_replay(e, s, capsys)
    _b2_root_fallback(e, tmp, capsys)
    _b3_round_trip(tmp, e, capsys)
    _b4_human_view(e, s, capsys)
    _b5_filters(e, s, capsys)
    _b6_gates(e, s, capsys)
    _b7_no_degraded_guard(e, s, capsys)
    _b8_b9_refusals(e, s, capsys)
    _b10_malformed(e, tmp, capsys)
    _b11_precedence(tmp, e, s, capsys)
    _b12_docs_and_default(e, capsys)
    assert list(e.iterdir()) == [], "a replay must never write into --workspace"


def test_iter619_signals_from_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Own collected item (un-hosted in foundry iter 623), so a regression is reported
    under THIS behavior's name instead of an unrelated host test's."""
    iter619_signals_from_snapshot(tmp_path / "iter619", monkeypatch, capsys)
