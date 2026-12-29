# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Ada names that `calls_out_to` alone reads wrong (#10713).

`Name (X)` is a call, an array element or a type conversion, all spelled alike (RM 4.1.1, 4.6, 6.4). The unit or the
package around it says which: a bare name it declares as an object is an element, no call; one it declares as a type is
a conversion, a call to the name written (contract C3) that no function of another package answers.
A package prefix may be a local name too (`package U renames Util;`, `package Ints is new Lists (Integer);`):
the qualifier is recorded as the library unit it stands for.
The units a file names in its `use` clauses travel as `ADA_USED`: without one, a bare name never reaches a package.
"""

import re
from typing import Any

_NAME = r"[^\W\d]\w*"
_DOTTED = _NAME + r"(?:\s*\.\s*" + _NAME + r")*"
_LITERAL_OR_COMMENT = re.compile(r"""--[^\n]*|"[^"\n]*"|(?<![\w)])'[^\n]'""")
_ALIAS = re.compile(
    r"\bpackage\s+(" + _NAME + r")\s+(?:renames|is\s+new)\s+(" + _DOTTED + r")\s*(?=[;(]|\bwith\b)", re.I
)
# `A, B : [aliased] [constant] T`; `:=` assigns. A parameter association is `=>`, never `:`.
_OBJECT = re.compile(r"(?<![\w.'])(" + _NAME + r"(?:\s*,\s*" + _NAME + r"){0,40})\s*:(?!=)\s*(" + _NAME + r")?")
_NOT_AN_OBJECT = frozenset({"exception", "loop", "declare", "begin", "for", "while"})
_TYPE = re.compile(r"\b(?:sub)?type\s+(" + _NAME + r")\b", re.I)
_CALLABLE = re.compile(
    r"\A\s*:\s*(?:(?:constant|not\s+null)\s+)*access\s+(?:protected\s+)?(?:procedure|function)\b", re.I
)
_PACKAGE = re.compile(r"\bpackage\s+(?:body\s+)?(" + _DOTTED + r")\s+is\b(?!\s+(?:new|separate)\b)", re.I)
_RECORD = re.compile(r"\b(?:(end)\s+|(null) )?record\b", re.I)


_USE = re.compile(r"\buse\s+(?!type\b|all\b)(" + _DOTTED + r"(?:\s*,\s*" + _DOTTED + r")*)\s*;", re.I)
_RENAMED = re.compile(r"\brenames\s+(" + _DOTTED + r")", re.I)
ADA_USED = "@use"  # calls_out_receiver_types key: the units `use`d, and the names a renaming brings in as `=name`


def _blank(m: "re.Match[str]") -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def _without_records(text: str) -> str:
    """`text` with each `record .. end record` blanked; `null record` opens none."""
    out, start, done = [], None, 0
    for m in _RECORD.finditer(text):
        if m.group(1) and start is not None:
            out += [text[done:start], re.sub(r"[^\n]", " ", text[start : m.end()])]
            start, done = None, m.end()
        elif start is None and not m.group(1) and not m.group(2):
            start = m.start()
    return "".join(out) + text[done:]


def _depths(text: str) -> list[int]:
    out, depth = [], 0
    for ch in text:
        if ch == ")":
            depth -= 1
        out.append(depth)
        if ch == "(":
            depth += 1
    return out


def ada_declared_types(text: str) -> set[str]:
    """The types and subtypes `text` declares, casefolded."""
    return {m.group(1).casefold() for m in _TYPE.finditer(text)}


def ada_declared_objects(text: str, own_header: bool = False) -> set[str]:
    """The objects `text` declares, casefolded. A record's components are left out (only `R.Name` reaches
    one), and so are the parameters of a subprogram it only declares; with `own_header` the first parenthesis group
    is this unit's own parameter list, which counts."""
    text = _without_records(text)
    depths = _depths(text)
    header_end = -1
    if own_header:
        opened = re.compile(
            r"\A\s*(?:overriding\s+|not\s+overriding\s+)*(?:procedure|function)\s+[\w.\"]+\s*(\()?", re.I
        )
        m = opened.match(text)
        if m and m.group(1):
            header_end = next((i for i in range(m.end(), len(text)) if text[i] == ")" and depths[i] == 0), -1)
    names: set[str] = set()
    for m in _OBJECT.finditer(text):
        if _CALLABLE.match(text[m.end(1) : m.end(1) + 400]):
            continue  # `Doing : access procedure (..)`: applied, it is called
        if depths[m.start()] and not m.start() < header_end:
            continue
        if (m.group(2) or "").casefold() not in _NOT_AN_OBJECT:
            names.update(n.strip().casefold() for n in m.group(1).split(","))
    return names


def _aliases(text: str) -> dict[str, str]:
    """Local package name -> the unit it renames or instantiates; a name bound to two units is left out."""
    found: dict[str, set[str]] = {}
    for m in _ALIAS.finditer(text):
        found.setdefault(m.group(1).casefold(), set()).add(re.sub(r"\s+", "", m.group(2)))
    return {name: min(units) for name, units in found.items() if len(units) == 1}


