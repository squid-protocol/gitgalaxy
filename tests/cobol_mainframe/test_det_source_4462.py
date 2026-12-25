"""#4462: what the det translator reads before it parses -- the code page the estate declares (estate-crucible
`key/manifest.json` `code_pages`, which the engine reads through `--source-encoding`), free-format source, and the
text it refuses by name instead of crashing (national / DBCS text; a national letter in a name is read since #4664), and DECIMAL-POINT IS
COMMA (read; a literal written with a decimal point under it refused by name)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gitgalaxy.core.ebcdic_codecs import register  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import source as SRC  # noqa: E402

register()  # cp277 and the other national EBCDIC pages


def _fixed(*body: str) -> str:
    return "".join(f"       {b}\n" for b in body)


HEAD = ("IDENTIFICATION DIVISION.", "PROGRAM-ID. PROG.", "DATA DIVISION.", "WORKING-STORAGE SECTION.")


def _lines(*body: str) -> list:
    return [SRC.Line(t, "/x/PROG.cbl", n) for n, t in enumerate((*HEAD, *body), 1)]


def _ebcdic_estate(tmp_path, codec="cp277"):
    """cbl/PROG.cbl and cpy/KUNDEÅ.cpy in raw EBCDIC (NEL line ends), as estate-crucible NORD ships them."""
    root = tmp_path / "estate"
    (root / "cbl").mkdir(parents=True)
    (root / "cpy").mkdir()
    prog = root / "cbl" / "PROG.cbl"
    text = _fixed(*HEAD, "01  KUNDE-DATA.", "COPY 'KUNDEÅ'.", "01  NAVN PIC X(4) VALUE 'ÆØÅ'.",
                  "PROCEDURE DIVISION.", "    MOVE 'Å' TO NAVN", "    GOBACK.")  # fmt: skip
    prog.write_bytes(text.replace("\n", "\x85").encode(codec))
    (root / "cpy" / "KUNDEÅ.cpy").write_bytes(_fixed("05  KUNDE-NR PIC X(8).").replace("\n", "\x85").encode(codec))
    deps = {"cbl/PROG.cbl": ["cpy/KUNDEÅ.cpy"], "cpy/KUNDEÅ.cpy": []}
    pages = {"cbl/PROG.cbl": codec, "cpy/KUNDEÅ.cpy": codec}
    return prog, root, deps, pages


def test_the_declared_code_page_decodes_the_program_and_its_members(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    prog, root, deps, pages = _ebcdic_estate(tmp_path)
    eng = SRC.EngineCopies.of(prog, root, deps, pages=pages)
    lines = SRC.program_lines(prog, [], eng)
    assert any(ln.text.strip() == "05  KUNDE-NR PIC X(8)." for ln in lines)  # COPY 'KUNDEÅ' found and decoded
    recs = {it.name: it for r in L.parse(lines) for it in r.walk()}
    assert recs["KUNDE-NR"].size == 8 and recs["NAVN"].values == [("lit", "ÆØÅ")]
    move = ST.parse(lines).paragraphs[0].body[0]
    assert move.kind == "MOVE" and move.data["from"].value == "Å"
    # #11988: undeclared raw EBCDIC is refused by name instead of misread as cp1252 / missing copybook
    unaided = SRC.EngineCopies.of(prog, root, deps)
    with pytest.raises(SRC.UndeclaredEbcdicRefused):
        SRC.program_lines(prog, [], unaided)


def test_engine_copies_carry_the_pages_from_the_ir_and_the_port_ticket(tmp_path):
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import GalaxyIR

    files = {"cbl/P.cbl": NS(copy_deps=["cpy/A.cpy"], copy_dep_libraries={}),
             "cpy/A.cpy": NS(copy_deps=[], copy_dep_libraries={}),
             "cbl/Q.cbl": NS(copy_deps=[], copy_dep_libraries={})}  # fmt: skip
    pages = {"cbl/P.cbl": "cp273", "cpy/A.cpy": "cp273", "cbl/Q.cbl": "cp037"}
    ir = NS(files=files, copy_member_gaps=None, copy_member_collisions=None, source_page=pages.get)
    ir.copy_resolution = lambda p: GalaxyIR.copy_resolution(ir, p)
    assert GalaxyIR.copy_pages(ir, "cbl/P.cbl") == {"cbl/P.cbl": "cp273", "cpy/A.cpy": "cp273"}
    ir.copy_pages = lambda p: GalaxyIR.copy_pages(ir, p)
    eng = SRC.engine_copies_from_ir(ir, "cbl/P.cbl", tmp_path)
    assert eng.page(tmp_path / "cpy/A.cpy") == "cp273" and eng.page(tmp_path / "cbl/Q.cbl") is None

    prog, root, deps, pages = _ebcdic_estate(tmp_path)
    jobs = tmp_path / "project" / "ai_agent_jobs"
    jobs.mkdir(parents=True)
    ticket = {"source": {"program": {"file": "cbl/PROG.cbl"}, "copybooks": []},
              "facts": {"program": {"copy_edges": {"cbl/PROG.cbl": {"cpy/KUNDEÅ.cpy": []}, "cpy/KUNDEÅ.cpy": {}},
                                    "copy_pages": pages}}}  # fmt: skip
    (jobs / "PROG_port_ticket.json").write_text(json.dumps(ticket), encoding="utf-8")
    eng = SRC.engine_copies_from_ticket(tmp_path / "project", prog)
    assert eng.page(prog) == "cp277"
    assert any("KUNDE-NR" in ln.text for ln in SRC.program_lines(prog, [], eng))


@pytest.mark.parametrize(
    "body, why",
    [
        # estate-crucible KYUYJP (UTF-8): a Kanji name -- it raised UnicodeEncodeError from layout.parse / stmt.parse
        (("01  社員コード PIC X(6).", "PROCEDURE DIVISION.", "    MOVE '000001' TO 社員コード", "    GOBACK."),
         r"PROG\.cbl:5: national / DBCS text \('社', U\+793E\) is not modelled"),
        # a national literal (#4272; an alphanumeric one is a statement hole: test_det_translate, #4272)
        (("01  F02 PIC X.", "PROCEDURE DIVISION.", "    MOVE N'漢字' TO F02", "    GOBACK."),
         r"PROG\.cbl:7: national / DBCS text"),
        (("01　F02 PIC X.", "PROCEDURE DIVISION.", "    GOBACK."), r"U\+3000"),  # an ideographic space
        # under DECIMAL-POINT IS COMMA, `1.5` is no number the compiler reads (`1,5` is: test_decimal_point_is_comma_*)
        (("01  B PIC 9(7)V99 VALUE 1000,00.", "PROCEDURE DIVISION.", "    MOVE 1.5 TO B", "    GOBACK."), None),
    ],
)  # fmt: skip
def test_text_the_translator_cannot_read_is_refused_by_name(body, why):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines(*body)
    if why is None:  # DECIMAL-POINT IS COMMA
        lines = _lines("01  B PIC X.")[:2] + [SRC.Line(t, "/x/PROG.cbl", 0) for t in (
            "ENVIRONMENT DIVISION.", "CONFIGURATION SECTION.", "SPECIAL-NAMES.", "    DECIMAL-POINT IS COMMA.")] + \
            _lines(*body)[2:]  # fmt: skip
        why = r"PROG\.cbl:7: the literal 1\.5 has a decimal point under DECIMAL-POINT IS COMMA: not modelled"
    with pytest.raises(L.LayoutError, match=why):
        L.parse(lines)
    with pytest.raises(E.ExprError, match=why):
        ST.parse(lines)


def test_a_single_byte_national_letter_in_a_name_is_read_under_its_own_name():
    """#4664 (was refused since #4462): ZINSBER read in cp273 names GEBÜHR / BETRÄGE. The grammar reads ASCII words
    only, so it is handed a same-length copy (each such byte an `a`); names and literals are cut from the source."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines("01  BETRÄGE PIC X(4).", "01  BETRAGE PIC X(4).", "PROCEDURE DIVISION.", "    MOVE 'GEBÜ' TO BETRÄGE",
                   "    GOBACK.")  # fmt: skip
    assert [r.name for r in L.parse(lines)] == ["BETRÄGE", "BETRAGE"]  # two names, not one
    assert "'GEBÜ'" in repr(ST.parse(lines)) and "BETRÄGE" in repr(ST.parse(lines))


