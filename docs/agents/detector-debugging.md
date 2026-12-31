---
description: "How to debug what detector.py extracted for a file: WORKER-TRACE log, recorder DB columns, the registry-declaration trap, two detector paths, serial rerun."
---
# Debugging what detector.py actually extracted

Moved verbatim from CLAUDE.md (kept out of the always-loaded context). CLAUDE.md links here.

Before tracing `_slice_by_keywords`/`_slice_by_terminator`/etc. by hand to understand why a
signal looks wrong for some target file or corpus, check what the engine actually did first —
much cheaper than re-deriving it from the regex/slicing logic cold (#2547: confirmed the exact
root cause — a slicer-synthesized non-function bucket name being miscounted as an orphan — in a
few minutes this way, instead of hours of pure static reading):

- `gitgalaxy scan <path> --db-only --debug --output <scratch-dir>` and grep the resulting log for
  `[WORKER-TRACE] extracted functions for` — one line per file, listing the exact satellite/
  function names `_function_slice` produced for it (`detector.py`'s own debug trace, gated
  behind `logger.isEnabledFor(logging.DEBUG)`). This is the fastest way to see whether a
  suspiciously-named entry (a synthetic bucket, a reused generic keyword, a truncated remnant)
  is in play, before assuming the signal count itself is what's wrong.
- Cross-reference the aggregated per-file numbers in the recorder DB this same run produces
  (`<scratch-dir>/<repo>_galaxy_master.db`, `file_data` table) — column names are the
  `record_keeper.py`-renamed form of the raw equation keys (e.g. `unreferenced_by_name` →
  `state_unreferenced`, `api` → `arch_api`; confirm via `.schema file_data` since this evolves).
- **A unit test does not exercise the config pipeline, and for a REGISTRY DECLARATION that
  difference is the whole bug.** Tests and the probe scripts build `StructuralExtractor` from
  `LANGUAGE_DEFINITIONS` directly; a real scan first goes through `language_lens.py`, whose
  `_calibrate_lookup_maps` compiles every **string** value inside a language's `rules` into a
  regex (a guard for definitions loaded from external JSON), and then through galaxyscope's
  `copy.deepcopy` + `PROJECT_OVERRIDES` merge. A non-pattern helper key therefore belongs at the
  TOP LEVEL of the definition, beside `lexical_family` -- put one in `rules` and it silently
  becomes `re.compile("...")` with every test still green (#2806, which also blessed a wrong
  golden master before a one-file scan caught it).