def _own_level(text: str, library: bool = False) -> str:
    """`text` without the packages nested in it: what they declare is not directly visible outside. `library`: the
    first package is the file's own unit, whose declarations count."""
    first = _PACKAGE.search(text) if library else None
    out = text if first is None else text[: first.start()] + _blank(first) + text[first.end() :]
    while (m := _PACKAGE.search(out)) is not None:
        name = r"\s*\.\s*".join(re.escape(part.strip()) for part in m.group(1).split("."))
        end = re.compile(r"\bend\s+" + name + r"\s*;", re.I).search(out, m.end())
        stop = end.end() if end else m.end()
        out = out[: m.start()] + re.sub(r"[^\n]", " ", out[m.start() : stop]) + out[stop:]
    return out


def _called_as_statement(name: str, block: str) -> bool:
    """`Visit (Node);`: a statement that only applies a name is a call (RM 5.1), whatever declares the name."""
    head = r"(?:;|\b(?:begin|then|else|loop|do|declare|is)\b|=>|>>)\s*"
    for m in re.finditer(head + re.escape(name) + r"\s*\(", block, re.I):
        depth = 1
        for i in range(m.end(), len(block)):
            depth += (block[i] == "(") - (block[i] == ")")
            if not depth:
                if block[i + 1 :].lstrip().startswith(";"):
                    return True
                break
    return False


def _only_in_own_declaration(name: str, sat: Any, text: str) -> bool:
    """`Enter : Guard (Enter (Path));`: every `name (` of the unit is in the declaration of the object `name`."""
    block = text[sat["start_idx"] : sat["end_idx"]]
    uses = list(re.finditer(r"(?<![\w.])" + re.escape(name) + r"\s*\(", block, re.I))
    own = re.compile(r"(?:\A|\b(?:is|declare)\s)\s*" + re.escape(name) + r"\s*:(?!=)", re.I)
    return bool(uses) and all(own.search(block[block.rfind(";", 0, m.start()) + 1 : m.start()]) for m in uses)


def _used(text: str, aliases: dict[str, str]) -> str:
    """`ADA_USED`: every unit a `use` clause of the file names, a local package as the unit it stands for."""
    out = {"=" + m.group(1).rpartition(".")[2].strip().casefold() for m in _RENAMED.finditer(text)}
    for m in _USE.finditer(text):
        for unit in m.group(1).split(","):
            head, dot, rest = re.sub(r"\s+", "", unit).partition(".")
            out.add((aliases.get(head.casefold(), head) + dot + rest).casefold())
    return " ".join(sorted(out))


def ada_call_pass(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass`: drops the elements and conversions, and names each package alias's unit."""
    calling = [s for s in sats if s.get("calls_out_to") and isinstance(s.get("start_idx"), int)]
    if not calling:
        return
    text = _LITERAL_OR_COMMENT.sub(_blank, code)
    aliases = _aliases(text)
    used = _used(text, aliases)
    spans = sorted(
        {(s["start_idx"], s["end_idx"]) for s in sats if isinstance(s.get("start_idx"), int) and s.get("end_idx")}
    )
    defined = {str(s.get("name") or "").casefold() for s in sats}

    def own_text(start: int, end: int) -> str:
        """`text[start:end]` without the units nested in it."""
        out = text[start:end]
        for a, b in spans:
            if start <= a and b <= end and (a, b) != (start, end):
                out = out[: a - start] + re.sub(r"[^\n]", " ", out[a - start : b - start]) + out[b - start :]
        return out

    levels = {span: _own_level(own_text(*span)) for span in spans}
    held = {span: ada_declared_objects(level, own_header=True) for span, level in levels.items()}
    held_types = {span: ada_declared_types(level) for span, level in levels.items()}
    library = _own_level(own_text(0, len(text)), library=True)
    outer_types, outer = ada_declared_types(library), ada_declared_objects(library)
    for sat in calling:
        qualifiers = sat.setdefault("calls_out_qualifiers", {})
        sat.setdefault("calls_out_receiver_types", {})[ADA_USED] = used
        data, types = set(outer), set(outer_types)
        for a, b in spans:
            if a <= sat["start_idx"] and sat["end_idx"] <= b:
                data |= held[(a, b)]
                types |= held_types[(a, b)]
        data -= defined
        types -= defined
        for callee in list(sat["calls_out_to"]):
            seen = qualifiers.get(callee)
            if seen is None:
                continue
            is_data = (
                callee.casefold() in data
                and not _only_in_own_declaration(callee, sat, text)
                and not _called_as_statement(callee, text[sat["start_idx"] : sat["end_idx"]])
            )
            kept = [q for q in seen if q or not is_data]
            if not kept:
                sat["calls_out_to"].remove(callee)
                del qualifiers[callee]
                continue
            renamed = []
            for q in kept:
                head, dot, rest = q.partition(".")
                renamed.append(aliases.get(head.casefold(), head) + dot + rest)
            if callee.casefold() in types:
                renamed = ["<expr>" if q == "" else q for q in renamed]
            qualifiers[callee] = list(dict.fromkeys(renamed))
