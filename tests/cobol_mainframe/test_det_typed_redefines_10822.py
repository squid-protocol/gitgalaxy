"""#10822: the Java-like profile types the one named view of a REDEFINES, and drops the byte-backed Field of every
camelCase item nothing names (the dispatch style already dropped its f<n>_ ones)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class DemoService {
    public int handleCall() {
        return 0;
    }
}
"""

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. RDF10822.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOLD.
          05 WS-DATE             PIC X(8) VALUE "20261210".
          05 WS-DATE-R REDEFINES WS-DATE.
             10 WS-YYYY          PIC X(4).
             10 WS-MMDD          PIC X(4).
          05 WS-COUNT            PIC S9(4) COMP VALUE 0.
       01 WS-BOTH.
          05 WS-CODE             PIC X(4) VALUE "AB12".
          05 WS-CODE-R REDEFINES WS-CODE.
             10 WS-CODE-A        PIC X(2).
             10 WS-CODE-N        PIC X(2).
       01 WS-ORIG                PIC X(6) VALUE "ABCDEF".
       01 WS-ORIG-R REDEFINES WS-ORIG.
          05 WS-ORIG-1           PIC X(3).
          05 WS-ORIG-2           PIC X(3).
       01 WS-UNUSED-REC.
          05 WS-NOBODY           PIC X(5) VALUE SPACES.
          05 WS-NOBODY-N         PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-YYYY WS-MMDD
           ADD 1 TO WS-COUNT
           DISPLAY WS-CODE WS-CODE-A
           DISPLAY WS-ORIG-2
           GOBACK.
"""


def _write(tmp_path: Path) -> Path:
    src = tmp_path / "RDF10822.cbl"
    src.write_text(COBOL, encoding="utf-8")
    return src


def _translate(tmp_path: Path, **kw) -> P.Result:
    return P.translate(_write(tmp_path), [], STUB, "com.example", project=tmp_path, **kw)


def test_the_one_named_view_of_a_redefines_is_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, typed=True, groups=True, style="structured")
    reasons: dict[str, str] = res.stats["lift_reasons"]
    # WS-DATE is never named: its redefining view's items are typed
    assert "WS-YYYY" in reasons and "#10822" in reasons["WS-YYYY"]
    assert "WS-MMDD" in reasons
    # WS-ORIG (a 01 record) is never named: the redefining record's items are typed
    assert "WS-ORIG-2" in reasons and "#10822" in reasons["WS-ORIG-2"]
    # both views named, one a plain item: the group view's items are typed, the plain item is its synced alias
    assert "WS-CODE-A" in reasons and "WS-CODE" not in reasons
    # an unnamed view is never typed itself
    assert "WS-DATE" not in reasons and "WS-ORIG" not in reasons


def test_without_a_used_set_every_redefines_view_blocks(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det.source import logical_lines

    lines = logical_lines(_write(tmp_path).read_text(encoding="utf-8").splitlines(), "RDF10822.cbl")
    records = L.parse(lines)
    for r in records:
        L.layout(r)
    rc = L.Item(1, "RETURN-CODE", "WORKING-STORAGE", pic="S9(4)", usage="BINARY")
    L.layout(rc)
    names = lambda kinds: {it.name for r in records for it in r.walk() if id(it) in kinds}  # noqa: E731
    old = names(P.liftable_with_reasons(records, set(), rc)[0])
    new = names(P.liftable_with_reasons(records, set(), rc, P.used_words(lines, records))[0])
    assert not old & {"WS-YYYY", "WS-MMDD", "WS-ORIG-1", "WS-ORIG-2"}
    assert {"WS-YYYY", "WS-MMDD", "WS-ORIG-1", "WS-ORIG-2"} <= new
    assert "WS-COUNT" in old and "WS-COUNT" in new


def test_unnamed_camelcase_fields_are_dropped(tmp_path: Path) -> None:
    res = _translate(tmp_path, typed=True, groups=True, style="structured")
    decls = re.findall(r"^    private final Field (\w+) = ", res.java, re.M)
    assert "wsNobody" not in decls and "wsNobodyN" not in decls  # nothing names them
    assert "wsCode" in decls and "wsCodeA" not in decls  # the alias stays bytes; the part is a typed field
    for name in decls:  # every Field kept is used beyond its declaration
        assert len(re.findall(rf"\b{name}\b", res.java)) > 1, name


ALIAS = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. ALIAS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOLD.
          05 WS-DATE             PIC X(8) VALUE "20261210".
          05 WS-DATE-R REDEFINES WS-DATE.
             10 WS-YYYY          PIC X(4).
             10 WS-MM            PIC X(2).
             10 WS-DD            PIC X(2).
       01 WS-STAMP.
          05 WS-ST-A             PIC X(3) VALUE "ABC".
          05 WS-ST-N             PIC 9(3) VALUE 123.
       01 WS-STAMP-X REDEFINES WS-STAMP PIC X(6).
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-YYYY "/" WS-MM "/" WS-DD
           MOVE "19991231" TO WS-DATE
           DISPLAY WS-YYYY "/" WS-MM "/" WS-DD
           MOVE "07" TO WS-MM
           DISPLAY WS-DATE
           IF WS-DATE = "19990731"
              DISPLAY "MATCH"
           END-IF
           MOVE "XYZ" TO WS-ST-A
           DISPLAY WS-STAMP-X
           MOVE "QRS999" TO WS-STAMP-X
           DISPLAY WS-ST-A " " WS-ST-N
           GOBACK.
"""

