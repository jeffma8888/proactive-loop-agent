"""Collector protocol: the shared contract every collector must satisfy.

All collectors are pure-stdlib and deterministic. They MUST NOT raise
exceptions on missing directories or unavailable tools — degrade to [].
"""

from __future__ import annotations

import logging
import os
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol, runtime_checkable

from proactive_loop.models import ContextSignal

# WHY a module logger and not the CLI's: this module owns BOTH absorbing points in
# the perception layer -- the fail-open `collect` wrapper every SHIPPED collector
# inherits, and the aggregated per-manifest record in `_log_absorbed` -- and it lives
# in the library half of the package, so each record must be attributable to
# `proactive_loop.collectors.base` and governed by the package-logger plumbing in
# `cli._configure_logging` -- never emitted on the root logger, which would leak into
# an embedding application's own handlers. ONE logger for both is load-bearing, not
# incidental: `_log_absorbed`'s own argument turns on an operator who filters this
# logger also silencing the boundary WARNING, which is literal only while they share
# it.
_LOG = logging.getLogger(__name__)

# The opt-in record of ABSORBED failures: a STACK of sinks, each one a list of the
# class names `collect` degraded during the scope that owns it. Empty by default, so
# a library embedder, `scan`, `run` and `watch` all keep the exact fail-open path
# they had -- recording happens only inside `record_degradations()`.
#
# WHY a module-level stack and not an attribute on `BaseCollector`: this class's own
# docstring forbids adding any ANNOTATED class attribute (it would contribute a field
# to all 17 generated dataclass `__init__` signatures and reorder them), and the
# alternative -- threading an out-parameter through the CLI's `_collect` loop -- would
# widen a seam shared by four verbs for a diagnostic that one verb consumes.
_DEGRADED_SINKS: list[list[str]] = []


@contextmanager
def record_degradations() -> Iterator[list[str]]:
    """Record the class name of every collector failure ABSORBED inside this scope.

    Fail-open is the right contract for a SCAN -- one unreadable tree must never abort
    perception -- and the wrong answer for a GATE. A caller that asks "is kind K absent
    from this workspace?" cannot be told "absent" by a collector that crashed before it
    looked; the two readings are only distinguishable if the absorbed failure is
    recoverable by the caller. ``collect`` already LOGS it, but a log record is not a
    value: at default verbosity -- the verbosity every CI step and pre-commit hook
    actually runs -- ``cli._configure_logging`` attaches no handler and sets no level, so
    a consumer that rode logging config would work under ``-v`` and be blind by default.
    This scope is level-independent for exactly that reason.

    Yields the sink list itself, which is APPENDED to (never replaced) as failures are
    absorbed, so the caller reads it after the scan: one entry per absorbed failure, in
    the order they happened, with repeats preserved (a collector that fails twice is
    recorded twice -- de-duplication is the consumer's policy, not this scope's).

    Nests: an inner scope does not hide a failure from an outer one, because every armed
    sink receives every record. Deliberately NOT thread-safe and not async-aware; the
    product is a single-threaded, deterministic CLI, and a lock here would buy nothing
    that the suite could observe.
    """
    sink: list[str] = []
    _DEGRADED_SINKS.append(sink)
    try:
        yield sink
    finally:
        # `pop()`, never `remove(sink)`: `list.remove` matches by EQUALITY, and two
        # empty sinks compare equal, so a nested scope would pop the OUTER one and leak
        # the inner. `finally` guarantees LIFO unwinding, which makes the stack
        # discipline exact.
        _DEGRADED_SINKS.pop()


@contextmanager
def _depth_scope(scope: dict[str, int], drop: Callable[[], None]) -> Iterator[None]:
    """Own the re-entrant, empty-on-both-edges control flow of a per-scan cache.

    Shared by ``dir_source.walk_scope`` and ``text_source.scan_scope`` -- the two
    per-scan caches ``cli._collect`` enters TOGETHER at a single seam. Before this
    helper the body below was hand-copied into both modules, which made the two
    invariants it carries stated twice and guaranteed once: a fix applied to one copy
    silently missed the other, and because the pair is entered together a divergence
    between them is a cache-correctness bug rather than a cosmetic inconsistency.

    The two invariants, and WHY each is shaped the way it is:

    * EMPTY ON BOTH EDGES. *drop* runs on ENTRY, so a previous scan's retained entries
      can never be served whatever left them behind, and again in a ``finally``, so a
      collector that raises, a ``KeyboardInterrupt`` mid-scan or an early ``return``
      all leave nothing retained. The exception itself propagates UNTOUCHED -- this
      scope never swallows, because absorbing failures is the job of ``collect`` one
      layer up and a cache must not acquire a second opinion about it.
    * DEPTH-COUNTED, NOT BOOLEAN. *scope* is the caller's own ``{"depth": int}`` dict,
      incremented on entry and decremented in the SAME ``finally``, so an INNER scope
      exiting cannot switch caching off for an outer scan that is still running -- the
      bug a plain boolean flag would ship. An inner exit still drops the outer scope's
      retained entries, which costs re-work and never correctness.

    Takes the module's own ``_SCOPE`` and its own ``_drop_entries`` as ARGUMENTS rather
    than owning either, because only the control flow is shared here -- never the
    state. The two caches stay independent, so entering one does not activate the
    other, and each module remains the single owner of what it retains.
    """
    scope["depth"] += 1
    drop()
    try:
        yield
    finally:
        scope["depth"] -= 1
        drop()


