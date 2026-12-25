---
description: "Map of the GitGalaxy repo constellation: each sibling repo's purpose and checkout, crucible pins, where skills live, cross-repo workflows and merge order."
---
# The GitGalaxy repo constellation

GitGalaxy work routinely spans four or five intermingled repositories, and most of the recurring
workflows (a crucible pin bump, a rosetta sweep, a language addition) have steps in more than one
of them. This doc is the canonical, **agent-neutral** map: what each repo is for, where it lives,
what skills and agent guidance it carries, and how the cross-repo workflows sequence. It is
written for any coding agent (Claude, Antigravity/Gemini, or the next one) and for humans; the
per-agent files (`CLAUDE.md`, `ANTIGRAVITY.md`, `AGENTS.md`) point here rather than each carrying
their own drifting copy.

## The repos

Local layout: the working repos are siblings of the primary engine checkout. Derive it, never hardcode a box
path: `PRIMARY=${GG_PRIMARY:-$(dirname "$(cd "$(git rev-parse --git-common-dir)" && pwd)")}`
(`.claude/agents/gitgalaxy-pr-worker.md`, Setup 1). Engine worktrees live in `$PRIMARY/../gitgalaxy-worktrees/`,
the corpora beside `$PRIMARY` (the `default_dir` entries of `tests/crucible_pins.toml`), and the mainframe corpora
cache in `$GITGALAXY_MAINFRAME_CORPORA` (default `$PRIMARY/.mainframe_corpora`). Set `KEYWORD_ROSETTA_PATH` /
`LANGUAGE_CRUCIBLE_PATH` / `CICS_CRUCIBLE_PATH` / `ESTATE_CRUCIBLE_PATH` when working from a worktree.
Every crucible pin lives in one manifest, `tests/crucible_pins.toml` (`python tests/tools/crucible_pins.py get|check|sync|bump`).

