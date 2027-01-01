---
description: "> **One hit is an operation that moves data between the program and a system"
---
# The `io` rule contract (#2841)

> **One hit is an operation that moves data between the program and a system
> outside its own runtime — a file, stream, socket, device, terminal, or
> external data store — expressed in a form an ordinary identifier cannot
> match.**

Stated 2026-09-07 by the #2841 audit (roadmap Phase 3, epic #2812). Precedents:
`docs/api_rule_contract.md` (#2730), `docs/args_rule_contract.md` (#2773),
`docs/state_mutation_rule_contract.md` (#2765), `docs/branch_rule_contract.md`
(#2822). The machine-readable row is `gitgalaxy/standards/signal_contracts.py`;
the cross-language pins are
`tests/extraction/languages/test_io_contract_2841.py`.

`io` is a **site**-kind signal. Its consumers: the score layer's
RCE-corroboration proximity pair (`spatial_correlation.py` reads io *positions*
as dampeners for `high_risk_execution` → `amplified_rce`), the
`statistical_auditor` extraction-density group, and `_classify_function`'s
fallback tag (a function whose body fires the io rule and no name verb is
tagged `io`). Before this contract it carried 4 of the corpus's 39 open-defect
cells (javascript, jcl, sqlite, tcl — 9% of its comparable cells), each a
different disease; after it, every corpus language reads **3**.

## Corollaries

**C1 · The ambiguity anchor.** A token may fire bare only when it names the
language's I/O facility itself and the crucible shows no non-I/O collisions
(python's builtin `open` referenced bare, `fetch`/`axios`/`fs`, swift's
`URLSession`, assembly's `svc`). A token the crucible showed matching an
ordinary identifier, string, or comment fires only anchored to its operative
form: javascript's bare `path` matched probeIo's own `path` *parameter* (the
`identifier-name-token-collision` ledger entry) and bare `https` matched
string-literal URLs — `https` still requires its call form (`https.get`), and since the
2026-12-02 owner rulings `path` is not io at all (Q8: `path.join` / `path.resolve` / `path.basename` are string
arithmetic on a file name, no data moves; see C2b); c's bare `read` matched
`if (read)` and `stat` matched `#include <sys/stat.h>` — the c calls are now
paren-anchored; assembly's bare `in`/`out` matched comment prose — now
line-anchored with an operand; groovy's lowercase `file`/`copy`/`sync`/`uri`/
`url` and dart's case-insensitive `File` matched strings and imports — groovy
keeps the type names plus Gradle's `file(...)` call, dart's types are now
case-sensitive. `database`/`sql` left javascript entirely: everyday words,
nothing plants them.

**C2 · One owner per token** (count contract corollary 4). Dependency
inclusion is `import`'s hit: tcl `source` (was +3 on the corpus chain),
sqlite `.read`/`.import` (the `sqlite-dot-read-dual-import-io` entry — every
corpus chain link added +1 io), `ATTACH DATABASE` (sqlite's own import rule
already claims it). Releasing a resource is `cleanup`'s hit: `close`-family
left the io rules of abap, c, cobol, cpp, fortran, livecode, lua, matlab,
perl, tcl and yacc — in every one of those languages the cleanup rule already
claimed the same token, so the dual collapses to its owner and no mass is
lost (the c/lua/tcl probe-idiom surpluses ledgered as "cannot be authored
away" are authored away exactly here). Executing a command stays
`high_risk_execution`'s (sqlite `.shell` was never io's). File *transfer*
forms stay io's: `rename(`, fortran `REWIND`, cobol `DELETE` (a record write
against an external file, unlike sqlite's in-engine `DELETE FROM`, which is
cleanup's).

**C2b · A `require(...)` is the import's hit, never io (owner ruling 2026-12-02, Q17).** javascript's rule used to count
`require('http')` / `require('net')` / `require('tls')` / `require('dgram')` / `require('dns')` / `require('path')` as io
(an operative form under C1) while the import rule counted the same statement (C2): the dual is resolved to the import.
What io counts of those modules is their operation (`https.get`, `fetch`), the same as for any imported name. The bare
facility names of C1 (`fetch`, `axios`, `fs`) keep firing as the name of the facility, but not as a PROPERTY of another
object (`o.fetch = null`, `this.fs`, `api.fetch(id)` name a member, #9930); `window.fetch` / `globalThis.fetch` / `self.fetch`
reach the facility through its global object and count.

**C3 · The boundary is the program's runtime.** A language whose program
executes *inside* the data store counts only operations that leave the
engine: sqlite io is now `readfile`/`writefile` and the outbound dot-commands
(`.output`/`.once`/`.dump`/`.backup`) — DML is computation there, so the
SELECT/INSERT decoys other signals plant no longer leak into io (the cell
read 9 against a median of 3 through exactly that leak). In a *client*
language the same keyword is the crossing: abap's statement-anchored
`SELECT`/`UPDATE`/`MODIFY` address a remote DB server and stay. solidity is
the stated absence: the EVM cannot reach outside itself, `io: None` with
manifest 0 (the `solidity-io-observable-output-via-events` entry documents
where io-intent is measured instead). css/html/yaml keep their #2775-era
anchored resource-fetch rules — the absence answer and the rule answer cannot
coexist in one language (count contract corollary 3).

**C4 · One statement is one hit.** jcl's rule counted operand *tokens*: one
`//DD1 DD DSN=CORPUS.DATA,DISP=SHR` line fired twice (DSN + DISP=), and
`//SYSPRINT DD SYSOUT=*` twice (SYSPRINT + SYSOUT). The rule is now anchored
to the DD statement itself — one hit per DD that allocates an external target
(a cataloged `DSN=`/`DSNAME=` or spooled `SYSOUT=`), including the
one-continuation-line form (`//SYSUT1 DD DSN=HLQ.WORK,` … `// DISP=`).

**C5 · A job-local temporary never crosses the boundary.** `DSN=&&` names a
dataset that exists only inside the job — the same reasoning that keeps it
out of the dependency DAG (`_dependency_capture` excludes `&&`). c.jcl's
teardown DDs (the probe-idiom "jcl io +2") stop counting; the corpus plants a
third external allocation (`//DD5 DD SYSOUT=L`) so the jcl shell carries the
SPEC's three io constructs like every other language.

## Deliberate duals and deferred residue

- **Kept:** c/cpp `socket(` is io + `ipc_rpc_bridges` (both own the primitive
  from different layers, pinned in the strict suites); matlab `load(` is io +
  `serialization_parsing`; jcl an external `DISP=(OLD,…)` DD is io +
  `sync_locks` (the ENQ and the allocation are different facts about one
  statement — the *temp*-only overlap is retired instead).
- **Deferred to the cleanup contract session (#2843):** c `remove(` left io
  (destroying external state is cleanup-family per sqlite's `DROP TABLE`/
  `DETACH` precedent) but c's cleanup rule does not yet claim it; the cleanup
  audit owns that relocation.
- **Deferred, crucible-level:** perl's bare `open`/`connect`/`bind` and
  python's bare module names (`socket`, `requests`) have the C1 surface but no
  measured corpus collision; they stay until a cell moves or the crucible
  shows one (the python plant's `reader = open` is the bare-builtin reference
  C1 explicitly allows).
- jcl DD statements whose external `DSN=` sits past the *twelfth* continuation
  line are not counted (the lookahead is bounded, #12184).

## Mainframe forms (#12184, COBOL, PL/I, JCL)

- COBOL `SORT` / `MERGE` with `USING` or `GIVING` is one hit (a table `SORT` is
  none); the sort procedures' `RELEASE` and `RETURN` count; `CALL` of an MQ,
  z/OS UNIX (`BPX1…`) or DL/I interface and `EXEC CICS JOURNAL` count.
- PL/I `CALL PLISRTx` counts, and `DISPLAY … REPLY` (it reads the operator's
  answer; a `DISPLAY` alone stays `debug_prints`').
- **Open, no ruling:** `EXEC CICS SEND` / `RECEIVE` / `CONVERSE` to a terminal
  is claimed by `ui_framework` / `listeners` and io does not count it.
- **Open, not counted:** COBOL Report Writer `GENERATE`; CICS containers,
  `DOCUMENT` and `TRANSFORM`; JCL `IDCAMS DEFINE` / `PRINT` / `LISTCAT` and the
  DFSMSdss / IEBCOPY control statements.

## Mainframe forms (#12184, HLASM, REXX, CLIST, Db2 SQL, Easytrieve)

- HLASM: QSAM / BPAM / BDAM macros, with the PDS directory and member services
  `BLDL`, `FIND`, `STOW` and `PUTX`.
- REXX and CLIST: ISPF library and table services that move data (the `LM`
  family, `DSINFO`, `TBOPEN`, `TBSAVE`) and the TSO commands that move or
  query datasets (`LISTCAT`, `LISTDS`, `PRINTDS`, `OPUT`, `OGET`, `OCOPY`,
  `TRANSMIT`, `RECEIVE`, `REPRO`, `EXPORT`, `IMPORT`); REXX also `CALL`ed
  stream functions (`call lineout`).
- Db2 SQL: `LOAD DATA` / `UNLOAD` / `INGEST` / `BACKUP` / `RESTORE`, external
  tables, `UTL_FILE` (not `FCLOSE` / `FREMOVE`), `UTL_MAIL`, `UTL_SMTP` and
  `QSYS2.HTTP_*`. Ordinary DML stays inside the engine (C3).
- Easytrieve: file statements, `JOB INPUT <file>` (not `NULL` or `SQL`),
  `SORT … TO`, `POINT`, `DLI`; a word inside a quoted literal is none.
- **Not counted here:** removing a dataset, member or file (`DELETE`,
  `LMERASE`, `LMMDEL`) is `cleanup`'s (C2); ISPF `TBGET` and other in-storage
  table rows are not I/O.
- **Open, not counted:** REXX `LINES` / `CHARS` stream queries, `LISTALC`,
  ISPF `EDIT` / `VIEW` / `BROWSE`, IDMS statements in Easytrieve.

## Translated programs: the det port's runtime

A COBOL program translated by the deterministic porter (`gitgalaxy/tools/cobol_to_java/det/`) names no
`File`, `Connection` or `Repository` in its own body: every READ, WRITE, EXEC CICS and EXEC SQL becomes a
call into its runtime (cobolrt). Without a rule for that surface a scan reads the port as having no I/O
at all (median 0 against the COBOL's 4 on the 49 programs of the scan-parity study). Java's io rule
therefore also counts, in the shapes the emitter writes:

- the CICS file, browse, queue and counter operations on the task (`task.read(`, `task.readForUpdate(`,
  `task.rewrite(`, `task.delete(`, `task.startbr(`, `task.readnext(`, `task.endbr(`, `task.writeqTs(`,
  `task.writeqTd(`, `task.getCounter(` ...) and `task.write(` except a file store's wiring
  (`task.write("F", () -> repo.save(e))`, a declaration as COBOL's FILE-CONTROL is, not an operation);
- the SQL statements DetSql runs (`selectOne`, `update`, `updateCurrent`, `fetch`, `open`);
  `close` / `closeAll` / `reset` are cleanup, as COBOL's CLOSE is (C2);
- a batch FD's operations on its constant-named handle: `open("INPUT" | "OUTPUT" | "I-O" | "EXTEND")`,
  `readNext()`, `readKey(`, `write(<length>)`, `rewrite(<length>)`. The open mode and the numeric record
  length are the C1 anchor: `VALUE_SCHEMA.write(buffer, struct)` and `LIBC.open(path)` do not count.

Measured: 0 hits on 47,701 ordinary Java files (gradle, jenkins, kafka, elasticsearch, spock); on the
49 det ports the COBOL-vs-Java Spearman for io rises from 0.24 to 0.87. The same task API carries
program control into `ipc_rpc_bridges` (`task.link(`, `task.xctl(`, `task.returnTransid(`, cobol.py's
LINK / XCTL / RETURN; not `task.start(`, which kafka and elasticsearch use for their own worker tasks),
and an untranslated statement (`if (true) throw new Hole("...")`) into `planned_debt`.
[port_invariance_contract.md](port_invariance_contract.md) holds io and ipc, with the structural readings, to the
same rank across a port.

## Java's file-opening classes (#4191)

Java's type-name alternative (`File`, `InputStream`, `Reader`, `Writer`, `Path`, ...) matches whole
tokens, and the `java.io` classes that actually open a file are single compound tokens: `FileInputStream`
is not `File`. A program doing all its file I/O through them read as having none. SENTINEL IDE's
translation of AWS CardDemo opens every dataset as
`new BufferedReader(new InputStreamReader(new FileInputStream(path), UTF_8))`, and all 28 of its CardDemo
program classes scanned with io = 0 (COBOL median 4).

**One hit is the call that opens the resource.** `new FileInputStream(`, `new FileOutputStream(`,
`new FileReader(`, `new FileWriter(`, `new RandomAccessFile(`, a `PrintWriter` / `PrintStream` constructed
on a path literal (`new PrintWriter("report.txt")`), and `FileChannel.open(` /
`AsynchronousFileChannel.open(`. The decorators around an open (`BufferedReader`, `InputStreamReader`,
`BufferedWriter`, `OutputStreamWriter`, a `PrintWriter` over a writer) open nothing, so the usual chain is
one hit, not three (C4: one statement is one hit). Declarations, imports and generic arguments
(`FileReader r;`, `import java.io.FileInputStream;`, `List<FileInputStream>`) are not opens and do not
count. `Files.newBufferedReader(` / `newInputStream(` and the rest of `java.nio.file.Files` were already
counted by the `Files.` token.

Accepted residue: Java's io rule is not literal-scoped (its det-runtime alternatives anchor on string
contents such as `open("INPUT")`), so `"new FileReader("` inside a string literal counts, as `"File not
found"` already did through the `File` token. A translator's own runtime facade is not covered either: the rest of
SENTINEL's CardDemo classes read and write through its runtime (`xrefFile.read(`, `dalyTranFile.readNext(`,
`fileIO.rewrite(`, `screenIO.sendMap(`), a surface with no C1 anchor; a bare `.read(` would match ordinary code.
This is the situation the det port's cobolrt was in before the section above; with this change 5 of SENTINEL's
28 classes (its batch programs that open files directly) read as doing I/O, 14 remain at 0.

## The 46-language audit

`rule_probe.py io all --samples 8` before → after. crucible = hits across the
control corpus; rosetta = hits across the 4 keyword-rosetta shell files
(median plant: 3). Languages not listed: rule `None` by stated absence
(solidity) or no io morphology declared yet (batch, blp, csv, glsl, hlo, json,
markdown, mlir, nix, pbtxt, plaintext, proto, td, xml — markdown's 0 is
ledgered `markdown-lit-plane-morphology`).

| language | crucible | rosetta | verdict |
|---|---|---|---|
| abap | 21 | 3 | conforms; `CLOSE DATASET` → cleanup's (C2) |
| ada | — | 3 | conforms |
| agc_assembly | 30 | 3 | conforms (device ops are its io) |
| apex | 23 | 3 | conforms (SOQL brackets are a client's DB crossing, C3) |
| assembly | 230 → 90 | 3 | C1: bare `in`/`out` matched comment prose; now instruction-anchored |
| c | 63 → 21 | 4 → 3 | C1 paren-anchored; C2 close/fclose → cleanup's (probe-idiom slice retired) |
| cobol | 9925 → 9295 | 3 | C2: `CLOSE` → cleanup's |
| cpp | 2 | 3 | C2: `fclose` → cleanup's |
| csharp | 2 | 3 | conforms |
| css | 14 | 3 | conforms (#2775 anchored resource-fetch precedent) |
| dart | 2 → 1 | 3 | C1: types are case-sensitive; prose `file` was a hit |
| dockerfile | 86 | 3 | conforms (COPY/ADD/network commands) |
| embedded_python | 75 | 3 | conforms (Pin/I2C/UART are device facilities) |
| fortran | 322 → 297 | 3 | C2: `CLOSE` → cleanup's |
| go | 31 | 3 | conforms |
| groovy | 418 → 244 | 3 | C1: bare `file`/`copy`/`sync`/`uri`/`url` dropped; `file(...)` kept |
| haskell | 14 | 3 | conforms |
| html | 362 | 3 | conforms (#2775 resource-loading constructs) |
| java | 0 | 3 | conforms |
| javascript | 30 → 10 | 4 → 3 | C1: bare `path`/`https` anchored, `database`/`sql` dropped (identifier-name-token-collision retired) |
| jcl | 1590 → 884 | 5 → 3 | C4 one DD one hit; C5 `&&` temps out; +1 plant (//DD5) |
| kotlin | 0 | 3 | conforms |
| livecode | 191 → 122 | 3 | C2: `close file/socket/process` → cleanup's |
| lua | 243 → 220 | 4 → 3 | C2: `io.close` → cleanup's (probe-idiom slice retired) |
| m4 | 9 | 3 | conforms |
| makefile | — | 3 | conforms |
| matlab | 18 → 13 | 3 | C2: `fclose` → cleanup's |
| objective-c | 35 | 3 | conforms |
| perl | 132 → 107 | 3 | C2: `close`/`closedir` → cleanup's |
| php | 202 | 3 | conforms |
| powershell | 259 | 3 | conforms |
| python | 185 | 3 | conforms (bare builtin `open` reference allowed by C1) |
| ruby | 33 | 3 | conforms |
| rust | 45 | 3 | conforms |
| scala | 16 | 3 | conforms |
| scheme | 189 | 3 | conforms |
| shell | 5655 | 3 | conforms (every command's io is textual) |
| sqlite | 321 → 8 | 9 → 3 | C3 DML out; C2 `.read`/`.import`/ATTACH → import's; re-planted to readfile/writefile/.output |
| swift | 17 | 3 | conforms (URLSession/FileManager/FileHandle facility references) |
| tcl | 871 → 416 | 7 → 3 | C2 `source` → import's, `close` → cleanup's; C1 command-position anchor |
| typescript | 153 | 3 | conforms |
| yacc | 2 | 3 | C2: `fclose` → cleanup's |
| yaml | 0 | 3 | conforms (embedded network commands; crucible corpus has none) |
| zig | 48 | 3 | conforms |

**Result:** every one of the 46 corpus cells reads 3 — including the four
open defects (javascript 4, jcl 5, sqlite 9, tcl 7) and the two grey
probe-idiom surpluses (c 4, lua 4). `rosetta_audit.py` against the re-blessed
corpus: 46/46.

## Go filesystem forms (#8868, 2026-11-24)

Go's rule named only `os.Open`, `os.Create` and `os.ReadFile`, and `os.Open` had no boundary-safe form for
`os.OpenFile`. The oracle run on prometheus (recall 0.33) found `os.ReadDir`, `os.RemoveAll`, `os.MkdirAll`,
`os.WriteFile` and `os.OpenFile` missed. The rule now also counts `os.Mkdir`, `os.Remove`, `os.Rename`, `os.Stat`,
`os.Lstat`, `ioutil.` and `filepath.Walk(Dir)`: each moves data to or from the file system, and `rename` is a transfer
form (C2). Go's `Close` stays `cleanup`'s (C2), so the oracle's `close` reading is not an io gap.

## C and C++ libc transfer calls (#8868, 2026-11-24)

The oracle run on redis (C `io` recall 0.77) found `mmap`, `fgets` and `close` missed. `close` is not a gap: it is
`cleanup`'s (C2), as for every language above. The C rule now also counts the call forms `fgets`, `fputs`, `fgetc`,
`fputc`, `getline`, `getdelim`, `mmap`, `pread`, `pwrite`, `recvfrom`, `sendto`, `recvmsg` and `sendmsg`, each of which
moves data to or from a file, device or socket. They fire only as a call: a member call (`x.fgets(`, `p->mmap(`) or a
longer name (`myfgets(`) does not. `connect` and `accept` stay out (C1: ordinary identifiers). C++'s rule takes the same call forms except `getline`/`getdelim` (C++
reads lines with `std::getline`, a stream call).  `mmap` is also `memory_alloc`'s, a deliberate dual as for `socket(` (a mapping is both an allocation and a read of
the file behind it).

## Ledger dispositions this contract settles

| entry | disposition |
|---|---|
| `identifier-name-token-collision` | retired — the one verified collision (javascript `path`) cannot fire; C1 is the standing guidance |
| `sqlite-dot-read-dual-import-io` | retired — `.read` is import's hit alone (C2) |
| `probe-idiom-collides-with-measured-signal` | narrowed to haskell's safety_bypasses slice — the c/lua/tcl close idiom and jcl teardown-DD io surpluses are single-owner now |
| `batch4-dual-keyword-overlaps` | tcl `source`/`close` retired from the itemization; io leaves the signal union |
| `css-import-url-io-triple-overlap` | already `still_reproduces: false` (#2775); the RE-SCOPED note's non-import `url()` population is what css's current rule counts |
| `solidity-io-observable-output-via-events` | unchanged — the C3 stated-absence precedent |
