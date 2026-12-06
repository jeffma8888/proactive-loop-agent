"""Sandboxed tool registry: the ACT phase's only door to the filesystem.

WHY a hard sandbox: the loop hands model-proposed tool calls straight to these
handlers, so any write MUST be confined to a dedicated artifacts directory and
path-traversal / absolute paths MUST be refused. WHY errors are returned rather
than raised: the loop feeds each observation back to the model so it can
recover -- a raised exception would abort an otherwise-recoverable run. Hence
every failure (including an unknown tool) becomes an ``"error: ..."`` string.
"""

from __future__ import annotations

import difflib
import fnmatch
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from proactive_loop.collectors.filesystem import _SKIP_DIRS, _is_hidden
from proactive_loop.models import ensure_dir

# Cap on hits returned by search_files / find_files: keep observations bounded
# so a broad query or glob on a large workspace cannot flood the model's
# context window.
_SEARCH_MAX_HITS = 50

# Cap on the chars of ONE hit's line text rendered by search_files. WHY: the
# 50-hit cap bounds the hit COUNT, not bytes -- one hit on a 1.2 MB minified
# line made a 1.2 MB observation, rewritten into checkpoint.json on every save
# while CHECK forwards only 4,000 chars. A hit is a pointer; read_lines pages
# the context, so a 200-char window around the first match loses nothing.
_SEARCH_MAX_LINE_CHARS = 200

# Cap on lines EMITTED by diff_files: a diff is an aggregate observation over
# TWO files, so -- like search_files' hit stream (_SEARCH_MAX_HITS), NOT like
# head_file/tail_file's caller-chosen window of ONE file -- it is bounded by a
# FIXED module constant, never a caller argument. This keeps diff_files' arg
# surface exactly (path_a, path_b) and stops a runaway diff on two large,
# wholly-different files from flooding the model's context window.
_DIFF_MAX_LINES = 200

# The canonical, ORDERED registry of sandbox tool names -- the SINGLE source of
# truth for four things that must never disagree: (1) execute()'s dispatch
# allowlist, (2) the unknown-tool observation's 'available tools:' list, (3) the
# public ToolRegistry.tool_names() accessor, and (4) the 'pla tools' catalog
# (whose key set a test drift-guards against this tuple). Each name maps by a
# STRICT convention to its handler method _<name> (e.g. 'write_file' ->
# self._write_file), so execute() derives dispatch from this one list rather than
# a parallel handler dict that could silently drift out of step: a tool can never
# be advertised without a handler, nor dispatched without being listed.
# WHY a plain membership gate in front of getattr (never a bare
# getattr(self, tool)): only a name PRESENT in this allowlist is resolved, so a
# caller can never reach a private helper (_reject_unsafe, _within) or a public
# method (execute, artifacts) by passing its name as a 'tool' -- the sandbox's
# explicit-allowlist discipline (iter-08) applied to dispatch.
# Ordered to match the create/update/read/discover/mutate story the tools were
# grown in (iters 13-45); tool_names() callers compare as a set, but this is also
# the byte-stable order of the unknown-tool message.
_TOOL_NAMES: tuple[str, ...] = (
    "write_file",
    "read_file",
    "list_files",
    "search_files",
    "append_file",
    "find_files",
    "stat_file",
    "head_file",
    "remove_file",
    "move_file",
    "tail_file",
    "diff_files",
    "replace_in_file",
    "read_lines",
)


