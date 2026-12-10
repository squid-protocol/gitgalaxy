# CardDemo job-flow case (#7065, slice 3 of #4891)

[GitGalaxy](../../../../README.md) / [tests](../../../README.md) / **equivalence/jcl/carddemo**

Expected run / bypass answers for the CardDemo jobs that carry an EXEC `COND=`, in `scenarios.json`.

## Basis

IBM z/OS MVS JCL Reference (SA23-1385), EXEC `COND` parameter: the step is bypassed when `code op rc` is true; without a
stepname every preceding step is tested; a bypassed step tests false (assumption A1, named in `scenarios.json`). Each
scenario's `basis` says which rule decides it. The answers were written from that text and the job text before
`gitgalaxy/core/jcl_flow.py` ran on them (level-estate policy: data first). The IBM pages were not re-fetched when writing.

## Reading it

* `jobs[].scenarios[]`: `given` is each step's `{"rc": n}` or `{"abend": code}`; `expect` is `run` / `bypass` per step.
* Each member is pinned by `sha256`; the test reads it from the mainframe corpora (`GITGALAXY_MAINFRAME_CORPORA`) and
  skips when the corpus is absent. The shape checks need no corpus.
* `expanded_jobs[]` is the same shape for a job whose procedure call is read expanded, with the steps named
  `CALLSTEP.PROCSTEP` (CICCMP calling BUILDONL, 7 answers; BATCMP calling BUILDBAT, whose `COND=(8,LT,COMPILE)` names a step of the same call, 8; BMSCMP calling BUILDBMS, no COND or IF, 4); `procedures` pins each member. The test supplies
  `samples/proc/BUILDONL.prc` as the member of the job's JCLLIB ORDER library (a stand-in for that library).
* `not_modelled` names every other COND member with its reason; the test sweeps the corpus so a new one cannot go unlisted.
* `not_refused` names what this case leaves out and nothing refuses: `job_flow` records `TYPRUN=SCAN` on the JOB row,
  but `jcl_flow` and the forged job do not act on it.

## First-time result

2026-11-04, engine commit `dc9dbf10e`: `JclFlow` reproduced all 34 scenarios (8 jobs) on the first run; no disagreement.
Afterwards this is development data.

2026-12-10, BATCMP (8) and BMSCMP (4) expanded steps: written from the job and procedure text and the COND rule before any run; `JclFlow` and the forged job reproduced all 12, no disagreement.

2026-12-03, CICCMP expanded steps: the 7 answers were committed before any run; `JclFlow` and the forged job (from a
scan of the two members) then reproduced all 7. `measured.json` still counts the 34 `jobs` answers only.

## The generated Spring Batch jobs (#4891 slice 1)

`tests/cobol_mainframe/test_jcl_forged_job_carddemo.py` runs the same 34 answers against `BatchForge`'s output: it forges
each job from the real `job_flow` rows, reads the step order and each step's COND back from the generated `<Job>JobConfig`,
and decides run / bypass with the forge's own `JclConditions` Java (compiled with javac) in `JclSteps.guarded`'s order; an
abend stops the job, as JCL's flush does with no EVEN / ONLY. First run, 2026-11-20: 34 of 34 agree, no disagreement.
Stand-in skeletons make each job an "application" job (the forge generates none otherwise); a PROC call is one step (A5), so
those 34 do not exercise the forge's `CALL.PROCSTEP` splice (CICCMP's 7, in `test_jcl_flow_carddemo_case.py`, do). Not run: the Spring `guarded` body (pinned by text),
DD binding, gdg, restart.
