"""Black-box behavior tests for state-dir iteration 635 (ships as **factory iter
367** by repo module numbering) --- ``WorkingTreeCollector`` now perceives
upstream DRIFT from the ``## `` header of its single
``git status --porcelain --branch`` spawn: a branch BEHIND its upstream (as of
the last fetch) and an upstream that is ``[gone]`` (ROADMAP row #418).

ISOLATION CONTRACT (honored): written strictly from this iteration's spec
(``pm.md`` "Expected Behaviors"), the README, and the existing public test
conventions under ``tests/`` (the ``tests/test_iter137_behavior.py`` spy seam on
the module's ``subprocess.run``). **No file under ``src/`` was read, no engineer
or reviewer note was read, and no ``git diff`` was consulted.**

Item budget: the spec caps this module at TWO test functions with no
parametrize (the README item gauge's ``binding_headroom >= 6`` wall), so each
function soft-collects every failing arm and asserts once at the end, naming
every red arm rather than stopping at the first.

Offline/deterministic: the first test never spawns a process (spied seam,
in-process CLI); the second builds a bare repo and clones it by LOCAL path
(no network) and is skipped when ``git`` is absent.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import types
from pathlib import Path

import pytest

import proactive_loop.collectors.working_tree as working_tree
from proactive_loop.cli import main
from proactive_loop.collectors import WorkingTreeCollector
from proactive_loop.models import ContextSignal

REPO = Path(__file__).resolve().parents[1]

_BEHIND_DETAIL = "upstream commits not yet pulled (HEAD..@{u}, local ref only, no network)"
_GONE_DETAIL = "the branch's remote-tracking ref no longer exists (local ref only, no network)"
_UNPUSHED_DETAIL = "local commits not yet pushed (@{u}..HEAD, local ref only, no network)"
_DESCRIPTION = "Present-state git signals: dirty paths, unpushed commits, and upstream drift."

_SILENT = (
    "## main...origin/main\n",
    "## main\n",
    "## HEAD (no branch)\n",
    "## No commits yet on main\n",
    "## No commits yet on main...origin/main [gone]\n",
    "## main...origin/main [different]\n",
    "## main...origin/main [behind 0]\n",
    "## main...origin/main [behind x]\n",
    "## main...origin/main [behind ]\n",
    "## main [behind 3]\n",
)


def _shape(s: ContextSignal) -> tuple[object, ...]:
    return (s.kind, s.source, s.summary, s.detail, s.path, s.timestamp, s.weight)


def _spy_collect(
    monkeypatch: pytest.MonkeyPatch, root: Path, stdout: str, **kwargs: int
) -> tuple[list[ContextSignal], list[list[str]]]:
    """Collect ``root`` with the module's ``subprocess.run`` replaced by a spy."""
    calls: list[list[str]] = []

    def _fake_run(cmd, *args, **kw):  # noqa: ANN001, ANN002, ANN003
        calls.append([str(x) for x in cmd])
        return types.SimpleNamespace(returncode=0, stdout=stdout)

    with monkeypatch.context() as m:
        m.setattr(working_tree.subprocess, "run", _fake_run)
        signals = WorkingTreeCollector(**kwargs).collect(root)
    assert isinstance(signals, list)
    return signals, calls


