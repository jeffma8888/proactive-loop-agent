# Enhancement Roadmap

A maturity/enhancement backlog layered on the shipped **v0.1.1**, grounded in
[`SPEC.md`](SPEC.md). Everything here is a small, self-contained increment
that improves an existing layer — L2 scout perception, L1 loop
execution, L0 resilience/observability, or CLI/DX — without breaking public
contracts. Each iteration selects exactly one row.

Ordering is by leverage on the product's thesis ("a proactivity layer that is
resilient by design"), balanced against blast radius, with one standing
tie-break: an integrity fix (a live docs-vs-code contradiction on a public
repo) outranks a net-new capability. Per-row reasoning lives in that
iteration's `pm.md`; the full verbatim history is in
[`ROADMAP_ARCHIVE.md`](ROADMAP_ARCHIVE.md).

> **This file is an INDEX, kept small.** It grew to 200KB of settled history, which pushed the PM stage past the agent CLI's hard 600-second timeout and stalled the loop (iteration 90 lost all four attempts).
>
> Read [`ROADMAP_ARCHIVE.md`](ROADMAP_ARCHIVE.md) ONLY when you need one specific row's detail; never read it wholesale.
>
> **Maintainers (including automated contributors): keep rows one line and terse.** Put a new row's full reasoning in your iteration's `pm.md`, not here.

_Rows are dropped from this index once shipped, and only once its verbatim text is in `ROADMAP_ARCHIVE.md`: **anything still listed below exists ONLY here, so never drop one without confirming the archive has it.** Shipping and retiring in the SAME commit is ENFORCED, not a convention -- see `settled_rows_needing_retirement`. Shipped rows keep a one-line Done-ledger record below._

