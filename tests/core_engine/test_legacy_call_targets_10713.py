"""#10713 / #10711 / #10731: names the legacy languages spell alike and mean apart -- an array element or a call, a
paragraph two sections hold, a program a symbol names. The shape catalogs (tests/graph_shapes) hold the whole-scan
cases; these pin each reader on its own."""

import pytest

from gitgalaxy.core.ada_calls import ADA_USED, ada_call_pass
from gitgalaxy.core.cobol_sections import COBOL_AT, cobol_section_pass
from gitgalaxy.core.fortran_calls import fortran_call_names, fortran_call_pass, fortran_type_facts
from gitgalaxy.core.legacy_targets import AdaUnits
from gitgalaxy.core.mainframe_boundary import extract_boundary
from gitgalaxy.galaxyscope import extract_namespace_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _unit(code, name, head, tail, callees, **more):
    start = code.index(head)
    end = code.index(tail, start) + len(tail)
    return {
        "name": name,
        "start_idx": start,
        "end_idx": end,
        "start_line": code.count("\n", 0, start) + 1,
        "calls_out_to": list(callees),
        "calls_out_qualifiers": {c: list(q) for c, q in callees.items()},
        "calls_out_receiver_types": {},
        **more,
    }


# ------------------------------------------------------------------------------------------------ Ada


def _ada(body, callees):
    code = f"with Util;\nprocedure App is\n{body}\nend App;\n"
    unit = _unit(code, "App", "procedure App", "end App;", callees)
    ada_call_pass(code, [unit])
    return unit


@pytest.mark.parametrize(
    ("body", "callees", "left"),
    [
        ("   T : Table;\nbegin\n   N := T (1);", {"T": [""]}, {}),  # an element
        ("   T : Table;\nbegin\n   N := U.T (1);", {"T": ["U"]}, {"T": ["U"]}),  # another package's T
        ("   type T is new Integer;\nbegin\n   N := T (1);", {"T": [""]}, {"T": ["<expr>"]}),  # a conversion (C3)
        ("   T : Guard (T (Path));\nbegin\n   null;", {"T": [""]}, {"T": [""]}),  # its own constraint calls T
        ("   package P renames Util;\nbegin\n   P.F (1);", {"F": ["P"]}, {"F": ["Util"]}),
        ("   package P is new Lists (Integer);\nbegin\n   P.F (1);", {"F": ["P"]}, {"F": ["Lists"]}),
        ("   T : access procedure (N : Integer);\nbegin\n   N := G (T (1));", {"T": [""]}, {"T": [""]}),
        ("   T : Visitor;\nbegin\n   T (1);", {"T": [""]}, {"T": [""]}),  # a statement: a call through an object
        ("   T : Table;\nbegin\n   T (1) := 2;", {"T": [""]}, {}),  # a store
        (
            '   package Keys is\n      T : constant String := "t";\n   end Keys;\nbegin\n   N := T (1);',
            {"T": [""]},
            {"T": [""]},
        ),
        ("begin\n   F (T => 1);", {"F": [""]}, {"F": [""]}),  # `=>` names a parameter, declares nothing
    ],
)
def test_ada_reads_a_name_by_its_declaration(body, callees, left):
    unit = _ada(body, callees)
    assert unit["calls_out_qualifiers"] == left
    assert unit["calls_out_to"] == list(left)


def test_ada_a_bare_name_needs_a_use_clause():
    imports = {"app.adb": {"util.ads"}, "kid.adb": {"util.ads"}, "kid.ads": {"util.ads"}}
    units = AdaUnits(["app.adb", "util.ads", "util.adb", "kid.ads", "kid.adb"], imports)
    assert units.hidden("app.adb", "util.adb", "Twice", {ADA_USED: ""})
    assert not units.hidden("app.adb", "util.adb", "Twice", {ADA_USED: "util"})
    assert not units.hidden("app.adb", "util.adb", "Twice", {ADA_USED: "util.inner"})
    assert not units.hidden("app.adb", "util.adb", "Twice", {ADA_USED: "=twice"})  # `renames Util.Twice`
    assert not units.hidden("kid.adb", "util.adb", "Twice", {ADA_USED: ""})  # its spec may hold the `use`
    assert not units.hidden("app.adb", "other.adb", "Twice", {ADA_USED: ""})  # not `with`ed here: no evidence
    assert not units.hidden("app.adb", "util.adb", "Twice", {})


