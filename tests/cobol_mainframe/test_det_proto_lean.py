"""Proto `lean` and `linkage` (#10900): what the lean pass drops and keeps, and which COMMAREA may hold typed fields."""

from __future__ import annotations

from types import SimpleNamespace

from gitgalaxy.tools.cobol_to_java.det import lean as LEAN
from gitgalaxy.tools.cobol_to_java.det import program as P


def _class(members: str, run: str = "        main();\n") -> str:
    return (
        "public class DemoService extends DetProgram {\n\n"
        f"{members}\n"
        f"    private void runAll() {{\n{run}    }}\n\n"
        "    public int runProgram() {\n        runAll();\n        return 0;\n    }\n}\n"
    )


def _method(name: str, *body: str) -> str:
    return (
        f"    /** {name.upper()}. */\n    private void {name}() {{\n"
        + "".join(f"        {b}\n" for b in body)
        + "    }\n\n"
    )


def test_paragraphs_after_one_that_ends_the_program_go():
    java = _class(
        _method("main", "last();") + _method("last", "if (true) throw new Goback();") + _method("after", "ports.x();"),
        "        main();\n        after();\n",
    )
    out = LEAN.apply(java)
    assert "after()" not in out
    assert "AFTER" not in out
    assert "last();" in out


def test_a_paragraph_that_may_return_ends_nothing():
    body = _method("main", "if (ok()) {", "    return;", "}", "if (true) throw new Goback();")
    java = _class(body + _method("after", "ports.x();"), "        main();\n        after();\n")
    assert LEAN.apply(java) == java


def test_a_throw_inside_a_condition_ends_nothing():
    body = _method("main", "if (ok()) {", "    throw new Goback();", "}")
    java = _class(body + _method("after", "ports.x();"), "        main();\n        after();\n")
    assert LEAN.apply(java) == java


def test_an_apostrophe_in_a_comment_hides_no_code():
    """The trial's own defect: a comment's "customer's" opened a literal, and the code up to the next quote vanished."""
    body = _method("main", "// the customer's name", "read();", "// it isn't there") + _method("read", "ports.x();")
    java = _class(body)
    assert LEAN.apply(java) == java


def test_an_item_written_and_never_read_goes_with_its_stores():
    java = _class(
        "    private String gone;  // GONE PIC X\n    private String kept;  // KEPT PIC X\n\n"
        + _method("main", 'gone = "A";', 'kept = "B";', "ports.show(kept);")
    )
    out = LEAN.apply(java)
    assert "gone" not in out
    assert 'kept = "B";' in out


def test_a_store_whose_value_does_something_keeps_the_item():
    java = _class("    private long rc;  // RC\n\n" + _method("main", "rc = ports.call();"))
    assert LEAN.apply(java) == java


def test_a_byte_view_only_stored_into_goes_with_its_storage():
    store = (
        '    private static final byte[] IMAGE_s_E = Base64.getDecoder().decode(String.join("",\n            "AAA="));\n'
        "    private final Storage s_E = new Storage(IMAGE_s_E.length);\n"
        "    private final Field resp = Field.binary(s_E, 0, 4, 0, true, false);\n\n"
        "    private void initialState() {\n"
        "        System.arraycopy(IMAGE_s_E, 0, s_E.bytes, 0, IMAGE_s_E.length);\n    }\n\n"
    )
    set_it = "Cobol.store(resp, BigDecimal.valueOf(0), false, CS);"
    gone = LEAN.apply(_class(store + _method("main", "initialState();", set_it)))
    assert "s_E" not in gone
    assert "resp" not in gone
    read = _class(store + _method("main", "initialState();", set_it, "ports.show(resp);"))
    assert LEAN.apply(read) == read


def _area(text: str = "") -> object:
    rec = SimpleNamespace(section="LINKAGE", name="DFHCOMMAREA", children=[1], redefines=None)
    return P.commarea_record([rec], [SimpleNamespace(text=text)])


def test_a_commarea_whose_address_is_taken_stays_bytes():
    assert _area("MOVE A TO B") is not None
    assert _area("SET ADDRESS OF DFHCOMMAREA TO PTR") is None
    assert _area("SET PTR TO ADDRESS OF DFHCOMMAREA") is None


def test_a_commarea_that_is_one_item_or_redefined_stays_bytes():
    one = SimpleNamespace(section="LINKAGE", name="DFHCOMMAREA", children=[], redefines=None)
    assert P.commarea_record([one], []) is None
    rec = SimpleNamespace(section="LINKAGE", name="DFHCOMMAREA", children=[1], redefines=None)
    over = SimpleNamespace(section="LINKAGE", name="OTHER", children=[1], redefines="DFHCOMMAREA")
    assert P.commarea_record([rec, over], []) is None


_SYNC = (
    "    private final Field area = Field.group(s_A, 0, 9);\n    private String seen;  // SEEN\n    private long unseen;  // UNSEEN\n\n"
    "    private Field pack_area() {\n"
    "        Cobol.putText(Field.alphanumeric(s_A, 0, 5, false), seen, CS);\n"
    "        Cobol.putBinary(Field.binary(s_A, 5, 9, 0, true, true), unseen);\n"
    "        return area;\n    }\n\n"
    "    private void unpack_area() {\n"
    "        seen = Cobol.text(Field.alphanumeric(s_A, 0, 5, false), CS);\n"
    "        unseen = Cobol.num(Field.binary(s_A, 5, 9, 0, true, true), CS).longValue();\n    }\n\n"
)


def test_an_item_only_copied_out_of_its_bytes_and_back_goes():
    java = _class(_SYNC + _method("main", "pack_area();", "ports.call(area);", "unpack_area();", "ports.show(seen);"))
    out = LEAN.apply(java)
    assert "unseen" not in out
    assert "pack_area();" in out
    assert "seen = Cobol.text(" in out


def test_an_item_set_by_the_program_is_still_copied_back():
    java = _class(
        _SYNC
        + _method("main", "unseen = 4L;", "pack_area();", "ports.call(area);", "unpack_area();", "ports.show(seen);")
    )
    assert LEAN.apply(java) == java


def test_copies_left_empty_go_with_their_calls():
    java = _class(_SYNC + _method("main", "unpack_area();", "ports.call(pack_area());", "pack_area();"))
    out = LEAN.apply(java)
    assert "pack_area" not in out
    assert "ports.call(area);" in out


def test_a_paragraph_left_out_is_named():
    members = _method("main", 'throw new StopRun("x");') + _method("exitPara")
    java = _class(members, run="        main();\n        exitPara();\n")
    out, gone = LEAN.name_unreached(LEAN.apply(java), {"MAIN": "main", "EXIT-PARA": "exitPara"})
    assert gone == ["EXIT-PARA"]
    assert "exitPara" not in out
    assert "//   EXIT-PARA\n" in out
