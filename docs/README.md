# docs/: where things live

A map of this folder (972 files, 2026-11-29). Only `wiki/` is published as the site; everything else is read on GitHub
or by tools and tests.

| Path | What it is | Who writes it |
|---|---|---|
| `wiki/` | The published site (mkdocs `docs_dir`, nav in `mkdocs.yml`), deployed by `deploy-docs.yml`. Links out of `wiki/` are dead on the site: use absolute GitHub URLs there. | Hand-written |
| `*_rule_contract.md`, `*_family_contracts.md`, `signal_contracts.md` | One contract per signal rule; each is the `doc=` of a row in `gitgalaxy/standards/signal_contracts.py`, which renders the `signal_contracts.md` index. | Hand-written; index rendered |
| other top-level `*.md` | Engine and process docs: CI (`ci.md`, `ci_experiments_log.md`), the call graph, vectors, validation, the evidence roadmap. Which page owns which claim: `document_alignment_guide.md`. | Hand-written |
| `agents/` | Agent protocols and SOPs (decoys, planted tests, baselines, self-scan orientation). Start from `CLAUDE.md` and the skills under `.claude/skills/`; they link here. | Hand-written |
| `language_status/` | The COBOL/CICS porting evidence programme: estate ladders, blind-trial records, the `register/` of oracle assumptions, and machine-read JSON sources such as `cobolrt_rules.json`. See its `README.md`. | Mixed: JSON sources are committed, pages are generated |
| `self_scan/` | Accuracy and history data from scanning GitGalaxy and the crucibles (tri-comparison, graph coverage, ground truth). See its `README.md`: some files are seeds whose live copy is on the `generated` branch. | Mostly CI |
| `language_sheets/` | One evidence sheet per language. | Generated (published, not committed) |
| `research/` | Studies, registrations and the third-party material policy. See its `README.md`. | Hand-written |
| `benchmarks/`, `unicode_gauntlet/`, `media/`, `javascripts/` | Benchmark write-ups, the unicode gauntlet report, images and scripts the site uses (`media/README.md`). | Mixed |

## Generated pages are not committed

Pages a tool can render from committed sources are published to the `generated` branch after every merge and are
gitignored here (parallel PRs used to conflict on them for hours). The list is `PAGES` in
`tests/tools/generated_docs.py`. Read one with:

```bash
python tests/tools/generated_branch.py show docs/language_status/progress.md
python tests/tools/generated_branch.py show docs/agents/baselines-register.md   # what each tests/ root data file is
```

To change a generated page, change its source or its renderer, never the published copy.

## Adding a doc

- A page for users goes in `wiki/` and into the `mkdocs.yml` nav.
- A rule's contract goes beside the others and is registered in `signal_contracts.py`.
- An agent procedure goes in `agents/` (or a skill under `.claude/skills/` if an agent should load it by task).
- Results that change every run go to the `generated` branch, not into a committed file.
- A test or tool that reads a doc makes it part of `tests/tools/docs_read_by_tests.txt`
  (`python tests/tools/change_classifier.py --write`): check that list before moving or deleting a page.