@pytest.mark.parametrize(
    "name", ["ÄND", "ÄLL", "ÖR", "ÄS", "ÄT", "ÜSING", "ÄÖ", "Ä", "NOT-Ä", "ÄGE-OF", "GEBÜHR", "BETRÄGE-Ü"]
)
def test_a_national_name_is_read_even_when_its_ascii_look_alike_is_a_reserved_word(name):
    """#4664 (the whole class of single-byte national names): `ÄLL` handed to the grammar as `aLL` is the keyword ALL, and
    `ÄND` the operator AND; the stand-in is a digit (a word starting with one is a COBOL word), so every name is read as
    a name, in the layout, in MOVE / IF, and in the paragraph name."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines(f"01  {name} PIC X(4).", "01  Z PIC X(4).", "PROCEDURE DIVISION.", f"    MOVE 'A' TO {name}",
                   f"    MOVE {name} TO Z", f"    IF {name} = Z PERFORM {name}-P END-IF", "    GOBACK.", f"{name}-P.", "    EXIT.")  # fmt: skip
    assert [i.name for r in L.parse(lines) for i in r.walk()] == [name, "Z"]
    proc = ST.parse(lines)
    kinds = [s.kind for pg in proc.paragraphs for s in pg.body]
    assert kinds == ["MOVE", "MOVE", "IF", "GOBACK", "EXIT"] and "HOLE" not in kinds
    assert [pg.name for pg in proc.paragraphs] == ["(MAIN)", f"{name}-P"]
    assert repr(proc.paragraphs[0].body[0].data["to"][0].name) == repr(name)


def test_ascii_for_grammar_keeps_every_column_and_every_ascii_byte():
    src = "01  BETRÄGE PIC X(4) VALUE 'GEBÜ'. 05 ÄÖ-X. *> ÄÖ\n".encode("latin-1")
    out = SRC.ascii_for_grammar(src)
    assert len(out) == len(src) and out.isascii()
    assert out.decode().startswith("01  BETR9GE PIC X(4) VALUE 'GEB9'. 05 99-X.")
    assert (
        SRC.ascii_for_grammar("MOVE Ä TO ÄÖ".encode("latin-1")) == b"MOVE a TO aa"
    )  # nothing to keep a keyword out of


@pytest.mark.parametrize(
    ("body", "why"),
    [
        # national / DBCS DATA with plain ASCII text (no wide character to catch it): each was laid out as one byte a
        # character, alphanumeric (a PIC N item is two bytes a character) -- a mistranslation, now refused by name
        (("01  F PIC N(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:5: the PICTURE N\(4\) \(a national / DBCS item\)"),
        (("01  F PIC G(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"the PICTURE G\(4\)"),
        (("01  F PIC IS NN.", "PROCEDURE DIVISION.", "    GOBACK."), r"the PICTURE NN"),
        (("01  F PIC X(4) USAGE NATIONAL.", "PROCEDURE DIVISION.", "    GOBACK."), r"USAGE NATIONAL"),
        (("01  F PIC X(4) USAGE IS DISPLAY-1.", "PROCEDURE DIVISION.", "    GOBACK."), r"USAGE DISPLAY-1"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE N'ABC' TO F", "    GOBACK."), r"PROG\.cbl:7: the N literal"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE NX'0041' TO F", "    GOBACK."), r"the NX literal"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE G\"AB\" TO F", "    GOBACK."), r"the G literal"),
        (("01  F PIC X(4) VALUE G'AB'.", "PROCEDURE DIVISION.", "    GOBACK."), r"the G literal"),
        (("01  F PIC N(3) VALUE N'ABC'.", "PROCEDURE DIVISION.", "    GOBACK."), r"the PICTURE N\(3\)"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE N'Ä' TO F", "    GOBACK."), r"the N literal"),  # national letter inside
        # shift-out / shift-in delimited DBCS (EBCDIC source), with or without the Kanji decoded
        (("01  A\x0eBC\x0f PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:5: shift-out / shift-in \(U\+000E\)"),
        (("01  F PIC X(4) VALUE 'x\x0eBC\x0f'.", "PROCEDURE DIVISION.", "    GOBACK."), r"shift-out / shift-in"),
        (("01  \x0e顧客\x0f PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"U\+9867"),  # Kanji decoded: the wide check names it
        # mixed: a single-byte national name, then a Kanji name -- the Kanji line is the one named
        (("01  BETRÄGE PIC X(4).", "01  顧客 PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: national / DBCS text"),
        (("01  BETRÄGE PIC X(4).", "01  F PIC N(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: the PICTURE N"),
        # #4272: split-line PIC N/G/U, UTF-8 data, GROUP-USAGE NATIONAL, and DBCS / KANJI class conditions
        (("01  F PIC", "    N(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: the PICTURE N\(4\) \(a national / DBCS item\)"),
        (("01  F PIC IS", "    N(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: the PICTURE N\(4\)"),
        (("01  F PIC", "    IS N(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: the PICTURE N\(4\)"),
        (("01  F PIC", "    G(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:6: the PICTURE G\(4\)"),
        (("01  F PIC U(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:5: the PICTURE U\(4\) \(a UTF-8 / national item\)"),
        (("01  F PIC X(4) USAGE UTF-8.", "PROCEDURE DIVISION.", "    GOBACK."), r"PROG\.cbl:5: USAGE UTF-8"),
        (("01  G GROUP-USAGE IS NATIONAL.", "    05 F PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK."), r"USAGE NATIONAL"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    IF F IS DBCS DISPLAY 'Y' END-IF", "    GOBACK."), r"the DBCS class condition"),
        (("01  F PIC X(4).", "PROCEDURE DIVISION.", "    IF F IS NOT KANJI DISPLAY 'Y' END-IF", "    GOBACK."), r"the KANJI class condition"),
    ],
)  # fmt: skip
def test_national_and_dbcs_data_is_refused_by_name_not_laid_out_as_single_byte_text(body, why):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines(*body)
    with pytest.raises(L.LayoutError, match=why):
        L.parse(lines)
    with pytest.raises(E.ExprError, match=why):
        ST.parse(lines)


@pytest.mark.parametrize(
    "body",
    [
        ("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE 'Ä' TO F", "    GOBACK."),  # a single-byte letter in a literal
        ("01  F PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK. *> 顧客 N'x' PIC N(4) NATIONAL"),  # in a comment: no parser reads it
        ("01  NATIONAL-ID PIC X(4).", "01  G-U PIC X.", "01  DISPLAY-1X PIC X.", "PROCEDURE DIVISION.", "    MOVE 'N' TO G-U",
         "    GOBACK."),  # names that merely contain the words; a literal's content is no keyword
        ("01  F PIC", "    X(4).", "PROCEDURE DIVISION.", "    GOBACK."),  # split-line plain PIC X is still read
        ("01  DBCS-FLAG PIC X.", "01  UTF-8-NAME PIC X(4).", "PROCEDURE DIVISION.", "    MOVE 'UTF-8' TO UTF-8-NAME",
         "    GOBACK."),  # names containing DBCS / UTF-8 or a literal holding UTF-8
    ],
)  # fmt: skip
def test_text_that_only_looks_like_national_data_is_still_read(body):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    assert SRC.unmodelled(_lines(*body)) is None
    L.parse(_lines(*body))
    ST.parse(_lines(*body))


def test_layout_refuses_pic_n_as_defense_in_depth(monkeypatch):
    """#4272: even if source.refusal is bypassed, layout._item never lays out PIC N as 1-byte ALPHANUMERIC-EDITED."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    monkeypatch.setattr(L, "refusal", lambda _lines: None)
    with pytest.raises(L.LayoutError, match=r"the PICTURE N\(4\) \(a national / DBCS item\) is not modelled"):
        L.parse(_lines("01  F PIC N(4).", "PROCEDURE DIVISION.", "    GOBACK."))


