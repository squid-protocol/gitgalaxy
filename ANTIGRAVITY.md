# ANTIGRAVITY.md

This file provides guidance to Antigravity when working with code in the GitGalaxy repository. It outlines Antigravity-specific tool usage and workflow rules.

**⚠️ CRITICAL:** While this file exists, **`CLAUDE.md` is the primary, continuously updated source of truth** for the repository's architecture, CI procedures, and testing philosophy. Read `CLAUDE.md` first for deep project context before relying solely on summarized assumptions.

## 1. What this is (The Pipeline)

GitGalaxy (the "blAST engine") is an AST-free, LLM-free static analysis engine. It ingests a repository, extracts Structural Signatures via bounded regexes, and builds a mathematical knowledge graph.
Data flows through `gitgalaxy/core/` in this pipeline:
1. **`aperture.py`** — Pre-read file filter (rejects binaries and huge files before reading).
2. **`guidestar_lens.py`** — Parses manifests (e.g. package.json) for intent lock baseline.
3. **`prism.py`** — Splits raw source into executable payload vs. comment/doc surface.
4. **`detector.py`** — Structural extractor (applies regex rules to count signatures).
5. **`network_risk_sensor.py`** — Builds dependency DAG and runs PageRank for blast-radius scoring.
6. **`spatial_mapper.py`** — Projects DAG into 3D coordinates.
7. **`state_rehydrator.py`** — Incremental-scan cache.

## 2. CI & Baseline Audits

- **Baseline-Gated Lint/Typing:** ruff, mypy, and dead-key audits are regression-gated using checked-in baselines.
- **Workflow:** **Never** run the individual `--ci` scripts and diff by eye. Instead, use:
  ```bash
  python tests/tools/audit_check.py --regenerate
  ```
  This command bundles format checking, auto-detects line-shifts, and regenerates baselines only when genuinely required.

## 3. The Language Crucible & Golden Master Differential Scans

Any PR touching parsing logic (`detector.py`, `prism.py`, etc.) is checked against the **Language Crucible** (a separate repo of hostile code structures) to guard against regex regressions.
- GitGalaxy pins the crucible corpus and runs differential scans against `tests/golden_master_audit/` and `tests/golden_master_zero_dep_audit/`.
- **CRITICAL:** **Never hand-edit these fixtures.** If output intentionally changes, update them.
- **The only way to regenerate them** (from the worktree root, with no `PYTHONPATH` set):
  ```bash
  tests/tools/box/golden-lock.sh python tests/tools/crucible_check.py --update --yes   # bless both legs (full + zero-dependency), under the golden lock
  python tests/tools/crucible_check.py                  # verify both legs pass
  python tests/tools/scope_check.py --expect cobol      # prove the diff is scoped (use your language(s))
  ```
  `crucible_check.py` builds one venv per leg inside this worktree (`.crucible_venvs/`) with a Python matching CI's pin, and checks the corpus pin. **Never** run `tests/tools/update_golden_master.py` directly, **never** use the repo `.venv` or a venv you built by hand: each of these scans the wrong code or the wrong Python and produces huge unrelated diffs.
- **The corpus:** a `language-crucible` checkout on the tag in `tests/crucible_pins.toml` (`python tests/tools/crucible_pins.py check`), as a sibling `../language-crucible` of your worktree. Its path must not contain `tmp`, `temp` or `cache` anywhere.
- **Stop signs. If you see any of these, STOP: don't push, and report to the user.**
  - `scope_check.py` reports changes in a language your fix doesn't touch.
  - The golden diff touches far more files than your change explains (e.g. hundreds of files, or Python/JS files for a COBOL fix).
  - `crucible_check.py` warns about the corpus pin or an unsafe corpus path.
- **If a required command is blocked or denied** (e.g. "command permission auto-denied" in headless mode): **stop and ask the user to run it or allow it.** Do not substitute another command or a hand-built recipe.
- **Footgun Warning:** reusing a venv across worktrees makes the editable install (`pip install -e .`) point to the wrong checkout, producing false positives. `crucible_check.py` exists to prevent this.

### Generated files: regenerate, never hand-edit

