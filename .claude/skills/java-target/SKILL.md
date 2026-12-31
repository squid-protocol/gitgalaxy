---
name: java-target
description: Write a hand-written, proven Java-like target for a translated COBOL program -- the Java we want the det translator to reach -- prove it on the program's equivalence case, measure it against the det port, and map each piece to a translator stage. Use when the owner says "make another proof / target", "what should <program> look like in Java", "how far is the translator from readable Java", or picks the next program for milestone Jobol to Java in 1 Easy Step (#47, epic #10900).
---

This is also the **LLM cleanup pass** of the plan (owner 2026-12-11, epic #10900): the det port is ugly but right, and a
model takes it to readable Java program by program while the harness re-proves every change. Log tokens, dollars
and iterations per program (#10920). A target answers two questions for one program: can its behaviour be met in clean Java (the proof decides), and
which translator stages would get the det port there (the stage map). Findings so far: `docs/java_like/README.md`.
Existing targets to copy from: `tests/java_targets/cbsa-inqcust/` (CICS, VSAM), `carddemo-readacct/` (batch),
`genapp-lgucus01/` (CICS, Db2, LINK chain).

## Pick the program
- One with an equivalence case (`tests/equivalence/<case>/case.json`) that proves on the det port today.
- A shape the existing targets do not cover (#10914 lists the next ones: a BMS screen program, DL/I or MQ, a batch
  job with SORT / IDCAMS). Size: a few hundred to ~2,000 COBOL lines per session.
- Burned estates only (repo rule `.claude/rules/mainframe-evidence-policy.md`).
- DL/I and MQ cases are ordinary cases, the ones whose `case.json` has an `ims` or `mq` block: look before writing one.
  `tests/equivalence/ims/` and `mq/` hold only the harness stubs. The next MQ target is `carddemo-codate01`
  (request / reply under CICS).

## Steps
1. **Worktree and env.** Branch `proto/target-<case>` in `$PRIMARY/../gitgalaxy-worktrees/target-<case>`; env as in
   the det-port skill (`JAVA_HOME` JDK 17, `GITGALAXY_MAINFRAME_CORPORA`).
2. **Det port** (P2 Java-like profile), for the cobolrt, the project files and the comparison:
   `python3 tests/tools/det_port.py run <case> --work W --style structured --typed --groups --idiomatic`
   (and with `GITGALAXY_DET_PROTO=variants,jumps` for the current prototype numbers).
3. **Read** the COBOL, its copybooks, `case.json` notes, and the det Java side by side.
4. **Write the target** under `tests/java_targets/<case>/port/`, laid over `src/main/java/com/gitgalaxy/modernized/`:
   - domain records and an enum per status field; the program's rules in a class with **no cobolrt**;
   - each EXEC CICS / EXEC SQL / file verb behind a small port interface, with an adapter that keeps the exact
     command the det port emits (a LINK stays a LINK: the cases compare LINK events);
   - record codecs at the boundary (COMMAREA, FD records, LINK areas);
   - the same public entry as the det port's service (`runTask` / `handleLink` / `runBatch` ...), so the harness
     and the facade drive both.
   Keep IBM-exact behaviour, source defects included (make them explicit and say so in the README). A deviation
   needs an owner ruling, never a quiet "fix" (examples: GenApp's 1900 date is kept; boundary decode on invalid
   numbers is the one ruled deviation, #10822).
5. **Prove.** One command does the overlay below and prints the first failing run and field (brief:
   `docs/java_like/cleanup_brief.md`): `python3 tests/tools/java_cleanup.py prove <case> --clean tests/java_targets/<case>/port --work W`
   (it also logs iterations and, from the session transcript, tokens and dollars since the last `brief` or `prove`, #10922: run `brief` first). By hand: copy `W/<case>/port`, drop the generated service files you replace, lay the target over the copy:
   `python3 tests/tools/equivalence.py run <case> --port <copy>`. Also the `-generated` sibling case if there is one.
   Iterate until every scenario passes; never edit the case or the harness to make it pass.
   Then run each case once more with `--record` and commit `proof.json`: `tests/tools/java_target_proofs.py` compares it with
   today's case and Java, and lists the targets whose case has grown since.
6. **Measure** with `tests/tools/java_likeness_score.py` `code_markers` on the target's `port/` and on the det
   service files it replaces: code lines, runtime calls / 100 lines, dispatch markers / 100 lines, byte-backed field
   share, methods over 60 lines.
   `code_markers` takes a directory Path, not file contents: copy the det service into a scratch dir to measure it (#10947).
7. **README** (`tests/java_targets/<case>/README.md`): layout table (file, role, uses cobolrt?), the comparison
   table, prove steps, surprises, and the **stage map**: each target piece → the det stage that does or could
   produce it, marked exists / in flight (with issue) / needs design / needs judgement. The stage map is the main
   deliverable: it updates the plan in epic #10900.
8. **Commit and push** the branch; land it through a PR into main (owner's call on timing). Update epic #10900
   and `docs/java_like/README.md` when a target changes the picture.

## A whole estate

How the 26 CardDemo programs were done (2026-12-30, `docs/java_like/carddemo.md`). One program at a time repeats the same
plumbing in every target.

1. **Shared classes first.** Pick the smallest screen and the smallest batch job as pilots. Put what every program has in
   common (session, screen, files, how a step stops) in `tests/java_targets/<estate>-online/port` and `<estate>-batch/port`,
   and prove the pilots with `prove --shared DIR`. No pilot passes, no fan-out.
2. **Brief every case serially** (`java_cleanup.py brief`): the briefs share one glossary.
3. **Group programs that look alike** and give each group to one helper, with the pilots as the example. A helper only adds to
   the shared classes and re-proves a pilot afterwards.
4. **Hard rules for every helper:** never edit a case, the harness or the runtime; no special case for a scenario; keep the
   COBOL's defects and list them; write from the COBOL, never from another company's port.
5. **Re-prove every case yourself on the final shared classes**, siblings (`-generated`, `-linked`) included. A helper's proof
   is out of date as soon as a shared class changes.
6. **Before the push:** `tests/cobol_mainframe/test_cobolrt_api.py`, and state what no scenario covers.

## Gotchas
- A first proof failure is usually a byte-exact quirk the det port gets for free (binary truncation into a small
  field, a carried FD value, an overwritten message). Read the differing scenario before changing the design.
- `java_likeness_score.py` counts a static call on any cobolrt type the tree does not declare itself; boundary
  helpers (`CobolRecords`, `Sysout`) count. Say so when quoting "runtime calls" for a target.
- Several targets at once: workflow `.claude/workflows/java-targets.js` (one agent per case, each in its own
  worktree, plus an independent re-proof).
