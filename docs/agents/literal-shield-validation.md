# Per-language string-literal shields: spec, validation bar and results (batch 1 2026-11-29, batch 2 2026-11-30)

**Shipped: 38 languages.** Batch 1 (2026-11-29, 14): ruby, shell, perl, r, julia, lua, powershell, elixir, erlang, haskell, ocaml,
fsharp, scheme, matlab. Batch 2 (2026-11-30, 24, see "Batch 2" below): ada, cobol, css, fortran, hcl, yaml (tree-sitter agreement) and
abap, acs, assembly, crystal, db2_sql, dockerfile, hlasm, livecode, makefile, nim, nix, pli, postgresql, rexx, sqlite, tcl, yacc, zscript
(owner policy (a): no usable tree-sitter oracle, so traps + a 30-literal hand read). `embedded_python` (MicroPython) uses the python
shield. **Held back: easytrieve, clist** (specs and traps stay in `literal_shields.py`): there is no real source file we may read for
the hand read.

Owner decision 2026-11-29 (PR #9628): a keyword inside a string literal is not a code-structure hit. `detector.StructuralExtractor`
applies the `outside_literals` scope filter to every code-stream family rule of a *string-masked* language
(`gitgalaxy/standards/string_evidence.py`, `STRING_MASKED_LANGS`). The 19 languages of #9628 use the brace slicer's or python's shield.
Every other language needs its OWN shield, because the python-shaped one reads a lisp `'x`, a lua `#t`, a shell `#` or a haskell
`foldl'` as a literal and swallows the lines after it.

`gitgalaxy/core/literal_shields.py` holds one literal spec per language (`SPECS`: comment markers, quote forms with escape, doubled-quote
escape and interpolation hole, and the names of the language's context-sensitive forms) and one scanner that runs it.
`shield_literals(code, lang)` returns the code stream with every literal and comment character blanked (same length, newlines kept,
interpolation-hole code kept as code); the engine builds it once per file segment through the existing `outside_literals` cache.
A language is in `LITERAL_SHIELD_LANGS` only when it passes the bar below.

## Rules shared by every language

* An unterminated literal or block comment ends at the end of its opening line. It never swallows the rest of the file.
* A context-sensitive opener that is not clearly a literal is left as code: division vs regex, modulo vs `%w`, transpose vs string,
  prime vs char, `$#` vs comment, `s => 1` vs `s///`.
* Interpolation holes (`#{}`, `${}`, `$()`, `@{}`, `{}` of `$"..."`, `[...]` of tcl) stay code, DELIMITERS INCLUDED (the opener `#{` / `$(` / backtick, the closer and `$` of `$name`; a rule match can start at the opener, e.g. shell `time_date_logic` on `"$(date)"`, #9659 follow-up); strings
  inside a hole are shielded in turn. A hole that does not close within 4000 characters, or nests deeper than 12, is literal text.
* One linear pass with a hard work bound (6 steps per character + 100000), so no input can make it quadratic. The bound is the guarantee,
  not a wall-clock figure: 400 KB of repeated unterminated openers takes under 0.4 s in most languages, but some shapes take longer
  (measured 2026-11-30: fsharp 4.3 s and shell 1.7 s for 410 KB, abap `|{` 1.25 s for 273 KB, tcl about 1 s).
* The rule families that read a literal as their evidence (a backtick command, `qx()`, `%x{}`, `%r()`, `qr//`, `~r//`) are on the
  `READS_STRINGS_RULES` allowlist with a reason (10 entries). A Haskell `{-# ... #-}` pragma is left as code (the `decorators` rule reads it).

## The bar (all required before a language joins `LITERAL_SHIELD_LANGS`)

**No usable oracle (owner policy (a), 2026-11-30).** Where tree-sitter has no grammar for the language, or fails on most corpus files, or
has no string node, step 2 is replaced by a hand read of 30 random shielded literals (fixed seed; `tests/tools/literal_shield_sample.py`,
or `literal_shield_oracle.py --sample N --seed S`) with 0 wrong spans, plus a check that no shielded literal runs past its line where the
language has no multi-line form. Every other step still applies.

1. Shield traps written from the language's own spec (`tests/test_literal_shields.py`, 149 traps). Each trap is a snippet with the
   expected blanked output marked in place: escapes and an escaped delimiter, multi-line / heredoc forms, a comment marker inside a
   string, a string marker inside a comment, the language's own ambiguity, holes kept as code, an unterminated literal that must not
   leave its line.
2. Agreement with tree-sitter on the pinned corpus (`tests/tools/literal_shield_oracle.py`, language-crucible v1.9.0). For every file of
   the language the characters the shield calls literal (delimiters and interior; not comments, not holes) are compared with
   the characters tree-sitter calls a string/char/regex/heredoc node minus its code holes; whitespace is not compared. Agreement =
   both / (both + shield-only + tree-sitter-only). Required >= 99.5% on every file tree-sitter parses without error, every disagreement
   read by hand, no cascade. Run on the file as written (`raw`) and on `Prism`'s code stream (`--stream code`), the text the engine
   really shields.
3. A blank-nothing mutant: the engine A/B (`--ab`) reports 0 dropped hits for a shield that blanks nothing and > 0 for the real one;
   `tests/test_literal_shields.py` pins the same per language on a `branch` snippet.
4. The decoy protocol's G6a string gate flips true -> false (`--decoy`, on a COPY of `tests/family_validity_baseline.json`, nothing
   written).
5. Performance: one shield build per file segment (pinned by a test), timed on the largest corpus file of each language.

The table below is on tree-sitter-language-pack 1.21.0. It was re-run on 1.24.0 (CI's pin, `ci/requirements/treesitter.txt`; no CI-matched
venv exists on the box, so the pack was installed with `pip install --target` and put first on `PYTHONPATH`): the numbers are identical for 12 of
the 14 languages; powershell has 29 error files instead of 37 and 99.94% on the error-free ones (99.25% all files); every language still
holds the bar.

## Results

Corpus files compared; `ts err` = files tree-sitter parsed with an error (its string nodes are not trusted there; every large
disagreement in them was read, see below).

| language | files | ts err | literal chars in both | agreement, all files | agreement, error-free files | agreement, all but reviewed ts defects | code stream, error-free |
|---|---:|---:|---:|---:|---:|---:|---:|
| ruby | 31 | 0 | 40776 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| shell | 263 | 12 | 267156 | 97.6512% | 99.8153% | 99.9297% | 99.7962% |
| perl | 21 | 0 | 77666 | 99.3959% | 99.3959% | 99.9834% | 99.9744% |
| r | 30 | 0 | 14368 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| julia | 30 | 0 | 118223 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| lua | 113 | 0 | 104575 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| powershell | 124 | 37 | 239745 | 99.2622% | 99.9885% | 99.2622% | 99.9867% |
| elixir | 34 | 0 | 225665 | 99.9991% | 99.9991% | 99.9991% | 99.8714% |
| erlang | 28 | 0 | 11181 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| haskell | 41 | 0 | 14096 | 99.0792% | 99.0792% | 100.0000% | 99.0792% |
| ocaml | 30 | 3 | 1641 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| fsharp | 22 | 0 | 4001 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| scheme | 13 | 6 | 12129 | 99.9506% | 100.0000% | 99.9506% | 100.0000% |
| matlab | 28 | 0 | 63429 | 100.0000% | 100.0000% | 100.0000% | 100.0000% |
| nim (held back) | 30 | 25 | 13403 | 98.7766% | 100.0000% | 98.7766% | 100.0000% |
| crystal (held back) | 30 | 18 | 8101 | 89.7121% | 100.0000% | 89.7121% | 100.0000% |
| tcl (left out) | 146 | 143 | 50591 | 50.9908% | n/a | n/a | n/a |

Evidence is weak for ocaml (1641 literal characters), fsharp (4001), nim and crystal (tree-sitter errors in 25 of 30 and 18 of 30
files, so the error-free subset is a handful of files). For nim and crystal 20 random shielded literals each were read by hand and
all were right; the traps carry the rest.

### Reviewed disagreements: tree-sitter is the one that is wrong

* perl `spamassassin/PerMsgStatus.pm` (461 chars): tree-sitter-perl reads the `$/` in `s/[...]*$//;` as the variable and runs the
  substitution on past its delimiter. Perl ends the pattern at the first unescaped delimiter. Everything it then calls a string up to
  line 2738 is code. (`Template.pm` line 272, 7 chars: a string inside an `@{[ ... ]}` hole; the oracle blanks the whole hole.)
* shell `moby/check-config.sh` (parse error; 6012 chars): `$(wrap_color '(...)' ...)` mis-parsed. `bash -n` accepts the file and the
  longest shielded literal in it is 2 lines. `linux/multisound.sh` (218): tree-sitter does not see a heredoc body after
  `<< 'SHAR_EOF' > file &&`. `curl/appveyor.sh` (94): it does not see `'Release'` in `[[ x = *'Release'* ]]` as quoted.
  `moby/dockerd-rootless-setuptool.sh` (132): the name inside `${instructions}` in a heredoc body (a hole: code in the shield).
* powershell (37 parse-error files, 1444 shield-only and 338 tree-sitter-only chars): switch labels `"win-arm64" {`, `"${env:X(x86)}\..."`,
  and the `` `n`n" `` escape sequence are mis-parsed. `roslyn/UploadPerfProject.ps1` (error-free, 8 chars): `/Source:"$MyDir"`,
  a quote inside a native-command argument is a string; tree-sitter reads one word.
* haskell `xmonad_core/src_XMonad_Core.hs` (131): the string in the `#else` branch of a CPP `#if`, and the string inside a
  `{-# DEPRECATED ... #-}` pragma.
* scheme `racket/io.ss` (6): the char names `#\nel` and `#\ls`. nim `asyncfutures.nim` (165): `): owned(Future[T]) =` after a default
  string, tree-sitter parse error. elixir `bitwise.ex` (2): the `:` after a quoted keyword `"~~~":` belongs to tree-sitter's node.
* crystal (18 parse-error files): `/.../` regex literals and strings after `%w` / macros that tree-sitter dropped; tcl: the grammar
  fails on 143 of 146 files.

## m4: held back in #12158, shipped in #9640 (2026-12-31)

Only a `"..."` value is a literal; `[...]` and `` `...' `` hold macro bodies and stay code. A `"` not closed on its line is code
too (the goldens showed it dropping two comment markers in COBOL embedded in an autotest `.at` file). Hand read (seed 1130, language-crucible
`data/m4`, the 36 `.m4` / `.ac` / `.am` files via `--files`, 3144 literal spans, none over one line): 30/30 right. A/B of the engine's
family counts on those files: no hit dropped, so the change shows only where a string holds rule text (traps and the blank-nothing
mutant in `tests/test_literal_shields.py`). Prism now reads `#` after `$` or `${` as code (`$#`, `${#var}`); it cut the rest of the line.

Limits: a macro m4 would expand inside `"..."` is masked; `changequote` / `changecom` are not followed; `#` inside `[...]` reads as a
comment; a shell `'...'` stays code.

## Held back in batch 1, shipped in batch 2: tcl, nim, crystal

Batch 1 held tcl back because a braced word is code (the body of `if`, `proc`) or data (a SQL text, a JSON value) depending on the
command, and a `"` inside data braces paired with a later one (3 of 20 read spans wrong: `json101.test`, `fts5aux.test`). Batch 2: inside
braces a quoted word must now close on its own line (unless the line ends in a `\` continuation); both bad files have no multi-line
literal left, and a fresh 30-literal read plus 30 drawn only from inside braces were all right. nim and crystal passed a fresh 30-literal
read (crystal after two fixes, below). All three ship under the owner's policy (a) of 2026-11-30.

## Known limits (each is a trap-free corner, not a cascade)

* ruby / crystal: `x /y/` after a plain identifier is read as a regex when there is a space before and none after; bare `<<ID` needs an
  upper-case ID; `__END__` data is not cut; `#@x` interpolation is not special.
* shell: `case` patterns with a lone `)` inside `$( ... )`; `${var#'}'}` style quoting inside parameter expansion is read as in `bash`.
* perl: `s{..}{..}e` replacement is blanked although `e` makes it code; subscript interpolation `$h{...}` is not a hole (only `@{ }` and
  `${ expr }` are); `__END__` / `__DATA__` stop the shield; formats; the old `'` package separator.
* powershell: curly "smart quotes" (accepted by PowerShell as quotes) are not handled.
* erlang: OTP 27 triple-quoted strings and `~"..."` sigils; quoted atoms are left as code on purpose. haskell: `"""` multiline strings,
  quasi-quotes `[x| ... |]`. ocaml: `{%ext|...|}`. f#: `$$"""` extended interpolation. scheme: `#;` datum comments and racket
  `#<<` here strings. matlab: Octave `#` comments and `\` escapes in `"..."`. nim: pragma braces `{. .}` are code.

## Performance

Largest corpus file of each language, best of 3, engine `splice` before (not masked) and after, plus the shield alone
(box load average ~9): shell `configure-helper.sh` (143 KB) shield 23 ms, engine 0.190 -> 0.210 s (+10%); powershell `packaging.psm1`
(226 KB) shield 29 ms, 0.476 -> 0.487 s (+2%); perl `Bug.pm` (156 KB) 16 ms, 0.264 -> 0.280 s; matlab `eeglab.m` (121 KB) 17 ms,
0.115 -> 0.131 s; scheme `io.ss` (297 KB) 13 ms, 0.245 -> 0.257 s. Every other language adds under 12 ms. The shield is built once per
segment (1 call per `splice`, pinned in `tests/test_literal_shields.py`).

## Re-run

    export LANGUAGE_CRUCIBLE_PATH=<language-crucible at the pinned tag>
    python tests/tools/literal_shield_oracle.py --lang ruby shell --json OUT.json          # agreement, raw
    python tests/tools/literal_shield_oracle.py --lang ruby --stream code                   # agreement, engine code stream
    python tests/tools/literal_shield_oracle.py --ab OUT.json                               # engine A/B + blank-nothing mutant
    cp tests/family_validity_baseline.json /tmp/baseline_copy.json
    python tests/tools/literal_shield_oracle.py --decoy /tmp/baseline_copy.json             # G6a on a copy, writes nothing

## #9640: the comment-stream families and strings

Measured on the engine as it is (default mask on), strings blanked in the source by tree-sitter, hits before minus after
(`tests/tools/family_string_mask_diff.py` measures the engine WITH the default switched off, so its #9640 numbers are the pre-#9628 ones).

* After #9628 the 19 brace languages already read 0 string hits in `dead_code`, `planned_debt`, `fragile_debt`, `ownership`,
  `spec_exposure`: those families are not on the exempt list and their rules also run over the code stream, where the filter drops them.
* The leak that remained was Prism's routing: python/ruby triple-quoted strings, php heredocs, powershell here-strings and groovy
  triple-quoted strings were sent to the COMMENT stream so their code-shaped text never reached the slicer. `comment_analysis` then read a
  numpy C template (`#if defined(...)`), a SQL text or a `TODO` inside them as a comment. Python before the fix: `dead_code` 33 of 45
  hits in strings, `planned_debt` 15 of 65, `fragile_debt` 5 of 27, `ownership` 5 of 7.
* The fix is in Prism (`_prism_scripting.py`), not in the filter: the string is still blanked from the code stream, but it only reaches the
  comment stream when it stands alone as a statement (a python docstring, an attribute docstring, a block-comment string). An assigned,
  passed or returned string is data. php, powershell and groovy strings no longer go to the comment stream at all.
* Python after the fix: `dead_code` 12 hits, 0 in strings; `planned_debt` 59 (9 in strings, all docstring-position strings); `fragile_debt`
  27 (5, same); `ownership` 7 (5). A TODO in a docstring still counts: a docstring is documentation. `doc` falls 1929 -> 1713 (the assigned
  triple-quoted strings were being counted as documentation).
* The 14 new languages: 0 string hits in `dead_code`, `fragile_debt` except shell 3, perl 1; `planned_debt` except shell 2, ruby 1, elixir 1
  (comment markers Prism routes from inside a quoted string). `doc` in julia and elixir is docstring text by design.
* `doc` stays exempt. `structural_boundaries` and the other structural counts are out of scope (a `def` in a string needs its own look).
* `unreferenced_by_name`: #9638 saw it go UP when strings are blanked (python +162 of 1821). The engine's census never goes through
  `outside_literals`, so the default does not move it (pinned by a test): a name written in a string stays a reference. No exemption is
  needed; blanking the census input would be a separate decision.

## Hole delimiters stay code (follow-up to #9659)

The first version blanked the opener and closer of an interpolation hole (`$(`, `${`, a backtick, `#{`, `@{`, `{` of `$"..."`) and kept
only the hole's text. A rule match is judged by its FIRST non-blank character, so a match that STARTS at the opener was dropped even
though the construct was real code: shell `time_date_logic` begins at the `(` of `"$(date)"` (prefix class `[;&|({`)]`), and shell
`safety` reads `${X:-d}` / `${X:?msg}` guards. Shell parser-cell recall for `time_date_logic` fell 1.00 -> 0.50. Fixed: the delimiters
are code, like the text between them (`tests/test_literal_shields.py`: every hole form of every shipped language, delimiters and
content survive; per-language engine tests where a real construct in a hole counts). Keeping a delimiter cannot add a false hit: the
filter only ever drops matches, so the shielded text is a superset of code. Measured on the pinned corpus, main (#9659) -> fixed, over
all function columns: nothing changes in the other 13 languages; shell `def_safety` 61 -> 470 (pre-#9659: 472), `arch_io` 710 -> 731,
`arch_time` 7 -> 16 (pre: 16), `arch_globals` 44 -> 49, `state_pointers` 0 -> 3.

## Batch 2 (2026-11-30): 24 languages

Same bar, same scanner. Six branches were built in parallel off one base and merged; numbers are on language-crucible v1.9.0 and agree on
tree-sitter-language-pack 1.21.0 and 1.24.0 (CI's pin) unless shown. "Hits dropped" is the engine A/B (`--ab`): the blank-nothing mutant
drops 0 in every language and every member has an in-the-engine test with the mutant (`tests/test_literal_shields.py`).

### With a tree-sitter oracle

| language | files | ts parse errors | agreement, error-free files | all but reviewed ts defects | hits dropped | biggest movers |
|---|---:|---:|---:|---:|---:|---|
| ada | 50 | 0 | 100% | 100% | 405 | branch -280 |
| fortran | 39 | 7 | 99.77% | 100% | 162 | structural_boundaries -56 |
| cobol | 566 | 327 | 91.63% raw, 93.88% code stream | 99.991% (error-free files without continued literals) | 660 | io -198, branch -121, state_mutation -112 |
| hcl | 30 | 0 | 100% | 100% | 39 | branch 43 -> 19 |
| css | 38 | 8 | 100% | 100% | 0 (snippet test) | |
| yaml | 44 | 0 | 100% | 100% | 15 | branch 333 -> 319 |

COBOL: tree-sitter-cobol needs a whole program, so bare copybooks are parse errors (58% of the files); 30 literals read by hand from
those files were all right, and the error-free set is still large (239 files, 124k literal characters). Almost all remaining
disagreement is one tree-sitter defect: of a literal continued with `-` in column 7 it marks only the last segment a string
(`TS_DEFECT_LINES`). 14 cobrix copybooks hang tree-sitter and are skipped (`TS_HANGS`). `==pseudo-text==` stays code on purpose.
Fortran: `INCLUDE "mpif.h"` has no string node in the grammar.

YAML block scalars (`run: |`) are left as CODE: they are embedded programs, and blanking them would delete real hits
(debug_prints 164 -> 2, high_risk_execution 33 -> 1). Only quoted scalars are shielded.

### Policy (a): traps + 30 hand-read literals

| language | why no oracle | hand read | hits dropped | biggest movers |
|---|---|---|---:|---|
| sqlite, postgresql, db2_sql | tree-sitter-sql fails on 49/73, 15/15, 13/16 files (where it parses: 100%) | 30/30 each | 0, 0, 156 | db2: structural_boundaries -62, test -56 |
| livecode | no grammar | 55/55 | 517 | structural_boundaries -136, branch -87 |
| dockerfile | the grammar does not lex RUN shell | 30/30 | 2 | |
| makefile | the grammar has no string node | 30/30 | 6 | io 37 -> 32 |
| assembly | tree-sitter-asm fails on 220/228 (the 8 others: 100%) | 30/30 | 64 | structural_boundaries -32, bitwise_ops -19 |
| nix | weak evidence only (100% on 12 files) | | 0 | its only rule, `calls_out`, is exempt |
| pli, rexx, abap, hlasm | no grammar | 30/30 each | 0, 106, 49, 0 | rexx cleanup 13 -> 2; abap pointers 1133 -> 1095 |
| nim, crystal, tcl | grammar fails on most files (tcl 143/146) | 30/30 each (+30 inside tcl braces) | 45, 53, 301 | tcl branch 2644 -> 2542; crystal high_risk_execution 23 -> 7 |
| yacc, zscript, acs | no grammar | 30/30 each (acs: one real file) | 75, 55, 0 | yacc bitwise_ops 1095 -> 1056 |

SQL: `"quoted"` (and sqlite backtick / `[name]`) identifiers are names, left as code; postgres `$$` / `$tag$` bodies are PL/pgSQL code,
their own `'...'` strings shielded; a backslash escapes only in postgres `E'...'`.

### Fixes made on the way (they move counts outside the 24)

* Scanner: a line hook that consumed line 1 (a pod block, `=begin`, a lex pattern) was ignored, so line 1 was scanned again (perl,
  ruby agreement unchanged).
* Prism: `#{` is never a comment in crystal and elixir (ruby's #3646 rule); it cut lines such as `"Basic #{enc("#{u}:#{p}")}"` (51
  lines of crystal `client.cr`). Shipped elixir improves: code-stream agreement 99.18% -> 99.88% over all files.
* Prism, assembly: `//` and `/* */` comments now leave the code stream (gas; never in NASM, where `//` is signed division; dialect
  read from the text), and the `/* */` pass no longer lets an apostrophe in prose pair across lines. coding_loc 42,463 -> 41,057.
* Prism, ABAP: a `"` inside a `'...'` text field, a `` `...` `` string or a `|...|` template is not a comment (56 lines in 5 files kept
  more code; pointers 1133 -> 1137, state_mutation 1387 -> 1391, both real code the cut hid).
* HLASM rules: the `EXEC` alternation no longer matches inside a quoted operand and the `pointers` `=A(` arm steps over strings
  (families counting a keyword inside `MNOTE '...'`: 10 -> 1); no validity cell moved.
* Decoy runner G6a counts hits above the same line with `SENTINEL_NOOP` in the string (as G4 / G6b), so a template's own code
  (`s = '...'`, `const char *s`, db2 `SYSIBM.`, dockerfile `ENV`) is no longer reported as a string leak.
* Dockerfile RUN steps follow `SHELL ["pwsh"]` quoting; livecode `$#` is not a comment; two quadratic continuation walks were bounded.

### Evidence that IS a quoted name or command (found by the integration test run and a corpus sweep)

A rule whose evidence sits inside quotes by the language's own design must not lose it to the shield. Four cases, each fixed
at the right layer and pinned by a test that the same text in a message still does not count:

* cobol: a called program's name (`CALL 'MQGET'`, `'ZUNIT'`, `'CEEDUMP'`, `'MQPUT'`, `'CEE3ABD'`, `'DSNTIAR'`): the rule arms
  start at `CALL` (code) and take either quote.
* abap: lock function modules (`CALL FUNCTION 'ENQUEUE_...'` / `'DEQUEUE_...'`) for `concurrency` and `sync_locks`, the same way.
* hcl: a block label (`resource "aws_sns_topic" "x" {`) is a name every hcl rule reads; `f_hcl_label` keeps it as code and the
  oracle leaves block labels out (`TS_SKIP_PARENT`; agreement stays 100%).
* rexx: a clause that BEGINS with a string (`"FREE DD(X)"`, `If RC = 0 Then "EXECIO ..."`, `Address ISPEXEC '...'`) is a host
  command REXX hands to TSO / ISPF, so it is code (`f_rexx_command`), as a yaml `run: |` block is.

The sweep (`hits the shield drops`, by rule, with examples, for every batch-2 language on the corpus) found nothing else of this
kind: the rest are messages, descriptions, file names and comparison values.

### Known limits (batch 2)

* cobol: the column-7 `*` / `/` comment check also fires on a tab-indented line with `*` at index 6; comment-entry prose is read as code.
* fortran: Hollerith constants; a fixed-form column-6 continued literal. ada: a char literal right after `)`.
* sql: sqlite's fallback of an unresolvable `"x"` to a string; MySQL `#` and backslash escapes (not these dialects).
* hcl `$$${x}`; css SCSS `//`; yaml plain multi-line scalars; nix `$${` in `''` strings; dockerfile `# escape=` (Prism strips it);
  makefile `define ... endef`; assembly `@` / `!` / `\` comment dialects (and Prism's `#` stripper still cuts ARM `#1`, pre-existing).
* pli continued strings; rexx `--` comments; abap a `"` comment inside a multi-line hole; hlasm an operation in column 1 with no label.
* tcl: a braced data word is shielded only where it holds a one-line `"..."`; crystal/ruby: Prism still cuts at `#` in a regex class.
* tcl: a script passed as a quoted word (`uplevel 1 "..."`, `eval "..."`) is a string by Tcl's syntax and is shielded, as shell
  `eval "..."` is. rexx: a command passed as an ARGUMENT (`call bpxwdyn 'free dd(x)'`) is shielded (3 hits on the corpus).
* ada: Prism leaves some `--` comment lines in the code stream; the shield blanks them (correct, but the gap is Prism's).

### tcl: strings inside braced expressions (#10754)

Two shapes inside braces, both single-line: a quote right after an expression operator (`==`, `!=`, `<`, `>`, `(`, `,`) opens a
string even mid-word, and a string closed on its line may be followed by `)`, `,` or an operator (`"yes") || $y`). The batch-1 data
case (a `"` in braced SQL that pairs with a quote on a later line) stays code; the multi-line braced string stays a known limit.

* Traps (`tests/test_literal_shields.py`): `($x eq "yes") || $y`, `[permutation]=="x"`, `"x"&&$b`, plus controls: a mid-word quote
  outside braces and the batch-1 data case stay code.
* `literal_shield_oracle.py --lang tcl`: 146 files, tree-sitter errors on 143; error-free files 100% agree, fp=0 fn=0 there.
* Fresh hand read, seed 10754, 30 of 3853 literals (`literal_shield_sample.py --lang tcl --n 30 --seed 10754`): 30/30 right,
  including `$outfile==""`, `$name ne "MacPorts"` and a `"John",` data string (shielded by the new `,` close).