def test_ada_used_units_are_recorded_under_their_library_names():
    unit = _ada("   package P is new Lists (Integer);\n   use P;\n   use type Util.T;\nbegin\n   F (1);", {"F": [""]})
    assert unit["calls_out_receiver_types"][ADA_USED] == "lists"


# ------------------------------------------------------------------------------------------------ Fortran

SHAPES = """module shapes
  integer :: table(4)
  type, extends(base) :: circle
    type(pen) :: ink
    real, allocatable :: at(:)
  contains
    procedure, public, pass(self) :: draw => circle_draw
    procedure :: area
  end type circle
contains
  subroutine circle_draw(self)
    class(circle) :: self
    integer :: mine(3)
  end subroutine circle_draw
end module shapes
"""


def test_fortran_type_facts():
    facts = {k.casefold(): v for k, v in fortran_type_facts(SHAPES).items()}
    circle = facts["circle"]
    assert circle["%draw"] == "circle_draw"
    assert circle["%area"].lstrip("%") == "area"
    assert (circle["ink"], circle["at"], circle["<"]) == ("pen", "()", "base")
    assert facts["shapes"]["table"] == "()"
    assert "mine" not in facts["shapes"]  # a local of a procedure


def test_fortran_binds_a_type_bound_call_to_the_object_type_even_from_the_host():
    code = (
        "subroutine host(c)\n  use shapes, only: circle\n  type(circle) :: c\n  call one()\ncontains\n"
        "  subroutine one()\n    call c%draw(1)\n  end subroutine one\nend subroutine host\n"
    )
    host = _unit(code, "host", "subroutine host", "end subroutine host", {"one": [""]})
    one = _unit(code, "one", "subroutine one", "end subroutine one", {})
    fortran_call_pass(code, [host, one])
    assert one["calls_out_receiver_types"]["@bound:draw"] == "circle"
    assert "shapes|only" in one["calls_out_receiver_types"]["@use"]


@pytest.mark.parametrize(
    ("statement", "calls"),
    [
        ("elemental logical function f(a) result(b)", []),
        ("pure module function f(a) result(b)", []),
        ("procedure(iface), pointer :: p", []),
        ("allocate (character(len=n) :: s)", []),
        ("type is (character(*))", []),
        ("GO TO ( 20, 90 )IFLOW", []),
        ("go to (20, 90), pick(i)", ["pick"]),
        ("if (ok(i)) go to (20, 90), i", ["ok"]),
        ("x = f(a) + g(b)", ["f", "g"]),
        ("call function_table(a)", ["function_table"]),
    ],
)
def test_fortran_statement_words_are_no_calls(statement, calls):
    ignore = LANGUAGE_DEFINITIONS["fortran"]["rules"]["_calls_out_ignore"]
    assert fortran_call_names(statement + "\n", ignore) == calls


def test_fortran_an_interface_body_declares_nothing_of_the_module_around_it():
    code = (
        "module lib\n  integer :: row(4)\n  interface\n    function load(name, n) &\n        bind(C) result(h)\n"
        "      integer :: n\n      character :: name(*)\n    end function load\n  end interface\n  integer :: col(4)\n"
        "contains\n  subroutine go(h)\n    integer :: h\n    h = load('a', 1) + row(1) + col(1) + name(2)\n"
        "  end subroutine go\nend module lib\n"
    )
    go = _unit(code, "go", "subroutine go", "end subroutine go", {n: [""] for n in ("load", "row", "col", "name")})
    fortran_call_pass(code, [go])
    assert go["calls_out_to"] == ["load", "name"]
    assert fortran_type_facts(code)["lib"] == {"row": "()", "col": "()"}


@pytest.mark.parametrize(
    ("use", "found"),
    [
        ("use, intrinsic :: iso_c_binding, only: c_int", {"intrinsic iso_c_binding": "iso_c_binding"}),
        ("USE , INTRINSIC::ISO_C_BINDING", {"intrinsic iso_c_binding": "ISO_C_BINDING"}),
        ("use, non_intrinsic :: iso_c_binding", {}),
        ("use iso_c_binding", {}),
        ("use, intrinsic :: iso_c_binding\nuse iso_c_binding", {}),  # one plain use reaches the repo's module
    ],
)
def test_fortran_intrinsic_modules(use, found):
    assert extract_namespace_imports(f"program p\n  {use}\nend program p\n", "fortran") == found