def _remember_fifo[K, V](memo: dict[K, V], key: K, value: V, cap: int) -> None:
    """Retain *key* -> *value* in *memo* under *cap*, evicting the OLDEST entries first.

    The single eviction body behind every collector's content-digest memo (``todos``,
    ``merge_conflict``, ``syntax_error`` x2 and ``broken_link``), which were five
    hand-copied loops before this helper. FIFO (``dict`` preserves insertion order)
    rather than LRU: eviction order is then a pure function of the insertion
    sequence, so two identical scans evict identically -- deterministic, which
    access-ordered eviction is not without extra bookkeeping this cannot justify. A
    cap of ``<= 0`` disables retention entirely (nothing is stored, so nothing can
    hit), which keeps the "entries never exceeds the cap" invariant true for every
    cap value.

    *cap* is an ARGUMENT, never a default bound at import: each caller reads its own
    module-level ``*_MEMO_MAX_ENTRIES`` at call time, so a monkeypatched cap takes
    effect. Only the control flow is shared -- each module still owns its memo.
    """
    if cap <= 0:
        return
    while len(memo) >= cap:
        del memo[next(iter(memo))]
    memo[key] = value


def is_regular_file(path: Path) -> bool:
    """Return True only when *path* (symlinks followed) is a REGULAR file.

    WHY this exists: ``os.walk`` lists FIFOs, sockets and device nodes alongside
    real files, and their ``st_size`` is 0 -- under every collector's size cap. A
    content read then calls ``open()``, which on a FIFO blocks FOREVER waiting for
    a writer (and a symlink to ``/dev/zero`` reads without bound), so one stray
    ``mkfifo pipe.py`` used to hang every perceiving verb with no exit code and no
    stderr. Perception is the read-only, fail-open half of the loop; a read that
    never returns violates that more badly than any exception would.

    It only ``stat``s and NEVER opens, so asking is always safe. ``os.stat``
    follows symlinks, so a link to a FIFO is non-regular and a link to a real file
    is regular. Any ``OSError`` (missing path, dangling link, denied) is False:
    the caller skips the path exactly as it would skip an unreadable one. Call
    sites that ALREADY hold an ``os.stat_result`` check ``stat.S_ISREG`` on it
    instead, so the guard costs them no second ``stat``.
    """
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return False


