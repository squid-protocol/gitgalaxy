"""Mainframe readings for the per-file `class_start` / `func_start` declaration oracles (#11122, #11125).

The tree-sitter language pack has no grammar for these languages, so each is read by the repo's own statement reader (the
same readers `family_oracle_cobol/jcl/hlasm.py` use). Each reader is independent of the engine's regexes, which is what the
cells are scored against; it is not independent of the project. A reader that refuses a source returns None (the file is
reported unmatched, never scored as zero).

  cobol  func_start   a paragraph or section header in the PROCEDURE DIVISION, as the deterministic translator's parser reads it
         class_start  a PROGRAM-ID, CLASS-ID or INTERFACE-ID paragraph (a named compilation unit); FACTORY / OBJECT markers are not read
  jcl    func_start   an EXEC statement (a step, named or not)
         class_start  a JOB statement
  hlasm  func_start   `name CSECT|RSECT|START|DFHEIENT`, or an in-file macro's prototype
         class_start  `name DSECT` (a dummy section is the named storage mapping)
  bms    func_start   `name DFHMDI` (a map)
         class_start  `name DFHMSD` that is not the `TYPE=FINAL` closer (a mapset)
"""

from __future__ import annotations

import re

LANGUAGES = ("cobol", "jcl", "hlasm", "bms")
EXTS = {
    "cobol": (".cbl", ".cob", ".cobol"),
    "jcl": (".jcl", ".prc", ".proc"),
    "hlasm": (".asm", ".hlasm", ".mac"),
    "bms": (".bms", ".map"),
}
_COBOL_UNIT = re.compile(r"^\s*(?:PROGRAM-ID|CLASS-ID|INTERFACE-ID)\b", re.I)  # the name may sit on the next line
_SECTION_OPS = frozenset({"CSECT", "RSECT", "START", "DFHEIENT"})


def _cobol(text: str, family: str) -> int | None:
    from gitgalaxy.tools.cobol_to_java.det import source as SRC
    from gitgalaxy.tools.cobol_to_java.det import stmt as S

    try:
        lines = SRC.logical_lines(text.splitlines(), "family_oracle")
        if family == "class_start":
            return sum(1 for ln in lines if _COBOL_UNIT.match(ln.text))
        proc = S.parse(lines)
    except ImportError:
        raise
    except Exception:  # a refusal by name (national text, several programs, ...) is "no oracle for this program"
        return None
    return sum(1 for p in proc.paragraphs if not p.name.startswith("(") and p.line > 0)


def _jcl(text: str, family: str) -> int:
    from gitgalaxy.core import job_flow

    want = "EXEC" if family == "func_start" else "JOB"
    return sum(1 for _line, _name, op, _operands in job_flow._statements(text) if op == want)


def _statements(text: str):
    from gitgalaxy.tools.cobol_to_java.det import hlasm as H

    try:
        return H.statements(text)
    except ImportError:
        raise
    except Exception:  # continuation text before column 16: the reader refuses
        return None


def _hlasm(text: str, family: str) -> int | None:
    stmts = _statements(text)
    if stmts is None:
        return None
    total = 0
    want_prototype = False
    in_macro = False
    for s in stmts:
        if s.op == "MACRO":
            in_macro = want_prototype = True
            continue
        if want_prototype:  # the prototype statement names the macro
            want_prototype = False
            total += family == "func_start"
            continue
        if s.op == "MEND":
            in_macro = False
            continue
        if in_macro or not s.label:
            continue
        total += (s.op in _SECTION_OPS) if family == "func_start" else (s.op == "DSECT")
    return total


def _bms(text: str, family: str) -> int | None:
    stmts = _statements(text)
    if stmts is None:
        return None
    total = 0
    for s in stmts:
        if not s.label:
            continue
        if family == "func_start":
            total += s.op == "DFHMDI"
        else:
            total += s.op == "DFHMSD" and not re.search(r"\bTYPE=FINAL\b", s.operands, re.I)
    return total


def count(text: str, lang: str, family: str) -> int | None:
    """Declarations of `family` the reader sees in `text`, or None where it refuses the source."""
    if lang == "cobol":
        return _cobol(text, family)
    if lang == "jcl":
        return _jcl(text, family)
    if lang == "hlasm":
        return _hlasm(text, family)
    if lang == "bms":
        return _bms(text, family)
    raise ValueError(lang)