def _clip_hit_line(line: str, query: str) -> str:
    """Clip one search_files hit to ``_SEARCH_MAX_LINE_CHARS``, keeping the match visible.

    WHY a centred window rather than a plain prefix: the match can sit at
    column 150,000 of a minified bundle, and a prefix would hide the very text
    that made the line a hit. Short lines pass through byte-identical, and the
    ``...`` markers tell the model which sides were cut. The start is clamped
    into ``[0, len(line) - cap]``, so a match near either end still yields a
    full-width window, and so does a ``.lower()`` that changes string length.
    """
    cap = _SEARCH_MAX_LINE_CHARS
    if len(line) <= cap:
        return line
    match = line.lower().find(query.lower())
    start = max(0, min(match - max(0, (cap - len(query)) // 2), len(line) - cap))
    head = "..." if start > 0 else ""
    tail = "..." if start + cap < len(line) else ""
    return f"{head}{line[start:start + cap]}{tail}"


class ToolRegistry:
    """Dispatch model tool calls to sandboxed, side-effect-bounded handlers.

    Writes are confined to *artifacts_dir*; reads may come from the read-only
    *workspace_root* or from *artifacts_dir*. Nothing escapes those two roots.
    """

    def __init__(self, workspace_root: Path, artifacts_dir: Path) -> None:
        self.workspace_root = Path(workspace_root)
        self.artifacts_dir = Path(artifacts_dir)
        # The sandbox must exist before the first write; creating it up front
        # also means read_file/list_files never trip over a missing dir.
        ensure_dir(self.artifacts_dir)
        # Relpaths under artifacts_dir written this run, in first-write order.
        self._artifacts: list[str] = []

    def execute(self, tool: str, args: dict[str, Any]) -> str:
        """Run *tool* with *args* and return an observation string.

        Never raises: an unknown tool or a rejected/failed operation becomes an
        ``"error: ..."`` observation the loop can relay back to the model.
        """
        # Dispatch is gated by the _TOOL_NAMES allowlist (the single source of
        # truth): only a name in that tuple resolves -- to its _<name> handler by
        # the strict naming convention -- so a tool can never be dispatched that
        # tool_names() does not advertise, and the membership gate keeps a caller
        # from reaching a private helper or a public method by name. An unknown
        # tool degrades to the SAME 'available tools:' observation as before,
        # built from _TOOL_NAMES so the list can never drift from what dispatches.
        if tool not in _TOOL_NAMES:
            return (
                f"error: unknown tool {tool!r}; "
                "available tools: " + ", ".join(_TOOL_NAMES)
            )
        # Annotated because `getattr` returns Any, which otherwise leaks straight
        # out of this `-> str` function. The annotation is an assertion the
        # allowlist above makes safe: every name in _TOOL_NAMES resolves to a
        # `_<name>(self, args: dict) -> str` handler, so a `str` return is
        # guaranteed for anything that gets past the membership gate.
        handler: Callable[..., str] = getattr(self, f"_{tool}")
        try:
            return handler(args or {})
        except Exception as exc:  # never let a tool fault abort the loop
            return f"error: tool {tool!r} failed: {exc}"

    def artifacts(self) -> list[str]:
        """Return the relpaths (under artifacts_dir) written so far."""
        return list(self._artifacts)

    def adopt_existing_artifacts(self) -> None:
        """Track every regular file already under artifacts_dir, in sorted order.

        A resumed run gets a FRESH registry, so without this its ``artifacts()``
        lists only the files written in the resuming process -- a ``done`` no-op
        would report ``[]`` for a run whose files are on disk (and counted by
        ``pla runs``). Sorted POSIX relpaths keep the order deterministic; any
        later write in this process still de-duplicates by membership.
        """
        found = sorted(
            p.relative_to(self.artifacts_dir).as_posix()
            for p in self.artifacts_dir.rglob("*")
            if p.is_file()
        )
        for rel in found:
            self._record_artifact(rel)

    def _record_artifact(self, rel: str) -> None:
        """Track *rel* once, first-seen order: ONE owner of the no-duplicates rule."""
        if rel not in self._artifacts:
            self._artifacts.append(rel)

    @staticmethod
    def tool_names() -> tuple[str, ...]:
        """Return the canonical registered tool names, in dispatch order.

        The SINGLE source of truth for the tool-name set (the module-level
        _TOOL_NAMES): execute() dispatches ONLY these names (each to its _<name>
        handler) and refuses every other, and the 'pla tools' catalog's key set
        is drift-guarded against this tuple by a test -- so a tool added to the
        registry without a catalog entry (or vice versa) turns the guard RED.

        WHY a staticmethod (no self): the tool surface is STATIC -- it does not
        depend on a workspace_root / artifacts_dir -- so callers can ask for it on
        the class (ToolRegistry.tool_names()) without constructing a registry, as
        well as on any instance. Returns the shared immutable tuple, so a caller
        cannot mutate the registry's advertised contract.
        """
        return _TOOL_NAMES

    # --- tool handlers --------------------------------------------------

    def _write_file(self, args: dict[str, Any]) -> str:
        """Write *content* to *path* under artifacts_dir; refuse escapes."""
        path = str(args.get("path", ""))
        content = str(args.get("content", ""))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        target = self._resolve_write_target(path, verb="write")
        if isinstance(target, str):
            return target
        ensure_dir(target.parent)
        target.write_text(content)
        rel = str(target.relative_to(self.artifacts_dir))
        self._record_artifact(rel)
        return f"wrote {len(content)} chars to artifacts/{rel}"

    def _append_file(self, args: dict[str, Any]) -> str:
        """Append *content* to *path* under artifacts_dir; refuse escapes.

        WHY a distinct append primitive: ``write_file`` overwrites, so growing
        an artifact across PLAN->ACT->CHECK steps otherwise forces a
        read-then-rewrite of the whole file through the prompt -- burning
        context tokens and inviting clobber/truncation bugs. Append opens the
        target in ``"a"`` mode so an existing artifact is *extended*, and
        creates the file (and parents) when absent, mirroring ``write_file``'s
        exact sandbox guards (``_reject_unsafe`` + resolved ``_within``) so it
        can never escape the artifacts dir.
        """
        path = str(args.get("path", ""))
        content = str(args.get("content", ""))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        target = self._resolve_write_target(path, verb="write")
        if isinstance(target, str):
            return target
        ensure_dir(target.parent)
        # Append mode ("a"), never write_text, so an existing artifact is
        # extended rather than clobbered.
        with target.open("a") as f:
            f.write(content)
        rel = str(target.relative_to(self.artifacts_dir))
        self._record_artifact(rel)
        return f"appended {len(content)} chars to artifacts/{rel}"

    def _remove_file(self, args: dict[str, Any]) -> str:
        """Delete a file under artifacts_dir ONLY; refuse escapes/dirs/missing.

        WHY a destructive verb: ``write_file``/``append_file`` complete
        create/update but the sandbox could never REMOVE a file, so a
        multi-iteration goal that scaffolds the wrong artifact had no clean
        recourse -- ``write_file(path, "")`` merely leaves a stale 0-byte file.
        ``remove_file`` closes the write-side CRUD gap (create/update/read/
        DELETE) and is the mutation mirror of how the read side was completed
        across iters 13/21/26/29.

        Guard order is load-bearing for a destructive op and mirrors
        ``write_file``: ``_reject_unsafe`` (empty/``..``/absolute) FIRST, then
        the *resolved* ``_within`` gate BEFORE any ``unlink`` (so a symlink
        escaping the sandbox can never delete through the link), then existence
        and directory checks. It resolves ONLY against ``artifacts_dir`` -- it
        never touches the read-only ``workspace_root`` -- so a workspace-only
        path degrades to ``no such artifact`` rather than a deletion. Dropping
        the relpath from the tracked ``artifacts()`` list is conditional on
        membership, so an untracked on-disk artifact is still removable without
        raising. Never raises: every failure is an ``"error: ..."`` observation.
        """
        path = str(args.get("path", ""))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        target = self._resolve_write_target(path, verb="remove")
        if isinstance(target, str):
            return target
        if not target.exists():
            return f"error: no such artifact: {path!r}"
        if target.is_dir():
            return f"error: refusing to remove a directory: {path!r}"
        target.unlink()
        rel = str(target.relative_to(self.artifacts_dir))
        # Conditional on membership: an untracked on-disk artifact (written
        # directly, not via write_file) is still removable without a KeyError.
        if rel in self._artifacts:
            self._artifacts.remove(rel)
        return f"removed artifacts/{rel}"

    def _move_file(self, args: dict[str, Any]) -> str:
        """Atomically relocate/rename ONE file under artifacts_dir; refuse
        escapes, directories, a missing src, and any existing dst.

        WHY a dedicated move verb: ``write_file``/``append_file``/``read_file``/
        ``remove_file`` gave the sandbox create/update/read/DELETE, but a goal
        that scaffolds an artifact under the wrong name still had NO clean
        relocate -- only ``read_file`` -> ``write_file(new)`` -> ``remove_file(old)``
        (three calls, non-atomic, doubling the byte payload back through the
        model, and leaving a window where both copies exist). ``move_file``
        closes that gap with a single atomic rename, completing the write-side
        mutation family create/update/read/**move**/delete.

        Guard order is load-bearing for a mutation and mirrors ``remove_file``:
        ``_reject_unsafe`` (empty/``..``/absolute) on BOTH ``src`` and ``dst``
        FIRST (src before dst), then the *resolved* ``_within`` gate on src and
        on dst BEFORE any disk write -- so a symlink escaping the sandbox on
        EITHER side can never move a file out of, or write one through the link
        into, an external location. Only after both paths are proven in-sandbox
        do the state checks run: src must exist, src must not be a directory
        (single files only), and dst must NOT already exist (never a silent
        clobber). It resolves ONLY against ``artifacts_dir`` -- never the
        read-only ``workspace_root`` -- so a workspace-only src degrades to
        ``no such artifact``. Missing ``dst`` parent dirs are created, the move
        is ``os.replace`` (atomic rename), and the tracked ``artifacts()`` list
        is updated: the src relpath is dropped IF tracked (conditional on
        membership, so an untracked on-disk src still moves without a KeyError)
        and the dst relpath is appended if absent. Never raises: every failure
        is an ``"error: ..."`` observation the loop can relay back to the model.
        """
        src = str(args.get("src", ""))
        dst = str(args.get("dst", ""))
        # _reject_unsafe on src BEFORE dst (shared empty/``..``/absolute message,
        # src checked first) -- purely textual, so a ``..``/absolute src never
        # reaches path resolution.
        rejection = self._reject_unsafe(src)
        if rejection is not None:
            return rejection
        rejection = self._reject_unsafe(dst)
        if rejection is not None:
            return rejection
        # src's containment gate resolves and refuses BEFORE dst's, preserving
        # the order the two open-coded gates had: a move whose BOTH sides escape
        # names src. The dst gate still fires here, before ensure_dir/os.replace,
        # so a symlink dst can never write a file THROUGH the link outside the
        # sandbox. Both rejects above already ran, on src then dst.
        src_target = self._resolve_write_target(src, verb="move")
        if isinstance(src_target, str):
            return src_target
        dst_target = self._resolve_write_target(dst, verb="move")
        if isinstance(dst_target, str):
            return dst_target
        if not src_target.exists():
            return f"error: no such artifact: {src!r}"
        if src_target.is_dir():
            return f"error: refusing to move a directory: {src!r}"
        # No silent clobber: an existing dst is refused (this also covers a
        # src == dst move, which resolves to the same existing path).
        if dst_target.exists():
            return f"error: destination already exists: {dst!r}"
        ensure_dir(dst_target.parent)
        os.replace(src_target, dst_target)
        src_rel = str(src_target.relative_to(self.artifacts_dir))
        dst_rel = str(dst_target.relative_to(self.artifacts_dir))
        # Drop src FIRST, IF tracked (an untracked on-disk src still moves
        # cleanly), THEN record dst -- so a move never leaves the old name
        # behind and dst lands once, at the end of the list.
        if src_rel in self._artifacts:
            self._artifacts.remove(src_rel)
        self._record_artifact(dst_rel)
        return f"moved artifacts/{src_rel} -> artifacts/{dst_rel}"

    def _read_file(self, args: dict[str, Any]) -> str:
        """Read *path* from artifacts_dir or the read-only workspace_root."""
        path = str(args.get("path", ""))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        text = self._read_rooted_text(path)
        if text is None:
            return f"error: file not found under artifacts or workspace: {path!r}"
        return text

    def _read_rooted_text(self, path: str) -> str | None:
        """Return the text of *path* under the sandbox's READ roots, or ``None``.

        The ONE file-read root resolver shared by read_file, read_lines,
        head_file/tail_file (via ``_peek_file``) and both sides of diff_files:
        ``artifacts_dir`` FIRST, then ``workspace_root``, so freshly written
        artifacts shadow the original workspace copy and every reader sees the
        SAME copy. Only an existing regular file whose RESOLVED location stays
        inside the root it was joined under is read, so a symlink escaping both
        roots fails ``_within`` and yields ``None`` -- callers turn that into
        their not-found observation, exactly as for a missing path or a
        directory. The containment check is the read side's symlink guard,
        which is why it lives here once instead of hand-copied per tool (the
        twin of ``_resolve_dir_root`` and ``_resolve_write_target``).

        ``read_text()`` (NOT ``read_bytes``) so every reader shares one decode
        and universal-newline handling. Its exceptions are deliberately NOT
        caught: an undecodable file must surface through ``execute()``'s
        never-raise wrapper as ``error: tool '<name>' failed: ...``, not be
        misreported as "not found". Callers MUST have run ``_reject_unsafe``
        first; this half assumes *path* is non-empty and textually safe.
        """
        for root in (self.artifacts_dir, self.workspace_root):
            candidate = root / path
            if self._within(candidate, root) and candidate.is_file():
                return candidate.read_text()
        return None

    def _head_file(self, args: dict[str, Any]) -> str:
        """Return the first *max_lines* lines of *path* -- a bounded top-of-file
        peek so a goal can judge relevance BEFORE committing context to a full
        ``read_file``.

        WHY this tool exists: ``read_file`` is the sandbox's ONLY unbounded
        reader -- it pulls the WHOLE file into a single observation, so on a
        large log / config / source file it floods the model's context budget in
        one ACT step. ``stat_file`` (iter-26) can *measure* that hazard ("how
        big?") but cannot READ a window. ``head_file`` fills exactly that gap: a
        cheap, bounded peek at the top of a file, completing the sandbox's
        bounded-observation family as find / list / grep / describe / PEEK /
        read.

        Resolution precedence is ``artifacts_dir`` FIRST then ``workspace_root``
        -- IDENTICAL to ``read_file`` / ``stat_file`` -- so ``head_file(x)`` and
        ``read_file(x)`` always read the SAME copy. For a file with ``<=
        max_lines`` lines the return is BYTE-IDENTICAL to ``read_file`` (no
        trailer); for a longer file it is the first *max_lines* lines with their
        original terminators preserved, followed by a single trailer line
        ``... (showing first {max_lines} of {total} lines)`` -- emitted ONLY when
        the file is actually truncated (``total > max_lines``).

        ``max_lines`` defaults to 40 and accepts an int or an integer-valued
        string; a non-positive or non-integer value is rejected (nothing read).
        Path-safety errors (empty / traversal / absolute) are reported BEFORE
        ``max_lines`` validation, mirroring the check order the other tools use.

        Read-only by construction: it reads but never writes, so ``artifacts()``
        is unaffected. Never raises -- an unsafe / empty / bad-arg / missing path
        degrades to an ``"error: ..."`` observation, and an undecodable (binary)
        file surfaces as an ``"error:"`` via ``execute()``'s never-raise wrapper
        (mirroring ``read_file``'s decode behavior).
        """
        path = str(args.get("path", ""))
        # Tool-specific empty/missing-path error BEFORE _reject_unsafe (which
        # would emit the generic "empty path" message), mirroring stat_file.
        if not path:
            return "error: head_file requires a non-empty 'path'"
        # Path-safety (traversal/absolute) is validated BEFORE max_lines so an
        # unsafe path is still reported even alongside a bad max_lines. BOTH
        # guards stay HERE rather than moving into the shared peek helper -- see
        # its docstring for why the shared seam starts only after them.
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        return self._peek_file(
            path,
            args,
            tool="head_file",
            # The one head-specific line: the truncation SHAPE. total > max_lines
            # means the last kept line is NOT the file's final line, so it always
            # carries a terminator -> the trailer begins on a fresh line.
            render=lambda kept, limit, total: (
                f"{''.join(kept[:limit])}... (showing first {limit} of {total} lines)"
            ),
        )

    def _tail_file(self, args: dict[str, Any]) -> str:
        """Return the last *max_lines* lines of *path* -- a bounded
        bottom-of-file peek, the mirror of ``head_file`` (iter-29).

        WHY this tool exists: the sandbox could peek the TOP of a file
        (``head_file``) and MEASURE its size (``stat_file``, iter-26), but the
        content a loop most often needs sits at the BOTTOM -- the block just
        ``append_file``d (iter-17), the tail of a log where errors surface, the
        final records of a generated artifact. ``read_file`` (the sandbox only
        unbounded reader) can reach it but floods the model context in one ACT
        step, and ``head_file`` peeks the wrong end. ``tail_file`` fills that
        gap and completes the bounded-observation family find / list / grep /
        describe / PEEK-top(head) / PEEK-bottom(tail) / read.

        It is the exact BEHAVIORAL mirror of ``head_file`` and, since iter-296,
        no longer a hand-copy of it: SAME guards and SAME precedence
        (tool-specific empty-path error, then ``_reject_unsafe`` for
        traversal/absolute BEFORE ``max_lines`` validation, then the
        ``artifacts_dir``-FIRST / ``workspace_root``-second ``_within``
        resolution -- so ``tail_file(x)`` reads the SAME copy as
        ``read_file``/``head_file``/``stat_file``), because both handlers now
        delegate that whole half to ONE shared private peek helper. For a file
        with ``<= max_lines`` lines the return is BYTE-IDENTICAL to ``read_file``
        (no trailer). The ONLY deliberate difference from ``head_file`` is the
        truncation shape: the trailer is a LEADING line so the actual tail
        lines sit LAST, closest to the model next reasoning step -- the exact
        opposite of the TRAILING note ``head_file`` emits.

        ``max_lines`` defaults to 40 and accepts an int or an integer-valued
        string; a non-positive or non-integer value is rejected (nothing
        read). Read-only by construction: it reads but never writes, so
        ``artifacts()`` is unaffected. Never raises -- an unsafe / empty /
        bad-arg / missing path degrades to an ``"error: ..."`` observation, and
        an undecodable (binary) file surfaces as an ``"error:"`` via the
        never-raise wrapper in ``execute()``.
        """
        path = str(args.get("path", ""))
        # Tool-specific empty/missing-path error BEFORE _reject_unsafe (which
        # would emit the generic "empty path" message), mirroring head_file.
        if not path:
            return "error: tail_file requires a non-empty 'path'"
        # Path-safety (traversal/absolute) is validated BEFORE max_lines so an
        # unsafe path is still reported even alongside a bad max_lines. BOTH
        # guards stay HERE rather than moving into the shared peek helper -- see
        # its docstring for why the shared seam starts only after them.
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        return self._peek_file(
            path,
            args,
            tool="tail_file",
            # The one tail-specific line: the truncation SHAPE. A LEADING trailer
            # (the opposite of head_file's trailing note) so the actual tail lines
            # sit last -- closest to the model's next step. The trailer line always
            # ends in "\n"; the final line keeps its own terminator (or stays
            # unterminated when the file had no trailing newline).
            render=lambda kept, limit, total: (
                f"... (showing last {limit} of {total} lines)\n{''.join(kept[-limit:])}"
            ),
        )

    def _read_lines(self, args: dict[str, Any]) -> str:
        """Return the 1-based INCLUSIVE line range ``[start, end]`` of *path* --
        a FREE-anchor interior window, the fourth and final reader anchor that
        completes the sandbox reader family as full (``read_file``) / top
        (``head_file``) / bottom (``tail_file``) / WINDOW (``read_lines``).

        WHY this tool exists: ``search_files`` emits 1-based line numbers
        (``rel:lineno: line``), yet NO tool could read BY line number --
        ``read_file`` pulls the WHOLE file (floods the model context, the exact
        hazard ``head_file``/``stat_file`` were built to avoid), ``head_file``
        peeks the TOP, ``tail_file`` the BOTTOM. To read the context AROUND a
        grep hit at line 250 a dispatched loop had no bounded option;
        ``read_lines(path, 240, 260)`` is precisely that window -- the "grep ->
        read the hit's context" completion of the discovery workflow, and the
        ONLY reader that consumes ``search_files``' emitted line numbers.

        Unlike ``head_file``/``tail_file`` (FIXED-anchor peeks that emit a
        truncation TRAILER), ``read_lines`` is a FREE-anchor slice with NO
        trailer and NO decoration: the return is a pure, byte-clean window
        ``"".join(text.splitlines(keepends=True)[start - 1:end])`` that
        round-trips the file's own line terminators verbatim (no added or
        stripped newline). That trailer-free purity is the load-bearing
        distinction from ``head``/``tail``.

        Resolution precedence is ``artifacts_dir`` FIRST then ``workspace_root``
        -- IDENTICAL to ``read_file``/``head_file``/``tail_file``/``stat_file``
        -- so ``read_lines(x)`` reads the SAME copy ``read_file(x)`` does.

        ``start`` and ``end`` are 1-based inclusive positive integers (an int or
        an integer-valued string, mirroring ``head_file``'s ``max_lines``);
        ``start`` is validated BEFORE ``end`` for a deterministic error order.
        A ``start`` past EOF (``start > total``) is an error and nothing is read,
        so the caller learns the file is shorter than the requested window start;
        an ``end`` beyond EOF is leniently CLAMPED like a Python slice (lines
        ``start..last``, no error, no trailer).

        Check order (path safety FIRST, mirroring ``head_file``/``tail_file``):
        empty path -> ``_reject_unsafe`` (traversal/absolute) -> ``start``
        positive-int -> ``end`` positive-int -> ``start <= end`` -> file
        resolution -> ``start > total`` -> slice.

        Read-only by construction (reads but never writes, so ``artifacts()`` is
        unaffected). Never raises -- an unsafe/empty/bad-arg/missing path
        degrades to an ``"error: ..."`` observation, and an undecodable (binary)
        file surfaces as an ``"error:"`` via ``execute()``'s never-raise wrapper
        (mirroring ``read_file``'s decode behavior).
        """
        path = str(args.get("path", ""))
        # Tool-specific empty/missing-path error BEFORE _reject_unsafe (mirroring
        # head_file/tail_file), and path-safety BEFORE numeric validation so an
        # unsafe path is still reported even alongside a bad start/end.
        if not path:
            return "error: read_lines requires a non-empty 'path'"
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        # start THEN end (deterministic ordering): each must be a positive
        # integer (int or integer-valued string); a bool/float/None/non-numeric
        # string is rejected and NOTHING is read.
        start = self._coerce_positive_int(args.get("start"))
        if start is None:
            return "error: read_lines 'start' must be a positive integer"
        end = self._coerce_positive_int(args.get("end"))
        if end is None:
            return "error: read_lines 'end' must be a positive integer"
        # Reject an inverted range BEFORE touching disk (no reverse ranges).
        if start > end:
            return (
                f"error: read_lines 'start' ({start}) must be <= 'end' ({end})"
            )
        text = self._read_rooted_text(path)
        if text is None:
            return f"error: file not found under artifacts or workspace: {path!r}"
        # splitlines(keepends=True) preserves each line's terminator and
        # round-trips exactly ("".join(lines) == text).
        lines = text.splitlines(keepends=True)
        total = len(lines)
        # start past EOF is an error (unlike the lenient end-clamp) so the
        # caller learns the file is shorter than the window start.
        if start > total:
            return (
                f"error: read_lines 'start' ({start}) is past end of "
                f"file ({total} lines): {path!r}"
            )
        # 1-based inclusive [start, end] -> 0-based slice [start-1:end]; end is
        # leniently clamped by the slice (end > total yields lines start..last),
        # matching Python slice semantics -- NO trailer.
        return "".join(lines[start - 1 : end])

    def _list_files(self, args: dict[str, Any]) -> str:
        """List entries of *path* (default '.') in workspace_root or artifacts_dir."""
        path = str(args.get("path", "."))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        resolved = self._resolve_dir_root(path)
        if resolved is None:
            return f"error: directory not found: {path!r}"
        names = sorted(p.name for p in resolved[0].iterdir())
        return "\n".join(names) if names else "(empty)"

    def _resolve_dir_root(self, path: str) -> tuple[Path, Path] | None:
        """Return ``(directory, root)`` for *path*, or ``None`` when not found.

        The ONE sandbox directory resolver shared by list_files, search_files
        and find_files: workspace_root FIRST, then artifacts_dir, and only the
        first root under which *path* is an existing directory wins (no
        cross-root merging). The directory is returned together with the root
        it was found under so callers' escape guard ``_within(full, root)``
        narrows both from ONE Optional -- no invisible "assigned in the same
        loop iteration" coupling between two separate Optionals. A security
        guard must be self-evidently correct to reader and checker, which is
        why it exists here exactly once rather than hand-copied per tool.
        """
        for root in (self.workspace_root, self.artifacts_dir):
            candidate = root / path
            if self._within(candidate, root) and candidate.is_dir():
                return (candidate, root)
        return None

    def _search_files(self, args: dict[str, Any]) -> str:
        """Grep-like, read-only substring search over a sandbox directory.

        WHY this tool exists: without it the ACT phase can only ``read_file`` a
        path it already knows -- on a real workspace the dispatched agent is
        blind. ``search_files`` lets the loop *discover* where content lives
        before reading it, which is what makes a goal executable against an
        unfamiliar repo rather than only against pre-known paths.

        Read-only by construction: it walks and reads but never writes, so
        ``artifacts()`` is unaffected. Never raises -- every failure (empty
        query, unsafe/missing path, binary file) degrades to an observation
        string the loop can relay back to the model.
        """
        query = str(args.get("query", ""))
        if not query:
            return "error: search_files requires a non-empty 'query'"
        path = str(args.get("path", "."))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection

        # Resolve against workspace_root FIRST, then artifacts_dir -- the same
        # precedence as _list_files: search is directory-oriented and the
        # primary discovery target is the read-only workspace. Only the first
        # root under which *path* is an existing directory is searched (no
        # cross-root merging, mirroring list_files).
        resolved = self._resolve_dir_root(path)  # (search_root, base_root)
        if resolved is None:
            return f"error: directory not found: {path!r}"
        search_root, base_root = resolved

        query_lower = query.lower()
        hits: list[tuple[str, int, str]] = []
        # followlinks=False so os.walk never descends INTO a symlinked dir;
        # symlinked *files* still surface in filenames and are guarded below.
        for dirpath, dirnames, filenames in os.walk(search_root, followlinks=False):
            # Prune noise/hidden dirs in place (shared skip set from the
            # filesystem collector, per the iter-09 private-import lesson) and
            # sort so descent order is deterministic.
            dirnames[:] = sorted(
                d for d in dirnames
                if not _is_hidden(d) and d not in _SKIP_DIRS
            )
            for fname in sorted(filenames):
                if _is_hidden(fname):
                    continue
                full = Path(dirpath) / fname
                # Escape guard: a symlinked file resolving outside the sandbox
                # root must never be read (blocks symlink-based exfiltration).
                if not self._within(full, base_root):
                    continue
                try:
                    text = full.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    # Binary/unreadable: skip silently, keep searching.
                    continue
                relpath = full.relative_to(search_root).as_posix()
                for lineno, line in enumerate(text.splitlines(), start=1):
                    if query_lower in line.lower():
                        hits.append((relpath, lineno, line))

        if not hits:
            return f"(no matches for {query!r})"
        # os.walk emits a directory's own files BEFORE descending into its
        # subdirectories, so raw walk order is not strict relpath order. Sort
        # the collected hits to honor the pinned contract: (relpath ascending,
        # then line number ascending), byte-stable across repeat calls.
        hits.sort(key=lambda h: (h[0], h[1]))
        truncated = len(hits) > _SEARCH_MAX_HITS
        lines = [
            f"{rel}:{lineno}: {_clip_hit_line(line, query)}"
            for rel, lineno, line in hits[:_SEARCH_MAX_HITS]
        ]
        if truncated:
            lines.append(f"... (truncated at {_SEARCH_MAX_HITS} matches)")
        return "\n".join(lines)

    def _find_files(self, args: dict[str, Any]) -> str:
        """Recursive basename-glob file discovery over a sandbox directory.

        WHY this tool exists: ``search_files`` greps file *content* and
        ``read_file`` needs a path you already know, so neither can answer the
        first question a goal asks against an unfamiliar repo -- "where is the
        ``Makefile``?", "find every ``test_*.py``", "is there a ``pyproject.toml``
        anywhere here?". A file's *name* rarely appears inside another file, and
        an empty or name-only-relevant file has no greppable content at all, so
        content search cannot fill this gap. ``find_files`` walks the tree and
        matches each file's *basename* against a shell glob (``*``/``?``/``[seq]``),
        completing the discovery triad (list one dir / grep content / find by name).

        Read-only by construction: it lists names but never writes and never
        reads file *content* (matching is on the name only), so ``artifacts()``
        is unaffected and it can never fault on a binary/undecodable file. Never
        raises -- every failure (empty pattern, unsafe/missing path) degrades to
        an observation string the loop can relay back to the model.

        Determinism: matching case-folds BOTH operands and uses
        ``fnmatch.fnmatchcase`` (NOT ``fnmatch.fnmatch``, which normalizes case
        via ``os.path.normcase`` and is therefore OS-dependent), so results do
        not depend on the host filesystem's native case sensitivity. The pattern
        matches the basename ONLY -- a pattern containing ``/`` can never match a
        bare filename and so yields the no-match sentinel (documented boundary).
        """
        pattern = str(args.get("pattern", ""))
        if not pattern:
            return "error: find_files requires a non-empty 'pattern'"
        path = str(args.get("path", "."))
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection

        # Resolve against workspace_root FIRST, then artifacts_dir -- identical
        # precedence to _list_files/_search_files. Only the first root under
        # which *path* is an existing directory is walked (no cross-root merge).
        resolved = self._resolve_dir_root(path)  # (search_root, base_root)
        if resolved is None:
            return f"error: directory not found: {path!r}"
        search_root, base_root = resolved

        pattern_lower = pattern.lower()
        relpaths: list[str] = []
        # followlinks=False so os.walk never descends INTO a symlinked dir;
        # symlinked *files* still surface in filenames and are guarded below.
        for dirpath, dirnames, filenames in os.walk(search_root, followlinks=False):
            # Prune noise/hidden dirs in place (shared skip set from the
            # filesystem collector) and sort so descent order is deterministic.
            dirnames[:] = sorted(
                d for d in dirnames
                if not _is_hidden(d) and d not in _SKIP_DIRS
            )
            for fname in filenames:
                if _is_hidden(fname):
                    continue
                # Case-fold both sides then fnmatchcase (see docstring) so
                # case-insensitivity is deterministic on every platform. Match
                # the basename only -- the documented boundary.
                if not fnmatch.fnmatchcase(fname.lower(), pattern_lower):
                    continue
                full = Path(dirpath) / fname
                # Escape guard: a symlinked file resolving outside the sandbox
                # root must never be listed (blocks symlink-based name leaks).
                if not self._within(full, base_root):
                    continue
                relpaths.append(full.relative_to(search_root).as_posix())

        if not relpaths:
            return f"(no files matching {pattern!r})"
        # os.walk emits a directory's own files BEFORE descending, so raw walk
        # order is not strict relpath order. Sort to honor the pinned contract
        # (relpath ascending), byte-stable across repeat calls.
        relpaths.sort()
        truncated = len(relpaths) > _SEARCH_MAX_HITS
        lines = relpaths[:_SEARCH_MAX_HITS]
        if truncated:
            lines.append(f"... (truncated at {_SEARCH_MAX_HITS} matches)")
        return "\n".join(lines)

    def _stat_file(self, args: dict[str, Any]) -> str:
        """Describe ONE path in a single bounded line -- the read-only triage
        primitive that lets a goal decide whether a path is worth a full read.

        WHY this tool exists: the loop's only ways to learn about a *specific*
        path are ``read_file`` (which pulls the WHOLE file into one observation
        -- the single unbounded reader, so it can flood the model's context) or
        ``list_files`` (a directory listing only). Neither answers the cheap
        triage question "what IS this path, and how big?" before committing the
        context budget to reading it. ``stat_file`` returns a single bounded
        line -- for a file its type / byte size / line count / extension, for a
        directory its type / direct-entry count -- completing the discovery
        family as find / list / grep / DESCRIBE / read.

        Read-only by construction: it stats and (for a file) reads bytes to
        count lines but never writes, so ``artifacts()`` is unaffected.
        Deterministic: it reports NO mtime / timestamp / permission field, and
        the line count is a *byte-level* ``splitlines()`` that never decodes --
        so it can never fault on a binary file and is OS-independent. Never
        raises -- every failure (empty path, unsafe path, missing path) degrades
        to an ``"error: ..."`` observation the loop can relay back to the model.

        Root precedence is ``artifacts_dir`` FIRST, then ``workspace_root`` --
        IDENTICAL to ``read_file`` (and deliberately the OPPOSITE of
        ``list_files``/``search_files``/``find_files``), so ``stat_file(x)`` and
        ``read_file(x)`` always resolve the SAME copy and the reported
        bytes/lines match what ``read_file`` returns.
        """
        path = str(args.get("path", ""))
        # Tool-specific empty/missing-path error BEFORE _reject_unsafe (which
        # would emit the generic "empty path" message), mirroring how
        # search_files/find_files check their required arg first.
        if not path:
            return "error: stat_file requires a non-empty 'path'"
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        # Echo the input path back, normalized to POSIX "/" separators.
        relpath = Path(path).as_posix()
        # Precedence: artifacts_dir FIRST, then workspace_root (see docstring).
        # Only the first root under which the resolved path is within-root AND
        # exists is described; a symlink escaping both roots fails _within and
        # so is never described (falls through to "no such path").
        for root in (self.artifacts_dir, self.workspace_root):
            candidate = root / path
            if not self._within(candidate, root):
                continue
            if candidate.is_file():
                data = candidate.read_bytes()
                suffix = Path(path).suffix
                ext = suffix if suffix else "(none)"
                # Byte-level splitlines(): never decodes, so a binary file
                # cannot fault the count and the result is OS-independent.
                return (
                    f"{relpath}  type=file  bytes={len(data)}  "
                    f"lines={len(data.splitlines())}  ext={ext}"
                )
            if candidate.is_dir():
                # Direct children only (files + subdirs, INCLUDING hidden
                # entries and skip-dirs), non-recursive -- mirrors list_files'
                # unfiltered listing.
                entries = len(list(candidate.iterdir()))
                return f"{relpath}  type=dir  entries={entries}"
        return f"error: no such path: {path!r}"

    def _diff_files(self, args: dict[str, Any]) -> str:
        """Return a bounded unified diff of two sandbox files -- the read-only
        COMPARE primitive that lets a goal verify WHAT CHANGED between two files.

        WHY this tool exists: the sandbox has a rich READ family -- ``read_file``
        / ``head_file`` / ``tail_file`` / ``stat_file`` / ``list_files`` /
        ``find_files`` / ``search_files`` -- but a dispatched goal had NO way to
        observe the difference BETWEEN two files, which is exactly the question
        the loop's CHECK step asks: did an edit do what it intended? Its only
        recourse was to pull BOTH whole files into the model context and eyeball
        the delta -- expensive on large files and error-prone. ``diff_files``
        gives the loop a precise, bounded, deterministic observation of exactly
        the changed lines, completing the read family as read / peek-top(head) /
        peek-bottom(tail) / describe(stat) / list / find / grep / COMPARE.

        Read-only by construction: it reads two files but never writes, so
        ``artifacts()`` is unaffected. Resolution precedence is ``artifacts_dir``
        FIRST then ``workspace_root`` on BOTH paths -- IDENTICAL to ``read_file``
        / ``head_file`` / ``stat_file`` -- so a fresh artifact can be diffed
        against a workspace reference/template and ``diff_files(x, x)`` reads the
        SAME copy ``read_file(x)`` reads. It reuses the shared ``_reject_unsafe``
        guard verbatim on each path -- so an empty path yields the generic
        ``error: empty path is not allowed`` (mirroring ``read_file``, NOT a
        tool-specific message) -- and ``path_a`` is FULLY resolved (safety THEN
        its not-found check) BEFORE ``path_b`` even begins validation, so the
        error order is deterministic: ``path_a``'s error wins when BOTH are bad.
        A symlink escaping both roots fails the resolved ``_within`` gate and is
        never read (falls through to "not found"). Never raises -- an unsafe /
        empty / missing path degrades to an ``"error: ..."`` observation, and an
        undecodable (binary) file surfaces as an ``"error:"`` via ``execute()``'s
        never-raise wrapper (mirroring ``read_file``'s decode behavior).

        Byte-identical inputs (including the same path passed twice) yield the
        single line ``files are identical: {path_a} == {path_b}`` -- never an
        empty string, since ``unified_diff`` emits nothing for identical inputs.
        Differing inputs yield a standard ``difflib`` unified diff labeled with
        the caller-supplied relative paths verbatim (``--- {path_a}`` /
        ``+++ {path_b}``, default ``lineterm="\n"``), bounded to the first
        ``_DIFF_MAX_LINES`` (200) lines followed by a fresh-line trailer
        ``... (diff truncated at 200 lines)`` when the full diff exceeds the cap
        (no trailer at or under the cap).
        """
        path_a = str(args.get("path_a", ""))
        path_b = str(args.get("path_b", ""))

        # path_a is fully resolved -- safety guard THEN existence/read -- BEFORE
        # path_b even begins validation, so the error order is deterministic:
        # path_a's error wins when BOTH paths are bad (D6). Each path mirrors
        # read_file's guard shape verbatim: the shared _reject_unsafe (so an
        # empty path yields the generic "empty path is not allowed", NOT a
        # tool-specific message), then _read_rooted_text (so diff_files(x, x)
        # reads the SAME copy read_file(x) reads).
        rejection = self._reject_unsafe(path_a)
        if rejection is not None:
            return rejection
        content_a = self._read_rooted_text(path_a)
        if content_a is None:
            return f"error: file not found under artifacts or workspace: {path_a!r}"

        # Only THEN validate + resolve path_b (same guard shape, same precedence).
        rejection = self._reject_unsafe(path_b)
        if rejection is not None:
            return rejection
        content_b = self._read_rooted_text(path_b)
        if content_b is None:
            return f"error: file not found under artifacts or workspace: {path_b!r}"

        # unified_diff over keepends line lists (they round-trip exactly): byte-
        # identical inputs yield an EMPTY diff -> the explicit identical line
        # (D4; never an empty observation). Labels are the caller's relative
        # paths verbatim (D5); lineterm defaults to "\n".
        diff = list(
            difflib.unified_diff(
                content_a.splitlines(keepends=True),
                content_b.splitlines(keepends=True),
                fromfile=path_a,
                tofile=path_b,
            )
        )
        if not diff:
            return f"files are identical: {path_a} == {path_b}"
        # Bound the emitted diff to the first _DIFF_MAX_LINES lines (D3): a
        # runaway diff on two wholly-different large files cannot flood the
        # model context. The trailer begins on its OWN fresh line even when the
        # last kept diff line lacks a terminator (a file with no final newline).
        if len(diff) > _DIFF_MAX_LINES:
            body = "".join(diff[:_DIFF_MAX_LINES])
            if not body.endswith("\n"):
                body += "\n"
            return f"{body}... (diff truncated at {_DIFF_MAX_LINES} lines)"
        return "".join(diff)

    def _replace_in_file(self, args: dict[str, Any]) -> str:
        """Replace every literal occurrence of *old* with *new* in ONE artifact
        -- the surgical in-place EDIT primitive, completing the write-side
        mutation family create (``write_file``) / append (``append_file``) /
        **edit** / move (``move_file``) / delete (``remove_file``).

        WHY a dedicated edit verb: the sandbox could create, extend, move, and
        delete an artifact, but had NO way to change one substring in place. To
        edit a single line a dispatched goal had to ``read_file`` the WHOLE file
        into the model's scarce context, then ``write_file`` the entire file
        back -- two calls plus a full-file context cost for a one-token change.
        ``replace_in_file`` is the standard agent-loop ``str_replace`` verb and
        the natural CHECK-loop partner of ``diff_files`` (iter-61): edit, then
        diff the artifact against a reference to verify WHAT CHANGED. Literal
        substring only (regex / anchored / nth-occurrence matching is out of
        scope); it replaces ALL non-overlapping occurrences deterministically
        (no ambiguous-match failure mode) and reports an accurate count --
        ``str.count(old)``, which matches ``str.replace``'s non-overlapping
        replacement count exactly. An empty ``new`` (or an omitted ``new`` key)
        deletes the matched substring.

        Guard order is load-bearing for a mutation and mirrors ``write_file`` /
        ``move_file``: the shared ``_reject_unsafe`` FIRST (empty/``..``/absolute
        -- so an empty path yields the generic ``error: empty path is not
        allowed``, NOT a tool-specific message), THEN the non-empty-``old`` arg
        check (reported AFTER path-safety), THEN the *resolved* ``_within`` gate
        BEFORE any read/write (so a symlink escaping the sandbox can never edit
        through the link), THEN existence and directory checks, and only THEN the
        substitution. It resolves ONLY against ``artifacts_dir`` -- never the
        read-only ``workspace_root`` (a workspace-only path degrades to ``no such
        artifact`` and is never written through) -- reads with ``read_text`` and
        writes with plain ``write_text`` (mirroring ``write_file``, NOT
        tmp+``os.replace``), and records the edited relpath in ``artifacts()``
        when absent (an on-disk artifact not written this run is added, exactly
        once). Never raises: an unsafe/empty path, empty ``old``, missing target,
        directory, or text-not-found degrades to an ``"error: ..."`` observation,
        and a binary/undecodable file surfaces as an ``"error:"`` via
        ``execute()``'s never-raise wrapper (mirroring ``read_file``).
        """
        path = str(args.get("path", ""))
        old = str(args.get("old", ""))
        new = str(args.get("new", ""))
        # Path-safety FIRST (shared _reject_unsafe: empty/``..``/absolute), so an
        # unsafe path yields the generic write-family message, never a
        # tool-specific one -- mirrors write_file/move_file.
        rejection = self._reject_unsafe(path)
        if rejection is not None:
            return rejection
        # A non-empty ``old`` is required, checked AFTER path-safety: an empty
        # search string has no well-defined substitution (str.replace("") would
        # splice ``new`` between every character), so it is a caller error.
        if not old:
            return "error: replace_in_file 'old' must be non-empty"
        target = self._resolve_write_target(path, verb="edit")
        if isinstance(target, str):
            return target
        if not target.exists():
            return f"error: no such artifact: {path!r}"
        if target.is_dir():
            return f"error: refusing to edit a directory: {path!r}"
        rel = str(target.relative_to(self.artifacts_dir))
        # read_text() may raise on an undecodable (binary) file; the exception
        # propagates to execute()'s never-raise wrapper as an "error:" obs.
        content = target.read_text()
        count = content.count(old)
        if count == 0:
            return f"error: text not found in artifacts/{rel}: {old!r}"
        # Plain write_text (mirroring write_file), NOT tmp+os.replace. str.replace
        # substitutes ALL non-overlapping occurrences; str.count matched that
        # exact count above.
        target.write_text(content.replace(old, new))
        self._record_artifact(rel)
        return f"replaced {count} occurrence(s) in artifacts/{rel}"

    # --- sandbox helpers ------------------------------------------------

    @staticmethod
    def _coerce_positive_int(value: object) -> int | None:
        """Coerce *value* to a strictly-positive int, else return ``None``.

        Accepts a genuine ``int`` or an integer-valued ``str`` (e.g. ``"3"``);
        rejects ``bool`` (an int subclass, but a boolean count is a caller
        error, so ``True``/``False`` are NOT silently treated as ``1``/``0``),
        ``float``, ``None``, non-numeric strings, and every other type. Used to
        validate ``head_file``'s ``max_lines`` (must be a positive integer).
        """
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            n = value
        elif isinstance(value, str):
            try:
                n = int(value)
            except ValueError:
                return None
        else:
            return None
        return n if n > 0 else None

    @staticmethod
    def _reject_unsafe(path: str) -> str | None:
        """Return an error observation for unsafe paths, else None.

        WHY reject textually up front: a '..' segment could climb out of the
        sandbox and an absolute path bypasses the root entirely, so both are
        refused before any resolution -- giving the model a crisp signal.
        """
        if not path:
            return "error: empty path is not allowed"
        if ".." in Path(path).parts:
            return f"error: path traversal ('..') is not allowed: {path!r}"
        if Path(path).is_absolute():
            return f"error: absolute paths are not allowed: {path!r}"
        return None

    @staticmethod
    def _within(target: Path, root: Path) -> bool:
        """True if *target* resolves to a location inside *root*."""
        try:
            target.resolve().relative_to(root.resolve())
            return True
        except ValueError:
            return False

    def _resolve_write_target(self, path: str, *, verb: str) -> Path | str:
        """Return the in-sandbox target for *path*, or a verb-blamed refusal.

        The SECOND half of the write family's two-part path guard, and now its
        ONE definition -- five handlers (six call sites) share it instead of the
        six hand-copies that were six independent chances to get a containment
        check wrong. The FIRST half is the textual ``_reject_unsafe``
        (empty/``..``/absolute), which every caller MUST have already run: this
        half is belt-and-suspenders against SYMLINK tricks, i.e. a path that is
        textually innocent but whose *resolved* location leaves the sandbox. So
        it joins *path* under the artifacts dir, confirms the resolved result is
        still inside, and returns the ``Path`` if it is or an ``"error: ..."``
        observation if it is not. Callers branch on ``isinstance(..., str)``.
        Nothing here touches the disk, so a refusal is TOTAL: the external
        location a symlink points at is never created, modified or deleted.

        WHY the seam is drawn here, with ``_reject_unsafe`` deliberately left
        OUTSIDE: absorbing the textual half would silently REORDER two shipped
        refusal precedences. ``replace_in_file`` reports its empty-``old`` arg
        error BETWEEN its textual reject and this gate, and ``move_file`` runs
        the textual reject on BOTH src and dst before EITHER containment gate
        (so an absolute dst still outranks an escaping src). One fused guard
        cannot express either order, so the split is load-bearing rather than
        stylistic: it is what lets all six sites share one definition with
        byte-identical refusal WORDING *and* refusal ORDER.

        ``verb`` is the blame word the message carries, keyword-only (mirroring
        the shipped ``cli.py::_out_target_guard(out, *, flag=...)``) so every
        caller keeps the message it shipped: ``write`` for ``write_file`` AND
        ``append_file`` (append blames the write FAMILY, not the mode),
        ``remove``, ``move`` for both of ``move_file``'s sides, and ``edit``.
        """
        target = self.artifacts_dir / path
        if not self._within(target, self.artifacts_dir):
            return f"error: refusing to {verb} outside artifacts dir: {path!r}"
        return target

    def _peek_file(
        self,
        path: str,
        args: dict[str, Any],
        *,
        tool: str,
        render: Callable[[list[str], int, int], str],
    ) -> str:
        """Resolve, read and split *path* for a bounded PEEK, or return an
        ``"error: ..."`` observation -- the ONE definition of the half
        ``head_file`` and ``tail_file`` share.

        WHY it exists: those two handlers were hand-copied, 18 of their 20
        effective lines identical, which made the sandbox's bounded reader TWO
        independent chances to get a containment check wrong -- and a future
        security fix two places to remember. This is the READ-side counterpart of
        what ``_resolve_write_target`` did for the write family. It owns
        everything up to and including "how many lines are there?": ``max_lines``
        coercion and its tool-blamed rejection (nothing is read on rejection),
        the rooted read (delegated to ``_read_rooted_text``, so every reader
        sees the SAME copy), the keepends split, the verbatim (untruncated)
        return, and the not-found message.

        WHY the seam is drawn AFTER the guards, with ``_reject_unsafe`` and the
        tool-blamed empty-path error deliberately left in the CALLERS: each
        handler emits its OWN empty-path message BEFORE the textual reject, so a
        helper that swallowed the prologue would have to reproduce that WORDING
        and that ORDER from parameters -- exactly the reasoning that keeps
        ``_reject_unsafe`` outside ``_resolve_write_target`` (see its docstring).
        Callers MUST have run both guards first; this half assumes *path* is
        non-empty and textually safe.

        ``tool`` is the blame word the ``max_lines`` rejection carries
        (keyword-only, mirroring ``_resolve_write_target(..., verb=...)``) so each
        handler keeps the message it shipped. ``render(lines, max_lines, total)``
        is called ONLY when the file is actually truncated and returns the
        truncated observation: it is the single deliberate difference between the
        two tools (trailing note vs LEADING note), which is why it stays at the
        call site, beside the docstring that advertises that shape.
        """
        # max_lines must be a positive integer (int or integer-valued string); a
        # bool, float, None, non-numeric string, or other type is rejected and
        # NOTHING is read on rejection.
        max_lines = self._coerce_positive_int(args.get("max_lines", 40))
        if max_lines is None:
            return f"error: {tool} 'max_lines' must be a positive integer"
        text = self._read_rooted_text(path)
        if text is None:
            return f"error: file not found under artifacts or workspace: {path!r}"
        # splitlines(keepends=True) preserves each line's terminator and
        # round-trips exactly ("".join(lines) == text), so the not-truncated
        # path returns the file verbatim (byte-identical to read_file).
        lines = text.splitlines(keepends=True)
        total = len(lines)
        if total <= max_lines:
            return text
        return render(lines, max_lines, total)