def test_a_kanji_alphanumeric_literal_in_the_procedure_division_is_not_refused_whole_but_a_name_or_value_is():
    """#4272, kept (the statement hole itself: test_det_translate, gen.WIDE_WHY): a Kanji alphanumeric literal in a
    PROCEDURE DIVISION statement leaves the program readable; the same Kanji in a name or a VALUE refuses it."""
    ok = _lines("01  F PIC X(4).", "PROCEDURE DIVISION.", "    MOVE '漢字' TO F", "    GOBACK.")
    assert SRC.unmodelled(ok) is None
    for body in (("01  F PIC X(4) VALUE '漢字'.", "PROCEDURE DIVISION.", "    GOBACK."),
                 ("01  顧客 PIC X(4).", "PROCEDURE DIVISION.", "    GOBACK.")):  # fmt: skip
        assert "national / DBCS text" in SRC.unmodelled(_lines(*body))


def _dpc(*body: str) -> list:
    """A program under SPECIAL-NAMES DECIMAL-POINT IS COMMA (estate-crucible DEUT ZINSBER's clause)."""
    head = (
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID. PROG.",
        "ENVIRONMENT DIVISION.",
        "CONFIGURATION SECTION.",
        "SPECIAL-NAMES.",
        "    DECIMAL-POINT IS COMMA.",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
    )
    return [SRC.Line(t, "/x/PROG.cbl", n) for n, t in enumerate((*head, *body), 1)]


def test_decimal_point_is_comma_hands_the_grammar_each_literal_with_a_point():
    """#4462: a comma between digits is a numeric literal's decimal point (a column for a column); a separator comma
    (followed by a space), a PICTURE, a literal's text and a name keep theirs. Without the clause nothing changes."""
    body = ("01  B PIC 9(7)V99 VALUE 1000,00.", "01  E PIC ZZZ.ZZ9,99.", "01  F PIC 99,99 VALUE '1,5'.",
            "01  T.", "    05 W PIC 9V9 OCCURS 3.", "PROCEDURE DIVISION.", "    MOVE 0,5 TO W (2)",
            "    COMPUTE B = -12,5 * B, 3", "    CALL 'X' USING A-1,5 B", "    GOBACK.")  # fmt: skip
    got = [ln.text for ln in SRC.comma_literals(_dpc(*body))][8:]
    assert got == ["01  B PIC 9(7)V99 VALUE 1000.00.", "01  E PIC ZZZ.ZZ9,99.", "01  F PIC 99,99 VALUE '1,5'.",
                   "01  T.", "    05 W PIC 9V9 OCCURS 3.", "PROCEDURE DIVISION.", "    MOVE 0.5 TO W (2)",
                   "    COMPUTE B = -12.5 * B, 3", "    CALL 'X' USING A-1,5 B", "    GOBACK."]  # fmt: skip
    assert all(
        len(a.text) == len(b.text) for a, b in zip(SRC.comma_literals(_dpc(*body)), _dpc(*body), strict=False)
    )  # reason: length may differ
    plain = _lines(*body)
    assert SRC.comma_literals(plain) is plain and not SRC.decimal_comma(plain)


def test_decimal_point_is_comma_is_read_by_layout_and_statements():
    """#4462 (estate-crucible ZINSBER, its names in ASCII): VALUE 1000,00 is 1000.00 and `MOVE 0,5` moves 0.5; an
    edited PICTURE's `,` is its decimal point (scale), its `.` an insertion character."""
    pytest.importorskip("tree_sitter_language_pack")
    from decimal import Decimal

    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _dpc("01  BETRAG PIC 9(7)V99 VALUE 1000,00.", "01  ERGEBNIS PIC ZZZ.ZZ9,99.", "01  T.",
                 "    05 W PIC 9V9 OCCURS 3.", "PROCEDURE DIVISION.", "    MOVE 0,5 TO W (2)", "    GOBACK.")  # fmt: skip
    recs = {r.name: r for r in L.parse(lines)}
    assert recs["BETRAG"].values == [("num", Decimal("1000.00"))] and L.image(recs["BETRAG"]) == b"000100000"
    e = recs["ERGEBNIS"]
    assert (e.category, e.size, e.scale, e.decimal_comma) == ("NUMERIC-EDITED", 10, 2, True)
    move = ST.parse(lines).paragraphs[0].body[0]
    assert move.kind == "MOVE" and "0.5" in str(move.data), move.data