INIT = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. INIT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC.
          05 WS-NAME             PIC X(5) VALUE "ABCDE".
          05 WS-AMT              PIC S9(5)V99 COMP-3 VALUE 12.50.
          05 WS-QTY              PIC 9(3) VALUE 7.
       01 WS-OUT                 PIC -9(7).99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ADD 1.25 TO WS-AMT
           COMPUTE WS-OUT = WS-AMT + WS-QTY
           DISPLAY WS-NAME " " WS-OUT
           INITIALIZE WS-REC
           COMPUTE WS-OUT = WS-AMT + WS-QTY
           DISPLAY WS-NAME "|" WS-OUT
           IF WS-AMT = 0 AND WS-QTY = 0
              DISPLAY "ZEROED"
           END-IF
           ADD 3 TO WS-QTY
           MOVE "ZZ" TO WS-NAME
           ADD 2.5 TO WS-AMT
           INITIALIZE WS-REC REPLACING NUMERIC DATA BY 9
           COMPUTE WS-OUT = WS-AMT * 10 + WS-QTY
           DISPLAY WS-NAME "|" WS-OUT
           GOBACK.
"""


def _run(tmp_path: Path, name: str, src: str) -> tuple[str, str]:
    """The program's output translated by rule (P0) and under the typed profile: both must agree."""
    from tests.cobol_mainframe.test_det_programs import _java, _java_run

    if _java() is None:  # javac on PATH is not enough: the helper compiles with JDK_17 / JAVA_HOME (#10948)
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")

    (tmp_path / "p0").mkdir()
    (tmp_path / "typed").mkdir()
    p0 = _java_run(name, src, tmp_path / "p0")
    typed = _java_run(name, src, tmp_path / "typed", typed=True, groups=True, style="structured")
    return p0, typed


def test_a_plain_item_alias_of_a_redefines_group_is_synced(tmp_path: Path) -> None:
    """Both views named: the date parts are typed, the X(8) view is the group's bytes, synced around every use --
    a write through it reaches the parts, a part's write reaches it, a condition reads it packed."""
    p0, typed = _run(tmp_path, "ALIAS", ALIAS)
    assert typed == p0 == "2026/12/10\n1999/12/31\n19990731\nMATCH\nXYZ123\nQRS 999\n"
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "ALIAS", ALIAS), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    assert {"WS-YYYY", "WS-MM", "WS-DD", "WS-ST-A"} <= set(res.stats["lift_reasons"])
    assert "packed_wsDate()" in res.java  # the IF reads the alias through its group's pack


def test_typed_numbers_survive_an_initialize_of_their_group(tmp_path: Path) -> None:
    """INITIALIZE leaves every numeric item a number: the group's typed numbers are read back after it."""
    p0, typed = _run(tmp_path, "INIT", INIT)
    assert typed == p0 == "ABCDE  0000020.75\n     | 0000000.00\nZEROED\nZZ   | 0000099.00\n"
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "INIT", INIT), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    assert {"WS-AMT", "WS-QTY"} <= set(res.stats["lift_reasons"])
    assert re.search(r"wsAmt = Cobol\.num\(", res.java)


