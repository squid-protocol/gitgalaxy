"""#9630: a CICS case may carry its own COBOL programs (`@case/<file>`: a stand-in caller that LINKs a corpus program).

The harness reads every program source of a case through `equivalence_common.program_file`, never `corpus / rel`
(which turns `@case/x.cbl` into a path inside the corpus that does not exist).
"""

import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import equivalence_common as common  # noqa: E402

CASE = {"name": "cbsa-custctrl-caller", "program": "CUSTCALL", "program_source": "@case/CUSTCALL.cbl",
        "programs": [{"program": "CUSTCTRL", "program_source": "src/base/cobol_src/CUSTCTRL.cbl"}]}  # fmt: skip


def test_a_carried_program_resolves_to_the_case_directory_and_a_corpus_one_to_the_corpus():
    corpus = Path("/corpus")
    assert common.program_file(CASE, corpus) == common.CASES / CASE["name"] / "CUSTCALL.cbl"
    extra = CASE["programs"][0]
    assert common.program_file(CASE, corpus, extra["program_source"]) == corpus / extra["program_source"]
    carried = {"name": "x", "programs": [{"program": "Y", "program_source": "@case/Y.cbl"}]}
    assert common.program_file(carried, corpus, "@case/Y.cbl") == common.CASES / "x" / "Y.cbl"


def test_no_harness_module_joins_a_program_source_onto_the_corpus_by_hand():
    pattern = re.compile(r"corpus\s*/\s*(?:case|extra|x)\[\"program_source\"\]")
    for name in ("equivalence_cics.py", "equivalence_java.py", "det_port.py"):
        text = (TOOLS / name).read_text(encoding="utf-8")
        assert not pattern.search(text), f"{name} reads a program source without common.program_file (#9630)"
