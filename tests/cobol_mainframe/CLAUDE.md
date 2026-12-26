# tests/cobol_mainframe: mainframe and COBOL-to-Java tests, plus the truth files they gate on

Read `readme.md` here for the layout and the test index by subsystem. This card covers what it does not make obvious.
`test_*_NNNN.py`: NNNN is the issue the test pins. The proof cases themselves live in `tests/equivalence/`.

## Truth files: who writes each, what gates it

| file | what | written by | gated by |
|---|---|---|---|
| `answer_key/<corpus>.json` | hand-verified per-program truth (units, extents, copybooks, files, calls); see `answer_key/README.md` | `cobol_answer_key.py draft` then a person; second reviewer via `cross_verify.py` | `test_cobol_answer_key.py`; `answer-key-guard.yml` posts a diff and warns, never fails |
| `ground_truth_ledger.json` | every engine / forge disagreement with a key: cause, `defect` or `deliberate`, issue | `ground_truth_ledger.py update` (ratchet a fix in), `assign` (triage) | `mainframe-ground-truth.yml`: fails on a new mismatch or one that stopped reproducing |
| `fact_crosscheck_ledger.json` | engine vs det-translator fact disagreements, each naming the wrong side | `fact_crosscheck.py update` / `assign` | `fact-crosscheck.yml` (two-way ratchet) |
| `corpora.json` | the pinned corpora: `name`, `url`, `ref` (authoritative), `answer_key`, `excerpt` | by hand (a pin bump); `mainframe_corpus.py fetch` reads it | its hash keys CI's `.mainframe_corpora` cache: a bump re-scores every corpus |
| `refraction_differential_baseline.json` | unexplained forge-vs-engine deltas per corpus | `refraction_differential.py --update-baseline` | `test_refraction_differential.py` |

A change to an answer key or a ledger cause is a change to truth: put the source evidence in the PR. Switching a cause
from `defect` to `deliberate` is flagged by the guard. The mainframe-ground-truth skill covers "NEW mismatch",
"no longer reproduces" and "UNTRIAGED" failures. Other ledgers: `trials.json` (first-try proof rate, `trial.py`),
`field_testing.json` (`field_testing.py`), `port_blockers.json` (`port_blockers.py`), `zos_captures/` (expected IBM
results with their source; never captured data).

## refraction_snapshot/

Everything `gitgalaxy cobol refractor` and `gitgalaxy cobol to-java` generate, one `<path>.snap` per generated file, under
`refraction_snapshot/excerpts/<corpus>/` (input: the committed slices in `refraction_excerpts/<corpus>/`, each with a
`SOURCE.md`) and `refraction_snapshot/full/<corpus>/` (the full pinned corpus, local only). Check, then bless only
after reading the diff, and say in the PR what moved and why:

```sh
python tests/tools/refraction_snapshot.py check  --excerpts      # what CI runs via test_refraction_snapshot.py
python tests/tools/refraction_snapshot.py update --excerpts      # the bless; --corpus NAME for a full snapshot
```

## Owner rules that bite here (`.claude/rules/mainframe-evidence-policy.md`)

- IBM's manuals are the reference; GnuCOBOL is the instrument. A GnuCOBOL message is never the citation.
- Never ship IBM system copybooks (or another vendor's). A key marks them `resolves_to: null` with a `why`; a stand-in
  is allowed only where GitGalaxy models the runtime behind it.
- Burned estates only for case and proof work (`BURNED_NAMES` in `tests/tools/estate4_draw.py`). Census and blind
  candidate repos are counted by tools only: never read them, never add excerpts or edited copies of them.
- Report evidence levels with counts (L0-L5), never "proven".

## Running the subset for one program

```sh
eval "$(python tests/tools/equivalence_env.py --shell)"           # JDK 17, corpora path, PYTHONPATH
python -m pytest $(grep -li COACTVWC tests/cobol_mainframe/test_*.py) -q -k "coactvwc or acctview"
python tests/tools/affected_tests.py --list                       # the tests your branch can break
python tests/tools/mainframe_corpus.py fetch aws-mainframe-modernization-carddemo   # tests needing a full corpus
```

Drop `-k` if it deselects everything. Tests that need GnuCOBOL, JDK 17 and Docker skip unless `EQUIVALENCE_E2E=1`
(CI: `equivalence-e2e.yml`); the Db2 ones are listed in `docs/ci_env_gated_tests.md`. Before a PR:
`python tests/tools/pr_gates.py --fast` and `python tests/tools/pr_gates.py --ratchets`.
