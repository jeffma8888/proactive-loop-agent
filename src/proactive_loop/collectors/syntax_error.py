"""SyntaxErrorCollector: surface Python files that will not PARSE as L2 signals.

WHY this collector exists: the scout's proactivity ceiling is set entirely by
*what its collectors can perceive* (SPEC sections 1, 4.1). A high-urgency,
zero-ambiguity hazard was invisible to every existing collector -- a ``*.py``
file that is *broken at the parse level* (a stray colon, an unclosed bracket, a
bad indent): code that cannot even be imported, that silently breaks a test run
or a deploy. This is a genuine PERCEPTION HOLE, not a near-copy of an existing
collector, because it introduces a categorically new MECHANISM and SIGNAL CLASS:

  * ``TodoCollector`` / ``MergeConflictCollector`` *grep* for a marker string;
    they never understand the file as code.
  * ``TestPostureCollector`` / ``LargeFileCollector`` count files or bytes.
  * ``SecretFileCollector`` matches by basename.

None of them PARSE. This collector runs the stdlib parser -- ``compile(src, fn,
"exec")`` -- and emits one ``kind="syntax_error"`` signal per file that raises a
``SyntaxError``. A ``SyntaxError`` is DETERMINISTIC and unambiguous (the parser
either accepts the source or it does not), so unlike a regex secret/style scan
this carries ZERO false positives: it stays SILENT on a healthy repo and fires
only on a genuine "this file can't even run" problem -- the same
quiet-until-a-real-problem profile that ``git_state`` / ``merge_conflict`` /
``secret_file`` established.

PARSE-ONLY is the load-bearing SAFETY property. ``compile(..., "exec")`` builds
a code object but NEVER runs the user's code -- no ``exec`` / ``eval`` /
``import`` / subprocess -- so scanning a workspace can never trigger a side
effect from the code being scanned. Critical on a "safe by design" public repo
and on a *dispatched* proactive loop.

NO content leak. The signal carries only the RELATIVE, forward-slashed path plus
the error's 1-based line number (``summary``) and the parser's short diagnostic
message (``detail`` = ``SyntaxError.msg``, e.g. "invalid syntax"). It DELIBERATELY
omits ``SyntaxError.text`` -- the offending source line -- so no file content
ever reaches the slate.

PARSE ONCE PER CONTENT. Parsing is by far the most expensive thing this
product perceives with: measured with the shipped ``pla signals --timings``
instrument at commit ``f3abb5c``, this collector is 190.60 ms of a 359.24 ms
full collect (53.1%), and ~141 ms of that is the ``compile()`` call itself.
That cost is REPEATED work in the vision's long-lived mode -- ``pla watch``
runs a full collect every tick over a tree that mostly did not change -- so the
parse verdict is memoized in a bounded, module-level map keyed on a digest of
the source (see the parse-memo block below). Output is unchanged: the memo
returns exactly what ``compile`` would have returned for that same source
text.

TRUST THE INTERPRETER'S OWN RECORD BEFORE PARSING. Even with the memo, every
one-shot ``pla signals`` / ``pla scan`` / ``pla run`` pays the full read + decode
+ digest + compile for every ``*.py`` it meets: measured at commit ``6051524``,
this collector was 363 of a 666 ms repo-root scan. Most of that work re-proves
what the interpreter already recorded -- a ``__pycache__`` pyc with a PEP 552
TIMESTAMP header (``importlib.util.MAGIC_NUMBER``, flags ``0``, source mtime and
size) that matches the source ``stat`` is exactly what ``import`` trusts as
"this source compiled clean". So ``_check_file`` consults that header (see
``_pyc_says_ok``) and SKIPS such a file without reading it: a trusted file
compiled clean, so it yields no signal either way and the output is
byte-identical; the only change is the work not done.

The interpreter's own pyc (``importlib.util.cache_from_source``, keyed on the
running ``cache_tag``) is checked first. When it does not match, pytest's
assertion-rewritten pyc files (``<stem>.<cache_tag>-pytest-<VER>.pyc`` in
``__pycache__``, where VER is a pytest version string like ``9.1.1``) are probed with the same
16-byte header validation. On a repo with a pytest suite (the product's target
user), this typically covers the majority of ``*.py`` files in the test tree,
dropping the collector from ~310 ms to ~4 ms. Neither pyc flavour is trusted
when hash-based (flags != 0).

REMEMBER A VOUCH ACROSS SCANS. ``pla watch`` re-collects every tick over a
tree that mostly did not change, so each tick re-opened the same pyc files to
re-prove facts that held on the previous one (measured at commit ``0155db5``:
401 probes, about 25% of a warm self-scan). So every source ``stat`` a pyc has
vouched for is remembered, keyed ``(path, st_mtime_ns, st_size, st_ino)``, and
a later collect over that unchanged stat skips the probe. This is the same
trust class as the pyc header, and finer: the header compares whole seconds
and 32-bit sizes, the key nanoseconds, full sizes and the inode. The one
widening: a pyc deleted after it vouched is still honoured while the source
stat is unchanged -- the vouch was a fact about that SOURCE, not the pyc. Only
True verdicts are stored, so an untrusted file is re-probed every tick and a
pyc written between ticks is seen on the next one.

THE ONE EXCEPTION TO "CAN'T EVEN RUN": trusting that header inherits the
interpreter's stale-pyc blind spot. A source edited into a ``SyntaxError``
within the SAME mtime second AND to the SAME byte size as the compile the pyc
records is excused until either changes -- the identical trust ``import``
places in that pyc, so this collector is never LESS sound than the interpreter
that would run the file. Any other mismatch (wrong magic, hash-based flags, a
short or missing pyc, a different mtime or size) falls through to the parse.

Pure stdlib (``pathlib`` / ``hashlib`` / ``struct`` / ``importlib.util`` /
builtin ``compile``, plus the shared pruned traversal from
``collectors/dir_source``) only, so
the runtime stays pydantic-v2-only and fully offline; never raises -> ``[]``. A new
``kind="syntax_error"`` flows into the synthesis prompt automatically because
``synthesizer._build_prompt`` iterates ``snapshot.by_kind()``, so this file plus
the two-line registry wiring is the whole cost -- additive, no version bump
(mirrors iters 09/11/16/20/28/37/42/63/70).
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from stat import S_ISREG

from proactive_loop.collectors.base import (
    BaseCollector,
    _remember_fifo,
    resolves_within,
)
# Only the FILE-level rule is imported now. The DIRECTORY prune moved to
# dir_source, which applies it during the one shared traversal, so a broken file
# buried in node_modules/.venv/a hidden dir is still invisible here without this
# module restating the rule -- mirroring merge_conflict.py / broken_link.py.
from proactive_loop.collectors.filesystem import _is_hidden
from proactive_loop.collectors.large_file import LARGE_FILE_MIN_BYTES
# The MODULES are imported (not their functions) so every collector resolves the
# two shared per-scan providers through ONE patchable attribute each.
from proactive_loop.collectors import dir_source, text_source
from proactive_loop.models import ContextSignal


# ---------------------------------------------------------------------------
# Parse memo: one parse per distinct SOURCE CONTENT, process-wide.
#
# WHY MODULE level and not an instance attribute: ``all_collectors()`` builds a
# FRESH ``SyntaxErrorCollector`` on every call, and ``cli._collect`` calls
# ``all_collectors()`` once per invocation -- so ``pla watch`` constructs a new
# instance every tick. An instance memo would therefore never hit in the ONE
# workload this exists to fix, while still passing any test that reuses a single
# collector object: a fail-silent perf regression that measures as a win. The
# state is process-wide, so it is made INSPECTABLE (``parse_memo_stats``) and
# RESETTABLE (``clear_parse_memo``) rather than hidden.
#
# The memo is a pure speed-up, never a semantic change: a verdict is a pure
# function of the source, so a hit, a miss and an eviction all yield byte-
# identical signals.
# ---------------------------------------------------------------------------

# A file's parse outcome: ``None`` == "parses clean", ``(lineno, msg)`` == the
# 1-based error line plus the parser's short message for a ``SyntaxError``.
_Verdict = tuple[int, str] | None

# Hard cap on retained verdicts, so a scan of an unbounded monorepo cannot grow
# this map without limit. 4096 verdicts, each a ``None`` or a small
# ``(int, str)`` tuple, keep this map well under 1 MB, and 4096 ``*.py`` files
# covers a typical service repo outright. The bound is absolute on purpose: a
# ratio against this checkout's own file count would decay on every commit,
# which is why ``tests/test_source_comment_bounds.py`` forbids it. Past the cap
# the oldest entries are evicted, which costs speed and NEVER correctness. Read
# at call time, so a test may lower it.
PARSE_MEMO_MAX_ENTRIES: int = 4096

# 128 bits of digest. Collisions are the only way this memo could serve a wrong
# verdict, and at 2**-128 per pair that is far below the probability of the
# filesystem handing back wrong bytes; a shorter digest saves nothing measurable.
_DIGEST_SIZE: int = 16

_PARSE_MEMO: dict[bytes, _Verdict] = {}
_PARSE_MEMO_COUNTS: dict[str, int] = {"hits": 0, "misses": 0}

# Per-__pycache__ listing cache: ``(every entry name, valid pytest-rewritten pyc
# names grouped by source stem)``, built by ONE ``iterdir`` per directory. WHY:
# opening a pyc the listing proves absent is a doomed syscall (an interpreter
# pyc under tests/ is usually missing, a pytest one present), and grouping by
# stem replaces a prefix scan of the whole listing per sibling file with a dict
# lookup. An unlistable or missing dir caches as empty, so its siblings never
# retry. Cleared by ``clear_parse_memo`` and at the start of every collect pass,
# so a pyc written between two ``watch`` ticks is seen on the next one.
_PycListing = tuple[frozenset[str], dict[str, list[str]]]
_ITERDIR_CACHE: dict[Path, _PycListing] = {}

# Hard cap on remembered pyc vouches (see the module docstring). Each entry is a
# path string plus three ints, so 4096 entries stay well under 1 MB, and 4096
# ``*.py`` files covers a typical service repo outright. The bound is absolute,
# never a ratio against any checkout's file count. Past the cap the oldest entry
# is evicted (FIFO, like ``_remember_verdict``), which costs a re-probe and
# NEVER correctness. A cap ``<= 0`` stores nothing. Read at call time, so a test
# may lower it.
PYC_VOUCH_MEMO_MAX_ENTRIES: int = 4096

# ``(str(path), st_mtime_ns, st_size, st_ino)`` of every source stat a pyc has
# vouched for. Deliberately NOT cleared per collect (unlike ``_ITERDIR_CACHE``):
# surviving between ``watch`` ticks is its whole point.
_VouchKey = tuple[str, int, int, int]
_PYC_VOUCH_MEMO: dict[_VouchKey, None] = {}
_PYC_VOUCH_COUNTS: dict[str, int] = {"hits": 0}


def clear_parse_memo() -> None:
    """Empty the parse memo and zero its counters.

    WHY this is public on a module that otherwise exposes one collector class: a
    process-wide cache that cannot be reset is hidden global state -- untestable,
    and a liability in the long-lived ``watch`` process it exists to serve. It
    clears IN PLACE rather than rebinding, so any holder of the dict object sees
    the same emptying.
    """
    _PARSE_MEMO.clear()
    _PARSE_MEMO_COUNTS["hits"] = 0
    _PARSE_MEMO_COUNTS["misses"] = 0
    _PYC_TRUST_COUNTS["trusted"] = 0
    _ITERDIR_CACHE.clear()
    _PYC_VOUCH_MEMO.clear()
    _PYC_VOUCH_COUNTS["hits"] = 0


def parse_memo_stats() -> dict[str, int]:
    """Return a fresh snapshot: ``{"hits", "misses", "entries"}``.

    ``hits`` = verdicts served without parsing; ``misses`` = parses performed AND
    recorded; ``entries`` = verdicts currently retained, never above
    ``PARSE_MEMO_MAX_ENTRIES``. A COPY is returned so a caller cannot mutate the
    live counters, and ``entries`` is DERIVED from the map (never tracked
    separately) so it cannot drift from what is actually retained.
    """
    return {
        "hits": _PARSE_MEMO_COUNTS["hits"],
        "misses": _PARSE_MEMO_COUNTS["misses"],
        "entries": len(_PARSE_MEMO),
    }


# ---------------------------------------------------------------------------
# Pyc trust: skip the read + parse when the interpreter's own pyc vouches for
# the source. Process-wide like the memo, and reset by the same
# ``clear_parse_memo`` so one call restores the whole module to a cold state.
# The count lives in its OWN dict rather than as a fourth ``parse_memo_stats``
# key because that dict's exact three-key shape is a published contract.
# ---------------------------------------------------------------------------

# A PEP 552 pyc header: 4-byte magic, 4-byte flags, then for a TIMESTAMP pyc the
# source mtime and size as two little-endian 32-bit words.
_PYC_HEADER_SIZE: int = 16
_PYC_TIMESTAMP_FLAGS: int = 0

_PYC_TRUST_COUNTS: dict[str, int] = {"trusted": 0}


def pyc_trusted_count() -> int:
    """Return how many files this process skipped on a trusted pyc.

    Counts both interpreter pyc hits and pytest assertion-rewritten pyc hits.
    Kept separate from ``parse_memo_stats`` (whose three-key shape is pinned) so
    the speed-up stays INSPECTABLE without changing a published dict. Zeroed by
    ``clear_parse_memo``: a trusted file never touches the memo, so this is the
    only place its work-not-done is visible.
    """
    return _PYC_TRUST_COUNTS["trusted"]


def pyc_vouch_memo_stats() -> dict[str, int]:
    """Return a fresh snapshot: ``{"hits", "entries"}`` of the pyc vouch memo.

    ``hits`` = files skipped on a remembered vouch, without any pyc probe;
    ``entries`` = vouches currently retained, never above
    ``PYC_VOUCH_MEMO_MAX_ENTRIES``. Its own function rather than new
    ``parse_memo_stats`` keys because that dict's three-key shape is a published
    contract. A COPY, with ``entries`` DERIVED from the map so it cannot drift.
    """
    return {"hits": _PYC_VOUCH_COUNTS["hits"], "entries": len(_PYC_VOUCH_MEMO)}


def _remember_vouch(key: _VouchKey) -> None:
    """Retain one pyc vouch under the cap, evicting the OLDEST entries first.

    FIFO eviction, and a cap of ``<= 0`` disabling retention, are
    :func:`~proactive_loop.collectors.base._remember_fifo`'s.
    """
    _remember_fifo(_PYC_VOUCH_MEMO, key, None, PYC_VOUCH_MEMO_MAX_ENTRIES)


def _pyc_says_ok(full: Path, source_mtime: float, source_size: int) -> bool:
    """Return True when *full*'s pyc vouches for the current source.

    First checks the interpreter's own pyc
    (``importlib.util.cache_from_source(full)``), then any pytest
    assertion-rewritten pyc (``<stem>.<cache_tag>-pytest-<NNN>.pyc`` in
    ``__pycache__``, NNN any positive integer). Both are trusted only when
    their 16-byte PEP 552 TIMESTAMP header (magic, flags ``0``, source mtime
    and size) matches the source ``stat`` the caller already took, masked to
    32 bits exactly as the interpreter writes them. Every other outcome
    (missing or unreadable pyc, short header, wrong magic, hash-based flags,
    mtime or size drift) is a plain ``False``: the caller falls through to
    today's read + parse, so this can only ever REMOVE work, never change a
    verdict. Only pyc names the cached ``__pycache__`` listing shows are opened:
    a name it proves absent would fail its open anyway, so skipping it is free.
    """
    cache_dir = full.parent / "__pycache__"
    names, pytest_pycs = _pycache_listing(cache_dir)
    interpreter_pyc = Path(importlib.util.cache_from_source(str(full)))
    # A ``sys.pycache_prefix`` relocates the interpreter pyc outside the listed
    # dir, where the listing proves nothing, so only then is it probed blind.
    if (
        interpreter_pyc.name in names or interpreter_pyc.parent != cache_dir
    ) and _pyc_header_matches(str(interpreter_pyc), source_mtime, source_size):
        return True
    return any(
        _pyc_header_matches(str(cache_dir / name), source_mtime, source_size)
        for name in pytest_pycs.get(full.stem, ())
    )


def _pycache_listing(cache_dir: Path) -> _PycListing:
    """Return *cache_dir*'s cached listing, listing it at most once per pass.

    Pytest assertion-rewrites produce ``<stem>.<cache_tag>-pytest-<VER>.pyc``,
    VER a pytest version string like ``9.1.1`` (digits and single interior
    dots). VER can never contain the ``.<tag>-pytest-`` marker, so the stem is
    everything before its LAST occurrence -- the same split a per-stem
    ``startswith`` prefix test makes. Names keep listing order, so the probe
    order is exactly what the old linear scan used.
    """
    listing = _ITERDIR_CACHE.get(cache_dir)
    if listing is not None:
        return listing
    try:
        entries = [entry.name for entry in cache_dir.iterdir()]
    except OSError:
        entries = []
    marker = f".{sys.implementation.cache_tag}-pytest-"
    pytest_pycs: dict[str, list[str]] = {}
    for name in entries:
        stem, found, rest = name.rpartition(marker)
        if not found or not name.endswith(".pyc"):
            continue
        ver = rest[:-4]
        if (
            ver
            and ver[0].isdigit()
            and not ver.endswith(".")
            and ".." not in ver
            and all(c.isdigit() or c == "." for c in ver)
        ):
            pytest_pycs.setdefault(stem, []).append(name)
    listing = (frozenset(entries), pytest_pycs)
    _ITERDIR_CACHE[cache_dir] = listing
    return listing


def _pyc_header_matches(
    pyc_path: str, source_mtime: float, source_size: int
) -> bool:
    """Return True when *pyc_path*'s 16-byte PEP 552 timestamp header matches.

    The header is read through a raw ``os.open``/``os.read`` descriptor rather than
    a buffered ``open(..., "rb")``: this runs once per candidate pyc on every cold
    scan, and a BufferedReader would fill a whole block-size buffer to return 16
    bytes. The descriptor is closed in ``finally`` on every path.

    ``O_NONBLOCK`` because a ``__pycache__`` entry is not guaranteed to be a regular
    file: a plain ``O_RDONLY`` open of a FIFO blocks until a writer appears, which
    would hang the scan. Non-blocking, that open returns at once and the read sees
    an empty header (a plain ``False``); on a regular file the flag is a no-op, so
    this costs no ``stat`` on the hot path.
    """
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(pyc_path, flags)
    except (OSError, NotImplementedError):
        return False
    try:
        header = os.read(fd, _PYC_HEADER_SIZE)
    except (OSError, NotImplementedError):
        return False
    finally:
        os.close(fd)
    if len(header) != _PYC_HEADER_SIZE or header[:4] != importlib.util.MAGIC_NUMBER:
        return False
    flags, mtime, size = struct.unpack("<III", header[4:])
    if flags != _PYC_TIMESTAMP_FLAGS:
        return False
    return (mtime, size) == (int(source_mtime) & 0xFFFFFFFF, source_size & 0xFFFFFFFF)


def _remember_verdict(digest: bytes, verdict: _Verdict) -> None:
    """Retain one verdict under the cap, evicting the OLDEST entries first.

    FIFO eviction, and a cap of ``<= 0`` disabling retention, are
    :func:`~proactive_loop.collectors.base._remember_fifo`'s.
    """
    _remember_fifo(_PARSE_MEMO, digest, verdict, PARSE_MEMO_MAX_ENTRIES)


def _parse_verdict(text: str, filename: str) -> _Verdict:
    """Return *text*'s parse verdict, compiling at most once per distinct source.

    WHY the key is a DIGEST OF THE SOURCE and never ``(path, mtime, size)``: this
    memo may only ever return what the parser would return TODAY, and with a
    content digest that proof is definitional -- digest equality IS content
    equality, so an edited file cannot hit a stale entry. An mtime/size key
    cannot promise that (a coarse mtime plus an unchanged size serves a stale
    verdict), and trading determinism for speed is not a trade worth making here.

    WHY the digest is taken over the DECODED TEXT rather than the raw file
    bytes: ``text`` is exactly the argument handed to ``compile``, so digest
    equality implies identical compiler input and therefore an identical
    verdict -- the soundness proof is about the memoized function's INPUT, not
    about the file. (Digesting raw bytes would need a second read: the single
    ``Path.read_text`` decode is a pinned seam, since the oversized-file
    guard's proof counts exactly one read per candidate.) Note this is a
    property of the TEXT and not of the bytes: ``read_text`` applies
    universal-newline translation, so a CRLF file and its LF twin share ONE
    entry -- correctly, because ``compile`` sees the identical source in both
    cases.

    WHY the VERDICT and not the signal: a ``ContextSignal`` carries the file's
    relative path, which differs per file while the verdict does not. Caching the
    verdict is precisely what lets K byte-identical broken files share ONE parse
    and still each report their own path.
    """
    # sha256 truncated, not blake2b: OpenSSL runs sha256 on the CPU's SHA
    # extensions, ~2.4x faster over one collect's texts (foundry iter 549).
    digest = hashlib.sha256(text.encode("utf-8")).digest()[:_DIGEST_SIZE]
    if digest in _PARSE_MEMO:
        _PARSE_MEMO_COUNTS["hits"] += 1
        return _PARSE_MEMO[digest]

    try:
        # Parse-only: builds a code object, NEVER runs the code (no
        # exec/eval/import). This is the load-bearing safety property.
        compile(text, filename, "exec")
    except SyntaxError as exc:
        # Only ``lineno``/``msg`` are kept -- and NEVER ``exc.text`` (the
        # offending source line) or ``exc.filename``, so the retained verdict
        # holds no file content and nothing path-specific.
        verdict: _Verdict = (exc.lineno or 0, exc.msg or "")
    except (ValueError, MemoryError, RecursionError):
        # Pathological / oversized source degrades to "skipped", never a crash --
        # and is deliberately NOT retained: a MemoryError or RecursionError is a
        # property of the RUNTIME, not of the bytes, so memoizing it could let a
        # transient failure mask a real SyntaxError in a later collect.
        return None
    else:
        verdict = None

    _PARSE_MEMO_COUNTS["misses"] += 1
    _remember_verdict(digest, verdict)
    return verdict


@dataclass
class SyntaxErrorCollector(BaseCollector):
    """Emit one ContextSignal per ``*.py`` file that fails to PARSE under *root*.

    WHY a dataclass with defaults: mirrors the sibling collectors so
    ``all_collectors()`` can construct it with no arguments, while a caller
    scanning a very large tree can still cap the number of files reported.

    WHY *max_read_bytes*: parsing requires DECODING the whole file first, and the
    ``MemoryError``/``RecursionError`` guard in ``_check_file`` is REACTIVE -- it
    only fires after the bytes are already in memory. Capping ``st_size`` makes the
    module docstring's "oversized source degrades to skipped" claim PROACTIVE and
    true. This is not a blind spot: the cap equals ``LARGE_FILE_MIN_BYTES``, and
    ``LargeFileCollector`` reports at ``size >= LARGE_FILE_MIN_BYTES`` from
    ``st_size`` alone, so every file skipped here is already reported there as a
    ``kind="large_file"`` signal -- skipped-here implies reported-there. The
    comparison is STRICTLY greater, deliberately overlapping that inclusive ``>=``
    by exactly one size so the ranges leave no gap.
    """

    name: str = "syntax_error"
    max_items: int = 30
    max_read_bytes: int = LARGE_FILE_MIN_BYTES

    def _collect(self, root: Path) -> list[ContextSignal]:
        """Walk *root* and return one signal per un-parseable ``*.py`` file."""
        if not root.is_dir():
            return []
        # A fresh pass must see pyc files written since the last one (``watch``).
        _ITERDIR_CACHE.clear()

        # Collect (relpath, signal) pairs so we can order deterministically
        # regardless of the order the shared traversal serves entries in.
        found: list[tuple[str, ContextSignal]] = []
        # The listing arrives ALREADY pruned of noise + hidden DIRS: dir_source
        # owns the package dir-prune policy and applies it during the traversal,
        # so this collector no longer carries the rule -- and inside the scan
        # scope opened by cli._collect that ONE traversal is shared with every
        # sibling walking the same root instead of being re-paid per collector.
        for dirpath, _dirnames, filenames in dir_source.walk(root):
            for fname in filenames:
                # A hidden FILE (name starting with '.') is skipped too, so
                # `.broken.py` is never scanned.
                if _is_hidden(fname):
                    continue
                # `compile` only understands Python, so scope is `*.py` ONLY
                # (case-insensitive). `.pyi` stubs are intentionally excluded.
                if Path(fname).suffix.lower() != ".py":
                    continue
                pair = self._check_file(root, Path(dirpath) / fname)
                if pair is not None:
                    found.append(pair)

        # Deterministic: sort by relpath ascending, then cap at max_items (so the
        # kept set is the max_items lexicographically-smallest relpaths).
        found.sort(key=lambda pair: pair[0])
        return [signal for _, signal in found[: self.max_items]]

    def _check_file(
        self, root: Path, full: Path
    ) -> tuple[str, ContextSignal] | None:
        """Parse-check one ``*.py`` file; return its ``(rel, signal)`` or None.

        Returns None (SKIP, not a signal) for anything that is not a genuine
        parse failure of decodable Python: an unreadable file, a file LARGER than
        *max_read_bytes*, a non-UTF-8 / undecodable file, a NUL-byte file, or
        pathological input.
        """
        # Read STRICT UTF-8 (unlike merge_conflict's errors="replace"): a
        # syntax-check is only meaningful on genuinely-decodable Python, so a
        # non-UTF-8 file is "not a reportable Python file", not a crash.
        #
        # The size read sits inside the SAME try as the decode, so a file that
        # vanishes or denies stat() between the walk and here is SKIPPED exactly
        # like an unreadable one -- never an exception escaping to abort the walk.
        # Skipping oversized source BEFORE the read is what makes the module
        # docstring's "oversized source degrades to skipped" guarantee proactive:
        # the reactive MemoryError/RecursionError branch (now in
        # ``_parse_verdict``) can only help once the whole file is already decoded.
        try:
            st = full.stat()
            # A FIFO / device reports st_size 0, so the size cap alone would
            # let open() block forever: a non-regular file is skipped too.
            # An escaping symlink is skipped the same way: perception never
            # reads outside the workspace the ACT sandbox confines to.
            if (
                st.st_size > self.max_read_bytes
                or not S_ISREG(st.st_mode)
                or not resolves_within(full, root)
            ):
                return None
            # The interpreter's own timestamp pyc, when its header matches this
            # very stat, is proof the source compiled clean -- so the read,
            # decode, digest, memo and compile below are all work not done.
            # Sits AFTER the size guard (a pyc never vouches for an oversized
            # file this collector would skip anyway) and BEFORE the read, and
            # never touches the memo: see the module docstring for the one
            # stale-pyc exception this inherits from ``import``.
            #
            # A vouch remembered from an earlier collect over this EXACT stat
            # skips even the probe. The memo sits here, not inside
            # ``_pyc_says_ok``, so a direct probe still always reads the pyc.
            key = (str(full), st.st_mtime_ns, st.st_size, st.st_ino)
            if key in _PYC_VOUCH_MEMO:
                _PYC_VOUCH_COUNTS["hits"] += 1
                _PYC_TRUST_COUNTS["trusted"] += 1
                return None
            if _pyc_says_ok(full, st.st_mtime, st.st_size):
                _remember_vouch(key)
                _PYC_TRUST_COUNTS["trusted"] += 1
                return None
            # Shared per-scan decode (see text_source), with this collector's
            # STRICT policy preserved: the provider attempts a strict read first,
            # so a decodable file yields the identical string the plain
            # ``read_text`` above produced, and undecodable bytes yield None --
            # the same SKIP the ``UnicodeDecodeError`` clause below used to give.
            # That clause is KEPT: it is the guarantee that a future direct read
            # here can never leak a decode error into the walk.
            text = text_source.read_text(full, strict=True)
        except (OSError, UnicodeDecodeError):
            return None
        if text is None:
            # Not decodable UTF-8 -> "not a reportable Python file", never a
            # crash and never a signal (the file's bytes are still scanned by
            # todos/merge_conflict, which report replacement-charred text).
            return None

        # A NUL byte decodes fine as UTF-8, but `compile` rejects it -- and on
        # CPython 3.13 it raises SyntaxError ("source code string cannot contain
        # null bytes"), NOT ValueError. Guarding here (rather than relying on the
        # exception type, which varies by version) keeps a binary-ish ".py" from
        # masquerading as a real syntax error: a NUL-containing file is not
        # decodable Python, so it is SKIPPED, satisfying the no-false-positive bar.
        if "\x00" in text:
            return None

        # The parse itself is memoized on a digest of this source, so a repeated
        # collect over an unchanged tree reads but never re-compiles. Passing
        # ``str(full)`` stays correct on a memo HIT (where ``compile`` is not
        # called at all) because the verdict is read only for its line number and
        # message, both properties of the SOURCE and never of this argument.
        verdict = _parse_verdict(text, str(full))
        if verdict is None:
            return None
        lineno, msg = verdict
        return self._signal_for(root, full, lineno, msg)

    def _signal_for(
        self, root: Path, full: Path, lineno: int, msg: str
    ) -> tuple[str, ContextSignal]:
        """Build one syntax-error signal for *full* from its parse verdict.

        Takes the VERDICT (1-based error line + the parser's short message)
        rather than the ``SyntaxError`` object, because a memoized verdict has no
        exception object behind it -- and this method never read anything else
        off the exception anyway. ``summary`` = relpath + the error line ONLY;
        ``detail`` = the parser's ``msg`` ONLY. ``SyntaxError.text`` (the
        offending SOURCE line) is DELIBERATELY never included, so no file content
        leaks into the slate.
        """
        rel = self._relative(root, full)
        signal = ContextSignal(
            source=self.name,
            kind="syntax_error",
            summary=f"{rel}: syntax error at line {lineno}",
            detail=msg,
            path=rel,
            weight=0.9,
            timestamp=None,
        )
        return rel, signal