def _write_named(d: Path, name: str, src: str) -> Path:
    f = d / f"{name}.cbl"
    f.write_text(src, encoding="utf-8")
    return f


PAIR = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAIR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A.
          05 WS-ID               PIC 9(5) VALUE 120.
          05 WS-ID-X REDEFINES WS-ID PIC X(5).
          05 WS-NAME             PIC X(4) VALUE "ABCD".
          05 WS-NAME-N REDEFINES WS-NAME PIC 9(4).
       01 WS-B.
          05 WS-KEY              PIC X(3) VALUE "007".
          05 WS-KEY-N REDEFINES WS-KEY PIC 9(3).
          05 WS-SHORT            PIC X(4) VALUE "1234".
          05 WS-SHORT-N REDEFINES WS-SHORT PIC X(2).
       01 WS-OUT                 PIC -9(7).99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           ADD 5 TO WS-ID
           COMPUTE WS-OUT = WS-ID * 2
           DISPLAY WS-OUT
           IF WS-ID-X = "00125"
              DISPLAY "MATCH"
           END-IF
           MOVE "ZZ" TO WS-NAME
           DISPLAY WS-NAME "|" WS-KEY-N
           MOVE "42" TO WS-KEY
           DISPLAY WS-KEY "|" WS-SHORT
           GOBACK.
"""


def test_an_elementary_redefines_pair_types_the_redefined_item(tmp_path: Path) -> None:
    """`X(4)` and its `9(4)` view, both named: the String is typed, the number view its synced alias -- also when the
    String is the redefiner of a `9(5)`; a pair of different sizes stays bytes."""
    p0, typed = _run(tmp_path, "PAIR", PAIR)
    assert typed == p0
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "PAIR", PAIR), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    reasons = res.stats["lift_reasons"]
    assert "WS-ID" not in reasons and "WS-ID-X" in reasons  # a numeric target: its X view holds the value
    assert (
        "WS-NAME" in reasons and "WS-NAME-N" not in reasons
    )  # the redefined String is typed, its number view an alias
    assert "WS-KEY" in reasons and "WS-KEY-N" not in reasons
    assert "WS-SHORT-N" not in reasons  # a different size: not an alias pair


def test_a_number_written_through_its_alias_reaches_the_string(tmp_path: Path) -> None:
    """A write through the numeric view is unpacked into the typed String: the bytes read back the same."""
    src = PAIR.replace('           MOVE "42" TO WS-KEY\n', "           MOVE 42 TO WS-KEY-N\n")
    p0, typed = _run(tmp_path, "PAIR", src)
    assert typed == p0
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "PAIR", src), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    assert "WS-KEY" in res.stats["lift_reasons"]


def test_the_pair_alias_needs_a_used_set(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det.source import logical_lines

    f = _write_named(tmp_path, "PAIR", PAIR)
    lines = logical_lines(f.read_text(encoding="utf-8").splitlines(), "PAIR.cbl")
    records = L.parse(lines)
    for r in records:
        L.layout(r)
    rc = L.Item(1, "RETURN-CODE", "WORKING-STORAGE", pic="S9(4)", usage="BINARY")
    L.layout(rc)
    kinds = P.liftable_with_reasons(records, set(), rc)[0]
    assert not {it.name for r in records for it in r.walk() if id(it) in kinds} & {"WS-KEY", "WS-NAME", "WS-KEY-N"}


COND = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. COND.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A.
          05 WS-MON              PIC X(2) VALUE "00".
          05 WS-MON-N REDEFINES WS-MON PIC 9(2).
             88 MON-OK           VALUE 1 THRU 12.
       01 WS-GRP.
          88 GRP-BLANK           VALUE SPACES.
          88 GRP-ABC             VALUE "ABCDEF".
          05 WS-G1               PIC X(3) VALUE "ABC".
          05 WS-G2               PIC X(3) VALUE "DEF".
       01 WS-I                   PIC 9 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-MON WS-G1 WS-G2
           MOVE "07" TO WS-MON
           IF MON-OK DISPLAY "OK" END-IF
           MOVE "13" TO WS-MON
           IF NOT MON-OK DISPLAY "BAD" END-IF
           SET MON-OK TO TRUE
           DISPLAY WS-MON
           IF GRP-ABC DISPLAY "ABC" END-IF
           MOVE "XXX" TO WS-G1
           EVALUATE TRUE
              WHEN GRP-ABC DISPLAY "STALE"
              WHEN OTHER DISPLAY "NOT ABC"
           END-EVALUATE
           PERFORM UNTIL GRP-BLANK
              ADD 1 TO WS-I
              DISPLAY "LOOP " WS-I
              IF WS-I = 2
                 MOVE SPACES TO WS-G1
                 MOVE SPACES TO WS-G2
              END-IF
           END-PERFORM
           SET GRP-ABC TO TRUE
           DISPLAY WS-G1 "|" WS-G2
           IF GRP-ABC DISPLAY "AGAIN" END-IF
           GOBACK.
"""


