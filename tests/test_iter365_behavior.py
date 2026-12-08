"""Black-box oracle (foundry iter 633): ``resolves_within`` fast path is a str prefix.

The non-symlink fast path of ``collectors.base.resolves_within`` must answer a
regular file lexically inside ``root`` WITHOUT calling ``Path.resolve`` or
``PurePath.is_relative_to`` (both are counted through a scoped monkeypatch
wrapper that delegates to the original), while every boundary verdict stays
exactly as strict as before: separator-aware sibling refusal, filesystem root,
escaping / in-root / dangling / self-loop links, and a symlinked root spelling
that falls through to full resolution.

The item budget for this iteration is ONE collected test, so all behaviours are
sequential asserts in a single function; each message names its behaviour
number. No timing is asserted (H2); every fixture lives in ``tmp_path``.
"""

from __future__ import annotations

import os
import pathlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from proactive_loop.collectors.base import resolves_within


def _counting(counts: Counter[str], name: str, original: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        counts[name] += 1
        return original(*args, **kwargs)

    return wrapper


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="os.symlink unavailable")
def test_resolves_within_str_prefix_fast_path_keeps_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path.resolve()
    ws = tmp / "ws"
    rw = ws.resolve()
    (rw / "d" / "e").mkdir(parents=True)
    (rw / "a.py").write_text("x = 1\n", encoding="utf-8")
    (rw / "d" / "e" / "f.md").write_text("# f\n", encoding="utf-8")
    (tmp / "wsx").mkdir()
    (tmp / "wsx" / "a.py").write_text("y = 2\n", encoding="utf-8")
    (tmp / "outside").mkdir()
    (tmp / "outside" / "secret.py").write_text("# TODO: secret\n", encoding="utf-8")
    os.symlink(tmp / "outside" / "secret.py", rw / "link.py")
    os.symlink(rw / "a.py", rw / "alias.py")
    os.symlink(rw / "missing.py", rw / "dangling.py")
    os.symlink(rw / "loop.py", rw / "loop.py")
    os.symlink(ws, tmp / "wslink")

    counts: Counter[str] = Counter()
    monkeypatch.setattr(
        pathlib.Path, "resolve", _counting(counts, "resolve", pathlib.Path.resolve)
    )
    monkeypatch.setattr(
        pathlib.PurePath,
        "is_relative_to",
        _counting(counts, "is_relative_to", pathlib.PurePath.is_relative_to),
    )
    monkeypatch.setattr(pathlib.Path, "stat", _counting(counts, "stat", pathlib.Path.stat))

    def call(path: Path, root: Path) -> tuple[bool, Counter[str]]:
        counts.clear()
        result = resolves_within(path, root)
        return result, Counter(counts)

    # B1: regular file directly under root -> True via the fast path.
    ok, c = call(rw / "a.py", rw)
    assert ok is True, "B1: regular in-root file must be within"
    assert c["resolve"] == 0, f"B1: fast path must not call Path.resolve ({c})"
    assert c["is_relative_to"] == 0, f"B1: fast path must not call is_relative_to ({c})"
    assert c["stat"] == 0, f"B11: fast path must add no Path.stat call ({c})"

    # B2: nested regular file -> True via the fast path.
    ok, c = call(rw / "d" / "e" / "f.md", rw)
    assert ok is True, "B2: nested in-root file must be within"
    assert c["resolve"] == 0 and c["is_relative_to"] == 0, f"B2: fast path expected ({c})"

    # B3: root equal to path.
    ok, _ = call(rw, rw)
    assert ok is True, "B3: root itself must be within root"

    # B4: sibling-prefix refusal (ws vs wsx), resolved spellings.
    ok, c = call(tmp / "wsx" / "a.py", tmp / "ws")
    assert ok is False, "B4: sibling dir sharing a name prefix must NOT be within"
    # B10: a fast-path miss goes through the full-resolution branch.
    assert c["resolve"] >= 1, f"B10: a prefix miss must fall through to resolve ({c})"

    # B5: filesystem root as root -> True via the fast path (no '//' prefix).
    ok, c = call(rw / "a.py", Path("/"))
    assert ok is True, "B5: any absolute file is within '/'"
    assert c["resolve"] == 0, f"B5: '/' root must hit the fast path ({c})"

    # B6: escaping file symlink -> False (unchanged).
    ok, _ = call(rw / "link.py", rw)
    assert ok is False, "B6: symlink escaping the workspace must NOT be within"

    # B7: in-root file symlink -> True (unchanged).
    ok, _ = call(rw / "alias.py", rw)
    assert ok is True, "B7: symlink to an in-root file must be within"

    # B8: dangling and self-loop links -> False without raising.
    ok, _ = call(rw / "dangling.py", rw)
    assert ok is False, "B8: dangling symlink must NOT be within"
    ok, _ = call(rw / "loop.py", rw)
    assert ok is False, "B8: self-loop symlink must NOT be within"

    # B9: symlinked root spelling -> prefix miss falls through, still True.
    ok, c = call(rw / "a.py", tmp / "wslink")
    assert ok is True, "B9: link-spelled root must still contain its real files"
    assert c["resolve"] >= 1, f"B10: link-root miss must use full resolution ({c})"

    # B10 (reviewer finding, iter 633): the documented `--workspace .` spelling.
    # Walk paths under Path(".") are bare (`a.py`), and the answer must be correct;
    # an escaping link under the same relative root must still be refused.
    monkeypatch.chdir(rw)
    ok, c = call(Path("a.py"), Path("."))
    assert ok is True, "B10: bare relative file under Path('.') must be within"
    assert c["resolve"] == 0, f"B10: Path('.') root must hit the fast path ({c})"
    ok, _ = call(Path("d") / "e" / "f.md", Path("."))
    assert ok is True, "B10: nested relative file under Path('.') must be within"
    ok, _ = call(Path("link.py"), Path("."))
    assert ok is False, "B10: escaping link under Path('.') must NOT be within"
    ok, _ = call(Path("..") / "wsx" / "a.py", Path("."))
    assert ok is False, "B10: '../' path under Path('.') must NOT be within"