def test_national_text_in_a_comment_or_a_latin1_literal_is_read():
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    raw = _fixed(*HEAD, "01  B PIC X(4) VALUE 'ÆØÅ'.", "PROCEDURE DIVISION.", "    GOBACK.").splitlines()
    raw.insert(1, "      * KYUYO01 - 給与計算 (CP930)")
    raw.insert(3, "       AUTHOR. 山田 / JØRGEN.")  # (free text no parser reads)
    lines = SRC.logical_lines(raw, "/x/PROG.cbl")
    assert SRC.unmodelled(lines) is None
    assert [it.values for r in L.parse(lines) for it in r.walk()] == [[("lit", "ÆØÅ")]]


def test_free_format_source_is_read():
    """estate-crucible MODRATE / PCEDFREE: `>>SOURCE FORMAT FREE`, code from column 1, `*>` comments."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    raw = [
        "       >>SOURCE FORMAT FREE",
        "IDENTIFICATION DIVISION.",
        "PROGRAM-ID.    MODRATE.",
        "*> ------------------------------------------------------------",
        "DATA DIVISION.",
        "WORKING-STORAGE SECTION.",
        "    01  WS-FOUND               PIC X VALUE 'N'.  *> found yet",
        "    01  WS-MSG PIC X(20) VALUE 'a *> b'.                                     *> past column 72",
        "PROCEDURE DIVISION.",
        "MAIN-PARA.",
        "    MOVE 'Y' TO WS-FOUND",
        "    GOBACK.",
        ">>SOURCE FORMAT IS FIXED",
        "       LAST-PARA.",
        "      * a fixed-format comment again",
        "           GOBACK.",
    ]  # fmt: skip
    lines = SRC.logical_lines(raw, "/x/MODRATE.cbl")
    assert [ln.line for ln in lines] == [2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16]
    assert lines[4].text == "    01  WS-FOUND               PIC X VALUE 'N'."
    items = {it.name: it for r in L.parse(lines) for it in r.walk()}
    assert items["WS-MSG"].values == [("lit", "a *> b")]  # (a `*>` inside a literal is no comment)
    proc = ST.parse(lines)
    assert [p.name for p in proc.paragraphs] == ["MAIN-PARA", "LAST-PARA"]
    assert [s.line for s in proc.paragraphs[0].body] == [11, 12]


# ---- #4462 slice 2 -------------------------------------------------------------------------------------------------
def _rows(*rows: str) -> list[str]:
    """Fixed-format rows: `-` first is a continuation row (indicator column 7), else code from column 8."""
    return [("      " + r) if r.startswith("-") else ("       " + r) for r in rows]


def _hex_continued(lead: str, q: str, digits: str, tail: str) -> list[str]:
    """`lead` X<q>digits... run to column 72, continued on the next row (its quote in column 12) up to `tail`."""
    first = f"{lead}X{q}"
    room = 65 - len(first)
    return [first + digits[:room], f"-    {q}{digits[room:]}{q}{tail}"]


@pytest.mark.parametrize("q", ["'", '"'])
def test_a_continued_hex_literal_parses_in_either_quote_style(q):
    """X'...' continued onto a second row: the grammar continues no hex literal (both quote styles were refused,
    the VALUE and the MOVE); it is handed an alphanumeric stand-in and the readers get X'...' back."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    digits = "C1C2C3C4F0F1F2F3" * 5  # 40 bytes
    raw = _rows(*HEAD, *_hex_continued("01 F PIC X(40) VALUE ", q, digits, "."), "01 A PIC X(40).",
                "PROCEDURE DIVISION.", "P1.", *_hex_continued("    MOVE ", q, digits, " TO A"),
                f"    IF A = X{q}C1{q} DISPLAY 'C1' END-IF", "    GOBACK.")  # fmt: skip
    lines = SRC.logical_lines(raw, "/x/PROG.cbl")
    want = bytes.fromhex(digits)
    assert L.parse(lines)[0].values == [("hex", want)]
    body = ST.parse(lines).paragraphs[0].body
    assert body[0].kind == "MOVE" and body[0].data["from"] == E.Lit(want)
    assert body[1].data["cond"].right == E.Lit(b"\xc1")


def test_a_lower_case_hex_literal_is_read():
    """GenApp lgtestc1: `Inspect COMM-AREA Replacing All x'00' by x'40'` (the grammar reads X'00' only)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines("01  B PIC X(2) VALUE x'C1C2'.", "PROCEDURE DIVISION.", "    Inspect B Replacing All x'00' by x'40'",
                   "    GOBACK.")  # fmt: skip
    assert L.parse(lines)[0].values == [("hex", b"\xc1\xc2")]
    st = ST.parse(lines).paragraphs[0].body[0]
    assert st.kind == "INSPECT" and "X'00'" in st.text and "X'40'" in st.text
    assert SRC.unwrap(SRC.as_fixed(lines)).count("x'") == 0


def test_the_hex_stand_in_is_refused_by_name_in_the_source():
    assert "U+001F" in SRC.unmodelled(_lines(f"    MOVE '{SRC.HX}C1' TO A."))


IDMS = (  # estate-crucible LOAN LNIDMS01, its shape
    "IDENTIFICATION DIVISION.", "PROGRAM-ID.    LNIDMS01.", "ENVIRONMENT DIVISION.", "IDMS-CONTROL SECTION.",
    "PROTOCOL.    MODE IS IDMS-DC DEBUG", "             IDMS-RECORDS MANUAL.", "DATA DIVISION.", "SCHEMA SECTION.",
    "DB LOANSS01 WITHIN LOANSCHM.", "WORKING-STORAGE SECTION.", "01  WS-LOAN-KEY            PIC X(12).",
    "PROCEDURE DIVISION.", "0000-MAIN.", "    BIND RUN-UNIT", "    OBTAIN CALC LOAN", "    FINISH", "    DC RETURN.",
)  # fmt: skip


@pytest.mark.parametrize("drop", [None, "IDMS-CONTROL", "SCHEMA"])
def test_an_idms_program_is_refused_by_name(drop):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    body = [t for t in IDMS if drop is None or not t.startswith(drop)]
    if drop == "IDMS-CONTROL":
        body = [t for t in body if "IDMS-" not in t or "SECTION" in t]
    lines = [SRC.Line(t, "/x/LNIDMS01.cbl", n) for n, t in enumerate(body, 1)]
    with pytest.raises(L.LayoutError, match=r"LNIDMS01\.cbl:\d+: IDMS DML not supported"):
        L.parse(lines)
    with pytest.raises(E.ExprError, match="IDMS DML not supported"):
        ST.parse(lines)


MULTI = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID.    MULTI.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-STATUS              PIC X(2) VALUE 'OK'.
       PROCEDURE DIVISION.
       MAINLINE SECTION.
       0100.
           PERFORM 0200
           CALL 'INNER'
           CALL 'SIBLING'
           GOBACK.
       0200.
           MOVE 'E1' TO WS-STATUS.
       IDENTIFICATION DIVISION.
       PROGRAM-ID.    INNER IS COMMON.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-I                   PIC 9(4) COMP VALUE 0.
       PROCEDURE DIVISION.
       1000-CALC.
           ADD 1 TO WS-I
           GOBACK.
       END PROGRAM INNER.
       END PROGRAM MULTI.
       IDENTIFICATION DIVISION.
        PROGRAM-ID. 'SIBLING'.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LINES               PIC 9(4) VALUE 7.
       PROCEDURE DIVISION.
       0100.
           ADD 1 TO WS-LINES
           DISPLAY 'SIBLING ' WS-LINES
           GOBACK.
       END PROGRAM 'SIBLING'.
"""  # estate-crucible PAYMAIN's shape (PAYCALC nested, PAYRPT batch-compiled after it), without its COPY collision