def test_an_88_reads_and_sets_the_synced_bytes(tmp_path: Path) -> None:
    """An 88 on a synced group or on an alias of a typed String: its test packs first, SET TO TRUE unpacks."""
    p0, typed = _run(tmp_path, "COND", COND)
    assert typed == p0
    assert "OK\nBAD\n01\nABC\nNOT ABC\nLOOP 1\nLOOP 2\nABC|DEF\nAGAIN\n" in typed
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "COND", COND), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    assert {"WS-MON", "WS-G1", "WS-G2"} <= set(res.stats["lift_reasons"])


VIEWS = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. VIEWS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-A.
          05 WS-AMT-X            PIC X(6) VALUE "00012{".
          05 WS-AMT-N REDEFINES WS-AMT-X PIC S9(4)V99.
       01 WS-B.
          05 WS-KEY              PIC 9(5) VALUE 42.
          05 WS-KEY-X REDEFINES WS-KEY PIC X(5).
       01 WS-C.
          05 WS-SEQ              PIC 9(3) VALUE 7.
          05 WS-SEQ-X REDEFINES WS-SEQ PIC X(3).
          05 WS-SEQ-T REDEFINES WS-SEQ PIC 9V99.
       01 WS-OUT                 PIC -9(7).99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY WS-AMT-X "|" WS-KEY-X "|" WS-SEQ-X
           MOVE -12.34 TO WS-AMT-N
           DISPLAY WS-AMT-X
           ADD 20 TO WS-AMT-N
           MOVE WS-AMT-N TO WS-OUT
           DISPLAY WS-OUT "|" WS-AMT-X
           MOVE "AB CD " TO WS-AMT-X
           DISPLAY WS-AMT-X
           ADD 1 TO WS-KEY
           DISPLAY WS-KEY-X
           MOVE "00099" TO WS-KEY-X
           ADD 1 TO WS-KEY
           DISPLAY WS-KEY "|" WS-KEY-X
           INITIALIZE WS-B
           DISPLAY WS-KEY-X
           MOVE "12345ZZZ" TO WS-B
           DISPLAY WS-KEY-X
           MOVE 1.5 TO WS-SEQ-T
           DISPLAY WS-SEQ-X
           MOVE 8 TO WS-SEQ
           DISPLAY WS-SEQ-X
           MOVE "000000" TO WS-AMT-X
           MOVE WS-AMT-N TO WS-OUT
           DISPLAY WS-AMT-X
           GOBACK.
"""


def test_numeric_targets_keep_one_string_and_a_signed_view_stays_bytes(tmp_path: Path) -> None:
    """A number with an X view: the X item holds the value, every write through the other view reaches it, byte for
    byte; a second view of the same number is one more alias. A signed view keeps its pair in bytes: reading it rewrites
    the sign byte (the last MOVE: "000000" reads back as "00000{"), which a typed String would miss."""
    p0, typed = _run(tmp_path, "VIEWS", VIEWS)
    assert typed == p0
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "VIEWS", VIEWS), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-KEY-X", "WS-SEQ-X"} <= reasons
    assert not reasons & {"WS-AMT-X", "WS-AMT-N", "WS-KEY", "WS-SEQ", "WS-SEQ-T"}


def _program(data: str, procedure: str) -> str:
    head = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. SGN.\n       DATA DIVISION.\n"
    return f"{head}       WORKING-STORAGE SECTION.\n{data}       PROCEDURE DIVISION.\n       MAIN-PARA.\n{procedure}           GOBACK.\n"


# "20261210" read as a signed number has its sign byte rewritten ("2026121{"), which its parts must show
PARTS = """             10 WS-YYYY          PIC X(4) VALUE "2026".
             10 WS-MMDD          PIC X(4) VALUE "1210".
