---
description: "Python and test-writing traps that cost fleet workers a round trip: optional dict keys, default-arg binding, float tolerances, ReDoS timing transport, whole-repo scans in tests"
paths:
  - "gitgalaxy/**/*.py"
  - "tests/**/*.py"
---
# Python and Test Traps

* **A new optional key in a coverage/reading dict is added only when non-empty.** An always-present empty key breaks
  exact-equality and evidence-report tests (#5100).
* **A default arg binds at definition time.** `def f(path=BASELINE)` ignores a test's monkeypatch of the module
  constant; default to `None` and resolve inside the function (#5169).
* **Tolerance checks compare against the scaled bound.** `total / budget - 1 > 0.10` misjudges the exact boundary in
  floats; write `total > budget * (1 + tol)` (#5169).
* **A child stuck in a regex never flushes `multiprocessing.Queue.put`** (the feeder thread needs the GIL). Send
  batched ReDoS timings through a `Pipe` (#5171).
* **A test that builds `Orchestrator(".")` and calls `execute_pipeline` scans the whole repo** through the ecosystem
  audits. Give it a temp root (#5171).
* **`ruff format` reflows multi-line expressions even beside `# fmt: skip`.** After formatting, re-check any test that
  pins source text (#5173).
* **CodeQL `py/uninitialized-local-variable`:** a local assigned inside one `if` and read under a later separate `if` must be initialised before the first block, even when the guards are identical (#5196).
* **Never regex-scrub verdict words over a rendered report:** it mangles identifiers like `ported_unproven`; use word
  boundaries that exclude `_` (#5231).
* **A guard wrapping `socket.connect` also catches stdlib loopback plumbing** (Windows `socketpair` emulation): test
  socket guards on a Windows leg (#5253).
* **CI helper scripts the workflows call before the project is installed** (e.g. `tests/tools/db2_image_cache.py`)
  must stay stdlib-only (#5265).
* **A trailing `# comment` on a `.gitignore` pattern line becomes part of the pattern** (`git check-ignore` fails and
  `test_no_page_is_committed_and_each_is_ignored` goes red): put comments on their own line (#5287).
* **X-Ray reads only a file's first 8 KB:** splitting a family into a small new module can pull a long literal (IBM's
  channel-name charset) into that window and trip it (#5289).
* **ruff S608 flags `x + """..."""`** when the string holds SQL-like words; build it with `+=` statements (#5289).
* **`core/fact_channels/` must not import the recorder or rehydrator** (import cycle): restore selects get
  `has_table` / `has_column` injected (#5410).
* **`test_java_matrix_gate.py` needs `tests/tools` on `PYTHONPATH`** when run alone (#5382). Raising the Python
  floor drops the old CI matrix legs in the same PR (#5370).
* **A test under `tests/extraction/` must not import a module from `tests/tools`, `tests/cobol_mainframe` or
  `tests/equivalence`** (e.g. `family_planted_runner`): `test_sweep_plan.py::test_the_sweeps_import_no_non_input_module`
  fails. Run the pipeline inline (#9903).
* **`python -I` drops PYTHONPATH:** a privately installed pack (`pip --target` + `PYTHONPATH`) is silently ignored under it (#8938).
* **Never build JSON by string interpolation in tests when a value is a filesystem path:** use `json.dumps` (Windows
  backslashes) (#5549).
* **`read_text(errors="replace")` on a corpus file in a test fails `tests/test_source_reads.py`:** use
  `gitgalaxy.core.source_text.read_source` (#5658). The same test flags `.decode(..., errors="replace")` in `tests/tools`:
  use `gitgalaxy.core.source_text.decode_bytes` (#6521).
* **`read_source` returns a `SourceText`, not a `str`:** pass `.text`. `str()` of it is a repr, so a measurement script
  silently reads 0 hits (#9985).
* **COBOL / JCL text past column 72 is cut silently** (test input, inline or generated): one statement per line, continue a
  long `COND`. It shows as `expecting ORDER` from a SORT, a stale binary after a `sed` edit, or an unsubstituted-symbol
  refusal from an over-long qualifier (#5887, #7033, #10043, #10162, #10367).
* **A before/after delta over a Python corpus includes `.pyx` and `.pyi`:** they scan as python, so a `*.py` glob misses
  golden drift (#9985).
* **`dead_key_audit` flags a constant dict subscript that is read only once** (#5627). It also reads a quoted annotation
  such as `list["re.Match[str]"]` as a key read: write it unquoted (#10100).
* **`tree_sitter_accuracy_audit.py` takes `--lang <name>`, not `--language`** (#5503).
* **C evaluation order:** `memcpy(b, f(&n), n)` reads `n` before `f` runs; take the pointer into a local first (ASan
  catches it) (#5887).
* **Test a JCL IF operator through the parser (`evaluate_if`), not the `_IF_OPS` table:** the table lists `!=` but the
  tokenizer refuses it (#10043).
* **Count maps summed by key are a `Counter`, not `{}`** (a bare dict crashed `--oracle` without tree_sitter, #5533).
* **A bare `(?m)` inside a joined alternation breaks the scan:** use `(?m:...)`. An uppercase `<< CONST` shift reads as a
  heredoc and swallows the file (#5695).
* **`_RET` keyword guard against `class` also blocks `Class<Actor>` return types:** use `class(?![ \t]*<)` (#5535).
* **`ctags --output-format=json --fields=+K` dedupes same-name+pattern tags** (860 vs 939 on doom.go): add `n` when
  counting definitions (#5459).
* **Mode A slicing cuts a unit at the LAST standalone `assembly_returns` match:** where RETURN is an early exit add the
  language to `_NON_TERMINATING_KEYWORDS_BY_LANG` (#5688).
* **`VendorDirectoryDetector.is_candidate_name` is gone:** call `is_vendored(rel_dir)` per ancestor dir (#5515, #5553).
* **Scans are keyed by engine SHA:** to re-score old scans with a new scorer, symlink `<work>/scans/<HEAD sha>` to the
  old scan dir (valid only when `gitgalaxy/` has no diff) (#5617).
* **`tests/fixtures/evidence_report/*` snapshots lag the live translator:** read current holes with `generated_branch.py
  show` (#5775).
* **Long suites:** the shared venv has no pytest-xdist (`-n4` exits 4). All of `tests/tools/` takes about 22 minutes, a
  serial full suite about as long, and `pr_gates --fast` after a `galaxyscope.py` change about 24: use
  `tests/tools/box/bg-job.sh` with a timeout of at least 3600000 ms (#5960, #10084, #10595, #10732).
* **Name the test files; don't select them with `grep -rl <common word> tests`** (`shield` matched a large part of the
  suite and ran past 10 minutes, #10082).
* **`git archive` honors `working-tree-encoding`:** use `git show rev:path` for raw committed bytes (#6126). Aperture silently
  drops files under a `Build/` directory (#6126).
* **Put options such as `--max-files-per-commit` before the subcommand:** a positional repo list swallows later flags (#6190).
  Don't use `Closes #N` as a fix label (#6190).
* **The Java crucible leg prints null event values:** a key is present with a null value, so assert `e.get("length") is None`, not `"length" not in e` (#6348).
* **A parametrize value whose repr lands in the test id** (raw bytes) must be deterministic across processes, or xdist
  aborts collection: give lazily-built payloads explicit `ids=` (#6257).
* **A freshness test for a generated list scans tracked files** (`git ls-files`), not whatever is on disk (#6306).
* **A bare `cat > file` (no heredoc) hangs Bash on stdin (write scratch scripts with the Write tool) or truncates the file to empty:** check `wc -c` before `-F body=@file`, or the PR body
  lands empty (#6323).
* **A fixture whose bytes a test compares is written with `write_bytes`:** `write_text` writes CRLF on Windows, so an
  `== b"...\n"` assert passes on every PR and turns main red (#10000).
* **The Windows matrix leg reds new tools and tests:** report paths with `.as_posix()`, sort every directory listing, do
  not rely on `SIGALRM` (absent), and let a socket guard accept each loopback connection (#10733, #10962).
* **A test that shells out to a platform tool (rsync, sed, find, cp, chmod) carries a platform guard** (`skipif` on `sys.platform`, or `shutil.which`), and a fixture never relies on two names differing only by case: PRs run Linux only, so an unguarded one turns main red on macOS / Windows, and the PR is selected for the implied matrix. Rule: `docs/agents/full-suite-matrix.md`, "Implied matrix" (#8425).

## CI and workflow traps
* **Never put a multi-line string inside `${{ }}`** (YAML folds newlines): use two `if:`-gated steps or a block scalar (#5612).
* **Two concurrent `doom_rosetta_check` runs need separate `--work` dirs** (#5960). After an engine macro change it shows many engine-only edges until `callgraph_oracle.macro_body_callees` applies the same rule: fix the oracle, don't bless (#8377).
* On a path-filtered workflow, key caches by `hashFiles` of the inputs, not the sha: the sha only has an entry for
  commits that triggered the workflow (#5184).
* A step that runs `git diff origin/main...HEAD` needs `fetch-depth: 0`; the shallow default has no merge base, so a
  planner silently falls back to "full" (#5191).
* A rerun that "passes on the same SHA" may be main moving under a stale PR: check the failed test against main's
  recent commits before calling it a flake (#5184).
* A cics-crucible `case.json` can list a `sources.copy` directory that is not on disk (git carries no empty dir):
  guard `iterdir()` on case dirs (#5192).
* When two PRs change the same wait/timeout bound, grep for mirrored planner constants (`det_sweep_plan.DB2_WAIT_S`)
  and update both (#6508).
* **A step that `cd`s into a checkout and pushes needs THAT checkout's `persist-credentials: true`:** a token on a sibling checkout is not used (#6556).
* **Shepherd GraphQL reads:** `timelineItems.totalCount` counts every item type (use `filteredCount` to detect truncation of a filtered connection); `mergeStateStatus` is often `UNKNOWN` (re-read over REST and keep the record only if the head sha matches) (#6539).
* **`test_shepherd_gh.py`:** a test running `sg.main(['reconcile'])` with the real `gh_api` must monkeypatch `ci_digest.main_tip` and `sg._graphql_prs`, or it shells out to `gh` (#6546).
* **A "does not hang" spawn test starts its timeout after the child signals readiness,** not at `p.start()` (#6585).
* **`pr_gates --fast` lint misses `ruff format` drift in tests:** run the pinned `bin/ruff format --check` on your changed test files (#6614).
* **A job-level `if: ... && success()` is false when any ancestor in `needs` was skipped:** use `!cancelled() && needs.<job>.result == 'success'` (#6629).
* **`gh run view --json jobs` has no per-job `createdAt`,** so per-job queue wait can't be read from it (#6633).
* **`ci_digest.PARTS` matches only the expanded job name** (`full-suite part N/M`): a matrix job cancelled before expansion keeps the raw `${{ matrix.group }}` name and triages `real`, so `ci-gate` fails with no test run. After a drop-to-draft cancels a head's runs, read the part jobs' conclusions before hunting a code failure (#7164, #7326).
* **Test stubs that replace a translator method** (`_OverCics`, `no_dto` in `test_det_translate.py`) break on a new keyword arg: grep `dto_for =` / `def no_dto` when its signature changes (#7009).
* **A translator change that makes the det port record new events must run `proof_sweep.py --det-only --cases ...` on every case using that verb, and the harness must compare them in the same PR:** a case PR proven on a base without the change goes NOT PROVEN in the nightly sweep and turns Evidence Refresh red (#7569 / #7585 / #7590, #7592).
* **Never edit `tests/equivalence/det_sweep_durations.json`** (#8422): the nightly owns it and a case with no entry weighs the median in `proof_sweep.py --shard`; no test or gate fails on it, and an added line conflicts with sibling PRs.
* **`cmd | tee file || rc=$?` reads tee's exit code, not cmd's,** in a workflow step without `shell: bash` (GitHub's default
  shell has no pipefail). The nightly suite budget passed at +609% that way; `test_workflow_pipes.py` rejects it.

## Tools, gates and engine traps

* **C test and harness code declares every function it calls:** CI's GCC 14 rejects an implicit declaration that the box's
  older GCC only warns about. Compile with `-Werror=implicit-function-declaration` (#12417).
* **A new `det_mutation.py` subparser with no `if args.cmd == ...` branch falls through to `check` and exits 0:** test a
  new subcommand through `main()` (#12462).
* **Tests and `tests/tools` text are read by gates.** A literal `.md` glob or `docs/` path (docstrings too) makes
  `change_classifier` list the file as a doc reader: build it from parts, then `change_classifier.py --write`
  (#6891, #6984, #7684). Naming a test file in a module the ground-truth tests reach fails
  `test_ground_truth_plan.py` (#9979). `test_source_reads` rejects `errors="ignore"` and `"replace"` (box scripts too:
  use `backslashreplace`; corpus files: `source_text.read_source(path).text`) (#7077, #8457). doc-refs wants a script's
  full repo path.
* **`call_graph_accuracy.py --regenerate --ledger` rewrites other languages' baseline rows** and reorders examples:
  scope both files to your language before committing (#6550).
  A local run from the selfscan venv also changed unrelated languages and dropped Zig: read the diff before committing
  it (#12577).
* **An oracle can lag or mislead.** A new engine resolution rule can drop `import_graph_accuracy` precision until the
  oracle models it: extend it in the same PR (#8722). Oracle and engine can agree only by accident of include
  visibility: measure engine-only rows before changing either (#6895).
* **clang tools run with the selfscan venv python** (system python has no `clang`); count fatal-error files apart, never
  drop them from a comparison (#6766).
* **Engine:** Mode B takes the first `{` from the match start as a cpp body, so a `func_start` head that can contain `{`
  needs a detector fix too (#6754); restrict tree-sitter `declaration` macro-fusion to all-caps names (vexing parse)
  (#6808). `prism.split_streams` keeps string literals in `code_stream` for standard_block languages (#8650). A family
  with no line comment must keep an empty `s_line` out of shared `startswith` checks (#9419). A regex continuation
  alternative cannot see line context: test union exclusions with 3+ members (#9717). An import-time side effect goes in
  the module that needs it, not after `galaxyscope.py`'s E402 import block (#8628). A bare JCL DD operand (DUMMY, `*`,
  DATA) comes out of `job_flow._split` as `(None, value)` (#8563). Gate an extension that is also on the denied list on a
  content sniff (#8416).
* **SecurityLens:** a second pass over armored long lines covers `HIDDEN_TEXT_SIGNATURES` (raw_only) as well as
  `THREAT_SIGNATURES`; probe with a full scan, since the aperture may exclude the file first (#10017, #10031).
* **A module-scoped scan shared by a parametrized grid is billed to the first case:** bound each scan (#9988).
* **Environment gaps.** `feature_inventory.py` without `jsonschema` raises a bare ValueError (`pip install --target`
  scratch) (#8569). Some `tests/security_auditing` files need `yaml`, which the sfs-venv lacks (#10017). A corpus with
  `.git` but no commit does not skip its excerpt test: point `GITGALAXY_MAINFRAME_CORPORA` at scratch (#8464).
  `mainframe_corpus.py fetch` stopping on `Repository not found` means the upstream repo is gone (ibm/example-health-apis);
  repoint the pin, setup is fine (#8416, #9134).
* **Generators.** `fidelity_table.py` writes no trailing comma after `"signals"`: add it or `ruff format` fails (#6738).
  `crucible_pins.py bump estate` does not mention `levels.json`, and the levels-members test skips without a clone at the
  new tag: run it with `ESTATE_CRUCIBLE_PATH` on one (#9980). Writing `\uXXXX` through a heredoc can leave raw invisible
  characters (ruff RUF001): rewrite with Python (#8207).
  The pages under `docs/keyword_depth/` (not `plan.md`) are git-ignored and published by main (#12802); to read them locally run
  `python tests/tools/keyword_depth.py ledger render`. `keyword_depth_ledger.py` run directly does nothing (#12682).
  `site/tools/docs_languages.py` takes no arguments, so even `--help` rewrites `site/docs/languages.json` (#12682).
* **A strict test for a rule a sibling PR adds fails until that PR merges:** check `merged_at` (#8650).
* **WebFetch cannot read large ibm.com/docs JCL topic pages:** ask for a local excerpt instead of retrying.

## GitHub Actions lookups

* `actions/runs` rows mostly have empty `pull_requests`: resolve with `pulls?head=squid-protocol:<branch>` (#6984).
* `gh` cannot download an `actions/cache` entry: a workflow to be inspected must also upload an artifact (#7029).
## Regex, golden and cache traps

* **A signal rule that now requires a call matches a longer span** and can break `tests/extraction/languages/test_rule_overlap*_8010.py`
  when another signal counts the bare name: use a lookahead `(?=[ \t]*\()`, and run those two files after any rule change
  (#12440).
* **Erlang is `invocation_model: positional`, so it has no orphan census:** an export-list rule there changes `is_public`
  only (#12457).
* **Regex-module traps (2026-12).** A `gitgalaxy/core` module that imports `language_standards` cannot be imported at
  module level by a `languages/<lang>.py` file (cycle): wrap the call in a function (#10129). A per-name regex built
  with `ID_CONTINUE` fails two `test_wrapper_extractor.py` guards: compile one pattern, compare the captured name
  (#10129). Dense regex literals can fail the X-Ray entropy gate even in ASCII: build them from parts (#10187).
  `test_typescript_strict.py` pins `_dependency_capture` group numbers: append new alternatives after the existing
  ones (#10115). `assert_redos_immune` takes one payload per call, and a `.match` pattern still needs `\A` (#10195).
  `embedded_python`'s `_dependency_capture` is line-anchored (#10156). `redos_recheck.py` needs
  `npm ci --ignore-scripts --prefix ci/recheck` in a fresh worktree (#10156).
* **Golden-master JSON parts show as binary in `git diff`:** use `git diff --text` or parse them (#9717, #10214). A shared
  on-disk cache read by pytest-xdist workers needs more than a per-key lock: pruning can remove a globbed path
  before use (#10231).

## Mainframe forge, det and ladder traps (from the churn lessons inbox)
* **CodeQL `py/side-effect-in-assert`** flags `.pop()` or any mutating call inside an `assert`, and no local gate catches
  it: assign the result first, then assert (#10196).
* **A filter on `in_proc` also drops the steps `expand_flow_rows` splices in** (they keep `in_proc`): test a JCL flow rule on
  an expanded job as well as a plain one (#10175). `resolve_dataflow` groups DD rows by step+ddname, so steps sharing a
  stepname fall into one group and `len(group) > 1` is not a concatenation test: run a new rule over the burned corpora
  before and after (#10207). `BatchForge._deck` keys on `proc_step`: a job-level override of the same DD must drop the proc's
  deck or both concatenate (#10226).
* **`job_class.read_estate` merges cataloged procs that share a `PROC` label:** when expanding `EXEC X`, resolve it by the
  member name (#12556).
* **Forge-emitted Java records are parsed as text with a fixed argument count** (`equivalence_forged_job.py`, tests): add a
  chained method, never a constructor argument (#10193).
* **DLICMD's `W-Q` is `PIC 99`:** DL/I fixture calls past Q99 print Q00 onward, so number expected lines modulo 100 (#10179).
* **The Java port does not raise on `STOP RUN` with RC 16:** assert the oracle's rc and accept empty port output or an
  exception (#10367).
* **A new Java method in `DetDli.java`** must be listed under a rule's `methods` in `cobolrt_rules.json` or
  `test_the_catalogue_matches_the_runtime` fails (#10321).
* **Check a "Not done" note in `docs/language_status/register/*.md` against the code path** before building a fix (#10222).
* **`det_mutation.py run` rewrites the ledger** even when its output says a stated claim is wrong: `git checkout` the ledger
  first; the default `--sample 150` is not comparable to a ledger that judged every mutant (run 9630). `refresh` leaves
  old-generator stated entries in the survivors file: prune with `write_survivors` and renew `inputs.survivors` with
  `survivors_sha` (#10834). Run `survivor_attack.py auto-state CASE --work DIR` before hand-writing a triage file and drop
  stale survivor ids (#10777); `survivor_attack.py facts` ends with an "N need try" count that includes already-stated
  survivors, so read `attempts.json` for the ids you care about (#10433).
* **`equivalence.py run CASE` has no port:** "0/N events equal" is not a regression; judge with `det_port.py run` or
  `ladder_refresh.py` (#10633). `ladder_gaps.py` and the generated evidence report lag main: run
  `evidence_report.py --deltas --live` (~3 min, background) before planning a ladder item, since an issue checklist can be
  stale (#10464).
## Box, gate and test traps (2026-12, second batch)

* **`assert_scales_linearly`:** size the `small` input to cost 50 ms of CPU or more, and size by input bytes, not a
  structural count (indented nesting grows bytes with depth squared) (#10391, #10869).
* **`GITGALAXY_TEST_TIMES` needs an existing parent directory,** or conftest raises `FileNotFoundError` (#10486).
* **The pre-review check runs `pr_gates --fast` with `/usr/bin/python3`, a short PATH and no `JAVA_HOME`:** if it is red
  while your run is green, reproduce that way (`env -i`) before blaming your PR (#10510, #10566).
* **`python -c` puts the cwd first on the import path:** run a control against an exported copy from inside that copy
  (#10531).
* **A search across `tests/` can print blind holdout cases:** exclude `tests/planted/*_holes.py` (#10535).
* **The shepherd digest's "flake" label can be wrong:** read the assertion first (#10560).
* **`_job` in `tests/tools/test_suite_shard_plan.py` truncates walls to whole minutes** (#10555).
* **A `test_mvs38j_runner.py` socket failure never exits under plain pytest:** wrap the reproduction in `timeout` (#10688).
* **No `tests/tools/*.py` file, tests included, may name the evidence record signature key:** sign a fixture through
  `evidence.sign` (#10800).
* **A made-up `*.md` name inside a test adds a row to `tests/tools/docs_read_by_tests.txt`:** give a decoy another suffix
  (#10811).
* **The pinned ruff flags ISC004** on a one-element list holding an implicitly concatenated f-string: parenthesise the
  string (#10489).
* **A committed baseline keyed on a built regex embeds no `unicodedata` output** (the table differs by interpreter,
  #11042).

## Attribution, fault and scratch traps (2026-12-16)

* **A per-function count that disagrees with a direct run of the rule may be attribution, not the rule:** check the
  neighbouring functions' counts before changing a regex or an oracle (#11152).
* **A new `FAULT_COMMANDS` member also needs a row in `tests/cobol_mainframe/test_strengthen_loop.py`** (`_FAULT_RESP` /
  `_NAMELESS`), or its parametrized test fails (#11177).
* **A scratch script named like a stdlib module** (the `ast` or `dis` module, say) beside an import of `family_oracle_ts` fails with a
  misleading "partially initialized module" error (#11180).

## Det port, cobolrt and CICS case traps (2026-12-14)

* **Moving emitted code into the cobolrt runtime breaks tests** that pin `det/program.py` source text or list det helper
  names (`proof_reach.DET_HELPERS`): grep tests for the moved call before counting files (#10975).
* **A new `cobolrt` class or family method** needs `cobolrt_rules.json` (file and method names) and `cobolrt_api.json`
  (`public` if emitted code calls it). `cobolrt_api.py generate` without `--generated`, or from a worktree with no
  translator output, rewrites the evidence lists: splice only your entries into main's copy (#10975, #11010).
* **A new constant in a `det/copy/` stand-in (`CMQV.cpy`) stales CardDemo's feature inventory:** its literal count moves,
  and CI fails `test_feature_inventory_cli_check` and `test_assess_every_burned_estate` (4 MQ PRs, 2026-12-21 to 12-23;
  `pr_gates` runs neither). Before the first push run `feature_inventory.py --all-burned --check` via `heavy-run.sh`
  (~1 min); if stale, `--write`, check the diff is only that count, and commit the fixture. An estate it prints as
  "Skipping" was not checked: set `GITGALAXY_MAINFRAME_CORPORA`.
* **A det pass that rewrites finished Java by method** does not see statements moved into a port adapter: prove `ports`
  changes with `java_spot.py`; unit tests miss it (#10977).
* **`variants` families:** a redefining 01's `.record` is the redefined base, so look the view up in `gen.variant` by the
  01's own id; view 0 can be absent, so index by key (#10969, #11005).
* **DISPLAY of a binary item in a REDEFINES view keeps byte storage:** MOVE it elsewhere if a test needs a lifted `long`
  (#11005). `Cobol.decoded` rewrites a signed zoned item's sign byte: decode `Storage.of(field.raw())` to keep it (#11013).
* **Probing the translator:** `GITGALAXY_EQUIV_CACHE=off`, or cached translations hide debug output (#10969). After
  changing what it calls, check `det_dispatch_reasons.py` still prints (it patches `det/program`, #11010).
* **A refusal test for a jump analysis puts the jump on a reachable path:** dead code is accepted (#10973).
* **`shared_domain.py`:** a date triple's group can hold FILLER, so `.get` each field's part, never by index (#11008).
* **CICS cases:** no terminal is `"termid": ""` (`terminal` is the text typed, #10982). LINK resolves the load-module
  name, not PROGRAM-ID: build and count coverage under it (#11004). A failed XCTL reaches HANDLE ABEND through
  `task.abendOnCondition`; use its returned label (#10988). A hand-written target's "not given" scalar fills the item's
  width, not the map field's (#10988).
* **A borrowed `copy_dirs` copybook from another corpus is invisible to the engine's layout scan** (#11004).
* **Batch datasets resolve by DD name and VSAM from repositories:** a relocation control needs a forged job case on a
  sequential dataset (#11039). `proof_sweep.py --work DIR` writes det cases under `DIR/det/` (#10994).
* **A test writing a file name like `XRepository.java`** adds a `docs_read_by_tests.txt` row
  (`change_classifier.py --write`, #10971). A key that exists only in a JSON file trips `dead_key_audit` on one
  subscript: pass the record as `**kwargs` to a typed function (#10983).

## Survivor-attack and string-mask traps (2026-12-17)

* **`survivor_attack.py try` refuses an input whose name is already in the case:** once an attack's scenario is committed,
  rename the attack input (#10872).
* **The literal-shield pin set is six files:** a new masked language also needs an entry in `OTHER_DOC_FORM` or
  `READ_STRING` of `test_string_mask_doc_9640.py` (#11290).
* **A language whose quoted values hold code (html inline handlers)** needs `READS_STRINGS_RULES` entries plus
  `_NEEDS_ENTRY` rows in `tests/test_string_mask_default.py`; `pr_gates --fast` `affected` catches it (#11290).
* **A new comment-family rule in a language without the literal shield** must be listed in `UNMASKED_GAPS` of the
  `tests/test_string_mask_*_9640.py` files that define it: run `pytest tests/test_string_mask*` before the push (#12682).

## Test, detector and regex traps (inbox, 2026-12-27)

* **A `module_level_unit: True` flag does nothing on a slicer path that never reads it:** the keyword (Mode D) path, Ruby's,
  needs the dispatcher to call `_module_level_unit` (#12624).
* **A new module-level unit changes older per-language tests that list every unit:** run every `tests/**/*<lang>*` file,
  not only the gate's affected set (#12624).
* **A header captured per file is dropped when the file has several** (PHP namespace blocks) (#11714).
* **After any language rule change run `tests/decoys/test_decoy_<lang>*.py`:** targeted tests miss pinned decoy
  expectations (#11721).
* **A shared-domain glossary entry is keyed by COBOL path,** and a nested group's path is both its class's and its
  field's: file the class apart, or the last write wins (#11727).
* **`java_cleanup.py brief` keeps the glossary already in `--work`:** use a fresh directory to check what a plan change
  does to names (#11724).
* **A before/after tool comparison imports the module under test first and prints its `__file__`:** `mainframe_corpus`
  puts the worktree root at `sys.path[0]` (#11734).
* **A strict test can pin a bare expression (`err == nil`) as a negative while real code uses it as a guard:** a rule
  bound to the condition context satisfies both (#11821).
* **Appending to a list after a `parametrize` read it breaks collection** (ids are computed once): use a separate list
  (#11829).
* **`test_calls_out_receiver_types.py` and `test_python_module_level_unit.py` pin the whole `calls_out_receiver_types`
  dict:** a new key kind breaks them, and only the `affected` gate shows it (#11853).
* **The detector's per-unit passes see no file-level declarations:** a rule needing them takes a lookup built from the
  whole file (the golden `fan_in` diff catches it). `_module_text` blanks a line-leading `class Name` header before the
  per-language module pass, so a type-body pass accepts `class` with no name (#11856, #12009).
  A module-level text filter that relies on brace scope must not read that satellite-blanked output (a function the
  slicer cut short leaves its body at file scope): check it on real corpus files, not only fixtures (#12737).
* **Narrowing a signal rule can leave a file with zero signals, and the Zero-Density Threshold then drops it** from the
  scan; the language-crucible golden did not show it, doom-rosetta did. Check for newly excluded files (#11873).
* **A module-level call unit is mostly blank space:** time the language's `_calls_out_rewrite` on it, or a file hits the
  60 s fuse only on CI (`exclusion added` in doom-rosetta) (#11886).
* **Before adding a token to a keyword rule, grep the language file for the rule that owns it** (PHP `unset` is
  `cleanup`'s). PHP's identifier class includes non-ASCII bytes and overlaps `\s` on a no-break space: a name before
  `\s*` needs a no-backtrack lookahead (#11965).
* **A cast rule that consumes its operand's first character hides a conversion call there:** make the operand alternative
  zero-width (#11808).
* **A per-line keyword-rule arm anchored with `^` needs `(?m:^)` when the rule has no `re.M`:** a single-statement test
  hides the miss (#12268).
* **`test_leading_boundary_all_languages_4108.py` reads every `\b(` as a leading alternation group,** lookaheads included:
  in `\b(?!a|\.b)` or `\b(?!\w|:)` the later branch is flagged as an alternative that can never match, and an unescaped
  `(` in a character class can make the group swallow what follows it. Drop the `\b` (`(?!\w|:)`) or split the
  lookaheads (`(?!a)(?!\.b)`); escape the `(` (#12412, #12441).
* **`redos_recheck.py` fails on Python 3.11.2,** which has no `tarfile` `extractall(filter=)`: run it with 3.11.4 or
  later (#12449).
* **Blanking a name in text that is later scanned for calls can glue the word before it to the `(`:** leave a `;` in its
  place. Only the golden unreferenced count showed it (#12449).
* **A family rule that matches the raw text can still score 0 in the engine:** check one function with a scan, not only
  the regex (#12268).
* **A line-anchored regex over Python statements also matches argument lines inside an open bracket:** check a golden edge
  diff target by target, since a count change can hide a re-pointed edge (#11911).
* **`redos_recheck`** flags `[^x]*\.ext` shapes even under `fullmatch` (use string methods); reports `unknown: timeout`
  for overlapping whitespace runs beside large identifier classes (one whitespace run per place) and large Unicode classes
  (substitute ASCII and check the arms apart); only WARNs on an unbounded `\[[^\]\n]+\]` chain (bound it and add an
  `assert_scales_linearly` test); and judges the whole changed pattern, so an old quadratic scan can fail your change
  (#11793, #11886, #12150, #12160, #12163).
* **`assert_redos_immune` needs `finditer`:** pass an adapter such as `RewriteProbe`
  (`tests/extraction/_extraction_harness.py`), not `.search` (#12113).
* **A new `_scope_filters` entry breaks oracle tests that call `rules[...].search` directly** (only the detector applies
  the filter): make them read the engine's count (#12678).
* **A `func_start` alternative letting a macro call on its own line be the return type requires the typed definition and its
  body to follow:** the catalog grid and extraction tests miss the slip, `doom_rosetta_check.py` catches it (#12163).
* **Editing the first line of a `re.compile` rule with `$` under `re.M` re-raises CodeQL `py/regex/unmatchable-dollar`**
  (false positive): write `(?m:$)` (#12160).
* **CodeQL flags `^` (under `re.M`) inside a joined regex rule as an unmatchable caret:** write `(?<![^\n])`, which matches
  the same without the warning (#12347).
* **When a language's other parser cells are stale on main, don't `--update-baseline` the whole language:** add only your
  keys (#12160).
* **The `tests/extraction/` import ban above includes `test_sweep_plan`'s input check:** no `tests/tools` import there
  (#12012).
* **A comment in a `tests/cobol_mainframe` file naming a `tests/tools` module puts it, and what it names, in the
  ground-truth reach** (#11990).
* **`pytest tests/planted/` prints holdout snippets in failure tracebacks:** run it with `--tb=no` (#11863).
* **`fidelity_table.py` writes the committed table by default** (`--check` only reads): restore the file after a look-only
  run (#12140).
* **`test_committed_fidelity_table_is_fresh_against_the_corpus` fails when keyword-rosetta main is ahead of the table's
  `corpus_sha`:** check at that commit before reading it as your drift (#12115).
  It also fails on pristine main once keyword-rosetta main has moved past the committed table: run
  `fidelity_table.py --check --corpus <dir>` on a `git archive` export of `origin/main` first (#12715, #12734).
* **Tree-sitter grammar gaps in parser cells:** nim ends some routines at the doc comment (per-function count 0: drop them
  from the match); `tree-sitter-language-pack` 1.21.0 cannot parse a PowerShell `-Option A, B` (write `A,B`; 1.24.0 can)
  (#12088). Solidity splits an assembly `let a, b := g()` into a `yul_variable_declaration` (`let a,`) and a
  `yul_assignment` (`b := g()`): a parser oracle skips the second (#12251).
* **`det_mutation.py fetch` leaves ignored runs that change the evidence levels and `evidence_report.py --deltas`,** so
  `test_evidence_report.py` (e.g. `test_deltas_are_advisory_and_name_the_level_changes`) fails locally (#12467): move `tests/equivalence/det_mutation/` and
  `det_mutation_auto/` aside before `pr_gates --fast`, never the committed `det_mutation_survivors/` (#12389).
* **Don't read `.flags` while sweeping `LANGUAGE_DEFINITIONS` in a test or tool:** it compiles the `LazyPattern` (about
  3 s of CPU over all rules). Send `.pattern` and `_flags` to the process that needs the regex (#12517).
- After adding a field to a `det/copy` copybook, run `tests/tools/feature_inventory.py --all-burned --check`: it counts
  copybook fields per program, and `pr_gates --fast` / `--ratchets` do not flag the stale fixture (#11740).
- redos-recheck can fail on CI with `2nd degree polynomial (fuzz)` for a changed pattern whose predecessor gets the same
  verdict locally. A rerun passed once; the cause is not confirmed (#11886).
- An A/B scan against an exported `origin/main` tree must run from inside that tree: `python -m` puts the current
  directory ahead of `PYTHONPATH`, so from your worktree both scans run the branch and the diff is falsely empty (#12468).
- A new directory or harness module under `tests/equivalence/` that the det sweep never reads goes in
  `tests/tools/det_sweep_plan.py`'s ignore lists, with the reachability test in `tests/tools/test_det_sweep_plan.py`
  covering it (#12625).
- Two branches that each add the same module-level name can merge with no git conflict, and the later binding silently
  wins: rerun mypy after merging main (#12871).