| # | Enhancement | Layer | Value | Risk | Source | Status |
|---|-------------|-------|-------|------|--------|--------|
| 121 | **Close the deferred `disallow_any_generics` flag: the 35 bare-generic (`type-arg`) sites** -- per-file split `cli.py` 19, `loop/tools.py` 15, `loop/executor.py` 1; mechanical `dict` -> `dict[str, Any]`. | Typing/hygiene | Med | Low-Med | PM-lead (iter-108, deferred half of row #120) | **SHIPPED -- iter-139** (factory iter 146). The key was DELETED rather than set `true`, so `strict = true` now stands UNQUALIFIED at zero errors under both `mypy src/proactive_loop` and `mypy --strict`; all 35 sites parameterized with NO value type tightened, no new `type: ignore` and no new per-module override. Full rationale lives in iter-139's `pm.md`; the verbatim pre-ship row text is preserved in [`ROADMAP_ARCHIVE.md`](ROADMAP_ARCHIVE.md). This row is deliberately KEPT in the index rather than dropped on ship, because `test_iter115_behavior.py::test_b8_roadmap_row_owns_the_deferred_flag` requires exactly one row #121 here naming both the flag and `type-arg`. |
| 122 | **`PythonVersionDriftCollector` (`kind="python_version_drift"`)** -- would be the 17th collector and only the 2nd RELATIONAL one (`lockfile_drift` is the sole one today): `requires-python`, an optional `.python-version`, and the CI matrix floor are three independently-edited declarations of ONE fact. `tomllib` is stdlib, so NO new dep and `uv.lock` is untouched. CAVEAT measured iter-108: parsing an Actions matrix without PyYAML is a heuristic line scan, so it must emit ONLY when two floors both parse unambiguously AND disagree -- a false drift signal on a stranger's repo is worse than silence. Silent on this repo (`>=3.12` vs matrix floor 3.12, no `.python-version`), so `make demo` is unaffected. | L2 | Med-High | Low-Med | PM scout-A A2 (iter-108) | **QUEUED** |
| 158 | **A re-rooted `--workspace SUB` INVENTS repo-posture findings and leaves the git kinds unscoped** -- measured iter-132 by scout A: under `--workspace src`, `ci_config` emits "no CI configured" and `license` emits "no license file" although `.github/workflows/ci.yml` and `LICENSE` both exist at the root (`license` does not appear in the root scan at all, so re-rooting INVENTS a kind), while `git_commit` stays at full-repo 15 because git discovers the enclosing repo and only its path degrades to the literal workspace string. These are exactly the kinds a user would arm in `--fail-on-kind`. Distinct from #157, which is path SPELLING, not perception SCOPE -- do not bundle them. | L2 | Med | Med | PM scout-A PM-feedback (iter-132) | **QUEUED** |
| 163 | **The remaining root+direct-children duplication is the GATED flavor: `working_tree`'s helper and `git_activity`'s inline block** -- gated = `sorted()` + `(child / ".git").exists()` + dedupe. Both take their cross-repo OUTPUT order FROM the directory order, which is exactly why neither can adopt the permissive walk. | Hygiene/DX | Low | Med | PM scout-B B2 (iter-134) | **QUEUED -- CROSS-FLAVOR FOLD ONLY** (narrowed iter-265; the permissive half shipped as ledger #262). The permissive walk now has ONE definition site, `BaseCollector._dirs_to_scan`, inherited by `git_state` + `git_stash`, so the census is 2 helpers and there is no copy left to guard. What remains is folding `git_activity`'s inline block into `working_tree`'s helper: semantically equal, but "semantically equal" is a judgement call where the permissive merge was a body hash, so it owes its own behavior oracle. Merging gated INTO permissive stays OUT of scope -- it changes the directory SET, not just the order. |
| 165 | **Four MORE collectors build a workspace-relative path inline, in divergent idioms that row #162's guard cannot see** -- measured iter-134: `notes.py` and `todos.py` use `str(file_path.relative_to(root))` with NO `.as_posix()` (backslashes off-POSIX) and no `ValueError` fallback, while `filesystem.py` and `test_posture.py` also omit the fallback, so an outside-root path RAISES and is swallowed to `[]` by the fail-open wrapper -- a whole collector silently empties. Row #162 single-sources only the 6 that had a named helper, by design. CHECK FIRST whether iter-139's CLI-boundary normalization (`_relative_signal_path` in `cli.py`) already makes the posix half moot; if it does, the residual value is the missing fallback only. | Hygiene/DX | Low-Med | Low | PM-lead (iter-134) | **QUEUED -- re-scoped, the scary half is void** (iter-147): all four cited sites DO have the `ValueError` fallback and `git log -S"except ValueError"` returns one commit, the initial implementation, so nothing drifted and the iter-134 measurement was wrong. Residual: `notes.py` / `todos.py` use `str(...)` not `.as_posix()`; `test_posture.py` and `filesystem.py` are defensibly different, not duplicates. |
| 170 | **Prune the armed self-scan gate to the 4 collectors it can fail on** -- `--fail-on-kind` is report-side only (`cli.py`), so 17 collectors run for a verdict only 4 can reach; `--collector` pruning cuts collect 421.6 -> ~285 ms (-29%) at 3 call sites. MUST derive the collector list FROM the armed kinds and pin the two sets equal, or a 5th armed kind goes FAIL-OPEN. | L2/throughput | Low-Med | Med | PM scout-B B2 (iter-141) | **QUEUED -- conditional on a derived-list guard; PRICED iter-147 and still not worth an iteration**: pruning saves 164.41 ms of a 423.84 ms collect (28.2% of the 582.9 ms wall), i.e. 0.16 s absolute, bought with 4 more flags on a gate command that two tests pin byte-for-byte across `make check` and `ci.yml`, plus fail-open risk if a 5th kind is armed without updating the list. The measurement stands; so does the price. |
| 171 | **The 120s BROKEN cliff is steered by a WARM number that reads ~20s low** -- measured iter-141: first-run-in-a-tree 49.98s vs 30.01s warm (1.66x), and post-release runs in a FRESH CLONE while every figure the repo cites about itself is warm. Slice = a `make test-cold` recipe plus correcting the 2-3 warm citations. An INSTRUMENT, not a speed-up; the delta is not yet attributed to bytecode. MEASURED WORSE iter-166: warm is now 60.03s, so the same 1.66x cold ratio projects ~100s against the 120s cliff -- the gap this instrument aims at has doubled. | DX/integrity | Med | Very Low | PM scout-B B3 (iter-141) | **QUEUED** |
| 172 | **Nothing detects a roadmap row that misreports its own ship** -- no `roadmap_ledger_gaps` brake exists here (the sibling `_platform` has one), so SIX rows (#156, #159, #160, #162, #166, #168) read the PRE-ship `SELECTED` while their commits were already in `git log`, none with a Done-ledger line. Repaired by hand in iter-141; the guard is what stops the recurrence. | PM maintenance/integrity | Med | Low | PM-lead (iter-141) | **QUEUED** |
| 182 | **The collector perception depth is not reachable by a user at all (`signals --max-items N`)** -- measured iter-150 by scout A: `todo 30` / `recent_file 20` / `git_commit 15` sit EXACTLY on their collector caps, so 3 of 8 live kinds are silently truncated, and at the cap the shipped `--baseline` ratchet is position-dependent BOTH ways (a 31st TODO sorting last is absent from `--json`; one sorting first EVICTS the tail item). BLOCKING DESIGN QUESTION: the cap lives under FOUR field names (`max_items` x14, `max_files`, `max_commits`, `max_manifests`) and `max_read_bytes` must NOT be touched, so a uniform flag mapping only `max_items` is a LIE for 2 of the 3 saturated kinds. Scope to `signals` only -- raising it for `scan` changes LLM prompt size. Its visibility half (a `capped` field on `--json`/`--summary`) touches a pinned stdout contract and is separable. | CLI/L2 | Med-High | Med | PM scout-A A1+A2 (iter-150) | **QUEUED -- settle the four-field mapping before coding** |
| 184 | **`signals --fail-over N` has had ZERO consumers since iter 145** -- iter-151: the 3 gate sites invoke only `run` and `signals` of 15 verbs, and neither `--fail-over` nor `--baseline` appears in any -- the "advertised but never demonstrated" condition the self-scan step exists to end. A count budget is also the ONLY instrument that can arm the 3 kinds `--fail-on-kind` cannot (non-zero here: red on arrival). TRAPS: `lockfile_drift` is an mtime compare, so re-measure in a FRESH CLONE before pinning N; a 4th gate line joins 3 sites pinned byte-identical by `test_iter102/110/147`. | CI/DX | Med-High | Med | PM scout-B B1 (iter-151) | **QUEUED** |
| 191 | **Per-category autonomy thresholds (`PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0`)** -- `gate()` uses ONE global `auto_dispatch_min_score`, so the only instruments are raising it for everything or forcing approval ALWAYS via `sensitive_categories`. Mirrors iter-30's `PLA_SENSITIVE_CATEGORIES` parser (REPLACE, fail-safe on empty, all-or-nothing on a bad token); default empty = today byte-for-byte. TRAPS: edits the safety boundary AND the pinned `policy --json` narration (`test_iter22` pins `auto_dispatch_threshold`), and must prove a category map can NEVER auto-dispatch a sensitive category. | L2/autonomy | Med-High | Med-High | PM scout-B B3 (iter-155) | **QUEUED -- highest blast radius of the iter-155 slate** |
| 192 | **`run --max-goals N` -- dispatch the top N AUTO_DISPATCH goals, not only the head** -- `_cmd_run` takes the FIRST auto-approved goal and stops (`_cmd_run` in `cli.py`), so on a slate with 3 auto-approved goals the sole autonomous verb acts on one and the user hand-copies the rest into `pla dispatch`. Default 1 keeps every invocation byte-identical. THREE coupled prerequisites, measured iter-156, settle them BEFORE coding: (a) `SPEC.md` says "auto-dispatch **the top** AUTO_DISPATCH goal" and `--dry-run` prints "**the single** goal it WOULD auto-dispatch", so the vision wording bounds this verb and only an operator may widen it; (b) the one-JSON-object `run --json` contract shipped as #186 does not survive N>1 -- decide array vs a `runs: []` wrapper; (c) `examples/scripted_responses.json` holds exactly 8 entries and `ScriptedLLMClient` matches by tag IN ORDER, so a 2nd goal's `plan` call raises `ScriptExhaustedError` -- the bundled driver HARD-FAILS at N=2 and needs new entries in the same commit (the prerequisite shape #152 already paid for once). Distinct from #190, which bounds one run's DEPTH; this bounds a scan's BREADTH | L1/autonomy | Med-High | Med | PM scout-A A1 (iter-156) | **QUEUED -- DISPATCH half only; still blocked on the SPEC wording in (a).** The ACCOUNTING half shipped as #239 (iter 234): `run` now REPORTS the auto-approved goals it skipped, with paste-ready commands, which widens no SPEC wording, needs no 2nd scripted `plan` entry and adds no `run --json` key -- so (a)/(b)/(c) are all still unpaid. |
| 193 | **Ground each goal's `sources` against the signals actually PERCEIVED** -- `CandidateGoal.sources` (`models.py`) is free text the synthesizer prompt asks the model to fill, and nothing verifies one entry corresponds to a signal a collector emitted, so `explain` (`_cmd_explain` in `cli.py`) repeats the model's word for it and a fabricated path is indistinguishable from a real one. Ground truth IS in hand at scan time (`snapshot.signals`), so resolve each source by normalized summary and normalized path. HARD BOUND measured iter-156, do NOT re-derive: the audit surface cannot carry the verdict -- `SPEC.md` closes `explain --json` at "one object of **exactly the 12 keys**" and `test_iter22_behavior.py` + `test_iter72_behavior.py` both pin that set "no more, no fewer", so a 13th key needs an OPERATOR spec amendment. `GoalSlate` also persists no snapshot (`models.py`), and a re-scan at explain time is WRONG (mtime-driven collectors make an unresolved source mean staleness, not fabrication). Report-side and scan-time only; must be conservative -- report unresolved, NEVER delete or downrank a goal -- and the oracle needs a known-GOOD sample that must not be flagged, not only a planted fabrication | L2/trust | Med-High | Med | PM scout-A A3 (iter-156) | **QUEUED -- REPORT-SIDE ONLY; the `explain --json` half is SPEC-FORBIDDEN** |
| 194 | **`scan --suppress FILE` -- let the user retire a goal that keeps coming back** -- nothing in `src/` implements suppression, snoozing or dismissal, so every scan re-synthesizes from scratch and a consciously-declined goal reappears at the same rank forever; `watch`/`diff` can even show it recurring with no way to act. Newline-delimited file (the `--baseline`/`--exclude-path` precedent); identity by normalized TITLE, never `CandidateGoal.id` (`_new_id()` is fresh every scan, so an id-keyed file is dead on arrival). BLOCKING DESIGN QUESTION, settle in this row first: `--top` is a VIEW filter (`cli.py`, "the persisted slate is ALWAYS complete -- the file is the record, stdout is the view") while `--collector` is an INPUT filter, and suppression only earns an iteration if it reaches the gate so `run` cannot auto-dispatch a suppressed goal -- which is the INPUT reading, i.e. the written slate stops recording what was perceived. Also do not spell it `--suppress` bare: this verb already carries TWO suppressions at the SIGNAL layer (`--exclude-path` by LOCATION, `--baseline` by INSTANCE, both in `cli.py`). Needs a refresh rule or it decays into a blindfold, silently (#161's objection); a `suppressed: N` trailer count is the cheap mitigation | L2/UX | High | Med | PM scout-A A2 (iter-156) | **QUEUED -- settle VIEW-vs-INPUT and the flag name before any code** |
| 210 | **The other seven `os.walk` collectors still each re-walk the tree, and the `Path.stat` fan-out is a SEPARATE seam** -- iter-171 shipped `collectors/dir_source.py` converting only `dependencies` + `lockfile_drift` (13 traversals -> 12). BATCH 2 iter-183: `secret_file` + `test_posture` (hits 1 -> 3). BATCH 3 iter-237: `merge_conflict` + `broken_link` (hits 3 -> 5, misses 1; **10 physical traversals -> 8** per `cli._collect`; both KEEP `_is_hidden` for FILES). FOUR remain -- `syntax_error` + `large_file` convertible, `notes`/`todos` BLOCKED on #178. Batch-4 traps: rewrite `syntax_error`'s degrade-to-[] monkeypatch on its walk seam (`test_iter77_behavior.py`); `large_file` keeps `_is_hidden`, drops only `_SKIP_DIRS`; LOWER `WALK_BUDGET` (`test_iter192_behavior.py`) to the measured count in the SAME commit, since `test_iter193`'s ratchet has ZERO slack; and in THAT SAME commit correct `dir_source.py`, still pricing this seam at 13 traversals / "roughly a third of the scan" on a PRE-module 3,000-file workspace (6 walks / 3.1% here, iters 232+238) -- state BOTH populations and bind any prose integer to the published `WALK_BUDGET`, never to a live walk (that oracle passes only on this machine and dies in the fresh-clone preship). `filesystem.py` is EXCLUDED by design (recency). Do NOT bundle the `Path.stat` seam. | L2/throughput | Med | Low-Med | PM-lead (iter-171, deferred half of #209) | **QUEUED -- batch 3 of 4 shipped iter-237; convert in small batches, never nine in one commit** |
| 212 | **`run`/`dispatch --allow-tool NAME` -- narrow the ACT sandbox for one dispatch** -- the autonomy contract gates only WHETHER a goal runs; every dispatched run then gets the identical full 14-tool sandbox, `remove_file` and `move_file` included. Measured absent iter-174 (five spellings, 0 hits in `src/`+`tests/`, two-sided against `write_file`'s 156). TWO TRAPS: `resume` is the second `ToolRegistry(` site (`cli.py`) and rebuilds from the checkpoint, so the allowlist MUST persist through `_write_meta`/`_read_meta` in the SAME commit -- a safety flag that silently stops applying is worse than none; and the narrowing must live on the INSTANCE, since `tool_names()` feeds the drift-guarded `pla tools` catalog. Full pricing in iter-174's `pm.md`. | L1/autonomy | High | Med | PM scout-A A3 (iter-174) | **QUEUED -- deferred from iter-174 on a measured `stage-budget: WARN` (engineer 600.0s median, 0.0s headroom): a 2-file coupled edit threading a parameter through `_execute_goal`'s 3 call sites.** |
| 218 | **The suite is not environment-hermetic: one exported `PLA_*` knob reds a clean checkout** -- GENERAL (conftest) half only; the measured 3-module slice shipped as row #219 (iter-181). RE-MEASURED iter-181: `PLA_SENSITIVE_CATEGORIES=career uv run pytest` still exits 1 with **13 failed across 9 modules** #219 never touched (`test_cli_integration`, `test_iter06/12/24/27/34/56/62/163`), while `PLA_AUTO_DISPATCH_MIN_SCORE` is now fully CLOSED (3 failed -> 0) -- so the residual defect is ONE knob, 13 tests, 9 modules, and this row's original "3 failed" was simply the one reproduction its author ran. There is NO `tests/conftest.py`, so nothing strips the namespace `config.py` builds every name from (`ENV_PREFIX = "PLA_"`); 12 modules call `Settings.from_env(` and 99 invoke `main()`, so per-call-site fixes cannot cover it. CI is green only because a runner exports no `PLA_*`, while `README.md` PUBLISHES the trigger as the supported config surface. MEASURED BLOCKER, and why iters 180 AND 181 both took a smaller bite: a `tests/conftest.py` escapes every corpus guard whose domain is `TESTS_DIR.glob("test_*.py")`, and an anchored census now finds **8 such sites across 6 modules** (`test_iter108`, `test_iter149`, `test_iter150`, `test_iter159`, `test_iter177`, plus `test_iter185` added by #219 itself), on top of retiring the explicit pin `test_iter159` `test_b7_no_conftest_was_added`. The honest slice is a coupled commit (new conftest + extend those 8 sites + retire that pin), not "one new file that touches no product code". | L0/suite | High | Med | PM scout-B B1 (iter-180) | **QUEUED -- general (conftest) half, RE-SCOPED iter-181** after row #219 shipped the measured 3-module slice; deferred again on a measured `stage-budget: WARN` (engineer 600.0s median, 0.0s headroom). Price the 8-site + pin edit before starting. |
| 232 | **`test_catalog_has_sixteen_entries` asserts 17** -- measured iter-197: `tests/test_iter57_helpers.py` carries the count in its FUNCTION NAME while its body asserts `len(_COLLECTOR_CATALOG) == 17` and `len(all_collectors()) == 17`, so the name is stale against its own assertion and misreports the collector roster to anyone grepping test names. Rename only; the assertions are correct. Same class as the spelled-out-count ripple priced in iter-197's `pm.md`. | test integrity | Low | Very Low | PM-lead (iter-197) | **QUEUED** |
| 302 | **Two independent git children wait in SERIES inside `cli._collect`: `git_activity` + `working_tree` = 43.5 of the fixture's 49.7 ms scan (88%)** -- measured iter-465 and re-measured iter-471 by scout B (`--timings`: each spawns ONE ~20 ms child, 0.4 ms Python around it). Slice: an optional `BaseCollector.prefetch(root)` hook the two git collectors implement as `Popen`; `cli._collect` calls every `prefetch` before the serial loop, each `_collect` then `communicate()`s; output byte-identical; the "rows sum to TOTAL" wording changes in the same commit. DESIGN CALL FIRST: the product's first intra-scan concurrency; durations are barred from stdout, so the suite can prove only that output did not change. | L2 | Med | Med | PM scout-B B2 (iter-471) | **QUEUED** |

## Done ledger (one terse line per row recorded since iter-132 -- NOT every shipped row)

A line records that a row SHIPPED, not that the archive holds its text (that happens on retirement); keep rows terse. **A row's cited iteration tag is the tag that appears VERBATIM in the shipping commit's subject** -- spell it `(foundry iter N)` exactly as `git log --format=%s` does, never a second private counter. `tests/test_iter218_behavior.py` reds a cited tag that resolves to no commit subject; the newest row alone is exempt. Oldest bullets RELOCATE into `ROADMAP_ARCHIVE.md` as this file tightens, and `tests/test_roadmap_ledger_conservation.py` reds a row recorded in neither document or in both.

- #168 signals --fail-over N: a count-budget exit gate (iter 138, factory iter 145, 004f037)
- #215 `SPEC.md` §4.1/§4.5 gain an oracle bound to the live registries + 4 omissions (iter 178, factory iter 182)
- #219 3 modules clear PLA_* (iter 181, factory iter 185)
- #185 Demo persists its snapshot (iter 182, factory iter 186)
- #220 secret_file + test_posture read the shared dirent listing (iter 183, factory iter 187)
- #221 CODE5_PRODUCERS from cli.py (iter 184, factory iter 188)
- #223 README links 4 companion docs (iter 185, factory iter 189)
- #224 scan --json (iters 187-188, factory iter 190)
- #225 Per-scan work-budget oracle: walk/parse/spawn caps (iter 189, factory iter 191)
- #178 notes + todos import one walk-prune policy (iter 190, factory iter 192)
- #226 SPEC §2 counts (iter 191, factory iter 193)
- #136 _out_dir_guard rejections pinned (iter 192, factory iter 194)
- #227 make demo publishes run.json, graded by examples/check_run.py (iter 193, factory iter 195)
- #228 check_run.py grades the persisted checkpoint's run_id/status (iter 194, factory iter 196)
- #229 _log_absorbed on BaseCollector (iter 195, factory iter 197)
- #230 base.py counts = all_collectors() (iter 196, factory iter 198)
- #233 dispatch --dry-run previews (iter 198, factory iter 200)
- #222 README exit-code preamble names `pla --help` (iter 227, factory iter 201)
- #151 `_read_meta` names a bad `meta.json` (iter 228, factory iter 202)
- #234 broken_link masks destination (iter 229, factory iter 203)
- #235 make demo publishes the autonomy audit; check_autonomy.py grades it (iter 230, factory iter 204)
- #236 Budget the two seams #225 left open: Path.stat fan-out and read_text decodes (foundry iter 231)
- #237 cli.py module docstring names the live verb count; partial 15-of-17 roster dropped (foundry iter 232)
- #238 scan --exclude-path: the perception INPUT filter reaches the synthesis verb (foundry iter 233)
- #239 run reports the AUTO_DISPATCH goals it skipped, with paste-ready commands (foundry iter 234)
- #240 Relocate the settled Done-ledger tail to the archive under a conservation guard (foundry iter 235)
- #241 Paste-ready dispatch commands carry an absolute --slate path (foundry iter 236)
- #242 merge_conflict + broken_link read the shared dirent listing; 6 collectors share 1 walk (foundry iter 237)
- #243 todos gates its checkbox pass on the \[\s\] subpattern _CHECKBOX_RE requires (foundry iter 238)
- #244 Ledger tags: git vocab (foundry iter 239)
- #245 pla policy --check-goal gates a named goal; no slate/LLM/workspace (foundry iter 240)
- #117 Packaging oracle: `[project.scripts]` imports `cli.main` (foundry iter 241)
- #246 run --json lists deferred AUTO_DISPATCH goals as a seventh key (foundry iter 242)
- #247 Live index cites evidence by path+symbol; line anchors banned (foundry iter 244)
- #248 run --collector NAME scopes perception (foundry iter 245)
- #249 run --exclude-path GLOB narrows autonomous perception by path (foundry iter 249)
- #250 Spelled subparser counts in cli.py bound to the live roster (foundry iter 250)
- #251 Exit 1 gate-unproven producer named in epilog (foundry iter 251)
- #252 run --baseline (foundry iter 252)
- #253 README: setup/clean (foundry iter 253)
- #254 Graded gates budget signals via pla signals --fail-over (foundry iter 254)
- #255 atomic_write_text dedupes copies (foundry iter 255)
- #256 SPEC: 9 flags (foundry iter 256)
- #257 run refuses an aliased --baseline/--snapshot pair (foundry iter 257)
- #258 snapshot paths absolute (foundry iter 258)
- #259 `filterwarnings = ["error"]`: warnings red the build (foundry iter 259)
- #260 The published test floor rises 5,400 -> 5,500 at every carrier that pins it, under a two-sided census oracle naming the carrier set (foundry iter 260)
- #261 todos + large_file + syntax_error read the shared dirent listing; test floor 5,500 -> 5,600 (foundry iter 263)
- #161 `--baseline`'s first consumer: `make check` + CI round-trip a snapshot (foundry iter 264)
- #262 One `_dirs_to_scan` on `BaseCollector` (foundry iter 265)
- #263 `EXPECTED_ADDOPTS` defined once; duplicate-literal guard retires (foundry iter 266)
- #264 The published test floor rises 5,600 -> 5,700 at every carrier that pins it (foundry iter 269)
- #265 mypy covers check_* (foundry iter 276)
- #266 Bare make prints help (foundry iter 277)
- #267 Test floor rises 5,700 -> 5,800 (foundry iter 281)
- #268 Position-keyed roadmap fixtures retire (foundry iter 283)
- #269 `run --max-iterations` / `--max-llm-calls`: the L1 loop budget becomes settable per invocation, reusing the shipped `_positive_int` parse-time validator (foundry iter 284)
- #270 `SPEC.md` settled §4.2 provider contract moved to new tracked `SPEC_ARCHIVE.md`, retiring row #179; floor 5,800 -> 5,900 (foundry iter 288)
- #272 `diff`/`trend --dir` refusals hint `pla watch --out-dir` (foundry iter 289)
- #273 one `_resolve_write_target` write guard (foundry iter 290)
- #274 One _emit seam (foundry iter 291)
- #231 `SPEC.md` §2 layout fence names every tracked top-level entry and `Makefile` recipe (foundry iter 292)
- #275 Floor census learns `AUTO_REGENERATED_LOGS` (foundry iter 293)
- #276 make clone-check (foundry iter 294)
- #277 _OPENAI_SHAPED shared (foundry iter 295)
- #278 One `_peek_file` serves `_head_file` / `_tail_file` (foundry iter 296)
- #279 meta keeps budget (foundry iter 297)
- #280 Scripted provider sans script: `hint:` names the bundled script (foundry iter 299)
- #281 One missing-workspace guard, 4 verbs (foundry iter 300)
- #271 `headroom_report` publishes `binding_at` + `binding_headroom` (foundry iter 301)
- #283 verify goals-less --slate refusal (foundry iter 302)
- #284 Registry/version freeze guard: 16 copies retired to 6, body-hash census ratchets (foundry iter 303)
- #285 The lone worktree-keyed `src/` ban retires; a corpus ratchet keeps it out (foundry iter 304)
- #286 `addopts` gains `--dist worksteal`; its exact-value pins move with it (foundry iter 305)
- #287 README `DIRECTIONS.md` description corrected (foundry iter 306)
- #282 Test floor rises 5,900 -> 6,000 at all eight carriers; the collected-item window reopens (foundry iter 307)
- #288 `resume` notes on spent L1 bounds + hint on missing provider config (foundry iter 308)
- #289 `DISPATCHED_RUN_KEYS` defined once in `test_iter158_behavior.py` (foundry iter 309)
- #290 `SPEC.md` §4.6 `Makefile` bullet names every target, two-sided (foundry iter 310)
- #291 41 duplicate version-freeze tests retire; 6092 -> 6051, ratchet 38 -> 21, headroom 6 -> 47 (foundry iter 312)
- #292 `git_activity`/`working_tree` skip root `git` spawn sans repo (foundry iter 313)
- #293 `runs --summary`: count, status histogram, resilience sums (foundry iter 314)
- #294 `test_iter270::test_b7` re-anchors on the 6-item gauge; the 20-item hand-off wall retires (foundry iter 315)
- #295 Every slate verb refuses a goals-less object via `_load_slate`; `verify`'s pre-check retires (foundry iter 316)
- #296 `pyproject.toml` gains `[project.urls]`, `classifiers`, `keywords` (foundry iter 317)
- #297 Rows #273-#278 shrink to stubs, full text archived verbatim (foundry iter 318)
- #298 `diff --fail-on-change` exits 5 on any goal change; 8 dups fund it (foundry iter 319)
- #109 SPEC.md size-guard row SUPERSEDED: test_iter255 SPEC_CEILING_AFTER_SLICE=95_500 (#179/#270) (foundry iter 320)
- #300 `run --max-seconds N` / `PLA_MAX_SECONDS`: L1 wall-clock cap; SPEC 4.3 bullets -> SPEC_ARCHIVE.md (foundry iter 321)
- #301 One `_console_script` helper in test_iter158, imported by 26 modules (foundry iter 322)
- #299 syntax_error trusts a valid PEP 552 pyc header, skips compile(): -106 of 666 ms, -16% not -55% (foundry iter 323)
- #303 SPEC 4.1 syntax_error bullet states the PEP 552 pyc skip, bound to _pyc_says_ok; 3 dups retire (foundry iter 324)
- #304 dir_source docstring: 5 walks bound to WALK_BUDGET; text_source verbatim (foundry iter 325)
- #305 CI test job: timeout-minutes 20; ratchet pins untimed subprocess sites at 39 tests/, 0 src/ (foundry iter 326)
- #306 make check + CI re-scan the fixture, diff --fail-on-change vs demo slate: determinism gate (foundry iter 327)
- #307 _pyc_says_ok trusts pytest-rewritten pyc (foundry iter 327)
- #308 pyc: dotted pytest (foundry iter 327)
- #309 `python -m proactive_loop` delegates to cli.main (foundry iter 327)
- #310 watch --json per tick (foundry iter 327)
- #311 Cap the xdist pool: --maxprocesses=8 in addopts (foundry iter 327)
- #312 conflict prefilter (foundry iter 327)
- #313 README transparency arc unified (foundry iter 327)
- #314 SPEC: collectors JSON (foundry iter 327)
- #315 13 _run(argv, capsys) copies -> 1 (foundry iter 327)
- #316 _registry(tmp_path) 12 copies -> 1 (foundry iter 327)
- #317 make hooks: pre-commit hook (foundry iter 327)
- #318 `check_runs_summary.py` grades `runs --summary --json` (foundry iter 327)
- #319 _ITERDIR_CACHE lists (foundry iter 327)
- #320 todos: finditer (foundry iter 327)
- #321 README documents two check scripts (foundry iter 327)
- #322 runs --goal TITLE: case-insensitive (foundry iter 327)
- #323 README: check_dispatch.py (foundry iter 327)
- #324 mypy: count-free (foundry iter 327)
- #325 Out-of-range PLA_* env value: one-line error naming it (foundry iter 327)
- #326 make check + CI replay the demo snapshot via scan --from-snapshot, diff --fail-on-change vs demo slate (foundry iter 327)
- #327 resume done: 0 LLM calls (foundry iter 327)
- #328 todos: find seeds match (foundry iter 327)
- #329 README: replay pair (foundry iter 327)
- #330 `trend --fail-on-persist N`: exit 5 on a persistent title (foundry iter 327)
- #331 demo re-runs green (foundry iter 327)
- #332 `resume` lists a run's artifacts like `runs` (foundry iter 327)
- #333 `watch --out-dir` restart continues tick numbering (foundry iter 327)
- #334 broken_link masks code spans only on link lines (foundry iter 327)
- #335 README: a restarted `watch --out-dir` continues its stream (foundry iter 327)
- #336 demo stamps mtimes NOW (foundry iter 327)
- #337 5 verbs use _emit (foundry iter 327)
- #338 content memos key on sha256[:16], not blake2b (foundry iter 327)
- #339 README shows all 8 `make check` pla gates; bound to the recipe (foundry iter 327)
- #340 `run --skip-done`: skip goals with a `done` run (foundry iter 327)
- #341 `runs --state-dir <file>` exits 2 like `run` (foundry iter 327)
- #342 `watch --out-dir` exits 1 on a slate write fault (foundry iter 327)
- #343 `run --skip-done` all-skipped tail names the skip (foundry iter 327)
- #344 `Field(allow_inf_nan=False)` replaces config.py's +inf validators (foundry iter 327)
- #345 `pla --help` exit 1/2 text fixed (foundry iter 327)
- #346 `run --decline FILE`: listed titles never auto-dispatch (foundry iter 327)
- #347 State files use UTF-8: no `LC_ALL=C` crash (foundry iter 327)
- #348 `.python-version` = 3.12: fresh clone runs a CI-graded leg (foundry iter 327)
- #349 `run --decline` strips a UTF-8 BOM (foundry iter 327)
- #350 skip-done/prune read only checkpoints (foundry iter 327)
- #351 `dispatch --title TITLE` picks a slate goal by normalized title (foundry iter 327)
- #352 Non-UTF-8 slate/checkpoint `error:` names its file (foundry iter 327)
- #353 Pasteable dispatch hints use `--title` if unique (foundry iter 327)
- #354 --collector errors patch-stable (foundry iter 327)
- #355 dispatch/resume share report end (foundry iter 327)
- #356 Exit-2 help: 3 flags (foundry iter 327)
- #357 `runs --older-than DAYS`: age filter (foundry iter 327)
- #358 watch --interval > cap: exit 2 (foundry iter 327)
- #359 `runs --json` rows carry `created_at` (foundry iter 327)
- #360 list/search/find_files share `_resolve_dir_root` (foundry iter 327)
- #361 `runs` counts artifacts in one `os.scandir` walk (foundry iter 327)
- #362 README `-v`/`-vv` prose: real emitters (foundry iter 327)
- #363 L0 backoff saturates at the cap, never OverflowError (foundry iter 327)
- #364 runs --json rows carry run_dir (foundry iter 327)
- #365 _record_artifact owns dedupe (foundry iter 327)
- #366 `runs` filters on one checkpoint load, before meta/walk (foundry iter 327)
- #367 `runs --help`: every filter names the flags it composes with (foundry iter 327)
- #368 Layout: meta keys (foundry iter 327)
- #369 Retry delay saturates at `TIMEOUT_MAX` (foundry iter 327)
- #370 runs: hidden count (foundry iter 327)
- #371 `explain` without `--slate` reads `<state-dir>/slate.json` (foundry iter 327)
- #372 _read_rooted_text owns reads (foundry iter 327)
- #373 SPEC `explain`: `--slate` is optional (foundry iter 327)
- #374 `trace` without `--run-dir` traces the newest run (foundry iter 327)
- #375 `trace`/`resume --run-dir <file>`: not a directory (foundry iter 327)
- #376 Bad `--scripted-responses` file: error names it (foundry iter 327)
- #377 4 more tails use _emit (foundry iter 327)
- #378 Live-count collection memoized per process (foundry iter 327)
- #379 README CLI rows name every verb flag (foundry iter 327)
- #380 dispatch: default slate (foundry iter 327)
- #381 Empty --workspace: exit 2 (foundry iter 327)
- #382 `_ranked_pairs` shared (foundry iter 327)
- #383 listed pycs only (foundry iter 327)
- #384 flags after verb (foundry iter 327)
- #385 Empty path: exit 2 (foundry iter 327)
- #386 demo: default slate (foundry iter 327)
- #387 Floor 6,000 -> 6,100; 13 harnesses collected (foundry iter 327)
- #388 syntax_error memoizes pyc vouches (foundry iter 327)
- #389 README names cross-scan memos (foundry iter 327)
- #390 README scopes pyc memo limit (foundry iter 327)
- #391 Ctrl-C: exit 130 (foundry iter 327)
- #392 runs' id as --run-dir (foundry iter 327)
- #393 runs/prune: one filter (foundry iter 327)
- #394 253 b6 arms: own tests (foundry iter 327)
- #395 pyc probe: os.read (foundry iter 327)
- #396 --help names Ctrl-C 130 (foundry iter 327)
- #397 resume: cwd-safe (foundry iter 327)
- #398 hints keep --state-dir (foundry iter 327)
- #399 FIFO memo: one helper (foundry iter 327)
- #400 retire 35,428 ratchet (foundry iter 327)
- #401 LLM-call cap: soft by one (foundry iter 327)
- #402 watch --exclude-path (foundry iter 327)
- #403 resume: absolute workspace (foundry iter 327)
- #404 signals --from-snapshot (foundry iter 327)
- #405 exclude-path: one helper (foundry iter 327)
- #406 CHECK prompt: capped observation (foundry iter 327)
