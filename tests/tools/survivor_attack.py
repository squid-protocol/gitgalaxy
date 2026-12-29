#!/usr/bin/env python3
"""Attack a surviving det-port mutant before excusing it (#4628).

A survivor means no test tells the mutant from the port. That is a claim about the TESTS until shown otherwise, so the
first move is an input that kills it, not a verdict. This tool makes the attack one command and leaves the record
`det_mutation.py state` asks for.

    python tests/tools/survivor_attack.py next [CASE ...] [--limit 20]        # the likeliest wrong verdicts first
    python tests/tools/survivor_attack.py facts CASE --work DIR               # what the port and the COBOL settle
    python tests/tools/survivor_attack.py packet CASE ID --work DIR           # everything needed to attack one mutant
    python tests/tools/survivor_attack.py try CASE ID[,ID...] --inputs F.json --work DIR   # run the attack
        [--as SIBLING]                                                        # ... entering it as a sibling case does
    python tests/tools/survivor_attack.py lint [CASE ...]                     # stated reasons that are not reasons

`facts` and `try` write DIR/attempts.json; `det_mutation.py state CASE TRIAGE.json --attempts DIR/attempts.json` refuses
an `equivalent` / `unreachable` verdict with no attempt behind it. The model proposes inputs and never an expected
result: the COBOL oracle decides, as in tests/tools/strengthen.py.

A CALL or CICS case's inputs are CALLs or scenarios, and the trial case holds only the new ones. A batch case is one
job step, so its inputs change that step (BATCH_FORMAT): a new record of an input dataset, new values for a `@generate`
dataset's fields, another SYSIN or PARM, or a fault run. The trial is the committed step with those changes; a mutant
it kills is told apart by them, since the committed step already ran it and saw nothing.

`try` proves the case's det port on the new inputs alone, then each mutant on the same inputs:
  killed      the port is equal and the mutant differs: the input belongs in case.json;
  survived    both are equal: this input did not separate them;
  port-differs the port itself differs from the COBOL on the input: a real translator or harness finding, stop and report;
  refused     the oracle refused the input, or an injected fault never fired: no information, try another;
  stillborn   the mutant does not compile.

Runs on the box, never in CI: a proof is one Docker oracle and one JVM. Reading a stated verdict needs nothing else.
"""

from __future__ import annotations

import argparse
import collections
import functools
import json
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import det_mutation as dm  # noqa: E402
import job_cores  # noqa: E402

CONTEXT = 15  # lines of Java each side of the mutant
ENTRY_POINTS = ("runTask", "runProgram", "runBatch", "handleTransaction", "handleLink", "handleCall", "main")
# what each shape of Java line usually needs: the first thing to try
HINTS = (
    (re.compile(r"eibresp|respond|\bresp\b", re.I),
     "A response store: plan a `faults` entry so a command answers a condition, then look for a later IF on the value."),
    (re.compile(r"linkArea|caBack|\braw\b|commarea", re.I),
     ("COMMAREA bytes: the program can be entered by XCTL or LINK from another program. Try a `{\"hex\": ...}` field "
      "value and a longer or shorter area than the layout.")),
    (re.compile(r'"[^"]*"\.|\.contains|indexOf|tally|inspect', re.I),
     "A text scan: try a value that holds the searched text. Install values such as URIMAP paths are inputs too."),
    (re.compile(r"\bif\b|\bwhile\b"),
     "A condition: find the boundary value that makes the original and the mutant take different branches."),
    (re.compile(r"length|\blen\b|maxlength", re.I),
     "A length: try exactly the limit, one over it, and empty."),
)  # fmt: skip
_METHOD = re.compile(r"(?m)^    (?:public|private|protected)[^;{=\n]*?\b(\w+)\(")
_CALL = re.compile(r"(?:\b(\w+)\.)?\b(\w+)\s*\(")  # (receiver, name)
_METHOD_REF = re.compile(r"\bthis::(\w+)")
_CONSTANT = re.compile(r"\bstatic final [\w<>\[\], ]+\s+(\w+)\s*=")


# ---- what the port itself settles -------------------------------------------------------------------------------
def methods(text: str) -> dict[str, list[tuple[int, int]]]:
    """{method name: [(first line, last line), ...]}: every overload, from each signature to its closing brace."""
    import mutation as mu

    mask, _ = mu.code_mask(text)
    out: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
    for m in _METHOD.finditer(text):
        at = next((k for k in range(m.end(), len(text)) if mask[k] and text[k] == "{"), None)
        if at is None or text.find(";", m.end(), at) != -1:
            continue
        depth, end = 0, at
        for k in range(at, len(text)):
            if mask[k] and text[k] == "{":
                depth += 1
            elif mask[k] and text[k] == "}":
                depth -= 1
                if depth == 0:
                    end = k
                    break
        out[m.group(1)].append((text.count("\n", 0, m.start()) + 1, text.count("\n", 0, end) + 1))
    return dict(out)


def enclosing(spans: dict[str, list[tuple[int, int]]], line: int) -> str | None:
    return next((n for n, ss in spans.items() for a, b in ss if a <= line <= b), None)


def live_methods(text: str) -> set[str]:
    """The methods any entry point of the program reaches, following calls by name (an overload counts as its name,
    so this errs toward live). The roots are the program's entry points, every public method included: code a test
    never calls is not dead code. That is the difference between `unreachable` and a case gap."""
    spans = methods(text)
    lines = text.splitlines()
    body = {n: "\n".join("\n".join(lines[a - 1 : b]) for a, b in ss) for n, ss in spans.items()}
    public = {m.group(1) for m in _METHOD.finditer(text) if m.group(0).lstrip().startswith("public")}
    # an override and a `this::name` reference are called by the runtime, never by name in the port (#9630)
    called_back = {
        m.group(1) for m in _METHOD.finditer(text) if text[: m.start()].rstrip().endswith("@Override")
    } | set(_METHOD_REF.findall(text))
    live = {n for n in spans if n in ENTRY_POINTS or n in public or n in called_back}
    todo = list(live)
    while todo:
        for receiver, name in _CALL.findall(body.get(todo.pop(), "")):
            # `Cobol.store(` is the runtime's method, not the port's private store(): a capitalised receiver is a
            # class. Any other receiver counts, so an unsure call keeps a method live
            if name in spans and name not in live and not receiver[:1].isupper():
                live.add(name)
                todo.append(name)
    return live


def line_holds(text: str, mutant: dict[str, Any]) -> bool:
    """Whether the port still has the mutant's `before` on its line. A fact read about a line it no longer has would be
    about other code, so it settles nothing (#11660)."""
    lines, at = text.splitlines(), int(mutant.get("line") or 0) - 1
    before = str(mutant.get("before") or "").strip()
    return bool(before) and 0 <= at < len(lines) and lines[at].strip() == before


def port_fact(text: str, mutant: dict[str, Any], kind: str | None = None) -> dict[str, str] | None:
    """What the port's text alone settles about a mutant, or None. `result` is one of `dm.ATTACK_SETTLED`. `kind` is the
    case's kind (case.json): a few facts hold only for one kind of entry point (#11612). A port that no longer has
    the mutant's line (`line_holds`) settles nothing."""
    if not line_holds(text, mutant):
        return None
    spans = methods(text)
    if kind == "cics" and (rc := return_code_unread(text, spans, mutant)):
        return rc
    if kind == "call" and (alone := standalone_entry(text, spans, mutant)):
        return alone
    owner = enclosing(spans, int(mutant["line"]))
    if owner and owner not in live_methods(text):
        return {"result": "no-entry-path", "fact": f"{owner}() is reached from no entry point of the program"}
    constant = _CONSTANT.search(mutant.get("before") or "")
    if constant and len(re.findall(rf"\b{re.escape(constant.group(1))}\b", text)) == 1:
        return {"result": "constant-unused", "fact": f"{constant.group(1)} is declared and never read"}
    for infra in (
        local_unread,
        local_assign_unread,
        never_populated,
        store_dominates_read,
        subfield_unset,
        zero_image_read,
        zero_offset,
        dead_after_throw,
        flow_plumbing,
        perform_plumbing,
        paragraph_count_unread,
        annotation_text,
        inert_image,
        entry_fill,
        cobol_store_dominated,
        map_length_scale,
        goto_flag_bit,
        return_area_cut,
        eib_resp_unread,
        eib_calen_unread,
        commarea_size_unread,
        caback_noop,
        caback_after_end,
        return_tail_deleted,
        caback_commarea_unwritten,
        cached_store_dead,
        cached_wide_truncated,
        pack_spill_unread,
        pack_neighbor_overwrite,
        pack_overwritten,
        pack_constant_field,
        pack_synced_delete,
        put_text_longer,
        unpack_longer_unread,
        output_only_arg,
        put_binary_layout,
        subscript_one_stride,
        refusal_text,
        exception_ctor,
    ):
        fact = infra(text, spans, mutant)
        if fact:
            return fact
    return None


_HANDLE_CALL = re.compile(r"\bpublic int handleCall\(\s*([^)]*?)\s*\)")


