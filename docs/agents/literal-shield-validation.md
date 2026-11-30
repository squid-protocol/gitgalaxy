# Per-language string-literal shields: spec, validation bar and results (batch 1, 2026-11-29)

**Shipped: 14 languages** (ruby, shell, perl, r, julia, lua, powershell, elixir, erlang, haskell, ocaml, fsharp, scheme, matlab). **Held back by the owner: nim, crystal, tcl** (specs and traps stay in `literal_shields.py`, not in `LITERAL_SHIELD_LANGS`): nim and crystal because tree-sitter fails on 25 of 30 and 18 of 30 corpus files, so the agreement figure rests on a handful of files; tcl because a braced word is code or data and a lexer cannot tell which.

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
* One linear pass with a hard work bound (6 steps per character + 100000), so no input can make it quadratic: 20000 repeated unterminated
  openers of every kind, in every language, take under 1 s for 400 KB.
* The rule families that read a literal as their evidence (a backtick command, `qx()`, `%x{}`, `%r()`, `qr//`, `~r//`) are on the
  `READS_STRINGS_RULES` allowlist with a reason (10 entries). A Haskell `{-# ... #-}` pragma is left as code (the `decorators` rule reads it).

## The bar (all required before a language joins `LITERAL_SHIELD_LANGS`)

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

## Held back: tcl (and nim, crystal: see the top)

A Tcl braced word is code (the body of `if`, `proc`) or data (a SQL text, a JSON value) depending on the command, and a lexer can not
tell which. A `"` at a word start inside data braces pairs with a later one and blanks text that is not a string; in a 20-literal
read 3 spans were wrong (`json101.test`, `fts5aux.test`). The shield bounds the damage (a quoted word must close at a word boundary
within 12 lines) but it is not reliable, and there is no oracle: tree-sitter-tcl errors on 143 of 146 files. The spec and 9 traps stay
in `literal_shields.py`; tcl is not in `LITERAL_SHIELD_LANGS`.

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
