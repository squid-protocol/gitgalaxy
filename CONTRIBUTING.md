# 🤝 Contributing to GitGalaxy

First off, thank you for considering contributing to GitGalaxy! The blAST engine is a highly calibrated, deterministic mathematical instrument. Calibrating it across the vast ecosystem of open-source software requires a dedicated community of systems engineers.

Whether you are reporting a taxonomic discrepancy, refining the parsing engine, or expanding the documentation, your input helps map the architectural physics of software more accurately.

---

## ⚙️ The blAST Philosophy (Physics over ASTs)

Before diving in, please remember that GitGalaxy treats code as a physical structure governed by thermodynamic laws. The blAST engine evaluates structural logic, algorithmic complexity, and the **Structural Surface Profile**—not just rigid syntax. 

Sometimes, what appears to be a traditional parsing error might actually be the blAST engine intentionally flagging a structural anomaly or a dense structural surface. Please keep this in mind when reporting issues or proposing changes to the extraction heuristics.

---

## 🌐 Expanding the blAST Engine (Adding Languages)

GitGalaxy uses an AST-free, mathematical heuristics engine to build a comparative lexical taxonomical map across all programming languages. We do not write traditional parsers; we map thermodynamic language physics using bounded regular expressions. 

If you want to add native support for a new language (e.g., Lua, Haskell, or a proprietary DSL), do not start writing regex from scratch. We use a strict LLM-driven calibration protocol to guarantee ReDoS immunity. 

**Please read the strict engine calibration guide here:** **[Architecting a New Language (Extending the blAST Engine)](gitgalaxy/standards/how_to_add_a_language.md)**

---

## 🔬 The Differential Scan (Our PR Protocol)

We do not merge structural backend changes based solely on subjective code review. GitGalaxy operates at planetary scale, and every change to the parsing logic has cascading effects.

When you submit a Pull Request that alters the blAST engine, your candidate changes will be subjected to a **Full Differential Scan**. 

* **The Control + Variable Test:** We run your branch against our calibrated baseline of ~80 massive open-source repositories (as of 2026-11-04; the corpus release is pinned in `tests/crucible_pins.toml`), **plus** the specific repository your PR is designed to address.
* **Before and After:** We perform a strict mathematical comparison of the engine's output before and after your rule update across this entire dataset. This ensures your addition resolves the target discrepancy without degrading the established baseline or triggering Catastrophic Backtracking (ReDoS).
* **The Metrics:** The output is assessed strictly on four vectors: **Accuracy, Speed, Utility, and Ethos.**
* Only changes that are mathematically and practically *measurably better* across the broader ecosystem will be incorporated into the `main` branch.

**Run both gates locally before opening the PR — they catch different things:**

```
python tests/tools/crucible_check.py                          # the Differential Scan above
python tests/tools/tree_sitter_accuracy_audit.py --all --ci   # per-language recall/precision vs. tree-sitter ground truth
```

A passing Differential Scan does **not** mean the tree-sitter accuracy audit also passes — it's a separate corpus and a separate comparison (measured recall/precision against real parser output, not a before/after diff), so a change can pass one and quietly regress the other in a file neither the Differential Scan baseline nor your target repo happens to cover. Both are required for any change to `gitgalaxy/core/detector.py`, `prism.py`, or `gitgalaxy/standards/language_standards/`.

---

## 🛠️ Submitting Pull Requests

GitGalaxy needs Python 3.11 or newer (`requires-python` in `pyproject.toml`); CI runs 3.11 and up. To ensure your contribution integrates smoothly into the engine:

