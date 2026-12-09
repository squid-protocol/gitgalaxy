"""#8009: a DFSORT SYSIN / SYMNAMES that is a library member is read from the supplied `control_members`.

IBM: DFSORT reads its control statements from the SYSIN data set, in-stream or a library member (DFSORT Application
Programming Guide, "SYSIN"; SYMNAMES likewise). With the member text supplied the forge reads it as it reads an
in-stream deck; with none supplied the step keeps its "dataset (not read)" refusal by name. SORTCNTL / DFSPARM stay refused.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_batch_sort_4268 import _forge, _line  # noqa: E402

CTL = {"dd": "SYSIN", "dsn": "APP.CTL(SRTCTL)"}
SYM = {"dd": "SYMNAMES", "dsn": "APP.CTL(SRTSYM)"}


def _with_members(members: dict[str, str], dds: list[dict], decks: dict[str, str] | None = None) -> str:
    return _line(_forge("SORT", decks or {}, dds, members))


def test_a_supplied_sysin_member_is_read():
    line = _with_members({"SRTCTL": " SORT FIELDS=(1,4,CH,A)\n"}, [CTL])
    assert "a DFSORT SORT the model lowers" in line and "dataset" not in line


def test_a_supplied_symnames_member_is_read_with_an_instream_sysin():
    line = _with_members({"APP.CTL(SRTSYM)": "KEY,1,4,CH\n"}, [SYM], {"SYSIN": " SORT FIELDS=(KEY,A)\n"})
    assert "a DFSORT SORT the model lowers" in line


def test_a_member_the_model_refuses_is_named():
    line = _with_members({"SRTCTL": " SORT FIELDS=(1,4,FI,A)\n"}, [CTL])
    assert "which the DFSORT model refuses" in line


def test_an_unsupplied_member_stays_refused_by_name():
    assert "has its control statements in a dataset" in _with_members({}, [CTL])
    assert "has its control statements in a dataset" in _with_members({"SRTCTL": " SORT FIELDS=COPY\n"}, [SYM])


def test_sortcntl_member_stays_refused():
    line = _with_members({"SRTCTL": " SORT FIELDS=COPY\n"}, [CTL, {"dd": "SORTCNTL", "dsn": "APP.CTL(X)"}])
    assert "has a SORTCNTL" in line