def test_a_multi_program_source_splits_into_its_programs():
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = SRC.logical_lines(MULTI.splitlines(), "/x/MULTI.cbl")
    units = SRC.program_units(lines)
    assert [(u.name, u.parent) for u in units] == [("MULTI", None), ("INNER", "MULTI"), ("SIBLING", None)]
    assert [(u.lines[0].line, u.lines[-1].line) for u in units] == [(1, 14), (15, 23), (26, 35)]
    want = {"MULTI": (["WS-STATUS"], ["MAINLINE", "0100", "0200"]), "INNER": (["WS-I"], ["1000-CALC"]),
            "SIBLING": (["WS-LINES"], ["0100"])}  # fmt: skip
    for u in units:
        assert ([r.name for r in L.parse(u.lines)], [p.name for p in ST.parse(u.lines).paragraphs]) == want[u.name]
        assert SRC.program_unit(lines, u.name.lower()) == u.lines
    assert SRC.program_unit(lines) == units[0].lines


def test_a_multi_program_source_is_never_parsed_as_one_program():
    """Before #4462 the parsers read the first program's records and paragraphs and dropped the rest unnamed."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = SRC.logical_lines(MULTI.splitlines(), "/x/MULTI.cbl")
    why = r"several programs in one source \(MULTI, INNER, SIBLING\)"
    with pytest.raises(L.LayoutError, match=why):
        L.parse(lines)
    with pytest.raises(E.ExprError, match=why):
        ST.parse(lines)
    single = SRC.logical_lines(MULTI.splitlines()[:14] + ["       END PROGRAM MULTI."], "/x/M.cbl")
    assert SRC.program_units(single)[0].lines is single and SRC.several_programs(single) is None


@pytest.mark.parametrize(
    "edit, why",
    [
        (("01  WS-STATUS              PIC X(2) VALUE 'OK'.", "01  WS-STATUS PIC X(2) IS GLOBAL VALUE 'OK'."),
         "INNER is nested in MULTI, which declares GLOBAL items"),
        (("END PROGRAM INNER.", "END PROGRAM OTHER."), "END PROGRAM OTHER closes no open program"),
    ],
)  # fmt: skip
def test_a_unit_the_translator_cannot_read_alone_is_refused_by_name(edit, why):
    lines = SRC.logical_lines(MULTI.replace(*edit).splitlines(), "/x/MULTI.cbl")
    with pytest.raises(SRC.UnitRefused, match=why):
        SRC.program_unit(lines, "INNER")
    with pytest.raises(SRC.UnitRefused, match="no program NONE in the source"):
        SRC.program_unit(SRC.logical_lines(MULTI.splitlines(), "/x/MULTI.cbl"), "NONE")


def test_the_cross_check_reads_each_program_of_a_multi_program_source(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(ROOT / "tests" / "tools" / "referees"))
    sys.path.insert(0, str(ROOT / "tests" / "tools"))
    import translator_adapter as TA

    (tmp_path / "MULTI.cbl").write_text(MULTI, encoding="utf-8")
    r = TA.program_facts(tmp_path, tmp_path / "MULTI.cbl", [])
    assert r["status"] == "ok", r["error"]
    assert {"0100", "0200", "1000-CALC", "MAINLINE"} <= r["facts"]["units"]
    # each program's paragraphs end where the program does (0200 had run on through INNER and SIBLING)
    assert {"0200 L13-14", "1000-CALC L21-23"} <= r["facts"]["unit_extents"]
    assert r["facts"]["data_items"] == {"L5 01 WS-STATUS", "L19 01 WS-I", "L30 01 WS-LINES"}
    assert r["facts"]["calls"] == {"CALL 'INNER'", "CALL 'SIBLING'"}


@pytest.mark.parametrize("using", ["", " USING PCB1"])
def test_entry_dlitcbl_is_read_and_is_the_programs_entry(using):
    """CardDemo DBUNLDGS / PAUDBLOD / PAUDBUNL, DSF R001BYDL (IMS DL/I batch): `ENTRY 'DLITCBL' USING pcb ...` as
    the first statement (the grammar has no ENTRY: the PROCEDURE DIVISION was refused)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines("01  W PIC X.", "LINKAGE SECTION.", "01  PCB1 PIC X(10).", "01  PCB2 PIC X(10).",
                   f"PROCEDURE DIVISION{using}.", "MAIN-PARA.", "    ENTRY 'DLITCBL'  USING PCB1", "                         PCB2.",
                   "    DISPLAY 'IN'", "    ENTRY 'ALT' USING BY REFERENCE PCB2", "    GOBACK.")  # fmt: skip
    proc = ST.parse(lines)
    body = proc.paragraphs[0].body
    assert [s.kind for s in body] == ["ENTRY", "DISPLAY", "ENTRY", "GOBACK"]
    assert [s.line for s in body] == [11, 13, 14, 15]
    assert body[0].data["name"] == "DLITCBL" and [r.name for r in body[0].data["using"]] == ["PCB1", "PCB2"]
    # #4893: IMS enters a DL/I program at DLITCBL with that ENTRY's list, whatever PROCEDURE DIVISION USING says
    assert proc.using == ["PCB1", "PCB2"]
    assert body[0].data.get("first") is True and not body[2].data.get("first")


@pytest.mark.parametrize(
    "stmt, func, args, refmod",
    [
        ("MOVE FUNCTION CURRENT-DATE (1:4) TO B", "CURRENT-DATE", [], ("1", "4")),  # estate-crucible KØBREG
        ("MOVE FUNCTION CURRENT-DATE(5:2) TO B", "CURRENT-DATE", [], ("5", "2")),  # CardDemo CBIMPORT
        ("MOVE FUNCTION UPPER-CASE(A) (2:) TO B", "UPPER-CASE", ["A"], ("2", None)),
        ("MOVE FUNCTION CURRENT-DATE TO B", "CURRENT-DATE", [], None),
    ],
)  # fmt: skip
def test_a_reference_modification_of_an_intrinsic_function_is_read(stmt, func, args, refmod):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    lines = _lines("01  A PIC X(8).", "01  B PIC X(8).", "PROCEDURE DIVISION.", f"    {stmt}",
                   "    MOVE 'FUNCTION F (1:2)' TO B", "    GOBACK.")  # fmt: skip
    body = ST.parse(lines).paragraphs[0].body
    f = body[0].data["from"]
    assert f.name == func and [a.name for a in f.args if not isinstance(a, tuple)] == args
    mod = next((a[1] for a in f.args if isinstance(a, tuple)), None)
    got = None if mod is None else tuple(None if x is None else str(x.value) for x in mod)
    assert got == refmod
    assert body[1].data["from"].value == "FUNCTION F (1:2)"  # (a literal's text is never rewritten)