| Repo (GitHub, org `squid-protocol`) | Local checkout | What it is |
|---|---|---|
| **gitgalaxy** | `$PRIMARY` (worktrees in `$PRIMARY/../gitgalaxy-worktrees/`) | **The engine** (this repo). AST-free, LLM-free static analysis: bounded-regex structural signatures → knowledge graph → risk scoring / SBOM / 3D map. Everything else in this table exists to feed, verify, or showcase it. |
| **language-crucible** | `$PRIMARY/../language-crucible` | Zero-execution structural-parser **benchmark corpus** (`data/<language>/<repo-folder>/`, per-category `SOURCES.md`, machine-readable `PROVENANCE.json`). gitgalaxy CI pins it to a release tag (`[language]` in `tests/crucible_pins.toml`; `tests/_crucible_pin.py` wraps it; the `LANGUAGE_CRUCIBLE_REF` repo variable is no longer read) and diffs golden masters against it. Releases per its `RELEASING.md`. |
| **cics-crucible** | `$PRIMARY/../cics-crucible` | **Adversarial CICS benchmark** for the `cobol_to_java` CICS pipeline (epic #3989): small original CICS COBOL applications (programs, BMS, CSD, copybooks) in five traps -- HANDLE CONDITION / ABEND, raw 3270 attribute bytes, COMMAREA length mismatch, START / RETRIEVE ghost tasks, pseudo-conversational chains -- each scenario with a **hand-written expected event log** derived from IBM's documentation (format `cics-crucible/1`, its `SPEC.md`). The log is the oracle: gitgalaxy's stub CICS runtime and the generated Java are both measured against it, never the other way round. gitgalaxy pins it to a release tag in `tests/crucible_pins.toml` (`[cics]`; `tests/_cics_crucible_pin.py` exposes it as `PINNED_REF`; no repository variable, so fork PRs read it too). `tests/tools/cics_crucible.py` runs it; its ratchet ledgers are `tests/cics_crucible/baseline.json` (the cells) and `tests/cics_crucible/coverage.json` (#4023: the COBOL each passing scenario executes, traced with `tests/tools/cobol_coverage.py`), its report `docs/language_status/cics_crucible.md`. Dev data forever: never an estate for field testing (#3803). Releases per its `RELEASING.md`. |
| **estate-crucible** | `$PRIMARY/../estate-crucible` | **Synthetic z/OS estate** with a generated answer key (format `estate-crucible-key/1`; each planted horror cites IBM's text): `estate-crucible.yml` / `tests/tools/estate_crucible_gate.py` score every fact channel against it as a ratchet on `tests/estate_crucible/baseline.json` (#4317; scorer `tests/tools/estate_crucible.py`). Pinned as `[estate]` in `tests/crucible_pins.toml`; a bump commits the scorecard it prints, per its `RELEASING.md`. |
| **keyword-rosetta** | `$PRIMARY/../keyword-rosetta` | **Control corpus**: one identical 12-probe program shell in every signature-bearing language, exact planted keyword counts — measures whether the engine treats identical intent identically across languages (cross-language bias). Gates via `tools/verify_language.py`; deviations live in `deviation_ledger.json` per its `docs/GATING.md`. Its CI checks out gitgalaxy **main**, and gitgalaxy's `rosetta-audit` checks out its **main** — no pins in either direction (#2682). Its `bias-history.yml` regenerates the bias chart after every corpus push and daily. |
| **gitgalaxy-raw-output** | `gitgalaxy-raw-output` | Real, unedited **scan outputs** on independently-chosen production repos (`v<engine-version>/<repo>/<repo>_galaxy_llm.md` + gzipped audit/SBOM) plus speed charts. Evidence source for README claims and `docs/language_status/` §8 sections. |
| **squid-telemetry** | `squid-telemetry` | **Distribution/adoption analytics** (the engine itself is air-gapped and phones nothing home; this pipeline scrapes public GitHub/GitLab/PyPI fetch metrics daily via Actions and commits regenerated chart PNGs). |
| **gitgalaxy-population-analyses** | `gitgalaxy-population-analyses` | Offline **statistical analyses** over scan populations (risk-distribution ridgeplots, archetype clustering, threat-prediction distribution studies). Reads raw inputs from gitgalaxy-raw-output; never on any CI path. |
| **cobol_to_java_examples** | *(not usually checked out locally)* | **Legacy-modernization showcase**: COBOL repos auto-translated by the engine's `cobol_to_java` pipeline into compiling Spring Boot architectures (entities/controllers/services + `ai_agent_jobs/` tickets). Evidence for the docs site's Legacy Bridge chapter. |
| **squid-protocol** (profile repo) | *(not usually checked out locally)* | The org/user **profile README** — the public front door linking the flagship projects. Update it when a new constellation repo becomes showcase-worthy. |

**Local-only directories that are NOT repos** (but matter):

- The data pool (`data/` beside `$PRIMARY`) — the full-repo **source pool** (over a hundred clones, `corpus_<domain>/` collections,
  npm/pypi mirrors). Feeds the crucible; not pinned, not a git repo itself. Its `README.md`
  documents the layout. `gitgalaxy/data/gitgalaxy/` is a clone of the engine kept in the pool so
  the engine can scan itself — **never edit engine code there**, and never put repos or worktrees inside
  the pool (a pool-wide scan would sample them).
- the sibling `v1` … `v5` directories, `museum*`, `temp/`, `threat_hunter/` — historical/scratch copies.
  **Only `$PRIMARY` and its worktrees are live engine checkouts.** A grep above `$PRIMARY` will hit stale copies of files like the old single-file language-standards module in
  `temp/`, `threat_hunter/`, and the pool's self-scan clone — check the path before trusting or
  editing a hit.

## Public-facing surfaces & reusable assets

Things to link (never duplicate) when writing READMEs, docs, issues, or showcase material:

- **The docs site** — https://squid-protocol.github.io/gitgalaxy/ (source: this repo's `gh-pages`
  branch). ~100 pages: architecture chapters (pipeline 02-*, risk-equation methodology 08-*,
  visual-encoding 07-*), the ten claims (03-*), security landscape (04-*), the **Legacy Bridge
  chapter** (05-* — refraction controller, Spring Boot scaffolding, JCL forge/auditor, agent
  tickets), plus the [Museum of Code](https://squid-protocol.github.io/gitgalaxy/museum-of-code/)
  (full architectural teardowns), a cookbook, LLM-report examples, and the CLI reference.
- **The visualizer / product site** — https://gitgalaxy.io/ · **PyPI** —
  https://pypi.org/project/gitgalaxy/ · **Demo video** — https://www.youtube.com/watch?v=XWWSd8LmoCM
- **Auto-regenerating chart assets** (embed by raw URL; they update themselves, so never
  hand-copy the image):
  - keyword-rosetta bias chart: `https://raw.githubusercontent.com/squid-protocol/keyword-rosetta/main/docs/bias_variance_chart.svg` (regen by `tools/bias_report.py`)
  - raw-output speed charts: `https://raw.githubusercontent.com/squid-protocol/gitgalaxy-raw-output/main/speed_charts/latest/{loc_vs_time,rate_model}.png` (regen per scan batch)
  - telemetry adoption charts: `https://raw.githubusercontent.com/squid-protocol/squid-telemetry/main/{cumulative_downloads,conversion_funnel,discovery_channels,feature_intent,release_correlation}.png` (regen daily by Actions)
- **README convention**: every constellation repo's README carries a short "GitGalaxy
  constellation" section linking its neighbors (with a *you-are-here* marker) and the docs site —
  so a reader landing anywhere can navigate the whole web. The engine README's own linking is
  governed by `docs/how_to_maintain_the_readme.md` (evidence-shaped, five rules) — follow that
  doc, not this section, when editing it.

## Where the skills live

Skills are markdown workflows (`SKILL.md`) usable by any agent that reads them; each repo carries
the skills that operate **on that repo**, under `.claude/skills/` with an `.agents/skills` symlink
to the same directory so non-Claude agents find them at a vendor-neutral path.

| Repo | Skills |
|---|---|
| gitgalaxy | `harden-language-extraction`, `harden-strict-signatures`, `harden-class-start-extraction`, `tri-comparison-ledger-sweep`, `tree-sitter-accuracy-sweep`, `language-status`, `ci-push-checklist`, `engine-bugfix` (one engine bug fix, or a train of fixes, end to end via `tests/tools/bugfix_kit.py`), `self-scan-query`, `issue-generation`, `pipeline-check`, `readme-maintenance`, `release-notes`, `cut-release` (tag, preflight and publish a release: the evidence report must be current at the tagged commit; tag first, release page last), `rule-contract-audit` (take one signal's contract from draft to stated across all corpus languages), `cobol-modernization` (the refraction tools + engine COBOL loop: fetch pinned corpora, scan, differential, answer-key score, snapshot bless), `system-ladder-slice` (move JCL jobs up the S0-S4 ladder: pick a shared blocker, probe, fix, re-measure, epic #8888), `callgraph-language-onboarding` (add a compiler call-graph reference for a language, epic #3772), `callgraph-miss-sweep` (triage → verify → fix → net-change loop for the call graph; its mechanical runs go to the Haiku `callgraph-triage-scout` agent), `graph-shape-gaps` (fix one mechanism's gap cases in the graph-shape catalog, sized by how often the corpus pool writes the shape, and grow the catalog from the same mechanism), `porting-loop` (a model ports a COBOL program, the equivalence harness proves it), `det-port` (the deterministic COBOL→Java translator and its proofs: change checklists, `det_port.py check`, the oracle-assumptions register), `java-target` (a hand-written, proven Java-like target for one program, measured against the det port, with its stage map; milestone #47), `java-proto-loop` (a Java-likeness translator stage behind `GITGALAXY_DET_PROTO`, spot-checked with `java_spot.py`, proved at milestones, then promoted), `popsci-interactive-article` (a study as a long-form Popular Science-voice interactive article, published to the docs wiki), `add-language`, `add-signal`, `add-fact-channel`, `score-contract-audit`, `mainframe-ground-truth`, `blocker-slice`, `estate-trial` (a blind-estate trial from preflight to write-up, with the calibration numbers and the ask-the-customer list), `cics-command-slice`, `ladder-slice`, `survivor-attack`, `perf-ab`, `hot-file-split`, `parallel-pr-agents`, `box-capacity` (each skill's `description` says when to use it) |
| keyword-rosetta | `rosetta-language-sweep` (classify one language's out-of-band cells by cause; the per-language instrument a family audit calls -- the per-language tracking issues were closed 2026-09-06) |
| language-crucible | `expand-language-coverage` (fill a `data/<lang>/` category from the source pool) |
| temporal-crucible | `popsci-interactive-article` (the same skill, for write-ups of the temporal signal studies) |

gitgalaxy additionally has `.claude/rules/` (always-on constraints: golden-master hygiene, workflow authoring,
test and Python traps, mainframe evidence policy, shepherd markers, agent memory, tri-comparison regen, and the
agy-only planning approval, CI self-healing and sandbox/permission rules) and `.claude/agents/` (pinned-model
subagents: the PR worker, triage, scouts) —
`ANTIGRAVITY.md` and `AGENTS.md` restate the same constraints for other agents; if you change a
rule, sync all three.

## Cross-repo workflows (and their merge order)

| Workflow | Repos touched (in merge order) | Documented in |
|---|---|---|
| **Crucible corpus growth → release → pin bump** | language-crucible (data PRs, tag per `RELEASING.md`) → gitgalaxy (`docs/self_scan/BUMPING_THE_CRUCIBLE_PIN.md`: regen golden masters + tri-comparison + tree-sitter artifacts, then `python tests/tools/crucible_pins.py bump language <tag>`) | crucible `RELEASING.md`; gitgalaxy `BUMPING_THE_CRUCIBLE_PIN.md` |
| **CICS crucible release -> pin bump** | cics-crucible (case / log PRs, tag per its `RELEASING.md`) -> gitgalaxy (one PR: check the crucible out at the tag, `python tests/tools/cics_crucible.py --update-baseline`, bump with `python tests/tools/crucible_pins.py bump cics <tag>` and commit `tests/crucible_pins.toml` with `tests/cics_crucible/baseline.json`, `tests/cics_crucible/coverage.json` and `docs/language_status/cics_crucible.md`; explain every cell that moved, and every scenario whose coverage moved; #4308: re-prove the committed ports with `python tests/tools/crucible_port_provenance.py reprove`, which re-stamps each port's `provenance.json` at the new pin or marks it stale, as `docs/self_scan/BUMPING_THE_CRUCIBLE_PIN.md` describes). A gitgalaxy PR that closes cells (#3989 phase 3) needs no crucible change: it lowers the ledger with `--update-baseline`, and CI fails until it does. A crucible log is corrected only with a documented reason in the case's `NOTES.md`, never to match gitgalaxy's output. | cics-crucible `RELEASING.md`; gitgalaxy `tests/_cics_crucible_pin.py`, `tests/tools/cics_crucible.py` |
| **Rosetta contract audit** (work one signal's cause family, not one language) | gitgalaxy engine PR first (rule fixes for every language the contract audit found, the signal's row in `standards/signal_contracts.py` → `stated`, `docs/<signal>_rule_contract.md`; its `rosetta-audit` lists the languages it moves — add `rosetta:rebless-owed`) → merge → keyword-rosetta corpus PR against engine main (plants, contract-level absences ledgered, manifests re-blessed) → merge; `bias-history.yml` regenerates the chart and the cause table. Capstones land in `docs/language_status/<lang>.md` §10 whenever a language reads clean by `language_deviations.py`. Roadmap and phase order: gitgalaxy `docs/contract_roadmap.md`. A keyword-family or doc-rule PR (family-validity work) moves rosetta cells the same way: run `verify_language.py` for its language and open the companion plant PR in the same sitting, or `rosetta-audit` goes red on main (#9345: go, typescript, csharp, scala, ruby after #9325, #9362, #9378, #9360). So does an engine change that stops counting keywords inside string literals (a shield): the decoy files' expected counts drop and the companion re-bless PR is owed in the same sitting (#9741: 19 languages after #9628, #9647, #9725; keyword-rosetta#183, which superseded the conflicting #180; #183 was closed and keyword-rosetta#184 re-planted instead; one narrowing then left python `b.py` stale (#9608: `Any` / `cast` count only in typing positions, so the bare-identifier plants stopped hitting), re-planted in the signature by keyword-rosetta#186; the red is tracked in #9906 until #186 merges and `rosetta-audit` is re-dispatched on main, `gh workflow run rosetta-audit --ref main`). | gitgalaxy `rule-contract-audit` skill; keyword-rosetta `rosetta-language-sweep` (per-language classification); gitgalaxy `docs/self_scan/ROSETTA_AUDIT.md` |
| **Adding a language to the engine** | gitgalaxy (`standards/how_to_add_a_language.md`, includes authoring the rosetta control folder) → keyword-rosetta (`SPEC.md` shell + manifest) → optionally language-crucible (`expand-language-coverage`) | those three docs |
| **Archetype brain retrain** (when `archetype-validation.yml` opens an `archetype-retrain` issue) | gitgalaxy-population-analyses (retrain + `freeze_archetype_brains.py` on a current fleet scan) → gitgalaxy (one PR: new brains, `EXPECTED_CONTRACT_SHA` in `tests/core_engine/test_archetype_parity.py` with the paired engine review, golden re-bless, then `tests/tools/archetype_drift.py rebaseline` against the engine commit the brains were trained on and `measure --write-record`). The issue closes itself on the next push to main once every level is back to VALIDATED/DRIFTING. | gitgalaxy `docs/wiki/03-05b-composition-archetypes.md` ("Validation & drift") |
| **Tri-comparison / accuracy verification** | gitgalaxy only (ledger, chart, `manual_verification.json`), but reads the pinned crucible corpus | gitgalaxy `docs/self_scan/tri_comparison_README.md` |
| **README / evidence claims** | gitgalaxy README cites gitgalaxy-raw-output artifacts and the keyword-rosetta chart (embedded from that repo's raw main URL — it self-updates when rosetta main moves) | gitgalaxy `readme-maintenance` skill |

## PR convention for cross-repo work

Any PR that participates in a cross-repo workflow **must carry a "Cross-repo" note in its body**
stating: (1) the companion PR/issue links in the other repo(s), (2) which side merges first and
why (e.g. "draft here until squid-protocol/gitgalaxy#NNNN merges — this repo's CI checks out
gitgalaxy main"), and (3) what must be re-run after the other side lands (a CI rerun, a
re-baseline, a pin bump). A reviewer — human or agent — landing on either PR alone must be able
to reconstruct the whole change without hunting. Worked example: gitgalaxy#2611 ↔
keyword-rosetta#4 (the first rosetta jcl sweep).

## Agent-guidance file conventions

- **`AGENTS.md`** — vendor-neutral hard policies for the repo (any agent must follow).
- **`CLAUDE.md`** — Claude-specific guidance (loads automatically in Claude Code sessions).
- **`ANTIGRAVITY.md`** — Antigravity/Gemini-specific guidance, mirroring CLAUDE.md's constraints.
- **`.agents/skills` → `.claude/skills`** symlink — one skills directory, two discovery paths.
- Satellite repos keep their agent files **thin**: repo-specific gates plus a pointer to this doc
  — the constellation map is maintained *here only* (`docs/ecosystem.md` in gitgalaxy), so it
  cannot fork across repos. When the constellation changes (a new repo, a new cross-repo
  workflow, a moved skill), update this file and the satellites' pointers in the same pass.
