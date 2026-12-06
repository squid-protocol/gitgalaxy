# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

"""
csd `args` capture group (#10245). The rule had no capture group, so the detector
took the whole `DEFINE TRANSACTION(` header and split it on whitespace: every csd
record read 2 arguments. The capture now wraps the declared value, so a record
reads 1 whatever its attributes.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TRANSACTIONS = [
    "DEFINE TRANSACTION(CUST) GROUP(G1)\n       PROGRAM(CUSTPROG) TWASIZE(0)",
    "DEFINE TRANSACTION(CUST)",
    "  define transaction(cust) group(g1)",
]
_OTHER = [
    ("DEFINE PROGRAM(CUSTPROG) GROUP(G1) LANGUAGE(COBOL)", "CUSTPROG"),
    ("DEFINE FILE(CUSTFIL) GROUP(G1)", "CUSTFIL"),
    ("DEFINE MAPSET(CUSTSET) GROUP(G1)", "CUSTSET"),
    ("DEFINE TDQUEUE(CSMT) GROUP(G1)", "CSMT"),
]


@pytest.mark.parametrize("record", _TRANSACTIONS)
def test_a_csd_transaction_reads_one_arg(record):
    funcs = StructuralExtractor("csd", LANGUAGE_DEFINITIONS).splice(record + "\n", "")["functions"]
    assert [f["args"] for f in funcs] == [1], funcs


@pytest.mark.parametrize("record,value", _OTHER)
def test_the_args_rule_captures_the_declared_value_of_every_resource(record, value):
    m = LANGUAGE_DEFINITIONS["csd"]["rules"]["args"].search(record)
    assert m and m.lastindex == 1 and m.group(1) == value


def test_a_description_literal_is_not_a_record():
    src = "DEFINE TRANSACTION(CUST) GROUP(G1) DESCRIPTION('DEFINE FILE(X) here')\n"
    funcs = StructuralExtractor("csd", LANGUAGE_DEFINITIONS).splice(src, "")["functions"]
    assert [f["args"] for f in funcs] == [1]
