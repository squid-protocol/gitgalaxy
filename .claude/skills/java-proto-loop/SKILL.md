---
name: java-proto-loop
description: Prototype a "more Java, less jobol" translator stage behind GITGALAXY_DET_PROTO and get a keep / pivot signal in minutes with tests/tools/java_spot.py (a VERDICT line per run), prove all 313 cases only at milestones, then promote the stage into the Java-like profile. Use when working an issue of milestone Jobol to Java in 1 Easy Step (#47) that changes the shape of the det Java (control flow, typed data, records, idioms, ports), or when the owner asks for an experiment on the Java side.
---

Big steps, spot-checked on small samples, fully proved at milestones, harvested into normal PRs. Background and
results so far: `docs/java_like/README.md`; plan: epic #10900.

## The switch
`det/program.py` `proto(name)` reads `GITGALAXY_DET_PROTO` (comma list, e.g. `variants,ports`; `jumps` was promoted to the structured default in #10901 and needs no switch). Gate every
prototype rule on it so the default output does not move until the stage is promoted. `det_port.py`'s translation
cache key includes the variable, so switching it never reuses a stale port.
A promoted switch (`_PROMOTED` in `det/program.py`) is ON in the structured style when the variable is unset: a test
of its "off" output must set `-<name>` itself (#11208).

## The loop
```sh
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 PATH=$JAVA_HOME/bin:$PATH
export GITGALAXY_MAINFRAME_CORPORA=$PRIMARY/.mainframe_corpora
S=<scratch>/spot          # snapshots, the ledger, and a shared det_port work dir (estates built once)
GITGALAXY_DET_PROTO=<switches> python3 tests/tools/java_spot.py --root $S --label <name> --against <earlier label> [--translate-only] [cases...]
```
- Default sample: `tests/tools/java_spot_cases.txt` (13 cases: 7 with overlaying 01 records, one guard per other
  estate). Pass case names to target a stage (e.g. the programs a diagnosis says still dispatch).
- Warm: translate-only ~2 s, with proof ~1-4 min; a cold run (new estates) ~5-7 min.
- Output: `VERDICT: BROKEN | BETTER | MIXED | WORSE | NO SIGNAL` (correctness first; BETTER = typed share up with
  lines <= +10% and runtime calls / 100 lines <= +5%, or fewer dispatchers), totals, per-case deltas,
  `report.html` with side-by-side Java; every snapshot appends to `ledger.jsonl`.
- A baseline for a new sample: run it once on the code before your change (before you edit, or from a second worktree
  at `origin/main`; never `git stash`); the cache key includes the engine hash, so the two runs never mix.

## Diagnose before designing
Run `python3 tests/tools/det_dispatch_reasons.py <case>...`: it wraps `program.structurable` and prints, per program,
why it still dispatches (each GO TO classed as return / skip / ends-the-task / loop). Count programs per reason;
design for the biggest group.

## Rules
- **Soundness before shape.** Every lowering must match the dispatcher's semantics (`DetProgram.perform`: falling
  off a paragraph that ends an outer active PERFORM returns to it). Write the static condition down in the docstring
  and refuse when it is not met; the proof catches what the condition misses, the condition keeps it rare.
- Unit tests in `tests/cobol_mainframe/test_det_proto_<stage>.py`: the accepted shape, each refused shape, and the
  emitted Java (regex on the `// <COBOL>` comment plus the line under it).
- Full proof at milestones: `python3 tests/tools/det_port.py run --all-cases --work W --style structured --typed
  --groups --idiomatic` with the switch set (~1-2 h), or `proof_sweep.py --det-only --java-like --no-ratchet --work W`;
  every case before promoting. A sweep without the structured style never builds a structured-only switch (`inline`,
  `idioms`): det_port refuses it (#10911).
- A MIXED verdict is information, not failure: record it in the README table and pivot (the `variants` stage).
- Promote: drop the gate for the Java-like profile, re-run the full proof on all cases before you merge the
  promotion (unit tests missed a name collision, #11208), update `docs/java_like/README.md` and
  the issue, then file what the stage left behind.