def test_move_all_of_a_hex_literal_is_read():
    """estate-crucible KØBREG `MOVE ALL X'00' TO WS-BUF` (a hole before: ALL took a quoted literal only)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    body = (
        ST.parse(_lines("01  B PIC X(4).", "PROCEDURE DIVISION.", "    MOVE ALL X'00' TO B", "    GOBACK."))
        .paragraphs[0]
        .body
    )
    assert body[0].kind == "MOVE" and body[0].data["from"] == E.Fig("ALL", "\x00", hex=True)


# ---- slice 3: SEARCH / SEARCH ALL, OS/VS alphabets, LABEL RECORD ARE, EXHIBIT, a missing period ------------------
def _program(*body: str, head=("IDENTIFICATION DIVISION.", "PROGRAM-ID. PROG.")) -> list:
    return [SRC.Line(t, "/x/PROG.cbl", n) for n, t in enumerate((*head, *body), 1)]


TABLE = ("DATA DIVISION.", "WORKING-STORAGE SECTION.", "01  T.",
         "    05 E OCCURS 5 TIMES ASCENDING KEY IS K1 DESCENDING K2", "         INDEXED BY IX, IY.",
         "       10 K1 PIC X.", "          88 K1-A VALUE 'A'.", "       10 K2 PIC 9.", "       10 V PIC X.",
         "01  W PIC X.", "01  N PIC 9.")  # fmt: skip


def test_occurs_keys_and_indexes_are_read():
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    items = {it.name: it for r in L.parse(_program(*TABLE, "PROCEDURE DIVISION.", "    GOBACK.")) for it in r.walk()}
    assert items["E"].keys == [(True, "K1"), (False, "K2")] and items["E"].indexed_by == ["IX", "IY"]
    assert items["K1"].keys == [] and items["K1"].indexed_by == []


def test_search_and_search_all_are_statements_with_their_whens():
    """CardDemo COPAUS1C's SEARCH ALL ... AT END ... WHEN (the WHEN was read as EVALUATE's: 'no open EVALUATE'),
    serial SEARCH's several WHENs, and a SEARCH ALL inside an EVALUATE: its one WHEN is its own, the next the
    EVALUATE's."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    proc = ST.parse(_program(*TABLE, "PROCEDURE DIVISION.",
                             "    SEARCH ALL E AT END MOVE 'N' TO W",
                             "        WHEN K1 (IX) = 'A' AND K2 (IX) = 3 MOVE V (IX) TO W",
                             "    END-SEARCH",
                             "    SEARCH E VARYING IY AT END MOVE 'N' TO W",
                             "        WHEN K1 (IY) = 'B' MOVE 'B' TO W",
                             "        WHEN K2 (IY) = 1 IF W = 'Q' MOVE 'Q' TO W END-IF",
                             "        WHEN V (IY) = 'C' CONTINUE",
                             "    END-SEARCH",
                             "    EVALUATE N",
                             "        WHEN 1 SEARCH ALL E WHEN K1 (IX) = 'A' MOVE 'A' TO W",
                             "        WHEN 2 MOVE '2' TO W",
                             "    END-EVALUATE",
                             "    GOBACK."))  # fmt: skip
    body = proc.paragraphs[0].body
    assert [s.kind for s in body] == ["SEARCH", "SEARCH", "EVALUATE", "GOBACK"]
    a, b, ev = body[0], body[1], body[2]
    assert a.data["all"] and a.data["table"].name == "E" and len(a.whens) == 1
    assert [s.kind for s in a.phrases["AT-END"]] == ["MOVE"] and [s.kind for s in a.whens[0][1]] == ["MOVE"]
    assert not b.data["all"] and b.data["varying"].name == "IY" and len(b.whens) == 3
    assert [s.kind for s in b.whens[1][1]] == ["IF"]
    assert len(ev.whens) == 2 and [s.kind for s in ev.whens[0][1]] == ["SEARCH"]
    assert [s.kind for s in ev.whens[1][1]] == ["MOVE"]


