"""L0 resilience: retry-with-backoff and atomic, resumable checkpoints.

WHY these two primitives live together: they are the loop's defense against the
two failure modes of an unattended run -- transient provider throttling/timeouts
(handled by ``with_retry``) and abrupt process death mid-run (handled by an
atomic ``Checkpoint`` that lets ``GoalLoop.run(resume=...)`` pick up exactly
where it stopped).
"""

from __future__ import annotations

import math
import random
import threading
import time
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import ValidationError

from proactive_loop.config import RetryPolicy
from proactive_loop.llm.client import LLMThrottleError, LLMTimeoutError
from proactive_loop.models import RunState, atomic_write_text, sanitize_validation_error

T = TypeVar("T")

# ONLY these are retried: they signal a transient, capacity-side failure. Any
# other exception (bad request, parse error, bug) is a real fault -- retrying it
# just wastes budget, so it propagates immediately.
_RETRYABLE: tuple[type[Exception], ...] = (LLMThrottleError, LLMTimeoutError)


def _backoff_delay(policy: RetryPolicy, attempt: int) -> float:
    """Delay before the next retry, per SPEC 4.4.

    Formula: ``min(base * factor**(attempt-1), max) * (1 +/- jitter)``. WHY
    jitter: it spreads many clients' retries so they don't wake in lockstep and
    re-throttle the provider (thundering herd). WHY jitter is skipped when
    ``jitter_frac == 0``: it keeps the delay fully deterministic for tests.

    WHY the ``OverflowError`` guard: the cap must bound the *computation*, not
    just the result. ``factor ** (attempt-1)`` overflows a float (default policy
    at attempt 1100; ``factor=1e300`` at attempt 3), and an uncaught error here
    would crash the very retry layer meant to keep an unattended run alive. An
    overflowing power is treated as unbounded, so the delay saturates at
    ``max`` -- except when ``base == 0``, where the true product is ``0`` (and
    ``0 * inf`` would be NaN), so it stays ``0``.

    WHY the final ``threading.TIMEOUT_MAX`` bound, applied AFTER jitter: a
    finite but huge delay (``max_backoff_sec=1e300`` validates) makes
    ``time.sleep`` raise ``OverflowError`` (platform ``time_t``), and jitter can
    push an in-range cap past the limit, so only the returned value is bounded.
    """
    try:
        growth = policy.backoff_factor ** (attempt - 1)
    except OverflowError:
        growth = math.inf
    raw = 0.0 if policy.base_backoff_sec == 0.0 else policy.base_backoff_sec * growth
    capped = min(raw, policy.max_backoff_sec)
    if policy.jitter_frac <= 0.0:
        return min(capped, threading.TIMEOUT_MAX)
    jittered = capped * (1.0 + random.uniform(-policy.jitter_frac, policy.jitter_frac))
    return min(jittered, threading.TIMEOUT_MAX)


class RetryDeadlineExceeded(Exception):
    """A retryable failure arrived after the caller's time budget ran out.

    WHY a distinct type rather than re-raising the transient error: the caller
    still had attempts left, so the run did not fail -- it ran out of TIME. The
    loop maps this to its soft ``BUDGET_EXHAUSTED`` stop (exit 0), exactly like
    its pre-PLAN ceiling check, instead of surfacing a provider error (exit 1).
    The original transient error is kept as ``__cause__`` for diagnosis.
    """