def resolves_within(path: Path, root: Path) -> bool:
    """Return True only when *path*, symlinks fully resolved, lies under *root*.

    WHY this exists: the ACT sandbox (``tools._within``) refuses any symlink that
    escapes the workspace, but PERCEIVE used to read straight through one -- a single
    ``ln -s ~/elsewhere/plan.py link.py`` turned OUTSIDE text into signals, goal
    titles and persisted slates, so the scout proposed work from a file the executor
    would refuse to open. This is the perception half of that one boundary rule. It
    is the sibling of ``is_regular_file``: both are asked at the same content-read
    skip sites, and an escaping link takes the same silent skip as a FIFO.

    Cost is the point of the shape. A path that is NOT itself a symlink and is
    lexically under *root* answers True after ONE ``os.lstat`` (via
    ``os.path.islink`` -- deliberately not ``Path.is_symlink``, which routes through
    ``Path.stat`` and would spend the per-path stat budget) and never resolves
    *root* at all. That fast path is sound for every caller because the walks that
    feed them (``dir_source.walk``, ``os.walk``, the notes ``scandir``) never descend
    a directory symlink, so only the leaf can redirect. Only an actual link pays the
    full resolution of both sides, which is also what makes a symlinked *root*
    spelling (``wslink -> ws``) compare correctly.

    The lexical test is a ``str`` prefix, not ``PurePath.is_relative_to``: this runs
    ~1,318 times per ``pla watch`` tick on this repo, and pathlib's comparison cost
    5.7 us per call against ~0.1 us for the prefix (iter 630 had added +14% to the
    warm tick). The separator is part of the prefix so a sibling ``ws`` vs ``wsx``
    can never match, and a root that already ends in one (``/``) is not doubled.
    The current-directory root (``--workspace .``, the documented invocation) is
    spelled ``"."``, whose walk paths are bare relative spellings (``a.py``), so it
    is matched as "relative with no leading ``..``" rather than by prefix. A miss
    decides nothing: it falls through to full resolution, so an unusual spelling
    (absolute against a relative root, a symlinked root) only costs the slow path.

    Nothing is cached: the answer is recomputed on every call, so a link re-pointed
    between two scans of one ``pla watch`` process is judged by its CURRENT target
    before any per-file memo can serve stale content. A dangling or looping link
    (``OSError``, or ``RuntimeError`` on 3.12's loop detection) is False -- fail-open
    means the path is skipped, never that the scan raises.
    """
    try:
        if not os.path.islink(path) and _lexically_under(str(path), str(root)):
            return True
        return path.resolve(strict=True).is_relative_to(root.resolve(strict=True))
    except (OSError, RuntimeError):
        return False


def _lexically_under(path: str, root: str) -> bool:
    """Return True when *path* equals *root* or sits below it, by string prefix.

    WHY the separator: a bare ``startswith(root)`` would place ``/tmp/wsx/a.py``
    under ``/tmp/ws``. Both arguments are ``str(Path)`` spellings, which pathlib
    has already normalised (no trailing separator except on an anchor such as
    ``/``), so the only root that already ends in ``os.sep`` is an anchor.
    ``str(Path("."))`` and ``str(Path(""))`` are both ``"."``; under it a path
    qualifies when it is relative and does not climb out through a leading ``..``.
    """
    if root == ".":
        return not os.path.isabs(path) and path != ".." and not path.startswith(".." + os.sep)
    prefix = root if root.endswith(os.sep) else root + os.sep
    return path == root or path.startswith(prefix)


@runtime_checkable
class Collector(Protocol):
    """Protocol that every context collector must implement.

    WHY a Protocol instead of an ABC: collectors can be simple dataclasses or
    plain objects; they just need a name attribute and a collect method.
    """

    name: str

    def collect(self, root: Path) -> list[ContextSignal]:
        """Scan *root* and return zero or more context signals.

        Implementations must never raise — any error should be swallowed
        and an empty list returned so the scout scan continues uninterrupted.
        """
        ...