@pytest.mark.parametrize(
    "search, why",
    [
        ("SEARCH ALL E WHEN K2 (IX) = 3 CONTINUE", "not the leading keys"),
        ("SEARCH ALL E WHEN K1 (IX) = 'A' OR K2 (IX) = 3 CONTINUE", "WHEN must be KEY = value"),
        ("SEARCH ALL E WHEN V (IX) = 'A' CONTINUE", "WHEN must be KEY = value"),
        ("SEARCH ALL E WHEN K1 (IY) = 'A' CONTINUE", "WHEN must be KEY = value"),
        ("SEARCH E VARYING N WHEN V (IX) = 'A' CONTINUE", "SEARCH VARYING N: IBM and GnuCOBOL"),
    ],
)  # fmt: skip
def test_a_search_the_translator_cannot_model_is_refused_by_name(search, why, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "PROG.cbl"
    src.write_text(_fixed("IDENTIFICATION DIVISION.", "PROGRAM-ID. PROG.", *TABLE, "PROCEDURE DIVISION.",
                          f"    {search}", "    END-SEARCH", "    GOBACK."))  # fmt: skip
    r = P.translate(src, [], "public class ProgService {\n}\n", "p", None, tmp_path / "project")
    assert len(r.stats["holes"]) == 1 and why in r.stats["holes"][0], r.stats["holes"]


def test_search_all_translates_a_key_condition_name(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "PROG.cbl"
    src.write_text(_fixed("IDENTIFICATION DIVISION.", "PROGRAM-ID. PROG.", *TABLE, "PROCEDURE DIVISION.",
                          "    SEARCH ALL E AT END MOVE 'N' TO W", "        WHEN K1-A (IX) MOVE V (IX) TO W",
                          "    END-SEARCH", "    SET N TO IX", "    GOBACK."))  # fmt: skip
    r = P.translate(src, [], "public class ProgService {\n}\n", "p", None, tmp_path / "project")
    assert not r.stats["holes"], r.stats["holes"]


SPECIAL = ("ENVIRONMENT DIVISION.", "CONFIGURATION SECTION.", "OBJECT-COMPUTER. IBM-370,",
           "    PROGRAM COLLATING SEQUENCE IS IDIOT.", "SPECIAL-NAMES.", "    C01 IS KANAL-1",
           "    , IDIOT IS 'ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ'", "    CURRENCY SIGN IS '$'",
           "    CLASS HEXA IS '0' THRU '9' 'A' THRU 'F'", "    ALPHABET KEYED IS NATIVE", "    OLD IS STANDARD-1.",
           "DATA DIVISION.", "WORKING-STORAGE SECTION.", "01  W PIC X.", "PROCEDURE DIVISION.", "    GOBACK.")  # fmt: skip


def test_an_os_vs_alphabet_without_the_alphabet_keyword_is_read():
    """DSF PLUKKFR / PLUKKFRN: `IDIOT IS 'ABC...ÆØÅ'` in SPECIAL-NAMES (COBOL-74, no ALPHABET) refused the DATA
    DIVISION; it is an alphabet (program.alphabets, the collating model SORT and comparisons read), a mnemonic and
    the other clauses are left alone."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import program as P

    lines = _program(*SPECIAL)
    assert [r.name for r in L.parse(lines)] == ["W"]
    names, collating = P.alphabets(lines)
    assert collating == "IDIOT"
    assert names == {"IDIOT": ["'ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ'"], "KEYED": ["NATIVE"], "OLD": ["STANDARD-1"]}
    fixed = SRC.alphabet_keywords(lines)
    assert [ln.text.strip() for ln in fixed if ln.text != lines[fixed.index(ln)].text] == [
        ", ALPHABET IDIOT IS 'ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ'",
        "ALPHABET OLD IS STANDARD-1.",
    ]


@pytest.mark.parametrize("label", ["LABEL RECORD ARE STANDARD", "LABEL RECORDS IS OMITTED", "LABEL RECORD IS OMITTED",
                                   "LABEL RECORDS STANDARD"])  # fmt: skip
def test_label_record_with_is_or_are_is_read(label):
    """DSF FO04D1X1's `LABEL RECORD ARE STANDARD` (IBM takes IS or ARE after RECORD or RECORDS; the grammar only
    RECORD IS / RECORDS ARE)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    lines = _program("ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.", "FILE-CONTROL.",
                     "    SELECT F ASSIGN TO UT-S-F.", "DATA DIVISION.", "FILE SECTION.", "FD  F", f"    {label}",
                     "    BLOCK CONTAINS 0 RECORDS.", "01  R PIC X(10).", "WORKING-STORAGE SECTION.",
                     "01  W PIC X VALUE 'LABEL RECORD ARE'.", "PROCEDURE DIVISION.", "    GOBACK.")  # fmt: skip
    recs = {r.name: r for r in L.parse(lines)}
    assert recs["R"].fd == "F" and recs["R"].size == 10
    assert SRC.label_records("VALUE 'LABEL RECORD ARE'") == "VALUE 'LABEL RECORD ARE'"


def test_exhibit_is_a_statement_and_changed_is_refused_by_name():
    """DSF R001BYDL's `EXHIBIT NAMED T-FNR IN I-REC IP-STATUS W-IP-KEY` (OS/VS COBOL; the grammar has no EXHIBIT:
    the PROCEDURE DIVISION was refused). EXHIBIT NAMED translates (test_det_programs EXHIBIT proves it against
    GnuCOBOL); EXHIBIT CHANGED, which GnuCOBOL does not implement, is a hole by name."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    body = ST.parse(_lines("01  A PIC X.", "01  R.", "    05 B PIC X.", "PROCEDURE DIVISION.",
                           "    IF A NOT = ' '", "        EXHIBIT NAMED B IN R A 'LIT'", "        MOVE ' ' TO A.",
                           "    EXHIBIT CHANGED NAMED A", "    EXHIBIT CHANGED A.", "    GOBACK.")).paragraphs[0].body  # fmt: skip
    assert [s.kind for s in body] == ["IF", "HOLE", "HOLE", "GOBACK"]
    ex = body[0].body[0]
    assert ex.kind == "EXHIBIT" and ex.data["named"] and [w for w, _ in ex.data["operands"]] == ["B IN R", "A", "'LIT'"]
    assert [s.kind for s in body[0].body] == ["EXHIBIT", "MOVE"]
    assert "EXHIBIT CHANGED" in body[1].data["why"]


def test_a_data_entry_without_its_period_is_refused_as_a_source_defect():
    """GenApp polloo2.cpy's `03 CA-CUSPOL-REQUEST` with no period before `05 CA-POLICIES ...`: refused by name."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    with pytest.raises(L.LayoutError, match=r"source defect: data entry 03 REQ \(PROG.cbl:6\) has no period"):
        L.parse(_lines("01  R.", "    03 REQ", "    05 P OCCURS 5 TIMES.", "       07 N PIC 9.",
                       "PROCEDURE DIVISION.", "    GOBACK."))  # fmt: skip


@pytest.mark.parametrize("stmt", ["EJECT", "EJECT.", "SKIP1", "SKIP2.", "skip3", "TITLE 'A SAMPLE, WITH A PERIOD.'",
                                  'TITLE "T".'])  # fmt: skip
def test_listing_control_statements_are_not_cobol_text(stmt):
    """#4462 slice 4: IBM's listing-control statements (EJECT, SKIP1/2/3, TITLE literal) -- each the only statement on
    its line, in Area A or B, optionally ended by a period -- direct the compiler's listing and nothing else. The
    grammar has none of them (cics-java-jcics-samples EC01's `EJECT` after a paragraph's `EXIT.` refused the PROCEDURE
    DIVISION; cics-java-recgen EDUPGM's `TITLE '...'` before the IDENTIFICATION DIVISION the DATA DIVISION)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    raw = _fixed(stmt, *HEAD, "01  A PIC X.", stmt, "PROCEDURE DIVISION.", "P1.", "    MOVE 'X' TO A.",
                 f"    {stmt}", "P1-EXIT.", "    EXIT.", f"    {stmt}").splitlines()  # fmt: skip
    lines = SRC.logical_lines(raw, "/x/PROG.cbl")
    assert not any(ln.text.strip().upper().startswith(("EJECT", "SKIP", "TITLE")) for ln in lines)
    assert [r.name for r in L.parse(lines)] == ["A"]
    assert [(p.name, [s.kind for s in p.body]) for p in ST.parse(lines).paragraphs] == [
        ("P1", ["MOVE"]), ("P1-EXIT", ["EXIT"])]  # fmt: skip
    # a data name or a literal that only starts like one is text
    kept = SRC.logical_lines(_fixed("01  EJECT-COUNT PIC 9.", "    MOVE 'EJECT' TO A").splitlines(), "/x/P.cbl")
    assert [ln.text.strip() for ln in kept] == ["01  EJECT-COUNT PIC 9.", "MOVE 'EJECT' TO A"]


def test_a_literal_cut_at_column_72_is_refused_as_a_source_defect():
    """NexusBank's `MOVE '...coincidere.'` whose closing quote (and period) sit in columns 73-75: fixed-form COBOL
    reads columns 8-72 only, so the literal is left open (the PROCEDURE DIVISION did not parse, unnamed). Refused by
    name; a literal continued on a `-` line, with sequence numbers in columns 73-80, is read."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import layout as L
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    cut = ("    MOVE '" + "A LITERAL RUNNING ON " * 3)[:65]  # (columns 8-72)
    raw = _fixed(*HEAD, "01  A PIC X(80).", "PROCEDURE DIVISION.", cut + "N 73.'", "        TO A.",
                 "    GOBACK.").splitlines()  # fmt: skip
    lines = SRC.logical_lines(raw, "/x/PROG.cbl")
    why = r"PROG\.cbl:7: source defect: source text past column 72 \(`N 73\.'`\) cuts a literal open"
    with pytest.raises(L.LayoutError, match=why):
        L.parse(lines)
    with pytest.raises(E.ExprError, match=why):
        ST.parse(lines)
    # continued properly, sequence numbers in columns 73-80: read
    raw[6] = "       " + cut + "00000700"
    raw[7] = "      -    'N 73.'" + " " * 54 + "00000800"
    raw[8] = "           TO A."
    ok = SRC.logical_lines(raw, "/x/PROG.cbl")
    move = ST.parse(ok).paragraphs[0].body[0]
    assert move.kind == "MOVE" and move.data["from"].value == cut[10:] + "N 73."


@pytest.mark.parametrize(
    "stmt, verb",
    [
        (("JSON PARSE A(1:B) INTO R SUPPRESS D WHEN SPACES",), "JSON PARSE"),
        (("JSON PARSE A INTO R WITH DETAIL NAME OF C IS 'c' SUPPRESS D WHEN SPACES ON EXCEPTION DISPLAY 'BAD' MOVE 1 TO B",
          "    NOT ON EXCEPTION DISPLAY 'OK'", "END-JSON"), "JSON PARSE"),
        (("JSON GENERATE A FROM R COUNT IN B WITH ENCODING 1208",), "JSON GENERATE"),
        (("XML GENERATE A FROM R COUNT IN B ENCODING 1208 ON EXCEPTION DISPLAY 'X'", "END-XML"), "XML GENERATE"),
        (("XML PARSE A ENCODING 1208 PROCESSING PROCEDURE P2",), "XML PARSE"),
    ],
)  # fmt: skip
def test_json_and_xml_statements_are_holes_by_name(stmt, verb):
    """#4462 slice 4: JSON PARSE / JSON GENERATE (Enterprise COBOL 6.1+) and XML PARSE / XML GENERATE: the grammar has
    none of them (cics-java-liberty-loans-and-scoring GETQUOTE / GETSCORE's `JSON PARSE`: the PROCEDURE DIVISION was
    refused). Not modelled -- a hole by name, with the statements around it read."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    body = ST.parse(_lines("01  A PIC X(80).", "01  B PIC 9(4) BINARY.", "01  R.", "    05 C PIC X.",
                           "    05 D PIC X.", "PROCEDURE DIVISION.", "P1.", "    MOVE 1 TO B", "    IF B = 1",
                           *(f"        {s}" for s in stmt), "        MOVE 2 TO B", "    END-IF",
                           f"    {stmt[0]}.", "    GOBACK.", "P2.", "    EXIT.")).paragraphs[0].body  # fmt: skip
    assert [s.kind for s in body] == ["MOVE", "IF", "HOLE", "GOBACK"]
    assert [s.kind for s in body[1].body] == ["HOLE", "MOVE"]
    for hole in (body[1].body[0], body[2]):
        assert hole.data["why"].startswith(f"{verb} (Enterprise COBOL")
        if verb.startswith("JSON"):  # #7524: the reason names IBM's definition and the oracle's silence
            assert "JSON-CODE" in hole.data["why"]
            assert "GnuCOBOL oracle has no JSON statement" in hole.data["why"]
        assert hole.text.startswith(stmt[0].split()[0])
    assert body[1].body[0].text.rstrip().endswith(stmt[-1])


@pytest.mark.parametrize("usage", ["PROCEDURE-POINTER", "USAGE PROCEDURE-POINTER", "USAGE IS FUNCTION-POINTER",
                                   "FUNCTION-POINTER"])  # fmt: skip
def test_procedure_and_function_pointers_are_laid_out_as_pointers(usage):
    """#4462 slice 4: DBB MortgageApplication epscsmrd's `1 ROUTINE PROCEDURE-POINTER.` (the grammar knows POINTER
    only: the DATA DIVISION was refused). Laid out as the translator lays out POINTER -- GnuCOBOL's 8 bytes, the size
    oracle_assumptions C9 states for every pointer; what is set into one and called through it stays unmodelled."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    recs = L.parse(_lines(f"01  ROUTINE {usage}.", "01  X-PROCEDURE-POINTER PIC X(17) VALUE 'PROCEDURE-POINTER'.",
                          "01  G.", "    05 F PIC X.", f"    05 R {usage}.", "    05 L PIC X.",
                          "PROCEDURE DIVISION.", "    GOBACK."))  # fmt: skip
    items = {it.name: it for r in recs for it in r.walk()}
    assert (items["ROUTINE"].usage, items["ROUTINE"].size) == ("POINTER", 8)
    assert items["X-PROCEDURE-POINTER"].values == [("lit", "PROCEDURE-POINTER")]
    assert (items["R"].offset, items["L"].offset, items["G"].size) == (1, 9, 10)