"""
INNER = f"""       01 WS-HOLD.
          05 WS-GRP.
{PARTS}          05 WS-NUM REDEFINES WS-GRP PIC S9(8).
       01 WS-TOT                 PIC S9(9) VALUE 0.
"""
SHOW = """           DISPLAY WS-YYYY "/" WS-MMDD
"""
SIGNED_ALIASES = {
    "inner": _program(
        INNER,
        f"           ADD WS-NUM TO WS-TOT\n{SHOW}           MOVE WS-NUM TO WS-TOT\n{SHOW}           DISPLAY WS-TOT\n",
    ),
    "nested": _program(
        f"""       01 WS-HOLD.
          05 WS-GRP.
           07 WS-SUB.
{PARTS}          05 WS-NUM REDEFINES WS-GRP PIC S9(8).
       01 WS-TOT                 PIC S9(9) VALUE 0.
""",
        f"           ADD WS-NUM TO WS-TOT\n{SHOW}",
    ),
    "record": _program(
        """       01 WS-GRP.
          05 WS-YYYY             PIC X(4) VALUE "2026".
          05 WS-MMDD             PIC X(4) VALUE "1210".
       01 WS-NUM REDEFINES WS-GRP PIC S9(8).
       01 WS-TOT                 PIC S9(9) VALUE 0.
""",
        f"           ADD WS-NUM TO WS-TOT\n{SHOW}",
    ),
    "signed-target": _program(
        """       01 WS-NUM                 PIC S9(8).
       01 WS-GRP REDEFINES WS-NUM.
          05 WS-YYYY             PIC X(4).
          05 WS-MMDD             PIC X(4).
       01 WS-TOT                 PIC S9(9) VALUE 0.
""",
        f'           MOVE "20261210" TO WS-GRP\n           ADD WS-NUM TO WS-TOT\n{SHOW}',
    ),
    "leading-separate": _program(
        """       01 WS-HOLD.
          05 WS-GRP.
             10 WS-YYYY          PIC X VALUE "0".
             10 WS-MMDD          PIC X(4) VALUE "1210".
          05 WS-NUM REDEFINES WS-GRP
                                 PIC S9(4) SIGN LEADING SEPARATE.
""",
        f'           IF WS-NUM > 0 DISPLAY "POS" END-IF\n{SHOW}',
    ),
    "scaled-condition": _program(
        f"""       01 WS-HOLD.
          05 WS-GRP.
{PARTS}          05 WS-NUM REDEFINES WS-GRP PIC S9(6)V99.
""",
        f'           IF WS-NUM > 0 DISPLAY "POS" END-IF\n{SHOW}',
    ),
}


@pytest.mark.parametrize("shape", list(SIGNED_ALIASES))
def test_a_signed_alias_keeps_the_bytes_it_covers(tmp_path: Path, shape: str) -> None:
    """Reading a signed view rewrites its sign byte: the items over its bytes stay bytes, so they show the rewrite."""
    src = SIGNED_ALIASES[shape]
    p0, typed = _run(tmp_path, "SGN", src)
    assert typed == p0
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "SGN", src), [], STUB, "com.example", project=tmp_path / "t",
                      typed=True, groups=True, style="structured")  # fmt: skip
    assert not set(res.stats.get("lift_reasons", {})) & {"WS-YYYY", "WS-MMDD", "WS-NUM"}


SIGNED_CONTROLS = _program(
    """       01 WS-A.
          05 WS-GRP-U.
             10 WS-U1            PIC X(4) VALUE "2026".
             10 WS-U2            PIC X(4) VALUE "1210".
          05 WS-NUM-U REDEFINES WS-GRP-U PIC 9(8).
       01 WS-B.
          05 WS-GRP-N.
             10 WS-N1            PIC X(4) VALUE "2026".
             10 WS-N2            PIC X(4) VALUE "1210".
          05 WS-NOBODY REDEFINES WS-GRP-N PIC S9(8).
       01 WS-GRP-S.
          05 WS-S1               PIC X(4) VALUE "2026".
          05 WS-S2               PIC X(4) VALUE "1210".
       01 WS-SHORT REDEFINES WS-GRP-S PIC S9(4).
       01 WS-TOT                 PIC S9(9) VALUE 0.
