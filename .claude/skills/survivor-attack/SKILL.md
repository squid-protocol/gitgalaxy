---
name: survivor-attack
description: Work surviving det-port mutants by attacking them first -- rank the likeliest wrong verdicts, let the port settle what its text can, get one mutant's packet, try inputs on the real COBOL oracle, keep what kills, and state a verdict only for what held. Use for any L5, mutation survivor or `det_mutation.py state` work, and before writing `equivalent` or `unreachable`.
---

The runs are not on main: `python tests/tools/det_mutation.py fetch` first (until then `survivor_attack.py facts`
reads "0 of 0 survivors"). Nothing here is owed by a PR: L5 floats (evidence policy §13), so this is work you choose in
order to raise a case, never a fix for red CI.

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

   `try` runs only the inputs you propose, not the case's scenarios, so `survived` does not show that the case misses
   the mutant. One `port-differs` is the harness's own refusal: a `link_entry` input whose task RETURNs a TRANSID or
   COMMAREA (INVREQ at a LINKed level). Change that input.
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

`det_mutation.py state` refuses the first two of these (`survivor_attack.py lint` lists committed reasons it would refuse
today: re-attack those). The rest it cannot see, so they are on you.

- **What the tests do.** "Never called by the test runner", "the harness passes a DTO", "no scenario reaches it". Those
  are the definition of `case-gap` and `harness-gap`.
