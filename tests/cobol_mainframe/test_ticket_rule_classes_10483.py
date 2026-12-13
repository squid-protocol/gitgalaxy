"""#10483: the generated classes a porting ticket's rules name for any program are in that ticket's project.

A CICS-only estate got no `batch` package while rule 8 told the port to write DISPLAY as `Sysout.display(...)`, so a
model either imported a package that did not exist or left the DISPLAY out."""

import json
import re

import pytest

pytest.importorskip("tree_sitter_language_pack")

from test_port_tickets import JOB, POSTIT, TRANREC, _pipeline  # noqa: E402

from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as batch  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_port_tickets as pt  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.program import has_batch  # noqa: E402
from gitgalaxy.tools.cobol_to_java.port_runner import build_prompt  # noqa: E402

CICSPGM = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHOWIT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-NOTE PIC X(10) VALUE 'HELLO'.
       LINKAGE SECTION.
       01 DFHCOMMAREA PIC X(10).
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY 'SHOWIT ' WS-NOTE.
           EXEC CICS SEND TEXT FROM(WS-NOTE) LENGTH(10) END-EXEC.
           EXEC CICS RETURN TRANSID('SHOW') END-EXEC.
"""
CALLED = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. ADDIT.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-TOTAL PIC 9(4).
       PROCEDURE DIVISION USING LK-TOTAL.
       MAIN-PARA.
           ADD 1 TO LK-TOTAL.
           DISPLAY 'TOTAL ' LK-TOTAL.
           GOBACK.
"""
ESTATES = {
    "cics": ("SHOWIT", {"cbl/SHOWIT.cbl": CICSPGM}),
    "called": ("ADDIT", {"cbl/ADDIT.cbl": CALLED}),
    "batch": ("POSTIT", {"cbl/POSTIT.cbl": POSTIT, "cpy/TRANREC.cpy": TRANREC, "jcl/NIGHTLY.jcl": JOB}),
}
# every class a forge generates under a fixed name, which a rule may name
GENERATED = {*batch._RUNTIME, "CicsTask", "CobolRecords", "CobolEdit", "CobolCompare", "Db2Dates"}
# the JDK's (and the rules' own nested or placeholder) names, which no forge generates
NOT_GENERATED = set(
    "BigDecimal RoundingMode ChronoUnit DateTimeFormatter LocalDate LocalDateTime LocalTime DayOfWeek WeekFields "
    "SimpleDateFormat GregorianCalendar ZoneId StandardCharsets NavigableSet MapSubfields Calendar Locale String "
    "Entity GnuCOBOL".split()
)
PROGRAM_RUNTIME = ("Sysout", "CobolAbend", "MainframeClock")
# Classes only some projects have: each rule naming one says which programs it is for, in these words. The ticket
# still carries those rules in every project (trimming them is the remaining slice of #10483).
SCOPED = {
    "CobolFiles": ("a batch program",),
    "DatasetResolver": ("the batch runtime", "A sequential dataset"),
    "CicsTask": ("CICS",),
    "Dd": ("the batch runtime",),
    "Db2Dates": ("A DB2 DATE",),
}


def _named(rules):
    text = "\n".join(rules)
    return {n for n in GENERATED if re.search(rf"\b{n}\b", text)}


@pytest.fixture(scope="module", params=sorted(ESTATES))
def estate(request, tmp_path_factory):
    key, files = ESTATES[request.param]
    base = tmp_path_factory.mktemp(f"rules_{request.param}")
    for rel, text in files.items():
        (base / "src_estate" / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / "src_estate" / rel).write_text(text, encoding="utf-8")
    (base / "run").mkdir()
    java = _pipeline(base / "src_estate", base / "run")
    ticket = json.loads((java / f"ai_agent_jobs/{key}_port_ticket.json").read_text(encoding="utf-8"))
    return request.param, java, ticket


def test_every_class_the_rules_name_is_in_the_project(estate):
    kind, java, ticket = estate
    have = {f.stem for f in (java / "src/main/java").rglob("*.java")}
    assert _named(ticket["rules"]) - set(SCOPED) <= have, kind
    assert set(PROGRAM_RUNTIME) <= _named(ticket["rules"])  # DISPLAY, abend and clock are said everywhere
    own = {"cics": {"CicsTask"}, "batch": {"CobolFiles", "DatasetResolver", "Dd"}, "called": set()}[kind]
    assert own <= have, kind


def test_the_program_runtime_is_sent_with_the_ticket(estate):
    kind, java, ticket = estate
    _, user = build_prompt(java, ticket)
    for name in PROGRAM_RUNTIME:
        assert f"/batch/{name}.java" in user, (kind, name)
    assert has_batch(java) is (kind == "batch")  # det ports keep the standalone Sysout where there are no files


@pytest.mark.parametrize("name", sorted(SCOPED))
def test_a_rule_naming_a_scoped_class_says_what_it_is_for(name):
    naming = [r for r in pt.PORTING_RULES if re.search(rf"\b{name}\b", r)]
    assert naming
    for rule in naming:
        assert any(words in rule for words in SCOPED[name]), rule[:80]


def test_a_rule_naming_a_new_class_is_noticed():
    """A name in a rule is either a class a forge generates (checked above) or known not to be one."""
    rules = pt.PORTING_RULES + list(pt._OPTION_RULES.values())
    rules += pt.line_sequential_rules([{"select_name": "F", "organization": "LINE SEQUENTIAL"}])
    rules += pt.decimal_point_rules("", {"decimal_point": "comma"})
    rules += pt.collation_rules({"key_collation": "binary"})
    rules += pt.multibyte_rules({"code_page": "cp939"}) + pt.bidi_rules({"code_page": "cp424"})
    text = "\n".join(rules)
    camel = set(re.findall(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+\b", text))
    called = set(re.findall(r"\b([A-Z][a-z]\w*)\.[a-z]\w*\(", text))
    unknown = (camel | called) - GENERATED - NOT_GENERATED
    assert not unknown, f"add to GENERATED (a forge's class) or NOT_GENERATED: {sorted(unknown)}"
