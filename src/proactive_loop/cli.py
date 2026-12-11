"""Command-line entry point (L2 orchestration surface).

WHY a thin CLI over the library layers: every capability the CLI exposes already
lives in a tested module (collectors, scout, loop). This file only *wires* them
into seventeen verbs a person actually runs -- the roster itself is deliberately
NOT repeated here, because a partial list rots into a lie the moment a verb is
added; ``pla --help`` prints the live one and SPEC section 4.5 carries each
verb's contract -- and owns the two things a library must not: argument parsing
and where run artifacts land on disk. Keeping that policy here (never inside the
loop) means the autonomy contract has exactly one enforcement point per verb.

Layout of a dispatched run under ``state_dir`` (README "What the state
directory contains" documents each file)::

    <state_dir>/
      slate.json                 # last scan's slate, in storage order (scan / run)
      run-<goal_id>/
        meta.json                # workspace_root, artifacts_dir, max_iterations,
                                 # max_llm_calls -- what `resume` re-applies
        checkpoint.json          # atomic RunState snapshot after every step
        artifacts/               # everything the loop's write_file tool produced
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import fnmatch
import html
import io
import json
import logging
import math
import os
import re
import shlex
import shutil
import sys
import textwrap
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

from pydantic import ValidationError

from . import __version__
from .config import ENV_PREFIX, Settings
from .collectors import SIGNAL_KINDS, all_collectors
from .collectors import dir_source, text_source
from .collectors.base import record_degradations
from .llm import LLMClient, LLMError
from .llm.providers import create_client
from .loop import Checkpoint, GoalLoop, ToolRegistry
from .models import (
    AutonomyDecision,
    CandidateGoal,
    ContextSignal,
    DispatchDecision,
    GoalCategory,
    GoalSlate,
    LoopStep,
    RunState,
    RunStatus,
    StepKind,
    WorkspaceSnapshot,
    atomic_write_text,
    ensure_dir,
    sanitize_validation_error,
)
from .scheduler import run_periodic
from .scout import GoalSynthesizer, gate, gate_slate

# Module logger for the orchestration layer. WHY only obtain a logger (never
# configure handlers/levels here): a library must leave global logging policy to
# its caller (or pytest's caplog); this file only emits records. Its name
# resolves to "proactive_loop.cli".
_LOG = logging.getLogger(__name__)

_META_NAME = "meta.json"
_CHECKPOINT_NAME = "checkpoint.json"
_ARTIFACTS_NAME = "artifacts"
_SLATE_NAME = "slate.json"
# Verbatim status marker shown by the runs lister for a run dir with no loadable
# checkpoint; the black-box behavior contract depends on this exact text, so it
# lives as a named constant rather than an inline literal.
_NO_CHECKPOINT = "(no checkpoint)"
# Max chars of a step's (newline-collapsed) output shown in the HUMAN trace
# render. Kept well under the behavior contract's 500-char probe so a long tool
# observation is always visibly truncated in the block form; the untruncated
# text is only ever surfaced via `trace --json`. A named constant (not an inline
# literal) so the truncation policy has one home.
_TRACE_OUTPUT_WIDTH = 80
# The `watch --out-dir` slate-STREAM filename convention, defined here ONCE and
# nowhere else. WHY one definition instead of an inline f-string at the write
# site: the stream now has two sides -- `watch --out-dir` PRODUCES it and
# `diff --dir` CONSUMES it -- and a writer/reader disagreement about the prefix,
# the zero-pad width or the suffix would not raise anything: the reader would
# simply find no stream files and report an empty directory, the worst kind of
# silent drift. So the shape (`slate-001.json`: 1-based tick index, zero-padded
# to 3 so up to 999 ticks also sort lexicographically) lives in these three
# constants, and the only consumers are the two helpers directly below them --
# `_stream_slate_name` for the producer and `_stream_slate_index` for the reader.
_STREAM_SLATE_PREFIX = "slate-"
_STREAM_SLATE_PAD = 3
_STREAM_SLATE_SUFFIX = ".json"


def _stream_slate_name(index: int) -> str:
    """Format a 1-based tick *index* as its stream filename (the PRODUCER side).

    The single formatting site for the convention above, so `watch --out-dir`
    never restates the prefix/pad/suffix inline. Pure and total: an index wider
    than the pad simply renders unpadded (``1000`` -> ``slate-1000.json``), which
    stays readable by `_stream_slate_index` because that parses an integer of any
    width rather than a fixed-width field.
    """
    return f"{_STREAM_SLATE_PREFIX}{index:0{_STREAM_SLATE_PAD}d}{_STREAM_SLATE_SUFFIX}"


def _stream_slate_index(name: str) -> int | None:
    """Parse a stream filename back to its tick index, or ``None`` (the READER side).

    The exact inverse of `_stream_slate_name` over the same three constants, so
    the reader cannot recognise a shape the writer does not emit. Returns ``None``
    -- never raises -- for anything that is not a stream file, because a stream
    directory legitimately holds other entries (a plain ``slate.json`` from
    ``scan --out``, editor backups, notes) and those must be SKIPPED, not treated
    as errors.

    WHY ``isascii()`` guards ``isdigit()``: ``str.isdigit()`` is true for unicode
    digits, and ``int()`` then raises ``ValueError`` on some of them -- so the
    ASCII check is what keeps this total. It also rejects an empty body, since
    ``"".isdigit()`` is ``False``.
    """
    if not name.startswith(_STREAM_SLATE_PREFIX) or not name.endswith(_STREAM_SLATE_SUFFIX):
        return None
    body = name[len(_STREAM_SLATE_PREFIX) : -len(_STREAM_SLATE_SUFFIX)]
    if not (body.isascii() and body.isdigit()):
        return None
    return int(body)


# ---------------------------------------------------------------------------
# logging setup
# ---------------------------------------------------------------------------


class _CliLogHandler(logging.StreamHandler[TextIO]):
    """The single stderr handler the CLI attaches under ``-v``/``-vv``.

    WHY a dedicated subclass and not a bare ``StreamHandler``: it lets
    ``_configure_logging`` recognise *its own* handler by type and stay strictly
    idempotent -- re-invoking ``main()`` within one process (as the test suite
    does hundreds of times) must reuse this handler, never stack a second one on
    the package logger.

    WHY the base class carries an explicit ``[TextIO]`` parameter: under full
    ``strict`` mypy a bare generic base class is an error, and this handler only
    ever wraps ``sys.stderr`` (see ``_configure_logging``). It is also the ONE
    annotation in this file Python evaluates EAGERLY -- a base-class expression,
    not a lazily-stringified annotation -- so ``TextIO`` is a real runtime
    import; the subscript is verified to import on both CI Pythons (3.12, 3.13).
    """


def _verbosity_to_level(count: int) -> int:
    """Map a ``-v`` repeat *count* to a stdlib logging level. Pure, no side effects.

    ``count <= 0`` -> ``WARNING`` (the library default; level-0 is a deliberate
    no-op so default output stays byte-identical). ``count == 1`` -> ``INFO``,
    ``count >= 2`` -> ``DEBUG``. Reads no logger and mutates no global state, so
    it is trivially unit-testable and safe to call on every invocation.
    """
    if count <= 0:
        return logging.WARNING
    if count == 1:
        return logging.INFO
    return logging.DEBUG


def _configure_logging(level: int) -> None:
    """Attach one guarded stderr handler to the ``proactive_loop`` package logger.

    WHY level-0 (``WARNING``) is a STRICT no-op -- attach nothing, change no
    level: the library never configures logging for itself, and the default emit
    sites ride Python last-resort handler; attaching any handler here would divert
    those records and change default output. So we configure only when the operator
    asked for more (``-v``/``-vv``, i.e. ``level < WARNING``).

    There are TWO such default emit sites, and they cover DISJOINT populations:
    ``BaseCollector.collect`` warns when a SHIPPED collector's ``_collect`` raises
    and is absorbed by the fail-open wrapper (the reachable one -- every collector
    in the registry inherits that base), and the containment branch in ``_collect``
    below warns when a collector object leaks an exception out of ``collect()``
    itself, which only a third-party collector satisfying the Protocol WITHOUT
    inheriting ``BaseCollector`` can do. Both are ``proactive_loop.*`` module
    loggers, so this one call governs both.

    Idempotent by design: it finds an existing :class:`_CliLogHandler` and reuses
    it (refreshing the stream to the *current* ``sys.stderr`` so it stays correct
    under repeated calls or captured streams) rather than adding a second handler.
    It touches ONLY the ``proactive_loop`` logger -- never the root logger, never
    ``logging.basicConfig`` -- so it cannot perturb the caller global logging.
    """
    if level >= logging.WARNING:
        return
    logger = logging.getLogger("proactive_loop")
    handler = next(
        (h for h in logger.handlers if isinstance(h, _CliLogHandler)), None
    )
    if handler is None:
        handler = _CliLogHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
        logger.addHandler(handler)
    else:
        # Re-point at the live stderr (pytest capsys / redirection swap it) so a
        # reused handler never writes to a stale, possibly-closed stream.
        handler.setStream(sys.stderr)
    logger.setLevel(level)


# ---------------------------------------------------------------------------
# argument parsing
# ---------------------------------------------------------------------------


def _collector_name(raw: str) -> str:
    """``type=`` validator for ``--collector``: accept only a LIVE collector name.

    WHY a validator and not ``choices=``: CPython gh-117766 (3.12.8+ / 3.13.1+) stopped
    quoting the ``choose from`` list argparse prints for ``choices=``, so the product's
    own usage error changed with the interpreter PATCH -- the public CI matrix resolves
    the latest patch and went red on the 3.12.7 wording. This raises the 3.12.7 bytes
    itself, so the message is identical on every interpreter. The names are read from
    ``all_collectors()`` at call time (never a hardcoded literal), so the allowlist
    cannot drift from the registry.
    """
    names = sorted(c.name for c in all_collectors())
    if raw not in names:
        listed = ", ".join(map(repr, names))
        raise argparse.ArgumentTypeError(f"invalid choice: {raw!r} (choose from {listed})")
    return raw


def _add_collector_flag(parser: argparse.ArgumentParser, *, help: str) -> None:
    """Register the repeatable ``--collector NAME`` allowlist on scan, run and signals.

    One definition so the three verbs cannot drift. Repeatable (``action="append"``);
    absent (default ``None``) means all collectors, so a bare verb is byte-identical to
    no flag. An unknown name is a PARSE-time usage error (exit 2): no client built, no
    collector run, nothing written. ``watch`` deliberately does not carry it.
    """
    parser.add_argument(
        "--collector",
        action="append",
        default=None,
        type=_collector_name,
        dest="collector",
        metavar="NAME",
        help=help,
    )


def _positive_int(raw: str) -> int:
    """argparse ``type=`` validator: parse a STRICTLY-positive integer.

    WHY it lives on the argument's ``type=`` and not inside ``main()``: like
    ``--format``'s ``choices=``, it fires at PARSE time -- BEFORE any LLM client
    is built, any collector runs, or any slate is written -- so a bad ``--top`` is
    a ``SystemExit(2)`` usage error with zero side effects (no partial slate file).
    ``int(raw)`` lets a non-integer (e.g. ``abc``) raise ``ValueError``, which
    argparse itself converts into the exit-2 usage error; a parsed value ``< 1``
    (``0``, ``-1``) raises ``ArgumentTypeError`` because zero rendered rows is a
    degenerate view, not a use case.
    """
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer (>= 1), got {value}")
    return value


def _positive_float(raw: str) -> float:
    """argparse ``type=`` validator: parse a STRICTLY-positive, FINITE number.

    Same PARSE-time contract as :func:`_positive_int` (exit 2, zero side effects),
    for the wall-clock ceiling ``run --max-seconds``. ``float(raw)`` lets ``abc``
    raise ``ValueError`` (argparse's usage error); ``<= 0`` is rejected because a
    ceiling nothing can satisfy is a misconfiguration; ``inf``/``nan`` are rejected
    HERE because ``float("inf")`` parses cleanly and would otherwise reach the
    model's ``allow_inf_nan=False`` field bound and surface as the pydantic dump
    ``main()`` closes everywhere else (see ``--max-iterations`` below).
    """
    value = float(raw)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive number (> 0), got {raw}")
    return value


def _non_negative_int(raw: str) -> int:
    """argparse ``type=`` validator: parse a NON-negative integer (``>= 0``).

    The integer sibling of ``_non_negative_float``, written for the ``signals``
    verb and its ``--fail-over N`` count budget. Like both neighbours it fires at
    PARSE time -- BEFORE the workspace is walked or any collector runs -- so a bad
    budget is a ``SystemExit(2)`` usage error with zero side effects: nothing is
    scanned and stdout stays empty, rather than a full listing followed by a late
    complaint. ``int(raw)`` lets a non-integer (e.g. ``abc``, or the float-shaped
    ``1.5``) raise ``ValueError``, which argparse itself converts into the exit-2
    usage error; a parsed ``value < 0`` raises ``ArgumentTypeError`` because a
    negative budget is unsatisfiable in the wrong direction -- no count can ever
    fall below it, so the gate would be armed and permanently red.

    WHY this exists instead of reusing ``_positive_int``: that validator rejects
    ``0``, and ``--fail-over 0`` is a legitimate STRICT mode ("fail if anything at
    all is reported"), not a degenerate view. WHY no non-finite guard -- the one
    thing ``_non_negative_float`` adds: ``int()`` cannot produce ``nan``/``inf`` at
    all (``int("nan")`` raises ``ValueError``), so the hole that validator was
    widened to close does not exist for integers.
    """
    value = int(raw)
    if value < 0:
        raise argparse.ArgumentTypeError(f"must be a non-negative integer (>= 0), got {value}")
    return value


def _non_negative_float(raw: str) -> float:
    """argparse ``type=`` validator: parse a FINITE, NON-negative float (``>= 0``).

    Mirrors ``_positive_int`` for ``watch``'s ``--interval``: it fires at PARSE
    time -- BEFORE any LLM client is built, any collector runs, or any tick is
    rendered -- so a bad ``--interval`` is a ``SystemExit(2)`` usage error with
    zero side effects, never a half-completed run that emits scan #1 then dies on
    the 2nd tick's ``time.sleep`` leaking its builtin ``sleep length must be
    non-negative`` errno string. ``float(raw)`` lets a non-number (e.g. ``abc``)
    raise ``ValueError``, which argparse itself converts into the exit-2 usage
    error; a NON-finite value (``nan``/``inf``/``-inf``) or a parsed
    ``value < 0.0`` raises ``ArgumentTypeError``. The finite check runs BEFORE the
    ``< 0.0`` check, so ``-inf`` is reported as non-finite, not merely negative.

    WHY reject non-finite (iter-40): ``float("nan") < 0.0`` and ``float("inf") <
    0.0`` are BOTH ``False``, so a fat-fingered ``--interval nan``/``inf`` slipped
    the ``< 0.0`` guard and detonated downstream in ``scheduler.run_periodic``'s
    ``time.sleep`` -- rendering scan #1 (a side effect) then leaking a raw builtin
    (``Invalid value NaN`` / ``OverflowError: timestamp out of range``). Rejecting
    non-finite at parse time closes that gap and honors this validator's own
    zero-side-effects contract on the namesake ``watch`` verb.

    WHY ``>= 0.0`` and NOT ``> 0.0`` (do NOT "tighten" this): ``--interval 0`` is a
    LOAD-BEARING legal value pinned by SPEC §4.5 so the offline test-suite can
    drive ``watch`` with a bounded ``--max-scans`` and NO real ``sleep`` wait. A
    zero interval is a supported test-drive knob, not a degenerate input. This is
    ORTHOGONAL to the non-finite rejection above: rejecting ``nan``/``inf`` does
    not touch the ``0``-is-legal rule -- ``0.0`` is finite and ``>= 0.0``.

    WHY an upper bound of ``threading.TIMEOUT_MAX`` (~9.2e9 s): a FINITE value
    past the platform sleep limit (e.g. ``1e10``) passed both checks above, then
    ``time.sleep`` raised ``OverflowError`` AFTER scan #1 rendered -- the same
    side-effect leak the finite check closed. It runs LAST, so ``inf`` is still
    reported as non-finite rather than too large.
    """
    value = float(raw)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"must be a finite number, got {value}")
    if value < 0.0:
        raise argparse.ArgumentTypeError(
            f"must be a non-negative number (>= 0), got {value}"
        )
    if value > threading.TIMEOUT_MAX:
        raise argparse.ArgumentTypeError(
            f"must be at most {int(threading.TIMEOUT_MAX)} seconds, got {value}"
        )
    return value


def _finite_float(raw: str) -> float:
    """argparse ``type=`` validator: parse a FINITE float (any sign, any magnitude).

    Guards the ``--min-weight`` argument of the ``signals`` verb -- the LAST numeric
    CLI arg still declared with a bare ``type=float``. Like its siblings
    (``_positive_int``, ``_non_negative_float``) it fires at PARSE time -- BEFORE any
    collector runs -- so a bad value is a ``SystemExit(2)`` usage error with zero
    side effects. ``float(raw)`` lets a non-number (e.g. ``abc``) raise
    ``ValueError``, which argparse converts into the exit-2 usage error; a NON-finite
    value (``nan``/``inf``/``-inf``) raises ``ArgumentTypeError``.

    WHY reject non-finite (the CLI twin of the iter-40 ``--interval`` guard): every
    signal-weight comparison ``s.weight >= float("nan")`` and ``>= float("inf")`` is
    ``False``, so a fat-fingered ``--min-weight nan``/``inf`` silently filtered OUT
    every signal and printed ``(no signals collected)`` at exit 0 -- a degenerate
    empty result masquerading as success on a workspace that HAS signals. Rejecting
    non-finite at parse time turns that silent no-op into an honest usage error.

    WHY finite-ONLY and NOT range-guarded (contrast ``_non_negative_float``): unlike
    ``--interval`` (a negative sleep is nonsensical), a finite NEGATIVE
    ``--min-weight`` is a legitimate loose lower bound (a "show all" threshold) and a
    finite ``> 1.0`` value is a legitimate impossibly-high bound (an intentionally
    empty view), both accepted per SPEC §4.5. So this returns EVERY finite float
    unchanged -- negatives and large values included -- rejecting only the
    non-finite trio.
    """
    value = float(raw)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"must be a finite number, got {value}")
    return value


def _nonempty_glob(raw: str) -> str:
    """argparse ``type=`` validator: a path glob that is not empty or whitespace-only.

    Guards the ``--exclude-path`` argument of the ``signals`` verb, and is the
    non-numeric sibling of ``_finite_float`` / ``_positive_int``: it fires at PARSE
    time -- BEFORE any collector runs -- so a bad pattern is a ``SystemExit(2)``
    usage error with zero side effects.

    WHY reject empty/whitespace-only rather than accept it as a no-op: an exclusion
    pattern's effect is not statically knowable in general (unlike ``--kind K`` paired
    with a different ``--fail-on-kind V``, which can be proven unreachable), so this
    validator can only catch the ONE case that is provably inert.
    ``fnmatch.fnmatchcase(anything, "")`` is ``False`` for every non-empty path, and a
    whitespace-only pattern cannot match a relpath either, so ``--exclude-path ''``
    would silently exclude NOTHING while reading -- in a hook or a CI step -- exactly
    like an armed filter. A shell that expands an unset variable
    (``--exclude-path "$VENDOR_DIR"``) produces precisely that, and the user would
    inherit a permanently un-narrowed view with no signal that anything was wrong.
    Returning the pattern UNCHANGED (no strip, no normalization) keeps the matcher's
    input verbatim: leading/trailing spaces are legal INSIDE a pattern that also has
    non-space characters, because a filename may legitimately contain them.
    """
    if not raw.strip():
        raise argparse.ArgumentTypeError(
            "must be a non-empty path glob (an empty or whitespace-only pattern "
            "could never match, so it would silently exclude nothing)"
        )
    return raw


def _nonempty_path(raw: str) -> str:
    """argparse ``type=`` validator: a path flag whose value is not the empty string.

    WHY: ``Path("")`` is ``.``, so an unset shell variable (``--slate "$SLATE"`` in a
    cron line) would otherwise silently retarget the verb -- ``runs`` lists the cwd,
    ``trace``/``resume`` look for a checkpoint in ``.``, and ``dispatch``/``explain``
    fall back to the default slate, a file the user never named. Rejecting at PARSE
    time makes it a ``SystemExit(2)`` usage error naming the flag, before any side
    effect. Only ``""`` is refused: a whitespace-only value is a legal filename, and
    ``raw`` is returned UNCHANGED so every downstream path and message is identical.
    """
    if raw == "":
        raise argparse.ArgumentTypeError(
            "must not be empty (an empty path would silently mean '.')"
        )
    return raw


def _at_most_once_error(option_string: str) -> str:
    """The ONE wording a repeated single-valued filter is rejected with.

    Built from the option string, and defined once, so the two ``--kind``
    declarations (``signals`` and ``collectors``) cannot drift apart. Worded to be
    true on BOTH verbs: ``pla collectors`` has no ``--collector`` flag of its own,
    so the union instrument is named as the flag of ``pla signals`` rather than as
    one the failing verb would accept.
    """
    return (
        f"{option_string} may be given at most once -- it is a single-kind filter, "
        "not a repeatable one; to select several kinds use the repeatable "
        "--collector flag of `pla signals` (each collector name maps to exactly "
        "one kind)"
    )


class _AtMostOnceAction(argparse.Action):
    """argparse ``action=``: a SECOND occurrence of a single-valued flag is a usage error.

    Guards ``--kind`` on both ``signals`` and ``collectors``. argparse's default
    ``store`` action is LAST-WINS, so ``--kind todo --kind ci_config`` silently kept
    only ``ci_config`` -- and here that silence was load-bearing rather than
    cosmetic: ``--fail-over N`` budgets the signals the view REPORTS, so a repeated
    ``--kind`` armed a count gate over a view narrower than the operator asked for
    and then exited 0. Measured before this guard existed: four ``--kind`` flags plus
    ``--fail-over 4`` reported ``total 1`` and exited 0. A gate that passes for the
    wrong reason is worse than no gate.

    WHY singular-plus-loud rather than making ``--kind`` repeatable (a union):

    * the union already HAS a spelling -- ``--collector`` is repeatable, and
      name <-> kind is a bijection onto ``SIGNAL_KINDS``, so every kind is
      reachable through the collector that emits it;
    * ``--kind`` is specified as an UPSTREAM filter: only the one collector that
      emits the kind is run, which is why ``--timings`` shows a single row. A
      set-valued ``--kind`` would change that perception cost model, not merely
      widen a display filter;
    * the unreachability proof for ``--kind K`` paired with a DIFFERENT
      ``--fail-on-kind V`` is derived for exactly one kind and would have to be
      re-derived for a set.

    The rejection goes through the owning (sub)parser's ``error()``, so it costs
    exit 2 with argparse's normal ``usage:``/``error:`` stderr and an EMPTY stdout --
    the same shape an unknown kind already produces, and no new exit code. Because
    ``choices`` validation runs BEFORE the action, an unknown value is still
    reported as ``invalid choice`` whichever position it sits in.

    The "already seen" bit lives on the NAMESPACE (the ``dest`` argparse has
    already stored), never on the Action instance: one parser may serve several
    ``parse_args`` calls in the same process, and instance state would leak a
    phantom "second occurrence" into the next parse.
    """

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        # ``default=None`` on both guarded flags is what makes "not None" mean
        # "already given"; ``option_string`` is the spelling the user actually typed.
        if getattr(namespace, self.dest, None) is not None:
            parser.error(_at_most_once_error(option_string or f"--{self.dest}"))
        setattr(namespace, self.dest, values)


def _resolved_for_alias_compare(raw: str) -> Path:
    """One operand of the aliasing compare: the resolved path, or the weaker absolute form.

    WHY :meth:`Path.resolve` is attempted FIRST rather than simply replaced by
    :meth:`Path.absolute`: symlink following is the whole reason the guard exists.
    ``link.json`` and the ``b.json`` it points at are ONE file, and
    :meth:`Path.absolute` cannot see that -- it only prefixes the cwd and normalises
    nothing -- so an unconditional swap would let an aliased pair through into the
    destructive ratchet write the guard is there to stop. Every path the OS can
    resolve therefore still gets the strong comparison, unchanged.

    WHY the fallback cannot reopen that hole: it is reachable ONLY when the OS refuses
    to resolve the path at all -- a symlink loop reports ``OSError`` ``ELOOP``, which
    3.12's ``pathlib`` deliberately re-raises as ``RuntimeError`` while 3.13 does not
    raise -- and in exactly that state the baseline is refused downstream before
    anything is written: ``_load_signal_baseline``'s ``is_file()`` check swallows the
    ``ELOOP`` errno, so the run exits 2 with one ``error: `` line, no run directory and
    no snapshot. Two unresolvable spellings can only compare EQUAL here when they are
    the same string-normalised absolute path, which is still a refusal, never a write.

    WHY it is caught here and not by widening ``main()``'s ``except`` tuple: this call
    site sits BEFORE that boundary on purpose (zero side effects by construction), and
    ``RuntimeError`` there would swallow unrelated programming errors across every verb.
    """
    try:
        return Path(raw).resolve()
    except (OSError, RuntimeError):
        # The OS cannot resolve it; degrade to the spelling-only form so the guard
        # reaches its own verdict instead of raising outside main()'s error boundary.
        return Path(raw).absolute()


def _aliased_ratchet_paths(args: argparse.Namespace) -> tuple[str, str] | None:
    """The typed ``--baseline``/``--snapshot`` spellings when they name ONE file, else None.

    WHY this refusal exists: ``--baseline FILE`` SUBTRACTS every signal FILE already
    records, and ``--snapshot FILE`` WRITES exactly the survivors. Alias the two onto
    one path and the write lands after the read, so the document is replaced by its own
    complement -- and because each invocation reads what the previous one wrote, the
    result ALTERNATES. Measured before this guard existed: one identical
    ``run --baseline b.json --snapshot b.json`` repeated four times moved b.json's
    ``signals`` array 33 -> 0 -> 33 -> 0, every time at exit 0, with the announce line
    flipping between "suppressed 33 of 33" and "suppressed 0 of 33". Silent data loss on
    an even number of runs, at a success exit code no script could branch on.

    WHY it is namespace-driven rather than a per-verb check: the two ``getattr``s make
    the guard a property of the FLAG PAIR, not of any verb, so it holds on ``run`` (the
    only subparser owning both today) and any future verb that gains both -- with no
    second call site to remember. Verbs owning one of the pair are untouched, because a
    missing attribute reads as ``None``.

    WHY resolved paths and not raw strings: ``b.json``, ``./b.json``, ``sub/../b.json``
    and a symlink to ``b.json`` are the same file, and a raw-string compare would pass
    three of those four straight into the destructive write. ``Path.resolve()`` is
    non-strict on 3.12+, so a ``--snapshot`` that does not exist yet still compares
    fine. It resolves symlinks but cannot see two distinct paths HARDLINKED to one
    inode; the guard is deliberately "same resolved path", not "same inode".

    Each operand goes through :func:`_resolved_for_alias_compare`, so a path the OS
    refuses to resolve degrades to its absolute spelling instead of raising -- this call
    site is outside ``main()``'s error boundary, so a raise here would be a traceback.

    Returns the spellings AS TYPED (never the resolved form) so the error message can
    quote what the operator actually wrote.
    """
    baseline = getattr(args, "baseline", None)
    snapshot = getattr(args, "snapshot", None)
    if baseline is None or snapshot is None:
        return None
    if _resolved_for_alias_compare(baseline) != _resolved_for_alias_compare(snapshot):
        return None
    return str(baseline), str(snapshot)


def _aliased_ratchet_error(baseline: str, snapshot: str) -> str:
    """The ONE wording an aliased ``--baseline``/``--snapshot`` pair is rejected with.

    One line, no traceback, and it names BOTH spellings as typed -- when they differ
    (``b.json`` vs ``./b.json``) the operator cannot otherwise see why two arguments
    that look distinct were refused.
    """
    return (
        f"--baseline and --snapshot must name different files: --baseline {baseline} "
        f"and --snapshot {snapshot} resolve to the same path, and --snapshot would "
        "rewrite it with only the signals --baseline did not suppress -- replacing the "
        "document with its own complement, so the answer would flip on every re-run"
    )


# The exit-code contract, written down ONCE here and rendered onto `pla --help`
# by `_exit_code_epilog()` below. The CLI is the surface a scripting consumer
# actually reaches for: someone who wires `pla` into a pre-commit hook, gets a
# non-zero code and runs `pla --help` should learn what it means without leaving
# the tool.
#
# WHY a real constant and NOT `main.__doc__`, which enumerates the same six codes
# as RST bullets: `python -OO` strips docstrings, so a docstring-derived epilog
# would render EMPTY under exactly the lean, scripted invocation most likely to
# branch on an exit code -- a contract that disappears where it matters most. The
# docstring and the README table remain the prose derivations, and
# `tests/test_iter117_behavior.py` is the drift guard that keeps all three
# surfaces agreeing on the code SET.
#
# Each meaning is ONE unwrapped sentence-run; the renderer wraps it at a FIXED
# width, so the block does not vary with the terminal (`COLUMNS`).
_EXIT_CODES: tuple[tuple[int, str], ...] = (
    (0, "success."),
    (
        1,
        "operational fault, or a gate that could not be proven -- a "
        "foreseeable operator or environment error (an unknown --provider, a "
        "malformed slate or checkpoint.json, a missing or malformed "
        "--scripted-responses script, or a model-boundary failure once the "
        "retry budget is spent), or a collector owning a kind armed with "
        "--fail-on-kind degraded mid-scan, so that gate fails closed rather "
        "than certifying a green result it cannot prove. Reported as one "
        "'error: ...' line on stderr, never a traceback.",
    ),
    (
        2,
        "nothing to act on, or the invocation was wrong -- a path you passed "
        "does not exist or is the wrong kind of path (a --slate that is neither "
        "a regular file nor a directory holding a watch --out-dir "
        "slate-<NNN>.json, a --baseline that is missing or not a regular file, "
        "an --out that is a "
        "directory, a --state-dir or --out-dir that is not a directory, a run "
        "--decline file that cannot be read), a malformed --baseline or "
        "--snapshot document (not valid JSON or not one JSON object), a "
        "--run-dir holds no checkpoint.json, a --goal-id or --title matches no "
        "goal in the slate, a resume whose recorded workspace is no longer a "
        "directory, or argparse rejected an unknown flag or an invalid value.",
    ),
    (
        3,
        "BLOCKED by the autonomy contract -- a policy refusal, so --yes does "
        "not help and re-running changes nothing. Rewrite or drop the goal.",
    ),
    (
        4,
        "NEEDS_APPROVAL -- legitimate but sensitive, so it stops and waits for "
        "a person. Re-run the same command with --yes.",
    ),
    (
        5,
        "a gate you armed tripped on a finding -- --fail-on-kind matched at "
        "least one reported signal, --fail-over saw more reported signals "
        "than its budget, verify --fail-on-unresolved could not resolve a "
        "cited source against the snapshot, or diff --fail-on-change saw at "
        "least one added, removed or changed goal, or trend --fail-on-persist "
        "saw a goal persist across at least N ticks. The command itself succeeded and "
        "printed its normal output; the gate names itself on one line on "
        "stderr and stdout is unchanged.",
    ),
)
# Rendered width of the epilog. The raw-description formatter prints the epilog
# VERBATIM, so the wrapping is ours to do -- which is the point: the block is
# width-INDEPENDENT, so `pla --help` reads the same in a narrow terminal and in a
# piped capture. 78 keeps every line inside the conventional 80.
_EPILOG_WIDTH = 78


# The Ctrl-C note rendered ABOVE the ``exit codes:`` block. 130 is a SIGNAL exit
# (128 + SIGINT) that `main` returns for every verb, not a verdict a handler picks,
# so it is a note and NOT an `_EXIT_CODES` row: the 0..5 block below stays the
# byte-identical verdict contract scripters parse, and this section sits before
# it rather than after so that block still runs to EOF. Hard-wrapped by hand, so
# no line starts with a bare integer a code-line parser could misread.
_INTERRUPT_NOTE = (
    "interrupts:\n"
    "  Ctrl-C (SIGINT) ends any verb with one 'interrupted' line on stderr and\n"
    "  exit status 130 (128 + SIGINT, the shell convention), never a traceback."
)


def _exit_code_epilog() -> str:
    """Render `_INTERRUPT_NOTE`, then `_EXIT_CODES` as an ``exit codes:`` section.

    Mirrors argparse's own section shape -- a lowercase ``name:`` heading, then
    two-space-indented items -- so the block reads as part of the help rather
    than an appended footnote. A code is always the FIRST non-whitespace token
    of its line and continuation lines are indented past it, which is what lets
    a reader (or a drift guard) parse the section back into code/meaning pairs.
    """
    lines = [_INTERRUPT_NOTE, "", "exit codes:"]
    for code, meaning in _EXIT_CODES:
        lines.extend(
            textwrap.wrap(
                meaning,
                width=_EPILOG_WIDTH,
                initial_indent=f"  {code}  ",
                subsequent_indent="     ",
                break_long_words=False,
                # Keeps `--fail-on-kind` and `plan->act->check` intact: a flag
                # split across a line break is not greppable by the reader who
                # opened the help precisely to look it up.
                break_on_hyphens=False,
            )
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Assemble the ``pla`` parser with seventeen subcommands and shared globals.

    The provider/scripting/state-dir flags are attached via a parent parser so
    they are accepted AFTER the subcommand (e.g. ``pla run --provider ...``),
    which is how the bundled demo invokes the tool.
    """
    parser = argparse.ArgumentParser(
        prog="pla",
        # HARD-WRAPPED to the exact three lines argparse renders at the
        # conventional 80 columns today, because RawDescriptionHelpFormatter
        # (needed so the epilog's line structure survives) also stops
        # re-wrapping this string. Pinning the wrap is a small upgrade rather
        # than a compromise: the top of `pla --help` becomes width-independent
        # instead of terminal-dependent, which is what a piped capture wants.
        description=(
            "Proactive loop agent: scan a workspace, synthesize a ranked goal slate, gate\n"
            "it for autonomy, and dispatch approved goals into a resilient plan->act->check\n"
            "loop."
        ),
        # TOP-LEVEL only. A subcommand's help stays about that verb's flags; the
        # process-wide exit-code contract belongs where the whole tool is
        # described, and duplicating it onto seventeen subparsers would mean a
        # copy per verb to keep honest.
        epilog=_exit_code_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # Top-level --version short-circuits parsing (argparse's built-in version
    # action prints then raises SystemExit(0)) so it works with NO subcommand,
    # ahead of the required-subparser check below. It lives on the top-level
    # parser -- NOT on globals_ -- so it stays out of every subcommand's help.
    # The version string is sourced once from proactive_loop.__version__ (the
    # single source of truth), never a second hardcoded literal that could drift.
    parser.add_argument("--version", action="version", version=f"pla {__version__}")

    globals_ = argparse.ArgumentParser(add_help=False)
    globals_.add_argument(
        "--provider",
        default=None,
        help="LLM provider: scripted (default, offline) | anthropic | openai | bedrock | ollama | groq | together",
    )
    globals_.add_argument(
        "--scripted-responses",
        default=None,
        help="Path to a JSON script driving the offline scripted provider.",
    )
    globals_.add_argument(
        "--state-dir",
        default=None,
        type=_nonempty_path,
        help="Directory for slates, checkpoints, and run artifacts (default .pla_runs).",
    )
    # Repeatable verbosity dial, on the SHARED globals parent so it is accepted
    # AFTER any subcommand (like --provider). count-action: absent -> 0, -v -> 1,
    # -vv -> 2, ... WHY it lives here and NOT on the top-level parser (where
    # --version is): --version must short-circuit with no subcommand, but -v is a
    # per-run knob every verb inherits. No collision with --version -- that is a
    # long option on the top-level parser only; -v is a short option on the
    # subparsers, and argparse abbreviation applies to long options, never short.
    globals_.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help=(
            "Increase runtime log verbosity on stderr (-v INFO, -vv DEBUG); "
            "surfaces the L0 retry/backoff self-healing as it happens. "
            "Default (absent) is silent and leaves stdout untouched."
        ),
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser(
        "scan", parents=[globals_], help="Scan a workspace and print a ranked goal slate."
    )
    p_scan.add_argument("--workspace", required=True, help="Workspace root to scan.")
    p_scan.add_argument(
        "--out", default=None, help="Where to write the slate JSON (default <state_dir>/slate.json)."
    )
    # --format and --json are ONE knob with two spellings, so they share a dest and
    # live in a mutually exclusive group: passing both is a PARSE-time usage error
    # (exit 2) rather than a silent precedence rule nobody can predict. REGISTRATION
    # ORDER IS LOAD-BEARING, not stylistic: parse_args seeds an action's default only
    # `if not hasattr(namespace, dest)`, so with two actions on dest="format" the
    # FIRST-registered default is the one that survives -- register --format first or
    # a bare `scan` resolves format=None and every existing invocation changes.
    scan_format = p_scan.add_mutually_exclusive_group()
    # choices makes argparse reject an unknown format at PARSE time (outside the
    # main() try), so an invalid value is a SystemExit(2) usage error naming the
    # bad choice -- no client built, no collection run, no slate written. Default
    # table keeps every existing scan invocation byte-for-byte unchanged.
    scan_format.add_argument(
        "--format",
        choices=["table", "json", "markdown", "csv", "html"],
        default="table",
        help=(
            "stdout rendering: table (default, human) | json (one JSON object, no "
            "trailer, pipes cleanly into jq) | markdown (paste-ready GFM table + trailer) "
            "| csv (RFC-4180 data stream, no trailer, opens in Excel / pandas.read_csv) "
            "| html (self-contained escaped HTML table, no trailer, opens in a browser)."
        ),
    )
    # An ALIAS for `--format json`, not a second knob: store_const resolves into the
    # SAME `format` dest, so ZERO rendering code changes and `args.format == "json"`
    # flows through the pre-existing path verbatim. WHY it exists, stated as the DATED
    # measurement it is and NOT as a claim about the current CLI -- AS OF THE COMMIT
    # THAT LANDED THIS ALIAS (factory iter 190): --json was the machine-readable idiom
    # on 14 of the 16 verbs, and `scan` -- the FIRST verb in help order, so the first
    # one a reader tries -- was one of the two that refused it (exit 2, `unrecognized
    # arguments: --json`). This alias closed one of those two, so that 14 was stale the
    # instant it shipped; it is kept because it is the REASON this alias exists, and
    # dated so it can never be misread as a count of today. The exclusion is rejected even
    # when the two spellings AGREE (`--json --format json`), deliberately: accepting
    # the agreeing pair would commit the CLI to a precedence rule the moment they
    # ever differ. argparse names whichever flag it saw SECOND in the error, so the
    # message pair swaps with argv order and only `not allowed with argument` is stable.
    scan_format.add_argument(
        "--json",
        action="store_const",
        const="json",
        dest="format",
        help=(
            "Alias for --format json: emit one JSON object on stdout, no trailer, "
            "pipes cleanly into jq. Mutually exclusive with --format -- passing "
            "both is a usage error (exit 2), even when they agree."
        ),
    )
    # A stdout-view cap on the number of ranked goals printed; the persisted slate
    # is ALWAYS complete (the file is the record, stdout is the view). default=None
    # means "show all", byte-identical to no flag. type=_positive_int rejects
    # --top 0/-1/abc as a PARSE-time usage error (exit 2), mirroring --format choices=
    # fail-fast discipline -- no client, no collection, no slate write.
    p_scan.add_argument(
        "--top",
        type=_positive_int,
        default=None,
        help=(
            "Print only the top-N ranked goals; the written slate is always "
            "complete. A non-positive or non-integer value is a usage error "
            "(exit 2). Default (absent) shows all goals."
        ),
    )
    _add_collector_flag(
        p_scan,
        help=(
            "Restrict synthesis to only the named collector(s); repeatable "
            "(--collector todos --collector git_state). Accepted values are the "
            "live collector names; an unknown name is a usage error (exit 2). "
            "Default (absent) runs all collectors."
        ),
    )
    # The LOCATION-shaped companion to --collector: both are perception INPUT knobs
    # (--top/--format shape the OUTPUT view only) and they compose as a logical AND.
    # Repeatable (action="append") with OR semantics; absent (default None) excludes
    # nothing, so a bare scan is byte-identical to no flag. type=_nonempty_glob is the
    # SAME parse-time validator the signals verb uses, so an empty/whitespace-only
    # pattern is a SystemExit(2) usage error carrying the identical wording and zero
    # side effects -- no client built, no collector run, no slate and no snapshot
    # written -- mirroring the --format/--top/--collector fail-fast discipline.
    #
    # WHY the flag belongs on scan and not on signals alone, which is the whole point:
    # the synthesis prompt is bounded at _MAX_SIGNALS_PER_KIND per kind, so WHICH
    # signals survive is what the model ever sees. signals -- a read-only preview --
    # could already narrow perception by path while scan, the verb that actually feeds
    # synthesis, could not, so a user could tune the preview and carry none of it into
    # the decision that matters. Measured 2026-08-22 against the product workspace: 3
    # of the 8 top `todo` prompt slots were lines from ROADMAP_ARCHIVE.md, the file the
    # roadmap header designates settled history and says never to read wholesale.
    #
    # Applied DOWNSTREAM of _collect (see _cmd_scan), never as upstream pruning, so
    # every collector still RUNS; the difference from signals is only which end it
    # acts on -- there it changes what is REPORTED, here the surviving set is what
    # synthesis and the --snapshot record inherit.
    p_scan.add_argument(
        "--exclude-path",
        action="append",
        default=None,
        type=_nonempty_glob,
        metavar="GLOB",
        dest="exclude_path",
        help=(
            "Keep signals whose path matches this glob OUT OF SYNTHESIS -- the escape "
            "hatch for a vendored, generated, fixture or settled-history tree that is "
            "crowding real findings out of the bounded prompt. Repeatable with OR "
            "semantics (--exclude-path 'vendor/*' --exclude-path '*.min.js'). Matching "
            "is identical to `signals --exclude-path`: CASE-INSENSITIVE, anchored at "
            "the START of the path, tried against the whole path AND against every "
            "ANCESTOR DIRECTORY of it (so a bare directory name excludes that whole "
            "SUBTREE), and a trailing ':LINE' suffix does not defeat it. A signal with "
            "NO path (repo-level perception) is NEVER excluded, not even by '*'. "
            "Composes as a logical AND with --collector. Unlike --top (a view cap) "
            "this narrows the RECORD too: the slate is synthesized from the surviving "
            "signals and --snapshot writes exactly them. An empty pattern is a usage "
            "error (exit 2)."
        ),
    )
    # Persist the PERCEPTION the slate was synthesized from. scan-only and absent by
    # default, so a bare scan is byte-identical (no trailer, no extra stdout). The
    # document is `signals --json`-shaped, which makes it directly loadable as a
    # `signals --baseline` ratchet -- see _write_snapshot_document for why the shared
    # builder (not model_dump) is what buys that plus determinism.
    p_scan.add_argument(
        "--snapshot",
        default=None,
        metavar="FILE",
        help=(
            "Also write the collected workspace snapshot to FILE as one JSON "
            "document ({workspace_root, signals[]}, the same shape `signals "
            "--json` emits, no timestamps), so the slate ships with the evidence "
            "it was synthesized from. The file is directly usable as a `signals "
            "--baseline` document. Default (absent) writes nothing."
        ),
    )
    # The READ half of --snapshot: that document is the only record of what a slate was
    # synthesized FROM, and before this flag it could be diffed but never re-fed. scan-only
    # (run/signals/watch share a different _collect seam and are untouched) and absent by
    # default, so a bare scan is byte-identical. A bare string, not `type=Path`, like every
    # other file-taking flag here: the handler builds the Path, so the guard order in
    # _cmd_scan (workspace -> flag conflict -> output targets -> input document) stays the
    # single place that decides which fault is reported first.
    p_scan.add_argument(
        "--from-snapshot",
        default=None,
        metavar="FILE",
        dest="from_snapshot",
        help=(
            "Replay the recorded perception in FILE instead of walking --workspace: "
            "FILE is a document `pla scan --snapshot FILE` wrote ({workspace_root, "
            "signals[]}), and the slate is synthesized from exactly the signals it "
            "records, so a scan can be re-examined against the evidence a previous "
            "scan saved instead of a workspace that has moved since (synthesis is "
            "still a live LLM call -- only perception is replayed). No collector runs, "
            "so pairing it with --collector is a usage error (exit 2); --exclude-path "
            "still narrows the replayed signals and --snapshot still records exactly "
            "the survivors. A missing or malformed document is a usage error (exit 2) "
            "reported before any client, slate or snapshot exists. Default (absent) "
            "collects from the workspace."
        ),
    )
    p_scan.set_defaults(func=_cmd_scan)

    p_dispatch = sub.add_parser(
        "dispatch", parents=[globals_], help="Dispatch one goal from a saved slate."
    )
    # `--slate` is OPTIONAL, mirroring `explain`: omitted, it resolves to the
    # `<state_dir>/slate.json` that `scan`/`run` just wrote, so the approve-then-act arc
    # needs no pasted path. The goal SELECTOR stays required -- defaulting the file is
    # safe, guessing the goal would not be. `verify --slate` stays required.
    p_dispatch.add_argument(
        "--slate",
        default=None,
        type=_nonempty_path,
        help=(
            "Path to a slate JSON from `scan` (default <state_dir>/slate.json, the "
            "file `scan`/`run` write; the resolved default is echoed on stderr). A "
            "`watch --out-dir` directory resolves to its newest slate-<NNN>.json."
        ),
    )
    p_dispatch.add_argument(
        "--goal-id",
        default=None,
        help="Id of the goal to dispatch (exactly one of --goal-id or --title is required).",
    )
    p_dispatch.add_argument(
        "--title",
        default=None,
        help=(
            "Title of the goal to dispatch, instead of --goal-id (exclusive with it). "
            "Normalized exact title match: both sides are compared strip().lower(), "
            "never as a prefix, substring or fuzzy guess; if two goals share a "
            "normalized title the first one in the slate wins."
        ),
    )
    p_dispatch.add_argument(
        "--yes",
        action="store_true",
        help="Confirm dispatch of a goal that needs approval (never overrides BLOCKED).",
    )
    # --dry-run and --json are MUTUALLY EXCLUSIVE, and that is a DESIGN decision rather
    # than a limitation: `dispatch --json` publishes ONE document whose nine keys are
    # ALWAYS present (`_dispatched_json_payload`, "so a consumer can index without .get
    # gymnastics"), so a preview -- which has no run -- could only enter that schema by
    # nulling keys the contract guarantees, or by publishing a SECOND differently-shaped
    # document on one verb's stdout. Both are refused; a machine-readable preview is a
    # separate feature whose key set deserves designing rather than back-fitting.
    #
    # WHY the pair is rejected in the HANDLER instead of by an
    # `add_mutually_exclusive_group()` here, which is the shorter spelling: an
    # exclusive-group `--json` is reserved for `scan` ALONE, and that is a DERIVED
    # invariant two shipped oracles enforce over every verb's usage line
    # (tests/test_iter190_behavior.py, tests/test_iter191_behavior.py). It is reserved
    # for a reason -- on `scan`, `--json` is an ALIAS sharing `--format`'s dest, so the
    # group states "one knob, two spellings", whereas on every other verb `--json` is an
    # INDEPENDENT flag. Grouping it here would make dispatch's usage line assert a
    # relationship these two flags do not have. `_cmd_dispatch` therefore refuses the
    # pair exactly as `_cmd_diff` refuses `--dir` with `--old/--new`: exit 2 on stderr
    # before any filesystem probe, so stdout stays EMPTY and nothing is half-executed.
    p_dispatch.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Preview only: re-gate the goal, then print what dispatching it WOULD do "
            "(the gate decision and reason, the resolved workspace root, the run dir "
            "it would be written under, and a paste-ready real command) and STOP -- the "
            "goal is NOT executed, NO run directory is created, and no provider is "
            "needed. Refusals still win: BLOCKED is still exit 3 and a goal needing "
            "approval is still exit 4 without --yes."
        ),
    )
    p_dispatch.add_argument(
        "--json",
        action="store_true",
        help=(
            "Emit the dispatched run as one JSON object on stdout; the human "
            "summary goes to stderr. Stdout stays EMPTY on every refusal."
        ),
    )
    p_dispatch.set_defaults(func=_cmd_dispatch)

    p_run = sub.add_parser(
        "run",
        parents=[globals_],
        help="Scan then auto-dispatch only the single top AUTO_DISPATCH goal.",
    )
    p_run.add_argument("--workspace", required=True, help="Workspace root to scan.")
    p_run.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Preview only: scan + gate + write the slate, print the single goal "
            "`run` WOULD auto-dispatch (with a paste-ready `pla dispatch` command), "
            "then STOP before executing the loop -- no run dir, no loop iteration."
        ),
    )
    # The L1 loop budget, on the one verb that RUNS a loop. Until now it was
    # REPORTABLE but not SETTABLE: `config --json` publishes both budgets and `run
    # --json` publishes what a run SPENT, yet the only way to SET either was a PLA_*
    # env var -- a global, invisible mutation of the caller's shell -- and `--dry-run`
    # runs ZERO iterations, so there was no way to ask for a BOUNDED REAL run at all.
    #
    # WHY here and not on `globals_`: the four zero-input catalog verbs (`tools`,
    # `providers`, `collectors`, `policy`) would inherit a budget flag their contract
    # pins INERT, which is a promise the CLI cannot keep. `dispatch`/`resume` run loops
    # too and are a defensible follow-up, but each is a separate Settings consumer.
    #
    # WHY default=None rather than 8/24: `_settings` hands every flag to
    # `Settings.from_env`, whose documented contract DROPS a None override, so an
    # unspecified flag never clobbers PLA_MAX_ITERATIONS/PLA_MAX_LLM_CALLS or the field
    # default. Spelling the numbers here would make the flag beat the env ALWAYS.
    #
    # WHY type=_positive_int and not the model's own ge=1 bound: `Settings`' fields are
    # `Field(ge=1)`, but pydantic's ValidationError IS a ValueError, so a `0` reaching
    # the model would surface through main()'s (LLMError, ValueError, OSError) handler
    # as the vendor's multi-line dump -- the [type=greater_than_equal] taxonomy, the
    # input_value= echo and the errors.pydantic.dev URL this CLI closes everywhere else
    # (see sanitize_validation_error). Reusing the shipped argparse validator `scan
    # --top` and `watch --max-scans` already carry rejects a bad value at PARSE time
    # instead: exit 2, one usage line, before any client is built, any collector runs
    # or any run dir exists.
    p_run.add_argument(
        "--max-iterations",
        default=None,
        type=_positive_int,
        metavar="N",
        help=(
            "Bound this run's dispatched loop to at most N PLAN/ACT/CHECK iterations, "
            "overriding PLA_MAX_ITERATIONS (default 8). Absent leaves the environment "
            "or built-in default in force. Must be >= 1; anything else is a usage "
            "error (exit 2) at parse time."
        ),
    )
    p_run.add_argument(
        "--max-llm-calls",
        default=None,
        type=_positive_int,
        metavar="N",
        help=(
            "Bound this run's dispatched loop to N LLM calls across its PLAN/CHECK "
            "steps, overriding PLA_MAX_LLM_CALLS (default 24). This is the L1 "
            "backstop, checked before each PLAN: an iteration that starts below N "
            "still makes its CHECK call, so a run can end one iteration's calls "
            "(PLAN+CHECK) past N. The scan's own synthesize call is not counted "
            "against it. Absent leaves the environment or built-in default in "
            "force. Must be >= 1; anything else is a usage error (exit 2) at parse "
            "time."
        ),
    )
    p_run.add_argument(
        "--max-seconds",
        default=None,
        type=_positive_float,
        metavar="N",
        help=(
            "Stop this run's dispatched loop once it has been executing for N "
            "seconds, overriding PLA_MAX_SECONDS (default: no ceiling). Checked "
            "before each PLAN; retry backoff is also capped by the ceiling, and a "
            "transient failure once it has passed stops the run. Absent "
            "leaves the environment or built-in default in force. Must be > 0; "
            "anything else is a usage error (exit 2) at parse time."
        ),
    )
    p_run.add_argument(
        "--json",
        action="store_true",
        help="Emit the run result as one JSON object on stdout; the human progress goes to stderr.",
    )
    # Same PERCEPTION record scan writes (#200), on the one verb any gate site
    # actually invokes: `run` is `make demo` and every CI demo step, so without this
    # the slate this repo publishes about itself cannot be handed to `verify` at all
    # -- and README's `verify` contract forbids substituting a fresh re-scan, because
    # several collectors are mtime-driven so a second collect answers a different
    # question. Absent by default, so every existing `run` stays byte-identical.
    p_run.add_argument(
        "--snapshot",
        default=None,
        metavar="FILE",
        # Deliberately does NOT spell the literal `--json` (scan's twin help does):
        # test_iter158's run-help oracle locates the --json entry with
        # rindex("--json"), so any LATER option whose prose names that flag becomes
        # the match and the oracle grades the wrong help string. Same idea is stated
        # here as "the shape the signals verb publishes".
        help=(
            "Also write the workspace snapshot this run perceived to FILE as one "
            "JSON document ({workspace_root, signals[]}, the same shape the "
            "`signals` verb publishes, no timestamps), so the slate ships with the "
            "evidence it was synthesized from and is directly checkable by `pla "
            "verify --slate ... --snapshot FILE`. Default (absent) writes nothing."
        ),
    )
    _add_collector_flag(
        p_run,
        help=(
            "Restrict perception to only the named collector(s); repeatable "
            "(--collector todos --collector git_state). Accepted values are the "
            "live collector names; an unknown name is a usage error (exit 2). "
            "Default (absent) runs all collectors."
        ),
    )
    # The LOCATION-shaped companion to that allowlist, completing the pair `scan` and
    # `signals` already carry. WHY it lands on `run` last and still matters: --collector
    # narrows WHICH collector may speak, this narrows WHERE any of them may speak from,
    # and on the one verb that ACTS a mis-scoped perception causes an unattended L1
    # execution against a vendored or generated subtree rather than a merely wrong
    # report. A user who armed --exclude-path on `scan` and then reached for `run`
    # silently lost the scoping until now -- the same "reached for it and lost it"
    # defect the --collector row above fixed for the other half.
    #
    # Repeatable (action="append") with OR semantics; absent (None or []) keeps a bare
    # `run` byte-identical. type=_nonempty_glob is the SAME validator both shipped
    # callers use, so an empty pattern is a PARSE-time usage error (exit 2) here too.
    p_run.add_argument(
        "--exclude-path",
        action="append",
        default=None,
        type=_nonempty_glob,
        metavar="GLOB",
        dest="exclude_path",
        # Deliberately does NOT spell the literal `--json`, for the reason recorded at
        # --snapshot above: test_iter158's run-help oracle locates the --json entry with
        # rindex("--json"), so a LATER option whose prose names that flag becomes the
        # match and the oracle grades the wrong help string. `scan`'s twin help may
        # spell it because no oracle scans `scan --help` that way; this one may not.
        help=(
            "Keep signals whose path matches this glob OUT OF PERCEPTION -- the escape "
            "hatch for a vendored, generated, fixture or settled-history tree, and the "
            "way to stop this verb ACTING on one. Repeatable with OR semantics "
            "(--exclude-path 'vendor/*' --exclude-path '*.min.js'). Matching is "
            "identical to `scan --exclude-path`: CASE-INSENSITIVE, anchored at the "
            "START of the path, tried against the whole path AND against every ANCESTOR "
            "DIRECTORY of it (so a bare directory name excludes that whole SUBTREE), "
            "and a trailing ':LINE' suffix does not defeat it. A signal with NO path "
            "(repo-level perception) is NEVER excluded, not even by '*'. Composes as a "
            "logical AND with --collector: every collector still RUNS and this subtracts "
            "by LOCATION afterwards. It narrows the RECORD too -- the slate is "
            "synthesized from the surviving signals and --snapshot writes exactly them "
            "-- and the narrowing is reported on this run's own output. An empty "
            "pattern is a usage error (exit 2)."
        ),
    )
    # The INSTANCE-shaped third member of this verb's perception trio, and the one that
    # CLOSES it: --collector narrows WHICH collector may speak, --exclude-path narrows
    # WHERE any of them may speak from, and this narrows to what is NEW -- "you already
    # know about this one". WHY it matters most on `run` rather than on a report: this is
    # the verb that ACTS, and its auto-dispatch gate picks the TOP of the ranked slate,
    # so on a real repo 30 long-settled TODOs outrank the one thing that changed today
    # and the L1 execution goes to the wrong work. The ratchet itself already shipped,
    # but only where it could edit a LISTING, so its effect evaporated the moment the
    # user reached for the verb that synthesizes and dispatches -- the same "reached for
    # it and lost it" defect the two rows above fixed for source and location.
    #
    # Single-value (NOT action="append"), matching the shipped `signals` twin: passing it
    # twice keeps the LAST path, because a second baseline is a replacement rather than
    # another clause. Absent (default None) keeps a bare `run` byte-identical.
    #
    # CONSUME-only, so this verb gains no second output contract: the document is
    # bring-your-own, and `run --snapshot FILE` / `scan --snapshot FILE` already write
    # exactly the schema this reads (see _write_snapshot_document), so the round trip is
    # between two shipped flags and there is no new file format.
    p_run.add_argument(
        "--baseline",
        default=None,
        metavar="FILE",
        dest="baseline",
        # Deliberately spells NEITHER the literal `--json` NOR the literal
        # `--exclude-path`, and both bans are load-bearing rather than stylistic: this
        # entry is appended to the SAME `run --help` string two shipped oracles grade by
        # LAST occurrence. tests/test_iter158_behavior.py::test_b09_run_help_documents_json
        # locates the --json entry with rindex("--json") and grades the 240 chars after
        # it, and tests/test_iter227_behavior.py::test_b11_help_documents_the_flag_without_naming_json
        # locates the location filter's entry with rindex on its name and grades
        # everything after it -- so naming either flag here would silently move a green
        # test onto the wrong prose. The producer is therefore named as the verb form
        # (`pla run --snapshot FILE`), which teaches the round trip without spelling a
        # banned token, and the sibling filters are referred to by ROLE, not by name.
        help=(
            "Hide every signal already recorded in FILE, a document you saved earlier "
            "with `pla run --snapshot FILE` or `pla scan --snapshot FILE` -- so the "
            "ranked slate this verb synthesizes, and the one goal it may auto-dispatch, "
            "are built only from what is NEW since that snapshot. A signal's identity is "
            "the six published keys (source, kind, summary, detail, path, weight); extra "
            "keys are ignored, and differing in ANY one key (including weight) makes it a "
            "different signal. Suppression is set-based, so one FILE entry hides every "
            "live signal matching it. Single-value: passing it twice keeps the LAST FILE. "
            "Composes as a logical AND with the collector allowlist and the path "
            "exclusions -- every collector still RUNS and this subtracts by IDENTITY "
            "afterwards. It narrows the RECORD too: the slate is synthesized from the "
            "survivors, --snapshot writes exactly them, and the suppression is reported "
            "on this run's own output. STALENESS FAILS TOWARD REPORTING -- a FILE entry "
            "that no longer matches produces noise, never a missed finding. An empty "
            "'signals' array is valid and suppresses nothing. A missing or malformed FILE "
            "(not JSON, not an object, no 'signals' array, or an entry missing one of the "
            "six keys) is a usage error (exit 2) reported before anything is collected. "
            "Default (absent) hides nothing."
        ),
    )
    # The L1 -> L2 feedback edge for the one verb that ACTS: without it `run` cannot see
    # its own finished work, the synthesizer re-proposes a completed goal at the same
    # rank, and a cron'd `pla run` re-spends its loop budget (and re-runs ACT tools) on
    # it every tick. Opt-in (store_true, default False) so a bare `run` stays
    # byte-identical. Placed AFTER --baseline so the rendered usage keeps
    # "[--baseline FILE]" where the shipped oracles look for it. Its help names no other
    # flag: sibling oracles grade `run --help` by the LAST occurrence of a flag name.
    p_run.add_argument(
        "--skip-done",
        action="store_true",
        default=False,
        dest="skip_done",
        help=(
            "Do not auto-dispatch a goal whose title (compared stripped and "
            "case-insensitively) already has a run with status 'done' under the state "
            "dir; act on the next eligible auto-approved goal instead, or on none. Only "
            "'done' suppresses -- a failed, budget-exhausted, running or pending run, "
            "or an unreadable checkpoint, suppresses nothing. Each skip prints one "
            "'skipped (already done): TITLE -> RUN_ID' line. Default off."
        ),
    )
    # The user's "I looked at this goal and do not want it" -- the third autonomy answer
    # beside sensitive_categories ("always ask") and --skip-done ("never re-run what is
    # done"). Filtered at SELECTION, never at synthesis, so the slate still records every
    # goal that was perceived and each decline stays visible on every run via its skip
    # line. Placed AFTER --skip-done so the rendered usage keeps "[--skip-done]" where the
    # shipped oracles look for it; its help names no other flag for the same
    # last-occurrence reason as the entry above.
    p_run.add_argument(
        "--decline",
        default=None,
        metavar="FILE",
        dest="decline",
        help=(
            "Never auto-dispatch a goal whose title is listed in FILE, one title per line, "
            "compared stripped and case-insensitively; blank lines and lines starting "
            "with '#' are ignored. Act on the next eligible auto-approved goal instead, "
            "or on none. Each skip prints one 'skipped (declined): TITLE' line; the slate "
            "itself is still written unfiltered. A missing FILE, or one that is not a "
            "regular file, is a usage error (exit 2) reported before anything is "
            "collected. Default (absent) declines nothing."
        ),
    )
    p_run.set_defaults(func=_cmd_run)

    p_resume = sub.add_parser(
        "resume", parents=[globals_], help="Resume a checkpointed run from its run dir."
    )
    p_resume.add_argument(
        "--run-dir",
        required=True,
        type=_nonempty_path,
        help=(
            "A run-<id> directory to resume, or the bare run id `runs` prints "
            "(resolved under the state dir when no such path exists)."
        ),
    )
    p_resume.add_argument(
        "--json",
        action="store_true",
        help="Emit the resumed run as one JSON object on stdout; the human summary goes to stderr.",
    )
    p_resume.set_defaults(func=_cmd_resume)

    # `runs` inherits the same globals (parents=[globals_]) so it accepts
    # --state-dir; --provider/--scripted-responses are accepted but inert (the
    # handler builds no LLMClient). This is what makes it a zero-config,
    # LLM-free lister that also surfaces the --run-dir value `resume` needs.
    p_runs = sub.add_parser(
        "runs",
        parents=[globals_],
        help=(
            "List past dispatched runs under the state dir (LLM-free; read-only "
            "unless you opt into --prune --yes, which deletes the runs it lists)."
        ),
    )
    p_runs.add_argument(
        "--json",
        action="store_true",
        help="Emit the run list as a JSON array instead of the human table.",
    )
    p_runs.add_argument(
        "--status",
        default=None,
        dest="status",
        metavar="STATUS",
        # Choices are derived from the LIVE RunStatus enum (not a hardcoded
        # literal) so they can never drift from the statuses runs actually persist.
        choices=sorted(s.value for s in RunStatus),
        help=(
            "Narrow the listing to runs whose persisted status equals STATUS "
            "(one of the RunStatus values). Composes with --goal, --older-than, "
            "--json, --summary, --prune."
        ),
    )
    # The product's first retention operation (ROADMAP #123), and its first
    # destructive path outside the L1 sandbox -- so it is a FLAG on the existing
    # lister, not a new verb: `--prune` deletes exactly the set `runs` would have
    # listed, reusing --status as its selector, which makes "what will be deleted"
    # answerable by a read-only command the user already knows.
    p_runs.add_argument(
        "--prune",
        action="store_true",
        help=(
            "Delete the selected run dirs instead of listing them. DRY RUN BY "
            "DEFAULT: without --yes it reports what it WOULD remove, deletes "
            "nothing, and exits 0. Selection is the listing's own -- --status, "
            "--goal and --older-than narrow it identically -- and composes with "
            "--json."
        ),
    )
    # Same "opt in to the consequential action" idiom as `dispatch --yes`, and
    # deliberately inert on its own: `runs --yes` without --prune still just lists.
    p_runs.add_argument(
        "--yes",
        action="store_true",
        help="Confirm the deletion for --prune (inert without it); mirrors dispatch --yes.",
    )
    # The AGGREGATE twin of the listing, mirroring `signals --summary`: the two
    # persisted resilience counters (retries, parse_errors) are readable only per
    # row, so "how throttle- or garbage-pressured was this fleet?" needed `--json`
    # piped through jq. --summary collapses the SAME selected rows (--status,
    # --goal and --older-than narrow it identically) to one count + per-status
    # histogram + four sums; it never changes WHICH runs are selected, only how
    # they are rendered. Refused with --prune inside _cmd_runs (exit 2): a summary
    # of a deletion has no meaning, and an argparse exclusive group would hide
    # the reason.
    p_runs.add_argument(
        "--summary",
        action="store_true",
        help=(
            "Print one aggregate of the selected runs instead of the per-run "
            "listing: run count, per-status histogram, and summed iterations/"
            "artifacts/retries/parse_errors. Composes with --status, --goal, "
            "--older-than (same selection). With --json emits one {runs, "
            "by_status, iterations, artifacts, retries, parse_errors} object; "
            "otherwise two human lines. Cannot be combined with --prune (exit 2)."
        ),
    )
    p_runs.add_argument(
        "--goal",
        default=None,
        dest="goal",
        metavar="TITLE",
        help=(
            "Narrow the listing to runs whose persisted goal title contains "
            "TITLE (case-insensitive substring match). Composes with --status, "
            "--json, --summary, --prune."
        ),
    )
    # Age-based retention (the axis `--prune` lacked): reads the persisted
    # RunState.created_at, so it needs no new state. A run that cannot be dated
    # (missing/corrupt checkpoint) is EXCLUDED, so a prune never deletes it.
    p_runs.add_argument(
        "--older-than",
        default=None,
        dest="older_than",
        type=_positive_float,
        metavar="DAYS",
        help=(
            "Narrow the listing to runs whose checkpoint created_at is more than "
            "DAYS days ago (a positive number; fractions allowed). A run without "
            "a readable checkpoint is excluded. Composes with --status, --goal, "
            "--json, --summary, --prune."
        ),
    )
    p_runs.set_defaults(func=_cmd_runs)

    # `explain` mirrors `dispatch`'s slate input but runs nothing: it inherits the
    # globals (so `--provider`/`--scripted-responses` are accepted but inert -- it
    # builds no LLMClient) and prints a full, LLM-free gate-decision audit. WITH
    # `--goal-id` it audits ONE goal; OMIT `--goal-id` and it audits the WHOLE slate
    # in ranked order (one block per goal / a JSON array), so a script or CI can
    # answer the slate-level safety question in one call. Nothing is required:
    # `--slate` defaults to `<state_dir>/slate.json` -- the file `scan`/`run` write by
    # default -- so `pla scan` then `pla explain` works with no paths, and `--goal-id`
    # is optional (there is still no implicit "explain the top goal").
    p_explain = sub.add_parser(
        "explain",
        parents=[globals_],
        help="Audit gate decisions from a saved slate: one goal (--goal-id) or the whole slate (read-only, LLM-free).",
    )
    p_explain.add_argument(
        "--slate",
        default=None,
        type=_nonempty_path,
        help=(
            "Path to a slate JSON from `scan` (default <state_dir>/slate.json). A "
            "`watch --out-dir` directory resolves to its newest slate-<NNN>.json."
        ),
    )
    p_explain.add_argument(
        "--goal-id",
        required=False,
        default=None,
        help="Id of the goal to explain; omit --goal-id to audit every ranked goal in the slate.",
    )
    # Mirrors runs/trace/signals: a default-off boolean that swaps the human audit
    # block(s) for JSON. It is applied AFTER the exit-2/exit-1 guards in
    # _cmd_explain, so it selects a rendering only and never perturbs the exit-code
    # contract. Single-goal --json is ONE object; whole-slate --json is a JSON ARRAY.
    p_explain.add_argument(
        "--json",
        action="store_true",
        help="Emit the gate audit as JSON: one object for --goal-id, or a JSON array for the whole slate.",
    )
    p_explain.set_defaults(func=_cmd_explain)

    # `verify` closes the TRUST half of the transparency arc. iter-161 shipped
    # `scan --snapshot FILE`, which records what the collectors PERCEIVED, and
    # nothing read it back -- so a goal's free-text `sources` (a field the
    # synthesizer prompt asks the MODEL to fill) was indistinguishable from a
    # fabrication. This is that document's missing consumer. Like `explain`/`trace`
    # it inherits the globals so --provider/--scripted-responses/--state-dir are
    # accepted but INERT: the handler builds no LLMClient and runs no collector.
    # BOTH paths are required -- there is no default snapshot location, and
    # guessing one would silently verify a slate against a document it was never
    # synthesized from, which is worse than refusing. Deliberately REPORTING-ONLY
    # at exit 0: several collectors are mtime-driven, so an unresolved source can
    # mean staleness rather than fabrication; a gate is a separate roadmap row.
    p_verify = sub.add_parser(
        "verify",
        parents=[globals_],
        help="Resolve each goal's cited sources against a saved scan snapshot and report the unresolved ones (read-only, LLM-free).",
    )
    p_verify.add_argument(
        "--slate",
        required=True,
        type=_nonempty_path,
        help=(
            "Path to a slate JSON from `scan`, or a `watch --out-dir` directory "
            "(resolves to its newest slate-<NNN>.json)."
        ),
    )
    p_verify.add_argument(
        "--snapshot",
        required=True,
        help="Path to the snapshot document `scan --snapshot FILE` wrote alongside that slate.",
    )
    p_verify.add_argument(
        "--json",
        action="store_true",
        help="Emit the verification as ONE JSON object instead of the human blocks.",
    )
    # OPT-IN enforcement -- the half row #201 deliberately deferred, and the reason it
    # is a flag rather than the default is unchanged: several collectors are
    # mtime-driven, so an unresolved source can mean staleness. `store_true` is
    # idempotent, so unlike `--fail-on-kind` this needs no `_AtMostOnce` action -- a
    # repeated flag cannot ask for two different things.
    p_verify.add_argument(
        "--fail-on-unresolved",
        action="store_true",
        help="Exit 5 instead of 0 when at least one cited source is unresolved (the report is unchanged).",
    )
    p_verify.set_defaults(func=_cmd_verify)

    # `trace` renders ONE dispatched run's persisted PLAN->ACT->CHECK transcript
    # from its checkpoint. Like `runs`/`explain` it inherits the globals so
    # --provider/--scripted-responses are accepted but inert -- it builds no
    # LLMClient, so a fresh clone can inspect what a finished run did with zero
    # provider config. --run-dir is optional, unlike `resume`: tracing is
    # read-only, so defaulting to the newest run cannot do harm, while resuming the
    # wrong run would. --json swaps the truncated human transcript for a full,
    # machine-parseable array of steps.
    p_trace = sub.add_parser(
        "trace",
        parents=[globals_],
        help="Render one run's PLAN/ACT/CHECK step transcript from its checkpoint (read-only, LLM-free).",
    )
    p_trace.add_argument(
        "--run-dir",
        type=_nonempty_path,
        help=(
            "A run-<id> directory to trace, or the bare run id `runs` prints (resolved "
            "under the state dir when no such path exists; default: the newest run "
            "under the state dir, by checkpoint created_at)."
        ),
    )
    p_trace.add_argument(
        "--json",
        action="store_true",
        help="Emit the step transcript as a JSON array (full, untruncated output) instead of the human block.",
    )
    p_trace.set_defaults(func=_cmd_trace)

    # `signals` prints the raw ContextSignals the collectors perceive for a
    # workspace -- the FIRST stage of the pipeline, which every other verb hides
    # behind a synthesize call. Like `runs`/`explain`/`trace` it inherits the
    # globals so --provider/--scripted-responses/--state-dir are accepted but
    # INERT: the handler builds no LLMClient, so a fresh clone can inspect what
    # the scout sees with zero provider wiring and without paying for an LLM call.
    # --workspace is required (mirrors scan/run); --json swaps the grouped human
    # view for one machine-parseable object; --kind narrows to one collector kind
    # (registry-validated, see below).
    p_signals = sub.add_parser(
        "signals",
        parents=[globals_],
        help="Print the raw context signals the collectors perceive (read-only, LLM-free).",
    )
    p_signals.add_argument("--workspace", required=True, help="Workspace root to inspect.")
    p_signals.add_argument(
        "--json",
        action="store_true",
        help="Emit the signals as one JSON object instead of the grouped human view.",
    )
    # --kind is VALIDATED against the live signal-kind registry rather than left
    # free-form. Before this, an unknown kind was byte-identical to a genuinely
    # quiet workspace -- exit 0 plus `(no signals collected)` in the human view,
    # `[]` under --json, `total 0` under --summary -- so a typo read as "nothing
    # to see here" on the one surface whose entire job is reporting what was
    # perceived. `todos` is the natural typo, not a contrived one: the COLLECTOR
    # is named `todos` while the KIND is `todo` (same near-miss for notes/note,
    # git_activity/git_commit, filesystem/recent_file). choices= turns that into
    # a PARSE-time usage error (exit 2) that names the rejected value and lists
    # every accepted kind, before any collection runs, and it makes `signals
    # --help` enumerate the vocabulary -- which until now was learnable only by
    # reading src/. This also makes --kind consistent with --collector, the only
    # other value-taking filter here, which has always validated this way.
    # Deliberately NO metavar: the enumerated choices in --help ARE the reference.
    # Also AT MOST ONCE (_AtMostOnceAction): a repeat used to last-win in silence,
    # which armed --fail-over over a view narrower than the operator asked for.
    p_signals.add_argument(
        "--kind",
        default=None,
        choices=SIGNAL_KINDS,
        action=_AtMostOnceAction,
        help=(
            "Show only signals of this collector-defined kind. Accepted values "
            "are exactly the live signal kinds (argparse enumerates them in "
            "braces); an "
            "unknown kind is a usage error (exit 2) at PARSE time, before any "
            "collection runs -- never a silently empty listing. Composes as a "
            "logical AND with --collector/--min-weight. This is an UPSTREAM "
            "filter like --collector, not a display-only one: only the "
            "collector that emits this kind is run, so --timings shows one "
            "row and the scan costs what that one collector costs. Default "
            "(absent) shows every kind. This flag may be given at most once: a "
            "second --kind is a usage error (exit 2), never a last-wins "
            "narrowing -- to select several kinds use the repeatable --collector "
            "flag (each collector name maps to exactly one kind)."
        ),
    )
    p_signals.add_argument(
        "--min-weight",
        type=_finite_float,
        default=None,
        help=(
            "Show only signals whose relevance weight is >= this value (inclusive "
            "lower bound). Composes with --kind as a logical AND; omit for no "
            "threshold. The value must be FINITE: nan/inf/-inf are a usage error "
            "(exit 2), but a finite negative or > 1.0 value is accepted. A "
            "non-numeric value is also an argparse usage error (exit 2)."
        ),
    )
    _add_collector_flag(
        p_signals,
        help=(
            "Restrict inspection to only the named collector(s); repeatable "
            "(--collector todos --collector git_state). Accepted values are the "
            "live collector names; an unknown name is a usage error (exit 2). "
            "Composes as a logical AND with --kind/--min-weight. "
            "Default (absent) inspects all collectors."
        ),
    )
    # An AGGREGATE view knob (default off): the three prior knobs
    # (--kind/--min-weight/--collector) all FILTER the per-signal listing, but
    # there was no way to ask "how many of each KIND is this workspace
    # surfacing?" without eyeballing a long list. --summary swaps the listing
    # for a per-kind COUNT rollup (kind -> count + a trailing total) over the
    # SAME selected list, so it composes as a logical AND with the filters and
    # never changes WHICH signals are selected -- only how they are rendered.
    p_signals.add_argument(
        "--summary",
        action="store_true",
        help=(
            "Print a per-kind COUNT rollup (kind -> count, plus a trailing "
            "total) of the selected signals instead of the per-signal listing. "
            "Composes with --kind/--min-weight/--collector (same selection). "
            "With --json emits one {workspace_root, summary, total} object; "
            "otherwise a human count table (kinds ascending, 'total N' last)."
        ),
    )
    # The product's FIRST enforcement knob, and the reason it lives here: every
    # other flag on this verb changes WHAT IS PRINTED, so `signals` could report a
    # committed `.env` and still exit 0 -- byte-identical, to a pre-commit hook or a
    # CI step, to a pristine tree. Exit status is the only channel those callers can
    # read, so gating had to be an exit-code change, not a rendering change.
    # Repeatable (action="append") with OR semantics; choices come from the LIVE
    # SIGNAL_KINDS registry (never a literal) so an unknown kind is a PARSE-time
    # usage error (exit 2) before any collection runs -- the same contract --kind
    # already has, and deliberately NO metavar so the enumerated choices in --help
    # ARE the reference. The gate reads the SELECTED signals (post
    # --kind/--min-weight/--collector narrowing), so the exit status can never
    # disagree with the listing the user just read, and its one report line goes to
    # STDERR (the --timings precedent): stdout stays byte-identical with and without
    # the flag, so a --json pipeline keeps parsing as exactly one object.
    p_signals.add_argument(
        "--fail-on-kind",
        action="append",
        default=None,
        choices=SIGNAL_KINDS,
        dest="fail_on_kind",
        help=(
            "Exit 5 instead of 0 when the REPORTED signals include at least one "
            "signal of this kind -- the gate for a pre-commit hook or a CI step. "
            "Repeatable, and trips if ANY named kind is present (--fail-on-kind "
            "secret_file --fail-on-kind todo). Accepted values are exactly the "
            "live signal kinds (argparse enumerates them in braces); an unknown "
            "kind is a usage error (exit 2) at PARSE time, before any collection "
            "runs. It gates on what the view REPORTS, so --kind/--min-weight/"
            "--collector narrowing that removes every signal of the named kind "
            "exits 0; combining --kind K with a different --fail-on-kind V is a "
            "usage error (exit 2), since that gate could never fire. STDOUT is "
            "byte-identical with and without this flag -- the only added output "
            "is one 'gate: fail-on-kind tripped -- <kind>=<count>' line on STDERR."
        ),
    )
    # The THIRD ratchet, and the only one that structurally cannot rot. --fail-on-kind
    # gates on kind PRESENCE, so it is red on the first invocation of any repo that
    # already has findings -- every kind whose correct value is not zero (todo,
    # git_commit, note, ...) -- and the only escape so far, --baseline, needs a
    # COMMITTED snapshot whose refresh rule nobody owns, so the file quietly decays
    # into a blindfold. A count budget is one integer in a Makefile or a hook: no
    # file, no snapshot, no refresh rule, and it is the shape a user reaches for
    # first ("do not let the TODO count exceed 30").
    #
    # STRICTLY greater than, deliberately: N is the budget the caller is allowed to
    # spend, so count == N is inside it and only N+1 fails. Typed with
    # _non_negative_int rather than _positive_int because --fail-over 0 is a real
    # STRICT mode, not a degenerate one. Counted DOWNSTREAM over the shared
    # _select_signals predicate like every other surface, so it changes what is
    # REPORTED and never what RUNS (--timings rows are untouched) and the exit status
    # can never contradict the listing.
    #
    # Declared immediately after its SIBLING GATE and well before --timings, for two
    # reasons. The two exit gates now read as a pair, ahead of the two display
    # filters and the cost knob (the same grouping rule the --exclude-path comment
    # below states). And the slot between --baseline and --timings is TAKEN: the
    # shipped tests/test_iter138_behavior.py asserts the literal
    # "[--baseline FILE] [--timings]" in the rendered usage line, so any flag
    # inserted there splits a pinned pair -- a new selection knob goes ABOVE
    # --baseline, never between it and --timings.
    p_signals.add_argument(
        "--fail-over",
        default=None,
        type=_non_negative_int,
        metavar="N",
        dest="fail_over",
        help=(
            "Exit 5 instead of 0 when the number of REPORTED signals is STRICTLY "
            "GREATER than N -- the count budget that makes a gate usable on a repo "
            "that already has findings, with no snapshot file to keep fresh "
            "(--fail-over 30 stays green at 30 TODOs and fails the 31st). The "
            "boundary is strict, so a count EQUAL to N exits 0. N must be a "
            "non-negative integer: 0 is the legitimate strict mode (any reported "
            "signal fails), while a negative or non-integer budget is a usage "
            "error (exit 2) at PARSE time, before anything is scanned. It counts "
            "what the view REPORTS, so it composes as a logical AND with "
            "--kind/--min-weight/--collector/--exclude-path/--baseline and a "
            "filter that hides signals lowers the count. Unlike --fail-on-kind, "
            "pairing --kind K with --fail-over N is NOT a usage error: an "
            "unreachable KIND gate is statically provable, an unreachable COUNT "
            "budget is not, so there is nothing to refuse -- the gate simply reads "
            "the narrowed count. STDOUT is byte-identical with and without this "
            "flag; the only added output is one 'gate: fail-over tripped -- "
            "count=<count> budget=<N>' line on STDERR, and when the --fail-on-kind "
            "gate trips as well only that line prints, because it names WHICH kind."
        ),
    )
    # Declared BEFORE --timings on purpose: argparse renders the choices brace-list
    # into the usage line, and tests/test_iter112_behavior.py reads a fixed-width
    # window of `signals --help` starting at the first `--timings` token, so a long
    # enumeration inserted after it pushes the text that guard looks for out of
    # range. Grouping also reads better: this is a selection-driven knob like
    # --kind/--min-weight, while --timings (the cost instrument) stays last.
    # The verb's FIRST location-aware selection axis: every knob above selects by
    # KIND, COLLECTOR or WEIGHT, so on a stranger's repo one vendored, generated or
    # fixture tree could dominate the listing with no remedy but re-running at a
    # narrower --workspace -- which also throws away every repo-level signal (those
    # carry path "."). It is also the missing half of --fail-on-kind: that gate is
    # all-or-nothing per REPOSITORY, so one committed .env inside a test fixture makes
    # an exit-5 pre-commit hook permanently red and the only escape was dropping the
    # whole kind, i.e. turning the gate off. Exclusion is the narrow escape hatch that
    # keeps the gate armed everywhere else.
    #
    # EXCLUSION-only, deliberately NOT a matched --path/--exclude-path pair:
    # include-scoping is already served by --workspace. Repeatable (action="append")
    # with OR semantics, and applied DOWNSTREAM inside the shared _select_signals
    # predicate -- never upstream in _collect -- so it changes what is REPORTED and
    # never what RUNS (--timings rows stay identical) and the exit gate can never
    # contradict the listing.
    p_signals.add_argument(
        "--exclude-path",
        action="append",
        default=None,
        type=_nonempty_glob,
        metavar="GLOB",
        dest="exclude_path",
        help=(
            "Hide signals whose path matches this glob -- the escape hatch for a "
            "vendored, generated or fixture tree. Repeatable with OR semantics "
            "(--exclude-path 'vendor/*' --exclude-path '*.min.js'). Matching is "
            "CASE-INSENSITIVE on both sides, is anchored at the START of the path, "
            "and is tried against the whole path AND against every ANCESTOR "
            "DIRECTORY of it, so a bare directory name hides that whole SUBTREE "
            "(--exclude-path vendor hides vendor/lib.js and the bare vendor signal "
            "too). '*' CROSSES '/', so 'sub/*' hides the sub/ subtree as well but "
            "keeps the bare sub signal, and neither spelling reaches top/sub/b.py "
            "-- an any-depth exclusion needs a leading '*' "
            "(--exclude-path '*node_modules'). A trailing ':LINE' suffix does not "
            "defeat the match, so 'notes.md', '*.md' and 'notes.md:12' all hide a "
            "TODO reported at notes.md:12. A signal with NO path (repo-level "
            "perception) is NEVER excluded, not even by '*'. Composes as a logical "
            "AND with --kind/--min-weight/--collector and narrows every surface "
            "identically (listing, --json, --summary, --summary --json) INCLUDING "
            "the --fail-on-kind exit gate; it is a display-side filter, so the "
            "--timings rows are untouched. An empty pattern is a usage error "
            "(exit 2)."
        ),
    )
    # The INPUT-replacing knob: the document `scan --snapshot` and `signals --json`
    # write becomes this verb's perception instead of a live walk, so a CI job holding a
    # recorded snapshot can gate on what was seen at time T without re-walking a tree
    # whose mtimes (and therefore whose time-window collectors) have moved since. Read
    # through the SAME `_load_replay_snapshot` ladder `scan --from-snapshot` uses, so the
    # two verbs cannot disagree about what a valid document is. Declared BEFORE
    # --baseline, not between it and --timings: the help-window reason --exclude-path
    # names (see that comment) applies, and tests/test_iter138_behavior.py also pins
    # the usage fragment `[--baseline FILE] [--timings]` as adjacent.
    p_signals.add_argument(
        "--from-snapshot",
        default=None,
        metavar="FILE",
        dest="from_snapshot",
        help=(
            "Replay the signals recorded in FILE instead of running any collector: "
            "FILE is a document `pla scan --snapshot FILE` or `pla signals --json` "
            "wrote ({workspace_root, signals[]}), and the reported workspace_root is "
            "the one it recorded. Every view filter (--kind, --min-weight, "
            "--exclude-path, --baseline, --summary) and both gates (--fail-on-kind, "
            "--fail-over) apply to the replayed signals unchanged; no collector runs, "
            "so pairing it with --collector or --timings is a usage error (exit 2) "
            "and the dead-detector exit 1 cannot fire. A missing or malformed "
            "document is a usage error (exit 2) reported before anything is printed. "
            "--workspace is still required and must exist. Default (absent) collects "
            "from the workspace."
        ),
    )
    # The RATCHET knob, and the flag that makes --fail-on-kind usable on a repo that
    # already has findings. Every gated kind whose correct value is not zero
    # (todo, recent_file, git_commit, note, ...) is RED on its first invocation and
    # stays red, so the gate above could only be armed for the three kinds a healthy
    # workspace never emits -- the classic linter adoption wall, whose standard answer
    # is a baseline: record today, then fail only on what is NEW.
    #
    # CONSUME-ONLY on purpose: the user produces the file with `pla signals --json >
    # base.json` (the bring-your-own-file shape `dispatch --slate` already has), so
    # `signals` stays strictly read-only -- no --write-baseline, no state-dir cache.
    # It is the INSTANCE-suppression complement of --exclude-path's LOCATION
    # suppression, and neither substitutes for the other: one hides a vendored tree,
    # the other hides the 30 TODOs that were already there so the 31st is visible.
    # Applied DOWNSTREAM inside the shared _select_signals predicate, so it changes
    # what is REPORTED and never what RUNS (--timings rows are untouched) and the exit
    # gate can never contradict the listing. A malformed document is a usage error
    # BEFORE any collection (exit 2), not a silent "suppress nothing" -- a typo'd path
    # must not buy a green build. Declared BEFORE --timings for the same help-window
    # reason --exclude-path is (see that comment).
    p_signals.add_argument(
        "--baseline",
        default=None,
        metavar="FILE",
        dest="baseline",
        help=(
            "Hide every signal already recorded in FILE, a document you saved "
            "earlier with `pla signals --json` -- so the listing and the "
            "--fail-on-kind gate report only what is NEW since that snapshot. A "
            "signal's identity is the six published keys (source, kind, summary, "
            "detail, path, weight); extra keys are ignored, and differing in ANY "
            "one key (including weight) makes it a different signal. Suppression "
            "is set-based, so one baseline entry hides every live signal matching "
            "it. It narrows every surface identically (listing, --json, --summary, "
            "--summary --json) INCLUDING the exit gate, and composes as a logical "
            "AND with --kind/--min-weight/--collector/--exclude-path; being a "
            "display-side filter it leaves --timings untouched. STALENESS FAILS "
            "TOWARD REPORTING: a baseline entry that no longer matches produces "
            "noise, never a missed finding. An empty signals array is valid and "
            "suppresses nothing. A missing or malformed baseline "
            "(not JSON, not an object, no 'signals' array -- what a "
            "--summary --json document looks like -- or an entry missing one of "
            "the six keys) is a usage error (exit 2) reported before anything is "
            "scanned. Default (absent) hides nothing."
        ),
    )
    # A COST knob, and the only one here that writes to stderr. Everything else on
    # this verb answers "what did the collectors see?"; --timings answers "what did
    # looking cost, and which collector spent it?" -- the one dimension the product
    # had no instrument for, which mattered because `watch` re-runs this exact
    # collect on every tick. Opt-in (default off) and stderr-only BY DESIGN: a
    # duration is non-deterministic, so it must never enter the stdout contracts
    # (human listing / --summary rollup / --json object) that tests and jq
    # pipelines compare byte for byte. It is added to `signals` alone, not to
    # scan/run/watch: `signals` builds no LLMClient, so what it measures is pure
    # perception cost, unpolluted by synthesizer time -- while _collect's sink is
    # already general enough for those verbs to adopt later.
    p_signals.add_argument(
        "--timings",
        action="store_true",
        help=(
            "Also print a per-collector wall-clock cost table to STDERR (name, "
            "elapsed ms, signal count, plus a TOTAL row) in registry order. "
            "Opt-in; stdout is byte-identical with and without this flag, so it "
            "is safe to add to a piped or --json invocation. Rows reflect which "
            "collectors RAN, so the UPSTREAM filters shrink the row set "
            "(--collector directly, --kind through the collector that emits "
            "that kind) while the display-only filters (--min-weight, "
            "--summary) leave it untouched."
        ),
    )
    p_signals.set_defaults(func=_cmd_signals)

    # `watch` wires scheduler.run_periodic into a user-facing verb: it re-runs the
    # SAME collect->synthesize->gate->render body every --interval seconds,
    # re-printing the ranked, gated slate as the workspace changes -- the
    # proactive-monitoring loop the product is named for. Unlike `scan` it is a
    # LIVE view BY DEFAULT: with --out-dir absent it writes NO slate file and
    # prints no `slate written:` trailer (a monitor tick's output is ephemeral,
    # not an artifact a later `dispatch` reads). --out-dir opts INTO persistence,
    # one file per tick, which is what makes the documented `watch` -> `diff`
    # change feed producible without hand-rolling two `scan --out` runs.
    # --max-scans bounds the run (default None = run until Ctrl-C, the
    # production case); --interval accepts 0 so the offline tests drive it with a
    # bounded --max-scans and no real waiting.
    #
    # Both numeric knobs are guarded at PARSE time, matching --top's fail-fast
    # discipline: --interval is a _non_negative_float (>= 0; 0 stays legal per
    # SPEC §4.5) and --max-scans reuses --top's _positive_int (>= 1). A bad value
    # is a SystemExit(2) usage error BEFORE any client/collect/render -- so the
    # namesake watch loop can never half-run a scan then leak time.sleep's builtin
    # "sleep length must be non-negative" on a negative interval, nor silently
    # succeed on a zero/negative --max-scans (a degenerate no-op that reported
    # exit 0). Non-string argparse defaults (3600.0 / None) bypass type= entirely,
    # so the "run forever, hourly" production default is untouched.
    p_watch = sub.add_parser(
        "watch",
        parents=[globals_],
        help="Repeatedly scan a workspace on an interval (proactive watch loop).",
    )
    p_watch.add_argument("--workspace", required=True, help="Workspace root to watch.")
    p_watch.add_argument(
        "--interval",
        type=_non_negative_float,
        default=3600.0,
        help=(
            "Seconds to wait between scans (default 3600). Non-negative (>= 0; 0 is "
            "legal for offline test-drives; at most ~9.2e9, the platform sleep "
            "limit); a negative, too-large or non-numeric value is a usage error "
            "(exit 2)."
        ),
    )
    p_watch.add_argument(
        "--max-scans",
        type=_positive_int,
        default=None,
        help=(
            "Stop after N scans (default: run until interrupted with Ctrl-C). A "
            "non-positive or non-integer value is a usage error (exit 2)."
        ),
    )
    p_watch.add_argument(
        "--out-dir",
        default=None,
        help=(
            "Persist each tick's slate as <DIR>/slate-<NNN>.json (1-based tick "
            "index, zero-padded to 3) and print a `slate written:` trailer per "
            "tick. Omitted (the default) keeps the live monitor ephemeral: no "
            "file, no trailer. Missing parents are created; an existing "
            "non-directory at DIR (or on its path) is a usage error (exit 2) "
            "before the first scan. Only a tick whose scan completed writes a "
            "file, so the stream feeds `pla diff --old ... --new ...` directly. "
            "An existing stream in DIR is continued after its highest index."
        ),
    )
    # scan's LOCATION filter, carried onto the verb meant to run unattended. Without
    # it every tick of a long-lived watch spends the bounded synthesis prompt on
    # vendored/generated/fixture trees the user already keeps out of `scan`, and
    # proposes goals for them. Same validator (_nonempty_glob, exit 2 before any
    # scan) and same rebuild (_exclude_paths, called in scan_once), so a watch
    # tick and `scan --exclude-path` select the identical set by construction.
    # Absent (default None) keeps every tick byte-identical to before.
    p_watch.add_argument(
        "--exclude-path",
        action="append",
        default=None,
        type=_nonempty_glob,
        metavar="GLOB",
        dest="exclude_path",
        help=(
            "Keep signals whose path matches this glob OUT OF SYNTHESIS on every "
            "tick: each tick's collected signals are filtered before synthesis, so "
            "the printed slate and any --out-dir slate file come only from the "
            "surviving signals. Repeatable with OR semantics (--exclude-path "
            "'vendor/*' --exclude-path '*.min.js'). Matching is identical to "
            "`scan --exclude-path`: CASE-INSENSITIVE, anchored at the START of the "
            "path, tried against the whole path AND every ANCESTOR DIRECTORY of it, "
            "and a trailing ':LINE' suffix does not defeat it. A signal with NO path "
            "(repo-level perception) is NEVER excluded, not even by '*'. An empty "
            "pattern is a usage error (exit 2)."
        ),
    )
    p_watch.add_argument(
        "--json",
        action="store_true",
        help=(
            "Emit each tick as one JSON object on stdout (same shape as "
            "`scan --format json`). The tick header and slate-written trailer "
            "move to stderr so stdout is clean JSON."
        ),
    )
    p_watch.set_defaults(func=_cmd_watch)

    # `diff` compares TWO saved slates and classifies goals as added/removed/
    # changed/unchanged -- the comparative companion to `watch`, turning a stream
    # of point-in-time slates into a change feed. Like runs/explain/trace/signals
    # it inherits the globals so --provider/--scripted-responses/--state-dir are
    # accepted but INERT: the handler builds no LLMClient, runs no collector, and
    # writes no file. TWO mutually exclusive selector modes: explicit paths (both
    # --old and --new) or --dir DIR, which resolves the two newest slates in a
    # `watch --out-dir` stream directory so the producer and this consumer compose
    # with no filename arithmetic. Neither --old/--new is argparse-`required`
    # (that would forbid --dir); the handler enforces "exactly one mode" itself so
    # a missing or conflicting selector is one `error:` line, still exit 2.
    # --json swaps the human sections for one machine-parseable object. It matches
    # goals by NORMALIZED TITLE, never the random per-scan id (an id-match reports
    # 100% churn per scan).
    p_diff = sub.add_parser(
        "diff",
        parents=[globals_],
        help="Compare two saved slates and classify goals as added/removed/changed (read-only, LLM-free).",
    )
    p_diff.add_argument(
        "--old",
        default=None,
        type=_nonempty_path,
        help="Path to the OLDER slate JSON from `scan`. Required unless --dir is given.",
    )
    p_diff.add_argument(
        "--new",
        default=None,
        type=_nonempty_path,
        help="Path to the NEWER slate JSON from `scan`. Required unless --dir is given.",
    )
    p_diff.add_argument(
        "--dir",
        default=None,
        help=(
            "Diff the two newest slates in a `pla watch --out-dir DIR` stream "
            "directory instead of naming paths: --new binds to the highest "
            "slate-<NNN>.json tick index present and --old to the second-highest "
            "(compared as integers, so 1000 beats 999). Entries that are not "
            "stream files are ignored. Mutually exclusive with --old/--new; fewer "
            "than two stream slates, or a DIR that is not an existing directory, "
            "is a usage error (exit 2)."
        ),
    )
    p_diff.add_argument(
        "--json",
        action="store_true",
        help="Emit the diff as one JSON object instead of the human sections.",
    )
    # The fourth exit-5 gate, same shape as `signals --fail-on-kind/--fail-over` and
    # `verify --fail-on-unresolved`: `diff` was the one read-only consumer verb a CI
    # step or pre-commit hook could not branch on without parsing --json. It gates
    # on what the view REPORTS (any added/removed/changed row), so stdout stays
    # byte-identical with and without the flag and the one report line goes to
    # STDERR.
    p_diff.add_argument(
        "--fail-on-change",
        action="store_true",
        dest="fail_on_change",
        help=(
            "Exit 5 instead of 0 when the diff reports at least one added, removed "
            "or changed goal -- the gate for a CI step or pre-commit hook watching a "
            "`watch --out-dir` stream; an unchanged pair still exits 0. STDOUT is "
            "byte-identical with and without this flag (a --json pipeline keeps "
            "parsing as exactly one object); the only added output is one 'gate: "
            "fail-on-change tripped -- added=A removed=R changed=C' line on STDERR."
        ),
    )
    p_diff.set_defaults(func=_cmd_diff)

    # `trend` reads the WHOLE `watch --out-dir` stream instead of only its newest
    # pair: for each goal TITLE it reports how many ticks the title appears in plus
    # the first and last tick index it was seen at, ranked by persistence. It is the
    # recurrence view `diff` structurally cannot give -- `diff --dir` binds exactly
    # two slates, so a 20-tick stream was never read deeper than its last two
    # entries. Like runs/explain/trace/signals/diff it inherits the globals so
    # --provider/--scripted-responses/--state-dir are accepted but INERT: the handler
    # builds no LLMClient, runs no collector, starts no subprocess and writes no
    # file. It also builds no `settings` and never calls `gate()` -- persistence is a
    # property of the STREAM, not of the autonomy contract. Goals are matched across
    # ticks by NORMALIZED TITLE, never the random per-scan id. `--dir` is
    # argparse-`required` because it is the verb's ONLY input; unlike `diff` there is
    # no second selector mode that would have to keep it optional.
    p_trend = sub.add_parser(
        "trend",
        parents=[globals_],
        help="Report which goals persist across a `watch --out-dir` slate stream (read-only, LLM-free).",
    )
    p_trend.add_argument(
        "--dir",
        required=True,
        help=(
            "A `pla watch --out-dir DIR` stream directory. EVERY slate-<NNN>.json in "
            "it is read (entries that are not stream files are ignored) and each goal "
            "title is reported with its tick count and the first/last tick index it "
            "appeared at, ranked by persistence. ONE slate is enough -- unlike `diff "
            "--dir`, which needs two, because a persistence count is well-defined at "
            "N=1 -- but zero stream slates, or a DIR that is not an existing "
            "directory, is a usage error (exit 2)."
        ),
    )
    p_trend.add_argument(
        "--json",
        action="store_true",
        help="Emit the trend as one JSON object instead of the human sections.",
    )
    # The fifth exit-5 gate, the `diff --fail-on-change` shape: `trend` is the only
    # verb that can SEE persistence, yet it always exited 0, so "this goal keeps
    # coming back and nobody acts on it" was unbranchable without parsing --json.
    # It gates on the per-title tick count the view already REPORTS (total ticks,
    # gaps allowed), so stdout stays byte-identical with and without the flag.
    p_trend.add_argument(
        "--fail-on-persist",
        type=_positive_int,
        default=None,
        metavar="N",
        dest="fail_on_persist",
        help=(
            "Exit 5 instead of 0 when at least one goal title appears in >= N ticks "
            "of the stream (the same total-ticks count the report prints, gaps "
            "allowed; N >= 1, else exit 2). STDOUT is byte-identical with and "
            "without this flag; the only added output is one 'gate: "
            "fail-on-persist tripped -- goals=K threshold=N' line on STDERR."
        ),
    )
    p_trend.set_defaults(func=_cmd_trend)

    # `policy` prints the STANDING autonomy contract itself -- the product's
    # headline safety mechanism -- with no slate and no LLM. It inherits the globals
    # so --provider/--scripted-responses/--state-dir are accepted but INERT (the
    # handler builds no LLMClient, runs no collector, touches no filesystem); it
    # exists precisely so a reviewer of this public repo
    # can answer "how does it decide what to auto-run vs. gate for approval?"
    # WITHOUT first running a scan against an LLM-configured workspace. It is the
    # top of the decision arc: policy (the rules) -> scan (proposals) -> explain
    # (why THIS goal) -> trace (what it did). --json swaps the human catalog for one
    # explicit-allowlist object; the threshold is resolved through the shared
    # _settings seam, so a PLA_AUTO_DISPATCH_MIN_SCORE override shows the EFFECTIVE
    # contract. Deliberately NO --workspace: the contract is context-free -- and
    # that is exactly why --check-goal takes a JSON literal rather than a workspace:
    # gate() is a pure function of (goal, settings), so a goal can be named on argv
    # with nothing synthesized. The flag REPLACES the catalog with that one goal's
    # audit, rendered by the same two pure helpers `explain` uses.
    p_policy = sub.add_parser(
        "policy",
        parents=[globals_],
        help="Print the standing autonomy contract: gate rules, auto-dispatch threshold, and sensitive categories (read-only, LLM-free).",
    )
    p_policy.add_argument(
        "--json",
        action="store_true",
        help="Emit the autonomy contract as one JSON object instead of the human catalog.",
    )
    p_policy.add_argument(
        "--check-goal",
        metavar="JSON",
        default=None,
        help=(
            "Apply the standing gate to ONE goal given as a CandidateGoal JSON literal "
            "and print that goal's decision audit instead of the catalog (no slate, no "
            "LLM, no workspace). A supplied score is ignored: it is a computed field."
        ),
    )
    p_policy.set_defaults(func=_cmd_policy)

    # `tools` prints the L1 ACT sandbox's action surface -- every registered tool,
    # its access class, and the read/write sandbox invariant -- with zero input:
    # no --workspace, no slate, no LLM. It is the L1 analogue of `policy`: where
    # `policy` catalogs the autonomy RULES, `tools` catalogs what a dispatched goal
    # can DO to the disk. It inherits the globals so --provider/--scripted-responses/
    # --state-dir are ACCEPTED but INERT (the handler builds no LLMClient, runs no
    # collector, opens no file -- the tool surface is static and context-free), so a
    # reviewer of this public repo can answer "what can a dispatched goal touch?"
    # WITHOUT running anything. It completes the transparency arc one layer at a
    # time: policy (autonomy rules) -> signals (L2 perception) -> tools (L1 action
    # surface) -> explain (why THIS goal) -> trace (what a run did). --json swaps the
    # human catalog for one explicit-allowlist object. Deliberately NO --workspace
    # and no positional argument.
    p_tools = sub.add_parser(
        "tools",
        parents=[globals_],
        help="Print the L1 sandbox tool surface: every tool, its access class, and the sandbox read/write invariant (read-only, LLM-free, no workspace).",
    )
    p_tools.add_argument(
        "--json",
        action="store_true",
        help="Emit the tool catalog as one JSON object instead of the human catalog.",
    )
    p_tools.set_defaults(func=_cmd_tools)

    # `collectors` prints the L2 PERCEPTION surface -- every registered context
    # collector plus a one-line description of what it perceives -- with zero
    # input: no --workspace, no signals, no LLM. It is the L2 analogue of `tools`
    # (the L1 action surface) and `policy` (the autonomy rules): where `signals`
    # REQUIRES a --workspace and only enumerates the signals that fired THERE,
    # `collectors` answers the prior, context-free question "what perceivers even
    # exist?" against the static collector SET. It inherits the globals so
    # --provider/--scripted-responses/--state-dir are ACCEPTED but INERT (the
    # handler builds no LLMClient, runs no collector, opens no file -- the catalog
    # is static and context-free), so a portfolio reader can answer "what does the
    # proactivity layer look at?" WITHOUT a workspace or an LLM. It is the FRONT
    # DOOR of the transparency arc: collectors (what perceivers exist) -> signals
    # (raw output for a workspace) -> scan (proposals) -> explain (why THIS goal)
    # -> trace (what a run did). --json swaps the human catalog for one
    # explicit-allowlist object. Deliberately NO --workspace and no positional arg.
    p_collectors = sub.add_parser(
        "collectors",
        parents=[globals_],
        help="Print the L2 perception surface: every registered context collector and a one-line description of what it perceives (read-only, LLM-free, no workspace).",
    )
    p_collectors.add_argument(
        "--json",
        action="store_true",
        help="Emit the collector catalog as one JSON object instead of the human catalog.",
    )
    # --kind is the REVERSE lookup of the newly published kind column: "which
    # collector emits this signal kind?". Its vocabulary is `SIGNAL_KINDS`, the
    # SAME closed set `signals --kind` validates against, so the two verbs accept
    # exactly one token vocabulary and an unknown value is a PARSE-time usage error
    # (exit 2) that enumerates the accepted kinds. Deliberately NOT widened to also
    # accept collector NAMES: names are already the leading column, and admitting
    # both vocabularies here would teach the very name/kind conflation this row
    # exists to fix. Because name <-> kind is a bijection onto `SIGNAL_KINDS`, a
    # validated value always selects exactly one collector -- never an empty list.
    # Deliberately NO metavar: the enumerated choices in --help ARE the reference.
    # AT MOST ONCE for the same reason as `signals --kind` (_AtMostOnceAction):
    # one shared rule, one shared message, so the two verbs cannot drift apart.
    p_collectors.add_argument(
        "--kind",
        default=None,
        choices=SIGNAL_KINDS,
        action=_AtMostOnceAction,
        help=(
            "Show only the collector that emits this signal kind (the reverse of "
            "the kind column). Accepted values are exactly the live signal kinds "
            "(argparse enumerates them in braces) -- the same vocabulary "
            "`signals --kind` takes, so an unknown kind is a usage error (exit 2) "
            "at PARSE time. Note a collector NAME is not always a kind (`todos` "
            "emits `todo`). This flag may be given at most once: a second "
            "--kind is a usage error (exit 2), never a last-wins narrowing -- "
            "`signals --collector` is the repeatable flag that covers several "
            "kinds (each collector name maps to exactly one kind). Default "
            "(absent) lists every collector."
        ),
    )
    p_collectors.set_defaults(func=_cmd_collectors)

    # `providers` prints the L0 LLM-BACKEND surface -- every accepted provider
    # (`VALID_PROVIDERS`), its offline/cloud kind, the pip package that fulfils it
    # (or none for the built-in `scripted` client), and a one-line description --
    # with zero input: no --workspace, no slate, no LLM. It is the L0 /
    # provider-abstraction analogue of `policy` (L2 autonomy rules), `collectors`
    # (L2 perception), and `tools` (L1 action surface): the FOURTH architectural
    # seam, until now the only one with no catalog window (the provider surface was
    # discoverable only by reading SPEC or by picking a provider and hitting the
    # reactive missing-SDK error). It inherits the globals so --provider/
    # --scripted-responses/--state-dir are ACCEPTED but INERT (the handler builds no
    # LLMClient -- so a bad --provider is never validated and an inert/nonexistent
    # --scripted-responses is never opened, exit 0 not the eager-load exit 1 --
    # resolves no settings, runs no collector, and opens no file), so a reviewer of
    # this public repo can answer "what can I run against, and what do I pip install
    # for each?" WITHOUT running anything. --json swaps the human catalog for one
    # explicit-allowlist object. Deliberately NO --workspace and no positional arg.
    p_providers = sub.add_parser(
        "providers",
        parents=[globals_],
        help="Print the LLM provider backends: every accepted provider, its offline/cloud kind, and the pip package to install (read-only, LLM-free, no workspace).",
    )
    p_providers.add_argument(
        "--json",
        action="store_true",
        help="Emit the provider catalog as one JSON object instead of the human catalog.",
    )
    p_providers.set_defaults(func=_cmd_providers)

    # `config` prints the fully-RESOLVED effective ``Settings`` -- every field
    # after ``PLA_*`` env vars AND the CLI globals (--provider/--state-dir/...) are
    # folded in through the shared ``_settings`` seam. It is the RUNTIME-CONFIG
    # window of the transparency arc: where `policy` catalogs the autonomy RULES,
    # `collectors`/`tools`/`providers` catalog the three architectural seams, and
    # `signals` shows a workspace's perceived input, `config` answers the prior
    # question "what settings will the agent actually run with?" -- the natural
    # companion to the README's PLA_* env-var table. It inherits the globals so
    # --provider/--scripted-responses/--state-dir are folded into the resolved
    # view; unlike a client-building verb it builds NO ``create_client`` (so a
    # provider that would need an SDK is simply reflected, never validated -- exit
    # 0, not the eager-load exit 1), runs no collector, and touches no filesystem.
    # --json swaps the human listing for one explicit-allowlist object. Deliberately
    # READ-ONLY: it only READS/prints the resolved settings, never a --set write
    # mode, and it prints only declared ``Settings`` fields (which hold no secret),
    # never raw ``os.environ``.
    p_config = sub.add_parser(
        "config",
        parents=[globals_],
        help="Print the fully-resolved effective settings after PLA_* env vars and CLI globals are applied (read-only, LLM-free, no workspace).",
    )
    p_config.add_argument(
        "--json",
        action="store_true",
        help="Emit the resolved settings as one JSON object instead of the human listing.",
    )
    p_config.set_defaults(func=_cmd_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse *argv* and dispatch to the selected subcommand handler.

    Exit-code contract (a caller -- or the ``pla`` console script -- can tell a
    deliberate refusal apart from a fault):

    * ``0`` -- success.
    * ``1`` -- operational fault, or a gate that could not be proven: a
      foreseeable operator/environment error (bad ``--provider``, a malformed
      slate or ``checkpoint.json``, a missing/malformed ``--scripted-responses``
      script, or a model-boundary failure once the retry budget is spent), or a
      collector owning a kind armed with
      ``signals --fail-on-kind`` degraded mid-scan, so that gate fails closed
      rather than certifying a green result it cannot prove -- a crashed
      collector cannot tell absent from never-looked. Reported as one
      ``error: ...`` line on stderr, never a raw traceback.
    * ``2`` -- nothing to act on / bad invocation: a path that does not exist
      or is the wrong kind (``--slate``, ``--baseline``), a malformed
      ``--baseline``/``--snapshot`` document, a ``--run-dir`` with no
      ``checkpoint.json``, a ``--goal-id``/``--title`` that matches no goal,
      an unreadable ``run --decline`` file, a ``resume`` whose recorded
      workspace is no longer a directory, or an argparse usage error.
    * ``3`` -- BLOCKED by the autonomy contract.
    * ``4`` -- needs-approval (re-run with ``--yes``).
    * ``5`` -- a requested gate tripped on a finding: the command ran fine and
      reported what it perceived, but a gate the caller armed refused the
      result -- ``signals --fail-on-kind`` matched at least one reported signal,
      ``signals --fail-over`` saw more reported signals than its budget allows,
      ``verify --fail-on-unresolved`` could not resolve a cited source
      against the snapshot, ``diff --fail-on-change`` saw at least one
      added, removed or changed goal, or ``trend --fail-on-persist`` saw a goal
      title persist across at least N ticks. EVERY producer is named deliberately: the code is
      the only thing a script sees, so a second route to it that the contract
      omits is an undocumented contract. Distinct from ``1`` (the tool itself failed) and from ``2``
      (nothing to act on / bad invocation) -- this is the *finding* channel a
      pre-commit hook or CI step branches on.

    WHY the top-level guard is a *narrow* tuple and not bare ``except``:
    ``LLMError`` covers a persistent throttle/timeout that escapes the L0 retry
    budget; ``ValueError`` transitively covers ``json.JSONDecodeError`` and
    pydantic ``ValidationError`` (a hand-corrupted script or slate) plus an
    unknown provider; ``OSError`` covers a missing ``--scripted-responses``
    file (``FileNotFoundError``). A "resilient by design" layer must fail
    legibly on its loudest surface -- the CLI -- rather than dumping a
    stacktrace on foreseeable input. ``SystemExit`` and ``KeyboardInterrupt``
    subclass ``BaseException`` (not ``Exception``), so they are outside the
    tuple: argparse ``--help``/usage exits propagate unchanged, while Ctrl-C gets
    its OWN arm after the tuple -- one ``interrupted`` line on stderr and exit
    ``130`` (128 + SIGINT, the shell convention), because Ctrl-C is how an
    unbounded ``watch`` is meant to end and a traceback there would dump
    internals on the loop's normal stop gesture. The handlers' own codes 2/3/4
    are ``return``ed before any exception fires, so they pass through the
    boundary untouched.
    """
    parser = build_parser()
    args = parser.parse_args(argv)  # argparse SystemExit (help/usage) stays outside the guard
    # BEFORE _configure_logging and before any handler dispatch, so the refusal below has
    # ZERO side effects by CONSTRUCTION rather than by inspection: no logging handler
    # installed, no client built, no collector run, no run dir, no slate, no snapshot write.
    aliased = _aliased_ratchet_paths(args)
    if aliased is not None:
        parser.error(_aliased_ratchet_error(*aliased))  # SystemExit(2), empty stdout
    # Configure package-logger verbosity ONCE, before dispatch, from the shared
    # -v/--verbose count. Level 0 (no -v) is a strict no-op, so default runs stay
    # byte-identical; -v/-vv route the executor L0-retry INFO/DEBUG records to
    # stderr as the run backs off, leaving every verb stdout untouched.
    _configure_logging(_verbosity_to_level(getattr(args, "verbose", 0)))
    try:
        return int(args.func(args))
    except (LLMError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # Ctrl-C is the documented way to stop an unbounded `watch`, so it gets one
        # line and the shell's 128+SIGINT code, not a traceback.
        print("interrupted", file=sys.stderr)
        return 130


# ---------------------------------------------------------------------------
# settings + shared helpers
# ---------------------------------------------------------------------------


def _settings(args: argparse.Namespace, *, workspace_root: Path | None = None) -> Settings:
    """Fold CLI flags over PLA_* env defaults; flags win, unset flags fall back.

    ``Settings.from_env`` drops ``None`` overrides, so an unspecified flag never
    clobbers an environment value or the built-in default. That contract is what
    lets this ONE fold serve every verb: the two L1 budget flags are declared on
    ``run`` alone, and ``getattr(..., None)`` reads them as absent on any namespace
    that does not carry them, so no caller needs a branch. One verb DOES carry them
    without declaring them: :func:`_cmd_resume` injects the budget recorded in its
    run's ``meta.json`` onto its own namespace (see
    :func:`_apply_recorded_budget`), precisely so it can reach this fold as a flag
    would rather than growing a second settings path.
    """
    scripted = getattr(args, "scripted_responses", None)
    state_dir = getattr(args, "state_dir", None)
    return Settings.from_env(
        provider=getattr(args, "provider", None),
        scripted_responses_path=Path(scripted) if scripted else None,
        state_dir=Path(state_dir) if state_dir else None,
        workspace_root=workspace_root,
        max_iterations=getattr(args, "max_iterations", None),
        max_llm_calls=getattr(args, "max_llm_calls", None),
        max_seconds=getattr(args, "max_seconds", None),
    )


def _emit(*, as_json: bool, payload: Callable[[], object], human: Callable[[], str]) -> None:
    """Print ONE rendering of a read-only verb -- the ``--json`` document, or the
    human catalog -- for the verbs whose ``--json`` flag selects rendering ONLY.

    The ENTIRE stdout must parse as one JSON object; no human trailer. That is a
    PUBLISHED promise: a machine consumer of a ``--json`` catalog is told it can pipe
    stdout straight into ``json.loads``, and before this seam the promise was a comment
    restated by hand at every site, enforced by nothing. Routing all of them through one
    function makes it structural instead -- ONE ``print`` of ONE string -- so no verb can
    grow a trailer, a second document or a different ``indent`` without editing here,
    where the contract is written down.

    WHY zero-argument CALLABLES rather than two already-computed values: the branch not
    taken must do NO work. Each caller's payload builder and human renderer are separate
    computations over the same inputs, so evaluating both would double the cost of the
    one that is printed, and would let a fault in the DISCARDED renderer fail a request
    that never needed it. Deferring the choice to this function keeps the callers free of
    an ``if`` while keeping evaluation lazy -- callers whose builders already take no
    arguments pass them by name, the rest bind their arguments in a ``lambda``.

    WHY it names the rendered text in a local before printing it: that local IS the
    "entire stdout" the contract above is about, so a reader checks the promise by
    reading two lines instead of unpicking a conditional inside a call.
    """
    rendered = json.dumps(payload(), indent=2) if as_json else human()
    print(rendered)


def _load_slate(path: Path) -> GoalSlate:
    """Load + validate a slate JSON file, mapping pydantic's ``ValidationError``
    to one dependency-opaque ``ValueError`` (see ``sanitize_validation_error``).

    Shared by every slate-load verb (``explain``/``dispatch``/``verify``/``diff``/
    ``trend``) so the failure path is uniform: on a corrupt (malformed-JSON) OR
    schema-invalid slate the ``main()`` boundary prints ONE ``error: invalid slate
    file '<path>': <N> validation error[s][; first at <loc>]`` line -- never the
    vendor's multi-line dump (model class name, ``[type=...]`` taxonomy,
    ``errors.pydantic.dev/<ver>`` URL, or the raw ``input_value=`` echo of the user's
    file bytes). A JSON object with NO top-level ``goals`` key is refused here as well,
    by ``_reject_goals_less_slate``, because validation cannot see it (``GoalSlate``
    defaults every field). The happy path is byte-identical to a bare
    ``model_validate_json`` -- the sanitizer only intercepts the failure; a
    ``read_text`` ``OSError`` still surfaces to ``main()`` unchanged (the callers'
    ``is_file`` guard runs first anyway).

    WHY ONE ``read_text``: the presence check and the validator consume the SAME bytes,
    so the two can never disagree about what the file said, and a read-only verb pays
    for the file once.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        # A ValueError subclass, so it reached main() anyway -- re-raised only to
        # name the file the codec message omits (diff --old/--new reads two).
        raise ValueError(
            f"invalid slate file '{path}': not valid UTF-8 text at byte {exc.start}"
        ) from None
    _reject_goals_less_slate(path, text)
    try:
        return GoalSlate.model_validate_json(text)
    except ValidationError as exc:
        raise ValueError(sanitize_validation_error("slate", path, exc)) from None


def _parse_goal_literal(raw: str) -> CandidateGoal:
    """Validate a command-line ``CandidateGoal`` JSON literal into a model instance.

    The argv twin of ``_load_slate``: pydantic's ``ValidationError`` is reduced to ONE
    dependency-opaque ``ValueError`` so ``main()``'s
    ``except (LLMError, ValueError, OSError)`` boundary prints a single ``error:`` line
    at exit 1 instead of the vendor's multi-line dump -- no model class name, no
    ``[type=...]`` taxonomy, no ``errors.pydantic.dev/<ver>`` URL that pins (and rots
    with) the dependency version, and no ``input_value=`` echo of the caller's own
    payload back onto stderr. Both input faults ``policy --check-goal`` can have -- a
    malformed literal and a schema-invalid one -- come out the same shape.

    WHY it does not call ``sanitize_validation_error``: that helper's message names a
    FILE (``invalid <kind> file '<path>'``) and there is no file here. The payload is an
    argv literal, so borrowing that wording would print a path the caller never gave.
    This names the FLAG instead and otherwise carries exactly the same safe scalars --
    the error COUNT, and the first error's ``loc`` when pydantic reports one. A
    malformed-JSON failure carries an EMPTY ``loc`` (``json_invalid``), so that clause
    is omitted rather than printed empty, identical to the file path's behavior. The
    shared tail is spelled again rather than extracted into ``models``, because a new
    public helper there would enlarge the promised library API that
    ``models.__all__``'s ast-completeness guard and the root ``__all__`` census both
    bind -- a cost out of proportion to five lines.
    """
    try:
        return CandidateGoal.model_validate_json(raw)
    except ValidationError as exc:
        count = exc.error_count()
        plural = "" if count == 1 else "s"
        msg = f"invalid --check-goal JSON: {count} validation error{plural}"
        errors = exc.errors()
        loc = (errors[0].get("loc") or ()) if errors else ()
        if loc:
            msg += "; first at " + ".".join(str(part) for part in loc)
        raise ValueError(msg) from None


def _workspace_path_bases(workspace: Path) -> tuple[Path, ...]:
    """The prefixes a signal path may legitimately carry for *workspace*, in strip order.

    Two of them, because the collectors compose ``path`` two different ways and BOTH
    are live: the content collectors publish a path already relative to the workspace
    (``todo``/``note``/``syntax_error``/``merge_conflict``), while the rest prefix
    whatever string the caller passed as the workspace (``str(root / rel)``). The
    workspace AS GIVEN is tried first, so the exact lexical prefix those collectors
    built is stripped without asking the filesystem anything; the ABSOLUTIZED form is
    tried second, which is what catches an absolute signal path published under a
    relative workspace (and, at ``--workspace .``, the whole absolute family).

    Deliberately LEXICAL (``os.path.abspath``, never ``Path.resolve``): resolving would
    stat the filesystem once per signal AND would make the published spelling depend on
    symlinks (on macOS ``/tmp`` -> ``/private/tmp``), i.e. on the host rather than on
    the input. A perception layer whose output key varies by host is not one a user can
    check into git, which is the whole point of normalizing here.
    """
    bases = [workspace]
    absolute = Path(os.path.abspath(workspace))
    if absolute != workspace:
        bases.append(absolute)
    return tuple(bases)


def _relative_signal_path(bases: tuple[Path, ...], path: str) -> str:
    """*path* re-spelled relative to the workspace, its ``:LINE`` tail preserved.

    The workspace directory itself comes back as ``.`` (that is what
    ``PurePath.relative_to`` yields for an equal path), which is already the spelling
    the default ``--workspace .`` scan publishes for repo-level findings -- so the root
    scan does not move.

    Two rules, both load-bearing:

    * **The trailing ``:<digits>`` group is split off before relativizing and
      re-appended byte-for-byte**, so a ``todo`` path stays a ``PATH:LINE`` pair
      instead of having its line number eaten by path arithmetic. It reuses
      ``_PATH_LINE_SUFFIX``, the SAME regex ``_path_excluded`` strips with, so
      normalization and ``--exclude-path`` can never disagree about what a line
      suffix is.
    * **A path that is not under the workspace is returned UNCHANGED** -- never an
      ``os.path.relpath``-style ``../..`` escape, and never an exception. Live
      example: ``working_tree`` publishes git-porcelain paths relative to the repo
      ROOT, which under a sub-directory workspace is an ancestor, not a descendant.
      Republishing those as ``../`` walks would invent a namespace that is neither
      the collector's nor the workspace's, so the honest answer is to leave the
      string alone; ``relative_to`` raising ``ValueError`` is the test for it.

      Observable consequence, and the exact BOUNDARY of this seam's guarantee: at a
      sub-directory workspace spelled ABSOLUTELY, no base matches the porcelain
      string, so ``working_tree`` keeps the repo-root spelling (``sub/pkg/mod.py``)
      while every workspace-resolved kind publishes ``pkg/mod.py`` for the SAME
      file; spelled RELATIVELY from the repo root the as-given base strips that
      prefix by lexical coincidence. So that one kind stays invocation-dependent,
      and it is the only one: ``git_activity`` publishes the directory itself,
      ``git_state``/``git_stash`` publish ``None``, and
      ``syntax_error``/``merge_conflict`` already relativize. Deliberately NOT
      fixed here -- the correct base is the repository root, which needs
      ``git rev-parse --show-toplevel`` I/O in a function whose contract is lexical,
      and that command returns a symlink-RESOLVED path (on macOS ``/var`` ->
      ``/private/var``), so it would also reintroduce exactly the host-dependence
      documented above. Owned by roadmap row #158.
    """
    match = _PATH_LINE_SUFFIX.search(path)
    body = path[: match.start()] if match else path
    suffix = match.group(0) if match else ""
    if not body:
        # A path that is nothing but a ``:LINE`` tail is not a location; leave it.
        return path
    for base in bases:
        try:
            relative = Path(body).relative_to(base)
        except ValueError:
            continue  # not under this base -- try the next spelling of the workspace
        # ``as_posix`` fixes the separator so the published key is identical on every
        # host, and ``Path`` has already collapsed a leading ``./`` for us.
        return relative.as_posix() + suffix
    return path


def _normalize_signal_paths(workspace: Path, signals: list[ContextSignal]) -> None:
    """Rewrite every non-null ``signal.path`` into ONE workspace-relative namespace.

    WHY this exists at all, and WHY here: ``path`` is a PUBLISHED key of every signal
    and two shipped features key on it -- ``--exclude-path`` filters by it and
    ``--baseline`` puts it inside the identity tuple that decides whether a finding is
    already known. With the collectors composing it two ways (see
    ``_workspace_path_bases``) the spelling depended on the workspace string the CALLER
    typed, so the two namespaces coincided only at ``--workspace .``: a baseline
    recorded from one checkout suppressed none of the prefixer family's findings in
    another, one ``--exclude-path`` glob narrowed the two families differently, and an
    absolute ``--workspace`` published ``/Users/<name>/...`` into a file the README
    invites the user to commit.

    WHY one seam instead of eight collectors: each collector would have to re-derive
    the same relativization, and any new collector could silently re-diverge. Here
    exactly one function owns the namespace, so "what does ``path`` mean" has one
    answer for every kind, present and future. The collectors keep publishing whatever
    is natural for them (an absolute path is the honest thing for a collector handed an
    absolute root, and ``LargeFileCollector`` is still unit-tested for exactly that);
    the SEAM owns what the user sees.

    Mutates in place rather than rebuilding the models: the list is freshly built by
    this scan and owned by the caller, so there is nothing else aliasing these
    objects, and a copy would double the allocation for a one-field rewrite. Note
    what is deliberately NOT touched -- ``path is None`` stays ``None`` (a repo-level
    finding has no location; ``.`` would be a lie and would also expose it to
    ``--exclude-path``), and ``WorkspaceSnapshot.root`` still records the workspace
    exactly as given, since that field's job is to say what was scanned.
    """
    bases = _workspace_path_bases(workspace)
    for signal in signals:
        if signal.path is None:
            continue
        signal.path = _relative_signal_path(bases, signal.path)


def _collect(
    workspace: Path,
    only: set[str] | None = None,
    timings: list[tuple[str, float, int]] | None = None,
) -> WorkspaceSnapshot:
    """Run every collector over *workspace* into one snapshot.

    The §4.1 contract is that collectors never raise (they degrade to ``[]``).
    This loop ENFORCES that invariant at the one orchestration seam behind every
    front-door verb (``scan``/``run``/``signals``/``watch``) rather than merely
    trusting it: each ``collect()`` call is isolated so a single collector that
    raises is logged at WARNING and contributes ``[]``, leaving the surviving
    collectors' signals intact instead of aborting the whole scan. A missing dir
    or absent git therefore still simply yields fewer signals.

    ``only`` is an optional UPSTREAM allowlist of collector names (from
    ``scan --collector``, ``signals --collector`` and ``run --collector``, and from
    ``signals --kind``, which resolves the kind to the collector that emits it):
    when not ``None``, a collector whose ``.name`` is not in the set is skipped
    entirely (its ``collect()`` never runs), so the caller can focus the scout on
    a subset of the perception surface. ``None`` (the default -- what ``watch``
    passes, what ``run`` passes when ``--collector`` is absent, and what
    ``signals`` passes when neither filter is given) runs every collector,
    byte-identical to before this knob existed; an empty set runs none. The
    filter is applied BEFORE the isolation try/except, so it changes only WHICH
    collectors run, never the never-raise / registry-order semantics of the
    ones that do.

    ``timings`` is an optional OUT-parameter sink for cost attribution (from
    ``signals --timings``): when a list is passed, exactly one
    ``(collector_name, elapsed_ms, signal_count)`` tuple is APPENDED per collector
    that actually ran, in registry order. It defaults to ``None`` -- measure
    nothing, append nothing -- which is what ``scan``/``run``/``watch`` pass, so
    the seam stays byte-identical to before this knob existed for every caller
    that does not ask for it. WHY an out-parameter instead of a second return
    value: the snapshot is this function's contract with four verbs and a wire
    schema, and widening it to a tuple would force every call site to change for
    a diagnostic that only one verb wants.

    This seam also OWNS the namespace of every published ``path``: after the loop,
    ``_normalize_signal_paths`` rewrites each non-null path to the POSIX path relative
    to *workspace* (the workspace itself spelled ``.``), preserving any ``:LINE`` tail.
    That is a spelling change only -- which signals are produced, in what order, and
    with what other fields is untouched, and at the default ``--workspace .`` the two
    namespaces already coincided, so the root scan is byte-identical. It lives here,
    not in the collectors, because ``path`` is a wire key that ``--exclude-path`` and
    ``--baseline`` both compare on: see ``_normalize_signal_paths`` for why one owner
    is the point.

    This seam also DEFINES the lifetime of the two shared perception caches: the
    collector loop runs inside one ``text_source.scan_scope()`` AND one
    ``dir_source.walk_scope()``, so a file the content collectors overlap on is
    read and decoded ONCE per scan, and a directory tree the walking collectors
    overlap on is traversed ONCE per scan. Neither is ever held across scans. That
    is scoping only -- which signals are produced, in what order, and with what
    fields is byte-identical to before -- and it applies to every verb that scans
    through here, since they all share this one loop.
    """
    # Explicitly annotated: the `len(signals)` read below now precedes the first
    # `extend`, so mypy can no longer infer the element type from usage.
    signals: list[ContextSignal] = []
    # ONE shared read+decode per file for the whole scan. The three content
    # collectors (todos / merge_conflict / syntax_error) walk overlapping file
    # sets and each used to read them independently; inside this scope the first
    # one to reach a path pays the decode and the others are served the same
    # string. Wrapping the LOOP (not each collect() call) is what makes the
    # sharing cross-collector, and it is the only change here: `only=` filtering,
    # the never-raise isolation and the `timings` sink below are untouched. The
    # scope empties the cache on both edges even if a collector raises, so no
    # text ever survives a scan -- see collectors/text_source for why the
    # lifetime is exactly one scan.
    # The dir scope is the same idea one level up, on dirents instead of bytes:
    # the walking collectors all walk the SAME root, so before this the workspace
    # was traversed once per walking collector. Inside this scope the first one to
    # reach a root pays the traversal and the rest are served the same pruned
    # listing. Both scopes wrap the LOOP (not each collect() call), which is what
    # makes the sharing cross-collector, and both empty on entry and in a finally,
    # so nothing survives a scan even if a collector raises.
    with text_source.scan_scope(), dir_source.walk_scope():
        for collector in all_collectors():
            if only is not None and collector.name not in only:
                continue
            started = time.perf_counter()
            before = len(signals)
            try:
                signals.extend(collector.collect(workspace))
            except Exception as exc:  # noqa: BLE001 - deliberate: contain a buggy collector
                # A raising collector VIOLATES the §4.1 "never raises -> []" contract,
                # so it is a bug IN THAT COLLECTOR. The orchestration layer's job is to
                # contain-and-surface it (log + skip), never propagate it and take down
                # every verb that shares this seam. Broad by design: any exception a
                # collector leaks must be isolated, not just a known subset.
                #
                # SCOPE, measured: this branch is UNREACHABLE for everything the product
                # ships. Every entry in ``all_collectors()`` inherits ``BaseCollector``,
                # whose ``collect`` absorbs the failure itself, so it -- not this line --
                # is what reports a broken SHIPPED collector. What survives here is the
                # only cover for a THIRD-PARTY collector that satisfies the Protocol
                # structurally without inheriting that base (the seam double in
                # ``test_iter19_behavior.py``), which is exactly why it is kept: the
                # registry is a public extension point and this loop must not assume the
                # wrapper is present. Two emit sites, disjoint populations, by design.
                _LOG.warning("collector %r raised, skipping: %s", collector.name, exc)
            if timings is not None:
                # Recorded AFTER the try/except, so a collector that RAISED is still
                # timed and still gets a row -- a broken collector is exactly the one
                # whose cost you want attributed. Its containment WARNING is inside
                # the window by design: the row reports what this SEAM spent on that
                # collector, not an idealized inner duration.
                #
                # The count is the DELTA in the shared list, never len() of a captured
                # return value. That keeps the extend() call above VERBATIM (so a
                # generator that yields then raises still contributes what it yielded,
                # exactly as today) and makes the reconciliation invariant true by
                # construction: the per-collector counts always sum to the snapshot's
                # signal count, so the table can never quietly disagree with the
                # listing it annotates.
                timings.append(
                    (
                        collector.name,
                        (time.perf_counter() - started) * 1000.0,
                        len(signals) - before,
                    )
                )
    # One namespace for the published key, applied AFTER the loop so every collector
    # -- including any added later -- is normalized by construction, and BEFORE the
    # snapshot so no caller can ever observe the un-normalized form.
    _normalize_signal_paths(workspace, signals)
    return WorkspaceSnapshot(root=str(workspace), signals=signals)


def _write_slate(slate: GoalSlate, out: Path) -> None:
    """Persist the slate as pretty JSON atomically, creating parent dirs as needed.

    WHY temp sibling + ``os.replace`` (the same guarantee :class:`Checkpoint`
    documents for its own snapshot): a crash or kill mid-write must never leave a
    truncated slate behind. ``os.replace`` is atomic on the same filesystem, and
    writing the temp file as a SIBLING of *out* is what keeps the rename on that
    one filesystem, so a reader always sees either the previous slate or the
    complete new one -- never a half-written prefix.

    The mechanism itself is :func:`~proactive_loop.models.atomic_write_text`, the one
    primitive every writer in the product delegates to.

    Load-bearing since ``watch --out-dir`` made this a PER-TICK writer: a
    watcher normally exits by Ctrl-C or a kill, and a truncated ``slate-NNN.json``
    would be rejected by the two readers of that stream (``diff``, ``explain``).
    """
    atomic_write_text(out, slate.model_dump_json(indent=2))


def _write_snapshot_document(snapshot: WorkspaceSnapshot, out: Path) -> None:
    """Persist what a scan PERCEIVED as one ``signals --json``-shaped document, atomically.

    WHY the record exists at all: ``_cmd_scan`` collects a snapshot, hands it to the
    synthesizer, and then DROPS it -- so a written slate is a claim with no evidence,
    and its goals' free-text ``sources`` cannot be checked against anything. ``signals
    --json`` is NOT a substitute, because it is a SECOND collect over a possibly-changed
    tree and several collectors are mtime-driven, so it answers a different question at a
    different time. This writes the very snapshot the slate was synthesized FROM.

    WHY it reuses :func:`_signals_json_payload` with no filters rather than dumping the
    model: that builder is already the published wire contract -- exactly the two top-level
    keys ``workspace_root`` and ``signals``, each entry exactly the six
    ``_SIGNAL_IDENTITY_KEYS`` -- and it deliberately excludes the model's ``timestamp`` and
    the snapshot's ``collected_at`` (the iter-08 schema-leak discipline). Two consequences
    are free rather than newly decided: the document is DETERMINISTIC, so two scans of an
    unchanged tree diff clean, and it is accepted verbatim by the shipped
    :func:`_load_signal_baseline`, so one ``scan --snapshot base.json`` yields both the
    slate and a ready ``signals --baseline`` ratchet document. A ``model_dump`` would leak
    ``timestamp`` and break both.

    WHY temp sibling + ``os.replace`` + ``finally`` cleanup: the same discipline
    :func:`_write_slate` documents (and :class:`Checkpoint` before it). ``os.replace`` is
    atomic on one filesystem and the temp file is a SIBLING of *out*, which is what keeps
    the rename on that filesystem, so a reader -- here a later ``--baseline`` load -- sees
    either the previous document or the complete new one, never a truncated prefix that
    would fail-closed with a schema error. Parents are created on demand, matching the
    ``--out`` guard's promise that a fully-absent parent chain is legal. All of it is
    delegated to :func:`~proactive_loop.models.atomic_write_text`.
    """
    atomic_write_text(out, json.dumps(_signals_json_payload(snapshot), indent=2))


def _checked_workspace(raw: str) -> Path | None:
    """The ``--workspace`` INPUT guard: that root as a ``Path``, or ``None`` once rejected.

    ONE home for a rule every ``--workspace`` verb needs and each used to hand-copy, so the
    next such verb inherits both the check and its exact wording. Every collector tolerates a
    missing directory (SPEC 4.1), so without this front door a mistyped root degrades to an
    empty slate at exit 0 and hides the real fault -- the path. It PRINTS (rather than handing
    back a message like the ``*_guard`` helpers below) to keep every call site two lines and
    this rejection FIRST: ahead of ``_settings``, the output-target guards, ``create_client``
    and every collector. ``is_dir()`` never ``exists()``: a file where the root belongs is as
    unusable as an absent one. An EMPTY value is rejected before ``Path`` sees it, because
    ``Path("")`` is ``.``: an unset shell variable (``--workspace "$WS"``) would otherwise
    scan the current directory at exit 0 -- the same silent wrong-tree fault, just hidden.
    """
    if raw == "":
        print("error: workspace not found: '' (empty --workspace)", file=sys.stderr)
        return None
    workspace = Path(raw)
    if not workspace.is_dir():
        print(f"error: workspace not found: {workspace}", file=sys.stderr)
        return None
    return workspace


def _state_dir_guard(state_dir: Path) -> str | None:
    """Reject a ``--state-dir`` that exists but is not a directory (message-or-``None``).

    WHY a fail-fast structural check, not a permission probe: ``scan``/``run``/
    ``dispatch`` later create ``state_dir`` on demand (``ensure_dir``) and write
    the slate + run directory UNDER it, so an EXISTING non-directory (a regular
    file, a device) makes those writes raise a raw OS errno (``[Errno 17] File
    exists`` / ``[Errno 20] Not a directory``) AFTER the expensive
    collect->synthesize pipeline already ran and printed a success-looking table.
    Catching it up front -- the mirror image of the ``--workspace`` INPUT guard --
    turns that late, leaked errno into one clean actionable line and spares a live
    provider's LLM budget. An ABSENT state-dir is legal (made on demand); only an
    existing non-directory is rejected. Structural typing only -- no ``os.access``
    write-permission pre-detection (out of scope, keeps the guard deterministic).
    """
    if state_dir.exists() and not state_dir.is_dir():
        return f"--state-dir is not a directory: {state_dir}"
    return None


def _run_dir_guard(run_dir: Path) -> str | None:
    """Reject a ``--run-dir`` that exists but is not a directory (message-or-``None``).

    WHY a separate message from "no checkpoint found": the common slip after a crash
    is pasting the run's ``checkpoint.json`` FILE instead of its directory, and
    "no checkpoint found in .../checkpoint.json" is false and points nowhere. The
    wording mirrors :func:`_state_dir_guard` so one handler words the same mistake
    the same way for both flags. ``exists()``/``is_dir()`` follow symlinks, so a
    link to a run dir is accepted and a dangling link falls through to the
    missing-path message. It runs before any checkpoint or ``meta.json`` read.
    """
    if run_dir.exists() and not run_dir.is_dir():
        return f"--run-dir is not a directory: {run_dir}"
    return None


def _resolve_run_id(args: argparse.Namespace, run_dir: Path) -> Path:
    """Resolve a bare run id (``run-<id>``, as ``runs`` prints it) under the state dir.

    WHY: the ``runs`` table names each run by its id, and the state dir is rarely
    the cwd, so pasting that id into ``--run-dir`` used to miss. Path first, then
    id: a ``run_dir`` that exists is returned untouched, as is any value with more
    than one path component (or ``.``/``..``), so every real path keeps its
    byte-identical behaviour. Only a bare name that exists nowhere is retried as
    ``<state-dir>/<name>``, and only when that is a directory. Otherwise the input
    comes back unchanged, so the caller's "no checkpoint found in <value>" message
    still names what the user typed. The state dir is resolved lazily, on that
    fallback alone.
    """
    if run_dir.exists() or len(run_dir.parts) != 1 or run_dir.name in {"", ".", ".."}:
        return run_dir
    candidate = _settings(args).state_dir / run_dir
    return candidate if candidate.is_dir() else run_dir


def _out_target_guard(out: Path, *, flag: str = "--out") -> str | None:
    """Reject a FILE output target that cannot become a writable file (message-or-``None``).

    Pre-detects the two STRUCTURAL failures that otherwise surface only at the
    real write -- after the whole pipeline renders a success-looking table --
    leaking a raw OS errno (the mirror image of the ``--workspace`` INPUT guard):
      * ``out`` is itself a directory -> a text write raises
        ``[Errno 21] Is a directory``.
      * an EXISTING component of ``out``'s parent chain is a NON-directory (a file
        sitting where a directory must be) -> parent creation / write raises
        ``[Errno 20] Not a directory``.
    A fully-absent parent chain is LEGAL: ``_write_slate`` makes parents on demand,
    so the deepest existing ancestor of an all-new path is a directory and the
    guard allows it. The ancestor walk provably terminates: the filesystem root
    (``/``) and ``.`` both always ``exists()``, so it always reaches an existing
    node. Structural typing only -- no ``os.access`` / write-permission /
    read-only-mount pre-detection (a correctly-typed but unwritable path still
    surfaces its real error at the write via ``main()``), keeping the guard
    deterministic and side-effect-free.

    ``flag`` is the OPTION NAME the message blames, keyword-only and defaulting to
    ``"--out"`` so every pre-existing message stays byte-identical (three of them are
    pinned verbatim by ``test_iter44_behavior.py``). It exists because the structural
    failure is a property of a FILE TARGET, not of one option: ``scan --snapshot`` has
    the same two failure modes and must not be told its ``--out`` is wrong. Parameterizing
    the blame keeps ONE guard authoritative for both, which is the same
    one-definition-two-readers reasoning ``_SIGNAL_IDENTITY_KEYS`` gives.
    """
    if out.is_dir():
        return f"{flag} is a directory: {out}"
    anc = out.parent
    while not anc.exists():
        anc = anc.parent
    if not anc.is_dir():
        return f"{flag} parent is not a directory: {anc}"
    return None


def _out_dir_guard(out_dir: Path) -> str | None:
    """Reject a ``watch --out-dir`` that cannot become a slate DIRECTORY (message-or-``None``).

    WHY a distinct helper rather than reusing ``_out_target_guard``: that guard is
    for a FILE target, so its first clause has the opposite polarity -- it
    REJECTS ``is_dir()``, which is exactly what a valid ``--out-dir`` is. What is
    shared is the failure MODE this pre-detects: without it, an existing
    non-directory only surfaces at the first tick's write, as a raw OS errno
    (``[Errno 17] File exists`` / ``[Errno 20] Not a directory``) leaked AFTER a
    successful-looking table was already printed and a live provider's budget
    already spent -- and on a long-lived watcher that mistake would repeat every
    tick. So the two structural failures are caught up front:
      * ``out_dir`` EXISTS but is not a directory (the ``_state_dir_guard``
        polarity: the slate files must live INSIDE it).
      * an EXISTING component of its parent chain is a NON-directory (a file
        sitting where a directory must be).
    A fully-absent path is LEGAL -- ``_write_slate`` creates parents on demand --
    so the deepest existing ancestor of an all-new path is a directory and the
    guard allows it. The ancestor walk provably terminates: ``/`` and ``.`` both
    always ``exists()``. Structural typing only (no ``os.access`` probe), keeping
    the guard deterministic and side-effect-free.
    """
    if out_dir.exists() and not out_dir.is_dir():
        return f"--out-dir is not a directory: {out_dir}"
    anc = out_dir.parent
    while not anc.exists():
        anc = anc.parent
    if not anc.is_dir():
        return f"--out-dir parent is not a directory: {anc}"
    return None


def _stream_slates(stream_dir: Path) -> list[Path]:
    """Every stream slate in *stream_dir*, oldest-first by PARSED INTEGER index.

    The reader half of the `watch --out-dir` stream, backing `diff --dir`: the
    caller takes the last two entries to diff the newest tick against the one
    before it.

    WHY ordering by the parsed int rather than by filename: the pad is only 3
    wide, so past 999 ticks a lexicographic sort inverts the pair
    (``slate-1000.json`` sorts BEFORE ``slate-999.json``) and `diff` would
    silently report the change feed backwards. The secondary sort on the name
    keeps the result deterministic if two names map to one index (``slate-1.json``
    beside ``slate-001.json``), because ``iterdir()`` order is OS-dependent.

    Non-stream entries are SKIPPED, never errors -- a stream directory legitimately
    holds other files -- and ``is_file()`` is checked so a DIRECTORY whose name
    happens to match the convention can never be selected and handed to a loader.
    """
    indexed: list[tuple[int, str, Path]] = []
    for entry in stream_dir.iterdir():
        index = _stream_slate_index(entry.name)
        if index is None or not entry.is_file():
            continue
        indexed.append((index, entry.name, entry))
    indexed.sort(key=lambda row: (row[0], row[1]))
    return [row[2] for row in indexed]


def _resolve_slate_arg(slate_path: Path, *, explicit: bool) -> Path | None:
    """The slate FILE behind a ``--slate`` argument, or ``None`` after printing the refusal.

    WHY one resolver for ``explain``/``verify``/``dispatch``: ``watch --out-dir`` writes
    a stream DIRECTORY, and the verbs that inspect or approve its output used to refuse
    it with a misleading ``slate file not found`` on a path that plainly exists. An
    EXPLICIT directory now means "the newest tick in that stream", picked by the same
    ``_stream_slates`` ordering ``diff --dir``/``trend --dir`` use (parsed integer index,
    so ``slate-1000`` beats ``slate-999``). It never falls back to an older tick.

    The resolved path is echoed on stderr -- the operator delegated the choice, so they
    must see which file was acted on -- and never on stdout, which stays one parseable
    ``--json`` document. It is joined from the argument as typed, not made absolute.
    Only an explicit ``--slate`` is resolved this way: a DEFAULTED
    ``<state_dir>/slate.json`` is a file contract, so its behaviour is unchanged. The
    ``slate file not found`` line is byte-identical to the one each loader printed, and
    an empty or non-stream directory is refused with that same prefix plus the shape.
    """
    if explicit and slate_path.is_dir():
        slates = _stream_slates(slate_path)
        if not slates:
            # Still a `slate file not found` line: no slate FILE could be picked, and
            # the shape is built from the `_STREAM_SLATE_*` constants so this message
            # can never drift from the convention the writer uses.
            print(
                f"error: slate file not found: {slate_path} is a directory with no "
                f"stream slate ({_STREAM_SLATE_PREFIX}<NNN>{_STREAM_SLATE_SUFFIX})",
                file=sys.stderr,
            )
            return None
        print(f"resolved newest slate: {slates[-1]}", file=sys.stderr)
        return slates[-1]
    if not slate_path.is_file():
        print(f"error: slate file not found: {slate_path}", file=sys.stderr)
        return None
    return slate_path


def _stream_dir_producer_hint(stream_dir: Path) -> str:
    """The remediation line under a ``--dir`` refusal: the ONE command that FILLS it.

    WHY a refusal earns a second line at all: the slate stream both ``diff --dir`` and
    ``trend --dir`` consume has exactly ONE producer in this product -- ``watch
    --out-dir`` -- yet each refusal named neither that command nor the filename shape it
    had just looked for, so it reported only that nothing matched. The reader most likely
    to hit it followed the README quickstart, whose state dir holds one-shot documents
    under different names entirely, so "found 0" reads as "this tool is broken" rather
    than "you have not started the producer yet". An inspector that refuses should say
    what would satisfy it -- the same argument that already makes ``run`` print
    paste-ready ``pla dispatch`` lines for the goals it did not dispatch
    (:func:`_render_deferred_dispatches`), applied to the one producer/consumer pair that
    lacked it. It is deliberately NOT an ``error:`` line: the refusal above is the fault
    report, this is guidance, the same split ``gate:`` already draws.

    WHY it composes :func:`_stream_slate_name` and :func:`_pasteable_slate_arg` instead of
    spelling either convention itself. A hand-written filename would be a SECOND source of
    truth for the stream shape and would keep advertising the old one after a prefix or pad
    change -- exactly the silent writer/reader drift the three ``_STREAM_SLATE_*``
    constants exist to prevent, and here it would be worse than silent, because the tool
    would be printing a command whose output it then refuses to read. A relative directory
    would break the other half of the promise: this text is an instruction to a HUMAN who
    may paste it into any shell, and the caller's ``--dir`` spelling is routinely relative,
    so the absolute form is what makes the pasted command land in the directory the user
    was just asking about.

    WHY the printed command carries ``--provider``/``--scripted-responses`` and an explicit
    ``--interval 0`` rather than the shortest argv that mentions ``--out-dir``. This text
    promises a command that FILLS the directory, and the two defaults conspire to break that
    promise in ways a reader cannot see: ``--provider`` defaults to the scripted provider,
    which raises per tick unless a script file is configured, and ``watch`` is resilient by
    design (:func:`_on_scan_error`), so the run ends exit 0 having written NOTHING -- the
    consumer then re-prints this very line and its count gets worse, not better. ``--interval``
    defaults to an hour and the wait sits BETWEEN scans, so the two ticks a ``diff --dir``
    needs would arrive an hour apart. Both tokens therefore belong to the promise, not to
    taste; the shipped offline chain in ``README.md`` passes exactly the same set. Keep them
    if this line is ever reworded -- a shorter command here is a command that does not work.

    WHY ``WORKSPACE`` and ``SCRIPT`` stay upper-case placeholders while ``--out-dir`` is
    rendered concretely: the directory is the one value this process actually knows (the
    caller just named it), and the other two are choices only the reader can make. Upper-case
    is this repo's settled spelling for "substitute this", so the line stays one paste plus
    two obvious substitutions instead of guessing a workspace path that may not exist.

    Returns ONE line (no trailing newline): the callers print it directly after their own
    refusal, so a caller can never widen the refusal to two paragraphs by accident.
    """
    return (
        f"hint: `pla watch --out-dir {_pasteable_slate_arg(stream_dir)} "
        f"--workspace WORKSPACE --provider scripted --scripted-responses SCRIPT "
        f"--max-scans 2 --interval 0` writes that stream, "
        f"one file per tick, starting at {_stream_slate_name(1)}"
    )


def _ranked_pairs(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> list[tuple[CandidateGoal, DispatchDecision]]:
    """First ``top`` ranked (goal, decision) pairs: ONE seam so every scan format agrees."""
    pairs = list(zip(slate.ranked(), decisions))
    return pairs if top is None else pairs[:top]


def _render_table(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> str:
    """Render the ranked slate + gate outcome as a plain-text table.

    Rows are in ranked() order so the top actionable (AUTO_DISPATCH) goal is the
    first such row -- matching the order the gate decisions were computed in.

    ``top`` caps the printed data rows to the first N ranked ``(goal, decision)``
    pairs. ``None`` (the default, and the only value a bare ``scan`` ever passes)
    is byte-identical to the pre-flag render. Slicing NEVER re-orders -- it takes
    the first N of the EXISTING ranked pairs, so shown rows are ranks
    ``1..min(N, M)``, highest score first. The ``(no candidate goals)`` marker
    keeps keying off the FULL ``slate.goals``, so it fires iff the WHOLE slate is
    empty, independent of ``top``.
    """
    header = f"{'#':>2}  {'DECISION':<14} {'SCORE':>7}  {'CATEGORY':<13} TITLE"
    lines = [header, "-" * max(len(header), 60)]
    pairs = _ranked_pairs(slate, decisions, top)
    for rank, (goal, decision) in enumerate(pairs, start=1):
        lines.append(
            f"{rank:>2}  {decision.decision.value:<14} {goal.score:>7.2f}  "
            f"{goal.category.value:<13} {goal.title}"
        )
    if not slate.goals:
        lines.append("(no candidate goals)")
    return "\n".join(lines)


def _md_cell(text: str) -> str:
    """Sanitize one string for a GitHub-flavored Markdown table cell.

    Two hazards can break a GFM table layout, and this collapses both so every
    goal renders as exactly one physical row with a constant number of ``|``
    delimiters no matter what the synthesizer put in a title: (1) an embedded
    newline or whitespace run -- ``" ".join(text.split())`` flattens ANY
    whitespace (incl. ``\n``/``\t``) to single spaces; (2) a literal ``|`` inside
    the value -- escaped to ``\\|`` AFTER the collapse so the delimiter count the
    renderer emits is the only unescaped ``|`` on the line.
    """
    return " ".join(text.split()).replace("|", "\\|")


def _render_markdown(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> str:
    """Render the ranked slate + gate outcome as a paste-ready GFM table.

    A pure, disk-free function of ``(slate, decisions)`` -- like ``_render_table``
    it consumes the SAME ``zip(slate.ranked(), decisions)``, so the markdown, the
    json payload, and the human table can never disagree on order or gate outcome.
    Fixed 5-column shape ``| # | decision | score | category | title |``; every
    text cell is routed through ``_md_cell`` (behavior 8) and the score cell is
    ``:.2f`` (matching the table). An empty slate degrades to the same
    ``(no candidate goals)`` marker ``_render_table`` uses, after the header rows.

    ``top`` caps the printed data rows to the first N ranked pairs (identical
    slice discipline to ``_render_table``); ``None`` is byte-identical to the
    pre-flag render and the ``(no candidate goals)`` marker still keys off the
    FULL slate, so it is independent of ``top``.
    """
    lines = [
        "| # | decision | score | category | title |",
        "| --- | --- | --- | --- | --- |",
    ]
    pairs = _ranked_pairs(slate, decisions, top)
    for rank, (goal, decision) in enumerate(pairs, start=1):
        lines.append(
            f"| {rank} | {_md_cell(decision.decision.value)} | {goal.score:.2f} "
            f"| {_md_cell(goal.category.value)} | {_md_cell(goal.title)} |"
        )
    if not slate.goals:
        lines.append("(no candidate goals)")
    return "\n".join(lines)


def _scan_json_payload(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> dict[str, Any]:
    """Build the ``scan --format json`` document as a pure function of inputs.

    Exactly two top-level keys -- ``workspace_root`` (the scanned path) and
    ``goals`` (an array in ``slate.ranked()`` order, the SAME ``zip`` the table and
    markdown use, so all three agree on order and gate outcome). Each goal is an
    explicit dict of exactly the seven contract keys, with ``category``/``decision``
    emitted as their str-Enum ``.value`` (never a ``GoalCategory.``/``AutonomyDecision.``
    repr) -- mirroring ``_run_row`` and ``trace --json``. Kept pure/disk-free so it
    is unit-testable without touching a workspace or a client.

    ``top`` caps the ``goals`` array to the first N ranked pairs (the SAME slice
    the table/markdown renderers apply, so the three stay consistent). The wire
    schema is UNCHANGED -- still exactly the two keys ``workspace_root`` and
    ``goals`` -- ``top`` only SHORTENS the array; it never adds a count field.
    ``None`` yields the full array (byte-identical to the pre-flag payload).
    """
    pairs = _ranked_pairs(slate, decisions, top)
    return {
        "workspace_root": slate.workspace_root,
        "goals": [
            {
                "id": goal.id,
                "title": goal.title,
                "category": goal.category.value,
                "score": goal.score,
                "appropriate_now": goal.appropriate_now,
                "decision": decision.decision.value,
                "reason": decision.reason,
            }
            for goal, decision in pairs
        ],
    }


def _render_csv(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> str:
    """Render the ranked slate + gate outcome as an RFC-4180 CSV data stream.

    A pure, disk-free function of ``(slate, decisions)`` -- like ``_render_table`` /
    ``_render_markdown`` / ``_scan_json_payload`` it consumes the SAME
    ``zip(slate.ranked(), decisions)``, so the csv can never disagree with the
    human table, the markdown table, or the json payload on order, score, or gate
    outcome. Five columns exactly: ``rank, decision, score, category, title`` (the
    same column set as ``markdown``/``table`` -- an ``id`` column is deliberately out
    of scope for cross-format consistency).

    WHY the stdlib ``csv`` module and NOT a manual comma-join: RFC-4180 quoting
    *preserves* commas, double-quotes, AND embedded newlines inside a field, so a
    consumer (Excel / Google Sheets / ``pandas.read_csv`` / ``csvkit``) recovers the
    EXACT ``title`` string. ``_render_markdown``'s ``_md_cell`` deliberately does the
    OPPOSITE -- it collapses every whitespace run (incl. ``\n``) to a single space and
    escapes ``|`` so a title always renders as one physical GFM row -- so markdown
    provably cannot round-trip such a title. The two formats target different
    consumers (a spreadsheet vs a GitHub comment) with different escaping.

    ``QUOTE_MINIMAL`` (the default dialect) quotes a field ONLY when it contains the
    delimiter, a quote, or a line terminator, so the common case stays unquoted and
    diff-friendly. Titles are written VERBATIM (the raw string); the score cell is
    ``f"{score:.2f}"`` (byte-identical to the markdown/table score cell for the same
    inputs) and enums render as their ``.value`` strings.

    An empty slate yields the HEADER ROW ONLY -- a valid empty CSV table -- with NO
    ``(no candidate goals)`` prose marker (that would corrupt the data stream). This
    differs deliberately from ``table``/``markdown``, which append that marker.

    ``top`` caps the emitted data rows to the first N ranked pairs (identical slice
    discipline to the other renderers); ``None`` shows all. The persisted slate file
    is always the COMPLETE record regardless of ``top`` (that write is ``_cmd_scan``'s
    job, not this pure renderer's).

    Returns the full CSV document as a string (the stdlib writer uses ``\r\n`` row
    terminators, including after the final row, per RFC-4180). The caller emits it
    with NO extra trailing newline so ``csv.reader`` over the stdout yields exactly
    the header + data rows and no spurious blank row.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)  # default = RFC-4180, QUOTE_MINIMAL
    writer.writerow(["rank", "decision", "score", "category", "title"])
    pairs = _ranked_pairs(slate, decisions, top)
    for rank, (goal, decision) in enumerate(pairs, start=1):
        writer.writerow(
            [
                str(rank),
                decision.decision.value,
                f"{goal.score:.2f}",
                goal.category.value,
                goal.title,
            ]
        )
    return buffer.getvalue()


# Inline CSS for the ``html`` format. Kept intentionally tiny and self-contained
# (no @font-face, no url(...), no external anything) so the rendered document
# opens offline with zero network -- the whole point of a shareable artifact. It
# must never contain the substrings ``http://``/``https://``/``<link``/``<script``
# (behavior 2 asserts their absence), so the style stays plain declarations only.
_HTML_STYLE = (
    "body { font-family: -apple-system, Segoe UI, Helvetica, Arial, sans-serif; "
    "margin: 2rem; color: #1a1a1a; }\n"
    "h1 { font-size: 1.25rem; margin-bottom: 1rem; }\n"
    "table { border-collapse: collapse; width: 100%; font-size: 0.95rem; }\n"
    "th, td { border: 1px solid #cccccc; padding: 0.4rem 0.6rem; "
    "text-align: left; vertical-align: top; }\n"
    "th { background: #f2f2f2; }\n"
    "tr:nth-child(even) td { background: #fafafa; }"
)


def _render_html(
    slate: GoalSlate, decisions: list[DispatchDecision], top: int | None = None
) -> str:
    """Render the ranked slate + gate outcome as one self-contained HTML document.

    A pure, disk-free function of ``(slate, decisions)`` -- like ``_render_table`` /
    ``_render_markdown`` / ``_scan_json_payload`` / ``_render_csv`` it consumes the
    SAME ``zip(slate.ranked(), decisions)``, so the HTML can never disagree with the
    other four formats on order, score, or gate outcome. Fixed 5-column shape
    (``#, decision, score, category, title``) matching every other format -- an
    ``id`` column is deliberately out of scope for cross-format consistency.

    WHY inline ``<style>`` + stdlib ``html.escape`` ONLY: the point of the ``html``
    format is a *shareable* artifact a non-terminal stakeholder can open in a browser
    or paste into a wiki/PR, so the document must be SELF-CONTAINED -- no external
    stylesheet/font/CDN/script (it opens offline) and no markup injection. Every
    dynamic cell (title, decision/category ``.value``) is routed through
    ``html.escape`` (default ``quote=True``, so a ``\"`` in a title becomes ``&quot;``);
    any synthesizer-produced title round-trips as visible text and can never break
    the table or smuggle a tag. ``html`` is stdlib, so the pydantic-v2-only runtime
    dependency rule is honored.

    An empty slate degrades to a well-formed document with the header table plus a
    single ``(no candidate goals)`` row (mirroring ``_render_table`` /
    ``_render_markdown``, NOT the bare data stream of ``csv`` / ``json`` -- ``html``
    is a rendered presentation format). Like those two the marker keys off the FULL
    ``slate.goals``, so it fires iff the WHOLE slate is empty, independent of ``top``.

    ``top`` caps the emitted DATA rows to the first N ranked pairs (identical slice
    discipline to the other renderers); ``None`` shows all. The persisted slate file
    is ALWAYS the complete record regardless of ``top`` (that write is ``_cmd_scan``'s
    job, not this pure renderer's). Returns the document with NO trailing newline; the
    caller ``print``s it, so stdout ends with exactly one ``\n`` after ``</html>``.
    """
    pairs = _ranked_pairs(slate, decisions, top)
    body_rows = [
        "    <tr>"
        f"<td>{rank}</td>"
        f"<td>{html.escape(decision.decision.value)}</td>"
        f"<td>{goal.score:.2f}</td>"
        f"<td>{html.escape(goal.category.value)}</td>"
        f"<td>{html.escape(goal.title)}</td>"
        "</tr>"
        for rank, (goal, decision) in enumerate(pairs, start=1)
    ]
    if not slate.goals:
        # Empty-slate marker: one row spanning all five columns whose text content is
        # exactly ``(no candidate goals)`` (behavior 9), mirroring table/markdown. It
        # keys off the FULL slate, so an empty slate always shows it regardless of top.
        body_rows = ['    <tr><td colspan="5">(no candidate goals)</td></tr>']
    return "\n".join(
        [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '<meta charset="utf-8">',
            "<title>Proactive goal slate</title>",
            "<style>",
            _HTML_STYLE,
            "</style>",
            "</head>",
            "<body>",
            "<h1>Proactive goal slate</h1>",
            "<table>",
            "  <thead>",
            "    <tr><th>#</th><th>decision</th><th>score</th>"
            "<th>category</th><th>title</th></tr>",
            "  </thead>",
            "  <tbody>",
            *body_rows,
            "  </tbody>",
            "</table>",
            "</body>",
            "</html>",
        ]
    )


def _render_run_summary(
    goal: CandidateGoal, state: RunState, run_dir: Path, tools: ToolRegistry
) -> str:
    """Human summary of a finished loop run: status, budget use, retries, artifacts.

    The ``retries`` line makes the product's headline "resilient by design"
    observable: it reports how many transient throttle/timeout blips the L0 layer
    silently recovered from during the run (0 for a clean run). The same line
    also reports ``parse errors`` -- how many malformed PLAN/CHECK replies the L1
    fail-safe absorbed -- so a post-mortem can tell throttle pressure apart from
    model garbage without re-reading the live ``L1 degraded `` WARNING stream.
    """
    lines = [
        "",
        f"dispatched : {goal.title}  (id={goal.id})",
        f"status     : {state.status.value}",
        f"iterations : {state.iterations_used}    llm calls: {state.llm_calls_used}",
        f"retries    : {state.retries}    parse errors: {state.parse_errors}",
        f"run dir    : {run_dir}",
    ]
    artifacts = tools.artifacts()
    if artifacts:
        lines.append("artifacts  :")
        lines.extend(f"  - {tools.artifacts_dir / rel}" for rel in artifacts)
    else:
        lines.append("artifacts  : (none)")
    return "\n".join(lines)


def _dispatched_json_payload(
    dispatched: tuple[RunState, Path, ToolRegistry],
) -> dict[str, Any]:
    """Build the machine-readable document for ONE finished dispatch.

    The nine keys are ALWAYS present so a consumer can index without ``.get``
    gymnastics: ``goal_id``, ``run_id``, ``status``, ``run_dir``, ``artifacts``,
    ``iterations_used``, ``llm_calls_used``, ``retries``, ``parse_errors``.

    WHY this is its own pure function rather than a dict literal inline in
    :func:`_run_json_payload`: TWO verbs publish this same fact set --- ``run --json``
    nests it under ``dispatched``, and ``dispatch --json`` publishes it at top level
    --- and a copied literal is how one CLI grows two dialects of one document. One
    builder makes divergence unrepresentable rather than merely discouraged.

    WHY the whole ``_execute_goal`` triple arrives as ONE argument: the terminal
    ``RunState``, the run directory and the ``ToolRegistry`` are true together or not
    at all, so a single parameter makes an inconsistent call impossible to write.
    Enum status is emitted as ``.value`` (never a ``RunStatus.`` repr) to match
    ``checkpoint.json``, which is ``RunState.to_json()`` --- that is what lets a
    consumer compare the reported status against the checkpoint on disk. Kept
    pure/disk-free, like :func:`_scan_json_payload`, so it is testable without
    running a loop.
    """
    state, run_dir, tools = dispatched
    return {
        "goal_id": state.goal.id,
        "run_id": state.run_id,
        "status": state.status.value,
        "run_dir": str(run_dir),
        # Absolute-ish paths (artifacts_dir joined with each relpath), the SAME
        # composition the human summary prints, so both renderings name the same
        # files and a consumer can open them without knowing the run layout.
        "artifacts": [str(tools.artifacts_dir / rel) for rel in tools.artifacts()],
        "iterations_used": state.iterations_used,
        "llm_calls_used": state.llm_calls_used,
        "retries": state.retries,
        "parse_errors": state.parse_errors,
    }


def _run_json_payload(
    slate: GoalSlate,
    slate_path: Path,
    top: CandidateGoal | None,
    needs_approval: list[CandidateGoal],
    dispatched: tuple[RunState, Path, ToolRegistry] | None,
    deferred: list[CandidateGoal],
) -> dict[str, Any]:
    """Build the ``run --json`` result document as a pure function of its inputs.

    The machine-readable twin of the two things ``run`` prints -- the ranked slate
    render and, when it auto-dispatches, :func:`_render_run_summary` -- so a script
    never has to re-glob the state dir and guess at ``run-*`` names to learn what an
    invocation produced.

    Exactly seven top-level keys, ALWAYS present so a consumer can index without
    ``.get`` gymnastics: ``workspace_root``, ``slate_path``, ``goal_count``,
    ``needs_approval``, ``top_goal``, ``dispatched``, ``deferred``. The "did it
    happen" facts are carried by VALUE, not by absence -- ``top_goal``/``dispatched``
    are ``null`` when there is no auto-dispatchable goal or the dispatch was skipped
    (``--dry-run``), and ``deferred`` is ``[]`` -- never absent, never ``null`` --
    when the gated slate holds fewer than two auto-approved goals.

    WHY ``goal_count`` and not ``goals``: ``scan --format json`` already publishes
    ``goals`` as an ARRAY of goal objects, and one key name meaning two types across
    the same CLI surface is exactly the kind of drift a machine surface must not
    ship. ``workspace_root`` is adopted verbatim from that payload (the same
    ``slate.workspace_root`` value) so the two documents agree where they overlap.

    WHY *dispatched* arrives as the whole ``_execute_goal`` triple rather than three
    separate optional parameters: the three facts are true together or not at all, so
    one argument makes an inconsistent call unrepresentable. The sub-document itself is
    built by :func:`_dispatched_json_payload`, which ``dispatch --json`` also calls, so
    the two verbs cannot drift into two dialects of one fact. Kept pure/disk-free, like
    :func:`_scan_json_payload`, so it is testable without running a loop.

    WHY *deferred* is a STRICT MIRROR of a ``needs_approval`` entry -- ``{id, title}``,
    with no paste-ready command string: the two keys answer the same question about
    two different classes, "which goals did this invocation NOT run", and publishing
    only one of them was backwards for an UNATTENDED consumer. The withheld goals it
    may not touch without a human were already here; the auto-approved goals a
    single-goal dispatch simply did not reach were not, and those are the only class
    the autonomy contract lets a script dispatch on its own. The command spelling
    stays on the HUMAN surface (:func:`_render_deferred_dispatches`) because a person
    has to type it, whereas a script composes its own argv from ``id`` -- so a command
    here would be a second spelling of one fact, free to drift from the first.
    """
    payload: dict[str, Any] = {
        "workspace_root": slate.workspace_root,
        "slate_path": str(slate_path),
        "goal_count": len(slate.goals),
        "needs_approval": [{"id": goal.id, "title": goal.title} for goal in needs_approval],
        "top_goal": None if top is None else {"id": top.id, "title": top.title},
        "dispatched": None,
        "deferred": [{"id": goal.id, "title": goal.title} for goal in deferred],
    }
    if dispatched is not None:
        payload["dispatched"] = _dispatched_json_payload(dispatched)
    return payload


def _write_meta(
    run_dir: Path,
    workspace_root: Path,
    artifacts_dir: Path,
    *,
    settings: Settings | None = None,
) -> None:
    """Record what a `resume` needs: the two roots, and the L1 budget it must obey.

    Written with the same temp-sibling + ``os.replace`` + ``finally``-cleanup
    idiom as :func:`_write_slate` and :class:`Checkpoint`, and for a sharper
    reason than either: this file is the ONLY record of ``workspace_root``, so a
    truncated ``meta.json`` costs a run its resumability even when the
    checkpoint written beside it is perfectly intact. Keeping the temp a SIBLING
    of the target holds the rename on one filesystem, where ``os.replace`` is
    atomic, so a reader sees either the previous metadata or the complete new
    file. The ``finally`` unlinks the temp -- best-effort, swallowing its own
    ``OSError`` so the PRIMARY failure is what reaches the caller -- because the
    run directory this writes into is a documented, user-visible layout that
    must not accumulate stray ``.tmp`` entries. Parent dirs are created on
    demand for parity with the sibling writers (the sole caller already creates
    the run dir, so that tolerance is idiom parity, not a live-bug fix) -- the idiom
    now BEING :func:`~proactive_loop.models.atomic_write_text`, shared with them.

    The THIRD thing a resume needs is the run's EFFECTIVE L1 budget
    (``max_iterations``/``max_llm_calls``), recorded when *settings* is given.
    ``iterations_used`` is a CUMULATIVE, checkpointed total that
    :class:`~proactive_loop.loop.GoalLoop` compares against
    ``settings.max_iterations``, so that bound is definitionally a per-RUN total --
    yet without this record it is sourced per-INVOCATION, and ``resume`` (which
    declares no budget flags) silently restored the built-in 8/24 default and drove
    the loop past a bound the user set. A safety bound a second verb resets is not a
    bound.

    *settings* is KEYWORD-ONLY and OPTIONAL because the budget is a fact only a
    caller mid-execution has: the sole production call site (:func:`_execute_goal`)
    always passes it, while a caller that only wants the roots persisted stays a
    three-argument call and writes the two-key file it wrote before.

    ``workspace_root`` is recorded ABSOLUTE because ``resume`` is re-invoked by a
    supervising script, often from another cwd, where a relative ``ws`` names
    nothing and the tools would quietly fall back to the artifacts dir. It uses
    ``Path.absolute()``, never ``resolve()``: symlinks stay unfollowed, so an
    input that is already absolute is recorded byte-identically.
    """
    payload: dict[str, object] = {
        "workspace_root": str(workspace_root.absolute()),
        "artifacts_dir": str(artifacts_dir),
    }
    if settings is not None:
        payload["max_iterations"] = settings.max_iterations
        payload["max_llm_calls"] = settings.max_llm_calls
    atomic_write_text(run_dir / _META_NAME, json.dumps(payload, indent=2))


def _read_meta(run_dir: Path) -> dict[str, Any]:
    """Load run metadata, or ``{}`` if none was written.

    A PRESENT but unparseable ``meta.json`` is mapped to ONE ``ValueError``
    naming the file, mirroring ``_load_slate``'s ``invalid slate file '<path>'``
    so the two metadata failures read as one family. The message is the whole
    point: ``resume`` is the recovery verb, and ``json``'s own reason
    (``Expecting value: line 1 column 1 (char 0)``) names neither the file nor
    the run dir, so a user could not tell a corrupt ``meta.json`` from a corrupt
    ``checkpoint.json``, a bad ``--scripted-responses`` script or a
    model-boundary failure -- all four exit ``1`` through the same ``main()``
    boundary. The decoder's reason is kept as the message tail, so naming the
    file does not hide the cause, and ``from None`` keeps stderr to that single
    ``error:`` line with no chained traceback.

    Wrapped HERE rather than at the call site so one message has one home:
    ``_run_row`` already catches ``ValueError`` and degrades to ``{}``, so
    ``pla runs`` keeps tolerating exactly the file it tolerates today (one bad
    run must never abort a listing), while ``_cmd_resume`` inherits the named
    error for free and no future caller can grow a second dialect of it.

    Deliberately NOT tolerated on the resume path: ``_cmd_resume`` feeds this
    result straight into ``Path(meta.get("workspace_root", "."))``, so degrading
    to ``{}`` there would resume the loop against the CWD *as if it were the
    workspace* -- a silent wrong-tree write, strictly worse than a named exit
    ``1``. A MISSING file is a different case and stays tolerant (``{}``): it is
    a run dir written before metadata existed, not a corrupt one.
    """
    path = run_dir / _META_NAME
    try:
        # The ``is_file`` short-circuit stays AHEAD of the parse (an absent file must
        # never reach the decoder), and the conditional-expression form is kept
        # deliberately: mypy infers ``dict[str, Any]`` for the joined branches,
        # whereas a bare ``return json.loads(...)`` returns ``Any`` and trips
        # ``no-any-return`` -- and this package uses no ``cast`` anywhere.
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError as exc:
        raise ValueError(f"invalid run metadata file '{path}': {exc}") from None


_META_BUDGET_KEYS = ("max_iterations", "max_llm_calls")


def _apply_recorded_budget(
    args: argparse.Namespace, run_dir: Path, meta: dict[str, Any]
) -> None:
    """Fold *run_dir*'s RECORDED L1 budget onto *args*, BELOW the environment.

    ``resume`` continues a run whose ``iterations_used`` is cumulative, so the
    bound the producing invocation ran under is the bound this one must respect;
    without this fold ``_settings`` reads both budget attributes as absent on
    resume's namespace and the built-in 8/24 default silently replaces, say, a
    ``--max-iterations 1``.

    WHY it writes onto the handler's OWN namespace rather than taking a branch in
    :func:`_settings`: the two budget flags are declared on ``run`` alone and that
    parser fact is contracted, so injecting the recorded values here lets the ONE
    shared fold apply them exactly as it applies a flag -- no second settings path,
    no new flag on ``resume``, and every other verb untouched.

    WHY it consults ``os.environ`` directly instead of reading ``Settings``: the
    precedence must be ``PLA_MAX_*`` env > recorded > built-in default, and
    ``Settings.from_env`` cannot report WHERE a value came from -- an env var equal
    to the default is indistinguishable from no env var at all. So this asks the
    environment the same question ``config.py``'s own reader asks (present AND
    non-empty), through config's ``ENV_PREFIX`` so the two cannot drift on the
    prefix, and skips the injection when the answer is yes. An env var that is
    present but malformed is still not this function's business: it fails, named,
    inside ``Settings.from_env`` exactly as it does today.

    A recorded value that is absent or ``null`` is skipped -- run dirs written
    before this record existed must keep resuming -- but a value that is PRESENT
    and not an integer >= 1 raises, because a bound nobody can enforce must not be
    quietly downgraded to 8/24 on the one verb whose job is to keep running an
    autonomous loop. The message joins :func:`_read_meta`'s family
    (``invalid run metadata file '<path>': <reason>``) so both ``meta.json``
    failures read as one, and it is raised HERE rather than inside ``_read_meta``,
    whose tolerance ``pla runs`` depends on: one bad run must never abort a listing.
    ``bool`` is excluded explicitly because JSON ``true`` deserializes to an
    ``int``-subclass instance that would otherwise pass as ``1``.
    """
    for key in _META_BUDGET_KEYS:
        recorded = meta.get(key)
        if recorded is None:
            continue
        if isinstance(recorded, bool) or not isinstance(recorded, int) or recorded < 1:
            raise ValueError(
                f"invalid run metadata file '{run_dir / _META_NAME}': "
                f"{key} must be an integer >= 1, got {recorded!r}"
            )
        if os.environ.get(f"{ENV_PREFIX}{key.upper()}", "") == "":
            setattr(args, key, recorded)


# The two L1 dimensions a resume can be blocked on, in REPORT order: the coarser
# bound first, because an exhausted iteration budget is the one that stops the loop
# even when LLM calls remain. Each row is (checkpoint counter, budget field, the
# English noun the note uses); the env-var name is DERIVED from the field through
# `ENV_PREFIX`, never spelled, for the same reason `_apply_recorded_budget` derives
# it -- a literal here could drift from the name `Settings.from_env` actually reads.
_RESUME_BUDGET_DIMENSIONS = (
    ("iterations_used", "max_iterations", "iterations"),
    ("llm_calls_used", "max_llm_calls", "LLM calls"),
)


def _render_spent_budget_notes(state: RunState, settings: Settings) -> list[str]:
    """Lines warning that *state* has already spent the bound *settings* imposes.

    WHY this exists: ``resume`` is documented as the verb a supervising script
    re-invokes after a budget exhaustion, but the budget it re-runs under is the
    PRODUCING run's (``meta.json`` > built-in default, deliberate since the
    recorded-budget fold shipped). Re-invoking it on a run that died AT its bound
    therefore replays the termination check, terminates immediately, and exits
    ``0`` having made zero progress -- the same exit code a successful resume
    returns, with nothing said. That is a silent dead end on the one recovery
    path, so this names it.

    WHY a report and not a refusal: the exit code and the nine-key dispatched
    document are published contracts ("adds no exit code and no key"), and a
    caller that loops over run dirs must not start failing on a run that is
    merely finished with its budget. So the loop still runs, still terminates,
    still exits ``0`` -- only stderr gains the diagnosis.

    WHY the bound comes from *settings* rather than from ``meta.json``: settings
    is the value in force AFTER the ``PLA_MAX_*`` env > recorded > default fold,
    so raising the knob makes these lines disappear, which is exactly the
    feedback the operator needs to confirm the raise took effect.

    Returns ``[]`` when both dimensions have headroom -- the common case, and the
    reason a healthy resume stays byte-identical on both streams. Otherwise one
    ``note: `` line per exhausted dimension, followed by exactly ONE ``hint: ``
    line: the notes name the knob that raises the bound, and the hint names the
    OTHER half an operator cannot discover, namely that the run dir records no
    provider configuration, so raising the bound alone still fails at the model
    boundary. Deliberately NOT a paste-ready command: this process cannot know
    which provider the producing run used, so any command it printed would be a
    command that fails when pasted.
    """
    notes = [
        f"note: this run has used {getattr(state, used_key)} of "
        f"{getattr(settings, bound_key)} {noun}, so resume cannot advance it; "
        f"raise the bound with {ENV_PREFIX}{bound_key.upper()} and re-run"
        for used_key, bound_key, noun in _RESUME_BUDGET_DIMENSIONS
        if getattr(state, used_key) >= getattr(settings, bound_key)
    ]
    if not notes:
        return []
    notes.append(
        "hint: the run dir's meta.json does not record provider configuration, "
        "so a resume that raises the bound must also re-supply --provider and, "
        "for the offline provider, --scripted-responses"
    )
    return notes


def _iter_run_dirs(state_dir: Path) -> list[Path]:
    """Return *state_dir*'s ``run-*`` subdirs, sorted ascending by ``.name``.

    A missing or non-directory *state_dir* yields ``[]`` instead of raising --
    the same tolerant posture the rest of the run machinery already takes. The
    refusal of an existing non-directory lives in the CALLER (``_cmd_runs`` runs
    ``_state_dir_guard``), so tolerant callers such as ``run --skip-done``'s
    ``_done_runs_by_title`` keep this helper's ``[]`` contract. Sorting by name (not mtime) makes
    the listing deterministic: two invocations against an unchanged state dir
    produce byte-identical output.
    """
    if not state_dir.is_dir():
        return []
    return sorted(
        (p for p in state_dir.iterdir() if p.is_dir() and p.name.startswith("run-")),
        key=lambda p: p.name,
    )


def _count_artifacts(run_dir: Path) -> int:
    """Count regular files under *run_dir*'s ``artifacts/``; 0 if absent or not a dir.

    Recursive; file symlinks count, dir symlinks are not followed, broken symlinks do
    not count -- the exact semantics the former ``rglob("*") + is_file()`` walk had.
    WHY ``os.scandir``: ``runs`` calls this once per run, and ``rglob`` paid one extra
    ``stat`` per entry on top of the directory read. ``DirEntry`` answers ``is_dir`` /
    ``is_file`` from the cached ``d_type`` for non-symlinks, which made this the
    single largest cost of a large ``runs`` listing.
    """
    artifacts_dir = run_dir / _ARTIFACTS_NAME
    if not artifacts_dir.is_dir():
        return 0
    return _count_files_in(str(artifacts_dir))


def _count_files_in(directory: str) -> int:
    """Recursively count regular files under *directory* via ``os.scandir``.

    WHY ``OSError`` degrades to 0 per directory: an unreadable or vanished subtree must
    not abort the whole ``runs`` listing, mirroring how ``rglob`` silently skipped it.
    """
    count = 0
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    count += _count_files_in(entry.path)
                elif entry.is_file():
                    count += 1
    except OSError:
        return count
    return count


def _load_run_state(run_dir: Path) -> RunState | None:
    """Load *run_dir*'s ``checkpoint.json`` tolerantly; ``None`` when missing or corrupt.

    The ONE checkpoint reader behind ``runs``, ``run --skip-done`` and ``runs --prune``,
    so every surface agrees on what a run's status and goal are. ``ValueError`` /
    ``OSError`` degrade to ``None`` rather than raise: one truncated checkpoint must
    never abort a listing or a selection over the whole state dir.
    """
    try:
        return Checkpoint(run_dir / _CHECKPOINT_NAME).load()
    except (ValueError, OSError):
        return None


def _run_status_goal(run_dir: Path) -> tuple[str, str]:
    """Return ``(status, goal title)`` for *run_dir* from its checkpoint alone.

    WHY a narrower reader than :func:`_run_row`: ``run --skip-done`` decides on
    these two fields only, so skipping ``meta.json`` and the ``artifacts/`` walk
    keeps its cost to one checkpoint read per run as history grows. A missing or
    corrupt checkpoint yields the same ``(no checkpoint)`` marker and empty goal
    ``_run_row`` reports.
    """
    state = _load_run_state(run_dir)
    if state is None:
        return _NO_CHECKPOINT, ""
    return state.status.value, state.goal.title


def _state_older_than(state: RunState | None, days: float, now: datetime) -> bool:
    """True when *state*'s ``created_at`` is MORE than *days* before *now*.

    Fails closed: ``None`` (a missing or corrupt checkpoint) has no age, so it
    returns False and ``runs --older-than`` (listing and ``--prune``) never selects
    it. A naive ``created_at`` (hand-edited checkpoint) is read as UTC rather than
    raising. It takes an already-loaded state so no caller pays a second read.
    """
    if state is None:
        return False
    created = state.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    # Float seconds, not timedelta(days=...): that raises OverflowError past
    # 999,999,999 days, a value _positive_float admits.
    return (now - created).total_seconds() > days * 86_400.0


def _run_matches(
    state: RunState | None,
    *,
    status: str | None,
    goal_lower: str | None,
    older_than: float | None,
    now: datetime | None,
) -> bool:
    """The ONE ``--status`` / ``--goal`` / ``--older-than`` predicate of ``runs``.

    The listing and ``--prune`` both ask it about each run's ONE loaded checkpoint,
    so prune selects exactly what the listing shows by construction. ``None``
    filters are skipped; a ``None`` state reads as ``(no checkpoint)``, goal ``""``
    and no age. *now* is the caller's one clock read; without it ``older_than``
    fails closed.
    """
    if older_than is not None:
        if now is None or not _state_older_than(state, older_than, now):
            return False
    if status is not None:
        run_status = state.status.value if state is not None else _NO_CHECKPOINT
        if run_status != status:
            return False
    if goal_lower is not None:
        run_goal = state.goal.title if state is not None else ""
        if goal_lower not in run_goal.casefold():
            return False
    return True


def _newest_run_dir(state_dir: Path) -> Path | None:
    """Return the run dir whose checkpoint ``created_at`` is greatest; ``None`` if none.

    WHY ``created_at`` and not the name: run dirs are ``run-<goal.id>``, so name
    order is not time order. Ties go to the greater name, so the choice is
    deterministic. A missing or corrupt checkpoint has no age and is skipped, as
    ``runs --older-than`` skips it. A naive ``created_at`` is read as UTC, as in
    :func:`_state_older_than`.
    """
    best: tuple[datetime, str, Path] | None = None
    for d in _iter_run_dirs(state_dir):
        state = _load_run_state(d)
        if state is None:
            continue
        created = state.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if best is None or (created, d.name) > best[:2]:
            best = (created, d.name, d)
    return None if best is None else best[2]


class _Unloaded:
    """Type of :data:`_UNLOADED`, the "checkpoint not read yet" default of ``_run_row``.

    WHY not ``None``: ``None`` already means "missing or corrupt checkpoint" (a
    degraded row), so a caller that preloaded a ``None`` state must not trigger a
    second read; a distinct sentinel keeps both meanings apart.
    """


_UNLOADED = _Unloaded()


def _run_row(
    run_dir: Path, *, state: RunState | None | _Unloaded = _UNLOADED
) -> dict[str, Any]:
    """Summarize one run dir into a plain, JSON-serializable row.

    Tolerant by construction: a run dir whose ``checkpoint.json`` is missing OR
    unreadable (truncated/corrupt) still produces a legible row whose status is
    the verbatim ``(no checkpoint)`` marker -- one bad run must never abort the
    whole listing or raise out of the handler. ``RunStatus`` is a str-Enum, so a
    loaded status is emitted as ``state.status.value`` (e.g. ``done``), never the
    ``RunStatus.DONE`` repr. ``run_id`` is the dir name (``run-<goal_id>``) -- the
    exact value a person feeds ``resume --run-dir``, which is the point of listing.
    ``run_dir`` is that dir as the path string a script hands to ``trace``/``resume
    --run-dir`` without rebuilding it from whichever state dir ``runs`` resolved.
    A preloaded *state* (``None`` included) is used as-is, so the ``runs`` listing
    that already filtered on it never reads the checkpoint twice.
    """
    if isinstance(state, _Unloaded):
        # corrupt/truncated -> None, never crash the listing
        state = _load_run_state(run_dir)
    try:
        meta = _read_meta(run_dir)
    except (ValueError, OSError):
        meta = {}
    if state is not None:
        status = state.status.value
        goal = state.goal.title
        iterations = state.iterations_used
    else:
        status, goal, iterations = _NO_CHECKPOINT, "", 0
    return {
        "run_id": run_dir.name,
        # The PATH trace/resume --run-dir take (state_dir / name, never resolved), so a
        # script pipes a row straight into the acting verb, mirroring run --json.
        "run_dir": str(run_dir),
        "status": status,
        "goal": goal,
        "iterations": iterations,
        "artifacts": _count_artifacts(run_dir),
        "workspace": meta.get("workspace_root", ""),
        # Surface the two persisted resilience counters (ROADMAP #72) so a CI /
        # monitoring script can flag throttle- or garbage-pressured runs across a
        # whole fleet in one ``runs --json`` call, instead of shelling into each
        # run's human ``trace`` header. A degraded row (no/corrupt checkpoint ->
        # state is None) reports 0 for both, mirroring its ``"iterations": 0``.
        # ``_render_runs`` reads only its five named keys, so the human table
        # stays byte-identical; the additive keys are contract-compatible (the
        # runs --json test asserts ``issubset``, not an exact key set).
        "retries": state.retries if state is not None else 0,
        "parse_errors": state.parse_errors if state is not None else 0,
        # Publish the exact field ``runs --older-than`` selects (and ``--prune --yes``
        # deletes) by, so a retention script can see WHY a run was selected. A
        # degraded row has no readable timestamp, so it is JSON ``null`` -- never a
        # fabricated "now" that would make an unreadable run look fresh.
        "created_at": state.created_at.isoformat() if state is not None else None,
    }


def _done_runs_by_title(state_dir: Path) -> dict[str, str]:
    """Map normalized goal title -> ``run_id`` of a ``done`` run under *state_dir*.

    The read side of ``run --skip-done``. Built on :func:`_run_status_goal`, which shares
    :func:`_load_run_state` with the ``runs`` listing, so there is no second checkpoint
    parser and no ``meta.json`` or artifact walk: a missing or corrupt checkpoint
    degrades to the ``(no checkpoint)`` status and therefore suppresses nothing here,
    and never raises. Only ``done`` counts, because
    every other status is work that is NOT finished and should be retried. Keyed by
    :func:`_normalize_title`, the synthesizer's own dedup key, so a re-proposal that
    differs only in case or surrounding whitespace still matches. ``_iter_run_dirs``
    sorts by name and the FIRST hit wins, so the reported run id is deterministic.
    """
    done: dict[str, str] = {}
    for run_dir in _iter_run_dirs(state_dir):
        status, goal = _run_status_goal(run_dir)
        if status == RunStatus.DONE.value:
            done.setdefault(_normalize_title(goal), run_dir.name)
    return done


def _load_declined_titles(path: Path) -> frozenset[str]:
    """Read ``run --decline FILE`` into a set of :func:`_normalize_title` keys.

    WHY the same key as :func:`_done_runs_by_title`: a decline must survive the
    synthesizer re-proposing the goal with different case or padding, exactly as a
    ``done`` match does, so both selection-time filters share one normalization. Blank
    lines and ``#`` comments are dropped so the file can be hand-annotated.

    Raises ``ValueError`` (carrying the full user-facing message) instead of degrading
    to "decline nothing": a typo'd path must never buy the unattended dispatch the user
    meant to refuse, so it fails CLOSED like ``--baseline`` does. Decoded as
    ``utf-8-sig`` so an editor's leading BOM cannot void the first decline.
    """
    if not path.is_file():
        raise ValueError(f"decline file not found or not a regular file: {path}")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"decline file unreadable: {path} ({exc})") from exc
    titles = (line.strip() for line in text.splitlines())
    return frozenset(_normalize_title(t) for t in titles if t and not t.startswith("#"))


def _select_prunable(
    state_dir: Path,
    status: str | None,
    goal: str | None = None,
    older_than: float | None = None,
) -> tuple[list[Path], list[str]]:
    """Split *state_dir*'s run dirs into (deletable paths, refused names).

    The ONLY producer of paths that ``--prune --yes`` is allowed to delete, and
    the containment argument lives here rather than at the call site:

    * Candidates come from ``_iter_run_dirs`` alone, so a prunable path is by
      construction a DIRECT ``run-*`` child of *state_dir* -- never a nested
      ``state_dir/other/run-x``, never a plain file named ``run-x``, never a
      sibling of *state_dir*, and never a path built by string concatenation.
    * ``status``, ``goal`` (case-insensitive substring of the persisted title) and
      ``older_than`` are decided by :func:`_run_matches`, the listing's OWN
      predicate, on the same checkpoint loader the listing's ``_run_row`` uses, so
      prune can never select a run ``runs --status/--goal/--older-than`` would not
      show. A degraded ``(no checkpoint)`` row is decided exactly as the listing
      decides it -- inherited from the listing, not re-implemented. Each
      candidate's checkpoint is read ONCE for all three filters, never meta or
      artifacts.
    * Symlinks are REFUSED, not followed: ``_iter_run_dirs`` filters on
      ``is_dir()``, which follows links, so a symlinked ``run-evil`` IS listed
      today. ``shutil.rmtree`` on a symlink raises ``OSError``, and swallowing
      that would be strictly worse than declining it by name.

    WHY the symlink partition runs AFTER the filters: "refused" means "we
    would have deleted this and chose not to", so a link the selector never
    selected is not reported as a refusal.

    Both lists inherit ``_iter_run_dirs``'s ascending-by-name order, which makes
    the report and the deletion order deterministic across invocations.
    """
    candidates = _iter_run_dirs(state_dir)
    if status is not None or goal is not None or older_than is not None:
        # The listing's own predicate on the listing's own loader, one read per run.
        now = datetime.now(timezone.utc) if older_than is not None else None
        goal_lower = goal.casefold() if goal is not None else None
        candidates = [
            d
            for d in candidates
            if _run_matches(
                _load_run_state(d),
                status=status,
                goal_lower=goal_lower,
                older_than=older_than,
                now=now,
            )
        ]
    selected: list[Path] = []
    refused: list[str] = []
    for candidate in candidates:
        if candidate.is_symlink():
            refused.append(candidate.name)
        else:
            selected.append(candidate)
    return selected, refused


def _render_prune(names: list[str], *, dry_run: bool) -> str:
    """Render a prune report: a header plus one indented run-dir name per line.

    A pure function of already-sorted names -- same convention as
    ``_render_runs``, so the output is deterministic and testable without disk.
    The header is past tense only when something was actually removed, and the
    dry-run header carries its own escalation hint, so the safe default tells the
    reader how to make it act instead of leaving them to find the flag. Each
    name is a run-dir name a cloned workspace may have authored, so it is shown
    via ``_printable`` with TAB folded (``\\n`` stays the only control char).
    """
    if not names:
        return "no runs to prune"
    header = (
        f"would prune {len(names)} run dir(s) (dry run -- re-run with --yes to delete):"
        if dry_run
        else f"pruned {len(names)} run dir(s):"
    )
    return "\n".join([header, *(f"  {_printable(name, fold_tab=True)}" for name in names)])


def _render_runs(rows: list[dict[str, Any]]) -> str:
    """Render run rows as a plain-text table, or a legible "no runs" line.

    A pure function of its (already id-sorted) input rows -- mirrors the
    _render_table / _render_run_summary convention so the output is deterministic
    and unit-testable without touching disk. ``run_id`` (a dir name) and ``goal``
    (a checkpoint title) can be workspace-authored, so both are shown via
    ``_printable`` with TAB folded; ``status`` is a RunStatus value or the fixed
    ``(no checkpoint)`` marker and the counters are ints, so they print as-is.
    """
    if not rows:
        return "no runs found under the state dir."
    header = f"{'RUN ID':<26} {'STATUS':<16} {'ITERS':>5} {'ARTIFACTS':>9}  GOAL"
    lines = [header, "-" * max(len(header), 60)]
    for row in rows:
        lines.append(
            f"{_printable(row['run_id'], fold_tab=True):<26} {row['status']:<16} "
            f"{row['iterations']:>5} {row['artifacts']:>9}  "
            f"{_printable(row['goal'], fold_tab=True)}"
        )
    return "\n".join(lines)


# The four per-run integer fields `runs --summary` sums, in the order the human
# form prints them; shared by the summarizer and the renderer so the two can
# never disagree on WHICH counters make up the aggregate.
_RUN_SUM_FIELDS: tuple[str, ...] = ("iterations", "artifacts", "retries", "parse_errors")


def _summarize_runs(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Collapse ``_run_row`` rows into one aggregate: count, histogram, four sums.

    A pure function of the rows the listing already built (the SAME selection,
    post ``--status``), so the summary can never disagree with ``runs --json``:
    ``runs`` is ``len(rows)``, ``by_status`` is the per-status count with keys
    sorted ascending (``{}`` for no rows), and each of ``_RUN_SUM_FIELDS`` is the
    plain ``sum()`` over the rows. A degraded ``(no checkpoint)`` row contributes
    its marker as a status key and zeros to the sums, exactly as ``_run_row``
    reports it -- the aggregate hides nothing the listing shows.
    """
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    summary: dict[str, Any] = {
        "runs": len(rows),
        "by_status": {status: counts[status] for status in sorted(counts)},
    }
    for field in _RUN_SUM_FIELDS:
        summary[field] = sum(row[field] for row in rows)
    return summary


def _render_runs_summary(summary: dict[str, Any]) -> str:
    """Render a ``_summarize_runs`` aggregate as exactly two plain-text lines.

    Line 1 is ``runs: N`` followed, only when N > 0, by a parenthetical of
    ``<status> <count>`` pairs (ascending status order, comma-space separated);
    line 2 is the four sums as ``<field>: <n>`` separated by two spaces, in
    ``_RUN_SUM_FIELDS`` order. Deterministic and disk-free like ``_render_runs``;
    the empty aggregate renders the same two-line shape with zeros rather than a
    prose sentinel, so a script can always read both lines.
    """
    by_status: dict[str, int] = summary["by_status"]
    head = f"runs: {summary['runs']}"
    if by_status:
        head += " (" + ", ".join(f"{k} {v}" for k, v in by_status.items()) + ")"
    sums = "  ".join(f"{field}: {summary[field]}" for field in _RUN_SUM_FIELDS)
    return f"{head}\n{sums}"


def _render_explain(
    goal: CandidateGoal, decision: DispatchDecision, settings: Settings
) -> str:
    """Render one goal's full decision audit: score math, gate outcome, sources.

    A pure function of ``(goal, decision, settings)`` -- like ``_render_table`` /
    ``_render_runs`` it touches no disk, so the same block is reproducible from a
    loaded slate alone (behavior 10). The score line's right-hand side is
    ``goal.score`` *echoed*, never recomputed here, so the printed arithmetic can
    never disagree with the computed field that actually drives ranking. Numeric
    operands use ``:g`` (drop trailing zeros: ``4.0`` -> ``4``, ``0.9`` -> ``0.9``)
    so the math reads the way the model authored the weights; the threshold uses
    plain float form (``4.0``) so it echoes ``settings.auto_dispatch_min_score`` as
    stored. The gate outcome + reason surface verbatim from ``decision`` -- the
    same object ``dispatch`` acts on -- so explain and a later dispatch agree.
    Title, id, rationale, sources and first steps are slate text a cloned
    workspace may have authored, so each is shown via ``_printable`` with TAB
    folded: a ``\\n`` in an id can never forge a line of its own.
    """
    # Substituted arithmetic mirrors CandidateGoal.score's formula exactly; the
    # right-hand {score} is the model's own computed field, echoed verbatim so the
    # printed result can never drift from the value that drives ranking.
    arithmetic = (
        f"{goal.impact:g} * {goal.urgency:g} * {goal.confidence:g} "
        f"/ {goal.effort_weight:g} = {goal.score:g}"
    )
    lines = [
        f"goal        : {_printable(goal.title, fold_tab=True)}  "
        f"(id={_printable(goal.id, fold_tab=True)})",
        f"category    : {goal.category.value}",
        "score       : impact * urgency * confidence / effort_weight",
        f"              {arithmetic}   "
        f"(auto-dispatch threshold: {settings.auto_dispatch_min_score})",
        f"decision    : {decision.decision.value}  ({decision.reason})",
        f"appropriate now: {str(goal.appropriate_now).lower()}",
        f"rationale   : {_printable(goal.rationale, fold_tab=True)}",
    ]
    # A (none) marker (not an omitted section) keeps the block shape stable
    # whether or not the synthesizer attached any provenance to the goal.
    lines.append("sources     :")
    if goal.sources:
        lines.extend(f"  - {_printable(src, fold_tab=True)}" for src in goal.sources)
    else:
        lines.append("  (none)")
    lines.append("suggested first steps:")
    if goal.suggested_first_steps:
        lines.extend(
            f"  - {_printable(step, fold_tab=True)}" for step in goal.suggested_first_steps
        )
    else:
        lines.append("  (none)")
    return "\n".join(lines)


def _trace_step_line(step: LoopStep) -> str:
    """One single-line transcript entry for *step* in the human trace render.

    Embedded newlines (and any other whitespace runs) in a step's ``output`` are
    collapsed to single spaces BEFORE width-truncation, so the block invariant
    "exactly one printed line per recorded step" holds no matter what a tool
    observation contained -- a multi-line ACT observation can never break the
    layout. The folded text then passes through ``_printable`` (untrusted
    workspace bytes from ACT observations must not drive the terminal) and only
    THEN is width-truncated, so a ``\\xNN`` expansion can never overflow the width.
    The line always begins ``[{index}] {kind}`` (``kind`` is a str-Enum,
    so ``.value`` -> ``plan``/``act``/``check``), which lets a reader count
    per-step lines by that prefix; a ``check`` step appends its verdict
    (``done=true``/``done=false``) since ``done`` is only meaningful there.
    """
    # str.split() with no args splits on ANY whitespace run and drops empties, so
    # this both flattens newlines to a single line and normalizes internal spacing.
    text = _printable(" ".join(step.output.split()))
    if len(text) > _TRACE_OUTPUT_WIDTH:
        # Reserve one column for the ellipsis so the shown text never exceeds the
        # configured width; the full text is only available via `trace --json`.
        text = text[: _TRACE_OUTPUT_WIDTH - 1] + "\u2026"
    line = f"[{step.index}] {step.kind.value}"
    if text:
        line += f" {text}"
    if step.kind is StepKind.CHECK:
        line += f"  done={str(step.done).lower()}"
    return line


def _render_trace(state: RunState, run_dir: Path) -> str:
    """Render one run's persisted PLAN->ACT->CHECK transcript as plain text.

    A pure, disk-free, deterministic function of ``(state, run_dir)`` -- like
    ``_render_runs`` / ``_render_run_summary`` / ``_render_explain`` it opens no
    files. The transcript is fully derivable from the loaded checkpoint alone, so
    this verb deliberately never reads ``meta.json`` (dropping a corrupt-meta
    failure edge) and builds NO ``LLMClient``: inspecting what a finished run did
    needs zero provider config. ``StepKind`` / ``RunStatus`` are str-Enums, so
    their ``.value`` is printed (``plan`` / ``done``), never the ``.PLAN`` repr.
    Header lines start with a word, per-step lines with ``[{index}]``, so the two
    are unambiguously distinguishable; an empty ``steps`` list still prints the
    header plus a legible ``(no steps recorded)`` line rather than a bare header.
    The goal title, goal id and run-dir name can all be workspace-authored (a
    cloned repo may ship its own ``.pla_runs/*/checkpoint.json``), so each is shown
    via ``_printable`` with TAB folded to a space first: ``\\n`` is then the
    render's ONLY control character.
    """
    title = _printable(state.goal.title, fold_tab=True)
    goal_id = _printable(state.goal.id, fold_tab=True)
    dir_name = _printable(run_dir.name, fold_tab=True)
    header = [
        f"run dir    : {dir_name}",
        f"goal       : {title}  (id={goal_id})",
        f"status     : {state.status.value}",
        f"steps      : {len(state.steps)}    iterations: {state.iterations_used}"
        f"    llm calls: {state.llm_calls_used}    retries: {state.retries}"
        f"    parse errors: {state.parse_errors}",
    ]
    if not state.steps:
        return "\n".join([*header, "(no steps recorded)"])
    return "\n".join([*header, *(_trace_step_line(step) for step in state.steps)])


def _trace_json_payload(state: RunState) -> list[dict[str, object]]:
    """Build ``trace --json``'s document: one dict per persisted step (empty -> ``[]``).

    WHY each dict is spelled out rather than ``step.model_dump()``: the published key
    set is exactly these five, and ``kind`` must serialize as a plain string (its
    str-Enum ``.value``) -- mirroring ``_run_row``'s explicit-dict convention, so a new
    ``LoopStep`` field can never leak into the contract unreviewed. A pure, disk-free
    sibling of ``_render_trace`` so ``_emit`` can call exactly one of the two.
    """
    return [
        {
            "index": step.index,
            "kind": step.kind.value,
            "output": step.output,
            "done": step.done,
            "artifacts": list(step.artifacts),
        }
        for step in state.steps
    ]


# The ``:LINE`` tail a TODO-style signal appends to its path (``README.md:48``).
# ASCII ``[0-9]`` (not ``\d``, which also matches non-ASCII digits) and ``\Z`` (not
# ``$``, which would also match before a trailing newline) keep the strip exact.
_PATH_LINE_SUFFIX = re.compile(r":[0-9]+\Z")


def _path_excluded(path: str | None, patterns: list[str] | None) -> bool:
    """Does ``path`` match any ``--exclude-path`` glob? (the exclusion predicate).

    Pure, allocation-light and disk-free -- it never touches the filesystem, so it is
    unit-testable from strings alone and cannot depend on what happens to exist.

    Four load-bearing rules, each chosen against MEASURED signal paths:

    * **A path-less signal is NEVER excluded**, not even by ``'*'``. ``path is None``
      means repo-level perception (a git-activity or CI-config finding), and on this
      repo 16 of 75 live signals are repo-scoped. A path filter that silently dropped
      them would make ``--exclude-path`` lose findings that have nothing to do with
      the location the user was narrowing away.
    * **The pattern is matched against the verbatim path AND against the path with ONE
      trailing ``:<digits>`` group removed.** WHY: 30 of those 75 signals (every
      ``todo``, the single most numerous kind) carry a ``PATH:LINE`` path such as
      ``README.md:48``, and ``fnmatch.fnmatchcase("readme.md:48", "*.md")`` is
      ``False``. Matching only the whole value would ship a flag that silently misses
      TODOs -- a footgun, not a filter. Stripping the suffix makes ``'notes.md'``,
      ``'*.md'`` and ``'notes.md:12'`` all exclude ``notes.md:12``.
    * **The pattern is ALSO matched against every ANCESTOR DIRECTORY of that
      ``:LINE``-stripped path**, so a bare directory name excludes the whole SUBTREE
      under it: ``'sub'`` excludes ``sub/a.py`` and ``sub/a/b.py``, whose ancestors are
      ``'sub'`` and ``'sub/a'``. WHY: without this arm the gitignore spelling every user
      already has in their fingers was ACCEPTED, exited 0, printed no diagnostic and
      excluded NOTHING -- measured on this repo, ``--exclude-path tests`` left a
      75-signal listing at 75 while ``--exclude-path 'tests/*'`` took it to 66, so a
      user needed both spellings to express one intent. That silent no-op is the exact
      outcome ``_nonempty_glob`` rejects at parse time for an empty pattern, so
      accepting it here contradicted the flag's own stated standard. Ancestors are
      WHOLE path prefixes and are globbed like any other candidate, never string
      prefixes: ``'sub/a.py'`` does not hide ``sub/a/b.py`` (neither ancestor equals
      it) and ``'su'`` hides no ``sub/...`` path, while ``'*sub'`` hides
      ``top/sub/b.py``.
    * **Case-folded operands + ``fnmatchcase``** (never ``fnmatch.fnmatch``, which
      normalizes case through ``os.path.normcase`` and is therefore OS-dependent) --
      the same determinism convention ``find_files`` uses in ``loop/tools.py``, so
      results do not vary with the host filesystem's case sensitivity.

    Documented boundary, deliberately DIVERGING from ``find_files``' basename-only
    rule: EVERY candidate is anchored at the START of the path and ``*`` crosses ``/``,
    so ``'sub'`` and ``'sub/*'`` both exclude the ``sub/`` subtree while
    ``'top/sub/b.py'`` survives either one (an any-depth exclusion still needs a leading
    ``*``, as in ``'*sub'``). The two spellings are NOT redundant: only the bare
    directory also excludes the directory's OWN path-carrying signal -- the bare ``sub``
    a ``test_posture`` finding reports -- because a top-level path has no ancestors for
    ``'sub/*'`` to match. An UNANCHORED basename match, by contrast, would hide a
    same-named directory nested anywhere, which is why anchoring is kept and the leading
    ``*`` stays the opt-in.
    """
    if path is None or not patterns:
        return False
    folded = path.lower()
    candidates = {folded}
    # ONE trailing :<digits> group, not a general split: a Windows-style drive letter
    # or a colon inside a filename must stay part of the path.
    stripped = _PATH_LINE_SUFFIX.sub("", folded)
    candidates.add(stripped)
    # The ancestor arm, derived from the STRIPPED value: a ``:LINE`` tail can only sit
    # on the FINAL component, so the verbatim path yields the identical ancestors and a
    # second pass over it would only duplicate work. ``range(1, len(components))`` is a
    # PROPER-prefix range, which is what keeps a top-level path from contributing an
    # ancestor -- so ``'sub/*'`` still reports the bare ``sub`` signal (iter-132 b07).
    components = stripped.split("/")
    candidates.update(
        "/".join(components[:depth]) for depth in range(1, len(components))
    )
    return any(
        fnmatch.fnmatchcase(candidate, pattern.lower())
        for pattern in patterns
        for candidate in candidates
    )


def _exclude_paths(
    snapshot: WorkspaceSnapshot, globs: list[str] | None
) -> WorkspaceSnapshot:
    """Drop every signal whose path ``_path_excluded`` matches (the ``--exclude-path`` rebuild).

    The ONE place ``scan``, ``run`` and ``watch`` narrow a collected snapshot by
    location, so the three verbs perceive the identical set by construction and a
    future change to the rebuild (a counting or ordering rule) cannot drift between
    hand-copied blocks. Load-bearing choices:

    * **Filter AFTER collect, never upstream**: a signal's path does not exist until
      its collector has run, so every collector still RUNS (``--exclude-path``
      composes with ``--collector`` as a plain AND) and a path-less repo-level signal
      is never excluded, not even by ``'*'`` -- that rule lives in ``_path_excluded``,
      the same predicate ``_select_signals`` delegates to, so there is no second
      matcher either.
    * **``model_copy(update=...)``, not a fresh ``WorkspaceSnapshot(...)``**, so
      ``root`` and the ``collected_at`` stamp survive verbatim; the input snapshot is
      never mutated.
    * **Truthiness, not ``is not None``**: ``None`` and ``[]`` return the SAME object
      with no rebuild, keeping the no-flag and empty-list paths byte-identical.
    * The comprehension preserves collector order.
    """
    if not globs:
        return snapshot
    kept = [s for s in snapshot.signals if not _path_excluded(s.path, globs)]
    return snapshot.model_copy(update={"signals": kept})


# The six keys that DEFINE a signal on the wire, in the order ``_signals_json_payload``
# emits them. Named ONCE, here, because two sides read them: the live signals and a
# saved baseline document. A tuple (not a set) because an identity is ORDERED.
_SIGNAL_IDENTITY_KEYS: tuple[str, ...] = (
    "source",
    "kind",
    "summary",
    "detail",
    "path",
    "weight",
)


def _signal_identity(signal: ContextSignal | dict[str, object]) -> tuple[object, ...]:
    """The PUBLISHED identity of a signal: the tuple of its six wire-contract values.

    WHY one function accepts BOTH a live ``ContextSignal`` and a decoded baseline
    entry: ``--baseline`` compares what the collectors just perceived against what a
    saved ``signals --json`` document recorded, and those two sides can only be
    compared if they agree on WHICH keys participate and in WHAT ORDER. Two
    extractors -- one reading attributes, one reading dict keys -- would make that
    agreement a review promise; one function iterating one ``_SIGNAL_IDENTITY_KEYS``
    tuple makes it structural, so a key added to (or reordered in) the wire schema
    cannot desynchronize them. Same reasoning ``_select_signals`` gives for being
    extracted rather than repeated.

    Deliberately the SIX ``--json`` keys and never ``model_dump()``: ``timestamp`` is
    excluded from the wire schema (the iter-08 schema-leak lesson) and a wall-clock
    field could not match across two runs anyway, so including it would make every
    baseline entry dead on arrival. Values are compared AS DECODED, so JSON ``null``
    matches ``path=None`` and a JSON integer matches a float ``weight`` (``1 == 1.0``,
    and they hash equally); a wrong-TYPED value simply fails to match, which is the
    reporting-safe direction.

    Returns ``tuple[object, ...]`` on purpose: the baseline side is arbitrary decoded
    JSON, so annotating the elements ``str``/``float`` would be a claim this function
    does not check.
    """
    if isinstance(signal, dict):
        # Presence of every key is the loader's precondition, so a plain subscript is
        # right here -- a KeyError would be a loader bug, not bad user input.
        return tuple(signal[key] for key in _SIGNAL_IDENTITY_KEYS)
    return tuple(getattr(signal, key) for key in _SIGNAL_IDENTITY_KEYS)


def _load_signal_document(
    path: Path, *, label: str
) -> tuple[object, list[dict[str, object]]]:
    """Validate one saved ``signals --json`` document; return ``(workspace_root, entries)``.

    The ONE structural ladder every consumer of that file format shares. It was extracted
    from :func:`_load_signal_baseline` when ``scan --from-snapshot`` became a SECOND
    consumer: the identity-set loader wants tuples and the replay loader wants
    :class:`ContextSignal` models, but the seven ways the FILE itself can be wrong --
    absent, not UTF-8, not JSON, not an object, no ``signals`` array, an entry that is not
    an object, an entry missing an identity key -- are properties of the DOCUMENT and must
    report identically whichever verb read it. One function makes that structural rather
    than a review promise, the same argument :func:`_signal_identity` gives for existing.

    *label* names the ARGUMENT the document arrived on and is interpolated into every
    message, so a malformed file blames the flag the operator actually typed
    (``baseline`` / ``snapshot`` / ``from-snapshot``). There is deliberately NO default:
    each caller states its own flag name, so a new consumer cannot inherit the wrong blame
    by forgetting to pass one.

    FAIL-CLOSED: every case raises ``ValueError`` carrying a ready-to-print message body,
    which the caller turns into ONE ``error: `` line on stderr plus exit 2 before any
    collector runs, any client is built or any file is written. See
    :func:`_load_signal_baseline` for WHY degrading to "load nothing" is the quietly wrong
    direction.

    ``workspace_root`` is returned RAW (``None`` when the key is absent) and is NOT
    validated here: the shipped ``--baseline`` contract requires only the ``signals``
    array, so demanding a root would change the meaning of an already-published format.
    Narrowing it is the replay loader's job.

    Each returned entry is a ``dict`` carrying all six ``_SIGNAL_IDENTITY_KEYS``; extra
    keys are IGNORED rather than rejected, so a document written by a future version that
    adds a field still loads. Value TYPES are not checked here -- what is enforced is the
    six key NAMES -- because the two consumers reject bad values differently (an
    unhashable identity vs. a schema-invalid signal).
    """
    if not path.is_file():
        raise ValueError(f"{label} file not found or not a regular file: {path}")
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        # A ValueError subclass, so it would surface anyway -- re-raised only to
        # attach the path the vendor message omits.
        raise ValueError(f"{label} file is not valid UTF-8 text: {path}: {exc}") from None
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} file is not valid JSON: {path}: {exc}") from None
    if not isinstance(document, dict):
        raise ValueError(
            f"{label} file must contain one JSON object: {path}: got "
            f"{type(document).__name__}"
        )
    entries = document.get("signals")
    if not isinstance(entries, list):
        raise ValueError(
            f"{label} file has no 'signals' array: {path}: expected a document saved "
            "by `pla signals --json` (a --summary --json document carries counts, "
            "not signals)"
        )
    validated: list[dict[str, object]] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(
                f"{label} file entry signals[{index}] is not a JSON object: {path}"
            )
        missing = [key for key in _SIGNAL_IDENTITY_KEYS if key not in entry]
        if missing:
            raise ValueError(
                f"{label} file entry signals[{index}] is missing "
                + ", ".join(missing)
                + f": {path}"
            )
        validated.append(entry)
    return document.get("workspace_root"), validated


def _load_replay_snapshot(
    path: Path, *, fallback_root: str, label: str = "from-snapshot"
) -> WorkspaceSnapshot:
    """Rebuild the perception a ``scan --snapshot FILE`` recorded, for ``--from-snapshot``.

    The READ half of the document :func:`_write_snapshot_document` writes. Several
    collectors are mtime-driven, so a second ``scan`` answers a different question at a
    different time; replaying the recorded document re-examines the SAME evidence. Only
    PERCEPTION is replayed -- synthesis is still a live LLM call -- so this makes no claim
    about the slate.

    It shares :func:`_load_signal_document`'s ladder with ``--baseline`` and
    ``verify --snapshot`` and adds exactly the two rungs an identity SET does not need:

    * ``workspace_root`` is narrowed. The document's value wins verbatim when it is a
      string, so a replay reports the root it RECORDED rather than the ``--workspace`` it
      is re-run from. *fallback_root* covers the absent / non-string case instead of
      raising, because the published ``--baseline`` contract requires only the
      ``signals`` array and this loader must not reject a document that format accepts.
    * A value the :class:`ContextSignal` schema rejects (``weight`` ``"not-a-number"``)
      becomes a ``ValueError`` naming the ENTRY, so it exits 2 with its sibling
      malformed-document cases instead of escaping ``main()``'s
      ``(LLMError, ValueError, OSError)`` boundary as a pydantic ``ValidationError`` at a
      different exit code. Only the failing FIELD NAMES are reported, never ``exc``
      itself: the vendor dump is multi-line and echoes the user's own bytes back onto
      stderr. ``models.sanitize_validation_error`` is not reused because its wording
      (``invalid <kind> file '<path>'``) cannot carry an entry index, while this
      ladder's other rungs all read ``<label> file entry signals[<i>] ...``.

    Each entry is projected onto the six ``_SIGNAL_IDENTITY_KEYS`` before validation, so a
    forward-compatible extra key cannot enter the model and cannot widen what a later
    ``--snapshot`` writes back out. ``collected_at`` is deliberately NOT restored: it is
    excluded from the wire schema (the iter-08 schema-leak discipline), so it is not in
    the document, and the fresh stamp is invisible in every published surface.
    """
    document_root, entries = _load_signal_document(path, label=label)
    signals: list[ContextSignal] = []
    for index, entry in enumerate(entries):
        try:
            signals.append(
                ContextSignal.model_validate(
                    {key: entry[key] for key in _SIGNAL_IDENTITY_KEYS}
                )
            )
        except ValidationError as exc:
            fields = ", ".join(
                ".".join(str(part) for part in error["loc"]) for error in exc.errors()
            )
            raise ValueError(
                f"{label} file entry signals[{index}] has a value the signal schema "
                f"rejects: {path}: {fields or 'unknown field'}"
            ) from None
    root = document_root if isinstance(document_root, str) else fallback_root
    return WorkspaceSnapshot(root=root, signals=signals)


def _load_signal_baseline(
    path: Path, *, label: str = "baseline"
) -> set[tuple[object, ...]]:
    """Load a saved ``signals --json`` document into a SET of signal identities.

    Structural validation is delegated to :func:`_load_signal_document`, the ONE ladder
    ``verify --snapshot`` and ``scan --from-snapshot`` read the same file format through;
    this function adds only what a SET of identities needs on top of it.

    *label* names the ARGUMENT the document arrived on and is forwarded to that ladder, so
    a malformed document reports the flag the operator actually typed -- a "baseline file
    ..." error for a ``--snapshot`` path would send them to the wrong argument. The
    default keeps every ``--baseline`` message byte-identical to before the parameter
    existed, which is what lets the flags share one validator instead of drifting apart.

    The CONSUME half of ``--baseline``: the user produces the file themselves with
    ``pla signals --json > base.json`` -- the same bring-your-own-file shape
    ``dispatch --slate`` has -- so ``signals`` stays strictly read-only and this
    function only ever reads.

    A SET, not a list, for two reasons: suppression is SET semantics (one baseline
    entry hides EVERY live signal sharing its identity, so a workspace with two
    identical TODO lines needs one entry, not two), and membership stays O(1) over a
    workspace surfacing thousands of signals.

    FAIL-CLOSED on malformed input, mirroring the ``--fail-on-kind``-unreachable
    guard in ``_cmd_signals``: every case -- the shared ladder's and the one below --
    raises ``ValueError`` carrying a ready-to-print message body, which the caller
    turns into ONE ``error: `` line on stderr plus exit 2 BEFORE any collector runs.
    The alternative -- treating an unreadable baseline as "suppress nothing" -- is
    quietly wrong in the direction that matters, because a hook author who typos the
    path would inherit a green build computed against a baseline that never loaded.
    The missing-``signals`` case is the realistic one: it is exactly what a
    ``--summary --json`` document saved by mistake looks like.

    Extra keys on an entry are IGNORED and value TYPES are unchecked (a string ``"0.5"``
    weight loads and simply never matches) -- both properties of the shared ladder, whose
    contract is the six key NAMES. The one rung that belongs HERE is structural rather
    than a type rule: a JSON array or object as an identity value is UNHASHABLE, so the
    identity ``set`` cannot hold it, and it is rejected with the other malformed-input
    cases rather than escaping as a ``TypeError``.
    """
    _root, entries = _load_signal_document(path, label=label)
    baseline: set[tuple[object, ...]] = set()
    for index, entry in enumerate(entries):
        try:
            baseline.add(_signal_identity(entry))
        except TypeError:
            # Present-but-unhashable (a JSON array or object where a scalar
            # belongs) is a STRUCTURAL fault, not the value-type checking this
            # loader keeps out of scope: the identity ``set`` cannot represent
            # such a value at all. So it fails closed with its sibling
            # malformed cases instead of escaping the narrow
            # (LLMError, ValueError, OSError) guard in main() as a raw traceback.
            raise ValueError(
                f"{label} file entry signals[{index}] has a JSON array or object "
                f"where a scalar value is expected: {path}"
            ) from None
    return baseline


def _select_signals(
    snapshot: WorkspaceSnapshot,
    kind: str | None = None,
    min_weight: float | None = None,
    exclude_paths: list[str] | None = None,
    baseline: set[tuple[object, ...]] | None = None,
) -> list[ContextSignal]:
    """The ONE selection predicate every ``signals`` surface shares.

    WHY it is extracted rather than repeated: the same ``kind`` exact match AND
    inclusive ``weight >= min_weight`` lower bound was written out verbatim in the
    four renderers/payload builders below, and it is now ALSO read by the
    ``--fail-on-kind`` gate in ``_cmd_signals``. The gate's contract is that the
    exit status can never disagree with the printed listing, which only holds
    structurally if the gate and the view compute selection from the same code --
    a second copy of the predicate would make that contract a review promise
    instead of a property. Returns a FRESH list on every call because
    ``_signals_json_payload`` sorts its result in place; the ORDERING stays with
    each caller on purpose (the two listing surfaces sort, the two summary
    builders do not, and hoisting a sort here would change stdout). Pure and
    disk-free: no file is opened and no client is built, so it is unit-testable
    from a synthetic snapshot. The ``--collector`` allowlist is NOT applied here --
    it is an UPSTREAM filter honored by ``_collect``, so it is already reflected in
    ``snapshot.signals``.

    ``exclude_paths`` (the ``--exclude-path`` globs) is the third clause and the
    first LOCATION-aware one: a signal is dropped when ``_path_excluded`` says its
    ``path`` matches ANY pattern (OR semantics; see that helper for the matching
    rules, including why a path-less signal always survives). It belongs HERE and
    nowhere else for the same structural reason the other two clauses do -- the gate
    must narrow with the view -- and it defaults to ``None`` (excludes nothing), so
    a bare ``signals`` invocation is byte-identical to before the flag existed.

    ``baseline`` (the ``--baseline`` document, pre-loaded into a set of identity
    tuples by ``_load_signal_baseline``) is the fourth clause and the first
    INSTANCE-aware one: a signal is dropped when its ``_signal_identity`` is already
    present in the set. It is the complement of ``exclude_paths``, not a substitute
    -- that one suppresses by LOCATION (hide a vendored tree), this one by INSTANCE
    (hide the 30 TODOs that were already there and report the 31st) -- which is what
    turns the ``--fail-on-kind`` gate from "no findings" into "no NEW findings" on a
    workspace that has any. It belongs HERE for the same structural reason the other
    three clauses do: the gate must narrow with the view. ``None`` (the default)
    suppresses nothing AND skips the identity computation entirely, so the no-flag
    path is byte-identical and costs nothing; an EMPTY set is valid and also
    suppresses nothing. Staleness fails toward REPORTING -- a baseline entry that no
    longer matches produces noise, never a missed finding.
    """
    return [
        s
        for s in snapshot.signals
        if (kind is None or s.kind == kind)
        and (min_weight is None or s.weight >= min_weight)
        and not _path_excluded(s.path, exclude_paths)
        and (baseline is None or _signal_identity(s) not in baseline)
    ]


_CONTROL_ESCAPES: dict[int, str] = {
    cp: f"\\x{cp:02x}"
    for cp in (*range(0x00, 0x20), 0x7F, *range(0x80, 0xA0))
    if cp != 0x09
}


def _printable(text: str, *, fold_tab: bool = False) -> str:
    """Return ``text`` with every C0/DEL/C1 control character shown as ``\\xNN``.

    WHY: a signal's ``summary`` and ``path`` are UNTRUSTED workspace bytes (a TODO
    line, a notes heading, a commit subject, a file name), and printing them raw
    lets a repo drive the reader's terminal -- retitle the window (OSC 0), clear the
    screen (CSI 2J), write the clipboard (OSC 52) or overwrite the line (``\\r``).
    Every code point in U+0000-U+001F, U+007F and U+0080-U+009F except TAB becomes
    ``\\x`` plus two lowercase hex digits, so ``\\n``/``\\r`` can never split one
    signal across physical lines. TAB is kept because it is layout, not control.
    Printable text (``é``, CJK, emoji) passes through untouched, so a clean
    workspace renders byte-identically. Display-only by design: the ``--json``
    document, ``--baseline`` identities and snapshots keep the RAW strings. The
    output holds no control character, so the function is idempotent; backslashes
    are NOT escaped (terminal safety is the goal, not a reversible encoding).

    ``fold_tab=True`` turns TAB into one space first, for single-line fields of
    the ``runs`` / ``explain`` / ``trace`` views that promise ``\\n`` as their ONLY
    control character; one keyword keeps that rule in one place instead of a
    ``.replace`` pasted at every call site.
    """
    if fold_tab:
        text = text.replace("\t", " ")
    return text.translate(_CONTROL_ESCAPES)


def _render_signals(
    snapshot: WorkspaceSnapshot,
    kind: str | None = None,
    min_weight: float | None = None,
    exclude_paths: list[str] | None = None,
    baseline: set[tuple[object, ...]] | None = None,
) -> str:
    """Render the raw collector signals grouped by kind as plain text.

    A pure, disk-free, deterministic function of
    ``(snapshot, kind, min_weight, exclude_paths, baseline)`` -- like
    ``_render_runs`` / ``_render_trace`` it opens no files and builds no client, so
    the exact human view is reproducible from a synthetic snapshot alone. The
    optional ``kind`` narrows the view to one collector-defined kind, and the
    optional ``min_weight`` keeps only signals whose ``weight >= min_weight``
    (an INCLUSIVE relevance lower bound); the two filters compose as a logical
    AND over the same ``selected`` list that drives grouping/counts/ordering, so
    a threshold that excludes every signal (or a ``kind`` matching none) degrades
    to a single ``(no signals collected)`` marker rather than a bare or blank
    block. The optional ``exclude_paths`` globs subtract by LOCATION over that same
    list (``_path_excluded``, OR semantics, path-less signals always survive), so
    ``--exclude-path '*'`` degrades to the same marker. The optional ``baseline``
    set subtracts by INSTANCE over that same list (a signal whose
    ``_signal_identity`` a saved ``signals --json`` document already recorded is
    dropped), so a baseline covering everything degrades to the same marker too. Kind headers ``## <kind> (<count>)`` appear in ascending lexicographic
    order, and within each section signals are ordered by
    ``(source, summary, path or "")``
    so two renders of the same snapshot are byte-identical. ``weight`` is shown as
    ``w<value:.2f>`` (the JSON view keeps it a raw number); a signal's ``path`` is
    echoed after `` -> `` ONLY when present, so a path-less note carries
    no arrow. Header lines start with ``## `` and signal lines with two spaces, so
    the two are unambiguously distinguishable (a caller can count kinds by ``## ``).
    ``summary`` and ``path`` pass through ``_printable`` (control characters shown
    as ``\\xNN``) because they are untrusted workspace text; the sort key stays on
    the RAW values, so escaping never changes the order.
    """
    selected = _select_signals(snapshot, kind, min_weight, exclude_paths, baseline)
    if not selected:
        return "(no signals collected)"
    grouped: dict[str, list[ContextSignal]] = {}
    for signal in selected:
        grouped.setdefault(signal.kind, []).append(signal)
    lines: list[str] = []
    for group_kind in sorted(grouped):
        section = grouped[group_kind]
        lines.append(f"## {group_kind} ({len(section)})")
        for signal in sorted(section, key=lambda s: (s.source, s.summary, s.path or "")):
            line = f"  {signal.source}  w{signal.weight:.2f}  {_printable(signal.summary)}"
            if signal.path is not None:
                line += f" -> {_printable(signal.path)}"
            lines.append(line)
    return "\n".join(lines)


def _signals_json_payload(
    snapshot: WorkspaceSnapshot,
    kind: str | None = None,
    min_weight: float | None = None,
    exclude_paths: list[str] | None = None,
    baseline: set[tuple[object, ...]] | None = None,
) -> dict[str, Any]:
    """Build the ``signals --json`` document as a pure function of inputs.

    Exactly two top-level keys -- ``workspace_root`` (== ``snapshot.root``) and
    ``signals`` (a FLAT array ordered by ``(kind, source, summary, path or "")``).
    Each signal is an EXPLICIT dict of exactly the six contract keys ``source,
    kind, summary, detail, path, weight`` -- never ``model_dump`` (the iter-08
    schema-leak lesson): the model's ``timestamp`` (and any field added later) is
    deliberately excluded so the wire schema stays a small, stable contract a
    ``jq`` pipeline can rely on. ``path`` is echoed as-is (JSON ``null`` when
    ``None``); ``weight`` stays a raw JSON number (the human view renders it
    ``w<value:.2f>``). The optional ``kind`` (exact match), ``min_weight``
    (inclusive ``weight >= min_weight`` lower bound), ``exclude_paths``
    (``--exclude-path`` globs, subtractive by LOCATION) and ``baseline`` (the
    ``--baseline`` identity set, subtractive by INSTANCE) compose as a logical AND
    over the same ``selected`` list. A filter matching nothing degrades to
    ``signals == []`` (NOT the human ``(no signals collected)`` marker), so the
    JSON is always one object -- an empty array, never prose. Mirrors the ``_scan_json_payload`` /
    ``_run_row`` explicit-dict convention; kept pure/disk-free so it is
    unit-testable without touching a workspace or a client.
    """
    selected = _select_signals(snapshot, kind, min_weight, exclude_paths, baseline)
    selected.sort(key=lambda s: (s.kind, s.source, s.summary, s.path or ""))
    return {
        "workspace_root": snapshot.root,
        "signals": [
            {
                "source": s.source,
                "kind": s.kind,
                "summary": s.summary,
                "detail": s.detail,
                "path": s.path,
                "weight": s.weight,
            }
            for s in selected
        ],
    }


def _render_signals_summary(
    snapshot: WorkspaceSnapshot,
    kind: str | None = None,
    min_weight: float | None = None,
    exclude_paths: list[str] | None = None,
    baseline: set[tuple[object, ...]] | None = None,
) -> str:
    """Render a per-kind COUNT rollup of the selected signals as plain text.

    The AGGREGATE twin of ``_render_signals``: where that groups and LISTS each
    signal, this collapses the same ``selected`` list to one ``"{kind}  {count}"``
    line per DISTINCT kind (kind, two spaces, the integer count) in ascending
    lexicographic kind order, followed by a final ``"total  {N}"`` line whose ``N``
    is the number of selected signals (== the sum of the per-kind counts). Like
    ``_render_signals`` it is a pure, disk-free, deterministic function of
    ``(snapshot, kind, min_weight, exclude_paths, baseline)`` -- it opens no file and builds no
    client -- and it reuses the EXACT same ``selected`` filter (``kind`` exact match
    AND inclusive ``weight >= min_weight`` AND not ``_path_excluded`` AND not
    already present in ``baseline``) so
    ``--summary`` never changes WHICH signals are
    counted, only how they are rendered; the ``--collector`` allowlist is applied
    upstream in ``_collect``. An empty selection (nothing collected, or the filters
    exclude everything) degrades to the SAME ``(no signals collected)`` marker the
    listing view uses -- and, deliberately, NO ``total`` line -- rather than an
    empty table. Deterministic by construction: kinds ascending, ``total`` last.
    """
    selected = _select_signals(snapshot, kind, min_weight, exclude_paths, baseline)
    if not selected:
        return "(no signals collected)"
    counts: dict[str, int] = {}
    for signal in selected:
        counts[signal.kind] = counts.get(signal.kind, 0) + 1
    lines = [f"{k}  {counts[k]}" for k in sorted(counts)]
    lines.append(f"total  {len(selected)}")
    return "\n".join(lines)


def _signals_summary_payload(
    snapshot: WorkspaceSnapshot,
    kind: str | None = None,
    min_weight: float | None = None,
    exclude_paths: list[str] | None = None,
    baseline: set[tuple[object, ...]] | None = None,
) -> dict[str, Any]:
    """Build the ``signals --summary --json`` document as a pure function of inputs.

    The machine twin of ``_render_signals_summary`` and the AGGREGATE analogue of
    ``_signals_json_payload``: EXACTLY three top-level keys -- ``workspace_root``
    (== ``snapshot.root``), ``summary`` (an object mapping each DISTINCT selected
    kind to its integer count, keys in ascending lexicographic order so the
    serialized document is deterministic), and ``total`` (the number of selected
    signals == the sum of the ``summary`` values). No ``signals`` array in summary
    mode. It reuses the SAME ``selected`` filter as ``_signals_json_payload`` (kind
    exact match AND inclusive ``weight >= min_weight`` AND not ``_path_excluded`` AND
    not already present in ``baseline``; the ``--collector`` allowlist is applied
    upstream in ``_collect``), so the counts
    are exactly consistent with the human table. An empty selection degrades to ``summary == {}`` / ``total ==
    0`` (never the human ``(no signals collected)`` marker, never a blank output) --
    the JSON is always one object. Kept pure/disk-free so it is unit-testable from a
    synthetic snapshot with no workspace or client.
    """
    selected = _select_signals(snapshot, kind, min_weight, exclude_paths, baseline)
    counts: dict[str, int] = {}
    for signal in selected:
        counts[signal.kind] = counts.get(signal.kind, 0) + 1
    return {
        "workspace_root": snapshot.root,
        "summary": {k: counts[k] for k in sorted(counts)},
        "total": len(selected),
    }



def _render_collector_timings(timings: list[tuple[str, float, int]]) -> str:
    """Render per-collector wall-clock cost as a plain-text table (stderr-bound).

    The cost twin of ``_render_signals``: where that reports WHAT was perceived,
    this reports what perceiving it COST, from the ``(name, elapsed_ms, count)``
    tuples ``_collect`` appended to its ``timings`` sink. A pure, disk-free
    function of that list alone -- no snapshot, no filters, no client -- so it is
    unit-testable and cannot disagree with the measurement it formats.

    Three deliberate shape decisions:

    * **Registry order, never sorted by duration.** The rows are emitted in the
      order ``_collect`` ran them, so the table lines up 1:1 with the seam's own
      loop and with ``pla collectors``. Sorting by cost would make the row ORDER a
      function of a non-deterministic measurement -- the one thing this repo's
      output contracts refuse to do.
    * **A ``TOTAL`` row, summed from the RAW floats** (not from the 2-decimal
      strings), so the total is the honest scan cost and the displayed rows differ
      from it by at most rounding.
    * **The row set reflects which collectors RAN**, so the UPSTREAM allowlists
      shrink it -- ``--collector`` directly, and ``--kind`` through the collector
      that emits that kind (an excluded collector never ran, so it has no cost to
      report) -- while the stdout display filters (``--min-weight``/``--summary``)
      leave it untouched.

    The caller writes this to STDERR: a duration is non-deterministic, and every
    ``signals`` stdout surface (human listing, ``--summary`` rollup, ``--json``
    object) is a byte-comparable contract that tests and ``jq`` pipelines assert
    on. Diagnostics belong on the other stream. Degenerate case (no collector
    ran at all -- an empty registry under test): header plus a ``TOTAL`` row of
    ``0.00  0``, keeping the "header, N rows, TOTAL" shape unconditional rather
    than adding a second empty-state format to reason about.
    """
    total_label = "TOTAL"
    # Width is derived from the actual names (not a fixed :<16 like
    # _render_collectors) because a test double or a future long collector name
    # must not glue the name column onto the number column. The two explicit
    # spaces between every pair of fields guarantee each row splits into exactly
    # three whitespace-separated fields no matter how wide a value gets.
    width = max([len(name) for name, _, _ in timings] + [len(total_label)])
    lines = ["collector timings (ms):"]
    lines.extend(
        f"  {name:<{width}}  {elapsed_ms:>9.2f}  {count:>5}"
        for name, elapsed_ms, count in timings
    )
    lines.append(
        f"  {total_label:<{width}}  {sum(t[1] for t in timings):>9.2f}  "
        f"{sum(t[2] for t in timings):>5}"
    )
    return "\n".join(lines)


def _explain_json_payload(
    goal: CandidateGoal, decision: DispatchDecision, settings: Settings
) -> dict[str, Any]:
    """Build the ``explain --json`` document as a pure function of inputs.

    The machine-readable twin of ``_render_explain``: one object of EXACTLY the
    12 contract keys, built from an EXPLICIT allowlist -- never ``goal.model_dump()``
    (the iter-08 schema-leak discipline that ``_scan_json_payload`` /
    ``_signals_json_payload`` follow): a field added later to ``CandidateGoal`` /
    ``Settings`` / ``DispatchDecision`` (a ``timestamp``-style addition) must NOT
    silently leak onto this wire schema, which a ``jq``/CI pipeline asserts on.

    ``category`` and ``decision`` emit their str-Enum ``.value`` (``"learning"`` /
    ``"auto_dispatch"``), never a ``GoalCategory.``/``AutonomyDecision.`` repr.
    ``score`` ECHOES the computed field (``goal.score``) rather than recomputing it,
    exactly as ``_render_explain`` does, so the JSON audit can never disagree with
    the value that drives ranking; ``score_components`` carries the four raw
    operands so a consumer can re-derive it. ``decision``/``reason`` come from the
    SAME ``gate(goal, settings)`` object the human path and a later ``dispatch``
    act on, and ``auto_dispatch_threshold`` echoes ``settings.auto_dispatch_min_score``
    (resolved via the ``_settings(args)`` seam every verb shares). ``sources`` and
    ``suggested_first_steps`` are plain lists -> JSON arrays (``[]`` when empty, NOT
    the human ``(none)`` marker). Kept pure/disk-free and client-free so it is
    unit-testable without a workspace, a slate file, or an ``LLMClient``.
    """
    return {
        "id": goal.id,
        "title": goal.title,
        "category": goal.category.value,
        "score": goal.score,
        "score_components": {
            "impact": goal.impact,
            "urgency": goal.urgency,
            "confidence": goal.confidence,
            "effort_weight": goal.effort_weight,
        },
        "auto_dispatch_threshold": settings.auto_dispatch_min_score,
        "decision": decision.decision.value,
        "reason": decision.reason,
        "appropriate_now": goal.appropriate_now,
        "rationale": goal.rationale,
        "sources": list(goal.sources),
        "suggested_first_steps": list(goal.suggested_first_steps),
    }


_DIFF_EPSILON = 1e-9


def _normalize_title(title: str) -> str:
    """The synthesizer's own dedup key: ``title.strip().lower()``.

    Matching two slates by this -- NEVER by ``CandidateGoal.id`` (a random
    per-scan ``default_factory``) -- is the load-bearing correctness contract of
    ``diff``: an id-based match would report every goal as both added and removed
    on every scan, since a fresh scan mints fresh ids for identical titles.
    """
    return title.strip().lower()


def _index_by_title(slate: GoalSlate) -> dict[str, CandidateGoal]:
    """Map normalized title -> goal, FIRST occurrence wins.

    Mirrors the synthesizer's own first-wins dedup: if two goals in one slate
    share a normalized title, the earlier one is kept and later duplicates are
    ignored (``setdefault``), so a single slate contributes at most one goal per
    normalized title to the comparison.
    """
    index: dict[str, CandidateGoal] = {}
    for goal in slate.goals:
        index.setdefault(_normalize_title(goal.title), goal)
    return index


def _compute_diff(old: GoalSlate, new: GoalSlate, settings: Settings) -> dict[str, Any]:
    """Classify goals across two slates into added / removed / changed / unchanged.

    A pure function of ``(old, new, settings)`` -- builds no client, runs nothing,
    touches no disk (like every other ``_render_*``/``_*_json_payload`` helper), so
    it is unit-testable from two in-memory slates alone. Goals are matched by
    NORMALIZED TITLE (``_index_by_title``), NEVER by the random per-scan ``id``
    (behavior 3). Both sides are re-gated LIVE with the SAME ``settings`` via the
    caller's shared ``_settings(args)`` seam, so a decision flip in the ``changed``
    bucket reflects the goal's OWN score/appropriateness/category change, never a
    settings difference -- and proves ``diff`` re-gates rather than comparing stored
    decisions (a slate persists none). A matched goal lands in ``changed`` iff its
    score moved by more than ``_DIFF_EPSILON`` OR its live gate decision flipped
    (behaviors 6, 8); otherwise it only bumps ``unchanged_count`` (behavior 7).
    Every bucket is built in normalized-title-ascending order (behaviors 10-12) by
    iterating the ``sorted`` key sets. Each row is an EXPLICIT dict of exactly its
    contract keys (never ``model_dump`` -- the iter-08 schema-leak discipline), so
    the same structure feeds both the human render and the ``--json`` payload
    without leaking a later-added model field onto the wire. ``title`` follows the
    new-vs-old source rule (behavior 11): the NEW slate's title for added/changed
    rows, the OLD slate's for removed rows.
    """
    old_index = _index_by_title(old)
    new_index = _index_by_title(new)

    added: list[dict[str, Any]] = []
    for key in sorted(new_index.keys() - old_index.keys()):
        goal = new_index[key]
        added.append(
            {
                "title": goal.title,
                "score": goal.score,
                "decision": gate(goal, settings).decision.value,
            }
        )

    removed: list[dict[str, Any]] = []
    for key in sorted(old_index.keys() - new_index.keys()):
        goal = old_index[key]
        removed.append(
            {
                "title": goal.title,
                "score": goal.score,
                "decision": gate(goal, settings).decision.value,
            }
        )

    changed: list[dict[str, Any]] = []
    unchanged_count = 0
    for key in sorted(old_index.keys() & new_index.keys()):
        old_goal = old_index[key]
        new_goal = new_index[key]
        old_decision = gate(old_goal, settings).decision.value
        new_decision = gate(new_goal, settings).decision.value
        score_moved = abs(new_goal.score - old_goal.score) > _DIFF_EPSILON
        if score_moved or old_decision != new_decision:
            changed.append(
                {
                    "title": new_goal.title,  # matched rows use the NEW title
                    "old_score": old_goal.score,
                    "new_score": new_goal.score,
                    "old_decision": old_decision,
                    "new_decision": new_decision,
                }
            )
        else:
            unchanged_count += 1

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": unchanged_count,
    }


def _render_diff(result: dict[str, Any]) -> str:
    """Render a slate diff as plain text (behaviors 9-11).

    A pure, disk-free function of the ``_compute_diff`` result -- like every other
    ``_render_*`` helper it opens no files and builds no client. When the three
    delta buckets are ALL empty (identical slates, or two empty slates) it degrades
    to the single ``(no differences)`` line regardless of how many goals were
    unchanged (behavior 9). Otherwise it prints ONLY the non-empty sections in the
    fixed order added -> removed -> changed, each a header line followed by one
    title-ascending indented row per goal, then ALWAYS the ``unchanged: <N>``
    trailer (behavior 10). Scores are ``:.2f`` (matching ``_render_table`` /
    ``_render_markdown``); decisions are the gate ``.value`` string already stored
    on each row.
    """
    added = result["added"]
    removed = result["removed"]
    changed = result["changed"]
    if not added and not removed and not changed:
        return "(no differences)"
    lines: list[str] = []
    if added:
        lines.append(f"+ added ({len(added)})")
        lines.extend(
            f"    {row['title']}  score={row['score']:.2f}  {row['decision']}"
            for row in added
        )
    if removed:
        lines.append(f"- removed ({len(removed)})")
        lines.extend(
            f"    {row['title']}  score={row['score']:.2f}  {row['decision']}"
            for row in removed
        )
    if changed:
        lines.append(f"~ changed ({len(changed)})")
        lines.extend(
            f"    {row['title']}  score {row['old_score']:.2f} -> {row['new_score']:.2f}"
            f"  decision {row['old_decision']} -> {row['new_decision']}"
            for row in changed
        )
    lines.append(f"unchanged: {result['unchanged_count']}")
    return "\n".join(lines)


def _diff_json_payload(old_path: str, new_path: str, result: dict[str, Any]) -> dict[str, Any]:
    """Build the ``diff --json`` document: one object of EXACTLY six top-level keys.

    An explicit allowlist (never ``model_dump`` -- the iter-08 schema-leak
    discipline ``_scan_json_payload`` / ``_signals_json_payload`` /
    ``_explain_json_payload`` all follow): ``old``/``new`` echo the ``--old``/``--new``
    path strings EXACTLY as passed (not a re-``str``'d ``Path``, which would drop a
    leading ``./``); ``added``/``removed`` are the ``_compute_diff`` rows
    (``{title, score, decision}``); ``changed`` is its rows
    (``{title, old_score, new_score, old_decision, new_decision}``);
    ``unchanged_count`` is a non-negative int. All three arrays are ALWAYS present,
    ordered by normalized title ascending, and emit ``[]`` (never the human
    ``(no differences)`` marker) when empty. Scores are the raw numeric
    ``goal.score`` computed field (JSON numbers, not the ``:.2f`` human strings);
    decisions are the gate ``.value`` string. Kept pure/disk-free and client-free
    so it is unit-testable without a slate file or an ``LLMClient``.
    """
    return {
        "old": old_path,
        "new": new_path,
        "added": result["added"],
        "removed": result["removed"],
        "changed": result["changed"],
        "unchanged_count": result["unchanged_count"],
    }


def _compute_trend(ticks: list[tuple[int, GoalSlate]]) -> dict[str, Any]:
    """Count how many ticks of a slate stream each goal title PERSISTS across.

    A pure function of an ordered ``(tick_index, slate)`` list -- it opens no file,
    builds no client and starts nothing -- so it is unit-testable from in-memory
    slates alone, exactly like ``_compute_diff`` beside it.

    WHY it takes NO ``settings`` and never calls ``gate()``, unlike ``_compute_diff``:
    persistence is a property of the STREAM, not of the autonomy contract. Re-gating
    would make a recurrence report's rows move when a threshold moved, coupling a
    read-only history to policy drift for no gain -- how often a goal came back is
    the same fact whether or not it would be auto-dispatched today.

    Goals are matched across ticks by NORMALIZED TITLE via ``_index_by_title``, NEVER
    by ``CandidateGoal.id`` (a random per-scan ``default_factory``, so an id match
    would report every tick as a whole new set of goals). ``_index_by_title`` is
    first-wins WITHIN a slate, which is also what caps a single tick's contribution
    at ONE occurrence -- two same-titled goals inside one slate cannot inflate that
    tick's count to 2.

    ``first_seen``/``last_seen`` are the LOWEST/HIGHEST tick INDEX (the integer
    ``_stream_slate_index`` parses from the filename), never a position in this list,
    so a stream whose ticks are 1/5/9 reports 5 for a title present only in the
    middle file. ``title`` and ``score`` come from the goal as it appeared in the LAST
    tick containing it -- the ``diff`` precedent that a matched row carries the NEWEST
    spelling. The comparison is ``>=`` rather than ``>`` so that when two filenames map
    to the SAME index (``slate-1.json`` beside ``slate-001.json``, which
    ``_stream_slates`` deliberately tolerates) the later entry in the caller's
    deterministic order wins, instead of the result depending on which of two equal
    indexes happened to be visited first.

    Rows come back in a TOTAL order -- ticks descending, then score descending, then
    normalized title ascending -- so no tie is ever broken by dict insertion or
    filesystem iteration order. The normalized key is the final tiebreaker but is NOT
    emitted: each row is an EXPLICIT dict of exactly its five contract keys (never
    ``model_dump`` -- the iter-08 schema-leak discipline), so the same rows feed both
    the human render and the ``--json`` payload without a later-added model field
    leaking onto the wire.
    """
    tracked: dict[str, dict[str, Any]] = {}
    for tick_index, slate in ticks:
        for key, goal in _index_by_title(slate).items():
            row = tracked.get(key)
            if row is None:
                tracked[key] = {
                    "key": key,
                    "title": goal.title,
                    "score": goal.score,
                    "ticks": 1,
                    "first_seen": tick_index,
                    "last_seen": tick_index,
                }
                continue
            row["ticks"] += 1
            if tick_index < row["first_seen"]:
                row["first_seen"] = tick_index
            if tick_index >= row["last_seen"]:
                # The newest tick carrying this title owns its spelling and score.
                row["last_seen"] = tick_index
                row["title"] = goal.title
                row["score"] = goal.score

    ranked = sorted(
        tracked.values(), key=lambda row: (-row["ticks"], -row["score"], row["key"])
    )
    return {
        "total_ticks": len(ticks),
        "goals": [
            {
                "title": row["title"],
                "score": row["score"],
                "ticks": row["ticks"],
                "first_seen": row["first_seen"],
                "last_seen": row["last_seen"],
            }
            for row in ranked
        ],
    }


def _render_trend(result: dict[str, Any]) -> str:
    """Render a stream trend as plain text.

    A pure, disk-free function of the ``_compute_trend`` result -- like every other
    ``_render_*`` helper it opens no file and builds no client. The
    ``ticks read: <N>`` header is ALWAYS first and always present: it is the one line
    that says how many stream slates were actually consumed, which is what makes a
    row legible at all ("seen once out of twenty" and "seen once out of one" are
    opposite findings from the same tick count). A stream of otherwise-valid slates
    that carried no goals degrades to the single ``(no goals)`` marker under that
    header rather than an empty section, mirroring ``_render_diff``'s
    ``(no differences)``. Each row restates the count as ``ticks=<n>/<total>`` so
    persistence needs no arithmetic; scores are ``:.2f``, matching
    ``_render_table``/``_render_markdown``/``_render_diff``.
    """
    total = result["total_ticks"]
    goals = result["goals"]
    lines: list[str] = [f"ticks read: {total}"]
    if not goals:
        lines.append("(no goals)")
        return "\n".join(lines)
    lines.append(f"goals ({len(goals)})")
    lines.extend(
        f"    {row['title']}  ticks={row['ticks']}/{total}  score={row['score']:.2f}"
        f"  first={row['first_seen']}  last={row['last_seen']}"
        for row in goals
    )
    return "\n".join(lines)


def _trend_json_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Build the ``trend --json`` document: one object of EXACTLY two top-level keys.

    An explicit allowlist (never ``model_dump`` -- the same iter-08 schema-leak
    discipline ``_scan_json_payload``/``_diff_json_payload``/``_explain_json_payload``
    follow): ``total_ticks`` is the number of stream slates read, and ``goals`` is the
    ranked ``_compute_trend`` rows, each exactly
    ``{title, score, ticks, first_seen, last_seen}``. ``goals`` is ALWAYS present and
    emits ``[]`` (never the human ``(no goals)`` marker) when the stream carried no
    goals. Scores are the raw numeric ``goal.score`` computed field (JSON numbers, not
    the ``:.2f`` human strings) and the tick fields are ints.

    WHY there is no ``dir`` echo, unlike ``diff --json``'s ``old``/``new``: ``diff
    --dir`` had to report WHICH pair it picked out of many, because the caller
    delegated a choice. ``trend`` reads EVERY stream slate in the directory, so no
    choice was made on the caller's behalf -- ``total_ticks`` already states how much
    was consumed, and the caller named the directory itself.
    """
    return {
        "total_ticks": result["total_ticks"],
        "goals": result["goals"],
    }


# The four ordered gate rules narrated in plain English, in EXACTLY the
# first-match-wins order `policy.gate` evaluates them. This is a small,
# hand-maintained ordered list -- the one deliberate, acknowledged doc-vs-code
# coupling of the `policy` verb (per the iter-39 spec): we do NOT reflect over
# `gate()`'s body to derive these strings. Only the ENUMERABLE parts of the
# contract (the category set, the threshold, the sensitive flags) are
# source-driven from `list(GoalCategory)` / `Settings`, so a new category can
# never silently drop out (the iter-37/38 completeness-trap discipline); the
# rule NARRATION is prose a human keeps in step with `scout/policy.py`.
# Each string is tied by comment to its `gate()` branch so the coupling is
# visible at the one place it lives.
_POLICY_RULES: tuple[str, ...] = (
    # gate branch 1: `goal.category in settings.sensitive_categories` -> NEEDS_APPROVAL
    "A goal in a sensitive category always needs human approval, even at a maximal score.",
    # gate branch 2: `not goal.appropriate_now` -> BLOCKED
    "Otherwise, a goal that is not appropriate right now is blocked.",
    # gate branch 3: `goal.score >= settings.auto_dispatch_min_score` -> AUTO_DISPATCH
    "Otherwise, a goal whose score meets the auto-dispatch threshold is auto-dispatched.",
    # gate branch 4: else -> NEEDS_APPROVAL
    "Otherwise, the goal needs human approval before it runs.",
)


def _policy_json_payload(settings: Settings) -> dict[str, Any]:
    """Build the ``policy --json`` document as a pure function of ``settings``.

    One object of EXACTLY the four contract keys
    ``{auto_dispatch_min_score, sensitive_categories, categories, rules}``, built
    from an EXPLICIT allowlist -- never ``settings.model_dump()`` (the iter-08
    schema-leak discipline every ``*_json_payload`` follows): a field added later
    to ``Settings`` (a ``model``/``retry``-style addition) must NOT silently leak
    onto this wire schema, which a ``jq``/CI pipeline asserts on.

    ``auto_dispatch_min_score`` ECHOES the resolved ``settings`` threshold (a raw
    JSON number, not the ``:.2f`` human string), so a ``PLA_AUTO_DISPATCH_MIN_SCORE``
    override surfaces the EFFECTIVE contract through the shared ``_settings`` seam.
    ``categories`` is driven straight from ``list(GoalCategory)`` (sorted by
    ``.value``) so a future category cannot silently drop out; each item is an
    EXPLICIT ``{category, sensitive}`` dict emitting the enum ``.value`` (never a
    ``GoalCategory.`` repr) with ``sensitive`` computed against
    ``settings.sensitive_categories``. ``sensitive_categories`` is that same set as
    a sorted list of ``.value`` strings. ``rules`` is the module-level
    ``_POLICY_RULES`` narration (copied to a fresh list so a caller cannot mutate
    the shared tuple). Kept pure/disk-free and client-free so it is unit-testable
    without a workspace, a slate file, or an ``LLMClient``.
    """
    return {
        "auto_dispatch_min_score": settings.auto_dispatch_min_score,
        "sensitive_categories": sorted(
            cat.value for cat in settings.sensitive_categories
        ),
        "categories": [
            {
                "category": cat.value,
                "sensitive": cat in settings.sensitive_categories,
            }
            for cat in sorted(GoalCategory, key=lambda c: c.value)
        ],
        "rules": list(_POLICY_RULES),
    }


def _render_policy(settings: Settings) -> str:
    """Render the standing autonomy contract as plain text (read-only, LLM-free).

    A pure, disk-free, deterministic function of ``settings`` -- like
    ``_render_runs`` / ``_render_signals`` it opens no file and builds no client,
    so the exact human view is reproducible from a ``Settings`` alone. It surfaces
    the headline safety mechanism as a STANDING catalog (no workspace, no slate,
    no LLM): the resolved auto-dispatch threshold, every ``GoalCategory`` tagged
    sensitive vs. auto-eligible, and the four ordered ``policy.gate`` rules in
    first-match-wins order.

    The threshold uses ``:.2f`` so a default renders ``4.00`` and a
    ``PLA_AUTO_DISPATCH_MIN_SCORE`` override renders ``6.50`` -- proving the
    EFFECTIVE contract, resolved through the shared ``_settings`` seam, is what is
    shown. Categories are driven straight from ``list(GoalCategory)`` (sorted by
    ``.value``) so a future category cannot silently drop out (the iter-37/38
    completeness-trap discipline); each carries a ``(sensitive)`` annotation IFF it
    is in ``settings.sensitive_categories`` -- so the four non-sensitive category
    lines never carry that word. Rules are numbered 1-4 in gate order.
    """
    lines = [
        "autonomy contract",
        f"  auto-dispatch threshold (min score): {settings.auto_dispatch_min_score:.2f}",
        "",
        "categories:",
    ]
    for cat in sorted(GoalCategory, key=lambda c: c.value):
        # The (sensitive) marker is the ONLY place the word appears on a category
        # line, so a line carrying a non-sensitive category value never contains it.
        annotation = "  (sensitive)" if cat in settings.sensitive_categories else ""
        lines.append(f"  - {cat.value}{annotation}")
    lines.append("")
    lines.append("gate rules (first match wins):")
    lines.extend(f"  {i}. {rule}" for i, rule in enumerate(_POLICY_RULES, start=1))
    return "\n".join(lines)


def _config_json_payload(settings: Settings) -> dict[str, Any]:
    """Build the ``config --json`` document as a pure function of ``settings``.

    One object of an EXPLICIT key allowlist -- never ``settings.model_dump()`` (the
    iter-08 schema-leak discipline every ``*_json_payload`` follows): a field added
    later to ``Settings`` must NOT silently leak onto this wire schema, which a
    ``jq``/CI pipeline asserts on. The keys are EXACTLY the resolved-``Settings``
    surface ``{provider, model, scripted_responses_path, workspace_root, state_dir,
    auto_dispatch_min_score, sensitive_categories, max_iterations, max_llm_calls,
    retry}`` with ``retry`` nesting exactly its five knobs.

    Path-typed fields are emitted as strings (``None`` -> JSON ``null`` for an unset
    ``model``/``scripted_responses_path``); ``auto_dispatch_min_score`` is a raw JSON
    number (not the ``:.2f`` human string); ``sensitive_categories`` is a sorted list
    of category ``.value`` strings. Kept pure/disk-free and client-free so it is
    unit-testable without a workspace, a slate file, or an ``LLMClient``.
    """
    scripted = settings.scripted_responses_path
    return {
        "provider": settings.provider,
        "model": settings.model,
        "scripted_responses_path": str(scripted) if scripted is not None else None,
        "workspace_root": str(settings.workspace_root),
        "state_dir": str(settings.state_dir),
        "auto_dispatch_min_score": settings.auto_dispatch_min_score,
        "sensitive_categories": sorted(
            cat.value for cat in settings.sensitive_categories
        ),
        "max_iterations": settings.max_iterations,
        "max_llm_calls": settings.max_llm_calls,
        "retry": {
            "max_attempts": settings.retry.max_attempts,
            "base_backoff_sec": settings.retry.base_backoff_sec,
            "backoff_factor": settings.retry.backoff_factor,
            "max_backoff_sec": settings.retry.max_backoff_sec,
            "jitter_frac": settings.retry.jitter_frac,
        },
    }


def _render_config(settings: Settings) -> str:
    """Render the fully-resolved effective settings as plain text (read-only, LLM-free).

    A pure, disk-free, client-free function of ``settings`` -- like ``_render_policy``
    it opens no file and builds no client, so the exact human view is reproducible
    from a ``Settings`` alone. It surfaces every resolved field (all ``PLA_*`` env
    vars and CLI globals already folded in via the shared ``_settings`` seam) as a
    flat catalog, with the five ``RetryPolicy`` knobs nested under ``retry:``.

    ``auto_dispatch_min_score`` uses ``:.2f`` (mirroring ``_render_policy``) so a
    default renders ``4.00``; an unset ``model``/``scripted_responses_path`` renders
    ``(unset)``; ``sensitive_categories`` is a sorted comma-joined list of category
    ``.value`` strings. Field labels are the literal ``Settings`` attribute names so
    the render is self-describing.
    """
    scripted = settings.scripted_responses_path
    scripted_str = str(scripted) if scripted is not None else "(unset)"
    model_str = settings.model if settings.model is not None else "(unset)"
    categories = ", ".join(sorted(cat.value for cat in settings.sensitive_categories))
    lines = [
        "effective settings",
        f"  provider: {settings.provider}",
        f"  model: {model_str}",
        f"  scripted_responses_path: {scripted_str}",
        f"  workspace_root: {settings.workspace_root}",
        f"  state_dir: {settings.state_dir}",
        f"  auto_dispatch_min_score: {settings.auto_dispatch_min_score:.2f}",
        f"  sensitive_categories: {categories}",
        f"  max_iterations: {settings.max_iterations}",
        f"  max_llm_calls: {settings.max_llm_calls}",
        "  retry:",
        f"    max_attempts: {settings.retry.max_attempts}",
        f"    base_backoff_sec: {settings.retry.base_backoff_sec}",
        f"    backoff_factor: {settings.retry.backoff_factor}",
        f"    max_backoff_sec: {settings.retry.max_backoff_sec}",
        f"    jitter_frac: {settings.retry.jitter_frac}",
    ]
    return "\n".join(lines)


# The four access classes a sandbox tool can belong to -- a CLOSED set, named
# once so the `tools` catalog, its JSON, and any reviewer read the identical
# vocabulary (mirrors how `_POLICY_RULES` pins the gate narration). read-only:
# reads/discovers but never mutates; create-update: writes/extends an artifact;
# move: relocates one artifact; delete: removes one artifact.
_ACCESS_READ_ONLY = "read-only"
_ACCESS_CREATE_UPDATE = "create-update"
_ACCESS_MOVE = "move"
_ACCESS_DELETE = "delete"

# The hand-maintained catalog of the L1 ACT tool surface: name -> (access class,
# one-line description). This is the ONE deliberate, acknowledged doc-vs-code
# coupling of the `tools` verb (mirroring `_POLICY_RULES` for `policy`): the
# access class and the human prose are curated here, NOT reflected out of
# `tools.py`. What IS source-driven is the completeness guard -- a test asserts
# this map's KEY SET equals `ToolRegistry.tool_names()`, so a tool added to (or
# dropped from) the registry without a matching catalog edit turns that guard RED
# (the iter-37/38 completeness-trap discipline). Each description avoids emitting
# any access word OTHER than the tool's own class, so a per-line check reads one
# unambiguous access token. Ordering here is irrelevant -- both renders sort by
# name -- but it is grouped by access class for a human editor's benefit.
_TOOL_CATALOG: dict[str, tuple[str, str]] = {
    # create-update -- the write side
    "write_file": (_ACCESS_CREATE_UPDATE, "Create or overwrite a file under the artifacts dir."),
    "append_file": (_ACCESS_CREATE_UPDATE, "Extend a file under the artifacts dir, creating it if absent."),
    "replace_in_file": (_ACCESS_CREATE_UPDATE, "Edit an existing file under the artifacts dir in place, replacing every occurrence of a literal substring."),
    # read-only -- the read/discovery side
    "read_file": (_ACCESS_READ_ONLY, "Return the whole contents of a file from the sandbox."),
    "head_file": (_ACCESS_READ_ONLY, "Return the first N lines of a file (a bounded top-of-file peek)."),
    "tail_file": (_ACCESS_READ_ONLY, "Return the last N lines of a file (a bounded bottom-of-file peek)."),
    "read_lines": (_ACCESS_READ_ONLY, "Return an inclusive 1-based line range [start, end] of a file (a bounded interior window)."),
    "list_files": (_ACCESS_READ_ONLY, "List the entries of one directory in the sandbox."),
    "stat_file": (_ACCESS_READ_ONLY, "Describe one path in a line: type, byte size, line count, extension."),
    "search_files": (_ACCESS_READ_ONLY, "Grep file contents for a substring across a sandbox directory."),
    "find_files": (_ACCESS_READ_ONLY, "Find files by basename glob across a sandbox directory."),
    "diff_files": (_ACCESS_READ_ONLY, "Compare two files and return a bounded unified diff (read-only)."),
    # move -- relocate
    "move_file": (_ACCESS_MOVE, "Atomically rename or relocate one file within the artifacts dir."),
    # delete -- remove
    "remove_file": (_ACCESS_DELETE, "Remove one file under the artifacts dir."),
}

# The sandbox invariant, named once so the human view and the --json object agree:
# writes are confined to the artifacts dir; the workspace is read-only.
_SANDBOX_WRITABLE_ROOT = "artifacts_dir"
_SANDBOX_READ_ONLY_ROOT = "workspace_root"


def _tools_json_payload() -> dict[str, Any]:
    """Build the ``tools --json`` document -- a pure, input-free function.

    One object of EXACTLY two top-level keys ``{sandbox, tools}``, built from an
    EXPLICIT allowlist (never ``model_dump``; the iter-08 schema-leak discipline):
    ``sandbox`` names the writable root (``artifacts_dir``) and the read-only root
    (``workspace_root``); ``tools`` is the ``_TOOL_CATALOG`` projected to a list of
    ``{name, access, description}`` objects with EXACTLY those three keys each,
    ordered by ``name`` ascending (``sorted`` on the catalog items). The catalog
    is the single source for the emitted set, and a test drift-guards its key set
    against ``ToolRegistry.tool_names()`` so the wire set can never diverge from
    the live registry. Disk-free and client-free -- the tool surface is static, so
    no workspace / slate / ``LLMClient`` is consulted.
    """
    return {
        "sandbox": {
            "writable_root": _SANDBOX_WRITABLE_ROOT,
            "read_only_root": _SANDBOX_READ_ONLY_ROOT,
        },
        "tools": [
            {"name": name, "access": access, "description": description}
            for name, (access, description) in sorted(_TOOL_CATALOG.items())
        ],
    }


def _render_tools() -> str:
    """Render the L1 sandbox tool surface as plain text (read-only, LLM-free).

    A pure, disk-free, deterministic function -- like ``_render_policy`` it opens
    no file and builds no client, so the exact human view is reproducible from the
    module catalog alone. It states the sandbox invariant (``artifacts_dir`` is
    the WRITABLE root, ``workspace_root`` is READ-ONLY) then lists every tool,
    name-ascending, one per line as ``name  access  description`` so a reader can
    answer "what can a dispatched goal do to my disk, and how dangerous is each
    door?" at a glance. The access token on each tool line is exactly the tool's
    class from the closed set ``{read-only, create-update, move, delete}`` and the
    per-tool descriptions never emit any OTHER access word, so the line for
    ``remove_file`` reads ``delete`` and never ``read-only``.
    """
    lines = [
        "sandbox tool surface (L1 ACT)",
        "",
        "sandbox invariant:",
        f"  writable root:   {_SANDBOX_WRITABLE_ROOT}",
        f"  read-only root:  {_SANDBOX_READ_ONLY_ROOT}",
        "  a dispatched goal may touch the disk ONLY through the tools below,",
        f"  confined to {_SANDBOX_WRITABLE_ROOT}.",
        "",
        "tools (name / access / description):",
    ]
    for name, (access, description) in sorted(_TOOL_CATALOG.items()):
        # Name column is (longest tool name + 1) wide so name and access never
        # collide: "replace_in_file" (iter-66) is 15 chars, so a 16-wide column
        # keeps a >=1-space gap the whitespace-split parsers rely on.
        lines.append(f"  {name:<16}{access:<15}{description}")
    return "\n".join(lines)


# The hand-maintained catalog of the L2 PERCEPTION surface: collector name -> a
# one-line description of what it perceives. This is the ONE deliberate,
# acknowledged doc-vs-code coupling of the `collectors` verb (mirroring
# `_TOOL_CATALOG` for `tools` and `_POLICY_RULES` for `policy`): the human prose
# is curated here, NOT reflected out of the collector class docstrings at
# runtime. What IS source-driven is the completeness guard -- a test asserts this
# map's KEY SET equals `{c.name for c in all_collectors()}`, so a collector added
# to (or dropped from) the registry without a matching catalog edit turns that
# guard RED (the same anti-rot discipline `_TOOL_CATALOG` uses against
# `ToolRegistry.tool_names()`). Each description is one line, curated from the
# collector's own class docstring, and deliberately describes ONLY that collector
# (never another collector's job). Ordering here is irrelevant -- both renders
# sort by name.
_COLLECTOR_CATALOG: dict[str, str] = {
    "broken_link": "Markdown links whose relative target is missing from the workspace.",
    "ci_config": "Continuous-integration posture: a recognized CI config, or source code with none.",
    "dependencies": "Dependency manifests declared in the workspace (pyproject, package.json, etc.).",
    "git_activity": "Recent commits across the workspace's git repositories.",
    "git_stash": "Forgotten entries sitting in the git stash reflog.",
    "git_state": "Interrupted or dangling git operations read from .git markers.",
    "large_file": "Files at or above a byte-size threshold worth a second look.",
    "license": "Open-source hygiene: a code-carrying workspace with no recognized root LICENSE file.",
    "lockfile_drift": "Manifest/lockfile drift: a manifest whose lockfile is missing or older than it.",
    "merge_conflict": "Files still carrying unresolved conflict markers.",
    "notes": "Heading-and-paragraph blocks found in notes directories.",
    "recent_files": "Files modified most recently under the workspace.",
    "secret_file": "Secret-shaped files matched by basename (.env, credentials, keys).",
    "syntax_error": "Python files that fail to parse (stdlib compile, parse-only).",
    "test_posture": "Top-level project directories that contain source files.",
    "todos": "TODO/FIXME/XXX comments and unchecked Markdown checkboxes.",
    "working_tree": "Present-state git signals: dirty paths, unpushed commits, and upstream drift.",
}


# The collector name -> emitted `ContextSignal.kind` mapping, published so the
# transparency arc's FRONT DOOR hands a reader a token the NEXT command accepts.
#
# WHY this exists at all: five of the seventeen collector NAMES are not valid
# `pla signals --kind` values (`dependencies`->`dependency`, `git_activity`->
# `git_commit`, `notes`->`note`, `recent_files`->`recent_file`, `todos`->`todo`).
# Since `--kind` became fail-closed (an unknown kind is a parse-time exit 2, so a
# typo can no longer read as a quiet workspace), publishing only the NAME made the
# documented path `collectors` -> `signals --kind` a dead end a third of the time:
# `pla signals --kind todos` exits 2 while `todo` works, and the working token
# appeared NOWHERE in the product's own output. Publishing the mapping fixes that
# WITHOUT relaxing the validation -- the alternative (teaching `signals --kind` to
# also accept collector names) would re-open the silently-empty-listing hole.
#
# WHY a separate dict instead of widening `_COLLECTOR_CATALOG`'s values to tuples:
# the catalog is a curated PROSE surface with its own guards; keeping it a plain
# `name -> description` map means this feature adds a mapping rather than migrating
# an existing structure (and both dicts stay independently greppable and diffable).
#
# WHY a scalar `str` and not a set/list of kinds: measured, not assumed -- an `ast`
# pass over `collectors/*.py` finds each of the 17 collectors emitting EXACTLY ONE
# distinct string-literal `kind=`, and the 17 kinds are distinct, so name <-> kind
# is a genuine BIJECTION onto `SIGNAL_KINDS`. A list would be dishonest about a 1:1
# relation, and the bijection is what makes the reverse `--kind` lookup total:
# every value `choices=SIGNAL_KINDS` admits matches exactly one collector, so the
# filtered view can never be empty and needs no "no matches" branch.
#
# What keeps it HONEST is the fail-closed drift guard in the test suite: it asserts
# this map's key set equals `{c.name for c in all_collectors()}`, its value set
# equals `set(SIGNAL_KINDS)`, its values are pairwise distinct, and -- the
# load-bearing part -- that each published kind equals the `kind=` string literal
# that collector's own SOURCE MODULE emits. NOTE for whoever writes/edits that
# guard: the join must be MODULE-scoped via `type(c).__module__`, NOT class-scoped
# and NOT by filename. Three collectors (`git_activity`, `notes`, `todos`) build
# their signals in module-level helper functions OUTSIDE the class body, so a
# class-scoped scan finds zero kinds for them; and `filesystem.py` hosts
# `recent_files`, so the filename is not the collector name either.
_COLLECTOR_KINDS: dict[str, str] = {
    "broken_link": "broken_link",
    "ci_config": "ci_config",
    "dependencies": "dependency",
    "git_activity": "git_commit",
    "git_stash": "git_stash",
    "git_state": "git_state",
    "large_file": "large_file",
    "license": "license",
    "lockfile_drift": "lockfile_drift",
    "merge_conflict": "merge_conflict",
    "notes": "note",
    "recent_files": "recent_file",
    "secret_file": "secret_file",
    "syntax_error": "syntax_error",
    "test_posture": "test_posture",
    "todos": "todo",
    "working_tree": "working_tree",
}

# The INVERSE of `_COLLECTOR_KINDS`, DERIVED at import time and never hand-typed,
# so it cannot drift from the forward map (which the suite already pins against the
# `kind=` literal each collector module emits). It answers the question that
# `signals --kind K` actually asks -- "which collectors can emit K?" -- which is
# what turns that flag from a display-only post-filter into an UPSTREAM allowlist:
# asking for one cheap kind no longer pays for the whole perception sweep (measured
# on this repo before the change: `--kind ci_config` spent ~378 ms to print the
# output of a 0.16 ms collector, and `--kind todo` cost 3.2x `--collector todos`
# for byte-identical stdout).
#
# WHY the value is a SET of names when the forward map is a bijection TODAY: the
# value type IS the safety property, not a convenience. Let a future collector emit
# two kinds (or two collectors share one kind) and the forward map becomes
# many-to-one; a scalar inverse would then silently pick ONE owner and narrowing
# would DROP signals the user asked to see. With owner SETS the same change merely
# widens the allowlist, so the worst case degrades to correct-but-slower.
#
# Kind-ascending by construction (`sorted`): iteration order over a plain `set` of
# strings varies between interpreter runs, and every ordered surface in this repo
# has to be reproducible.
_KIND_COLLECTORS: dict[str, frozenset[str]] = {
    kind: frozenset(name for name, k in _COLLECTOR_KINDS.items() if k == kind)
    for kind in sorted(set(_COLLECTOR_KINDS.values()))
}


def _armed_gate_blindspots(
    degraded_classes: Iterable[str], gate_kinds: Sequence[str]
) -> list[tuple[str, str]]:
    """Return ``(collector_name, armed_kind)`` pairs a degraded collector left UNPROVEN.

    The join between what the perception layer RECORDED and what the caller ARMED, and
    the one place that judgement lives, so the exit path in ``_cmd_signals`` stays a
    single ``if``. A pair means: kind ``armed_kind`` is gated, collector
    ``collector_name`` is one of its owners, and that collector degraded during this
    scan -- so "no ``armed_kind`` signals" is an artifact of a crash, not a finding
    about the workspace.

    WHY it translates class names to REGISTRY names: the absorbed failure is recorded
    where it happens (``BaseCollector.collect``), which knows only ``type(self)``, while
    every user-facing surface in this CLI -- ``--collector``, ``--kind``, the
    ``collectors`` verb, the ``--timings`` table -- speaks the registry ``name``. The map
    is derived from the live registry, never hand-typed, so a collector added later is
    translated by construction; a recorded class that is NOT in the registry (a
    third-party ``BaseCollector`` subclass an embedder scanned with) is dropped, because
    it owns no gated kind and naming it would mis-blame. That mapping assumes class names
    are unique across the registry, which the suite pins.

    Empty ``gate_kinds`` returns ``[]`` without touching the registry: with no gate armed
    a degradation stays a WARNING, which is the SPEC 4.1 fail-open contract for a SCAN.
    Ownership is read from ``_KIND_COLLECTORS`` (the guarded inverse) rather than from a
    collector's single ``kind``, so a future many-to-one map merely yields more pairs
    instead of silently blaming one owner; the result is sorted, so the report line is
    deterministic (name-ascending, then kind).
    """
    if not gate_kinds:
        return []
    # Class name -> registry name over the LIVE registry (see the docstring for why the
    # recording layer cannot supply the registry name itself).
    registry_names = {type(c).__name__: c.name for c in all_collectors()}
    degraded = {registry_names[c] for c in degraded_classes if c in registry_names}
    if not degraded:
        return []
    return sorted(
        (name, kind)
        for kind in gate_kinds
        for name in _KIND_COLLECTORS.get(kind, frozenset())
        if name in degraded
    )


def _collector_rows(kind: str | None = None) -> list[tuple[str, str, str]]:
    """Return ``(name, kind, description)`` triples, name-ascending.

    The ONE place the two catalogs are joined, so the human render and the JSON
    payload cannot disagree about a collector's kind. ``kind`` filters to the
    single collector emitting it; because the mapping is a bijection onto
    ``SIGNAL_KINDS`` (and the CLI validates ``--kind`` against exactly that tuple)
    a non-``None`` value always yields exactly one row -- an unknown kind never
    reaches here, it is rejected at PARSE time with exit 2.
    """
    return [
        (name, _COLLECTOR_KINDS[name], description)
        for name, description in sorted(_COLLECTOR_CATALOG.items())
        if kind is None or _COLLECTOR_KINDS[name] == kind
    ]


def _collectors_json_payload(kind: str | None = None) -> dict[str, Any]:
    """Build the ``collectors --json`` document -- a pure, input-free function.

    One object of EXACTLY one top-level key ``{collectors}``, built from an
    EXPLICIT allowlist (never ``model_dump``; the iter-08 schema-leak discipline):
    ``collectors`` is the catalog join projected to a list of
    ``{name, kind, description}`` objects with EXACTLY those three keys each,
    ordered by ``name`` ascending (``sorted`` on the catalog items). ``kind`` is
    the ``ContextSignal.kind`` that collector emits -- i.e. the token to hand
    ``pla signals --kind`` -- which is NOT always the collector's name. The
    catalogs are the single source for the emitted set, and tests drift-guard the
    key set against ``{c.name for c in all_collectors()}`` and the kind set against
    ``SIGNAL_KINDS``, so neither the wire set nor the published kinds can diverge
    from the live registry. The optional ``kind`` argument filters to the single
    collector emitting it (the payload shape is unchanged -- still exactly one
    top-level key -- so a filtered document parses identically). Disk-free and
    client-free -- the collector SET is static, so no workspace / signal /
    ``LLMClient`` is consulted.
    """
    return {
        "collectors": [
            {"name": name, "kind": signal_kind, "description": description}
            for name, signal_kind, description in _collector_rows(kind)
        ],
    }


def _render_collectors(kind: str | None = None) -> str:
    """Render the L2 perception surface as plain text (read-only, LLM-free).

    A pure, disk-free, deterministic function -- like ``_render_tools`` it opens
    no file and builds no client, so the exact human view is reproducible from the
    module catalog alone. It lists every registered collector, name-ascending, one
    per line as ``name  description`` so a reader can answer "what does the
    proactivity layer even look at?" with no workspace and no LLM call. It is the
    context-free FRONT DOOR to ``signals`` (which needs a ``--workspace`` and only
    shows what fired there) -- so each row publishes the signal ``kind`` that
    collector emits, which is the token ``signals --kind`` accepts and is NOT
    always the collector's name (``todos`` emits ``todo``). ``kind`` filters the
    listing to the single collector emitting it.
    """
    lines = [
        "context collectors (L2 perception)",
        "",
        "each collector perceives one kind of working-context signal;",
        "run `pla signals --kind K --workspace W` to see what one emits for a",
        "workspace -- K is the kind column below, not the collector name.",
        "",
        "collectors (name / kind / description):",
    ]
    for name, signal_kind, description in _collector_rows(kind):
        lines.append(f"  {name:<16}{signal_kind:<16}{description}")
    if kind is not None:
        lines.append("")
        lines.append(f"(filtered to signal kind `{kind}`; omit --kind to list all)")
    return "\n".join(lines)


# The hand-maintained catalog of the L0 LLM-BACKEND surface: provider name -> a
# (kind, package, description) triple. This is the ONE deliberate, acknowledged
# doc-vs-code coupling of the `providers` verb (mirroring `_TOOL_CATALOG` for
# `tools` and `_COLLECTOR_CATALOG` for `collectors`): the curated prose lives
# here, NOT reflected out of the provider factory at runtime. What IS
# source-driven is the completeness guard -- a test asserts this map's KEY SET
# equals `set(VALID_PROVIDERS)`, so a provider added to (or dropped from) the
# registry without a matching catalog edit turns that guard RED (the same
# anti-rot discipline `_TOOL_CATALOG`/`_COLLECTOR_CATALOG` use). `kind` is the
# offline/cloud split; `package` is the pip install target (str) or None for the
# built-in `scripted` client -- and each `package` matches the module name the
# live provider's `_require(module, provider)` call names, so the confusing
# `bedrock` -> `boto3` label-vs-package divergence is surfaced honestly. Ordering
# here is irrelevant -- both the JSON payload and the human render sort by name.
_PROVIDER_CATALOG: dict[str, tuple[str, str | None, str]] = {
    "scripted": ("offline", None, "Built-in offline test double: replays a recorded JSON script (no SDK, no key, no network)."),
    "anthropic": ("cloud", "anthropic", "Anthropic Claude models via the official anthropic SDK."),
    "openai": ("cloud", "openai", "OpenAI GPT models via the official openai SDK."),
    "bedrock": ("cloud", "boto3", "AWS Bedrock-hosted models via boto3 (the pip package name differs from the provider label)."),
    "ollama": ("offline", "ollama", "Locally-served open models on localhost via ollama (no API key, no network egress)."),
    "groq": ("cloud", "groq", "Groq LPU-hosted open models (Llama/Mixtral) via the groq SDK."),
    "together": ("cloud", "together", "Together AI-hosted open models (Llama/Mixtral) via the together SDK."),
}


def _providers_json_payload() -> dict[str, Any]:
    """Build the ``providers --json`` document -- a pure, input-free function.

    One object of EXACTLY one top-level key ``{providers}``, built from an
    EXPLICIT allowlist (never ``model_dump``; the iter-08 schema-leak discipline):
    ``providers`` is the ``_PROVIDER_CATALOG`` projected to a list of
    ``{name, kind, package, description}`` objects with EXACTLY those four keys
    each, ordered by ``name`` ascending (``sorted`` on the catalog items).
    ``package`` is a ``str`` or JSON ``null`` (``scripted`` has no SDK to install).
    The catalog is the single source for the emitted set, and a test drift-guards
    its key set against ``set(VALID_PROVIDERS)`` so the wire set can never diverge
    from the live provider registry. Disk-free and client-free -- the provider
    surface is static, so no workspace / slate / ``LLMClient`` is consulted.
    """
    return {
        "providers": [
            {
                "name": name,
                "kind": kind,
                "package": package,
                "description": description,
            }
            for name, (kind, package, description) in sorted(_PROVIDER_CATALOG.items())
        ],
    }


def _render_providers() -> str:
    """Render the L0 LLM-backend surface as plain text (read-only, LLM-free).

    A pure, disk-free, deterministic function -- like ``_render_tools`` it opens
    no file and builds no client, so the exact human view is reproducible from the
    module catalog alone. It lists every accepted provider name-ascending, one per
    line, each line carrying its ``kind`` token (``offline``/``cloud``), its pip
    install target (``pip install <pkg>``, or ``(built-in)`` for the SDK-less
    ``scripted`` client -- so the ``bedrock`` line names ``boto3``, not its
    label), and a one-line description, so a reader can answer "what can I run
    against, and what do I ``pip install`` for each?" with no workspace and no LLM
    call.
    """
    lines = [
        "LLM provider backends (L0 / provider abstraction)",
        "",
        "the default backend is offline and built-in (no SDK, no API key, no",
        "network); point at a live model with `--provider NAME`. a cloud backend",
        "needs the named pip package installed and an API key; an offline backend",
        "needs no key and sends nothing off the machine.",
        "",
        "providers (name / kind / install / description):",
    ]
    for name, (kind, package, description) in sorted(_PROVIDER_CATALOG.items()):
        install = "(built-in)" if package is None else f"pip install {package}"
        lines.append(f"  {name:<11}{kind:<9}{install:<24}{description}")
    return "\n".join(lines)


def _pasteable_slate_arg(slate_path: Path) -> str:
    """Spell *slate_path* for the ``--slate`` token of a paste-ready command.

    WHY absolute: every emitted ``pla dispatch --slate ...`` line is an instruction to a
    HUMAN, who may paste it into any shell in any directory -- but the value interpolated
    there is the caller's own ``--state-dir`` spelling, and both the README and
    ``make demo`` teach that flag as a RELATIVE path (``.pla_runs``). A relative
    ``--slate`` re-resolves against the PASTING shell's cwd, so the command this tool
    just promised would work dies with ``slate file not found`` (exit 2) the moment the
    user is one directory away. A tool that prints a command is asserting the command
    runs, and this is the only artifact a user carries from "the agent decided" to
    "I approved it".

    WHY :meth:`Path.absolute` and NOT :meth:`Path.resolve`: ``resolve()`` also follows
    symlinks, so on macOS it rewrites an already-absolute ``/var/folders/...`` temp path
    to ``/private/var/...`` -- i.e. it would re-spell a path the caller passed in FULL,
    which is a change no caller asked for and which breaks the byte-comparisons in the
    shipped ``tests/test_iter62_behavior.py`` and ``tests/test_iter213_behavior.py``.
    ``absolute()`` is a pure cwd prefix join: an already-absolute input comes back
    character-for-character unchanged, and no ``..`` segment is collapsed either.

    Callers must NOT rebind their ``slate_path`` local to this value. That same variable
    feeds ``_run_json_payload``'s ``slate_path`` key -- a published machine document,
    consumed by ``examples/check_run.py`` and pinned to the caller's spelling by
    ``tests/test_iter158_behavior.py``. Re-spelling it there would change a documented
    contract rather than fix a defect, so the absolute form is confined to the rendered
    commands.
    """
    return str(slate_path.absolute())


def _pasteable_state_dir_flag(settings: Settings) -> str:
    """The `` --state-dir <abs>`` suffix a paste-ready ``pla dispatch`` command needs, or ``""``.

    WHY: ``dispatch`` does NOT infer its state dir from ``--slate``; it uses its own
    ``--state-dir`` / ``PLA_STATE_DIR`` / ``.pla_runs`` default. So a hint printed by a
    ``run --state-dir st`` (or a ``dispatch --dry-run --state-dir st`` whose own preview
    says ``run dir: st/run-<id>``) that omits the flag lands the approved run in
    ``./.pla_runs`` -- invisible to ``runs`` / ``trace`` / ``resume`` / ``run --skip-done``
    against ``st``, the registry the user just used.

    WHY only off the built-in default: a default-state-dir hint stays byte-identical to
    what it always printed, and pasting it resolves exactly as the producer's did when the
    shell shares its cwd. Absolute for the reason :func:`_pasteable_slate_arg` gives;
    passed through :func:`shlex.quote` so a state dir with a space still pastes as ONE
    argument (an ordinary path comes back unchanged). An env-supplied ``PLA_STATE_DIR``
    is spelled too: the pasting shell need not share the producer's environment.
    """
    if settings.state_dir == Settings.model_fields["state_dir"].default:
        return ""
    return f" --state-dir {shlex.quote(str(settings.state_dir.absolute()))}"


def _dispatch_selector(goal: CandidateGoal, slate: GoalSlate) -> str:
    """The goal selector a paste-ready ``pla dispatch`` hint prints for *goal*.

    ``--title`` is preferred because it survives a rescan: ``CandidateGoal.id`` is a
    random per-scan ``default_factory``, so a ``--goal-id`` hint copied before the next
    ``scan``/``run``/``watch`` tick rewrites ``slate.json`` exits 2. The title is used ONLY
    when its :func:`_normalize_title` key is unique in *slate*: ``dispatch --title``
    selects the FIRST match, so on a duplicate it could approve a different goal than
    the hint named -- there the exact ``--goal-id`` is printed instead.
    """
    key = _normalize_title(goal.title)
    if sum(1 for g in slate.goals if _normalize_title(g.title) == key) == 1:
        return f"--title {shlex.quote(goal.title)}"
    return f"--goal-id {goal.id}"


def _render_dispatch_preview(
    goal: CandidateGoal,
    decision: DispatchDecision,
    workspace_root: Path,
    settings: Settings,
    slate_path: Path,
    slate: GoalSlate,
) -> str:
    """The ``dispatch --dry-run`` preview: what a real dispatch WOULD do, as text.

    Rendered from exactly the values the real path is about to use -- the gate
    decision the handler already computed, the workspace root read off the slate, and
    ``settings.state_dir`` -- so a preview cannot describe a dispatch different from
    the one the same argv would perform. The run directory is COMPUTED with the same
    expression :func:`_execute_goal` uses (``state_dir / f"run-{goal.id}"``) and is
    deliberately NOT created: a preview that touched the disk would defeat the only
    property the flag exists to provide.

    WHY ``--yes`` is echoed off the DECISION rather than off ``args.yes``: the pasted
    line should be the MINIMAL command that really dispatches, and ``--yes`` is
    required exactly when the gate returned NEEDS_APPROVAL -- a goal reaching this
    renderer with that decision was already confirmed, because the handler's exit-4
    guard runs above. Echoing the user's flag instead would print a ``--yes`` an
    AUTO_DISPATCH goal does not need, i.e. teach a habit of over-confirming.

    Prints ``decision.decision.name`` -- the UPPERCASE member NAME -- because that is
    the spelling the autonomy contract is documented and rendered in (AUTO_DISPATCH /
    NEEDS_APPROVAL / BLOCKED), not the lowercase enum VALUE the JSON documents carry.
    """
    run_dir = settings.state_dir / f"run-{goal.id}"
    command = (
        f"pla dispatch --slate {_pasteable_slate_arg(slate_path)}"
        f"{_pasteable_state_dir_flag(settings)} {_dispatch_selector(goal, slate)}"
    )
    if decision.decision == AutonomyDecision.NEEDS_APPROVAL:
        command += " --yes"
    return "\n".join(
        [
            f"[dry-run] would dispatch goal {goal.id}: {goal.title}",
            f"  decision:       {decision.decision.name} ({decision.reason})",
            f"  workspace root: {workspace_root}",
            f"  state dir:      {settings.state_dir}",
            f"  run dir:        {run_dir}  (would be created; nothing written now)",
            "  run it for real with:",
            f"    {command}",
        ]
    )


def _render_deferred_dispatches(
    goals: Sequence[CandidateGoal], slate_path: Path, slate: GoalSlate, settings: Settings
) -> str:
    """The auto-approved goals ``run`` did NOT dispatch, each with a paste-ready command.

    :func:`gate_slate` returns a decision PER GOAL, so a slate routinely carries several
    AUTO_DISPATCH goals -- yet ``run`` deliberately executes only the top-ranked one (one
    run dir, one loop, one budget per invocation). Those extra goals were the only class
    the report never accounted for: the dispatched goal is named and summarized, and the
    strictly LESS safe NEEDS_APPROVAL goals are counted, listed and handed a command,
    while the goals the gate had already cleared for unattended execution got neither a
    sentence nor a command and could be recovered only by re-reading the slate by hand.

    WHY these commands carry NO ``--yes``: that flag is what overrides a NEEDS_APPROVAL
    gate (``dispatch`` exits 4 without it), and every goal listed here re-gates to
    AUTO_DISPATCH, so the MINIMAL command that really runs it omits the flag. Echoing one
    anyway would advertise a confirmation these goals do not need and blur the single
    distinction the two blocks exist to keep -- exactly the reasoning
    :func:`_render_dispatch_preview` already applies to its own echoed command.

    Returns the block INCLUDING its leading blank line, and the caller prints it only for
    a non-empty list, so a slate with one (or zero) auto-approved goal stays
    byte-identical to the pre-change output.
    """
    # Spelled ONCE, outside the loop: the token is the same for every goal listed, and
    # hoisting it keeps the rendered line short enough to stay one source line.
    slate_arg = _pasteable_slate_arg(slate_path) + _pasteable_state_dir_flag(settings)
    # Count FIRST, then the goals in the caller's `ranked()` order: the header is the
    # accounting claim ("N were not run") and the lines are the evidence for it.
    lines = [
        "",
        f"{len(goals)} more goal(s) were auto-approved but NOT run "
        "(run dispatches only the top goal):",
    ]
    for goal in goals:
        lines.append(f"  - {goal.title}")
        lines.append(f"      pla dispatch --slate {slate_arg} {_dispatch_selector(goal, slate)}")
    return "\n".join(lines)


def _execute_goal(
    goal: CandidateGoal, workspace_root: Path, settings: Settings, client: LLMClient
) -> tuple[RunState, Path, ToolRegistry]:
    """Execute one already-approved goal through a checkpointed GoalLoop.

    Callers MUST gate *goal* before calling this -- the sandbox and the autonomy
    contract are enforced upstream (in the verb handlers); this helper only runs
    what it is handed.

    WHY execution is split from rendering: a finished run holds three facts
    a caller may need as DATA rather than as text -- the terminal ``RunState``, the
    run directory it was checkpointed into, and the ``ToolRegistry`` that knows which
    artifacts were written. ``run --json`` reports them; ``dispatch`` hands them to
    :func:`_report_dispatched`. Executing here and rendering elsewhere means both
    callers drive the IDENTICAL loop code, so the machine-readable result can never
    drift from what the human summary says about the same run.
    """
    run_dir = settings.state_dir / f"run-{goal.id}"
    artifacts_dir = run_dir / _ARTIFACTS_NAME
    ensure_dir(run_dir)
    _write_meta(run_dir, workspace_root, artifacts_dir, settings=settings)

    tools = ToolRegistry(workspace_root=workspace_root, artifacts_dir=artifacts_dir)
    checkpoint = Checkpoint(run_dir / _CHECKPOINT_NAME)
    loop = GoalLoop(client, settings, tools, checkpoint)
    return loop.run(goal), run_dir, tools


def _report_dispatched(
    goal: CandidateGoal,
    dispatched: tuple[RunState, Path, ToolRegistry],
    *,
    as_json: bool,
) -> int:
    """Print a finished run the one way ``dispatch`` and ``resume`` both publish it.

    Under ``--json`` the human summary goes to STDERR and stdout carries exactly one
    :func:`_dispatched_json_payload` document; otherwise the summary goes to stdout.

    WHY one ending for two verbs: ``dispatch`` (approval) and ``resume`` (recovery)
    report the SAME finished-run fact set, and two hand-kept copies of this
    stdout/stderr split are how one CLI grows two dialects of one report. Neither
    caller uses ``redirect_stdout``: every earlier return in both handlers already
    writes to stderr, which is what keeps stdout EMPTY on their error exits.
    """
    state, run_dir, tools = dispatched
    summary = _render_run_summary(goal, state, run_dir, tools)
    if as_json:
        print(summary, file=sys.stderr)
        print(json.dumps(_dispatched_json_payload(dispatched), indent=2))
    else:
        print(summary)
    # DONE and BUDGET_EXHAUSTED are both valid loop terminations, not CLI faults.
    return 0


# ---------------------------------------------------------------------------
# subcommand handlers
# ---------------------------------------------------------------------------


def _cmd_scan(args: argparse.Namespace) -> int:
    """scan: collect -> synthesize -> gate -> render (table|json|markdown|csv|html) -> write slate JSON.

    ``--format`` selects the STDOUT rendering only; every format writes the
    identical slate file to ``--out`` (behavior 10), so a later
    ``dispatch``/``explain``/``trace`` behaves the same regardless of which format
    printed it. ``json``, ``csv``, and ``html`` are the pure-document formats that
    suppress the ``slate written:`` trailer (and the ``--top`` truncation note) so
    their whole stdout is a single self-contained document -- ``json`` pipes cleanly
    into ``jq``, ``csv`` loads with ``pandas.read_csv`` / a spreadsheet, ``html`` opens
    in a browser (or pastes into a wiki/PR); ``table`` (the default) and ``markdown``
    keep the human trailer. The ``table`` branch is the
    pre-existing code path verbatim, so a bare ``scan`` and ``scan --format table``
    are byte-for-byte identical (behaviors 1-2).

    ``--from-snapshot FILE`` substitutes the COLLECT step with a replay of the document
    ``--snapshot`` writes (see :func:`_load_replay_snapshot`). It is one substitution at
    one assignment on purpose: ``--exclude-path``, the ``--snapshot`` record and
    synthesis all consume ``snapshot`` BELOW that line, so every one of the five
    ``--format`` branches inherits the replay by construction.
    """
    # Shared front-door guard (:func:`_checked_workspace`), ahead of ALL format handling, so
    # it holds for every --format value (behavior 12).
    if (workspace := _checked_workspace(args.workspace)) is None:
        return 2
    # --from-snapshot REPLACES collection, so a --collector allowlist could only be
    # SILENTLY INERT during a replay -- the failure mode that teaches an operator a
    # narrowing worked when it did nothing. Refused as a usage error, and decided HERE:
    # after the --workspace guard (whose message keeps precedence) and before settings,
    # the output guards, the client and any file, so the refusal writes neither a slate
    # nor a snapshot. A handler check rather than add_mutually_exclusive_group(): an
    # exclusive group in scan's usage line is reserved for the --json/--format pair.
    if args.from_snapshot is not None and args.collector:
        print(
            "error: --from-snapshot cannot be combined with --collector: a replay runs "
            "no collector, so the allowlist would be silently inert",
            file=sys.stderr,
        )
        return 2
    settings = _settings(args, workspace_root=workspace)
    # Symmetric OUTPUT-path guard (the mirror image of the --workspace INPUT
    # guard above): fail fast BEFORE building a client / collecting / rendering,
    # so a bad slate target never runs the whole pipeline and prints a
    # success-looking table only to die on a leaked OS errno. When --out is
    # given the slate goes THERE and state_dir is untouched for the slate, so we
    # guard ONLY --out; otherwise the default slate lives under state_dir, so we
    # guard state_dir. Computed ONCE here and reused by every format branch below.
    out = Path(args.out) if args.out else settings.state_dir / _SLATE_NAME
    msg = _out_target_guard(out) if args.out else _state_dir_guard(settings.state_dir)
    if msg is not None:
        print(f"error: {msg}", file=sys.stderr)
        return 2
    # --snapshot is a SECOND file target, so it gets the same structural pre-check as
    # --out and for the same reason: an unusable path must not be discovered AFTER the
    # collect + synthesize pipeline already ran and printed a success-looking table. It
    # is guarded here -- before the client exists and before any collector runs -- so a
    # bad --snapshot writes neither a snapshot nor a slate and spends no LLM budget. The
    # blame is parameterized (`flag=`) so the message names --snapshot; the three
    # pre-existing --out/--state-dir messages are unchanged.
    snapshot_out = Path(args.snapshot) if args.snapshot else None
    if snapshot_out is not None:
        msg = _out_target_guard(snapshot_out, flag="--snapshot")
        if msg is not None:
            print(f"error: {msg}", file=sys.stderr)
            return 2
    # --from-snapshot is an INPUT file, loaded on the same fail-closed terms the output
    # targets above are guarded on: BEFORE the client exists, so a malformed document
    # costs no LLM budget, and before anything is written, so it leaves neither a slate
    # nor a --snapshot record. Input after output is the order `run --baseline` uses. It
    # reports through the SAME ladder `--baseline` and `verify --snapshot` do, with
    # label="from-snapshot" so the message blames the flag typed here.
    replayed: WorkspaceSnapshot | None = None
    if args.from_snapshot is not None:
        try:
            replayed = _load_replay_snapshot(
                Path(args.from_snapshot), fallback_root=str(workspace)
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    client = create_client(settings)

    if replayed is not None:
        # REPLACES the collect rather than merging with it: a replay that also walked the
        # tree would silently mix recorded evidence with whatever the workspace looks like
        # now. --exclude-path, _write_snapshot_document and the synthesizer all consume
        # `snapshot` BELOW here, so every --format branch inherits the replay.
        snapshot = replayed
    else:
        # --collector is a repeatable allowlist (argparse action="append" -> a list or
        # None). Fold it into the OPTIONAL _collect filter: a non-empty list restricts
        # synthesis to those collectors; absent (None or []) => None => all collectors,
        # keeping a bare scan byte-identical. Only scan threads this; the shared
        # _collect seam under run/signals/watch still calls _collect(workspace).
        only = set(args.collector) if args.collector else None
        snapshot = _collect(workspace, only=only)
    # --exclude-path, the LOCATION-shaped companion to that allowlist, is applied HERE --
    # ABOVE every consumer, so the --snapshot document and the synthesis prompt inherit
    # it by construction. Why it filters after collect: see _exclude_paths.
    snapshot = _exclude_paths(snapshot, args.exclude_path)
    # Written ONCE, here: after the collect that produced it and BEFORE synthesis. That
    # position is load-bearing twice over. It is above every --format branch, so all five
    # inherit the behavior by construction rather than by five copies staying in sync; and
    # it is above synthesis, so the perception record survives a synthesis failure -- the
    # run that fails is exactly the one whose evidence is worth having. It also honors
    # --collector by construction, because `snapshot` already holds only what this scan
    # perceived. No stdout: the success path stays byte-identical to a bare scan.
    if snapshot_out is not None:
        _write_snapshot_document(snapshot, snapshot_out)
    slate = GoalSynthesizer(client, settings).synthesize(snapshot)
    decisions = gate_slate(slate, settings)

    if args.format == "json":
        # Suppress the trailer so the ENTIRE stdout is one JSON document -- a
        # `pla scan --format json | jq` pipeline sees a single object and nothing
        # else. The slate file is still written identically (behavior 10).
        # --top caps only the goals array; NO note/trailer, so the jq pipe stays
        # a pure single {workspace_root, goals} object even when capped.
        print(json.dumps(_scan_json_payload(slate, decisions, top=args.top), indent=2))
        _write_slate(slate, out)
        return 0
    if args.format == "csv":
        # A pure RFC-4180 data stream (json-style purity): NO `slate written:`
        # trailer and NO `... showing top N of M` truncation note, so the ENTIRE
        # stdout is a single valid CSV document that `pandas.read_csv` / a
        # spreadsheet consumes directly. WHY `sys.stdout.write` with NO trailing
        # newline (not `print`): the csv module already terminates every row
        # (incl. the last) with `\r\n`, so `print` would append a spurious blank
        # row that `csv.reader` might surface. `--top` caps the emitted rows while
        # `_write_slate` still persists the COMPLETE slate (behaviors 5, 6).
        sys.stdout.write(_render_csv(slate, decisions, top=args.top))
        _write_slate(slate, out)
        return 0
    if args.format == "html":
        # A self-contained, dependency-free HTML document (json/csv-style purity):
        # NO `slate written:` trailer and NO `... showing top N of M` note, so the
        # ENTIRE stdout is one standalone .html file a non-terminal stakeholder can
        # open in a browser or paste into a wiki/PR. `print` appends exactly one
        # trailing newline after `</html>` (behavior 2 permits it) so the redirected
        # file is well-formed. `--top` caps the shown rows while `_write_slate` still
        # persists the COMPLETE slate (behaviors 6, 8).
        print(_render_html(slate, decisions, top=args.top))
        _write_slate(slate, out)
        return 0
    # table (default) and markdown share the human trailer; only the renderer
    # differs. The table branch is the original code path unchanged (behaviors 1-2).
    render = _render_markdown if args.format == "markdown" else _render_table
    print(render(slate, decisions, top=args.top))
    # `_write_slate` persists the FULL slate regardless of --top (the load-bearing
    # invariant: stdout is a view, the file is the complete record).
    _write_slate(slate, out)
    # Human truncation note (table + markdown only) -- printed ONLY when the cap
    # actually hides goals (N < M), on its own line AFTER the render and BEFORE the
    # trailer. A cap that hides nothing (top None, or top >= M) prints no note, so
    # such an invocation stays byte-identical to bare `scan`.
    if args.top is not None and args.top < len(slate.goals):
        print(f"... showing top {args.top} of {len(slate.goals)}")
    print(f"\nslate written: {out}")
    return 0


def _cmd_dispatch(args: argparse.Namespace) -> int:
    """dispatch: re-gate a saved goal, then run it if the gate (and --yes) allow.

    Re-gating on dispatch (not trusting the slate's earlier decision) keeps the
    autonomy contract authoritative even if the slate file was hand-edited.

    ``--json`` makes the APPROVAL-GATED execution path scriptable. That matters more
    here than on any other verb: the autonomy contract makes human approval MANDATORY
    for a sensitive goal, so ``dispatch`` is the path an orchestrator must use for
    exactly the goals a human just approved -- and until now its result could only be
    scraped out of prose or guessed at by re-globbing ``run-*``. The published document
    is the same one :func:`_dispatched_json_payload` gives ``run --json``, so the two
    verbs report one fact set. Every refusal above keeps its exit code AND its empty
    stdout, because ``--json`` is only ever emitted after the gate has allowed the goal.

    ``--dry-run`` is the confirm-before-you-act twin of that path: it re-gates the goal
    and reports what a real dispatch WOULD do, then returns 0 before any client, run
    directory or loop iteration exists. It is mutually exclusive with ``--json`` -- refused
    first, exit 2 -- because a preview has no run to fill that document's nine
    guaranteed keys; :func:`build_parser` records why that refusal lives here rather
    than in an argparse exclusive group.

    ``--title`` selects the goal by its normalized title instead of the per-scan random
    ``--goal-id``, because the title is the identity every other verb (``diff``,
    ``trend``, ``runs --goal``, ``--skip-done``, ``--decline``) already keys on. The match
    is EXACT after :func:`_normalize_title` and never fuzzy: this is the approval path, so
    approving by name must never become approving by guess. Exactly one selector is
    enforced here, not by an argparse group, for the same reason as ``--dry-run``/``--json``.

    ``--slate`` is optional and defaults to ``<state_dir>/slate.json`` through the same
    ``_settings`` fold ``explain`` uses, because the approval a human types is the one
    step of scan -> approve -> act that still made them paste a path. It resolves only
    AFTER the two argv-shape checks, so a malformed invocation is never reported as a
    missing file. A defaulted path is echoed on stderr (``dispatching from slate:``) once
    it is known to exist, so the human sees which slate the act came from; an explicit
    ``--slate`` is echoed by nobody, since the operator just typed it.
    """
    # Exactly one output mode. Refused FIRST -- before the slate is even looked for --
    # because this is a fault in the ARGV SHAPE rather than in the request: it is
    # decidable without touching the disk, and a wrong invocation must never be reported
    # as though the operator's paths were the problem. Keeps stdout EMPTY, which is the
    # property every `--json` consumer of this verb already relies on.
    if args.dry_run and args.json:
        print("error: --dry-run cannot be combined with --json", file=sys.stderr)
        return 2
    # Exactly one goal selector -- also an ARGV-SHAPE fault, so it is refused before
    # any filesystem probe, for the same reason as the output-mode check above.
    if (args.goal_id is None) == (args.title is None):
        print("error: dispatch needs exactly one of --goal-id or --title", file=sys.stderr)
        return 2

    resolved = _resolve_slate_arg(
        Path(args.slate) if args.slate else _settings(args).state_dir / _SLATE_NAME,
        explicit=bool(args.slate),
    )
    if resolved is None:
        return 2
    slate_path = resolved
    if not args.slate:
        print(f"dispatching from slate: {slate_path}", file=sys.stderr)

    slate = _load_slate(slate_path)
    workspace_root = Path(slate.workspace_root) if slate.workspace_root else Path(".")
    settings = _settings(args, workspace_root=workspace_root)

    # Fail-fast state-dir guard: dispatch writes the run directory under
    # state_dir, so an existing non-directory state_dir fails late at run-write.
    # Placed AFTER the slate load + settings (so slate-not-found still wins) but
    # BEFORE the goal lookup / gate / client (so a bad state-dir wins over a
    # bogus goal-id) -- keeping both single-fault exit-2 contracts intact.
    msg = _state_dir_guard(settings.state_dir)
    if msg is not None:
        print(f"error: {msg}", file=sys.stderr)
        return 2

    if args.title is not None:
        goal = _index_by_title(slate).get(_normalize_title(args.title))
        if goal is None:
            print(f"error: goal title {args.title!r} not found in slate", file=sys.stderr)
            return 2
    else:
        goal = slate.get(args.goal_id)
        if goal is None:
            print(f"error: goal id {args.goal_id!r} not found in slate", file=sys.stderr)
            return 2

    decision = gate(goal, settings)
    if decision.decision == AutonomyDecision.BLOCKED:
        print(
            f"refusing to dispatch {goal.title!r}: {decision.reason} (BLOCKED)",
            file=sys.stderr,
        )
        return 3
    if decision.decision == AutonomyDecision.NEEDS_APPROVAL and not args.yes:
        print(
            f"{goal.title!r} needs approval ({decision.reason}); "
            "re-run with --yes to dispatch.",
            file=sys.stderr,
        )
        return 4

    # The preview's POSITION is the whole feature, and it is bounded on both sides.
    # BELOW the gate: a refusal still outranks it, so BLOCKED is still exit 3 and an
    # unconfirmed goal still exit 4 -- previewing must never be a way to look past a
    # decision the autonomy contract already made. ABOVE ``create_client``: it answers
    # with NO provider configured and builds no client, no run dir and no loop
    # iteration, which makes it the first GATED-EXECUTION invocation that is useful on
    # a machine with no model at all. That is also why the single ``create_client``
    # call stays here on the real path rather than being hoisted: README's "which
    # verbs need a provider" partition is derived by an ast sweep for a
    # ``create_client`` CALL inside each ``_cmd_*`` handler, and ``dispatch`` still
    # needs one for the dispatch it actually performs.
    if args.dry_run:
        print(
            _render_dispatch_preview(
                goal, decision, workspace_root, settings, slate_path, slate
            )
        )
        return 0

    client = create_client(settings)
    # The gate has already allowed this goal, so the ONLY remaining output is the
    # finished run: ONE execution, then the ending `resume` shares. No
    # `redirect_stdout` is needed (unlike `run --json`, which prints a slate table
    # mid-body): every earlier return in this handler already writes to stderr,
    # which is what keeps stdout EMPTY on exits 2, 3 and 4.
    dispatched = _execute_goal(goal, workspace_root, settings, client)
    return _report_dispatched(goal, dispatched, as_json=args.json)


def _cmd_run(args: argparse.Namespace) -> int:
    """run: scan, then auto-dispatch ONLY the single top AUTO_DISPATCH goal.

    Approval-gated goals are listed for the user with a ready-to-paste dispatch
    command but are NEVER auto-run -- that is the whole point of the L2 gate. The
    auto-approved goals this verb did not get to are listed the same way (see
    :func:`_render_deferred_dispatches`), so every goal in the gated slate is
    accounted for in one report: dispatched, deferred, or awaiting approval.

    ``--json`` makes the sole autonomous verb SCRIPTABLE without changing anything it
    DOES: the identical scan/gate/write/dispatch runs, and its result is published as
    one JSON object instead of having to be re-globbed out of the state dir. WHY the
    whole body runs inside ``redirect_stdout(sys.stderr)`` rather than guarding a dozen
    print sites: the human progress must survive VERBATIM (someone watching a
    ``--json`` run still wants the ranked table, the needs-approval list and the run
    summary) while stdout stays a SINGLE parseable document. Redirecting once means no
    print site is deleted, no wording changes, and no print site added later can leak
    into the JSON stream. The object goes to ``result_stream`` -- the stdout captured
    BEFORE the redirect -- so a fault emits nothing at all and stdout is left EMPTY
    rather than holding a half-formed document a consumer might try to parse.

    WHY the body stays inline here instead of being hoisted into a shared helper: the
    README's "which verbs need a provider" claim is DERIVED by an ast sweep for
    ``create_client`` inside each ``_cmd_*`` handler (tests/test_iter116_behavior.py),
    so moving that call into a helper would silently reclassify ``run`` as LLM-free.
    """
    # The real stdout, captured before the redirect below: under --json the human
    # text goes to stderr, but the result object must still reach the stream the
    # caller is piping. Holding the object is what lets each `return` stay one
    # expression instead of having to unwind the redirect first.
    result_stream: TextIO = sys.stdout
    with contextlib.ExitStack() as stack:
        if args.json:
            stack.enter_context(contextlib.redirect_stdout(sys.stderr))
        if (workspace := _checked_workspace(args.workspace)) is None:  # front door, in-stack
            return 2
        settings = _settings(args, workspace_root=workspace)
        # Same fail-fast OUTPUT guard as scan: run writes the slate AND the run
        # directory under state_dir, so an existing non-directory state_dir would
        # spend the LLM budget then leak a raw errno at the first write. Reject
        # before create_client so nothing expensive runs on a doomed target.
        msg = _state_dir_guard(settings.state_dir)
        if msg is not None:
            print(f"error: {msg}", file=sys.stderr)
            return 2
        # --snapshot is a SECOND file target, so it gets the same structural pre-check
        # _cmd_scan runs on its own, for the same reason: an unusable path must not be
        # discovered AFTER the collect + synthesize + dispatch pipeline already spent the
        # LLM budget and printed a success-looking table. Guarded here -- before the
        # client exists and before any collector runs -- so a bad --snapshot writes
        # neither a snapshot nor a slate nor a run dir. Blame is parameterized (`flag=`)
        # so the message names --snapshot; the pre-existing messages are unchanged.
        # NAMED snapshot_out, never `snapshot`: the WorkspaceSnapshot binds that name
        # below, and shadowing it here would pass the wrong object to the writer.
        snapshot_out = Path(args.snapshot) if args.snapshot else None
        if snapshot_out is not None:
            msg = _out_target_guard(snapshot_out, flag="--snapshot")
            if msg is not None:
                print(f"error: {msg}", file=sys.stderr)
                return 2
        # Read HERE -- beside the two guards above and BEFORE both create_client and
        # _collect -- because a baseline that cannot be loaded is a USAGE error, not a
        # runtime one: nothing may be collected, no client may be built, stdout must stay
        # EMPTY, and no run dir, slate or snapshot may be written. Fail-CLOSED for the
        # same reason _load_signal_baseline is (see that docstring): degrading a typo'd
        # path to "suppress nothing" would let it buy a real, unattended dispatch chosen
        # from a slate computed against a baseline that never loaded -- the one direction
        # this verb must never be wrong in. Loaded ONCE into a set of identity tuples.
        #
        # The EXISTING loader, on its default label, so every message reads "baseline
        # file ..." exactly as the shipped `signals --baseline` does; there is no second
        # loader and no second identity function to drift.
        baseline: set[tuple[object, ...]] | None = None
        baseline_path = args.baseline
        if baseline_path is not None:
            try:
                baseline = _load_signal_baseline(Path(baseline_path))
            except ValueError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
        # --decline is read at the same fail-fast point and for the same reason: an
        # unloadable file is a usage error, so nothing is collected or written.
        declined: frozenset[str] = frozenset()
        if args.decline is not None:
            try:
                declined = _load_declined_titles(Path(args.decline))
            except ValueError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
        client = create_client(settings)

        # --collector is a repeatable allowlist (argparse action="append" -> a list or
        # None). Folded into _collect's EXISTING `only` parameter with the SAME
        # expression _cmd_scan uses, so the two verbs cannot drift and there is no new
        # helper and no second call site: a non-empty list restricts perception to those
        # collectors; absent (None or []) => None => every collector, keeping a bare
        # `run` byte-identical to before this flag existed. set() also folds a repeated
        # name, so --collector todos --collector todos means what naming it once means.
        only = set(args.collector) if args.collector else None
        snapshot = _collect(workspace, only=only)
        # Say out loud that perception was narrowed, from ONE site placed HERE -- below
        # the collect it describes and ABOVE the snapshot write -- so --dry-run and
        # --snapshot inherit the line by construction rather than by two print sites
        # staying in sync (the dry-run return is far below, and the snapshot write is
        # the next statement). WHY `run` announces the narrowing when `scan` does not:
        # `run` is the verb that ACTS, so what it was allowed to see is a safety fact,
        # not a display preference, and this line is the only channel that reports it.
        # Sorted names and counts read off the LIVE registry make the line deterministic
        # regardless of the order the flags were passed or how often one was repeated.
        # Plain print (not stderr): under --json the whole body is already redirected,
        # so the line joins the human progress on stderr and the JSON payload's key set
        # is untouched; without --json it belongs on stdout with the rest of the report.
        if only:
            print(
                f"perception narrowed to {len(only)} of {len(all_collectors())} "
                f"collectors: {', '.join(sorted(only))}"
            )
        # The LOCATION filter, applied HERE -- ABOVE every consumer of the snapshot, so
        # the --snapshot document, the synthesis prompt and the --dry-run report all
        # inherit it by construction. Why it filters after collect: see _exclude_paths.
        #
        # The announce stays at the call site because its count is a difference ACROSS
        # the helper call (`before - len(snapshot.signals)`), so it can never disagree
        # with what was actually dropped. Placed BELOW the --collector line so a
        # narrowing reads collector-then-location, and as a SEPARATE `if` so a
        # --collector-only invocation's stdout stays byte-identical. `run` is the verb
        # that ACTS, so what it was allowed to see is a safety fact; under --json the
        # body is already redirected to stderr, leaving the payload's key set untouched.
        # sorted(set(...)) makes the line independent of glob order and repetition.
        if args.exclude_path:
            globs = sorted(set(args.exclude_path))
            before = len(snapshot.signals)
            snapshot = _exclude_paths(snapshot, args.exclude_path)
            print(
                f"perception excluded {before - len(snapshot.signals)} of {before} "
                f"signals by path: {', '.join(globs)}"
            )
        # The INSTANCE filter, applied HERE -- below the two narrowings it composes with
        # and ABOVE every consumer of the snapshot -- so the --snapshot audit document,
        # the synthesis prompt and the --dry-run report all inherit it by construction
        # rather than by three call sites staying in sync. Placed LAST of the three so a
        # narrowing always reads source, then location, then instance, and as a SEPARATE
        # `if` so a --collector-only or path-only invocation's stdout stays byte-identical.
        #
        # `is not None`, deliberately NOT truthiness -- and this is the one place the
        # trio's conventions diverge on purpose. An EMPTY set is a real answer here: a
        # user-supplied document whose 'signals' array is [] says "nothing is known yet",
        # and reporting "suppressed 0 of M" is what proves the file was read at all. The
        # sibling filters may use truthiness because an empty append-list is
        # indistinguishable from an absent flag; a loaded-but-empty baseline is not.
        #
        # _signal_identity over _SIGNAL_IDENTITY_KEYS is the SAME identity the loader
        # keyed the set with, so membership cannot be computed two ways, and it is why
        # every collector still RUNS: a signal's identity does not exist until its
        # collector has produced it, which also makes this a plain AND with the filters
        # above rather than something that changes their meaning.
        # model_copy(update=...) rather than a fresh WorkspaceSnapshot(...) so `root` and
        # the `collected_at` stamp survive verbatim, and the comprehension preserves
        # collector order, leaving the survivors a SUBSEQUENCE of an unfiltered run's.
        #
        # The rebuild and its announce live in ONE block for the reason the location
        # filter's comment gives: the count is a difference across the rebuild, so
        # splitting them would re-derive a number that can then disagree with what was
        # actually dropped. The path printed is the string the OPERATOR typed, not a
        # resolved Path, so the line names the argument they can go fix. Plain print, so
        # under --json the already-redirected body puts it on stderr with the rest of the
        # human progress and the JSON payload's key set is untouched.
        if baseline is not None:
            before = len(snapshot.signals)
            kept = [s for s in snapshot.signals if _signal_identity(s) not in baseline]
            snapshot = snapshot.model_copy(update={"signals": kept})
            print(
                f"perception suppressed {before - len(kept)} of {before} signals "
                f"by baseline: {baseline_path}"
            )
        # Written ONCE, here: after the collect that produced it and BEFORE synthesis.
        # That position is load-bearing twice, exactly as in _cmd_scan -- the perception
        # record survives a synthesis failure (the run that fails is the one whose
        # evidence is worth having), and --dry-run gets it by construction, since the
        # dry-run return sits far below. No stdout, so --json's key set is untouched.
        if snapshot_out is not None:
            _write_snapshot_document(snapshot, snapshot_out)
        slate = GoalSynthesizer(client, settings).synthesize(snapshot)
        decisions = gate_slate(slate, settings)

        print(_render_table(slate, decisions))
        slate_path = settings.state_dir / _SLATE_NAME
        _write_slate(slate, slate_path)
        # The paste-ready spelling for the two command blocks below, held in a
        # SEPARATE local on purpose: `slate_path` itself still carries the caller's
        # spelling into `_run_json_payload`, whose `slate_path` key is a published
        # document. See `_pasteable_slate_arg`. The state-dir suffix rides on the same
        # token so every hint below names the registry this run wrote to.
        slate_arg = _pasteable_slate_arg(slate_path) + _pasteable_state_dir_flag(settings)

        ranked = slate.ranked()
        top: CandidateGoal | None = None
        # The auto-approved goals BEYOND the top one. Collected in `ranked()` order by
        # the SAME single pass that picks `top`, so the report and the dispatch cannot
        # disagree about which goal ran. The pre-change `elif` swallowed these silently:
        # an AUTO_DISPATCH goal with `top` already set matched neither branch.
        deferred: list[CandidateGoal] = []
        needs_approval: list[CandidateGoal] = []
        # --skip-done: normalized title -> the `done` run that already finished it. Read
        # only when the flag is set, so a flagless run touches no run dir. Empty dict when
        # off, which makes the guard below a no-op and keeps the default path identical.
        done_runs = _done_runs_by_title(settings.state_dir) if args.skip_done else {}
        # How many AUTO goals the guard below skipped. Counted in the same pass so the
        # nothing-to-run tail can say WHY nothing ran: "no auto-dispatchable goal" is
        # false when there was one and it was skipped as already done.
        skipped = 0
        # How many of `skipped` were --decline hits: it alone selects the third tail.
        declined_hits = 0
        for goal, decision in zip(ranked, decisions):
            if decision.decision == AutonomyDecision.AUTO_DISPATCH:
                # A declined or finished goal is neither the top pick nor deferred:
                # listing it as "not reached yet" would be false. Printed here, ABOVE the
                # needs-approval block, for the ordering reason the deferred block's
                # comment gives; under --json it lands on stderr. The decline is checked
                # FIRST so a goal both declined and done is reported (and counted) once,
                # under the user's explicit choice.
                if _normalize_title(goal.title) in declined:
                    print(f"skipped (declined): {goal.title}")
                    skipped += 1
                    declined_hits += 1
                elif (prior := done_runs.get(_normalize_title(goal.title))) is not None:
                    print(f"skipped (already done): {goal.title} -> {prior}")
                    skipped += 1
                elif top is None:
                    top = goal
                else:
                    deferred.append(goal)
            elif decision.decision == AutonomyDecision.NEEDS_APPROVAL:
                needs_approval.append(goal)

        # ABOVE the needs-approval block, and that order is load-bearing: the shipped
        # `tests/test_iter62_behavior.py` extracts that block by reading from its header
        # until the dispatch / dry-run / nothing-to-run marker, so anything appended
        # AFTER it is swallowed into it and changes what those tests compare. Printing
        # first leaves the shipped block byte-identical. The position also gives
        # --dry-run the same accounting for free -- both blocks sit above the dry-run
        # return, so the preview reports what the act it previews would report -- and
        # keeps the block out of `--json` stdout, since the whole body is redirected.
        if deferred:
            print(_render_deferred_dispatches(deferred, slate_path, slate, settings))

        if needs_approval:
            print(f"\n{len(needs_approval)} goal(s) need approval and were NOT auto-run:")
            for goal in needs_approval:
                print(
                    f"  - {goal.title}\n"
                    f"      pla dispatch --slate {slate_arg} "
                    f"{_dispatch_selector(goal, slate)} --yes"
                )

        if top is None:
            # The genuine-empty wording is kept byte-identical: test_iter62/213 read the
            # needs-approval block up to it as a terminator.
            if declined_hits:
                print(
                    "\nevery auto-dispatchable goal in this slate was declined or already "
                    f"done ({skipped} skipped); nothing to run."
                )
            elif skipped:
                print(
                    "\nevery auto-dispatchable goal in this slate already has a done run "
                    f"({skipped} skipped); nothing to run."
                )
            else:
                print("\nno auto-dispatchable goal in this slate; nothing to run.")
            if args.json:
                # `deferred` is provably `[]` on this path -- the single pass above
                # appends only once `top is not None` -- but it is passed rather than
                # hardcoded so all three call sites carry the same local and no path
                # can grow its own idea of what was deferred.
                payload = _run_json_payload(
                    slate, slate_path, None, needs_approval, None, deferred
                )
                print(json.dumps(payload, indent=2), file=result_stream)
            return 0

        # --dry-run is the confirm-before-you-act preview twin of this sole
        # autonomous verb: it has already done the identical scan+gate+render+write
        # (and the needs-approval listing above), so the ONLY thing it skips is the
        # dispatch itself. Print the goal `run` WOULD auto-dispatch plus a paste-ready
        # command, then return 0 WITHOUT building a GoalLoop, a run dir, or spending a
        # loop iteration -- the core safety property this flag exists to provide.
        if args.dry_run:
            print(f"\n[dry-run] would auto-dispatch top goal: {top.title}")
            print(f"  pla dispatch --slate {slate_arg} {_dispatch_selector(top, slate)}")
            if args.json:
                # `top_goal` names the goal a real run WOULD dispatch while
                # `dispatched` stays null: the preview reports its INTENT, never a
                # run that happened.
                payload = _run_json_payload(
                    slate, slate_path, top, needs_approval, None, deferred
                )
                print(json.dumps(payload, indent=2), file=result_stream)
            return 0

        print(f"\nauto-dispatching top goal: {top.title}")
        # Drive the SAME execution `dispatch` drives and print the SAME summary it
        # prints, so the reported facts and the printed ones cannot diverge.
        dispatched = _execute_goal(top, workspace, settings, client)
        state, run_dir, tools = dispatched
        print(_render_run_summary(top, state, run_dir, tools))
        if args.json:
            payload = _run_json_payload(
                slate, slate_path, top, needs_approval, dispatched, deferred
            )
            print(json.dumps(payload, indent=2), file=result_stream)
        # DONE and BUDGET_EXHAUSTED are both valid loop terminations, not CLI faults.
        return 0


def _cmd_resume(args: argparse.Namespace) -> int:
    """resume: load a checkpoint and continue its GoalLoop to termination.

    ``--json`` publishes the finished run as the SAME nine-key document
    ``dispatch --json`` publishes, so the one verb a supervising script re-invokes
    after a failure reports its result machine-readably instead of in English.

    The L1 budget it runs under is the PRODUCING run's, read from ``meta.json``:
    precedence is ``PLA_MAX_*`` env > the recorded value > the built-in 8/24
    default. This verb declares no budget flags, so before that record existed one
    ``resume`` could carry a run several iterations past the bound its ``run``
    invocation set. When that bound is ALREADY spent the loop re-runs its
    termination check and stops at once, so the verb reports the dead end on
    stderr (see :func:`_render_spent_budget_notes`) instead of exiting ``0`` in
    silence with nothing advanced.

    A checkpoint already at ``done`` is a no-op (0 LLM calls, no client, the
    checkpoint left byte-identical) because a supervising script re-invokes this
    verb blindly and ``GoalLoop`` would otherwise re-open a finished goal, re-spend
    its budget and re-run its ACT tools.
    """
    run_dir = _resolve_run_id(args, Path(args.run_dir))
    msg = _run_dir_guard(run_dir)
    if msg is not None:
        print(f"error: {msg}", file=sys.stderr)
        return 2
    checkpoint = Checkpoint(run_dir / _CHECKPOINT_NAME)
    state = checkpoint.load()
    if state is None:
        print(f"error: no checkpoint found in {run_dir}", file=sys.stderr)
        return 2

    # Metadata is read BEFORE the settings fold because it now CARRIES a setting:
    # the producing run's L1 budget. A corrupt file therefore fails the verb at the
    # same exit 1 it already failed at, one step earlier.
    meta = _read_meta(run_dir)
    _apply_recorded_budget(args, run_dir, meta)
    settings = _settings(args)
    workspace_root = Path(meta.get("workspace_root", "."))
    # Derived from the RESOLVED run dir, never from the checkpoint's recorded
    # `artifacts_dir`: that string is stored as typed (`st/run-<id>/artifacts` for a
    # relative --state-dir), so a resume from another cwd wrote a stray tree there.
    artifacts_dir = run_dir / _ARTIFACTS_NAME
    # A recorded workspace that is no longer a directory (a legacy relative path
    # resumed from another cwd, a moved or deleted tree) is refused on the
    # CONTINUING path only, and before `create_client`, so no provider config is
    # needed to learn it: ToolRegistry would otherwise fall back to the artifacts
    # dir and report a green run over the wrong tree. A `done` run needs no
    # workspace, and an absent key keeps today's "." default.
    if (
        state.status is not RunStatus.DONE
        and "workspace_root" in meta
        and not workspace_root.is_dir()
    ):
        # The value VERBATIM, not `str(Path(...))`, which would normalise it.
        recorded = meta["workspace_root"]
        print(f"error: recorded workspace not found: {recorded}", file=sys.stderr)
        return 2

    tools = ToolRegistry(workspace_root=workspace_root, artifacts_dir=artifacts_dir)
    # Report what the run HOLDS, not just what this process writes: `runs` counts
    # the same files on disk, and the two machine surfaces must agree.
    tools.adopt_existing_artifacts()
    if state.status is RunStatus.DONE:
        # A finished run is terminal, so there is nothing to continue: skip the
        # spent-budget notes (no dead end to explain) and `create_client` (so no
        # provider config is needed to do nothing), and report the loaded state.
        print("note: run already done; nothing to resume", file=sys.stderr)
        final = state
    else:
        # Diagnose a spent budget AFTER the fold that decides it and BEFORE the
        # client exists, so the operator learns why nothing will happen even when
        # reaching the model would itself fail (an unraisable bound and a missing
        # provider are the two halves of the same dead end, and a `create_client`
        # error would hide the first). It stays BELOW the missing-checkpoint
        # return: that refusal owns exit 2 with an empty stdout, and a note about a
        # run that does not exist would be noise.
        for line in _render_spent_budget_notes(state, settings):
            print(line, file=sys.stderr)
        client = create_client(settings)
        loop = GoalLoop(client, settings, tools, checkpoint)
        final = loop.run(state.goal, resume=state)

    # The SAME ending `dispatch` uses, so the recovery verb cannot grow a second
    # dialect of the dispatched report: with or without `--json` its stdout/stderr
    # split equals `dispatch`'s by construction, not by two copies kept in step.
    # This handler's early returns (the missing checkpoint and the missing
    # recorded workspace above) write to stderr, which keeps stdout EMPTY on exit 2.
    # The already-`done` no-op is NOT a return: it falls through to here so its
    # report comes from the same ending as a resumed run's.
    return _report_dispatched(state.goal, (final, run_dir, tools), as_json=args.json)


def _prune_runs(state_dir: Path, args: argparse.Namespace) -> int:
    """runs --prune: report, and with ``--yes`` delete, the selected run dirs.

    Split out of ``_cmd_runs`` so the shipped listing path stays byte-identical:
    the listing never evaluates a prune branch, and this function is unreachable
    without a literal ``--prune``.

    Always exits 0. Nothing here is a fault: an absent state dir, a filter that
    matches no run, and a refused symlink are all legitimate answers, and the
    verb introduces no new exit code.
    """
    selected, refused = _select_prunable(state_dir, args.status, args.goal, args.older_than)
    # A refusal is a stderr TRAILER-style warning (the `signals --timings`
    # convention): it must survive --json, because suppressing "I declined to
    # touch this" in machine mode is exactly when a human would want to see it,
    # and stdout purity is preserved by writing to stderr rather than by staying
    # silent. The name is also echoed in the JSON object's `refused` list.
    for name in refused:
        shown = _printable(name, fold_tab=True)
        print(f"refused: {shown} is a symlink, not a run dir", file=sys.stderr)
    names = [d.name for d in selected]
    dry_run = not args.yes
    if not dry_run:
        # Delete BEFORE reporting so the "pruned N" header is a statement of fact,
        # never a prediction. Each argument is a path `_select_prunable` produced.
        for run_dir in selected:
            shutil.rmtree(run_dir)
    if args.json:
        # The ENTIRE stdout must parse as ONE JSON object; no prose, in either
        # mode (an empty selection is a legitimate object, not the human line).
        print(
            json.dumps(
                {
                    "dry_run": dry_run,
                    "status": args.status,
                    "selected": names,
                    "refused": refused,
                    "deleted": 0 if dry_run else len(names),
                },
                indent=2,
            )
        )
    else:
        print(_render_prune(names, dry_run=dry_run))
    return 0


def _cmd_runs(args: argparse.Namespace) -> int:
    """runs: list past dispatched runs under the state dir (LLM-free).

    WHY it builds no LLMClient: it is a pure, tolerant read over the run state
    dispatch/run/resume already persist, so a fresh clone can enumerate and
    inspect every past run with zero provider wiring. It also repairs resume's
    usability -- the run_id column is exactly the --run-dir value resume wants,
    so discovering a run no longer means hand-hunting an opaque path. An absent
    or empty state dir exits 0: it is a legitimate "no runs" answer, not a
    fault. An EXISTING non-directory state dir exits 2 (``_state_dir_guard``,
    the same line ``run`` prints): certifying "0 runs" for a clobbered or
    mistyped path is a wrong answer a CI reader of ``--summary --json`` would
    trust.

    Read-only EXCEPT on the one opted-in path: ``--prune --yes`` deletes the run
    dirs this same command would have listed (delegated to ``_prune_runs``).
    Without ``--prune`` no deletion code is reachable at all, so the listing
    contract every other caller depends on is unchanged.
    """
    # Refused FIRST, before the state dir is even resolved: this is a fault in the
    # ARGV SHAPE (a summary of a deletion has no meaning), decidable without
    # touching disk, and it must never reach _prune_runs -- the same idiom as
    # dispatch's `--dry-run cannot be combined with --json`. stdout stays EMPTY.
    if args.summary and args.prune:
        print("error: --summary cannot be combined with --prune", file=sys.stderr)
        return 2
    settings = _settings(args)
    # After the argv-shape refusal (so it still wins) and BEFORE --prune, so a
    # file at the state path is refused rather than "pruned" as an empty dir.
    msg = _state_dir_guard(settings.state_dir)
    if msg is not None:
        print(f"error: {msg}", file=sys.stderr)
        return 2
    if args.prune:
        return _prune_runs(settings.state_dir, args)
    # Filters (--older-than, --status ROADMAP #98, --goal) run on each dir's ONE
    # loaded checkpoint BEFORE any row is built, so a selective filter never pays
    # meta.json or the artifacts/ walk for a run it drops. A degraded "(no
    # checkpoint)" state has no age and a marker no RunStatus value matches, so
    # --older-than / --status exclude it; its goal is "", so only --goal "" keeps
    # it. The surviving rows feed the SAME ``_emit`` call, so the empty result
    # reuses the "no runs" line (human) or "[]" (--json) verbatim on stdout. That
    # line is false when the filters hid existing runs (a --goal typo would read
    # as an empty history), so the listing path then adds ONE stderr note with
    # the count -- stderr, so pinned stdout and the --json document stay intact.
    now = datetime.now(timezone.utc) if args.older_than is not None else None
    goal_lower = args.goal.casefold() if args.goal is not None else None
    rows: list[dict[str, Any]] = []
    seen = 0
    for d in _iter_run_dirs(settings.state_dir):
        seen += 1
        state = _load_run_state(d)
        if not _run_matches(
            state,
            status=args.status,
            goal_lower=goal_lower,
            older_than=args.older_than,
            now=now,
        ):
            continue
        rows.append(_run_row(d, state=state))
    if args.summary:
        # Aggregate over the SAME filtered rows the listing would print, so the
        # summary and `runs --json` agree by construction. --json -> ONE object.
        summary = _summarize_runs(rows)
        _emit(
            as_json=args.json,
            payload=lambda: summary,
            human=lambda: _render_runs_summary(summary),
        )
        return 0
    # --json is ONE array (empty -> ``[]``), the one-document rule `_emit` owns.
    _emit(as_json=args.json, payload=lambda: rows, human=lambda: _render_runs(rows))
    if not rows and seen:
        # Unfiltered, every dir yields a row, so this fires only when filters hid runs.
        print(
            f"note: {seen} run(s) under the state dir; none matched the filters",
            file=sys.stderr,
        )
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    """explain: print a full, LLM-free gate-decision audit from a saved slate.

    WHY it builds no LLMClient (like ``runs``): it is a pure read over a persisted
    slate. It re-gates each goal through the SAME ``gate(goal, settings)`` the
    ``dispatch`` verb uses -- so an ``explain`` and a subsequent ``dispatch`` can
    never disagree -- and renders the score arithmetic, the autonomy rule that
    fired, and the goal's rationale/sources/first-steps. It runs nothing and
    re-scores nothing.

    Two audit scopes, chosen by whether ``--goal-id`` was given:

    * ``--goal-id ID`` (single-goal) -- audit that ONE goal. Byte-identical to the
      pre-optional behavior: ``2`` for a missing slate file or an unknown goal id
      (returned explicitly, before any exception); ``--json`` prints ONE object.
    * ``--goal-id`` OMITTED (whole-slate) -- audit EVERY goal in ``slate.ranked()``
      order in one pass, so a script/CI can answer the slate-level safety question
      ("did ANY sensitive goal resolve AUTO_DISPATCH?") without shelling out per id.
      Human form prints the per-goal blocks (the SAME ``_render_explain`` block, no
      new rendering) joined by a single blank line, or exactly ``(no goals in
      slate)`` when empty; ``--json`` prints a JSON ARRAY of the 12-key objects
      (``[]`` when empty). Exit 0 in all cases; there is no unknown-id path (no id
      was named).

    A corrupt slate raises ``ValidationError`` (a ``ValueError``) and is mapped to
    ``1`` by the top-level ``main()`` boundary as one legible ``error:`` line, on
    both scopes. ``--json`` is applied AFTER the exit-2/exit-1 guards, so it selects
    a rendering only and leaves the exit-code contract untouched -- like
    ``runs``/``trace``/``signals``.

    ``--slate`` is optional and defaults to ``<state_dir>/slate.json`` -- the SAME
    path ``scan``/``run`` write when given no ``--out`` -- because explain is the
    natural second command after ``scan``. The default resolves through the same
    ``_settings`` fold (``--state-dir`` > ``PLA_STATE_DIR`` > built-in), and a
    missing file hits the same exit-2 guard naming the RESOLVED path, so an absent
    default reads as legibly as an absent explicit ``--slate``.
    """
    resolved = _resolve_slate_arg(
        Path(args.slate) if args.slate else _settings(args).state_dir / _SLATE_NAME,
        explicit=bool(args.slate),
    )
    if resolved is None:
        return 2
    slate_path = resolved

    slate = _load_slate(slate_path)

    if args.goal_id is None:
        # Whole-slate audit: reuse the two EXISTING pure render helpers verbatim
        # over slate.ranked() (no schema drift, no new rendering) so element/block i
        # is byte-identical to the single-goal audit for that goal's id. --json is a
        # JSON array; the human form joins the per-goal blocks with a single blank
        # line (an empty slate prints the explicit "(no goals in slate)" sentinel).
        settings = _settings(args)
        ranked = slate.ranked()
        _emit(
            as_json=args.json,
            payload=lambda: [
                _explain_json_payload(g, gate(g, settings), settings) for g in ranked
            ],
            human=lambda: (
                "\n\n".join(_render_explain(g, gate(g, settings), settings) for g in ranked)
                if ranked
                else "(no goals in slate)"
            ),
        )
        return 0

    goal = slate.get(args.goal_id)
    if goal is None:
        print(f"error: goal id {args.goal_id!r} not found in slate", file=sys.stderr)
        return 2

    settings = _settings(args)
    decision = gate(goal, settings)
    # Both guards above (exit 2 / exit 1) already ran, so --json selects a rendering
    # only and leaves the exit-code contract untouched.
    _emit(
        as_json=args.json,
        payload=lambda: _explain_json_payload(goal, decision, settings),
        human=lambda: _render_explain(goal, decision, settings),
    )
    return 0


# A trailing line anchor, e.g. the ``:5`` in ``README.md:5``. Anchored at the end
# and digits-only, so a Windows-style drive letter or a ``key: value`` summary is
# untouched.
_LINE_ANCHOR_RE = re.compile(r":\d+$")


def _strip_line_anchor(text: str) -> str:
    """Drop a trailing ``:<digits>`` line anchor from *text*.

    WHY ``verify`` cannot compare raw strings: the line-anchored collectors publish
    ``path`` WITH the line they found (``README.md:5``), while a synthesizer citing
    that file usually names the file alone. Measured on the bundled fixture pair,
    only 3 of 6 cited sources match a snapshot value exactly and the other 3 resolve
    only once this anchor is removed. So a first-clause-only matcher would report
    HALF the shipped demo as fabricated on a slate where nothing is -- and a
    verification feature fails by ACCUSING, which is the one direction it must never
    fail in. The strip is applied to BOTH sides, so it also covers the reverse case
    (a slate citing ``README.md:5`` against a snapshot carrying the bare path).
    """
    return _LINE_ANCHOR_RE.sub("", text)


def _snapshot_source_index(
    identities: set[tuple[object, ...]],
) -> tuple[frozenset[str], frozenset[str]]:
    """Build the two lookup sets ``verify`` resolves a cited source against.

    Returns ``(exact, anchorless)``: every ``path`` and ``summary`` value the
    snapshot recorded as written, and the same values with a trailing line anchor
    removed. Two sets rather than one normalized set because the two clauses of the
    resolution rule are separately observable -- an exact hit is reported as such
    and never depends on the looser pass.

    Positions come from ``_SIGNAL_IDENTITY_KEYS.index`` rather than literal offsets,
    so reordering the published six-key identity can never silently re-point this at
    the wrong column (the same structural argument ``_signal_identity`` makes for
    having exactly one extractor).
    """
    path_at = _SIGNAL_IDENTITY_KEYS.index("path")
    summary_at = _SIGNAL_IDENTITY_KEYS.index("summary")
    exact: set[str] = set()
    for identity in identities:
        for position in (path_at, summary_at):
            value = identity[position]
            # Non-str values are skipped rather than coerced: the loader deliberately
            # does not type-check, so a numeric `path` from a hand-edited document
            # must not become a matchable "0".
            if isinstance(value, str) and value:
                exact.add(value)
    return frozenset(exact), frozenset(_strip_line_anchor(value) for value in exact)


def _source_resolves(source: str, exact: frozenset[str], anchorless: frozenset[str]) -> bool:
    """Does *source* name something the snapshot actually recorded?

    Two clauses, in order: the stripped source equals a recorded ``path``/``summary``
    exactly, or the two are equal once a trailing ``:<digits>`` anchor is removed
    from either side. Matching is case-SENSITIVE because these are filesystem paths,
    and a source that is empty after ``strip()`` never resolves -- there is nothing
    to look for, and reporting it is the honest answer.
    """
    candidate = source.strip()
    if not candidate:
        return False
    if candidate in exact:
        return True
    return _strip_line_anchor(candidate) in anchorless


def _verify_slate(
    slate: GoalSlate, identities: set[tuple[object, ...]]
) -> list[tuple[CandidateGoal, list[str], list[str]]]:
    """Resolve every ranked goal's cited sources: ``(goal, resolved, unresolved)``.

    ONE pass feeding BOTH renderings, for the reason ``explain`` calls ``gate`` once:
    a human report and a ``--json`` document that disagreed about what resolved would
    make the verb useless as evidence. Order is ``slate.ranked()`` so the report reads
    in the same order as every other slate surface, and each source string is carried
    VERBATIM (never the stripped form) because the report has to quote what the slate
    actually claims.
    """
    exact, anchorless = _snapshot_source_index(identities)
    rows: list[tuple[CandidateGoal, list[str], list[str]]] = []
    for goal in slate.ranked():
        resolved: list[str] = []
        unresolved: list[str] = []
        for source in goal.sources:
            (resolved if _source_resolves(source, exact, anchorless) else unresolved).append(source)
        rows.append((goal, resolved, unresolved))
    return rows


def _render_verify(rows: list[tuple[CandidateGoal, list[str], list[str]]]) -> str:
    """Render the human report: one block per goal, then the summary trailer.

    Resolved and unresolved lines are interleaved in the goal's OWN ``sources`` order
    rather than grouped, so the block reads as an annotation of the slate instead of
    a re-ordering of it. ``UNRESOLVED`` is upper-case for the same reason the gate
    prints ``BLOCKED`` that way: the finding has to survive being skimmed.
    """
    blocks: list[str] = []
    for rank, (goal, _resolved, unresolved) in enumerate(rows, start=1):
        # Membership over a set of the UNRESOLVED strings: resolution is a pure
        # function of the string, so a goal citing the same source twice annotates
        # both occurrences identically, and the resolved branch needs no second test.
        unresolved_strings = set(unresolved)
        lines = [f"{rank}. {goal.title}"]
        for source in goal.sources:
            marker = "UNRESOLVED" if source in unresolved_strings else "resolved"
            lines.append(f"  {marker}: {source}")
        blocks.append("\n".join(lines))
    source_count = sum(len(resolved) + len(unresolved) for _, resolved, unresolved in rows)
    unresolved_count = sum(len(unresolved) for _, _, unresolved in rows)
    trailer = (
        f"verified: {len(rows)} goals, {source_count} sources, {unresolved_count} unresolved"
    )
    if not rows:
        # The shipped whole-slate `explain` phrasing, reused verbatim so an empty
        # slate reads the same on both audit verbs.
        return "(no goals in slate)\n" + trailer
    return "\n\n".join(blocks) + "\n\n" + trailer


def _verify_json_payload(
    slate_echo: str,
    snapshot_echo: str,
    rows: list[tuple[CandidateGoal, list[str], list[str]]],
) -> dict[str, object]:
    """The ``verify --json`` document: exactly five top-level keys.

    ``slate``/``snapshot`` echo the RAW argument strings, the ``diff --json``
    precedent -- a re-stringified ``Path`` would drop a leading ``./`` and the
    document has to say which files were read. The one exception is a ``--slate``
    stream DIRECTORY: the caller passes the tick it resolved to (the path on the
    ``resolved newest slate:`` line), because the directory alone stops naming the
    file once the stream grows, and an archived document must say which tick was
    verified. Each goal object carries exactly four
    keys; both source arrays are ``[]`` when empty rather than omitted, so a consumer
    never has to distinguish "absent" from "none".
    """
    return {
        "slate": slate_echo,
        "snapshot": snapshot_echo,
        "goals": [
            {
                "id": goal.id,
                "title": goal.title,
                "resolved": list(resolved),
                "unresolved": list(unresolved),
            }
            for goal, resolved, unresolved in rows
        ],
        "source_count": sum(len(resolved) + len(unresolved) for _, resolved, unresolved in rows),
        "unresolved_count": sum(len(unresolved) for _, _, unresolved in rows),
    }


def _reject_goals_less_slate(path: Path, text: str) -> None:
    """Refuse a ``--slate`` document that is a JSON object carrying no ``goals`` key.

    WHY this exists at all: ``GoalSlate`` defaults every field, so once validation has
    run, "no ``goals`` key" and "a slate of zero goals" are the SAME object. So a
    mistyped path, or ``--slate``/``--snapshot`` swapped (a ``signals --json`` snapshot
    is a goals-less object), printed a clean result and exited ``0``: ``verify
    --fail-on-unresolved`` -- a graded step of ``make check`` and of
    ``.github/workflows/ci.yml`` -- certified ``verified: 0 goals, 0 sources, 0
    unresolved`` on a document it never checked. A gate that cannot fail is worse than
    no gate, because it is quoted as evidence. The snapshot half of the same invocation
    already fails closed on exactly this mistake (``snapshot file has no 'signals'
    array``), so this makes the two arguments of one verb equally honest.

    WHY it lives in the loader (``_load_slate``) and not in one verb: the argument
    above is about what validation ERASES, not about ``verify``, so every loader caller
    had the same hole -- ``explain``, the audit verb, reported ``(no goals in slate)``,
    ``diff`` printed ``(no differences)``, ``trend --dir`` counted the tick, and
    ``dispatch`` blamed the goal id -- each at a success or not-found code. Checking
    once, on the bytes the loader already read, gives all five verbs one code path and
    one message; ``verify``'s own pre-check call (foundry iter 298) retired for it.

    STRUCTURAL, not a count: only the PRESENCE of the key is checked, so a legitimate
    ``{"goals": []}`` slate still reports ``(no goals in slate)`` at exit ``0`` -- an
    empty slate is a real, degradable result, and row #177 pins it.

    Every OTHER slate fault is left to the validator untouched, which is why an
    unparseable ``text`` simply returns: a non-object document, an unparseable one, or a
    present-but-wrong-typed ``goals`` is ALREADY refused there in the shipped shape
    (pydantic -> one sanitized line at exit 1), and re-reporting it here would give one
    input class two messages.
    """
    try:
        document = json.loads(text)
    except json.JSONDecodeError:
        return
    if isinstance(document, dict) and "goals" not in document:
        raise ValueError(
            f"invalid slate file '{path}': no top-level 'goals' array: expected a "
            "document written by `pla scan --out FILE` (a `pla signals --json` "
            "snapshot carries 'signals', not 'goals' -- check for swapped "
            "--slate/--snapshot paths)"
        )


def _cmd_verify(args: argparse.Namespace) -> int:
    """verify: resolve each goal's cited sources against a saved scan snapshot.

    WHY it builds no LLMClient (like ``runs``/``explain``/``trace``/``diff``): it is a
    pure join of two files already on disk. ``CandidateGoal.sources`` is free text the
    synthesizer prompt asks the model to fill, and ``explain`` repeats it verbatim, so
    until now a hallucinated path read exactly like a perceived one -- the one defect
    class that attacks this product's headline auditability claim. ``scan --snapshot
    FILE`` writes the very snapshot the slate was synthesized FROM (not a second,
    later collect), so the ground truth is deterministic and this verb never re-scans.

    REPORTING-ONLY BY DEFAULT: the exit code is ``0`` even when sources are unresolved.
    Several collectors are mtime-driven, so an unresolved source can mean the snapshot
    moved on rather than that the model invented something, and a verb that cannot tell
    those apart must not fail a build over either. ``--fail-on-unresolved`` (row #214)
    lets a caller that KNOWS its pair is same-run -- ``run --snapshot`` writes exactly
    that -- opt in to the shipped gate code ``5`` instead. Opt-in, not default, keeps
    the staleness caveat above true for every existing invocation.

    Exit codes reuse the shipped ladder rather than inventing a second one: a missing
    ``--slate`` file or ANY malformed ``--snapshot`` document returns ``2`` explicitly
    on one ``error: `` line, before a single byte of stdout; a corrupt or
    schema-invalid slate -- INCLUDING a JSON object with no top-level ``goals`` key,
    which ``_load_slate`` refuses because validation cannot see it -- raises a
    ``ValueError`` that the ``main()`` boundary maps to ``1``. ``--json`` is applied
    after every guard, so it selects a rendering only.
    """
    resolved = _resolve_slate_arg(Path(args.slate), explicit=True)
    if resolved is None:
        return 2
    slate_path = resolved
    # The resolver only substitutes a path for a stream DIRECTORY; a FILE argument
    # comes back equal to what was typed, so it keeps its raw echo (leading `./`
    # included). Comparing paths, not re-stat()ing the argument, cannot disagree with
    # the choice the resolver already made.
    slate_echo = args.slate if resolved == Path(args.slate) else str(resolved)
    # The snapshot is validated through the SAME `_load_signal_baseline` ladder
    # `signals --baseline` uses, with `label="snapshot"` naming the flag the operator
    # typed. That is not just less code: it structurally guarantees one
    # `scan --snapshot` document is accepted identically by both consumers, which a
    # second hand-written validator could only promise.
    try:
        identities = _load_signal_baseline(Path(args.snapshot), label="snapshot")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    # AFTER the snapshot ladder on purpose: a caller who got BOTH paths wrong is told
    # about the snapshot first (exit 2), so no shipped snapshot-guard case changes shape.
    slate = _load_slate(slate_path)
    rows = _verify_slate(slate, identities)
    # No truncation note in --json: both guards above already ran.
    _emit(
        as_json=args.json,
        payload=lambda: _verify_json_payload(slate_echo, args.snapshot, rows),
        human=lambda: _render_verify(rows),
    )
    # THE GATE, LAST AND AFTER STDOUT ON PURPOSE. Every earlier return -- both exit-2
    # refusals -- has already fired, so this branch can only ever re-colour the
    # SUCCESSFUL `0`: a refusal keeps its own code and prints no `gate: ` line, without
    # a second code path saying so. Placing it after the report means the gate colours
    # the exit status without suppressing or reshaping one byte of output, which is
    # what keeps `--json` exactly one parseable object.
    if args.fail_on_unresolved:
        # Re-derived from the SAME `rows` the renderer just consumed, never from the
        # JSON payload, so the count on stderr cannot disagree with the report on
        # stdout -- the house convention the sibling `--fail-over` gate follows.
        unresolved_count = sum(len(unresolved) for _, _, unresolved in rows)
        if unresolved_count:
            # STDERR, exactly one line, NO `error: ` prefix -- a finding is not a fault
            # in the tool, the same distinction `gate: fail-over tripped -- count=N
            # budget=N` draws. One `key=value` pair mirrors that idiom and sidesteps a
            # singular/plural branch, which would be a second code path for grammar.
            print(
                f"gate: fail-on-unresolved tripped -- unresolved={unresolved_count}",
                file=sys.stderr,
            )
            return 5
    return 0


def _cmd_trace(args: argparse.Namespace) -> int:
    """trace: render ONE run's persisted PLAN->ACT->CHECK transcript (read-only).

    WHY it builds no LLMClient (like ``runs``/``explain``): the transcript is a
    pure read of the ``RunState`` the loop already checkpointed after every step,
    so a fresh clone can audit exactly what a finished run *did* with zero
    provider wiring -- completing the run-lifecycle triad runs (find) -> trace
    (inspect) -> resume (continue). Exit codes mirror ``resume``'s
    missing-checkpoint contract and the shared ``main()`` error boundary: a run
    dir with no ``checkpoint.json`` (or a dir that does not exist) loads to
    ``None`` and returns ``2`` explicitly before any exception; a checkpoint that
    exists but fails ``RunState`` validation raises a ``ValueError``
    (``ValidationError`` / ``JSONDecodeError``) that the ``main()`` boundary maps
    to a single legible ``error:`` line at exit ``1`` -- no bespoke swallow, no
    traceback. Human form truncates long output for legibility; ``--json`` emits
    every step's full, untruncated output as a parseable array.

    ``--run-dir`` omitted traces the newest run under the resolved state dir
    (:func:`_newest_run_dir`), because "what did that run just do?" is the question
    right after ``run``/``dispatch`` and the ``run-<id>`` path is one the user never
    typed. The chosen dir is named on stderr, escaped via ``_printable`` with TAB
    folded (its name may be workspace-authored); a state dir that is a file, or one
    with no readable checkpoint, exits ``2`` on one ``error:`` line.
    """
    if args.run_dir is None:
        state_dir = _settings(args).state_dir
        msg = _state_dir_guard(state_dir)
        if msg is not None:
            print(f"error: {msg}", file=sys.stderr)
            return 2
        newest = _newest_run_dir(state_dir)
        if newest is None:
            print(f"error: no runs with a checkpoint under {state_dir}", file=sys.stderr)
            return 2
        # stderr, so the --json stdout stays one parseable document.
        shown = _printable(str(newest), fold_tab=True)
        print(f"tracing newest run: {shown}", file=sys.stderr)
        run_dir = newest
    else:
        run_dir = _resolve_run_id(args, Path(args.run_dir))
        msg = _run_dir_guard(run_dir)
        if msg is not None:
            print(f"error: {msg}", file=sys.stderr)
            return 2
    state = Checkpoint(run_dir / _CHECKPOINT_NAME).load()
    if state is None:
        print(f"error: no checkpoint found in {run_dir}", file=sys.stderr)
        return 2
    # --json selects a rendering only: both guards above already decided the exit code.
    _emit(
        as_json=args.json,
        payload=lambda: _trace_json_payload(state),
        human=lambda: _render_trace(state, run_dir),
    )
    return 0


def _cmd_signals(args: argparse.Namespace) -> int:
    """signals: print the raw ContextSignals the collectors perceive (read-only).

    WHY it builds no LLMClient (like ``runs``/``explain``/``trace``): it stops at
    the FIRST pipeline stage -- ``_collect`` alone -- and never synthesizes, so a
    developer can see exactly what the scout perceives for a workspace with zero
    provider wiring and without paying for an LLM call, completing the
    transparency arc signals (what it sees) -> scan (what it proposes) -> explain
    (why it gated) -> trace (what it did). It reuses the shared
    :func:`_checked_workspace` front door, so a missing/non-dir path fails fast with
    ``error: workspace not found: <path>`` + exit 2 BEFORE any collection, never
    degrading to an empty inspector. ``--json`` swaps the
    grouped human view for one machine-parseable object; ``--kind`` narrows to one
    collector-defined kind, validated at PARSE time against the live
    ``SIGNAL_KINDS`` registry (an unknown kind is an argparse usage error, exit 2,
    never a silently empty listing) -- and it narrows COLLECTION as well as the
    view: the kind's emitting collector is intersected into the ``only`` allowlist
    below, so only that collector runs (fail-OPEN -- a kind with no known owner
    runs them all rather than none);
    ``--min-weight`` keeps only signals whose ``weight >= min_weight`` (an
    inclusive relevance lower bound, AND-composed with ``--kind``) -- a non-numeric
    OR non-finite (``nan``/``inf``/``-inf``) value is rejected by argparse (exit 2)
    BEFORE this handler runs, while a finite negative or ``> 1.0`` value is accepted
    and an impossibly high finite value simply empties the view (no error).
    ``--collector NAME`` is a repeatable UPSTREAM allowlist restricting WHICH
    collectors are inspected (the perception-INPUT knob, mirroring
    ``scan --collector``): its accepted values are exactly the live collector
    names, an unknown name is an argparse usage error (exit 2) BEFORE this
    handler runs, absent (the default) inspects all collectors, and it composes
    as a logical AND with ``--kind``/``--min-weight``. ``--exclude-path GLOB``
    (repeatable, OR semantics) is the first LOCATION-aware knob and the only
    SUBTRACTIVE one: it hides signals whose ``path`` matches a case-folded glob, so a
    vendored/generated/fixture tree can be dropped without re-rooting ``--workspace``
    (which would also throw away every repo-level, path-less signal). It is a
    DOWNSTREAM display filter read after ``_collect``, so ``--timings`` is untouched;
    an empty pattern is an argparse usage error (exit 2). ``--baseline FILE`` is the
    second subtractive knob and the INSTANCE-aware complement of that LOCATION-aware
    one: it hides every signal whose six published keys already appear in a document
    the user saved with ``signals --json``, which is what turns the ``--fail-on-kind``
    gate from "no findings" into "no NEW findings" on a workspace that has any. It is
    loaded ONCE below -- BEFORE ``_collect``, beside the ``--fail-on-kind``-unreachable
    guard -- and a missing or malformed document is a fail-CLOSED usage error (one
    ``error: `` line, exit 2, nothing scanned) rather than a silent "suppress nothing";
    like ``--exclude-path`` it narrows every surface AND the gate identically and leaves
    ``--timings`` alone. ``--timings`` is the one
    knob here that is not a view filter: it arms ``_collect``'s measurement sink
    and prints a per-collector cost table (name / elapsed ms / signal count, plus
    a ``TOTAL`` row, in registry order) to STDERR only, so every stdout surface
    stays byte-identical to the same command without the flag -- durations are
    non-deterministic and must never enter a stdout contract. Its rows report
    which collectors RAN, so the UPSTREAM filters narrow them (``--collector``,
    and ``--kind`` via its emitting collector) while the display-only ones
    (``--min-weight``/``--summary``/``--exclude-path``) do not, and the front-door workspace guard
    above still runs FIRST, so a mistyped path exits 2 with no timing block.
    ``--fail-on-kind KIND`` (repeatable, registry-validated at PARSE time) is the
    only knob here that touches the EXIT STATUS: it returns ``5`` when the REPORTED
    signals include at least one signal of a named kind, which is what lets a
    pre-commit hook or a CI step branch on what the perception layer found -- until
    it existed, a workspace holding a committed ``.env`` and an empty directory both
    exited ``0``. It gates on the same ``_select_signals`` list the view rendered, so
    narrowing that hides a finding (``--min-weight`` above its weight, a disjoint
    ``--collector``, an ``--exclude-path`` covering its directory) also disarms the
    gate and the exit status can never contradict the listing; the report is exactly one ``gate: fail-on-kind tripped --
    <kind>=<count>`` line on STDERR (kinds ascending, matched kinds only, no
    ``error:`` prefix because a finding is not a fault), so every stdout surface
    stays byte-identical with and without the flag and ``--json`` keeps parsing as
    one object. ``--kind K`` paired with a different ``--fail-on-kind V`` is refused
    as a usage error (exit 2) before collection: that gate could never fire. Arming
    it also makes this verb FAIL CLOSED on a dead detector: SPEC 4.1 fail-open is
    right for a SCAN (one unreadable tree must not abort perception) and wrong for a
    GATE, because a collector that crashed cannot distinguish "kind K is absent" from
    "K was never looked for" -- and answering "absent" buys a permanently green build
    on exactly the machines where the detector never ran. So when a collector that
    OWNS an armed kind degraded during the scan, the exit is ``1`` (an operational
    fault, not a finding) with exactly one ``error: `` line naming that collector and
    the kind it owns, and the gate line is absent. It is checked LAST, after both
    gates above, so every already-non-zero outcome is untouched; a degraded collector
    that owns NO armed kind stays a WARNING and cannot red a build; and it reads a
    recorded VALUE rather than logging config, so it behaves identically at the
    default verbosity every CI step and hook actually uses.

    ``--fail-over N`` is the COUNT-budget sibling of that gate and the third
    ratchet: exit 5 when the number of reported signals is STRICTLY greater than
    the non-negative integer ``N``, so ``count == N`` is inside the budget. It is
    counted over the same ``_select_signals`` list, so it composes with every
    filter, and it reports exactly one ``gate: fail-over tripped -- count=<count>
    budget=<N>`` line on STDERR. It is checked AFTER the kind gate, so when both
    are armed and both would trip only the kind line prints (it names WHICH kind)
    and the status is still 5. ``--kind K --fail-over N`` is deliberately NOT
    refused, unlike the kind pair above: an unreachable KIND gate is statically
    provable, an unreachable COUNT budget is not.

    ``--from-snapshot FILE`` swaps the INPUT, not the view: the recorded document
    replaces ``_collect`` at its single call site, so every renderer and both gates
    above inherit the replay by construction, and a CI job can gate on perception
    recorded at time T instead of a live, mtime-dependent re-walk.
    """
    if (workspace := _checked_workspace(args.workspace)) is None:  # shared front door
        return 2
    from_snapshot = getattr(args, "from_snapshot", None)
    # --from-snapshot REPLACES collection, so the two knobs that act on the collectors
    # themselves would be SILENTLY INERT during a replay: an allowlist that narrows
    # nothing, a cost table that measured nothing. Refused like `scan` refuses the
    # first pair -- after the --workspace guard (whose message keeps precedence) and
    # before anything is read or printed. One loop, one message shape, so the two
    # refusals cannot drift apart; only the FIRST conflicting flag is reported. A
    # flag -> (value, reason) mapping rather than tuples, because
    # tests/test_iter314_behavior.py censuses the quoted flag-then-comma literal to
    # prove --collector has exactly one registration site.
    if from_snapshot is not None:
        conflicts: dict[str, tuple[object, str]] = {
            "--collector": (args.collector, "the allowlist would be silently inert"),
            "--timings": (getattr(args, "timings", False), "there is nothing to time"),
        }
        for flag, (value, why) in conflicts.items():
            if value:
                print(
                    f"error: --from-snapshot cannot be combined with {flag}: a replay "
                    f"runs no collector, so {why}",
                    file=sys.stderr,
                )
                return 2
    only = set(args.collector) if args.collector else None
    kind = getattr(args, "kind", None)
    # The gate vocabulary, de-duplicated and sorted so a repeated flag cannot change
    # the report line. Empty list (never None) means "no gate armed", which keeps the
    # exit path below a single expression.
    gate_kinds = sorted(set(getattr(args, "fail_on_kind", None) or ()))
    # A gate that could never fire is a usage error, not a silently dead flag: with
    # `--kind K` the view EXCLUDES every other kind by construction, so any
    # `--fail-on-kind V` where V != K would report success on a workspace that is
    # full of V. Refusing it (exit 2, one error line, BEFORE _collect -- next to the
    # --workspace guard above) is the fail-CLOSED choice; a hook author who mistypes
    # a pair like this must hear about it rather than inherit a green build forever.
    # The AGREEING pair `--kind K --fail-on-kind K` is accepted and gates normally.
    unreachable = [k for k in gate_kinds if k != kind] if kind is not None else []
    if unreachable:
        print(
            "error: --fail-on-kind "
            + ", ".join(unreachable)
            + f" can never trip under --kind {kind}: that view reports only "
            f"{kind} signals -- drop --kind or gate on {kind} instead",
            file=sys.stderr,
        )
        return 2
    # Read BEFORE _collect, beside the guard above, because a baseline that cannot be
    # loaded is a USAGE error: nothing should be scanned and stdout must stay empty.
    # Fail-CLOSED for the same reason that guard is (see _load_signal_baseline): the
    # alternative -- degrading to "suppress nothing" -- would let a typo'd path buy a
    # permanently green gate. Loaded ONCE into a set of identity tuples and threaded
    # into every surface below, so the four renderers and the gate cannot disagree
    # about what was already known. None (flag absent) suppresses nothing and skips
    # the identity computation entirely, so a bare `signals` is byte-identical to
    # before the flag existed.
    baseline: set[tuple[object, ...]] | None = None
    baseline_path = getattr(args, "baseline", None)
    if baseline_path is not None:
        try:
            baseline = _load_signal_baseline(Path(baseline_path))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    # UPSTREAM narrowing: --kind is read BEFORE collecting (it used to be read
    # after) and its emitting collector(s) are intersected into the --collector
    # allowlist, so a kind-filtered inspection now does a kind-filtered amount of
    # WORK. STDOUT is unchanged by construction: the display filter downstream is
    # simply re-applied over an already-narrow list, and it cannot lose a row
    # because `_COLLECTOR_KINDS` is a guarded bijection -- kind K is emitted by
    # exactly one collector, so no OTHER collector could have contributed a signal
    # that `--kind K` would have displayed.
    #
    # Fail-OPEN on purpose (`if owners`, not `if owners is not None`): a kind with
    # no known owner runs EVERY collector -- correct but slow -- instead of none,
    # which would be fast but wrong. Narrowing is an optimization, so its
    # degenerate case must never be able to hide a signal the user asked for.
    #
    # Intersecting (never replacing) keeps --collector authoritative, so a disjoint
    # pair like `--collector notes --kind todo` collapses to the empty allowlist:
    # zero collectors run, the listing is empty, exit stays 0. It is an honest
    # answer to a contradictory question, not a usage error.
    owners = _KIND_COLLECTORS.get(kind) if kind is not None else None
    if owners:
        only = set(owners) if only is None else only & owners
    # An empty list (not None) is what ARMS the measurement in _collect; None
    # leaves that seam on its default no-op path, so a bare `signals` runs the
    # collectors exactly as scan/run/watch do.
    timings: list[tuple[str, float, int]] | None = (
        [] if getattr(args, "timings", False) else None
    )
    # The scope is armed for THIS verb only, and it is what makes the fail-CLOSED exit
    # below possible: `_collect` swallows a broken collector by design (SPEC 4.1), so
    # without a recorded value the gate cannot tell "kind K absent" from "K's collector
    # never ran". Reading the sink AFTER the `with` block is deliberate -- leaving the
    # scope stops the recording but the list it yielded stays readable, so nothing needs
    # to happen inside the block except the scan itself. `scan`/`run`/`watch` do not arm
    # it, so their fail-open path is byte-identical.
    # Loaded AFTER --baseline, the "input after input" order `scan` uses, and before
    # anything is printed, so a malformed replay document is the same fail-closed usage
    # error (one `error: ` line, exit 2, empty stdout) a malformed baseline is.
    replayed: WorkspaceSnapshot | None = None
    if from_snapshot is not None:
        try:
            # str(workspace), not the raw argument: the fallback must read exactly
            # like the root a live `_collect` and `scan --from-snapshot` report.
            replayed = _load_replay_snapshot(
                Path(from_snapshot), fallback_root=str(workspace)
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    with record_degradations() as degraded_classes:
        # REPLACES the collect rather than merging with it (the `scan --from-snapshot`
        # rule): every renderer and both gates consume `snapshot` below, so they all
        # inherit the replay by construction. No collector runs inside the scope, so
        # nothing degrades and the fail-closed exit 1 at the end stays silent.
        if replayed is not None:
            snapshot = replayed
        else:
            snapshot = _collect(workspace, only=only, timings=timings)
    min_weight = getattr(args, "min_weight", None)
    # Read ONCE here and threaded into every surface below (never re-derived), so the
    # four renderers and the gate cannot disagree about what was excluded. DOWNSTREAM
    # by construction: it is read AFTER _collect, so no exclude pattern can change
    # which collectors ran or what --timings reports.
    exclude_paths = getattr(args, "exclude_path", None)
    if getattr(args, "summary", False):
        # AGGREGATE view: a per-kind count rollup over the SAME selected list,
        # NOT the per-signal listing. --json emits the {workspace_root, summary,
        # total} object; otherwise the human count table (kinds ascending, total
        # last). Selection (kind/min_weight/collector) is unchanged.
        _emit(
            as_json=args.json,
            payload=lambda: _signals_summary_payload(
                snapshot, kind, min_weight, exclude_paths, baseline
            ),
            human=lambda: _render_signals_summary(
                snapshot, kind, min_weight, exclude_paths, baseline
            ),
        )
    else:
        # The per-signal listing; _emit keeps its --json stdout ONE JSON object.
        _emit(
            as_json=args.json,
            payload=lambda: _signals_json_payload(
                snapshot, kind, min_weight, exclude_paths, baseline
            ),
            human=lambda: _render_signals(snapshot, kind, min_weight, exclude_paths, baseline),
        )
    if timings is not None:
        # A stderr TRAILER, printed after the stdout view so the primary output
        # leads when both streams share a terminal. Nothing above this line
        # branches on `timings`, which is how "stdout is byte-identical with and
        # without --timings" is guaranteed structurally rather than by review.
        print(_render_collector_timings(timings), file=sys.stderr)
    if gate_kinds:
        # The gate counts over the SAME selected list the view rendered (the shared
        # `_select_signals` predicate, applied to a snapshot the --collector
        # allowlist already narrowed upstream), so behavior "the exit status can
        # never disagree with the printed listing" holds structurally rather than by
        # review: a --min-weight that hides the finding also disarms the gate.
        # OR semantics across the named kinds; only kinds that ACTUALLY matched are
        # named in the line, each with its own count, kinds ascending.
        selected = _select_signals(snapshot, kind, min_weight, exclude_paths, baseline)
        tripped = {k: n for k in gate_kinds if (n := sum(1 for s in selected if s.kind == k))}
        if tripped:
            # STDERR, exactly one line, and no `error:` prefix: a tripped gate is a
            # FINDING the user asked to be told about, not a fault in the tool -- the
            # same distinction the exit-code table draws between 5 and 1. Printed
            # after the stdout view (and after any --timings block) so the primary
            # output leads when both streams share a terminal.
            detail = ", ".join(f"{k}={tripped[k]}" for k in sorted(tripped))
            print(f"gate: fail-on-kind tripped -- {detail}", file=sys.stderr)
            return 5
    fail_over = getattr(args, "fail_over", None)
    if fail_over is not None:
        # The COUNT budget, checked AFTER the kind gate above and never merged into
        # it: when both are armed and both would trip, the caller gets exactly ONE
        # line and it is the more informative one (fail-on-kind names WHICH kind),
        # which an appended block gives for free because that block has already
        # returned. Leaving it untouched is also what makes "with --fail-over absent
        # every existing invocation is unchanged" true structurally, not by review.
        #
        # Re-derives the count from the SAME shared _select_signals predicate the
        # four renderers and the kind gate each call for themselves -- the house
        # convention for keeping the surfaces in agreement. It is a pure filter over
        # an already-collected snapshot, so a second pass cannot disagree with the
        # first, and the narrowing flags (--kind/--min-weight/--collector/
        # --exclude-path/--baseline) lower the count exactly as they lower the
        # listing. STRICTLY greater than: N is the budget the caller may spend, so
        # count == N is inside it and only count == N + 1 trips.
        count = len(_select_signals(snapshot, kind, min_weight, exclude_paths, baseline))
        if count > fail_over:
            # STDERR, exactly one line, no `error:` prefix -- a finding is not a
            # fault in the tool, the same distinction the sibling gate draws. Two
            # `key=value` pairs mirror that line's `kind=count` idiom and sidestep a
            # singular/plural branch, which would be a second code path for grammar.
            print(
                f"gate: fail-over tripped -- count={count} budget={fail_over}",
                file=sys.stderr,
            )
            return 5
    # FAIL-CLOSED, and LAST on purpose: every path above returns before this line, so
    # every outcome that is already non-zero is byte-identical -- this check can only
    # ever convert a false `0` into `1`, never re-colour a real finding (a tripped kind
    # gate still reports its own line and its own 5, even when a different collector
    # degraded). It is also the only exit here that is a FAULT rather than a finding,
    # hence the `error: ` prefix and the reuse of published code 1 (operational fault):
    # the tool failed to answer the question, so no new code and no table edit is owed.
    # Silent unless the caller ARMED a gate over a kind the crashed collector owns --
    # a broken collector a stranger never gated on must stay a WARNING, or every green
    # build on a machine with, say, no `git` would turn red.
    blindspots = _armed_gate_blindspots(degraded_classes, gate_kinds)
    if blindspots:
        # ONE line, like both gate lines above, and it names the collector in the same
        # registry vocabulary the flags use. No singular/plural branch: a trailing
        # "degraded during this scan" reads correctly after one pair or several, which
        # is the same grammar-without-a-second-code-path choice the fail-over line made.
        detail = ", ".join(f"{name} (armed kind {kind})" for name, kind in blindspots)
        print(
            f"error: --fail-on-kind gate unproven -- {detail} degraded during this "
            "scan; a collector that crashed cannot distinguish absent from never "
            "looked, so this gate fails closed",
            file=sys.stderr,
        )
        return 1
    return 0


class _SlatePersistError(OSError):
    """A ``watch --out-dir`` slate write that raised ``OSError`` after a successful scan.

    WHY a private type rather than the bare ``OSError``: ``run_periodic``'s ``on_error``
    hook sees every exception a tick raises, and a scan can raise ``OSError`` too (a
    collector reading the workspace). Only the write site knows the fault is about the
    stream directory, so it tags the error here and ``_on_scan_error`` re-raises exactly
    this type instead of riding on. WHY it still SUBCLASSES ``OSError``: it then reaches
    ``main()``'s existing operational-fault boundary (``error: <msg>``, exit 1), so the
    watch adds no new exit-1 route to document. ``str()`` names the FINAL slate path,
    not the ``.tmp`` sibling the errno came from, because that is the path the user
    asked for.
    """

    def __init__(self, target: Path, cause: OSError) -> None:
        reason = cause.strerror or str(cause)
        super().__init__(f"cannot write --out-dir slate: {target}: {reason}")
        self.target = target


def _cmd_watch(args: argparse.Namespace) -> int:
    """watch: re-run the scan pipeline every --interval seconds (proactive loop).

    This is the product's namesake capability finally wired to a verb: it reuses
    ``scan``'s collect -> synthesize -> gate -> render body verbatim, on a timer,
    so a live workspace's ranked, gated slate is re-printed as its context
    changes. Two deliberate departures from ``scan``: (1) it is a LIVE monitor BY
    DEFAULT, so with ``--out-dir`` absent it writes NO slate file and prints no
    ``slate written:`` trailer -- a watch tick's output is ephemeral, not an
    artifact a later ``dispatch`` consumes; (2) the LLM client is built ONCE,
    before the loop, and reused across ticks (the provider never changes between
    scans, and rebuilding it per-tick would be pointless work for a long-lived
    watcher).

    ``--out-dir DIR`` opts INTO persistence, writing one ``DIR/slate-<NNN>.json``
    per tick (1-based index, zero-padded to 3) through the same ``_write_slate``
    seam ``scan`` uses. WHY the flag exists: ``diff`` is documented as watch's
    comparative companion, "turning a stream of point-in-time slates into a change
    feed", but a stream had no producer -- ``scan --out`` defaults to ONE fixed
    path, so repeated scans clobber a single file and the user had to hand-roll two
    invocations. The index (not a timestamp) keeps the filenames DETERMINISTIC, so
    a run into a fresh DIR always produces the same names and a test can assert
    them; a run into a DIR that already holds a stream continues after its highest
    index instead of overwriting a tick. For runs up to 999 ticks lexicographic
    order is also chronological order. The write happens AFTER the tick's table
    renders, so a tick that raised persists nothing and the index advances with
    the TICK rather than with the write.

    Bounded runs (``--max-scans N``) exist for tests and one-offs; the production
    case is ``--max-scans`` omitted (``None``) -> run forever, exited with Ctrl-C,
    exactly as ``run_periodic``'s docstring frames it. We explicitly ``return 0``
    and NOT ``run_periodic``'s scan count -- returning the count would wrongly
    surface as a nonzero exit code (e.g. 2 for a 2-scan run) through ``main()``'s
    ``int()`` cast.

    Resilient by design: a single scan that raises (an exhausted L0 retry or a
    non-retryable model fault) is caught by ``run_periodic``'s ``on_error`` hook,
    logged to stderr as ``scan <n> failed: <exc>``, and the watch continues to the
    next tick -- a transient outage on one scan never kills the long-lived watcher.
    The one exception is a tick whose scan SUCCEEDED but whose ``--out-dir`` slate
    write raised ``OSError`` (a read-only ``DIR``, a full disk): that fault is not
    transient -- it repeats on every tick, spends provider budget on each, and a
    bounded watch would still exit 0 having persisted nothing. It is wrapped in
    :class:`_SlatePersistError`, re-raised by ``_on_scan_error`` out of ``run_periodic``,
    and reaches ``main()``'s boundary: exit 1 and one ``error: cannot write --out-dir
    slate:`` line -- the same exit ``scan --out`` gives for the same fault.
    """
    # Shared front-door guard, FIRST: no scripted response spent, no --interval dependency.
    if (workspace := _checked_workspace(args.workspace)) is None:
        return 2
    # Structural check on the OPT-IN slate directory, also before the client is
    # built: a bad --out-dir must be reported as the problem instead of surfacing
    # as a leaked errno on every tick of a long-lived watch, and pre-detecting it
    # here costs no scripted response and no live provider call.
    out_dir = Path(args.out_dir) if args.out_dir is not None else None
    if out_dir is not None:
        problem = _out_dir_guard(out_dir)
        if problem is not None:
            print(f"error: {problem}", file=sys.stderr)
            return 2
    settings = _settings(args, workspace_root=workspace)
    client = create_client(settings)  # built once, reused every tick

    count = 0
    # A restarted watcher CONTINUES an existing stream: numbering from 1 again
    # would overwrite slate-001.json and leave the old run's last tick as the
    # "newest" file `diff --dir` / `trend --dir` bind. The reader is reused so
    # writer and reader agree on what counts as a tick.
    base = 0
    if out_dir is not None and out_dir.is_dir():
        existing = _stream_slates(out_dir)
        if existing:
            base = _stream_slate_index(existing[-1].name) or 0

    use_json = args.json

    def scan_once() -> None:
        # run_periodic owns the timer; this closure owns one tick: a 1-based
        # header then the SAME scan body scan/run use (with the slate-file write
        # made conditional on --out-dir), so `watch` and `scan` can never disagree
        # on what a scan produces.
        nonlocal count
        count += 1
        print(f"=== scan {count} ===", file=sys.stderr if use_json else sys.stdout)
        snapshot = _collect(workspace)
        # The SAME rebuild scan and run call, so a tick perceives what `scan` does.
        snapshot = _exclude_paths(snapshot, args.exclude_path)
        slate = GoalSynthesizer(client, settings).synthesize(snapshot)
        decisions = gate_slate(slate, settings)
        if use_json:
            print(json.dumps(_scan_json_payload(slate, decisions), indent=2))
        else:
            print(_render_table(slate, decisions))
        if out_dir is not None:
            # Opt-in tick artifact. Written AFTER the render, so a tick whose
            # synthesize() raised leaves no file behind (the exception propagates
            # to run_periodic's on_error before reaching this line) and the file
            # index can never run ahead of the ticks that actually produced one.
            # Same `slate written:` trailer wording `scan` prints, so the two
            # verbs cannot describe the same act differently.
            target = out_dir / _stream_slate_name(base + count)
            try:
                _write_slate(slate, target)
            except OSError as exc:
                # Tagged so _on_scan_error can tell a persist fault (fatal: it
                # recurs every tick) from a scan fault (transient: ride on).
                raise _SlatePersistError(target, exc) from exc
            print(
                f"\nslate written: {target}",
                file=sys.stderr if use_json else sys.stdout,
            )

    def _on_scan_error(scan_number: int, exc: Exception) -> None:
        # Resilient by design (SPEC L0): a scan whose synthesize() exhausts the L0
        # retry budget or hits a non-retryable model fault must not kill a
        # long-lived watcher. Log it and let run_periodic continue to the next tick.
        # NOT the `error:` prefix (reserved for the fatal exit-1 boundary in
        # main()); a failed scan is transient, so this is a plain per-tick note.
        # A persist fault is NOT transient, so it is re-raised out of run_periodic.
        if isinstance(exc, _SlatePersistError):
            raise exc
        print(f"scan {scan_number} failed: {exc}", file=sys.stderr)

    # A _SlatePersistError re-raised by _on_scan_error escapes run_periodic and is
    # reported by main()'s operational-fault boundary (it IS an OSError): one
    # `error:` line, exit 1, the same route `scan --out` takes for the same fault.
    run_periodic(
        scan_once, args.interval, iterations=args.max_scans, on_error=_on_scan_error
    )
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    """diff: classify goals across two saved slates (read-only, LLM-free).

    WHY it builds no ``LLMClient`` (like ``runs``/``explain``/``trace``/``signals``):
    it is a pure comparison of two persisted slates -- the comparative companion to
    ``watch``, turning a stream of point-in-time slates into a change feed. It
    re-gates each goal through the SAME ``gate(goal, settings)`` the ``dispatch``
    verb uses (via the shared ``_settings`` seam), matches by NORMALIZED TITLE (never
    the random per-scan ``id``), and classifies added/removed/changed + an unchanged
    count. It synthesizes nothing, runs no collector/subprocess, and writes no file.
    Exit codes mirror ``dispatch``/``explain``: a missing/non-file ``--old`` (checked
    FIRST) or ``--new`` returns ``2`` explicitly, before any exception; a corrupt or
    schema-invalid slate raises ``ValidationError``/``JSONDecodeError`` (a
    ``ValueError``) that the top-level ``main()`` boundary maps to one legible
    ``error:`` line at exit ``1`` -- no bespoke catch, no traceback. ``--json`` swaps
    the human sections for one machine-parseable object AFTER those guards, so the
    exit contract is ``--json``-independent -- rendering selection only.

    WHY the ``--dir`` mode exists: ``watch --out-dir`` makes the monitor a PRODUCER
    of a slate stream and this verb is its advertised consumer, but composing them
    meant human filename arithmetic (``ls | sort | tail -2``, then retyping two
    paths). ``--dir DIR`` resolves that pair itself -- highest tick index as
    ``--new``, second-highest as ``--old``, over the shared
    `_stream_slate_index` convention -- so "what changed on the last tick?" is one
    command. It is a SELECTOR only: once the pair is resolved the two modes share
    the identical load/gate/render tail, so ``--dir`` cannot drift from the explicit
    contract. The two modes are mutually exclusive and the conflict is rejected
    BEFORE any filesystem probe, so a wrong invocation is never half-executed.
    """
    # Exactly one selector mode. The conflict is rejected BEFORE any filesystem
    # probe, so a wrong invocation is reported even when every path in it is
    # valid and no slate is ever loaded for a request that cannot be served.
    if args.dir is not None:
        if args.old is not None or args.new is not None:
            print("error: --dir cannot be combined with --old/--new", file=sys.stderr)
            return 2
        stream_dir = Path(args.dir)
        if not stream_dir.is_dir():
            # A missing path and an existing non-directory are the SAME operator
            # mistake here -- unlike `watch --out-dir`, this verb never CREATES
            # anything -- so one message covers both cases.
            print(f"error: --dir must be an existing directory: {stream_dir}", file=sys.stderr)
            return 2
        slates = _stream_slates(stream_dir)
        if len(slates) < 2:
            # Reporting the count found (not just "too few") distinguishes "wrong
            # directory" from "the watch has only ticked once" without a second look.
            print(
                f"error: --dir needs at least two stream slates to compare, "
                f"found {len(slates)}: {stream_dir}",
                file=sys.stderr,
            )
            # ... and then how to GET one, on a second line. The first line is
            # unchanged byte for byte: the diagnosis is the contract, the hint is
            # additive. See `_stream_dir_producer_hint`.
            print(_stream_dir_producer_hint(stream_dir), file=sys.stderr)
            return 2
        old_path, new_path = slates[-2], slates[-1]
        # Under --json, echo the RESOLVED paths: the caller delegated the choice, so
        # the document has to say WHICH pair was chosen -- the `--dir` value alone
        # would leave a machine consumer unable to tell the two ticks apart.
        old_echo, new_echo = str(old_path), str(new_path)
    else:
        if args.old is None or args.new is None:
            print("error: diff needs either --dir DIR or both --old and --new", file=sys.stderr)
            return 2
        old_path = Path(args.old)
        if not old_path.is_file():
            print(f"error: slate file not found: {old_path}", file=sys.stderr)
            return 2
        new_path = Path(args.new)
        if not new_path.is_file():
            print(f"error: slate file not found: {new_path}", file=sys.stderr)
            return 2
        # Explicit mode keeps echoing the RAW arg strings, byte-identically to
        # before: a re-stringified Path would drop a leading ``./``.
        old_echo, new_echo = args.old, args.new

    old_slate = _load_slate(old_path)
    new_slate = _load_slate(new_path)

    settings = _settings(args)
    result = _compute_diff(old_slate, new_slate, settings)
    # `old`/`new` echo the strings the selector block resolved: the raw arg strings
    # in explicit mode (the raw-arg echo contract -- never the normalized Path, which
    # drops a leading `./`), and the CHOSEN stream paths in `--dir` mode.
    _emit(
        as_json=args.json,
        payload=lambda: _diff_json_payload(old_echo, new_echo, result),
        human=lambda: _render_diff(result),
    )
    # THE GATE, LAST AND AFTER STDOUT ON PURPOSE (the `verify --fail-on-unresolved`
    # shape): every exit-2 refusal and the exit-1 `_load_slate` path have already
    # fired, so this branch can only ever re-colour the SUCCESSFUL `0`, and placing
    # it after the render means it changes the exit status without touching one
    # byte of output -- which is what keeps `--json` exactly one parseable object.
    if args.fail_on_change:
        # Re-derived from the SAME `result` the renderer just consumed, never from
        # the JSON payload, so the counts on stderr cannot disagree with the report
        # on stdout -- the house convention the sibling gates follow.
        added, removed, changed = (len(result[key]) for key in ("added", "removed", "changed"))
        if added or removed or changed:
            # STDERR, exactly one line, NO `error: ` prefix -- a changed slate is a
            # finding, not a fault in the tool. Three `key=value` pairs (the
            # `--fail-over` idiom) so a hook can tell WHICH direction moved without
            # parsing --json, and no singular/plural branch for grammar.
            print(
                f"gate: fail-on-change tripped -- added={added} removed={removed} changed={changed}",
                file=sys.stderr,
            )
            return 5
    return 0


def _cmd_trend(args: argparse.Namespace) -> int:
    """trend: report which goals PERSIST across a slate stream (read-only, LLM-free).

    WHY it builds no ``LLMClient`` (like ``runs``/``explain``/``trace``/``signals``/
    ``diff``): it is a pure aggregation over slates ``watch --out-dir`` has ALREADY
    written. It synthesizes nothing, runs no collector, starts no subprocess and
    writes no file -- and unlike ``diff`` it builds no ``settings`` and never calls
    ``gate()``, because persistence is a property of the stream rather than of the
    autonomy contract.

    WHY the verb exists: ``watch --out-dir`` makes the monitor a PRODUCER of a slate
    stream, but its only consumer read exactly TWO entries -- ``diff --dir`` binds the
    two highest tick indexes -- so a 20-tick stream was never read deeper than its
    newest pair. ``scan`` answers "what is true now?" and ``diff`` answers "what
    changed last tick?", yet nothing answered "what has been true ALL ALONG?", which
    is precisely the line between synthesizer noise (a title seen once) and a standing
    backlog (a title present at every tick). Recurrence is the strongest attention
    signal the product already has on disk, and this verb is new PERCEPTION over
    existing artifacts: no new collector, no LLM call, no new file format.

    WHY ONE slate is enough, deliberately UNLIKE ``diff --dir``'s ``>= 2``: a diff is
    inherently binary, while a persistence count is well-defined at N=1 (every goal is
    1-of-1). Only ZERO stream slates is a usage error, and that message reports the
    count found so "wrong directory" stays distinguishable from "the watch has not
    ticked yet".

    Exit codes mirror ``diff``: a ``--dir`` that is missing or is not a directory
    returns ``2`` explicitly, having loaded nothing; a corrupt or schema-invalid slate
    raises the ``ValueError`` that the top-level ``main()`` boundary maps to one
    legible ``error:`` line at exit ``1`` -- no bespoke catch, no traceback. ``--json``
    swaps the human sections for one machine-parseable object AFTER those guards, so it
    selects a rendering only and the exit-code contract is ``--json``-independent.
    ``--fail-on-persist N`` is checked LAST, after the render, so stdout is identical
    with and without it; it can only turn a ``0`` into a ``5``, never mask a refusal.
    """
    stream_dir = Path(args.dir)
    if not stream_dir.is_dir():
        # A missing path and an existing non-directory are the SAME operator mistake
        # here -- this verb never CREATES anything -- so one message covers both.
        print(f"error: --dir must be an existing directory: {stream_dir}", file=sys.stderr)
        return 2
    slates = _stream_slates(stream_dir)
    if not slates:
        # Reporting the count FOUND (rather than just "none") is the `diff --dir`
        # precedent: it separates "wrong directory" from "the watch has not ticked
        # yet" without a second look.
        print(
            f"error: --dir needs at least one stream slate to report on, "
            f"found {len(slates)}: {stream_dir}",
            file=sys.stderr,
        )
        # The SAME remediation line `diff --dir` prints, from the same helper: both
        # verbs are refusing for want of the same stream, so two hand-written hints
        # could only ever drift apart. See `_stream_dir_producer_hint`.
        print(_stream_dir_producer_hint(stream_dir), file=sys.stderr)
        return 2
    # `_stream_slates` returns ONLY entries whose names `_stream_slate_index` parses
    # (and only files), so this walrus can never bind None. Expressing the invariant
    # as a guard keeps it checkable by the type checker with no runtime assert and no
    # cast, and the comprehension is where the ONE disk read of this verb happens.
    ticks: list[tuple[int, GoalSlate]] = [
        (index, _load_slate(path))
        for path in slates
        if (index := _stream_slate_index(path.name)) is not None
    ]
    result = _compute_trend(ticks)
    # Both guards above already ran, so --json is a rendering choice only.
    _emit(
        as_json=args.json,
        payload=lambda: _trend_json_payload(result),
        human=lambda: _render_trend(result),
    )
    if args.fail_on_persist is not None:
        threshold = args.fail_on_persist
        persisting = sum(1 for row in result["goals"] if row["ticks"] >= threshold)
        if persisting:
            print(
                f"gate: fail-on-persist tripped -- goals={persisting} threshold={threshold}",
                file=sys.stderr,
            )
            return 5
    return 0


def _cmd_policy(args: argparse.Namespace) -> int:
    """policy: print the STANDING autonomy contract, or gate ONE goal the caller names.

    WHY it builds no ``LLMClient`` and reads no workspace (like
    ``runs``/``explain``/``trace``/``signals``/``diff``): the autonomy contract is
    the headline safety claim, yet without this verb it is only inspectable
    REACTIVELY -- ``explain`` shows ONE gated goal, ``scan`` shows a whole gated
    slate, and both demand a synthesized slate (an LLM call + a workspace).
    ``policy`` is the standing "what ARE the rules?" window: an LLM-free,
    workspace-free catalog of the gate itself -- the top of the decision arc policy
    (rules) -> scan (proposals) -> explain (why THIS goal) -> trace (what it did).

    ``--check-goal '<CandidateGoal JSON>'`` answers the other half of that question
    -- "what would this gate do with THIS goal?" -- still with no slate, no LLM and
    no workspace, because ``gate()`` is already a pure function of
    ``(goal, settings)`` and the only thing missing was a way for a human to NAME the
    goal. It REPLACES the catalog with that goal's decision audit and renders it
    through the SAME two pure helpers ``explain`` uses (``_render_explain`` /
    ``_explain_json_payload``), so ``policy --check-goal '<G>'`` is byte-identical to
    ``explain --goal-id <G.id>`` for the same goal: no second renderer to drift out
    of step, and no second wire schema. Note the safety property this makes
    inspectable -- a caller CANNOT forge auto-dispatch by supplying a ``score``,
    because ``CandidateGoal.score`` is a ``@computed_field``, so the audit reports
    the DERIVED value.

    It builds ``settings`` through the SHARED ``_settings(args)`` seam so a
    ``PLA_AUTO_DISPATCH_MIN_SCORE`` override surfaces the EFFECTIVE threshold on both
    scopes, and NOTHING else: no ``create_client`` (so an inert/bad
    ``--scripted-responses`` path is simply never opened -- exit 0, not the
    eager-load exit 1 a client-building verb would give), no collector, no
    filesystem, no gate mutation. With ``--check-goal`` ABSENT the handler is
    byte-identical to its pre-flag form, and ``--json`` still selects a rendering
    only, so the four-key contract object is untouched.

    Exit codes: 0 on both scopes. ``--check-goal`` introduces the verb's only two
    input faults -- a malformed JSON literal, and a literal that is valid JSON but
    schema-invalid -- and ``_parse_goal_literal`` surfaces each as ONE
    dependency-opaque ``error:`` line at exit 1 through ``main()``'s
    ``except (LLMError, ValueError, OSError)`` boundary.
    """
    settings = _settings(args)
    if args.check_goal is not None:
        # A QUERY, not a second catalog: reuse explain's two EXISTING pure renderers
        # verbatim over the same gate(goal, settings) object a later dispatch acts on,
        # so this adds no rendering and no wire schema that could drift from explain's.
        goal = _parse_goal_literal(args.check_goal)
        decision = gate(goal, settings)
        _emit(
            as_json=args.json,
            payload=lambda: _explain_json_payload(goal, decision, settings),
            human=lambda: _render_explain(goal, decision, settings),
        )
        return 0
    _emit(
        as_json=args.json,
        payload=lambda: _policy_json_payload(settings),
        human=lambda: _render_policy(settings),
    )
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    """config: print the fully-resolved effective ``Settings`` (read-only, LLM-free).

    Mirrors ``_cmd_policy`` exactly: it resolves ``settings`` through the SHARED
    ``_settings(args)`` seam -- so ``PLA_*`` env vars AND the CLI globals
    (``--provider``/``--scripted-responses``/``--state-dir``) are folded into the
    printed view -- and does NOTHING else: no ``create_client`` (a provider that
    would need an SDK is simply reflected in the output, never validated, so exit 0
    rather than the eager-load exit 1 a client-building verb gives), no collector,
    no filesystem, no mutation. So it structurally cannot regress any existing
    behavior. It always returns 0; ``--json`` swaps the human listing for one
    explicit-allowlist object (rendering selection only -- there is no input to fail
    on). A malformed ``PLA_*`` numeric env var still fails through the ``main()``
    ``except (LLMError, ValueError, OSError)`` boundary (one ``error:`` line + exit
    1), identical to every other settings-resolving verb -- that path lives in
    ``Settings.from_env`` under this handler, not in a pre-flight arg guard.
    """
    settings = _settings(args)
    _emit(
        as_json=args.json,
        payload=lambda: _config_json_payload(settings),
        human=lambda: _render_config(settings),
    )
    return 0


def _cmd_tools(args: argparse.Namespace) -> int:
    """tools: print the L1 ACT sandbox tool surface (read-only, LLM-free, zero-input).

    WHY it consults NOTHING -- not even the ``_settings`` seam ``policy`` uses:
    the sandbox tool surface is STATIC (the fourteen registered tools, their access
    classes, and the artifacts-dir/workspace-root invariant do not depend on any
    env override, workspace, slate, or LLM). So this handler resolves no settings,
    builds no ``create_client`` (an inert/bad ``--scripted-responses`` path is
    simply never opened -- exit 0, not the eager-load exit 1 a client-building verb
    would give), runs no collector, and touches no filesystem. It structurally
    cannot regress any existing behavior -- the same envelope that made ``policy``
    a clean ship. It always returns 0; ``--json`` swaps the human catalog for one
    explicit-allowlist object (rendering selection only -- there is no input to
    fail on). It is the L1 action-surface window of the transparency arc: policy
    (autonomy rules) -> signals (L2 perception) -> tools (L1 action surface) ->
    explain (why THIS goal) -> trace (what a run did).
    """
    _emit(as_json=args.json, payload=_tools_json_payload, human=_render_tools)
    return 0


def _cmd_collectors(args: argparse.Namespace) -> int:
    """collectors: print the L2 perception surface (read-only, LLM-free, zero-input).

    WHY it consults NOTHING -- not even the ``_settings`` seam ``policy`` uses:
    the collector SET is STATIC (the seventeen registered collectors and their
    curated descriptions do not depend on any env override, workspace, signal, or
    LLM). So this handler resolves no settings, builds no ``create_client`` (an
    inert/bad ``--scripted-responses`` path is simply never opened -- exit 0, not
    the eager-load exit 1 a client-building verb would give), runs no collector,
    and touches no filesystem. It structurally cannot regress any existing
    behavior -- the same envelope that made ``policy``/``tools`` a clean ship. It
    always returns 0: ``--json`` swaps the human catalog for one explicit-allowlist
    object and ``--kind`` narrows the listing, both pure rendering selections with
    no input for the HANDLER to fail on -- an unknown ``--kind`` is rejected by
    argparse (exit 2) before this function is ever entered, and a valid one always
    matches exactly one collector because name <-> kind is a bijection. It is the
    context-free FRONT DOOR of the transparency arc: collectors (what perceivers
    exist, and which signal kind each emits) -> signals (raw output for a
    workspace, filterable by that kind) -> scan (proposals) -> explain (why THIS
    goal) -> trace (what a run did).
    """
    _emit(
        as_json=args.json,
        payload=lambda: _collectors_json_payload(args.kind),
        human=lambda: _render_collectors(args.kind),
    )
    return 0


def _cmd_providers(args: argparse.Namespace) -> int:
    """providers: print the L0 LLM-backend surface (read-only, LLM-free, zero-input).

    WHY it consults NOTHING -- not even the ``_settings`` seam ``policy`` uses:
    the provider surface is STATIC (the accepted providers, their offline/cloud
    kind, and the pip package each needs do not depend on any env override,
    workspace, slate, or LLM). So this handler resolves no settings, builds no
    ``create_client`` (so a bad ``--provider`` is never validated and an
    inert/nonexistent ``--scripted-responses`` path is never opened -- exit 0, not
    the eager-load exit 1 a client-building verb would give), runs no collector,
    and touches no filesystem. It structurally cannot regress any existing behavior
    -- the same envelope that made ``policy``/``tools``/``collectors`` a clean ship.
    It always returns 0; ``--json`` swaps the human catalog for one
    explicit-allowlist object (rendering selection only -- there is no input to fail
    on). It closes the transparency arc across all four architectural seams: policy
    (L2 autonomy rules) -> collectors (L2 perception) -> tools (L1 action surface)
    -> providers (L0 LLM backend).
    """
    _emit(as_json=args.json, payload=_providers_json_payload, human=_render_providers)
    return 0


if __name__ == "__main__":  # pragma: no cover - module entry convenience
    raise SystemExit(main())