""",
    """           ADD WS-NUM-U TO WS-TOT
           DISPLAY WS-U1 "/" WS-U2
           DISPLAY WS-N1 "/" WS-N2
           ADD WS-SHORT TO WS-TOT
           DISPLAY WS-S1 "/" WS-S2 " " WS-TOT
""",
)


def test_bytes_no_signed_read_reaches_stay_typed(tmp_path: Path) -> None:
    """An unsigned alias, a signed view no word names, and the parts past a shorter signed view are typed as before."""
    p0, typed = _run(tmp_path, "SGN", SIGNED_CONTROLS)
    assert typed == p0
    (tmp_path / "t").mkdir()
    res = P.translate(_write_named(tmp_path / "t", "SGN", SIGNED_CONTROLS), [], STUB, "com.example",
                      project=tmp_path / "t", typed=True, groups=True, style="structured")  # fmt: skip
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-U1", "WS-U2", "WS-N1", "WS-N2", "WS-S2"} <= reasons
    assert "WS-S1" not in reasons


PAIRS_01 = _program(
    """       01 WS-SEED               PIC X(8) VALUE "12345678".
       01 WS-SEED-N REDEFINES WS-SEED PIC 9(8).
       01 WS-NUM                PIC 9(4) VALUE 1234.
       01 WS-TXT REDEFINES WS-NUM PIC X(4).
          88 WS-TXT-NINES       VALUE "9999".
       01 WS-TOT                 PIC S9(9) VALUE 0.
""",
    """           ADD WS-SEED-N TO WS-TOT
           MOVE 87654321 TO WS-SEED-N
           DISPLAY WS-SEED " " WS-TOT
           MOVE "00000042" TO WS-SEED
           ADD 1 TO WS-SEED-N
           DISPLAY WS-SEED
           DISPLAY WS-TXT
           MOVE 9999 TO WS-NUM
           IF WS-TXT-NINES DISPLAY "NINES" END-IF
           MOVE "0007" TO WS-TXT
           ADD WS-NUM TO WS-TOT
           DISPLAY WS-TOT
""",
)


def _lifted(tmp_path: Path, name: str, src: str) -> set[str]:
    (tmp_path / "t").mkdir(exist_ok=True)
    res = P.translate(_write_named(tmp_path / "t", name, src), [], STUB, "com.example",
                      project=tmp_path / "t", typed=True, groups=True, style="structured")  # fmt: skip
    return set(res.stats.get("lift_reasons", {}))


def test_a_plain_01_pair_types_its_x_view(tmp_path: Path) -> None:
    """The X view is typed whichever side of the REDEFINES it is on; the number stays an alias of its bytes (#10822)."""
    assert _lifted(tmp_path, "PAIR01", PAIRS_01) & {"WS-SEED", "WS-SEED-N", "WS-NUM", "WS-TXT"} == {
        "WS-SEED",
        "WS-TXT",
    }


@pytest.mark.parametrize(
    "redefiner",
    [
        "01 WS-B REDEFINES WS-A PIC S9(8).",  # signed: a read rewrites the sign byte
        "01 WS-B REDEFINES WS-A PIC 9(6).",  # another size
        "01 WS-B REDEFINES WS-A.\n          05 WS-B1 PIC 9(8).",  # a group view
    ],
)
def test_other_01_families_stay_bytes(tmp_path: Path, redefiner: str) -> None:
    name = "WS-B1" if "WS-B1" in redefiner else "WS-B"
    src = _program(
        f"""       01 WS-A PIC X(8) VALUE "12345678".
       {redefiner}
""",
        f"""           DISPLAY WS-A
           DISPLAY {name}
""",
    )
    assert "WS-A" not in _lifted(tmp_path, "NOPAIR", src)


def test_two_number_views_with_no_x_view_stay_bytes(tmp_path: Path) -> None:
    src = _program(
        """       01 WS-A PIC 9(4) VALUE 12.
       01 WS-B REDEFINES WS-A PIC 9(2)V99.
""",
        """           DISPLAY WS-A
           DISPLAY WS-B
""",
    )
    assert not _lifted(tmp_path, "NUMS", src) & {"WS-A", "WS-B"}


def test_a_plain_01_pair_runs_as_the_bytes_do(tmp_path: Path) -> None:
    p0, typed = _run(tmp_path, "PAIR01", PAIRS_01)
    assert typed == p0
    assert "87654321 01234567H\n00000043\n1234\nNINES\n01234568E\n" in p0
