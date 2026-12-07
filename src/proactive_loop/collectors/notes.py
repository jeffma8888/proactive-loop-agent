"""NotesCollector: surfaces headings and opening paragraphs from Markdown notes.

Only scans *.md files under directories whose name matches notes, journal, or
docs (case-insensitive). This keeps the signal set focused on intentional
notes rather than every README in the workspace.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from proactive_loop.collectors.base import (
    BaseCollector,
    is_regular_file,
    resolves_within,
)
# Reuse the EXACT walk-prune rules RecentFilesCollector uses (the SPEC-sanctioned
# shared seam, mirroring large_file.py / merge_conflict.py) rather than restating
# them here. WHY an import and not a copy: dir_source.py serves ONE shared
# directory listing to the walking collectors on the load-bearing claim that the
# package has "exactly ONE prune set and there is no set-difference risk to
# reconcile". A hand-copied set makes that claim false the moment the copies
# drift -- and they HAD drifted (this module's copy was missing ".tox"),
# invisibly, only because every prune site ANDs the hidden rule and ".tox" is
# dot-prefixed.
from proactive_loop.collectors.filesystem import _SKIP_DIRS, _is_hidden
from proactive_loop.models import ContextSignal

# ATX-style heading: one or more '#' followed by the title.
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)")

# A fenced code block opens/closes on a line whose leading non-whitespace is 3+
# backticks or 3+ tildes. WHY: '#' lines inside such a fence are code (shell
# scripts, Python top-level comments), not note headings; surfacing them as
# heading signals would pollute the L2 perception surface with false positives.
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

# Directories to scan for notes (matched case-insensitively against the dir name).
_NOTES_DIRS: frozenset[str] = frozenset({"notes", "journal", "docs"})


def _is_notes_dir(name: str) -> bool:
    """Return True if *name* matches one of the canonical notes directory names."""
    return name.lower() in _NOTES_DIRS


def _walk_note_files(notes_dir: Path) -> list[Path]:
    """Return the ``*.md`` files under *notes_dir*, PRUNING noise/hidden subtrees.

    WHY prune at all: ``notes_dir.rglob("*.md")`` cannot stop descending, so a
    vendored or generated subtree (``docs/node_modules``, ``docs/build``) was not
    merely enumerated -- every file in it was opened and parsed into ``kind="note"``
    signals of the SAME weight as a real note, letting vendored headings evict real
    ones under the per-kind cap. This module already enforces the package's shared
    prune policy (``filesystem._SKIP_DIRS`` / ``filesystem._is_hidden``) while
    searching FOR notes directories (see ``_collect``); pruning here makes that
    policy true for the whole scan instead of only its first half.

    WHY ``os.scandir`` rather than the ``os.walk`` + ``dirnames[:]`` idiom the outer
    search uses: ``os.walk`` is that outer search's substitution seam -- the
    determinism suite replaces it to force the order in which notes directories are
    ENCOUNTERED. Reusing it here would make this independent inner enumeration answer
    to the same stub, coupling two unrelated concerns. ``scandir`` also classifies
    each entry from its dirent, so pruning costs no extra ``stat``.

    Symlinked directories are not descended, matching ``os.walk``'s default and the
    rest of the codebase. Ordering is deliberately unchanged: the survivors are
    returned ``sorted()``, exactly as ``sorted(rglob(...))`` returned them, so
    emission order and which headings survive ``max_items`` are untouched for
    noise-free trees.
    """
    files: list[Path] = []
    stack: list[Path] = [notes_dir]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        if _is_hidden(entry.name) or entry.name in _SKIP_DIRS:
                            continue  # Pruned: never descended, never read.
                        stack.append(Path(entry.path))
                    elif entry.name.endswith(".md"):
                        files.append(Path(entry.path))
        except OSError:
            # Tolerate an unreadable sub-directory the way rglob did: skip it and
            # keep scanning its siblings rather than failing the whole collect.
            continue
    return sorted(files)


def _fence_mask(lines: list[str]) -> list[bool]:
    """Return a per-line mask where True means the line lies inside a fenced code block.

    WHY: heading detection must skip fenced regions. A fence opens on the first
    line whose leading non-whitespace is 3+ backticks or 3+ tildes and closes only
    on a later line using the SAME delimiter character (so a ``~~~`` line cannot
    close a ``` block). An unterminated fence runs to end-of-file. The delimiter
    lines themselves are marked inside the block; they are never headings anyway.
    """
    mask = [False] * len(lines)
    fence_char: str | None = None
    for idx, line in enumerate(lines):
        m = _FENCE_RE.match(line)
        if fence_char is None:
            if m:
                fence_char = m.group(1)[0]
                mask[idx] = True
        else:
            mask[idx] = True
            if m and m.group(1)[0] == fence_char:
                fence_char = None
    return mask


@dataclass
class NotesCollector(BaseCollector):
    """Emit one ContextSignal per heading-plus-paragraph found in notes directories.

    WHY capture first paragraph: it gives the synthesizer enough context to
    judge whether the note is relevant without overwhelming the prompt with
    full file contents.
    """

    name: str = "notes"
    max_items: int = 20

    def _collect(self, root: Path) -> list[ContextSignal]:
        """Scan *root* for notes directories and extract heading/paragraph signals."""
        if not root.is_dir():
            return []

        signals: list[ContextSignal] = []

        # Find all notes-style directories under root (including root itself if named so).
        notes_dirs: list[Path] = []
        for dirpath, dirnames, _filenames in os.walk(root):
            dp = Path(dirpath)
            if _is_notes_dir(dp.name):
                notes_dirs.append(dp)
                # No need to recurse into a notes dir searching for sub-notes dirs.
                dirnames.clear()
                continue
            # Prune noise.
            dirnames[:] = [
                d for d in dirnames
                if not _is_hidden(d) and d not in _SKIP_DIRS
            ]

        # Deterministic: scan the notes-style directories in ascending path
        # order. WHY: os.walk yields sub-directories in arbitrary,
        # filesystem-dependent order; sorting the DIRECTORIES (not the emitted
        # signals -- within-file heading source order must be preserved) makes
        # both the emission order AND which headings survive the max_items cap a
        # total, os.walk-order-independent function of the filesystem.
        notes_dirs.sort(key=lambda p: p.as_posix())

        for notes_dir in notes_dirs:
            for fpath in _walk_note_files(notes_dir):
                # A FIFO named *.md would block read_text forever, and a link out
                # of the workspace would leak outside text: skip both.
                if (
                    _is_hidden(fpath.name)
                    or not is_regular_file(fpath)
                    or not resolves_within(fpath, root)
                ):
                    continue
                try:
                    text = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for sig in _extract_note_signals(text, fpath, root, self.name):
                    signals.append(sig)
                    if len(signals) >= self.max_items:
                        return signals

        return signals


def _extract_note_signals(
    text: str,
    file_path: Path,
    root: Path,
    source_name: str,
) -> list[ContextSignal]:
    """Extract (heading, first-paragraph) pairs from *text*.

    ATX headings inside fenced code blocks are ignored (see ``_fence_mask``): an
    unindented ``#`` line inside a ``` / ~~~ fence is code, not a note heading.
    """
    try:
        rel = str(file_path.relative_to(root))
    except ValueError:
        rel = str(file_path)

    signals: list[ContextSignal] = []
    lines = text.splitlines()
    in_fence = _fence_mask(lines)
    i = 0

    while i < len(lines):
        # A heading only counts when it is NOT inside a fenced code block.
        m = None if in_fence[i] else _HEADING_RE.match(lines[i])
        if m:
            heading_text = m.group(2).strip()
            # Collect the first non-empty paragraph following the heading.
            para_lines: list[str] = []
            j = i + 1
            # Skip blank lines immediately after heading.
            while j < len(lines) and not lines[j].strip():
                j += 1
            # Collect paragraph until a blank line or the next NON-fenced heading.
            # A fenced '#' must not truncate the paragraph, else it would be
            # re-exposed to the outer loop as a spurious heading.
            while (
                j < len(lines)
                and lines[j].strip()
                and not (not in_fence[j] and _HEADING_RE.match(lines[j]))
            ):
                para_lines.append(lines[j].strip())
                j += 1

            first_para = " ".join(para_lines)
            signals.append(
                ContextSignal(
                    source=source_name,
                    kind="note",
                    summary=heading_text,
                    detail=first_para[:300],  # Cap detail length.
                    path=rel,
                    weight=1.0,
                )
            )
            i = j
        else:
            i += 1

    return signals
