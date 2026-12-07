"""Black-box oracle (foundry iter 628): ``pla --help`` exit-2 text and README rows
document the iter-626 ``--slate DIR`` (``watch --out-dir`` stream) form.

Since iter 626 ``dispatch``/``explain``/``verify --slate DIR`` resolve a watch
stream's newest ``slate-<NNN>.json``, so the old exit-2 help claim that a
``--slate`` "that is missing or not a regular file" exits 2 was false. This
module pins the corrected code-2 clause, proves the runtime agrees with it,
checks that every other ``exit codes:`` entry and the HEAD prose of the
touched README rows survive (additive edits only), and adds a drift guard
tying each verb's live ``--slate`` help to its README row.

Written from the PM spec only; drives ``pla`` in a subprocess and through the
public ``build_parser`` surface. Does not read ``src/``. Every fixture lives
under ``tmp_path`` (a COPY of the shipped fixture workspace), so nothing
depends on ambient state or mtimes.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from proactive_loop.cli import build_parser

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
SCRIPT = REPO / "examples" / "scripted_responses.json"
FIXTURE = REPO / "examples" / "fixture_workspace"
TIMEOUT_S = 60
VERBS = ("dispatch", "explain", "verify")
MARKER = "PORTFOLIO INTRO — human-owned"

OLD_CLAUSE = "a --slate or --baseline that is missing or not a regular file,"
NEW_CLAUSE = (
    "a --slate that is neither a regular file nor a directory holding a watch "
    "--out-dir slate-<NNN>.json, a --baseline that is missing or not a regular file,"
)

# sha256 of each whitespace-joined ``exit codes:`` entry as rendered at the
# pre-change tree (6f77b9b). Code 2 is pinned with NEW_CLAUSE swapped back to
# OLD_CLAUSE, so the change is proven confined to that one clause.
ENTRY_SHA256 = {
    "0": "0b83d546a28806f3a9256cc5b2c4760aa624d6fe6197571918f526b9ce429922",
    "1": "954db8271eedb8b74fff9937d3e1c077408c17ce40ce1a59cf872ab032ddec7f",
    "2": "b5fffe54006ce37a9aeb5e14c0cab990a9d78c0b066f9167988d70c89b1b54d0",
    "3": "1f110a1faeb2c0375aa85a8afefb4f66baafbc06daf28ca41cc4d7cfd11b7ddf",
    "4": "231676c30485df4a183994c372dadf30bb37dc78d0323b4d779da36ebfd3eb61",
    "5": "a56625382ec683bc0cab40fb34a0ff14716f5e147eb8c9093fc0ce0bd4488b78",
}

ROW2_ANCHOR = "holds fewer than two `slate-<NNN>.json` ticks,"
ROW2_INSERT = "an explicit `--slate` directory holds no `slate-<NNN>.json` tick"
# sha256 / length of the pre-change README exit-code row 2.
ROW2_HEAD_SHA256 = "6a8d07d54555dbe287c8bef54b45c72bda2fb252fdd5517770b23087c6522778"
ROW2_HEAD_LEN = 902

# (length, sha256) of each pre-change verb row with its closing ``|`` stripped.
ROW_HEAD = {
    "dispatch": (1223, "43e282a162006d49548735fd27d96c655b19603d264f85f772b27c8e4fac5b92"),
    "explain": (389, "85471656f5ca21cb7dffae92330dd10c8e1ca89287d7980cf16dae3250faa0ef"),
    "verify": (1797, "42dc1bcdf8871a5cd1c49d9f165d67fcbaa10f05ae05b95a916a3ed1b07d1e5a"),
}
ROW_NEEDLES = ("`watch --out-dir`", "newest", "`resolved newest slate: PATH`")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pla(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, "-m", "proactive_loop", *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
            cwd=str(cwd),
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - only on regression
        pytest.fail(f"`pla {' '.join(args)}` did not return within {TIMEOUT_S}s: {exc}")


def _join(parts: list[str]) -> str:
    """Whitespace-join wrapped help lines, healing a wrap split after a hyphen."""
    return re.sub(r"(\w)- (\w)", r"\1-\2", " ".join(" ".join(parts).split()))


def _exit_entries(help_text: str) -> dict[str, str]:
    assert "\nexit codes:\n" in help_text, help_text[-400:]
    block = help_text[help_text.index("\nexit codes:\n") + 1 :]
    raw: dict[str, list[str]] = {}
    cur: str | None = None
    for line in block.splitlines()[1:]:
        m = re.match(r"^  (\d)  (.*)$", line)
        if m:
            cur = m.group(1)
            raw[cur] = [m.group(2)]
        elif cur is not None and line.startswith("     "):
            raw[cur].append(line.strip())
        elif cur is not None and not line.strip():
            continue
        else:
            cur = None
    return {code: _join(parts) for code, parts in raw.items()}


@pytest.fixture(scope="module")
def entries() -> dict[str, str]:
    proc = _pla(["--help"], REPO)
    assert proc.returncode == 0, (proc.returncode, proc.stderr)
    found = _exit_entries(proc.stdout)
    assert sorted(found) == ["0", "1", "2", "3", "4", "5"], sorted(found)
    return found


def _readme_lines() -> list[str]:
    return README.read_text(encoding="utf-8").splitlines()


def _row2() -> str:
    lines = _readme_lines()
    start = lines.index("### Exit codes")
    rows = [ln for ln in lines[start:] if ln.startswith("| 2 |")]
    assert rows, "README `### Exit codes` table has no `| 2 |` row"
    return rows[0]


def _verb_row(lines: list[str], verb: str) -> str:
    rows = [ln for ln in lines if ln.startswith(f"| `{verb}`")]
    assert len(rows) == 1, (verb, len(rows))
    return rows[0]


def _slate_help(verb: str) -> str:
    parser = build_parser()
    subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    assert subs, "pla parser has no subcommands"
    sub = subs[0].choices[verb]
    for action in sub._actions:
        if "--slate" in action.option_strings:
            return str(action.help or "")
    pytest.fail(f"`pla {verb}` has no --slate option")


def readme_slate_dir_drift(readme_lines: list[str], helps: dict[str, str]) -> list[str]:
    """Verbs whose ``--slate`` help mentions ``watch --out-dir`` but whose README
    table row does not carry `` `watch --out-dir` ``."""
    drift: list[str] = []
    for verb, text in helps.items():
        if "watch --out-dir" not in text:
            continue
        rows = [ln for ln in readme_lines if ln.startswith(f"| `{verb}`")]
        if not rows or "`watch --out-dir`" not in rows[0]:
            drift.append(verb)
    return drift


def test_b1_code2_drops_the_false_not_a_regular_file_claim(entries: dict[str, str]) -> None:
    assert OLD_CLAUSE not in entries["2"], entries["2"]
    assert "a --slate or --baseline that is missing or not a regular file" not in entries["2"]


def test_b2_code2_states_the_true_slate_contract(entries: dict[str, str]) -> None:
    code2 = entries["2"]
    assert NEW_CLAUSE in code2, code2
    assert "--slate" in code2 and "regular file" in code2 and "slate-<NNN>.json" in code2


def test_b3_runtime_agrees_with_the_help(tmp_path: Path) -> None:
    shutil.copytree(FIXTURE, tmp_path / "ws")
    watch = _pla(
        ["watch", "--workspace", "ws", "--max-scans", "1", "--interval", "0",
         "--out-dir", "S", "--state-dir", "st", "--scripted-responses", str(SCRIPT)],
        tmp_path,
    )
    assert watch.returncode == 0, (watch.returncode, watch.stderr)
    assert (tmp_path / "S" / "slate-001.json").is_file(), watch.stderr

    ok = _pla(["explain", "--slate", "S"], tmp_path)
    assert ok.returncode == 0, (ok.returncode, ok.stderr)
    assert "resolved newest slate: " in ok.stderr, ok.stderr

    (tmp_path / "E").mkdir()
    empty = _pla(["explain", "--slate", "E"], tmp_path)
    assert empty.returncode == 2, (empty.returncode, empty.stderr)
    assert "is a directory with no stream slate" in empty.stderr, empty.stderr
    assert empty.stdout == ""

    missing = _pla(["explain", "--slate", "nope"], tmp_path)
    assert missing.returncode == 2, (missing.returncode, missing.stderr)
    assert "slate file not found" in missing.stderr, missing.stderr


def test_b4_every_other_entry_is_unchanged_and_code2_change_is_one_clause(
    entries: dict[str, str],
) -> None:
    for code in ("0", "1", "3", "4", "5"):
        assert _sha(entries[code]) == ENTRY_SHA256[code], (code, entries[code])
    assert entries["2"].count(NEW_CLAUSE) == 1, entries["2"]
    restored = entries["2"].replace(NEW_CLAUSE, OLD_CLAUSE)
    assert _sha(restored) == ENTRY_SHA256["2"], restored


def test_b5_readme_exit_row2_grows_by_the_named_insertion() -> None:
    row = _row2()
    assert ROW2_INSERT in row, row
    assert row.count(ROW2_ANCHOR) == 1, row
    after_anchor = row[row.index(ROW2_ANCHOR) + len(ROW2_ANCHOR) :]
    assert after_anchor.lstrip().startswith(ROW2_INSERT), after_anchor[:160]
    assert len(row) > ROW2_HEAD_LEN
    # Pure insertion: taking the inserted clause back out restores HEAD's row.
    i = row.index(ROW2_INSERT)
    j = i + len(ROW2_INSERT)
    candidates = {
        row[:i] + row[j:],
        row[:i] + row[j:].removeprefix(","),
        row[:i].removesuffix(" ") + row[j:].removeprefix(","),
        row[:i] + row[j:].removeprefix(", "),
        row[:i].removesuffix(" ") + row[j:],
    }
    assert ROW2_HEAD_SHA256 in {_sha(c) for c in candidates}, row


def test_b6_verb_rows_append_the_stream_sentence() -> None:
    lines = _readme_lines()
    for verb in VERBS:
        row = _verb_row(lines, verb)
        length, digest = ROW_HEAD[verb]
        assert _sha(row[:length]) == digest, (verb, row[:200])
        appended = row[length:]
        assert appended.rstrip().endswith("|"), (verb, appended[-80:])
        for needle in ROW_NEEDLES:
            assert needle in appended, (verb, needle, appended)


def test_b7_live_slate_help_and_readme_rows_agree() -> None:
    helps = {verb: _slate_help(verb) for verb in VERBS}
    # Non-vacuous: every verb's live help does name the stream form.
    for verb, text in helps.items():
        assert "watch --out-dir" in text, (verb, text)
    assert readme_slate_dir_drift(_readme_lines(), helps) == []


def test_b7_drift_guard_reports_a_row_missing_the_stream_form() -> None:
    helps = {verb: _slate_help(verb) for verb in VERBS}
    lines = _readme_lines()
    row = _verb_row(lines, "explain")
    stripped = row.replace("`watch --out-dir`", "a stream dir")
    synthetic = [stripped if ln == row else ln for ln in lines]
    assert readme_slate_dir_drift(synthetic, helps) == ["explain"]
    missing_row = [ln for ln in lines if ln != _verb_row(lines, "verify")]
    assert readme_slate_dir_drift(missing_row, helps) == ["verify"]
    assert readme_slate_dir_drift(lines, {"explain": "Path to a slate JSON."}) == []


def _head_blob(rel: str) -> str | None:
    proc = subprocess.run(
        ["git", "show", f"HEAD:{rel}"],
        capture_output=True, text=True, cwd=str(REPO), check=False, timeout=TIMEOUT_S,
    )
    return proc.stdout if proc.returncode == 0 else None


def test_b8_portfolio_intro_and_spec_untouched() -> None:
    head_roadmap = _head_blob("ROADMAP.md")
    if head_roadmap is None or "#412 " in head_roadmap:
        pytest.skip("iter 628 already committed; HEAD now carries this change")
    head_readme = _head_blob("README.md")
    head_spec = _head_blob("SPEC.md")
    assert head_readme is not None and head_spec is not None
    readme = README.read_text(encoding="utf-8")
    assert MARKER in readme and MARKER in head_readme
    cut = readme.index(MARKER)
    assert readme[:cut] == head_readme[: head_readme.index(MARKER)]
    assert (REPO / "SPEC.md").read_text(encoding="utf-8") == head_spec