def with_retry(
    fn: Callable[[], T],
    policy: RetryPolicy,
    *,
    sleep: Callable[[float], object] = time.sleep,
    on_retry: Callable[[int, float, Exception], None] | None = None,
    remaining: Callable[[], float] | None = None,
) -> T:
    """Call *fn*, retrying only throttle/timeout errors with exponential backoff.

    Re-raises the last error once ``policy.max_attempts`` is reached. *sleep* is
    injectable so tests can assert the backoff sequence without real waiting;
    *on_retry(attempt, delay, exc)* is an optional observability hook.

    *remaining()*, when given, returns the seconds left in the caller's time
    budget. WHY: an unbounded backoff (1+2+4 s at the default policy) can stretch
    a run far past its wall-clock ceiling, so each delay is clamped to the time
    left, and a transient failure with no time left raises
    :class:`RetryDeadlineExceeded` without sleeping, calling *on_retry* or
    trying again. ``None`` (the default) never consults it, so callers with no
    budget keep the exact call sequence they had before.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            return fn()
        except _RETRYABLE as exc:
            # Out of attempts -> surface the transient error to the caller.
            if attempt >= policy.max_attempts:
                raise
            delay = _backoff_delay(policy, attempt)
            if remaining is not None:
                # Read only here, on a retry that would otherwise sleep, so a
                # budgeted call that never fails costs no extra clock read.
                left = remaining()
                if left <= 0:
                    raise RetryDeadlineExceeded(
                        f"time budget exhausted after attempt {attempt}: {exc}"
                    ) from exc
                delay = min(delay, left)
            if on_retry is not None:
                on_retry(attempt, delay, exc)
            sleep(delay)


class Checkpoint:
    """Atomic, resumable JSON snapshot of a single :class:`RunState`.

    WHY atomic (temp file + ``os.replace``): a crash or kill mid-write must
    never leave a truncated/corrupt state file. ``os.replace`` is atomic on the
    same filesystem, so a reader always sees either the old or the new state.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def save(self, state: RunState) -> None:
        """Persist *state* atomically, creating the parent dir if needed.

        Mechanism (identical to the slate writer's, deliberately -- both now
        delegate to :func:`~proactive_loop.models.atomic_write_text`): write a
        SIBLING temp file, then one ``os.replace`` onto the target. Sibling
        placement is what keeps the rename inside a single filesystem, where
        ``os.replace`` is atomic, so a reader sees either the previous snapshot
        or the complete new one -- never a half-written prefix.

        WHY the ``finally``: this is the product's highest-frequency writer (one
        save per step), so a raising swap would otherwise leave a stray
        ``<name>.tmp`` in a run directory that is a documented, user-visible
        surface. Cleanup is best-effort and swallows its own ``OSError`` so the
        caller keeps seeing the PRIMARY failure, never a secondary error raised
        while tidying up. After a successful replace the temp name is already
        gone, so one ``finally`` covers both paths.
        """
        atomic_write_text(self.path, state.to_json())

    def load(self) -> RunState | None:
        """Return the checkpointed state, or None if none has been saved.

        A present-but-corrupt checkpoint (schema-invalid OR malformed JSON) is
        mapped to one dependency-opaque ``ValueError`` (via
        ``sanitize_validation_error``) so the CLI ``error:`` boundary that
        ``trace``/``resume`` funnel through never leaks pydantic's multi-line dump
        (model class name, ``[type=...]`` taxonomy, ``errors.pydantic.dev/<ver>``
        URL, or the raw ``input_value=`` echo of the checkpoint bytes). An ABSENT
        file still returns ``None`` (unchanged), and ``_run_row`` still catches the
        resulting ``ValueError`` to degrade a bad run to ``(no checkpoint)``.
        Undecodable (non-UTF-8) bytes raise the same ``ValueError`` kind, naming
        the file and the first bad byte offset that the bare codec message omits.
        """
        if not self.path.is_file():
            return None
        try:
            raw = self.path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            # Still a ValueError, so _run_row's degrade to (no checkpoint) holds;
            # re-raised only to name the file the codec message omits.
            raise ValueError(
                f"invalid checkpoint file '{self.path}': not valid UTF-8 text"
                f" at byte {exc.start}"
            ) from None
        try:
            return RunState.from_json(raw)
        except ValidationError as exc:
            raise ValueError(
                sanitize_validation_error("checkpoint", self.path, exc)
            ) from None
