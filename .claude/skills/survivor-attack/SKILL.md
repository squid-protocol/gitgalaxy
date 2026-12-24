---
name: survivor-attack
description: Work surviving det-port mutants by attacking them first -- rank the likeliest wrong verdicts, let the port settle what its text can, get one mutant's packet, try inputs on the real COBOL oracle, keep what kills, and state a verdict only for what held. Use for any L5, mutation survivor or `det_mutation.py state` work, and before writing `equivalent` or `unreachable`.
---

The runs are not on main: `python tests/tools/det_mutation.py fetch` first. Nothing here is owed by a PR: L5 floats
(evidence policy §13), so this is work you choose in order to raise a case, never a fix for red CI.

A survivor means no test tells the mutant from the port. Start from "the tests are too weak", not "the mutant is harmless".
The job is to make the tests harder. A verdict is what is left when the attack fails.

**Why this exists.** A confident reason is cheap and an input is not, so reasons alone drift toward "harmless". Spot
checks have found stated verdicts that a new input killed. A confident reason is not evidence.

## The loop

Work in a directory outside the repo. Every proof goes through `tests/tools/box/heavy-run.sh`. `try` needs a fresh `--work` DIR each run (FileExistsError otherwise). A one-JVM direct-mode mutation run must set `prefix_x6` on kept scenarios, else every mutant of a case with an X23 scenario is judged killed (#8513, #8807).

```bash
python tests/tools/survivor_attack.py next CASE --limit 20           # the likeliest wrong verdicts first
python tests/tools/survivor_attack.py facts CASE --work DIR          # what the port's text and the COBOL settle, no proof
python tests/tools/survivor_attack.py packet CASE ID --work DIR      # the Java, the COBOL's path, hints, the input format
python tests/tools/survivor_attack.py try CASE ID,ID --inputs I.json --work DIR
python tests/tools/det_mutation.py state CASE TRIAGE.json --attempts DIR/attempts.json
python tests/tools/survivor_attack.py lint [CASE ...]                # committed reasons `state` would refuse today
```

1. `facts`. It settles code no entry point of the program reaches, and constants nothing reads. With the `solver` extra
   it also settles an `unreachable` verdict whose reason says a paragraph is never reached when `branch_solver.py`
   finds no input that enters it, and prints the stated reasons it questions (an input does enter the paragraph).
   A questioned reason is read and attacked, never dropped on the solver's word. It also settles a mutant of a Field
   declaration (`fNN_X = Field.kind(s_REC, offset, length ...)`) when `branch_solver.py fields` finds no reachable
   statement that uses X (`solver-unread`: the accessor never runs). Believe `facts` only for that.
2. Take the rest in `next` order. Read the packet, then read the COBOL: the Java is one reading of it.
3. Write inputs that make the original and the mutant differ, aimed at the first place they diverge. Aim one input at
   several mutants when you can: `try` proves the port once.
4. Act on what `try` says:

| Result | What it means | Do this |
|---|---|---|
| `killed` | The input tells them apart | Add the input to `tests/equivalence/<case>/case.json` and keep it |
| `survived` | This input did not | Try the next idea: at least two different ones before giving up |
| `port-differs` | **The port is not equal to the COBOL** | Stop. This is a real finding: report it |
| `refused` | The oracle would not run it | No information. Read why, change the input |
| `stillborn` | The mutant does not compile | It is not a mutant. Move on |

5. Only then state a verdict, with the attempts file.

## The verdicts

| Verdict | Means | Counts as accounted |
|---|---|---|
| `equivalent` | No input of the program can make it show anything different | Yes |
| `unreachable` | No input **of the program** gets there | Yes |
| `case-gap` | An input the case lacks would kill it | **No: open** |
| `harness-gap` | Behaviour changes where the proof does not compare | **No: open** |

**An open gap is a good result.** It says exactly what the proof misses. Stating `case-gap` when you could not kill a
mutant in the time you had is honest. Stating `equivalent` to get the program to L5 is not. Never choose a verdict to
reach a level. If a program does not reach L5, report that.

## What does not make a reason

`det_mutation.py state` refuses the first of these (`survivor_attack.py lint` lists committed reasons it would refuse
today: re-attack those). The rest it cannot see, so they are on you.

- **What the tests do.** "Never called by the test runner", "the harness passes a DTO", "no scenario reaches it". Those
  are the definition of `case-gap` and `harness-gap`.
- **The caller you can see.** Programs are entered in more ways than this case shows. "Top-level, no link area" fails
  when another program XCTLs there with a COMMAREA.
- **A value you assume is fixed.** A text that looks impossible may be an install-time value, such as a URIMAP path.
- **"The next statement overwrites it", unread.** Check every path. A deleted EIBRESP store left the old NORMAL in place,
  and a later IF read it.
- **Reasons copied across many lines.** Each mutant gets its own reason. The same text on 100 survivors is 100 unchecked
  claims unless `facts` settled them.

## The usual kills

| Line looks like | Try |
|---|---|
| A response store (`EIBRESP`, `respond`) | Plan a `faults` entry, then find the later IF on the value |
| COMMAREA bytes (`linkArea`, `caBack`) | A `{"hex": ...}` field value; a longer or shorter area; entry from another program |
| A length or limit | Exactly the limit, one over, empty |
| A text scan (`tally`, `inspect`) | A value holding the searched text; install values are inputs too |
| A condition | The boundary value where the two branches split |

## After a kill

Add the input to the case, then re-run the ledger with `det_mutation.py run CASE --work DIR`, because a changed
case re-judges its survivors. Match the ledger's sample: `--sample 0` (every mutant) only for a full-sample ledger (`chosen`
is every in-scope mutant), no flag for one cut at the default 150. The wrong choice rewrites the ledger at another sample
(#11141, #11162, #11182). A stated verdict the new input kills makes `check` fail: remove that entry, the claim was wrong.

- A new kill in the harness (not the case) never re-judges old survivors: `refresh` only renews the `harness` fingerprint.
  Run `det_mutation.py rejudge CASE ... --match REGEX --work DIR`, matching the lines the new check sees (#11612);
  `--drop-refuted` removes the stated claims those kills disprove.
- Editing a `det_mutation_survivors` note does not stale the run: the report applies the notes when it is read.
- An empty `commarea_hex` is refused by the harness (EIBCALEN 0 = no COMMAREA), and one refused input makes `survivor_attack.py try` report every mutant refused: read `baseline.log` in the attacks dir; delete `attempts.json` between `try` runs if batches should not merge (#8389).
- `survivor_attack.py facts` re-settles only what main already states: check the ledger before counting it as yield (#8047).
- Check main first (`git fetch`, `git log HEAD..origin/main`) before redoing a slice a handoff calls "never pushed": #7955's redo duplicated #8007.
- A derived pattern like `s_{storage}` is vacuous when the captured storage name already starts with `s_`; detector test snippets need `public` methods, else a private uncalled method settles as `no-entry-path` first (#7955).

## Traps

**`try` inputs.** One refused input refuses the whole batch: read `attacks/<ts>/baseline.log` (and the `bg-job.sh` log).
- An injected fault that fired on neither side is `refused` (no information), not `port-differs`; one that fired on one side only is still `port-differs` (#10984, #9630).
- A name is new, lowercase kebab-case (#9467). `"aid": null` is rejected, so a mutant that differs only on a null AID
  cannot be killed.
- A fault's command is hyphenated (`RECEIVE-MAP`) and needs `map`; it takes no MAPFAIL. A fault needs an IBM RESP2 value,
  and a command with no RESP cannot be faulted (#7692, #9255).
- A fault fires only if its command is reached (RETURN IMMEDIATE with a terminal never runs WRITEQ TS): use a no-terminal
  scenario and check `faults fired` before reading `port-differs` (#9093).
- One input that breaks the java-facade leg shows every mutant as `port-differs` (#9098).
- A scenario's `"device"` overrides the case-level one: `"3270"` makes RECEIVE return NORMAL, not the LUTYPE2 EOC, and can
  kill mutants the EOC path hides. A fault `resp` must be a name the harness knows (`ec.CICS_RESP`) (#11133).
- HCDEED (`cruc-hc-deedit-uctranst`): a U-mode input on a terminal other than ZZZZ needs the `INQ-TERMINAL` 4 and
  `SET-TERMINAL` 4 TERMIDERR faults, or the port refuses the whole batch and every mutant reads `port-differs` (#11141).
- `--inputs` is a plain JSON array; a `{"scenarios": [...]}` object fails with `'str' object has no attribute 'get'`
  (#11179).
- A named-counter program needs a scenario whose `counters` already hold its names, or a mutated pool or counter name
  survives every proof (#11182).
- A CICS program with no named COMMAREA field refuses typed inputs: use a non-empty `commarea_hex` (#9110). A
  `commarea_length` above the layout or the COMMAREA is refused too: `commarea_hex` for long areas (#9615, #9669).
- Avoid 0x85 bytes in link-area inputs while `DetCics.commareaIn` does not round-trip them (#9666).
- `survivor_attack.py screen` fails the baseline Java build on the cruc-pc estate: use `try` (#9255).

**Ledgers.**
- `det_mutation.py state` adds verdicts and keeps stale ones for mutants that no longer survive: prune them (#11174).
- A sister case's reason is matched by Java text, so it can cross programs (wrong class name, a false "no DFHCOMMAREA"):
  restate it per file, re-check class names, literals and line numbers, and pair sister mutants on (file, operator,
  normalised text, ordinal) (#11172, #11174).
- `det_mutation.py sibling` judges only current survivors, so it cannot retract a recorded sibling kill: do a full `run`,
  then `sibling` (#11162).
- A new scenario that closes a harness gap can also kill mutants stated `equivalent`: `det_mutation.py run CASE
  --sample 0` and drop those entries (`record` exits 1 until you do, #10968). That run also drops a sibling case's kills:
  re-run `det_mutation.py sibling CASE SIBLING` after it (#10982).
- `live_methods` follows calls by name: anything the runtime calls back (an override, `this::name`) must be a root, or
  "dead method" is a false unreachable verdict (#10970).
- `det_mutation.py refresh` requires `--work DIR`. A translator line move or a stale ledger leaves survivor ids wrong
  (`facts` then raises IndexError in `dead_after_throw`): `refresh --run-moved` first, and before trusting an L5, since
  the table and `stale-check` can read clean (#7767, #9481, #9666).
- A committed ledger can predate the generator: `det_mutation.py run CASE --sample 0` before taking ids from it (#9098).
- A kill carried forward by `det_mutation.py refresh` can be stale: a full `run --sample 0` of a changed case may show the mutant
  surviving (#11046). A case change can also redraw the sample: filter verdicts prepared for the old survivor list and attack
  the new ids (#11052).
- A verdict calling a `handleTransaction` facade mutant unreachable may only mean no scenario used `plain_entry`: after adding
  one, rerun the full mutation run and drop what it kills (#11055).
- After hand-dropping killed entries, `det_mutation.survivors_sha` renews the survivors fingerprint without a ~2 h
  refresh (#8306). A new survivors JSON must be `git add`ed before `check` passes (#9494).
- A `sibling` run counts a timeout as a kill: read the verdict mix in `<work>/<sib>/mutation.json`; re-apply with
  `apply_sibling` if timeouts hit dead code (#9523).
- `prove-mutant`: read the case kind in `case.json` before choosing the case (#7782).
- A reason that mentions tests, the harness or scenarios is refused, and so is "not exercised" on a fully covered
  program: cite the runtime fact, or name the output the proof does not compare (#9093, #9485).
- `facts` gets the solver without touching the venv: `pip install --target <scratch>/z3pkg z3-solver` and append it to
  `PYTHONPATH` (#9350).
- `survivor_attack.py try` takes one `parm` input per invocation, `based_on` as an int and a fresh `--work` dir each time;
  never print an entry of `det_mutation/*.json` (#11258, #11579).

## Batch cases

A batch case is one job step, so `try` changes that step instead of adding scenarios. `packet` prints the input
datasets with their layouts and first records, the `@generate` fields, SYSIN / PARM, and a fault plan to copy. Each
input in INPUTS.json has a `name`, a `why`, and exactly one of:

| Key | What it changes |
|---|---|
| `"dataset": DD, "based_on": N, "set": {FIELD: value}` | Appends a copy of record N with those DISPLAY fields changed (a keyed file needs a new key) |
| `"generate": {DD: {"fields": {FIELD: {"values": [...]}}, "records": N}}` | Replaces those fields' generator specs on a `@generate` dataset (binary records, as PAUDBLOD's) |
| `"sysin": "..."` / `"parm": "..."` | Replaces SYSIN / PARM (one of each per `try`) |
| `"fault": {"plan": [{"dd": DD, "op": "READ", "nth": 1, "status": "NN"}]}` | Runs a fault run beside the main run |
| `"fault": {"plan": [], "sysin": "...", "ims_seed": {DBD: {"insert": [...]}}}` | The fault run states its own SYSIN and IMS records (`equivalence_ims.py`); `plan` may be empty then |

All the inputs of one `try` go into the same run. A record that makes the step ABEND early hides everything after it:
aim at paths the run continues through, and use a `fault` for an error path. The kill is kept by copying the record,
SYSIN or fault from the trial case `try` prints into `tests/equivalence/<case>/case.json`.

## What `check` refuses in a PR

`det_mutation.py stale-check --vs origin/main` (a PR gate) refuses, for the survivor notes a PR writes (and nothing
else: it never asks for a note or a level):

- An `equivalent` / `unreachable` verdict with no attack on record.
- **One reason on many lines.** The same wording (numbers, quoted code and method names aside) on more than 10 Java
  lines of a case, unless each entry has an attack or a `facts` settlement in `tried`. `state --attempts` now records
  the attack for a `case-gap` too, so an honest "these inputs did not separate it" is kept.
- **"Unexercised" on code the proof runs.** A `case-gap` / `harness-gap` saying the code is not exercised or not reached
  when the ledger says the proof covers every paragraph. A survivor on code that runs means the proof does not compare
  some output, or no input separates the two: name which. A claim about one branch stands while branches are left
  uncovered, if it names the branch.

**An unstated survivor is already open.** You do not owe a reason for a survivor you did not attack. Leave it out of
the survivor file rather than writing a stock sentence for it.

## Report

Say how many mutants you attacked, how many died, which inputs you added, and what stayed open. Kills are the result.
A PR that only adds verdicts and no input needs a reason in its body why no attack worked. When a run changes a
program's L5 (a sample replaced by a full run, a verdict withdrawn), say so in the PR's first line.
