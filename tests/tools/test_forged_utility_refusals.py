"""#4890: the forged utility refusal count -- folding, outcome choice, the page text, and a re-measure against the corpora."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import forged_utility_refusals as fur

CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", fur.REPO / ".mainframe_corpora"))


def test_fold_joins_reasons_that_differ_only_by_name():
    a = fur.fold("leaves the symbol &MEM unsubstituted in LGACDB01.COBL")
    b = fur.fold("leaves the symbol &SRC unsubstituted in STEP1.PRINT")
    assert a == b
    assert fur.fold("names the DD SORTWK01 in 12 places") == "names the DD X in N places"


def test_fold_keeps_a_parenthesised_phrase():
    why = "its SYSUT1 is not a dataset (absent, in-stream or system-named), so SYSUT2 would be left as it was"
    assert fur.fold(why) == why


def test_outcome_is_runs_without_a_reason_and_the_first_gate_otherwise():
    free = SimpleNamespace(job_refused="", call_refused=None, refused=None, concat_refused=None, symbol_refused=None)
    assert fur.outcome(free) == fur.RUNS
    two = SimpleNamespace(job_refused="", call_refused=None, refused="a 'b'", concat_refused=None, symbol_refused="z")
    assert fur.outcome(two) == "a 'X'"


def test_table_counts_runs_and_ranks_reasons():
    rows = {"E": [("SORT", fur.RUNS, "J.S1"), ("SORT", "why one", "J.S2"), ("IDCAMS", "why one", "J.S3")]}
    text = fur.table(rows)
    assert "| E | 3 | 1 | 2 |" in text
    assert "| 2 | why one |" in text


@pytest.mark.slow(reason="scans the JCL of six burned estates with galaxyscope")
def test_the_committed_page_matches_a_fresh_measure(tmp_path):
    if not CORPORA.is_dir() or not all((CORPORA / d).is_dir() for d in fur.ESTATES):
        pytest.skip(f"burned estates not all present at {CORPORA}")
    # the scan staging must sit outside any git checkout, or the census (git ls-files) sees nothing
    assert fur.PAGE.read_text("utf-8") == fur.table(fur.measure_all(CORPORA, tmp_path)), (
        "re-record with `python tests/tools/forged_utility_refusals.py CORPORA --work DIR --write`"
    )
