#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Take the snapshot of the engine's languages that the docs show: site/docs/languages.json.

    python site/tools/docs_languages.py        # then run build_docs.py

Run it when the docs are published. It is a dated snapshot on purpose: nothing compares it with the engine, so a pull
request that changes a language rule does not have to touch the docs.

site/docs/gaps.yml says why a language has no rule for a family: missing, not checked, or not applicable.

For every language it records which structure the engine extracts, and for every keyword family whether there is a rule,
its measured score if it has one, and the words the rule looks for. The words come from the rule's own pattern.
The results for functions, calls and imports are the ones the language sheets publish.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import re._constants as sre
import re._parser as sre_parser
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "docs" / "languages.json"
GAPS = ROOT / "site" / "docs" / "gaps.yml"
WAVES = ROOT / "tests" / "extraction" / "keyword_depth" / "ledger" / "waves.json"
# The security scan reads every file for these with one shared rule (gitgalaxy/security/security_lens.py), and the
# detector skips any per-language rule (#5467), so no language lacks the family.
SHARED = "hardcoded_secrets"
sys.path.insert(0, str(ROOT))

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402
from gitgalaxy.standards.signal_contracts import CONTRACTS  # noqa: E402
from tests.tools import family_validity_chart as fvc  # noqa: E402
from tests.tools import language_sheets as sheets  # noqa: E402

NAMES = {
    "abap": "ABAP", "acs": "ACS", "agc_assembly": "Apollo Guidance Computer assembly", "batch": "Windows batch",
    "blp": "Blueprint", "bms": "BMS (CICS screens)", "clist": "CLIST", "cobol": "COBOL", "cpp": "C++",
    "csd": "CSD (CICS definitions)", "csharp": "C#", "css": "CSS", "csv": "CSV", "db2_sql": "Db2 SQL",
    "embedded_python": "MicroPython and CircuitPython", "fsharp": "F#", "glsl": "GLSL", "hcl": "HCL (Terraform)",
    "hlasm": "HLASM (IBM assembler)", "hlo": "HLO", "html": "HTML", "javascript": "JavaScript", "jcl": "JCL",
    "json": "JSON", "livecode": "LiveCode", "m4": "M4", "matlab": "MATLAB", "mlir": "MLIR", "objective-c": "Objective-C",
    "ocaml": "OCaml", "pbtxt": "Protobuf text", "php": "PHP", "plaintext": "Plain text", "pli": "PL/I",
    "postgresql": "PostgreSQL", "powershell": "PowerShell", "proto": "Protocol Buffers", "rexx": "REXX",
    "shell": "Shell (Bash)", "sqlite": "SQL (SQLite)", "td": "TableGen", "typescript": "TypeScript", "xml": "XML",
    "yaml": "YAML", "zscript": "ZScript",
}  # fmt: skip

# Marks where a pattern stops being fixed text. After PARTIAL the word goes on with letters we cannot name, so the piece
# next to it is not a whole word and is dropped.
BREAK, PARTIAL = "\0", "\1"
MAX_VARIANTS = 4000
WORD_RE = re.compile(r"[@#%$]?[A-Za-z_][\w.-]*(?: [A-Za-z_][\w.-]*)*[!?]?|[&|<>=!?*+^~:-]{1,3}")
NOT_WORDS = {"::", "::<", ":", "-", "=", "<", ">", "!", "+", "*", ".", "=>", "::="}

# Words a rule allows in front of a name. "return sqrt" says nothing that "sqrt" does not.
CONTEXT = frozenset(
    (
        "return",
        "else",
        "throw",
        "if",
        "await",
        "while",
        "in",
        "try",
        "and",
        "guard",
        "case",
        "yield",
        "echo",
        "print",
        "or",
        "not",
        "private",
        "protected",
        "public",
        "override",
        "virtual",
        "volatile",
        "const",
        "THEN",
        "ELSE",
        "DO",
    )
)


