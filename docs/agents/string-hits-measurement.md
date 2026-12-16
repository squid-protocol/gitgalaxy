# String literals: how many family hits sit inside them (measurement, no engine change)

Tool: `tests/tools/family_string_mask_diff.py`, tests: `tests/tools/test_family_string_mask_diff.py`. Measured 2026-11-29 on `origin/main` 79f2727d29, language-crucible v1.9.0 (the pin in `tests/crucible_pins.toml`), tree-sitter-language-pack 1.21.0 (CI uses 1.24.0; this only affects what the grammar calls a string, not the engine).

## Why

`STREAM_CONTRACT` (`gitgalaxy/standards/signal_contracts.py`, #2535) says string literals are never masked: a keyword inside a string is a real hit for every family (comments are removed first). The owner wants the size of that effect before deciding whether to mask strings by default. Nothing in the engine was changed to measure it.

## Method

For every real file of a language the tool runs the real pipeline twice, `Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams()` then `StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice()`, and reads every family's `equations` count:

- **A**: the file as written.
- **B**: the same file with the interior bytes of every string literal replaced by spaces (newlines kept, so no line moves; quote delimiters kept).
- **in strings** = A - B per family, summed over files. **share** = (A - B) / A. If B > A, blanking made the engine count more (a masking side effect); that is reported in its own column and never subtracted.

What counts as a string literal is tree-sitter's answer: Python `string` (f-string literal text blanked, `{interpolation}` code kept), JavaScript/TypeScript `string` and `template_string` (`${...}` kept), Java `string_literal` (including text blocks), C/C++ `string_literal` (prefixed and wide) and C++ `raw_string_literal`, Go interpreted and raw strings. Not blanked: character literals, `#include` paths, Go import paths, JS/TS `import ... from "x"` and `export ... from "x"` sources (a masker would not blank those), and a string tree-sitter cannot close. Python docstrings are strings and are blanked. `indent_tabs` and `indent_spaces` are left out of every table (blanking adds spaces by construction).

Verification: 26 unit tests (`pytest tests/tools/test_family_string_mask_diff.py`) check exact blanked output on snippets (escaped quotes, f-strings with nested strings, raw/triple/bytes strings, template literals with nested templates, text blocks, C wide/u8 and concatenated strings, C++ raw string with a `)"` inside, Go raw strings, unterminated string left alone). A mutant masker that blanks nothing gives A - B = 0 and B > A = 0 for every family, both on snippets and on a corpus slice, while the real masker does not.

## Limits

- The corpus is small (files per language with a matching suffix: python 283, javascript 29, typescript 31, java 10, c 33, cpp 31, go 16; files over 400 kB are skipped: 1 Python and 5 TypeScript files). Java in particular is thin: only families with A >= 10 are listed.
- This blanks tree-sitter's idea of a string. It does not decide which strings are real data, so a hit counted "in strings" can still be a legitimate signal (a SQL query, a `subprocess` command line, an `eval` payload). The example hits below let you judge.
- Families are tagged `keyword` (counts a word or call), `structural` (counts declarations, names or shapes: `structural_boundaries`, `args`, `func_start`, `design_*`, `core_var_decl`, `unreferenced_by_name`, `duplicate_logic`) and `by design` (see below). The tags are my reading, not an engine property.
- Example hits are found by blanking one string at a time and seeing which family count drops; per file a sample of up to 80 strings (pass 2: 400 strings from the six smallest files) is tried, so a family can show fewer than five examples, and the cpp example list comes from the first pass only. Strings under 3 bytes are not tried. For `hardcoded_secrets` families the string text is redacted.
- `unreferenced_by_name` is the one family where blanking systematically ADDS hits (a name used only inside a string, such as a getattr name or a dict key, stops being a reference). See the side-effect column.

## Reading the results

### Families that read strings by design (not counted against the stance)

Marked `by design` in the tables: `hardcoded_secrets` and the `sec_*` secret/entropy/injection families, `lit_*` (literate programming prose), `doc`, `planned_debt`, `fragile_debt`, `ownership`, `spec_exposure`. In the measured data `planned_debt`, `fragile_debt`, `doc` and `ownership` have counts; `hardcoded_secrets`, the `sec_*` families and `lit_*` returned no `equations` hits at all on this corpus (so nothing can be said about them here; they may be computed outside the equations the tool reads). `fragile_debt` (46% of Python, 72% of JavaScript) and `planned_debt` are the comment-stream debt families, and the string hits are words like "bug" or "wtf" inside messages: whether they should read strings is the owner's call, but they are not keyword families in the contract sense.

### Families where masking would clearly change the count (share > 5%, A >= 10)

| language | family | kind | in strings / A | share |
|---|---|---|---:|---:|
| python | dead_code | keyword | 33 / 45 | 73.3% |
| python | fragile_debt | by design | 19 / 41 | 46.3% |
| python | planned_debt | by design | 17 / 67 | 25.4% |
| python | short_circuit | keyword | 127 / 659 | 19.3% |
| python | listeners | keyword | 25 / 138 | 18.1% |
| python | concurrency | keyword | 95 / 685 | 13.9% |
| python | structural_boundaries | structural | 1709 / 14103 | 12.1% |
| python | events | keyword | 4 / 34 | 11.8% |
| python | panics_and_aborts | keyword | 35 / 323 | 10.8% |
| python | serialization_parsing | keyword | 2 / 28 | 7.1% |
| javascript | decorators | keyword | 21 / 21 | 100.0% |
| javascript | fragile_debt | by design | 23 / 32 | 71.9% |
| javascript | events | keyword | 22 / 54 | 40.7% |
| javascript | listeners | keyword | 14 / 52 | 26.9% |
| javascript | io | keyword | 13 / 50 | 26.0% |
| javascript | ui_framework | keyword | 23 / 122 | 18.9% |
| javascript | safety_bypasses | keyword | 20 / 234 | 8.6% |
| javascript | globals | keyword | 1 / 12 | 8.3% |
| javascript | panics_and_aborts | keyword | 10 / 125 | 8.0% |
| javascript | dependency_injection | keyword | 6 / 80 | 7.5% |
| typescript | listeners | keyword | 11 / 39 | 28.2% |
| typescript | scientific | keyword | 2 / 13 | 15.4% |
| typescript | globals | keyword | 3 / 29 | 10.3% |
| typescript | safety | keyword | 28 / 388 | 7.2% |
| typescript | serialization_parsing | keyword | 1 / 15 | 6.7% |
| java | safety_bypasses | keyword | 25 / 262 | 9.5% |
| c | listeners | keyword | 7 / 56 | 12.5% |
| cpp | memory_alloc | keyword | 12 / 20 | 60.0% |
| cpp | fragile_debt | by design | 11 / 38 | 28.9% |
| cpp | listeners | keyword | 14 / 104 | 13.5% |
| cpp | design_pascal_case | structural | 1 / 10 | 10.0% |
| cpp | planned_debt | by design | 2 / 26 | 7.7% |
| cpp | state_mutation | keyword | 295 / 4050 | 7.3% |
| cpp | cleanup | keyword | 1 / 15 | 6.7% |
| cpp | events | keyword | 2 / 35 | 5.7% |
| go | reflection_metaprogramming | keyword | 94 / 400 | 23.5% |
| go | ui_framework | keyword | 2 / 23 | 8.7% |
| go | cleanup | keyword | 2 / 32 | 6.2% |
| go | design_snake_case | structural | 24 / 407 | 5.9% |
| go | design_short_vars | structural | 6 / 109 | 5.5% |

Reading: in every language the overall share is small (0.3% to 3.1% of all hits; Python is highest and has by far the most strings, 37,164). The effect is concentrated in a few families whose trigger words are ordinary English or common identifiers (`short_circuit`: " and " / " or " in prose; `listeners`: "callback", "connect", "listen"; `events`: "send", "once"; `concurrency`: "async" in a path or message; `panics_and_aborts`: "raise", "abort" in a message; `dead_code`: C `#if` text in Python template strings; `decorators` in JavaScript: "@version" and npm scope names such as "@babel/..."; `safety_bypasses` in Java: "must not be null" assertion messages; `reflection_metaprogramming` in Go: error text starting "reflect."). The rows marked `keyword` with a high share are the ones where the string hit is mostly a false hit on the examples shown; `structural_boundaries` (12% of Python) is a structural count (I did not trace which words in the strings it counts; the five examples are ordinary English sentences), not a keyword family. Families that the stance protects (call names such as `print`, `open`, `import`) hardly move: `import` and `args` are at 0% everywhere, `branch` is 0% in JavaScript, TypeScript, Java, C, C++ and Go (3.0% in Python), and `debug_prints` is 0% except Python (2.9%).

## Python: re-scoring the oracle families on masked text

`python tests/tools/family_string_mask_diff.py --rescore-python WORKDIR` copies the 284 corpus `.py` files twice (as written, and with strings blanked), scans each copy with `python -m gitgalaxy.galaxyscope --db-only --offline`, and scores both scan databases with `family_oracle.score()` against the `ast` oracle. The oracle always reads the original source (blanking keeps every line number, so functions still match); only the engine's input changes. This scores all 25 families the Python oracle covers, not only ten. Matched functions: 3794 (one unmatched). The "before" column is a fresh scan on current main, so its numbers differ from `tests/family_validity_baseline.json` (4341 functions, an older scan scope); compare before with after, not with the baseline file. Runtime: about 18 s wall.

| family | oracle fns | fns with family: before | after | precision before | after | recall before | after |
|---|---:|---:|---:|---:|---:|---:|---:|
| args | 2575 | 2575 | 2575 | 1.000 | 1.000 | 1.000 | 1.000 |
| bitwise_ops | 52 | 47 | 47 | 0.936 | 0.936 | 0.846 | 0.846 |
| branch | 1128 | 1146 | 1129 | 0.984 | 0.999 | 1.000 | 1.000 |
| cleanup | 318 | 324 | 319 | 0.981 | 0.997 | 1.000 | 1.000 |
| closures | 15 | 16 | 15 | 0.938 | 1.000 | 1.000 | 1.000 |
| comprehensions | 170 | 151 | 148 | 0.974 | 1.000 | 0.865 | 0.871 |
| concurrency | 440 | 446 | 440 | 0.987 | 1.000 | 1.000 | 1.000 |
| debug_prints | 21 | 22 | 21 | 0.955 | 1.000 | 1.000 | 1.000 |
| decorators | 999 | 1102 | 1102 | 0.907 | 0.907 | 1.000 | 1.000 |
| doc | 904 | 736 | 735 | 0.999 | 1.000 | 0.813 | 0.813 |
| explicit_casts | 220 | 234 | 234 | 0.932 | 0.932 | 0.991 | 0.991 |
| globals | 29 | 26 | 26 | 0.885 | 0.885 | 0.793 | 0.793 |
| high_risk_execution | 9 | 9 | 9 | 1.000 | 1.000 | 1.000 | 1.000 |
| import | 84 | 89 | 89 | 0.944 | 0.944 | 1.000 | 1.000 |
| io | 43 | 47 | 45 | 0.915 | 0.956 | 1.000 | 1.000 |
| lazy_evaluation | 143 | 152 | 144 | 0.941 | 0.993 | 1.000 | 1.000 |
| panics_and_aborts | 239 | 263 | 239 | 0.909 | 1.000 | 1.000 | 1.000 |
| regex_execution | 43 | 42 | 42 | 1.000 | 1.000 | 0.977 | 0.977 |
| serialization_parsing | 31 | 36 | 34 | 0.861 | 0.912 | 1.000 | 1.000 |
| short_circuit | 352 | 418 | 352 | 0.842 | 1.000 | 1.000 | 1.000 |
| sync_locks | 4 | 4 | 4 | 1.000 | 1.000 | 1.000 | 1.000 |
| telemetry | 64 | 65 | 65 | 0.985 | 0.985 | 1.000 | 1.000 |
| thread_sleeps | 14 | 14 | 14 | 1.000 | 1.000 | 1.000 | 1.000 |
| time_date_logic | 34 | 34 | 34 | 0.971 | 0.971 | 0.971 | 0.971 |

Reading: precision rose or stayed level for every family; recall fell for none (one family, `comprehensions`, rose from 0.865 to 0.871). The families that gain are the ones with a high in-string share above: `short_circuit` 0.842 to 1.000, `panics_and_aborts` 0.909 to 1.000, `branch` 0.984 to 0.999, `concurrency` 0.987 to 1.000, `lazy_evaluation` 0.941 to 0.993, `serialization_parsing` 0.861 to 0.912, `io` 0.915 to 0.956, `closures` 0.938 to 1.000, `debug_prints` 0.955 to 1.000. Those that do not move (`decorators`, `import`, `globals`, `explicit_casts`, `telemetry`) have no strings in their false hits. Caveat: the oracle is per-function presence (a function counts once however many hits), the Python corpus is the one where the stance costs most, and the oracle sentences are provisional (#8862).

## Full tables (all measured numbers)

The `seconds` column is the A/B measurement alone, without the example search.

### Overall share of family hits inside string literals

| language | files | strings | all hits A | in strings | share | keyword families only (A, share) | seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| python | 283 | 37164 | 76969 | 2377 | 3.1% | 30292, 1.9% | 16.7 |
| javascript | 29 | 2291 | 26082 | 252 | 1.0% | 13184, 1.4% | 4.5 |
| typescript | 31 | 1971 | 57823 | 198 | 0.3% | 25404, 0.4% | 12.4 |
| java | 10 | 277 | 7163 | 33 | 0.5% | 3193, 0.8% | 1.0 |
| c | 33 | 1913 | 59058 | 228 | 0.4% | 39064, 0.4% | 5.1 |
| cpp | 31 | 4392 | 49267 | 561 | 1.1% | 28012, 1.2% | 13.5 |
| go | 16 | 1735 | 22915 | 250 | 1.1% | 10318, 1.3% | 1.9 |

### python: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| dead_code | keyword | 45 | 12 | 33 | 73.3% | 0 |
| fragile_debt | by design | 41 | 22 | 19 | 46.3% | 0 |
| planned_debt | by design | 67 | 50 | 17 | 25.4% | 0 |
| short_circuit | keyword | 659 | 532 | 127 | 19.3% | 0 |
| listeners | keyword | 138 | 113 | 25 | 18.1% | 0 |
| concurrency | keyword | 685 | 590 | 95 | 13.9% | 0 |
| structural_boundaries | structural | 14103 | 12394 | 1709 | 12.1% | 0 |
| events | keyword | 34 | 30 | 4 | 11.8% | 0 |
| panics_and_aborts | keyword | 323 | 288 | 35 | 10.8% | 0 |
| serialization_parsing | keyword | 28 | 26 | 2 | 7.1% | 0 |
| lazy_evaluation | keyword | 218 | 208 | 10 | 4.6% | 0 |
| generics | keyword | 1634 | 1566 | 68 | 4.2% | 0 |
| io | keyword | 92 | 89 | 3 | 3.3% | 0 |
| branch | keyword | 4216 | 4090 | 126 | 3.0% | 0 |
| debug_prints | keyword | 35 | 34 | 1 | 2.9% | 0 |
| reflection_metaprogramming | keyword | 194 | 190 | 4 | 2.1% | 0 |
| globals | keyword | 52 | 51 | 1 | 1.9% | 0 |
| cleanup | keyword | 417 | 410 | 7 | 1.7% | 0 |
| time_date_logic | keyword | 69 | 68 | 1 | 1.5% | 0 |
| dependency_injection | keyword | 292 | 289 | 3 | 1.0% | 0 |
| safety_bypasses | keyword | 1020 | 1010 | 10 | 1.0% | 0 |
| test | keyword | 1261 | 1257 | 4 | 0.3% | 0 |
| design_snake_case | structural | 9077 | 9051 | 26 | 0.3% | 0 |
| explicit_casts | keyword | 349 | 348 | 1 | 0.3% | 0 |
| core_var_decl | structural | 10213 | 10187 | 26 | 0.2% | 0 |
| safety | keyword | 2883 | 2876 | 7 | 0.2% | 0 |
| design_short_vars | structural | 1001 | 999 | 2 | 0.2% | 0 |
| doc | by design | 1929 | 1927 | 2 | 0.1% | 0 |
| state_mutation | keyword | 7843 | 7844 | 1 | 0.0% | 2 |
| api | keyword | 3765 | 3765 | 0 | 0.0% | 0 |
| args | structural | 3345 | 3345 | 0 | 0.0% | 0 |
| bitwise_ops | keyword | 61 | 61 | 0 | 0.0% | 0 |
| class_start | structural | 385 | 385 | 0 | 0.0% | 0 |
| closures | keyword | 23 | 23 | 0 | 0.0% | 0 |
| comprehensions | keyword | 180 | 182 | 0 | 0.0% | 2 |
| cryptography | keyword | 12 | 12 | 0 | 0.0% | 0 |
| decorators | keyword | 1043 | 1043 | 0 | 0.0% | 0 |
| design_camel_case | structural | 211 | 211 | 0 | 0.0% | 0 |
| design_long_vars | structural | 201 | 201 | 0 | 0.0% | 0 |
| design_pascal_case | structural | 717 | 717 | 0 | 0.0% | 0 |
| design_upper_case | structural | 138 | 138 | 0 | 0.0% | 0 |
| dl_frameworks | keyword | 22 | 22 | 0 | 0.0% | 0 |
| duplicate_logic | structural | 99 | 106 | 0 | 0.0% | 7 |
| encapsulation | keyword | 486 | 486 | 0 | 0.0% | 0 |
| func_start | structural | 3322 | 3322 | 0 | 0.0% | 0 |
| high_risk_execution | keyword | 12 | 12 | 0 | 0.0% | 0 |
| import | keyword | 1657 | 1657 | 0 | 0.0% | 0 |
| llm_orchestrator | keyword | 17 | 17 | 0 | 0.0% | 0 |
| regex_execution | keyword | 181 | 181 | 0 | 0.0% | 0 |
| scientific | keyword | 28 | 28 | 0 | 0.0% | 0 |
| ssr_boundaries | keyword | 77 | 77 | 0 | 0.0% | 0 |
| telemetry | keyword | 152 | 152 | 0 | 0.0% | 0 |
| thread_sleeps | keyword | 10 | 10 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 1821 | 1983 | 0 | 0.0% | 162 |
| vectorized_math | keyword | 27 | 27 | 0 | 0.0% | 0 |

### python: example hits inside strings

**concurrency** (keyword)

- `python/fastapi/tests/test_stream_bare_type.py:30` (-1): `"/items/stream-bare-async"`
- `python/fastapi/tests/test_stream_bare_type.py:16` (-1): `"/items/stream-bare-async"`
- `python/fastapi/fastapi/datastructures.py:57` (-1): `"The standard Python file object (non-async)."`
- `python/fastapi/tests/test_dependency_class.py:148` (-1): `"async-callable-gen-dependency-class"`
- `python/fastapi/tests/test_dependency_class.py:148` (-1): `"/async-callable-gen-dependency-class"`

**dead_code** (keyword)

- `python/numpy/generate_ufunc_api.py:8` (-3): `r""" #ifdef _UMATHMODULE extern NPY_NO_EXPORT PyTypeObject PyUFunc_...`
- `python/numpy/generate_numpy_api.py:10` (-6): `r""" #if defined(_MULTIARRAYMODULE) || defined(WITH_CPYCHECKER_STEA...`
- `python/numpy/genapi.py:120` (-1): `f""" #if NPY_FEATURE_VERSION >= {self.version} {{define}} #endif"""`
- `python/numpy/cfuncs.py:583` (-1): `""" #ifndef F2PY_THREAD_LOCAL_DECL #if defined(_MSC_VER) #define F2...`
- `python/numpy/cfuncs.py:183` (-4): `""" #if defined(F90MOD2CCONV1) /*E.g. Compaq Fortran */ #if defined...`

**events** (keyword)

- `python/fastapi/tests/test_webhooks_security.py:51` (-1): `"When a new user subscribes to your service we'll send you a POST r...`
- `python/fastapi/tests/test_sub_callbacks.py:96` (-1): `'Create an invoice.\n\nThis will (let\'s imagine) let the API user ...`
- `python/twisted/transport.py:559` (-1): `"Cannot send KEXINIT while key exchange state is %r"`
- `python/airflow/scheduler_job_runner.py:2932` (-1): `f"Task did not emit heartbeat within time limit ({self._task_instan...`

**fragile_debt** (by design)

- `python/wtfpython/2_tricky_strings.py:18` (-1): `"wtf!"`
- `python/wtfpython/2_tricky_strings.py:18` (-1): `"wtf!"`
- `python/fastapi/fastapi/encoders.py:192` (-1): `""" Exclude from the output any fields that start with the name '_s...`
- `python/twisted/reflect.py:466` (-1): `""" Accumulate all attributes of a given name in a class hierarchy ...`
- `python/wtfpython/notebook_generator.py:322` (-1): `"wtf.ipynb"`

**listeners** (keyword)

- `python/fastapi/tests/test_router_events.py:246` (-1): `r"ignore:\s*on_event is deprecated, use lifespan event handlers ins...`
- `python/fastapi/tests/test_router_events.py:25` (-1): `r"ignore:\s*on_event is deprecated, use lifespan event handlers ins...`
- `python/airflow/scheduler_job_runner.py:2530` (-1): `"The DAG or task could not be found. If a failure callback exists, ...`
- `python/airflow/scheduler_job_runner.py:414` (-1): `"No team found for task or callback %s (dag_id=%s) - DAG may not ha...`
- `python/numpy/crackfortran.py:3268` (-1): `'callback'`

**panics_and_aborts** (keyword)

- `python/twisted/defer.py:1921` (-1): `"returnValue() in %r causing %r to exit: "`
- `python/twisted/defer.py:1099` (-1): `"callback chain and will raise an "`
- `python/fastapi/tests/test_dependency_contextmanager.py:370` (-1): `"generator raise finalized"`
- `python/fastapi/tests/test_dependency_contextmanager.py:361` (-1): `"generator raise finalized"`
- `python/numpy/core.py:8016` (-1): `'raise'`

**planned_debt** (by design)

- `python/airflow/dag.py:747` (-1): `""" Calculate ''next_dagrun'' and 'next_dagrun_create_after''. :par...`
- `python/twisted/transport.py:1013` (-1): `""" Called when we receive a MSG_UNIMPLEMENTED message. Payload:: l...`
- `python/numpy/cfuncs.py:798` (-2): `""" static int character_from_pyobj(character* v, PyObject *obj, co...`
- `python/numpy/cfuncs.py:698` (-1): `""" /* Create a new string buffer 'str' of at most length 'len' fro...`
- `python/numpy/ufunc_docstrings.py:4553` (-1): `""" Returns the imaginary part of the elements in the array. Unlike...`

**serialization_parsing** (keyword)

- `python/fastapi/tests/test_dump_json_fast_path.py:46` (-1): `"starlette.responses.json.dumps"`
- `python/fastapi/tests/test_dump_json_fast_path.py:34` (-1): `"starlette.responses.json.dumps"`

**short_circuit** (keyword)

- `python/airflow_ai_providers/pinecone_tests_system_pinecone_example_pinecone_cohere.py:44` (-1): `"Alice Ann Munro is a Canadian short story writer who won the Nobel...`
- `python/fastapi/fastapi/responses.py:61` (-1): `"and https://fastapi.tiangolo.com/tutorial/response-model/"`
- `python/fastapi/fastapi/responses.py:60` (-1): `"docs: https://fastapi.tiangolo.com/advanced/custom-response/#orjso...`
- `python/fastapi/tests/test_pydanticv2_dataclasses_uuid_stringified_annotations.py:48` (-1): `"A place to be playin' and havin' fun"`
- `python/fastapi/tests/test_pydanticv2_dataclasses_uuid_stringified_annotations.py:31` (-1): `"A place to be playin' and havin' fun"`

**structural_boundaries** (structural)

- `python/fastapi/tests/test_vibe.py:14` (-2): `"pls return json of users from database. make no mistakes"`
- `python/micropython_usb_tls/tls_dtls.py:48` (-1): `"Failed to wrap DTLS Server with invalid client_id"`
- `python/fastapi/tests/test_openapi_model_description_trim_on_formfeed.py:30` (-1): `"A model with a form feed character in the title.\n"`
- `python/homeassistant_ble_integrations/gardena_bluetooth___init__.py:82` (-1): `"Unable to find product type"`
- `python/scikit-learn_examples/svm_plot_custom_kernel.py:58` (-1): `"3-Class classification using Support Vector Machine with custom ke...`


### javascript: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| decorators | keyword | 21 | 0 | 21 | 100.0% | 0 |
| fragile_debt | by design | 32 | 9 | 23 | 71.9% | 0 |
| events | keyword | 54 | 32 | 22 | 40.7% | 0 |
| listeners | keyword | 52 | 38 | 14 | 26.9% | 0 |
| io | keyword | 50 | 37 | 13 | 26.0% | 0 |
| ui_framework | keyword | 122 | 99 | 23 | 18.9% | 0 |
| safety_bypasses | keyword | 234 | 214 | 20 | 8.6% | 0 |
| globals | keyword | 12 | 11 | 1 | 8.3% | 0 |
| panics_and_aborts | keyword | 125 | 115 | 10 | 8.0% | 0 |
| dependency_injection | keyword | 80 | 74 | 6 | 7.5% | 0 |
| reflection_metaprogramming | keyword | 104 | 101 | 3 | 2.9% | 0 |
| concurrency | keyword | 176 | 171 | 5 | 2.8% | 0 |
| cleanup | keyword | 39 | 38 | 1 | 2.6% | 0 |
| regex_execution | keyword | 240 | 235 | 5 | 2.1% | 0 |
| state_mutation | keyword | 3182 | 3155 | 28 | 0.9% | 1 |
| closures | keyword | 250 | 248 | 2 | 0.8% | 0 |
| structural_boundaries | structural | 2681 | 2663 | 18 | 0.7% | 0 |
| design_long_vars | structural | 167 | 166 | 1 | 0.6% | 0 |
| doc | by design | 236 | 235 | 1 | 0.4% | 0 |
| design_snake_case | structural | 1643 | 1637 | 6 | 0.4% | 0 |
| safety | keyword | 2023 | 2017 | 6 | 0.3% | 0 |
| core_var_decl | structural | 3619 | 3610 | 9 | 0.2% | 0 |
| import | keyword | 481 | 480 | 1 | 0.2% | 0 |
| args | structural | 1061 | 1059 | 2 | 0.2% | 0 |
| design_camel_case | structural | 1668 | 1665 | 3 | 0.2% | 0 |
| api | keyword | 269 | 269 | 0 | 0.0% | 0 |
| bitwise_ops | keyword | 477 | 477 | 0 | 0.0% | 0 |
| branch | keyword | 3882 | 3882 | 0 | 0.0% | 0 |
| class_start | structural | 29 | 29 | 0 | 0.0% | 0 |
| comprehensions | keyword | 33 | 33 | 0 | 0.0% | 0 |
| debug_prints | keyword | 75 | 75 | 0 | 0.0% | 0 |
| design_pascal_case | structural | 192 | 192 | 0 | 0.0% | 0 |
| design_short_vars | structural | 327 | 327 | 0 | 0.0% | 0 |
| design_upper_case | structural | 57 | 57 | 0 | 0.0% | 0 |
| duplicate_logic | structural | 14 | 14 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 75 | 75 | 0 | 0.0% | 0 |
| func_start | structural | 846 | 846 | 0 | 0.0% | 0 |
| planned_debt | by design | 118 | 118 | 0 | 0.0% | 0 |
| serialization_parsing | keyword | 13 | 13 | 0 | 0.0% | 0 |
| short_circuit | keyword | 1052 | 1052 | 0 | 0.0% | 0 |
| test | keyword | 19 | 19 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 208 | 214 | 0 | 0.0% | 6 |

### javascript: example hits inside strings

**decorators** (keyword)

- `javascript/jquery/core.js:16` (-1): `"@VERSION"`
- `javascript/react/ReactSymbols.js:50` (-1): `'@@iterator'`
- `javascript/react/build.js:140` (-1): `'@babel/plugin-transform-block-scoping'`
- `javascript/react/build.js:139` (-1): `'@babel/plugin-transform-computed-properties'`

**dependency_injection** (keyword)

- `javascript/jquery/deferred.js:52` (-1): `"resolve"`
- `javascript/react/ReactFiberBeginWork.js:2172` (-1): `'Lazy element type must resolve to a class or function.${hint}'`
- `javascript/react/build.js:13` (-1): `'@rollup/plugin-node-resolve'`
- `javascript/react/ReactFlightServer.js:340` (-1): `'Function.resolve'`
- `javascript/react/ReactFlightServer.js:210` (-1): `'Function.resolve'`

**events** (keyword)

- `javascript/jquery/deferred.js:55` (-1): `"once memory"`
- `javascript/jquery/deferred.js:54` (-1): `"once memory"`
- `javascript/node_tls_security_tests/test-https-host-headers.js:29` (-1): `'test https server listening on port ${this.address().port}'`
- `javascript/react/ReactFiberWorkLoop.js:5608` (-1): `'/* assert on the output */\n\n'`
- `javascript/react/ReactFiberWorkLoop.js:5447` (-1): `"Can't perform a React state update on a component that hasn't moun...`

**fragile_debt** (by design)

- `javascript/react/ReactFiberWorkLoop.js:5165` (-1): `'This is probably a bug in React.'`
- `javascript/react/ReactFiberWorkLoop.js:4938` (-1): `'inside a detached tree. This indicates a bug in React. Potential '`
- `javascript/react/ReactFiberBeginWork.js:4443` (-1): `'Unknown unit of work tag (${workInProgress.tag}). This error is li...`
- `javascript/react/ReactFiberBeginWork.js:1808` (-1): `'Should have a current fiber. This is a bug in React.'`
- `javascript/react/ReactFlightServer.js:6435` (-1): `"resolveDebugMessage/closeDebugChannel should not be called for a R...`

**globals** (keyword)

- `javascript/react/build.js:439` (-1): `'process.env.NODE_ENV'`

**io** (keyword)

- `javascript/node_tls_security_tests/test-tls-cert-ext-encoding.js:70` (-1): `'tls'`
- `javascript/react_error_codes/extract-errors.js:5` (-1): `'child_process'`
- `javascript/react_error_codes/extract-errors.js:4` (-1): `'path'`
- `javascript/node_tls_security_tests/test-tls-use-after-free-regression.js:9` (-1): `'tls'`
- `javascript/node_tls_security_tests/test-tls-use-after-free-regression.js:8` (-1): `'https'`

**listeners** (keyword)

- `javascript/node_tls_security_tests/test-https-host-headers.js:29` (-1): `'test https server listening on port ${this.address().port}'`
- `javascript/react/ReactFiberWorkLoop.js:5608` (-1): `'/* assert on the output */\n\n'`
- `javascript/react/ReactFiberWorkLoop.js:5448` (-1): `'This indicates that you have a side-effect in your render function...`
- `javascript/react/ReactFiberBeginWork.js:3314` (-1): `'"%s" is not a supported value for tail on <SuspenseList />. '`
- `javascript/react/ReactFiberBeginWork.js:3289` (-1): `'%s is not a supported value for revealOrder on <SuspenseList />. '`

**panics_and_aborts** (keyword)

- `javascript/jquery/ajax.js:666` (-1): `"abort"`
- `javascript/react/ReactFlightServer.js:3291` (-1): `'abort'`
- `javascript/react/ReactFlightServer.js:1389` (-1): `'abort'`

**safety_bypasses** (keyword)

- `javascript/node_tls_security_tests/test-tls-use-after-free-regression.js:23` (-1): `'-----BEGIN CERTIFICATE----- MIIBhjCCASsCFDJU1tCo88NYU//pE+DQKO9hUD...`
- `javascript/node_tls_security_tests/test-tls-use-after-free-regression.js:14` (-2): `'-----BEGIN EC PARAMETERS----- BggqhkjOPQMBBw== -----END EC PARAMET...`
- `javascript/threejs/WebGLRenderer.js:396` (-1): `'Error creating WebGL context with your selected attributes.'`
- `javascript/react/ReactFiberWorkLoop.js:5611` (-1): `' Learn more at https://react.dev/link/wrap-tests-with-act'`
- `javascript/react/ReactFiberWorkLoop.js:5585` (-1): `' Learn more at https://react.dev/link/wrap-tests-with-act'`

**ui_framework** (keyword)

- `javascript/react/ReactFiberWorkLoop.js:5450` (-1): `'useEffect instead.'`
- `javascript/react/ReactFiberWorkLoop.js:5235` (-2): `"calls setState inside useEffect, but useEffect either doesn't "`
- `javascript/react/ReactFiberBeginWork.js:3672` (-1): `'The 'value' prop is required for the '<Context.Provider>'. Did you...`
- `javascript/react/ReactFiberBeginWork.js:3613` (-1): `'+ <ViewTransition default=%s>'`
- `javascript/react/ReactFlightServer.js:4074` (-1): `'Type ${typeof value} is not supported in Client Component props.'`


### typescript: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| listeners | keyword | 39 | 28 | 11 | 28.2% | 0 |
| scientific | keyword | 13 | 11 | 2 | 15.4% | 0 |
| globals | keyword | 29 | 26 | 3 | 10.3% | 0 |
| safety | keyword | 388 | 360 | 28 | 7.2% | 0 |
| serialization_parsing | keyword | 15 | 14 | 1 | 6.7% | 0 |
| dependency_injection | keyword | 110 | 107 | 3 | 2.7% | 0 |
| bitwise_ops | keyword | 634 | 624 | 10 | 1.6% | 0 |
| reflection_metaprogramming | keyword | 152 | 150 | 2 | 1.3% | 0 |
| doc | by design | 1389 | 1373 | 16 | 1.1% | 0 |
| planned_debt | by design | 110 | 109 | 1 | 0.9% | 0 |
| immutability_locks | keyword | 598 | 593 | 5 | 0.8% | 0 |
| encapsulation | keyword | 560 | 556 | 4 | 0.7% | 0 |
| state_mutation | keyword | 3295 | 3272 | 23 | 0.7% | 0 |
| safety_bypasses | keyword | 462 | 459 | 3 | 0.7% | 0 |
| structural_boundaries | structural | 11845 | 11782 | 63 | 0.5% | 0 |
| concurrency | keyword | 746 | 743 | 3 | 0.4% | 0 |
| api | keyword | 1372 | 1368 | 4 | 0.3% | 0 |
| design_snake_case | structural | 2456 | 2452 | 4 | 0.2% | 0 |
| core_var_decl | structural | 5228 | 5224 | 4 | 0.1% | 0 |
| closures | keyword | 1792 | 1791 | 1 | 0.1% | 0 |
| generics | keyword | 5114 | 5112 | 2 | 0.0% | 0 |
| args | structural | 4527 | 4526 | 1 | 0.0% | 0 |
| branch | keyword | 6981 | 6981 | 0 | 0.0% | 0 |
| class_start | structural | 361 | 361 | 0 | 0.0% | 0 |
| cleanup | keyword | 119 | 119 | 0 | 0.0% | 0 |
| comprehensions | keyword | 78 | 78 | 0 | 0.0% | 0 |
| dead_code | keyword | 21 | 21 | 0 | 0.0% | 0 |
| debug_prints | keyword | 17 | 17 | 0 | 0.0% | 0 |
| decorators | keyword | 11 | 11 | 0 | 0.0% | 0 |
| design_camel_case | structural | 2485 | 2485 | 0 | 0.0% | 0 |
| design_long_vars | structural | 78 | 78 | 0 | 0.0% | 0 |
| design_pascal_case | structural | 190 | 190 | 0 | 0.0% | 0 |
| design_short_vars | structural | 185 | 185 | 0 | 0.0% | 0 |
| design_upper_case | structural | 27 | 27 | 0 | 0.0% | 0 |
| duplicate_logic | structural | 56 | 56 | 0 | 0.0% | 0 |
| events | keyword | 43 | 43 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 662 | 662 | 0 | 0.0% | 0 |
| func_start | structural | 2752 | 2752 | 0 | 0.0% | 0 |
| import | keyword | 526 | 526 | 0 | 0.0% | 0 |
| io | keyword | 12 | 12 | 0 | 0.0% | 0 |
| lazy_evaluation | keyword | 19 | 19 | 0 | 0.0% | 0 |
| panics_and_aborts | keyword | 133 | 133 | 0 | 0.0% | 0 |
| regex_execution | keyword | 45 | 45 | 0 | 0.0% | 0 |
| short_circuit | keyword | 1055 | 1055 | 0 | 0.0% | 0 |
| test | keyword | 266 | 266 | 0 | 0.0% | 0 |
| test_skip | keyword | 38 | 38 | 0 | 0.0% | 0 |
| thread_sleeps | keyword | 17 | 17 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 725 | 730 | 0 | 0.0% | 5 |
| vectorized_math | keyword | 11 | 11 | 0 | 0.0% | 0 |

### typescript: example hits inside strings

**globals** (keyword)

- `typescript/vscode/extHost.api.impl.ts:1279` (-1): `'window.registerTaskProvider'`
- `typescript/vscode/extHost.api.impl.ts:946` (-1): `'[${extension.identifier.value}] \'titleTemplate\' was provided to ...`

**listeners** (keyword)

- `typescript/vscode/async.ts:1081` (-1): `'Calling 'cancelAndSet' on a disposed IntervalTimer'`
- `typescript/vscode/async.ts:1055` (-1): `'Calling 'setIfNotSet' on a disposed TimeoutTimer'`
- `typescript/vscode/instantiationService.ts:240` (-1): `'[createInstance] ${id} depends on ${dependency.id} which is NOT re...`
- `typescript/vscode/instantiationService.ts:142` (-1): `'[createInstance] ${ctor.name} depends on UNKNOWN service ${depende...`
- `typescript/vscode/lifecycle.ts:553` (-1): `'Cannot register a disposable on itself!'`

**safety** (keyword)

- `typescript/nx_util_ai/nx-dev_pages_api_query-ai-handler.ts:40` (-1): `'Service is not available in your region.'`
- `typescript/vscode/async.ts:1890` (-1): `'Promise is not resolved yet'`
- `typescript/vscode/async.ts:1221` (-2): `'ProcessTimeRunOnceScheduler resolution is 1s, ${delay}ms is not a ...`
- `typescript/vscode/instantiationService.ts:240` (-1): `'[createInstance] ${id} depends on ${dependency.id} which is NOT re...`
- `typescript/vscode/instantiationService.ts:99` (-1): `'service accessor is only valid during the invocation of its target...`

**scientific** (keyword)

- `typescript/assemblyscript/compiler.ts:5419` (-1): `"Math.mod"`
- `typescript/assemblyscript/compiler.ts:5307` (-1): `"Math.pow"`

**serialization_parsing** (keyword)

- `typescript/playwright/frames.ts:1586` (-1): `'() => { const result = (${pageFunction})(); if (!result) return re...`


### java: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| safety_bypasses | keyword | 262 | 237 | 25 | 9.5% | 0 |
| dependency_injection | keyword | 38 | 37 | 1 | 2.6% | 0 |
| structural_boundaries | structural | 1397 | 1390 | 7 | 0.5% | 0 |
| api | keyword | 297 | 297 | 0 | 0.0% | 0 |
| args | structural | 459 | 459 | 0 | 0.0% | 0 |
| branch | keyword | 249 | 249 | 0 | 0.0% | 0 |
| class_start | structural | 41 | 41 | 0 | 0.0% | 0 |
| closures | keyword | 36 | 36 | 0 | 0.0% | 0 |
| comprehensions | keyword | 36 | 36 | 0 | 0.0% | 0 |
| concurrency | keyword | 17 | 17 | 0 | 0.0% | 0 |
| core_var_decl | structural | 672 | 672 | 0 | 0.0% | 0 |
| decorators | keyword | 235 | 235 | 0 | 0.0% | 0 |
| design_camel_case | structural | 379 | 379 | 0 | 0.0% | 0 |
| design_long_vars | structural | 11 | 11 | 0 | 0.0% | 0 |
| design_short_vars | structural | 12 | 12 | 0 | 0.0% | 0 |
| design_snake_case | structural | 271 | 271 | 0 | 0.0% | 0 |
| design_upper_case | structural | 22 | 22 | 0 | 0.0% | 0 |
| doc | by design | 135 | 135 | 0 | 0.0% | 0 |
| encapsulation | keyword | 283 | 283 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 15 | 15 | 0 | 0.0% | 0 |
| func_start | structural | 385 | 385 | 0 | 0.0% | 0 |
| generics | keyword | 275 | 275 | 0 | 0.0% | 0 |
| globals | keyword | 29 | 29 | 0 | 0.0% | 0 |
| immutability_locks | keyword | 112 | 112 | 0 | 0.0% | 0 |
| import | keyword | 448 | 448 | 0 | 0.0% | 0 |
| listeners | keyword | 19 | 19 | 0 | 0.0% | 0 |
| ownership | by design | 42 | 42 | 0 | 0.0% | 0 |
| panics_and_aborts | keyword | 18 | 18 | 0 | 0.0% | 0 |
| safety | keyword | 93 | 93 | 0 | 0.0% | 0 |
| short_circuit | keyword | 22 | 22 | 0 | 0.0% | 0 |
| state_mutation | keyword | 349 | 349 | 0 | 0.0% | 0 |
| sync_locks | keyword | 10 | 10 | 0 | 0.0% | 0 |
| test | keyword | 264 | 264 | 0 | 0.0% | 0 |
| test_skip | keyword | 43 | 43 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 136 | 136 | 0 | 0.0% | 0 |

### java: example hits inside strings

**safety_bypasses** (keyword)

- `java/springboot/Binder.java:519` (-1): `"'dataObjectBinders' must not be null"`
- `java/springboot/Binder.java:397` (-1): `"'dataObjectBinders' must not be null"`
- `java/springboot/WebMvcAutoConfiguration.java:705` (-1): `"'version' must not be null"`
- `java/springboot/WebMvcAutoConfiguration.java:586` (-1): `"'applicationContext' must not be null"`
- `java/springboot/AutoConfigurationImportSelector.java:523` (-1): `"'autoConfigurationReplacements' must not be null"`


### c: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| listeners | keyword | 56 | 49 | 7 | 12.5% | 0 |
| planned_debt | by design | 55 | 53 | 2 | 3.6% | 0 |
| bitwise_ops | keyword | 838 | 817 | 21 | 2.5% | 0 |
| state_mutation | keyword | 5882 | 5805 | 77 | 1.3% | 0 |
| immutability_locks | keyword | 460 | 455 | 5 | 1.1% | 0 |
| structural_boundaries | structural | 5736 | 5698 | 38 | 0.7% | 0 |
| safety | keyword | 990 | 985 | 5 | 0.5% | 0 |
| args | structural | 3181 | 3165 | 16 | 0.5% | 0 |
| core_var_decl | structural | 3711 | 3699 | 12 | 0.3% | 0 |
| design_snake_case | structural | 3560 | 3549 | 11 | 0.3% | 0 |
| pointers | keyword | 16105 | 16077 | 28 | 0.2% | 0 |
| design_short_vars | structural | 935 | 934 | 1 | 0.1% | 0 |
| api | keyword | 1037 | 1036 | 1 | 0.1% | 0 |
| branch | keyword | 7171 | 7171 | 0 | 0.0% | 0 |
| class_start | structural | 424 | 424 | 0 | 0.0% | 0 |
| cleanup | keyword | 17 | 17 | 0 | 0.0% | 0 |
| dead_code | keyword | 17 | 17 | 0 | 0.0% | 0 |
| debug_prints | keyword | 118 | 118 | 0 | 0.0% | 0 |
| design_camel_case | structural | 72 | 72 | 0 | 0.0% | 0 |
| design_long_vars | structural | 12 | 12 | 0 | 0.0% | 0 |
| design_upper_case | structural | 47 | 47 | 0 | 0.0% | 0 |
| encapsulation | keyword | 1230 | 1230 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 167 | 167 | 0 | 0.0% | 0 |
| fragile_debt | by design | 44 | 44 | 0 | 0.0% | 0 |
| func_start | structural | 1731 | 1731 | 0 | 0.0% | 0 |
| globals | keyword | 241 | 241 | 0 | 0.0% | 0 |
| high_risk_execution | keyword | 32 | 32 | 0 | 0.0% | 0 |
| import | keyword | 312 | 312 | 0 | 0.0% | 0 |
| io | keyword | 26 | 26 | 0 | 0.0% | 0 |
| macros | keyword | 1798 | 1798 | 0 | 0.0% | 0 |
| memory_alloc | keyword | 19 | 19 | 0 | 0.0% | 0 |
| panics_and_aborts | keyword | 32 | 32 | 0 | 0.0% | 0 |
| reflection_metaprogramming | keyword | 634 | 634 | 0 | 0.0% | 0 |
| safety_bypasses | keyword | 719 | 719 | 0 | 0.0% | 0 |
| short_circuit | keyword | 1055 | 1055 | 0 | 0.0% | 0 |
| test | keyword | 93 | 93 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 471 | 476 | 0 | 0.0% | 5 |

### c: example hits inside strings

**listeners** (keyword)

- `c/cpython/gc.c:1960` (-1): `"calling GC callback %R"`
- `c/cpython/gc.c:1949` (-1): `"Exception ignored while invoking gc callbacks"`
- `c/cpython/frameobject.c:1562` (-1): `"can't jump into an exception handler, or code may be unreachable"`
- `c/cpython/dictobject.c:8089` (-1): `"Exception ignored in %s watcher callback for <dict at %p>"`
- `c/cpython/typeobject.c:1228` (-1): `"Exception ignored in type watcher callback #%d for %R"`


### cpp: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| memory_alloc | keyword | 20 | 8 | 12 | 60.0% | 0 |
| fragile_debt | by design | 38 | 27 | 11 | 28.9% | 0 |
| listeners | keyword | 104 | 90 | 14 | 13.5% | 0 |
| design_pascal_case | structural | 10 | 9 | 1 | 10.0% | 0 |
| planned_debt | by design | 26 | 24 | 2 | 7.7% | 0 |
| state_mutation | keyword | 4050 | 3755 | 295 | 7.3% | 0 |
| cleanup | keyword | 15 | 14 | 1 | 6.7% | 0 |
| events | keyword | 35 | 33 | 2 | 5.7% | 0 |
| generics | keyword | 89 | 86 | 3 | 3.4% | 0 |
| structural_boundaries | structural | 4651 | 4505 | 146 | 3.1% | 0 |
| sync_locks | keyword | 49 | 48 | 1 | 2.0% | 0 |
| safety | keyword | 278 | 275 | 3 | 1.1% | 0 |
| args | structural | 4118 | 4075 | 43 | 1.0% | 0 |
| bitwise_ops | keyword | 240 | 239 | 1 | 0.4% | 0 |
| pointers | keyword | 9322 | 9309 | 13 | 0.1% | 0 |
| core_var_decl | structural | 4549 | 4544 | 5 | 0.1% | 0 |
| design_snake_case | structural | 4173 | 4169 | 4 | 0.1% | 0 |
| immutability_locks | keyword | 3158 | 3155 | 3 | 0.1% | 0 |
| api | keyword | 26 | 26 | 0 | 0.0% | 0 |
| branch | keyword | 6752 | 6752 | 0 | 0.0% | 0 |
| class_start | structural | 151 | 151 | 0 | 0.0% | 0 |
| closures | keyword | 38 | 38 | 0 | 0.0% | 0 |
| dead_code | keyword | 13 | 13 | 0 | 0.0% | 0 |
| design_camel_case | structural | 194 | 194 | 0 | 0.0% | 0 |
| design_long_vars | structural | 206 | 206 | 0 | 0.0% | 0 |
| design_short_vars | structural | 598 | 598 | 0 | 0.0% | 0 |
| design_upper_case | structural | 167 | 167 | 0 | 0.0% | 0 |
| doc | by design | 27 | 27 | 0 | 0.0% | 0 |
| encapsulation | keyword | 26 | 26 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 679 | 679 | 0 | 0.0% | 0 |
| func_start | structural | 1502 | 1502 | 0 | 0.0% | 0 |
| globals | keyword | 219 | 219 | 0 | 0.0% | 0 |
| import | keyword | 749 | 749 | 0 | 0.0% | 0 |
| macros | keyword | 817 | 817 | 0 | 0.0% | 0 |
| reflection_metaprogramming | keyword | 243 | 243 | 0 | 0.0% | 0 |
| safety_bypasses | keyword | 81 | 81 | 0 | 0.0% | 0 |
| short_circuit | keyword | 979 | 979 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 844 | 844 | 0 | 0.0% | 0 |

### cpp: example hits inside strings

**cleanup** (keyword)

- `cpp/godot/object.cpp:2557` (-1): `"Hint: Leaked instances typically happen when nodes are removed fro...`

**design_pascal_case** (structural)

- `cpp/powertoys/main.cpp:183` (-1): `"Runner is starting. Elevated={} openOobe={} openScoobe={} showRest...`

**events** (keyword)

- `cpp/mlir/tf_tfl_translate.cc:121` (-1): `"You must specify 'emit-select-tf-ops=true' when passing "`

**fragile_debt** (by design)

- `cpp/godot/gdscript_vm.cpp:2663` (-1): `"Invalid Resume (bug?)"`
- `cpp/godot/gdscript_vm.cpp:165` (-1): `"Bug: Invalid call error argument index."`
- `cpp/godot/node.cpp:1772` (-1): `"Children name does not match parent name in hashtable, this is a b...`
- `cpp/godot/node.cpp:1463` (-1): `"Renaming child in hashtable failed, this is a bug."`

**listeners** (keyword)

- `cpp/godot/object.cpp:2389` (-1): `"connect"`
- `cpp/godot/object.cpp:1535` (-1): `"In Object of type '%s': Attempt to connect nonexistent signal '%s'...`
- `cpp/godot/editor_node.cpp:5124` (-1): `"Attempt to connect signal '%s.%s' to nonexistent method '%s.%s'."`

**memory_alloc** (keyword)

- `cpp/powertoys/FancyZones.cpp:798` (-1): `L"Add new work area on virtual desktop {}"`

**state_mutation** (keyword)

- `cpp/powertoys/main.cpp:567` (-1): `"--restartedElevated"`
- `cpp/powertoys/main.cpp:565` (-1): `"--dont-elevate"`
- `cpp/mlir/flatbuffer_export.cc:3647` (-1): `"dangling control edge -- at least one vertex Operation isn't a "`
- `cpp/godot/main.cpp:4092` (-1): `"--script"`
- `cpp/godot/main.cpp:4041` (-1): `"--editor"`


### go: families with A >= 10, by share inside strings

| family | kind | A | B | in strings (A-B) | share | B>A side effect |
|---|---|---:|---:|---:|---:|---:|
| reflection_metaprogramming | keyword | 400 | 306 | 94 | 23.5% | 0 |
| ui_framework | keyword | 23 | 21 | 2 | 8.7% | 0 |
| cleanup | keyword | 32 | 30 | 2 | 6.2% | 0 |
| design_snake_case | structural | 407 | 383 | 24 | 5.9% | 0 |
| design_short_vars | structural | 109 | 103 | 6 | 5.5% | 0 |
| concurrency | keyword | 48 | 46 | 2 | 4.2% | 0 |
| core_var_decl | structural | 678 | 654 | 24 | 3.5% | 0 |
| structural_boundaries | structural | 1999 | 1940 | 59 | 2.9% | 0 |
| state_mutation | keyword | 1580 | 1553 | 27 | 1.7% | 0 |
| panics_and_aborts | keyword | 173 | 171 | 2 | 1.2% | 0 |
| pointers | keyword | 1450 | 1445 | 5 | 0.3% | 0 |
| bitwise_ops | keyword | 301 | 300 | 1 | 0.3% | 0 |
| api | keyword | 439 | 439 | 0 | 0.0% | 0 |
| args | structural | 917 | 917 | 0 | 0.0% | 0 |
| branch | keyword | 2785 | 2785 | 0 | 0.0% | 0 |
| class_start | structural | 69 | 69 | 0 | 0.0% | 0 |
| closures | keyword | 125 | 125 | 0 | 0.0% | 0 |
| debug_prints | keyword | 88 | 88 | 0 | 0.0% | 0 |
| design_camel_case | structural | 230 | 230 | 0 | 0.0% | 0 |
| design_pascal_case | structural | 26 | 26 | 0 | 0.0% | 0 |
| doc | by design | 6902 | 6902 | 0 | 0.0% | 0 |
| encapsulation | keyword | 725 | 725 | 0 | 0.0% | 0 |
| explicit_casts | keyword | 447 | 447 | 0 | 0.0% | 0 |
| func_start | structural | 917 | 917 | 0 | 0.0% | 0 |
| generics | keyword | 21 | 21 | 0 | 0.0% | 0 |
| globals | keyword | 244 | 244 | 0 | 0.0% | 0 |
| high_risk_execution | keyword | 175 | 175 | 0 | 0.0% | 0 |
| immutability_locks | keyword | 54 | 54 | 0 | 0.0% | 0 |
| import | keyword | 16 | 16 | 0 | 0.0% | 0 |
| io | keyword | 13 | 13 | 0 | 0.0% | 0 |
| macros | keyword | 199 | 199 | 0 | 0.0% | 0 |
| memory_alloc | keyword | 88 | 88 | 0 | 0.0% | 0 |
| planned_debt | by design | 50 | 50 | 0 | 0.0% | 0 |
| safety | keyword | 198 | 198 | 0 | 0.0% | 0 |
| safety_bypasses | keyword | 10 | 10 | 0 | 0.0% | 0 |
| short_circuit | keyword | 468 | 468 | 0 | 0.0% | 0 |
| sync_locks | keyword | 174 | 174 | 0 | 0.0% | 0 |
| time_date_logic | keyword | 17 | 17 | 0 | 0.0% | 0 |
| unreferenced_by_name | structural | 285 | 293 | 0 | 0.0% | 8 |

### go: example hits inside strings

**cleanup** (keyword)

- `go/core/server.go:4151` (-1): `"%s.Close() = %v"`
- `go/core/server.go:4149` (-1): `"%s.Close() = ..."`

**design_short_vars** (structural)

- `go/core/proc.go:6986` (-1): `": p="`
- `go/core/proc.go:6372` (-1): `"releasep: m="`

**design_snake_case** (structural)

- `go/core/mgc.go:1991` (-1): `" wbuf2=<nil>"`
- `go/core/mgc.go:1986` (-1): `" wbuf1=<nil>"`
- `go/core/server.go:2436` (-1): `"text/html; charset=utf-8"`
- `go/core/server.go:2340` (-1): `"text/plain; charset=utf-8"`
- `go/core/proc.go:6986` (-1): `": p="`

**reflection_metaprogramming** (keyword)

- `go/core/value.go:3399` (-1): `"reflect.Value.Equal: values of type "`
- `go/core/value.go:3356` (-1): `"reflect.Value.Equal: invalid Kind"`
- `go/core/proc.go:4156` (-1): `"schedule: in cgo"`
- `go/core/proc.go:2402` (-2): `"fatal error: cgo callback before cgo call\n"`

**ui_framework** (keyword)

- `go/core/server.go:2253` (-1): `"net/http: CloseNotify called after ServeHTTP finished"`
- `go/core/server.go:2228` (-1): `"net/http: Hijack called after ServeHTTP finished"`


## Reproduce

```
python tests/tools/family_string_mask_diff.py --lang python javascript typescript java c cpp go --examples 5 --json OUT.json --md OUT.md
python tests/tools/family_string_mask_diff.py --rescore-python /tmp/work --json rescore.json
```

Runtime on a loaded box (load ~8): the A/B measurement for all seven languages takes about 55 s (python 17 s, typescript 12 s, cpp 14 s, the rest under 6 s each); finding example hits dominates (20-50 minutes in total), the Python re-score 18 s.

## Reproducing after #9628

These tables were measured on the engine as it was BEFORE #9628 (string literals counted by every rule). #9628 now masks them
by default for python and the 18 brace languages, so run A of the A/B would already equal run B. `family_string_mask_diff.py`
therefore runs its engine inside `unmasked_engine()`, which empties `string_evidence.STRING_MASKED_LANGS` while the extractors are
built, and A - B keeps its meaning (what masking removes) on any checkout. The Python oracle re-score (section 5) shells out to
galaxyscope and cannot be flipped that way: reproduce it on a checkout before #9628 (commit `79f2727d29`).

## Status of the comment-stream and structural families on the masked engine (#9640, measured 2026-12-07)

The tables above are the pre-#9628 engine. Since then the comment-stream and structural families were masked (#9641 `dead_code` /
`planned_debt` / `fragile_debt`, #9646 `structural_boundaries`, #9659 14 more languages, #9675 `ownership` / `spec_exposure`, and the
prism literal shields #10263 to #10370 for the shell-like, Lua, nix and Dockerfile languages). The same A/B, with the CURRENT engine
for both runs (A = file as written, B = tree-sitter strings blanked; the hits blanking would still remove), on the pinned
language-crucible v1.9.0:

| language | family | before (in strings / hits) | now (in strings / hits) |
|---|---|---:|---:|
| python | dead_code | 33 / 45 | 0 / 12 |
| python | planned_debt | 17 / 67 | 9 / 59 |
| python | fragile_debt | 19 / 41 | 5 / 27 |
| python | structural_boundaries | 1709 / 14103 | 5 / 12399 |
| python | ownership | n/a | 5 / 7 |
| javascript | fragile_debt | 23 / 32 | 0 / 5 |
| javascript | planned_debt | 0 / 118 | 0 / 118 |
| javascript | structural_boundaries | 18 / 2681 | 0 / 2625 |
| cpp | fragile_debt | 11 / 38 | 0 / 27 |
| cpp | planned_debt | 2 / 26 | 0 / 24 |
| cpp | structural_boundaries | 146 / 4651 | 0 / 4477 |

What is left in Python (a few dozen hits of 12.4k) is the comment surface by design: a docstring is a string to tree-sitter, but the
prism routes it to the comment stream, so a `TODO` or `XXX` in a docstring still counts (`doc` is exempt for the same reason). A hand
probe agrees: `"TODO HACK"` in a string, a triple-quoted value and an f-string count 0; the same words in a docstring or a `#` comment
count 1. Not every residual file was read line by line (a few `# XXX` lines in `twisted/http.py` and `fastapi` show up as residual and
were not traced).

Open, owner decision (not changed here): `unreferenced_by_name` is not masked. Blanking strings moves Python 1821 to 1983 (+162),
because a name used only inside a string (a `getattr` name, a dict key) stops being a reference. Masking it is a policy choice, not a
parser fix.

To reproduce: build the extractor outside `unmasked_engine()` in `family_string_mask_diff.py` (`measure_text` uses it for A).

### typescript, java, c, go on the masked engine (#9640 slice 2, measured 2026-12-07)

Same method and corpus (language-crucible v1.9.0, the same file counts: typescript 31, java 10, c 33, go 16; 1971 / 277 / 1913 / 1735
strings), run with `unmasked_engine` replaced by a no-op so A is the CURRENT engine and B the same file with tree-sitter strings
blanked. "In strings" is what blanking would still remove. Only rows with a non-zero difference are listed; every family not listed is
0 in strings.

| language | all hits | before (in strings) | now (in strings) |
|---|---:|---:|---:|
| typescript | 57,645 | 198 (0.3%) | 26 (0.0%) |
| java | 7,238 | 33 (0.5%) | 0 |
| c | 58,953 | 228 (0.4%) | 42 (0.1%) |
| go | 17,271 | 250 (1.1%) | 54 (0.3%) |

| language | family | before (in strings / hits) | now (in strings / hits) |
|---|---|---:|---:|
| typescript | listeners | 11 / 39 | 0 / 39 |
| typescript | safety | 28 / 388 | 0 / 388 |
| typescript | bitwise_ops | 10 / 634 | 0 / 620 |
| typescript | structural_boundaries | 63 / 11845 | 1 / 11781 |
| typescript | doc (comment surface, by design) | 16 / 1389 | 16 / 1389 |
| typescript | design_snake_case | 4 / 2456 | 4 / 2456 |
| typescript | core_var_decl | 4 / 5228 | 4 / 5228 |
| typescript | args | 1 / 4527 | 1 / 4527 |
| java | safety_bypasses | 25 / 262 | 0 / 262 |
| java | structural_boundaries | 7 / 1397 | 0 / 1397 |
| c | listeners | 7 / 56 | 0 / 56 |
| c | bitwise_ops | 21 / 838 | 1 / 817 |
| c | structural_boundaries | 38 / 5736 | 0 / 5698 |
| c | args | 16 / 3181 | 16 / 3181 |
| c | core_var_decl | 12 / 3711 | 12 / 3711 |
| c | design_snake_case | 11 / 3560 | 11 / 3560 |
| c | design_short_vars | 1 / 935 | 1 / 935 |
| go | reflection_metaprogramming | 94 / 400 | 0 / 400 |
| go | structural_boundaries | 59 / 1999 | 0 / 1999 |
| go | design_snake_case | 24 / 407 | 24 / 407 |
| go | design_short_vars | 6 / 109 | 6 / 109 |
| go | core_var_decl | 24 / 678 | 24 / 678 |

Reading: every keyword family that had a high share before (typescript `listeners`, `safety`; java `safety_bypasses`; go
`reflection_metaprogramming`; c `listeners`) is now 0 in strings, so the 28% / 9.5% / 23.5% figures above are historical. What is left
is the structural families that count declarations and names (`args`, `core_var_decl`, `design_snake_case`, `design_short_vars`) in c
and go (and a handful in typescript), plus `doc` in typescript, which is the comment surface by design. I did not trace which
characters inside the strings those structural counts read; the residual is 0.1% (c) and 0.3% (go) of all hits, and 4 to 24 hits per
family. `unreferenced_by_name` shows the same B > A effect as in Python (typescript +5, c +5, go +8, java 0; blanking adds hits there
rather than removing them), and is the open owner decision above, not decided here.

Siblings not re-measured here: cpp's remaining families beyond the three in the previous table, and any language outside the seven.

### dead_code across every string-masked language (#9640 slice 4, 2026-12-07)

`tests/test_string_mask_dead_code_9640.py` pins the family for all 57 languages in `STRING_MASKED_LANGS` that carry a `dead_code`
rule (`nix` has none): commented-out code written inside a quoted value counts 0, the same text as a comment counts at least 1. A
one-line quoted probe is already shielded by the prism in most languages, so it only guards against a new hit (on the unmasked engine
10 of the 57 count it). The class is therefore also pinned with a string that spans lines and has the comment text at the start of a
line (42 languages: triple quote, backtick, plain or C raw string); each such probe counts 0 on the default engine and at least 1 under
`unmasked_engine()`, which the test asserts so a probe cannot go vacuous. Not covered by a multi-line probe: languages with no
multi-line string form that the rule can see (abap, ada, assembly, cobol, fortran, hcl, hlasm, livecode, makefile, matlab, rexx, yaml,
zig; a `'` or `"` there does not span lines) and python / groovy, whose `"""` already counts 0 unmasked.

### fragile_debt across every string-masked language (#9640 slice 3, 2026-12-07)

`tests/test_string_mask_fragile_debt_9640.py` pins the family for all 57 languages in `STRING_MASKED_LANGS` that carry a
`fragile_debt` rule (one string-literal probe counting 0 and one comment probe counting at least 1 each). Under a mutant that masks
no language, 56 of the 57 string probes count a hit (the 57th, `hlasm`, counts 0 even unmasked: its `X DC C'...'` probe does not discriminate, so the pin there only guards against a new hit).
Seven languages outside the masked set still read a quoted value (`html`, `agc_assembly`, `clist`, `m4`, `jcl`, `bms`, `csd`): each
needs a verified literal shield first (`docs/agents/literal-shield-validation.md`); the test pins that set so a change shows up.
`nix` has no `fragile_debt` rule. A YAML plain scalar (`x: TODO`) is not a string, so it counts.

### planned_debt across every string-masked language (#9640, 2026-12-09)

`tests/test_string_mask_planned_debt_9640.py` pins `planned_debt` (TODO and similar markers) the same way as `fragile_debt`: all 57 languages in
`STRING_MASKED_LANGS` that carry a `planned_debt` rule get one string-literal probe (counts 0) and one comment probe (counts at least 1).
With masking switched off in the check, 56 of the 57 string probes count a hit (`hlasm` counts 0 even unmasked, so its pin only guards against a new hit).
Eight languages outside the masked set still read a quoted value (`html`, `agc_assembly`, `clist`, `m4`, `jcl`, `bms`, `csd`, `easytrieve`); the test pins
that set. `nix` has no `planned_debt` rule.

### fragile_debt across string-literal forms (#9640, 2026-12-09)

`tests/test_string_mask_fragile_debt_forms_9640.py` pins `fragile_debt` against the other literal forms (triple-quoted, raw, f-string, bytes, escaped quote, template, regex,
verbatim, interpolated, text block, heredoc, long bracket) in 19 languages (marker inside counts 0), and a real comment after a string on the same line (counts at least 1).
No engine change was needed: every form already counted 0.

### ownership and spec_exposure across every string-masked language (#9640, 2026-12-10)

`tests/test_string_mask_ownership_spec_9640.py` pins both families for every language in `STRING_MASKED_LANGS` that carries the rule (string probe counts 0, comment probe counts at least 1; 117 cases).
No engine change was needed. Two stated exceptions read a string: perl `ownership` (pod `=head1 AUTHOR`, already in `READS_STRINGS_RULES`) and tcl `spec_exposure` (`[spec]` in a quoted word is command substitution, and a braced word is code or data). The unmasked set is the same seven languages as for the debt families, minus `easytrieve` (no such rule).

### doc across every string-masked language (#9640, 2026-12-11)

`doc` is the one comment-stream family still in `STRING_MASK_EXEMPT_FAMILIES` (its comment surface also carries python docstrings and other
quoted doc forms). `tests/test_string_mask_doc_9640.py` measures it with a `@param x` tag written in a string literal and in a comment, and pins
the result as a stated set. No engine change.

- 12 languages count the tag inside a string: apex, c, cpp, dart, groovy, kotlin, objective-c, php, scala, solidity, typescript, yacc (the bare `@param` arm of their `doc` rule runs over the code stream).
- The other `@param` languages (ada, assembly, css, db2_sql, fortran, haskell, matlab, postgresql, ruby, scheme, shell, sqlite, tcl) count 0 in a string and at least 1 in a comment.
- 30 languages document through another form (a docstring, `description` key, label, block); a `@param` comment does not count there, so they are pinned apart.

Masking `doc` is an owner decision: a doc rule that begins at a quote (python and julia docstrings, elixir `@doc "..."`) would need a `READS_STRINGS_RULES` entry each.

### yaml multi-line scalars and zig `\\` lines (#9640, 2026-12-11)

A `Prism.split_streams` probe (a comment marker inside a multiline string) found two more string-masked languages cutting string
data as a comment; both are fixed in `prism.py` and pinned in `tests/test_string_mask_default.py`.

- yaml: a quoted scalar spanning lines. `yaml` joins the multiline-literal comment cut.
- zig: a `\\` multiline-string line holding `//` (a URL cut the code line). Prism now shields the line, as the detector already did (#6435).

The positional comment stream (per-function comment hits) still has no multiline-literal cut for the languages that cut by literal mask;
zig is covered there because its shield is per line.

### fragile_debt on a multi-line string (#9640, 2026-12-11)

`tests/test_string_mask_fragile_debt_multiline_9640.py` pins `fragile_debt` for a marker on its own line inside a string that spans lines
(triple quote, backtick, plain quote, C raw string, Lua `[[ ]]`, SQL `'`): 35 string-masked languages, each probe counting 0 on the default engine and at least 1 under
`unmasked_engine()`. No engine change was needed. Seven masked languages have no valid probe and are stated: acs and zscript declare their quotes one-line in
`literal_shields.py`, css / haskell / pli / yacc have no string that spans a raw newline, and embedded_python counts 0 either way. A PostgreSQL `$$` body is not masked (it holds code with real comments).

### planned_debt on a multi-line string (#9640, 2026-12-16)

`tests/test_string_mask_planned_debt_multiline_9640.py` is the `planned_debt` twin of the `fragile_debt` probe above, with the same 35 languages
and the same stated absences (acs, zscript, css, haskell, pli, yacc, embedded_python). Each probe counts 0 on the default engine and at least 1 under
`unmasked_engine()`. No engine change was needed.

### dead_code on a multi-line string (#9640, 2026-12-16)

`tests/test_string_mask_dead_code_multiline_9640.py` is the `dead_code` twin of the `planned_debt` probe above, with a commented-out statement per language
in that language's comment style (`// return x;`, `# def foo`, `-- SELECT 1;`, `(* let x = 1 in *)`). 35 languages; each probe counts 0 on the default engine
and at least 1 under `unmasked_engine()`. No engine change was needed. Stated absences: the planned_debt set (acs, zscript, css, haskell, pli, yacc,
embedded_python) plus python, where no tried payload counted on the unmasked engine, so a probe would be vacuous.