These files are written by tools, and CI fails when they differ from a fresh regeneration. Don't hand-edit them, and don't add anything to them (including frontmatter or SEO metadata). If one is stale, run its generator:

| File(s) | Regenerate with |
|---|---|
| `tests/golden_master_audit/`, `tests/golden_master_zero_dep_audit/` | `tests/tools/box/golden-lock.sh python tests/tools/crucible_check.py --update --yes` |
| `tests/cobol_mainframe/ground_truth_ledger.json` | `python tests/tools/ground_truth_ledger.py update` (after `python tests/tools/mainframe_corpus.py fetch`) |
| `docs/language_status/evidence/*.md` | not committed (#4825): published to the `generated` branch by evidence-pages.yml |
| `docs/language_status/cics_field_testing.md`, `gitgalaxy/standards/fact_channel_confidence.json` | `python tests/tools/field_testing.py report --write` |
| `docs/language_status/fresh_estate_trials.md` / `.svg` | `python tests/tools/trial.py report --write` |
| ruff / mypy / dead-key baselines | `python tests/tools/audit_check.py --regenerate` |

A merge conflict in any of these is resolved by taking `main`'s version and regenerating, never by hand-merging.

## 4. Testing Conventions

- There are no `__init__.py` files in `tests/`. 
- **Rule:** Never use dotted imports for test sibling modules (e.g., `tests.x.y.some_module`). Instead, append the sibling's directory to `sys.path` and import the top-level module.
- **Verification:** To reproduce the CI environment locally, run `pytest <file>` directly from an unrelated working directory instead of `python -m pytest <file>` to ensure imports don't accidentally resolve via CWD prepending.

## 5. Working Token Efficiently

As Antigravity, adhere to these practices to manage context and tokens efficiently:
- **Subagent Tiering:** Use `invoke_subagent` for targeted tasks.
  - Default to `inherit` unless asked otherwise, or use `flash` / `flash_lite` for simple, read-heavy, or repetitive lookups (like triage and CI checking).
  - Use `pro` strictly for high-complexity architecture design or deep multi-step planning.
- **No Polling:** Never poll subagents or background tasks. Stop calling tools and let the system wake you up reactively.
- **Transcript Utilization:** Instead of cluttering your context with long command outputs or past agent logs, search your `transcript.jsonl` using efficient `grep` shell commands to recall past steps.
- **Precision Tooling:** Prefer specific API tools (`view_file`, `grep_search`, `list_dir`) over arbitrary bash commands (`cat`, `grep`, `ls`) to avoid unnecessarily large outputs and context bloat.

## 6. Leveraging Self-Scan Telemetry for Intelligent Changes

GitGalaxy scans itself and outputs intelligence to `docs/gitgalaxy_architecture_brief.md` (published to the `generated` branch, not in your checkout: `python tests/tools/generated_branch.py show docs/gitgalaxy_architecture_brief.md`) and `docs/self_scan/gitgalaxy_master.db`. Before making architectural changes or deep refactors, consume this data token-efficiently:

- **The Architecture Brief (`docs/gitgalaxy_architecture_brief.md`):** Use this to identify structural pillars, I/O latency bottlenecks, and heavy impact functions.
  - E.g., `gitgalaxy/galaxyscope.py` and `gitgalaxy/standards/language_standards/` are highly coupled orchestrators. Modifying them carries a huge blast radius. 
- **The SQLite Database (`docs/self_scan/gitgalaxy_master.db`):** Instead of reading an entire heavy file to figure out dependencies or function bounds, run targeted SQL queries.
  - *Example:* Find complexity and out-bound calls before touching a function: 
    ```bash
    sqlite3 docs/self_scan/gitgalaxy_master.db "SELECT complexity, calls_out_to FROM function_data WHERE func_name = 'execute_pipeline';"
    ```
  - *Example:* Check a file's structural surface before adding features (e.g. `risk_cognitive_load`, `risk_state_flux`):
    ```bash
    sqlite3 docs/self_scan/gitgalaxy_master.db "SELECT risk_cognitive_load, risk_state_flux FROM file_data WHERE file_path LIKE '%galaxyscope.py%';"
    ```
- Use this telemetry to act defensively when modifying high-risk or structurally massive code, maintaining the codebase's integrity without needlessly reading massive chunks of code into context.
- **Freshness:** unlike the architecture brief (published to the `generated` branch daily, #4963/#5469), the self-scan DB is gitignored on purpose -- it's a cheap-to-regenerate (~6-8s), disposable index, not history. It may be missing or stale in your checkout.
  - Fastest path in an active session: `python tests/tools/self_scan.py` regenerates it in place.
  - If you'd rather not run a local scan, the `gitgalaxy.yml` workflow's "Full Report" job now publishes a fresh copy as a `gitgalaxy-self-scan-db` build artifact daily (05:17 UTC schedule, or a manual dispatch) -- pull the latest one from that workflow's most recent run instead.

## 7. Tri-Comparison Chart & Ledger (GitGalaxy vs. tree-sitter vs. ctags)

Full protocol lives in `docs/self_scan/tri_comparison_README.md` -- **read it before touching**
`docs/self_scan/tri_comparison_chart.svg`, `tri_comparison_ledger.json`, or
`tri_comparison_points_of_interest.md`. It's the canonical regen doc for both agents (Claude reads
it via `CLAUDE.md`); this section exists because skipping it caused a real incident (PR #2111,
2026-08-22): a regen ran with no genuine `universal-ctags` binary on PATH, and every language
silently degraded to a 2-tool (GitGalaxy + tree-sitter) comparison instead of erroring -- reverting
cobol's already-validated full-precision badge, degrading fortran's, and dropping ctags data across
every ctags-covered language in the chart, with no error message at all.

- **Confirm ctags before you regenerate, every time:** `ctags --version` MUST print
  "Universal Ctags", not error and not print an Arduino banner. Ubuntu's `arduino-ctags` package
  installs a binary under the same name and lacks most kinds this system needs -- a silently
  degraded regen still runs and still writes a file, so a clean exit code proves nothing here.
  If there's no root/sudo available, build a local one without it:
  ```bash
  mkdir -p /tmp/gitgalaxy-scratch/ctags-local && cd /tmp/gitgalaxy-scratch/ctags-local
  apt-get download universal-ctags && dpkg -x universal-ctags*.deb extracted/
  mkdir -p bin && ln -sf "$PWD/extracted/usr/bin/ctags-universal" bin/ctags
  export PATH="/tmp/gitgalaxy-scratch/ctags-local/bin:$PATH"
  ```
- **Always regenerate with `--all --write`, never a partial `--languages` list with `--write`** --
  a partial write overwrites the WHOLE file with only those languages, silently deleting every
  other language's row.
  ```bash
  python tests/tools/tri_comparison_chart.py --all --write
  python tests/tools/tri_comparison_report.py --write   # regen the points-of-interest doc too
  ```
- **Never hand-edit `tri_comparison_ledger.json`'s `status`/`verdict`/`still_reproduces`.** Those
  are set by a human (or an agent standing in for one) reading real source per
  `docs/self_scan/how_to_investigate_a_discrepancy.md`, then left alone by every later regen.
  `still_reproduces` in particular is recomputed from a live gather, not something to hand-set to
  `false` just because part of a shape's root cause got fixed in the same PR -- a shape can have a
  permanent, structural cause (e.g. ctags mistagging COBOL scope terminators as paragraphs) that
  keeps reproducing even after a real GitGalaxy bug contributing to the same shape is fixed. This is
  exactly the second, smaller bug PR #2111 introduced alongside the missing-ctags one.
- After regenerating, diff the languages you actually touched and confirm ctags/tree-sitter bars
  and badges are still present, not just that the file changed -- a plausible-looking diff is not
  the same as a correct one when the failure mode is silent by design.

## 8. Extraction Hardening & Adversarial Testing

When tasked with "hardening extraction coverage" or similar testing epics, avoid **Self-Consistency Bias** (writing tests that merely pass against the *current implementation* instead of the *actual ground truth*). Do not cement implementation flaws by writing invalid tests just because the current regex fails. 

To ensure rigorous, adversarial testing, structure your work into a strict **5-stage agent pipeline**:

1. **The Linguist (Research Subagent)**: Spawn a `research` subagent to independently research the language's syntax variations, historical changes, and edge cases from official documentation. Define what syntax is "valid" from ground truth first.
2. **The Red Teamer (Testing Subagent)**: Spawn a secondary subagent to generate adversarial, "deviously evil" `pytest` cases based on the Linguist's research. Keep this agent isolated from the current implementation so they try to break the rules, not validate them.
3. **The Engineer (Implementation Subagent)**: Spawn a third subagent (or run this stage yourself) to iteratively modify regexes in `gitgalaxy/standards/language_standards/languages/<lang>.py` until the Red Teamer's test suite passes. Keep this trial-and-error out of the main context window.
4. **The QA Auditor (Verification Subagent)**: Once tests pass, have a subagent or yourself run `crucible_check.py` against the real-world corpus. Crucially, **manually verify correctness** by opening source files in `language-crucible` and checking the reported functions/methods to ensure they match real boundaries and aren't just hallucinated noise.
5. **The Manager (Primary Agent)**: Manage the pipeline, review the final sign-off, handle deterministic CI checks (`ruff`, `mypy`), regenerate golden baselines if necessary, and open the Pull Request with thorough context.

*(Tip: You can use the `/teamwork-preview` slash command to help automate and visualize complex multi-agent teams for large projects).*

## 8a. Mutation Survivors: Attack First

**Any L5, mutation survivor or `det_mutation.py state` work starts with the `survivor-attack` skill.** Read `.agents/skills/survivor-attack/SKILL.md` before writing a verdict.

- A survivor means the tests are too weak until shown otherwise. The goal is new inputs that kill it, not a label.
- `case-gap` and `harness-gap` are honest results. Never pick `equivalent` or `unreachable` to reach L5.
- "The test runner never calls it" is a `case-gap` or `harness-gap`, never `unreachable`.
- A `port-differs` result from `survivor_attack.py try` is a real finding: stop and report it.

## 8b. The Repo Constellation & Skills

- GitGalaxy is the hub of several sibling repos (language-crucible, keyword-rosetta,
  gitgalaxy-raw-output, squid-telemetry, gitgalaxy-population-analyses) and local-only
  directories (the `gitgalaxy/data/` source pool; `gitgalaxy/v6`, the primary checkout,
  whose working tree lags `origin/main`: read committed files with `git show origin/main:<path>` and
  branch worktrees off `origin/main`). **`docs/ecosystem.md` is the canonical, agent-neutral map** — read it before any
  cross-repo work (crucible pin bumps, keyword-rosetta sweeps). Note especially:
  keyword-rosetta's CI checks out gitgalaxy **main**, so a rosetta corpus PR depending on new
  engine rules stays **draft** until the engine PR merges.
- **Skills** (step-by-step workflow docs any agent can follow) live at `.agents/skills/`
  (a symlink to `.claude/skills/`) in this repo, and the same layout in keyword-rosetta
  (`rosetta-language-sweep`) and language-crucible (`expand-language-coverage`). Before
  re-deriving a workflow (extraction hardening, tri-comparison sweeps, language status docs,
  CI push checklist, release notes), check the relevant repo's skills directory first —
  `docs/ecosystem.md` has the full inventory.

## 9. Submitting Pull Requests

When working in this repository, **you MUST ALWAYS work on a side branch and submit a PR to `main`. NEVER merge or push your changes directly to `main` without a PR.** This strict workflow ensures that tests and multi-agent pipelines are run in isolation.

Before submitting a Pull Request, you must run the following deterministic tools in your belt to test out and fix your changes, acting as your local CI pipeline:
1. **PR gates:** `python tests/tools/pr_gates.py --fast` (the checks a PR's required CI runs, in minutes; the full serial
   `pytest tests/` takes ~20 min, `.claude/rules/python-test-traps.md`).
2. **Lint & Types (Ruff, Mypy):** `python tests/tools/audit_check.py` (add `--regenerate` only for a deliberate baseline
   change); format only the files you changed with `ruff format <files>`.
3. **Golden Fixtures (Crucible):** `python tests/tools/crucible_check.py` to check; `tests/tools/box/golden-lock.sh python tests/tools/crucible_check.py --update --yes` if the output
   intentionally changed due to better parsing rules.

When generating or submitting a Pull Request for this repository, it is critical to provide comprehensive context for reviewers. 
- **Descriptive PR Title:** The title must be highly descriptive and directly summarize the core outcome of the PR (e.g., instead of "Fix extraction", use "Fix #855: Harden Fortran extraction rules against pathological syntax").
- **Thorough PR Description:** Outline all technical changes, the specific reasoning behind the choices, and any edge-cases solved. 
  - For extraction hardening specifically, detail the pipeline steps used (Linguist, Red Team, etc.), but **do NOT write generic descriptions of the agents**. You must explicitly detail **WHAT they found**. (e.g., instead of "Linguist researched syntax gaps", write "Linguist found that CSS `@media` queries can be nested and contain complex `calc()` functions"). Explain any structural boundaries or tests added, and definitively explain *why* any golden masters changed.
  - **Metrics & Limitations:** You must explicitly list: (1) How many adversarial tests were created, (2) How many errors/failures were initially found by these tests, and (3) Any known regex limitations or edge-cases that remain for this language.
  - **Do not leave the PR body blank, sparse, or lame.** A poor description will cause the PR to be rejected.
- **Add relevant labels:** Ensure the PR has descriptive labels attached so it integrates correctly into the project's tracking and CI processes.
- **Cross-repo note:** If the PR participates in a cross-repo workflow (see `docs/ecosystem.md`), the body MUST name the companion PR/issue in the other repo, which side merges first and why, and what must re-run after the other side lands.

## 10. Scratch Files & Working Directory

Throwaway scripts, reproduction cases, one-off debug output, and generated test artifacts that
aren't meant to become part of the repo do **not** belong in the repo tree, not even temporarily.
Repeated ad hoc file drops like this (`scratch_func.py`, `pr_groovy_body.txt`, `pr_body.txt`, and
~130 similar files across both agents) required two full manual cleanup passes (see #1091).

- **Use `/tmp/gitgalaxy-scratch/antigravity/`** (create it if missing) for anything throwaway.
  This is outside the git repo, so nothing written there ever risks a `git add`.
- Claude Code uses its own separate directory, `/tmp/gitgalaxy-scratch/claude/` (see `CLAUDE.md`)
  — keep to your own directory so concurrent sessions from the two models don't collide when
  working the same worktree.
- If a throwaway file genuinely must live inside the repo temporarily (e.g. something that only
  works via relative pytest discovery), prefix its name `scratch_` at minimum so the root
  `.gitignore` backstop patterns catch it, and delete it before opening the PR rather than leaving
  it for a future cleanup pass.

## CI Ruff Audit
`ruff-audit.yml` is a REGRESSION gate: `python tests/ruff_audit.py --ci` fails only on findings not already in
`tests/ruff_audit_baseline.json` (keys are content-based, #3384); a baselined finding you fixed is printed as an FYI and
does not fail. Details and the `--write-baseline` rules: `CLAUDE.md` "Baseline-gated audits" and
`docs/agents/baseline-audits.md`.

## 11. Workflow Best Practices & Gotchas

To avoid common startup friction and CI failures, keep the following rules in mind:

### Git Worktrees
This repository heavily utilizes `git worktree` for active feature development (`gitgalaxy-worktrees/` beside the primary checkout). If a branch fails to checkout with a `fatal: already used by worktree` error, or if files seem "missing" from `main`, check `git worktree list` first rather than assuming the branch doesn't exist.

### CI/CD Triage & Pipeline Manager Subagent
For CI/CD triage and Dependabot management, do not try to guess the pipeline status manually. Leverage the pipeline-manager agent instructions located in `.claude/agents/pipeline-manager.md`. Use this exact subagent prompt schema when investigating failing GitHub Actions runs or stale Dependabot PRs.

### Zero-Tolerance Lossy Read Policy
GitGalaxy enforces a zero-tolerance policy against lossy reads to protect legacy source integrity, which is strictly enforced by `tests/test_source_reads.py`. Never use `errors="ignore"` or `errors="replace"` in `.decode()` calls or file reads. Always use strict decoding wrapped in a `try...except UnicodeDecodeError` block to safely probe bytes without triggering the CI failure.

## 12. Session rules for Antigravity

These three lived in `.claude/rules/` until 2026-11-29. Antigravity never read that folder (only `.agents/skills` is
linked for it), while Claude Code loaded them into every Claude session, where they did not apply. They are agy's rules,
so they live here. Claude sessions and churn workers follow `CLAUDE.md` and `.claude/agents/gitgalaxy-pr-worker.md`.

### Strategy first: plan, get approval, then execute

When given a new issue or task, you **MUST NOT** begin modifying source code, updating test fixtures, or running heavy CI scripts until you have presented a strategy and received explicit user approval.

#### 1. Investigation Phase
* You may read files, grep the codebase, and read documentation to understand the problem.
* You may run *read-only* local tests or parsers to reproduce the issue (keep these sandboxed to avoid permission spam).

#### 2. Planning Phase
* Once you understand the root cause, create a `fix_strategy.md` artifact.
* The artifact MUST include:
  1. **Root Cause**: Why is it failing?
  2. **Proposed Fix**: The exact file(s) and lines you intend to change, and the logic of the change.
  3. **Regression Strategy**: How you will prove the fix works (e.g., which specific test scripts you will run, and whether they require sandbox bypasses).
* Set `RequestFeedback: true` on the artifact so the user can review it.

#### 3. Execution Phase
* **STOP** and wait for the user to approve the strategy.
* Only *after* explicit approval may you proceed to checkout a branch, edit files, bypass sandboxes for CI runs, and create pull requests.
* **CRITICAL**: Once the user approves the plan (e.g., "approve and proceed"), you MUST execute the entire approved plan **autonomously**. Do not pause to ask for permission for individual steps (like modifying code, running tests, or committing). Only pause and ask the user if you encounter an unexpected failure or if the plan requires a major deviation.

### Keep commands simple so "Always Allow" holds

**CRITICAL INSTRUCTION: Avoid Permission Spam.**

The Antigravity terminal sandbox includes an "Always Allow" feature that auto-approves commands based on a prefix match of the binary (e.g., `git`, `gh`, `python3`, `find`, `ruff`, `printf`).

However, complex shell syntax breaks this cache and forces the user to manually approve the command EVERY single time.

**To avoid spamming the user with permission prompts, follow these rules for `run_command`:**
1. **NEVER use chained commands** (`&&`, `||`, `;`) unless absolutely unavoidable. Run them as separate tool calls.
2. **NEVER use pipes** (`|`). If you need to process output, save it to a file or process it in Python.
3. **NEVER use command substitution** (`$(...)` or backticks).
4. **Avoid inline environment variables** (`VAR=val cmd`). If you need them, use `RunPersistent=True` to create a terminal, `export` the variables in one call, and run the command in the next call.
5. **Use direct binary invocations** (e.g., `.venv-zerodep/bin/python3 <your-script>`).

By keeping commands clean and simple, you ensure the user's "Always Allow" selections are respected, vastly improving iteration speed.

### After a push, watch CI and fix what fails

**CRITICAL INSTRUCTION: Never push code and forget about it.**

Whenever you push code to a branch, you MUST automatically monitor the GitHub Actions CI pipeline to ensure it passes. Do not rely on the user to tell you if the CI failed. 

**Steps to follow after pushing code:**
1. Spawn a background task using the `run_command` tool to run `gh pr checks --watch` (with `BypassSandbox: true` since it requires network access). 
2. **CRITICAL**: Do NOT use `&&`, `|`, or other complex shell syntax when running this command. Use clean, direct binary invocations so the user can use the "Always Allow" feature without being spammed with permission prompts.
3. Because it's running in the background, you and the user can continue conversing. When the CI pipeline finishes, the task will automatically complete and you will receive a notification with the results.
4. If the background task output shows that any checks failed, you MUST automatically investigate the failures (e.g., using `gh run list` and `gh run view <id> --log-failed`) and attempt to fix them.
5. Do not ask for permission to fix CI failures. Proceed immediately to resolving the issue.

This ensures you act as an adaptive, self-healing agent that takes full ownership of the PR lifecycle without bothering the user with sandbox permissions.