def _class_text(items: list[tuple[Any, Any]]) -> str:
    """One character class: the letter if it is one letter in either case, a space for blanks, else a break."""
    chars = [chr(v) for op, v in items if op is sre.LITERAL]
    if len(chars) == len(items):
        if len({c.lower() for c in chars}) == 1:
            return chars[-1]
        if all(c.isspace() for c in chars):
            return " "
        return PARTIAL if any(c.isalnum() for c in chars) else BREAK
    if all(v is sre.CATEGORY_SPACE or (op is sre.LITERAL and chr(v).isspace()) for op, v in items):
        return " "
    wordy = any(op in (sre.RANGE, sre.NEGATE) or v is sre.CATEGORY_WORD for op, v in items)
    return PARTIAL if wordy else BREAK


def _variants(parsed: Any) -> list[str]:
    """The fixed texts a parsed pattern can match, with break marks where it is not fixed."""
    out = [""]
    for op, arg in parsed:
        if op is sre.LITERAL:
            alts = [chr(arg)]
        elif op is sre.IN:
            alts = [_class_text(arg)]
        elif op is sre.BRANCH:
            alts = [text for branch in arg[1] for text in _variants(branch)]
        elif op is sre.SUBPATTERN:
            alts = _variants(arg[3])
        elif op is sre.ATOMIC_GROUP:
            alts = _variants(arg)
        elif op in (sre.MAX_REPEAT, sre.MIN_REPEAT, sre.POSSESSIVE_REPEAT):
            low, high, body = arg
            inner = _variants(body)
            if high == 1:
                alts = inner if low else ["", *inner]
            elif all(not text.strip(" ") for text in inner):
                alts = [" " if low else ""]
            else:
                alts = [PARTIAL if any(PARTIAL in text for text in inner) else BREAK]
        elif op in (sre.AT, sre.ASSERT, sre.ASSERT_NOT):
            alts = [""]
        else:
            alts = [PARTIAL if op is sre.ANY else BREAK]
        out = [a + b for a in out for b in alts][:MAX_VARIANTS]
    return out


def words(rule: Any) -> list[str]:
    """The words and symbols a rule looks for, in the order its pattern names them."""
    pattern = getattr(rule, "pattern", rule)
    if not isinstance(pattern, str):
        return []
    found: dict[str, None] = {}
    for raw in _variants(sre_parser.parse(pattern)):
        text = re.sub(" +", " ", raw)
        for m in WORD_RE.finditer(text):
            before, after = text[: m.start()][-1:], text[m.end() :][:1]
            word = m.group().strip(" ")
            if word[0].isalnum() or word[0] == "_":
                word = word.strip(".-")
            joined = PARTIAL in (before, after)
            if joined or word in NOT_WORDS or (len(word) == 1 and word not in "&|^~?"):
                continue
            found.setdefault(word)
    return [w for w in found if not (w.partition(" ")[0] in CONTEXT and w.partition(" ")[2] in found)]


def _gaps(has_rule: dict[str, set[str]]) -> dict[str, dict[str, dict[str, str]]]:
    """{language: {"missing": {family: construct}, "unchecked": {family: question}}}; what is in neither is N/A."""
    out: dict[str, dict[str, dict[str, str]]] = {lang: {"missing": {}, "unchecked": {}} for lang in has_rule}
    listed = yaml.safe_load(GAPS.read_text(encoding="utf-8"))
    stale = []
    for family in CONTRACTS:
        entry = listed.get(family, {})
        for kind in ("missing", "unchecked", "absent"):
            stale += [f"{family}.{lang}" for lang in entry.get(kind, ()) if family in has_rule[lang]]
        for lang, rules in has_rule.items():
            if not rules or family in rules or lang in entry.get("absent", ()):
                continue
            if lang in entry.get("missing", {}):
                out[lang]["missing"][family] = entry["missing"][lang]
            else:
                out[lang]["unchecked"][family] = entry.get("unchecked", {}).get(lang, "")
    if stale:
        raise SystemExit(f"gaps.yml lists cells that have a rule now; delete them: {stale}")
    return out


