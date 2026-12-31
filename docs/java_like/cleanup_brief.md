# Cleanup brief: take a det port to readable, proven Java

[GitGalaxy](../../README.md) / [docs](../README.md) / [java_like](README.md) / **cleanup_brief**

For any agent (any model, any vendor) doing the cleanup pass of epic #10900: the deterministic port is ugly but right;
you make it read like Java a team would keep, and the equivalence harness re-proves every change. Skill
`.claude/skills/java-target/` is the long form for Claude Code; this page is what a model needs in its prompt.

## Inputs

1. **The det port** of the case: `python3 tests/tools/det_port.py run CASE --work W --style structured --typed --groups --idiomatic`
   gives `W/CASE/port` (the `service/` classes you replace, and `cobolrt/` and the project files you keep).
2. **The COBOL** and its copybooks (`tests/equivalence/CASE/case.json` names them), read next to the det Java.
3. **The must-not-change contract** of the program (#10921): entry points, record layouts, compared effects, what is
   not judged, byte-exact quirks and owner rulings. `brief` (input 4) appends it to `prompt.md`; `det_port.py run ... --emit-contract` writes the same
   as `W/CASE/port/contract/`. A section that says "none" or is missing is not proof that nothing is there: read
   `case.json` notes and the det port's comments for quirks and owner rulings too:
   the contract's quirk list is curated, not complete.
4. **The shared domain classes and names** (#10923): `python3 tests/tools/java_cleanup.py brief CASE --work W
   [--shared DIR ...]` writes `W/CASE/cleanup/prompt.md`, this page plus the records the case's programs use, with their
   class, field and enum names and the programs that share them. An I/O area shown with a class is read or written as
   that record: pass the object, not its fields one by one. That holds for a group only the program declares, and for a wrapper of several copybooks, whose record holds theirs. A key shown with a class (`keyed by`) is passed the same way (#10907). It also lists one adapter interface per external
   resource they use (file, queue, Db2 table, LINKed program, BMS map) with its operations: write each once, and share it. They are a seed a person reviews: edit
   `W/shared_domain/<corpus>/glossary.json` to rename, and run `brief` again.
   An enum marked "no 88" was seeded from the literals the code moves into the field and tests it against (#10907).
   Treat its values as the set the code uses today, not a closed domain: when marked open, a group that holds the
   field is also moved or passed whole, so keep the byte-exact value and let the proof decide.
5. **Worked examples:** `tests/java_targets/cbsa-inqcust/` (CICS, VSAM), `carddemo-readacct/` (batch),
   `genapp-lgucus01/` (CICS, Db2, LINK chain), each with a README and a stage map.

## Rules

- **Rules over typed records.** Domain records and an enum per status field; the program's rules in a class with no
  `cobolrt`. Bytes stay at the boundary (COMMAREA, FD records, LINK areas).
- **I/O behind a small port interface.** Each EXEC CICS / EXEC SQL / file verb sits behind an adapter that keeps the
  exact command the det port emits (a LINK stays a LINK: the cases compare LINK events).
- **Keep the contract.** Same public entry as the det port's service (`runTask`, `handleLink`, `runBatch`, ...).
  Source defects stay, made explicit and documented; a deviation needs an owner ruling, never a quiet fix.
- **A written record is a row value.** MOVEs into one FD (output) record followed by its WRITE become: build one row
  record, write it. The rules class returns the row; the codec at the boundary turns it into bytes.
- **A carried field is explicit state.** A field that some path to the WRITE does not set keeps what it last held. Hold
  it in a named field of the rules class, document it (blank before the first, if the run shows that), and never give
  it a default.
- **A fixed `OCCURS n` table is a `List` of exactly n slot records,** with an `EMPTY` constant for a slot as INITIALIZE
  leaves it (numbers zero, text spaces; INITIALIZE skips FILLER). Use `EMPTY` only where the program INITIALIZEs on
  that path; a slot it neither sets nor initializes is carried, as above.
- **Never edit the case, the harness or the det runtime to make a proof pass.** A failure means your Java differs
  from the COBOL: read the differing scenario first; a first failure is usually a byte-exact quirk the det port got
  for free (binary truncation into a small field, a carried FD value).
- Burned estates only (`.claude/rules/mainframe-evidence-policy.md`).

## The loop

Start with `java_cleanup.py brief` (input 4) and give its `prompt.md` to the model. Use one `W` for every case of an
estate, and pass each earlier case's cleaned directory as `--shared`. `prove` sees only the det port and your files. To
reuse a class, copy it into your own directory, or keep it in a directory of its own and pass that to `prove` as
`--shared` (repeat it for more than one; a later one, and then `--clean`, wins over an earlier one). The CardDemo targets
do this with `tests/java_targets/carddemo-online/port` and `carddemo-batch/port`.

Put the cleaned files in a directory laid out like a det port (`service/`, `account/`, ... under the modernized
package; see `tests/java_targets/<case>/port`) and run, after every change:

```
python3 tests/tools/java_cleanup.py prove CASE --clean DIR --work W [--shared DIR] [--first-difference] \
    [--note "what changed"]
```

It also fails when the contract's entry points are not kept. It copies the det port, drops the det files your files replace (same path; a det sibling whose name starts with yours,
such as `FooServiceParas` beside `FooService`), lays your files over it, proves the case and prints one verdict:

```
CASE iteration 3 (212.4s; replaced 2 det file(s)): NOT PROVED: fault run read-35, ABEND: COBOL `U0999`, Java `None`
CASE iteration 4 (214.0s; replaced 2 det file(s)): PROVED (16 runs)
CICSCASE iteration 2 (...): NOT PROVED: scenario bad-2 through the facade (PGM.handleLink), LINK area, (bytes): \
    COBOL `...`, Java `...` (the runTask side proves)
CICSCASE iteration 3 (...): PROVED (30 scenarios through runTask; 30 through the facade, 12 entered by a facade method)
```

The line names the first failing run (main run, a fault run, an entry run, another database environment, or a CICS
scenario), the first differing field or part with the COBOL value against the Java value, or the compiler error when the
Java does not build. A CICS case is proved twice by the one command: every scenario through `runTask`, then through the
Java facade's own entry methods; keep both entries working. `PROVED` does not cover all an entry returns: on
`cbsa-inqcust` a field changed on the object `handleLink` returns, after the task ran, still proved. Do not edit a
reply there. The full
report is `W/CASE/cleanup/proof/report.json`. For a batch case, use `--first-difference` while iterating and one full run at the end; a CICS case runs every scenario
either way (`--faults` and `--first-difference` change nothing there).
Under a `NOT PROVED`, indented `COBOL ...` lines say where the COBOL gets that value: `file:line (paragraph)` and the
statement. They come from a static lookup over the case's COBOL, copy members included, so they are candidates: nothing
traces which one ran. A field that nothing sets by name shows the group that holds it, else its declaration; a missing
record shows `COBOL line: not located` with the reason.

## Logging (feeds #10920)

Every `prove` appends a row to `W/cleanup_log.jsonl`: case, iteration, seconds, verdict, first difference, tokens,
dollars and model. `java_cleanup.py summary --work W` totals iterations to proof, time, tokens and dollars per program.

You pass no counts. In a Claude Code session the command reads them from the session's transcript:

- A row holds the API messages since this agent's last `brief` or `prove`, so **run `brief` first**. Work after the
  last `prove` is not in the log.
- `tokens_in` is input, cache writes and cache reads together; `usd` is the list price of each.
- Each agent's row counts its own transcript. Work it hands to subagents is not included.
- Keep the case name written out in the command (not in a shell variable): with parallel subagents, that is how the
  command finds its own transcript.
- Where the spend cannot be measured (another tool, no `brief`), the values are null and the printed line says why;
  `summary` counts those rows. `--tokens-in`, `--tokens-out` and `--usd` state them by hand.

## Done

`prove` says `PROVED` (for a CICS case that includes the facade re-proof: no separate run is needed), then measure with `tests/tools/java_likeness_score.py` and write the README and stage map
as in the `java-target` skill. For a target in the repo, finish with one full `prove ... --record`: it writes the target's
`proof.json`, and a pull request that changes the target's Java fails without it.
