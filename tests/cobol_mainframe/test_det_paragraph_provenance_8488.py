"""det maps every COBOL paragraph to the Java method that holds it, in every style (#8488).

The class: paragraph -> method provenance (`stats["paragraph_methods"]`) is complete for every input shape det accepts.
A paragraph has its own method and `/** NAME. */` Javadoc, or (structured style, PERFORMed once, #10911) a `// NAME`
marker inside the method it maps to, or (structured style, no path reaches it, #10900) it is in
`stats["unreached_paragraphs"]` and named in `runAll`'s comment. The shapes: dispatch / structured style, GO TO programs, PERFORM THRU, sections,
`*-EXIT` stubs, reserved-word names and a real CardDemo program.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det.inline import inlined_names

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from translation_fidelity import pair_program, parse_cobol_paragraphs, parse_java_methods

HEAD = (
    "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DEMO01.\n       DATA DIVISION.\n"
    "       WORKING-STORAGE SECTION.\n       01 WS-X PIC 9(4) VALUE 0.\n       PROCEDURE DIVISION.\n"
)

SHAPES = {
    "plain": (
        (
            "       0000-MAIN.\n           PERFORM 1100-SCREEN-INIT\n           PERFORM 1200-SETUP-VARS\n"
            "           PERFORM 1200-EXIT\n           GOBACK.\n"
            "       1100-SCREEN-INIT.\n           MOVE 1 TO WS-X.\n"
            "       1200-SETUP-VARS.\n           ADD 2 TO WS-X.\n"
            "       1200-EXIT.\n           EXIT.\n"
        ),
        ["0000-MAIN", "1100-SCREEN-INIT", "1200-SETUP-VARS", "1200-EXIT"],
    ),
    "goto": (
        (
            "       0000-MAIN.\n           GO TO 2000-NEXT.\n"
            "       1000-SKIPPED.\n           MOVE 9 TO WS-X.\n"
            "       2000-NEXT.\n           ADD 1 TO WS-X\n           GOBACK.\n"
        ),
        ["0000-MAIN", "1000-SKIPPED", "2000-NEXT"],
    ),
    "thru": (
        (
            "       0000-MAIN.\n           PERFORM 1000-A THRU 1000-EXIT\n           GOBACK.\n"
            "       1000-A.\n           ADD 1 TO WS-X.\n"
            "       1000-B.\n           ADD 2 TO WS-X.\n"
            "       1000-EXIT.\n           EXIT.\n"
        ),
        ["0000-MAIN", "1000-A", "1000-B", "1000-EXIT"],
    ),
    "sections": (
        (
            "       MAIN-SEC SECTION.\n       0000-MAIN.\n           PERFORM WORK-SEC\n           GOBACK.\n"
            "       WORK-SEC SECTION.\n       1000-A.\n           ADD 1 TO WS-X.\n"
            "       1000-B.\n           ADD 2 TO WS-X.\n"
        ),
        ["MAIN-SEC", "0000-MAIN", "WORK-SEC", "1000-A", "1000-B"],
    ),
    "reserved_names": (
        (
            "       0000-MAIN.\n           PERFORM CLASS\n           PERFORM STORE\n           GOBACK.\n"
            "       CLASS.\n           ADD 1 TO WS-X.\n"
            "       STORE.\n           ADD 2 TO WS-X.\n"
        ),
        ["0000-MAIN", "CLASS", "STORE"],
    ),
}


def _translate(tmp_path: Path, body: str, style: str):
    cbl = tmp_path / "DEMO01.cbl"
    cbl.write_text(HEAD + body)
    res = P.translate(cbl, [], "public class Demo01Service {}", "com.example", [], None, style, True, True)
    return cbl, res


def _method_body(java: str, method: str) -> str:
    m = re.search(rf"private (?:void|int) {re.escape(method)}\(\) \{{\n(.*?)\n    \}}\n", java, re.S)
    assert m, method
    return m.group(1)


def _inlined(java: str, pmap: dict[str, str]) -> set[str]:
    """The paragraphs with no method of their own, after checking each one's marker in the method it maps to."""
    own = {p for p in pmap if f"/** {p}. */" in java}
    for para in set(pmap) - own:
        assert para in inlined_names(_method_body(java, pmap[para])), para
    methods = [pmap[p] for p in own]
    assert len(methods) == len(set(methods)), "two paragraphs share a method"
    assert set(pmap.values()) == set(methods), "a method belongs to no paragraph"
    return set(pmap) - own