1. **Fork and Branch:** Create a feature branch from `main` (`git checkout -b feature/your-feature-name`).
2. **Maintain the Contract:** Ensure that any backend changes to the CLI do not break the universal JSON schema contract expected by the frontend Observatory. 
3. **Test Visually:** Run your newly generated `_galaxy_gpu.json` through either **[GitGalaxy.io](https://gitgalaxy.io)** or your local **Airgap Observatory** to verify that 3D WebGPU rendering and visual physics constraints remain intact. 
4. **Document:** If you are adding new language phenotypes or altering the parsing logic, please update the [Language Lens](docs/wiki/02-05-language-lens.md) documentation in the wiki.
5. **Pass the CI Pipeline Locally:** Before pushing, run `python tests/tools/audit_check.py`: it runs the baseline-gated ruff, mypy and dead-key audits plus `ruff format --check`, and fails only on findings your change adds (a plain `ruff check .` also lists the pre-existing backlog). The strict `flake8-bandit` rules apply to tests too, so a new `assert` in a test needs `# noqa: S101`. You should also verify that all `pytest` checks pass. If your change touches parsing/engine logic, also run `crucible_check.py` **and** `tree_sitter_accuracy_audit.py --all --ci` (see the Differential Scan section above) — they check different things and both are required.
6. **Submit:** Open a PR with a clear title. Explain the *why* behind your structural changes, not just the *what*. Be sure to include the link to the target repository so we can include it in the Differential Scan.

---

## 🔒 CI Pipeline & Baselines

When you modify GitGalaxy's core engine, several CI workflows will rigorously test your changes against established baselines. If your changes intentionally improve parsing precision, you must regenerate the corresponding baselines.

1. **Golden Crucible Baselines (`tests/golden_master_audit/`)**
   This validates exact extraction output.
   - Run `python tests/tools/crucible_check.py` to view structural drift.
   - To re-bless the new state: `python tests/tools/crucible_check.py --update --yes`

2. **Tri-Comparison Ledger (`docs/self_scan/tri_comparison_ledger.json`)**
   This compares GitGalaxy precision against ctags and tree-sitter.
   - Run `python tests/tools/tri_comparison_chart.py --all --ci` to test.
   - If you improved precision, lock it in: `python tests/tools/tri_comparison_chart.py --regenerate --languages <lang>`

3. **Tree-Sitter Accuracy (`docs/self_scan/tree_sitter_accuracy_history.csv`, appended on the `generated` branch)**
   This audits AST accuracy against tree-sitter ground truth. 
   - Run `python tests/tools/tree_sitter_accuracy_audit.py --ci --all`.
   - If your regex fix legitimately drops false positives causing ground truth drift, regenerate the baseline: `python tests/tools/tree_sitter_accuracy_audit.py --regenerate --lang <lang>`

4. **Cross-Language Consistency (`rosetta-audit`, the [keyword-rosetta](https://github.com/squid-protocol/keyword-rosetta) corpus)**
   This runs the control corpus's verifier across every language folder (56 on 2026-11-03) against your engine build,
   then re-runs anything that failed against a build of the branch you target, so it can tell
   "this PR moves the corpus" from "the corpus is behind main" (the latter is a notice, not a
   failure). Unlike the three baselines above, the expected values live in *another repository* —
   you cannot re-bless them here, and you do not have to before merging.
   - Run it locally: `python tests/tools/rosetta_audit.py` (needs `../keyword-rosetta` and `gitgalaxy scan` on PATH).
   - If the drift is an unintentional regression: fix the engine change.
   - If the drift is an intentional, corpus-visible improvement: add the `rosetta:rebless-owed` label
     (the check goes green with the languages still listed), merge, then open the re-bless PR in
     keyword-rosetta against engine main. Full detail in
     [`docs/self_scan/ROSETTA_AUDIT.md`](docs/self_scan/ROSETTA_AUDIT.md). There is no pin on
     either side and nothing to reset afterwards.

If your PR touches any baseline fixtures, **explain why in the PR description** (e.g. "improved the Rust parser, now correctly detects async trait bounds"). A CI check flags any PR that modifies these files so it's never invisible in a large diff.

---

### Merging: labels (maintainers)

A maintainer adds `shepherd:merge` to a green PR, and the bot marks it ready and merges it once the required checks
pass. The status labels (`shepherd:needs-fix`, `shepherd:waiting-on-main`, `shepherd:retrying`) say where your PR is,
and the one digest comment says what failed. Pushing new commits removes `shepherd:merge`: re-add it when the new head is
ready. Full table: [`docs/ci.md`](docs/ci.md).

## 🍴 Corpus-backed checks

Four checks scan the [language-crucible](https://github.com/squid-protocol/language-crucible)
corpus rather than just this repo:

- `crucible-audit (full-precision)` and `crucible-audit (zero-dependency)`
- `tree-sitter-accuracy-audit`
- `tri-comparison-audit`

A fifth, `crucible-path-independence`, scans the corpus from two parent paths (one under
`tmp/docs/vendor/src/`) and fails if the results differ; run it locally with
`python tests/tools/crucible_path_check.py` (#4248).

**These run normally on fork PRs.** Every pin lives in one file,
[`tests/crucible_pins.toml`](tests/crucible_pins.toml) (language, estate and cics crucibles: repo,
ref, and the env var that names a local checkout), and every corpus-backed workflow clones at
`python3 gitgalaxy/tests/tools/crucible_pins.py get <name>`. The file is committed, so a fork run
reads it as easily as anyone else; the crucible repos are public and need no credentials. The
`LANGUAGE_CRUCIBLE_REF` Actions variable is no longer an input to any workflow (golden-crucible
only warns if a leftover one disagrees with the file). The audit itself is the real thing, and a
failure is a real failure worth reading.

Keeping your local checkouts on the pins (a stale one gives thousands of phantom golden diffs):

```bash
python tests/tools/crucible_pins.py check           # each shared checkout: on/off pin, dirty or clean; exit 1 if off
python tests/tools/crucible_pins.py sync            # fetch the pinned ref + check it out, under tests/tools/box/golden-lock.sh;
                                                    # refuses a dirty checkout or one with unpushed commits
python tests/tools/crucible_pins.py bump cics v0.6.0   # edit the manifest and list what else that bump needs
```

Checkouts are found through `LANGUAGE_CRUCIBLE_PATH`, `ESTATE_CRUCIBLE_PATH` and
`CICS_CRUCIBLE_PATH`, else beside the main gitgalaxy checkout. `tests/_crucible_pin.py`,
`tests/_estate_crucible_pin.py` and `tests/_cics_crucible_pin.py` stay as thin wrappers exposing
`PINNED_TAG` / `PINNED_REF` for Python callers; never edit a ref there.

> **Historical note.** Before this fallback existed these four checks failed instantly on every
> fork PR, and CONTRIBUTING told you to ignore them because a maintainer would re-run them from
> a branch in this repo. That is no longer necessary — treat a red corpus-backed audit on your
> fork PR as genuine signal.

If you are moving a pin, use `python tests/tools/crucible_pins.py bump <name> <ref>`: it edits the
one manifest line and lists the baselines that must move in the same PR.

`rosetta-audit` needs no escape hatch: it always checks out keyword-rosetta's `main` (that repo is
public), so it runs for real on a fork PR too. Every other check — `full-suite`, the `smoke-test` matrix,
`ruff-audit`, `mypy-audit`, `small-audits` (ast-accuracy) — runs normally on a fork PR too.

### Engine bug fixes: `tests/tools/bugfix_kit.py`

For an engine bug fix, one command runs every corpus-backed check a reviewer will ask about,
each in an environment that matches its CI job:

```bash
python tests/tools/bugfix_kit.py all <worktree>      # or: setup | bless | ledger | estate | audit | evidence
```

It runs `crucible_check.py --update --yes` and then `crucible_check.py` for both
golden-crucible legs in parallel (each against its own corpus clone at `PINNED_TAG`),
optionally `scope_check.py --expect <langs>`, updates and checks the mainframe ground-truth ledger, scores
estate-crucible's horrors before and after the change, runs the mypy / ruff / dead-key audits,
and prints the PR-body evidence (golden diff by channel and file, ledger delta, horror deltas).
`bugfix_kit.py train <worktree> <branch>...` integrates several finished fixes on one branch
with per-fix golden / horror attribution and a single regen. The checklist around it --
reproduce first, golden and ledger rules, PR body, draft PRs -- is the
[`engine-bugfix` skill](.claude/skills/engine-bugfix/SKILL.md).

---

## 🐛 Reporting Discrepancies

If the GalaxyScope CLI misidentifies a repository's structure or fails to parse a specific file phenotype, please use our **[Parsing Discrepancy Form](https://github.com/squid-protocol/gitgalaxy/issues/new/choose)**. 

To help us reproduce the issue with quantitative precision, you will be asked to provide:
* A direct link to the public repository being scanned.
* The Observatory viewer you were using ([GitGalaxy.io](https://gitgalaxy.io) or Airgap Observatory).
* A clear description of the expected vs. actual output.
* The contents of your custom `gitgalaxy_config.py` file (if applicable).
* Contact information for follow-up questions.

---

## 🛡️ Security Vulnerabilities

If you discover a vulnerability within GitGalaxy itself (e.g., a way to bypass the local sandbox, a ReDoS vector, or an issue in the Airgap Observatory), **do not open a public issue.** Please reach out directly via the contact portal at [GitGalaxy.io](https://gitgalaxy.io) so the vulnerability can be patched securely before public disclosure.

---

## 📜 Licensing Reminder

GitGalaxy is released under the **PolyForm Noncommercial License 1.0.0**. By contributing to this repository, you agree that your contributions will be licensed under these same terms. 

*Note: This tool is free for research, education, testing, and hobby projects. Any commercial use or integration into commercial SaaS products or corporate CI/CD pipelines requires a separate commercial license. A company can evaluate it free for 30 days first.*