def test_behaviors_1_to_6_8_9_drift_signals_offline(tmp_path, monkeypatch):
    """B1-B6 via the spied seam; B8 the published description; B9 the SPEC clause."""
    root = tmp_path / "myrepo"
    (root / ".git").mkdir(parents=True)
    bad: list[str] = []

    def check(label: str, cond: bool, got: object) -> None:
        if not cond:
            bad.append(f"{label}: got {got!r}")

    behind4 = ("working_tree", "working_tree",
               "4 commit(s) behind upstream in myrepo (as of last fetch)",
               _BEHIND_DETAIL, None, None, 0.6)
    gone = ("working_tree", "working_tree",
            "Upstream branch is gone in myrepo (as of last fetch)",
            _GONE_DETAIL, None, None, 0.5)

    cases: list[tuple[str, str, dict[str, int], object]] = [
        # B1
        ("B1 behind 4", "## main...origin/main [behind 4]\n", {}, [behind4]),
        # B2
        ("B2 ahead 2, behind 7", "## main...origin/main [ahead 2, behind 7]\n", {}, [
            ("working_tree", "working_tree",
             "2 unpushed commit(s) in myrepo ahead of upstream",
             _UNPUSHED_DETAIL, None, None, 0.8),
            ("working_tree", "working_tree",
             "7 commit(s) behind upstream in myrepo (as of last fetch)",
             _BEHIND_DETAIL, None, None, 0.6),
        ]),
        # B3
        ("B3 gone", "## main...origin/main [gone]\n", {}, [gone]),
        # B4 positive control: ahead-only is unchanged
        ("B4 ahead 3", "## main...origin/main [ahead 3]\n", {}, None),
        # B5 cap never counts summaries
        ("B5 cap", "## main...origin/main [ahead 1, behind 2]\n M a.py\n M b.py\n M c.py\n",
         {"max_items": 1}, None),
    ]
    cases += [(f"B4 silent {h.strip()!r}", h, {}, []) for h in _SILENT]

    for label, stdout, kwargs, expected in cases:
        try:
            signals, calls = _spy_collect(monkeypatch, root, stdout, **kwargs)
        except Exception as exc:  # pragma: no cover - reported as a red arm
            bad.append(f"{label}: raised {exc!r}")
            continue
        if label == "B4 ahead 3":
            check(label, [s.summary for s in signals]
                  == ["3 unpushed commit(s) in myrepo ahead of upstream"],
                  [s.summary for s in signals])
        elif label == "B5 cap":
            check(label, [(s.summary, s.path is not None) for s in signals] == [
                ("Uncommitted change in myrepo: a.py", True),
                ("1 unpushed commit(s) in myrepo ahead of upstream", False),
                ("2 commit(s) behind upstream in myrepo (as of last fetch)", False),
            ], [(s.summary, s.path) for s in signals])
        else:
            check(label, [_shape(s) for s in signals] == expected,
                  [_shape(s) for s in signals])
        # B6: no git-sourced name leaks; exactly ONE spawn, the status argv.
        for s in signals:
            if s.path is None:
                for text in (s.summary or "", s.detail or ""):
                    for needle in ("origin", "main", "##"):
                        check(f"B6 {label} leak {needle!r}", needle not in text, text)
        check(f"B6 {label} one spawn", calls == [
            ["git", "-C", str(root), "status", "--porcelain", "--branch"]], calls)
        for argv in calls:
            for bad_verb in ("fetch", "ls-remote", "rev-list"):
                check(f"B6 {label} no {bad_verb}", bad_verb not in argv, argv)

    # B8: published description == README collector-table cell, byte-equal.
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        rc = main(["collectors", "--json"])
    check("B8 rc", rc in (0, None), rc)
    published = {c["name"]: c["description"] for c in json.loads(out.getvalue())["collectors"]}
    check("B8 cli description", published.get("working_tree") == _DESCRIPTION,
          published.get("working_tree"))
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    row = f"| `working_tree` | `working_tree` | {_DESCRIPTION} |"
    check("B8 README row", row in readme.splitlines(),
          [ln for ln in readme.splitlines() if ln.startswith("| `working_tree`")])

    # B9: the SPEC clause swap, under the 94,700 B cap.
    spec = (REPO / "SPEC.md").read_bytes()
    spec_text = spec.decode("utf-8")
    check("B9 new clause", "behind commits and a `[gone]` upstream" in spec_text, None)
    check("B9 old clause gone",
          "at most one summary signal counting unpushed" not in spec_text, None)
    check("B9 size", len(spec) <= 94_700, len(spec))

    assert not bad, "red arms:\n" + "\n".join(bad)


def _git_available() -> bool:
    try:
        return subprocess.run(["git", "--version"], capture_output=True, timeout=5).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False


def _env() -> dict[str, str]:
    return {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }


def _git(cwd: Path, *args: str) -> None:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                       env=_env(), timeout=60)
    assert r.returncode == 0, f"setup `git {' '.join(args)}` rc={r.returncode}: {r.stderr!r}"


def _identity(repo: Path) -> None:
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "t@test.com")
    _git(repo, "config", "commit.gpgsign", "false")


def _commit(repo: Path, name: str) -> None:
    (repo / name).write_text(f"{name}\n", encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-m", f"add {name}")


@pytest.mark.skipif(not _git_available(), reason="git is not available on this system")
def test_behavior7_live_behind_then_gone_with_local_bare_remote(tmp_path):
    remote = tmp_path / "remote.git"
    remote.mkdir()
    _git(remote, "init", "--bare", "-b", "main")
    a, b = tmp_path / "a", tmp_path / "b"
    _git(tmp_path, "clone", str(remote), str(a))
    _identity(a)
    _commit(a, "first.txt")
    _git(a, "push", "-u", "origin", "main")
    _git(tmp_path, "clone", str(remote), str(b))
    _identity(b)

    # In sync: no drift signal yet (control).
    pre = [s.summary for s in WorkingTreeCollector().collect(a)]
    assert not any("behind upstream" in s or "is gone" in s for s in pre), pre

    _commit(b, "second.txt")
    _git(b, "push", "origin", "main")
    _git(a, "fetch")
    behind = [s.summary for s in WorkingTreeCollector().collect(a)]
    assert "1 commit(s) behind upstream in a (as of last fetch)" in behind, behind

    _git(a, "checkout", "-b", "feat")
    _git(a, "push", "-u", "origin", "feat")
    _git(b, "push", "origin", "--delete", "feat")
    _git(a, "fetch", "--prune")
    gone = [s.summary for s in WorkingTreeCollector().collect(a)]
    assert "Upstream branch is gone in a (as of last fetch)" in gone, gone