# What each kind of reference is, in the words the docs use.
CHECKED_BY = {
    "tree-sitter": "parser", "exact-parser": "parser", "analyser": "compiler", "answer-key": "list", "llm-read": "list",
}  # fmt: skip


def _results() -> dict[str, dict[str, Any]]:
    """{language: {functions|calls|imports: result}}. "n/a" is a question the language does not have; no entry is untested."""
    _, stats = sheets.load_all()
    out: dict[str, dict[str, Any]] = {}
    for lang, note in sheets.load_notes().items():
        for part in ("functions", "calls", "imports"):
            if sheets.not_applicable(part, note):
                out.setdefault(lang, {})[part] = "n/a"
    for part in ("functions", "calls", "imports"):
        for lang, s in stats[part].items():
            pair = dict(s.metrics)
            row = {"found": pair.get("recall"), "right": pair.get("precision"), "by": CHECKED_BY[s.method]}
            if s.method == "analyser":
                row.update(tool=s.reference, links=s.n)
            out.setdefault(lang, {})[part] = row
    return out


def snapshot() -> dict[str, Any]:
    _, languages, defined = fvc.engine_grid()
    cells, decoys, planted, model, blind = (
        fvc.load_baseline(), fvc.load_decoys(), fvc.load_planted(), fvc.load_model(), fvc.load_blind(),
    )  # fmt: skip

    def score(lang: str, family: str) -> int | None:
        """Percent, by the README chart's own order of evidence. None when nothing measures this rule in this language."""
        state, cell = fvc.cell_state(lang, family, defined, cells, decoys, planted, model, blind)
        state = fvc.tested_as(state, lang, family, decoys, planted, model, blind)
        if state == "scored":
            value = fvc.cell_score(cell) if (cell.get("n_oracle") or 0) >= fvc.SMALL_N else None
        elif state == "planted":
            value = planted[lang][family]["score"]
        elif state == "blind" and blind[lang][family]["counts"]:  # else only the whole family's total was kept
            value = fvc.blind_score(blind[lang][family])
        elif state == "model":
            return fvc.model_pct(model[lang][family])
        else:
            return None
        return None if value is None else int(100 * value)

    waves = {lang: int(n) for n, langs in json.loads(WAVES.read_text(encoding="utf-8")).items() for lang in langs}
    out: dict[str, Any] = {}
    for lang, spec in LANGUAGE_DEFINITIONS.items():
        rules = {
            k: v for k, v in (spec.get("rules") or {}).items() if v is not None and getattr(v, "pattern", "x") != ""
        }
        functions = "func_start" in rules
        found = {k: words(rules[k]) for k in CONTRACTS if k in rules and k != SHARED}
        if found:
            found[SHARED] = []
        out[lang] = {
            "name": NAMES.get(lang, lang.capitalize()),
            "wave": waves.get(lang, 3),
            "files": spec.get("extensions", [])[:4],
            "functions": functions,
            "types": "class_start" in rules,
            "calls": functions and "calls_out" in rules,
            "imports": "_dependency_capture" in rules,
            "families": {k: [score(lang, k) if lang in languages else None, w] for k, w in found.items()},
        }
    results = _results()
    for lang, v in out.items():
        v["results"] = results.get(lang, {})
    for lang, gaps in _gaps({lang: set(v["families"]) for lang, v in out.items()}).items():
        out[lang].update(gaps)
    out = dict(sorted(out.items(), key=lambda kv: kv[1]["name"].lower()))
    return {
        "date": dt.datetime.now(tz=ZoneInfo("America/Detroit")).date().isoformat(),
        "families": list(CONTRACTS),
        "languages": out,
    }


def main() -> int:
    data = snapshot()
    rows = [f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in data["languages"].items()]
    head = json.dumps({"date": data["date"], "families": data["families"]})[:-1]
    OUT.write_text(head + ', "languages": {\n' + ",\n".join(rows) + "\n}}\n", encoding="utf-8", newline="\n")
    print(f"{len(rows)} languages, {len(data['families'])} families")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
