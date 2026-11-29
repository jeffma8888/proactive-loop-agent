"""Black-box oracle for foundry iter 605 (factory iter 340): the README memo paragraph
scopes "misses by construction" to the four digest-keyed collector memos and names the
stat-keyed pyc-vouch memo's stale-pyc limit (a same-size edit that keeps the source's
``st_mtime_ns`` and inode is still served the earlier vouch).

ISOLATION CONTRACT (honored): written from the iteration spec (``pm.md``), ``README.md``,
``ROADMAP.md`` and the conventions under ``tests/``. The only source read is the
history-free anchor of behavior 6 (substring presence in ``syntax_error.py``). No git
history, no sha pin, no line-number pin, no wall-clock bound, no network.

The paragraph checks are pure text functions so the drift-control item can feed them
synthetic paragraphs and prove that none of them passes vacuously.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.test_iter264_behavior import EXPECTED_LEDGER_ROWS
from tests.test_iter308_behavior import ROADMAP_CEILING_BYTES

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
ROADMAP = REPO / "ROADMAP.md"
ARCHIVE = REPO / "ROADMAP_ARCHIVE.md"
SYNTAX_ERROR = REPO / "src" / "proactive_loop" / "collectors" / "syntax_error.py"
ANCHOR = "`PYC_VOUCH_MEMO_MAX_ENTRIES`"
MEMOS = (
    "TODO_MEMO_MAX_ENTRIES",
    "MERGE_CONFLICT_MEMO_MAX_ENTRIES",
    "PARSE_MEMO_MAX_ENTRIES",
    "PYC_VOUCH_MEMO_MAX_ENTRIES",
    "BROKEN_LINK_MEMO_MAX_ENTRIES",
)
ROW_PREFIX = "- #390 "

OLD_PARAGRAPH = (
    "Five per-file collector memos deliberately persist across scans. "
    "`TODO_MEMO_MAX_ENTRIES` (`todos`) keys on a digest of the decoded text, "
    "and `PYC_VOUCH_MEMO_MAX_ENTRIES` (`syntax_error`) keys on the source's "
    "`(path, st_mtime_ns, st_size, st_ino)` stat tuple once a matching pyc has vouched "
    "for it. Each memo is capped at 4096 entries, oldest evicted first, so an edited "
    "file misses by construction and an eviction costs speed, never correctness."
)


def below_marker(text: str) -> str:
    """README text after the closing ``-->`` of the PORTFOLIO INTRO marker block."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if "PORTFOLIO INTRO" in ln)
    end = next(i for i in range(start, len(lines)) if "-->" in lines[i])
    return "\n".join(lines[end + 1 :])


def paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def sentences(paragraph: str) -> list[str]:
    return re.split(r"(?<=[.;])\s+", paragraph)


def memo_paragraphs(text: str) -> list[str]:
    return [p for p in paragraphs(below_marker(text)) if ANCHOR in p]


def memo_paragraph(text: str) -> str:
    hosts = memo_paragraphs(text)
    assert len(hosts) == 1, f"expected exactly one memo paragraph, found {len(hosts)}"
    return hosts[0]


def construction_violations(paragraph: str) -> list[str]:
    """Sentences claiming "by construction" without digest scope, or for PYC_VOUCH."""
    return [
        s
        for s in sentences(paragraph)
        if "by construction" in s and ("digest" not in s.lower() or "PYC_VOUCH" in s)
    ]


def names_limit(paragraph: str) -> bool:
    """True iff one sentence names the pyc memo AND states its stale-pyc limit."""
    for s in sentences(paragraph):
        low = s.lower()
        names_pyc = ANCHOR in s or "pyc" in low
        if (
            names_pyc
            and "stale" in low
            and ("same-size" in low or "same size" in low)
            and "st_mtime_ns" in s
            and "inode" in low
        ):
            return True
    return False


def paragraph_ok(paragraph: str) -> bool:
    """The combined checker for behaviors 2 + 4."""
    return not construction_violations(paragraph) and names_limit(paragraph)


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def test_b1_single_memo_paragraph_keeps_iter339_facts() -> None:
    para = memo_paragraph(_readme())
    for name in MEMOS:
        assert f"`{name}`" in para, name
    for token in ("4096", "oldest evicted first", "across scans", "st_mtime_ns"):
        assert token in para, token
    assert "digest" in para.lower()


def test_b2_by_construction_scoped_to_digest_memos() -> None:
    para = memo_paragraph(_readme())
    hits = [s for s in sentences(para) if "by construction" in s]
    assert hits, "the digest-keyed memos should still claim a miss by construction"
    assert construction_violations(para) == []


def test_b3_old_overclaim_absent_from_readme() -> None:
    text = _readme()
    old = (
        "so an edited file misses by construction and an eviction costs speed, "
        "never correctness"
    )
    for para in paragraphs(text):
        for s in sentences(para):
            if "edited file misses by construction" in s or old in s:
                assert "digest" in s.lower(), s


def test_b4_pyc_memo_limit_named() -> None:
    assert names_limit(memo_paragraph(_readme()))


def test_b5_eviction_never_correctness_kept() -> None:
    assert "never correctness" in memo_paragraph(_readme())


def test_b6_source_anchor_stat_key_and_stale() -> None:
    src = SYNTAX_ERROR.read_text(encoding="utf-8")
    assert "st_ino" in src
    assert "st_mtime_ns" in src
    assert "stale" in src.lower()


def test_b7_drift_controls_are_not_vacuous() -> None:
    # HEAD-before-the-fix wording is flagged on both counts.
    assert construction_violations(OLD_PARAGRAPH)
    assert not names_limit(OLD_PARAGRAPH)
    assert not paragraph_ok(OLD_PARAGRAPH)
    # The shipped paragraph passes.
    shipped = memo_paragraph(_readme())
    assert paragraph_ok(shipped)
    # Stripping either limit word reds the checker.
    for word in ("stale", "inode"):
        drifted = re.sub(f"(?i){word}", "", shipped)
        assert not paragraph_ok(drifted), word
    # A "by construction" claim that names PYC_VOUCH is flagged even with "digest".
    bad = "The digest and `PYC_VOUCH_MEMO_MAX_ENTRIES` memos miss by construction."
    assert construction_violations(bad)
    # The paragraph splitter refuses zero or two memo paragraphs.
    for synthetic in ("<!-- PORTFOLIO INTRO -->\nnone here\n",
                      f"<!-- PORTFOLIO INTRO -->\n{ANCHOR}\n\n{ANCHOR}\n"):
        try:
            memo_paragraph(synthetic)
        except AssertionError:
            continue
        raise AssertionError("memo_paragraph accepted a malformed README")


def test_b9_roadmap_row_390_and_ledger() -> None:
    rows = [
        ln
        for path in (ROADMAP, ARCHIVE)
        if path.exists()
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.startswith(ROW_PREFIX)
    ]
    assert len(rows) == 1, rows
    row = rows[0]
    assert len(row) <= 120, len(row)
    assert "(foundry iter 327)" in row
    assert "pyc" in row
    assert EXPECTED_LEDGER_ROWS >= 179
    assert len(ROADMAP.read_bytes()) < ROADMAP_CEILING_BYTES