- **What our instrument does with the value.** "The stub uses the interval only when it is -1", "no output carries it",
  "the proof does not compare it" describe the harness. If the value leaves the program (a command option, an MQ or DL/I
  argument, a map byte), the change is real and this is a `harness-gap`: make the harness record it. Four MQGMO-WAITINTERVAL
  mutants stated `equivalent` this way died the day the stub recorded the interval (#12118). "Not compared" is fine beside
  a fact about the program: "GETSCODE references no EIBDATE, and DFHEIBLK is not compared".
- **"The facade is never called."** The case's kind is not the program's: a typed or LINK entry reaches it (table below).
  Notes saying so on `lastLinkBytes` were disproved in COUSR01C, COUSR02C and COUSR03C.
- **A space in a map attribute byte.** SEND MAP treats only X'00' as "not sent"; a space is a value and is sent. A map the
  program never cleared separates such mutants (26 stated claims died, #12112, #12117).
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
| `in_X()` / `fill_X()`, a null-DTO test, `lastLinkBytes`, a facade's program name | Another entry: the next table |

**Entries.** COMMAREA bytes overwrite every field a DTO maps, so a case that only passes bytes cannot kill a typed-caller
mutant (#12058). Scenario keys of a CICS case, and a call's `via`:

| Key | Enters by | Kills |
|---|---|---|
| `"dto_entry": true` | the typed COMMAREA alone, no bytes | copy-in and write-back of typed fields |
| `"plain_entry": true` | `handleTransaction(transid, request)`, no bytes | that overload; the object written back to the caller |
| `"link_entry": true` | `handleLink(request, area)` on a case that is not `linked` | the bytes handed back (`lastLinkBytes`) |
| a sibling case with `"linked": true` | `handleLink(request)`: only this reaches it | a wrong program name there (#12066) |
| `"via": "dto"` on a call case's call | the DTO alone | a called subprogram's `in_X()` / `fill_X()` (#11947) |

- A `dto_entry` COMMAREA holds only the DTO's own fields; a private tail there reads `port-differs` (#11919). State scalar
  items: OCCURS items can turn the whole batch `port-differs`, so attack a table in its own batch (#11880, #11932).
- `plain_entry` compares the written-back object, except on a `bounds_refused` path (#11987).

## Group-typing glue (`pack_` / `unpack_`, #12394)

Since #12291 every program copies its typed fields into byte storage and back (`pack_<group>()` / `unpack_<group>()`),
and most new survivors sit in that glue. `facts` settles these classes from the port's text alone; let it run first:

| Glue mutant | Settled when |
|---|---|
| a write in `pack_G`, or a `pack_G();` call deleted | every call of `pack_G` is followed at once by a MOVE that writes all of G (`MOVE FUNCTION CURRENT-DATE TO WS-CURDATE-DATA`) |
| a write of a field that never changes | the field only ever holds spaces / zero and nothing but the pack helpers writes the storage (a program that builds a fresh COMMAREA) |
| a deleted write of a carried field | the field is set only from its own bytes, and the storage changes only by pack helpers and by `pack_G(); MOVE ... TO G; unpack_G();` |
| a `putText` made longer | the field always holds exactly its width: `putText` pads nothing, so the same bytes are written |
| an `unpack` read made longer | nothing reads the field but `putText` into items of its own width |

What is left is usually a real blind spot: scenarios that leave the fields a program carries through blank. Try
`tests/tools/commarea_fill.py run CASE --work DIR` first: a copy of each COMMAREA-passing scenario with every unset field
filled full width, values unlike their neighbours, attacked against the open survivors; `--apply` keeps the scenarios
that killed. A fill the port gets wrong is a port gap found: read it, never keep it. A file record (`SEC-USER-DATA`
packed before a READ) is not a COMMAREA value: attack it with a record or a `faults` entry.

A mutant on a record's filler or type pack / unpack needs a record whose filler is not blank, committed in the case's
dataset file (#12447).

A generated READ packs the typed fields into storage before reading, so a failed first read with no INVALID KEY shows
the fields' initial literals. A mutant of such an initial literal is killable with a first-read fault: do not state it
`equivalent` (#12501). This needs a VALUE literal; an item with no VALUE clause falls under "After a kill" below.

A scale mutant on a corpus field that is zero in every record needs an added record, not another fault (#12511).

## After a kill

Do not add a scenario for a kill that needs the initial content of an item with no VALUE clause: it rests on register L3
(ASSUMED), not on anything the program or IBM says (#12308).

Add the input to the case, then re-run the ledger with `det_mutation.py run CASE --work DIR`, because a changed
case re-judges its survivors. Match the ledger's sample: `--sample 0` (every mutant) only for a full-sample ledger (`chosen`
is every in-scope mutant), no flag for one cut at the default 150. The wrong choice rewrites the ledger at another sample
(#11141, #11162, #11182). A stated verdict the new input kills makes `check` fail: remove that entry, the claim was wrong.

- A new kill in the harness (not the case) never re-judges old survivors: `refresh` only renews the `harness` fingerprint.
  Run `det_mutation.py rejudge CASE ... --match REGEX --work DIR`, matching the lines the new check sees (#11612);
  `--drop-refuted` removes the stated claims those kills disprove.
- **When the harness starts comparing something new, re-judge the notes that said nothing compares it**, in every estate:
  grep `det_mutation_survivors/` for the field or option, then `rejudge`. Nothing does this for you (#11696, #12118).
- Editing a `det_mutation_survivors` note does not stale the run: the report applies the notes when it is read.
- An empty `commarea_hex` is refused by the harness (EIBCALEN 0 = no COMMAREA), and one refused input makes `survivor_attack.py try` report every mutant refused: read `baseline.log` in the attacks dir; delete `attempts.json` between `try` runs if batches should not merge (#8389).
- `survivor_attack.py facts` re-settles only what main already states: check the ledger before counting it as yield (#8047).
- Check main first (`git fetch`, `git log HEAD..origin/main`) before redoing a slice a handoff calls "never pushed": #7955's redo duplicated #8007.
- A derived pattern like `s_{storage}` is vacuous when the captured storage name already starts with `s_`; detector test snippets need `public` methods, else a private uncalled method settles as `no-entry-path` first (#7955).

## Traps

**`try` inputs.** One refused input refuses the whole batch: read `attacks/<ts>/baseline.log` (and the `bg-job.sh` log).
- `RETURN ... LENGTH` above the DTO size makes `DetCics.commareaOut` return the packed bytes and ignore the DTO, so a
  mutant in an `out_` / `fill_` setter on that path cannot be observed (#12545).
- An ROR mutant in an AID if-chain affects every later key (PF21's also sends PF24 to PFK09): try those keys before
  stating it `equivalent` (#12545).
- An injected fault that fired on neither side is `refused` (no information), not `port-differs`; one that fired on one side only is still `port-differs` (#10984, #9630).
- A mutant that reads the second file status byte as the first is killed only by a fault status whose second digit is 0
  and first is not (`30`, not `35`) (#12775).
- A name is new, lowercase kebab-case (#9467). `"aid": null` is rejected, so a mutant that differs only on a null AID
  cannot be killed.
- A fault's command is hyphenated (`RECEIVE-MAP`) and needs `map`; it takes no MAPFAIL. A fault needs an IBM RESP2 value,
  and a command with no RESP cannot be faulted (#7692, #9255).
- A fault fires only if its command is reached (RETURN IMMEDIATE with a terminal never runs WRITEQ TS): use a no-terminal
  scenario and check `faults fired` before reading `port-differs` (#9093).
- One input that breaks the java-facade leg, or makes the unmutated port stop, shows every mutant as `port-differs`: keep a
  risky input in its own batch (#9098, #12089).
- `survived` with `0/0 events equal` in `attacks/*/baseline.log` is no attack: both sides stopped at once (#11984).
- `det_mutation.py rejudge` skips a case whose ledger entry is stale, a changed `case.json` included: attack the new input
  with `try` under a scenario name the case does not have yet (#12339).
  Or run `det_mutation.py refresh <case>` first: it drops the survivors that now die (#11954).
- `det_mutation.account` / `orphaned` need `det_mutation.py fetch` first and entries from `det_mutation.load`: a raw
  ledger file reads as empty (#12308).
- "`ID` is not a mutant of this port" means the translator changed since the published run: find the matching mutant in
  the freshly translated port (`--work`'s `det/<case>/port`) by its Java line (#12345).
- An IMS checkpoint drops the database position (CBPAUP0C): an input that checkpoints inside the loop needs a fault on
  GN to end the run (#12345).
- CBPAUP0C: a summary DLET after a failed GNP abends with status DJ, so a fault planned for a later GNP or CHKP never
  fires unless the seeded data uses expiry 99 or leaves approval counts above 0 (#12389).
- Build a `commarea_hex` in the case's data page, with `equivalence_cics.commarea_record(fields, values, enc)` and
  `enc` from `equivalence_common.data_encoding(case)` (Latin-1 by default): bytes built in cp037 for such a case
  make the COBOL run refuse the whole batch (#12351).
- Spelling: ids are one comma-separated argument; a receive field takes its `I` suffix (`ACCSTATI`); raw bytes are
  `"commarea_hex"`, not `{"hex": ...}` (#11899, #11919, #11984).
- Faults: RECEIVE-MAP INVREQ takes no resp2 (X71); SEND MAP INVREQ always carries RESP2 200, so use TSIOERR to separate the
  two (#11890, #11971). `ims_seed` record numbers are 0-based, and inserted keys stay unique and ascending (#11903).
- On a call case every `file_faults` fault must fire: prepend the case's own calls under new names (#11705).
- The same holds for any planned fault (`le_faults` too): give inputs that fire it, or the trial fails on "never fired"
  instead of judging the mutant (#12588).
- Before calling something a facade gap, check that the case's committed hand port calls `task.planned()` for that
  command (#12619).
  Before L5 on a CICS screen program, check the port consumes planned SEND-MAP and RECEIVE-MAP faults
  (#12825). A SEND-MAP fault scenario must take a path that sends a map (#12858).
- A scenario's `aid` is the DFHAID name (`DFHENTER`): with `ENTER` the COBOL side sees no key (#12858).
- A fixed case clock before October hides two-digit month mutants, such as a screen header's: give one scenario
  its own `"clock"` (#12825, #12893).
- `try --apply` rewrites the whole case.json: insert the scenario by hand to keep the diff small (#11777).
  It appends every input given, not only the killer: pass only the killing input (#12893).
- A scenario's `"device"` overrides the case-level one: `"3270"` makes RECEIVE return NORMAL, not the LUTYPE2 EOC, and can
  kill mutants the EOC path hides. A fault `resp` must be a name the harness knows (`ec.CICS_RESP`) (#11133).
- HCDEED (`cruc-hc-deedit-uctranst`): a U-mode input on a terminal other than ZZZZ needs the `INQ-TERMINAL` 4 and
  `SET-TERMINAL` 4 TERMIDERR faults, or the port refuses the whole batch and every mutant reads `port-differs` (#11141).
- Keep a CALL case's attack args short: about 20 characters worked, 50 broke the generated COBOL driver (#12458).
- An MQ fault's `reason` is per verb: it must be one `equivalence_mq.FAULT_REASONS` gives that call (#12458).
- `--inputs` is a plain JSON array; a `{"scenarios": [...]}` object fails with `'str' object has no attribute 'get'`
  (#11179).
- A named-counter program needs a scenario whose `counters` already hold its names, or a mutated pool or counter name
  survives every proof (#11182).
- A CICS program with no named COMMAREA field refuses typed inputs: use a non-empty `commarea_hex` (#9110). A
  `commarea_length` above the layout or the COMMAREA is refused too: `commarea_hex` for long areas (#9615, #9669).
- A short `commarea_length` can leave numeric COMMAREA items as spaces, which IBM leaves undefined, and the unmutated
  port then reads `port-differs`: drop that input (#12447).
- Avoid 0x85 bytes in link-area inputs while `DetCics.commareaIn` does not round-trip them (#9666).
- `survivor_attack.py screen` fails the baseline Java build on the cruc-pc estate: use `try` (#9255).
- Before adding a record to a case to kill a survivor, run `det_mutation.py sibling CASE CASE-generated`: the generated
  sibling may already kill it (#12756).
- A status byte-offset mutant is killed only by a fault status with a non-zero first and zero second digit, e.g. `30`
  (#12775).
- A new CBPAUP0C scenario also goes in `tests/cobol_mainframe/test_equivalence_sysin_override.py`, which pins the
  scenario names (#12780).
- Before keeping an "initial value is never read" note, attack it with every input file empty (or no record ever read):
  DL/I and file faults on later calls do not reach that path (#12809).

**Ledgers.**
- `survivor_attack.py auto-state` writes into the tracked `det_mutation_survivors/` files: check `git diff --stat`
  before `git commit -a` (#12906).
- `mutation.py run --record` needs its own `--work` per case: the records of one directory are all read as one
  case's runs (#12893).
- `det_mutation.py state` adds verdicts and keeps stale ones for mutants that no longer survive: prune them (#11174).
- Changing an equivalence case stales its record in `det_mutation_outside/`: re-run `det_mutation.py outside CASE MUTANT
  --test T --work DIR` (CBPAUP0C: ~31 min, 15 GB heap), or the kill stops counting (#12780).
- `det_mutation.py state` refuses the whole batch if one `equivalent` / `unreachable` / `undefined-by-ibm` reason is
  under 40 characters (`MIN_REASON`, #12458).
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
- To check whether a case change kills a published run's survivors: `det_mutation.py fetch`, then
  `refresh CASE --work DIR`. `run` draws its own sample and can miss every id you are after (#12253).
- A kill carried forward by `det_mutation.py refresh` can be stale: a full `run --sample 0` of a changed case may show the mutant
  surviving (#11046). A case change can also redraw the sample: filter verdicts prepared for the old survivor list and attack
  the new ids (#11052).
- `det_mutation.py refresh` never re-proves recorded kills: after removing or weakening a scenario, restore the older
  ledger entry and refresh from that (#12308).
- A verdict calling a `handleTransaction` facade mutant unreachable may only mean no scenario used `plain_entry`: after adding
  one, rerun the full mutation run and drop what it kills (#11055).
- After hand-dropping killed entries, `det_mutation.survivors_sha` renews the survivors fingerprint without a ~2 h
  refresh (#8306). A new survivors JSON must be `git add`ed before `check` passes (#9494).
- A `sibling` run counts a timeout as a kill: read the verdict mix in `<work>/<sib>/mutation.json`; re-apply with
  `apply_sibling` if timeouts hit dead code (#9523).
- `refresh` can also record a stall as a `timeout` kill, which disproves a sound claim: check `killed_by` in
  `<work>/<case>/rerun/mutation.json` names a scenario before dropping a note (#11730).
- Before removing a note because a run "killed" its mutant, grep the run log: a `timeout` under load is not an output
  difference. Re-run those ids alone (#12477).
- A full `run` on a loaded box can score an inert mutant as `timeout` too, which counts as a kill and refutes a correct
  `equivalent` note: re-run that mutant alone before removing the note (#12410).
- A note can leave the sample when the port moves: check `tests/tools/l5_gap_report.py` as well as the table's
  unaccounted count (#12402).
- **Published counts run high.** The run on `generated` can predate the newest scenarios and notes: compare its `commit` with
  main, and `try` the scenarios added since, before planning work from it (#11684, #12026, #12117).
- A translator change redraws the sample and brings new, unjudged survivors: `refresh --run-moved` (keeps verdicts), not
  `run` (redraws). `state` can then refuse an id an issue names: run that id alone, `record`, then `state` (#11711,
  #11792, #12107).
- A local `run` overwrites the fetched entry: `fetch` again before `state` (#11919).
- A survivor marked `skipped_by_coverage` never ran: confirm with `GITGALAXY_MUTATION_NO_COV=1` (#11782).
- Before publishing a saved `sibling` record, check `det_mutation.stale()` on it against current main (#12072).
- `prove-mutant`: read the case kind in `case.json` before choosing the case (#7782).
- A reason that mentions tests, the harness or scenarios is refused, and so is "not exercised" on a fully covered
  program: cite the runtime fact, or name the output the proof does not compare (#9093, #9485).
- `facts` gets the solver without touching the venv: `pip install --target <scratch>/z3pkg z3-solver` and append it to
  `PYTHONPATH` (#9350).
- `survivor_attack.py try` takes one `parm` input per invocation, `based_on` as an int and a fresh `--work` dir each time;
  never print an entry of `det_mutation/*.json` (#11258, #11579).
- **A `refused` attack records `no report (exit 1)`,** which a box or build fault also gives: read
  `<work>/attacks/*/baseline.log` for the oracle's own message before relying on it (#11708).
- **Code a CICS case never runs cannot be stated `unreachable`** (`TESTS_NOT_PROGRAM` refuses it): change
  `det_mutation.scope_filter`, then `det_mutation.py rescope` the affected ledgers (#11725).
- **`survivor_attack.py facts-all` runs the branch solver per mutant** (over 18 min on a large case): a facts-only
  recount can call `port_fact` directly (#11737).
- **Ledger `line` numbers and survivor counts go stale when a port or scenario moves:** compare `inputs.port` with the
  current `port_sha`, and the run's `commit` with `git log`, before stating a verdict (#11737, #12237).
- **Run `det_mutation.py stale-check --vs origin/main`** (there is no `stale` subcommand) again after every merge of
  main: a translator PR can move ports mid-task (#11765, #11782).
- **`survivor_attack.py try --work DIR` writes `DIR/attempts.json`,** which `det_mutation.py state --attempts` takes
  (#11971).
- **On COPAUA0C, one request message per scenario:** more than one ends `port-differs` (register C17) (#12026).
- **An input `name` is kebab-case and at most 41 characters,** else `try` refuses it as "not a new kebab-case name"
  (#12245).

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

An `ims_seed`-only fault has `"plan": []`: a test that reads `plan[0]` over every fault of a case breaks on it (#12545).

All the inputs of one `try` go into the same run. A record that makes the step ABEND early hides everything after it:
aim at paths the run continues through, and use a `fault` for an error path. The kill is kept by copying the record,
SYSIN or fault from the trial case `try` prints into `tests/equivalence/<case>/case.json`. The `fault` wrapper belongs to
INPUTS.json only: in `case.json` a `faults` entry holds `plan` / `sysin` / `ims_seed` itself (#12458).
`try --apply` does not write a batch `ims_seed`-only fault scenario: add it to `case.json` by hand (#12770).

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

- **A reason about our instrument** (above), on an `equivalent` / `unreachable` note whose words the PR writes.

**An unstated survivor is already open.** You do not owe a reason for a survivor you did not attack. Leave it out of
the survivor file rather than writing a stock sentence for it.

## Report

Say how many mutants you attacked, how many died, which inputs you added, and what stayed open. Kills are the result.
A PR that only adds verdicts and no input needs a reason in its body why no attack worked. When a run changes a
program's L5 (a sample replaced by a full run, a verdict withdrawn), say so in the PR's first line.
