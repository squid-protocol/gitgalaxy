---
description: "Studies, registrations and the third-party material policy."
---
# Research notes

[GitGalaxy](../../README.md) / [docs](../README.md) / **research**

This folder holds studies, registrations and the third-party material policy.

| Document | What it is |
|---|---|
| [cobol-java-translation-observational-study.md](cobol-java-translation-observational-study.md) | The umbrella study: translators, strategies, behavior, variance and validation practice, seen through one harness and one scanner |
| [lgacdb01-four-way.md](lgacdb01-four-way.md) | Case study: GenApp LGACDB01 (original COBOL, IBM's refactored COBOL, IBM's Java, our det port) |
| [devin-carddemo-survey.md](devin-carddemo-survey.md) | Survey of 67 Devin workshop branches porting CardDemo ([inventory](devin-carddemo-inventory.json)) |
| [devin-carddemo-harness.md](devin-carddemo-harness.md) | Devin's eval arms run through our equivalence harness |
| [third-party-ports-harness.md](third-party-ports-harness.md) | Lightyear and SENTINEL IDE ports run through our equivalence harness, with the missing-file experiment |
| [devin-cbact01c-harness.md](devin-cbact01c-harness.md) | Devin CBACT01C ports run through our harness, on the new carddemo-readacct case |
| [doom-port-study.md](doom-port-study.md) | What the engine measures across 44 DOOM ports (#5620) |
| [doom-round4-rescan-5457.md](doom-round4-rescan-5457.md) | DOOM round-4 rescan at `b81b19f78` (2026-10-19, epic #5457) |
| [doom-corpus-rescan-5460.md](doom-corpus-rescan-5460.md) | DOOM corpus rescan after the #5460 payload-guard fixes (2026-10-18) |
| [java_call_precision_audit.md](java_call_precision_audit.md) | Java confident call-edge precision audit by resolution step, and the false-edge mechanisms (#11157) |
| [python_call_precision_audit.md](python_call_precision_audit.md) | Python confident call-edge precision audit by resolution step, and the false-edge mechanisms (#11157) |
| [typescript_call_precision_audit.md](typescript_call_precision_audit.md) | TypeScript confident call-edge precision audit by resolution step, and the false-edge mechanisms (#11157) |
| [outcome_label_pilot.md](outcome_label_pilot.md) | Pilot: do strictness and dynamism predict later fix commits? (#2720) |
| [fix-ripple-preregistration.md](fix-ripple-preregistration.md) | Pre-registered hypotheses for the fix-history vs call-graph study; rerun with `tests/tools/fix_ripple_study.py` ([manifest](fix_ripple_manifest.json), #8958) |
| [fix-ripple-results.md](fix-ripple-results.md) | The study's four fresh C repositories rerun at pinned commits: recorded vs rerun, H1 to H5 (#8958) |
| [eagle-eye-replication-2026-11-29.md](eagle-eye-replication-2026-11-29.md) | Do the fix-ripple, Python keyword and curl keywords-over-time findings survive the Eagle Eye engine changes? (#8863) |
| [dispatch_role_handcheck_11520.md](dispatch_role_handcheck_11520.md) | Hand-check of the #11520 guest-or-host dispatch-role classifier on 20 pinned import-graph-corpus repositories (#11520) |
| [time_architecture_separation_corpus_11526.md](time_architecture_separation_corpus_11526.md) | Pre-registered 18-repository hand-labelled corpus with the Apollo 11 AGC (Luminary099) as anchor for the time-architecture separation test ([manifest](time_architecture_separation_corpus_11526.json), #11526) |
| [time_architecture_separation_plan_11526.md](time_architecture_separation_plan_11526.md) | Scoring rules for that test, posted before the first scan |
| [time_architecture_separation_results_11526.md](time_architecture_separation_results_11526.md) | The result: the clock card and the time-blindness grade both fail ([verdicts](time_architecture_separation_verdicts_11526.csv)) |

- [Third-party material policy](third-party-material-policy.md): how we use other parties' code, papers and artifacts.
