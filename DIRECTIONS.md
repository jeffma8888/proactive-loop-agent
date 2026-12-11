# Foundry directions

foundry directions -- proactive-loop-agent
  iter-640
    lenses: performance-and-throughput (HEAD ddaa9c8, .venv 3.12.7), narrative-and-docs (HEAD ddaa9c8, .venv 3.12.7)
    - Candidate A1 -- todos and test_posture stop calling `Path.relative_to` on every candidate file
    - Candidate A2 -- one content digest per file per scan, shared by todos and merge_conflict
    - Candidate A3 -- the `make check` / CI self-scan `--fail-on-kind` gate runs only the 4 collectors it arms
    - Candidate B1 -- README's control-character paragraph names only `pla signals`, though iters 637-639 made trace, runs, runs --prune and explain escape too, under a different TAB rule
    - Candidate B2 -- README's env table says `PLA_WORKSPACE_ROOT` stands in for `--workspace` with default `.`, but `--workspace` is REQUIRED and the env var is never consulted
    - Candidate B3 -- README says "perception honors the same workspace boundary the ACT sandbox enforces", but `large_file` and `recent_files` still report an outside file through a symlink
    winner: A1
    ship: pending (not yet decided)
  iter-639
    lenses: simplification-and-deletion (HEAD 4178108, .venv 3.12.7), performance-and-throughput
    - Candidate A0 -- OPERATOR PIN: `pla runs`, `runs --prune` and `pla explain` show workspace-derived strings through `_printable` with TAB folded
    - Candidate A1 -- `_cmd_signals` reads its own parser's attributes as `args.X`, deleting 10 duplicate `getattr(args, X, default)` fallbacks
    - Candidate A2 -- `diff --old/--new` routes through `_resolve_slate_arg(path, explicit=False)`, deleting the last two pasted `slate file not found` guards
    - Candidate A -- OPERATOR PIN: `pla runs` / `runs --prune` / `pla explain` escape workspace-derived control bytes
    - Candidate B1 -- todos and test_posture stop calling `Path.relative_to` on every candidate file (~11% of the warm tick)
    - Candidate B2 -- one content digest per file per scan, shared by todos and merge_conflict (~5% of the warm tick)
    winner: A0
    ship: PUSHED ddaa9c8
  iter-638
    lenses: integration-and-adoption (HEAD ea2d712), simplification-and-deletion (HEAD ea2d712, .venv 3.12.7)
    - Candidate A1 -- (OPERATOR PIN 2026-12-10, un-retired) human `pla trace` / `pla runs` show `goal.id`, `run_dir.name` and the `tracing newest run:` path through `_printable`
    - Candidate A2 -- `scan` / `run` / `signals` / `watch` fall back to `PLA_WORKSPACE_ROOT` when `--workspace` is omitted (re-proposal of 637 B3, which lost to a security fix, not on merit)
    - Candidate A3 -- `watch --jsonl`: one compact JSON object per tick per line, so a long-lived monitor's stdout is consumable line by line (re-proposal of 637 B2, which lost to the same security fix)
    - Candidate B1 -- (OPERATOR PIN 2026-12-10, un-retired) human `pla trace` / `pla runs` show `goal.id`, `run_dir.name` and the `tracing newest run:` path through `_printable`
    - Candidate B2 -- one `base.admissible(st, full, root, max_bytes)` predicate replaces the 3-clause skip pasted at 4 content-read sites (re-proposal of 632 B1 / 633 A1)
    - Candidate B3 -- `_cmd_signals` reads its own parser's attributes as `args.X`, deleting 10 defensive `getattr(args, X, default)` fallbacks (re-proposal of 633 A3)
    winner: A1
    ship: PUSHED 4178108
  iter-637
    lenses: unknown
    - Candidate A1 -- `ContextSignal.summary` is still unbounded, so one long source line becomes a 5 KB "one-line" summary in `signals`, `--snapshot` and `--baseline` (re-proposal of iter 631 A2)
    - Candidate A2 -- `pla trace` prints raw terminal control bytes from ACT tool observations (workspace file content), because iter 632's `_printable` covers only the human `signals` view
    - Candidate A3 -- `pla explain` prints raw control bytes from slate goal fields (title, sources, first steps), so a foreign `--slate` file or a live model echoing workspace text can drive the terminal
    - Candidate B1 -- `watch --out-dir` also writes each tick's perception as `snapshot-<NNN>.json`, so `verify --slate DIR` can be checked against what that tick actually saw
    - Candidate B2 -- `watch --json` prints each tick as ONE compact line (JSON Lines), the shape a long-lived monitor's consumers read
    - Candidate B3 -- `scan`/`run`/`signals`/`watch` fall back to `PLA_WORKSPACE_ROOT` when `--workspace` is omitted, as README's env table already promises
    winner: A2
    ship: PUSHED ea2d712
  iter-635
    lenses: narrative-and-docs (HEAD 9a9238a, .venv 3.12.7), new-capability (HEAD 9a9238a, .venv 3.12.7)
    - Candidate A1 -- `pla tools` and the README tool table never state the caps that search_files, find_files and diff_files enforce (re-proposal of 634 B3)
    - Candidate A2 -- README says "perception honors the same workspace boundary the ACT sandbox enforces", but 3 metadata collectors still perceive a symlink that escapes the workspace
    - Candidate A3 -- README's self-scan census figure "75 signals with a clean tree, 76 with one uncommitted edit" is 74 in a fresh checkout, and the 75th is an mtime artifact
    - Candidate B1 -- `working_tree` perceives a branch that is BEHIND its upstream, or whose upstream is `[gone]`, from the `## ` header it already reads
    - Candidate B2 -- `syntax_error` also perceives a `.json` / `.toml` file that fails to parse (stdlib `json` / `tomllib`), so a broken config or manifest becomes a signal instead of a stderr line or nothing
    - Candidate B3 -- `secret_file` tells a secret git TRACKS (already committed: urgent) apart from one git IGNORES (contained: low)
    winner: B1
    ship: PUSHED 21edd79
  iter-634
    lenses: performance-and-throughput (HEAD 0f25d9b, .venv 3.12.7), narrative-and-docs (HEAD 0f25d9b, .venv 3.12.7)
    - Candidate A1 -- todos and test_posture build relative paths by str slicing, and todos builds one only for a file that has items
    - Candidate A2 -- git_activity and working_tree start their per-child-repo git children together, not one at a time (re-proposal of iter 628 A1, re-measured)
    - Candidate A3 -- the `make check` / CI self-scan gate runs only the 4 collectors it arms, as its `--fail-over 9` sibling already does
    - Candidate B1 -- README's ACT tool table disagrees with `pla tools` in 9 of 14 description cells, and 2 of them misstate the write boundary
    - Candidate B2 -- README's perception section names "like a FIFO" and the large_file boundary, but never states the skip rules themselves (re-proposal of 628 B3 / 629 A3, with a new hook)
    - Candidate B3 -- `pla tools` and the README never state the bounds search_files, find_files and diff_files enforce (re-proposal of 629 A2, which lost to an operator pin)
    winner: B1
    ship: PUSHED 9a9238a
  iter-633
    lenses: simplification-and-deletion (HEAD 8bfda87)
    - Candidate A1 -- one `admissible(st, full, root, max_bytes)` predicate in collectors/base.py replaces the 3-clause skip pasted at 4 content-read sites
    - Candidate A2 -- `_write_file` and `_append_file` share one `_put_artifact(args, *, append)` body
    - Candidate A3 -- `_cmd_signals` reads its own parser's attributes as `args.X`, deleting 10 dead `getattr(args, X, default)` fallbacks
    - Candidate B1 -- `resolves_within`'s fast path drops `Path.is_relative_to` for a string-prefix test, paying back most of the warm-tick cost iter 630 added
    - Candidate B2 -- the text_source scan cache computes each file's content digest once per scan, instead of todos, merge_conflict, syntax_error and broken_link each re-encoding and sha256-ing the same text
    - Candidate B3 -- `watch --reuse-unchanged` (opt-in): an idle tick whose signal set matches the previous tick's reuses that slate and spends 0 synthesis calls
    winner: B1
    ship: PUSHED 0f25d9b
  iter-632
    lenses: unknown
    - Candidate A1 -- collectors honour the workspace's own `.gitignore`, so files git ignores stop showing up as signals and goals
    - Candidate A2 -- `pla signals --locations`: one `PATH[:LINE]: kind: summary` line per reported signal, with PATH openable from the caller's cwd, for editors' quickfix / compilation-mode / terminal click
    - Candidate A3 -- `pla runs --fail-on-match`: exit 5 when the narrowed run listing is non-empty, so cron/CI can ask "did any run fail / exhaust its budget?" by exit code
    - Candidate B1 -- one `base.admissible(st, full, root, max_bytes)` predicate replaces the 3-clause skip test iter 630 just pasted into todos, merge_conflict, broken_link and syntax_error
    - Candidate B2 -- `_write_file` and `_append_file` share one `_put_artifact(args, *, mode, done)` body
    - Candidate B3 -- the signals renderers take the already-selected list, so `_cmd_signals` runs `_select_signals` once instead of up to 3 times
    winner: A1
    ship: PUSHED 8bfda87
  iter-631
    lenses: hardening/DX
    - Candidate A1 -- `pla signals` prints raw terminal control sequences taken from workspace content (ESC / OSC / BEL), so a repo file can drive the operator's terminal
    - Candidate A2 -- `ContextSignal.summary` is unbounded: one minified line, long commit subject or long heading puts a 5-20 KB "one-line" summary into `signals`, `--snapshot`, `--baseline` and the slate's signal set
    - Candidate A3 -- `--workspace .` (the spelling CI and `make check` use) renders an EMPTY repo label in three collectors in one run
    - Candidate B1 -- `watch --out-dir` writes `snapshot-<NNN>.json` next to each tick's slate, so `verify --slate DIR` can be fed the evidence that tick actually saw
    - Candidate B2 -- `watch --json` prints each tick as ONE compact line (JSON Lines), the shape a long-lived monitor's consumers read
    - Candidate B3 -- `pla runs --fail-on-match`: exit 5 when the narrowed listing is non-empty, so cron/CI can ask "is any run failed / budget_exhausted?" by exit code
    winner: A1
    ship: unknown
  iter-630
    lenses: new-capability (HEAD 922d136, .venv 3.12.7), hardening/DX (HEAD 922d136, .venv 3.12.7)
    - Candidate A1 -- `working_tree` perceives a branch that is BEHIND its upstream, or whose upstream is `[gone]`
    - Candidate A2 -- `pla watch --keep N`: the long-lived monitor keeps only its newest N stream slates
    - Candidate A3 -- `secret_file` tells a COMMITTED or unignored secret apart from one git already ignores
    - Candidate B1 -- perception follows FILE symlinks that escape the workspace, so outside content becomes signals and goals
    - Candidate B2 -- a malformed `PLA_MAX_ITERATIONS` env var bricks read-only verbs (`runs`, `scan`) that never spend a budget
    - Candidate B3 -- `--workspace .` renders a nameless `git_activity` summary (`Commit in : first`) while `working_tree` in the SAME run names the repo
    winner: B1
    ship: PUSHED 905cc5d
  iter-629
    lenses: unknown
    - Candidate A1 -- OPERATOR PIN: `verify --slate DIR --json` puts the resolved slate file in its `slate` key, not the directory the user typed
    - Candidate A2 -- `pla tools` and the README tool table hide the output caps on `search_files`/`find_files` (50 hits, 200 chars per hit line since iter 627)
    - Candidate A3 -- README's "L2 perception surface" never says what perception skips: non-regular files (since iter 624) and reads over 5,000,000 bytes (re-proposal of iter 628 B3)
    - Candidate B1 -- OPERATOR PIN: `verify --slate DIR --json` puts the resolved slate file in its `slate` key
    - Candidate B2 -- `pla watch --keep N`: the long-lived monitor keeps only its newest N stream slates
    - Candidate B3 -- `pla watch --out-dir` also records each tick's perception (`snapshot-<NNN>.json`), so a stream tick can be verified against what it actually saw
    winner: A1
    ship: PUSHED 922d136
  iter-628
    lenses: performance-and-throughput (HEAD 6f77b9b, .venv 3.12.7), narrative-and-docs (HEAD 6f77b9b, .venv 3.12.7)
    - Candidate A1 -- git_activity and working_tree fan their per-child-repo git calls out concurrently, so a multi-repo workspace stops paying 2 x N serial spawns per scan
    - Candidate A2 -- git_activity memoizes `git log` per child repo across watch ticks, keyed on the repo's resolved HEAD sha read with pathlib
    - Candidate A3 -- `search_files` skips the double `resolve()` sandbox check for non-symlink entries and pre-filters each file with one whole-text `lower()` before the per-line loop
    - Candidate B1 -- README and SPEC still say `--slate FILE` for dispatch/explain/verify, so iter 626's shipped stream-dir form is invisible outside `--help`
    - Candidate B2 -- `pla --help`'s exit-2 text now states something false: "a --slate ... that is missing or not a regular file" exits 2, but `explain --slate <stream dir>` exits 0
    - Candidate B3 -- README's "L2 perception surface" never says what perception deliberately does NOT read (non-regular files since 624, files over 5,000,000 bytes)
    winner: B2
    ship: PUSHED 2567779
  iter-627
    lenses: simplification-and-deletion (HEAD ecd336f), performance-and-throughput (HEAD ecd336f, .venv 3.12.7)
    - Candidate A1 -- one `text_source.read_capped(full, *, max_bytes, strict)` replaces the stat + size-cap + S_ISREG + read block pasted into todos, merge_conflict and broken_link (re-proposal of 626 B1, re-measured)
    - Candidate A2 -- one `_memo_stats(memo, counts)` / `_clear_memo(memo, counts)` pair in collectors/base.py replaces the hand-copied clear + stats bodies of the four digest memos (the half that iter 614 left undone)
    - Candidate A3 -- `diff --old/--new` routes through iter 626's `_resolve_slate_arg(path, explicit=False)`, deleting the last two pasted `slate file not found` guards
    - Candidate B1 -- `read_file` (and caller-unbounded `head_file`/`tail_file`/`read_lines`) return at most a fixed char budget plus a paging trailer, so one large-file read stops being rewritten into every later checkpoint save
    - Candidate B2 -- `search_files` caps each hit's LINE text (e.g. 200 chars, like the PLAN transcript), so "bounded to 50 hits" also bounds the observation's bytes
    - Candidate B3 -- `RunState.to_json` writes compact JSON instead of `indent=2`, cutting every checkpoint save by ~18%
    winner: B2
    ship: PUSHED 6f77b9b
  iter-626
    lenses: integration-and-adoption (HEAD 02b56d0), simplification-and-deletion (HEAD 02b56d0)
    - Candidate A1 -- `dispatch` / `explain` / `verify --slate DIR` resolve a `watch --out-dir` stream dir to its newest `slate-<NNN>.json`
    - Candidate A2 -- CI + `make check` give `watch` and `trend` their first executable consumer
    - Candidate A3 -- a `run` / `dispatch` that ends `budget_exhausted` prints one paste-ready `hint: pla resume ...` line on stderr
    - Candidate B1 -- one `text_source.read_capped(full, *, max_bytes, strict)` replaces the stat + size-cap + S_ISREG + read block iter 624 pasted into three collectors
    - Candidate B2 -- one `_resolve_slate_input(args, value)` for the 5 copies of "default to `<state_dir>/slate.json`, else `slate file not found` exit 2"
    - Candidate B3 -- the bounded readers' "tool-blamed empty path, then `_reject_unsafe`" prologue becomes one `_checked_path(args, tool=...)`, deleting 4 copies
    winner: A1
    ship: PUSHED ecd336f
  iter-625
    lenses: hardening/DX (HEAD 02b56d0), integration-and-adoption (HEAD 02b56d0)
    - Candidate A1 -- perception follows FILE symlinks that escape the workspace, so outside content becomes signals and goals
    - Candidate A2 -- `--workspace .` renders nameless signal summaries (`Commit in : first commit`, `Untracked file in : link.py`)
    - Candidate A3 -- a malformed `PLA_MAX_*` budget env var bricks read-only verbs that never spend a budget
    - Candidate B1 -- `pla signals --github`: print each reported signal as a GitHub Actions `::warning file=<path>,line=<n>::<kind>: <summary>` workflow command
    - Candidate B2 -- `dispatch` / `explain` / `verify --slate DIR` accept a `watch --out-dir` stream dir and resolve its newest `slate-<NNN>.json`
    - Candidate B3 -- `--from-snapshot -` reads the recorded perception document from stdin (`signals` and `scan`)
    winner: B2
    ship: unknown
  iter-624
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `working_tree` perceives a branch that is BEHIND its upstream, or whose upstream is `[gone]`
    - Candidate A2 -- a manifest that does not parse becomes a perceived `dependency` signal, not only a stderr line
    - Candidate A3 -- `secret_file` tells a COMMITTED or unignored secret apart from one git already ignores
    - Candidate B1 -- a named pipe (FIFO) in the workspace hangs every perceiving verb forever
    - Candidate B2 -- perception reads through file symlinks that escape the workspace, so outside content becomes signals and goals
    - Candidate B3 -- `--workspace .` renders nameless signals (`Commit in : first commit`, `Detached HEAD in `) because `Path(".").name == ""`
    winner: B1
    ship: PUSHED 02b56d0
  iter-623
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- OPERATOR PIN 2026-12-03: un-host the hosted oracles into their own collected items and bump both intro '6,100+' to '6,200+'
    - Candidate A2 -- a drift guard: every `tests/test_iter*_behavior.py` owns at least one collected item, and its docstring says so
    - Candidate A3 -- README's L0 resilience table still describes the pre-622 retry contract
    - Candidate B1 -- OPERATOR PIN 2026-12-03: un-host the hosted oracles into their own collected items and bump both intro '6,100+' to '6,200+'
    - Candidate B2 -- `working_tree` perceives a branch that is BEHIND its upstream, or whose upstream is `[gone]`, from the status header it already reads
    - Candidate B3 -- a manifest that does not parse becomes a perceived signal, not a stderr diagnostic
    winner: A1
    ship: PUSHED cd6580c
  iter-622
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- the L0 retry backoff stops sleeping past the run's `--max-seconds` ceiling
    - Candidate A2 -- one checkpoint write per L1 iteration end, not two (fold the CHECK save into the iteration-bump save, and the DONE save into the last one)
    - Candidate B1 -- exit code 2's two published enumerations (README row 2 and `_EXIT_CODES[2]` in `pla --help`) omit the refusals iter 619 just shipped and three older ones; name them and add a probe-driven guard
    - Candidate B2 -- SPEC.md's per-verb usage lines omit 9 live flags across 7 verbs (including iter 619's `signals --from-snapshot`); restate them and guard per verb, not per file
    - Candidate B3 -- restate two open ROADMAP rows whose numbers the live code contradicts, at net-negative bytes
    winner: A1
    ship: PUSHED ebbbafc
  iter-621
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- `scan` and `signals` share one `--from-snapshot` conflict refusal and one replay-load wrapper; delete scan's hand-written refusal
    - Candidate A2 -- `_state_dir_guard` + `_run_dir_guard` become one `_not_a_directory_guard(path, *, flag)`
    - Candidate A3 -- `_cmd_signals` reads its own parser's attributes as `args.X`, deleting 10 dead `getattr(args, X, default)` fallbacks
    - Candidate B1 -- the CHECK prompt caps the tool observation it forwards (the PLAN transcript already caps each step at 200 chars)
    - Candidate B2 -- one checkpoint write per iteration end, not two: fold the CHECK-step save into the iteration-count save, and the DONE save into the last one
    - Candidate B3 -- human `pla runs` and `runs --summary` stop reading every run's meta.json, which they never display
    winner: B1
    ship: PUSHED 9488ec8
  iter-620
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- CI + `make check` give the just-shipped `signals --from-snapshot` its first executable consumer: verify the demo slate against the REPLAYED perception
    - Candidate A2 -- `--from-snapshot -` reads the recorded document from stdin (`signals` and `scan`)
    - Candidate A3 -- `signals --github`: print each reported signal as a GitHub Actions `::warning file=<path>::<summary>` workflow command
    - Candidate B1 -- `scan`, `run` and `watch` share one `_exclude_paths(snapshot, globs)` filter instead of three hand-copied comprehension + `model_copy` blocks
    - Candidate B2 -- one `--from-snapshot` conflict refusal and replay loader for `scan` and `signals`, deleting scan's hand-written `--collector` refusal
    - Candidate B3 -- `_cmd_signals` stops reading its own parser's attributes through `getattr(args, X, default)`
    winner: B1
    ship: PUSHED 4ffd453
  iter-619
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `dispatch` from another cwd runs ACT against a NON-EXISTENT workspace and reports `done`, because the slate records `workspace_root` as typed (relative)
    - Candidate A2 -- a `dispatch` that dies on a provider-config fault (exit 1) leaves a phantom `running` run that `runs` / `runs --status running` report as the newest run
    - Candidate A3 -- a bounded `watch --max-scans N` whose EVERY tick failed still exits 0
    - Candidate B1 -- `pla signals --from-snapshot FILE`: the CI gate verb reads recorded perception instead of re-walking the tree
    - Candidate B2 -- CI + `make demo` give `pla resume` its first executable consumer: a budget-exhausted run resumed FROM ANOTHER cwd must end `done`
    - Candidate B3 -- `pla run --from-snapshot FILE`: the one-shot pipeline replays recorded perception the way `scan` already can
    winner: B1
    ship: PUSHED 1918150
  iter-618
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla watch --baseline FILE`: every tick hides the signals already recorded in a saved snapshot, so the long-lived monitor reports only what is NEW
    - Candidate A2 -- `pla watch --exit-on-new`: the watcher exits 5 on the first tick that surfaces a goal title the previous tick did not have
    - Candidate A3 -- `pla dispatch --skip-done`: the approval verb refuses to re-run a goal whose normalized title already has a `done` run, as `run --skip-done` already does
    - Candidate B1 -- `resume` from another cwd silently runs ACT against the WRONG workspace, because meta.json records `workspace_root` as typed (relative)
    - Candidate B2 -- a `dispatch` that dies on a provider-config fault (exit 1) leaves a `running` run with 0 iterations that `runs` and `trace` report as the newest run
    - Candidate B3 -- a bounded `watch --max-scans N` whose EVERY tick failed still exits 0
    winner: B1
    ship: PUSHED 09fc71e
  iter-617
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- `PLA_MAX_LLM_CALLS` "Total LLM calls" and the `llm calls:` counter leave out L0 retry attempts, so the provider can receive up to `max_attempts` times the budget
    - Candidate A2 -- the key `run_id` names two different values, and the one `run --json` publishes cannot be passed to `resume`/`trace --run-dir`
    - Candidate A3 -- README:828 "can end one iteration's calls (PLAN+CHECK) past N" implies N+2, but the guard's tight bound is N+1; test_iter350 pins the loose band
    - Candidate B1 -- `pla watch --exclude-path GLOB` (repeatable): the long-lived monitor can stop perceiving vendored or generated paths
    - Candidate B2 -- `pla resume --max-iterations N / --max-llm-calls N / --max-seconds N`: raise an exhausted run's budget on the command line
    - Candidate B3 -- `pla watch --top N`: each tick prints only the top-N ranked goals; the `--out-dir` slate stays complete
    winner: B1
    ship: PUSHED 0525463
  iter-616
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- a scan with no runnable provider refuses BEFORE `_collect`, not after it
    - Candidate A2 -- `recent_files`' recency walk and `notes`' notes-dir search are served by the one `dir_source` walk (WALK_BUDGET 5 -> 3)
    - Candidate A3 -- overlap the 2 git children (`git log -n15`, `git status --porcelain --branch`) across the in-process collectors
    - Candidate B1 -- the `PLA_MAX_LLM_CALLS` row (README:828) and `run --max-llm-calls --help` (cli.py:1103) promise a "Hard cap" / "at most N", but the bound is soft by one iteration: `--max-llm-calls 1` ends with `llm calls: 2`
    - Candidate B2 -- README:818 documents `PLA_WORKSPACE_ROOT` as `--workspace`'s env equivalent with default `.`, but `--workspace` is `required=True` on all 4 perceiving verbs, so no verb ever consults the variable
    - Candidate B3 -- the key `run_id` means two different values across the published JSON documents, and the README never says so: `runs --json` publishes the run DIR name, while `run`/`dispatch`/`resume --json` and checkpoint.json publish the fresh loop id
    winner: B1
    ship: PUSHED f8790e8
  iter-615
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- OPERATOR PIN 11-30: re-anchor test_iter241::test_b09c to the #161-retiring commit's ROADMAP blob, drop the live 35,428 copies, restore "self-contained"
    - Candidate A2 -- `_state_dir_guard` + `_run_dir_guard` become one `_not_a_directory_guard(path, *, flag)`, mirroring `_out_target_guard(out, *, flag=...)`
    - Candidate A3 -- `explain --goal-id` and `policy --check-goal` render through one `_emit_gate_explanation(goal, settings, *, as_json)`, deleting the verbatim triplet
    - Candidate B0 -- OPERATOR pin: retire the stale 35,428 ROADMAP ratchet, restore 'self-contained'
    - Candidate B1 -- a scan with no runnable provider refuses BEFORE the collect, not after it
    - Candidate B2 -- start the two git children when the scan begins, so they overlap the in-process collectors
    winner: A1
    ship: PUSHED 286e47c
  iter-614
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- a `run` / `dispatch` that ends `budget_exhausted` prints one paste-ready `hint: pla resume --run-dir <abs>` line on stderr
    - Candidate A2 -- `dispatch` / `explain` / `verify --slate DIR` accept a `watch --out-dir` stream dir and resolve its newest `slate-<NNN>.json`
    - Candidate A3 -- `scan` / `run` / `signals` / `watch` fall back to `PLA_WORKSPACE_ROOT` when `--workspace` is omitted
    - Candidate B1 -- one FIFO `remember_fifo(memo, key, value, cap)` in `collectors/text_source.py` replaces the 5 hand-copied memo-eviction bodies and 4 copies of the FIFO-rationale docstring
    - Candidate B2 -- `scan` and `run` share one `--snapshot` output pre-check instead of two copy-pasted guard blocks and two copies of its rationale comment
    - Candidate B3 -- `explain --goal-id` and `policy --check-goal` render through one `_emit_gate_explanation(goal, settings, as_json)` instead of two verbatim `gate()` + `_emit(...)` triplets
    winner: B1
    ship: PUSHED 78edc47
  iter-613
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `resume` from another cwd sandboxes ACT to the WRONG workspace: meta.json records `workspace_root` exactly as typed (relative)
    - Candidate A2 -- a malformed budget env var (`PLA_MAX_SECONDS=abc`) still bricks read-only verbs that never spend a budget
    - Candidate A3 -- the ACT sandbox file tools still use the locale encoding: 6 unencoded `read_text()` / `write_text()` / `open("a")` sites in loop/tools.py
    - Candidate B1 -- paste-ready `pla dispatch` commands drop the producer's `--state-dir`, so the approved run lands in `./.pla_runs`, where nothing that reads `st` can see it
    - Candidate B2 -- `PLA_WORKSPACE_ROOT` is documented as `--workspace`'s env equivalent with default `.`, but no verb ever consults it
    - Candidate B3 -- a `dispatch` that dies on a provider-config fault (exit 1) leaves a permanent `running` phantom run, which `runs`, `runs --json` and `trace` then report as the user's newest run
    winner: B1
    ship: PUSHED 483f365
  iter-612
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla resume --max-iterations N / --max-llm-calls N / --max-seconds N`: raise an exhausted run's L1 budget on the command line and RECORD it
    - Candidate A2 -- `pla verify --goal-id ID`: check one goal's cited sources before dispatching it
    - Candidate A3 -- `pla trace --format markdown`: render one run's PLAN/ACT/CHECK transcript as a paste-ready GFM block
    - Candidate B1 -- `resume` from another working directory writes the run's artifacts into a stray `<cwd>/st/run-<id>/artifacts/` tree, outside the state dir
    - Candidate B2 -- README says `PLA_MAX_LLM_CALLS` is a "Hard cap on total LLM calls", but `run --max-llm-calls 1` ends with `llm calls: 2` (and retries are not counted at all)
    - Candidate B3 -- an env-raised `resume` does not persist the bound it ran under, so the follow-up resume silently falls back to the exhausted one
    winner: B1
    ship: PUSHED a3f66c7
  iter-611
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- `pla --help`'s exit-codes epilog never mentions the 130 that iter 606 shipped; add one note line BEFORE the `exit codes:` block, plus a help-vs-README-vs-code guard
    - Candidate A2 -- restate four QUEUED/open ROADMAP rows that misreport the live code, from `git log -S`, at net-negative bytes
    - Candidate A3 -- close ROADMAP #232: rename `test_catalog_has_sixteen_entries` (it asserts 17) and add a guard against count-words in test names that disagree with their asserts
    - Candidate B1 -- `pla dispatch --max-iterations N / --max-llm-calls N / --max-seconds N`: the approval verb gets the per-run L1 budget that `run` already has
    - Candidate B2 -- `pla explain --title TITLE`: audit one slate goal by its normalized title, the read-only sibling of `dispatch --title`
    - Candidate B3 -- `pla diff --format markdown`: render the slate change feed as a paste-ready GitHub-flavoured Markdown report
    winner: A1
    ship: PUSHED 5103bbe
  iter-610
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- syntax_error's pyc-header probe reads its 16 bytes with `os.open` + `os.read` instead of a buffered `open(...,"rb")`
    - Candidate A2 -- test_iter177's `test_b09_a_missing_slate...` runs its 12-arm goals-less sweep (3 shapes x 4 flag combos) in-process through `cli.main`
    - Candidate A3 -- `proactive_loop.models` / `config` build their 9 pydantic schemas lazily (`defer_build=True`), so verbs that validate nothing stop paying for schema construction
    - Candidate B1 -- `pla --help` (the declared machine-readable exit-code surface) never mentions the exit 130 that 606 shipped; add one pre-block note line and a 3-surface drift guard
    - Candidate B2 -- three QUEUED ROADMAP rows misreport work that already shipped or figures that moved; restate them from `git log`, net-negative bytes
    - Candidate B3 -- exit-code-1 prose disagrees with itself and omits a probed cause: README row 1 vs `_EXIT_CODES[1]` on `--scripted-responses`, and neither names a malformed `PLA_*` setting
    winner: A1
    ship: PUSHED af7d9e1
  iter-609
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one `_require_stream_slates(dir, need, purpose)` reader for `diff --dir` and `trend --dir`; delete trend's dead index re-parse
    - Candidate A2 -- one FIFO `remember_bounded(memo, key, value, cap)` replaces the 5 hand-copied memo-eviction bodies in the collectors
    - Candidate A3 -- `scan` and `run` share one `_snapshot_out_or_refuse(args)` pre-check instead of two copy-pasted guard blocks
    - Candidate B1 -- test_iter177's `test_b09_a_missing_slate...` stops spawning ~16 serial console-script children: the 12-arm shapes x flags sweep runs in-process through `cli.main`
    - Candidate B2 -- test_iter253's `test_b6_...` un-bundles its serial `_b297_*` resume harnesses into their own collected tests, so worksteal spreads them across workers
    - Candidate B3 -- the suite's single longest item, test_iter142 `test_eb8_...` (25.86 s loaded vs 3.25 s isolated, an 8x contention inflation), starts FIRST, via a conftest longest-first ordering hook on a pinned 3-item list
    winner: B2
    ship: PUSHED 3d3fd2c
  iter-608
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `dispatch` / `explain` / `verify --slate DIR` accept a `watch --out-dir` stream dir and read its newest `slate-<NNN>.json`
    - Candidate A2 -- `watch --json` emits one compact JSON object per LINE (JSON Lines), so a stream consumer can read tick by tick
    - Candidate A3 -- `pla runs --status S --fail-on-match`: exit 5 when the narrowed listing is non-empty, so cron/CI can ask "is any run stuck?" without parsing `--json`
    - Candidate B1 -- `runs` listing and `runs --prune` share ONE run-filter predicate; delete `_run_older_than`
    - Candidate B2 -- one stream-dir reader for `diff --dir` and `trend --dir`; delete the dead re-parse of the slate index
    - Candidate B3 -- one `_refuse(msg) -> int` owns the 9 hand-copied `print(f"error: {msg}") ; return 2` tails
    winner: B1
    ship: PUSHED 06f182e
  iter-607
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- a Ctrl-C'd `dispatch`/`run` says WHICH run it left resumable: `interrupted: resume with pla resume --run-dir <dir>`
    - Candidate A2 -- a malformed budget env var (`PLA_MAX_SECONDS=abc`) stops bricking the read-only inspection verbs
    - Candidate A3 -- the ACT sandbox file tools pass `encoding="utf-8"`, proven under `-X warn_default_encoding -W error::EncodingWarning`
    - Candidate B1 -- `resume` / `trace --run-dir` accept the bare RUN ID that `pla runs` prints, resolved under `--state-dir`
    - Candidate B2 -- `run` / `dispatch` / `resume --fail-unless-done`: an opt-in exit-5 gate when the run ends `budget_exhausted` or `failed`
    - Candidate B3 -- `make demo` (CI's on-ramp) gives the `watch --out-dir` -> `diff --dir` / `trend --dir` stream its first executable consumer
    winner: B1
    ship: PUSHED 2448090
  iter-606
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `watch --exit-on-new`: the watcher exits 5 on the first tick that surfaces a goal the previous tick did not have
    - Candidate A2 -- `diff --format markdown`: render the slate change feed as a GitHub-flavoured Markdown report
    - Candidate A3 -- `trace --step N`: print one step's full, untruncated output in the human form
    - Candidate B1 -- Ctrl-C ends `pla watch` (and any verb) with one `interrupted` line and exit 130, not a KeyboardInterrupt traceback
    - Candidate B2 -- a malformed BUDGET env var (`PLA_MAX_SECONDS=abc`) stops bricking read-only verbs that never spend a budget
    - Candidate B3 -- the ACT sandbox's file tools read and write UTF-8 explicitly, proven under `-X warn_default_encoding -W error::EncodingWarning`
    winner: B1
    ship: PUSHED 8178a30
  iter-605
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- OPERATOR PIN 11-28: README:118 "an edited file misses by construction" is scoped to the four digest-keyed memos, and the pyc-vouch stat-key limit is named
    - Candidate A2 -- README exit-code row 2 and `_EXIT_CODES[2]` name the exit-2 causes they omit today: `trend --dir` missing, bare `trace` with no checkpointed run, an empty path flag
    - Candidate A3 -- README "`make demo` runs the following" shows 1 of the recipe's graded steps; document the full recipe (incl. the fixture `touch` step) and lock README-vs-Makefile drift
    - Candidate B1 -- OPERATOR PIN 11-28: scope README:118 "an edited file misses by construction" to the four digest-keyed memos and name the PYC_VOUCH_MEMO stat-key limit
    - Candidate B2 -- `pla explain --decision auto_dispatch|needs_approval|blocked` narrows the whole-slate audit to one gate verdict
    - Candidate B3 -- `pla trace --step N` prints one step's FULL, untruncated output in human form
    winner: A1
    ship: PUSHED f2d0d12
  iter-604
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- under `watch`, text_source keeps a bounded stat-keyed text cache ACROSS ticks, so an idle tick stops re-reading 412 unchanged files
    - Candidate A2 -- ROADMAP #302: the two git children start concurrently through a `prefetch(root)` hook, instead of waiting in series in `cli._collect`
    - Candidate A3 -- test_iter132/138/155 drive `pla signals` in-process through `cli.main` instead of 207 console-script children
    - Candidate B1 -- README "caches live for exactly one scan" is now false: 5 process-lifetime collector memos (incl. 603's pyc vouch memo) are documented nowhere
    - Candidate B2 -- exit-code-2 causes disagree in BOTH directions between `_EXIT_CODES` (the declared contract) and the README table; add a probe-driven cause census
    - Candidate B3 -- README "`make demo` runs the following" shows 1 of the recipe's 8 graded steps; 3 of its 5 consumers are never said to run in the demo
    winner: B1
    ship: PUSHED add54bf
  iter-603
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one empty-path rule: the 4 `--workspace` args take 600's parse-time `type=_nonempty_path`, deleting 595's hand-rolled empty branch in `_checked_workspace`
    - Candidate A2 -- one shared FIFO `remember(memo, key, value, cap)` replaces the 4 hand-copied bounded-memo eviction bodies in the collectors
    - Candidate A3 -- `_state_dir_guard` + `_run_dir_guard` become one `_not_a_directory_guard(path, *, flag)`, mirroring `_out_target_guard(out, *, flag=...)`
    - Candidate B1 -- syntax_error remembers "pyc vouched for (path, st_mtime, st_size)" across scans, so a warm `watch` tick stops opening ~400 pyc files
    - Candidate B2 -- test_iter132/138/155 drive `pla signals` in-process through `cli.main`, not 207 console-script children
    - Candidate B3 -- under `watch`, text_source keeps a bounded stat-keyed `(path, st_mtime_ns, st_size, st_ino)` text cache across ticks, so an idle tick stops re-reading ~411 unchanged files
    winner: B1
    ship: PUSHED 2fe1d61
  iter-602
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- OPERATOR PIN 11-27: give the 13 zero-item harnesses (iter 583-601) their own collected tests, re-measure past 6,100, then flip the README floor to 6,100+ in one commit
    - Candidate A2 -- `dispatch` / `resume` gain an opt-in `--fail-unless-done` gate: exit 5 with one stderr line when the run ends `budget_exhausted` or `failed`
    - Candidate A3 -- `pla runs --fail-if-any`: exit 5 when the selected listing is non-empty, so a monitor can poll the state dir without parsing
    - Candidate B1 -- OPERATOR PIN 11-27: give the 13 zero-item harnesses (iter 583-601) their own collected tests, re-measure past 6,100, flip README to 6,100+ in one commit
    - Candidate B2 -- one empty-path rule: `--workspace` uses 600's parse-time `_nonempty_path` and deletes 595's hand-rolled empty branch in `_checked_workspace`
    - Candidate B3 -- one shared FIFO `remember(memo, key, value, cap)` replaces the 4 hand-copied bounded-memo eviction bodies in the collectors (re-measured 597 A3)
    winner: A1
    ship: PUSHED 0155db5
  iter-601
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- the output/stream path flags that 600 did not cover refuse an EMPTY value with exit 2 instead of failing open
    - Candidate A2 -- a slate or checkpoint that is not JSON says "not valid JSON at line L column C", not a bare "1 validation error"
    - Candidate A3 -- `watch` fails before tick 1 on a deterministic provider-config fault, as it already does for a bad `--out-dir`
    - Candidate B1 -- `make demo` (CI's own on-ramp) migrates to the shipped short forms: `dispatch --dry-run --title` with the default slate, `explain`/`trace` with no path flags
    - Candidate B2 -- `pla verify` with no `--slate` reads `<state-dir>/slate.json`, so the citation gate matches explain and dispatch
    - Candidate B3 -- give the `watch --out-dir` -> `trend --dir` stream its first executable consumer in `make demo`
    winner: B1
    ship: PUSHED 620741a
  iter-600
    lenses: new-capability, hardening/DX
    - Candidate A1 -- per-category auto-dispatch thresholds: `PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0` (ROADMAP #191, QUEUED since iter-155)
    - Candidate A2 -- `pla dispatch|run --allow-tool NAME` (repeatable): narrow the ACT sandbox for one dispatch (ROADMAP #212, QUEUED since iter-174)
    - Candidate A3 -- `pla trace --kind plan|act|check` narrows a run transcript to one step kind
    - Candidate B1 -- the remaining path flags refuse an EMPTY value with exit 2 (`--state-dir`, `--slate`, `--run-dir`, `--old/--new`), as 595 shipped for `--workspace`
    - Candidate B2 -- `watch` exits 1 BEFORE tick 1 on a deterministic config fault (unconfigured scripted provider), instead of N x `scan n failed` then exit 0
    - Candidate B3 -- `pla --provider scripted runs` (a shared flag placed before the verb) exits 2 with a paste-ready "flags go after the verb: pla runs --provider scripted" hint instead of `invalid choice: 'scripted'`
    winner: B1
    ship: PUSHED 1cf52dc
  iter-598
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- syntax_error checks its parse-verdict memo BEFORE the pyc probe when the text is already in the scan cache: 412 pyc opens per warm tick drop to ~0
    - Candidate A2 -- todos and test_posture strip the root prefix as a string instead of calling `Path.relative_to` per file (re-measured 597 B3)
    - Candidate A3 -- ROADMAP #302: start the two git children concurrently, re-measured at today's tree
    - Candidate B1 -- `pla --help`'s `exit codes:` block (the declared machine-readable source of truth) omits the most common exit-2 producer, `--workspace`, and every `diff` selector fault; the README table names them
    - Candidate B2 -- README "Global flags" paragraph (line 461) is false: `pla --provider scripted runs` exits 2 with `invalid choice: 'scripted'`
    - Candidate B3 -- `scan`/`run` workspace paragraph (README 474) and exit row 2 should state the 595 empty-value case and the FILE case in the message users actually see
    winner: B2
    ship: PUSHED 380c3b1
  iter-597
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one `_resolve_slate_arg` owns the default slate path and the "slate file not found" refusal for dispatch, explain, verify and diff
    - Candidate A2 -- scan and run share one `--snapshot` output pre-check
    - Candidate A3 -- one shared FIFO `_remember(memo, key, value, cap)` replaces the 4 hand-copied bounded-memo eviction functions in the collectors
    - Candidate B1 -- syntax_error's pyc probe consults the cached `__pycache__` listing BEFORE opening anything: 284 of 695 pyc opens per warm scan are doomed ENOENTs
    - Candidate B2 -- `watch` stops paying one synthesis call per idle tick: reuse the previous slate when the snapshot's signals are unchanged (opt-in)
    - Candidate B3 -- todos + test_posture strip the root prefix as a string once per directory instead of calling `Path.relative_to` per file (802 calls per scan)
    winner: B1
    ship: PUSHED ddabd21
  iter-596
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla resume` with no `--run-dir` resumes the single non-terminal run under `<state-dir>`, and otherwise exits 2 listing paste-ready candidates
    - Candidate A2 -- a `dispatch`/`run` that ends `budget_exhausted` or `failed` prints one paste-ready `next: ... pla resume --run-dir <dir> ...` line on stderr
    - Candidate A3 -- `pla diff --old FILE` with no `--new` compares against `<state-dir>/slate.json` (re-proposal of 595 B1 / 590 A2)
    - Candidate B1 -- one `_ranked_pairs(slate, decisions, top)` helper replaces the 5 hand-copied pair-and-truncate blocks in the scan renderers
    - Candidate B2 -- `scan` and `run` share one `--snapshot` output pre-check instead of two copy-pasted guard blocks and two near-duplicate comment paragraphs
    - Candidate B3 -- one `_resolve_slate_arg(args) -> Path | None` owns slate-path resolution plus the "slate file not found" refusal for dispatch and explain (and verify's explicit form)
    winner: B1
    ship: PUSHED 6381b1e
  iter-595
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `--workspace ""` exits 2 ("--workspace must not be empty") at the one `_checked_workspace` seam instead of scanning the cwd
    - Candidate A2 -- `watch` with an unconfigured scripted provider exits 1 before tick 1 instead of N x "scan n failed" then rc 0
    - Candidate A3 -- `runs --state-dir ""` / `explain|dispatch --slate ""` refuse the empty value (rc 2) instead of listing the cwd or silently using the default
    - Candidate B1 -- `pla diff --old FILE` with no `--new` compares against `<state-dir>/slate.json` (the newest scan)
    - Candidate B2 -- `scan`'s human table ends with one paste-ready `next: pla dispatch --title '<top goal>'` line on STDERR
    - Candidate B3 -- CI publishes the replayed demo slate as a GitHub job summary (`--format markdown >> "$GITHUB_STEP_SUMMARY"`)
    winner: A1
    ship: PUSHED 33e1261
  iter-594
    lenses: new-capability, hardening/DX
    - Candidate A1 -- re-land `pla dispatch` with no `--slate` reading `<state-dir>/slate.json`, fixing the roster-census revert
    - Candidate A2 -- `pla trace --kind {plan,act,check}` narrows a run transcript to one step kind
    - Candidate A3 -- per-category auto-dispatch thresholds (`PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0`), ROADMAP #191
    - Candidate B1 -- an empty path flag (`--workspace ""`, `--slate ""`, `--state-dir ""`, ...) exits 2 with "must not be empty" and does not silently become the cwd
    - Candidate B2 -- the test-corpus censuses also see UNTRACKED new test modules, so the 593-class revert is caught in-loop instead of at preship
    - Candidate B3 -- `pla --provider scripted runs` (a global flag before the verb) exits 2 with a paste-ready "goes after the verb" hint, not `invalid choice: 'scripted'`
    winner: A1
    ship: PUSHED 48e06fa
  iter-593
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README "Global flags" paragraph is false as written: `--provider`/`--scripted-responses`/`--state-dir`/`-v` are per-verb flags, so `pla --provider scripted runs` exits 2
    - Candidate A2 -- README `### Exit codes` table lags the shipped `_EXIT_CODES` source of truth (589's "malformed" scripted script, 588's `--run-dir` not-a-directory)
    - Candidate A3 -- README never says that `--workspace <a FILE>` reports "workspace not found" (exit 2): document today's message, so the exit-code row stops implying the path is absent
    - Candidate B1 -- `pla dispatch` with no `--slate` reads `<state-dir>/slate.json`, the file `scan` just wrote
    - Candidate B2 -- `explain --decision auto_dispatch|needs_approval|blocked` narrows the whole-slate audit to one gate verdict
    - Candidate B3 -- `trace --kind plan|act|check` narrows a run transcript to one step kind
    winner: B1
    ship: REVERTED
  iter-592
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- an unconfigured scripted provider refuses BEFORE the collect, not after it
    - Candidate A2 -- `watch` reuses the previous slate when a tick's snapshot is unchanged (opt-in), saving one paid synthesis call per idle tick
    - Candidate A3 -- syntax_error's pyc probe stops linear-scanning `__pycache__` per file: 113,556 `str.startswith` calls per warm tick
    - Candidate B1 -- README `## CLI` table rows omit 4 shipped verb flags; add the fix plus a live row-vs-argparse census
    - Candidate B2 -- "Global flags" is false as written: `pla --provider scripted runs` and `pla --state-dir X runs` exit 2
    - Candidate B3 -- the README `### Exit codes` table does not cover iter 588's and 589's new fault paths
    winner: B1
    ship: PUSHED c26c147
  iter-591
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- `run`'s three hand-copied `--json` result tails collapse into one local emitter
    - Candidate A2 -- `watch`'s per-tick render branch goes through the shipped `_emit` seam
    - Candidate A3 -- one `_slate_file_error(path) -> str | None` owns the 5 hand-copied `slate file not found` guards
    - Candidate B1 -- one live `--collect-only` child per pytest worker, not one per guard test
    - Candidate B2 -- test_iter253's 8 serial `pla run` children run concurrently in one fixture
    - Candidate B3 -- todos `_scan_items` builds line text only for candidate lines (re-measured 580 A3)
    winner: B1
    ship: PUSHED af0b7e3
  iter-590
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla verify` with no `--slate` reads `<state-dir>/slate.json` (584's `explain` default, applied to the citation verifier)
    - Candidate A2 -- `pla diff --old FILE` with no `--new` compares against `<state-dir>/slate.json`, the newest scan
    - Candidate A3 -- a `dispatch --json` refusal (exit 3 BLOCKED / exit 4 NEEDS_APPROVAL) writes one JSON object to stdout instead of 0 bytes
    - Candidate B1 -- route the 4 remaining hand-rolled `if args.json: print(json.dumps(...)) else: print(render)` tails through the shipped `_emit` seam: explain whole-slate (cli.py:6625), trace (:6975-6986), signals --summary (:7171-7175), signals listing (:7176-7181)
    - Candidate B2 -- one `_ranked_pairs(slate, decisions, top)` helper replaces the 5 hand-copied `pairs = list(zip(slate.ranked(), decisions)); if top is not None: pairs = pairs[:top]` blocks in the scan renderers (table :2890, markdown :2939, json :2971, csv :3036, html :3103)
    - Candidate B3 -- `scan` and `run` share one `--snapshot` output-target pre-check (`_snapshot_out_guard(args) -> tuple[Path | None, int | None]` or similar) instead of two copy-pasted 6-line guard blocks plus two near-duplicate comment paragraphs (cli.py:5791-5796 and :6082-6088)
    winner: B1
    ship: PUSHED 937a778
  iter-589
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- a malformed, empty, missing or directory `--scripted-responses` file names the path instead of a bare decoder/errno message
    - Candidate A2 -- the slate-reading verbs say "slate file not found" for a `--slate` that EXISTS as a directory; say `--slate is not a file: <path>`
    - Candidate A3 -- `--workspace <a plain FILE>` says "workspace not found" for a path that exists; name the real fault
    - Candidate B1 -- grade the README's offline `watch --out-dir` -> `diff --dir` chain in `make check` + CI, not just in prose
    - Candidate B2 -- `make demo` exercises 587's `trace` newest-run default and proves it agrees with the explicit `--run-dir` trace
    - Candidate B3 -- the copy-paste on-ramp migrates to the shipped short form: `make demo` runs `pla explain --json`, not `--slate .pla_runs/slate.json`
    winner: A1
    ship: PUSHED 003b82e
  iter-588
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla dispatch` with no `--slate` reads `<state-dir>/slate.json`, the file `scan` just wrote (584's `explain` default, applied to the approval verb)
    - Candidate A2 -- `pla trace --kind plan|act|check` narrows the run transcript to one step kind
    - Candidate A3 -- `pla resume` with no `--run-dir` resumes the newest run ONLY when it is the single non-terminal run, and otherwise exits 2 listing the paste-ready candidates
    - Candidate B1 -- `trace`/`resume --run-dir <a STATE dir>` adds one paste-ready `hint:` line pointing at 587's no-flag form
    - Candidate B2 -- `trace`/`resume --run-dir <a FILE>` says `--run-dir is not a directory: <path>`, matching the `--state-dir` guard 587 put in the same handler
    - Candidate B3 -- a malformed `--scripted-responses` file names the flag and the path, not a bare decoder message
    winner: B2
    ship: PUSHED 2139f4d
  iter-587
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- SPEC §4.5 is missing 6 verb-owned flags from their own bullet blocks (dispatch `--dry-run`/`--json`, resume `--json`, scan `--json`, watch `--out-dir`, diff `--dir`); close them and turn test_iter234's 8-flag placement check into a live census of every verb
    - Candidate A2 -- SPEC §4.5 `runs` entry omits the `run_dir` and `created_at` row keys (shipped in iters 577 and 572) and never says what `--older-than DAYS` does (shipped in 569)
    - Candidate A3 -- README `## CLI` table rows omit 4 shipped verb flags (run `--baseline`/`--exclude-path`, signals `--collector`, watch `--json`); fix the rows and add a row-vs-parser census
    - Candidate B1 -- `pla trace` with no `--run-dir` traces the newest run under `<state-dir>` (by checkpoint `created_at`)
    - Candidate B2 -- `explain --decision auto_dispatch|needs_approval|blocked` narrows the whole-slate audit to one gate verdict
    - Candidate B3 -- `runs --newer-than DAYS`: the recent-activity window that `--older-than` cannot express
    winner: B1
    ship: PUSHED a958872
  iter-586
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- ROADMAP #302: run the two git children concurrently, not in series
    - Candidate A2 -- todos + test_posture: one string prefix strip per directory instead of `Path.relative_to` per file
    - Candidate A3 -- syntax_error pyc probe: index each `__pycache__` listing once (set + stem->names map) before opening anything
    - Candidate A1 -- SPEC §4.5 `explain` still says "`--slate` stays required", but iter 584 made it default to `<state-dir>/slate.json`
    - Candidate A2 -- SPEC §4.5 `dispatch` entry never mentions `--dry-run` or `--json`, both shipped long ago
    - Candidate A3 -- SPEC §4.5 `runs` entry omits the `run_dir` and `created_at` row keys, and never says what `--older-than DAYS` does
    winner: A1
    ship: PUSHED 9f2a5a3
  iter-585
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one `ToolRegistry._read_rooted_text(path) -> str | None` owns the ACT sandbox's file-READ root resolution, open-coded 5 times in loop/tools.py
    - Candidate A2 -- delete 21 byte-identical test-helper copies (11x `_run(argv, capsys)`, 10x `_clean_env(monkeypatch)`) by moving them into one `tests/_cli_helpers.py`
    - Candidate A3 -- one `_missing_slate(path) -> int | None` guard replaces the 5 hand-copied `error: slate file not found: <path>` / `return 2` blocks in cli.py
    - Candidate B1 -- pay ROADMAP #302: start the two git children concurrently instead of in series inside `cli._collect`
    - Candidate B2 -- syntax_error's pyc probe checks the cached `__pycache__` listing (a set plus a stem->names map) before it opens anything
    - Candidate B3 -- `text_source` computes each text's content digest once per scan, and the 3 digest-memo collectors reuse it
    winner: A1
    ship: PUSHED b04d03e
  iter-584
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla explain` with no `--slate` reads `<state-dir>/slate.json`, the file `scan` and `run` just wrote by default
    - Candidate A2 -- `explain --slate -` reads the slate from stdin, so `pla scan --json | pla explain --slate -` works without a temp file
    - Candidate A3 -- `dispatch --dry-run --json`: the approval preview gets a machine-readable form (re-proposal of iter-583 B2)
    - Candidate B1 -- route the last 4 open-coded `--json` stdout tails (explain whole-slate, trace, signals --summary, signals) through the shipped `_emit` seam
    - Candidate B2 -- `diff`'s added/removed symmetry owned once: one `_side_row(goal)` in `_compute_diff` and one `_side_lines(rows)` in `_render_diff`
    - Candidate B3 -- one `_slate_missing(path)` owner for the 5 hand-copied `error: slate file not found: <path>` guards
    winner: A1
    ship: PUSHED 3b8b1e2
  iter-583
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `runs` filtered down to zero rows says so on stderr, instead of only "no runs found under the state dir."
    - Candidate A2 -- `scheduler.run_periodic` rejects an unsleepable `interval_sec` BEFORE the first scan
    - Candidate A3 -- `runs --state-dir <absent path>` names the path it looked in
    - Candidate B1 -- the `dispatched` JSON object of `run`/`dispatch`/`resume --json` publishes `title`, and `make demo`'s dispatch step consumes it via `--title` instead of a scraped `--goal-id`
    - Candidate B2 -- `dispatch --dry-run --json`: the approval preview gets a machine-readable form, matching `run --dry-run --json`
    - Candidate B3 -- a `dispatch --json` refusal (exit 3 BLOCKED / exit 4 NEEDS_APPROVAL) puts one JSON object on stdout instead of 0 bytes
    winner: A1
    ship: PUSHED 2f88e70
  iter-582
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `dispatch --max-iterations N` / `--max-llm-calls N` / `--max-seconds N`: the approval verb gets the per-run budget that `run` already has
    - Candidate A2 -- `explain --decision auto_dispatch|needs_approval|blocked`: the whole-slate audit answers "which goals would act on their own?" directly
    - Candidate A3 -- `runs --newer-than DAYS`: the recent-activity window `--older-than` cannot express
    - Candidate B1 -- the retry delay saturates at `threading.TIMEOUT_MAX` inside `_backoff_delay`, so a valid `PLA_RETRY_MAX_BACKOFF_SEC` can no longer crash the first throttle retry
    - Candidate B2 -- `trace`/`resume --run-dir <a STATE dir>` adds one paste-ready `hint:` naming the newest run dir inside it
    - Candidate B3 -- `trace`/`resume --run-dir <a FILE>` says `--run-dir is not a directory: <path>` instead of the misleading `no checkpoint found in <path>`
    winner: B1
    ship: PUSHED fa9d6fe
  iter-581
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- `pla signals --help`: five "composes with" clauses leave out `--exclude-path` and `--baseline`, though both narrow the same selection
    - Candidate A2 -- the cli.py module-docstring "Layout" block contradicts the README's state-dir table twice; make it agree and pin it to `_write_meta`
    - Candidate A3 -- README `runs` row: `--status` "composes with `--json`" understates it now that the help text was fixed in 580, so README and `--help` disagree
    - Candidate B1 -- `pla runs --limit N`: list only the N newest runs that survive the filters
    - Candidate B2 -- `pla trace --latest`: trace the newest run without naming its directory
    - Candidate B3 -- `pla watch --collector NAME` (repeatable): scope the repeating verb's perception
    winner: A2
    ship: PUSHED 9a99594
  iter-580
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- todos + test_posture stop calling `Path.relative_to` once per FILE (784 calls/scan -> ~10 + one per directory)
    - Candidate A2 -- ROADMAP #302: start the two git children concurrently instead of waiting on them in series
    - Candidate A3 -- todos `_scan_items`: build `line_starts` with `itertools.accumulate` and `rstrip` only the candidate lines
    - Candidate B1 -- `pla runs --help` understates what composes with what in 3 of its 5 selection help strings; correct them and derive the check from the parser
    - Candidate B2 -- cli.py's module-docstring "Layout" block says `meta.json` holds "workspace_root + artifacts_dir"; `_write_meta` writes four keys, and "ranked slate" is wrong too
    - Candidate B3 -- SPEC §4.5's `runs` entry lists `--older-than DAYS` in its signature but never defines it, and its row-field list omits both `created_at` and `run_dir`
    winner: B1
    ship: PUSHED 8ef3eee
  iter-579
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one `_ranked_pairs(slate, decisions, top)` helper replaces the 5 hand-copied "zip ranked + slice to top" blocks in the scan renderers
    - Candidate A2 -- `scan` and `run` share one `--snapshot` output-target pre-check instead of two copy-pasted guard blocks
    - Candidate A3 -- route `explain`'s whole-slate tail and `trace`'s tail through the shipped `_emit` seam (narrowed from 578 B1's 4 sites to 2)
    - Candidate B1 -- `runs` loads each checkpoint ONCE and applies `--status`/`--goal`/`--older-than` to it BEFORE paying meta.json + the artifacts walk
    - Candidate B2 -- `runs --summary` stops reading `meta.json`, the one per-run read its aggregate never uses
    - Candidate B3 -- non-scan verbs (`runs`/`trace`/`explain`/`resume`/`dispatch`) stop importing the 17 collector modules at CLI startup
    winner: B1
    ship: PUSHED f9270d6
  iter-578
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `run`/`dispatch`/`resume --json` `dispatched` object publishes `title`, and `make demo`'s dispatch step consumes it with `--title` instead of a scraped `--goal-id`
    - Candidate A2 -- the human `run`/`dispatch`/`resume` summary ends with a paste-ready `next: pla trace --run-dir '<dir>'`
    - Candidate A3 -- `make demo` grades the iter-577 `runs --json` `run_dir` key by feeding it to `trace`
    - Candidate B1 -- route the 4 remaining open-coded read-only `--json` tails (explain whole-slate, trace, signals --summary, signals) through the shipped `_emit` seam
    - Candidate B2 -- one `ToolRegistry._record_artifact(rel)` replaces the 5 hand-copied `if rel not in self._artifacts: self._artifacts.append(rel)` blocks in loop/tools.py
    - Candidate B3 -- `_compute_diff` builds `added` and `removed` through one local `_side_row(goal)` instead of two identical 10-line loops
    winner: B2
    ship: PUSHED f48b49e
  iter-577
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `trace`/`resume --run-dir <not a directory>` says `--run-dir is not a directory: <path>` instead of the misleading `no checkpoint found in <path>`
    - Candidate A2 -- `PLA_RETRY_MAX_BACKOFF_SEC` above `threading.TIMEOUT_MAX` is rejected at config load instead of crashing at the first throttle retry
    - Candidate A3 -- `watch --state-dir` is accepted but inert: `watch --state-dir <a FILE>` exits 0 while every persisting verb exits 2
    - Candidate B1 -- `runs --json` rows publish `run_dir`, the exact path `trace --run-dir` / `resume --run-dir` take
    - Candidate B2 -- `run`/`dispatch`/`resume --json` `dispatched` object publishes `title`, the rescan-stable selector every paste hint prints
    - Candidate B3 -- the human `dispatch`/`run`/`resume` summary ends with a paste-ready `next: pla trace --run-dir '<dir>'`
    winner: B1
    ship: PUSHED 78a4ef8
  iter-576
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `explain --title TITLE`: audit one gate decision by the rescan-stable name every paste hint prints
    - Candidate A2 -- `trace --goal TITLE`: open the newest run of a named goal without knowing its run-dir path
    - Candidate A3 -- `PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0`: per-category auto-dispatch thresholds (ROADMAP #191)
    - Candidate B1 -- the retry backoff saturates at `max_backoff_sec` instead of raising OverflowError when `base * factor ** (attempt-1)` overflows a float
    - Candidate B2 -- `PLA_RETRY_*_BACKOFF_SEC` above `threading.TIMEOUT_MAX` is rejected at config load, mirroring iter 570's `watch --interval` bound
    - Candidate B3 -- `trace`/`resume --run-dir <a FILE>` says `--run-dir is not a directory: <path>` instead of the misleading `no checkpoint found in <path>`
    winner: B1
    ship: PUSHED a1a1ada
  iter-575
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README's `-v`/`-vv` paragraph makes three false claims; fix it README-only and pin it to the real `_LOG` emit sites
    - Candidate A2 -- cli.py's module-docstring "Layout" block misdescribes both persisted files; correct it and derive the check from `_write_meta`
    - Candidate A3 -- SPEC §4.5 `runs` entry lists `--older-than DAYS` and never says what it does, and omits `created_at` from the row fields
    - Candidate B1 -- `run`/`dispatch --allow-tool NAME` (repeatable) narrows the ACT sandbox for one dispatch (ROADMAP #212)
    - Candidate B2 -- `PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0` sets per-category auto-dispatch thresholds (ROADMAP #191)
    - Candidate B3 -- `runs --newer-than DAYS` adds the recent-activity window that `--older-than` cannot express
    winner: A1
    ship: PUSHED 530a66d
  iter-574
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- `_count_artifacts` counts with one `os.scandir` recursion instead of `Path.rglob("*") + is_file()`
    - Candidate A2 -- `runs` loads each checkpoint ONCE and applies `--status`/`--goal`/`--older-than` BEFORE building the full row
    - Candidate A3 -- `runs --summary` stops reading `meta.json`, the one field it never aggregates
    - Candidate A -- the `-v`/`-vv` verbosity prose makes three false claims; correct it and pin it to the real `_LOG` emit sites
    - Candidate B -- SPEC §4.5's `runs` entry lists `--older-than DAYS` in its signature but never says what it does, and its row-field list omits `created_at`
    - Candidate C -- cli.py's module-docstring "Layout" block says `meta.json` holds "workspace_root + artifacts_dir"; it holds four keys, including the budget `resume` re-applies
    winner: A1
    ship: PUSHED db6b56e
  iter-573
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- `_list_files`, `_search_files` and `_find_files` resolve their sandbox directory through one `_resolve_dir_root(path)` helper
    - Candidate A2 -- `_compute_diff` builds `added` and `removed` through one local `_side_row(goal)`
    - Candidate A3 -- one `ToolRegistry._record_artifact(rel)` replaces the 5 hand-copied `if rel not in self._artifacts: self._artifacts.append(rel)` blocks
    - Candidate B1 -- `runs --status/--goal` filter on the checkpoint BEFORE building the full row (meta.json read + artifacts walk)
    - Candidate B2 -- `_count_artifacts` counts with one `os.scandir` recursion instead of `Path.rglob("*") + is_file()` (re-proposal of iter-562 A2, which lost to its sibling 562 A1 and not on merit)
    - Candidate B3 -- `runs --older-than` loads each matching checkpoint ONCE, not twice (filter plus row)
    winner: A1
    ship: PUSHED a23427b
  iter-572
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `runs --json` rows publish `created_at` (the field `runs --older-than` selects by)
    - Candidate A2 -- `make demo` grades the `watch` -> `trend` stream with an `examples/check_trend.py` consumer
    - Candidate A3 -- the graded `make demo` dispatch step selects by `--title`, not a scraped `--goal-id`
    - Candidate B1 -- route the last 5 open-coded read-only `--json` tails (signals x2, signals --summary, trace, explain --all, runs --prune) through the shipped `_emit` seam
    - Candidate B2 -- one shared FIFO `remember`/`stats`/`clear` helper replaces the 4 hand-copied digest-memo bodies (todos, merge_conflict, syntax_error, broken_link)
    - Candidate B3 -- `_cmd_run`'s three hand-copied `_run_json_payload(...)` + `print(..., file=result_stream)` endings collapse into one local reporter
    winner: A1
    ship: PUSHED 09ead4c
  iter-571
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- the retry backoff raises OverflowError mid-run even at the DEFAULT factor, because float `**` raises before the `min(raw, max)` cap runs
    - Candidate A2 -- `PLA_RETRY_MAX_BACKOFF_SEC` above `threading.TIMEOUT_MAX` makes the first throttle retry's `sleep(delay)` raise OverflowError
    - Candidate A3 -- one regression oracle sweeping every numeric `PLA_*` knob at `1e9/1e10/1e300` through the real CLI
    - Candidate B1 -- `runs --json` rows publish `created_at`, the field iter 569's `--older-than` filters on
    - Candidate B2 -- dispatch/run/resume human summary ends with a paste-ready `next: pla trace --run-dir <dir>`
    - Candidate B3 -- the graded gate's `make demo` dispatch step selects by `--title`, not a scraped `--goal-id`
    winner: A1
    ship: unknown
  iter-570
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `trace --goal TITLE`: open the newest run of a named goal without knowing its run-dir path
    - Candidate A2 -- `explain --title TITLE`: audit a gate decision by the same name every paste hint prints
    - Candidate A3 -- `runs --newer-than DAYS`: the recent-activity window that `--older-than` cannot express
    - Candidate B1 -- `watch --interval` above ~9.2e9 s crashes with a raw OverflowError traceback after scan #1 has already run
    - Candidate B2 -- the retry backoff raises OverflowError mid-run on a large `PLA_RETRY_BACKOFF_FACTOR`, and the config comment claiming "a large FINITE backoff merely waits longer" is false
    - Candidate B3 -- give iter 569's `runs --older-than` overflow fix the regression oracle it shipped without
    winner: B1
    ship: PUSHED 9d7ae72
  iter-569
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README gets a short "Input files and encoding" reference section (UTF-8 regardless of locale; BOM stripped only by `run --decline`; non-UTF-8 slate exits 1, unreadable decline file exits 2), pinned by a source-derived oracle
    - Candidate A2 -- the documented `check_dispatch.py` recipe teaches `--goal-id ID` (README.md:678, examples/check_dispatch.py:8) while every CLI paste hint now prints the rescan-stable `--title`; re-key both recipes and pin "doc recipes use the selector the CLI hints print"
    - Candidate A3 -- ROADMAP row #122 states two premises that are no longer true; rewrite it SHORTER and add an ordinal drift check
    - Candidate B1 -- `runs --older-than DAYS`: an age-based retention filter keyed on the persisted `RunState.created_at`, composing with `--status`/`--goal`/`--summary`/`--prune`
    - Candidate B2 -- `explain --title TITLE`: audit one gate decision by the rescan-stable title, the selector `dispatch` gained in iter 563
    - Candidate B3 -- `scan --category CAT` (repeatable): a VIEW filter that prints only goals in the named categories, so a user can look at exactly the axis the safety gate keys on
    winner: B1
    ship: PUSHED 66a4237
  iter-568
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- the three `pla signals` oracle modules call `cli.main()` in-process instead of spawning the console script per assertion
    - Candidate A2 -- `todos` computes a relpath only for files that actually contain a TODO (and test_posture once per directory)
    - Candidate A3 -- one per-scan stat memo in the existing scan scope, ending the 5.2x `Path.stat` fan-out
    - Candidate A1 -- README has zero words on input encoding, though three of the last ten iterations (558, 561, 564) shipped an encoding contract; add one short "Input files and encoding" reference section below the marker, with a source-derived oracle
    - Candidate A2 -- the exit-code-2 contract is wrong in two places and short in two more: README row 2 still says "`--out` ... is not a directory" (the code exits 2 when `--out` IS a directory), and neither README row 2 nor `pla --help`'s epilog lists `run --decline FILE` or `dispatch --title` misses
    - Candidate A3 -- the documented `check_dispatch.py` recipe (README.md:678, examples/check_dispatch.py:8) still teaches `--goal-id ID`, while iter 565 made every CLI paste hint print the rescan-stable `--title`; re-key the two recipes and pin "doc recipes use the same selector the CLI hints print"
    winner: A2
    ship: PUSHED b9e74b5
  iter-567
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- dispatch and resume share one `_report_dispatched(goal, dispatched, *, as_json)` ending, and the single-caller `_dispatch_goal` wrapper is deleted
    - Candidate A2 -- `_compute_diff` builds `added` and `removed` through one local `_side_row(goal)` instead of two identical 10-line loops
    - Candidate A3 -- the five numeric argparse validators become thin named wrappers over one `_bounded_number(raw, kind, *, lo, strict, finite)` rule, deleting the repeated parse-time-contract prose
    - Candidate B1 -- the 14 mypy gate probes share one warm per-worker typeshed cache instead of 14 cold `--cache-dir`s
    - Candidate B2 -- `pla` verbs that never scan stop importing the collector package (re-proposal of iter-561 B2, now with a verb census)
    - Candidate B3 -- `pla` skips pydantic's site-packages entry-point plugin scan, making startup ~6% faster and validation independent of whatever happens to be installed
    winner: A1
    ship: PUSHED d41bc2a
  iter-566
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- (CI pin, integrity first) the red public build is ENVIRONMENTAL: argparse on newer CPython patches prints `--collector` choices unquoted
    - Candidate A2 -- `explain --title TITLE`: audit a goal by the same name every paste hint now prints (re-proposal of iter-564 A1)
    - Candidate A3 -- paste hints print `--title=<quoted>` so a dash-leading title round-trips (iter-565 reviewer NIT)
    - Candidate B1 -- (pinned: red public build) one `_add_collector_flag` helper with a stable-message `_collector_name` validator replaces the three hand-copied `--collector` blocks and greens CI with no oracle edits
    - Candidate B2 -- `_compute_diff` builds `added` and `removed` through one local `_side_row(goal)` instead of two identical 10-line loops
    - Candidate B3 -- one `_bounded_number(kind, *, lo, inclusive, finite)` validator factory replaces `_positive_int`, `_positive_float`, `_non_negative_int`, `_non_negative_float`, `_finite_float`
    winner: B1
    ship: PUSHED ff41c6d
  iter-565
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- a bad `--scripted-responses` file names its path (the one JSON flag iter 564's B1 fix missed)
    - Candidate A2 -- a slate/checkpoint that is not JSON (or not an object) says so, instead of a bare "1 validation error"
    - Candidate A3 -- `runs` stops labelling a present-but-corrupt checkpoint `(no checkpoint)`
    - Candidate B1 -- paste-ready `pla dispatch` hints print `--title '<title>'` (stable across rescans) instead of the random `--goal-id` that a rescan kills
    - Candidate B2 -- the graded gate dispatches by `--title` across a rescan, so `dispatch --title` gets its first executable consumer
    - Candidate B3 -- `scan`'s human output ends with one paste-ready `next:` dispatch line for its top goal, so the read-only verb has a route to action
    winner: B1
    ship: PUSHED 9b6ee86
  iter-564
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `explain --title TITLE`: audit one slate goal by normalized title, the read-only sibling of `dispatch --title`
    - Candidate A2 -- `trend --title TITLE`: narrow the persistence report and its `--fail-on-persist` gate to one named goal
    - Candidate A3 -- `scan --decline FILE`: hide user-declined titles from the printed slate (VIEW filter; the written slate stays complete) with a `declined: N hidden` trailer -- re-proposal of iter-563 B2 / ROADMAP #194
    - Candidate B1 -- An undecodable slate or checkpoint prints a bare `'utf-8' codec can't decode ...` line that names neither the file nor its kind
    - Candidate B2 -- A UTF-8 BOM makes every JSON input fail, and slate/checkpoint report it as a "validation error" even though the JSON is valid
    - Candidate B3 -- `runs` labels a corrupt checkpoint `(no checkpoint)`, so neither the table nor `runs --json` can tell "file missing" from "file present but unreadable"
    winner: B1
    ship: PUSHED b743f37
  iter-563
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- the exit-code-2 contract (`_EXIT_CODES[2]`, `main` docstring, README row 2) omits `run --decline FILE`'s exit 2; grow all three surfaces and pin them with a flag x fault oracle (re-proposal of iter-562 B1)
    - Candidate A2 -- README's one surviving `path:LINE` locator (`src/proactive_loop/cli.py:617`) now lands on `_exit_code_epilog`, not the path-namespace code; re-cite it by symbol and extend the ROADMAP-only line-locator ban to README
    - Candidate A3 -- ROADMAP #194 (`scan --suppress FILE`) is still QUEUED behind a design question that `run --decline` (#346/#349) already answered; rewrite the row SHORTER and record the settled reasoning (re-proposal of iter-562 B2)
    - Candidate B1 -- `dispatch --title TITLE`: dispatch a slate goal by its normalized title instead of the per-scan random `--goal-id`
    - Candidate B2 -- `scan --decline FILE`: hide user-declined titles from the printed slate (VIEW filter, written slate stays complete) with a `declined: N hidden` trailer -- re-proposal of ROADMAP #194, now unblocked
    - Candidate B3 -- `trend --decline FILE`: declined titles stop counting toward `--fail-on-persist`, so a CI persistence gate can clear on a consciously accepted goal
    winner: B1
    ship: PUSHED f76505d
  iter-562
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- `run --skip-done` and `runs --prune` filters read only `checkpoint.json`, not the full `_run_row`
    - Candidate A2 -- `_count_artifacts` counts with one `os.walk`/`scandir` pass instead of `Path.rglob("*") + is_file()`
    - Candidate A3 -- `make demo` stops paying for 12 `uv run` re-resolves on a 1.8 s graded gate step
    - Candidate B1 -- the exit-code-2 contract (epilog, `main` docstring, README row 2) omits `run --decline FILE`'s exit 2, and README row 2 still has the `--out` case backwards
    - Candidate B2 -- ROADMAP #194 is still QUEUED behind a "BLOCKING DESIGN QUESTION" that iter 557 already answered, and it claims "nothing in `src/` implements suppression"
    - Candidate B3 -- README/SPEC `run --decline` and `--skip-done` prose omits two shipped facts: the file is read as UTF-8 with a BOM stripped, and skips appear only on stderr (`--json` cannot tell "declined" from "nothing to dispatch")
    winner: A1
    ship: PUSHED 19dfbbf
  iter-561
    lenses: simplification-and-deletion
    - Candidate A1 -- one `_bounded_number` validator factory replaces the five hand-copied argparse `type=` validators (`_positive_int`, `_positive_float`, `_non_negative_int`, `_non_negative_float`, `_finite_float`)
    - Candidate A2 -- `signals`: select once in `_cmd_signals`, and derive the human `--summary` table from `_signals_summary_payload` instead of recounting
    - Candidate A3 -- one `_add_collector_flag` helper replaces the three hand-copied `--collector` argparse blocks (scan/run/signals) and deletes their false comments (re-proposal of iter-555 A3 / iter-560 B1)
    - Candidate B1 -- the live `--collect-only` suite census runs once per pytest worker, not once per oracle (re-proposal of iter-550 A2 / iter-555 A3, now measured at durations=0)
    - Candidate B2 -- `pla` verbs that never scan stop importing the collector package at startup
    - Candidate B3 -- the error-path arms of the two longest single tests call `cli.main()` in-process instead of spawning `pla`
    winner: R1
    ship: PUSHED a05b830
  iter-560
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- commit a `.python-version` (`3.12`) so a fresh clone's README quickstart (`uv sync --locked` -> `uv run pytest`) runs on a CI-graded interpreter
    - Candidate A2 -- `run --json` publishes a `skipped` list (`[{title, reason: "declined"|"done", run_id?}]`), so a script can tell "I declined it" from "nothing to do" (re-proposal of iter-559 C1 / iter-553 A1)
    - Candidate A3 -- the graded gate (`make demo` + CI) runs `run --decline FILE --dry-run` against a checked-in decline file and grades the skip, giving iter 557's fail-closed flag its first executable consumer (re-proposal of iter-559 C2)
    - Candidate B1 -- one `_add_collector_flag(parser, *, verb_noun, extra="", default_noun)` replaces the three hand-copied `--collector` argparse blocks on scan/run/signals, and deletes their two now-false comments (re-proposal of iter-555 A3)
    - Candidate B2 -- `_compute_diff` builds `added` and `removed` through one local `_side_row(goal)` instead of two identical 10-line loops (re-proposal of iter-555 A2)
    - Candidate B3 -- one `_report_run(goal, dispatched, *, as_json)` owns the "human summary, or summary-to-stderr plus one document" ending of `dispatch` and `resume`, and the single-caller `_dispatch_goal` wrapper is deleted (re-proposal of iter-549 A2)
    winner: A1
    ship: PUSHED 49eeb5a
  iter-559
    lenses: hardening/DX, integration-and-adoption
    - Candidate B1 -- the agent's own file tools (loop/tools.py) read and write UTF-8, so a C-locale run no longer fails every non-ASCII tool step
    - Candidate B2 -- `run --decline FILE` strips a UTF-8 BOM, so a Notepad-saved decline list no longer fails OPEN on its first title
    - Candidate B3 -- `run --decline` warns on stderr about each decline line that matches no goal in the slate (typo / stale-title DX)
    - Candidate C1 -- `run --json` publishes a `skipped` list (`[{id, title, reason: "declined"|"done", run_id}]`), so a script can tell "I declined it" from "there was nothing to do"
    - Candidate C2 -- the graded gate (`make demo` + CI) runs `run --decline --dry-run` against a checked-in decline file and grades the skip, giving iter 557's fail-closed flag its first executable consumer
    - Candidate C3 -- `PLA_DECLINE_FILE` env default for `run --decline` (shown by `pla config`), so a scheduler adopts one standing decline list without re-passing the path on every invocation
    winner: B2
    ship: REVERTED
  iter-558
    lenses: new-capability
    - Candidate A1 -- `trace --latest`: trace the newest run under `--state-dir`, chosen by the persisted `RunState.created_at` (re-proposal of iter-545 B2)
    - Candidate A2 -- `trend --last N`: count persistence over only the newest N ticks of a watch stream, so `--fail-on-persist` can clear (re-proposal of iter-545 B1)
    - Candidate A3 -- `run`/`dispatch --allow-tool NAME` (repeatable): narrow one dispatch's ACT sandbox, persisted so `resume` keeps it (ROADMAP #212; re-proposal of iter-557 B3)
    - Candidate B1 -- Persisted state is read and written in the LOCALE encoding: a slate made under a UTF-8 locale crashes `explain` under the C locale (exit 1)
    - Candidate B2 -- `run --decline FILE` fails OPEN on a UTF-8 BOM: the first declined title is silently dispatched
    - Candidate B3 -- `run --decline` silently ignores an entry that matches no goal, so a one-letter typo in a title also buys the dispatch
    winner: B1
    ship: PUSHED 33572c2
  iter-557
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README exit-code row 2 still prints the inverted `--out ... is not a directory` clause that iter 556's review fixed only in `_EXIT_CODES[2]`
    - Candidate A2 -- SPEC.md's `pla watch` entry asserts three things the code stopped doing (narrowed re-proposal of iter-556 B2)
    - Candidate A3 -- the README env-var table publishes an accepted range for 1 of 15 `PLA_*` rows, though out-of-range is fatal (exit 1) on every verb (re-proposal of iter-556 B3)
    - Candidate B1 -- `run --decline FILE`: a user-curated, newline-delimited list of goal titles that `run` never auto-dispatches (the selection-time half of ROADMAP #194, unblocked by #340's precedent)
    - Candidate B2 -- `watch --dispatch`: each tick auto-dispatches its top not-yet-done AUTO_DISPATCH goal, implying `--skip-done` (re-proposal of iter-551 B1 / iter-552 A1)
    - Candidate B3 -- `run`/`dispatch --allow-tool NAME` (repeatable): narrow one dispatch's ACT sandbox, persisted so `resume` keeps it (ROADMAP #212)
    winner: B1
    ship: PUSHED 5889b68
  iter-556
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- `run --skip-done` and `runs --prune` filters read only `checkpoint.json` through one lean `_run_status_goal(run_dir)`, not the full `_run_row` (re-proposal of iter-555 B-slate A1, now prototyped)
    - Candidate A2 -- `runs --status/--goal` filters on the lean `(status, goal)` first and builds full `_run_row`s only for the matches
    - Candidate A3 -- todos and test_posture compute the relative dir ONCE per `dir_source.walk` directory, not `Path.relative_to(root)` once per file
    - Candidate B1 -- `pla --help`'s exit-codes block and `main()`'s docstring contradict the code on input-file faults, and the README table omits the malformed-signal-document case (re-proposal of iter-553 A3; it lost once and was never refuted)
    - Candidate B2 -- SPEC.md's verb entries omit 6 shipped flags, and the `pla watch` entry asserts two things the code stopped doing
    - Candidate B3 -- the README env-var tables publish no accepted range for 8 of 9 numeric `PLA_*` knobs, though out-of-range fails every verb with exit 1
    winner: B1
    ship: PUSHED b6ef0d1
  iter-555
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Delete `_reject_non_finite` and the three `+inf` field validators; pydantic's `Field(allow_inf_nan=False)` enforces the same rule
    - Candidate A2 -- `_compute_diff` builds `added` and `removed` with one local `_row(goal)` instead of two identical 10-line loops
    - Candidate A3 -- One `_add_collector_flag(p, noun, verb, extra="")` replaces the three hand-copied `--collector` argparse blocks on `scan`/`run`/`signals`, deleting their stale comments
    - Candidate A1 -- `run --skip-done` and `runs --prune` filters read only `checkpoint.json` per run dir, not the full `_run_row` (meta.json plus an artifacts `rglob`)
    - Candidate A2 -- Start the two git child processes when the scan begins, so they run alongside the in-process collectors (re-proposal of iter-550 A1, re-measured)
    - Candidate A3 -- The suite's live `--collect-only` census runs once per pytest worker instead of 14 times (re-proposal of iter-550 A2, re-measured)
    winner: A1
    ship: PUSHED 19f14a5
  iter-554
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `run --skip-done --json` publishes what it skipped, and the human tail stops saying "no auto-dispatchable goal" when there was one
    - Candidate A2 -- the graded gate (`make demo` + CI) runs `run --skip-done` a second time and grades the skip, so the iter-551 flag gets its first executable consumer
    - Candidate A3 -- put the `watch --out-dir` -> `diff --dir` -> `trend --dir` stream arc inside the graded gate (re-proposal; what is different now)
    - Candidate B1 -- delete `_reject_non_finite` and all three `+inf` field validators; pydantic's own `allow_inf_nan=False` enforces the same rule
    - Candidate B2 -- `_compute_diff` builds its `added` and `removed` rows with one `_diff_row(goal)` instead of two identical 9-line loops
    - Candidate B3 -- one `_add_collector_flag(p, noun, extra="")` replaces the three hand-copied `--collector` argparse blocks on `scan`/`run`/`signals`, deleting their stale comments
    winner: A1
    ship: PUSHED 5e68c1d
  iter-553
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `runs` aborts the WHOLE listing (exit 1) when one run dir is unreadable, breaking `_run_row`'s own "one bad run must never abort the listing" contract
    - Candidate A2 -- `watch --out-dir` into an unwritable dir burns every tick, labels each write fault "scan N failed", persists nothing, and exits 0
    - Candidate A3 -- `--help`'s exit-code contract says a malformed input file exits 1, but the three signal-document flags exit 2; make the published table true and pin it with an input-flag x fault matrix
    - Candidate A1 -- `run --json` publishes the goals `--skip-done` skipped, so a script can tell "already done" from "nothing to do"
    - Candidate A2 -- the graded gate (make demo + CI) exercises `run --skip-done` for the first time
    - Candidate A3 -- the `skipped (already done)` line names a run the user cannot paste; add the paste-ready `pla trace --run-dir` next step
    winner: A2
    ship: PUSHED 035e4fb
  iter-552
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `watch --dispatch`: the namesake proactive loop finally ACTS, auto-dispatching each tick's top not-yet-done AUTO_DISPATCH goal
    - Candidate A2 -- `resume --all`: recover every unfinished run under `--state-dir` in one call, in persisted `created_at` order
    - Candidate A3 -- `scan --skip-done`: the user-facing slate stops presenting finished goals as fresh `auto_dispatch` work (a VIEW annotation, not an input filter)
    - Candidate B1 -- `runs` rejects a `--state-dir` that exists but is not a directory (exit 2), the same way `run`/`scan`/`dispatch` already do
    - Candidate B2 -- the four slate-reading verbs say "slate file not found" for a path that EXISTS as a directory; name the real fault, from one helper
    - Candidate B3 -- `--scripted-responses` load faults name the flag and the file (re-proposal; lost 2x, never refuted)
    winner: B1
    ship: PUSHED 01b0164
  iter-551
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README's "`make demo` runs the following" shows 1 of the recipe's 13 commands; publish the whole ordered pipeline and bind it to the `demo:` recipe
    - Candidate A2 -- `make help` publishes "the five graded examples/ consumers" and a demo line that hides the grading; tie the count word to the files on disk
    - Candidate A3 -- the five consumer paragraphs teach a spelling the repo never runs; make each paste-ready recipe the one `make demo` actually executes
    - Candidate B1 -- `watch --dispatch`: the namesake proactive loop finally ACTS, auto-dispatching each tick's top AUTO_DISPATCH goal the way `run` does
    - Candidate B2 -- `run --skip-done`: never re-dispatch a goal that already has a `done` run under `--state-dir`; act on the next AUTO_DISPATCH goal instead
    - Candidate B3 -- `resume --all`: after a crash, recover every interrupted run under `--state-dir` in one verb, in persisted `created_at` order
    winner: B2
    ship: PUSHED e29f8ea
  iter-550
    lenses: performance-and-throughput
    - Candidate A1 -- Start the two git child processes when the scan begins, so they run alongside the in-process collectors instead of blocking in turn
    - Candidate A2 -- Run the suite's live `--collect-only` census once per pytest worker, not 14 times
    - Candidate A3 -- Cut CLI cold start for verbs that never scan (`--help`, `diff`, `verify`, `trace`, `runs`, `kinds`)
    - Candidate A -- The README's graded-gate tour shows 6 of the 8 `pla` gate commands; the `--baseline` round trip and the `--fail-on-kind` self-scan appear nowhere
    - Candidate B -- "`make demo` runs the following" shows one command, but the recipe has been 2 steps before it since iter 547 (the fixture mtime stamp is undocumented)
    - Candidate C -- README CLI-table flag census, re-proposed: 4 shipped flags are still in no verb row (re-measured at HEAD)
    winner: A1
    ship: PUSHED 4af4983
  iter-549
    lenses: simplification-and-deletion
    - Candidate A1 -- Route the last four plain `--json`/human tails (trace, signals --summary, signals listing, explain all-goals) through `_emit`, and fold the two signals tails into ONE call
    - Candidate A2 -- One `_report_run(goal, dispatched, *, as_json)` owns the "human summary, or summary-to-stderr + one document" ending of `dispatch` and `resume`, and the single-caller `_dispatch_goal` wrapper is deleted
    - Candidate A3 -- `scan` and `run` share one `--snapshot` output-target pre-check instead of two copy-pasted guard blocks
    - Candidate B1: memo digests use `hashlib.sha256` (hardware-accelerated) instead of `hashlib.blake2b`, truncated to the same 16 bytes
    - Candidate B2: one content digest per distinct text per scan, handed out by `text_source` (re-proposal: iter-543 B2, iter-544 A1)
    - Candidate B3: syntax_error's pyc probe consults the cached `__pycache__` listing before opening, and indexes pytest pycs by stem (re-proposal of iter-543 B3 and iter-544 A2+A3, with a measured, smaller payoff)
    winner: B1
    ship: PUSHED a4e620c
  iter-548
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `make demo` grades `resume --json` of its own finished run with the shipped `examples/check_run.py` (re-proposal of iter-541 B2; its prerequisite has since shipped)
    - Candidate A2 -- `verify --json` gets its first consumer, so CI's armed citation gate can no longer pass VACUOUSLY on a slate that cites nothing
    - Candidate A3 -- the default-provider "offline, no API key" on-ramp is never exercised by the graded gate: every demo/CI invocation passes `--provider scripted` explicitly
    - Candidate B1 -- Route the five remaining hand-rolled `--json`/human tails (runs, explain, verify, diff, trend) through the shipped `_emit` seam
    - Candidate B2 -- One `remember_under_cap(memo, key, value, cap)` in `collectors/base.py` replaces the FIFO eviction rule copied into four collectors (re-proposal)
    - Candidate B3 -- One `_trip_gate(line) -> int` owns the five exit-5 gate tails (verify, signals x2, diff, trend) and their four restated "STDERR, one line, no `error:` prefix" comments
    winner: B1
    ship: PUSHED bc68061
  iter-547
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- The CI `--baseline` round-trip step is a clock race: re-stamp the fixture so both halves read the weight-1.0 plateau (fixes red run 41129475742)
    - Candidate A2 -- ROADMAP #218 conftest half: an autouse `tests/conftest.py` strips ambient `PLA_*` vars, so one exported knob no longer reds a clean checkout
    - Candidate A3 -- Make the "vacuous locally, live in CI" gap visible: the round-trip gate asserts its own non-vacuousness (`recent_file` > 0 on the produce side)
    - Candidate B1 -- `signals --github`: print each REPORTED signal as a GitHub Actions workflow-command annotation, so CI's three live signal gates surface findings on the PR/commit view instead of only in a raw log
    - Candidate B2 -- CI uploads `.pla_runs/` as a job artifact (`actions/upload-artifact@v4`, `if: always()`), so the demo's slate, snapshot and run checkpoint can be downloaded from every Actions run, including the red ones
    - Candidate B3 -- `signals --baseline` names its near-misses: one stderr line when reported signals differ from a recorded entry ONLY in `weight`
    winner: A1
    ship: PUSHED 39f6b15
  iter-545
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- Re-land iter 544's README `watch --out-dir` correction, minus the unsanctioned ROADMAP char pin
    - Candidate A2 -- README CLI-table flag census: document the 4 unlisted flags and add a `--help` vs README-row oracle
    - Candidate A3 -- `resume`'s three short-form surfaces omit both shipped resume contracts (done-run no-op, iter-541 artifact adoption)
    - Candidate B1 -- `trend --last N`: count persistence over only the newest N ticks of a watch stream, so `--fail-on-persist` can clear once a goal is fixed
    - Candidate B2 -- `trace --latest`: trace the newest run under `--state-dir`, chosen by the persisted `RunState.created_at`, not by mtime or a glob
    - Candidate B3 -- `diff --fail-on-added`: exit 5 only when the newer slate has goals the older lacks
    winner: A1
    ship: PUSHED d051b2e
  iter-544
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- one blake2b per distinct text per scan: `text_source` computes the content digest once and todos / merge_conflict / syntax_error / broken_link reuse it
    - Candidate A2 -- syntax_error: index each `__pycache__` listing once (name set + stem -> names) instead of the O(stems x names) `startswith` scan in `_pyc_says_ok`
    - Candidate A3 -- syntax_error pyc probe: read the 16-byte header via `os.open`/`os.read` and skip opening an interpreter pyc the cached listing says is absent
    - Candidate B1 -- the README `watch --out-dir` section still says "two identical runs produce identical filenames", but since iter 542 a restarted watch continues after the stream's highest index
    - Candidate B2 -- README CLI-table flag census: four shipped flags appear in no verb row, and no test ties a row to its verb's parser
    - Candidate B3 -- `pla resume --help`, its README CLI-table row and SPEC.md:765 still describe resume before iter 536: no done-run no-op, no on-disk artifact adoption (iter 541)
    winner: B1
    ship: REVERTED
  iter-543
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- ROADMAP #163: fold `git_activity`'s inline gated child-repo walk into the one gated helper `working_tree` already owns
    - Candidate A2 -- ROADMAP #165 residual: `notes.py` and `todos.py` drop their hand-rolled `str(relative_to)` try/except for the shipped `BaseCollector._relative`
    - Candidate A3 -- One `_add_collector_flag(p, noun, extra="")` replaces the three hand-copied `--collector` argparse blocks on `scan`/`run`/`signals`
    - Candidate B1 -- broken_link: compute `_code_span_ranges(line)` only on lines where `_LINK_RE` actually matches
    - Candidate B2 -- one blake2b per distinct text per scan: `text_source` hands the content digest to todos / merge_conflict / broken_link / syntax_error instead of each re-encoding and re-hashing
    - Candidate B3 -- syntax_error: the pytest-pyc lookup is O(stems x names) per scan; index each `__pycache__` listing by stem once
    winner: B1
    ship: PUSHED 078785c
  iter-542
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `watch --out-dir` on an existing stream dir continues the tick numbering instead of clobbering `slate-001.json`
    - Candidate A2 -- `pla scan` prints the paste-ready `pla dispatch --slate ... --goal-id ID --yes` lines that `pla run` already prints (on STDERR)
    - Candidate A3 -- CI publishes the demo slate as a GitHub job summary: `pla scan --from-snapshot ... --format markdown >> "$GITHUB_STEP_SUMMARY"`
    - Candidate B1 -- one `remember_under_cap(memo, key, value, cap)` in `collectors/base.py` replaces the FIFO-eviction rule copied by hand into FOUR collectors
    - Candidate B2 -- collapse cli.py's five hand-written argparse numeric `type=` validators onto one factory
    - Candidate B3 -- the ACT sandbox's "first root where path is an existing dir" lookup, open-coded 3 times in `loop/tools.py`, becomes one `_resolve_dir(path)`
    winner: A1
    ship: PUSHED 42bd0a2
  iter-541
    lenses: hardening/DX, integration-and-adoption
    - Candidate A -- a bounded `pla watch --max-scans N` whose N ticks ALL fail exits 1, not 0
    - Candidate B -- `--scripted-responses` file faults name the flag and the file, not a raw errno
    - Candidate C -- suite env-hermeticity: an autouse `tests/conftest.py` that strips ambient `PLA_*` vars (ROADMAP #218)
    - Candidate B1 -- `resume` on a finished run reports `artifacts: []` even though its artifacts are on disk; publish what the run actually holds
    - Candidate B2 -- `make demo` + CI give `resume --json` its first executable consumer: re-invoke the demo's own done run and grade it with the shipped `examples/check_run.py`
    - Candidate B3 -- `pla scan` gives no way to reach `dispatch`: goal ids change on every scan and the table prints none, so add the paste-ready `pla dispatch ... --goal-id ID` lines `run` already prints, on STDERR
    winner: B1
    ship: PUSHED a41e489
  iter-540
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `trend --last N`: count persistence over only the newest N ticks of a watch stream, so the iter-539 gate can recover
    - Candidate A2 -- `diff --fail-on-added`: exit 5 only when NEW goals appear, so fixing something does not red the build
    - Candidate A3 -- `trace --latest`: trace the newest run under `--state-dir` without naming a random `run-<goal-id>` directory
    - Candidate B1 -- `make demo` fails when run a second time: the `trace --run-dir .pla_runs/run-*/` glob expands to 2 args
    - Candidate B2 -- a bounded `watch --max-scans N` whose N ticks ALL failed still exits 0 (re-proposal, new deterministic trigger and known cost map)
    - Candidate B3 -- `--scripted-responses` file faults leak a raw errno and never name the flag or file
    winner: B1
    ship: PUSHED 378b3f0
  iter-539
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- `pla resume --help`, the README CLI-table row and SPEC's `resume` line all omit the iter-536 done-run no-op
    - Candidate A2 -- README Configuration section never says what a bad `PLA_*` value does (iter-534 contract undocumented)
    - Candidate A3 -- README's "`scan`, `run`, `dispatch`, `resume` and `watch` each require a provider" over-claims: two shipped paths need none
    - Candidate B1 -- `trend --fail-on-persist N`: exit 5 when any goal has survived >= N ticks of a watch stream
    - Candidate B2 -- `dispatch --rank N` (and `explain --rank N`): act on the goal the table just numbered
    - Candidate B3 -- `run --max-goals N`: the sole autonomous verb dispatches the top N AUTO goals, not only the head (ROADMAP #192)
    winner: B1
    ship: PUSHED b3936c6
  iter-538
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- broken_link: compute `_code_span_ranges(line)` lazily, only on lines where `_LINK_RE` actually matches
    - Candidate A2 -- merge_conflict: run `_count_markers`' own `in` prefilter BEFORE the blake2b digest in `_memoized_count_markers`
    - Candidate A3 -- syntax_error: index each `__pycache__` listing once (name set + stem -> names map) and test membership before opening any pyc
    - Candidate B1 -- README's "only the diff's exit code is graded" code block omits the replay pair it describes (iter-535 drift)
    - Candidate B2 -- README Configuration section never says what a bad `PLA_*` value does (iter-534 contract is undocumented)
    - Candidate B3 -- `pla resume --help` and SPEC's `resume` line still say "load checkpoint, continue"; neither says a `done` run is a no-op (iter-536)
    winner: B1
    ship: PUSHED 9d41a44
  iter-537
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- delete the 22 redundant default kwargs (`detail=""` x8, `timestamp=None` x14) from the collectors' `ContextSignal(...)` calls
    - Candidate A2 -- one `content_digest(text)` in `collectors/base.py` replaces the 4-copy `_DIGEST_SIZE = 16` + blake2b rule
    - Candidate A3 -- `_search_files` and `_find_files` share one `_resolve_dir_root(path)`; delete their word-for-word 8-line resolution block and 6-line rationale comment (narrowed from 536 B2)
    - Candidate B1 -- todos inline-tag scan: find candidates with `str.find` on the already-lowered text, confirm each with `_INLINE_TAG_FINDITER_RE.match(text, pos)` -- 42.5 ms -> 11.7 ms (-31 ms, ~12% of the whole scan)
    - Candidate B2 -- index each `__pycache__` listing once in `_pyc_says_ok`: set-membership before opening the CPython pyc, plus a stem -> names map instead of a linear `startswith` scan -- ~21.3 ms -> ~17.7 ms
    - Candidate B3 -- overlap the `git_activity` + `working_tree` children in `cli._collect` (ROADMAP #302, re-measured)
    winner: B1
    ship: PUSHED 49c8a4c
  iter-536
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla resume` on a run that is already `done` becomes a no-op (0 LLM calls, same document, exit 0), so a supervising script can re-invoke it blindly
    - Candidate A2 -- `make demo` + CI wire the proactive watch stream: `pla watch --interval 0 --max-scans 2 --out-dir` -> `pla trend --dir --json`, graded by a new `examples/check_trend.py`
    - Candidate A3 -- On-ramp: `scan --from-snapshot FILE` stops requiring an existing `--workspace` it never walks
    - Candidate B1 -- one `remember_under_cap(memo, key, value, cap)` in `collectors/base.py` replaces the FIFO eviction rule hand-copied in FOUR collectors
    - Candidate B2 -- the ACT sandbox's READ-side root resolution, open-coded 9 times in `loop/tools.py`, collapses onto two private helpers (the read twin of iter-259's write-side collapse)
    - Candidate B3 -- `Settings` carries two single-field `+inf` validators where `RetryPolicy` already uses the general one-validator-many-fields rule; merge them
    winner: A1
    ship: PUSHED 6d6b1e1
  iter-535
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Restore ROADMAP.md byte headroom: move the test-unreferenced Done-ledger lines to ROADMAP_ARCHIVE.md
    - Candidate A2 -- Suite env-hermeticity: one autouse `tests/conftest.py` that strips every ambient `PLA_*` (ROADMAP #218)
    - Candidate A3 -- `pla config` warns on stderr about unrecognised `PLA_*` names, with a did-you-mean
    - Candidate B1 -- `make demo` + CI wire the proactive watch stream: `pla watch --max-scans 2 --interval 0 --out-dir` -> `pla trend --dir --json` graded by a new `examples/check_trend.py`
    - Candidate B2 -- Replay-determinism gate: `make check` + CI replay the demo's own snapshot (`pla scan --from-snapshot .pla_runs/snapshot.json`) and `pla diff --fail-on-change` it against the demo slate
    - Candidate B3 -- On-ramp: `scan --from-snapshot FILE` stops requiring an existing `--workspace` it does not walk
    winner: B2
    ship: PUSHED 5ea8d67
  iter-534
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `dispatch`/`run --allow-tool NAME`: narrow the ACT sandbox for one dispatch (ROADMAP #212)
    - Candidate A2 -- Per-category auto-dispatch thresholds `PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0` (ROADMAP #191)
    - Candidate A3 -- `signals`/`scan --max-items N`: let the user raise collector perception depth (ROADMAP #182)
    - Candidate B1 -- Make the suite env-hermetic: `tests/conftest.py` autouse fixture that strips every `PLA_*` var (ROADMAP #218, re-measured)
    - Candidate B2 -- Out-of-range `PLA_*` env values leak pydantic's multi-line dump and name the field, not the env var
    - Candidate B3 -- `pla config` warns on unrecognised `PLA_*` names (typo guard with did-you-mean)
    winner: B2
    ship: PUSHED 304686d
  iter-533
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- CI + Makefile type-check comments still say "the two example scripts" while the command names five
    - Candidate A2 -- Done ledger is missing three shipped features (3 of the last 4 `feat:` commits)
    - Candidate A3 -- `make demo`'s WHY block explains 2 of its 5 graded steps; the dispatch step's goal-id extraction has no rationale
    - Candidate B1 -- `dispatch`/`run --allow-tool NAME`: narrow the ACT sandbox for one dispatch (ROADMAP #212)
    - Candidate B2 -- Scan-time source grounding: report each goal's `sources` that match no perceived signal (ROADMAP #193)
    - Candidate B3 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`): 18th collector, 2nd relational (ROADMAP #122)
    winner: A1
    ship: PUSHED 80a07cb
  iter-532
    lenses: unknown
    - Candidate B1 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate B2 -- `todos` skip digest for prefilter-rejected files (-10 ms, -3.5% of scan)
    - Candidate B3 -- `notes` collector converts to the shared `dir_source` walk (ROADMAP row #210 batch 4 partial)
    - Candidate B1 -- README missing narrative paragraph for `check_dispatch.py` (5th graded consumer)
    - Candidate B2 -- SPEC §4.1 `syntax_error.py` bullet omits the `_ITERDIR_CACHE` pyc optimization shipped in iter 513
    - Candidate B3 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    winner: B1
    ship: PUSHED 090d7d3
  iter-531
    lenses: unknown
    - Candidate A1 -- Consolidate the 11 byte-identical `_loop(tools)` helpers onto ONE imported definition in `test_iter13_behavior.py`
    - Candidate A2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate A3 -- Retire ROADMAP row #170 to the archive: self-declared "not worth an iteration" since iter-147
    - Candidate B1 -- `_scan_items` line-starts: replace `_LINE_TERM_RE.finditer` with `splitlines(True)` (-28 ms, -7.2% of scan)
    - Candidate B2 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate B3 -- `_scan_items` lazy line-starts: build offset array only when finditer actually matches (dominated by B1)
    winner: B1
    ship: PUSHED bec51e9
  iter-530
    lenses: unknown
    - Candidate A1 -- `dispatch --dry-run` gains a graded consumer in `make demo` + CI
    - Candidate A2 -- README documents `python -m proactive_loop` as an installation-free on-ramp
    - Candidate A3 -- `policy --check-goal` gains its first gate consumer in `make check` + CI
    - Candidate B1 -- Consolidate the 11 byte-identical `_loop(tools)` helpers onto ONE imported definition in `test_iter13_behavior.py`
    - Candidate B2 -- Retire ROADMAP row #170 to the archive: self-declared "not worth an iteration" since iter-147
    - Candidate B3 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    winner: A1
    ship: PUSHED 8f1dbb5
  iter-516
    lenses: unknown
    - Candidate A1 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`): the 18th collector and 2nd RELATIONAL one
    - Candidate A2 -- `runs --goal TITLE`: filter past dispatched runs by the goal title that drove them
    - Candidate A3 -- `ReadmePresenceCollector` (`kind="readme"`): detect repos with source but no README
    - Candidate B1 -- Consolidate the 11 byte-identical `_loop(tools)` helpers onto ONE imported definition
    - Candidate B2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate B3 -- SPEC §4.1 `syntax_error.py` bullet omits the `_ITERDIR_CACHE` pyc optimization shipped in iter 513
    winner: A2
    ship: PUSHED 0976447
  iter-515
    lenses: unknown
    - Candidate A1 -- SPEC §4.1 `syntax_error.py` bullet omits the `_ITERDIR_CACHE` shipped in iter 513
    - Candidate A2 -- README's two newer graded consumers (`check_trace.py`, `check_runs_summary.py`) have no narrative paragraph
    - Candidate A3 -- SPEC §4.1 `todos.py` bullet omits the `finditer` rewrite shipped in iter 514
    - Candidate B1 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`): the 18th collector and 2nd RELATIONAL one (ROADMAP row #122)
    - Candidate B2 -- `runs --goal TITLE`: filter past dispatched runs by the goal title that drove them
    - Candidate B3 -- `scan --suppress FILE` / `run --suppress FILE`: let the user retire a goal that keeps coming back (ROADMAP row #194)
    winner: A2
    ship: PUSHED 99ffce5
  iter-514
    lenses: unknown
    - Candidate A1 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate A2 -- `todos` skip blake2b hashing for text_source cache-hit paths: 8.3 ms saved per cold scan
    - Candidate A3 -- `todos` _scan_items: MULTILINE `re.finditer` over the whole text instead of per-line `re.search` loop
    - Candidate B1 -- README's two newer graded consumers (`check_trace.py`, `check_runs_summary.py`) have no narrative paragraph
    - Candidate B2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate B3 -- SPEC §4.1 `syntax_error.py` bullet omits the `_ITERDIR_CACHE` shipped in iter-513
    winner: A3
    ship: PUSHED 61cd5f0
  iter-513
    lenses: unknown
    - Candidate A1 -- Consolidate the 11 byte-identical `_loop(tools)` helpers onto ONE imported definition
    - Candidate A2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate A3 -- Retire ROADMAP rows #165 and #170 to the archive: both self-declared "not worth an iteration"
    - Candidate B1 -- Cache `__pycache__` directory listings in `_pyc_says_ok`: 196 ms -> ~10 ms (-38% of scan)
    - Candidate B2 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate B3 -- `todos` whole-file prefilter: skip per-line regex on files with no tag keyword (~30 ms -> ~15 ms, -3% of scan)
    winner: B1
    ship: PUSHED 2468bdc
  iter-512
    lenses: simplification-and-deletion
    - Candidate A1 -- `runs --summary` gains its first graded consumer: `examples/check_runs_summary.py` wired into `make demo`
    - Candidate A2 -- `pla policy --check-goal` gains its first gate consumer: `make check` asserts the headline autonomy rule with no fixture, no LLM, no workspace
    - Candidate A3 -- README documents `python -m proactive_loop`: the shipped on-ramp has no user-facing mention
    - Candidate B1 -- Consolidate the 9 byte-identical `_loop(tools)` helpers onto ONE imported definition
    - Candidate B2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate B3 -- Retire ROADMAP rows #165 and #170 to the archive: both self-declared "not worth an iteration"
    winner: A1
    ship: PUSHED 69b467d
  iter-511
    lenses: unknown
    - Candidate A1 -- Consolidate the 9 byte-identical `_loop(tmp_path)` helpers onto ONE imported definition
    - Candidate A2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate A3 -- Suite environment hermeticity: a `tests/conftest.py` that strips `PLA_*` env vars (ROADMAP row #218)
    - Candidate B1 -- Consolidate the 11 byte-identical `_loop(tools)` helpers onto ONE imported definition
    - Candidate B2 -- `make hooks`: a one-command on-ramp that installs the shipped pre-commit gate
    - Candidate B3 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    winner: B2
    ship: PUSHED aad2471
  iter-507
    lenses: unknown
    - Candidate A1 -- Collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition
    - Candidate A2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate A3 -- Retire ROADMAP row #170 (self-declared "not worth an iteration") to the archive
    - Candidate B1 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate B2 -- Collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition
    - Candidate B3 -- `todos` per-line regex: replace the `_INLINE_TAG_RE.search(line)` per-line loop with a `MULTILINE` `finditer` over the whole text
    winner: A1
    ship: PUSHED 2cafad0
  iter-504
    lenses: unknown
    - Candidate A1 -- `PythonVersionDriftCollector` (ROADMAP row #122): the 18th collector, 2nd RELATIONAL
    - Candidate A2 -- `signals --max-items N` (ROADMAP row #182): raise the collector perception depth from the CLI
    - Candidate A3 -- `run`/`dispatch --allow-tool NAME` (ROADMAP row #212): narrow the ACT sandbox per dispatch
    - Candidate B1 -- Collapse the 13 byte-identical `_run(argv, capsys)` helpers onto ONE imported definition
    - Candidate B2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate B3 -- Suite environment hermeticity: a `tests/conftest.py` that strips `PLA_*` env vars (ROADMAP row #218)
    winner: B1
    ship: PUSHED 1157938
  iter-497
    lenses: unknown
    - Candidate A1 -- SPEC.md §4.5 `pla collectors` entry contradicts the live code on three points
    - Candidate A2 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate A3 -- SPEC.md §4.5 `pla collectors` human form claims `name  description` but the live output is `name  kind  description` (three columns)
    - Candidate B1 -- `PythonVersionDriftCollector` (ROADMAP row #122): the 18th collector, 3rd RELATIONAL
    - Candidate B2 -- `scan --focus TEXT` / `run --focus TEXT`: an intent channel for the scout
    - Candidate B3 -- `ReadmePresenceCollector` (`kind="readme"`): the open-source hygiene gap detector
    winner: A1
    ship: PUSHED 71e5838
  iter-496
    lenses: narrative-and-docs
    - Candidate A1 -- Overlap `git_activity` + `working_tree` subprocess children in `cli._collect` (ROADMAP row #302)
    - Candidate A2 -- `notes.py` reads its own `os.walk` instead of `dir_source`: convert to shared walk (ROADMAP row #210 batch 4)
    - Candidate A3 -- `_scan_items` in `todos.py`: skip the per-line `_CHECKBOX_RE.match` when `scan_checkbox` is False (micro-optimization of the hot inner loop)
    - Candidate B1 -- README "Nine collector modules" is stale: 11 now use dir_source
    - Candidate B2 -- README carries four mutually contradictory transparency-arc chains
    - Candidate B3 -- SPEC.md §2 Layout fence says "17 CLI verbs" but the roster comment says "17 verbs"
    winner: B2
    ship: PUSHED 2a98571
  iter-495
    lenses: performance-and-throughput
    - Candidate A1 -- Collapse the 13 byte-identical `_run(argv, capsys)` helpers onto ONE imported definition
    - Candidate A2 -- Retire ROADMAP row #170 to the archive: self-declared "not worth an iteration"
    - Candidate A3 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    - Candidate B1 -- `merge_conflict` prefilters the whole-text before `splitlines`: 65 ms -> ~30 ms (-5.3% scan)
    - Candidate B2 -- `todos` whole-file prefilter + MULTILINE finditer: 136 ms -> ~90 ms (-7% scan)
    - Candidate B3 -- Overlap `git_activity` + `working_tree` subprocess children: 40 ms -> ~20 ms (-3% scan) (ROADMAP row #302)
    winner: B1
    ship: PUSHED 060d9f5
  iter-494
    lenses: unknown
    - Candidate A1 -- `pla trace` gains its first executable consumer: `examples/check_trace.py` grades the dispatched run's transcript
    - Candidate A2 -- `make hooks`: a one-command on-ramp that installs the shipped pre-commit gate
    - Candidate A3 -- `pla runs --summary` gains its first executable consumer: the demo grades fleet-level resilience counters
    - Candidate B1 -- Collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition
    - Candidate B2 -- Collapse the 13 byte-identical `_run(argv, capsys)` helpers onto ONE imported definition
    - Candidate B3 -- Rename `test_catalog_has_sixteen_entries` to match its body's `== 17` assertion (ROADMAP row #232)
    winner: A1
    ship: PUSHED dc638e0
  iter-493
    lenses: unknown
    - Candidate A1 -- Collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition
    - Candidate A2 -- Cap the xdist pool with `--maxprocesses=8` (ROADMAP row #257)
    - Candidate A3 -- Rename `test_catalog_has_sixteen_entries` to match its assertion (ROADMAP row #232)
    - Candidate B1 -- `pla trace` gains its first executable consumer: the demo grades the dispatched run's transcript
    - Candidate B2 -- `pla runs --summary` gains its first executable consumer: the demo grades the fleet-level resilience counters
    - Candidate B3 -- `make hooks`: a one-command on-ramp that installs the shipped pre-commit gate
    winner: A2
    ship: PUSHED 897504e
  iter-480
    lenses: unknown
    - Candidate A1 — `watch --json`: machine-readable output for the namesake proactive-loop verb
    - Candidate A2 — `scan --focus TEXT`: an intent channel for the scout
    - Candidate A3 — `PythonVersionDriftCollector` (ROADMAP row #122): the 18th collector, 2nd RELATIONAL
    - Candidate B1 -- Collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition in `test_iter13_behavior.py`
    - Candidate B2 -- Cap the xdist pool with `--maxprocesses=8` (ROADMAP row #257, obstacle cleared iter-267)
    - Candidate B3 -- Rename `test_catalog_has_sixteen_entries` to match its assertion (ROADMAP row #232)
    winner: A1
    ship: PUSHED 4cff850
  iter-479
    lenses: unknown
    - Candidate A1 -- README has three mutually contradictory transparency-arc chains; none names the full shipped set
    - Candidate A2 -- SPEC_ARCHIVE.md header names no operational figures a relocator needs
    - Candidate A3 -- README "Try it on your own repo" section's LLM-free verb listing omits `verify` from the standalone seven
    - Candidate B1 -- `python -m proactive_loop` on-ramp (`__main__.py`)
    - Candidate B2 -- `PythonVersionDriftCollector` (ROADMAP row #122, the 18th collector)
    - Candidate B3 -- `watch --json`: machine-readable output for the one verb of 17 that lacks it
    winner: B1
    ship: PUSHED 821ddc0
  iter-478
    lenses: unknown
    - Candidate A1 -- fix _pyc_says_ok's pytest pyc suffix guard: isdigit() rejects every real pytest version (697 ms -> ~100 ms, -58% scan)
    - Candidate A2 -- overlap git_activity + working_tree subprocess children in cli._collect: 52 ms -> ~28 ms (-2.3% scan)
    - Candidate A3 -- todos: skip the per-line regex loop for non-matching files via a whole-file prefilter (217 ms -> ~170 ms, -4.6% scan)
    - Candidate B1 -- README `tools` paragraph claims to "complete" the transparency arc but two later verbs extend it
    - Candidate B2 -- SPEC_ARCHIVE.md header names no operational figures a relocator needs
    - Candidate B3 -- README's LLM-free verb summary omits `collectors`, `providers`, `config`, and `verify`
    winner: A1
    ship: PUSHED 08c44a8
  iter-477
    lenses: unknown
    - Candidate A1 -- collapse the 12 byte-identical `_registry(tmp_path)` helpers onto ONE imported definition in `test_iter13_behavior.py`
    - Candidate A2 -- retire ROADMAP rows #165 and #170, whose own Status text declares them void / not-worth-an-iteration
    - Candidate A3 -- rename `test_catalog_has_sixteen_entries` to `test_catalog_has_seventeen_entries` (ROADMAP row #232)
    - Candidate B1 -- extend `syntax_error`'s pyc trust to pytest's assertion-rewritten pyc: 310 ms -> ~4 ms (-53% scan)
    - Candidate B2 -- `todos`: replace the per-line `re.search` loop with `MULTILINE` `finditer`: 167 ms -> ~50 ms (-20% scan)
    - Candidate B3 -- overlap the two serial git children in `cli._collect`: 32 ms -> ~16 ms (-3% scan)
    winner: B1
    ship: PUSHED bd1f7da
  iter-476
    lenses: unknown
    - Candidate A1 -- `make hooks`: a one-command on-ramp for the pre-commit gate the repo already ships
    - Candidate A2 -- `pla trace` gains its first executable consumer: the demo grades the dispatched run's transcript
    - Candidate A3 -- `runs --summary` gains its first executable consumer: the demo grades the fleet-level resilience counters
    - Candidate B1 -- collapse the 13 byte-identical `_run(argv, capsys)` helpers onto ONE imported definition in `test_iter158_behavior.py`
    - Candidate B2 -- delete the four tool-specific empty-`path` guards in `loop/tools.py` and let `_reject_unsafe` answer
    - Candidate B3 -- retire ROADMAP rows #165 and #170, whose own status text declares them void/not-worth-an-iteration
    winner: B1
    ship: PUSHED defbb95
  iter-475
    lenses: hardening/DX -- iteration 475 (state dir) / repo HEAD 9c70704 (foundry iter 326), integration-and-adoption -- iteration 475 (state dir) / repo HEAD 9c70704 (foundry iter 326)
    - Candidate A1 -- conftest autouse that scrubs ambient `PLA_*` knobs (ROADMAP row #218, conftest half)
    - Candidate A2 -- commit `.python-version` = `3.12` so the local default leg is the CI floor by declaration
    - Candidate A3 -- ROADMAP.md sits ~171 chars under the `< 35_428` byte pin: make the stub-trim relief valve an oracle-checked headroom floor instead of a per-ship emergency
    - Candidate B1 -- `diff --fail-on-change` gets its first executable consumer: the graded gate re-scans the fixture and proves slate-level determinism (exit 0) in `make check` + CI
    - Candidate B2 -- exit 4 (and exit 3) get their first executable consumer from the demo's own slate: dispatch the held goal without `--yes` and assert 4 + an untouched state dir
    - Candidate B3 -- `python -m proactive_loop`: the interpreter-level, PATH-free on-ramp does not exist (`__main__.py`)
    winner: B1
    ship: REVERTED
  iter-474
    lenses: new-capability -- iteration 474 (state dir) / repo HEAD 4beda63 (foundry iter 325), hardening/DX -- iteration 474 (state dir) / repo HEAD 4beda63 (foundry iter 325)
    - Candidate A1 -- `PythonVersionDriftCollector` (ROADMAP row #122): the 2nd RELATIONAL collector, cross-checking `requires-python`, `.python-version` and the CI matrix floor
    - Candidate A2 -- `scan --suppress FILE` (ROADMAP row #194): let the user retire a goal that keeps coming back
    - Candidate A3 -- `run` / `dispatch --allow-tool NAME` (ROADMAP row #212): narrow the ACT sandbox for one dispatch
    - Candidates I dropped after checking DIRECTIONS.md
    - Candidate B1 -- CI job `timeout-minutes` plus a ratchet oracle over the untimed `subprocess.run(` calls in `tests/`
    - Candidate B2 -- conftest autouse that scrubs ambient `PLA_*` knobs (ROADMAP row #218, conftest half)
    - Candidate B3 -- commit `.python-version` = `3.12` so the local default leg is the CI floor by declaration
    winner: B1
    ship: PUSHED 9c70704
  iter-473
    lenses: new-capability -- iteration 473 (state dir) / repo HEAD 685a5ba (foundry iter 324)
    - Candidate A1 -- `collectors/dir_source.py`'s docstring tells only the BEFORE half and misquotes its sibling: state the AFTER figure bound to the live walk counter, and quote `text_source.py` as it actually reads
    - Candidate A2 -- `ROADMAP.md`'s header rule "Rows are dropped from this index once shipped" has an unstated exception that misled a scout: name the test-pinned exception in the header and bind it
    - Candidate A3 -- open ROADMAP row #302 prices its own leverage on the toy fixture only ("88% of the scan") when the recorded repo-root measurement puts the same pair at ~5%: carry both figures so the ranking reads honestly
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- `scan --focus TEXT`: an INTENT channel for the scout without making it a goal-taker
    - Candidate B2 -- `run --max-goals N` (ROADMAP row #192): dispatch the top N AUTO_DISPATCH goals, not only the head
    - Candidate B3 -- `signals --max-items N` (ROADMAP row #182): let the user raise the perception depth
    winner: A1
    ship: PUSHED 4beda63
  iter-472
    lenses: unknown
    - Candidate A1 -- extend `syntax_error`'s pyc trust to pytest's assertion-rewritten pyc (`<stem>.<cache_tag>-pytest-<ver>.pyc`): 250 of the 255 files still compiled at HEAD already carry a header-valid PEP 552 pyc under that name; the collector drops 493 -> 43 ms in an in-process simulation
    - Candidate A2 -- `todos`: replace the 51,926 per-line `re.search` calls with one anchored `MULTILINE` `finditer` per prefiltered file (iteration 466 A2, lost to a docs pick; re-measured at HEAD as the #2 row and the #1 row once A1 lands)
    - Candidate A3 -- the CLI import floor re-priced (iteration 471 B3 lost; the honest product-owned slice is `collectors` at 20.7 ms, because 85% of the floor is the pydantic tree the product cannot drop)
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- `SPEC.md` section 4.1 still promises `compile()` runs on "every `*.py` file" and that the size skip "is what keeps 'every `*.py` file' literally true"; since 3f1455d (one iteration ago) a pyc-vouched file is ALSO skipped unread, so the vision document contradicts the shipped collector -- correct the bullet and bind it two-sided to `_pyc_says_ok`
    - Candidate B2 -- `SPEC_ARCHIVE.md`'s header explains WHY prose relocates there but names none of the figures a relocator needs: the binding 94,400-B `SPEC.md` pin, the 95,500-B ceiling, the 100,000-B action point, the 500-B pointer budget, and the "newest section goes directly under the `---` rule" placement rule all live only in `tests/test_iter281/255/234` -- write them into the header and bind each to its constant
    - Candidate B3 -- `ROADMAP.md`'s header states "Rows are dropped from this index once shipped" while row #121 sits in the index with Status `**SHIPPED -- iter-139**`, the reasoning (a test-pinned archived-yet-live fixture, test_iter115/164/226) existing nowhere a roadmap reader looks -- and iteration 468's scout B proposed paying #121 as open work
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: B1
    ship: PUSHED 685a5ba
  iter-471
    lenses: simplification-and-deletion -- iteration 471 (state dir) / repo HEAD 6051524 (foundry iter 322)
    - Candidate A1 -- collapse the largest byte-identical test-helper family left after `_console_script`: the 23 verbatim `_run(argv, capsys)` definitions (152 redundant lines) onto ONE imported definition, mirroring `6051524`'s shape
    - Candidate A2 -- retire ROADMAP row #184 (`signals --fail-over N has had ZERO consumers since iter 145`) as SHIPPED-and-misreporting, with the same-commit replacement row the 20-row floor demands
    - Candidate A3 -- `_registry(tmp_path)` + `_loop(tools)` in the 12 tool-sandbox test modules: the single-topic variant of A1 (12 files, 128 redundant lines, one canonical module `test_iter13`)
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- pay ROADMAP row #299 (`syntax_error` trusts the PEP 552 `__pycache__` header before `compile()`), re-priced at HEAD: the honest win is -106 ms of a 666 ms scan (-16%), NOT the -55% the row states, so the row's number must be corrected in the same commit
    - Candidate B2 -- overlap the two independent git children (`git_activity` L61 `subprocess.run`, `working_tree` L71 `subprocess.run`): 43.5 of the fixture's 49.7 ms scan (88%) is two ~20 ms children waiting in SERIES inside `cli._collect`'s `for collector in all_collectors()` loop (L2373)
    - Candidate B3 -- the cost paid most often is the import floor: `pla --version` is 150 ms wall against a 30 ms bare interpreter, `import proactive_loop.cli` is 136-158 ms cumulative, and `cli.py:47-49` eagerly imports the whole `collectors` package (21-35 ms: 17 modules + `hashlib`/`_blake2` 7, `subprocess` 6.5, `json` 5, `tomllib` 3) for every verb, including the ~10 that never scan
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: B1
    ship: PUSHED 3f1455d
  iter-470
    lenses: unknown
    - Candidate A1 -- `run --max-seconds` (shipped e08085b, HEAD) has zero executable consumers: make the demo's own dispatch exercise the wall-clock ceiling and assert the BUDGET_EXHAUSTED exit
    - Candidate A2 -- `make hooks` on-ramp for the opt-in pre-commit gate (iteration 469 B2, lost to the re-land emergency, never refuted)
    - Candidate A3 -- a machine-readable output a neighbouring tool cannot yet script against: the `--json` / exit-code coverage of the verb roster is uneven
    - Candidate B1 -- retire ROADMAP row #184 (`signals --fail-over N has had ZERO consumers`) as SHIPPED: it has misreported its own ship for ~215 iterations, and the index sits EXACTLY on the 20-row floor
    - Candidate B2 -- collapse the 19 semantically identical `_console_script()` test helpers (27 definitions in 27 modules) onto ONE imported definition; the collected-body census is exhausted, so helper duplication is now the only duplication class left in `tests/` and it is under no oracle
    - Candidate B3 -- delete the four verb-named empty-`path` special cases in `loop/tools.py` (`head_file`/`tail_file`/`read_lines`/`stat_file`) and let the general rule `_reject_unsafe` answer, as the other five path tools already do
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: B2
    ship: PUSHED 6051524
  iter-469
    lenses: unknown
    - Candidate A1 -- make the twice-reverted `--max-seconds` tree clone-proof: delete the unsanctioned `35_428` ROADMAP byte pin from `tests/test_iter281_behavior.py` and `git add -N` the module BEFORE the tester runs, so test_iter172's census grades it in the worktree the way preship grades it in the clone
    - Candidate A2 -- close the worktree/clone gap at its source: one shared `tests/_corpus.py::corpus_test_modules()` = `git ls-files tests` UNION `git ls-files --others --exclude-standard tests`, adopted by test_iter172's `tracked_test_modules()` (the oracle that bit), so a census sees an untracked new module without anyone remembering `git add -N`
    - Candidate A3 -- CI job `timeout-minutes` plus a ratchet on the 39 untimed `subprocess` calls in tests/: proposed at iterations 463 (A2) and 468 (B2), lost to other picks both times, never refuted; re-priced by AST rather than grep
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- `runs --summary` (shipped iter 314) has zero executable consumers: make the demo's own fleet read it and grade the resilience counters it publishes
    - Candidate B2 -- the opt-in pre-commit gate has no on-ramp: `make hooks` installs `core.hooksPath hooks` (and `make help` lists it), so the built gate becomes a used one with one command
    - Candidate B3 -- `trace` (the PLAN/ACT/CHECK transcript) is never consulted by the demo or the gate: render the demo's own run and assert the transcript names the three phases
    winner: A1
    ship: PUSHED e08085b
  iter-468
    lenses: new-capability -- iteration 468 (state dir) / repo HEAD b51b8b3 (foundry iter 320)
    - Candidate A1 -- re-land `run` / `dispatch` / `resume --max-seconds N`: the L1 budget gains its missing TIME dimension, this time with the same-commit `SPEC_ARCHIVE.md` relocation that iteration 467 forgot
    - Candidate A2 -- `scan --focus TEXT`: the scout gets an INTENT channel without becoming a goal-taker
    - Candidate A3 -- `pla config show`: one verb that prints the effective autonomy contract (every `PLA_*` knob, its source, its value) so a user can SEE the policy the loop will run under before running it
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- the suite is still not environment-hermetic (ROADMAP row #218, conftest half): one exported `PLA_*` knob reds a clean checkout; a conftest autouse that scrubs `PLA_*` closes it and REMOVES collected items rather than adding any
    - Candidate B2 -- ~50 of the suite's `subprocess.run(` calls carry no `timeout=` and `.github/workflows/ci.yml` has no `timeout-minutes`: one wedged child costs 360 runner-minutes per leg and a badge stuck "in progress" (iteration 463 A2, lost to the ROADMAP-pin emergency, never re-proposed)
    - Candidate B3 -- ROADMAP row #121: close the deferred mypy `disallow_any_generics` flag (35 bare-generic `type-arg` sites: `cli.py` 19, `loop/tools.py` 15, `loop/executor.py` 1) so the public "fully type-hinted / PEP 561" claim is graded at strict, not permissive, settings
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: A1
    ship: REVERTED
  iter-467
    lenses: narrative-and-docs -- iteration 467 (state dir) / repo HEAD b51b8b3 (foundry iter 320), new-capability -- iteration 467 (state dir) / repo HEAD b51b8b3 (foundry iter 320)
    - Candidate A1 -- `SPEC_ARCHIVE.md`'s header explains WHY prose relocates there but names neither figure a relocator needs (the 95,500-byte `SPEC.md` ceiling and the 500-byte summary-pointer budget live only in `tests/test_iter255_behavior.py`); write them into the header and bind them to the constants
    - Candidate A2 -- `collectors/dir_source.py`'s docstring prices the shared-walk seam only in the BEFORE tense ("13 os.walk traversals ... ~915 ms") and never states the AFTER; add the one line bound to the published `WALK_BUDGET`
    - Candidate A3 -- a shipped artifact reports a stale figure (being located: README reference sections below the human-owned marker, docs/, role cards vs. the collector/verb roster at HEAD)
    - Candidate B1 -- `run` / `dispatch` / `resume --max-seconds N`: the L1 budget gains its missing TIME dimension
    - Candidate B2 -- `scan --focus TEXT`: the scout gets an INTENT channel without becoming a goal-taker
    - Candidate B3 -- a committed policy file `<state-dir>/settings.toml`, read by `tomllib`, so the autonomy contract stops being retyped as `PLA_*` on every invocation
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: B1
    ship: REVERTED
  iter-466
    lenses: unknown
    - Candidate A1 -- `syntax_error` trusts the interpreter's own PEP 552 `__pycache__` header before paying `compile()`: 379 ms of a 657 ms one-shot scan is spent re-proving files the interpreter has already compiled
    - Candidate A2 -- `todos` scans 51,889 lines with one `re.search` per line (50 ms) plus a `splitlines` per file; one anchored `MULTILINE` `finditer` over the shared text keeps the (relpath, lineno) contract and removes ~40 ms of the 170-200 ms row
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- ROADMAP row #109 tells every PM that `SPEC.md` "has NO size guard" at "90,269 chars"; two shipped oracles cap it at 95,500 bytes and redded iteration 464 on exactly that guard -- retire the row into the ledger + archive as superseded by #179/#270
    - Candidate B2 -- `SPEC_ARCHIVE.md`'s header explains WHY prose moves there but names neither figure a relocator needs: the 95,500-byte `SPEC.md` ceiling and the 500-byte summary-pointer budget live only in `tests/test_iter255_behavior.py`; write them into the header and bind them to the constants
    - Candidate B3 -- `collectors/dir_source.py`'s docstring prices the shared-walk seam only in the BEFORE tense ("13 os.walk traversals ... ~915 ms" on a 3,000-file workspace) and never states the AFTER; add the one line bound to the published `WALK_BUDGET`
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: B1
    ship: PUSHED b51b8b3
  iter-465
    lenses: performance-and-throughput -- iteration 465 (state dir) / repo HEAD 5a7c0b9 (foundry iter 318)
    - Candidate A1 -- retire the 16 unpinned byte-identical duplicate test bodies (15 groups) and lower the census ratchet 17 -> 1
    - Candidate A2 -- collapse the four hand-copied FIFO content memos into ONE `FifoMemo` seam in `collectors/base.py`; the 12 public names stay as one-line delegations
    - Candidate A3 -- ROADMAP row #163: one definition site for the gated root+children git walk (`git_activity._collect` L128-146 folds onto the `working_tree` helper body)
    - Candidate B1 -- the suite's costliest child class is the `pla` console script (542 spawns / 235 s child wall at iter 430, 53% of all child time); ONE module's identical-argv group becomes one module-scoped result
    - Candidate B2 -- 42 nested-pytest spawn sites in 7 modules each run `pytest --collect-only -q -o addopts= -p no:cacheprovider` to learn ONE number (11 identical spawns x 2.21 s = 24.3 s child wall at iter 430)
    - Candidate B3 -- the 17 collectors run SERIALLY (the `--timings` rows sum exactly to TOTAL), and the two independent git children are 30 of a ~48 ms scan: overlap them and the in-repo scan drops ~30%
    - Candidates I dropped after measuring
    winner: A1
    ship: PUSHED 8862d04
  iter-464
    lenses: unknown
    - Candidate A1 -- `pla diff --fail-on-change`: the change feed has `--json` but no exit code a script can branch on; exit 5 (the gate code that already means "a finding") is the missing consumer-side half
    - Candidate A2 -- `hooks/pre-commit` arms 1 of CI's 3 signal gates: the count budget (`--fail-over`) exists only in the public gate, so a contributor learns of an overrun after the push
    - Candidate A3 -- exit 4 (NEEDS_APPROVAL) gets its first executable consumer: `make demo` dispatches the demo's own approval-gated goal WITHOUT `--yes` and asserts exit 4 plus an untouched state dir
    - Candidate B1 -- retire the 16 unpinned byte-identical duplicate test bodies (15 groups) and lower the census ratchet 17 -> 1
    - Candidate B2 -- ROADMAP row #163: one definition site for the gated root+children walk (`git_activity._collect` L128-146 folds into the `working_tree` helper body)
    - Candidate B3 -- ROADMAP row #165 residual: `notes.py:185` and `todos.py:396` stop hand-rolling `str(file_path.relative_to(root))` and call the shared `BaseCollector._relative`
    winner: A1
    ship: REVERTED
  iter-463
    lenses: unknown
    - Candidate A1 -- ROADMAP.md sits ONE char under `test_iter241::test_b09c`'s literal `< 35_428` pin, so the NEXT done-ledger row is a guaranteed red; buy measured headroom back in one relocation
    - Candidate A2 -- the CI job has no `timeout-minutes`, and ~50 of the suite's 130 `subprocess.run(` calls carry no `timeout=`; one wedged child costs 360 runner-minutes per leg and a badge stuck "in progress"
    - Candidate A3 -- commit `.python-version` = `3.12` so the LOCAL default leg is the CI floor by declaration, not by whatever `uv run --python X` last left in `.venv`
    - Candidate B1 -- the watch -> diff -> trend stream arc has ZERO executable consumer: the bundled driver was extended to feed two DIFFERENT ticks (iter 135) and the suite proves it, but `make demo` and CI never run it
    - Candidate B2 -- `hooks/pre-commit` arms 1 of CI's 3 signal gates: the count budget (`--fail-over 9` over notes/ci_config/dependencies/test_posture) exists only in the public gate, so a contributor learns of an overrun after the push
    - Candidate B3 -- `diff` has `--json` but no exit code a script can branch on: `--fail-on-change` (exit 5, the gate code that already means "a finding") is the missing consumer-side half of the change feed
    winner: A1
    ship: PUSHED 5a7c0b9
  iter-434
    lenses: simplification-and-deletion (iteration 434)
    - Candidate A1 -- `.pre-commit-hooks.yaml`: the `signals` gate becomes adoptable by a NEIGHBOURING repo through the pre-commit framework, bound to the same four kinds the hook and CI arm
    - Candidate A2 -- exit 4 gets its first executable consumer: the demo's own NEEDS_APPROVAL goal is dispatched WITHOUT `--yes` and the grader asserts exit 4 and an untouched state dir
    - Candidate A3 -- `pyproject.toml` `[project.urls]` + `classifiers` + `keywords`: the installable artifact finally points back at the repo, and it is proven NOT to drift `uv.lock`
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- the 21 byte-identical `_console_script` test helpers collapse to one imported definition (iteration 429 A2, re-priced now that A1 bought headroom)
    - Candidate B2 -- four roster-count freeze spellings (17 collectors / 14 tools / 7 providers / 17 verbs) become one parametrized oracle (iteration 429 A3, re-checked against test_iter263 pins)
    - Candidate B3 -- four collectors hand-roll the same process-wide content memo (`syntax_error`, `todos`, `merge_conflict`, `broken_link`); collapse them into one `ContentMemo` seam and keep the 12 public names as one-line delegations
    winner: A3
    ship: PUSHED 2ca1a66
  iter-433
    lenses: hardening/DX -- iteration 433 (state dir) / repo HEAD b6b933d (foundry iter 315)
    - Candidate A -- (placeholder, being measured)
    - Candidate B -- (placeholder, being measured)
    - Candidate B1 -- (being measured) a shipped surface nothing yet consults, wired to a real consumer
    - Candidate B2 -- (being measured) a machine-readable output a neighbouring tool could script against but cannot today
    - Candidate B3 -- (being measured) an on-ramp/default that turns a built capability into a used one
    stubs: 2 of 5 candidate line(s) are write-early placeholders, not measured candidates
    winner: B2
    ship: PUSHED cb07282
  iter-432
    lenses: new-capability -- iteration 432 (write-early checkpoint, being refined in place), hardening/DX -- iteration 432
    - Candidate A1 -- (being measured) a new user-facing capability grounded in an open ROADMAP row
    - Candidate A2 -- (being measured) a new consumer-side CLI capability the product lacks
    - Candidate A3 -- (being measured) a new-capability slice with zero collected-test ripple
    - Candidate B1 -- retire the 20-item hand-off wall: `test_iter270::test_b7` has become a permanent ban on adding 1..21 tests, which is the opposite of what it was written to guarantee
    - Candidate B2 -- the goals-less-document guard covers 1 of the 6 `_load_slate` call sites; move the presence check into the loader so `trend`/`diff`/`explain`/`dispatch` fail closed the way `verify` does
    - Candidate B3 -- ROADMAP row #218, the conftest half: one exported `PLA_*` knob still reds 12 tests in 9 modules, and the fix is legal under the 20-wall because it REMOVES a collected item rather than adding one
    - Candidates I dropped after checking DIRECTIONS.md or measuring
    winner: B1
    ship: PUSHED b6b933d
  iter-431
    lenses: narrative-and-docs -- iteration 431, new-capability -- iteration 431
    - Candidate A1 -- doc/code drift check (placeholder, being measured)
    - Candidate A2 -- stale figure in a shipped artifact (placeholder, being measured)
    - Candidate B1 -- (being measured) a new-capability slice grounded in an open ROADMAP row
    - Candidate B2 -- (being measured) a new user-facing CLI capability the product lacks
    - Candidate B3 -- (being measured) a new-capability slice with zero README-floor ripple
    - Candidates I dropped after checking DIRECTIONS.md
    winner: B2
    ship: PUSHED 4c9f951
  iter-430
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- the suite spawns the `pla` console script 542 times per run, 235 s of child wall (53% of all child-process time); the repeated identical argv groups are the slice
    - Candidate A2 -- 2,155 `git` spawns per suite run (80 s child wall), most of them against tmp workspaces that are NOT repos: iteration 429 B1's non-repo precheck, re-priced against the suite it was never priced against
    - Candidate A3 -- eleven tests each spawn the identical `pytest --collect-only -q -o addopts= -p no:cacheprovider` child (2.21 s each, 24.3 s child wall) to learn one number
    - Candidates I dropped after measuring
    - Candidate B1 -- ROADMAP row #122 has published a false ordinal AND a false roster fact for 285 iterations ("would be the 17th collector and only the 2nd RELATIONAL one"), and six later slates copied the error verbatim
    - Candidate B2 -- (being measured)
    - Candidate B3 -- (being measured)
    - Candidates I dropped after measuring
    stubs: 2 of 8 candidate line(s) are write-early placeholders, not measured candidates
    winner: A2
    ship: PUSHED 3e6fd88
  iter-429
    lenses: simplification-and-deletion (iteration 429), performance-and-throughput
    - Candidate A1 -- retire the 41 duplicate version-freeze tests, and make the census message-blind in the same commit
    - Candidate A2 -- the 415 duplicate test HELPERS: start with `_console_script`, copied 21 times
    - Candidate A3 -- collapse the four roster-count freeze spellings into one concept
    - Candidates I dropped after measuring
    - Candidate B1 -- the two child-process collectors spawn `git` even when no repo exists anywhere above the workspace: 89% of a scan's collector time buying ZERO signals
    - Candidate B2 -- (being measured) per-invocation cost of the read-only consumer verbs on a stream/slate of realistic size
    - Candidate B3 -- (being measured) the suite's current critical path re-priced at HEAD
    winner: A1
    ship: PUSHED 24f8e50
  iter-428
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- the shipped `signals` gate can be adopted only by a clone of THIS repo: no `.pre-commit-hooks.yaml`, so a neighbouring repo cannot consume it at all
    - Candidate A2 -- exit codes 3 and 4 are the product's headline safety contract and no gate ever produces one
    - Candidate A3 -- the installable artifact points nowhere back at the repo: `[project.urls]`, classifiers and keywords are all absent
    - Candidates I dropped after checking DIRECTIONS.md
    - Candidate B1 -- (being measured) dormant src helpers referenced only by tests
    - Candidate B2 -- (being measured) near-duplicate paths in the CLI
    - Candidate B3 -- (being measured) superseded roadmap/doc sections eligible for retirement
    winner: A1
    ship: REVERTED
  iter-427
    lenses: hardening/DX -- iteration 427, integration-and-adoption
    - Candidate A1 -- the repo's own anti-revert gauge reports 6 items of room where the truth is 0, and its docstring states the wrong action rule
    - Candidate A2 -- ROADMAP row #218: one exported `PLA_*` knob still reds a clean checkout, and the README publishes that knob as the supported config surface
    - Candidate A3 -- 10 skip sites carry a reason, and no invocation except the one gate CI never runs will print it
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    - Candidate B1 -- the L0 recovery arc gets its first executable consumer: `make demo` + CI grade `resume --json` with the grader that ALREADY SHIPS
    - Candidate B2 -- `pla providers` is the only surface that answers "what do I install to leave offline mode", and its 6 package names are bound to nothing the code actually imports
    - Candidate B3 -- the recovery command asks the user to retype two flags the product already knew: `meta.json` records the budget but not the provider
    - Candidates I dropped after measuring or after checking DIRECTIONS.md
    winner: A1
    ship: REVERTED
  iter-426
    lenses: new-capability, hardening/DX
    - Candidate A1 -- the 18th collector (`python_version_drift`, ROADMAP row #122): its 11 auto-added test items are a perfect fit for the new floor, but the count ripple is 31 files
    - Candidate A2 -- no committed settings file exists, so every policy this product accepts must be re-typed as a `PLA_*` env var on every invocation
    - Candidate A3 -- per-category autonomy thresholds (ROADMAP row #191): the gate has ONE global score for all six categories, and the per-goal key it needs ALREADY SHIPS
    - Candidate B1 -- the collector-degradation record reaches a verdict in 1 of 4 scan sites, and the 3 that PERSIST a document are the 3 nobody is watching
    - Candidate B2 -- `make readme-headroom` publishes the ceiling and hides the floor, so the gauge that exists to prevent a revert cannot say "adding 1-7 items is illegal"
    - Candidate B3 -- both graded populations print "1 skipped" with no reason, and 28 skip sites have no budget
    winner: A3
    ship: REVERTED
  iter-425
    lenses: narrative-and-docs (iteration 425), new-capability
    - Candidate A1 -- `SPEC.md` section 4.1 tells seven collectors to reuse a prune constant none of them imports, and the seam that actually owns it is named zero times in 95,479 chars
    - Candidate A2 -- ROADMAP row #257 advertises a -26.1% wall-clock win that this loop itself measured at -4.9%, and the falsification lives only in a state dir no reader will open
    - Candidate A3 -- `SPEC.md`'s `syntax_error` bullet still says the collector parses every `*.py` file, hiding the process-wide parse memo that is the single largest perf mechanism in the collector layer
    - Candidate B1 -- `trend --fail-on-persistence N`: the change feed cannot fail a build, while the perception layer has three gates
    - Candidate B2 -- `pla runs --summary`: the resilience counters exist per run and nowhere in aggregate
    - Candidate B3 -- the 18th collector `stale_branch`: the winner iteration 419 recorded and never landed
    - Candidates I dropped after checking DIRECTIONS.md
    winner: A1
    ship: PUSHED e4fcc52
  iter-424
    lenses: performance-and-throughput (iteration 424), narrative-and-docs (iteration 424)
    - Candidate A1 -- `todos` scans line-by-line with two regexes; one whole-text pass with one alternation cuts the product's second-hottest collector
    - Candidate A2 -- the suite pays test-module IMPORT once per xdist worker, so import-time work in a test module is multiplied by 12
    - Candidate A3 -- the per-invocation import floor, priced against the denominator iteration 412 never counted
    - Candidate B1 -- the `syntax_error` collector's published one-liner names two mutually exclusive mechanisms, and the falsification of the one it names lives only in a 480 KB archive
    - Candidate B2 -- the headroom figure this repo publishes to its own PM understates the binding suite-size wall, and that number burned a tester stage last iteration
    - Candidate B3 -- `SPEC.md` contradicts itself about the `Makefile`: the guarded fence names all recipes, the prose site still names four, and the ones it hides are the type oracle and both local gates
    winner: B3
    ship: PUSHED 27353d3
  iter-423
    lenses: simplification-and-deletion (iteration 423), performance-and-throughput (iteration 423)
    - Candidate A1 -- three roster constants are hand-copied into 12 test modules, and the fix pattern ALREADY SHIPPED (no `conftest.py` needed)
    - Candidate A2 -- `build_parser` declares one flag's contract up to four times, and the `--collector` choices expression is evaluated three times
    - Candidate A3 -- pay roadmap row #163: the gated `_dirs_to_scan` still has two implementations, and retiring the row BUYS roadmap headroom
    - Candidates I dropped after checking DIRECTIONS.md
    - Candidate B1 -- the last two nested pytest children run BYTE-IDENTICAL argv, and the loop has already shipped exactly this merge once
    - Candidate B2 -- the `-n 2` pin on the surviving children is a worker-count pin where `-n 0` is what two other sites already use
    - Candidate B3 -- (being measured) the per-scan work budgets vs what one scan actually spends
    - Candidates I dropped after checking DIRECTIONS.md
    winner: A1
    ship: PUSHED 6bf5bb1
  iter-422
    lenses: integration-and-adoption, simplification-and-deletion (iteration 422)
    - Candidate A1 -- the change-feed trio (`watch --out-dir` -> `diff --dir` / `trend --dir`) has zero consumers, and it is the one unconsumed surface that is a complete produce/consume pair
    - Candidate A2 -- the documented recovery chain dead-ends: `resume` after budget exhaustion exits 0 having made zero progress, and the one invocation that could progress exits 1
    - Candidate A3 -- `run_id` names two unrelated identities across the four published machine documents, so correlating the inventory with a dispatch document never matches
    - Candidates I dropped after checking DIRECTIONS.md
    - Candidate B1 -- 368 hand-copied test HELPERS (~2,630 lines) have no census at all, and unlike a collected test they can be deleted without touching the published floor
    - Candidate B2 -- the duplicate-test census is blind to a copy that differs only in its assertion MESSAGE, and that hides 59 more redundant collected tests
    - Candidate B3 -- ROADMAP row #121 is SHIPPED, sits in the live index only because a test demands it, and describes a mypy key that was DELETED
    winner: A2
    ship: PUSHED 0acff05
  iter-421
    lenses: hardening/DX -- iteration 421, integration-and-adoption -- iteration 421
    - Candidate A1 -- pay ROADMAP row #282: re-land iteration 420's salvage patch and advance the four stale pins it left behind
    - Candidate A2 -- the floor census is blind to a floor written as a bare integer, so a half-landed raise passes the census that exists to catch it
    - Candidate A3 -- every local gate reports a verdict without saying which interpreter produced it, and the repo's own Makefile calls that a live hole
    - Candidate B1 -- a goals-less JSON document is a legitimate TICK to `trend` and the NEWEST slate to `diff --dir`, so both publish a confident wrong number at exit 0 -- while the sibling consumer of the same loader refuses that exact document
    - Candidate B2 -- a second `watch --out-dir` into the same stream directory silently overwrites tick 001, so index order stops being time order and the index-keyed `diff --dir` reports the change feed BACKWARDS
    - Candidate B3 -- `runs` publishes a RUN ID that neither of its two consumers accepts: both `resume` and `trace` take a PATH, so the inventory verb's only output cannot be piped into either, and the bare id fails with a message that blames the checkpoint
    winner: A1
    ship: PUSHED c439272
  iter-420
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla runs --prune --keep-last N`: the only destructive verb can delete all or nothing, and cannot express a retention policy
    - Candidate A2 -- `pla watch --snapshot-dir DIR`: every slate in a watch stream is unverifiable, because the stream ships no evidence
    - Candidate A3 -- `dispatch` / `explain --goal-title TEXT`: the only handle on a goal is a per-scan random id, while the product's own `diff` and `trend` key on TITLE
    - Candidate B1 -- (being measured) the collected-item window is 6 and the tester's mandated new module is unpayable, so pay ROADMAP row #282 and reopen it
    - Candidate B2 -- (being measured) the suite is not environment-hermetic: one exported `PLA_*` knob reds a clean checkout (row #218)
    - Candidate B3 -- (being measured) targeted-subset cost: `-n auto` in addopts is paid by every engineer/reviewer subset run
    winner: B1
    ship: REVERTED
  iter-419
    lenses: narrative-and-docs, new-capability
    - Candidate A -- ten shipped oracles publish a roster count in their own NAME that their own body contradicts, and the class is 5x bigger than the "two oracles" both earlier slates priced
    - Candidate B -- the roadmap row that blocks every test-adding iteration publishes three figures, and all three are false today; the honest fix is to DELETE the numbers, not re-measure them
    - Candidate C -- the README calls `DIRECTIONS.md` "one block per iteration recording what was considered, what was rejected and why"; it has no block for 134 iterations and no rejection reason anywhere
    - Candidate B1 -- `scan --focus TEXT`: the scout has no INTENT channel, only a workspace path
    - Candidate B2 -- the 18th collector: `stale_branch`, the one git state nothing perceives
    - Candidate B3 -- `run` / `dispatch --max-seconds N`: the L1 budget has no TIME dimension
    winner: B2
    ship: PUSHED bf1bb92
  iter-418
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- settle ROADMAP row #257 (`--maxprocesses=N`): the pool cap relieves the 65% test 4.3x, buys -12.1% CPU, and buys almost no wall clock
    - Candidate A2 -- ROADMAP row #210 batch 4: the product's own scan still makes 8 physical tree traversals, and CI pays it 3x per leg
    - Candidate A3 -- ROADMAP row #169 (`--dist worksteal`): one string in `pyproject.toml` takes the suite 78.42s -> 55.43s, -29.3%
    - Candidate B1 -- README promises `DIRECTIONS.md` records "what was rejected and why"; the generator cannot emit either
    - Candidate B2 -- (being measured)
    - Candidate B3 -- (being measured)
    stubs: 2 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: A3
    ship: PUSHED 21b51f3
  iter-417
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- delete the one worktree-keyed `src/` ban; the correct general rule already ships in FOUR copies
    - Candidate A2 -- retire the three queued roadmap rows whose own status text says they are void or unfixable
    - Candidate A3 -- `_console_script` is hand-copied into 24 test modules, 296 lines, and the blocker that killed this twice does not apply
    - Candidate B1 -- one test is 65.6% of the suite wall clock and 0.59s of it is work
    - Candidate B2 -- the suite collects itself ~10 times per run, for the same immutable number
    - Candidate B3 -- (being priced: per-call CLI child startup, on the CI leg where CPU is the wall)
    winner: A1
    ship: PUSHED 17336d3
  iter-416
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- the front door answers a typo with a 407-byte roster wall and no `hint:` line
    - Candidate A2 -- `python -m proactive_loop` does not exist, and 25 test modules hand-roll around it
    - Candidate A3 -- `--json` is a one-way contract: on every refusal stdout is 0 bytes, so the machine channel carries no reason
    - Candidate B1 -- "what a `--slate` argument means" has no owner: the same 5-line resolve-and-refuse prelude is hand-copied at 5 call sites in 4 handlers
    winner: A1
    ship: REVERTED
  iter-415
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- two shipped oracles will demand that a SETTLED history row be rewritten with a number that iteration never published
    - Candidate A2 -- the exported-`PLA_*` hermeticity defect has MORE THAN DOUBLED, and 18 of the 31 failures are two half-fixes in two modules
    - Candidate A3 -- `SPEC.md` is 95,493 chars with no size guard, while its sibling required-reading doc is capped at 40,000 and enforced
    - Candidate B1 -- `pla watch` exits 0 after EVERY scan failed, and both consumers of its stream then exit 2
    - Candidate B2 -- no verb accepts `-` for stdin, so a slate that exists only in a pipe must be spilled to a temp file first
    - Candidate B3 -- the stream directory has two spellings: the producer writes `--out-dir`, both consumers reject it
    winner: B1
    ship: REVERTED
  iter-414
    lenses: new-capability (iteration 414), hardening/DX (iteration 414)
    - Candidate A1 -- `run --max-seconds N`: the L1 budget has no TIME dimension, and SPEC.md itself names the failure that causes
    - Candidate B1 -- the 18th collector: the product is blind to its OWN abandoned runs, so the L1 -> L2 feedback loop is open
    - Candidate C1 -- `trend --fail-on-recurrence N`: the strongest attention signal the product has on disk cannot fail a gate
    - Candidate B1 -- pay ROADMAP row #282: the collected-item window is 7 wide and THIS iteration's own tester will breach it
    - Candidate B2 -- SPEC.md is 95,493 chars with no size guard, while the sibling required-reading doc is capped at 40,000 and enforced
    - Candidate B3 -- (being measured) `test_posture` tells this repo its own `src/` is untested
    winner: B1
    ship: REVERTED
  iter-413
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- re-land iteration 412's README global-flags fix, priced against the REAL 19-char roadmap wall (not the 592 the reverted spec used)
    - Candidate A2 -- the number that has reverted four iterations is written in exactly one place: an assertion message inside a test named after a one-time event
    - Candidate A3 -- the public "reasoning trail behind the commit history" denies the commit that is HEAD, skips 134 iterations, and records no rejection reason anywhere
    - Candidate B1 -- `copy_file`: the 15th L1 ACT tool, and the only one-way bridge from the read-only workspace into the writable sandbox
    - Candidate B2 -- `scan --category CAT` / `--exclude-category CAT`: the slate cannot be filtered on the one axis the safety gate itself keys on
    - Candidate B3 -- `scan --exclude-completed`: close the L1 -> L2 feedback loop, because a goal a run already finished is re-proposed forever at the same rank
    winner: A1
    ship: REVERTED
  iter-412
    lenses: performance-and-throughput, narrative-and-docs (iteration 412)
    - Candidate A1 -- retire ROADMAP row #257 (cap the xdist pool): its -26.1% does not reproduce, and the pool-size lever is exhausted
    - Candidate A2 -- every `pla` invocation pays a 175 ms fixed import floor, and 88 ms of it is `pydantic` pulled in through the package `__init__`
    - Candidate A3 -- the product's own hot path regressed 44.6% and nothing in the repo can notice
    - Candidate B1 -- the queued row that blocks every test-adding iteration reports `binding_headroom=0`; the gauge says 7, and nothing checks a roadmap figure against the gauge
    - Candidate B2 -- README promises the decision log records "what was rejected and why"; the log records neither, and its newest row denies the commit that is HEAD
    - Candidate B3 -- the one flag all 17 verbs accept is mentioned zero times in the README: it documents 116 of 133 flags, and the 17 misses are the same flag
    winner: B3
    ship: REVERTED
  iter-411
    lenses: simplification-and-deletion, performance-and-throughput (iteration 411)
    - Candidate A1 -- five `scan` renderers each re-implement the same ranked-pairs projection and the same `--top` truncation, and all five docstrings assert the invariant in PROSE instead of in code
    - Candidate B1 -- 282 test modules, zero `tests/conftest.py`, and `_console_script` is byte-identical in 19 of them
    - Candidate C1 -- 29 redundant collected tests are byte-identical copies of another test, including SIX copies of the same 3-line `tool_registry_count_unchanged`; deleting them is the only move on this slate that BUYS binding headroom
    - Candidate D1 -- the suite pays 240.73 ms to answer questions that cost 3.49 ms: give `tests/` one in-process CLI invoker and convert the single slowest module to it
    - Candidate D2 -- `todos` is 42.5% of a warm scan and the only hot collector with no memo, so `pla watch` re-reads bytes it has already read
    - Candidate D3 -- 88% of the scan CI actually runs is two git child processes waiting in series; overlap them without changing the child-process budget
    winner: C1
    ship: PUSHED e92bc56
  iter-391
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- the "roadmap records this bump" oracle cannot tell a PLAN from a SHIP RECORD, and is ALREADY pre-satisfied for the 6,000 bump
    - Candidate A3 -- the roadmap row-number namespace has no uniqueness oracle, and #257 names TWO different work items on a public repo today
    - Candidate A2 -- the countdown that reverts iterations is executed by no gate, one commit after it shipped
    - Candidate B1 -- `pla resume` is not re-invocation-safe: it re-runs a FINISHED run, doubles its accounting, and after two calls records the successful run as `budget_exhausted`
    - Candidate B2 -- the run inventory does not compose with the verb it exists to feed: `runs` publishes a RUN ID that `resume --run-dir` rejects, while `resume` accepts the `--state-dir` that would resolve it
    - Candidate B3 -- both graded gates answer the product's own question with a status-blind shell glob: `runs` has zero executable consumers, and `ls .pla_runs/run-*/artifacts/*.md` is green on a run recorded as `budget_exhausted`
    winner: B1
    ship: unknown
  iter-390
    lenses: unknown
    - Candidate A1 -- `scan --baseline FILE`: the verb that WRITES the baseline document cannot READ one
    - Candidate A2 -- `explain --fail-on-decision DECISION`: the audit verb for the safety claim cannot fail a gate
    - Candidate A3 -- `PythonVersionDriftCollector`: the 18th collector and only the 2nd RELATIONAL one
    - Candidate B1 -- `make roadmap-headroom`: the binding `ROADMAP.md` wall is 1,069 chars wide, split across two modules, and no command can print it
    - Candidate B2 -- two shipped machine-readable surfaces disagree about the same run at the same instant: `runs --json` says `artifacts: 1`, `resume --json` says `artifacts: []`, and the file is on disk
    - Candidate B3 -- five shipped test names misreport the collector roster, not the one row #232 records
    winner: B1
    ship: REVERTED
  iter-389
    lenses: narrative-and-docs, new-capability (iter 389)
    - Candidate A1 -- the newest shipped user-facing refusal is invisible in every published document
    - Candidate A2 -- `SPEC.md` §4.5 describes a 4-recipe project with a 1-command demo; the tree ships 11 recipes and a 4-command graded demo
    - Candidate A3 -- two shipped oracles misreport, in their own function names, the roster they guard
    - Candidate B1 -- `resume --max-iterations N`: a budget-exhausted run cannot be finished per-invocation, and today's resume is a silent no-op that reports success
    - Candidate B2 -- `dispatch --max-iterations N` / `--max-llm-calls N`: the approval verb writes a budget it cannot be told
    - Candidate B3 -- `runs --format {table,json,markdown,csv,html}`: five shipped renderings serve exactly one of 17 verbs
    winner: A1
    ship: PUSHED f962a76
  iter-388
    lenses: performance-and-throughput, narrative-and-docs (iteration 388)
    - Candidate A1 -- (being priced: suite critical path)
    - Candidate A2 -- (being priced: cold-scan syntax_error dominance)
    - Candidate A3 -- (being priced: CLI import cost paid per subprocess)
    - Candidate B1 -- ROADMAP row #210 tells the next PM that four collectors still re-walk the tree; three are converted and the fourth is a documented holdout
    - Candidate B2 -- the repo's own countdown publishes 401 tests of room against a true 0, and three prose sites tell the reader it cannot be wrong
    - Candidate B3 -- two test names misreport the roster they guard: `..._sixteen_entries` asserts 17, `..._all_eleven_verbs` guards twelve
    winner: B2
    ship: PUSHED 7eda67b
  iter-387
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- the four workspace verbs hand-copy their front-door guard prelude, and the `--snapshot` pre-check in two of them is the same 5 lines one dedent apart
    - Candidate A2 -- `_search_files` and `_find_files` hand-copy the sandbox root-resolution block verbatim, including its 8-line security WHY comment
    - Candidate A3 -- `_console_script` is hand-copied into 24 test modules in 8 byte-forms; one shared home deletes 247 lines and zero collected items
    - Candidate B1 (primary) -- cap the xdist pool: settle queued roadmap row #257 with today's numbers, and pay its now-visible fourth-token cost
    - Candidate B2 -- the 42s critical-path test is 3.79s of work: make the child cheap instead of making the machine bigger
    - Candidate B3 -- the product's own hot path: 82.5% of a scan is two collectors, and the memo that could skip it cannot survive the verb users actually run
    winner: A1
    ship: PUSHED e435c37
  iter-386
    lenses: integration-and-adoption (iteration 386), simplification-and-deletion (iteration 386)
    - Candidate A1 -- `pla policy --json` gets its first executable consumer: the graded autonomy grader reaches past the published contract into `Settings`
    - Candidate A2 -- `python -m proactive_loop` does not exist, so the PATH-free on-ramp every integrator uses is missing, and the repo's own tests hand-roll the workaround 7 times
    - Candidate A3 -- the FIRST command a new user runs fails, and the refusal does not name the script this repo ships -- while a `hint:` convention for exactly that already ships
    - Candidate B1 -- (being measured) shared test-helper module: 282 test modules, no conftest.py, helpers hand-copied
    - Candidate B2 -- (being measured) build_parser() flag declarations
    - Candidate B3 -- (being measured)
    stubs: 1 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: A3
    ship: PUSHED 6cda16b
  iter-385
    lenses: hardening/DX, integration-and-adoption
    - Candidate B1 -- swap `verify`'s two arguments and one side fails closed while the other reports success: the CI gate cannot fail on a degenerate slate
    - Candidate B2 -- (being measured)
    - Candidate B3 -- (being measured)
    - Candidate B1 -- the L1 budget shipped one commit ago is written to disk and read by NOTHING but `resume`: three machine-readable surfaces all report usage without the bound
    - Candidate B2 -- `pla trace`, the verb that backs the auditability claim, is executed by no gate; the demo produces the transcript and nothing ever reads it
    - Candidate B3 -- the determinism claim has no gate, and the shipped verb that could prove it (`pla diff`) needs no new flag to do it
    stubs: 2 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: B1
    ship: PUSHED 6e5fab9
  iter-384
    lenses: new-capability, hardening/DX
    - Candidate A1 (primary) -- re-land iteration 383's budget-persistence feature, with the eviction re-sized from 486 chars to 80
    - Candidate A2 -- `run --max-goals N`: the loop dispatches only the single head goal, so a whole slate cannot be worked
    - Candidate A3 -- per-category autonomy thresholds: one global score gate decides autonomy for every category
    - Candidate B1 -- the binding `ROADMAP.md` wall is 34 chars wide, no command can print it, and the guard that advertises itself as authoritative overstates the room 18x
    - Candidate B2 -- a graded gate passes vacuously on the wrong file: any JSON object loads as a slate of zero goals, so `verify --fail-on-unresolved` reports success
    - Candidate B3 -- roadmap row #218 re-priced today: one exported `PLA_*` knob now reds **31 tests across 12 modules**, up 2.4x from the 13/9 the row records
    winner: A1
    ship: PUSHED 71c4d77
  iter-383
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- the contract archive still documents three provider functions the loop DELETED two commits ago, and the phantom census is exactly 2 wide
    - Candidate A2 -- README promises the public decision log records "what was rejected and why"; it records neither, and its newest row currently denies the commit that is HEAD
    - Candidate A3 -- the rule that has cost this loop six iterations of floor-bump attempts is written down in exactly one place: an assertion message inside a test
    - Candidate B1 (primary) -- the L1 iteration budget is not persisted, so `pla resume` silently restores the default: I bounded a run at 1 iteration and resumed it to 4
    - Candidate B2 -- the namesake verb accepts 0 of the 3 perception filters every other perception verb has, so the change feed it produces cannot be quieted at all
    - Candidate B3 -- `trend --dir` must read EVERY slate in an unbounded stream, so the verb that answers "what has been true all along" cannot answer "what has been true this week"
    winner: B1
    ship: REVERTED
  iter-375
    lenses: simplification-and-deletion (iteration 375), performance-and-throughput (iteration 375)
    - Candidate A1 -- `head_file` and `tail_file` are one body: 18 of 20 effective code lines are identical, and the only two that differ are the slice and the trailer
    - Candidate A2 -- 157 groups of byte-identical test helpers, 2,673 removable lines; the worst single one is `_console_script`, hand-copied into 24 modules in 3 spellings of the same 13 lines
    - Candidate A3 -- `--json` is declared 15 times in `cli.py` across 78 source lines, and 11 of the 15 help strings are one sentence template
    - Candidate B1 -- one test owns 60.97 s of a 107.31 s suite and only 0.47 s of it is work: the suite is subprocess-bound, and `-n auto` is the untested lever
    - Candidate B2 -- settle roadmap row #169 (`--dist worksteal`): its baseline is 3.6x stale, and the tail it targets has grown 2.3x
    - Candidate B3 -- every `pla` invocation pays 307 ms before argparse runs, and 191 ms of that is our own imports
    winner: A1
    ship: PUSHED 5f61ee0
  iter-374
    lenses: integration-and-adoption (iteration 374), simplification-and-deletion (iteration 374)
    - Candidate A1 -- `make demo` bounds its own loop with the shipped `--max-iterations` / `--max-llm-calls`: the L1 budget's first consumer, and the demo's model spend becomes a two-sided ratchet
    - Candidate A2 -- the APPROVAL half of the autonomy contract is executed by nothing: give `pla dispatch` its first consumer on the goal the demo holds
    - Candidate A3 -- `pla scan`, the verb the README teaches FIRST, is executed by no gate: prove its slate is interchangeable with `run`'s for the graded consumers
    - Candidate B1 -- the content-digest memo protocol is hand-copied FOUR times across four collectors, and the code says so out loud
    - Candidate B2 -- three provider branches are one branch with the namespace swapped, and the docstring admits it
    - Candidate B3 -- 67 test bodies are exact duplicates of another test, and 24 of them assert the single sentence "the version was not bumped"
    winner: B2
    ship: PUSHED f0acf41
  iter-373
    lenses: hardening/DX -- iteration 373, integration-and-adoption -- iteration 373
    - Candidate B1 -- The suite cannot accept one more test: land 5,900 -> 6,000 as an exactly-+2 commit across the 8 enumerated carriers
    - Candidate B2 -- `make clone-check`: two of the last four reverts were visible only in a fresh clone, and nothing in this repo can reach one
    - Candidate B3 -- the frozen-row-vs-mutable-HEAD time bomb: one arm was repaired, and nothing stops the next one being planted
    - Candidate B1 -- `diff` gets the exit-code arm `verify` already has, and `make check` gets the two-scan identity round trip that is its first consumer -- premise MEASURED, not assumed
    - Candidate B2 -- the gate that needs the run inventory shells out to `ls`; `pla runs --json` was built for exactly that answer and is called by nothing
    - Candidate B3 -- the published goal `id` is a fresh random value on every scan, so every id-addressed surface is a single-file handle -- and the product's own cross-slate consumer already routes around it
    winner: B2
    ship: PUSHED e14aa58
  iter-372
    lenses: new-capability (iteration 372), hardening/DX (iteration 372)
    - Candidate A1 -- `signals --max-items N`: the perception depth the product uses is unreachable by the user
    - Candidate A2 -- `scan --retire FILE`: a goal the user consciously declined comes back forever, at the same rank
    - Candidate A3 -- `run` / `dispatch --allow-tool NAME`: the autonomy contract gates WHETHER a goal runs, never WHAT it may touch
    - Candidate B1 (primary) -- one shipped test case currently forbids shipping, forbids the ROADMAP append, and forbids touching README.md; it already reverted iteration 371 and is unchanged at HEAD
    - Candidate B2 -- land the 5,900 -> 6,000 floor bump ALONE, and know that the saved patch the operator pin points at is DEAD
    - Candidate B3 -- `make readme-headroom` tells the loop it has 402 tests of room; the true room is 1, and the gauge cannot express that 5,999 is illegal at all
    winner: B1
    ship: PUSHED b3888b7
  iter-371
    lenses: narrative-and-docs (iteration 371), new-capability (iteration 371)
    - Candidate A1 -- the tracked decision log is REGENERATED from state this repo cannot edit, and exactly one un-repairable line is armed to red six shipped guards again at THIS iteration's final gate
    - Candidate A2 -- the repo's own headroom gauge publishes 402 tests of room against a real 1, the widest divergence it has ever printed (queued row #271)
    - Candidate A3 -- README promises the public decision log records "what was rejected and why"; the rendered log has no rejection reasoning at all, and covers 171 of 279 iterations
    - Candidate B1 -- the L1 budget flags shipped on `run` alone, so the APPROVAL path (`dispatch`) is the one execution verb a human cannot bound
    - Candidate B2 -- the change feed's only producer is a long-lived process, and the refusal a cron user hits says so out loud
    - Candidate B3 -- the unattended verb writes slates but no evidence, so nothing an unattended tick produced can ever be source-verified
    winner: A1
    ship: REVERTED
  iter-370
    lenses: performance-and-throughput (iteration 370), narrative-and-docs (iteration 370)
    - Candidate A1 -- `watch`'s steady-state tick is now 100% file re-reading: 332 re-reads and re-decodes per tick, for content the digest memos already know
    - Candidate A2 -- (placeholder, being measured: xdist workers each re-collect the whole suite)
    - Candidate A3 -- (placeholder, being measured)
    - Candidate B1 -- SPEC.md's orientation map names 9 of 16 top-level entries, publishing a project with no CI, no commit hook and no decision log
    - Candidate B2 -- the published test floor and its own gauge both report false numbers, and the fix is already written, graded, and still applies
    - Candidate B3 -- SPEC.md teaches a test-naming rule that is false by 32 and has already destroyed a shipped oracle
    stubs: 1 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: B1
    ship: PUSHED f7537a9
  iter-294
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `diff --fail-on-added N`: the change feed is the only produced stream that cannot fail a build
    - Candidate A2 -- 18th collector `PythonVersionDriftCollector`, whose own roadmap row is stale by one
    - Candidate A3 -- `trend --min-ticks N`: the persistence verb cannot ask for the persistent goals
    - Candidate B1 -- ship queued row #271: `make readme-headroom` reports 405 tests of room against a real 4, and retiring the row is ALSO the operator's own fix for this iteration's stale exemption
    - Candidate B2 -- the floor bump is a 20-site hand-edit across 6 files that no command enumerates, and the engineer discovers the sites by redding the suite one assertion at a time
    - Candidate B3 -- `make next-test-module`: the "derive the module name from the repo, prove the path is free" rule is executable nowhere, and violating it has already destroyed a shipped oracle
    winner: B1
    ship: REVERTED
  iter-293
    lenses: narrative-and-docs (foundry iter 293), new-capability (foundry iter 293)
    - Candidate A1 -- re-land iteration 292's floor bump from its saved patch: the intro still publishes 5,900 with 4 units of margin, and the work is already written
    - Candidate A2 -- the README's flag roster is machine-checked by nothing, and it is already one flag short: `--verbose` has 0 occurrences in 74,350 chars
    - Candidate A3 -- `SPEC.md` teaches "one `test_iterNN_behavior.py` per increment"; NN is not the increment, and that belief has already destroyed a shipped oracle
    - Candidate B1 -- `signals --caps`: the product reports 75 signals on its own repo when the truth is 883, and it cannot say so
    - Candidate B2 -- `watch --json`: the namesake verb is the only one of 17 with no machine-readable output
    - Candidate B3 -- `scan --baseline FILE`: the verb that WRITES the ratchet document is the only one that cannot READ it
    winner: A1
    ship: REVERTED
  iter-292
    lenses: performance-and-throughput (foundry iter 292), narrative-and-docs (foundry iter 292)
    - Candidate A1 -- settle roadmap row #169 (`addopts` gains `--dist worksteal`) by doing the re-measurement the row itself demands
    - Candidate A2 -- kill a queued perf idea outright: "full bytecode compilation is the waste in `syntax_error`" is measurably FALSE
    - Candidate A3 -- the per-collector cost table is published nowhere, and `--timings` cannot produce it for the collectors that matter
    - Candidate B1 -- the published test floor must go 5,900 -> 6,000 this iteration, and it is the PRECONDITION for every other candidate on both slates
    - Candidate B2 -- the binding `ROADMAP.md` ceiling is published nowhere: the seam a diligent PM actually calls prints "headroom 4579" against 6 real chars
    - Candidate B3 -- `dir_source.py` publishes a 13-traversal price that its own enforced ceiling puts at 5, and the correction has ridden a BLOCKED perf row for 55 iterations
    winner: B1
    ship: REVERTED
  iter-291
    lenses: simplification-and-deletion (foundry iter 291), performance-and-throughput (foundry iter 291)
    - Candidate A1 -- the READ half of the sandbox path guard is hand-copied 6 times in 6/6/6 correspondence, and iter 290 shipped its WRITE twin one commit ago
    - Candidate A2 -- `_search_files` and `_find_files` hand-copy a 25-line sandbox-walk skeleton, including the symlink escape guard, verbatim
    - Candidate A3 -- the `--json`-or-human dispatch tail is 6 byte-identical 5-line blocks, and `indent=2` is an independent decision in 21 places
    - Candidate B1 -- `syntax_error` pays FULL BYTECODE COMPILATION to answer a question only the PARSER can answer: 386 ms of `builtins.compile` is 45.2% of every scan
    - Candidate B2 -- ONE test is 26.11 s of a 75.30 s suite, and 26.11 s is a floor no parallelism can cross
    - Candidate B3 -- every CLI invocation pays a 40.1 ms eager import of all 18 collector modules, including `hashlib`, `json`, `tomllib` and `subprocess`, for verbs that never scan
    winner: A3
    ship: PUSHED 603b2a9
  iter-290
    lenses: integration-and-adoption (foundry iter 290), simplification-and-deletion (foundry iter 290)
    - Candidate A1 -- the README's only Python fence has never been executed by anything
    - Candidate A2 -- the copy-paste block aimed at a stranger's repo publishes bare `pla`, which cannot exist after the documented install
    - Candidate A3 -- exit codes 3 and 4, the two that encode the autonomy thesis, are dogfooded by nothing (finding real; every honest shape is EXPENSIVE)
    - Candidate B1 -- the ACT sandbox's write-target guard is hand-copied 4 times in `loop/tools.py`, and the read-target resolver 10 times
    - Candidate B2 -- 28 groups of byte-identical test bodies re-freeze four global constants; the version freeze alone is 21 copies
    - Candidate B3 -- three roadmap rows are permanently dead, the brake cannot see them, and deleting them triples the roadmap's runway
    winner: B1
    ship: PUSHED c91e5ff
  iter-289
    lenses: hardening/DX (foundry iter 289), integration-and-adoption (foundry iter 289)
    - Candidate A1 -- `make readme-headroom` reports 455 tests of room; the binding wall leaves 54
    - Candidate A2 -- fresh-clone mtime parity is a rule in 51 docstrings and an oracle in none
    - Candidate A3 -- the two per-iteration doc budgets are silent, and their published caps are 4.1x too generous
    - Candidate B1 -- README publishes a runnable `watch` -> `diff` chain with exact expected counts, and no gate runs it
    - Candidate B2 -- `trend` has exactly ONE possible producer, and the two exit-2 messages a user hits never name it
    - Candidate B3 -- the stream producer never names the two consumers built for it, though the precedent for exactly that is shipped
    winner: B2
    ship: PUSHED e9e43c9
  iter-288
    lenses: new-capability (foundry iter 288), hardening/DX (foundry iter 288)
    - Candidate A1 -- `signals --summary` gains the ratchet's RESOLVED half: the product can say what is NEW, never what got FIXED
    - Candidate A2 -- `resume --dry-run`: the preview twin exists for `run` and `dispatch`, but not for the L0 headline verb
    - Candidate A3 -- 18th collector `PythonVersionDriftCollector` (`kind="python_version_drift"`), roadmap row #122 -- MEASURED BLOCKED, listed so the lead does not spend the iteration discovering that
    - Candidate B1 -- `make clone-check`: the population that reverted iter 278 costs 5.85 s to reach and no command reaches it
    - Candidate B2 -- the census that reverted iter 287 is red on the honest spelling and blind to the sanctioned one
    - Candidate B3 -- `test_catalog_has_sixteen_entries` asserts 17: the last shipped test name that misreports the collector roster
    winner: B2
    ship: PUSHED 1709fc5
  iter-287
    lenses: narrative-and-docs, NEW-CAPABILITY
    - Candidate A1 (primary) -- re-land iteration 286's floor-bump + `SPEC_ARCHIVE.md` narrative, with the pin's site list corrected 3 -> 16 and two preconditions measured
    - Candidate A2 -- `ROADMAP.md` publishes "the newest row alone is exempt", but the enforced exemption is bounded by an auto-maintained file the prose never names
    - Candidate A3 -- `SPEC.md` annotates the suite as "one `test_iterNN_behavior.py` per increment", which is measurably not what NN means -- and that belief has already destroyed a shipped module
    - Candidate B1 -- `--model NAME`: the provider is a command-line flag, the model it talks to is not
    - Candidate B2 -- `resume --goal-id ID`: the L0 headline verb is the only goal-addressed verb that demands a filesystem path
    - Candidate B3 -- `run`/`dispatch`/`resume --max-attempts N`: the L0 retry budget is the last budget that is reportable but not settable
    winner: A1
    ship: REVERTED
  iter-286
    lenses: performance-and-throughput (iteration 286), narrative-and-docs (iteration 286)
    - Candidate A1 -- Cap the xdist pool: settle roadmap row #257 with a fresh repeat measurement
    - Candidate A2 -- `signals --fail-on-kind` narrows the collectors it runs: measured 682 ms -> 460 ms, 0.90 s -> 0.64 s wall
    - Candidate A3 -- Cut the fixed per-invocation import floor by deferring the heaviest module off the CLI import path
    - Candidate B1 -- `make readme-headroom` publishes 402 tests of room when the true number is 1, and the false figure is printed in three places
    - Candidate B2 -- the mandated 5,800 -> 5,900 bump has a narrative half that nothing derives, and one of its four carriers is a ledger row whose ID is not 286
    - Candidate B3 -- a shipped oracle carries a DEFERRAL RECORD that has been false for nine floor bumps
    winner: B2
    ship: REVERTED
  iter-285
    lenses: simplification-and-deletion (iteration 285), performance-and-throughput (iteration 285)
    - Candidate A1 -- do the queued `SPEC_ARCHIVE.md` slice: SPEC.md is 209 bytes from a hard wall that forbids raising the literal
    - Candidate A2 -- one sandbox-directory resolver replaces the dual-root block `loop/tools.py` hand-copies THREE times
    - Candidate A3 -- three near-duplicate path-target guards in `cli.py` become one general rule
    - Candidate B1 -- cap the xdist pool (`--maxprocesses=8`): roadmap row #257's queued one-constant edit, now re-measured
    - Candidate B2 -- delete one of the three nested pytest pools: the two `test_eb9` children are byte-identical argv
    - Candidate B3 -- `syntax_error` is 55.0% of a 692.90 ms scan and returns zero signals; give it the content-digest memo `broken_link` got in iter-280
    winner: A1
    ship: REVERTED
  iter-284
    lenses: integration-and-adoption (iteration 284), simplification-and-deletion (iteration 284)
    - Candidate B1 -- `pla policy --json` gets its first executable consumer: the graded autonomy grader stops reaching past it into `Settings`
    - Candidate B2 -- `python -m proactive_loop` fails; the standard PATH-free on-ramp does not exist
    - Candidate B3 -- `pla runs --json` replaces the shell glob that both graded gates use to read the demo's own run directory
    - Candidate B1 -- the content memo is hand-copied FOUR times, and 2 of its 3 parts are one body
    - Candidate B2 -- the roadmap index carries a row NO iteration is permitted to build
    - Candidate B3 -- 26 duplicated test bodies re-freeze the same global counts, and today's `17` is ambiguous
    winner: B1
    ship: PUSHED 4276da7
  iter-283
    lenses: hardening/DX (foundry iter 283), integration-and-adoption
    - Candidate A1 -- re-key `HISTORY_LINES` by row IDENTITY: the absolute-line-number pin that reverted iter 282 fires on EVERY iteration that ships a queued roadmap row
    - Candidate A2 -- give the "never pin by position" rule its first oracle: a census that fails when a fixture keys a tracked file by absolute line number
    - Candidate A3 -- `make clone-check`: make the clone-parity claim the Makefile already makes in prose executable, offline, in one command
    - Candidate B1 -- `pla config --json` gains its first executable consumer: the README's published `PLA_*` table becomes machine-checked in the graded gate
    - Candidate B2 -- `make hooks`: the shipped gate's install is prose-only, and `make help` is now the discovery surface that makes a one-command on-ramp real
    - Candidate B3 -- `make check` and CI grade the shipped hook by EXECUTING it, so the hook runs against the real CLI for the first time
    winner: A1
    ship: PUSHED 1fd0000
  iter-282
    lenses: new-capability (factory iter 282)
    - Candidate A1 -- `run --max-iterations N` / `--max-llm-calls N`: make the L1 budget settable from the command line
    - Candidate A2 -- `run --allow-tool NAME` (repeatable): narrow the ACT sandbox for one dispatch
    - Candidate A3 -- 18th collector: `PythonVersionDriftCollector` (`kind="python_version_drift"`)
    - Candidate B1 -- a char budget for `SPEC.md`, the largest per-iteration required read (row #109's SPEC half)
    - Candidate B2 -- FIVE test names misreport the collector roster, not one (row #232 is 1 of 5)
    - Candidate B3 -- the env-hermeticity residual: one exported `PLA_*` knob still reds a clean checkout (row #218)
    winner: A1
    ship: REVERTED
  iter-281
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- `make readme-headroom` says 401 tests of headroom; the true number is 0, and it cost iter 280 five failures
    - Candidate A2 -- The done ledger is guarded in one direction only; 5 shipped commits have no row anywhere
    - Candidate A3 -- SPEC.md never names a single `make` recipe, and its one Makefile comment names 4 of 10
    - Candidate B1 -- `scan` is the only perception verb that cannot subtract a `--baseline`
    - Candidate B2 -- the baseline ratchet has no RESOLVED half: the product can say what is NEW, never what got FIXED
    - Candidate B3 -- the L1 budget is reportable but not settable (roadmap row #190)
    winner: A1
    ship: PUSHED 53180b3
  iter-280
    lenses: performance-and-throughput (iteration 280), narrative-and-docs (iteration 280)
    - Candidate A1 -- give `broken_link` the content-digest memo every other content collector already has
    - Candidate A2 -- a stat-gated identity fast path, so a warm tick stops re-reading 6.7 MB to recompute keys it already holds
    - Candidate A3 -- derive the memo key ONCE per path per scan instead of once per memo
    - Candidate B1 -- the README tool-allowlist table loses the write-containment fact on all five mutating tools
    - Candidate B2 -- exit code 2 has 30 producer sites and one clause of published meaning
    - Candidate B3 -- `git log` renamed its iteration tag and jumped its counter on one day, and the convention line asserts the opposite
    winner: A1
    ship: PUSHED 6de66cd
  iter-279
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- git_activity's inline gated repo walk is deleted; both gated callers share one helper
    - Candidate A2 -- the manifest-scan skeleton hand-copied in dependencies + lockfile_drift collapses into one primitive
    - Candidate A3 -- retire the two rows the roadmap itself marks as not-worth-building, restoring append headroom
    - Candidate B1 -- the suite's wall clock stops being set by one 51s test
    - Candidate B2 -- the `make check` kind-gate stops running 13 collectors it does not read
    - Candidate B3 -- one content digest per file per scan instead of three
    winner: B1
    ship: PUSHED 4e542a5
  iter-278
    lenses: integration-and-adoption (iteration 278), simplification-and-deletion (iteration 278)
    - Candidate A1 -- the graded gate reads the demo's own checkpoint back through `pla trace`
    - Candidate A2 -- the Quickstart's first six commands never invoke `pla`; teach one zero-input verb
    - Candidate A3 -- bare `pla` is a usage ERROR: the same blind probe iter 277 just fixed for bare `make`
    - Candidate B1 (primary) -- one FIFO content-memo primitive replaces the cache machinery hand-copied at three collectors
    - Candidate B2 -- the strict `.git`-gated child walk exists twice; collapse it to one owner on `BaseCollector`
    - Candidate B3 -- the `--collector` allowlist is derived three times in `cli.py`
    winner: B1
    ship: REVERTED
  iter-277
    lenses: hardening/DX (iteration 277), integration-and-adoption (iteration 277)
    - Candidate A1 -- the armed `syntax_error` gate is blind to Python that CPython itself refuses to parse
    - Candidate A2 -- bare `make` in a fresh clone runs a network install, and the 9 recipes are undiscoverable
    - Candidate A3 -- no leg of the CI matrix ever proves which interpreter it actually ran
    - Candidate B1 -- the `watch --out-dir` slate stream and BOTH its documented consumers (`diff --dir`, `trend --dir`) have zero executable consumers
    - Candidate B2 -- `resume` is the L0 headline claim, and its grader arm already ships with zero callers
    - Candidate B3 -- both graded gates check the run directory by EXISTENCE only; `trace --json` is the surface that could make them read it
    winner: A2
    ship: PUSHED fbf2a64
  iter-276
    lenses: new-capability (foundry iteration 276), hardening/DX (foundry iteration 276)
    - Candidate A1 -- `pla scan --from-snapshot FILE`: re-land iteration 270's reverted build
    - Candidate A2 -- `pla run/dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch
    - Candidate A3 -- `pla watch --collector NAME` / `--exclude-path GLOB`
    - Candidate B1 -- the mypy oracle covers the two GRADED `examples/` consumers
    - Candidate B2 -- `make doc-headroom`: a printed gauge for the SPEC byte budget and the ROADMAP char ceiling
    - Candidate B3 -- every gate transcript records the interpreter leg it graded
    winner: B1
    ship: PUSHED 807b0b9
  iter-270
    lenses: NEW-CAPABILITY, HARDENING/DX
    - Candidate A1 (primary) -- `pla scan --from-snapshot FILE`: replay a recorded perception instead of re-walking the workspace
    - Candidate A2 -- `pla scan --min-score N`: the number the whole product ranks on is filterable nowhere
    - Candidate A3 -- `pla run --max-iterations N`: bound the only verb that writes, from the command line
    - Candidate B1 (primary) -- `make roadmap-headroom`: a gauge for the ONE budget that has actually reverted iterations
    - Candidate B2 -- widen the type oracle to `examples/`
    - Candidate B3 -- pin the local interpreter with `.python-version`
    winner: A1
    ship: unknown
  iter-269
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- README promises DIRECTIONS.md records "what was rejected and why"; the artifact contains zero lines that could carry a why
    - Candidate A2 -- SPEC.md's layout tree names 8 of 15 tracked top-level entries, and the two recipes that ARE the quality bar appear NOWHERE in SPEC.md
    - Candidate A3 -- the published test floor has 3 tests of headroom, so the next ordinary iteration detonates a 17-site coupled edit
    - Candidate B1 -- `pla scan --from-snapshot FILE`: re-synthesize a slate from RECORDED evidence instead of re-walking the workspace
    - Candidate B2 -- `pla watch --json`: the verb that embodies proactivity is the ONE verb of 17 with no machine-readable form
    - Candidate B3 -- `PythonVersionDriftCollector`: the 18th collector and the 3rd relational one (roadmap row #122, re-measured -- BOTH of its headline figures have rotted)
    winner: A3
    ship: PUSHED 5e4db0d
  iter-268
    lenses: performance-and-throughput, narrative-and-docs (iteration 268)
    - Candidate A1 -- a shared per-scan `stat_source`, killing a measured 4.91x `Path.stat` fan-out
    - Candidate A2 -- settle roadmap row #257 (`--maxprocesses`) with a real repeat measurement, because it does not reproduce
    - Candidate A3 -- price the suite against the budget that really binds, because the 120s cliff the repo steers by does not exist
    - Candidate B1 -- A count word this corpus formally RETIRED survives in 7 test function names, the one surface every existing guard is blind to
    - Candidate B2 -- `create_client`'s docstring advertises a dispatch mechanism the module does not have, and self-contradicts in one sentence
    - Candidate B3 -- SPEC.md section 2's layout tree names 8 of 15 tracked top-level entries, 4 of 9 Makefile recipes, and 2 of 4 `examples/` files
    winner: B2
    ship: PUSHED e0bc386
  iter-267
    lenses: SIMPLIFICATION AND DELETION, performance-and-throughput
    - Candidate A1 -- Single-source `EXPECTED_ADDOPTS`: three copies of one string become one, and the drift guard that exists only because of the copies is deleted
    - Candidate A2 -- Empty the one-member `SETTLED_ROWS_PINNED_TO_INDEX` allowlist: retire settled ROADMAP row #121 from the index it is only held in by test pins
    - Candidate A3 -- Fold `git_activity`'s inline repo walk into the gated helper, and stop two different walks sharing the name `_dirs_to_scan`
    - Candidate B1 -- one shared per-scan stat provider (`stat_source`)
    - Candidate B2 -- cut the fixed per-invocation import floor every verb pays
    winner: A1
    ship: PUSHED 3fae2b7
  iter-266
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `policy --check-goal` gains its first consumer: the four published autonomy rules become machine-checked
    - Candidate A2 -- `pla runs` gains its first consumer: the run registry must list the run the demo just dispatched
    - Candidate A3 -- the README's published `watch` -> `diff` stream workflow gets executed for the first time
    - Candidate B1 -- the permissive `_dirs_to_scan` gets ONE definition site (unblocks queued row #163, open since iter-132)
    - Candidate B2 -- `CI_GATE_STEPS` gets ONE definition site: 2,438 chars of literal declared twice
    - Candidate B3 -- one memo primitive replaces the hit/miss/evict trio hand-copied at three collectors
    winner: B1
    ship: PUSHED 75d5e48
  iter-265
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `make roadmap-headroom`: a readable gauge for the ratchet that reverted three of the last five iterations
    - Candidate A2 -- Buy back roadmap headroom now: relocate settled ledger rows into the archive
    - Candidate A3 -- Guard a test NAME that states a roster count its own body contradicts
    - Candidate B1 -- Give `--baseline` its first consumer as a SAME-RUN round trip (not a committed snapshot)
    - Candidate B2 -- Put the exit-code contract on the 17 verbs that actually return the codes
    - Candidate B3 -- The out-of-box default cannot run: `pla scan` exits 1 on a fresh clone
    winner: B1
    ship: PUSHED 8a4fe3c
  iter-264
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `scan --baseline FILE`: let the synthesis verb consume the snapshot it already writes
    - Candidate A2 -- `watch --collector NAME`: the namesake long-lived verb gains its first perception knob
    - Candidate A3 -- `PythonVersionDriftCollector` (roadmap row #122), re-priced: it is the 18th collector, not the 17th
    - Candidate B1 -- teach `readme-headroom` the boundary that actually reds the build
    - Candidate B2 -- the floor-bump obligation census names 6 of its 7 files
    - Candidate B3 -- a headroom gauge for `ROADMAP.md`, the ratchet with a body count
    winner: B1
    ship: PUSHED 665d67f
  iter-263
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- SPEC.md's layout tree names 8 of 15 tracked top-level entries, and four of them exist NOWHERE in the spec
    - Candidate A2 -- the roadmap's own headroom contract is documented nowhere a contributor will look, and it is actively destroying green iterations
    - Candidate A3 -- `test_catalog_has_sixteen_entries` asserts 17
    - Candidate B1 -- `pla scan --baseline FILE`: the verb that WRITES the ratchet document is the only perception verb that cannot READ one
    - Candidate B2 -- `pla watch --json`: the only verb of 17 with no machine-readable mode, and the census guard was built as a FLOOR precisely to admit it
    - Candidate B3 -- `run`/`dispatch --allow-tool NAME`: the autonomy contract gates WHETHER a goal runs, never WHAT it may touch
    winner: A2
    ship: REVERTED
  iter-262
    lenses: performance-and-throughput (iteration 262), narrative-and-docs
    - Candidate A1 -- finish the dir_source conversion for the three sibling walkers
    - Candidate A2 -- convert `_has_source`, the CI/license gate that walks the tree TWICE per scan
    - Candidate A3 -- a targeted-subset test path, because `-n auto` is 3.5x SLOWER on one module
    - Candidate B1 -- the README names 4 collectors as served by the shared walk; the live number is 6
    - Candidate B2 -- DIRECTIONS.md is advertised as "one block per iteration" and is missing 28 consecutive blocks, 6 of them shipped
    - Candidate B3 -- a WHY comment gives a false reason for a design boundary, and that false reason has been capping the work
    winner: A1
    ship: REVERTED
  iter-261
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Hoist the FIFO digest memo triplicated at three collectors into one `base` helper
    - Candidate A2 -- Migrate the last two hand-rolled workspace-relative path sites onto `BaseCollector._relative`
    - Candidate A3 -- Hoist the byte-identical permissive `_dirs_to_scan` shared by `git_stash` and `git_state`
    - Candidate B1 -- Cut the suite's critical path: two nested-pytest tests cost 13.6s of the 76s suite
    - Candidate B2 -- Retire the deferred `Path.stat` seam with the number that kills it, and tighten `STATS_PER_PATH`
    - Candidate B3 -- Price the ONE-SHOT regime: the first scan in a fresh process costs 4x the steady-state scan
    winner: A2
    ship: REVERTED
  iter-260
    lenses: integration-and-adoption, simplification-and-deletion (iteration 260)
    - Candidate A1 -- `pla policy --check-goal` gains its first consumer: a standing, LLM-free autonomy assertion
    - Candidate A2 -- the slate-stream triple finally runs end to end: `watch --out-dir` produces, `diff --dir` and `trend --dir` consume
    - Candidate A3 -- `--baseline` still has zero consumers, and it has quietly grown a SECOND carrier
    - Candidate B1 -- one digest-memo primitive replaces the FIFO-capped memo hand-copied at THREE collectors
    - Candidate B2 -- finish the collapse iter 243 started: the two scan-scoped caches still keep separate bookkeeping
    - Candidate B3 -- one `--snapshot` pre-check replaces the guard block copied verbatim at two verbs
    winner: B1
    ship: PUSHED 9b13289
  iter-259
    lenses: HARDENING / DX -- factory iteration 259, integration-and-adoption (iteration 259)
    - Candidate A1 -- The collector roster is stale in SIX test names, not one; rename them and bind a spelled roster count in a test name to the live registry
    - Candidate A2 -- `filterwarnings = ["error"]`: make a swallowed deprecation a red build, measured green on BOTH CI legs
    - Candidate A3 -- `tests/conftest.py` strips the `PLA_*` namespace: the suite is not environment-hermetic, and the coupling is 12 sites, not 9
    - Candidate B1 -- `--baseline` gets its first consumer ever, scoped to the kinds whose identity does not decay on a clock
    - Candidate B2 -- `pla policy --check-goal` gets its first consumer: the headline autonomy rule asserted hermetically, with no fixture, no LLM and no workspace
    - Candidate B3 -- `pla runs` becomes the first consumer of the slate-history family, four verbs no recipe has ever executed
    winner: A2
    ship: PUSHED f58bcab
  iter-258
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `scan --baseline FILE`: the verb that PRODUCES the ratchet document is the only perception verb that cannot CONSUME one
    - Candidate A2 -- `watch --collector NAME` / `watch --exclude-path GLOB`: the only REPEATING verb cannot narrow what it re-perceives
    - Candidate A3 -- `run`/`dispatch`/`resume --max-iterations N` and `--max-llm-calls N`: the L1 budget is REPORTABLE but not SETTABLE
    - Candidate B1 -- the alias guard runs OUTSIDE `main()`'s error boundary, so a hostile path is an unhandled traceback on 3.12 and a clean refusal on 3.13
    - Candidate B2 -- the aliased-pair refusal prints the TOP-LEVEL usage block, so a `pla run` error shows 17 verb names and none of run's flags
    - Candidate B3 -- the at-most-once rule guards 2 flags, and its own shipped rationale names the flag it does NOT guard
    winner: B1
    ship: PUSHED c492f18
  iter-257
    lenses: narrative-and-docs (iteration 257), new-capability (iteration 257)
    - Candidate A1 -- SPEC.md is silent on 4 of the 14 exported names in `models.__all__`, and `atomic_write_text` is documented NOWHERE
    - Candidate A2 -- ROADMAP.md row #231 is a malformed table row: GitHub drops its Source and Status cells and renders "Low" as its Status
    - Candidate A3 -- (measuring) stale roster counts spelled into test names
    - Candidate B1 -- `scan --baseline FILE`: the verb that PRODUCES the ratchet document is the only perception verb that cannot CONSUME one
    - Candidate B2 -- `watch --exclude-path GLOB`: the only REPEATING verb has zero perception-narrowing flags, so it re-perceives the same noise every tick forever
    - Candidate B3 -- `PythonVersionDriftCollector`: the 18th collector and only the 2nd RELATIONAL one (queued row #122)
    winner: B1
    ship: PUSHED 3e9ee1d
  iter-256
    lenses: performance-and-throughput (factory iter 256), narrative-and-docs (iteration 256)
    - Candidate A1 (primary) -- Reserve CPU headroom for nested-pytest children: cap the xdist pool
    - Candidate A2 -- Serialize the 13 nested-pytest children onto one worker via an xdist group
    - Candidate A3 -- Cut the intrinsic cost of the child that sets the suite floor
    - Candidate B1 (primary) -- `SPEC.md` is silent on 8 of 36 live CLI flags, including the 3 that the machine gates execute on every push
    - Candidate B2 -- five test names misreport the collector, tool and verb rosters, and the guard that exists for exactly this drift stops at `src/`
    - Candidate B3 -- re-measured row #231: the layout tree names 8 of 15 tracked top-level entries and 4 of 9 `Makefile` recipes
    winner: B1
    ship: PUSHED e06ad6c
  iter-255
    lenses: simplification-and-deletion (iteration 255), performance-and-throughput
    - Candidate A1 -- One atomic-write primitive replaces FOUR hand-copied copies of the same durability invariant
    - Candidate A2 -- The provider roster is hand-maintained TWICE; one dict deletes the 14-line if/elif chain and makes the module's own docstring true
    - Candidate A3 -- SPEC QUESTION FIRST: 172 lines of digest-memo are triplicated, and a WRITTEN convention forbids the merge
    - Candidate B1 -- Prune the armed self-scan to the four collectors its verdict can reach (row #170, re-priced upward)
    - Candidate B2 -- Re-measure row #169 (`addopts` gains `--dist worksteal`) against a live baseline
    - Candidate B3 -- Publish the scan's parse cost as a per-file figure so a rising cost stops being invisible
    winner: A1
    ship: PUSHED 05ae2a7
  iter-254
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- arm the third ratchet: `signals --fail-over N` gets its first consumer
    - Candidate A2 -- the adoption on-ramp reaches the gate, not just the listing
    - Candidate A3 -- `make hooks`: the opt-in gate gains a one-command installer
    - Candidate B1 -- collapse the duplicated sandbox directory resolution and walk shared by `search_files` and `find_files`
    - Candidate B2 -- retire settled roadmap row #121 and the pin that keeps it alive
    - Candidate B3 -- collapse the twelve-site sandbox path preamble in `ToolRegistry`
    winner: A1
    ship: PUSHED ba13145
  iter-253
    lenses: hardening/DX, integration-and-adoption (iteration 253)
    - Candidate A1 -- re-land the reviewer-APPROVED iter-247 slice: two `make` entry points are documented NOWHERE and the guard reports full coverage
    - Candidate A2 -- the type oracle stops at `src/`, so the two consumers `make check` and CI actually EXECUTE are unchecked
    - Candidate A3 -- row #218 re-measured: one exported `PLA_*` knob still reds a clean checkout
    - Candidate B1 -- `watch --json`: the one verb of 17 with no machine-readable output
    - Candidate B2 -- `run --json` cannot report what the run actually looked at: three shipped flags are invisible to every machine consumer
    - Candidate B3 -- `make demo` never exercises the baseline pair, so iter 252's feature ships with no runnable proof
    winner: A1
    ship: PUSHED 37438d5
  iter-252
    lenses: new-capability, hardening/DX
    - Candidate A1 -- scan/run --baseline FILE: instance-level perception narrowing on the two synthesis verbs
    - Candidate A2 -- run/dispatch --allow-tool NAME: narrow the ACT sandbox for one dispatch
    - Candidate A3 -- run --max-iterations N / --max-llm-calls N: make the L1 budget settable per run
    - Candidate B1 -- five test names misreport the collector roster; rename them behind a registry-bound guard
    - Candidate B2 -- `make roadmap-headroom`: the gauge for the budget that has already destroyed an approved iteration
    - Candidate B3 -- `tests/conftest.py`: one exported `PLA_*` knob still reds a clean checkout
    winner: A1
    ship: PUSHED 0f5507c
  iter-251
    lenses: narrative-and-docs (iteration 251), new-capability (iteration 251)
    - Candidate A1 -- SPEC section 2's layout tree names 8 of the 15 tracked top-level entries
    - Candidate A2 -- producer-completeness is enforced for exit code 5 only, and exit code 1 has an undocumented producer
    - Candidate A3 -- the README calls DIRECTIONS.md "one block per iteration"; 28 shipped iterations have no block
    - Candidate B1 -- `watch --exclude-path` / `--collector`: the namesake proactive verb is the only workspace verb that cannot scope its perception
    - Candidate B2 -- `scan --baseline FILE`: synthesize only what is NEW since a saved snapshot
    - Candidate B3 -- the 18th collector: `python_version_drift`, the second RELATIONAL perception
    winner: A2
    ship: PUSHED f6ef9ca
  iter-250
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- Bound the unbounded parse: `syntax_error` has a per-FILE cap and no per-SCAN cap
    - Candidate A2 -- pending
    - Candidate A3 -- pending
    - Candidate B1 (primary) -- the word iter 232 BANNED still occurs twice in the file it banned it from
    - Candidate B2 -- `SPEC.md` section 2's layout tree names 8 of the 15 tracked top-level entries
    - Candidate B3 -- eight test NAMES report a collector roster the registry outgrew, and the ban's tuple is missing one word
    stubs: 2 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: B1
    ship: PUSHED eefeee3
  iter-249
    lenses: simplification-and-deletion (iteration 249), performance-and-throughput (iteration 249)
    - Candidate A1 -- Relocate settled Done-ledger rows out of ROADMAP.md to restore the appendable budget
    - Candidate B1 -- Introduce one JSON-or-human emit seam and delete the byte-identical copies
    - Candidate C1 -- Collapse the two parallel collector maps into one, matching the tool catalog's existing shape
    - Candidate A2 -- Cheap-reject prefilter for `syntax_error`, the 61% of a scan that emits nothing
    - Candidate B2 -- Put a number on the warm `watch` tick, and gate it
    - Candidate C2 -- One test is half the suite's wall clock; the tester stage is the loop's scarcest resource
    winner: A1
    ship: PUSHED 5f4d827
  iter-248
    lenses: integration-and-adoption (iteration 248), simplification-and-deletion (iteration 248)
    - Candidate A -- the demo grades the `watch` -> `diff`/`trend` stream arc that the bundled fixture already pays for
    - Candidate B -- give `pla dispatch --dry-run` its first consumer: grade the `run` -> `dispatch` handoff
    - Candidate C -- row #161: give `--baseline` its first consumer, armed on `ci_config` only
    - Candidate B1 -- reclaim `ROADMAP.md` headroom: relocate the settled Done-ledger tail into `ROADMAP_ARCHIVE.md`
    - Candidate B2 -- collapse FOUR copies of the root+direct-children walk into ONE parameterized walker (roadmap row #163, re-scoped)
    - Candidate B3 -- single-source the triplicated `--collector` registration inside `build_parser`
    winner: B1
    ship: PUSHED 5965e98
  iter-247
    lenses: hardening/DX -- iteration 247, integration-and-adoption -- iteration 247
    - Candidate A1 -- The `.PHONY` documentation guard passes VACUOUSLY: `make setup` and `make clean` are undocumented and the guard is green
    - Candidate A2 -- Extend the type oracle to the two graded example consumers (`mypy` stops at `src/`)
    - Candidate A3 -- Make `make check`'s graded interpreter leg a CHOICE, not an accident
    - Candidates I measured and DROPPED -- do not re-buy these
    - Candidate B1 -- `pla resume --json` gets its first non-test consumer: the graded demo proves the checkpoint round-trip
    - Candidate B2 -- `pla runs` gets its first consumer: bind the run REGISTRY to the run the demo just wrote
    - Candidate B3 -- Row #184 (`signals --fail-over N`) RE-PRICED: the total is 75 and 65 of it is cap-pinned
    winner: A1
    ship: REVERTED
  iter-246
    lenses: unknown
    - Candidate A1 -- `scan --min-weight FLOAT`: the RELEVANCE axis of the synthesis verb's perception filter
    - Candidate A2 -- `diff --fail-on-changed`: the change feed's first exit-code gate
    - Candidate A3 -- `explain --decision D`: the audit verb's first view filter
    - Candidate B1 -- name the `PLA_*` env leak in ONE failure instead of leaving 13 cryptic ones
    - Candidate B2 -- `make which-python`: report which CI matrix leg the local gate actually graded
    - Candidate B3 -- row #232: `test_catalog_has_sixteen_entries` asserts 17, twice
    winner: A2
    ship: unknown
  iter-245
    lenses: narrative-and-docs, new-capability
    - A1 -- `SPEC.md` names 4 of the 9 `make` targets, at TWO sites, and hides all three machine gates
    - A2 -- `collectors/dir_source.py`'s docstring prices the walk seam at "roughly a third of the scan"; measured today it is one traversal serving five callers
    - A3 -- README's LLM-free prose names 7 verbs, its own table marks 10, and the live answer is 12
    - B1 -- `run --exclude-path` / `--collector`: the ONLY autonomous verb is the one that cannot be scoped
    - B2 -- `run`/`resume --max-iterations N` / `--max-llm-calls N`: the L1 budget becomes SETTABLE
    - B3 -- `PythonVersionDriftCollector`: the 18th collector -- and its real price is 45 files, not "small"
    winner: B1
    ship: PUSHED eb9b83b
  iter-244
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- convert the 3 remaining mechanical walkers onto dir_source (6 physical traversals -> 3)
    - Candidate A2 -- one shared per-scan stat, ending the 5-way re-stat of the same ~300 paths
    - Candidate A3 -- placeholder, being measured (git subprocess fan-out across the 4 git collectors)
    - Candidate B1 -- ROADMAP.md's `file:line` evidence anchors have gone stale; cite symbols and guard it
    - Candidate B2 -- five test names still claim 15/16 collectors while asserting 17 (queued row #232 is LIVE and UNDER-scoped)
    - Candidate B3 -- give the README's LLM-free-verb arithmetic an oracle (12 of 17 = 7 + 5)
    winner: B1
    ship: PUSHED f11b411
  iter-243
    lenses: simplification-and-deletion, performance-and-throughput (iteration 243)
    - Candidate A1 -- Delete 19 of the 20 hand-copied `_console_script` helpers in `tests/`
    - Candidate A2 -- Collapse the twin re-entrant cache scopes: `walk_scope` / `scan_scope`
    - Candidate A3 -- Retire roadmap row #121 and the three oracles that keep its exemption alive
    - Candidate B1 -- Memoize `git_activity`'s `git log` on the resolved HEAD sha
    - Candidate B2 -- one `Path.stat` per path per scan (the fan-out seam #210 left open)
    - Candidate B3 -- row #210 batch 4: `syntax_error` + `large_file` onto the shared walk
    winner: A2
    ship: PUSHED a37d3eb
  iter-242
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `run --json` publishes the goals the run DEFERRED, the one auto-approved fact only the human render carries
    - Candidate A2 -- give `pla trace` its first consumer: grade that the demo's own run is legible from its own checkpoint
    - Candidate A3 -- prove the paste-ready dispatch command actually runs, by executing it in the demo with `--dry-run`
    - Candidate B1 -- One reader-resolution rule in the sandbox `ToolRegistry`: 7 hand-copied resolve loops, 6 copies of one error string
    - Candidate B2 -- One definition per repeated CLI flag contract: 8 flags are declared 2-16 times and `cli.py` has ZERO flag helpers
    winner: A1
    ship: PUSHED da8924a
  iter-241
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- retire the stale spelled collector counts in 8 test names, behind a drift guard
    - Candidate A2 -- tomllib the DECLARED console-script and assert it resolves to `cli.main`
    - Candidate A3 -- `make roadmap-size`: make the roadmap ratchet report its own slack
    - Candidate B1 -- give `signals --baseline` its FIRST consumer: a one-entry committed baseline that arms `ci_config` (closes queued row #161)
    - Candidate B2 -- close the produce->consume loop inside the demo: feed the demo's OWN snapshot back as a `signals --baseline`
    - Candidate B3 -- `resume --json` gets its first gate consumer, reusing the ALREADY-SHIPPED grader
    winner: A2
    ship: PUSHED 133c653
  iter-240
    lenses: unknown
    - Candidate A1 -- `pla policy --check-goal '<json>'`: ask the autonomy gate about a goal the USER names (closes queued row #245, 534 chars)
    - Candidate A2 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`) (closes queued row #122, 781 chars)
    - Candidate A3 -- `run`/`dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch (closes queued row #212, 1,018 chars)
    - Candidate B1 -- Retire the stale spelled-out COUNTS in test function names (closes queued row #232, 540 chars)
    - Candidate B2 -- Widen the type oracle to the two EXAMPLE CONSUMER SCRIPTS (`examples/check_run.py`, `examples/check_autonomy.py`)
    - Candidate B3 -- `make roadmap-headroom`: a gauge for the ratchet that is 82 chars from red
    winner: A1
    ship: PUSHED ddcda25
  iter-239
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- DIRECTIONS.md credits the newest ship to the candidate the PM explicitly DECLINED
    - Candidate A2 -- the Done ledger's 8 newest rows cite a commit tag that exists in NO commit
    - Candidate A3 -- extend the proven roster guard from the docs into `src/`, where 9 censuses sit unbound
    - Candidate B1 -- `pla policy --check-goal '<json>'`: apply the autonomy gate to a goal YOU specify, with no slate, no LLM, no workspace
    - Candidate B2 -- `pla watch --json`: the only verb of 17 with no machine-readable mode
    - Candidate B3 -- `run`/`dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch (roadmap #212, re-priced this run)
    winner: A2
    ship: PUSHED 5e3d99a
  iter-238
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A -- gate the todos checkbox scan on the subpattern it actually needs
    - Candidate B -- merge_conflict is missing the pre-gate its sibling ships
    - Candidate C -- one digest per text per scan instead of three
    - Candidate B1 -- `dir_source.py`'s docstring still prices the seam at "13 traversals ... roughly a third of the scan", and it is the justification a live roadmap row is read against
    - Candidate B2 -- Nine test NAMES misreport the collector/kind roster, and the two published censuses of this defect are BOTH wrong (8 and 6); reconciled here to 9 + 1 docstring
    - Candidate B3 -- The repo tracks a wholesale-regenerated decision log and nothing anywhere says so
    winner: B1
    ship: PUSHED db80d5b
  iter-237
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- One atomic-write primitive: 4 hand-maintained copies of the crash-safety idiom collapse to 1
    - Candidate A2 -- One definition of the per-scan cache lifecycle: the byte-identical `walk_scope` / `scan_scope` bodies
    - Candidate A3 -- Retire the 2 open roadmap rows whose own status records them priced-and-declined or void
    - Candidate B1 -- convert walk batch 3: two more collectors read the shared dirent listing
    - Candidate B2 -- bound the one unbounded CPU term: a per-scan parse budget for syntax_error
    - Candidate B3 -- one Path.stat per path per scan: the fan-out seam #210 deliberately left open
    winner: B1
    ship: PUSHED 9a0ffe7
  iter-236
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- execute the paste-ready `pla dispatch` command the demo already prints
    - Candidate A2 -- `run --json` is blind to the deferred goals its own human report lists
    - Candidate A3 -- point the post-run inspection verbs at the demo's own run dir
    - Candidate B1 -- Hoist the two byte-identical permissive repo-walk blocks onto `BaseCollector`
    - Candidate B2 -- Route `notes` + `todos` through `BaseCollector._relative`, deleting 2 hand-copied blocks
    - Candidate B3 -- Retire the 2 index rows whose own status records their premise FALSIFIED
    winner: A1
    ship: PUSHED c5e882a
  iter-235
    lenses: hardening/DX (iteration 235), integration-and-adoption (iteration 235)
    - Candidate A1 -- `make roadmap-headroom`: a gauge for the one ceiling that has already stalled this loop
    - Candidate A2 -- Buy the ceiling back: archive the append-only Done-ledger tail out of `ROADMAP.md`
    - Candidate A3 -- Six test names misreport the collector roster (fifteen/sixteen vs the live 17)
    - Candidate B1 -- Give `signals --baseline` its first executable consumer: arm the three "red on arrival" kinds behind a committed baseline
    - Candidate B2 -- Four paste-ready commands are printed at runtime; exactly ONE is proven to run
    - Candidate B3 -- Give `signals --fail-over N` its first consumer: the stateless count budget, which is B1 without the file to keep fresh
    winner: A2
    ship: PUSHED 788808d
  iter-234
    lenses: new-capability
    - Candidate A1 -- `pla run --max-goals N`: dispatch the top N approved goals, not only the head
    - Candidate A2 -- `pla run/dispatch --allow-tool NAME`: least privilege for a single dispatch
    - Candidate A3 -- `pla scan/signals --max-items N`: make perception DEPTH reachable, correctly
    - Candidate B1 -- Bound the suite's subprocess ceilings to the STAGE budget: one shared constant plus a two-sided guard
    - Candidate B2 -- Make the suite environment-hermetic: the `tests/conftest.py` half of row #218
    - Candidate B3 -- Give the DECLARED console-script string its first oracle (the live residual of row #117)
    winner: A1
    ship: PUSHED 40a0791
  iter-233
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- eight test NAMES and one docstring report a collector count the registry outgrew
    - Candidate A2 -- SPEC section 2's layout tree names 8 of 15 tracked top-level entries and hides all three machine gates
    - Candidate A3 -- SPEC asserts a COMPLETE `PLA_*` override contract while naming 2 of the 8 variables
    - Candidate B1 -- `scan` cannot exclude a path, so 3 of the 8 todo slots the synthesizer actually reads are settled history
    - Candidate B2 -- a hypothetical-goal probe for the autonomy gate: the headline safety claim can be narrated but not evaluated
    - Candidate B3 -- nothing in L2 perceives the agent's OWN interrupted runs, so the scout cannot propose resuming what it abandoned
    winner: B1
    ship: PUSHED 27e5a01
  iter-232
    lenses: performance-and-throughput (iteration 232), narrative-and-docs (iteration 232)
    - Candidate A1 -- give `merge_conflict` the substring prefilter `todos` already has
    - Candidate A2 -- tighten `todos`' checkbox prefilter to the matcher's own class
    - Candidate A3 -- a per-line application budget, the one missing member of a shipped family
    - Candidate B1 -- `cli.py`'s own module docstring says "fifteen verbs" and lists 15 of 17, and a test PINS the stale word
    - Candidate B2 -- SPEC.md names the Makefile roster TWICE, both times 4-of-9, and the five it hides ARE the quality bar
    - Candidate B3 -- eight test NAMES and one docstring report a collector count the registry outgrew; row #232 names 1 of the 8
    winner: B1
    ship: PUSHED 1781c88
  iter-231
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- collapse the byte-identical scope contextmanager shared by the two cache providers
    - Candidate A2 -- one catalog emitter replaces five near-identical zero-input command bodies
    - Candidate A3 -- retire the two ROADMAP index rows no iteration may ever select
    - Candidate B1 -- deterministic per-scan I/O-work budget oracle (walks / stats / decodes)
    - Candidate B2 -- re-measure and settle row #169 (`addopts --dist worksteal`) with a real sample
    - Candidate B3 -- honest cold-vs-warm cost line on `--timings`
    winner: B1
    ship: PUSHED b4dfecc
  iter-230
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- grade the demo's GATE decisions: give `pla explain --json` its first consumer
    - Candidate A2 -- give `pla trace` its first consumer: prove the demo run is legible from its own checkpoint
    - Candidate A3 -- wire the two-iteration-old `dispatch --dry-run` into the demo, and grade that it writes nothing
    - Candidate B1 -- one bounded content-memo helper replaces three hand-copied ones
    - Candidate B2 -- hoist the one re-entrant scope contextmanager the two path caches share
    - Candidate B3 -- retire the last two hand-rolled workspace-relative path spellings
    winner: A1
    ship: PUSHED 49e0091
  iter-229
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `broken_link` cannot see a link whose text is backticked, so the armed CI gate is fail-open on the idiom this repo's docs use 9 times
    - Candidate A2 -- Four git collectors render an EMPTY workspace label under `--workspace .`, the exact spelling `make check` and CI use, and that string is a `--baseline` identity key
    - Candidate A3 -- Row #205's own roster is STALE: 10 test modules sample `git status --porcelain`, not 7, and 2 of the unnamed ones are already safe
    - Candidate B1 -- The demo publishes its approval outcome and the consumer that reads that document ignores it
    - Candidate B2 -- Give `pla trend` its first producer->consumer pair: a bounded offline `watch --out-dir` stream
    - Candidate B3 -- `make hooks`: the shipped pre-commit gate is the one gate with no make verb
    winner: A1
    ship: PUSHED 98b9614
  iter-228
    lenses: hardening/DX
    - Candidate A1 -- `pla run --suppress-title TITLE`: a declined goal can finally stop coming back
    - Candidate A2 -- `PythonVersionDriftCollector`: the 18th collector, and only the 2nd RELATIONAL one
    - Candidate A3 -- `--max-iterations N` / `--max-llm-calls N`: the L1 budget becomes SETTABLE
    - Candidate B1 -- `tests/conftest.py` strips the `PLA_*` namespace: the suite stops depending on the developer's shell
    - Candidate B2 -- packaging-declaration oracle: nothing reads `[project.scripts]`, so renaming `main` stays green
    - Candidate B3 -- `pla resume` names the file it cannot parse (the safe half of row #151)
    winner: B3
    ship: PUSHED 167ca51
  iter-227
    lenses: narrative-and-docs (iteration 227), new-capability
    - Candidate A1 -- README's exit-code section points readers at the one surface `python -OO` deletes
    - Candidate A2 -- SPEC.md's orientation map names 8 of the 15 tracked root entries, hiding all three machine gates
    - Candidate A3 -- seven test NAMES report a collector count the registry outgrew (15/16 vs a live 17)
    - Candidate B1 -- `run`/`dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch
    - Candidate B2 -- `run --max-iterations N` / `--max-llm-calls N`: make the L1 budget SETTABLE, not just reportable
    - Candidate B3 -- `PythonVersionDriftCollector`: the 18th collector, and only the 2nd RELATIONAL one
    winner: A1
    ship: PUSHED 747c860
  iter-198
    lenses: new-capability (iteration 198)
    - Candidate A1 -- `dispatch --dry-run`: the first LLM-free rehearsal of one saved goal
    - Candidate A2 -- `PythonVersionDriftCollector`: the 18th collector, 3rd relational one
    - Candidate A3 -- `run` / `dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch
    - Candidate B1 -- `resume` names the corrupt `meta.json` instead of leaking a bare decoder message
    - Candidate B2 -- a global `PLA_*` env scrub, so a developer's exported knob cannot red a clean checkout
    - Candidate B3 -- an oracle for the DECLARED console-script entry point, not the installed one
    winner: A1
    ship: PUSHED 561dc22
  iter-197
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- SPEC.md's orientation map names 8 of 15 tracked top-level entries, omitting all three machine gates
    - Candidate A2 -- the next line of the same block names 4 of 9 Makefile recipes
    - Candidate A3 -- the committed decision log denies four ships git can prove, and the README never glosses `ship: unknown`
    - Candidate B1 -- `pla trend --dir DIR`: which goals PERSIST across a watch stream
    - Candidate B2 -- `dispatch`/`run --allow-tool NAME`: narrow the ACT sandbox for one dispatch
    - Candidate B3 -- Per-category autonomy thresholds (`PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0`)
    winner: B1
    ship: PUSHED 4999dd9
  iter-196
    lenses: performance-and-throughput (iteration 196), narrative-and-docs
    - Candidate A1 -- Convert 2 more collectors onto the shared per-scan walk (dir_source)
    - Candidate A2 -- syntax_error dominates a scan and emits nothing on a healthy tree
    - Candidate A3 -- warm-tick cost of the perception layer (pla watch)
    - Candidate B1 -- Retire the three stale roster counts in `src/` prose and bind them to the registry
    - Candidate B2 -- Correct the one `src/` claim that contradicts both its cited module and the README
    - Candidate B3 -- The README overclaims what the committed decision log contains
    winner: B1
    ship: PUSHED e7574c2
  iter-195
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Delete the byte-identical `_log_absorbed` twin; hoist it onto `BaseCollector`
    - Candidate A2 -- Retire the roadmap index rows whose own status says no iteration will take them
    - Candidate A3 -- Collapse the twice-hand-copied depth-counted cache-scope protocol
    - Candidate B1 -- Lazy-import the collector registry so the zero-input verbs stop paying for perception
    - Candidate B2 -- Measured-down report on roadmap row #210 (shared walk provider, batch 3)
    - Candidate B3 -- (pending measurement)
    stubs: 1 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: A1
    ship: PUSHED a1f04e9
  iter-194
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `run --json` publishes a `run_id` that names nothing; make the run identity joinable
    - Candidate A2 -- give the persisted run directory its first non-existence consumer
    - Candidate A3 -- give `signals --baseline` its first consumer, armed on `ci_config` only
    - Candidate B1 -- collapse the duplicated CI gate-contract constants: 9 definition sites for 4 facts, and 4 tests that exist only to police the copies
    - Candidate B2 -- delete the product's ONLY exact structural duplicate: the shared `_dirs_to_scan` body in `git_stash` and `git_state`
    - Candidate B3 -- collapse the 6th copy of the prune idiom: convert the next batch of hand-rolled walkers onto `dir_source.walk`
    winner: A2
    ship: PUSHED 39458cd
  iter-193
    lenses: **hardening/DX**, **integration-and-adoption**
    - Candidate A1 -- `make roadmap-headroom`: a headroom gauge for the ROADMAP char budget
    - Candidate A2 -- a per-module non-triviality census: no tracked test module collects zero tests
    - Candidate A3 -- couple `make check`'s three inlined commands to the named recipes they duplicate
    - Candidate B1 -- `make demo` grades its own run document through the committed consumer `examples/check_run.py`
    - Candidate B2 -- put the README's published `watch` -> `diff` change feed under a gate, and pin the exact outcome it publishes
    - Candidate B3 -- `make hooks` / `make hooks-off`: a one-command on-ramp for the shipped opt-in gate
    winner: B1
    ship: PUSHED 3492fac
  iter-192
    lenses: unknown
    - Candidate A1 -- 18th collector: `python_version_drift` (declared floor vs pinned interpreter)
    - Candidate A2 -- `run` / `dispatch --max-iterations N` and `--max-llm-calls N`: make the L1 budget reachable
    - Candidate A3 -- `pla trend --dir DIR`: which goals PERSIST across a watch stream
    - Candidate B1 -- `signals --fail-over N` is fail-OPEN on a degraded collector
    - Candidate B2 -- oracle the 2 unguarded `_out_dir_guard` messages (roadmap #136)
    - Candidate B3 -- pin the live-tree porcelain-sampling contract, and correct roadmap #205
    winner: B2
    ship: PUSHED 4f83718
  iter-191
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- SPEC section 2's Layout tree is the repo's orientation map and it is 4-of-17 stale, in the one region the SPEC guard cannot see
    - Candidate A2 -- the docstring that argues against stale numerals carries a stale LIST: 2 false names, 2 omissions, and HEAD widened the gap
    - Candidate A3 -- the repo's most numerous artifact class has a naming contract that exists only in a gitignored file outside the repo
    - Candidate B1 -- the 18th collector: local branches you walked away from, read from the branch reflog
    - Candidate B2 -- goals have a change feed; the facts under them do not -- nothing compares two snapshots
    - Candidate B3 -- make the L1 budget SETTABLE from the CLI, with the roadmap's named seam trap measured and resolved
    winner: A1
    ship: PUSHED 6f15baf
  iter-190
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- convert the 3 content walkers onto dir_source, lower WALK_BUDGET 10 to 7
    - Candidate A2 -- text_source retains decoded text across watch ticks, keyed on size and mtime_ns
    - Candidate A3 -- persist the syntax_error parse verdict across processes
    - Candidate B1 -- the ONE-prune-set safety claim is false: 3 definitions, 7 / 6 / 6 members
    - Candidate B2 -- the two provider-consumer sentences are prose sets with no guard
    - Candidate B3 -- the repo's most numerous artifact class has a numbering scheme no document explains
    winner: B1
    ship: PUSHED 3e3b52f
  iter-189
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- convert 2 more collectors onto `dir_source.walk`, deleting their hand-copied prune block
    - Candidate A2 -- delete the two LOCAL copies of the walk policy in `todos` and `notes`, which have already diverged
    - Candidate A3 -- retire settled `ROADMAP.md` row #121 and its pin test, reclaiming 968 of 1,012 remaining chars
    - Candidate B1 -- persist the parse-verdict memo across PROCESSES, opt-in and content-digest keyed
    - Candidate B2 -- defer the heavy module-level imports in `cli.py` so a non-scanning verb stops paying pydantic
    - Candidate B3 -- a per-scan WORK-BUDGET oracle: pin physical traversals, decodes, parses and child processes
    winner: B3
    ship: PUSHED 37055aa
  iter-188
    lenses: integration-and-adoption (state-dir iter-188), simplification-and-deletion (state-dir iter-188)
    - Candidate A1 -- the graded gate cannot see a demo run that never reached `done`; the grader for it is already shipped and unconsumed
    - Candidate A2 -- `signals --fail-over N` gets its first consumer (roadmap #184), and the measurement says the obvious shape would be a fail-open
    - Candidate A3 -- `--baseline`'s first consumer: commit one snapshot and arm `ci_config` only (roadmap #161)
    - Candidate B1 -- delete the two duplicate copies of the dir-prune policy (3 definitions -> 1), proven behavior-preserving
    - Candidate B2 -- convert ONE remaining bespoke walker onto the shared provider, deleting its traversal and its prune block
    - Candidate B3 -- narrow the `filesystem.py` exemption to its true scope: `_has_source` walks with NO recency prune and should be served, not re-walk
    winner: B1
    ship: PUSHED 154e42a
  iter-187
    lenses: hardening/DX -- iteration 187, integration-and-adoption -- iteration 187
    - A1 -- Reclaim `ROADMAP.md` headroom before the 40,000-char ceiling reds a public build
    - A2 -- Oracle the two unguarded `_out_dir_guard` messages (roadmap row #136)
    - A3 -- `make test-contracts`: a derived, seconds-scale pre-check for the guard class that reverted iter-186
    - B1 -- Arm the gate against a committed baseline: `--baseline`'s first executable consumer (roadmap #161)
    - B2 -- `pla scan --json`: one machine-readable idiom across every verb
    - B3 -- `make hooks`: a discoverable on-ramp for the pre-commit gate the repo already ships
    winner: B2
    ship: unknown
  iter-186
    lenses: NEW-CAPABILITY, hardening/DX
    - Candidate A1 -- `pla trend --dir DIR`: which goals RECUR across a watch stream
    - Candidate A2 -- `pla watch --collector NAME`: the stream verb's perception cannot be scoped
    - Candidate A3 -- `dispatch`/`explain --rank N`: act on the goal the table just numbered
    - Candidate B1 -- `tests/conftest.py` strips the `PLA_*` namespace so an exported knob cannot red a clean checkout
    - Candidate B2 -- oracle the two unguarded `_out_dir_guard` messages
    - Candidate B3 -- `resume` names the corrupt file it choked on, instead of surfacing a raw JSON parser message
    winner: A2
    ship: REVERTED
  iter-185
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- the README links NONE of the four companion documents, so the decision log is unreachable
    - Candidate A2 -- CHECKED AND VOID: DIRECTIONS.md misreporting its own ship outcomes
    - Candidate A3 -- the exit-code preamble sends a scripting reader to the one surface `python -OO` deletes
    - Candidate A4 -- the exit-1 row omits the third malformed-JSON file that actually reaches it
    - Candidate B1 -- `pla trend --dir DIR`: which goals PERSIST across a watch stream
    - Candidate B2 -- `--max-iterations N` / `--max-llm-calls N`: make the L1 budget SETTABLE
    - Candidate B3 -- `PythonVersionDriftCollector`: the 18th collector, 2nd RELATIONAL one
    winner: A1
    ship: PUSHED 6082214
  iter-184
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- move `syntax_error` onto `dir_source`, because that seam is where 59% of the cold scan lives
    - Candidate A2 -- an INPUT-side path prune, so a user who ignores a subtree stops paying for it
    - Candidate A3 -- correct the two queued suite-throughput rows against a measurement taken today
    - Candidate B1 -- the exit-5 producer guard requires 2 of the 3 gates that actually return 5
    - Candidate B2 -- the README tells a scripting reader the exit-code contract lives in the one surface `python -OO` deletes
    - Candidate B3 -- the README links NONE of the four other tracked documents, including the decision log that is the repo's differentiator
    winner: B1
    ship: PUSHED 304ecdf
  iter-183
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- one shared scan-scope lifecycle: `walk_scope` and `scan_scope` are byte-identical
    - Candidate A2 -- fold the last 2 hand-copied `_SKIP_DIRS` + `_is_hidden` copies (ROADMAP row #178)
    - Candidate A3 -- delete `_out_dir_guard` outright: the special case of a general rule that already exists
    - Candidate B1 -- convert the next batch of `os.walk` collectors onto the shared `dir_source` provider (ROADMAP #210)
    - Candidate B2 -- one shared per-scan stat provider, the third member of the `text_source` / `dir_source` family
    - Candidate B3 -- re-measure suite throughput; ROADMAP #169's premise has now moved twice
    winner: B1
    ship: PUSHED 41dc9ec
  iter-182
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 (primary) -- the demo persists its snapshot and the gate runs `verify --fail-on-unresolved`
    - Candidate A2 -- give `examples/check_run.py` its first non-test consumer
    - Candidate A3 -- `make verify-demo`: the same wiring, with none of the pinned-gate coupling
    - Candidate B1 (primary) -- delete the `_log_absorbed` duplicate that iteration 184 shipped two iterations ago
    - Candidate B2 -- collapse the two depth-counted per-scan cache scopes into one
    - Candidate B3 -- fold the 2 drifted `_SKIP_DIRS` + `_is_hidden` copies into the seam (roadmap row #178, census re-confirmed today)
    winner: A1
    ship: PUSHED 3e9e944
  iter-181
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- single-source the `PLA_*` clearing idiom, and apply it to the 3 tests an exported knob reds
    - Candidate A2 -- oracle the 2 `watch --out-dir` guard messages that no test names
    - Candidate A3 -- `make test-cold`: an offline cold-suite instrument, plus correcting the warm citations
    - Candidate B1 -- the demo writes its paired snapshot, and the gate runs `pla verify` as the first CONTENT read-back
    - Candidate B2 -- `signals --fail-over N`: the one ratchet with nothing to keep fresh gets its first consumer
    - Candidate B3 -- `--baseline`'s first consumer: commit one snapshot and arm `ci_config` only
    winner: A1
    ship: PUSHED e888949
  iter-180
    lenses: unknown
    - Candidate A1 -- `scan --suppress FILE`: let the user retire a goal that keeps coming back
    - Candidate A2 -- `signals --max-items N`: make perception DEPTH reachable from the CLI
    - Candidate A3 -- `run --max-goals N`: the autonomous verb acts on 1 of N goals it already approved
    - Candidate B1 -- the suite is not environment-hermetic: an exported `PLA_*` knob reds a clean checkout
    - Candidate B2 -- 52 conditional-skip sites, and no instrument anywhere reports that a test skipped
    - Candidate B3 -- iter-169 made absorbed collector failures visible; two collectors still swallow per-item failures in total silence
    winner: B3
    ship: PUSHED 5d7737b
  iter-179
    lenses: narrative-and-docs, NEW-CAPABILITY (iteration 179)
    - Candidate A1 -- SPEC.md never documents the enforcement surface: the armed `signals` gates, exit code 5, and the fact that this repo's own CI runs them
    - Candidate A2 -- SPEC.md never documents `runs --prune`, the product's only destructive operation
    - Candidate A3 -- README never mentions 2 of the 9 shipped `make` targets, one of which exists purely to keep a README number from going stale
    - Candidate B1 -- `run --max-goals N`: the sole autonomous verb acts on 1 of N goals it already approved
    - Candidate B2 -- per-category autonomy thresholds (`PLA_CATEGORY_MIN_SCORE=career:4.5,maintenance:3.0`)
    - Candidate B3 -- `PythonVersionDriftCollector`: the 18th collector, 3rd relational one
    winner: A3
    ship: PUSHED 96a5336
  iter-178
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- single-source the per-path content digest into `text_source`
    - Candidate A2 -- `syntax_error` skips `ast.parse` when a matching `__pycache__` pyc proves the source already compiled
    - Candidate A3 -- re-price ROADMAP row #210: the remaining redundant walks are worth ~1.5% here, not the ~915 ms the seam's docstring cites
    - Candidate B1 -- bind `SPEC.md`'s module contracts to the live registries, the way `README.md` already is
    - Candidate B2 -- a "Repository map" section: the public README never names ANY of the four other tracked docs
    - Candidate B3 -- freeze `SPEC.md`'s section numbering with a citation oracle
    winner: B1
    ship: PUSHED d4a39dc
  iter-177
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Empty the one-member retirement allowlist by retiring the settled row #121
    - Candidate A2 -- Delete the last two hand-copied walk-policy blocks in `notes.py` and `todos.py`
    - Candidate A3 -- Collapse the byte-identical per-scan cache-scope lifecycle into one guard
    - Candidate B1 -- Split the `todos` prefilter per REGEX, not per file: +29.93 ms measured (36.9% of its hot loop)
    - Candidate B2 -- Convert the next 2-3 walking collectors onto `dir_source` (queued row #210), priced honestly
    - Candidate B3 -- PENDING MEASUREMENT IN THIS RUN (see below)
    winner: B1
    ship: PUSHED 9c263e6
  iter-176
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla verify --fail-on-unresolved`: the exit code a caller can branch on
    - Candidate A2 -- the demo publishes its own snapshot, and the gate asserts the file
    - Candidate A3 -- `make hooks`: a one-command on-ramp for the pre-commit gate the README already advertises
    - Candidate B1 -- one `_ranked_pairs()` helper; five copies of the ordering contract deleted
    - Candidate B2 -- one shared digest-memo primitive; three hand-rolled copies deleted
    - Candidate B3 -- bound the append-only Done ledger, the only unbounded term in a hard-capped file
    winner: A1
    ship: PUSHED 6c8f0d3
  iter-175
    lenses: hardening/DX (iteration 175), integration-and-adoption (iteration 175)
    - Candidate A1 -- a user-facing JSON read must name the file it failed on
    - Candidate A2 -- `make test-cold`: derive the suite wall-time instead of citing it
    - Candidate A3 -- make the two `_out_dir_guard` clauses distinguishable to the suite
    - Candidate B1 -- `run --snapshot FILE`: the demo cannot produce the newest verb's required input
    - Candidate B2 -- `verify --fail-on-unresolved`: the trust verb has no channel a gate can branch on
    - Candidate B3 -- the gate finally READS an artifact back (roadmap row #185), priced
    winner: B1
    ship: PUSHED 328ca70
  iter-174
    lenses: NEW-CAPABILITY, HARDENING/DX
    - Candidate A1 -- `pla coverage`: which PERCEIVED signals the slate cites NOBODY
    - Candidate A2 -- `pla trend --dir DIR`: which goals PERSIST across a whole watch stream
    - Candidate A3 -- `run/dispatch --allow-tool NAME`: narrow the ACT sandbox for one dispatch
    - Candidate B1 -- git ignores `.coverage` but NOT the `.coverage.<host>.<pid>` files the suite actually writes
    - Candidate B2 -- Row #136: the newest of the four CLI path guards is the only unguarded one
    - Candidate B3 -- Row #185: make one gate step READ the demo slate instead of stat-ing it
    winner: B1
    ship: PUSHED 10d0aa2
  iter-173
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- The newest module's load-bearing safety claim is false in all three clauses, and roadmap #210 is queued to act on it
    - Candidate A2 -- The armed-gate justification claims to be exhaustive but explains 10 of 17 live kinds, and the next collector makes it 8 unexplained
    - Candidate A3 -- "Red on arrival" disqualifies three kinds by reasoning as if the product's own ratchet never shipped
    - Candidate B1 -- `pla verify --slate S --snapshot N`: resolve each goal's cited sources against the signals actually perceived
    - Candidate B2 -- `pla trend --dir DIR`: which goals PERSIST across a whole watch stream, not just the last tick
    - Candidate B3 -- `run/dispatch/resume --max-iterations N` and `--max-llm-calls N`: make the L1 budget SETTABLE, not merely reportable
    winner: B1
    ship: PUSHED c45c54e
  iter-172
    lenses: performance-and-throughput, NARRATIVE-AND-DOCS
    - Candidate A1 -- convert the 7 remaining walking collectors onto dir_source (roadmap #210)
    - Candidate A2 -- shared per-scan stat provider: 14,179 stat calls, but only 1.7% of the scan
    - Candidate A3 -- retire Path.relative_to from the per-file hot loop: 101 ms, 10.8% of the scan
    - Candidate B1 -- Bump the README suite-size floor 3,800+ -> 4,200+ and publish the headroom
    - Candidate B2 -- Four shipped rows lost their reasoning: derive the archive-coverage census instead of hardcoding it
    - Candidate B3 -- Guard the README's hand-enumerated shared-walk collector list before row #210 makes it false
    winner: B1
    ship: PUSHED aae1a80
  iter-171
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Fold the three hand-copied content-digest memos into one seam (136 LOC of triplicated policy)
    - Candidate A2 -- Retire the 4 ROADMAP index rows whose premise is DEAD: 3,538 chars against 1,594 chars of headroom
    - Candidate A3 -- One `_emit_json` seam: 22 hand-spelled `indent=2` sites and 8 copy-pasted comments
    - Candidate B1 -- One shared tree walk per scan: 13 redundant traversals, ~350 ms of a 915 ms scan
    - Candidate B2 -- Cut the suite's critical path: 2 tests cost 20.43 s of a 55.53 s suite and 0.54 s standalone
    - Candidate B3 -- Make `signals --timings` attribute shared I/O honestly: the perf instrument is off by up to 8x
    winner: B1
    ship: PUSHED 817baf1
  iter-170
    lenses: INTEGRATION-AND-ADOPTION, SIMPLIFICATION-AND-DELETION
    - Candidate A1 -- first committed consumer of the four-verb `--json` contract
    - Candidate A2 -- an oracle that every fenced README `pla` command line actually PARSES
    - Candidate A3 -- close the retention gap: `runs --prune` has no consumer while the repo fakes retention with `rm -rf`
    - Candidate B1 -- collapse THREE hand-copied content-digest memos into one generic memo, keeping three separate instances
    - Candidate B2 -- retire 12 of the 13 hand-copied "verb count is 15" pins, keeping one on the seam that already exists
    - Candidate B3 -- delete the byte-identical test-helper bodies that up to 12 modules each redefine
    winner: A1
    ship: PUSHED 3b165f7
  iter-169
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `resume` dies on a corrupt `meta.json` without naming the file, while `runs` tolerates the identical file (ROADMAP #151)
    - Candidate A2 -- the README suite-size floor is 139 tests from turning the public build red, and nothing reports the headroom (ROADMAP #206)
    - Candidate A3 -- the graded demo gate is existence-only, so an empty slate and a 0-byte artifact pass it (ROADMAP #185)
    - Candidate B1 -- the `--baseline` ratchet still has ZERO gate consumers, and the producer that feeds it already shipped (ROADMAP #161, feeding on #200)
    - Candidate B2 -- `resume` is the last execution verb with no machine result, and the document builder it needs already exists (ROADMAP #196)
    - Candidate B3 -- the snapshot has a ratchet reader but no TRUST reader, so `sources` are still taken on the model's word (ROADMAP #201)
    winner: B2
    ship: PUSHED 8c039b9
  iter-168
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla verify --slate S --snapshot N`: resolve each goal's cited sources against the signals actually perceived (roadmap row #201)
    - Candidate A2 -- `run --max-iterations N` / `--max-llm-calls N`: make the L1 budget SETTABLE, not merely reportable (roadmap row #190)
    - Candidate A3 -- `pla resume --json`: the last execution verb with no machine result (roadmap row #196)
    - Candidate B1 -- Single-source the `ROADMAP.md` size budget: a second, undocumented ceiling has boxed the PM's own artifact down to 88 chars
    - Candidate B2 -- Roadmap row #136: give the 2 unguarded `_out_dir_guard` messages an oracle
    - Candidate B3 -- Row #205 is FALSIFIED for 4 of the 5 modules it names; convert it into a forward-looking determinism census
    winner: B1
    ship: PUSHED a95c513
  iter-167
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- SPEC.md's layout tree hides 14 of the 20 files in the L2 perception package, and nothing guards it
    - Candidate A2 -- the operator's pinned README layer line is still unlanded
    - Candidate A3 -- the two iteration counters and the commit-tag convention are recorded nowhere in the repo
    - Candidate B1 -- `pla verify --slate S --snapshot N`: give the shipped snapshot its first reader
    - Candidate B2 -- `resume --json`: the last execution verb with no machine result
    - Candidate B3 -- `--max-iterations N` / `--max-llm-calls N` on the three loop verbs
    winner: A1
    ship: unknown
  iter-166
    lenses: performance-and-throughput (iter 166), narrative-and-docs
    - Candidate A1 -- one shared per-scan directory walk instead of 11
    - Candidate A2 -- the suite is at 60.03 s warm, 2x every figure the repo cites, against a documented 120 s BROKEN cliff
    - Candidate A3 -- trim the ~130 ms of import every `pla` process pays before it does any work
    - Candidate B1 -- the README's suite-size floor is 323 tests stale, with 177 tests of headroom before it reds the public build
    - Candidate B2 -- DIRECTIONS.md misreports its own outcomes: 5 entries say `ship: unknown`, and git proves at least one of them shipped
    - Candidate B3 -- two diverging iteration counters, and the offset is recorded nowhere
    winner: B1
    ship: PUSHED 10b7118
  iter-165
    lenses: SIMPLIFICATION-AND-DELETION, performance-and-throughput (iteration 165)
    - Candidate A1 -- Hoist the walk policy: delete notes.py's and todos.py's private `_SKIP_DIRS` + `_is_hidden` copies
    - Candidate A2 -- One `_emit_json` writer: retire the 18 hand-copied `print(json.dumps(payload, indent=2))` stdout emitters
    - Candidate A3 -- Host the ancestor-chain rule once: delete the 2 verbatim copies inside the path guards
    - Candidate B1 -- `--timings` attributes the WHOLE wall, not just collect
    - Candidate B2 -- re-price row #129's `todos` prefilter against today's tree
    - Candidate B3 -- settle row #169 (`--dist worksteal`) with the repeats it demands
    winner: A1
    ship: PUSHED c07b267
  iter-164
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- the fail-open collector WARNING has zero consumers, so the armed gate reports GREEN when the collector for an armed kind crashes
    - Candidate A2 -- every gate asserts the demo ARTIFACTS exist; nothing reads one back (roadmap row #185, consumer half)
    - Candidate A3 -- `signals --fail-over N` has had zero consumers since it shipped (roadmap row #184)
    - Candidate B1 -- collapse the third CLI path guard into the second: `_out_dir_guard` is `_state_dir_guard`'s polarity clause plus `_out_target_guard`'s ancestor walk, and its 21-line docstring exists only to justify the duplicate
    - Candidate B2 -- retire settled roadmap row #121 and delete the exemption machinery it forces, so the iter-168 retire-on-ship brake stands unqualified
    - Candidate B3 -- delete the last two hand-copied walk-policy blocks: `notes.py` and `todos.py` each carry their own `_SKIP_DIRS` and `_is_hidden` while 8 sibling collectors import the seam (roadmap row #178)
    winner: A1
    ship: unknown
  iter-163
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- L2 fail-open degradation is invisible: the one collector-failure warning is unreachable for all 17 shipped collectors
    - Candidate A2 -- Census guard: every `*_guard` return message must be pinned by a test
    - Candidate A3 -- Rescope roadmap row #117: its premise is FALSIFIED, and the one real residual is a 6-line self-sufficiency fix
    - Candidate B1 -- The graded gate never READS the demo artifacts back, and the obvious readback step is FAIL-OPEN
    - Candidate B2 -- `resume --json`: the one execution verb a machine cannot read
    - Candidate B3 -- Give `--fail-over` its first consumer, armed against the COMMITTED fixture, at a count the caps cannot make vacuous
    winner: A1
    ship: PUSHED 7d7aad6
  iter-162
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `pla verify --slate S --snapshot N`: resolve each goal's cited sources against the signals actually perceived
    - Candidate A2 -- `pla trend --dir DIR`: which goals RECUR across an N-tick watch stream
    - Candidate A3 -- `--max-iterations N` / `--max-llm-calls N`: make the L1 budget SETTABLE, not just reportable
    - Candidate B1 -- Reclaim `ROADMAP.md` char headroom: the size guard is ~1 iteration from REVERTING an iteration
    - Candidate B2 -- Oracle the 2 unguarded `_out_dir_guard` messages (row #136)
    - Candidate B3 -- Packaging-contract oracle (row #117): priced, and the naive version is a false negative
    winner: B1
    ship: PUSHED a381bd0
  iter-161
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- The README's LLM-free sentence names 7 of the 10 LLM-free verbs, and the oracle to fix it already exists
    - Candidate A2 -- ROADMAP row #122 misstates its own scope twice, contradicted by its own file and the live registry
    - Candidate A3 -- The README publishes three mutually incompatible spellings of "the transparency arc", two of them claiming to be the whole thing
    - Candidate B1 -- `dispatch --allow-tool NAME` (repeatable): a per-run tool allowlist, the L1 half of the autonomy contract
    - Candidate B2 -- `scan --snapshot FILE`: persist the signals the scan actually perceived
    - Candidate B3 -- 18th collector: zero-byte source file (`kind="empty_file"`)
    winner: B2
    ship: PUSHED 9f86ff8
  iter-160
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- Cut the suite's wall-clock FLOOR: one nested-pytest test is 26.16s of a 42.77s suite
    - Candidate A2 -- Per-scan directory-listing memo: 156 of 166 dir listings in one scan are redundant
    - Candidate A3 -- Process startup: every `pla` invocation pays ~123 ms of import before it does any work
    - Candidate B1 -- Retire the self-staling "~Nx this repo's own N files" cache-cap comments and add a shape guard
    - Candidate B2 -- The README's LLM-free verb sentence hand-enumerates 7 of the 10 live LLM-free verbs, and nothing guards it
    - Candidate B3 -- ROADMAP row #122 misstates its own scope twice, contradicted by its own file and the live registry
    winner: B1
    ship: PUSHED e1fdc4c
  iter-159
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Reclaim ROADMAP.md char headroom: retire the one retirable SHIPPED row and relocate the settled Done-ledger tail
    - Candidate A2 -- Delete the two drifted `_SKIP_DIRS` + `_is_hidden` copies in `todos.py` / `notes.py` (3 declarers -> 1)
    - Candidate A3 -- Delete the two remaining hand-copied workspace-relative path idioms in favour of the hosted `BaseCollector._relative`
    - Candidate B1 -- One shared per-scan tree enumeration: 11 collectors each `os.walk` the same tree
    - Candidate B2 -- Give `merge_conflict` and `broken_link` the content memo the other two content collectors already ship
    - Candidate B3 -- Remove the suite's CPU oversubscription: its critical-path test is 44x slower in-suite than alone
    winner: B2
    ship: PUSHED 0f7c6eb
  iter-158
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `resume --json`, the third call site of the shared dispatch payload builder
    - Candidate A2 -- `pla scan --json`, the convention-conformant spelling of `--format json`
    - Candidate A3 -- make the graded gate PARSE the machine-readable document instead of blind-checking two paths
    - Candidate B1 -- Retire the 5 settled `ROADMAP.md` rows into the archive: 264 bytes of headroom remain before the measured stall trigger
    - Candidate B2 -- Single-source the 12 byte-identical `_registry` test helpers: 88 deletable lines, zero variants
    - Candidate B3 -- One shared permissive `root + direct children` walk, and ONE canonical rationale instead of two that have already drifted
    winner: B1
    ship: PUSHED 2e01037
  iter-157
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- `resume` dies on a corrupt `meta.json` that `runs` tolerates
    - Candidate A2 -- char-size budget guard for `ROADMAP.md` (the file that has already stalled this loop)
    - Candidate A3 -- the self-grading gate asserts the demo artifacts EXIST; nothing READS one back
    - Candidate B1 -- `dispatch --json`: the approval path is the only execution path with no machine result
    - Candidate B2 -- `scan --exclude-path`: two shipped iterations of suppression the LLM path cannot reach
    - Candidate B3 -- `--baseline` and `--fail-over` still have ZERO consumers, in all three gate sites
    winner: B1
    ship: PUSHED f8dd8ad
  iter-156
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `run --max-goals N`: dispatch the top N AUTO goals, not only the head
    - Candidate A2 -- `scan --suppress FILE`: let the user retire a goal that keeps coming back
    - Candidate A3 -- Ground each goal's `sources` against the signals actually perceived
    - Candidate B1 -- Key the root-Markdown table guard on git's TRACKED set, not the working dir (row #155)
    - Candidate B2 -- A char-budget guard for `ROADMAP.md`, now measured 1,641 chars from the trigger (rows #138 + #109)
    - Candidate B3 -- Pin the last 2 unpinned CLI guard messages and make the census two-sided (row #136)
    winner: B1
    ship: PUSHED 9fa85e7
  iter-155
    lenses: narrative-and-docs (iteration 155), new-capability (iteration 155)
    - Candidate A1 -- The README documents 12 of the 17 collectors it advertises; give L2 the drift-guarded table L1 already has
    - Candidate A2 -- The ROADMAP's Done-ledger warning cites six rows as evidence and all six are now wrong
    - Candidate A3 -- README's exit-1 enumeration omits meta.json, the one input `resume` reads unguarded
    - Candidate B1 -- The L1 execution budget is REPORTABLE but not SETTABLE: give the three loop verbs `--max-iterations` / `--max-llm-calls`
    - Candidate B2 -- `pla trend --dir DIR`: which goals PERSIST across a watch stream (`diff` only ever reads the two newest slates)
    - Candidate B3 -- Per-category autonomy thresholds: `PLA_CATEGORY_MIN_SCORE=career:4.5,project:3.0`
    winner: A1
    ship: PUSHED 4a6c833
  iter-154
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- pin `--dist` to a MEASURED xdist scheduler instead of inheriting the default `load`
    - Candidate A2 -- stop the parent pool from starving the nested-pytest children (oversubscription)
    - Candidate A3 -- stop paying mypy's cold start 18 times
    - Candidate B1 -- `pyproject.toml` still publishes "all 3334 tests" as present-tense fact (live: 3845)
    - Candidate B2 -- exit 1 has a THIRD malformed-input file, `meta.json`, that neither prose surface names
    - Candidate B3 -- the repo answers "how fast is the suite" five different ways in four tracked files
    winner: A1
    ship: REVERTED
  iter-153
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Single-source the duplicated CLI/sandbox test helpers: delete 128 redundant lines across 12 modules
    - Candidate A2 -- Retire the 5 settled ROADMAP.md rows: only 2,252 chars of headroom remain before the documented loop-stall trigger
    - Candidate A3 -- Collapse the only exact structural duplicate in src/: the two permissive `_dirs_to_scan` walkers
    - B1 -- Collapse the duplicated nested clean-project pytest bootstrap (largest measured wall win)
    - B2 -- Persist the parse memo across invocations, so a repeated scan skips the 232 ms of re-parsing
    - B3 -- Cut the ~130 ms import tax paid by every `pla` invocation
    winner: B1
    ship: PUSHED 3d42a19
  iter-152
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- `pla signals --github`: turn the armed gate's finding into a GitHub annotation
    - Candidate A2 -- `run --json`: a machine-readable result, so the gate stops globbing
    - Candidate A3 -- `[tool.pla]` in `pyproject.toml`: commit the armed set once instead of three times
    - Candidate B1 -- discharge roadmap row #163: one parameterized child-dir walk instead of three hand-maintained ones
    - Candidate B2 -- collapse the two hand-copied memo snapshot/eviction pairs into one shared memo
    - Candidate B3 -- one `--json` flag declaration instead of ten
    winner: A2
    ship: PUSHED 52b8a4f
  iter-151
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Audit the TRACKED root-Markdown set, not the working directory (roadmap row #155)
    - Candidate A2 -- Oracle the 2 unguarded CLI path-guard messages (roadmap row #136)
    - Candidate A3 -- Packaging-contract oracle, RE-SCOPED: the declared console script is never resolved (roadmap row #117)
    - Candidate B1 -- Give `--fail-over N` its first real consumer: ratchet the 3 kinds `--fail-on-kind` cannot arm
    - Candidate B2 -- Prove the demo's artifacts are CONSUMABLE, not merely present (writer -> reader round-trip)
    - Candidate B3 -- Stop `signals --kind` from silently discarding all but the last value
    winner: B3
    ship: PUSHED 97e70ca
  iter-150
    lenses: NEW-CAPABILITY, HARDENING / DX
    - Candidate A1 -- `pla signals --max-items N`: make the perception depth a user knob
    - Candidate A2 -- publish that a collector TRUNCATED: a `capped` field on the `--json` and `--summary` surfaces
    - Candidate A3 -- `DebugArtifactCollector` (`kind="debug_artifact"`): the 18th collector, AST-parse-only
    - B1 -- `make check-matrix`: make the local gate reproduce BOTH CI matrix legs, not one accidental one
    - B2 -- `resume` must name the file when `meta.json` is corrupt (roadmap row #151), instead of leaking a raw stdlib parser message
    - B3 -- Key the root-Markdown table guard on the git-TRACKED set, and assert set EQUALITY (roadmap row #155)
    winner: B1
    ship: PUSHED f26288d
  iter-149
    lenses: narrative-and-docs (iteration 149), new-capability (iteration 149)
    - Candidate A1 -- The Done ledger tells the reader to look 28 rows up in the archive; 5 are not there and 3 appear nowhere in it
    - Candidate A2 -- Give `filesystem.py`'s walk-policy charter an oracle: "Eleven modules already import that seam" plus its enumerated list
    - Candidate A3 -- `DIRECTIONS.md` is a 34.6KB tracked public artifact that explains nothing about itself, and it misreports a shipped iteration
    - Candidate B1 (primary) -- The inspector can narrow perception; the two verbs that PRODUCE the slate cannot
    - Candidate B2 -- `PythonVersionDriftCollector`: the 18th collector, and it is measurably SILENT on this repo
    - Candidate B3 -- Ancestor-directory matching for `--exclude-path`, where the measured defect is worse than the roadmap row says
    winner: B3
    ship: PUSHED e2f0dce
  iter-148
    lenses: performance-and-throughput (iteration 148), narrative-and-docs (iteration 148)
    - Candidate A1 -- settle roadmap row #169 (`--dist worksteal`) with the repeats it was blocked on
    - Candidate A2 -- ship roadmap row #129 (`todos` cheap prefilter) on re-validated numbers
    - Candidate A3 -- pytest collection cost: measure it, then cut the fixed leg of every suite run
    - Candidate B1 -- Two collector docstrings claim a walk parity the code contradicts; correct them and pin the flavors
    - Candidate B2 -- Give filesystem.py's "Eleven modules already import that seam" claim a live oracle
    - Candidate B3 -- A roadmap-ledger drift check: fail when a row's status contradicts the shipped record (row #172)
    winner: B1
    ship: PUSHED ab532dc
  iter-147
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Delete the verbatim second `_has_source` + the third copy of its constant, hoisting into the seam 11 modules already import (roadmap row #125)
    - Candidate A2 -- Collapse the 2 near-identical bounded digest-memo mechanisms into one shared helper (roadmap row #146)
    - Candidate A3 -- Fold the last 2 hand-copied `_SKIP_DIRS`/`_is_hidden` walk policies into the same seam -- as a COSMETIC fold plus a drift guard, NOT a behavior fix (roadmap row #178)
    - Candidate B1 -- Cut the suite's single 24.75s long-pole test, which is 58% of the wall clock
    - Candidate B2 -- Prune the armed self-scan gate to the collectors its 4 armed kinds can reach (roadmap row #170)
    - Candidate B3 -- Stop paying the whole library's import on every CLI process: 128 ms of fixed cost per spawn
    winner: A1
    ship: PUSHED db84abc
  iter-146
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- re-land the reverted exit-code epilog on `pla --help`, with a py3.13-safe docstring parse
    - Candidate A2 -- give `runs --prune` its first executable consumer: a graded DRY-RUN step in `make check` + `ci.yml`
    - Candidate A3 -- `make hooks` / `make hooks-uninstall`: a one-command on-ramp for the shipped opt-in gate
    - Candidate B1 -- delete the TWO private copies of `_SKIP_DIRS` + `_is_hidden` in `notes.py` and `todos.py`
    - Candidate B2 -- collapse the two git-subprocess invocation paths into one helper
    - Candidate B3 -- compact `SPEC.md` toward an index, the operator's own named watch item
    winner: A1
    ship: PUSHED 5cc70e5
  iter-145
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Key the root-Markdown table guard on the TRACKED file set, and close the ambient-glob census at zero
    - Candidate A2 -- Oracle the packaging contract: prove the DECLARED `pla` entry point resolves, offline
    - Candidate A3 -- Char-size budget guard for the per-iteration required-reading docs
    - Candidate B1 -- Give `--baseline` its first consumer: commit a one-entry `ci_config` baseline and arm that kind in the existing gate
    - Candidate B2 -- Publish the exit-code contract in `pla --help`, the surface a scripting consumer reads first
    - Candidate B3 -- `signals --annotate github`: render findings in the workflow-command format CI already consumes
    winner: B2
    ship: REVERTED
  iter-144
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`), the 18th collector and 3rd relational perceiver
    - Candidate A2 -- `resume --workspace PATH`: stop resuming a checkpointed run against the current directory
    - Candidate A3 -- `--exclude-path` ancestor matching: make a bare directory mean its subtree
    - Candidate B1 -- Close the rest of the shared-mutable-tree class: 4 more in-repo-fixture comparisons, and a census that can see helper-indirect runs
    - Candidate B2 -- Key the root-Markdown guard on the TRACKED file set (roadmap row #155)
    - Candidate B3 -- The char-size budget guard for the per-iteration required-reading docs (rows #109 + #138), with ~1 iteration of headroom left
    winner: B1
    ship: PUSHED e0ce3a4
  iter-143
    lenses: narrative-and-docs, new-capability
    - Candidate A1 (primary) -- Exit code 5 has TWO producers; the exit-code contract names one, and the guard that should have caught it pins only the incomplete half
    - Candidate A2 -- The architecture bullet describes 12 of the 17 collectors, four lines under an intro that says 17
    - Candidate A3 -- Two collector docstrings assert a walk parity the code disproves, and the false claim points at the exact merge that would change behavior
    - Candidate B1 (primary) -- `signals --baseline FILE --resolved`: report what the snapshot recorded and the workspace no longer shows
    - Candidate B2 -- Ancestor-prefix matching for `--exclude-path`, so one pattern means the subtree (roadmap row #149)
    - Candidate B3 -- `DebugArtifactCollector` (`kind="debug_artifact"`): the 18th collector, AST-only, provably silent here (roadmap row #105)
    winner: A1
    ship: PUSHED 83b89d6
  iter-142
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 (primary) -- Bound the nested-pytest fan-out: two child runs bring up 12 workers inside the 12-worker suite
    - Candidate A2 -- placeholder, being measured
    - Candidate A3 -- placeholder, being measured
    - Candidate B1 (primary) -- Two collector docstrings assert a walk parity the code disproves; fix the prose and pin the parity with an AST guard
    - Candidate B2 -- The README's own architecture description names 12 of the 17 collectors; the 5 newest are missing
    - Candidate B3 -- Three of the 21 shipped-row ledger lines cannot be resolved to a commit, and the shas are mechanically derivable
    stubs: 2 of 6 candidate line(s) are write-early placeholders, not measured candidates
    winner: A1
    ship: PUSHED 533db40
  iter-141
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Fold the 3 byte-identical OpenAI-wire `_complete` closures into the `_SdkAdapter` seam that already exists
    - Candidate A2 -- Collapse the two twin bounded digest-memos into one shared helper
    - Candidate A3 -- Delete the verbatim `_has_source` twin and the third copy of the source-extension set
    - Candidate B1 -- `addopts` gains `--dist worksteal`: 30.01s -> 26.05s measured
    - Candidate B2 -- Stop the armed self-scan gate paying for 13 collectors it cannot fail on
    - Candidate B3 -- Make the 120s cliff measurable: publish the COLD (fresh-clone) suite number
    winner: A1
    ship: PUSHED fe395dd
  iter-140
    lenses: integration-and-adoption (iteration 140), simplification-and-deletion (iteration 140)
    - Candidate A1 -- Arm `broken_link` in the shared armed set, wiring the 17th collector's first consumer
    - Candidate A2 -- Give `signals --fail-over N` its first consumer: a code-TODO budget step in the graded gate
    - Candidate A3 -- Let the shipped pre-commit hook carry the two ratchets (`PLA_HOOK_FAIL_OVER` / `PLA_HOOK_BASELINE`)
    - Candidate B1 -- Collapse the duplicated `_has_source` + `_SOURCE_EXTS` (roadmap row #125), design question settled by measurement
    - Candidate B2 -- placeholder, refined below
    - Candidate B3 -- placeholder, refined below
    winner: A1
    ship: PUSHED 6bc2b80
  iter-139
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Arm the self-scan kinds that measurement now shows are ZERO, and delete the stale "red on arrival" rationale
    - Candidate A2 -- Close the one deliberately-deferred mypy flag: flip `disallow_any_generics` and annotate the 35 bare generics (queued row #121)
    - Candidate A3 -- Close the `resume`-vs-`runs` corrupt-`meta.json` asymmetry (queued row #151)
    - Candidate B1 -- `make hooks`: put the shipped pre-commit gate on the project's own command surface
    - Candidate B2 -- Complete the exit-code contract: exit 5 now has TWO producers and the table names one
    - Candidate B3 -- Give `--fail-over` its first consumer, or record that this repo has no state-independent slice for it
    winner: A2
    ship: PUSHED c4ad01f
  iter-138
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `DebugArtifactCollector` (`kind="debug_artifact"`): revive abandoned row #105
    - Candidate A2 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`): queued row #122
    - Candidate A3 -- `pla signals --fail-over N`: a COUNT-BUDGET gate that cannot rot
    - Candidate B1 -- key the root-Markdown table guard on the TRACKED set, and assert set EQUALITY (row #155)
    - Candidate B2 -- the `ROADMAP.md` char-size budget guard queued three times and never built (rows #138 + #109)
    - Candidate B3 -- give the newest CLI path guard its first oracle (row #136)
    winner: A3
    ship: PUSHED 004f037
  iter-137
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- Give the source's embedded performance measurements a VINTAGE, and derive the guard from the corpus so it cannot be fail-open
    - Candidate A2 -- Overturn roadmap row #163's premise: the two "identical strategy" docstrings are defensible, and give the word "identical" a real oracle
    - Candidate A3 -- Correct the Makefile's gate rationale, one third of which live measurement disproves
    - Candidate B1 -- `BrokenDocLinkCollector` (`kind="broken_link"`): the 17th collector, and the 2nd relational one
    - Candidate B2 -- `--exclude-path` learns subtree (ancestor-prefix) matching, so ONE spelling can hide a directory
    - Candidate B3 -- `DebugArtifactCollector` (`kind="debug_artifact"`), scoped by measurement to real debugger scaffolding
    winner: B1
    ship: PUSHED 5939593
  iter-136
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- Delete one of two duplicate nested pytest runs: 33% of the suite wall, zero behavior lost
    - Candidate A2 -- Make `--exclude-path` prune COLLECTION, not just the display: today it saves 2.5%
    - Candidate A3 -- Land the already-measured `todos` prefilter (roadmap row #129)
    - Candidate B1 -- The README's headline "2,700+ tests" is 657 short of live, and its guard is fail-open in BOTH directions
    - Candidate B2 -- Two collector docstrings claim an "identical strategy" the code contradicts
    - Candidate B3 -- `todos.py`'s performance block is 33% stale and, alone among the three, undated
    winner: B1
    ship: PUSHED 48378fa
  iter-135
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- finish row #165: fold the 3 remaining inline relative-path idioms onto `BaseCollector._relative` (and correct the row's false premise)
    - Candidate A2 -- collapse the three near-duplicate path-target guards into one parameterized guard
    - Candidate A3 -- table-drive the five static-info `_cmd_*` handlers
    - Candidate B1 -- Parallelize the suite: `pytest-xdist` + `-n auto` in `addopts`
    - Candidate B2 -- The `todos` cold-scan prefilter (roadmap row #129, already QUEUED with a settled shape)
    - Candidate B3 -- Cut the fresh-process startup tax on the CLI critical path
    winner: B1
    ship: PUSHED 6fac577
  iter-134
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- Put the `watch` -> `diff` change feed inside the graded gate (roadmap row #137, gate-step half)
    - Candidate A2 -- Give `signals --baseline` its first consumer: commit a one-entry baseline and arm `ci_config` (roadmap row #161)
    - Candidate A3 -- Make the shipped `hooks/pre-commit` something a person would keep installed: quiet on success, plus a `make hooks` on-ramp
    - Candidate B1 -- Delete 5 of the 6 verbatim `_relative` copies by inheriting one from `BaseCollector`
    - Candidate B2 -- Collapse the "root + direct children" repo walk that four collectors each hand-maintain
    - Candidate B3 -- Fold the 3 identical OpenAI-wire `_complete` closures into the `_SdkAdapter` seam that already exists
    winner: B1
    ship: PUSHED e368632
  iter-133
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Make the README suite-size guard prove the floor, and bump the 511-test-stale number
    - Candidate A2 -- Row #155: the root-Markdown table guard audits the WORKING DIR, not the tracked set
    - Candidate A3 -- Retire the tautology in the iter-73 reference oracle (premise CORRECTED, value lower than reported)
    - Candidate B1 -- Wire the `watch --out-dir` -> `diff --dir` change feed into the graded gate (row #137)
    - Candidate B2 -- Give `--baseline` its first consumer: commit a baseline and arm `ci_config`, the one of three "red on arrival" kinds measurement says is safe
    - Candidate B3 -- Ship the pre-commit hook the README already sells (the missing half of the exit-5 claim)
    winner: B3
    ship: PUSHED 86a0d7f
  iter-132
    lenses: new-capability, hardening/DX
    - Candidate A1 -- `signals --path GLOB`, the positive half of the location axis
    - Candidate A2 -- `signals --baseline FILE` also reports what was RESOLVED
    - Candidate A3 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`), the 17th collector
    - Candidate B1 -- Normalize `ContextSignal.path` to ONE namespace at the publication seam
    - Candidate B2 -- Root-Markdown table guard keys on the git-TRACKED set, not the working dir (row #155)
    - Candidate B3 -- Compact `ROADMAP.md` under its operator budget and ratchet it with a size guard (rows #138 + #109)
    winner: B1
    ship: PUSHED a7be482
  iter-131
    lenses: narrative-and-docs, NEW CAPABILITY
    - Candidate A1 -- the guard named "every root markdown file" audits the WORKING DIRECTORY, not the repo, and the roadmap row describing it names two files a fresh clone does not have
    - Candidate A2 -- the four shipped caching mechanisms are documented nowhere a reader looks, and the library and CLI entry points differ in a way no artifact records
    - Candidate A3 -- two collector docstrings publish absolute millisecond breakdowns that iter-136 invalidated, one of them undated
    - B1 -- `signals --baseline FILE`: suppress signals already present in a saved snapshot
    - B2 -- 17th collector: `BrokenDocLinkCollector` (`kind="broken_link"`)
    - B3 -- `--max-iterations N` on `run` / `dispatch`: the L1 budget has no CLI control
    winner: B1
    ship: PUSHED 59c4032
  iter-130
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- collapse `working_tree`'s 2 git spawns into 1 via `git status --porcelain --branch`
    - Candidate A2 -- (in progress: suite wall-clock / repeatedly-paid cost) -- see refinement
    - Candidate A3 -- (in progress) -- see refinement
    - Candidate B1 -- the README Quickstart never names `make check`, the one command that reproduces the public gate
    - Candidate B2 -- README declares the NARROWER of the two exit-code surfaces canonical
    - Candidate B3 -- three shipped caching mechanisms are documented nowhere a reader will look
    winner: A1
    ship: unknown
  iter-129
    lenses: simplification-and-deletion, performance-and-throughput (iteration 129)
    - Candidate A1 -- collapse the two copy-pasted content-digest memoizers into one shared bounded memo
    - Candidate A2 -- delete the two shadow copies of the directory-skip policy (a proven drift, currently masked)
    - Candidate A3 -- replace the three sibling path guards with the one general rule
    - Candidate B1 (primary) -- read each file ONCE per scan: a shared text+digest provider for the three content collectors
    - Candidate B2 -- close the one-shot hole: an opt-in cross-invocation cache for the parse verdict
    - Candidate B3 -- stop re-spawning `git log`: memoize `git_activity` on the resolved HEAD sha
    winner: B1
    ship: PUSHED 0d00b5d
  iter-128
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- make the bundled example script drive a real 2-tick `watch`, so the stream -> `diff` change feed has a runnable on-ramp
    - Candidate A2 -- `scan --json` as the scripting-parity alias for `--format json`
    - Candidate A3 -- `signals --baseline FILE`: the adoption ratchet the shipped exit-5 gate needs (roadmap row #150)
    - Candidate B1 -- Collapse the 3 structurally IDENTICAL OpenAI-shaped provider factories into one parameterized builder
    - Candidate B2 -- Replace `create_client`'s 7-arm if/elif chain with the data-driven map its own docstring already claims exists
    - Candidate B3 -- Extract the twice-copied ancestor walk out of the CLI path guards, and delete the paragraph explaining why they could not be shared
    winner: A1
    ship: PUSHED 9363fae
  iter-127
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Finish the atomic-write idiom: `Checkpoint.save` temp cleanup + the `meta.json` writer
    - Candidate A2 -- Close the last deferred mypy ratchet: flip `disallow_any_generics` and annotate the 35 `type-arg` sites
    - Candidate A3 -- Oracle the 2 unguarded `_out_dir_guard` messages
    - Candidate B1 -- Put the `watch --out-dir` -> `diff --dir` change feed inside the graded gate (roadmap row #137), prerequisite discharged by execution
    - Candidate B2 -- Make the demo-artifact gate assertions dogfood the product's own listing verb
    - Candidate B3 -- `pla runs --json` cannot be ordered: no consumer can tell which run is newest
    winner: A1
    ship: PUSHED 4e48072
  iter-126
    lenses: NEW CAPABILITY, hardening/DX
    - Candidate A1 -- `signals --baseline FILE`: turn the exit-5 gate from "no findings" into "no NEW findings"
    - Candidate A2 -- 17th collector: `DebugArtifactCollector` (`kind="debug_artifact"`), re-proposed with a new premise
    - Candidate A3 -- user-tunable per-kind perception weights (`PLA_KIND_WEIGHTS="license=2,todo=0.5"`)
    - Candidate B1 -- Repair `ROADMAP_ARCHIVE.md`'s broken table, whose two defects must be fixed in ONE commit
    - Candidate B2 -- Close the atomic-write asymmetry: `Checkpoint.save` lacks the `try/finally` its own documented twin has
    - Candidate B3 -- Oracle the 2 unguarded `--out-dir` path-guard messages
    winner: B1
    ship: PUSHED ebc4ff3
  iter-125
    lenses: narrative-and-docs, new-capability
    - Candidate A1 -- the published suite-size floor is stale AND the guard cannot tell truth from fiction
    - Candidate A2 -- guard-then-fix the 30 in-table blank lines that break `ROADMAP_ARCHIVE.md` rendering
    - Candidate A3 -- the repo ships an unexplained, unlinked decision log; link it from the README behind a link-integrity guard
    - Candidate B1 -- `signals --exclude-path GLOB`: the product has no way to scope perception by LOCATION
    - Candidate B2 -- `PythonVersionDriftCollector` (roadmap row #122): the 17th collector, and only the 2nd RELATIONAL one
    - Candidate B3 -- `signals --baseline <file>`: report only findings NOT present in a saved baseline
    winner: B1
    ship: PUSHED 808eb16
  iter-124
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- sound file-level prefilter before the todos per-line regex loop (+18.78 ms, 35% of that pass)
    - Candidate A2 -- stop decoding the same .py file two-to-three times per scan (~34 ms redundant, ~7% of the scan)
    - Candidate A3 -- cut the graded gate's own wall-clock: measure and fix the slowest tests
    - Candidate B1 -- guard-then-fix the 30 confirmed in-table blank lines breaking `ROADMAP_ARCHIVE.md`
    - Candidate B2 -- publish the run-dir artifact layout, guarded against cli.py's 4 filename constants
    - Candidate B3 -- make the published suite-size floor self-correcting instead of silently rotting
    winner: B2
    ship: PUSHED d8ed387
  iter-123
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- collapse the three divergent copies of the noise-directory vocabulary into one
    - Candidate A2 -- host the pruned `os.walk` preamble once instead of eleven hand-copies
    - Candidate A3 -- replace the five copy-pasted read-only inspector handlers with one table-driven rule
    - Candidate B1 -- extend the proven digest memo to the two remaining content scanners
    - Candidate B2 -- collapse the two `working_tree` git invocations into one porcelain-v2 call
    - Candidate B3 -- persist the digest->verdict memo so a one-shot scan stops re-parsing
    winner: B1
    ship: PUSHED 1a80355
  iter-122
    lenses: integration-and-adoption, simplification-and-deletion (iteration 122)
    - Candidate A1 -- Ship the pre-commit hook on-ramp the exit-5 gate advertises ten times and never provides
    - Candidate A2 -- `pla scan --out-dir DIR`: give the advertised change feed a producer that is not `watch`
    - Candidate A3 -- Make the graded gate consume the change feed (roadmap row #137), prerequisite discharged in the same commit
    - Candidate B1 -- Host the fail-open `collect()` wrapper once in `base.py`, delete 16 hand-rolled copies
    - Candidate B2 -- One shared bounded walk; retire the 9 private cross-module `_SKIP_DIRS`/`_is_hidden` imports
    - Candidate B3 -- One reader-resolution rule in the sandbox `ToolRegistry`
    winner: B1
    ship: PUSHED 5393347
  iter-121
    lenses: hardening/DX, integration-and-adoption
    - Candidate A1 -- Char-size budget guard for ROADMAP.md (roadmap row #138), with a measured ~2-iteration runway
    - Candidate A2 -- Finish the atomic-write idiom: `Checkpoint.save` temp cleanup + the `meta.json` writer (roadmap row #134)
    - Candidate A3 -- Adopt warnings-as-errors in the pytest config, measured at ZERO fallout
    - Candidate B1 -- Dogfood the enforcement gate: make the repo's own graded gate the first consumer of `signals --fail-on-kind` (exit 5)
    - Candidate B2 -- Close the demo round-trip: prove the gate's own artifacts are readable by the three consumer verbs
    - Candidate B3 -- Oracle the install-time on-ramp: the `pla` console script and the `py.typed` marker (roadmap row #117, with a measured correction)
    winner: B1
    ship: PUSHED 6af2321
  iter-120
    lenses: NEW-CAPABILITY (iteration 120), HARDENING / DX (iteration 120)
    - Candidate A1 -- 17th collector: `PythonVersionDriftCollector` (kind `python_version_drift`)
    - Candidate A2 -- `signals --fail-on-kind K`: let a detection FAIL a build (the first enforcement mode)
    - Candidate A3 -- `pla doctor`: an offline preflight that turns settings into verdicts
    - Candidate B1 -- registry-driven `--json` purity oracle over all 10 `--json` verbs, fail-closed on verb 11
    - Candidate B2 -- finish the atomic-write idiom: `Checkpoint.save` temp cleanup + an atomic `meta.json` (roadmap row #134)
    - Candidate B3 -- oracle the packaging contract: `[project.scripts] pla` must resolve to a real callable (checkable half of roadmap row #117)
    winner: A2
    ship: PUSHED ac917e6
  iter-119
    lenses: narrative-and-docs (iteration 119), new-capability (iteration 119)
    - Candidate A1 -- Bump the README intro's stale test floor (published 2,200+, live 2,719) and give the floor a real oracle
    - Candidate A2 -- A committed DECISIONS record for the load-bearing "why" that currently exists nowhere in the repo
    - Candidate A3 -- Fix ROADMAP.md's own stale self-description and oracle its archive-boundary claim
    - Candidate B1 -- `pla runs --prune`: the product's first state-dir lifecycle capability (roadmap row #123)
    - Candidate B2 -- `PythonVersionDriftCollector`: the 17th collector and only the 2nd RELATIONAL one (roadmap row #122)
    - Candidate B3 -- `pla trend --dir DIR`: turn a watch stream into goal persistence, not just a pairwise delta
    winner: B1
    ship: PUSHED 5d23443
  iter-118
    lenses: performance-and-throughput, narrative-and-docs
    - A1 -- Memoize `todos`' per-line extraction on a content digest
    - A2 -- One shared per-scan read+digest pass for the three whole-corpus text collectors
    - A3 -- Cross-process persistence of the syntax verdict memo
    - B1 -- Oracle the README config table: the 14 published defaults and the flag-equivalent column
    - B2 -- Publish the `.pla_runs/run-<id>/` artifact layout (roadmap row #128)
    - B3 -- Make `ROADMAP.md` state what actually shipped, and add the row-coverage guard
    winner: B1
    ship: PUSHED c1d1a37
  iter-117
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Collapse the 16 hand-copied never-raises `collect()` wrappers into one typed decorator
    - Candidate A2 -- Delete the duplicated `_has_source` walk and single-source the code-extension set (roadmap row #125, with a premise correction)
    - Candidate A3 -- Collapse the three AST-identical OpenAI-shaped provider branches into one parameterized factory
    - Candidate B1 -- content-digest parse memo so a watch tick never re-parses unchanged source (roadmap row #130, with the blocking premise corrected)
    - Candidate B2 -- one shared pruned tree walk for the three hottest file-scanning collectors
    - Candidate B3 -- phase-level cost attribution for a scan/watch tick
    winner: B1
    ship: PUSHED 385a840
  iter-116
    lenses: integration-and-adoption (iteration 116), simplification-and-deletion
    - Candidate A1 -- `pla diff --dir DIR`: let `diff` consume the slate stream `watch` produces
    - Candidate A2 -- put the `watch` -> `diff` change feed inside the graded gate (`make check` + CI)
    - Candidate A3 -- `pla completion bash`: parser-derived shell completion for a 15-verb CLI
    - Candidate B1 -- collapse the 3 near-duplicate CLI path guards into one general rule
    - Candidate B2 -- delete the duplicated source-extension set + the verbatim second `_has_source` (row #125, widened)
    - Candidate B3 -- compact `ROADMAP.md` by archiving its oldest settled rows (with a data-loss trap I found)
    winner: A1
    ship: PUSHED f3abb5c
  iter-115
    lenses: hardening/DX) -- iteration 115, integration-and-adoption) -- iteration 115
    - Candidate A1 -- Make `_write_slate` atomic (tmp + `os.replace`), matching the checkpoint's own documented durability contract
    - Candidate A2 -- Warn on unrecognized `PLA_*` environment variables in `Settings.from_env`
    - Candidate A3 -- Re-pick row #121: close the deferred `disallow_any_generics` flag (35 `type-arg` sites + flip the flag)
    - Candidate B1 -- Teach `pla diff` to consume the watch slate stream: `--dir DIR` diffs the two newest `slate-NNN.json`
    - Candidate B2 -- Make the machine-readable spelling uniform: accept `--json` on `pla scan`
    - Candidate B3 -- An opt-in "findings mean non-zero" exit, so a neighbouring tool can gate on `pla`
    winner: A1
    ship: PUSHED 3559a67
  iter-114
    lenses: unknown
    - Candidate A1 -- `pla runs --prune --status STATUS`: the product's first persisted-state lifecycle capability
    - Candidate A2 -- `PythonVersionDriftCollector` (`kind="python_version_drift"`), the 17th collector
    - Candidate A3 -- teach the change feed to read the whole stream, not just two points
    - Candidate B1 -- Close the deferred `disallow_any_generics` ratchet: fix the 35 `type-arg` sites and flip the flag
    - Candidate B2 -- Make `pla watch` account for its ticks: a final summary line and a non-zero exit when every scan failed
    - Candidate B3 -- Char-budget guard for the per-iteration required-reading docs (`ROADMAP.md`, `SPEC.md`)
    winner: B1
    ship: unknown
  iter-113
    lenses: narrative-and-docs (iteration 113), new-capability (iteration 113)
    - Candidate A1 -- Bump the stale `2,200+` tests floor and give the floor a real oracle
    - Candidate A2 -- Publish the `run-<id>` state-dir layout, and fix the artifact path in the Quickstart
    - Candidate A3 -- Drift-guard the two prose provider lists against `VALID_PROVIDERS`
    - Candidate B1 -- `pla watch --out-dir DIR`: give the advertised watch -> diff change feed a producer
    - Candidate B2 -- `PythonVersionDriftCollector` (roadmap row #122): the 17th collector, 2nd relational one
    - Candidate B3 -- `pla runs --prune --status STATUS` (roadmap row #123): the first state-lifecycle capability
    winner: B1
    ship: PUSHED a34eb6c
  iter-112
    lenses: performance-and-throughput (iteration 112), narrative-and-docs (iteration 112)
    - Candidate A1 -- File-level cheap prefilter before the per-line regex loop in `todos`
    - Candidate A2 -- Per-scan shared decode of files read by more than one collector
    - Candidate A3 -- Memoize the syntax check by (path, st_mtime_ns, st_size) so `pla watch` ticks stop re-compiling an unchanged tree
    - Candidate B1 -- Make the "ten LLM-free verbs work on a bare `uv sync`" promise exact (7 standalone, 3 need a prior run)
    - Candidate B2 -- Publish the state-dir artifact layout, guarded against the four `cli.py` filename constants
    - Candidate B3 -- Fix the Quickstart install command: `uv sync` is published where the repo's own rule is `uv sync --locked`
    winner: B1
    ship: PUSHED 80955d8
  iter-111
    lenses: SIMPLIFICATION-AND-DELETION, PERFORMANCE-AND-THROUGHPUT
    - Candidate A1 -- Compact `SPEC.md` (90,573 chars) into an index + `SPEC_ARCHIVE.md`, and add the missing char-budget guard (roadmap row 109, QUEUED)
    - Candidate A2 -- Delete the verb-count magic number `15`, now pinned in 18 test modules
    - Candidate A3 -- Delete the verbatim second copy of `_has_source` and the third copy of the source-extension set (roadmap row 125, QUEUED)
    - Candidate B1 -- Make `--kind` an UPSTREAM collector allowlist, not a display-only post-filter
    - Candidate B2 -- Bound the WORK of the two collect-all-then-cap whole-tree collectors, not just their OUTPUT
    - Candidate B3 -- Cost visibility where the loop actually runs: `--timings` on `scan` (and the `watch` tick), not only on `signals`
    winner: B1
    ship: PUSHED a479e02
  iter-110
    lenses: integration-and-adoption, simplification-and-deletion
    - A1 -- Document the CLI exit-code contract in the README (codes 3 and 4 are undocumented) + a source-derived reverse guard
    - A2 -- Oracle for the `[project.scripts] pla` console-script entry point
    - A3 -- Make the freshly shipped "works on a bare `uv sync`" promise exact (7, not 10) and guard the distinction
    - B1 -- Delete the 2 divergent private copies of the collector skip-dir seam (`_SKIP_DIRS` + `_is_hidden`) in `notes.py` / `todos.py`; import the canonical pair + an AST single-definition guard
    - B2 -- Delete the verbatim second copy of `_has_source` + `_SOURCE_EXTS` (`license.py` duplicates `ci_config.py`), including the hand-written "keep these in sync" comment
    - B3 -- Delete the stale collector/verb counts written in test PROSE, and collapse the count-locks onto one canonical constant
    winner: A1
    ship: PUSHED 193ac4d
  iter-109
    lenses: HARDENING / DX, INTEGRATION AND ADOPTION
    - H1 -- Close the deferred `disallow_any_generics` flag: annotate the 35 bare generics and flip the ratchet to full `strict` (roadmap row #121)
    - H2 -- Document the `pla dispatch` exit-code contract (3 = BLOCKED, 4 = NEEDS_APPROVAL) below the README marker, with a source-derived reverse guard (roadmap row #115)
    - H3 -- One offline oracle for the console-script contract `pla = proactive_loop.cli:main` (the measured residual of roadmap row #117)
    - I1 -- The one README command aimed at the reader's OWN repo exits 1; make the zero-config first run the LLM-free path and grade every published `pla` line against it
    - I2 -- One machine-readable-stdout purity contract across every JSON emitter, so `pla X --json | jq` is a guaranteed seam
    - I3 -- `pla scan --json` is exit 2 while ten sibling verbs accept `--json`: close the flag-vocabulary inconsistency
    winner: I1
    ship: PUSHED b83621f
  iter-108
    lenses: NEW CAPABILITY, HARDENING / DX
    - A1 -- `pla runs --prune`: the product's first persisted-state LIFECYCLE capability
    - A2 -- 17th collector `PythonVersionDriftCollector` (`kind="python_version_drift"`): the 2nd RELATIONAL collector
    - A3 -- `pla signals --format {table,json,markdown,csv,html}`: render parity for the perception inspector
    - B1 -- Tighten the mypy oracle to strict-minus-generics: the "fully type-hinted" claim currently passes with an unannotated parameter on the L1 dispatch seam
    - B2 -- ROADMAP row #115: document the CLI exit-code contract + a source-derived reverse guard
    - B3 -- ROADMAP row #109: char-size budget test for the per-iteration required-reading docs
    - Candidates I checked and DROPPED (recorded so they are not re-proposed)
    winner: B1
    ship: PUSHED f5212e2
  iter-107
    lenses: narrative-and-docs (iteration 107), new-capability (iteration 107)
    - Candidate A1 -- SHOW the flagship output: an annotated `make demo` transcript in the README, asserted against a real run
    - Candidate A2 -- Un-cram the CLI reference: one table cell is 851 characters, and the drift guard actively rewards that
    - Candidate A3 -- Document the CLI exit-code contract (roadmap row #115, QUEUED): `dispatch` returns 3 vs 4 and the README says neither
    - Candidate B1 -- Make `proactive_loop` importable: root-package public API (roadmap row #116, QUEUED)
    - Candidate B2 -- `DebugArtifactCollector`: the 17th L2 collector (roadmap row #105, ABANDONED, explicitly re-proposable)
    - Candidate B3 -- `pla watch --json`: make the namesake proactive loop machine-consumable
    winner: B1
    ship: PUSHED 2bd44f7
  iter-106
    lenses: performance-and-throughput, narrative-and-docs
    - Candidate A1 -- Bounded worst case: sort-then-stop in the three relpath-capped body-reading collectors
    - Candidate A2 -- Push `--kind` upstream: run only the collector that can emit the requested kind
    - Candidate A3 -- Halve `working_tree`'s git spawns: one `status --porcelain --branch` instead of two commands
    - Candidate B1 -- The ACT-sandbox tool allowlist is mis-described, and the error understates MUTATION
    - Candidate B2 -- The perception vocabulary (16 collectors, 16 kinds) is documented nowhere, yet a wrong kind is now a hard exit 2
    - Candidate B3 -- The CLI reference is collapsing into mega-cells, and the drift guard rewards it
    winner: B1
    ship: PUSHED 1b4e265
  iter-105
    lenses: simplification-and-deletion, performance-and-throughput
    - Candidate A1 -- Collapse the three copies of the collector directory-skip seam
    - Candidate A2 -- Delete the magic number `15` from six test modules; derive the verb count
    - Candidate A3 -- Extract the duplicated capped file read in the text collectors
    - Candidate B1 -- Make scan cost VISIBLE: per-collector timings
    - Candidate B2 -- Deduplicate the 333 redundant file reads (share BYTES, not text)
    - Candidate B3 -- Deterministic early-exit for the relpath-capped collectors
    winner: B1
    ship: PUSHED bfbfe61
  iter-104
    lenses: integration-and-adoption, simplification-and-deletion
    - Candidate A1 -- Give the root package a public API: `__all__` re-exports + a README "Use as a library" section
    - Candidate A2 -- Publish each collector's emitted signal `kind` in `pla collectors` (+ `--kind` reverse lookup)
    - Candidate A3 -- Packaging-contract oracle: prove the installable artifact carries the `pla` entry point and the `py.typed` marker
    - Candidate B1 -- Delete the 2 divergent copies of `_SKIP_DIRS`/`_is_hidden`; one canonical definition + an AST single-definition guard
    - Candidates B2/B3 -- IN PROGRESS
    stubs: 1 of 5 candidate line(s) are write-early placeholders, not measured candidates
    winner: A2
    ship: PUSHED b79c1aa
  iter-103
    lenses: HARDENING / DX, INTEGRATION AND ADOPTION
    - H1 -- Make the `make check` demo assertions freshness-aware (they are fail-OPEN locally today)
    - H2 -- Correct the README ACT-sandbox tool enumeration + bind the prose to `_TOOL_NAMES` (roadmap row #112, QUEUED)
    - H3 -- Char-size budget guard for the per-iteration required-reading docs (roadmap row #109, QUEUED)
    - I1 -- Document + drift-guard the CLI EXIT-CODE contract (exit 3 and exit 4 exist, are load-bearing, and are documented NOWHERE)
    - I2 -- Give the package a documented top-level import surface -- today `import proactive_loop` yields only `__version__`
    - I3 -- Fix the FIRST command in the Quickstart: bare `uv sync` under a comment claiming "the locked dependency set", with a stale dep list
    winner: H1
    ship: PUSHED 9cae927
  iter-102
    lenses: NEW CAPABILITY -- iteration 102, HARDENING / DX -- iteration 102
    - A1 -- Publish each collector's emitted signal `kind` in `pla collectors` (+ `--kind` reverse lookup)
    - A2 -- `copy_file`: the 15th L1 ACT-sandbox tool (non-destructive snapshot before a mutation)
    - A3 -- Re-propose `DebugArtifactCollector` (`kind="debug_artifact"`, the 17th collector)
    - B1 -- Correct the README ACT-sandbox tool enumeration + bind it to `ToolRegistry` with a drift guard (roadmap row #112)
    - B2 -- Prune noise directories inside `NotesCollector`'s inner walk (roadmap row #108, top of backlog)
    - B3 -- Char-size budget guard for the per-iteration required-reading docs (roadmap row #109)
    winner: B2
    ship: PUSHED 407f3c0
  iter-101
    lenses: narrative-and-docs, new-capability
    - A1 (RECOMMENDED) -- Publish the 16 `kind` strings that `pla signals --kind` requires, with a source-derived drift guard
    - A2 -- Correct the README's ACT-sandbox tool enumeration: it presents a closed list of 11 while 14 ship, and the 3 missing include a MUTATING tool
    - A3 -- Keep `ROADMAP.md` under the stall budget by ARCHIVING OLD ROWS WHOLESALE (my first framing was wrong; corrected here)
    - B1 (RECOMMENDED) -- Make `--kind` a validated, self-describing vocabulary: derive the 16 kinds into one registry constant and wire it as argparse `choices=`
    - B2 -- `pla scan --min-weight W`: a relevance floor on what the synthesizer is allowed to see
    - B3 -- 17th collector: `SuppressionCollector` (kind=`suppression`) -- surface silenced checkers as latent work
    winner: B1
    ship: PUSHED 268a588
  iter-100
    lenses: performance-and-throughput, narrative-and-docs
    - A1 (STRONGLY RECOMMENDED) -- Prune noise directories inside `NotesCollector`'s inner `rglob("*.md")`
    - A3 -- `pla runs --limit N`, applied BEFORE `_run_row` (bound the per-invocation artifact walk)
    - A2 (DEMOTED after measurement) -- give `NotesCollector` the `max_read_bytes` cap the other text collectors got
    - B1 (STRONGLY RECOMMENDED) -- Close the README's undocumented-flag gap and bind every live CLI long option to the docs with a drift guard
    - B3 -- Turn the operator's docs-growth WATCH ITEM into a machine check (size budget for the per-iteration required-reading docs)
    - B2 (fold into B1, do not pick alone) -- Bind the README CLI TABLE's verb rows to the live subparser set
    winner: B1
    ship: PUSHED d3f97ec
  iter-99
    lenses: SIMPLIFICATION-AND-DELETION, performance-and-throughput
    - A1 (RECOMMENDED) -- Collapse the count-drift cascade to a single pinned expectation
    - A2 (SAFE FALLBACK) -- Delete the two duplicate `_SKIP_DIRS` / `_is_hidden` copies
    - A3 (OPERATOR WATCH ITEM) -- Compact `SPEC.md` into an index + `SPEC_ARCHIVE.md`
    - B1 (RECOMMEND) -- Pre-read byte-size cap in the whole-tree text collectors
    - B3 -- Deterministic I/O-budget guard (counting oracle, test-only)
    - B2 -- Scan-scoped walk+read dedup (single-pass workspace index)
    winner: B1
    ship: PUSHED 83fa8e0
  iter-98
    lenses: NEW-CAPABILITY, HARDENING / DX
    - A1 (RECOMMEND) -- `DebugArtifactCollector` (kind="debug_artifact")
    - A2 -- `pla signals --top N` ranked-limited view
    - A3 -- `EnvExampleCollector` (kind="env_example") -- onboarding-hygiene gap
    - B1 (RECOMMEND) -- Extend the offline-first import guard from `src/` to `tests/`
    - B2 -- License-badge integrity oracle (bind README badge <-> LICENSE file <-> pyproject)
    - B3 -- Pin the "green in CI on Python 3.12 AND 3.13" claim to the CI matrix
    winner: A1
    ship: unknown
  iter-97
    lenses: unknown
    - A1 (recommend) -- `pla config [--json]`: resolved-Settings inspector
    - A2 -- `copy_file(src, dst)` L1 ACT-sandbox tool
    - A3 -- `GitignoreCollector` (`kind="gitignore"`): new L2 perception axis
    - B1 (recommend) -- extend the offline-first import guard to the `tests/` tree
    - B2 -- whole-pipeline determinism regression guard (run-twice-identical)
    - B3 -- `make check` clean-slate hardening (no stale-artifact false pass)
    winner: A1
    ship: PUSHED dc10934
  iter-96
    lenses: unknown
    - Candidates (3, deliberately cross-layer: L1 / L2 / CLI)
    - Candidates (3, one theme from two angles + a docs gap; all cheap, no tester-cap risk)
    winner: B1
    ship: PUSHED 52242cc
  iter-95
    lenses: unknown
    - A1 (recommend) — `copy_file(src, dst)` L1 ACT-sandbox tool
    - A2 — `pla config [--json]` resolved-settings introspection verb
    - A3 — `GitignoreCollector` (`kind="gitignore"`)
    - B1 (build front-door) -- `make check`: one local target that reproduces the exact CI gate
    - B2 (distribution packaging) -- CHEAP oracle that the PEP 561 `py.typed` marker actually SHIPS
    - B3 (type oracle) -- mypy hygiene flags `warn_unused_ignores` + `warn_redundant_casts`
    winner: B1
    ship: PUSHED 19ea19b
  iter-94
    lenses: unknown
    - A1 (L2 perception -- NEW collector): `LicenseCollector` (`kind="license"`)
    - A2 (L1 action -- NEW sandbox tool): `copy_file(src, dst)`
    - A3 (CLI -- NEW query knob): `pla diff --only {added,removed,changed,unchanged}`
    - B1 (build front-door): `make check` -- one local target that reproduces the exact CI gate
    - B2 (distribution packaging): assert the PEP 561 `py.typed` marker actually SHIPS in the wheel
    - B3 (type oracle): mypy hygiene flags `warn_unused_ignores` + `warn_redundant_casts`
    winner: A1
    ship: PUSHED 07d650f
  iter-93
    lenses: unknown
    - Candidate A1 -- `pla runs --summary` (per-status count rollup over past runs)
    - Candidate A2 -- `pla diff --only CLASS` (change-class filter on the change feed)
    - Candidate A3 -- `pla explain --summary` (per-gate-decision count rollup across a slate)
    - Candidate B1 -- `make setup` uses `uv sync --locked` (local/CI reproducibility parity)
    - Candidate B2 -- `make check` aggregate gate + a DRIFT-GUARD contract test (local CI parity)
    - Candidate B3 -- tighten the mypy oracle with the no-op-if-clean hygiene flags
    winner: B1
    ship: PUSHED 3e635f8
  iter-92
    lenses: NEW-CAPABILITY, HARDENING / DX
    - Candidate A1 — L2 collector: `PythonVersionDriftCollector`
    - Candidate A2 — CLI view: `pla signals --summary`
    - Candidate A3 — L1 ACT tool: `tail_file`
    - Candidate B1 — Tighten the mypy oracle: `warn_unused_ignores` + `warn_redundant_casts`
    - Candidate B2 — `make setup` should use `uv sync --locked` (match CI's env)
    - Candidate B3 — `make check`: one command that runs the full public gate locally
    winner: A2
    ship: PUSHED 1328d37
348 scouted iterations