def standalone_entry(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A mutant in runProgram() of a CALLed program that takes a USING item (#11664): a run as a main program has no
    caller to give the LINKAGE item storage, so no COBOL run stands behind it. Only for a `call` case, and only when
    handleCall takes an argument and nothing in the port names runProgram but its own declaration."""
    if enclosing(spans, int(mutant["line"])) != "runProgram":
        return None
    entry = _HANDLE_CALL.search(text)
    if not entry or not entry.group(1) or len(re.findall(r"\brunProgram\b", text)) != 1:
        return None
    return {
        "result": "standalone-entry",
        "fact": f"runProgram() has no caller: the program takes {entry.group(1)} by USING and is entered through handleCall",
    }


# ---- generated infrastructure the port's text settles (#7955): four shapes, each conservative (any doubt -> None) ----
_PUT = re.compile(r'^\s*(\w+)\.put\("[^"]*", Cobol\.text\(\w+, CS\)\);\s*$')
_CLEAR = re.compile(r"^\s*(\w+)\.clear\(\);\s*$")
_STORE = re.compile(r"^\s*(f\d+_\w+) = -?\w+L?;\s*$")
_SUBFIELDS = re.compile(r'DetCics\.subfields\((\w+), "(\w+)", (\w+), (\w+), (\w+), (\w+), CS\);')
_FIELD_LINE = re.compile(r"^\s*private final Field (\w+) = Field\.(\w+)\((\w+), (\d+), (\d+)")
_LITERAL = re.compile(r'"[^"]*"')
_MAP_USES = r"\.(?:get|clear|containsKey|isEmpty|size)\("


def _comment_or(pattern: re.Pattern[str] | None, after: str) -> bool:
    """The mutant's line is deleted (commented out) or still has the shape `pattern` recognises."""
    a = after.strip()
    return a.startswith("/*") or (pattern is not None and pattern.match(after) is not None)


def _span(spans: dict[str, list[tuple[int, int]]], line: int) -> tuple[int, int] | None:
    return next(((a, b) for ss in spans.values() for a, b in ss if a <= line <= b), None)


def _word(name: str, line: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", line) is not None


def local_unread(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """`valuesN.put("X", Cobol.text(f, CS));` into a local map the rest of its method never reads or passes on (the
    MAPONLY send ignores its field values): the line changes nothing any input sees."""
    m = _PUT.match(mutant.get("before") or "")
    where = _span(spans, int(mutant["line"]))
    if not m or not where or not _comment_or(_PUT, mutant.get("after") or ""):
        return None
    var = m.group(1)
    body = text.splitlines()[where[0] - 1 : where[1]]
    decl = re.compile(rf"java\.util\.Map<[^>]*>\s+{var}\s*=")
    if not any(decl.search(ln) for ln in body):
        return None
    if any(_word(var, ln) and not decl.search(ln) and not (_PUT.match(ln) and _PUT.match(ln).group(1) == var) for ln in body):  # type: ignore[union-attr]  # fmt: skip
        return None
    return {
        "result": "local-unread",
        "fact": f"{var} is a local map only ever put into: nothing reads it or passes it on",
    }


_CX_ASSIGN = re.compile(r"^\s*(calen)\s*=\s*cx\(\s*\w+\s*,\s*\d+\s*\)\s*;\s*$")


def local_assign_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`calen = cx(task, N);` whose local `calen` is never read after `at` in its method before being overwritten or returning."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    m = _CX_ASSIGN.match(before)
    at = int(mutant["line"])
    where = _span(spans, at)
    if not m or not where or not _comment_or(_CX_ASSIGN, after):
        return None
    var = m.group(1)
    lines = text.splitlines()
    decl = re.compile(rf"\bint\s+{var}\b")
    if not any(decl.search(ln) for ln in lines[where[0] - 1 : at]):
        return None
    depth = _depth_starts(text)
    base_depth = depth[at - 1]
    for s in range(at + 1, where[1] + 1):
        ln = lines[s - 1]
        if depth[s - 1] <= base_depth and _CX_ASSIGN.match(ln) and "->" not in ln:
            return {
                "result": "local-unread",
                "fact": f"local {var} at line {at} is overwritten at line {s} before any read",
            }
        if _word(var, ln):
            return None
    return {
        "result": "local-unread",
        "fact": f"local {var} assigned at line {at} is never read in the rest of its method",
    }


def never_populated(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`X.clear();` or `X.get("lit")` on a map field nothing ever puts into (no HANDLE CONDITION / READ UPDATE in the
    program): an empty map clears to empty and answers null for any key."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    clear = _CLEAR.match(before)
    if clear:
        var, shape = clear.group(1), None
    else:
        got = re.search(r'\b(\w+)\.get\("[^"]*"\)', before)
        if not got or _LITERAL.sub('""', before) != _LITERAL.sub('""', after):
            return None  # only the key literal may differ
        var, shape = got.group(1), True
    if shape is None and not _comment_or(None, after):
        return None
    decl = re.compile(rf"^\s*private final java\.util\.Map<[^>]*>\s+{var}\s*=\s*new java\.util\.\w+<>\(\);")
    lines = text.splitlines()
    if sum(1 for ln in lines if decl.match(ln)) != 1:
        return None
    for ln in lines:
        if decl.match(ln):
            continue
        for hit in re.finditer(rf"\b{var}\b", ln):
            if not re.match(_MAP_USES, ln[hit.end() :]):
                return None
    return {"result": "never-populated", "fact": f"{var} is a map nothing puts into: clear() and get() see it empty"}


def _depth_starts(text: str) -> list[int]:
    """The brace depth at the start of each line (code only: strings and comments do not count)."""
    import mutation as mu  # noqa: PLC0415

    mask, _ = mu.code_mask(text)
    out, depth = [], 0
    for ln_start, ln in zip(_line_starts(text), text.splitlines(), strict=False):
        out.append(depth)
        for k, ch in enumerate(ln):
            if mask[ln_start + k] and ch == "{":
                depth += 1
            elif mask[ln_start + k] and ch == "}":
                depth -= 1
    return out


def _line_starts(text: str) -> list[int]:
    starts, at = [], 0
    for ln in text.splitlines(keepends=True):
        starts.append(at)
        at += len(ln)
    return starts


def store_dominates_read(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`NAME = literal;` (an initialiser) of a primitive scalar field whose every read sits in a method that stores NAME
    first, at the top level of its body, in a line the mutant does not touch: the initial value is never read."""
    m = _STORE.match(mutant.get("before") or "")
    if not m or not _comment_or(_STORE, mutant.get("after") or ""):
        return None
    name, at = m.group(1), int(mutant["line"])
    lines = text.splitlines()
    decl = re.compile(rf"^\s*private (?:long|int|short|byte|double|boolean) {name};")
    if sum(1 for ln in lines if decl.match(ln)) != 1:
        return None
    depth = _depth_starts(text)
    stores, reads = [], []
    for i, ln in enumerate(lines, 1):
        if not _word(name, ln) or decl.match(ln):
            continue
        store = re.match(rf"^\s*{name} = ", ln)
        (stores if store else reads).append(i)
        if store and len(re.findall(rf"\b{name}\b", ln)) > 1:
            reads.append(i)  # the right-hand side reads it too
    for r in reads:
        where = _span(spans, r)
        if not where or "->" in lines[r - 1]:
            return None
        if not any(where[0] < s < r and s != at and depth[s - 1] == 2 and "->" not in lines[s - 1] for s in stores):
            return None
    return {"result": "store-dominates-read", "fact": f"every read of {name} follows a top-level store of it in its own method; the initial value is never read"}  # fmt: skip


def _field_bytes(kind: str, size: int) -> int | None:
    """Bytes a Field declaration covers: `size` is the length (alphanumeric / group / zoned), digits (binary / packed)."""
    if kind in ("alphanumeric", "group", "zoned"):
        return size
    if kind == "packed":
        return (size // 2) + 1
    if kind == "binary":
        return 2 if size <= 4 else 4 if size <= 9 else 8
    return None


def _image(text: str, storage: str) -> bytes | None:
    import base64  # noqa: PLC0415

    m = re.search(
        rf'IMAGE_{storage} = Base64\.getDecoder\(\)\.decode\((?:String\.join\(""\s*,)?((?:\s*"[A-Za-z0-9+/=]*",?)+)\s*\)',
        text,
    )
    if not m:
        return None
    return base64.b64decode("".join(re.findall(r'"([A-Za-z0-9+/=]*)"', m.group(1))))


def subfield_unset(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """A mutant of the item-name literal of `DetCics.subfields(sub, "NAME", L, A, C, H, CS)`: the call registers a cursor
    (L = -1) or an attribute / colour / highlight byte (not 0x00 or a space) under NAME. It changes nothing when no L
    or A can hold those: the only writers of the items (and of every field overlapping them) are typed / place (which
    store a length of 0 or more), and the zero fills of the record, and the record's initial image holds neither."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    call = _SUBFIELDS.search(before)
    if not call or not (_comment_or(None, after) or _LITERAL.sub('""', before) == _LITERAL.sub('""', after)):
        return None
    items = [v for v in call.groups()[2:] if v != "null"]
    lines = text.splitlines()
    decls: dict[str, tuple[str, str, int, int]] = {}
    for ln in lines:
        d = _FIELD_LINE.match(ln)
        if d:
            decls[d.group(1)] = (d.group(3), d.group(2), int(d.group(4)), int(d.group(5)))
    if any(i not in decls for i in items) or len({decls[i][0] for i in items}) != 1:
        return None
    storage = decls[items[0]][0]
    for s, kind, off, size in decls.values():
        if s == storage and _field_bytes(kind, size) is None:
            return None  # a kind on this storage this does not read: say nothing
    decls = {n: (s, k, off, _field_bytes(k, size) or 0) for n, (s, k, off, size) in decls.items()}
    length_item = items[0] if call.group(3) != "null" else None
    ranges = {i: (decls[i][2], decls[i][2] + decls[i][3]) for i in items}
    for n, (s, _, off, size) in decls.items():
        if s != storage:
            continue
        overlap = any(off < hi and lo < off + size for lo, hi in ranges.values())
        if not overlap:
            continue
        for ln in lines:
            if not _word(n, ln) or ln.lstrip().startswith(f"private final Field {n} = "):
                continue
            zero = re.escape(n)
            ok = (
                re.search(rf"Cobol\.moveFigurative\(Figurative\.LOW_VALUES, {zero}, CS\);", ln)
                or re.search(
                    rf"Arrays\.fill\({zero}\.storage\(\)\.bytes, {zero}\.offset\(\), {zero}\.offset\(\) \+ {zero}\.length\(\), \(byte\) 0\);",
                    ln,
                )  # fmt: skip
                or _SUBFIELDS.search(ln)
                or (n == length_item and re.search(rf"(?:DetCics\.typed|DetJustify\.place)\(\w+, {zero},", ln))
            )
            if not ok:
                return None
    # the storage itself: only the field declarations and the initial image copy touch it
    arraycopy = re.compile(rf"System\.arraycopy\(IMAGE_{storage}, 0, {storage}\.bytes, 0, IMAGE_{storage}\.length\);")
    for ln in lines:
        if _word(storage, ln) and not _FIELD_LINE.match(ln) and not arraycopy.search(ln) and f"new Storage(IMAGE_{storage}.length)" not in ln:  # fmt: skip
            return None
    img = _image(text, storage)
    if img is None:
        return None
    fill = collections.Counter(img).most_common(1)[0][0]
    if fill not in (0x20, 0x40):
        return None  # the image's own space is not one this reads
    for i in items:
        lo, hi = ranges[i]
        cell = img[lo:hi]
        if i == length_item and cell == b"\xff" * len(cell):
            return None
        if i != length_item and any(b not in (0, fill) for b in cell):
            return None
    return {"result": "subfield-unset", "fact": f"{', '.join(items)}: never holds a cursor (-1) or an attribute byte on any path; the name registers nothing"}  # fmt: skip


_BINARY_DECL = re.compile(r"^\s*private final Field (\w+) = Field\.binary\((\w+), (\d+), (\d+), (\d+), (true|false), (true|false)\);\s*$")  # fmt: skip


def zero_image_read(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A mutant of the Field.binary declaration (offset, digits, scale, sign) of an item that is only ever read
    (`Cobol.num(F, CS)`) from a storage nothing writes after its initial image copy, when that image is all X'00': any
    window inside the storage reads zero, so the numeric value is zero whatever the declaration says."""
    a, b = _BINARY_DECL.match(mutant.get("before") or ""), _BINARY_DECL.match(mutant.get("after") or "")
    if not a or not b or a.group(1) != b.group(1) or a.group(2) != b.group(2):
        return None
    name, storage = a.group(1), a.group(2)
    arraycopy = re.compile(rf"System\.arraycopy\(IMAGE_{storage}, 0, {storage}\.bytes, 0, IMAGE_{storage}\.length\);")
    for ln in text.splitlines():
        decl = _FIELD_LINE.match(ln)
        if decl:
            if decl.group(3) == storage and decl.group(1) != name:
                return None  # an alias or a neighbour on the storage
            continue
        if _word(name, ln) and _word(name, re.sub(rf"Cobol\.num\({name}, CS\)", "", ln)):
            return None  # written, passed on or read some other way
        if ln.strip() == f"{storage}.unalias();":  # the SET ADDRESS OF plumbing: it only drops the aliases
            continue
        if _word(storage, ln) and not arraycopy.search(ln) and f"new Storage(IMAGE_{storage}.length)" not in ln:
            return None
    img = _image(text, storage)
    if img is None or any(img):
        return None
    for m in (a, b):
        if int(m.group(3)) + (_field_bytes("binary", int(m.group(4))) or len(img)) > len(img):
            return None  # a window past the storage is not a zero read
    return {"result": "zero-image-read", "fact": f"{name} is only read, from {storage}, which nothing writes after its all-zero image: any window inside it reads 0"}  # fmt: skip


_ZERO_OFFSET = re.compile(r"(?<=\.offset\(\)) \+ 0(?=[,)])")


def zero_offset(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """A mutant whose only change is `.offset() + 0` to `.offset() - 0`: the same int either way, so no input can tell
    the two programs apart (#11193)."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    for m in _ZERO_OFFSET.finditer(before):
        if before[: m.start()] + " - 0" + before[m.end() :] == after:
            return {"result": "zero-offset", "fact": "`.offset() + 0` became `.offset() - 0`: the same offset"}
    return None


# ---- dispatch plumbing the port's control flow settles (#7955) ---------------------------------------------------
_THROW = "if (true) throw new Goback();"
_RETURN = re.compile(r"^\s*return\s+[^;]+;\s*$")
_GUARD = re.compile(r"^\s*if \(to >= 0\) return GOTO \| to;\s*$")
_PERFORM_CALL = re.compile(r"\bperform\((\d+), (\d+)\);")


def dead_after_throw(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`return N;` straight after `if (true) throw new Goback();` (the generated tail of a paragraph that ends in
    RETURN): the statement is never reached, so no change to it is seen."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    if not _RETURN.match(before) or not (_RETURN.match(after) or after.strip().startswith("/*")) or line < 2:
        return None
    lines = text.splitlines()
    if line - 2 >= len(lines):  # a mutant line past the text (the entry is not in this port file): no fact
        return None
    if lines[line - 2].strip() != _THROW:
        return None
    return {
        "result": "dead-after-throw",
        "fact": f"line {line} follows an unconditional `{_THROW}`: it is never reached",
    }


_TAIL_PERFORM = re.compile(r"^        perform\((\d+), (\d+)\);$")


def _paragraph_kind(lines: list[str], a: int, b: int, throwing: frozenset[int] = frozenset()) -> str | None:
    """`throws` when a paragraph method can leave only by a Goback throw, `falls` when it can also end by returning;
    either way its only early exit is the HANDLE CONDITION jump `if (to >= 0) return GOTO | to;`. A paragraph whose
    last statement is an unconditional `perform(x, x);` of a `throwing` paragraph throws too: the `return n;` after it
    is dead. None on any doubt."""
    body = lines[a - 1 : b]
    if (
        len(body) < 3
        or body[-1].strip() != "}"
        or not _RETURN.match(body[-2])
        or any("catch (Goback" in x for x in body)
    ):
        return None
    if not all(_GUARD.match(x) for x in body[:-2] if re.match(r"^\s*(?:if \([^)]*\) )?return\b", x)):
        return None
    if body[-3] == "        " + _THROW:
        return "throws"
    tail = _TAIL_PERFORM.match(body[-3])
    if tail and tail.group(1) == tail.group(2) and int(tail.group(1)) in throwing:
        return "throws"
    # an IF / ELSE whose two branches each end with the throw: the `return n;` after it is dead
    if body[-3] == "        }" and body[-4] == "            " + _THROW:
        els = next((k for k in range(len(body) - 4, -1, -1) if body[k] == "        } else {"), None)
        if els is not None and body[els - 1] == "            " + _THROW:
            return "throws"
    return "falls"


# every use of `handlers` that gives it no label. PUSH / POP HANDLE and HANDLE AID copy the map and restore a copy of
# it (`pushed`), so with no `put` the restored map is empty too
_HANDLERS_READ = re.compile(
    r"\bhandlers\.(?:get|clear|remove)\(|Map<[^>]*>\s+handlers\s*=|\bresolveCondition\(handlers,"
    r"|\bDetCics\.Handlers\(handlers, aids\)|\.restore\(handlers, aids\)"
)


def _no_labels(text: str) -> bool:
    """No HANDLE CONDITION / HANDLE ABEND label can exist: `handlers` is never put into, there is no `handleAbend`,
    and `to` (condition()'s answer) is read only by the guard that then never holds. False on any doubt."""
    lines = text.splitlines()
    if "handleAbend" in text:
        return False
    for ln in lines:
        if _word("handlers", _HANDLERS_READ.sub("", ln)):
            return False
        if re.search(r"\bint to = ", ln) and not re.search(r"\bint to = condition\(", ln):
            return False
        if (
            _word("to", _LITERAL.sub('""', ln))  # a `to` inside a string literal is text, not a read
            and not ln.lstrip().startswith(("*", "/*", "//"))
            and not (_GUARD.match(ln) or re.search(r"\bint to = ", ln))
        ):
            return False  # `to` is read only by the dead jump
    return True


def _no_label_flow(text: str, spans: dict[str, list[tuple[int, int]]], acyclic: bool = True) -> dict[str, Any] | None:
    """The facts every mutant of `flow_plumbing` needs, or None on any doubt: no HANDLE CONDITION / HANDLE ABEND label
    can exist (`handlers` never put into, no `handleAbend`), so `condition()` returns -1 or throws and `to >= 0` never
    holds; and every `perform(a, b)` starts at a paragraph that throws or has a == b, so `run(i)` never returns to
    `perform()` with `i != thru`, and the loop's tail (`for d`, `next >= 4`, `PerformExit`) is never entered. A paragraph
    ending in an unconditional perform of a throwing one throws too. `acyclic` (the stack bound's need) refuses a
    PERFORM cycle; the tail facts do not need it. perform() itself may live in the cobolrt DetProgram (#10799)."""
    lines = text.splitlines()
    if not _no_labels(text):
        return None
    paras = {n: ss[0] for n, ss in spans.items() if re.fullmatch(r"p\d+", n) and len(ss) == 1}
    kinds = {int(n[1:]): _paragraph_kind(lines, *ab) for n, ab in paras.items()}
    while True:  # a paragraph ending in an unconditional perform of a throwing one throws: run to a fixpoint
        throwing = frozenset(k for k, v in kinds.items() if v == "throws")
        again = {int(n[1:]): _paragraph_kind(lines, *ab, throwing) for n, ab in paras.items()}
        if again == kinds:
            break
        kinds = again
    if not kinds or None in kinds.values():
        return None
    perform = spans.get("perform")
    for_at = fin_at = None  # perform() lives in the cobolrt DetProgram (#10799): no mutant of the service is in it
    if perform:
        if len(perform) != 1:
            return None
        pa, pb = perform[0]
        for_at = next((k for k in range(pa, pb + 1) if lines[k - 1].strip().startswith("for (int d = mine - 1;")), None)
        fin_at = next((k for k in range(pa, pb + 1) if lines[k - 1].strip().startswith("} finally {")), None)
        if for_at is None or fin_at is None:
            return None
    graph: dict[int, set[int]] = {}
    for k, ln in enumerate(lines, 1):
        for m in _PERFORM_CALL.finditer(ln):
            a, b = int(m.group(1)), int(m.group(2))
            if kinds.get(a) != "throws" and a != b:
                return None
            owner = enclosing(spans, k)
            if owner and re.fullmatch(r"p\d+", owner):
                graph.setdefault(int(owner[1:]), set()).update(range(a, b + 1))
    state: dict[int, int] = {}

    def cyclic(node: int) -> bool:
        if state.get(node) == 1:
            return True
        if state.get(node) == 2:
            return False
        state[node] = 1
        hit = any(cyclic(k) for k in graph.get(node, ()))
        state[node] = 2
        return hit

    if acyclic and any(cyclic(n) for n in list(graph)):
        return None
    return {"for_at": for_at, "fin_at": fin_at, "kinds": kinds}


_PERFORM_STATEMENT = re.compile(r"^\s*perform\(\d+, \d+\);$")
_IGNORED_BY_DEFAULT = ("EOC", "EXPIRED")  # DetCics.ignoredByDefault (the runtime); a test pins the pair
_PLANNED = re.compile(r'\btask\.planned\("([A-Z-]+)"')


# the commands whose RESP is never EOC or EXPIRED (IBM's condition lists): only RECEIVE / RECEIVE MAP / CONVERSE raise
# EOC and only DELAY / POST raise EXPIRED, so those (`receive`, `mapInputResp`, `converse`, `delayOrInvreq`, `post`) and
# any command not listed here are refused. POP HANDLE (`popHandle`) raises only INVREQ (IBM, CICS TS API reference,
# "POP HANDLE", conditions)
_NEVER_IGNORABLE = frozenset(
    "assignTerminalResp deleteChannel deleteContainer enqChecked getContainer link popHandle pushHandle putContainer "
    "readqTs retrieve returnChannel startRequest webReceive webSend writeqTs xctl".split()
)
_GUARD_RESP = re.compile(r"^\s*int to = condition\(DetCics\.condition\((.*)\)\);\s*$")
_RESP_OF = re.compile(r"^(?:DetCics\.resp\((\w+)(?:\.resp\(\))?\)|(\w+)(?:\[\d+\]|\.resp\(\))?)$")
_TASK_CALL = re.compile(r"^(?:DetCics\.resp\()?task\.(\w+)\(")


def _never_ignorable_call(rhs: str) -> bool:
    call = _TASK_CALL.match(rhs)
    if not call:
        return False
    if call.group(1) != "planned":
        return call.group(1) in _NEVER_IGNORABLE
    import equivalence_cics_faults as ecf

    m = _PLANNED.match(rhs)
    if not m or "RECEIVE" in m.group(1):  # a RECEIVE MAP that was not planned answers EOC itself (mapInputResp)
        return False
    conds = ecf.UI_FAULT_CONDITIONS.get(m.group(1))
    return bool(conds) and not any(c in _IGNORED_BY_DEFAULT for c in conds)


def _never_ignored(text: str, line: int) -> bool:
    """The `if (to ...)` guard at `line` judges a RESP that is never EOC or EXPIRED: a constant, or a variable every
    assignment of which is a command that cannot raise one (and, for `task.planned`, on which the harness plans none).
    So `condition()` never returns for it in a program with no label. False on any doubt."""
    lines = text.splitlines()
    m = _GUARD_RESP.match(lines[line - 2]) if 2 <= line <= len(lines) else None
    if not m or not _GUARD.match(lines[line - 1]):  # a ledger line the port has moved under
        return False
    arg = m.group(1)
    if arg.isdigit():
        return int(arg) not in (6, 31)  # DFHRESP(EOC), DFHRESP(EXPIRED)
    v = _RESP_OF.match(arg)
    if not v:
        return False
    name = re.escape(v.group(1) or v.group(2))
    code = [x for x in lines if not x.lstrip().startswith(("*", "/*", "//"))]
    if any(re.search(rf"(?<![\w.]){name}\s*(?:\[[^\]]*\]\s*)?(?:[-+*/|&^]=|\+\+|--)|(?<![\w.]){name}\s*\[[^\]]*\]\s*=(?!=)", x) for x in code):  # fmt: skip
        return False
    sets = [r.group(1) for x in code for r in re.finditer(rf"(?<![\w.]){name}\s*=(?!=)\s*(.*)", x)]
    return bool(sets) and all(_never_ignorable_call(r) for r in sets)


_HANDLERS_PUT = re.compile(r'\bhandlers\.put\("[A-Z0-9-]+", (-?\d+)\)')
_ABEND_LABEL = re.compile(r'\btask\.handleAbend\("([A-Z0-9-]+)"\)')


def _lowest_label(text: str) -> int | None:
    """The lowest paragraph index `condition()` can answer with: the HANDLE CONDITION indexes `handlers` is given (-1,
    IGNORE, is no label) and the paragraphs of the HANDLE ABEND labels. None when there is no label, or on any doubt."""
    code = [x for x in text.splitlines() if not x.lstrip().startswith(("*", "/*", "//"))]
    paragraphs = dict(re.findall(r'java\.util\.Map\.entry\("([A-Z0-9-]+)", (\d+)\)', text))
    labels: list[int] = []
    for ln in code:
        labels += [int(n) for n in _HANDLERS_PUT.findall(ln) if int(n) >= 0]
        for name in _ABEND_LABEL.findall(ln):
            if name not in paragraphs:
                return None
            labels.append(int(paragraphs[name]))
        if _word("handlers", _HANDLERS_READ.sub("", _HANDLERS_PUT.sub("", ln))):
            return None
        if re.search(r"\bhandleAbend\b", _ABEND_LABEL.sub("", ln)):  # a label that is not a literal
            return None
        if re.search(r"\bint to = (?!condition\()", ln):
            return None
    return min(labels) if labels else None


def flow_plumbing(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """PERFORM / HANDLE CONDITION dispatch plumbing of a program with no handler label: see `_no_label_flow`."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    dead = after.strip().startswith("/*")
    if not before.strip() or not (dead or after.strip()):
        return None
    owner = enclosing(spans, line)
    kind = ""
    if _GUARD.match(before):
        m = re.match(r"^\s*if \(to (>|>=) (\d+)\) return GOTO \| to;\s*$", after)
        least = int(m.group(2)) + (m.group(1) == ">") if m else 0  # the smallest `to` the mutant's guard takes
        if (dead or least >= 1) and _no_labels(text):
            kind = "`to >= 0` never holds: condition() returns -1 or throws, as no HANDLE CONDITION / HANDLE ABEND label exists"
        elif m and (floor := _lowest_label(text)) is not None and floor >= least:
            return {
                "result": "flow-plumbing",
                "fact": f"`to` is -1 or a HANDLE label's paragraph, {floor} at the lowest, so `to {m.group(1)} "
                f"{m.group(2)}` takes the same jumps as `to >= 0`",
            }
        elif re.match(r"^\s*if \(.*\bto\b.*\) return GOTO \| to;\s*$", after) and _never_ignored(text, line):
            kind = (
                "`to` is never assigned: with no HANDLE label condition() throws unless the condition is ignored by "
                "default (EOC, EXPIRED), which the command this RESP is from never raises"
            )
    elif owner == "condition" and re.match(r"^\s*return -1;\s*$", before) and re.match(r"^\s*return -\d+;\s*$", after):
        kind = "condition()'s -1 only meets the `to >= 0` guard, which any negative value fails alike"
    elif owner == "perform":
        kind = "perform()'s loop tail is entered only when a paragraph returns with i != thru, which no PERFORM does"
    elif owner == "paragraph" or "java.util.Map.entry(" in before:
        # the map is read by paragraph() and, via condition(), by resolveCondition: which looks a label up only when the
        # task has a HANDLE ABEND label, and `_no_label_flow` (below) refuses a program that sets one
        old_shape = text.count("paragraph(") == 2 and text.count("PARAGRAPHS") == 2
        resolved = text.count("paragraph(") == 1 and text.count("PARAGRAPHS") == 3 and "resolveCondition(handlers, task, cond, PARAGRAPHS," in text  # fmt: skip
        calls = [x for x in text.splitlines() if "paragraph(" in x and "private static int paragraph(" not in x]
        shared = not calls and text.count("PARAGRAPHS") == 3 and "resolveCondition(handlers, task, cond, PARAGRAPHS," in text  # fmt: skip
        if old_shape or resolved or shared:
            kind = "paragraph() is called only for a HANDLE ABEND label, and the program has none"
    elif owner and _PERFORM_CALL.search(before):
        # in an entry point (runProgram, handleCall) only a line that is the PERFORM and nothing else
        whole = re.fullmatch(r"p\d+", owner) or all(_PERFORM_STATEMENT.match(x) for x in (before, after))
        a, b = _PERFORM_CALL.search(before), _PERFORM_CALL.search(after)
        if whole and a and b and a.group(1) == b.group(1):
            kind = "the PERFORM starts at a paragraph that never returns, so its THRU paragraph is never read"
    if not kind:
        return None
    if _GUARD.match(before):  # the guard's facts need only that no label exists, not the PERFORM flow facts below
        return {"result": "flow-plumbing", "fact": kind} if _no_labels(text) else None
    # recursion (an error path PERFORMing its caller) bounds the stack, not the tail: only the stack bound needs acyclic
    flow = _no_label_flow(text, spans, acyclic=False)
    if not flow:
        return None
    if owner == "perform" and flow["for_at"] is None:
        return None
    if owner == "perform" and not (flow["for_at"] <= line < flow["fin_at"] and not (line == flow["fin_at"] - 1 and "}" == before.strip())):  # fmt: skip
        return None
    if _PERFORM_CALL.search(before) and owner != "perform":
        a = int(_PERFORM_CALL.search(before).group(1))  # type: ignore[union-attr]
        if flow["kinds"].get(a) != "throws":
            return None
    if "PerformExit" in before and owner != "perform":
        return None
    return {"result": "flow-plumbing", "fact": kind}


# ---- generated plumbing of every program: the PERFORM stack, the paragraph switch, images (#7955) ----------------
_DEFAULT_THROW = re.compile(r"^\s*default: throw new IllegalStateException\(.*\);\s*$")
_THRU_ARRAY = re.compile(r"^\s*private int\[\] performThru = new int\[(\d+)\];\s*$")
_GROW = "performThru = java.util.Arrays.copyOf(performThru, mine * 2);"
_CASE = re.compile(r"^\s*case (\d+): return p(\d+)\(\);\s*$")
_NEXT_LIMIT = re.compile(r"^\s*if \(next >= (\d+)\) \{\s*$")
_PARA_RETURN = re.compile(r"^\s*return (\d+);\s*$")


def _perform_bound(text: str, spans: dict[str, list[tuple[int, int]]]) -> tuple[int, int] | None:
    """(paragraphs, stack bound) of a program with no handler label whose paragraph switch is closed, else None.
    Closed: `run()` has a `case i: return pi();` for every paragraph 0..n-1, `perform()` throws Goback at `next >= n`,
    every paragraph's return and every PERFORM target is a non-negative constant, and only paragraphs and the two
    entry points call `perform()`. The PERFORM graph is acyclic (`_no_label_flow`), so the active PERFORMs are one
    entry call plus a path of distinct paragraphs: the stack holds at most n + 1."""
    if _no_label_flow(text, spans) is None:
        return None
    lines = text.splitlines()
    cases = [_CASE.match(ln) for ln in lines]
    labels = [int(m.group(1)) for m in cases if m and m.group(1) == m.group(2)]
    if not labels or sorted(labels) != list(range(len(labels))) or sum(1 for m in cases if m) != len(labels):
        return None
    limits = [int(m.group(1)) for m in map(_NEXT_LIMIT.match, lines) if m]
    if limits != [len(labels)]:
        return None
    for name, ss in spans.items():
        if re.fullmatch(r"p\d+", name):
            a, b = ss[0]
            if not _PARA_RETURN.match(lines[b - 2]):
                return None
    for k, ln in enumerate(lines, 1):
        if re.search(r"\bperform\(", ln) and not re.search(r"\bprivate void perform\(", ln):
            owner = enclosing(spans, k)
            if not owner or not (re.fullmatch(r"p\d+", owner) or owner in ("runTask", "runProgram")):
                return None
            for m in _PERFORM_CALL.finditer(ln):
                if not (0 <= int(m.group(1)) < len(labels) and 0 <= int(m.group(2)) < len(labels)):
                    return None
    return len(labels), len(labels) + 1


def perform_plumbing(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """The paragraph switch's default arm and the PERFORM stack's capacity / growth: see `_perform_bound`."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    dead = after.strip().startswith("/*")
    bound = None
    kind = ""
    if _DEFAULT_THROW.match(before) and _DEFAULT_THROW.match(after):
        kind = (
            "run()'s default arm is entered by no index: every paragraph and PERFORM target is one of its case labels"
        )
    elif (cap := _THRU_ARRAY.match(before)) and (new := _THRU_ARRAY.match(after)):
        bound = _perform_bound(text, spans)
        if bound and int(cap.group(1)) >= bound[1] and int(new.group(1)) >= bound[1]:
            kind = f"the PERFORM stack never holds more than {bound[1]} entries, so a capacity of {new.group(1)} is never filled"
    elif before.strip() == _GROW and (dead or after.strip().startswith("performThru = java.util.Arrays.copyOf(")):
        bound = _perform_bound(text, spans)
        cap = next((m for m in map(_THRU_ARRAY.match, text.splitlines()) if m), None)
        if bound and cap and int(cap.group(1)) >= bound[1]:
            kind = f"the PERFORM stack grows only when it holds {cap.group(1)} entries; this program's holds at most {bound[1]}"
    elif "super(null, null, false, false);" in before and line >= 2 and text.splitlines()[line - 2].lstrip().startswith("PerformExit("):  # fmt: skip
        if _no_label_flow(text, spans) is not None:
            kind = "PerformExit is never thrown (perform()'s tail is dead), so how it is built is never seen"
    if not kind:
        return None
    if _DEFAULT_THROW.match(before) and not _perform_bound(text, spans):
        return None
    return {"result": "flow-plumbing", "fact": kind}


_COUNT = re.compile(r"^\s*protected int paragraphCount\(\) \{ return (\d+); \}\s*$")
_ANY_RETURN = re.compile(r"\breturn\b[^;]*;")
_PLAIN_RETURN = re.compile(r"^return (\d+);$")
_GOTO_RETURN = re.compile(r"^return GOTO \| (?:(\d+)|to|paragraph\(\w+\));$")
_EXIT_ABOVE = re.compile(r"^        if \(true\) (?:throw new Goback\(\)|return GOTO \| (?:\d+|paragraph\(\w+\)));$")


def paragraph_count_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`paragraphCount()` raised above the paragraph count n. Its one reader is the runtime's
    `if (next >= paragraphCount()) throw new Goback();` (DetProgram.perform), so only `next == n` could tell. A GO TO
    target is always below n, so that takes a paragraph ending with a live `return n;`, with no PERFORM ending there.
    Settled when (A) every `return n;` is dead, or (B) flow is only sequential (no GO TO, no label) and every
    PERFORM has from <= thru, so the last paragraph is reached only as a PERFORM's thru. None on any doubt."""
    before = _COUNT.match(mutant.get("before") or "")
    after = _COUNT.match(mutant.get("after") or "")
    if not before or not after or int(after.group(1)) <= int(before.group(1)):
        return None
    n = int(before.group(1))
    lines = text.splitlines()
    if len(re.findall(r"\bparagraphCount\b", text)) != 1 or re.search(r"\bvoid perform\(", text):
        return None  # another reader, or a dispatcher of its own
    cases = [m for m in map(_CASE.match, lines) if m]
    if sorted((int(m.group(1)), int(m.group(2))) for m in cases) != [(i, i) for i in range(n)]:
        return None
    paras = {n_: ss for n_, ss in spans.items() if re.fullmatch(r"p\d+", n_)}
    if set(paras) != {f"p{i}" for i in range(n)} or any(len(ss) != 1 for ss in paras.values()):
        return None
    if any(int(k) >= n for k in re.findall(r'java\.util\.Map\.entry\("[^"]*", (\d+)\)', text)):
        return None
    live_end = False  # a `return n;` some path reaches
    sequential = True
    for name, ((a, b),) in paras.items():
        i = int(name[1:])
        if any("catch (Goback" in x for x in lines[a - 1 : b]):
            return None
        for k in range(a, b):
            code = _LITERAL.sub('""', lines[k]).split("//")[0]
            if code.lstrip().startswith(("*", "/*")):
                continue
            for stmt in _ANY_RETURN.findall(code):
                plain, goto = _PLAIN_RETURN.match(stmt), _GOTO_RETURN.match(stmt)
                if goto:
                    if goto.group(1) is not None and int(goto.group(1)) >= n:
                        return None
                    sequential = sequential and bool(_GUARD.match(code))
                    continue
                if not plain or int(plain.group(1)) > n:
                    return None
                dead = k == b - 2 and (
                    bool(_EXIT_ABOVE.match(lines[k - 1])) or _paragraph_kind(lines, a, b) == "throws"
                )
                if not dead:
                    live_end = live_end or int(plain.group(1)) == n
                    sequential = sequential and int(plain.group(1)) == i + 1
    if not live_end:
        why = f"no paragraph can end with `return {n};`, and every GO TO target is below {n}"
    else:
        calls = [ln for ln in lines if re.search(r"\bperform\(", ln)]
        ranges = [(int(m.group(1)), int(m.group(2))) for ln in calls for m in _PERFORM_CALL.finditer(ln)]
        literal = all(len(_PERFORM_CALL.findall(ln)) == len(re.findall(r"\bperform\(", ln)) for ln in calls)
        if not (sequential and literal and _no_labels(text) and all(a <= b < n for a, b in ranges)):
            return None
        why = (
            f"flow is only sequential (no GO TO, no handler label) and every PERFORM has from <= thru, so paragraph "
            f"{n - 1} is reached only as a PERFORM's thru, which returns before the count is read"
        )
    return {"result": "flow-plumbing", "fact": f"`next == {n}` never reaches `next >= paragraphCount()`: {why}"}


def annotation_text(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A changed `@SuppressWarnings("...")` value: javac reads it to silence lint warnings and nothing else, and the
    mutant compiled (it is a survivor, not stillborn)."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    if before.strip().startswith('@SuppressWarnings("') and after.strip().startswith('@SuppressWarnings("'):
        return {"result": "annotation-text", "fact": "a @SuppressWarnings value only silences javac lint warnings: it has no runtime effect"}  # fmt: skip
    return None


# ---- refusal text and exception construction (#7955) ----
_PAST_FROM = re.compile(r"^(\s*throw new DetCics\.PastFrom\()(.*)(\);\s*)$")
# equivalence_cics.PERFORM_DEPTH: x6_judged's kind() tests it first, then "EIBCALEN"; pinned by a test
_PERFORM_DEPTH_TEXT = "stack overflow, possible PERFORM depth exceeded"
_EXC_CLASS = re.compile(r"^\s*private static final class (\w+) extends RuntimeException \{\s*$")


def refusal_text(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """A changed character in a `DetCics.PastFrom("COMMAREA past EIBCALEN (" + calen + " bytes): not modelled")`
    literal. The message is only written to <scenario>.x6 and read by `equivalence_cics.x6_judged`, whose `kind()`
    tells the refusals apart by the substrings PERFORM_DEPTH and "EIBCALEN" (the text is reported, never compared).
    The edit leaves the code as it was and keeps "EIBCALEN" in the message and PERFORM_DEPTH out of it."""
    b, a = _PAST_FROM.match(mutant.get("before") or ""), _PAST_FROM.match(mutant.get("after") or "")
    if not b or not a or b.group(2) == a.group(2):
        return None
    if _LITERAL.sub('""', b.group(2)) != _LITERAL.sub('""', a.group(2)):
        return None  # the edit left the literals: it changed code
    said_b, said_a = "".join(_LITERAL.findall(b.group(2))), "".join(_LITERAL.findall(a.group(2)))
    if "EIBCALEN" not in said_b or "EIBCALEN" not in said_a or _PERFORM_DEPTH_TEXT in said_b + said_a:
        return None
    return {"result": "refusal-text", "fact": "a PastFrom message is written to <scenario>.x6 and only classified by x6_judged (EIBCALEN kept, PERFORM_DEPTH absent): the refusal kind and the judged events are the same"}  # fmt: skip


def exception_ctor(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """The constructor of the port's control-flow exception (`Goback extends RuntimeException`, built
    `super(null, null, false, false)`) deleted. The default constructor differs only in a writable stack trace and
    suppression, which nothing reads: the class has no other member, no line asks any exception for its message, cause,
    trace or suppressed list, and every handler of it is empty (comments only)."""
    if (mutant.get("before") or "").strip() != "super(null, null, false, false);" or not (mutant.get("after") or "").strip().startswith("/*"):  # fmt: skip
        return None
    lines = text.splitlines()
    line = int(mutant["line"])
    if line < 5 or line + 2 > len(lines) or lines[line].strip() != "}" or lines[line + 1].strip() != "}":
        return None
    cls = _EXC_CLASS.match(lines[line - 5])
    members = [ln.strip() for ln in lines[line - 4 : line - 2]]
    if len(members) != 2 or not members[0].startswith("private static final long serialVersionUID") or members[1]:
        return None
    ctor = re.match(rf"^\s*{re.escape(cls.group(1))}\(\) \{{\s*$", lines[line - 2]) if cls else None
    if not cls or not ctor:
        return None
    name = cls.group(1)
    if re.search(r"\b(?:getMessage|getLocalizedMessage|getCause|initCause|getStackTrace|printStackTrace|setStackTrace|fillInStackTrace|addSuppressed|getSuppressed|toString)\(", text):  # fmt: skip
        return None
    for i, ln in enumerate(lines):
        if re.search(rf"\bcatch \((?:final )?{name} \w+\)", ln):
            body = []
            for nxt in lines[i + 1 :]:
                if nxt.strip().startswith("}"):
                    break
                body.append(nxt.strip())
            if any(b and not b.startswith("//") for b in body):
                return None
        elif re.search(rf"\b{name}\b", ln) and i + 1 not in (line - 4, line - 1) and not re.search(rf"\bnew {name}\(\)|\b{name} abended\(|^\s*private static final class {name} ", ln):  # fmt: skip
            return None
    return {"result": "exception-ctor", "fact": f"{name} carries nothing a handler reads (empty catch bodies, no message / cause / trace call anywhere): the stack-trace and suppression flags are never seen"}  # fmt: skip


_READ_ONLY = r"Cobol\.(?:num|text)\({n}, CS\)|Cobol\.move\({n}, "


def _storage_users(text: str, storage: str) -> list[str] | None:
    """Field names declared on `storage` if nothing else in the program touches the storage, else None."""
    arraycopy = re.compile(rf"System\.arraycopy\(IMAGE_{storage}, 0, {storage}\.bytes, 0, IMAGE_{storage}\.length\);")
    names = []
    for ln in text.splitlines():
        decl = _FIELD_LINE.match(ln)
        if decl:
            if decl.group(3) == storage:
                names.append(decl.group(1))
            continue
        if ln.strip() == f"{storage}.unalias();":  # the SET ADDRESS OF plumbing: it only drops the aliases
            continue
        if _word(storage, ln) and not arraycopy.search(ln) and f"new Storage(IMAGE_{storage}.length)" not in ln:
            return None
    return names


_COBOL_STORE = re.compile(r"^\s*Cobol\.store\(\s*(f\d+_\w+)\s*,")
_COBOL_MOVE = re.compile(r"^\s*Cobol\.move\(\s*(.+?)\s*,\s*(f\d+_\w+)\s*,\s*CS\s*\);\s*$")


def _storage_field_ranges(lines: list[str], storage: str) -> dict[str, tuple[int, int]] | None:
    """Map field name -> [start, end) byte offsets on `storage`, or None if any field size is unknown."""
    ranges: dict[str, tuple[int, int]] = {}
    for ln in lines:
        d = _FIELD_LINE.match(ln)
        if d and d.group(3) == storage:
            size = _field_bytes(d.group(2), int(d.group(5)))
            if size is None:
                return None
            off = int(d.group(4))
            ranges[d.group(1)] = (off, off + size)
    return ranges


def _pure_cobol_store(line: str, overlapping: set[str]) -> str | None:
    """Target field name if `line` is `Cobol.store(G, rhs, ...)` or `Cobol.move(src, G, CS)` whose source reads no field in `overlapping`."""
    if "->" in line:
        return None
    m = _COBOL_STORE.match(line)
    if m:
        rhs = line.split(",", 1)[1] if "," in line else ""
        if "perform(" in rhs or any(_word(f, rhs) for f in overlapping):
            return None
        return m.group(1)
    mv = _COBOL_MOVE.match(line)
    if mv:
        src, dst = mv.group(1), mv.group(2)
        if "perform(" in src or any(_word(f, src) for f in overlapping):
            return None
        return dst
    return None


def _all_reads_dominated(
    text: str, spans: dict[str, list[tuple[int, int]]], lines: list[str], storage: str, changed: list[int]
) -> bool:
    """True when every read of every field on `storage` overlapping `changed` is dominated by a top-level
    `Cobol.store(G, ...)` in the same method that covers that field's byte range."""
    ranges = _storage_field_ranges(lines, storage)
    if ranges is None:
        return False
    covering = {name: (a, b) for name, (a, b) in ranges.items() if any(a <= o < b for o in changed)}
    if not covering:
        return True
    depth = _depth_starts(text)
    all_names = set(ranges)
    # Precompute pure top-level stores per line: line_no -> stored_field
    stores: dict[int, str] = {}
    for i, ln in enumerate(lines, 1):
        if depth[i - 1] == 2:
            target = _pure_cobol_store(ln, all_names)
            if target and target in ranges:
                stores[i] = target
    for name, (fa, fb) in covering.items():
        for r, ln in enumerate(lines, 1):
            if not _word(name, ln) or _FIELD_LINE.match(ln):
                continue
            if _pure_cobol_store(ln, all_names) == name:
                continue
            where = _span(spans, r)
            if not where or "->" in ln:
                return False
            if not any(where[0] < s < r and ranges[g][0] <= fa and ranges[g][1] >= fb for s, g in stores.items()):
                return False
    return True


def inert_image(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """A storage's initial image, when nothing observes what the image sets:
    - the image copy (`System.arraycopy(IMAGE_s_X, ...)`) deleted: a no-op when the image is all X'00' (a new Storage
      is zero-filled) and every item on the storage is only read (`Cobol.num` / `Cobol.text` / first argument of a
      move), OR every read of any field on the storage is dominated by a top-level `Cobol.store` in its own method;
    - a changed byte of the image (the literal line edited): no item declared on the storage covers it, every item
      that does is named nowhere but its declaration, or every read of covering items is dominated by `Cobol.store`."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    lines = text.splitlines()
    copy = re.match(r"^\s*System\.arraycopy\(IMAGE_(\w+), 0, \1\.bytes, 0, IMAGE_\1\.length\);\s*$", before)
    if copy and after.strip().startswith("/*"):
        storage = copy.group(1)
        names = _storage_users(text, storage)
        img = _image(text, storage)
        if names is None or img is None:
            return None
        if not any(img):
            readonly = True
            for n in names:
                for ln in lines:
                    if _word(n, ln) and not _FIELD_LINE.match(ln) and _word(n, re.sub(_READ_ONLY.format(n=re.escape(n)), "", ln)):  # fmt: skip
                        readonly = False
                        break
                if not readonly:
                    break
            if readonly:
                return {"result": "inert-image", "fact": f"{storage} is all X'00' and its items are only read: restoring it changes nothing"}  # fmt: skip
        if _all_reads_dominated(text, spans, lines, storage, list(range(len(img)))):
            return {"result": "inert-image", "fact": f"every read of {storage}'s items follows a top-level Cobol.store in its own method; initial image is never read"}  # fmt: skip
        return None
    literal = re.match(r'^\s*"[A-Za-z0-9+/=]*"\)*;?,?\s*$', before)
    if not literal or line < 2 or not re.match(r'^\s*"[A-Za-z0-9+/=]*"\)*;?,?\s*$', after):
        return None
    owner = next((m.group(1) for k in range(line - 1, max(line - 8, 0), -1) if (m := re.search(r"IMAGE_(\w+) = Base64", lines[k - 1]))), None)  # fmt: skip
    if owner is None or _storage_users(text, owner) is None:
        return None
    old = _image(text, owner)
    new = _image("\n".join(lines[: line - 1] + [after] + lines[line:]), owner)
    if old is None or new is None or len(old) != len(new):
        return None
    changed = [o for o in range(len(old)) if old[o] != new[o]]
    if not changed:
        return None
    covering: set[str] = set()
    for ln in lines:
        d = _FIELD_LINE.match(ln)
        if d and d.group(3) == owner:
            size = _field_bytes(d.group(2), int(d.group(5)))
            if size is None:
                return None
            if any(int(d.group(4)) <= o < int(d.group(4)) + size for o in changed):
                covering.add(d.group(1))
    if all(sum(1 for ln in lines if _word(n, ln)) == 1 for n in covering):
        return {"result": "inert-image", "fact": f"image byte(s) {changed} of {owner} lie in no item the program names"}
    if _all_reads_dominated(text, spans, lines, owner, changed):
        return {"result": "inert-image", "fact": f"every read of image byte(s) {changed} of {owner} follows a top-level Cobol.store in its own method"}  # fmt: skip
    return None


_FILL = re.compile(
    r"^\s*Cobol\.moveFigurative\(Figurative\.(SPACES|ZEROS), Field\.(alphanumeric|binary)\((f\d+_\w+)\.storage\(\), "
    r"\3\.offset\(\) ([+-]) (\d+), (\d+)(?:, false|, 0, (?:true|false), false)\), CS\);\s*$"
)
_LITERAL_LINE = r'^\s*"[A-Za-z0-9+/=]*"\)*;?,?\s*$'
_EntryScan = tuple[
    dict[str, tuple[str, int]], dict[int, tuple[str, int, int, int, dict[int, int]]], dict[str, dict[int, int]]
]


def _fill_parse(line: str, groups: dict[str, tuple[str, int]]) -> tuple[str, int, int, int] | None:
    """(storage, first byte, end byte, fill byte) of a figurative fill of a group item, else None."""
    m = _FILL.match(line)
    if not m or m.group(3) not in groups:
        return None
    fig, kind, group, sign, off, size = m.groups()
    storage, base = groups[group]
    n = _field_bytes("binary", int(size)) if kind == "binary" else int(size)
    if n is None or (kind == "binary" and fig != "ZEROS"):
        return None
    start = base + (int(off) if sign == "+" else -int(off))
    return storage, start, start + n, (0x20 if fig == "SPACES" else 0x30 if kind == "alphanumeric" else 0x00)


@functools.lru_cache(maxsize=4)
def _entry_scan(text: str) -> _EntryScan | None:
    """Walk the head of `p0` (the first paragraph run) up to its first PERFORM / return / throw, noting the unconditional
    figurative fills of group items.
    Returns (group items, fill line -> (storage, start, end, byte, bytes written before it), bytes written per storage at
    the end of the head). A statement naming an item of a storage closes it: later fills no longer dominate its reads."""
    if "case 0: return p0();" not in text:
        return None
    span = methods(text).get("p0")
    if not span or len(span) != 1:
        return None
    lines = text.splitlines()
    depth = _depth_starts(text)
    body = depth[span[0][0]]
    groups: dict[str, tuple[str, int]] = {}
    fields: dict[str, set[str]] = {}
    for ln in lines:
        d = _FIELD_LINE.match(ln)
        if d:
            fields.setdefault(d.group(3), set()).add(d.group(1))
            if d.group(2) == "group":
                groups[d.group(1)] = (d.group(3), int(d.group(4)))
    written: dict[str, dict[int, int]] = {}
    closed: set[str] = set()
    at: dict[int, tuple[str, int, int, int, dict[int, int]]] = {}
    for no in range(span[0][0] + 1, span[0][1] + 1):
        ln = lines[no - 1]
        code = ln.strip()
        if not code or code.startswith("//"):
            continue
        fill = _fill_parse(ln, groups)
        if fill and depth[no - 1] == body:
            st, a, b, v = fill
            if st not in closed:
                at[no] = (st, a, b, v, dict(written.get(st, {})))
                written.setdefault(st, {}).update(dict.fromkeys(range(a, b), v))
            continue
        if re.search(r"perform\(|\breturn\b|\bthrow\b|->", code):
            break
        for st, names in fields.items():
            if any(_word(n, ln) for n in names) or _word(st, ln):
                closed.add(st)
    return groups, at, written


@functools.lru_cache(maxsize=64)
def _entry_storage_ok(text: str, storage: str) -> bool:
    """Nothing but the image copy, the `new Storage`, `.unalias()` and the item declarations names the storage, and no
    item of it is named on a SET ADDRESS line (`DetMvs.`)."""
    lines = text.splitlines()
    names = {d.group(1) for ln in lines if (d := _FIELD_LINE.match(ln)) and d.group(3) == storage}
    copy = re.compile(rf"System\.arraycopy\(IMAGE_{storage}, 0, {storage}\.bytes, 0, IMAGE_{storage}\.length\);")
    for ln in lines:
        if _FIELD_LINE.match(ln):
            continue
        if "DetMvs." in ln and any(_word(n, ln) for n in names):
            return False
        if _word(storage, ln) and not (
            copy.search(ln) or f"new Storage(IMAGE_{storage}.length)" in ln or ln.strip() == f"{storage}.unalias();"
        ):
            return False
        if _word(f"IMAGE_{storage}", ln) and not (copy.search(ln) or "new Storage" in ln or "Base64" in ln):
            return False
    return True


def entry_fill(text: str, _spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """The entry paragraph blanks a table before anything reads it (straight-line `moveFigurative` SPACES / ZEROS of
    group items, ahead of every PERFORM / branch / other use of the storage):
    - a changed byte of the storage's initial image lies in a blanked range: the fill overwrites it unread;
    - a fill deleted, or its offset / length moved, is a no-op when every byte of both ranges already holds the fill
      byte (initial image, or an earlier fill) and both stay inside the storage."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    lines = text.splitlines()
    if line < 2 or line > len(lines):
        return None
    scan = _entry_scan(text)
    if scan is None:
        return None
    if re.match(_LITERAL_LINE, before) and re.match(_LITERAL_LINE, after):
        owner = None
        for k in range(line - 1, 0, -1):
            m = re.search(r"IMAGE_(\w+) = Base64", lines[k - 1])
            if m:
                owner = m.group(1)
                break
            if not re.match(_LITERAL_LINE, lines[k - 1]):
                return None
        if owner is None or not _entry_storage_ok(text, owner):
            return None
        old = _image(text, owner)
        new = _image("\n".join([*lines[: line - 1], after, *lines[line:]]), owner)
        if old is None or new is None or len(old) != len(new):
            return None
        changed = [o for o in range(len(old)) if old[o] != new[o]]
        blanked = scan[2].get(owner, {})
        if changed and all(o in blanked for o in changed):
            return {"result": "inert-image", "fact": f"image byte(s) {changed[0]}..{changed[-1]} of {owner} are filled by the entry paragraph before anything reads {owner}"}  # fmt: skip
        return None
    groups, at, _ = scan
    if line not in at:
        return None
    st, a, b, v, earlier = at[line]
    if after.strip().startswith("/*"):
        a2, b2 = a, a
    else:
        mutated = _fill_parse(after, groups)
        if not mutated or mutated[0] != st or mutated[3] != v:
            return None
        a2, b2 = mutated[1], mutated[2]
    lo, hi = min(a, a2), max(b, b2)
    img = _image(text, st)
    if img is None or lo < 0 or hi > len(img) or not _entry_storage_ok(text, st):
        return None
    if any(earlier.get(o, img[o]) != v for o in range(lo, hi)):
        return None
    return {"result": "inert-image", "fact": f"bytes {lo}..{hi - 1} of {st} already hold the fill byte {v:#04x} when this fill runs: it changes nothing"}  # fmt: skip


def cobol_store_dominated(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A `Cobol.store(fX, ...)` deleted or mutated whose target field is unconditionally overwritten by a subsequent
    `Cobol.store(G, ...)` at the same block depth in the same method before any read, call, or exit."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    m = _COBOL_STORE.match(before)
    mv = None if m else _COBOL_MOVE.match(before)
    if m:
        if not _comment_or(_COBOL_STORE, after):
            return None
        target = m.group(1)
    elif mv:
        if not _comment_or(_COBOL_MOVE, after):
            return None
        target = mv.group(2)
    else:
        return None
    at = int(mutant["line"])
    where = _span(spans, at)
    if not where or "->" in before:
        return None
    lines = text.splitlines()
    owner = next(
        (d.group(3) for ln in lines if (d := _FIELD_LINE.match(ln)) and d.group(1) == target),
        None,
    )
    if owner is None or _storage_users(text, owner) is None:
        return None
    ranges = _storage_field_ranges(lines, owner)
    if ranges is None or target not in ranges:
        return None
    fa, fb = ranges[target]
    overlapping = {n for n, (a, b) in ranges.items() if a < fb and b > fa}
    depth = _depth_starts(text)
    base_depth = depth[at - 1]
    for s in range(at + 1, where[1]):
        ln = lines[s - 1]
        if depth[s - 1] < base_depth:
            return None
        if depth[s - 1] == base_depth and "->" not in ln:
            g = _pure_cobol_store(ln, overlapping)
            if g and g in ranges and ranges[g][0] <= fa and ranges[g][1] >= fb:
                return {"result": "store-dominates-read", "fact": f"{target} at line {at} is unconditionally overwritten by {g} at line {s} before any read"}  # fmt: skip
        if any(_word(f, ln) for f in overlapping) or any(kw in ln for kw in ("perform(", "return", "throw")):
            return None
    return None


_BINARY_FULL = re.compile(r"^(\s*private final Field (\w+) = Field\.binary\((\w+), (\d+), (\d+), )(\d+)(, (?:true|false), (?:true|false)\);\s*)$")  # fmt: skip
_LEN_WRITE = re.compile(r"DetCics\.typed\(\w+, (\w+), |DetJustify\.place\(\w+, (\w+), ")


def map_length_scale(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """The scale of a symbolic-map length item (`fN_XL = Field.binary(S, off, d, SCALE, ...)`) that the program never
    names: the port stores only a typed text's length (`DetCics.typed` / `DetJustify.place`, never negative) and reads
    it only as `DetCics.subfields(..., L, ...)`, which tests `== -1` (the cursor). The storage's only group writes are
    LOW-VALUES fills and its image has no X'FF' in the window, so no input makes the item -1 at any scale (-1 needs a
    negative raw value, and 12 at scale 1 is 120, not -1)."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    b, a = _BINARY_FULL.match(before), _BINARY_FULL.match(after)
    if not b or not a or b.group(1) != a.group(1) or b.group(7) != a.group(7):
        return None
    name, storage, off, digits = b.group(2), b.group(3), int(b.group(4)), int(b.group(5))
    size = _field_bytes("binary", digits)
    if size is None or not name.endswith("L") or _storage_users(text, storage) is None:
        return None
    for ln in text.splitlines():
        if not _word(name, ln) or _FIELD_LINE.match(ln):
            continue
        sub = _SUBFIELDS.search(ln)
        if sub and sub.group(3) == name:
            continue
        w = _LEN_WRITE.search(ln)
        if w and name in w.groups() and len(re.findall(rf"\b{re.escape(name)}\b", ln)) == 1:
            continue
        return None
    group = [d.group(1) for ln in text.splitlines() if (d := _FIELD_LINE.match(ln)) and d.group(2) == "group" and d.group(3) == storage]  # fmt: skip
    for ln in text.splitlines():
        if any(_word(g, ln) for g in group) and not (_FIELD_LINE.match(ln) or "Figurative.LOW_VALUES" in ln or "(byte) 0);" in ln or ln.lstrip().startswith("//")):  # fmt: skip
            return None
    img = _image(text, storage)
    if img is None or 0xFF in img[off : off + size]:
        return None
    return {"result": "map-length-scale", "fact": f"{name} is only stored as a text length and read as == -1, which no scale makes true"}  # fmt: skip


_RETURN_AREA = re.compile(r"^(\s*\w+\.returnTransid\(.*, )(\d+)(, Cobol\.commarea\(\w+, )(\d+)(\)\.bytes\);\s*)$")


def return_area_cut(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """The size of `Cobol.commarea(F, N).bytes` passed as a RETURN's raw area: the forge's `areaOf` cuts the area to the
    RETURN's LENGTH literal L (the next task's EIBCALEN), so a size N that stays >= L on both sides gives the same
    first L bytes (a record's own bytes, then the same opaque tail) and nothing past L is carried."""
    b, a = _RETURN_AREA.match(mutant.get("before") or ""), _RETURN_AREA.match(mutant.get("after") or "")
    if not b or not a or b.group(1) != a.group(1) or b.group(3) != a.group(3) or b.group(5) != a.group(5):
        return None
    length, was, now = int(b.group(2)), int(b.group(4)), int(a.group(4))
    if was == now or was < length or now < length or b.group(2) != a.group(2):
        return None
    return {"result": "return-area-cut", "fact": f"RETURN LENGTH({length}) cuts the area to {length} bytes, so commarea size {was} vs {now} (both >= {length}) carries the same bytes"}  # fmt: skip


_GOTO_DECL = re.compile(r"^\s*private static final int GOTO = (\d+) << (\d+);\s*$")
_GOTO_USE = re.compile(
    r"^\s*(?:(?:if \((?:true|to >= 0)\) )?return GOTO \| [\w.\[\]]+;|case \d+: return GOTO \| \d+;"
    r"|boolean jumped = \(next & GOTO\) != 0;|next &= ~GOTO;)\s*$"
)
_BIG_SHIFT = re.compile(r"<<\s*(?:1\d|2\d|30)\b")
_NEXT_BOUND = re.compile(r"\bnext >= (\d+)\)")


def goto_flag_bit(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """The dispatcher's GO TO flag (`GOTO = 1 << 20`) moved to another single bit. The port only ever ORs it onto a
    paragraph index (`return GOTO | n`), tests it (`(next & GOTO) != 0`) and clears it (`next &= ~GOTO`); no other
    line names it and no other constant shifts into the high bits. A single bit above every paragraph index (the
    dispatcher's `next >= N` bound) and inside an int is the same flag."""
    b, a = _GOTO_DECL.match(mutant.get("before") or ""), _GOTO_DECL.match(mutant.get("after") or "")
    if not b or not a:
        return None
    old, new = int(b.group(1)) << int(b.group(2)), int(a.group(1)) << int(a.group(2))
    if old == new or any(v <= 0 or v & (v - 1) or v >= 1 << 31 for v in (old, new)):
        return None
    bound = [int(m) for m in _NEXT_BOUND.findall(text)]
    if len(bound) != 1 or new <= bound[0]:
        return None
    for ln in text.splitlines():
        if _GOTO_DECL.match(ln):
            continue
        if _BIG_SHIFT.search(ln) or (re.search(r"\bGOTO\b", ln) and not _GOTO_USE.match(ln)):
            return None
    return {"result": "goto-flag-bit", "fact": f"GOTO is only ORed on, tested and cleared as one flag bit: bit {new.bit_length() - 1} is as good as bit {old.bit_length() - 1}"}  # fmt: skip


_EIB = "s_DFHEIBLK"
# A pure accessor: a literal or local, a `[0]`/`[1]` pick of a planned/counter response pair, a facade result's
# `.resp()` / `.resp2()` getter, the task's own number / transfer responses, a terminal-assign ternary. None of them
# writes anything or can throw, so storing one into an item nothing reads leaves no trace.
_PURE_RHS = r"(?:-?\w+(?:\[[01]\])?|ca\.calen\(\)|task\.(?:taskNumber|transferResp2?|resp2?)\(\)|\w+\.resp2?\(\)|DetCics\.resp\(\w+(?:\.resp2?\(\))?\)|\(assign\d+ == \d+ \? \d+ : \d+\))"  # fmt: skip
_EIB_STORE = re.compile(rf"^(\s*)Cobol\.store\((f\d+_\w+), BigDecimal\.valueOf\(({_PURE_RHS})\), (?:true|false), CS\);\s*$")  # fmt: skip
_EIB_MOVE = re.compile(r'^(\s*)Cobol\.move\((task\.transid\(\)|task\.termid\(\) == null \? "" : task\.termid\(\)), (f\d+_EIB\w+), CS\);\s*$')  # fmt: skip
_EIB_TIME_DATE_STORE = re.compile(r"^(\s*)Cobol\.store\((f\d+_EIB(?:TIME|DATE)), BigDecimal\.valueOf\(([^;]+)\), (?:true|false), CS\);\s*$")  # fmt: skip
_RESP_LOCAL = re.compile(r"^(\s*int )(resp\d+)( = )(.+);\s*$")
_RESP_KEEP = re.compile(r"^\s*(f\d+_\w+) = Cobol\.binary\(BigDecimal\.valueOf\((resp\d+)\), \d+, (?:true|false), (?:true|false), CS\);\s*$")  # fmt: skip
_RESP_TOKENS = re.compile(r"planned\d+\[[01]\]|received\d+\.isPresent\(\)")
_RESP_REST = re.compile(r"^[\s\d?:!=<>+()-]*$")
_LONG_USE = r"^\s*(?:private long {n};.*|{n} = 0L;|{n} = Cobol\.binary\(BigDecimal\.valueOf\({v}\), \d+, (?:true|false), (?:true|false), CS\);)\s*$"


def _only_written(name: str, line: str) -> bool:
    """`line` writes the item `name` (a store, or a move whose DESTINATION it is) and does not read it."""
    if re.match(rf"^\s*Cobol\.store\({re.escape(name)}, ", line):
        return True
    mv = _COBOL_MOVE.match(line)
    return bool(mv and mv.group(2) == name and not _word(name, mv.group(1)))


def _eib_unread(text: str) -> tuple[set[str], list[tuple[int, int]], int] | None:
    """(EIB fields only ever stored, byte ranges of the EIB fields that are read, EIB image length), or None when the
    program touches DFHEIBLK other than through its declared fields and the initial image copy."""
    names = _storage_users(text, _EIB)
    image = _image(text, _EIB)
    if not names or image is None:
        return None
    lines = text.splitlines()
    unread: set[str] = set()
    read: list[tuple[int, int]] = []
    for n in names:
        uses = [ln for ln in lines if _word(n, ln) and not _FIELD_LINE.match(ln)]
        decl = next(_FIELD_LINE.match(ln) for ln in lines if _FIELD_LINE.match(ln) and _FIELD_LINE.match(ln).group(1) == n)  # type: ignore[union-attr]  # fmt: skip
        if uses and all(_only_written(n, ln) for ln in uses):
            unread.add(n)
            continue
        size = _field_bytes(decl.group(2), int(decl.group(5)))
        if size is None:
            return None
        read.append((int(decl.group(4)), int(decl.group(4)) + size))
    return unread, read, len(image)


def _dead_long(text: str, name: str, var: str) -> bool:
    """`private long fN;` only initialised and assigned from the response local `var`: nothing reads it."""
    use = re.compile(_LONG_USE.format(n=re.escape(name), v=re.escape(var)))
    return all(use.match(ln) for ln in text.splitlines() if _word(name, ln))


def _resp_rhs(rhs: str) -> bool:
    return _RESP_REST.match(_RESP_TOKENS.sub("", rhs)) is not None


def eib_resp_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """EIBRESP / EIBRESP2 (any DFHEIBLK item the program only stores into): a store the response of a SEND / RECEIVE MAP
    writes into an item nothing reads, in its planned index (RESP vs RESP2), deleted, or fed by a response local whose
    only consumers are such stores (and a WS-RESP nothing reads); and the item's own declaration moved or resized onto
    bytes no read EIB item covers (inside the image). The stores drop high digits, so no value can fail."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    state = None
    store, decl = _EIB_STORE.match(before) or _EIB_TIME_DATE_STORE.match(before), _FIELD_LINE.match(before)
    move = _EIB_MOVE.match(before)
    local, keep = _RESP_LOCAL.match(before), _RESP_KEEP.match(before)
    if not (store or decl or local or keep or move):
        return None
    state = _eib_unread(text)
    if state is None:
        return None
    unread, read, size = state
    fact = None
    if store and store.group(2) in unread:
        again = _EIB_STORE.match(after) or _EIB_TIME_DATE_STORE.match(after)
        if after.strip().startswith("/*") or (again and again.group(2) == store.group(2)):
            fact = f"{store.group(2)} is only stored into and no read EIB item shares its bytes: the stored value is never seen"  # fmt: skip
    elif move and move.group(3) in unread:
        again = _EIB_MOVE.match(after)
        if after.strip().startswith("/*") or (again and again.group(3) == move.group(3)):
            fact = f"{move.group(3)} is only written (a move of the task's own id) and no read EIB item shares its bytes: the moved value is never seen"  # fmt: skip
    elif decl and decl.group(1) in unread:
        new = _FIELD_LINE.match(after)
        if new and new.group(1) == decl.group(1) and new.group(2) == decl.group(2) and new.group(3) == decl.group(3) and re.sub(r"\d+", "N", before) == re.sub(r"\d+", "N", after):  # fmt: skip
            width = _field_bytes(new.group(2), int(new.group(5)))
            if width is not None:
                low = int(new.group(4))
                if low + width <= size and not any(low < b and a < low + width for a, b in read):
                    fact = f"{decl.group(1)} is only stored into: bytes {low}..{low + width - 1} of {_EIB} are in no read EIB item"  # fmt: skip
    elif local and _resp_rhs(local.group(4)):
        new = _RESP_LOCAL.match(after)
        var = local.group(2)
        if new and new.group(2) == var and _resp_rhs(new.group(4)):
            lines = text.splitlines()
            for ln in lines:
                if not _word(var, ln) or _RESP_LOCAL.match(ln):
                    continue
                st, assign = _EIB_STORE.match(ln), re.match(r"^\s*(f\d+_\w+) = ", ln)
                if st and st.group(2) in unread and st.group(3) == var:
                    continue
                if assign and _dead_long(text, assign.group(1), var):
                    continue
                return None
            fact = f"{var} only feeds stores into items nothing reads"
    elif keep and _dead_long(text, keep.group(1), keep.group(2)):
        new = _RESP_KEEP.match(after)
        if after.strip().startswith("/*") or (new and new.group(1, 2) == keep.group(1, 2)):
            fact = f"{keep.group(1)} (WS-RESP) is never read: what is kept in it is never seen"
    if not fact:
        return None
    return {"result": "eib-resp-unread", "fact": fact}


# ---- EIBCALEN: the entry chain's `calen` local, stored into an item nothing reads (#7955) ----
_CALEN_CHAIN = re.compile(r"^(\s*)calen = DetCics\.eibCalen\(task, (\d{1,4})\);\s*$")
_CALEN_INIT = re.compile(r"^(\s*)int calen = (\d);\s*$")
_CALEN_IF = re.compile(r"^(\s*)if \(calen == (\d) && task\.linkArea\(\) != null\) \{\s*$")
_CALEN_LINK = re.compile(r"^\s*calen = DetCics\.eibCalen\(task, task\.linkArea\(\)\.length\);\s*$")
_CALEN_STORE = re.compile(r"^\s*Cobol\.store\((f\d+_EIBCALEN), BigDecimal\.valueOf\(calen\), (?:true|false), CS\);\s*$")
_CALEN_USES = (_CALEN_CHAIN, _CALEN_INIT, _CALEN_IF, _CALEN_LINK, _CALEN_STORE)
_CALEN_HEAD = re.compile(r"^(\s*)(\} else )?if \(ca instanceof (\w+)\) \{\s*$")
_CA_DECL = re.compile(r"^\s*Object ca = task\.hasCommarea\(\) \? task\.commarea\(Object\.class\) : null;\s*$")
_CALEN_IF_ROR = re.compile(r"^(\s*)if \(calen (!=|<=|>=|<|>) (\d) && task\.linkArea\(\) != null\) \{\s*$")


def _calen_chain_closed(lines: list[str]) -> bool:
    """From the first `ca instanceof` header to the `calen == 0` test, every line is a header, a `calen = eibCalen(..)`
    arm or a closing brace, and no other line names `ca` (but its one declaration): the chain only sets `calen`."""
    first = next((i for i, ln in enumerate(lines) if _CALEN_HEAD.match(ln)), None)
    last = next((i for i, ln in enumerate(lines) if _CALEN_IF.match(ln)), None)
    if first is None or last is None or last < first:
        return False
    if not all(_CALEN_HEAD.match(ln) or _CALEN_CHAIN.match(ln) or ln.strip() == "}" for ln in lines[first:last]):
        return False
    inside = set(range(first, last))
    return all(i in inside or _CA_DECL.match(ln) for i, ln in enumerate(lines) if _word("ca", ln))


_RC_DECL = re.compile(
    r"^(\s*private final Field (f\d+_GG_RETURN_CODE) = Field\.binary\(s_GG_RETURN_CODE, )(\d+), (\d+), (\d+), (true|false), (true|false)\);\s*$"
)
_RC_COPY = re.compile(
    r"^\s*System\.arraycopy\(IMAGE_s_GG_RETURN_CODE, (\d+), s_GG_RETURN_CODE\.bytes, (\d+), (.+)\);\s*$"
)
_RC_IMAGE = re.compile(
    r'IMAGE_s_GG_RETURN_CODE = Base64\.getDecoder\(\)\.decode\(String\.join\("",\s*((?:"[^"]*",?\s*)+)\)\);'
)


def return_code_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """CICS case only: the generated RETURN-CODE shadow `GG_RETURN_CODE` (its `Field.binary` declaration, or the
    `System.arraycopy` of its image in `initialState`) is read only in `runProgram` / `runBatch`, and no other method
    calls either, so a CICS task (`runTask`) never sees a change to it. `Field.binary` only stores its arguments (it
    never checks them against the storage), so any declaration edit is unseen; an `arraycopy` edit must stay inside the
    image's decoded size, or it would throw in initialState instead."""
    import base64  # noqa: PLC0415

    before, after = mutant.get("before") or "", mutant.get("after") or ""
    decl, copy = _RC_DECL.match(before), _RC_COPY.match(before) if not _RC_DECL.match(before) else None
    if not decl and not (copy and re.match(r"IMAGE_s_GG_RETURN_CODE\.length$", copy.group(3).strip())):
        return None
    img = _RC_IMAGE.search(text)
    if not img:
        return None
    size = len(base64.b64decode("".join(re.findall(r'"([^"]*)"', img.group(1)))))
    if size < 1:
        return None
    if decl:
        new = _RC_DECL.match(after)
        if not new or new.group(1) != decl.group(1):
            return None
        name = decl.group(2)
    else:
        name = None
        if after.strip().startswith("/*"):
            pass
        else:
            new = _RC_COPY.match(after)
            if not new:
                return None
            src, dst, count = int(new.group(1)), int(new.group(2)), new.group(3).strip()
            n = size if count == "IMAGE_s_GG_RETURN_CODE.length" else int(count) if count.isdigit() else -1
            if n < 0 or src + n > size or dst + n > size:
                return None
    # every other mention of the storage or the field sits in runProgram / runBatch (declaration, image and copy aside)
    allowed = {"runProgram", "runBatch"}
    lines = text.splitlines()
    for i, ln in enumerate(lines, 1):
        if not re.search(r"GG_RETURN_CODE", ln):
            continue
        if _RC_DECL.match(ln) or "IMAGE_s_GG_RETURN_CODE = " in ln or "Storage s_GG_RETURN_CODE = new Storage(" in ln:
            continue
        if _RC_COPY.match(ln) or ln.strip() == "s_GG_RETURN_CODE.unalias();" or re.fullmatch(r'\s*"[^"]*"\)\);', ln):
            continue
        if enclosing(spans, i) not in allowed:
            return None
    if "\n".join(lines).count("IMAGE_s_GG_RETURN_CODE") < 1:
        return None
    for m, ss in spans.items():
        body = "\n".join("\n".join(lines[a - 1 : b]) for a, b in ss)
        if m not in allowed and re.search(r"\b(?:runProgram|runBatch)\(", body):
            return None
    if re.search(
        r"\b(?:runProgram|runBatch)\(", "\n".join(l for i, l in enumerate(lines, 1) if enclosing(spans, i) is None)
    ):
        return None
    return {
        "result": "return-code-unread",
        "fact": f"GG_RETURN_CODE{f' ({name})' if name else ''} is read only in runProgram / runBatch, which a CICS task never enters",
    }


def eib_calen_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """The `runTask` entry chain `calen = DetCics.eibCalen(task, N)` (one per COMMAREA class the task may carry), its
    `int calen = 0` start and the `calen == 0` test before the link-area fallback: `calen` only ever reaches
    `Cobol.store(fN_EIBCALEN, ...)`, and nothing reads EIBCALEN, so a changed constant (the same shape), a deleted
    assignment or another start value is never seen. `DetCics.eibCalen` only reads the task's EIBCALEN, and the fallback
    is guarded by `linkArea() != null`, so no edit in the class can throw or change a branch outside `calen`."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    head = _CALEN_HEAD.match(before)
    negated = bool(head) and after == before.replace(f"if (ca instanceof {head.group(3)})", f"if (!(ca instanceof {head.group(3)}))")  # fmt: skip
    ror = _CALEN_IF.match(before) and (m := _CALEN_IF_ROR.match(after)) and m.group(3) == _CALEN_IF.match(before).group(2)  # type: ignore[union-attr]  # fmt: skip
    kinds = [m for m in (_CALEN_CHAIN.match(before), _CALEN_INIT.match(before), _CALEN_IF.match(before)) if m]
    if head and not negated:
        return None
    link = _CALEN_LINK.match(before) and after.strip().startswith("/*")  # the guarded link-area fallback, deleted
    if not kinds and not link and not negated:
        return None
    state = _eib_unread(text)
    if state is None:
        return None
    store = [m for ln in text.splitlines() if (m := _CALEN_STORE.match(ln))]
    if len(store) != 1 or store[0].group(1) not in state[0]:
        return None
    for ln in text.splitlines():
        if _word("calen", ln) and not any(p.match(ln) for p in _CALEN_USES):
            return None
    if negated:
        if not _calen_chain_closed(text.splitlines()):
            return None
        return {"result": "eib-calen-unread", "fact": "calen only feeds a store into EIBCALEN, which nothing reads, and `ca` is read only by the chain's own instanceof tests: a negated test only changes which constant calen gets, never seen"}  # fmt: skip
    if ror:
        return {"result": "eib-calen-unread", "fact": "calen only feeds a store into EIBCALEN, which nothing reads: the link-area fallback (guarded by linkArea() != null) runs on another test, and it only sets calen, never seen"}  # fmt: skip
    if link:
        return {"result": "eib-calen-unread", "fact": "calen only feeds a store into EIBCALEN, which nothing reads: the deleted link-area fallback (guarded by linkArea() != null, which only reads the length) is never seen"}  # fmt: skip
    first = kinds[0]
    if after.strip().startswith("/*") and _CALEN_CHAIN.match(before):
        return {"result": "eib-calen-unread", "fact": "calen only feeds a store into EIBCALEN, which nothing reads: the deleted assignment is never seen"}  # fmt: skip
    same = next((p for p in (_CALEN_CHAIN, _CALEN_INIT, _CALEN_IF) if p.match(before) and p.match(after)), None)
    if same is None or same.match(after).group(1) != first.group(1):  # type: ignore[union-attr]
        return None
    if re.sub(r"\d+", "N", before) != re.sub(r"\d+", "N", after):
        return None
    return {"result": "eib-calen-unread", "fact": "calen only feeds a store into EIBCALEN, which nothing reads: another constant in the chain is never seen"}  # fmt: skip


# ---- CommareaBinding's typed DTO size, while EIBCALEN is never read (#9630) ----
_TYPED_SIZE = re.compile(r"^\s*(\.typed\(\w+\.class, )([1-9]\d*)(, .*)$")
_BOUND_CALEN_STORE = re.compile(r"^\s*Cobol\.store\((f\d+_EIBCALEN), BigDecimal\.valueOf\(ca\.calen\(\)\), (?:true|false), CS\);\s*$")  # fmt: skip


def commarea_size_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`.typed(X.class, N, ..)` with another positive size, in a port whose only use of `ca.calen()` is a store into an
    EIBCALEN nothing reads. In `CommareaBinding` the size only sets `calen` when the task states no EIBCALEN. `calen`
    then reaches that store, the `layouts() && calen == 0` test (both sizes are positive) and the exact-length view,
    which needs `task.exactCommarea()`: a runner states that only beside a stated EIBCALEN (`commarea_length`), and then
    `calen` is that length whatever the size. So no run can tell the two sizes apart."""
    old = _TYPED_SIZE.match(mutant.get("before") or "")
    new = _TYPED_SIZE.match(mutant.get("after") or "")
    if not old or not new or old.group(1, 3) != new.group(1, 3) or old.group(2) == new.group(2):
        return None
    state = _eib_unread(text)
    if state is None:
        return None
    uses = [ln for ln in text.splitlines() if _word("calen", ln)]
    stores = [_BOUND_CALEN_STORE.match(ln) for ln in uses]
    if not uses or not all(m and m.group(1) in state[0] for m in stores):
        return None
    return {"result": "eib-calen-unread", "fact": "the typed size only sets EIBCALEN when the task states none, EIBCALEN is never read and both sizes are positive: the other size is never seen"}  # fmt: skip


# ---- caBack never assigned past its no-op (#9630) ----
_CABACK_DECL = re.compile(r"^\s*private Runnable caBack = \(\) -> \{ \};\s*$")
_CABACK_ASSIGN = re.compile(r"\bcaBack\s*=(?!=)")
_CABACK_NOOP = re.compile(r"^\s*caBack = \(\) -> \{ \};\s*$")
_CABACK_RUN = re.compile(r"^\s*caBack\.run\(\);\s*$")


def caback_noop(text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]) -> dict[str, str] | None:
    """`caBack.run();` deleted in a port whose `caBack` (the copy-the-COMMAREA-back hook of a program with a COMMAREA)
    is declared `() -> { }` and only ever assigned that same no-op (a program with no LINKAGE COMMAREA): the call does
    nothing, so deleting it shows nothing. Any other assignment of `caBack`, in any form, and the fact is withheld."""
    before = mutant.get("before") or ""
    if not (_CABACK_RUN.match(before) or _CABACK_NOOP.match(before)) or not (mutant.get("after") or "").strip().startswith("/*"):  # fmt: skip
        return None
    lines = text.splitlines()
    if sum(1 for ln in lines if _CABACK_DECL.match(ln)) != 1:
        return None
    for ln in lines:
        if _CABACK_ASSIGN.search(ln) and not _CABACK_DECL.match(ln) and not _CABACK_NOOP.match(ln):
            return None
    what = "the per-task reset to it" if _CABACK_NOOP.match(before) else "caBack.run()"
    return {"result": "caback-noop", "fact": f"caBack is declared and only ever assigned `() -> {{ }}`, so {what} does nothing: the deleted line is never seen"}  # fmt: skip


_GOBACK_THROW = re.compile(r"\bthrow new Goback\(\)")
_RETURN_THROW = re.compile(r"^\s*if \(true\) throw new Goback\(\);\s*$")
_XCTL_THROW = re.compile(r'^\s*if \("NORMAL"\.equals\((xr\d+)\)\) throw new Goback\(\);\s*$')


def _tail_guard_false(text: str, spans: dict[str, list[tuple[int, int]]]) -> bool:
    """The runTask tail's `if (!task.ended())` is never true: every Goback follows an ending RETURN / NORMAL XCTL (or is
    the never-entered PERFORM tail) and the port has no `abended()` throw."""
    lines = text.splitlines()
    if any("throw abended()" in ln for ln in lines) or _no_label_flow(text, spans) is None:
        return False
    perform = spans.get("perform")
    if not perform or len(perform) != 1:
        return False
    for k, ln in enumerate(lines, 1):
        if not _GOBACK_THROW.search(ln):
            continue
        if perform[0][0] <= k <= perform[0][1]:
            continue  # the PERFORM loop's own tail
        prev = next((lines[j].strip() for j in range(k - 2, -1, -1) if lines[j].strip()), "")
        if _RETURN_THROW.match(ln) and re.match(r"task\.returnTransid\(.*\);$", prev):
            continue
        m = _XCTL_THROW.match(ln)
        if m and re.match(rf"String {m.group(1)} = task\.xctl\(.*\);$", prev):
            continue
        return False
    return True


def caback_after_end(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """The `caBack.run();` deleted from the runTask tail `if (!task.ended()) { caBack.run(); task.returnTransid(null, null); }`
    (a GOBACK is a RETURN): it runs only when a Goback left the task un-ended. Every `throw new Goback()` of the port
    follows a plain `task.returnTransid(..)` (ends the task) or a `task.xctl(..)` that answered NORMAL (ends it), or is
    the PERFORM loop's fall-off tail, which `_no_label_flow` shows is never entered; and the port has no `abended()`
    throw. So the tail's guard is always false and the deleted call is never seen. Anything else and the fact is withheld."""
    if not _CABACK_RUN.match(mutant.get("before") or "") or not (mutant.get("after") or "").strip().startswith("/*"):
        return None
    lines = text.splitlines()
    at = int(mutant["line"])
    if (
        at < 2
        or at >= len(lines)
        or lines[at - 2].strip() != "if (!task.ended()) {"
        or not lines[at].strip().startswith("task.returnTransid(null, null);")
    ):
        return None
    if not _tail_guard_false(text, spans):
        return None
    return {"result": "caback-after-end", "fact": "the tail's caBack.run() runs only when the task has not ended, and every Goback follows a RETURN or a successful XCTL (each ends the task) or the never-entered PERFORM tail: the guard is always false, the deleted call is never seen"}  # fmt: skip


_RETURN_NULL = re.compile(r"^\s*task\.returnTransid\(null, null\);")


def return_tail_deleted(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`task.returnTransid(null, null);` (a GOBACK is a RETURN) deleted. In the runTask tail it sits under
    `if (!task.ended())`, which `_tail_guard_false` shows is never true. In the paragraph a GOBACK compiles to
    (`caBack.run(); task.returnTransid(null, null); if (true) throw new Goback();`) the Goback is caught by the one
    `catch (Goback` of runTask (the other catches are the stand-alone entries `runProgram` / `runBatch`, which a CICS
    port is never driven through: its `task` is null there and any RETURN throws; nothing runs between the throw and
    the catch: the only `finally` blocks are the formatting swaps of those entries), and the
    tail then runs the same pair (the task is not ended), so the RETURN event is emitted once either way; the second
    `caBack.run()` changes nothing: caBack is the no-op or `ca::toCaller`, which writes the same area to the caller
    again and nothing runs in between."""
    before = mutant.get("before") or ""
    if not _RETURN_NULL.match(before) or not (mutant.get("after") or "").strip().startswith("/*"):
        return None
    lines = text.splitlines()
    at = int(mutant["line"])
    if not 3 <= at <= len(lines):
        return None
    if lines[at - 3].strip() == "if (!task.ended()) {" and _CABACK_RUN.match(lines[at - 2]):
        if _tail_guard_false(text, spans):
            return {"result": "return-tail-deleted", "fact": "the tail's RETURN runs only when the task has not ended, and every Goback follows a RETURN or a successful XCTL (each ends the task) or the never-entered PERFORM tail: the guard is always false, the deleted call is never seen"}  # fmt: skip
        return None
    if not (_CABACK_RUN.match(lines[at - 2]) and _RETURN_THROW.match(lines[at])):
        return None
    owners = {"catch": [], "finally": []}
    current = ""
    for ln in lines:
        head = re.match(r"^    (?:public|private|protected)?\s*[\w<>\[\], ]+ (\w+)\([^;]*\{\s*$", ln)
        if head:
            current = head.group(1)
        for word in owners:
            if re.search(rf"\b{word}\b" + (r" \(Goback\b" if word == "catch" else ""), ln):
                owners[word].append(current)
    if owners["catch"].count("runTask") != 1 or any(o not in ("runTask", "runProgram", "runBatch") for o in owners["catch"] + owners["finally"]):  # fmt: skip
        return None
    tail = [k for k, ln in enumerate(lines) if ln.strip() == "if (!task.ended()) {"]
    if len(tail) != 1 or not _CABACK_RUN.match(lines[tail[0] + 1]) or not _RETURN_NULL.match(lines[tail[0] + 2]) or lines[tail[0] + 3].strip() != "}":  # fmt: skip
        return None
    if any("throw abended()" in ln for ln in lines):
        return None
    if sum(1 for ln in lines if _CABACK_DECL.match(ln)) != 1:
        return None
    for ln in lines:  # caBack is the no-op or CommareaBinding.toCaller (`back.run()`: the same bytes written again)
        if _CABACK_ASSIGN.search(ln) and not (
            _CABACK_DECL.match(ln) or _CABACK_NOOP.match(ln) or _CABACK_BIND.match(ln)
        ):
            return None
    return {"result": "return-tail-deleted", "fact": "the paragraph's Goback is caught by the port's one catch and the runTask tail (task not ended) then runs the same caBack.run() and RETURN: the event is emitted once either way, and the repeated caBack.run() (the no-op or the COMMAREA hand-back) rewrites the same bytes"}  # fmt: skip


_DFHCA_FIELD = re.compile(r"^\s*private final Field (\w+) = Field\.\w+\(s_DFHCOMMAREA\b")
_DFHCA_PLUMB = re.compile(
    r"in_\w+\(\w+, s_DFHCOMMAREA, 0\)|fill_\w+\(\w+, s_DFHCOMMAREA, 0\)"
    r"|DetCics\.(?:loadCommarea|restoreCommarea)\(s_DFHCOMMAREA, "
    r"|s_DFHCOMMAREA\.bytes\.length|s_DFHCOMMAREA\.bytes = java\.util\.Arrays\.copyOf\(caWhole, calen\)"
    r"|= s_DFHCOMMAREA\.bytes;|s_DFHCOMMAREA\.beyond (?:= null|!= null)"
    r"|System\.arraycopy\(IMAGE_s_DFHCOMMAREA, 0, s_DFHCOMMAREA\.bytes, 0, IMAGE_s_DFHCOMMAREA\.length\)"
    r"|System\.arraycopy\(s_DFHCOMMAREA\.(?:bytes|beyond), 0, raw, "
    r"|IMAGE_s_DFHCOMMAREA|Storage s_DFHCOMMAREA = new Storage\("
    r"|s_DFHCOMMAREA\.unalias\(\)"  # det emits `<storage>.unalias();` for every storage when the program uses SET ADDRESS OF (program.py initialState, local_reset)
    r"|CommareaBinding\.of\(task, s_DFHCOMMAREA, "  # #10910: cobolrt's binding (det/program.py `_cics_parts`)
)


_CABACK_BIND = re.compile(r"^\s*caBack = ca::toCaller;\s*$")


def caback_commarea_unwritten(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`caBack.run();`, or the one `caBack = ca::toCaller;` that binds it, deleted in a port whose LINKAGE area (`s_DFHCOMMAREA`) the program never writes: the hand-back
    copies the area back to the caller's, so with the area unchanged it hands back the bytes the caller passed. Withheld
    unless every use of `s_DFHCOMMAREA` is the loading / restoring plumbing or a Field declared over it, and every
    such Field appears only as the SOURCE (first argument) of a `Cobol.move(`; any other use, in any form, is a write."""
    before = mutant.get("before") or ""
    bind = _CABACK_BIND.match(before) is not None
    if not (bind or _CABACK_RUN.match(before)) or not (mutant.get("after") or "").strip().startswith("/*"):
        return None
    lines = text.splitlines()
    if bind:
        # any other live assignment would be what caBack.run() runs instead: only the binding and the no-op may exist
        live = [ln for ln in lines if _CABACK_ASSIGN.search(ln) and not _CABACK_DECL.match(ln) and not _CABACK_NOOP.match(ln)]  # fmt: skip
        if len(live) != 1 or not _CABACK_BIND.match(live[0]):
            return None
    names = [m.group(1) for m in (_DFHCA_FIELD.match(ln) for ln in lines) if m]
    if "s_DFHCOMMAREA" not in text:  # no `names`: the program declares no item over the area at all
        return None
    for ln in lines:
        if "s_DFHCOMMAREA" in _DFHCA_PLUMB.sub("", ln) and not _DFHCA_FIELD.match(ln):
            return None
    for name in names:
        for ln in lines:
            if _DFHCA_FIELD.match(ln):
                continue
            for m in re.finditer(rf"\b{re.escape(name)}\b", ln):
                src = re.compile(rf"Cobol\.move\({re.escape(name)}(?:\.ref\([^;]*?\))?, (?!{re.escape(name)}\b)")
                if m.start() < 11 or not src.match(ln, m.start() - 11):
                    return None
    return {"result": "caback-commarea-unwritten", "fact": "the program never writes its LINKAGE area (every use of it is the loading plumbing or a Cobol.move source), so caBack.run() hands back the bytes the caller passed: deleting the call, or the binding it runs, is never seen"}  # fmt: skip


# ---- the likeliest wrong verdicts -------------------------------------------------------------------------------
# ---- cached items (#11193): the det translator keeps a scalar item as a Java value (`private String f4_WS_MESSAGE;`)
# and writes it to / reads it from the item's bytes only around a statement that needs them: `pack_fN()` (the value into
# the bytes, returning the item's Field) and `unpack_fN()` (the bytes back into the value). When a port moved to that
# shape, every survivor on those lines came back with a new id and four L5 programs dropped out (2026-12-18); these
# four shapes are the ones that dropped them. Each is conservative: any doubt -> None.
_CACHED_STORE = re.compile(r"^\s*(f\d+_\w+) = (.+);\s*$")
_ITEM_FIELD = re.compile(r"Field\.(\w+)\((s_\w+), (\d+), (\d+)")  # any kind: an unknown size counts as covering
_PIC_X = re.compile(r"//\s*\S+ PIC X\((\d+)\)")
_STRING_INTO = r'^\s*Cobol\.string\(pack_{name}\(\), null, CS, Cobol\.StringPart\.size\((?:"([^"]*)", CS|f\d+_\w+(?:\.at\([^;]*?\))?)\)'
_CONTROL = ("if ", "if(", "else", "switch", "for ", "for(", "while", "do ", "try", "catch", "finally", "}", "case ")
_OUTPUT_ONLY = {"Ceedays.call": {2}}  # LE callable -> 0-based argument positions it only writes (IBM: CEEDAYS's Lilian)


def _first_part(hit: re.Match[str]) -> int:
    """Bytes the STRING's first part surely writes: a literal's length; an item (no DELIMITED) at least one."""
    return len(hit.group(1)) if hit.group(1) is not None else 1


def _cached_decl(lines: list[str], name: str) -> str | None:
    """The declaration line of a cached item (a plain Java field, not a `final Field`), when there is exactly one."""
    decl = re.compile(rf"^\s*private (?:String|long|int|short|byte|double|BigDecimal) {re.escape(name)};")
    found = [ln for ln in lines if decl.match(ln)]
    return found[0] if len(found) == 1 else None


def _uses(name: str, line: str) -> bool:
    """`line` names the cached item, directly or through its pack / unpack helper."""
    return _word(name, line) or re.search(rf"\b(?:un)?pack_{re.escape(name)}\(", line) is not None


def _helper_lines(spans: dict[str, list[tuple[int, int]]], name: str) -> set[int]:
    out: set[int] = set()
    for kind in ("pack", "unpack"):
        for a, b in spans.get(f"{kind}_{name}", []):
            out.update(range(a, b + 1))
    return out


def _quiet(line: str) -> bool:
    """A line a straight-line scan may step over: blank or a comment."""
    s = line.strip()
    return not s or s.startswith("//")


def _plain_statement(line: str) -> bool:
    """A top-level statement that cannot transfer control (no perform, return, throw, branch or block)."""
    s = line.strip()
    return not (s.startswith(_CONTROL) or "perform(" in s or re.search(r"\b(?:return|throw)\b", s) or "->" in s
                or s.endswith("{"))  # fmt: skip


def _item_width(lines: list[str], spans: dict[str, list[tuple[int, int]]], name: str) -> int | None:
    """An alphanumeric cached item's length: its pack helper's Field, else the `PIC X(n)` the declaration names."""
    for a, b in spans.get(f"pack_{name}", []):
        for ln in lines[a - 1 : b]:
            m = _ITEM_FIELD.search(ln)
            if m and m.group(1) == "alphanumeric":
                return int(m.group(4))
    decl = _cached_decl(lines, name)
    m = _PIC_X.search(decl or "")
    return int(m.group(1)) if m else None


def _initial_value_unread(lines: list[str], spans: dict[str, list[tuple[int, int]]], name: str) -> bool:
    """Every entry calls initialState() and then perform(0, ..) with nothing between that names the item, and p0's
    straight-line start stores the item before anything reads it: the initial value is never read."""
    callers = [i for i, ln in enumerate(lines, 1) if re.match(r"^\s*initialState\(\);", ln)]
    if not callers:
        return False
    for c in callers:
        for ln in lines[c:]:
            if re.match(r"^\s*perform\(0, \d+\);", ln):
                break
            if _uses(name, ln) or "perform(" in ln or re.search(r"\b(?:return|throw)\b", ln):
                return False
        else:
            return False
    p0 = spans.get("p0") or []
    if len(p0) != 1:
        return False
    depth = _depth_starts("\n".join(lines) + "\n")
    for s in range(p0[0][0] + 1, p0[0][1]):
        ln = lines[s - 1]
        if _quiet(ln):
            continue
        store = _CACHED_STORE.match(ln)
        if depth[s - 1] == 2 and store and store.group(1) == name and not _uses(name, store.group(2)):
            return True
        if depth[s - 1] != 2 or _uses(name, ln) or not _plain_statement(ln):
            return False
    return False


def _next_string_into(lines: list[str], depth: list[int], at: int, end: int, name: str) -> re.Match[str] | None:
    """The `STRING ... INTO item` (no POINTER, first part a literal) that follows line `at` at its depth with only plain
    statements that do not name the item in between, else None."""
    pattern = re.compile(_STRING_INTO.format(name=re.escape(name)))
    for s in range(at + 1, end):
        ln = lines[s - 1]
        if _quiet(ln):
            continue
        if depth[s - 1] != depth[at - 1]:
            return None
        hit = pattern.match(ln)
        if hit:
            return hit
        if _uses(name, ln) or not _plain_statement(ln):
            return None
    return None


def cached_store_dead(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A store of a cached item no input sees: (a) its per-task initial value (in initialState) when p0 stores the item
    before any read; (b) a literal whose changed characters the STRING ... INTO item right after overwrites (STRING
    writes from the first byte and the first part is a literal at least that long)."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    m = _CACHED_STORE.match(before)
    at = int(mutant["line"])
    lines = text.splitlines()
    if not m or "->" in before or _uses(m.group(1), m.group(2)) or not _cached_decl(lines, m.group(1)):
        return None
    name = m.group(1)
    where = _span(spans, at)
    if not where:
        return None
    if enclosing(spans, at) == "initialState":
        if _initial_value_unread(lines, spans, name):
            return {"result": "store-dominates-read",
                    "fact": f"{name}'s initial value is stored again at the start of p0 before any read"}  # fmt: skip
        return None
    ma = _CACHED_STORE.match(after)
    old, new = re.fullmatch(r'"([^"]*)"', m.group(2)), re.fullmatch(r'"([^"]*)"', ma.group(2)) if ma else None
    if not ma or ma.group(1) != name or not old or not new or len(old.group(1)) != len(new.group(1)):
        return None
    changed = [k for k, (x, y) in enumerate(zip(old.group(1), new.group(1), strict=True)) if x != y]
    hit = _next_string_into(lines, _depth_starts(text), at, where[1], name)
    if changed and hit and max(changed) < _first_part(hit):
        return {"result": "store-dominates-read",
                "fact": f"the STRING INTO {name} right after line {at} rewrites character(s) {changed} of the literal"}  # fmt: skip
    return None


def cached_wide_truncated(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A cached alphanumeric item read back (unpack) or fitted (MOVE) wider than its length, when every read of the
    value is a MOVE into an alphanumeric item no longer than that length or its own pack (both truncate to the length):
    the extra characters never reach anything."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    shapes = (r"^\s*(f\d+_\w+) = Cobol\.text\(Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\), CS\);\s*$",
              r"^\s*(f\d+_\w+) = Cobol\.fit\((.+), (\d+)\);\s*$")  # fmt: skip
    lines = text.splitlines()
    for k, shape in enumerate(shapes):
        mb, ma = re.match(shape, before), re.match(shape, after)
        if not mb or not ma or mb.groups()[:-1] != ma.groups()[:-1] or int(ma.groups()[-1]) <= int(mb.groups()[-1]):
            continue
        name, width = mb.group(1), int(mb.groups()[-1])
        if not _cached_decl(lines, name) or _item_width(lines, spans, name) != width:
            return None
        if k == 0:
            img = _image(text, mb.group(2))
            if img is None or int(mb.group(3)) + int(ma.groups()[-1]) > len(img):
                return None
        widths = {d.group(1): int(d.group(5)) for ln in lines if (d := _FIELD_LINE.match(ln)) and d.group(2) == "alphanumeric"}  # fmt: skip
        helpers = _helper_lines(spans, name)
        move = re.compile(rf"^\s*Cobol\.move\({re.escape(name)}, (f\d+_\w+), CS\);\s*$")
        for i, ln in enumerate(lines, 1):
            if i in helpers or not _uses(name, ln) or _cached_decl([ln], name):
                continue
            store = _CACHED_STORE.match(ln)
            if store and store.group(1) == name and not _uses(name, store.group(2)):
                continue
            if re.fullmatch(rf"\s*unpack_{re.escape(name)}\(\);\s*", ln):
                continue
            mv = move.match(ln)
            if mv and widths.get(mv.group(1), width + 1) <= width:
                continue
            if _word(name, ln) is False and re.search(rf"\bpack_{re.escape(name)}\(\)", ln):
                continue  # the pack copies at most `width` bytes into the item
            return None
        return {"result": "solver-unobservable",
                "fact": f"{name} is read only through MOVEs into items of at most {width} bytes or its own pack, so "
                        "characters past its length never reach anything"}  # fmt: skip
    return None


def _storage_setup(line: str, storage: str) -> bool:
    """The storage's declaration or its per-task image copy: neither reads what a statement wrote."""
    return bool(re.match(rf"^\s*private final Storage {storage} = new Storage\(IMAGE_{storage}\.length\);\s*$", line)
                or re.match(rf"^\s*System\.arraycopy\(IMAGE_{storage}, 0, {storage}\.bytes, 0, IMAGE_{storage}\.length\);\s*$", line))  # fmt: skip


def _bytes_unread(text: str, storage: str, lo: int, hi: int, skip: set[int]) -> bool:
    """No Field anywhere in the program (declared or built inline, outside the lines in `skip`) covers bytes [lo, hi)
    of `storage`, and nothing touches the storage but its image copy and Fields: those bytes are never read."""
    img = _image(text, storage)
    if img is None or hi > len(img):
        return False
    for i, ln in enumerate(text.splitlines(), 1):
        if not _word(storage, ln) or _storage_setup(ln, storage):
            continue
        rest = ln
        for f in _ITEM_FIELD.finditer(ln):
            if f.group(2) != storage:
                continue
            rest = rest.replace(f.group(0), "", 1)
            if i in skip:
                continue
            size = int(f.group(4)) if f.group(1) == "numericEdited" else _field_bytes(f.group(1), int(f.group(4)))
            a = int(f.group(3))
            if size is None or (a < hi and a + size > lo):
                return False
        if _word(storage, rest):
            return False  # the storage passed or copied whole
    return True


_GLUE_PUT_TEXT = re.compile(
    r"^\s*Cobol\.putText\(Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\), (f\d+_\w+), CS\);\s*$"
)
_GLUE_WRITE = re.compile(
    r"^\s*Cobol\.(?:putText|store)\(Field\.(\w+)\((s_\w+), (\d+), (\d+)[^;]*\), "
    r"f\d+_\w+(?:, (?:true|false))?, CS\);\s*$"
)


def pack_neighbor_overwrite(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A group-typing pack helper (`pack_<group>()`, #10822) writes each typed field into the group's bytes, one
    straight-line statement per field. A text field's write made longer at the same offset writes the same first bytes
    (left-justified, space-padded) and spills only into bytes that later statements of the same helper write again
    before it returns: nothing can read the spilled bytes in between, so no input sees the change. A zoned / packed
    write made longer is not this: its digits shift right."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    line = int(mutant["line"])
    owner = enclosing(spans, line) or ""
    if not owner.startswith("pack_"):
        return None
    mb, ma = _GLUE_PUT_TEXT.match(before), _GLUE_PUT_TEXT.match(after)
    if not mb or not ma or (mb.group(1), mb.group(2), mb.group(4)) != (ma.group(1), ma.group(2), ma.group(4)):
        return None
    storage, o, n, n2 = mb.group(1), int(mb.group(2)), int(mb.group(3)), int(ma.group(3))
    img = _image(text, storage)
    if n2 <= n or img is None or o + n2 > len(img):
        return None  # (past the storage's end the write fails: that is seen)
    span = _span(spans, line)
    if span is None:
        return None
    lines = text.splitlines()
    need = set(range(o + n, o + n2))
    for ln in lines[line : span[1]]:  # the statements after the mutant's, to the helper's end
        if need and (w := _GLUE_WRITE.match(ln)):
            size = _field_bytes(w.group(1), int(w.group(4)))
            if size is None:
                return None
            if w.group(2) == storage:
                need -= set(range(int(w.group(3)), int(w.group(3)) + size))
            continue
        if not need:
            break
        return None  # anything else before the spill is covered: it might read it
    if need:
        return None
    return {"result": "solver-unobservable",
            "fact": f"{owner}: bytes {o + n}-{o + n2 - 1} of {storage} the longer write reaches are written again by "
                    "the same helper's later statements before it returns"}  # fmt: skip


_GLUE_ANY = re.compile(
    r"^\s*Cobol\.(putText|store)\(Field\.(\w+)\((s_\w+), (\d+), (\d+)([^;]*?)\), (f\d+_\w+)((?:, (?:true|false))?), "
    r"CS\);\s*$"
)
_DELETED = re.compile(r"^\s*/\*\s*(.*?)\s*\*/\s*$")


def _not_part_of(name: str, src: str) -> bool:
    """`name` appears in `src` neither alone nor at the end of a longer word (`pack_<name>()` counts as a mention)."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}\b", src) is None


def _storage_fields(text: str, storage: str) -> list[str]:
    return re.findall(rf"private final Field (f\d+_\w+) = Field\.\w+\({re.escape(storage)},", text)


def pack_overwritten(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A group-typing pack helper (#10822) whose every call is followed at once by a MOVE that writes the whole group
    (a group receiver is an alphanumeric MOVE: `padCopy` fills every byte) from a sender that reads none of the
    group's storage: what the helper wrote is overwritten before anything reads it. So a write of the helper deleted or
    moved inside the group, or the call itself deleted at such a site, changes nothing (`MOVE FUNCTION CURRENT-DATE TO
    WS-CURDATE-DATA` right after `pack_..._WS_CURDATE_DATA()`, #12394)."""
    line = int(mutant["line"])
    before, after = (mutant.get("before") or "").strip(), (mutant.get("after") or "").strip()
    lines = text.splitlines()
    owner = enclosing(spans, line) or ""
    call = re.fullmatch(r"pack_(f\d+_\w+)\(\);", before)
    if owner.startswith("pack_"):
        group = owner[len("pack_") :]
        mb = _GLUE_ANY.match(before)
        dele = _DELETED.match(after)
        ma = _GLUE_ANY.match(dele.group(1) if dele else after)
        if not mb or not ma or mb.group(3) != ma.group(3):
            return None
        o2, n2 = int(ma.group(4)), _field_bytes(ma.group(2), int(ma.group(5)))
        uses = [i for i, ln in enumerate(lines) if re.search(rf"\bpack_{re.escape(group)}\(\)", ln)]
        sites = [i for i in uses if re.fullmatch(rf"\s*pack_{re.escape(group)}\(\);\s*", lines[i])]
        if not sites or any(i not in sites and not lines[i].lstrip().startswith("private") for i in uses):
            return None
    elif call and dm_deleted(after, before):
        group, sites, o2, n2 = call.group(1), [line - 1], None, None
    else:
        return None
    g = re.search(rf"private final Field {re.escape(group)} = Field\.group\((s_\w+), (\d+), (\d+)\);", text)
    if not g:
        return None
    storage, go, gn = g.group(1), int(g.group(2)), int(g.group(3))
    if o2 is not None and (n2 is None or o2 < go or o2 + n2 > go + gn):
        return None  # a write moved out of the group: the MOVE does not cover it
    names = _storage_fields(text, storage)
    for i in sites:
        nxt = next((ln for ln in lines[i + 1 :] if ln.strip()), "")
        m = re.fullmatch(rf"\s*Cobol\.move\((.+), {re.escape(group)}, CS\);\s*", nxt)
        if not m or m.group(1).lstrip().startswith(("new BigDecimal", "BigDecimal.")):
            return None
        src = m.group(1)
        if not _not_part_of(storage, src) or not all(_not_part_of(n, src) for n in names):
            return None  # the sender reads the bytes the helper wrote
    return {"result": "solver-unobservable",
            "fact": f"every pack_{group}() is followed at once by a MOVE that writes all {gn} bytes of the group "
                    "from a sender that does not read them"}  # fmt: skip


def dm_deleted(after: str, before: str) -> bool:
    d = _DELETED.match(after)
    return bool(d) and d.group(1).strip() == before


_SPACES = re.compile(r'"( *)"')
_ZERO = re.compile(r'(?:BigDecimal\.ZERO|new BigDecimal\("0"\))')


def _storage_pack_only(text: str, spans: dict[str, list[tuple[int, int]]], storage: str) -> bool:
    """No statement writes `storage` but the pack helpers and initialState's copy of its image: every other line that
    names it or one of its Fields is a pack / unpack call alone, or hands its bytes out (a RETURN / XCTL COMMAREA)."""
    names = _storage_fields(text, storage)
    helpers = {
        (a, b) for n, ss in spans.items() if n.startswith(("pack_", "unpack_")) or n == "initialState" for a, b in ss
    }
    for k, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if s.startswith(("private final", "private static final", "//", "*", "/*")) or any(
            a <= k <= b for a, b in helpers
        ):
            continue
        if _not_part_of(storage, s) and all(_not_part_of(n, s) for n in names):
            continue
        if re.fullmatch(r"(?:un)?pack_f\d+_\w+\(\);", s):
            continue
        rest = s
        for n in names:
            rest = re.sub(rf"\bout_\w+\({n}\.storage\(\), {n}\.offset\(\)\)", "", rest)
            rest = re.sub(rf"\bCobol\.commarea\({n}, \d+\)\.bytes", "", rest)
        if not rest.startswith(("task.returnTransid(", "task.xctl(", "String xr")) or not (
            _not_part_of(storage, rest) and all(_not_part_of(n, rest) for n in names)
        ):
            return False
    return True


def _constant_value(text: str, spans: dict[str, list[tuple[int, int]]], field: str) -> str | None:
    """'spaces' or 'zero' when every assignment of a typed field outside its unpack helpers (initialState's included)
    gives it that one value, else None."""
    unpack = {(a, b) for n, ss in spans.items() if n.startswith("unpack_") for a, b in ss}
    kinds = set()
    for k, ln in enumerate(text.splitlines(), 1):
        m = re.fullmatch(rf"\s*{re.escape(field)} = (.+);\s*", ln)
        if m and any(a <= k <= b for a, b in unpack):
            continue
        if not m:
            if re.search(rf"(?<![\w.]){re.escape(field)} *(?:\+\+|--|[-+*/]?=(?!=))", ln):
                return None
            continue
        v = m.group(1).strip()
        kinds.add("spaces" if _SPACES.fullmatch(v) else "zero" if _ZERO.fullmatch(v) else "other")
    return kinds.pop() if len(kinds) == 1 and kinds != {"other"} else None


def pack_constant_field(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A pack helper's write of a typed field that never holds anything but its starting value -- spaces, or a zoned
    zero with no sign -- into storage nothing writes but the pack helpers (#12394: CDEMO-TO-TRANID in a program that
    builds a fresh COMMAREA). Those bytes always hold that value's one repeated byte, so a write of it deleted,
    shortened or moved writes nothing new there; the bytes it reaches past the field are written again by the same
    helper's later statements, or belong to another such field and already hold the same byte."""
    line = int(mutant["line"])
    owner = enclosing(spans, line) or ""
    if not owner.startswith("pack_"):
        return None
    before, after = (mutant.get("before") or "").strip(), (mutant.get("after") or "").strip()
    mb = _GLUE_ANY.match(before)
    if not mb:
        return None
    op, kind, storage, o, n, rest, field, flag = mb.groups()
    o, n = int(o), int(n)
    if kind not in ("alphanumeric", "zoned") or (kind == "zoned" and "true" in rest + flag):
        return None
    img = _image(text, storage)
    if img is None or o + n > len(img) or len(set(img[o : o + n])) != 1:
        return None
    byte = img[o]
    want = "spaces" if kind == "alphanumeric" else "zero"
    if byte not in ((0x40, 0x20) if want == "spaces" else (0xF0, 0x30)):
        return None
    if _constant_value(text, spans, field) != want or not _storage_pack_only(text, spans, storage):
        return None
    if dm_deleted(after, before):
        reach: set[int] = set()
    else:
        ma = _GLUE_ANY.match(after)
        if not ma or (ma.group(1), ma.group(2), ma.group(3), ma.group(6), ma.group(7), ma.group(8)) != (
            op, kind, storage, rest, field, flag
        ):  # fmt: skip
            return None
        o2, n2 = int(ma.group(4)), int(ma.group(5))
        if o2 + n2 > len(img):
            return None  # past the storage's end the write fails: that is seen
        reach = set(range(o2, o2 + n2)) - set(range(o, o + n))
    if reach:
        span = _span(spans, line)
        if span is None:
            return None
        for ln in text.splitlines()[line : span[1]]:  # the helper's later writes restore what they cover
            w = _GLUE_WRITE.match(ln)
            if w and w.group(2) == storage and (size := _field_bytes(w.group(1), int(w.group(4)))):
                reach -= set(range(int(w.group(3)), int(w.group(3)) + size))
        for other in text.splitlines()[span[0] - 1 : span[1]]:  # or already hold the same byte, for good
            w = _GLUE_ANY.match(other)
            if not reach or not w or w.group(3) != storage or w.group(7) == field:
                continue
            a, size = int(w.group(4)), _field_bytes(w.group(2), int(w.group(5)))
            if size and w.group(2) == kind and set(img[a : a + size]) == {byte} and _constant_value(
                text, spans, w.group(7)
            ) == want:  # fmt: skip
                reach -= set(range(a, a + size))
        if reach:
            return None
    return {"result": "solver-unobservable",
            "fact": f"{field} only ever holds {want} and nothing but the pack helpers writes {storage}: its bytes "
                    f"{o}-{o + n - 1} always hold that, so the changed write leaves every byte as it was"}  # fmt: skip


def _pic_width(text: str, field: str) -> int | None:
    """The width of a typed alphanumeric item from its declaration comment (`// NAME PIC X(08)`)."""
    m = re.search(rf"private String {re.escape(field)};\s*//\s*\S+ PIC ([XA](?:\((\d+)\))?[XA]*)\s*$", text, re.M)
    if not m:
        return None
    pic = m.group(1)
    return int(m.group(2)) + len(pic) - len(f"X({m.group(2)})") if m.group(2) else len(pic)


def _fixed_width(
    text: str, spans: dict[str, list[tuple[int, int]]], field: str, seen: set[str] | None = None
) -> int | None:
    """Its PIC width when every assignment of a typed alphanumeric field (initialState's and the unpack helpers'
    included) gives a String of exactly that width (`Cobol.text` of an item of the width, `Cobol.fit` / `moveText` to
    it, `moveTextInto` the field itself, a literal of the width, or another such field of the width), else None."""
    width = _pic_width(text, field)
    if width is None:
        return None
    seen = (seen or set()) | {field}
    for ln in text.splitlines():
        m = re.fullmatch(rf"\s*{re.escape(field)} = (.+);\s*", ln)
        if not m:
            if re.search(rf"(?<![\w.]){re.escape(field)} *(?:\+=|=(?!=))", ln):
                return None
            continue
        v = m.group(1).strip()
        t = re.fullmatch(r"Cobol\.text\(Field\.alphanumeric\(s_\w+, \d+, (\d+), false\), CS\)", v)
        c = re.fullmatch(r"Cobol\.text\((f\d+_\w+), CS\)", v)
        if t and int(t.group(1)) == width:
            continue
        if c and (d := re.search(rf"private final Field {c.group(1)} = Field\.alphanumeric\(s_\w+, \d+, (\d+),", text)):
            if int(d.group(1)) == width:
                continue
            return None
        if re.fullmatch(rf"Cobol\.fit\(.+, {width}\)", v) or re.fullmatch(rf"Cobol\.moveText\(.+, {width}, CS\)", v):
            continue
        if v.startswith(f"Cobol.moveTextInto({field}, "):
            continue
        lit = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', v)
        if lit and len(lit.group(1)) == width and "\\" not in lit.group(1):
            continue
        if re.fullmatch(r"f\d+_\w+", v) and (v in seen or _fixed_width(text, spans, v, seen) == width):
            continue
        return None
    return width


def put_text_longer(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`Cobol.putText(item, s, CS)` copies `s`'s bytes and pads nothing (`min(s.length, item.len)`): a typed field's
    write made longer at the same offset writes the very same bytes when the field always holds exactly its width
    (#12394: CDEMO-CUST-LNAME into the untyped CDEMO-ACCT-ID after it, survived a full-COMMAREA scenario)."""
    mb, ma = _GLUE_PUT_TEXT.match(mutant.get("before") or ""), _GLUE_PUT_TEXT.match(mutant.get("after") or "")
    if not mb or not ma or (mb.group(1), mb.group(2), mb.group(4)) != (ma.group(1), ma.group(2), ma.group(4)):
        return None
    storage, o, n, n2, field = mb.group(1), int(mb.group(2)), int(mb.group(3)), int(ma.group(3)), mb.group(4)
    img = _image(text, storage)
    if n2 <= n or img is None or o + n2 > len(img) or _fixed_width(text, spans, field) != n:
        return None
    return {"result": "solver-unobservable",
            "fact": f"{field} always holds exactly {n} characters and putText pads nothing: the {n2}-byte write "
                    f"copies the same {n} bytes"}  # fmt: skip


def _field_ranges(text: str, storage: str) -> dict[str, tuple[int, int]]:
    out = {}
    for m in re.finditer(rf"private final Field (f\d+_\w+) = Field\.(\w+)\({re.escape(storage)}, (\d+), (\d+)", text):
        size = _field_bytes(m.group(2), int(m.group(4)))
        if size is not None:
            out[m.group(1)] = (int(m.group(3)), int(m.group(3)) + size)
    return out


def _in_sync(text: str, spans: dict[str, list[tuple[int, int]]], group: str, storage: str, lo: int, hi: int) -> bool:
    """Bytes lo-hi of `storage` change only by the pack helpers, and by statements (a MOVE into `group`) that `pack_` /
    `unpack_<group>()` wrap at once; every other line names only items clear of those bytes, or hands the group's
    bytes out (a RETURN / XCTL COMMAREA)."""
    ranges = _field_ranges(text, storage)
    near = {n for n, (a, b) in ranges.items() if a < hi and b > lo}
    if any(n != group for n in near):
        return False  # another item over the same bytes (a REDEFINES, a subgroup): left to a run
    helpers = {
        (a, b) for n, ss in spans.items() if n.startswith(("pack_", "unpack_")) or n == "initialState" for a, b in ss
    }
    lines = text.splitlines()
    for k, ln in enumerate(lines, 1):
        s = ln.strip()
        if s.startswith(("private final", "private static final", "//", "*", "/*")) or any(
            a <= k <= b for a, b in helpers
        ):
            continue
        if not _not_part_of(storage, s):
            return False
        if _not_part_of(group, s):
            continue
        if re.fullmatch(r"(?:un)?pack_f\d+_\w+\(\);", s):
            continue
        rest = re.sub(rf"\bout_\w+\({group}\.storage\(\), {group}\.offset\(\)\)", "", s)
        rest = re.sub(rf"\bCobol\.commarea\({group}, \d+\)\.bytes", "", rest)
        if rest.startswith(("task.returnTransid(", "task.xctl(", "String xr")) and _not_part_of(group, rest):
            continue
        prev = next((x.strip() for x in reversed(lines[: k - 1]) if x.strip()), "")
        nxt = next((x.strip() for x in lines[k:] if x.strip()), "")
        if (
            re.fullmatch(rf"Cobol\.move\(.+, {group}, CS\);", s)
            and prev == f"pack_{group}();"
            and nxt == f"unpack_{group}();"
            and _not_part_of(group, s[len("Cobol.move(") : -len(f", {group}, CS);")])
        ):
            continue
        return False
    return True


def _initial_matches_image(text: str, field: str, kind: str, img: bytes, o: int, n: int) -> bool:
    m = re.search(rf"^\s*{re.escape(field)} = (.+);\s*$", text[text.find("void initialState()") :], re.M)
    if not m or o + n > len(img):
        return False
    v, region = m.group(1).strip(), img[o : o + n]
    if kind == "alphanumeric":
        lit = re.fullmatch(r'"([^"\\]*)"', v)
        if not lit or len(lit.group(1)) != n:
            return False
        enc = "cp037" if 0x40 in region and 0x20 not in region else "latin-1"
        try:
            return lit.group(1).encode(enc) == region
        except UnicodeEncodeError:
            return False
    return bool(_ZERO.fullmatch(v)) and len(set(region)) == 1 and region[0] in (0xF0, 0x30)


def pack_synced_delete(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A pack helper's write of a typed field deleted, when the field is never set but from its own bytes (its unpack
    helpers) and starts as the image holds it, and its bytes change only by the pack helpers and by MOVEs into the
    group that pack / unpack wrap at once (#12394: a COMMAREA field the program carries through, MOVE DFHCOMMAREA TO
    CARDDEMO-COMMAREA). The field and its bytes then agree at every pack: the write copies what is there already."""
    line = int(mutant["line"])
    owner = enclosing(spans, line) or ""
    before, after = (mutant.get("before") or "").strip(), (mutant.get("after") or "").strip()
    mb = _GLUE_ANY.match(before)
    if not owner.startswith("pack_") or not mb or not dm_deleted(after, before):
        return None
    _op, kind, storage, o, n, rest, field, flag = mb.groups()
    o, n = int(o), _field_bytes(kind, int(n))
    if n is None or kind not in ("alphanumeric", "zoned") or (kind == "zoned" and "true" in rest + flag):
        return None
    group = owner[len("pack_") :]
    unpack = {(a, b) for nm, ss in spans.items() if nm.startswith("unpack_") for a, b in ss}
    for k, ln in enumerate(text.splitlines(), 1):
        m = re.fullmatch(rf"\s*{re.escape(field)} = (.+);\s*", ln)
        inside = any(a <= k <= b for a, b in unpack)
        if m and inside:
            own = re.fullmatch(
                rf"Cobol\.(?:text|num)\(Field\.{kind}\({re.escape(storage)}, {o}, {int(mb.group(5))}{re.escape(rest)}\), CS\)",
                m.group(1).strip(),
            )
            if not own:
                return None
            continue
        if m and enclosing(spans, k) != "initialState":
            return None
        if not m and re.search(rf"(?<![\w.]){re.escape(field)} *(?:\+\+|--|[-+*/]?=(?!=))", ln):
            return None
    img = _image(text, storage)
    if img is None or not _initial_matches_image(text, field, kind, img, o, n):
        return None
    if not _in_sync(text, spans, group, storage, o, o + n):
        return None
    return {"result": "solver-unobservable",
            "fact": f"{field} is set only from its own bytes ({storage} {o}-{o + n - 1}), which change only by the "
                    "pack helpers and by MOVEs into the group that pack / unpack wrap: the deleted write copied what "
                    "was there"}  # fmt: skip


def unpack_longer_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """An unpack helper's read of a typed text field made longer at the same offset: the field then holds the same
    first characters and more. When nothing reads the field but the pack helpers' `putText` into an item of its own
    width -- which copies `min(length, width)` bytes, so the same ones -- the extra characters go nowhere (#12394: the
    COMMAREA fields a program only carries through). Any other mention of the field (a compare, a MOVE from it, a
    `moveTextInto` of it) leaves it to a run."""
    line = int(mutant["line"])
    owner = enclosing(spans, line) or ""
    before, after = (mutant.get("before") or "").strip(), (mutant.get("after") or "").strip()
    shape = r"(f\d+_\w+) = Cobol\.text\(Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\), CS\);"
    mb, ma = re.fullmatch(shape, before), re.fullmatch(shape, after)
    if not owner.startswith("unpack_") or not mb or not ma:
        return None
    field, storage, o, n = mb.group(1), mb.group(2), int(mb.group(3)), int(mb.group(4))
    if (ma.group(1), ma.group(2), int(ma.group(3))) != (field, storage, o) or int(ma.group(4)) <= n:
        return None
    img = _image(text, storage)
    if img is None or o + int(ma.group(4)) > len(img):
        return None  # past the storage's end the read fails: that is seen
    put = re.compile(rf"\s*Cobol\.putText\(Field\.alphanumeric\(s_\w+, \d+, {n}, false\), {re.escape(field)}, CS\);\s*")
    for ln in text.splitlines():
        if not re.search(rf"(?<![\w.]){re.escape(field)}\b", ln) or re.match(rf"\s*private String {field};", ln):
            continue
        assign = re.fullmatch(rf"\s*{re.escape(field)} = (.+);\s*", ln)
        if assign and not re.search(rf"(?<![\w.]){re.escape(field)}\b", assign.group(1)):
            continue  # a new value: what the longer read left is gone
        if put.fullmatch(ln):
            continue
        return None
    return {"result": "solver-unobservable",
            "fact": f"{field} is read only by putText into {n}-byte items, which copy its first {n} characters: the "
                    f"longer read's extra characters reach nothing"}  # fmt: skip


def pack_spill_unread(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A pack helper's Field made longer or moved right, when the bytes it newly reaches belong to nothing the program
    reads (no Field covers them): a longer write target or STRING / MOVE receiver changes only those bytes; a pack moved
    right is the receiver of a STRING (first part a literal at least that long) right after the item is set to spaces,
    so the STRING overwrites the bytes the move left and the rest stay spaces."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    owner = enclosing(spans, int(mutant["line"])) or ""
    if not owner.startswith("pack_"):
        return None
    name = owner[len("pack_") :]
    put = (
        r"^\s*Cobol\.putText\(Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\), " + re.escape(name) + r", CS\);\s*$"
    )
    ret = r"^\s*return Field\.alphanumeric\((s_\w+), (\d+), (\d+), false\);\s*$"
    lines = text.splitlines()
    for kind, shape in (("put", put), ("return", ret)):
        mb, ma = re.match(shape, before), re.match(shape, after)
        if not mb or not ma or mb.group(1) != ma.group(1):
            continue
        storage, o, n, o2, n2 = mb.group(1), int(mb.group(2)), int(mb.group(3)), int(ma.group(2)), int(ma.group(3))
        uses = [ln for i, ln in enumerate(lines, 1) if re.search(rf"\bpack_{re.escape(name)}\(\)", ln) and not ln.lstrip().startswith("private")]  # fmt: skip
        if o2 == o and n2 > n:
            if kind == "return" and not all(
                re.match(rf"^\s*Cobol\.string\(pack_{re.escape(name)}\(\), ", ln)
                and ln.rstrip().endswith(");")
                or re.match(rf"^\s*Cobol\.move\([^;]*, pack_{re.escape(name)}\(\), CS\);\s*$", ln)
                for ln in uses
            ):
                return None
            lo, hi = o + n, o + n2
        elif o2 > o and n2 == n and kind == "put":
            k = o2 - o
            string_into = re.compile(_STRING_INTO.format(name=re.escape(name)))
            depth = _depth_starts(text)
            for i, ln in enumerate(lines, 1):
                if not re.search(rf"\bpack_{re.escape(name)}\(\)", ln) or ln.lstrip().startswith("private"):
                    continue
                hit = string_into.match(ln)
                if not hit or _first_part(hit) < k or not _cleared_just_before(lines, depth, i, name):
                    return None
            lo, hi = o + n, o + n + k
        else:
            return None
        if not uses or not _bytes_unread(text, storage, lo, hi, _helper_lines(spans, name)):
            return None
        return {"result": "solver-unobservable",
                "fact": f"bytes {lo}-{hi - 1} of {storage} that the changed pack of {name} reaches are in no item "
                        "the program reads"}  # fmt: skip
    return None


def _cleared_just_before(lines: list[str], depth: list[int], at: int, name: str) -> bool:
    """The last statement before line `at` that names the item, at its depth, is `item = "<spaces>";`."""
    for s in range(at - 1, 0, -1):
        ln = lines[s - 1]
        if _quiet(ln):
            continue
        if depth[s - 1] != depth[at - 1] or not _plain_statement(ln):
            return False
        store = _CACHED_STORE.match(ln)
        if store and store.group(1) == name:
            return re.fullmatch(r'" +"', store.group(2)) is not None
        if _uses(name, ln):
            return False
    return False


def _call_args(line: str, callee: str) -> list[str] | None:
    """The top-level arguments of the first `callee(...)` call on the line, or None."""
    at = line.find(callee + "(")
    if at < 0:
        return None
    args, depth, cur = [], 0, ""
    for ch in line[at + len(callee) + 1 :]:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                args.append(cur.strip())
                return args
            depth -= 1
        elif ch == "," and depth == 0:
            args.append(cur.strip())
            cur = ""
            continue
        cur += ch
    return None


# ---- runtime-identical (2026-12-18, #11193): a change the cobolrt runtime provably ignores ----------------------------
_BIN_FIELD = re.compile(r"Field\.binary\((\w+), (\d+), (\d+), (\d+), (true|false), (true|false)\)")


def _binary_length(digits: int) -> int:
    """cobolrt Field.binaryLength: the bytes a BINARY item of `digits` digits takes."""
    return 2 if digits <= 4 else 4 if digits <= 9 else 8


def put_binary_layout(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`Cobol.putBinary(Field.binary(...), v)` with only the field's scale, or its digits within the same byte length,
    changed: putBinary writes the raw long into the field's bytes and reads nothing of the field but its storage,
    offset, length and byte order (Cobol.java), so the bytes written are the same."""
    before, after = (mutant.get("before") or "").strip(), (mutant.get("after") or "").strip()
    if not before.startswith("Cobol.putBinary(Field.binary(") or not after.startswith("Cobol.putBinary(Field.binary("):
        return None
    b, a = _BIN_FIELD.search(before), _BIN_FIELD.search(after)
    if not b or not a or before[: b.start()] != after[: a.start()] or before[b.end() :] != after[a.end() :]:
        return None
    (bs, bo, bd, _, bsg, bn), (as_, ao, ad, _, asg, an) = b.groups(), a.groups()
    if (bs, bo, bsg, bn) != (as_, ao, asg, an) or _binary_length(int(bd)) != _binary_length(int(ad)):
        return None
    return {
        "result": "runtime-identical",
        "fact": (
            f"putBinary writes the raw long into {bs}'s {_binary_length(int(bd))} bytes at offset {bo}: the field's scale "
            f"and its digits ({bd} -> {ad}, the same byte length) are never read by it"
        ),
    }


_AT_ONE = re.compile(r"\.at\(1, (\d+)\)")


def subscript_one_stride(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """`.at(1, N)` with only the stride N changed: Field.at(index, stride) is offset + (index - 1) * stride, so
    element 1 is at the same offset whatever the stride, with the same length."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    b, a = list(_AT_ONE.finditer(before)), list(_AT_ONE.finditer(after))
    if len(b) != len(a) or not b:
        return None
    changed = [(x, y) for x, y in zip(b, a, strict=True) if x.group(1) != y.group(1)]
    if len(changed) != 1 or _AT_ONE.sub(".at(1, N)", before) != _AT_ONE.sub(".at(1, N)", after):
        return None
    x, y = changed[0]
    return {
        "result": "runtime-identical",
        "fact": (
            f"Field.at(1, stride) is element 1 at offset + 0 * stride: the stride {x.group(1)} -> {y.group(1)} moves nothing"
        ),
    }


def output_only_arg(
    text: str, spans: dict[str, list[tuple[int, int]]], mutant: dict[str, Any]
) -> dict[str, str] | None:
    """A cached item used only as an argument a callable only writes (CEEDAYS's Lilian date, IBM LE): its stores, its
    read-back and the read-back's call are dropped or changed with nothing reading the item or its bytes after."""
    before, after = mutant.get("before") or "", mutant.get("after") or ""
    lines = text.splitlines()
    owner = enclosing(spans, int(mutant["line"])) or ""
    store = _CACHED_STORE.match(before)
    call = re.match(r"^\s*unpack_(f\d+_\w+)\(\);\s*$", before)
    if store and not _uses(store.group(1), store.group(2)) and re.fullmatch(r"-?\d+L?|\"[^\"]*\"", store.group(2)):
        name = store.group(1)
    elif call and _comment_or(None, after):
        name = call.group(1)
    elif owner.startswith("unpack_") and _CACHED_STORE.match(before) and after.strip().startswith("/*"):
        name = owner[len("unpack_") :]
    else:
        return None
    if not _cached_decl(lines, name) or not spans.get(f"pack_{name}"):
        return None
    helpers = _helper_lines(spans, name)
    storage = None
    for i in helpers:
        f = _ITEM_FIELD.search(lines[i - 1])
        if f:
            storage = storage or f.group(2)
            if f.group(2) != storage:
                return None
    if storage is None:
        return None
    for i, ln in enumerate(lines, 1):
        if i in helpers or (not _uses(name, ln) and not _word(storage, ln)) or _cached_decl([ln], name):
            continue
        if _word(storage, ln):
            if _storage_setup(ln, storage):
                continue
            return None  # the bytes are used outside the helpers
        st = _CACHED_STORE.match(ln)
        if st and st.group(1) == name and re.fullmatch(r"-?\d+L?|\"[^\"]*\"", st.group(2)):
            continue
        if re.fullmatch(rf"\s*unpack_{re.escape(name)}\(\);\s*", ln):
            continue
        ok = False
        for callee, outs in _OUTPUT_ONLY.items():
            args = _call_args(ln, callee)
            if (
                args
                and [k for k, a in enumerate(args) if _uses(name, a)]
                and all(k in outs and a == f"pack_{name}()" for k, a in enumerate(args) if _uses(name, a))
            ):
                ok = True
        if not ok:
            return None
    return {"result": "solver-unobservable",
            "fact": f"{name} is only an output argument of {', '.join(_OUTPUT_ONLY)} and nothing reads it or its bytes after"}  # fmt: skip


def suspicion(entry: dict[str, Any], shared: int) -> tuple[int, list[str]]:
    """(score, why) for a stated verdict: how much it deserves an attack first. `shared`: entries with this reason."""
    score, why = 0, []
    reason = str(entry.get("reason") or "")
    if entry.get("verdict") not in dm.ACCOUNTED:
        return 0, []
    for problem in dm.reason_problems(entry["verdict"], reason):
        score, why = score + 3, [*why, problem]
    if dm.VAGUE_REASON.search(reason):
        score, why = score + 2, [*why, "the reason could be said of any line"]
    if entry.get("op") == "DEL" and re.search(r"eibresp|respond|\bresp", str(entry.get("before")), re.I):
        score, why = score + 2, [*why, "deletes a response store: a later IF may read the stale value"]
    if re.search(r"linkArea|caBack|\braw\b", str(entry.get("before"))):
        score, why = score + 2, [*why, "touches the COMMAREA bytes: another program can enter here"]
    if shared >= 20:
        score, why = score + 1, [*why, f"one reason shared by {shared} survivors"]
    if not entry.get("tried"):
        score, why = score + 1, [*why, "no attack on record"]
    return score, why


def ranked(survivors: dict[str, list[dict[str, Any]]], cases: list[str] | None = None) -> list[dict[str, Any]]:
    out = []
    for case, entries in sorted(survivors.items()):
        if cases and case not in cases:
            continue
        counts = collections.Counter(str(e.get("reason"))[:60] for e in entries)
        for e in entries:
            score, why = suspicion(e, counts[str(e.get("reason"))[:60]])
            if score:
                out.append({"case": case, "id": e["id"], "score": score, "verdict": e["verdict"], "why": why})
    return sorted(out, key=lambda r: (-r["score"], r["case"], r["id"]))


# ---- the attack ---------------------------------------------------------------------------------------------------
_NO_BUILD = re.compile(r"maven-compiler-plugin|COMPILATION ERROR|release version \d+ not supported|BUILD FAILURE")


def _fault_never_fired(report: dict[str, Any]) -> bool:
    """True when a run that injected a fault (its `fired` log exists) never fired it on either side: the input does
    not reach the fault, so the proof tested nothing (a CICS scenario's `outputs`, a batch fault run's `faults`). A
    fault that fired on one side only is a real difference and stays a finding; a run with no `fired` log planned none."""
    runs = [*(report.get("outputs") or {}).values(), *(report.get("faults") or [])]
    for run in runs:
        fired = run.get("fired") if isinstance(run, dict) else None
        if isinstance(fired, dict) and not fired.get("cobol") and not fired.get("java"):
            return True
    return False


def judge(base: dict[str, Any], mutant: dict[str, Any]) -> str:
    """The attack's result from the proof of the port and the proof of the mutant on the same inputs."""
    report = base.get("report") or {}
    if base["verdict"] in ("error", "timeout") or report.get("refused"):
        return "refused"
    if base["verdict"] != "proven" and _fault_never_fired(report):
        return "refused"  # an injected fault the input never reaches: no information, not a port difference
    if report.get("java_failed") and _NO_BUILD.search(str(report.get("feedback") or "")):
        return "refused"  # the committed port did not compile here (a JDK, a Maven): the box, not the input
    if base["verdict"] != "proven":
        return "port-differs"
    return {"proven": "survived", "refuted": "killed", "timeout": "killed"}.get(mutant["verdict"], "refused")


def attack_flags(kind: str, case_file: Path, faults: str) -> tuple[str, ...]:
    """The `equivalence.py run` flags of an attack's proofs. A CICS case is proven through its deployed entry points too
    (the baseline's facade side, #4449): `--no-facades` would let a mutant in facade-only code (`handleLink`,
    `lastLinkBytes`, which `live_methods` counts as live) survive an attack falsely (#8599). Other kinds have no facade."""
    flags = ("--case-file", str(case_file), "--faults", faults, "--one-jvm")
    return flags if kind == "cics" else ("--case-file", str(case_file), "--no-facades", *flags[2:])


def attack_case(case: dict[str, Any], proposals: list[dict[str, Any]], ca_names: set[str] | None,
                corpus: Path | None = None, work: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """The case with only `proposals` as its inputs. Their extra keys pass through: the harness knows more scenario
    fields than the model's format (a WEB body, a clock); `targets` is the model's note and goes. A CICS scenario's
    `records` (strengthen's format: new records in the files every scenario reads) are built into the trial's
    files under `work`; they used to pass through to a harness that ignores the key, so the attack ran without them
    and said nothing (2026-12-18, a short user id for COUSR03C)."""
    import strengthen as st

    taken = {e["name"] for e in st.entries(case)}
    kept = []
    for p in proposals:
        bad = st.validate(case, p, taken, ca_names)
        if bad:
            raise SystemExit(f"{p.get('name')}: {bad}")
        taken.add(p["name"])
        kept.append({k: v for k, v in p.items() if k not in ("targets", "records")})
    out = json.loads(json.dumps(case))
    out[st.KINDS[case["kind"]]] = kept
    wanted = [p for p in proposals if p.get("records")]
    if not wanted:
        return out
    if case["kind"] != "cics" or corpus is None or work is None:
        raise SystemExit(f"{wanted[0].get('name')}: `records` belong to a CICS scenario here")
    inputs = st.cics_inputs(case, corpus)
    added: dict[str, list[bytes]] = {}
    for p in wanted:
        recs, bad = st.proposal_records(case, inputs, p)
        if bad:
            raise SystemExit(f"{p.get('name')}: {bad}")
        for dd, rs in recs.items():
            added.setdefault(dd, []).extend(rs)
    return st.cics_with_records(out, inputs, added, work)


BATCH_FORMAT = (
    'A batch case is one job step, and each input changes it. Every input has a "name" (kebab-case), a "why" (one '
    'sentence) and optional "targets" (mutant ids), plus exactly one of:\n'
    '- a new record: "dataset": DD, "based_on": the number of an existing record of that dataset to copy, "set": '
    '{FIELD: value} (DISPLAY fields only; a keyed dataset needs a key no record has), and optionally "raw": '
    "{FIELD: text} for the field's bytes as the file holds them (non-digit data in a numeric DISPLAY item: undefined "
    "by IBM). Every new record goes into the same run.\n"
    '- generated data: "generate": {DD: {"fields": {FIELD: {"values": [...]}}, "records": N}} for a dataset whose '
    'input is `@generate`: the named fields\' generator specs are replaced, "records" is optional.\n'
    '- "sysin": the SYSIN text, or "parm": the PARM text, replacing the case\'s (one of each per try).\n'
    '- a fault run: "fault": {"plan": [{"dd": DD, "op": "OPEN" | "READ" | "WRITE" | ..., "nth": 1, "status": '
    '"NN"}]}, the same shape as the case\'s `faults`: run as its own run beside the main one. The fault run may also '
    'state its own "sysin" (text) and "ims_seed" ({DBD: {"insert": [{"after": N, "segment": S, "like": M, '
    '"fields": {FIELD: value}}]}}; an insert may add "times": N, "count_up": FIELD for N segments in a row); '
    '"plan" may be [] when it states either.'
)
_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
_BATCH_KINDS = ("dataset", "generate", "sysin", "parm", "fault")


def _fault_run(name: str, p: dict[str, Any]) -> dict[str, Any]:
    """The case `faults` entry of a `fault` input: a plan, and the run's own SYSIN / IMS records (#6967)."""
    fault = p["fault"]
    shape = (
        f'{name}: `fault` is {{"plan": [{{"dd": DD, "op": ..., "nth": 1, ...}}]}}, and may state "sysin" (text) or '
        '"ims_seed" (an object), with "plan": [] when it does'
    )
    if not isinstance(fault, dict) or set(fault) - {"plan", "sysin", "ims_seed"}:
        raise SystemExit(shape)
    plan, sysin, seed = fault.get("plan", []), fault.get("sysin"), fault.get("ims_seed")
    if (
        not isinstance(plan, list)
        or not all(isinstance(x, dict) and x.get("dd") for x in plan)
        or not (sysin is None or isinstance(sysin, str))
        or not (seed is None or (isinstance(seed, dict) and seed))
        or not (plan or sysin is not None or seed)
    ):
        raise SystemExit(shape)
    out = {"name": name, "plan": plan, "why": str(p.get("why") or "survivor_attack.py try")}
    out.update({k: v for k, v in (("sysin", sysin), ("ims_seed", seed)) if v is not None})
    return out


def batch_trial(case: dict[str, Any], corpus: Path, proposals: list[dict[str, Any]], work: Path) -> dict[str, Any]:
    """The batch case `case` changed by `proposals` (BATCH_FORMAT): records appended, generator specs, SYSIN, PARM,
    and only the proposed fault runs. SystemExit names the first malformed input."""
    import strengthen as st

    if not isinstance(proposals, list) or not proposals:
        raise SystemExit("INPUTS.json: a JSON array of at least one input")
    out = json.loads(json.dumps(case))
    taken: set[str] = set()
    added: dict[str, list[bytes]] = {}
    faults: list[dict[str, Any]] = []
    inputs: dict[str, Any] | None = None
    for p in proposals:
        name = p.get("name") if isinstance(p, dict) else None
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise SystemExit(f"{name!r}: every input needs a kebab-case `name`")
        if name in taken:
            raise SystemExit(f"{name}: named twice")
        taken.add(name)
        kinds = [k for k in _BATCH_KINDS if k in p]
        if len(kinds) != 1:
            raise SystemExit(f"{name}: give exactly one of {', '.join(_BATCH_KINDS)} (has {kinds or 'none'})")
        kind = kinds[0]
        if kind == "dataset":
            inputs = st.batch_inputs(case, corpus) if inputs is None else inputs
            rec, bad = st.build_record(case, inputs, p)
            if bad or rec is None:
                raise SystemExit(f"{name}: {bad}")
            for k in inputs[p["dataset"]]["spec"].get("keys") or []:
                key = rec[k["offset"] : k["offset"] + k["length"]]
                if any(r[k["offset"] : k["offset"] + k["length"]] == key for r in added.get(p["dataset"], [])):
                    raise SystemExit(f"{name}: another new record of {p['dataset']} has the same key")
            added.setdefault(p["dataset"], []).append(rec)
        elif kind == "generate":
            if not isinstance(p["generate"], dict) or not p["generate"]:
                raise SystemExit(f'{name}: `generate` is {{DD: {{"fields": {{...}}}}}}')
            for dd, over in p["generate"].items():
                spec = out["datasets"].get(dd) or {}
                if spec.get("input") != "@generate":
                    raise SystemExit(f"{name}: {dd} is not a `@generate` dataset of the case")
                if not isinstance(over, dict) or set(over) - {"fields", "records"}:
                    raise SystemExit(f"{name}: {dd}: only `fields` and `records` can change")
                gen = spec["generate"]
                gen.setdefault("fields", {}).update(over.get("fields") or {})
                if "records" in over:
                    if not isinstance(over["records"], int) or over["records"] < 1:
                        raise SystemExit(f"{name}: {dd}: `records` is a count of at least 1")
                    gen["records"] = over["records"]
        elif kind in ("sysin", "parm"):
            if f"_{kind}" in taken:
                raise SystemExit(f"{name}: one `{kind}` per try: a step reads one")
            taken.add(f"_{kind}")
            if not isinstance(p[kind], str):
                raise SystemExit(f"{name}: `{kind}` is a string")
            out[kind] = p[kind]
        else:
            faults.append(_fault_run(name, p))
    if added:
        out = st.with_records(out, corpus, added, work)
    out["faults"] = faults
    return out


def batch_context(case: dict[str, Any]) -> str:
    """What a batch input can change: the datasets with a layout and their first records, the generated datasets'
    fields, SYSIN / PARM, and one committed fault plan as the shape to copy."""
    import equivalence_cics as ec
    import equivalence_common as common
    import mainframe_corpus as mc
    import strengthen as st

    out = []
    try:
        (entry,) = mc.select([case["corpus"]])
        corpus = mc.require_clone(entry)
        enc = common.data_encoding(case)
        for dd, inp in st.batch_inputs(case, corpus).items():
            layout = ", ".join(f"{f['name']} {f.get('pic') or 'X'}@{f['offset']}" for f in inp["fields"])
            out += [f"### {dd} ({len(inp['records'])} records; keyed: {bool(inp['spec'].get('keys'))})",
                    f"Fields: {layout}",
                    *[f"{i + 1}. {json.dumps(ec.decode_record(r, inp['fields'], enc))}"
                      for i, r in enumerate(inp["records"][:3])], ""]  # fmt: skip
    except (SystemExit, OSError, ValueError, KeyError) as e:  # no corpus clone here: the packet still helps
        out.append(f"(the input datasets could not be read: {e})"[:300])
    for dd, spec in (case.get("datasets") or {}).items():
        if spec.get("input") == "@generate":
            fields = (spec.get("generate") or {}).get("fields") or {}
            out.append(f"### {dd} (`@generate`, {spec['generate'].get('records')} records): fields with a spec: "
                       f"{sorted(fields) or 'none'}")  # fmt: skip
    out.append(f"SYSIN: {case.get('sysin')!r}; PARM: {case.get('parm')!r}")
    if case.get("faults"):
        out.append(f"A committed fault plan, to copy the shape: {json.dumps(case['faults'][0]['plan'])}")
    return "\n".join(out)


def load_attempts(work: Path) -> dict[str, list[dict[str, Any]]]:
    f = work / "attempts.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def add_attempts(work: Path, new: dict[str, dict[str, Any]]) -> None:
    all_ = load_attempts(work)
    for mid, attempt in new.items():
        all_.setdefault(mid, []).append(attempt)
    (work / "attempts.json").write_text(json.dumps(all_, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def det_port(case: str, work: Path) -> Path:
    """The case's det port under `work`, translated once."""
    port = work / "det" / case / "port"
    if not port.is_dir():
        work.mkdir(parents=True, exist_ok=True)
        dm.translate([case], work)
    if not port.is_dir():
        raise SystemExit(f"{case}: no det port (see {work / 'det' / 'summary.json'})")
    return port


def port_text(port: Path, file: str = dm.FILES) -> str:
    return "\n".join(f.read_text(encoding="utf-8") for f in sorted(port.glob(file)))


def find_mutants(case: str, port: Path, ids: list[str]) -> dict[str, Any]:
    """{id: mutation.Mutant}; an id the port no longer has is found by its stated Java line before / after."""
    import mutation as mu

    every = mu.all_mutants(port, set(mu.OPERATORS), dm.FILES)
    by_id = {m.id: m for m in every}
    by_text = {(m.before.strip(), m.after.strip()): m for m in every}
    stated = dm.stated(case)
    out = {}
    for i in ids:
        s = stated.get(i, {})
        m = by_id.get(i) or by_text.get((str(s.get("before")).strip(), str(s.get("after")).strip()))
        if m is None:
            raise SystemExit(f"{case}: {i} is not a mutant of this port (the port moved? `det_mutation.py refresh`)")
        out[i] = m
    return out


def _default_jobs() -> int:
    return job_cores.default_jobs(4)


def attack(
    case_name: str,
    ids: list[str],
    inputs: Path,
    work: Path,
    timeout: float,
    jobs: int | None = None,
    base: str | None = None,
) -> dict[str, dict[str, Any]]:
    import equivalence as eq
    import mainframe_corpus as mc
    import mutation as mu
    import strengthen as st

    if jobs is None:
        jobs = _default_jobs()

    # `base`: a sibling case of the same program (#6166: carddemo-userlist-linked enters COUSR00C by LINK, `linked` being
    # a case-level flag): its case.json carries the entry mode, the inputs go on it, the mutants are the case's own.
    target_case = base or case_name
    case = eq.load_case(target_case)
    if base and base != case_name and case.get("corpus") != eq.load_case(case_name).get("corpus"):
        raise SystemExit(f"{base}: not a sibling of {case_name} (another corpus entry)")
    kind = case.get("kind", "batch")
    if kind != "batch" and kind not in st.KINDS:
        raise SystemExit(f"{case_name}: kind {kind}: `try` handles batch, {', '.join(sorted(st.KINDS))}")
    (corpus_entry,) = mc.select([case["corpus"]])
    corpus = mc.require_clone(corpus_entry)
    proposals = json.loads(inputs.read_text(encoding="utf-8"))
    stamp = time.strftime("%Y%m%dT%H%M%S")
    here = work / "attacks" / stamp
    if kind == "batch":
        trial = batch_trial(case, corpus, proposals, here)
        faults = "all" if trial["faults"] else "none"  # the trial's faults are the proposed ones only
    else:
        trial, faults = attack_case(case, proposals, st.commarea_names(case, corpus), corpus, here), "none"
    port = det_port(case_name, work)
    mutants = find_mutants(case_name, port, ids)
    here.mkdir(parents=True, exist_ok=True)
    cf = here / "case.json"
    cf.write_text(json.dumps({k: v for k, v in trial.items() if k != "name"}, indent=1) + "\n", encoding="utf-8")
    flags = attack_flags(kind, cf, faults)
    print(f"{case_name}: proving the port on {len(proposals)} new input(s); the trial case: {cf}", flush=True)
    base_res = mu.prove(case_name, port, here / "baseline", 3600, flags)
    names = [p["name"] for p in proposals]
    results: dict[str, dict[str, Any]] = {}
    today = time.strftime("%Y-%m-%d")

    if base_res["verdict"] != "proven":
        verdict = judge(base_res, {"verdict": "error"})
        detail = (base_res.get("why") or str((base_res.get("report") or {}).get("feedback") or ""))[:400]
        for i, m in mutants.items():
            record: dict[str, Any] = {"inputs": names, "date": today, "result": verdict, "detail": detail}
            results[i] = record
            print(f"  {i} {m.op} {m.file}:{m.line}: {record['result']}", flush=True)
        add_attempts(work, results)
        return results

    import concurrent.futures
    import os
    import shutil
    import threading

    classpath = mu.baseline_classpath(here / "baseline", here)
    java_env = mu._java_env()
    javac_bin = mu._javac_session_bin(java_env)
    compile_lock = threading.Lock()
    javac_sessions: list[Any] = []
    local_javac = threading.local()

    def compile_one(item: tuple[str, Any]) -> tuple[str, Any, bool, str]:
        i, m = item
        mdir = here / i
        mport = mu.write_mutant(port, m, mdir / "port")
        out_dir = mdir / "classes"
        if javac_bin is not None:
            sess = getattr(local_javac, "sess", None)
            if sess is None:
                sess = mu.JavacSession(javac_bin, java_env)
                local_javac.sess = sess
                with compile_lock:
                    javac_sessions.append(sess)
            compiled = sess.compile(mport, classpath, out_dir, mu.mutant_sources(mport, m.file, classpath))
            if compiled is not None:
                return i, m, compiled[0], compiled[1]
            with compile_lock:
                if sess in javac_sessions:
                    javac_sessions.remove(sess)
            local_javac.sess = None
            sess.close()
        ok, why = mu.compiles(mport, classpath, out_dir, only_file=m.file)
        return i, m, ok, why

    live_items: list[tuple[str, Any]] = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(jobs, max(len(mutants), 1)))) as pool:
            for i, m, ok, why in pool.map(compile_one, mutants.items()):
                if ok:
                    live_items.append((i, m))
                else:
                    record = {"inputs": names, "date": today, "result": "stillborn", "detail": why[:400]}
                    results[i] = record
                    print(f"  {i} {m.op} {m.file}:{m.line}: stillborn", flush=True)
    finally:
        for sess in javac_sessions:
            sess.close()

    direct = mu._DirectContext.build(target_case, cf, here / "baseline", base_res, one_jvm=True, full=False)
    calib: list[float] = []
    kill_counts: collections.Counter[str] = collections.Counter()
    state_lock = threading.Lock()
    work_iter = iter(live_items)

    def fallback_one(i: str, m: Any) -> dict[str, Any]:
        import inspect

        mdir = here / i
        prove_flags = (*flags, "--reuse", str(here / "baseline"), "--first-difference", "--one-jvm")
        if "env" in inspect.signature(mu.prove).parameters:
            env = dict(os.environ, **{mu.PRECOMPILED_OVERLAY_ENV: str(mdir / "classes")})
            res = mu.prove(case_name, mdir / "port", mdir / "proof", timeout, prove_flags, env=env)
        else:
            res = mu.prove(case_name, mdir / "port", mdir / "proof", timeout, prove_flags)
        return {"inputs": names, "date": today, "result": judge(base_res, res), "killed_by": res.get("killed_by", [])}

    def run_worker(worker_id: int) -> None:
        worker = mu._MutantWorker(worker_id, here, direct) if direct is not None else None
        if worker is not None and direct is not None and live_items:
            seconds = mu.calibrate(
                direct, worker, here / f".calibrate-{worker_id}", timeout, record_cov=(worker_id == 0)
            )
            if seconds is None:
                worker.reset()
                shutil.rmtree(worker.classes_dir.parent, ignore_errors=True)
                worker = None
            else:
                with state_lock:
                    calib.append(seconds)
        try:
            while True:
                with state_lock:
                    item = next(work_iter, None)
                    ranks = dict(kill_counts)
                if item is None:
                    break
                i, m = item
                mdir = here / i
                record: dict[str, Any] | None = None
                if worker is not None and direct is not None:
                    with state_lock:
                        m_limit = mu.direct_limit(timeout, calib)
                    res = direct.run_mutant(worker, m, mdir, m_limit, False, ranks)
                    if res is not None and res.get("verdict") in ("survived", "killed", "timeout"):
                        verdict = "survived" if res["verdict"] == "survived" else "killed"
                        record = {
                            "inputs": names,
                            "date": today,
                            "result": verdict,
                            "killed_by": res.get("killed_by", []),
                        }
                    else:
                        shutil.rmtree(mdir / "proof", ignore_errors=True)
                if record is None:
                    record = fallback_one(i, m)
                if record["result"] == "killed":
                    shutil.rmtree(mdir / "proof", ignore_errors=True)
                with state_lock:
                    results[i] = record
                    for kb in record.get("killed_by", []):
                        kill_counts[kb] += 1
                    print(f"  {i} {m.op} {m.file}:{m.line}: {record['result']}", flush=True)
        finally:
            if worker is not None:
                worker.reset()
                shutil.rmtree(worker.classes_dir.parent, ignore_errors=True)

    if live_items:
        n_workers = max(1, min(jobs, len(live_items)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
            futs = [pool.submit(run_worker, wid) for wid in range(n_workers)]
            for fut in concurrent.futures.as_completed(futs):
                fut.result()
    add_attempts(work, results)
    return results


def _stage_java_inputs(trial: dict[str, Any], corpus: Path, inputs_dir: Path) -> None:
    """Write batch dataset `.in` files into `inputs_dir` without invoking Docker/GnuCOBOL."""
    import equivalence as eq  # noqa: PLC0415
    import equivalence_inputs  # noqa: PLC0415

    inputs_dir.mkdir(parents=True, exist_ok=True)
    enc = eq.data_encoding(trial)
    generated = equivalence_inputs.generate_inputs(trial, corpus)
    for dd, spec in trial.get("datasets", {}).items():
        if dd in generated:
            (inputs_dir / f"{dd}.in").write_bytes(generated[dd])
        elif "input" in spec:
            (inputs_dir / f"{dd}.in").write_bytes(
                eq._fixed(eq._input_path(trial, corpus, spec["input"]), spec["reclen"], enc)
            )


def screen(
    case_name: str,
    ids: list[str],
    inputs: Path,
    work: Path,
    jobs: int = 1,
    base: str | None = None,
    promote: bool = False,
    timeout: float = 600,
) -> dict[str, dict[str, Any]]:
    """Java-only divergence screener: run baseline Java vs each mutant Java on `inputs` without Docker/COBOL.
    With `promote=True`, automatically runs full `attack()` on any mutant that diverges from baseline Java."""
    import concurrent.futures  # noqa: PLC0415
    import equivalence as eq  # noqa: PLC0415
    import equivalence_java as ej  # noqa: PLC0415
    import mainframe_corpus as mc  # noqa: PLC0415
    import mutation as mu  # noqa: PLC0415
    import strengthen as st  # noqa: PLC0415

    case = eq.load_case(base or case_name)
    if base and base != case_name and case.get("corpus") != eq.load_case(case_name).get("corpus"):
        raise SystemExit(f"{base}: not a sibling of {case_name} (another corpus entry)")
    kind = case.get("kind", "batch")
    if kind != "batch" and kind not in st.KINDS:
        raise SystemExit(f"{case_name}: kind {kind}: `screen` handles batch, {', '.join(sorted(st.KINDS))}")
    (corpus_entry,) = mc.select([case["corpus"]])
    corpus = mc.require_clone(corpus_entry)
    proposals = json.loads(inputs.read_text(encoding="utf-8"))
    stamp = time.strftime("%Y%m%dT%H%M%S")
    here = work / "screen" / stamp
    if kind == "batch":
        trial = batch_trial(case, corpus, proposals, here)
        faults_list = trial.get("faults", []) if trial.get("faults") else []
    else:
        trial, _ = attack_case(case, proposals, st.commarea_names(case, corpus), corpus, here), "none"
        faults_list = []
    port = det_port(case_name, work)
    mutants = find_mutants(case_name, port, ids)
    here.mkdir(parents=True, exist_ok=True)
    inputs_dir = here / "inputs"
    _stage_java_inputs(trial, corpus, inputs_dir)
    envs = [ej.environment(trial.get("environment", "default"))]
    faults_arg = tuple(
        (
            f["name"],
            eq.fault_plan(f),
            "\n".join(f.get("sql_plan", [])),
            ej.run_parm(f.get("parm", "")) if f.get("parm") is not None else "",
            f.get("sysin", "") if f.get("sysin") is not None else "",
            None,
        )
        for f in faults_list
    )
    entries = tuple(ej.entry_names(trial))
    print(f"{case_name}: screening {len(mutants)} mutant(s) on {len(proposals)} input(s) (Java-only)", flush=True)
    base_runs = ej.run_java_environments(
        trial,
        corpus,
        here / "baseline",
        inputs_dir,
        envs,
        port=True,
        port_dir=port,
        faults=faults_arg,
        entries=entries,
        one_jvm=True,
    )
    classpath = mu.baseline_classpath(here / "baseline", here)
    names = [p["name"] for p in proposals]
    results: dict[str, dict[str, Any]] = {}

    def screen_one(item: tuple[str, Any]) -> tuple[str, Any, dict[str, Any]]:
        i, m = item
        record: dict[str, Any] = {"inputs": names, "date": time.strftime("%Y-%m-%d")}
        mdir = here / i
        ok, why = mu.compiles(mu.write_mutant(port, m, mdir / "port"), classpath, mdir / "classes", only_file=m.file)
        if not ok:
            record.update(result="stillborn", detail=why[:400])
            return i, m, record
        diverged_on: list[str] = []

        def diverges(name: str, outs: dict[str, bytes]) -> bool:
            if outs != base_runs.get(name):
                diverged_on.append(name)
                return True
            return False

        ej.run_java_environments(
            trial,
            corpus,
            mdir / "java",
            inputs_dir,
            envs,
            port=True,
            port_dir=mdir / "port",
            faults=faults_arg,
            stop=diverges,
            entries=entries,
            one_jvm=True,
        )
        if diverged_on:
            record.update(result="diverged", diverged_on=diverged_on)
        else:
            record.update(result="survived-java")
        return i, m, record

    if jobs > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            for i, m, record in pool.map(screen_one, mutants.items()):
                results[i] = record
                print(f"  {i} {m.op} {m.file}:{m.line}: {record['result']}", flush=True)
    else:
        for i, m in mutants.items():
            _, _, record = screen_one((i, m))
            results[i] = record
            print(f"  {i} {m.op} {m.file}:{m.line}: {record['result']}", flush=True)

    diverged_ids = [i for i, r in results.items() if r["result"] == "diverged"]
    if promote and diverged_ids:
        print(f"{case_name}: promoting {len(diverged_ids)} diverged mutant(s) to full COBOL+Java `try`", flush=True)
        promoted = attack(case_name, diverged_ids, inputs, work, timeout, jobs, base)
        for i, rec in promoted.items():
            results[i] = rec
    return results


# ---- the commands ---------------------------------------------------------------------------------------------------
def cmd_next(cases: list[str], limit: int) -> int:
    rows = ranked(dm.load_survivors(), cases or None)
    for r in rows[:limit]:
        print(f"{r['score']:>2} {r['case']} {r['id']} {r['verdict']}: {'; '.join(r['why'])}")
    print(f"{len(rows)} verdicts worth an attack; {min(limit, len(rows))} shown")
    return 0


# ---- what the COBOL settles (tests/tools/branch_solver.py, #4175) ---------------------------------------------------
def solver_paragraphs(case: str, work: Path) -> dict[str, str] | None:
    """Paragraph name -> branch_solver verdict (confirmed: no input enters it; witness: some input does), or None when
    z3 (the `solver` extra) is missing or the program cannot be walked."""
    try:
        import z3  # type: ignore[import-not-found,import-untyped,unused-ignore]  # noqa: F401, PLC0415
    except ImportError:
        return None
    import branch_solver as bs  # noqa: PLC0415

    try:
        res = bs.paragraphs(case, work / "branch-solver")
    except Exception as e:  # noqa: BLE001 -- a program the walk cannot read: no solver facts, never a failure
        print(f"branch_solver: {case}: {type(e).__name__}: {e}"[:300])
        return None
    return {str(r["paragraph"]).upper(): str(r["verdict"]) for r in res["paragraphs"]}


_CLAUSE = re.compile(r"[.;:,]|->|\bso\b|\bwhich\b|\bwhose\b|\bbut\b", re.I)
_NEGATION = re.compile(r"\b(never|not|no|nothing|none|cannot|unreachable)\b", re.I)


def named_paragraphs(reason: str, names: Any) -> list[str]:
    """The program's paragraphs a stated reason says are not reached: named (whole word, four characters or more) in
    a clause before its negation ("POPULATE-TIME-DATE is never PERFORMed"). A paragraph named as context ("the program
    runs P010 -> GET-ME-OUT-OF-HERE", "which no paragraph PERFORMs from P010") is no claim."""
    out: set[str] = set()
    for clause in _CLAUSE.split(reason.upper()):
        neg = _NEGATION.search(clause)
        if not neg:
            continue
        for n in names:  # the paragraph is the clause's subject: named before its negation
            m = re.search(rf"(?<![A-Z0-9-]){re.escape(n)}(?![A-Z0-9-])", clause)
            if len(n) >= 4 and m and m.start() < neg.start():
                out.add(n)
    return sorted(out)


def solver_fact(stated: dict[str, Any], verdicts: dict[str, str]) -> dict[str, str] | None:
    """For an `unreachable` verdict whose reason says paragraphs are not reached: `solver-unreachable` (an attack that
    held, for `det_mutation.py state`) when the solver finds no input that enters any of them; `solver-entered` (advice
    only, never recorded: the reason's prose is read by a pattern) when it finds an input that enters one."""
    if stated.get("verdict") != "unreachable":
        return None
    named = named_paragraphs(str(stated.get("reason") or ""), verdicts)
    if not named:
        return None
    entered = [n for n in named if verdicts[n] == "witness"]
    if entered:
        return {"result": "solver-entered", "fact": f"branch_solver finds an input that enters {', '.join(entered)}"}
    if all(verdicts[n] == "confirmed" for n in named):
        return {
            "result": "solver-unreachable",
            "fact": f"branch_solver: no input of the program enters {', '.join(named)}",
        }
    return None


_FIELD_DECL = re.compile(r"\bf\d+_(\w+)\s*=\s*Field\.\w+\(\s*s_(\w+)")


def field_of(before: str) -> tuple[str, str] | None:
    """(COBOL item, COBOL record) a det-port Field declaration names (`f12_WS_X = Field.alphanumeric(s_REC, ...)`)."""
    m = _FIELD_DECL.search(before)
    return (m.group(1).replace("_", "-"), m.group(2).replace("_", "-")) if m else None


_GLUE_GET = re.compile(r"^\s*(f\d+_\w+) = Cobol\.(?:text|num)\(Field\.\w+\((s_\w+), \d+, \d+[^;]*\), CS\);\s*$")
_GLUE_SET = re.compile(
    r"^\s*Cobol\.(?:putText|store)\(Field\.\w+\((s_\w+), \d+, \d+[^;]*\), (f\d+_\w+)(?:, (?:true|false))?, CS\);\s*$"
)
_GLUE_INIT = re.compile(r"^\s*(f\d+_\w+) = [^;]+;\s*$")


def _cobol(name: str) -> str:
    """`f12_WS_X` / `s_WS_X` -> `WS-X`."""
    return re.sub(r"^(?:f\d+|s)_", "", name).replace("_", "-").upper()


def glue_item(text: str, mutant: dict[str, Any]) -> tuple[str, str, str | None] | None:
    """(item, record, group) a group-typing glue line is about (#10822): a `pack_<group>()` write of a typed field into
    the record's bytes, an `unpack_<group>()` read back, or the typed field's starting value in `initialState()`.
    `group` is the helper's own item (None for a starting value). None for any other line, or a moved one."""
    if not line_holds(text, mutant):
        return None
    before, lines = str(mutant["before"]).strip(), text.splitlines()
    owner = enclosing(methods(text), int(mutant["line"])) or ""
    if owner.startswith("pack_") and (m := _GLUE_SET.match(before)):
        return _cobol(m.group(2)), _cobol(m.group(1)), _cobol(owner[len("pack_") :])
    if owner.startswith("unpack_") and (m := _GLUE_GET.match(before)):
        return _cobol(m.group(1)), _cobol(m.group(2)), _cobol(owner[len("unpack_") :])
    if owner == "initialState" and (m := _GLUE_INIT.match(before)):
        var = m.group(1)
        for ln in lines:  # the record is the storage the field's glue reads or writes
            if (g := _GLUE_GET.match(ln)) and g.group(1) == var:
                return _cobol(var), _cobol(g.group(2)), None
            if (g := _GLUE_SET.match(ln)) and g.group(2) == var:
                return _cobol(var), _cobol(g.group(1)), None
    return None


def glue_unread_fact(text: str, mutant: dict[str, Any], unread: set[tuple[str, str]]) -> dict[str, str] | None:
    """A glue line of an item no reachable statement uses (branch_solver: nor an ancestor of it, nor a record the
    runtime touches): the typed value it sets is read only by its own glue, which runs only for statements naming the
    item or a group above it. A pack line also needs the helper's group unread, so the helper itself never runs."""
    got = glue_item(text, mutant)
    if got is None:
        return None
    item, record, group = got
    if (record, item) not in unread:
        return None
    is_pack = str(mutant.get("before") or "").lstrip().startswith("Cobol.")
    if is_pack and group is not None and group != item and (record, group) not in unread:
        return None
    return {"result": "solver-unread", "fact": f"branch_solver: no reachable statement uses {item} ({record}); this "
            "line is its group-typing glue"}  # fmt: skip


def solver_unread(case: str, work: Path) -> set[tuple[str, str]] | None:
    """(record, item) of the WORKING-STORAGE items no reachable statement uses (branch_solver.py fields), or None."""
    try:
        import z3  # type: ignore[import-not-found,import-untyped,unused-ignore]  # noqa: F401, PLC0415
    except ImportError:
        return None
    import branch_solver as bs  # noqa: PLC0415

    try:
        res = bs.fields_used(case, work / "branch-solver")
    except Exception as e:  # noqa: BLE001 -- a program the walk cannot read: no solver facts, never a failure
        print(f"branch_solver: {case}: {type(e).__name__}: {e}"[:300])
        return None
    return {(str(x["record"]).upper(), str(x["item"]).upper()) for x in res["unread"]}


def solver_observability(case: str, work: Path) -> Any:
    """field_observability.Observability for a case (its `judge(before, after)`), or None without z3 / a walk."""
    try:
        import z3  # type: ignore[import-not-found,import-untyped,unused-ignore]  # noqa: F401, PLC0415
    except ImportError:
        return None
    import branch_solver as bs  # noqa: PLC0415
    import field_observability as fo  # noqa: PLC0415

    try:
        spec = json.loads((dm.CASES / case / "case.json").read_text(encoding="utf-8"))
        return fo.Observability(bs.case_program(case, work / "branch-solver"), spec, bs.corpus_root(spec["corpus"]))
    except Exception as e:  # noqa: BLE001 -- a program the walk cannot read: no facts, never a failure
        print(f"field_observability: {case}: {type(e).__name__}: {e}"[:300])
        return None


def unread_fact(mutant: dict[str, Any], unread: set[tuple[str, str]]) -> dict[str, str] | None:
    """A mutant of the Field declaration of an item no reachable statement uses: nothing any input sees changes."""
    f = field_of(str(mutant.get("before") or ""))
    if f is None:
        return None
    item, record = f
    if (record, item) in unread or (item == record and (record, item) in unread):
        return {"result": "solver-unread", "fact": f"branch_solver: no reachable statement uses {item} ({record})"}
    return None


def moved_lines(file: str, text: str) -> dict[str, int]:
    """{mutant id: the line the port has it on now}. An id names its line among the identical ones, so it tells a
    survivor's line from its twin when their text cannot (#11660)."""
    import mutation as mu

    return {m.id: m.line for m in mu.mutants_of(file, text, set(mu.OPERATORS))}


def settle(
    case: str, work: Path, survived: list[dict[str, Any]] | None = None
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], int, bool]:
    """What the port and the COBOL settle among `survived` (the ledger's survivors by default), with no attempt
    written: ({id: attempt}, stated survivors, stated reasons the solver questions, whether branch_solver was missing
    for one that needed it)."""
    port = det_port(case, work)
    entry = {"survived": survived} if survived is not None else dm.load().get(case) or {}
    kind = json.loads((dm.CASES / case / "case.json").read_text(encoding="utf-8")).get("kind")
    settled: dict[str, dict[str, Any]] = {}
    texts: dict[str, str] = {}
    now: dict[str, dict[str, int]] = {}

    def _text(s: dict[str, Any]) -> str:
        return texts.setdefault(s["file"], (port / s["file"]).read_text(encoding="utf-8"))

    def _twin(s: dict[str, Any]) -> bool:
        """The line a fact was read from is an identical one, not this mutant's."""
        if s["file"] not in now:
            now[s["file"]] = moved_lines(s["file"], _text(s))
        return now[s["file"]].get(s["id"], s.get("line")) != s.get("line")

    for s in entry.get("survived", []):
        fact = port_fact(_text(s), s, kind)
        if fact and not _twin(s):
            settled[s["id"]] = {**fact, "date": time.strftime("%Y-%m-%d")}
    glue = {s["id"] for s in entry.get("survived", []) if s["id"] not in settled and glue_item(_text(s), s)}
    fields = [
        s
        for s in entry.get("survived", [])
        if (s["id"] in glue or field_of(s.get("before") or "")) and line_holds(_text(s), s) and not _twin(s)
    ]
    unread = solver_unread(case, work) if fields else None
    obs = solver_observability(case, work) if fields else None
    for s in fields:
        if s["id"] in settled:
            continue
        if s["id"] in glue:
            fact = glue_unread_fact(_text(s), s, unread) if unread else None
            if fact:
                settled[s["id"]] = {**fact, "date": time.strftime("%Y-%m-%d")}
            continue
        fact = unread_fact(s, unread) if unread else None
        why = obs.judge(s["before"], s["after"]) if obs is not None and not fact else None
        if why:
            fact = {"result": "solver-unobservable", "fact": f"field_observability: {why}"}
        if fact:
            settled[s["id"]] = {**fact, "date": time.strftime("%Y-%m-%d")}
    stated = dm.stated(case)
    pending = [s for s in entry.get("survived", []) if s["id"] not in settled and s["id"] in stated]
    verdicts = solver_paragraphs(case, work) if pending else None
    questioned = 0
    for s in pending if verdicts else []:
        fact = solver_fact(stated[s["id"]], verdicts or {})
        if fact and fact["result"] == "solver-entered":
            questioned += 1
            print(f"  {s['id']}: stated unreachable, but {fact['fact']}: read the reason, then attack it")
        elif fact:
            settled[s["id"]] = {**fact, "date": time.strftime("%Y-%m-%d")}
    return settled, stated, questioned, verdicts is None and bool(pending)


def cmd_facts(case: str, work: Path) -> int:
    settled, stated, questioned, no_solver = settle(case, work)
    entry = dm.load().get(case) or {}
    add_attempts(work, settled)
    total = len(entry.get("survived", []))
    new = sum(1 for mid in settled if mid not in stated)
    print(f"{case}: the port and the COBOL settle {len(settled)} of {total} survivors ({new} not yet stated, "
          f"{len(settled) - new} already stated; {questioned} stated reasons the "
          f"solver questions); the other {total - len(settled)} need `try`" + ("" if not no_solver else
          " (no branch_solver: install the `solver` extra for the COBOL facts)"))  # fmt: skip
    return 0


_ITEM_NAME = re.compile(r"\bf\d+_\w+")


def earlier_verdicts(case: str, before: str, limit: int = 3) -> list[dict[str, Any]]:
    """Stated entries the ledger's run no longer has as survivors (a re-run after a translator change gives a survivor
    a new id: the Java around it moved) that name an item the mutant's line names: the reasoning a re-keyed survivor
    had, to check against the new shape before attacking it (#11193)."""
    names = {n for n in _ITEM_NAME.findall(before)}
    if not names:
        return []
    live = {s["id"] for s in (dm.load().get(case) or {}).get("survived", [])}
    import difflib  # noqa: PLC0415

    found = [e for e in dm.load_survivors().get(case, [])
             if e["id"] not in live and names & set(_ITEM_NAME.findall(str(e.get("before"))))]  # fmt: skip
    like = {e["id"]: difflib.SequenceMatcher(None, before.strip(), str(e.get("before")).strip()).ratio() for e in found}
    return sorted(found, key=lambda e: -like[e["id"]])[:limit]


def cmd_packet(case: str, mid: str, work: Path) -> int:
    import strengthen as st

    port = det_port(case, work)
    m = find_mutants(case, port, [mid])[mid]
    text = (port / m.file).read_text(encoding="utf-8")
    lines = text.splitlines()
    spec = json.loads((dm.CASES / case / "case.json").read_text(encoding="utf-8"))
    stated = dm.stated(case).get(mid, {})
    span = range(max(0, m.line - CONTEXT - 1), min(len(lines), m.line + CONTEXT))
    print(f"# Attack {mid}: {case} ({spec.get('program')}), {m.op} at {m.file}:{m.line}\n")
    print(f"Before: `{m.before.strip()}`\nAfter:  `{m.after.strip()}`\n")
    print(f"In method: {enclosing(methods(text), m.line) or '(class level)'}")
    fact = port_fact(text, {"line": m.line, "before": m.before, "after": m.after}, spec.get("kind"))
    print(f"The port settles it: {fact or 'no: it needs an attack'}")
    for e in earlier_verdicts(case, m.before):
        print(f"An earlier run's verdict on the same item ({e['id']}, no longer a survivor of the run): "
              f"{e.get('verdict')}: {e.get('reason')}  [`{str(e.get('before')).strip()[:90]}`]")  # fmt: skip
    if stated:
        print(f"Stated: {stated.get('verdict')}: {stated.get('reason')}")
        verdicts = solver_paragraphs(case, work) if stated.get("reason") else None
        for name in named_paragraphs(str(stated.get("reason")), verdicts or {}):
            what = {"confirmed": "no input of the program enters it", "witness": "an input enters it (branch_solver.py "
                    "reach gives one)"}.get((verdicts or {})[name], "undecided")  # fmt: skip
            print(f"branch_solver, {name}: {what}")
        for problem in dm.reason_problems(str(stated.get("verdict")), str(stated.get("reason"))):
            print(f"Refused as written: {problem}")
    print("\n## The Java\n```java")
    print("\n".join(f"{'>' if i + 1 == m.line else ' '}{i + 1:5} {lines[i]}" for i in span))
    print(
        f"```\n\nThe COBOL: {spec.get('program_source')} in corpus {spec.get('corpus')}. Read it: the Java is one reading."
    )
    hints = [h for rx, h in HINTS if rx.search(m.before)]
    print("\n## Where to start\n" + ("\n".join(f"- {h}" for h in hints) or "- Read how this value reaches an output."))
    kind = spec.get("kind", "batch")
    if kind in st.INPUT_FORMAT:
        names = [e.get("name") for e in spec.get(st.KINDS[kind], [])]
        print(f"\n## The input format\n{st.INPUT_FORMAT[kind]}\n\nInputs the case has: {names}")
    elif kind == "batch":
        print(f"\n## The input format\n{BATCH_FORMAT}\n\n" + batch_context({**spec, "name": case}))
    print("\n## The command\n```bash")
    print(
        f"python tests/tools/survivor_attack.py try {case} {mid} --inputs INPUTS.json --work {shlex.quote(str(work))}"
    )
    print("```\nINPUTS.json is a JSON array of inputs. Never state an expected result: the COBOL decides.")
    return 0


def _norm_snippet(text: str) -> str:
    """Normalize generated field/temp numbers (`f123_` -> `fN_`, trailing digits on temps) for cross-case clustering."""
    s = " ".join(text.strip().split())
    s = re.sub(r"\bf\d+_", "fN_", s)
    return re.sub(r"\b(cont|planned|web|file|ts|td|rec)(\d+)\b", r"\1N", s)


def cmd_clusters(cases: list[str], limit: int, as_json: bool = False) -> int:
    """Group open survivors by normalized (op, before, after) across cases to find high-leverage patterns."""
    import collections  # noqa: PLC0415

    ledger = dm.load()
    survivors = dm.load_survivors()
    scope = set(cases) if cases else None
    groups: dict[tuple[str, str, str], list[tuple[str, str]]] = collections.defaultdict(list)
    for case, entry in sorted(ledger.items()):
        if scope is not None and case not in scope:
            continue
        triaged = {s["id"] for s in survivors.get(case, [])}
        for s in entry.get("survived", []):
            if s["id"] in triaged:
                continue
            key = (
                str(s.get("op", "")),
                _norm_snippet(str(s.get("before", ""))),
                _norm_snippet(str(s.get("after", ""))),
            )
            groups[key].append((case, s["id"]))
    ranked_groups = sorted(groups.items(), key=lambda kv: (-len(kv[1]), -len({c for c, _ in kv[1]}), kv[0]))
    if as_json:  # one record per cluster: a baseline-gated audit diffs this (#11612)
        rows = [
            {
                "op": op,
                "before": bef,
                "after": aft,
                "survivors": len(items),
                "cases": sorted({c for c, _ in items}),
                "sample": [f"{c}:{i}" for c, i in items[:4]],
            }
            for (op, bef, aft), items in ranked_groups[:limit]
        ]
        print(json.dumps({"total_open": sum(len(v) for v in groups.values()), "clusters": rows}, indent=1))
        return 0
    for (op, bef, aft), items in ranked_groups[:limit]:
        case_count = len({c for c, _ in items})
        sample_cases = ", ".join(f"{c}:{i}" for c, i in items[:4])
        print(f"{len(items):5d} ({case_count:3d} cases) {op:4s} {bef[:65]} -> {aft[:45]}  [{sample_cases}]")
    return 0


_FAULT_HINT = re.compile(
    r"EIBRESP|RESP\b|STATUS|STAT[12]\b|SQLCODE|AT_END|END_OF_FILE|NOTFND|DUPREC|LENGERR|IO_STAT|FILE_STATUS",
    re.IGNORECASE,
)


def cmd_fault_candidates(cases: list[str], limit: int) -> int:
    """Rank cases that have uncovered branches in det_sweep_coverage and open fault-related survivors."""
    ledger = dm.load()
    survivors = dm.load_survivors()
    cov_dir = dm.CASES / "det_sweep_coverage"
    scope = set(cases) if cases else None
    rows: list[tuple[int, int, str, int, int, list[str]]] = []
    for case, entry in sorted(ledger.items()):
        if scope is not None and case not in scope:
            continue
        cov_file = cov_dir / f"{case}.json"
        if not cov_file.is_file():
            continue
        cov = json.loads(cov_file.read_text(encoding="utf-8"))
        br = cov.get("branches") or {}
        uncov = int(br.get("total", 0)) - int(br.get("covered", 0))
        if uncov <= 0:
            continue
        triaged = {s["id"] for s in survivors.get(case, [])}
        hits = [
            s
            for s in entry.get("survived", [])
            if s["id"] not in triaged and _FAULT_HINT.search(str(s.get("before", "")))
        ]
        if hits:
            rows.append(
                (
                    len(hits),
                    uncov,
                    case,
                    int(br.get("covered", 0)),
                    int(br.get("total", 0)),
                    [h["id"] for h in hits[:5]],
                )
            )
    rows.sort(reverse=True)
    for hit_n, uncov, case, cov_n, tot_n, sample_ids in rows[:limit]:
        print(
            f"{hit_n:4d} fault-survivors  {uncov:3d} uncov branches ({cov_n}/{tot_n})  {case:30s}  [{', '.join(sample_ids)}]"
        )
    return 0


_UNREACHABLE_RESULTS = {"no-entry-path", "solver-dead", "standalone-entry"}


def facts_triage(
    survived: list[dict[str, Any]], stated: dict[str, Any], attempts: dict[str, list[dict[str, Any]]]
) -> dict[str, dict[str, Any]]:
    """The verdicts `auto-state` would state: one for each unstated survivor with a settled attempt."""
    triage: dict[str, dict[str, Any]] = {}
    for s in survived:
        mid = s["id"]
        if mid in stated:
            continue
        recs = [a for a in attempts.get(mid, []) if a.get("result") in dm.ATTACK_SETTLED]
        if not recs:
            continue
        rec = recs[-1]
        res = str(rec["result"])
        fact = str(rec.get("fact") or res)
        verdict = "unreachable" if res in _UNREACHABLE_RESULTS else "equivalent"
        reason = f"{fact} ({res})"
        if len(reason) < dm.MIN_REASON:
            reason = f"{reason}: settled by static port/COBOL fact"
        triage[mid] = {"verdict": verdict, "reason": reason, "tried": [res]}
    return triage


def cmd_auto_state(case: str, work: Path, dry_run: bool = False, machine: bool = False) -> int:
    """Run `facts` for `case` and automatically apply `det_mutation.py state` for every settled survivor."""
    cmd_facts(case, work)
    attempts = load_attempts(work)
    stated = dm.stated(case)
    entry = dm.load().get(case) or {}
    triage = facts_triage(entry.get("survived", []), stated, attempts)
    if not triage:
        print(f"{case}: auto-state found 0 new settled survivors")
        return 0
    if dry_run:
        print(f"{case}: auto-state dry-run would triage {len(triage)} survivor(s): {', '.join(list(triage)[:8])}")
        return 0
    rc = dm.state(case, triage, attempts, machine=machine)
    if rc == 0:
        print(f"{case}: auto-state triaged {len(triage)} survivor(s)")
    return rc


def cmd_facts_all(cases: list[str], work: Path, auto_state: bool = False, limit: int | None = None,
                  machine: bool = False, budget_min: float | None = None) -> int:  # fmt: skip
    """Batch `facts` (and optionally `auto-state`) grouped by corpus so each corpus is translated once.

    With `budget_min`, no corpus translation and no case starts once that many minutes have passed; the cases left are
    named and do not change the exit status (#12392: the nightly's step was killed at its limit and lost its summary)."""
    import collections  # noqa: PLC0415
    import subprocess  # noqa: PLC0415

    ledger = dm.load()
    survivors = dm.load_survivors()
    scope = set(cases) if cases else None
    by_corpus: dict[str, list[str]] = collections.defaultdict(list)
    for case, entry in sorted(ledger.items()):
        if scope is not None and case not in scope:
            continue
        triaged = {s["id"] for s in survivors.get(case, [])}
        if not any(s["id"] not in triaged for s in entry.get("survived", [])):
            continue
        spec = json.loads((dm.CASES / case / "case.json").read_text(encoding="utf-8"))
        by_corpus[spec["corpus"]].append(case)
    ran = 0
    rc = 0
    deadline = None if budget_min is None else time.monotonic() + budget_min * 60

    def out_of_budget() -> bool:
        return deadline is not None and time.monotonic() >= deadline

    left: list[str] = []
    for corpus, corpus_cases in sorted(by_corpus.items()):
        batch = corpus_cases[: limit - ran] if limit is not None else corpus_cases
        if not batch:
            break
        if out_of_budget():
            left += batch
            ran += len(batch)
            continue
        cwork = work / corpus
        try:
            dm.translate(batch, cwork)
        except subprocess.CalledProcessError as e:
            print(f"{corpus}: translate failed (exit {e.returncode}), skipping {len(batch)} case(s)")
            rc = 1
            ran += len(batch)
            continue
        for case in batch:
            ran += 1
            if out_of_budget():
                left.append(case)
                continue
            rc |= cmd_auto_state(case, cwork, machine=machine) if auto_state else cmd_facts(case, cwork)
    if left:
        print(f"facts-all: budget of {budget_min:g} min reached, {len(left)} case(s) not settled: {', '.join(left)}")
    return rc


def after_a_kill(case: str, wins: list[str]) -> str:
    """What a kill leaves to do, in order: each step's check fails the PR when it is skipped (2026-12-18, #11388: the
    det coverage ledger went stale on a new scenario)."""
    w = "DIR"
    return "\n".join(
        [
            f"killed {', '.join(wins)}: make the input part of the case, then renew what reads the case:",
            f"  1. add it to tests/equivalence/{case}/case.json (`try --apply` does it; a CICS scenario's `records` go in the dataset's file)",
            f"  2. python tests/tools/proof_sweep.py --work {w}/sweep --det-only --cases {case} --faults all"
            f" && python tests/tools/det_coverage_ledger.py update {w}/sweep",
            f"  3. python tests/tools/evidence.py prove {case} (it refuses while the coverage ledger is stale)",
            f"  4. python tests/tools/det_mutation.py refresh {case} --work {w} --run-moved"
            " (a stated survivor it now kills is a wrong verdict: drop it)",
        ]
    )


def apply_inputs(case_name: str, inputs: Path) -> int:
    """Append proposals from `inputs` into `tests/equivalence/<case>/case.json` (`calls`, `scenarios`, or `faults`)."""
    case_path = dm.CASES / case_name / "case.json"
    case = json.loads(case_path.read_text(encoding="utf-8"))
    proposals = json.loads(inputs.read_text(encoding="utf-8"))
    kind = case.get("kind", "batch")
    if kind == "call":
        key = "calls"
    elif kind == "cics":
        key = "scenarios"
    elif all(
        isinstance(p, dict) and ("plan" in p or "sql_plan" in p or "sysin" in p or "parm" in p) for p in proposals
    ):
        key = "faults"
    else:
        print(
            f"{case_name}: `--apply` supports `call`, `cics`, or batch fault proposals; add batch dataset inputs manually"
        )
        return 0
    existing = case.setdefault(key, [])
    seen = {e.get("name") for e in existing if isinstance(e, dict)}
    added = 0
    for p in proposals:
        if p.get("records"):  # a committed scenario's `records` key is ignored by the harness: the file must hold them
            print(f"{case_name}: {p.get('name')} not appended: add its record(s) to the dataset's input file (every "
                  "scenario reads it), then the scenario without `records`")  # fmt: skip
            continue
        if p.get("name") not in seen:
            existing.append({k: v for k, v in p.items() if k != "targets"})
            seen.add(p.get("name"))
            added += 1
    if added:
        case_path.write_text(json.dumps(case, indent=1) + "\n", encoding="utf-8")
        print(f"{case_name}: appended {added} entry(s) to {case_path.relative_to(dm.CASES.parent.parent)} ({key})")
    return added


def cmd_lint(cases: list[str]) -> int:
    bad = 0
    ledger = dm.load()
    for case, entries in sorted(dm.load_survivors().items()):
        if cases and case not in cases:
            continue
        coverage = (ledger.get(case) or {}).get("coverage")
        for e in entries:
            for problem in dm.reason_problems(str(e.get("verdict")), str(e.get("reason")), coverage):
                print(f"{case} {e['id']} {e['verdict']}: {problem}")
                bad += 1
        for problem in dm.template_problems(case, entries):
            print(problem)
            bad += 1
    print(f"{bad} stated reasons `det_mutation.py state` would refuse today")
    return 0  # a report: committed verdicts are re-attacked, not failed in bulk


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("cases", nargs="*")
    n.add_argument("--limit", type=int, default=20)
    f = sub.add_parser("facts")
    f.add_argument("case")
    f.add_argument("--work", type=Path, required=True)
    p = sub.add_parser("packet")
    p.add_argument("case")
    p.add_argument("id")
    p.add_argument("--work", type=Path, required=True)
    t = sub.add_parser("try")
    t.add_argument("case")
    t.add_argument("ids", help="mutant ids, comma separated: one input can be aimed at several")
    t.add_argument("--inputs", type=Path, required=True, help="a JSON array of inputs in the case's format")
    t.add_argument("--work", type=Path, required=True)
    t.add_argument("--timeout", type=float, default=600, help="seconds per mutant")
    t.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs(), help="parallel mutants to prove")
    t.add_argument("--as", dest="base", metavar="SIBLING", help="enter it the way this sibling case does (e.g. LINK)")
    t.add_argument("--apply", action="store_true", help="append winning inputs into the case's case.json")
    sc = sub.add_parser("screen")
    sc.add_argument("case")
    sc.add_argument("ids", help="mutant ids, comma separated")
    sc.add_argument("--inputs", type=Path, required=True, help="a JSON array of inputs in the case's format")
    sc.add_argument("--work", type=Path, required=True)
    sc.add_argument("--jobs", type=int, default=1, help="parallel mutants to screen")
    sc.add_argument("--as", dest="base", metavar="SIBLING", help="enter it the way this sibling case does (e.g. LINK)")
    sc.add_argument("--promote", action="store_true", help="run full COBOL+Java `try` on any mutant that diverges")
    sc.add_argument("--apply", action="store_true", help="with --promote, append winning inputs into case.json")
    sc.add_argument("--timeout", type=float, default=600, help="seconds per mutant if --promote is used")
    au = sub.add_parser("auto-state")
    au.add_argument("case")
    au.add_argument("--work", type=Path, required=True)
    au.add_argument("--dry-run", action="store_true")
    fa = sub.add_parser("facts-all")
    fa.add_argument("cases", nargs="*")
    fa.add_argument("--work", type=Path, required=True)
    fa.add_argument("--auto-state", action="store_true")
    fa.add_argument("--limit", type=int, default=None)
    fa.add_argument("--machine", action="store_true", help="write the verdicts to det_mutation_auto/, not the notes")
    fa.add_argument("--budget-min", type=float, default=None, help="start no corpus or case after this many minutes")
    li = sub.add_parser("lint")
    li.add_argument("cases", nargs="*")
    cl = sub.add_parser("clusters")
    cl.add_argument("cases", nargs="*")
    cl.add_argument("--limit", type=int, default=30)
    cl.add_argument("--json", action="store_true", help="one JSON document instead of text rows")
    fc = sub.add_parser("fault-candidates")
    fc.add_argument("cases", nargs="*")
    fc.add_argument("--limit", type=int, default=30)
    args = ap.parse_args(argv)
    if args.cmd == "next":
        return cmd_next(args.cases, args.limit)
    if args.cmd == "facts":
        return cmd_facts(args.case, args.work.resolve())
    if args.cmd == "packet":
        return cmd_packet(args.case, args.id, args.work.resolve())
    if args.cmd == "lint":
        return cmd_lint(args.cases)
    if args.cmd == "clusters":
        return cmd_clusters(args.cases, args.limit, args.json)
    if args.cmd == "fault-candidates":
        return cmd_fault_candidates(args.cases, args.limit)
    if args.cmd == "auto-state":
        return cmd_auto_state(args.case, args.work.resolve(), args.dry_run)
    if args.cmd == "facts-all":
        return cmd_facts_all(
            args.cases, args.work.resolve(), args.auto_state, args.limit, args.machine, args.budget_min
        )
    if args.cmd == "screen":
        results = screen(
            args.case,
            args.ids.split(","),
            args.inputs,
            args.work.resolve(),
            args.jobs,
            args.base,
            args.promote,
            args.timeout,
        )
        div = [i for i, r in results.items() if r["result"] == "diverged"]
        if div:
            print(f"diverged (Java-only): {', '.join(div)} — re-run with --promote or `try` to confirm on COBOL")
        wins = [i for i, r in results.items() if r["result"] == "killed"]
        if wins:
            if args.apply:
                apply_inputs(args.base or args.case, args.inputs)
            else:
                print(after_a_kill(args.base or args.case, wins))
        return 0
    results = attack(
        args.case, args.ids.split(","), args.inputs, args.work.resolve(), args.timeout, args.jobs, args.base
    )
    wins = [i for i, r in results.items() if r["result"] == "killed"]
    if wins:
        if args.apply:
            apply_inputs(args.base or args.case, args.inputs)
        else:
            print(after_a_kill(args.base or args.case, wins))
    if any(r["result"] == "port-differs" for r in results.values()):
        print(
            "port-differs: the port is not equal to the COBOL on this input. Stop and report it: that is a real finding"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
