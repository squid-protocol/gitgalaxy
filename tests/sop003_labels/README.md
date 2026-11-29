# SOP-003 frozen labels (#8863)

Committed evidence for the labelled-sample pilot: one JSON file per language, family and phase (recall sample R1/R1', precision sample P), in the
format documented at the top of `tests/tools/family_labelled_runner.py`. Each file is hashed together with the contract text, the prompt version
and the engine and corpus commits, and the runner refuses to score a file whose hash differs from the recorded one. Nothing is here until the
pilot's P1 labels a sample; see `docs/agents/labelled-sample-protocol.md` and `docs/agents/labelled-sample-pilot.md`.