def test_a_source_with_no_program_id_is_refused_as_not_a_program():
    """cics-java-recgen EDUCPY.cbl: a copybook's data entries saved with a program's extension (no IDENTIFICATION
    DIVISION, no PROGRAM-ID): refused by name, never parsed as a program."""
    lines = SRC.logical_lines(_fixed("03  DATA-PAYLOAD.", "    05 B PIC X.").splitlines(), "/x/EDUCPY.cbl")
    with pytest.raises(SRC.UnitRefused, match=r"EDUCPY\.cbl: no PROGRAM-ID: a member to be copied, not a program"):
        SRC.program_unit(lines)


def test_set_a_pointer_to_an_entry_is_a_hole_by_name():
    """DBB MortgageApplication epscsmrd's `SET ROUTINE TO ENTRY 'EPSCSMRF'` (the grammar has no SET ... TO ENTRY: the
    PROCEDURE DIVISION was refused): the literal form names an LE handler routine and is lowered (#11114); any other
    form (an identifier) stays a hole by name, and the statements after it read."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import stmt as ST

    body = ST.parse(_lines("01  ROUTINE PROCEDURE-POINTER.", "01  F FUNCTION-POINTER.", "01  A PIC X.",
                           "PROCEDURE DIVISION.", "    SET ROUTINE TO ENTRY 'EPSCSMRF'", "    SET F TO ENTRY A",
                           "    MOVE 'X' TO A", "    GOBACK.")).paragraphs[0].body  # fmt: skip
    assert [s.kind for s in body] == ["SETENTRY", "HOLE", "MOVE", "GOBACK"]
    assert body[1].text.strip() == "SET F TO ENTRY A" and "pointers are not modelled" in body[1].data["why"]
