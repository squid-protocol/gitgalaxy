---
name: system-ladder-slice
description: Land one system-ladder slice (S0-S5, epic #8888) -- move JCL jobs of a burned estate up a rung, S1->S2 (chain proven, hand-wired, #11322) or S2->S3 (every step equal inside the generated Spring Batch job, wiring read from the JCL, #11323). Pick a blocker several jobs share with s_ladder.py, probe one job, fix the harness or model, show the new check can fail, re-measure the record, ship the PR. Holds the claim rules (what is never credit) and the traps found so far. Use for "S ladder", "S1-S4", "S2 / S3 work", "job case", "forged job", "chain proof", #8888, #11322, #11323, or a worker brief that names them. The per-program L0-L5 ladder is `ladder-slice`.
---

The unit is an operating JCL job, not a program. Rungs and bars: `docs/language_status/definition_of_done.md`. Burned estates
only; report levels with counts, never "proven" alone. The oracle is GnuCOBOL, stubs, models and Db2 for Linux, not z/OS
(`.claude/rules/mainframe-evidence-policy.md`).

## 0. Environment (from a worktree)

```sh
PY=/srv/storage_16tb/projects/gitgalaxy/venvs/selfscan/bin/python; export PATH=$(dirname $PY):$PATH
eval "$($PY tests/tools/equivalence_env.py --shell)"; $PY tests/tools/equivalence_env.py --check
```
Without this a run compiles with the box's default Java and fails for no visible reason.

## 1. Pick a blocker, not a job

```sh
$PY tests/tools/s_ladder.py next          # every operating job below S3, grouped by what blocks it
$PY tests/tools/s_ladder.py show JCLJOB   # one job: rung, blocker, cases
```
One harness change should lift a whole group: comparing alternate-index paths lifted CARDFILE, TRANFILE and XREFFILE. Then:
- `gh pr list --search "JCLJOB"` and the epic's latest comments: a group in an open PR is taken.
- Leave the `unprovable` groups alone. An `assumed` job moves only when an IBM statement or a z/OS output settles its
  register entry, never by a better guess.
- Read the JCL member, its procs and the job case's `notes` before the harness code. The blocker is often in the notes.

## 2. Probe one job before writing code

```sh
$PY tests/tools/s2_job_proofs.py --case CASE            # S2: its chain, hand-wired
$PY tests/tools/s3_job_proofs.py --job JCLJOB --reuse   # S3: the chain, then the generated job
$PY tests/tools/equivalence.py run CASE --keep DIR      # the full report: DIR/report.json
```
If the probe shows a different blocker from the one listed, say so and re-plan. Three ways a job earns S3:

| The job | Route |
|---|---|
| runs a COBOL program | `forged_job` {job, step, config, dds} on the program's step of the job case (Db2 steps too) |
| runs utility steps BEFORE the program | the same, plus `whole_job` {starts, writes}: one launch, each earlier step's records and return code compared (`carddemo-job-tranrept`); IDCAMS DELETE / DEFINE steps go in `defines`, install placeholders in `tokens`, the JCL's PARM in the step's `parm` (`cbsa-job-bankdata`) |
| is one IDCAMS step's worth of utilities | nothing to write: `equivalence_forged_utility.py` derives the spec from the case |
| is any other utility-only job (a proc, DFSORT) | a `tests/equivalence/jobs/CASE.forged.json` spec |

## 3. Fix it, and show the check can fail

- Fix the harness or the model for the class, not for the job. A job name in harness code is wrong.
- **Every new kind of comparison ships with a test that breaks it on purpose.** The alternate-index comparison has one that
  skips `BLDINDEX` and must see nothing. A check nobody has seen fail is not evidence.
- When you lift a refusal, grep the tests for the old rule (`grep -rn "is_refused" tests/`) and change it in the same commit:
  the pinned Db2 refusal turned the S3 round 2 gates red.

## 4. What is never credit

- As proven: a step that ran on an ASSUMED behaviour (the jobs the owner named are counted apart, see the last section). At all: a `model_only` / `cobol_only` step, or a program step run as the harness's stub.
- An authored variant of the JCL. CREASTMT as shipped fails its SORT on z/OS (ICE043A); its padded case proves the variant.
- A job with a step nobody ran. Say which step; do not drop it from the list.
- An empty output that is equal to an empty output, unless the job is meant to write nothing.

These are allowed, and the PR says so in its Limits: made-up input the estate does not ship (`made_up`, needs the owner's
ruling), install tokens given placeholder values, a data set staged empty because the JCL takes it as existing, a file of one
record (its key order is not exercised), SDSF steps assumed on both sides (register X79).

## 5. Re-measure

```sh
$PY tests/tools/s3_job_proofs.py --reuse                                              # while iterating
bash tests/tools/box/heavy-run.sh $PY tests/tools/s2_job_proofs.py --write            # only when an S2 job or case moved
bash tests/tools/box/heavy-run.sh $PY tests/tools/s3_job_proofs.py --write            # the committed record
```
The committed record is a full re-measure: no `--reuse`. An engine or harness edit reruns every case anyway
(`s_ladder_runs.py` lists what the key covers). Diff the record against `origin/main`: a job that dropped out is a finding, not
noise. S3 counts only S2 jobs, so record S2 first.

One session writes the records. Probing blocker groups can fan out to subagents; two PRs that both rewrite
`s2_job_proofs.json`, `s3_job_proofs.json` or `s4_cycle_proofs.json` conflict, so land them one after the other.

## 6. PR

```sh
$PY tests/tools/pr_gates.py --fast; $PY tests/tools/pr_gates.py --ratchets
$PY tests/tools/pr_ship.py N      # push, wait for the runs, mark ready, watch; never merges
```
- Wait for both gates before the push that you mark ready. A push to a PR that carries `shepherd:merge` drops the approval and
  cancels its CI; only a maintainer re-adds the label.
- Body: counts before and after per estate, the jobs with what was missing, Limits (above), what is still not at the rung and
  why, "Part of #11323" (or #11322). Update the epic's counts only from the committed record.

## 7. Traps

- A generated-runtime change (`det/cobolrt/`) is a public API: `cobolrt_api.py generate --promote-used`, and keep the old
  signature as an overload. `pr_gates.py --only affected` runs its test first.
- A submitted job (INTRDRJ2) counts for its submitter (INTRDRJ1) only when the generated submit launched it: the spec's
  `submitted` jobs are never started by the Spring driver.
- An `ibm_stops` job needs `cond_jcl` and one `whole_job` launch: the steps IBM bypasses are read from the JCL, then held to it.
- A cycle's load jobs need no spec: `equivalence_forged_utility.derive_cycle` reads them. A shipped EBCDIC file reaches a
  program or task through a feed with `"recode": "cp037"`, text only.
- "S2 (assumed)" is only for the jobs in `s2_job_proofs.ASSUMED_CREDIT`, each by the owner's ruling.
  They reach S3 and S4 "(assumed)" by the same tests as a proven job; whatever reads their output is assumed too.
- TRANREPT's case leaves out the job's first (unload) step, so its program step cannot credit the job alone.
- BANKDATA's JCL asks for 10,000 customers; its case runs a smaller PARM, and the generated job passes the JCL's.
- DB2 DDL jobs (GENADB2, HCZMDB2) need z/OS-only clauses (STOGROUP); the DSNTIAD stub runs no SQL.
- Text output differing only in how a DATE or DECIMAL prints is a reference-side format gap: fix it by column type.
- A step failing IEF212I in the generated job wants its DISP=SHR data set staged (`empty`), as the chain case does.
- A utility step run as a slice of a job still takes the whole job's JCL as `written_by`: a record length may be stated only
  by a step outside the slice (#12526).
- A job case for a JCL with a step the generated job does not do names it in `assumed_steps`. Never add the job to
  `ASSUMED_CREDIT` for this (#12537).
- An IDCAMS job step that ALTERs a cluster it did not define needs `inputs` with `"preloaded": true` on the DD, and
  `renamed_to` to compare its records (#12537).
- A job case whose first step is an IDCAMS step has no `case.json` there: put `"corpus"` on the job JSON, or
  `s2_job_proofs.discover_job_cases` skips the case silently (#12589).
- The batch forge's `steps.ended` serves both ICE043A and ICE222A: a change to it reaches the CardDemo CREASTMT proofs
  (`test_forged_spring_nightly_8886.py`, #12602).
- A change to `tests/tools/equivalence_job.py` makes the `affected` step of `pr_gates --fast` run the job and crucible Java
  proofs (54 minutes on 2026-12-30): start it early with `bg-job.sh` (#12617).
- `equivalence_job.py` is a library with no CLI (running it exits 0 and does nothing): run a job case with
  `equivalence.py run <job case>` (#12759).
- A mid-chain Db2 step in a job case needs an equivalence case whose `job` is that JCL job (#12759).
- A new job case needs `s2_step_accounts.py --write` (`tests/fixtures/s2_job_steps.json`) as well as
  `s2_job_proofs.py --case` (#12751).

## S4: a cycle

A job case with `"cycle": true` mixes batch jobs and online tasks over the same data. Each task states `cics.shows` (with no
screen, `cics.replies`: what the queue message it left holds). An IMS database passes by `feeds` `"IMS <DBD>"`, a Db2 table by `"DB2 <SCHEMA.TABLE>"`; the batch
steps run through their generated jobs (`forged_job`, or a `.forged.json` beside the case). Record it with
`$PY tests/tools/s4_cycle_proofs.py --write` after S3: only an S3 job can be credited.
A cycle crosses both ways. Only GenApp and Example Health may use `"one_way": true` (batch to online; owner ruling 2026-12-24): they
ship no batch job that reads online data. A DSNTIAD step names its tables in `leaves`.
**S5, the all-Java cycle** (owner ruling 2026-12-24): `"java_chain": true` on the cycle, so each Java step reads what the Java step
before wrote. The same `--write` run records it. A new cycle sets the key; a step kind it cannot carry is refused by name.
A step that runs our own variant of the JCL carries `"authored": "<how it differs>"` and a job name the estate does not have
(`CREASTMT-PADDED`): nothing at or after it is credited (`carddemo-job-s4-business-day`).
Nothing in CI runs a cycle: when a step case's inputs change, re-run the cycles that use it (#11884 left one stale).