def _unreached(res: P.Result) -> set[str]:
    """The paragraphs left out, after checking that the Java names each one."""
    gone = res.stats.get("unreached_paragraphs", [])
    notes = re.findall(r"^ +//   (.*)$", _method_body(res.java, "runAll"), re.M) if gone else []
    assert set(gone) <= set(", ".join(notes).replace(",,", ",").split(", ")), gone
    assert not set(gone) & set(res.stats["paragraph_methods"])
    return set(gone)


@pytest.mark.parametrize("style", ["structured", "dispatch"])
@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_every_paragraph_has_a_method_or_a_marker_in_one(tmp_path: Path, shape: str, style: str) -> None:
    body, expected = SHAPES[shape]
    _, res = _translate(tmp_path, body, style)
    pmap = res.stats["paragraph_methods"]
    # the map holds the real paragraphs; a section header may or may not be one, but no real paragraph is lost
    real = [n for n in expected if not n.endswith("-SEC")]
    gone = _unreached(res)
    assert set(real) <= set(pmap) | gone
    assert style == "structured" or not gone
    inlined = _inlined(res.java, pmap)
    assert style == "structured" or not inlined
    for meth in pmap.values():
        assert re.search(rf"private (?:void|int) {re.escape(meth)}\(\)", res.java), meth


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_the_map_names_the_same_paragraphs_in_both_styles(tmp_path: Path, shape: str) -> None:
    body, _ = SHAPES[shape]
    _, s = _translate(tmp_path, body, "structured")
    _, d = _translate(tmp_path, body, "dispatch")
    assert {*s.stats["paragraph_methods"], *_unreached(s)} == set(d.stats["paragraph_methods"])


def test_structured_javadoc_pairs_back_to_cobol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-inline")  # an inlined paragraph has no method to pair with
    body, _ = SHAPES["plain"]
    cbl, res = _translate(tmp_path, body, "structured")
    java_file = tmp_path / "Demo01Service.java"
    java_file.write_text(res.java)
    pairs = pair_program(parse_cobol_paragraphs(cbl), parse_java_methods(java_file))
    assert {p.cobol_para for p in pairs} == {"0000-MAIN", "1100-SCREEN-INIT", "1200-SETUP-VARS"}
    assert all(p.matched_by == "javadoc" for p in pairs)


def _carddemo(name: str) -> Path | None:
    root = os.environ.get("GITGALAXY_MAINFRAME_CORPORA")
    if not root:
        return None
    p = Path(root) / "aws-mainframe-modernization-carddemo" / "app" / "cbl" / name
    return p if p.exists() else None


@pytest.mark.parametrize("name", ["COACTVWC.cbl", "COCRDLIC.cbl"])
def test_carddemo_program_keeps_every_paragraph(name: str) -> None:
    cbl = _carddemo(name)
    if cbl is None:
        pytest.skip("CardDemo corpus not available")
    app = cbl.parent.parent
    dirs = [d for d in (app / "cpy", app / "cpy-bms") if d.exists()]
    res = P.translate(cbl, dirs, "public class S {}", "x", [], None, "structured", True, True)
    pmap = res.stats["paragraph_methods"]
    declared = [p.name for p in parse_cobol_paragraphs(cbl)]
    assert declared
    assert set(declared) <= set(pmap) | _unreached(res), "a COBOL paragraph has no method (dropped)"
    _inlined(res.java, pmap)
