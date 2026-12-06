"""Black-box behavior tests for foundry iteration 627 -- ``search_files`` clips
each rendered hit line to a 200-char window around its first match.

A grep hit is a pointer, not a reader: before this change one hit on a
single-line minified bundle rendered the whole 1.2 MB line into the
observation (and so into every checkpoint save). Now a hit line longer than
200 chars renders as a 200-char window that keeps the first (case-insensitive)
match visible, with ``...`` on each cut side. Short lines, line numbers,
ordering, the 50-hit cap and its trailer are unchanged, and the *matching*
decision still scans the full line.

Written from the PM spec only; drives the public ``ToolRegistry.execute``
surface and asserts observable output. Does not read ``src/``.
"""

from __future__ import annotations

from pathlib import Path

from proactive_loop.loop.tools import ToolRegistry

CAP = 200
# "..." on at most two sides.
ELLIPSES = 6


def _registry(tmp_path: Path) -> tuple[ToolRegistry, Path]:
    ws = tmp_path / "workspace"
    art = tmp_path / "artifacts"
    ws.mkdir()
    art.mkdir()
    return ToolRegistry(workspace_root=ws, artifacts_dir=art), ws


def _search(reg: ToolRegistry, query: str) -> str:
    return reg.execute("search_files", {"query": query, "path": "."})


def _expected_hit(rel: str, n: int, line: str, query: str) -> str:
    """The spec's rendering formula, verbatim."""
    prefix = f"{rel}:{n}: "
    if len(line) <= CAP:
        return prefix + line
    i = line.lower().find(query.lower())
    s = max(0, min(i - max(0, (CAP - len(query)) // 2), len(line) - CAP))
    return (
        prefix
        + ("..." if s > 0 else "")
        + line[s : s + CAP]
        + ("..." if s + CAP < len(line) else "")
    )


def test_b1_short_and_exact_cap_lines_render_unchanged(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    short = "a short needle line"
    exact = "needle" + "x" * (CAP - 6)
    assert len(exact) == CAP
    (ws / "a.txt").write_text(short + "\n" + exact + "\n", encoding="utf-8")
    obs = _search(reg, "needle")
    assert obs.split("\n") == [f"a.txt:1: {short}", f"a.txt:2: {exact}"]
    assert "..." not in obs


def test_b2_201_char_line_gets_trailing_ellipsis_only(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    line = "needle" + "x" * 195
    assert len(line) == CAP + 1
    (ws / "a.txt").write_text(line + "\n", encoding="utf-8")
    obs = _search(reg, "needle")
    assert obs == "a.txt:1: " + line[:CAP] + "..."
    assert obs == _expected_hit("a.txt", 1, line, "needle")


def test_b3_deep_match_window_contains_query_case_insensitively(
    tmp_path: Path,
) -> None:
    reg, ws = _registry(tmp_path)
    line = "a" * 5000 + "NEEDLE" + "b" * 5000
    (ws / "deep.txt").write_text(line + "\n", encoding="utf-8")
    obs = _search(reg, "needle")
    prefix = "deep.txt:1: "
    assert obs.startswith(prefix + "...")
    assert obs.endswith("...")
    body = obs[len(prefix) + 3 : -3]
    assert len(body) == CAP
    assert "NEEDLE" in body
    assert body in line
    assert obs == _expected_hit("deep.txt", 1, line, "needle")


def test_b4_match_near_end_clamps_window_to_line_end(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    line = "q" * 3000 + "needle" + "Z"
    (ws / "end.txt").write_text(line + "\n", encoding="utf-8")
    obs = _search(reg, "needle")
    prefix = "end.txt:1: "
    assert obs.startswith(prefix + "...")
    assert not obs.endswith("...")
    assert obs.endswith("Z")
    assert obs == prefix + "..." + line[len(line) - CAP :]
    assert obs == _expected_hit("end.txt", 1, line, "needle")


def test_b5_minified_bundle_observation_is_bounded(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    line = "v" * 600_000 + "needle" + "w" * (1_200_001 - 600_006)
    assert len(line) == 1_200_001
    (ws / "bundle.min.js").write_text(line, encoding="utf-8")
    obs = _search(reg, "needle")
    assert len(obs) <= len("bundle.min.js:1: ") + CAP + ELLIPSES
    assert obs.startswith("bundle.min.js:1: ...")
    assert "needle" in obs


def test_b6_truncation_is_per_hit_with_correct_line_numbers(
    tmp_path: Path,
) -> None:
    reg, ws = _registry(tmp_path)
    long1 = "needle" + "#" * 900
    short = "middle needle"
    long2 = "%" * 900 + "needle"
    (ws / "two.txt").write_text(
        "\n".join(["nothing here", long1, short, long2]) + "\n", encoding="utf-8"
    )
    hits = _search(reg, "needle").split("\n")
    assert len(hits) == 3
    assert hits[0].startswith("two.txt:2: needle")
    assert hits[1] == f"two.txt:3: {short}"
    assert hits[2].startswith("two.txt:4: ...")
    for hit, (n, line) in zip(hits, [(2, long1), (3, short), (4, long2)]):
        assert hit == _expected_hit("two.txt", n, line, "needle")
        assert len(hit) <= len(f"two.txt:{n}: ") + CAP + ELLIPSES


def test_b7_fifty_hit_cap_and_trailer_unchanged_with_long_lines(
    tmp_path: Path,
) -> None:
    reg, ws = _registry(tmp_path)
    lines = [f"needle{i:03d}" + "x" * (300 - 9) for i in range(60)]
    assert all(len(line) == 300 for line in lines)
    (ws / "many.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = _search(reg, "needle").split("\n")
    assert out[-1] == "... (truncated at 50 matches)"
    hits = out[:-1]
    assert len(hits) == 50
    for n, hit in enumerate(hits, start=1):
        prefix = f"many.txt:{n}: "
        assert hit.startswith(prefix + f"needle{n - 1:03d}")
        assert len(hit) <= len(prefix) + CAP + ELLIPSES
        assert hit == _expected_hit("many.txt", n, lines[n - 1], "needle")


def test_b7_ordering_no_match_and_error_strings_unchanged(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    (ws / "b.txt").write_text("needle " + "y" * 400 + "\n", encoding="utf-8")
    (ws / "a.txt").write_text("needle short\n", encoding="utf-8")
    hits = _search(reg, "needle").split("\n")
    assert [h.split(":", 2)[:2] for h in hits] == [["a.txt", "1"], ["b.txt", "1"]]
    assert _search(reg, "zzz_absent") == "(no matches for 'zzz_absent')"
    missing = reg.execute("search_files", {"path": "."})
    assert missing == "error: search_files requires a non-empty 'query'", missing


def test_b8_match_far_past_cap_is_still_found(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    line = "." * 150_000 + "Needle" + "." * 50
    (ws / "far.txt").write_text(line + "\n", encoding="utf-8")
    obs = _search(reg, "nEEdle")
    assert obs != "(no matches for 'nEEdle')"
    assert obs.startswith("far.txt:1: ...")
    assert "Needle" in obs
    assert obs == _expected_hit("far.txt", 1, line, "nEEdle")


def test_b9_repeated_calls_are_byte_identical(tmp_path: Path) -> None:
    reg, ws = _registry(tmp_path)
    (ws / "d.txt").write_text(
        "k" * 2000 + "needle" + "k" * 2000 + "\nneedle short\n", encoding="utf-8"
    )
    first = _search(reg, "needle")
    second = _search(reg, "needle")
    assert first == second
    assert len(first.split("\n")) == 2