# ------------------------------------------------------------------------------------------------ COBOL

COBOL = """       PROCEDURE DIVISION.
       MAIN-PARA.
           {stmt}
       S1 SECTION.
       P1.
           CONTINUE.
       S2 SECTION.
       P1.
           CONTINUE.
       P2.
           GO TO P1.
"""


def _cobol(stmt, at="MAIN-PARA"):
    code = COBOL.format(stmt=stmt)
    sats = []
    lines = code.splitlines(keepends=True)
    heads = [(n, line.split()[0].rstrip(".")) for n, line in enumerate(lines) if n and line[7:8] not in (" ", "")]
    for i, (n, name) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(lines)
        start_idx, end_idx = sum(map(len, lines[:n])), sum(map(len, lines[:end]))
        sats.append({"name": name, "start_idx": start_idx, "end_idx": end_idx, "start_line": n + 1})
    unit = next(s for s in sats if s["name"] == at)
    unit["transfers_to"] = ["P1"]
    cobol_section_pass(code, sats)
    return (unit.get("calls_out_receiver_types") or {}).get(COBOL_AT + "p1")


@pytest.mark.parametrize(
    ("stmt", "line"),
    [
        ("GO TO P1 IN S2.", "8"),
        ("PERFORM P1 OF S1.", "5"),
        ("GO TO P1.", None),  # outside both sections: the text does not say
        ("PERFORM P1 OF S1. GO TO P1 OF S2.", None),  # two paragraphs, one row
        ("GO TO P1 IN S9.", None),
    ],
)
def test_cobol_a_qualified_paragraph_is_the_one_of_its_section(stmt, line):
    assert _cobol(stmt) == line


def test_cobol_an_unqualified_paragraph_is_the_one_of_the_section_around_it():
    assert _cobol("CONTINUE.", at="P2") == "8"


# ------------------------------------------------------------------------------------------------ JCL

JOB = "//J JOB (A),'T'\n"


@pytest.mark.parametrize(
    ("jcl", "programs"),
    [
        ("//P PROC MOD=MAINPGM\n//S EXEC PGM=&MOD\n// PEND\n", [("symbolic", "&MOD", "MAINPGM")]),
        (JOB + "// SET MOD=MAINPGM\n//S EXEC PGM=&MOD\n", [("symbolic", "&MOD", "MAINPGM")]),
        (JOB + "// SET SFX=01\n//S EXEC PGM=PGM&SFX\n", [("symbolic", "PGM&SFX", "PGM01")]),
        (JOB + "//S EXEC PGM=&MOD\n", []),  # chosen at submission
        ("//P PROC MOD=\n//S EXEC PGM=PGM&MOD\n// PEND\n", []),  # the caller supplies it; `PGM` is not the program
        (
            JOB + "//L EXEC PGM=IEWL\n//SYSLMOD DD DSN=MY.LOAD(MAINPGM),DISP=SHR\n//G EXEC PGM=*.L.SYSLMOD\n",
            [("literal", "IEWL", "IEWL"), ("backref", "*.L.SYSLMOD", "MAINPGM")],
        ),
        (
            JOB + "//L EXEC PGM=IEWL\n//SYSLMOD DD DSN=&&GOSET(GO)\n//G EXEC PGM=*.L.SYSLMOD\n",
            [("literal", "IEWL", "IEWL")],  # a temporary load module
        ),
        (JOB + "//G EXEC PGM=*.L.SYSLMOD\n", []),
    ],
)
def test_jcl_names_the_program_of_a_step(jcl, programs):
    calls = extract_boundary("jcl", jcl)["calls"]
    assert [(c["form"], c["operand"], c["target"]) for c in calls] == programs
    assert all(set(c) == {"verb", "form", "operand", "target", "line"} for c in calls)


def test_jcl_two_values_of_one_procedure_symbol_name_no_program():
    proc = "//P PROC MOD=A\n//S EXEC PGM=&MOD\n// PEND\n"
    assert extract_boundary("jcl", JOB + proc + "//X EXEC P,MOD=B\n//Y EXEC P\n")["calls"] == []
    assert [c["target"] for c in extract_boundary("jcl", JOB + proc + "//X EXEC P,MOD=B\n")["calls"]] == ["B"]