class BaseCollector:
    """Concrete base that IMPLEMENTS the never-raise half of the Collector contract.

    WHY this exists next to the Protocol above: a ``Protocol`` can state a rule but
    cannot supply behavior, so before this class the fail-open invariant was asserted
    once and guaranteed zero times -- every collector hand-copied the identical
    ``try/except Exception -> []`` wrapper, and the 17th collector was one forgotten
    ``try`` away from aborting an entire ``pla scan`` sweep. Hosting the wrapper here
    makes the invariant hold for every present and future collector by construction.

    WHY a plain class and NOT a dataclass, an ABC, or a decorator:

    * Every collector is a ``@dataclass`` declaring ``name: str = "<literal>"`` -- a
      DEFAULTED field -- while the Protocol above declares ``name: str`` UNDEFAULTED.
      A base that carried ANY annotated class attribute would contribute a field to
      all 17 generated ``__init__`` signatures and reorder them, which surfaces as a
      constructor error rather than as a refactor. Declaring only methods means this
      class has no ``__dataclass_fields__`` at all, so ``dataclasses.fields()`` order
      and no-argument construction are provably untouched.
    * Not an ABC: ``_collect`` raising ``NotImplementedError`` is swallowed by
      ``collect`` like any other exception, so a subclass that forgets ``_collect``
      degrades to ``[]`` instead of crashing a scan. That is the fail-open behavior
      this layer wants; the drift guard in the test suite, not a runtime crash, is
      what catches the omission.
    * Not a decorator: ``mypy strict`` runs with ``disallow_untyped_decorators``, and
      a base class is simpler to read than a correctly-typed generic decorator.

    It also hosts ``_relative``, ``_log_absorbed`` and ``_dirs_to_scan`` for the same
    reason and by the same precedent: a path-shape rule every path-emitting collector
    must satisfy had been hand-copied into six of them, the permissive root-plus-direct-
    children walk into two, and the aggregated absorbed-failure record into
    two -- where the two copies' ~31-line docstrings had already DRIFTED apart while
    describing one contract, each naming its own item-cap field. Anything added here
    must stay a plain method or a ``staticmethod`` -- never an annotated attribute --
    for the dataclass reason above.

    Subclasses stay structurally compatible with ``Collector``: a ``runtime_checkable``
    Protocol is satisfied by an INHERITED ``collect``, so ``isinstance(c, Collector)``
    remains True.
    """

    def collect(self, root: Path) -> list[ContextSignal]:
        """Scan *root* and return zero or more context signals, never raising.

        This is the single implementation of the SPEC 4.1 fail-open rule: any error
        raised by the subclass's ``_collect`` degrades to ``[]`` so one unreadable
        tree, absent tool, or hostile file can never abort the scout scan. Collectors
        override ``_collect`` and are free to let errors escape it.

        WHY it also LOGS: fail-open is the right contract, but SILENT fail-open made a
        crashed collector indistinguishable from an empty scan on every surface the
        user has -- ``--timings`` prints the same ``0`` row either way, and the only
        collector-failure WARNING the product had (the containment branch in the
        CLI's ``_collect`` orchestration loop) is unreachable for every SHIPPED
        collector,
        because a ``BaseCollector`` subclass never lets ``collect`` raise. So the
        diagnostic belongs at the place that actually absorbs the failure. One record
        per absorbed failure, at WARNING so the operator who did not know to pass
        ``-v`` still sees it; the return value and the breadth of the ``except`` are
        deliberately unchanged.
        """
        try:
            return self._collect(root)
        except Exception as exc:  # noqa: BLE001 - deliberate: the SPEC 4.1 fail-open point
            # Not `_LOG.exception`: a traceback on stderr would read as a crash the
            # scan did not suffer, and at default verbosity this record rides Python's
            # `lastResort` handler, which prints the message alone. Class name over
            # `self.name` because a subclass that failed BEFORE setting up may not have
            # a meaningful name, and the class is what a bug report needs.
            _LOG.warning(
                "collector %s failed, degrading to no signals: %s",
                type(self).__name__,
                exc,
            )
            # The same fact as the WARNING above, handed back as a VALUE to any caller
            # that armed `record_degradations()` -- see that scope for why a log record
            # cannot serve a gate. Appended AFTER the log so the diagnostic ordering is
            # unchanged, and the class name is the same one the record names, so a
            # consumer can join the two. No-op when no sink is armed.
            for sink in _DEGRADED_SINKS:
                sink.append(type(self).__name__)
            return []

    def _collect(self, root: Path) -> list[ContextSignal]:
        """Do the real collection for *root*; subclasses must override this.

        Deliberately raises instead of returning ``[]``: a silent empty result would
        make a subclass that forgot to override indistinguishable from one that found
        nothing. The raise is still swallowed by ``collect`` above, so the failure mode
        is a quiet empty scan rather than a crash.
        """
        raise NotImplementedError(f"{type(self).__name__} must override _collect()")

    def _log_absorbed(self: Collector, absorbed: list[str]) -> None:
        """Report the per-manifest failures this scan ABSORBED, or stay silent.

        WHY this exists at all: ``collect`` above logs the failure it absorbs, on the
        stated ground that a silent fail-open leaves a crashed collector
        indistinguishable from an empty scan on every surface the user has. A collector
        that guards each manifest INSIDE its own walk absorbs at a SECOND point, one
        scope IN from that boundary, and that point had no channel of any kind -- so a
        manifest that raises on parse or on ``stat`` read as "this collector found
        nothing" on every tick, forever.

        WHY the wording here is deliberately GENERIC, by ``_relative``'s precedent
        below: this is ONE shared contract, so it gets ONE implementation. It had been
        hand-copied into two collectors, and the two ~31-line docstrings describing it
        had already DRIFTED -- each naming its own item-cap field and its own reading of
        the silence -- so this text serves each subclass's own absorbed-failure
        behavior rather than any single one of them.

        WHY ONE AGGREGATED record per scan and never one per manifest: ``watch``
        re-scans on a timer, so a per-item record turns a tree with 50 unreadable
        manifests into 50 lines per tick, and the operator's first move is to filter
        this logger out -- which also suppresses the boundary WARNING in ``collect``
        above, leaving the product strictly worse off than the silence it replaced.
        Both absorbing points ride THIS module's logger, which is what makes that
        argument literally true rather than approximately true.

        WHY ``warning`` and not ``exception``, by ``collect``'s precedent: a traceback
        on stderr would read as a crash the scan did not suffer, and at default
        verbosity a WARNING rides Python's ``lastResort`` handler, so an operator who
        did not know to pass ``-v`` still sees it.

        WHY ``min()`` and not the encounter order: ``dir_source.walk`` order is not
        guaranteed across platforms -- the same reason callers sort their own results
        before returning -- so the named path is the lexicographically smallest
        affected manifest and the message is reproducible rather than walk-dependent.

        WHY callers emit this BEFORE applying their own item cap: the count is a count
        of ABSORBED FAILURES, not of returned signals, so a cap that truncates the
        result must never truncate the diagnostic.

        WHY ``self`` is annotated as the ``Collector`` Protocol above and NOT as
        ``BaseCollector``: the record names ``self.name``, while this class
        deliberately declares no attributes at all -- an annotated one would inject a
        dataclass field into all 17 generated ``__init__`` signatures, a defect the
        class docstring warns about and the suite keeps a drift guard for. So the
        precondition is stated where it belongs, in the signature: this helper is
        meaningful on anything satisfying ``Collector``, which is exactly what supplies
        ``name``. Under ``mypy strict`` a bare ``self`` here is an error, so the
        alternatives were the class attribute this class forbids or a ``getattr``
        fallback inventing a second, untested name for the record.
        """
        if not absorbed:
            return
        _LOG.warning(
            "collector %s absorbed %d manifest failure(s) this scan; "
            "lowest-sorting affected manifest: %s",
            self.name,
            len(absorbed),
            min(absorbed),
        )

    @staticmethod
    def _relative(root: Path, path: Path) -> str:
        """Render *path* as a workspace-relative, forward-slashed string.

        Every path-emitting collector must publish ``ContextSignal.path`` in exactly
        this shape -- relative to the scanned root and POSIX-separated -- so a slate
        reads and diffs identically whichever platform produced it. That is ONE
        invariant, so it gets ONE implementation: it was previously hand-copied into
        six collectors whose docstrings cited FOUR different SPEC behavior numbers for
        the same three lines, which is why the wording here is deliberately generic --
        it serves each subclass's own path-shape behavior, not any single one of them.

        WHY the fallback instead of letting ``ValueError`` escape: callers pass the
        absolute results of a directory walk, so a path that lands outside *root*
        (a symlink target, a caller-supplied absolute path) must still be reported.
        Raising here would be swallowed by ``collect`` above and would silently empty
        the whole collector rather than degrade one signal.
        """
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()

    @staticmethod
    def _dirs_to_scan(root: Path) -> list[Path]:
        """*root* itself, plus EVERY direct child directory, in ``iterdir`` order.

        WHY only root + its direct children: a workspace usually nests several
        sub-projects, each its own repo, so inspecting every direct child lets the
        scout surface findings across all of them for one cheap listing. The nesting
        is ONE level only, deliberately -- a marker two levels down is never
        surfaced, which bounds the walk to a single ``iterdir`` per scan instead of
        an unbounded recursive descent through a workspace of dependency trees.

        WHY the result is neither ``sorted()`` nor deduplicated, and why the slate is
        still deterministic anyway: every collector that inherits this walk sorts its
        own signals by ``summary`` before applying ``max_items``, so the order this
        list comes back in is unobservable in the output and an arbitrary ``iterdir``
        order cannot make two runs disagree. Whether a candidate directory is really
        a repo is decided per-directory by the caller, so a child that is not one
        just contributes nothing.

        WHY this permissive flavor is hosted here while ``WorkingTreeCollector``
        keeps its own gated override, instead of the two being folded into one walk:
        that collector -- and ``GitActivityCollector``'s inline block -- take their
        cross-repo output order FROM the directory order, so their walk must be
        ``sorted()`` and ``.git``-gated to stay reproducible. Folding the flavors
        would change the directory SET the callers here scan, not merely its order,
        so the two are kept apart on purpose; see roadmap row #163.

        WHY on the base class, by ``_relative``'s precedent above: this is ONE walk,
        so it gets ONE implementation. It had been hand-copied into two collectors,
        and the suite carried a text-equality guard whose only job was to notice the
        copies drifting apart. Inheriting the walk retires that guard in favor of
        object identity, which cannot drift.
        """
        dirs: list[Path] = [root]
        try:
            for child in root.iterdir():
                if child.is_dir():
                    dirs.append(child)
        except OSError:
            pass
        return dirs
