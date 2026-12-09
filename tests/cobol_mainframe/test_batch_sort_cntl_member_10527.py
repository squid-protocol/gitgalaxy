"""#10527: a SORTCNTL / DFSPARM dataset is looked up in the supplied `control_members` like SYSIN (#8009).

The merge of those statements with SYSIN is not modelled, so the step stays refused either way; the refusal says whether
the member text was found. In-stream decks and a DUMMY DD keep their existing handling.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_batch_sort_4268 import _forge, _line  # noqa: E402

SYSIN = {"SYSIN": " SORT FIELDS=(1,4,CH,A)\n"}


@pytest.mark.parametrize("dd", ["SORTCNTL", "DFSPARM"])
def test_a_supplied_member_is_read_and_named(dd):
    line = _line(_forge("SORT", SYSIN, [{"dd": dd, "dsn": "APP.CTL(X)"}], {"X": " OPTION EQUALS\n"}))
    assert f"has a {dd} member (read; its merge with the SYSIN is not modelled)" in line


@pytest.mark.parametrize("dd", ["SORTCNTL", "DFSPARM"])
def test_an_unsupplied_member_is_named_as_unread(dd):
    line = _line(_forge("SORT", SYSIN, [{"dd": dd, "dsn": "APP.CTL(X)"}], {}))
    assert f"has a {dd} in a dataset (not read: no member text supplied)" in line


@pytest.mark.parametrize("dd", ["SORTCNTL", "DFSPARM"])
def test_an_instream_deck_keeps_its_refusal(dd):
    line = _line(_forge("SORT", {**SYSIN, dd: " OPTION EQUALS\n"}))
    assert f"has a {dd} (control statements merged with its SYSIN, not read)" in line


@pytest.mark.parametrize("dd", ["SORTCNTL", "DFSPARM"])
def test_a_dummy_dd_is_not_a_refusal(dd):
    line = _line(_forge("SORT", SYSIN, [{"dd": dd, "kind": "DUMMY"}]))
    assert dd not in line
