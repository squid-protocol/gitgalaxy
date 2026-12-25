# tests/equivalence: proof cases (COBOL oracle vs Java port) and their ledgers

Each directory with a `case.json` is one equivalence case: one program of a burned estate, run under GnuCOBOL and as
Java on the same inputs, outputs compared byte for byte. The prefix names the estate (`carddemo-`, `cbsa-`, `genapp-`,
`zecs-`, `mortgage-`, `asynccc-`, `health-`; `cruc-` = cics-crucible, `est-` = estate-crucible). The harness is
`tests/tools/equivalence.py` (its docstring documents every `case.json` key); tools document their commands in their
first 20 lines.

## One case directory

- `case.json`: `kind` (`cics`, `call`, or batch when absent), `corpus`, `program`, `program_source`, `copy_dirs`,
  the pinned `clock`, `datasets` (an input file, or `@generate` records built from the copybook), `commarea`,
  `screens`, `scenarios`; optional `linked`, `programs` (LINK targets), `subprograms`, `db2`, `port_from`.
- `evidence.json`: the `gitgalaxy-evidence/1` record (proof, coverage, mutation, oracle, provenance, approvals).
  Written by tools only (`equivalence.py run CASE --record`, `evidence.py prove CASE`); only a person approves.
  Its `verdict: "proven"` field is internal: in reports say the level (below).
- `port/`: a committed model- or hand-written port (about 40 cases). Det ports are not committed: `det_port.py`
  writes them into a work directory each run.
- `NOTICE` + `LICENSE`: the corpus licence and what was derived. Data files (`*.txt`, `seed.sql`) feed `datasets`.
- `-generated` suffix: same program with `@generate` inputs, reusing the sibling's port through `port_from`.
  Other suffixes (`-faults`, `-count`, `-linked`, `-beyond`) are extra cases of the same program.

## Shared data folders (one `<CASE>.json` per case, so PRs on different cases never collide)

| folder | what | written by |
|---|---|---|
| `det_sweep_coverage/` | per-case coverage ledger: scenarios, paragraphs, branches, `uncovered`, input fingerprints | `det_coverage_ledger.py update SWEEP` (or `ladder_refresh.py`) |
| `det_mutation/` | L5 mutation run: counts, every verdict, survivors, fingerprints. Not on main: `det_mutation.py fetch` | `det_mutation.py run` / `record` / `refresh` only |
| `det_mutation_survivors/` | each survivor's verdict (`equivalent`, `unreachable`, `undefined-by-ibm`) with reason and `tried` | a person, after `survivor_attack.py`; owner reviews |
| `infeasible_outcomes/` | branch outcomes / paragraphs no input reaches, with `family` (G C R U P) and reason | a person (`infeasible_outcomes.py add`); owner reviews |

Files straight in this directory: `det_sweep_baseline.json` (det ports not proven yet, each with its issue: a
two-way ratchet, shortened with `proof_sweep.py --update-baseline`), `det_sweep_durations.json` (shard balancing),
`facade_baseline.json`. A change to a file straight in this directory plans a full det sweep (the baseline is
narrowed to the entries changed; the durations file moves nothing). Other folders: `cics/`, `db2/`, `le/`,
`le_conditions/`, `ims/`, `mq/`, `vsam/`, `faults/` (the oracle-side C models and our stand-in copybooks; a change here
is a harness/oracle change, see the det-port skill), `estate_options/` (per-estate compiler options with sources),
`jobs/` (multi-step `"kind": "job"` cases, `tests/tools/equivalence_job.py`), `jcl/` (JCL job-flow answer keys read by
`tests/cobol_mainframe/test_jcl_*.py`; `jcl/carddemo/README.md` explains the format), `rounding/`, and the oracle images
`gnucobol.Dockerfile` / `gnucobol-db2.Dockerfile`.

## How a case moves up the ladder

1. **Add:** the det-port skill's "A new case" checklist (one program per PR, NOTICE, error-path scenarios). CICS
   command work: the cics-command-slice skill. Model ports: the porting-loop skill.
2. **Prove:** `equivalence.py run CASE` (a committed port) or `det_port.py run CASE --work DIR` (the det port).
3. **Sweep:** CI's `det-sweep.yml` runs `det_sweep_plan.py` (which cases a diff moves; when in doubt, full) then
   `proof_sweep.py --det-only --shard I/N` and ratchets against the baseline and `det_sweep_coverage/`.
   `equivalence-e2e.yml` runs the `EQUIVALENCE_E2E=1` tests in `tests/cobol_mainframe/`.
4. **Coverage (L3/L4):** the ladder-slice skill. Add scenarios, or state an infeasible outcome. A PR touching
   `infeasible_outcomes/` gets `solver-check.yml` (`branch_solver.py check`: confirmed / witness / inconclusive;
   informational only, the det sweep is the gate: a proof that reaches a stated outcome refutes it).
5. **Mutants (L5):** the survivor-attack skill. Attack first; `det_mutation.py state` refuses a verdict with no attempt.

JCL jobs (`jobs/*.json`) climb a second ladder, S0-S5: the system-ladder-slice skill, `tests/tools/s_ladder.py next`.

## Words to use (`.claude/rules/mainframe-evidence-policy.md`, `docs/language_status/definition_of_done.md`)

Report levels with counts, never "proven": L0 inventoried, L1 translated whole, L2 executed equivalent, L3 paragraph
coverage, L4 branch coverage (net of reviewed infeasible outcomes), L5 mutants accounted for. The oracle is GnuCOBOL
plus our stubs, not z/OS; IBM's manuals are the reference. A case whose callee has holes stays at L1. "Undefined by
IBM" (family U) and "practically unreachable" (family P, `PRACTICAL_CASES` only) are reported by name, never as
infeasible. Cases are written only for burned estates (`BURNED_NAMES` in `tests/tools/estate4_draw.py`).

## Commands workers run most

```sh
eval "$(python tests/tools/equivalence_env.py --shell)"          # JDK 17, corpora, PYTHONPATH for this worktree
python tests/tools/equivalence.py run CASE --faults all          # prove a committed port (--first-difference to stop early)
python tests/tools/det_port.py run CASE --work /tmp/gitgalaxy-scratch/det   # translate + prove the det port
python tests/tools/ladder_refresh.py CASE --work /tmp/gitgalaxy-scratch/lr  # sweep, ledger update, evidence, pin tests
python tests/tools/det_sweep_plan.py --files tests/equivalence/CASE/case.json   # what CI will re-prove
python tests/tools/det_mutation.py survivors CASE                 # survivors and their stated verdicts
```

Docs: `docs/language_status/det_port_design.md`, `docs/language_status/evidence_records.md`,
`docs/language_status/mutation_testing.md`.
