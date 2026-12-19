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
  csd    func_start   a `DEFINE TRANSACTION(...)` statement (comments blanked)
         class_start  a `DEFINE PROGRAM(...)` statement
  rexx   func_start   a `::ROUTINE` or `::METHOD` directive, or a label (`name:` opening a statement; comments and strings blanked)
         class_start  a `::CLASS` directive
  abap   func_start   a `METHOD`, `FORM`, `FUNCTION` or `MODULE` statement (comments and literals blanked; `METHODS` is a declaration)
         class_start  `CLASS x DEFINITION` or `INTERFACE x` that is not `DEFERRED` / `LOAD`; `CLASS x IMPLEMENTATION` is not a new type
  pli    func_start   a `;`-terminated statement that is `label: ... PROC[EDURE]` (comments and strings blanked)
         class_start  a `DEFINE STRUCTURE` or `DEFINE ORDINAL` statement (a `DEFINE ALIAS` is not a new type)
"""

from __future__ import annotations

import re

LANGUAGES = ("cobol", "jcl", "hlasm", "bms", "csd", "rexx", "pli", "abap")
EXTS = {
    "cobol": (".cbl", ".cob", ".cobol"),
    "jcl": (".jcl", ".prc", ".proc"),
    "hlasm": (".asm", ".hlasm", ".mac"),
    "bms": (".bms", ".map"),
    "csd": (".csd",),
    "rexx": (".rexx", ".rex", ".exec", ".cmd"),
    "pli": (".pli", ".pl1"),
    "abap": (".abap",),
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


def _blank(text: str, *, line_comment: str | None = None, strings: bool = True) -> str:
    """`text` with block comments, an optional line comment and quoted strings turned to spaces (newlines kept)."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        two = text[i : i + 2]
        if two == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
        elif line_comment and text.startswith(line_comment, i):
            end = text.find("\n", i)
            end = n if end < 0 else end
        elif strings and text[i] in "'\"":
            end = i + 1
            while end < n and text[end] != text[i] and text[end] != "\n":
                end += 1
            end = min(end + 1, n)
        else:
            out.append(text[i])
            i += 1
            continue
        out.append(re.sub(r"[^\n]", " ", text[i:end]))
        i = end
    return "".join(out)


_CSD_DEFINE = re.compile(r"\bDEFINE\s+(PROGRAM|TRANSACTION)\s*\(", re.I)
_REXX_DIRECTIVE = re.compile(r"^[ \t]*::[ \t]*(CLASS|ROUTINE|METHOD)\b", re.I | re.M)
_REXX_LABEL = re.compile(r"^[ \t]*[A-Za-z0-9_@#$!?.]+[ \t]*:(?!:)", re.M)
_PLI_PROC = re.compile(r"^\s*(?:[\w@#$]+\s*:\s*)+PROC(?:EDURE)?\b", re.I)
_PLI_TYPE = re.compile(r"^\s*DEFINE\s+(?:STRUCTURE|ORDINAL)\b", re.I)


def _csd(text: str, family: str) -> int:
    lines = [("" if ln.lstrip().startswith("*") else ln) for ln in text.splitlines()]
    want = "TRANSACTION" if family == "func_start" else "PROGRAM"
    return sum(m.group(1).upper() == want for m in _CSD_DEFINE.finditer(_blank("\n".join(lines), strings=False)))


def _rexx(text: str, family: str) -> int:
    body = _blank(text, line_comment="--")
    kinds = [m.group(1).upper() for m in _REXX_DIRECTIVE.finditer(body)]
    if family == "class_start":
        return kinds.count("CLASS")
    return len(kinds) - kinds.count("CLASS") + sum(1 for _ in _REXX_LABEL.finditer(body))


_PLI_SEQUENCE = re.compile(r"(?<=.{72})\d{8}[ \t]*$", re.M)


def _pli(text: str, family: str) -> int:
    """Statements split on `;`; the margin sequence numbers (columns 73-80) are blanked first, or they lead the next one."""
    pattern = _PLI_PROC if family == "func_start" else _PLI_TYPE
    body = _blank(_PLI_SEQUENCE.sub("", text.replace("\r", "")))
    return sum(1 for stmt in body.split(";") if pattern.match(stmt))


_ABAP_FUNC = re.compile(r"^\s*(?:METHOD|FORM|FUNCTION|MODULE)\s+[^\s.,:]+", re.I)
_ABAP_CLASS = re.compile(r"^\s*(?:CLASS\s+[^\s.,:]+\s+DEFINITION|INTERFACE\s+[^\s.,:]+)(?!\w)", re.I)
_ABAP_FORWARD = re.compile(r"\b(?:DEFERRED|LOAD)\b", re.I)


def _abap_blank(text: str) -> str:
    """ABAP source with `*` column-1 comment lines, `"` comments and the `'` / backtick / `|` literals turned to spaces."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if (ch == "*" and (i == 0 or text[i - 1] == "\n")) or ch == '"':  # a column-1 `*` line or a `"` tail
            end = text.find("\n", i)
            end = n if end < 0 else end
        elif ch in "'`|":
            end = i + 1
            while end < n and text[end] != ch and text[end] != "\n":
                end += 1
            end = min(end + 1, n)
        else:
            out.append(ch)
            i += 1
            continue
        out.append(re.sub(r"[^\n]", " ", text[i:end]))
        i = end
    return "".join(out)


def _abap(text: str, family: str) -> int:
    """Statements split on `.`; each is tested at its start."""
    total = 0
    for stmt in _abap_blank(text.replace("\r", "")).split("."):
        if family == "func_start":
            total += bool(_ABAP_FUNC.match(stmt))
        else:
            total += bool(_ABAP_CLASS.match(stmt)) and not _ABAP_FORWARD.search(stmt)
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
    if lang == "csd":
        return _csd(text, family)
    if lang == "rexx":
        return _rexx(text, family)
    if lang == "pli":
        return _pli(text, family)
    if lang == "abap":
        return _abap(text, family)
    raise ValueError(lang)