- For a control/golden corpus already checked out locally (e.g. `keyword-rosetta`,
  `language-crucible`), point `gitgalaxy scan` straight at it this way instead of writing a
  standalone repro script — the census requires git-tracked files (see `census-requires-git-
  tracked` in a corpus's own deviation ledger if one exists), so scan the real corpus checkout,
  not an ad hoc copy.
- detector.py has two paths: function boundaries read `_build_brace_safe_stream` (literals,
  comments and dead `#if 0` branches blanked); rule counts (`coding_analysis`) run on the raw
  segment (dead branches blanked by `_blank_dead_preproc_branches`). A fix must shield both, keep
  masking length-preserving, and never blank live directive lines in the count path.
- When the `outside_literals` scope filter seems to lose a construct, print the rule's raw `finditer` matches before
  blaming the shield: a dropped match that starts inside a literal can span the real one (#9910).
- A signal rule is a plain regex over the payload: it cannot bind a name to an earlier assignment. When narrowing a
  rule would drop true sites that an assignment identifies, recover them in the detector's per-segment extra-hits hook
  (`python_import_aliases.alias_hits`, `go_bound_calls.extra_hits`) instead of asking the owner to accept a recall
  loss (#9758).
- The C++ detector's shielded stream blanks `""`, so `operator""_x` reads as `operator _x` there: take a literal
  operator's name from the unshielded code (#9989).
- `tests/tools/redos_recheck.py` reads patterns as ECMAScript, whose multiline line starts differ from Python's: time a
  `MULTILINE` warning in Python before changing the pattern (#10042).
- `StructuralExtractor(...).splice(code, "")` takes already-split streams, so it skips prism and `=begin` / `__END__`
  text looks like it leaks: confirm a literal or comment leak with a real scan (#10051).
- Scheme grammar: `#'x` parses as `syntax_quote`, `` #`x `` as `quasisyntax`, `#,x` as `unsyntax`; a quote reader must
  treat `unsyntax` (and `unsyntax_splicing`) as an escape (#10054).
- Scheme: the first element of a `cond` clause is an evaluated test, unlike a `case` / `match` / `syntax-case` clause
  head: calls inside it are real (#10054).
- A string or interpolation-hole walker must count the newline of a backslash-newline escape, or later line numbers
  shift (#10057).
- Suspected scan non-determinism: rerun with `GALAXYSCOPE_MAX_WORKERS=1` (serial extraction)
  before assuming a race (#2988).
- One `StructuralExtractor` scans every file of a language in a worker, so reset per-file state on it in `splice`. A
  DOOM-rosetta `calls_hash` diff that moves between runs of one commit points to carried state (#12497).
- `_classify_function` searches the raw function block with the `high_risk_execution` and `io` rules: a rule arm that
  depends on a scope filter must be handled there too, or function type tags drift while per-file counts stay identical
  (#12516).
- A `keyword(?:..)*\Z` search rescans the line once per keyword: search only past the last disqualifying character
  (#10480).
- `literal_mask` treats yaml block scalars and Dockerfile `RUN` heredocs as code on purpose: a test sample must not expect
  their `#` lines to disappear (#10874).
- In cpp, the first `{` of a unit block can be a same-line `namespace` / `extern` opener, not the body: header/body tests
  must skip it (#10805).
- Ruby slicer fixtures must be indented as real Ruby: a nested class or a `def` at its parent's indent is attributed
  differently, so a test can pass without reaching the code it names (#10599).
- COBOL (`languages/cobol.py`): a new word class containing digits takes `WIDE_DIGITS` / `WIDE_HYPHENS`, or holds a
  literal `\t` as a column prefix (`test_national_names.py`) (#10764). A stop list for operands names the real `END-`
  verbs: `END-PROGRAM` is a legal paragraph name (#10756).
- A new COBOL call edge also moves the independent truth readers (ground-truth ledger, fact cross-check, estate-crucible
  gate) and needs the same edge in the answer key, not only the goldens (#10745, #10756).
- A new `_name` helper key in a language's `rules` needs a `HELPER_KEYS` entry in `signal_contracts.py` and
  `signal_contract_audit.py --render`; `audit_check.py` and `pr_gates.py` do not run that audit. `churn selfcheck` counts
  the rendered `docs/signal_contracts.md` as hand-written, so a text edit costs two files of the cap (#10486, #10866).
## Detector traps (churn lessons, 2026-12)

- `import_capture_blank` blanks one-line strings by default. A language whose import path is a string needs
  `import_capture_multiline_only` plus `import_capture_blank_comment_prefix` (#11457).
- In an `import_capture_blank` pattern an `open` group must not consume the whole unclosed literal (unlike
  `import_skip_literal_spans`), or later comments and heredocs stop being blanked (#12346).
- Do not add `"?` to an `import_skip_literal_spans` pattern to make it linear: it hides imports after a stray quote
  (Perl multi-line eval). Use a trailing `(?P<open>...)` group (#12335).
- A per-unit pass that loops units x scopes is quadratic on TypeScript's `checker.ts` (thousands of nested functions) and
  can fail a golden bless on the scan timeout: keep new passes linear (#11815).
- `receiver_types._depth_one_spans` counts `<` and `>` as nesting, so `=>` breaks it: do not use it on Rust `match`
  bodies (#12119).
- `detector._header_before_name` returns "" for a Swift `func_start` match (no `(`): read modifiers from `match.group(0)`
  up to the name (#12404).
