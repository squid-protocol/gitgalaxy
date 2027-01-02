---
description: "Phase 3 of the contract roadmap (`docs/contract_roadmap.md`, epic #2812): the sheet's last"
---
# The domain-sensor contracts, declared in one batch (#2897)

Phase 3 of the contract roadmap (`docs/contract_roadmap.md`, epic #2812): the sheet's last
bucket, the **40 unplanted, ungated domain sensors**, goes from `draft` to **`declared`** in one
PR. This document is the batch's evidence -- what each row's sentence became, what its rules
measure today, and which of them contradict the sentence. It is the `declared` analogue of the
per-signal `docs/<signal>_rule_contract.md` that a `stated` row carries; it does not replace one.

## Why `declared`, not `stated`

`gitgalaxy/standards/signal_contracts.py` defines `stated` as *audited against every corpus
language, with the per-language verdicts, and the rules edited to agree in the same PR*. Every
one of the 15 stated rows earned it that way, one family per session, because each had a
keyword-rosetta plant -- a cell the audit could hold equal across 46 languages.

None of these 40 rows has a plant, and none feeds a gated formula (the one that does,
`encapsulation`, is carved out below). There is no cell to move, so a per-family audit has
nothing to hold equal -- which is why the roadmap scheduled them as a batch of sentences. But a
sentence alone would have let the sheet say `stated` about rules that the first measurement
shows disagreeing with it as hard as `rust pub` did in #2766: zig `panics_and_aborts` counts
`return` (7538 hits), perl `decorators` counts `::` (2760), dart `closures` counts `if (...) {`
(3282), python `vectorized_math` counts the decorator `@` (892), php `bitwise_ops` counts `&`
inside HTML-entity strings (12316 of 15137).

So the batch adds the third lifecycle state the roadmap's own bucket table implied:

> **`declared`** -- the sentence, `kind` and `unit` are fixed and language-independent, the
> schema comment in `how_to_add_a_language.md` contains the sentence (the audit's containment
> check holds), incidence was measured on both corpora, and every rule the measurement shows
> contradicting the sentence is **filed**, not fixed. The rules have not been brought into line.
> A declared row becomes `stated` the day it gains a plant or a gated consumer and gets the
> family audit.

`draft` and `stated` keep their meanings. The epic's close criterion -- open-defect share 0 and
no `draft` row -- is unchanged; a `declared` row says exactly how far it was taken.

## Carve-out: `encapsulation` stays `draft`

It is in this bucket by the sheet's flags (unplanted), but it governs `_calc_api_exposure` and is
the derivation edge behind `def_encapsulation`; #2766 already documents that rust counts `pub`
(the complement of what every other language counts) and agc_assembly matches every column-0
token. It needs the family audit, not a sentence. Left `draft`, `issue=2766`.

## What was measured

One pass over both corpora with every domain-sensor rule applied to each file's `Prism` code
stream -- the same measurement `tests/tools/rule_probe.py` makes, done for all 41 rules per
split instead of one rule per run (41 x 46 languages would have re-split every file 41 times).
Crucible = `language-crucible` v1.2.0 (a clean worktree of the pinned tag); rosetta =
`keyword-rosetta` main (`00cd187`). The four `lit_*` rules read 0 on every file in that pass,
which is the finding recorded in the stream contract's corollary 2: markdown's whole file is
`comment_stream` under the Prose Bypass and `detector.comment_analysis` runs them there; they
were re-measured with `rule_probe.py lit_* markdown --stream both`. The crucible has no markdown
directory, so their crucible column is n/a.

Two things the table cannot show and the reader should know:

- **A zero is usually honest.** `hardcoded_secrets` reads 0 in all three languages that define
  it because the rules demand a credential-length literal and the corpus has none; the AI/ML
  pack reads 0 because no crucible python/javascript/typescript file imports `torch`, `sklearn`,
  `langchain` or `openai` (grepped directly); `rce_funnel`, `exfiltration_camouflage` and
  `memory_scraping` are attack shapes the crucible does not contain; `test_skip` reads 0 in 27
  languages because the crucible carries no skipped tests. None of those is a defect.
- **Kind was corrected where the rule's anchor said so.** The six import-anchored pack rules
  (`llm_orchestrator`, `llm_vector_store`, `ml_traditional`, `dl_frameworks`, `hardware_bridge`,
  `cryptography` -- all import-anchored regexes; each matches only the library's
  top-level package since #4150 and #4238) fire on the import statement and never on a
  use, so their kind is `declaration` (the import contract's unit, #2875), not `site`.

## The rows

`defined / None` counts the 46 corpus languages: how many carry the rule key at all, and how
many of those set it to `None` (a contract-level absence). *densest language* is the highest
crucible hits-per-file and its most frequent matched token -- where a rule is too broad, that
is where it shows. The verdict names the filed issue where the densest match is not what the
sentence names: **#2898** = the rule's densest match is a different construct; **#2899** = the
rule fires on a bare word or string content.

| signal | phase | kind | defined / None | crucible hits (files) | rosetta hits | densest language: top token | verdict |
|---|---|---|---|---|---|---|---|
| `structural_boundaries` | structure | `tally` | 44 / 0 | 168404 (2284f) | 876 | `typescript` 776/file: `return` | tally by design; `module` as an identifier rides along (#2899); agc counts every opcode -- its only structure. The one consumer is `control_flow_ratio`'s denominator, #2770 (Phase 4). |
| `closures` | architecture | `declaration` | 44 / 19 | 14758 (443f) | 30 | `scheme` 494/file: `lambda` | scheme/scala/php read the sentence; dart counts `if (...) {` and every parameter list (#2898) |
| `comprehensions` | architecture | `site` | 44 / 10 | 3809 (328f) | 1 | `scheme` 113/file: `for-each` | scheme/perl read the sentence; dart counts `{ if (`/`{ for (` block openers (#2898) |
| `decorators` | architecture | `annotation` | 44 / 14 | 7969 (506f) | 22 | `perl` 131/file: `:SpamAssassin` | dart `@override`, rust `#[inline]`, fortran `!$OMP` read the sentence; perl counts `::` package separators (#2898) |
| `generics` | architecture | `annotation` | 44 / 13 | 16402 (337f) | 1 | `typescript` 258/file: `<ModifierLike>` | typescript/dart/scala/csharp read the sentence |
| `scientific` | architecture | `site` | 44 / 3 | 2687 (265f) | 2 | `fortran` 28/file: `sum` | dart `Matrix4`/`dart:math` reads the sentence; fortran `sum`, scheme `exp` are variable names (#2899) |
| `ui_framework` | architecture | `site` | 44 / 11 | 5752 (168f) | 4 | `dart` 118/file: `BuildContext` | dart `BuildContext` reads it, dart `widget`/`text` in strings do not (#2899); typescript counts generic type arguments and perl counts POD `C<%Y>` (#2898); css counts layout properties, which the sentence admits ("layout directive") |
| `dependency_injection` | subsystems | `annotation` | 43 / 14 | 1035 (237f) | 3 | `m4` 6/file: `AC_REQUIRE` | java `@Bean`/`@Configuration` read the sentence; m4 `AC_REQUIRE` is a macro prerequisite -- borderline, listed on #2898 for the decision |
| `events` | subsystems | `site` | 43 / 3 | 811 (148f) | 2 | `typescript` 9/file: `emit` | typescript's `emit(` is the compiler's own function -- by name indistinguishable, recorded on #2899; cpp `signal` inside strings (#2899) |
| `hardcoded_secrets` | subsystems | `site` | 3 / 0 | 0 | 0 | -- | honest zero: the three rules (ada, solidity, yaml) demand a credential-length literal; every other language is the security lens's `sec_hardcoded_secrets`, not a registry rule |
| `inline_asm` | subsystems | `site` | 43 / 34 | 4 (3f) | 1 | `solidity`: `assembly {` | honest: 34 languages record the absence, the crucible has four embedded-assembly sites |
| `macros` | subsystems | `declaration` | 43 / 15 | 4470 (130f) | 1 | `scheme` 96/file: `syntax-rules` | c/fortran `#if`/`#endif`, scheme `define-syntax`, m4 `define` read the sentence |
| `memory_alloc` | subsystems | `site` | 43 / 10 | 3840 (207f) | 15 | `scheme` 150/file: `cons` | java/kotlin/scala/dart count unmanaged forms only (`Arena`, `memScoped`, `ffi.Allocator`) and read 0; javascript/typescript count every `new Error(`/`new Promise(` and scheme every `cons` -- the wrong side of a decision the registry already made (#2898); c `"malloc failed"` in a string (#2899); c deallocators (`free`, `kfree`, `vfree`, `devm_kfree`, `kmem_cache_free`) are requests-only excluded, counted by `cleanup` (#10763); likewise swift `free` / `.deallocate()` and lua `ffi.C.free`, haskell `free`, kotlin `nativeHeap.free`, fortran `DEALLOCATE` / `FREE` (#10892). Feeds the `mitigated_memory_allocs` proximity tally. |
| `pointers` | subsystems | `site` | 43 / 13 | 41806 (306f) | 18 | `c` 520/file: `*tstate` | c/cpp/zig read the sentence; perl counts `->{key}`/`$$ref` managed references (#2898) |
| `ssr_boundaries` | subsystems | `site` | 43 / 14 | 456 (57f) | 0 | `swift` 8/file: `Request` | 21 languages read 0 honestly (no SSR framework in the corpus); swift `Request` and perl `template` are bare words (#2899) |
| `bitwise_ops` | resources | `site` | 43 / 7 | 31924 (413f) | 0 | `php` 432/file: `&` | php: 12316 of 15137 are `&` inside HTML-entity strings, perl `\|` inside regex strings (#2899); zig `&` address-of and `\|err\|` captures (#2898) |
| `explicit_casts` | resources | `site` | 43 / 7 | 9251 (627f) | 2 | `zig` 44/file: `@bitCast` | zig/go/typescript read the sentence; agc `EXTEND` is an opcode prefix (#2898) |
| `listeners` | resources | `site` | 43 / 6 | 1048 (236f) | 20 | `cpp` 7/file: `on` | cpp `on` inside strings and `callback` as an identifier (#2899) |
| `panics_and_aborts` | resources | `site` | 43 / 0 | 15722 (943f) | 67 | `zig` 209/file: `unreachable` | csharp `throw`, m4 `AC_MSG_ERROR` read the sentence; zig also counts `return` (7538) and lua counts `assert` (#2898). Deliberate dual with high_risk_execution's termination family on `exit` (#2878). |
| `test_skip` | resources | `annotation` | 43 / 5 | 141 (35f) | 3 | `typescript` 1/file: `stub` | 27 languages read 0 honestly; perl `skip` as a hash key/POD item (#2899) |
| `thread_sleeps` | resources | `site` | 43 / 3 | 216 (94f) | 1 | `typescript` 2/file: `setTimeout` | reads the sentence |
| `ipc_rpc_bridges` | hybrid | `site` | 32 / 0 | 1569 (269f) | 30 | `swift` 6/file: `DispatchQueue` | swift `DispatchQueue`, lua `coroutine.yield`, embedded_python `machine.Pin`, solidity `emit Event(` are all in-process or another row's (#2898) |
| `regex_execution` | hybrid | `site` | 32 / 0 | 3917 (403f) | 0 | `perl` 51/file: `!~` | perl/php/powershell read the sentence; fortran `INDEX`/`VERIFY` take no pattern (5 hits, #2898) |
| `serialization_parsing` | hybrid | `site` | 32 / 1 | 2117 (230f) | 7 | `fortran` 49/file: `READ (` | fortran counts formatted record I/O -- io's (#2898); shell counts `sed` (529 hits), a text processor, not a format codec (#2898) |
| `time_date_logic` | hybrid | `site` | 32 / 0 | 757 (181f) | 0 | `perl` 7/file: `time` | go/java read the sentence; perl `$time[5]` is an array variable (#2899) |
| `cryptography` | ai-ml | `declaration` | 2 / 0 | 0 | 0 | -- | too narrow: the name list has no `hashlib`/`hmac`, so six python files that import them read 0 (#2898) |
| `dl_frameworks` | ai-ml | `declaration` | 3 / 0 | 0 | 0 | -- | honest zero (no such import in the crucible) |
| `hardware_bridge` | ai-ml | `declaration` | 2 / 0 | 26 (1f) | 0 | `javascript`: `import ... './webgl/...'` | the name list includes `webgl`, a renderer, not a peripheral (#2898) |
| `lazy_evaluation` | ai-ml | `site` | 3 / 0 | 251 (31f) | 0 | `typescript` 1/file: `Iterable` | python `yield` reads the sentence |
| `llm_orchestrator` | ai-ml | `declaration` | 3 / 0 | 0 | 0 | -- | honest zero |
| `llm_vector_store` | ai-ml | `declaration` | 3 / 0 | 0 | 0 | -- | honest zero |
| `ml_traditional` | ai-ml | `declaration` | 3 / 0 | 0 | 0 | -- | honest zero |
| `vectorized_math` | ai-ml | `site` | 3 / 0 | 898 (212f) | 0 | `python` 3/file: `@` | the python rule's operand lookbehind accepts `)` across a newline, so 892 of the 898 hits are decorator lines (#2898) |
| `exfiltration_camouflage` | appsec | `site` | 3 / 0 | 0 | 0 | -- | honest zero |
| `memory_scraping` | appsec | `site` | 1 / 0 | 0 | 0 | -- | honest zero |
| `rce_funnel` | appsec | `site` | 2 / 0 | 0 | 0 | -- | honest zero |
| `lit_code_blocks` | literate | `site` | 1 / 0 | n/a | 10 (comment stream) | `markdown`: ` ``` ` | reads the sentence; opener and closer both count |
| `lit_diagrams` | literate | `site` | 1 / 0 | n/a | 1 (comment stream) | `markdown`: ` ```mermaid ` | reads the sentence; deliberate dual with lit_code_blocks on the opener |
| `lit_headers` | literate | `declaration` | 1 / 0 | n/a | 16 (comment stream) | `markdown`: `#`, `##` | reads the sentence on the rosetta files; not fence-aware by construction -- a `#` comment inside a fenced block is a heading (#2898) |
| `lit_links` | literate | `site` | 1 / 0 | n/a | 3 (comment stream) | `markdown`: `[b](b.md)` | reads the sentence |

## What each row now says

The sentences are in the sheet (`docs/signal_contracts.md` is the rendered table) and, verbatim,
in the `# key:` comment of `how_to_add_a_language.md`'s OUTPUT SCHEMA, followed by the prompt's
Includes / EXCLUDES. Three decisions taken across the batch, stated once here:

1. **Duals are named, not hidden.** `panics_and_aborts` and `high_risk_execution` both count
   process termination (#2878 kept it); `rce_funnel` and `exfiltration_camouflage` are
   refinements that count alongside `high_risk_execution` and `io`; `lit_diagrams` shares its
   opener with `lit_code_blocks`. A dual the sentence names is a design; one it does not is a
   defect (fortran `serialization_parsing` on io's `READ`, lua `panics_and_aborts` on safety's
   `assert`, solidity `ipc_rpc_bridges` on events' `emit`).
2. **A language without the construct records `None`.** The sentence says so for every row where
   the measurement found a `None` (closures 19, inline_asm 34, decorators 14 ...). Ledger entries
   are not written for these: the row is ungated, so there is no cell for the entry to excuse.
3. **The managed side of `memory_alloc` is settled by precedent, not by this batch.** Four
   languages already count unmanaged forms only; the three that count every constructor are
   filed as the defect (#2898), because count contract corollary 3 forbids both answers inside
   one row.

## What this batch does not do

- It edits no rule. Every disagreement is on #2898 or #2899 with its measured line, and each is
  a one-layer fix that can land whenever someone wants it -- none moves a corpus cell.
- It writes no ledger entry and no corpus PR.
- It does not touch the 13 rows still `draft`: the five planted ones (`safety_bypasses`, `doc`,
  `planned_debt`, `fragile_debt`, `telemetry`) and the seven unplanted risk inputs
  (`concurrency`, `dead_code`, `debug_prints`, `llm_api`, `reflection_metaprogramming`,
  `spec_exposure`, `sync_locks`) need the family audit, plus `encapsulation` (#2766).

## Reproducing the measurement

```sh
cd ~/nyx_projects/gitgalaxy-worktrees/<wt>
export PYTHONPATH=$PWD LANGUAGE_CRUCIBLE_PATH=~/nyx_projects/language-crucible-worktrees/v1.2.0 \
       KEYWORD_ROSETTA_PATH=<a detached worktree of keyword-rosetta origin/main>
# one rule, with matched lines:
python tests/tools/rule_probe.py panics_and_aborts zig --samples 8
# the literate pack, on the stream the detector uses:
python tests/tools/rule_probe.py lit_headers markdown --stream both
```

## Resolution (#2898 / #2899)

The filed one-layer fixes landed in one PR (2026-09-09); the table above remains the
batch's measurement record — these are the deltas against it:

- **Cross-sensor double-counts removed** (the receiving rule already counts the token):
  zig `return` (7538), lua `assert` + the `coroutine.*` family, swift `DispatchQueue`,
  solidity `emit Event(`, embedded_python's peripheral handles (a socket remains its one
  bridge), fortran `READ(`/`WRITE(`/`OPEN(`, shell `sed`/`awk`.
- **Registry-consistent narrowing**: javascript/typescript `memory_alloc` now counts
  unmanaged forms only (`ArrayBuffer`/`SharedArrayBuffer`/`WebAssembly.Memory`/
  `Buffer.alloc*`), joining the java/kotlin/scala/dart reading; perl `decorators` no
  longer counts `::`; dart `closures`/`comprehensions` anchor to expression position;
  zig `bitwise_ops` requires zig-fmt operator spacing; python `vectorized_math`'s `@`
  gap no longer crosses newlines; python `cryptography` gains `hashlib`/`hmac`.
- **Contract-level absences declared** (`None`): fortran `regex_execution`,
  agc_assembly `explicit_casts`, scheme `memory_alloc`, perl `pointers`. #12095 added css and
  html `closures`; c, html, perl, ruby, sqlite and yacc `generics`; db2_sql, ruby and sqlite
  `decorators`; dart, hcl, kotlin, php, ruby and sqlite `macros`; erlang, livecode, shell and
  solidity `pointers`; cobol, solidity and zig `regex_execution`; haskell `inline_asm`. The
  reason is beside each key, and `test_stated_absence_cells_12095.py` pins them.
  #12132 added r `inline_asm` (Rcpp compiles C++, a foreign-function bridge) and nim and shell `dependency_injection` (a
  `concept` constrains a type; `command -v` looks up PATH and `${1:-x}` defaults an argument).
- **Forms settled by #12131 / #12132** (`test_family_wrong_forms_12132.py`): a foreign-function *declaration* counts for
  `ipc_rpc_bridges` where its calls read as ordinary application (haskell `foreign import`, Rcpp, Perl `Inline::C`); html
  `decorators` counts a framework's directive, not an ordinary attribute;
  Perl `tr///` is no regex and `split` is one.
- **String/bare-word anchors** (#2899): fortran/scheme `scientific` call/head anchors,
  c `memory_alloc` call anchor, cpp `signal(`/`on(`/`callback(`, typescript `.emit(`,
  swift/perl `ssr_boundaries` type/call anchors, dart `ui_framework` exact case,
  php `&` entity guard, perl `|` spacing, perl `skip`/`time` shapes, perl `<%` POD guard.
- **Parked**: markdown `lit_headers` fence-awareness is a stream-level change
  (`detector.comment_analysis`), not a regex anchor — still open on #2898's margin;
  typescript `.emit(` is best-effort, the compiler's own `emit` calls remain
  by-name indistinguishable.
- **Owner ruling, 2026-12-26 (#12132)**: Java's diamond `new ArrayList<>()` is not a `generics` site. The sentence counts
  "the bracketed parameters", and an empty list names none. `List<String> xs = new ArrayList<>();` is one hit, the
  declared type; `new ArrayList<String>()` still counts.
- **Owner rulings, 2026-12-26 (#12170)**, applied in python, embedded_python, javascript, typescript, java, kotlin, go, rust,
  csharp, cpp, c, ruby, php and swift:
  - `listeners`: a shutdown or crash hook (`addShutdownHook`, `panic::set_hook`) is a site, like a signal handler. Waiting for a
    file descriptor or socket to be ready (`epoll_ctl`, `kevent`, `selectors.register`, NIO `register`) is `events`'. Assigning a
    handler property (`el.onclick = fn`) is a site, as C#'s `+=` is; assigning `null` is not.
  - `test_skip`: a skip decided while the test runs (`pytest.skip()`, `t.Skip()`, `assumeTrue`) is a site. A
    mock, stub, fake or spy is not: the test it serves still runs. Removed from the 19 languages that counted one.
  - C++ `listeners` no longer reads a bare `handler`, `callback(` or `connect(a, b)`: a name, a call of the handler, a socket.

## Addendum: `auth_middleware` joins the family (#3004)

The #2897 batch left one schema-registered domain sensor out because it had no rules to
measure: `auth_middleware` (short key `def_auth`) sat in `SIGNAL_SCHEMA`, the DB column map,
the density schema and the `connectivity` surface family with **zero producers in the
registry** — an always-zero dimension. #3004 (found by the #2990 COBOL/CICS census: `EXEC
CICS SIGNON`/`SIGNOFF`, `VERIFY PASSWORD`/`PHRASE`, `QUERY SECURITY` and embedded `EXEC SQL
GRANT`/`REVOKE` had no owner anywhere in the base schema) activated it as a first-class
hybrid sensor with the sibling rollout shape: a rule or a contract-level `None` in every
registry language that carries the other four sensors.

- **Sentence**: *A site that performs or gates authentication or privilege -- a sign-on or
  sign-off, a credential verification, a permission or security query, a privilege GRANT or
  REVOKE, or the registration of an auth middleware or filter -- at its invocation.*
- **One owner for the whole auth/privilege surface.** db2_sql's `GRANT`/`REVOKE` moved here
  from `encapsulation` (reversing that half of #2766/#2511 deliberately — an x-ray query for
  "the auth surface" must light up DCL scripts, CICS sign-on handlers and framework
  middleware on the same dimension). db2_sql's `encapsulation` keeps
  `DECLARE GLOBAL TEMPORARY TABLE`.
- **Bare words never count.** The #2990 census's `SIGNON n=14` was carddemo paragraph names
  (`SEND-SIGNON-SCREEN`) and comments, not one real `EXEC CICS SIGNON`; every rule in the
  rollout anchors to the invoking form (`EXEC CICS`/`EXEC SQL`, a call, an annotation), the
  same #2899 discipline as the batch.
- **Golden coverage (#4108 slice 15)**: `cryptography` (`arch_crypto`) is import-anchored with a live rule in four languages
  (python, embedded_python, javascript, typescript). `tests/extraction/languages/test_cryptography_live_rules.py` scans one
  planted file per import shape (12 fire, 8 look-alikes stay 0, embedded_python's boot.py) and finds the detection sound.
  The finding is a name-list gap: pycryptodome (`Crypto`), `nacl`, `jwt`, `passlib`, `paramiko`, `gnupg`, and npm `bcryptjs`,
  `jose`, `tweetnacl`, `node-forge` do not count (strict xfails there; adding them moves golden).
- **Vector parity**: the slot already existed, so activating producers changes no feature
  width and no `feature_contract_sha` — but the dimension goes from constant-zero to live,
  so the archetype brains were retrained with the activation (see
  `gitgalaxy-population-analyses`).

## Addendum: `system_config_mutation` joins the family (#3084)

The modernization need behind rejected #2486 — "which jobs/scripts durably reconfigure
shared infrastructure?" — had no schema slot: `_dependency_capture` shows a job *touches*
`DFHCSD`, nothing says it *mutates* it. #3084 adds the sensor as a brand-new key (the first
family addition that widens the archetype vector, unlike #3004's dormant-slot activation).

- **Sentence**: *A site that durably mutates shared infrastructure or subsystem
  configuration -- a resource-definition update against a system catalog or control store,
  a persistent system-parameter, registry or service-configuration write -- in the mutating
  utility's or primitive's own invocation or statement form.*
- **One owner, four boundaries.** A privilege `GRANT`/`REVOKE` or any auth gate is
  `auth_middleware`'s (#3157 claimed the whole auth/privilege surface; the #3084 filing's
  GRANT/REVOKE row predates that merge and is superseded). Execution risk is
  `high_risk_execution`'s and #2751's exclusion of fixed-command utilities stands — this
  signal owns the *step shape by intent* (`PGM=DFHCSDUP` is the CSD update utility), never
  the risk. Program-own runtime writes stay `state_mutation`'s; scope-local symbols (JCL
  `SET`, dockerfile `ENV`) stay `globals`'; single-item teardown stays `cleanup`'s. IDCAMS
  is excluded: its intent is dataset lifecycle/catalog (`DEFINE CLUSTER` creates the job's
  own datasets — owning it here would be a #2898 drift row); catalog-level `DEFINE
  ALIAS`/`ALTER` is recorded as an open boundary question on #3084.
- **v1 rollout**: one live rule (jcl `\bPGM=DFHCSDUP\b` — crucible incidence 6/186 files,
  cics-genapp `cdef121–125.jcl` + cbsa `CBSACSD.jcl`) and a contract-level `None` in all 38
  sibling languages. jcl carries no other domain-sensor key, so it lands as a deliberate
  39th carrier. shell/powershell/rexx/hlasm/cobol `None`s say *deferred, see #3084*: the
  surface exists (`sysctl -w`, `Set-ItemProperty HKLM:`) but anchored crucible incidence is
  4/256 and 2/124 files respectively, with string-literal false-positive shapes (#2899) in
  both — not worth owning until it is. Unplanted in keyword-rosetta; `declared`, not
  `stated`.
- **Golden coverage (#4108 slice 13)**: seven languages now carry a live rule (jcl, csd, postgresql, crystal, fsharp,
  acs, zscript). The golden fixture fires only csd (6 files) and jcl (6 files); language-crucible has no crystal / fsharp /
  acs / zscript directory and its sql files hold no `ALTER SYSTEM`-shaped statement, so the other five are a corpus gap, not
  broken detection. `tests/extraction/languages/test_system_config_mutation_live_rules.py` scans a planted file per
  language and pins a count, plus a look-alike that must stay 0. Known limit: crystal's rule matches inside a string
  literal (the #2899 shape; strict xfail in that test).
- **Golden coverage (#4108 slice 14)**: `auth_middleware` has a live rule in 27 languages but the golden fixture fires
  in only six (c, java, php, ruby, solidity: one file each; powershell: six), 11 of 3,364 files. The other 21 live rules
  (cpp, crystal, csharp, dart, fsharp, go, haskell, javascript, kotlin, objective-c, perl, pli, cobol, python,
  rust, scala, shell, swift, typescript, zig, postgresql) are a corpus gap, not broken detection.
  `tests/extraction/languages/test_auth_middleware_live_rules.py` scans a planted file per language and pins a count in
  `def_auth`, plus a look-alike that must stay 0. Known limit: python's `check_password(` alternative lacks the
  `(?<!def )` guard its `authenticate(` sibling has, so `def check_password(` counts (strict xfail in that test).
  db2_sql, hlasm and sql-extension dispatch are not planted here.
- **Vector parity**: appending the key grows `SIGNAL_SCHEMA` 97→98; the candidate archetype
  feature set grows 83→84 but stays unread until retrained — the v2.8.1 self-describing
  brains classify from their own recorded feature names, so shipped brains simply ignore
  the new key and archetypes are unchanged at scan time (this is the "non-breaking"
  property #3084's filing noted). The retrain owed at merge (batched with #3157's) makes
  the dimension live; `feature_contract_sha` re-pins in the retrain PR, not the signal PR.

## Addendum: `system_config_mutation` rules for cobol, shell and powershell (2026-12-31, #12598)

- **Decision**: corpus rarity no longer defers a cell. The construct exists in the language, so `None` read as "this code
  does not do that". This replaces the v1 rollout note above for these three.
- **cobol**: `EXEC CICS SET <resource>` (not `SET TASK`, which is process control), SPI `CREATE` / `DISCARD`, and the
  `CSD` verbs that change the CSD. `INQUIRE`, `DOCUMENT CREATE`, `CSD LOCK` / `UNLOCK` do not count.
- **shell**: command position only: `sysctl` writes and loads, `systemctl` unit-file and default verbs, `update-rc.d`,
  `chkconfig`, `update-alternatives`, `hostnamectl` / `timedatectl` / `localectl set-*`, `defaults`, and
  `firewall-cmd --permanent`. Starting or stopping a service does not count.
- **powershell**: service, firewall-rule and registry cmdlets (item cmdlets only when the line names a registry path),
  `reg`, `sc.exe`, `netsh`, `setx`, and machine or user environment variables.
- **Known misses**: a powershell registry path held in a variable or piped in, and
  other host tools (`launchctl`, `ufw`).
- **Still deferred**: db2_sql and python (#12598). python is a core keyword-depth language, so its rule needs a blind
  first set in the same PR. The CICS verb list was not checked against IBM's manual.

## Addendum: `system_config_mutation` rules for csharp and tcl (2027-01-01, #12598)

- **csharp**: `Registry.SetValue`, writes on a registry hive, `CreateSubKey` / `DeleteSubKey` / `DeleteSubKeyTree`,
  `SetValue` / `DeleteValue` on a receiver named for a registry key (`regKey`, `subKey`, `rk`) or chained on
  `OpenSubKey`, any `SetValue` naming `RegistryValueKind`, `SetEnvironmentVariable` with a `Machine` or `User` target,
  IIS `ServerManager.CommitChanges`, and `ManagedInstallerClass.InstallHelper`.
- **tcl**: the core `registry set` and `registry delete` commands, with `-32bit` / `-64bit`. `get`, `keys`, `type`,
  `values` and `broadcast` do not count.
- **Known misses**: csharp `key.SetValue` with no value type; `sc`, `reg` or SQL `ALTER SYSTEM` / `sp_configure` held in
  a string (a process or a query runs it); WMI method calls; P/Invoke service calls. tcl `exec`-run utilities and
  `twapi` services.
- **Evidence**: the csharp blind first set (written by Claude Haiku: the Gemini quota was used up) scored 2 of 10 on the
  first draft of the rule and 4 of 10 after it; 4 of 4 lookalikes did not count. No hidden set has been scored.

## Addendum: ruby `add_index` is not `system_config_mutation` (2027-01-02, #10807)

`add_index` is schema DDL on the application's own tables, not a change to shared system configuration. Precedents:
IDCAMS `DEFINE CLUSTER` is excluded, and postgresql counts `ALTER SYSTEM` / `DATABASE` / `ROLE`, not `CREATE INDEX`.
Ruby's cell stays a stated absence. This was decided by precedent, not by an owner ruling; the owner may overturn it.

## Addendum: `serialization_parsing` scope (#12209)

- **Sentence** (unchanged): *A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML,
  CSV, protocol buffers, a marshal or unmarshal -- at its invocation.*
- **Owner ruling, 2026-12-27**: count only real calls that read or write a structured format. OUT: base64/hex/URL
  encoding, fixed binary packing, building a parser without calling it. IN: HTML parsing.
- **Applied so far**: go and rust. So `json.NewDecoder(r)`, `csv.NewWriter(f)` or `gob.NewEncoder(w)` alone is no site;
  the `Decode` / `Read` / `Write` call on the value is. Go reads those calls from the value's declared type or
  constructor (`core/go_bound_calls.py`). The other
  languages follow the #12293 rules, which this ruling has not been checked against.

## Addendum: `telemetry` rulings (2026-12-27, #12194)

- **Sentence** (unchanged, `docs/planted_family_contracts.md`): *A call that records a log line, a metric or a trace
  through a logging or observability framework, as opposed to a bare print to standard output.*
- **Owner rulings, 2026-12-27**:
  1. Logger setup and logger annotations do not count: `getLogger`, `openlog`, `@Slf4j`, `[LoggerMessage]`.
  2. Creating a metric instrument does not count; only recording to it does.
  3. An "is debug on?" check does not count: `isDebugEnabled`, `log_enabled!`, `tracing::enabled!`.
  4. A standard-library log writer counts: go `log.Printf` is not a bare print.
- **Applied so far**: java, kotlin, c, cpp, go, rust, csharp, scala, groovy, yacc, php and swift. The other languages
  have not been checked against these four.
- **Reading used**: a tracing attribute that opens a span (rust `#[instrument]`) records a trace and still counts;
  ruling 1 is about logger setup.
- **Known limit**: an instrument held in a variable is known by its name (`requestCounter.increment()`), so one named
  otherwise is missed, and a plain adder named like an instrument counts.
