"""One COBOL program -> one Java service (a deterministic port), plus the runtime it runs on.

    translate(program, copy_dirs, stub, package) -> Result(java, stats)

`stub` is the generated service the port replaces: its class name, and -- for each SELECT -- the repository the
generator mapped the file to (the javadoc "... as BATCH SELECT <name> ..." over the method that uses it)."""

from __future__ import annotations

import base64
import contextlib
import contextvars
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

from gitgalaxy.core.aperture import DET_PORT_MARKER
from gitgalaxy.core.cics_macro_level import ASSEMBLER_SUFFIXES
from gitgalaxy.tools.cobol_to_java.det import bll as B
from gitgalaxy.tools.cobol_to_java.det import cics as C
from gitgalaxy.tools.cobol_to_java.det import cics_filecontrol as FC
from gitgalaxy.tools.cobol_to_java.det import comments as CM
from gitgalaxy.tools.cobol_to_java.det import companions as COMP
from gitgalaxy.tools.cobol_to_java.det import contract as CT
from gitgalaxy.tools.cobol_to_java.det import dli as DLI
from gitgalaxy.tools.cobol_to_java.det import dyncall
from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import ports as ports_mod
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.cics_web import drop_unread_docsize
from gitgalaxy.tools.cobol_to_java.det.jumps import (  # noqa: F401 -- re-exported: tests read the family as program.<name>
    _HANDLE_LABELS,
    _NO_RAISE,
    _PUSH_POP,
    _TASK_ENDS,
    JumpPlan,
    _decided,
    _empty_para,
    _empty_structured_paras,
    _ends,
    _lists,
    _next_names,
    _plan,
    _terminal_goto_targets,
    constant_flags,
    cycle_blocker,
    ending_gotos,
    ending_paths,
    exit_gotos,
    handle_exits,
    jump_plan,
    perform_ranges,
    performs_cyclically,
    range_exit_reentry,
    skip_gotos,
    skips_nest,
    structurable,
)
from gitgalaxy.tools.cobol_to_java.det.source import (
    Line,
    alphabet_keywords,
    engine_copies_from_ticket,
    program_lines,
    program_unit,
    program_units,
)

RUNTIME = Path(__file__).parent / "cobolrt"


@dataclass
class Result:
    java: str
    service: str  # the class name
    stats: dict
    extra: list[Result] = field(default_factory=list)  # #5106: the sibling programs' services this one CALLs
    # the idiomatic passes' LINKAGE records with their COBOL layouts: the companions' typed entries (companions.py)
    record_layouts: tuple[COMP.RecordLayout, ...] = ()
    sql_hosts: tuple[dict, ...] = ()  # #10921: the contract's SQL host variables (det.sql.Sql.host_layouts)
    file_layouts: tuple[dict, ...] = ()  # #10921: the contract's file records (det.contract.file_layouts)
    source_lines: tuple = ()  # #10921: the expanded source the contract reads effects from (none for Assembler)


IMAGE_PIECE = 400  # base64 characters per line of a storage image
UNIFORM_IMAGE_FROM = 1 << 20  # #11114: a longer image of one repeated byte is built by Java, not spelled out


def _image_decl(name: str, b64: str) -> str:
    """The Java declaration of a storage's initial bytes. A huge buffer of one byte (DBB EPSCSMRI's 32 MB XML
    buffer) spelled as literals overflows the class initialiser and its constant pool: javac refuses it."""
    if len(b64) * 3 // 4 > UNIFORM_IMAGE_FROM:
        img = base64.b64decode(b64)
        if img.count(img[0]) == len(img):
            return (
                f"    private static final byte[] IMAGE_{name} = String.valueOf((char) 0x{img[0]:02X}).repeat({len(img)})\n"
                "            .getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);"
            )
    pieces = ",\n            ".join(f'"{b64[i : i + IMAGE_PIECE]}"' for i in range(0, max(len(b64), 1), IMAGE_PIECE))
    return (
        f'    private static final byte[] IMAGE_{name} = Base64.getDecoder().decode(String.join("",\n            '
        + pieces
        + "));"
    )


def has_batch(project: Path | None) -> bool:
    """Whether the generated project has its batch package (CobolFiles, Sysout, ...): a CICS-only estate has none."""
    return project is None or any(project.glob("src/main/java/**/batch/CobolFiles.java"))


def has_cics(project: Path | None) -> bool:
    """Whether the generated project has its CICS package (CicsTask, CicsSpec): a batch-only estate has none."""
    return project is None or any(project.glob("src/main/java/**/cics/CicsTask.java"))


def runtime_files(package: str, batch: bool = True, cics: bool = True) -> dict[str, str]:
    """The runtime's sources, relative to the package directory (cobolrt/...), with the package filled in: the
    batch adapters for a project with a batch package, the standalone Sysout / CobolAbend for one without. Without
    `cics` (a project with no CICS package), cobolrt/cics/ is left out, as the batch forge leaves it out of a SORT
    step's runtime: DetCics and DetMq import that package (CicsTask, CicsSpec) and DetJustify calls DetCics, so none
    of them compiles there."""
    out = {}
    for f in sorted(RUNTIME.rglob("*.java")):
        rel = f.relative_to(RUNTIME).as_posix()
        if rel.startswith("batch/" if not batch else "standalone/"):
            continue
        if not cics and rel.startswith("cics/"):
            continue
        if rel.startswith("job/"):  # the IDCAMS step (#8881) runs in the job harness, not inside a generated port
            continue
        out["cobolrt/" + rel] = f.read_text(encoding="utf-8").replace("__PACKAGE__", package)
    return out


def project_runtime(package: str, project: Path | None) -> dict[str, str]:
    """The runtime for a generated project (None: every source, as for a project with both packages)."""
    return runtime_files(package, has_batch(project), has_cics(project))


# ---- FILE-CONTROL ----------------------------------------------------------------------------------------------
def file_control(lines: list[Line]) -> list[dict]:
    text = " ".join(ln.text for ln in lines)
    m = re.search(r"\bFILE-CONTROL\s*\.(.*?)(?:\bI-O-CONTROL\b|\bDATA\s+DIVISION\b)", text, re.I | re.S)
    if not m:
        return []
    out = []
    for entry in re.split(r"\bSELECT\b", m.group(1), flags=re.I)[1:]:
        e = " " + entry.strip().rstrip(".") + " "
        words = e.split()
        if len(words) > 1 and words[0].upper() == "OPTIONAL":  # #11410: SELECT OPTIONAL name: the name follows
            words = words[1:]
        d: dict[str, Any] = {"select": words[0].upper().rstrip("."), "organization": "SEQUENTIAL", "access": "SEQUENTIAL",
             "status": None, "record_key": None, "alt_keys": [], "alt_dups": [], "relative_key": None}  # fmt: skip
        a = re.search(r"\bASSIGN\s+(?:TO\s+)?(\S+)", e, re.I)
        d["assign"] = a.group(1).upper().strip("'\"").rstrip(".") if a else d["select"]
        d["assign"] = d["assign"].split("-")[-1] if d["assign"].startswith(("UT-S-", "S-")) else d["assign"]
        o = re.search(r"\bORGANIZATION\s+(?:IS\s+)?(\S+)", e, re.I)
        if o:
            d["organization"] = o.group(1).upper()
        elif re.search(r"\bINDEXED\b", e, re.I):
            d["organization"] = "INDEXED"
        ac = re.search(r"\bACCESS\s+(?:MODE\s+)?(?:IS\s+)?(\S+)", e, re.I)
        if ac:
            d["access"] = ac.group(1).upper()
        k = re.search(r"(?<!ALTERNATE )\bRECORD\s+KEY\s+(?:IS\s+)?(\S+(?:\s+(?:OF|IN)\s+\S+)*)", e, re.I)
        if k:
            d["record_key"] = k.group(1).upper().split()
        for ak in re.finditer(r"\bALTERNATE\s+RECORD\s+KEY\s+(?:IS\s+)?(\S+(?:\s+(?:OF|IN)\s+\S+)*)", e, re.I):
            d["alt_keys"].append([w for w in ak.group(1).upper().rstrip(".").split() if w not in ("OF", "IN")])
            # #11410: WITH DUPLICATES lets two records share this key (WRITE then answers 02, not 22)
            after = [w.rstrip(".") for w in e[ak.end() : ak.end() + 80].upper().split()[:2]]
            d["alt_dups"].append(after[:1] == ["DUPLICATES"] or after == ["WITH", "DUPLICATES"])
        rk = re.search(r"\bRELATIVE\s+KEY\s+(?:IS\s+)?(\S+(?:\s+(?:OF|IN)\s+\S+)*)", e, re.I)
        if rk:  # #11410: ORGANIZATION RELATIVE: the item (not in the record) whose value is the slot number
            d["relative_key"] = [w for w in rk.group(1).upper().rstrip(".").split() if w not in ("OF", "IN")]
        st = re.search(r"\bFILE\s+STATUS\s+(?:IS\s+)?(\S+(?:\s+(?:OF|IN)\s+\S+)*)", e, re.I)
        if st:
            d["status"] = [w for w in st.group(1).upper().split() if w not in ("OF", "IN")]
        out.append(d)
    return out


def _alternate_keys(gen: Any, fc: dict) -> str:
    """#11410: `.withAlternates(off, len, dup, ...)` for the SELECT's ALTERNATE RECORD KEYs, "" when there are none or
    one does not resolve (the file then checks its primary key only, as before)."""
    parts: list[str] = []
    for key, dup in zip(fc["alt_keys"], fc["alt_dups"], strict=True):
        try:
            item = gen.resolve(E.Ref(key[0], [q for q in key[1:] if q not in ("OF", "IN")]))
        except G.Untranslatable:
            return ""
        parts.append(f"{item.offset}, {item.size}, {'true' if dup else 'false'}")
    return f".withAlternates({', '.join(parts)})" if parts else ""


def _keys_outside_record(gen: Any, fd: Any, fc: dict, records: list) -> str | None:
    """The first RECORD KEY / ALTERNATE RECORD KEY name of this SELECT that resolves to an item outside every record
    of its FD (a WORKING-STORAGE item, another file's record), else None."""
    own = {id(r) for r in records if r.section == "FILE" and r.fd == fd.fd}
    keys = ([fc["record_key"]] if fc["record_key"] else []) + fc["alt_keys"]
    for key in keys:
        try:
            item = gen.resolve(E.Ref(key[0], [q for q in key[1:] if q not in ("OF", "IN")]))
        except G.Untranslatable:
            continue
        root = item
        while root.parent is not None:
            root = root.parent
        if id(root) not in own:
            return key[0]
    return None


def fd_entries(lines: list[Line]) -> dict[str, dict[str, Any]]:
    """FD name -> its variable-length clauses: `varying` (RECORD IS VARYING [IN SIZE] [FROM m] [TO n]
    [DEPENDING ON item]) as {min, max, depending}, and `mode_v` (RECORDING MODE IS V)."""
    text = " ".join(ln.text for ln in lines)
    m = re.search(r"\bFILE\s+SECTION\s*\.(.*?)(?:\bWORKING-STORAGE\s+SECTION\b|\bLOCAL-STORAGE\s+SECTION\b|"
                  r"\bLINKAGE\s+SECTION\b|\bPROCEDURE\s+DIVISION\b|\Z)", text, re.I | re.S)  # fmt: skip
    out: dict[str, dict[str, Any]] = {}
    if not m:
        return out
    for fd in re.finditer(
        r"\b([FS])D\s+([A-Z0-9-]+)(.*?)(?=(?<=\.)\s+0?1\s+[A-Z0-9-]+|\s[FS]D\s|\Z)", m.group(1), re.I | re.S
    ):
        e = fd.group(3)
        d: dict[str, Any] = {
            "varying": None,
            "mode_v": bool(re.search(r"\bRECORDING\s+(?:MODE\s+)?(?:IS\s+)?V\b", e, re.I)),
            "sd": fd.group(1).upper() == "S",  # a sort-merge file description
        }
        v = re.search(r"\bRECORD\s+(?:IS\s+)?VARYING\b(.*?)(?:\.\s*$|$)", e, re.I | re.S)
        if v:
            lo = re.search(r"\bFROM\s+(\d+)", v.group(1), re.I)
            hi = re.search(r"\bTO\s+(\d+)", v.group(1), re.I)
            dep = re.search(r"\bDEPENDING\s+(?:ON\s+)?([A-Z0-9-]+)", v.group(1), re.I)
            d["varying"] = {"min": int(lo.group(1)) if lo else None, "max": int(hi.group(1)) if hi else None,
                            "depending": dep.group(1).upper().rstrip(".") if dep else None}  # fmt: skip
        out[fd.group(2).upper()] = d
    return out


# an ALPHABET clause's definition: a literal (quotes doubled inside), a word, or one other character
_ALPHABET_TOKEN = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|[A-Z0-9][A-Z0-9-]*|\S", re.I)
# the words a literal alphabet is made of besides its literals: THRU / ALSO and the figurative constants
_ALPHABET_WORDS = {"THRU", "THROUGH", "ALSO", "SPACE", "SPACES", "ZERO", "ZEROS", "ZEROES", "QUOTE", "QUOTES",
                   "HIGH-VALUE", "HIGH-VALUES", "LOW-VALUE", "LOW-VALUES"}  # fmt: skip


def alphabets(lines: list[Line]) -> tuple[dict[str, list[str]], str | None]:
    """SPECIAL-NAMES: alphabet-name -> its definition's tokens ([STANDARD-1], [NATIVE], [EBCDIC], or a literal
    alphabet's literals -- quotes kept -- with THRU / ALSO and figurative constants), and OBJECT-COMPUTER's PROGRAM
    COLLATING SEQUENCE alphabet-name (or None). A literal alphabet runs to the period or the next clause's word; a
    token no literal alphabet has (a hexadecimal literal ...) ends it with "?", which the translator refuses."""
    # #4462: an OS/VS alphabet clause with no ALPHABET keyword is read as if it had one
    text = " ".join(ln.text for ln in alphabet_keywords(lines))
    m = re.search(r"\bPROCEDURE\s+DIVISION\b", text, re.I)
    head = text[: m.start()] if m else text
    names: dict[str, list[str]] = {}
    for a in re.finditer(r"\bALPHABET\s+([A-Z0-9-]+)\s+(?:FOR\s+ALPHANUMERIC\s+)?(?:IS\s+)?", head, re.I):
        toks = list(_ALPHABET_TOKEN.finditer(head, a.end()))
        first = toks[0].group(0).upper() if toks else "?"
        if first[0].isalpha() and first not in _ALPHABET_WORDS:
            names[a.group(1).upper()] = [first.rstrip(".")]  # STANDARD-1, NATIVE, EBCDIC ...
            continue
        out: list[str] = []
        for t in toks:
            w = t.group(0)
            if w[0] in "'\"" or w.isdigit() or w.upper() in _ALPHABET_WORDS:
                out.append(w if w[0] in "'\"" else w.upper())
            elif w == "." or (w[0].isalpha() and head[t.end() : t.end() + 1] not in ("'", '"')):
                break  # the clause's period, or the next clause
            else:
                out.append("?")
                break
        names[a.group(1).upper()] = out
    pc = re.search(r"\bPROGRAM\s+COLLATING\s+SEQUENCE\s+(?:IS\s+)?([A-Z0-9-]+)", head, re.I)
    return names, pc.group(1).upper() if pc else None


def stub_files(stub: str) -> dict[str, str]:
    """SELECT name -> the repository field the generated stub uses for it."""
    out = {}
    for m in re.finditer(r"as BATCH SELECT (\S+) at .*?\*/(.*?)(?=/\*\*|\Z)", stub, re.S):
        r = re.search(r"\b(\w+Repository)\.", m.group(2))
        if r:
            out[m.group(1).upper()] = r.group(1)
    return out


def stub_imports(stub: str) -> dict[str, str]:
    return {m.group(2): m.group(1) for m in re.finditer(r"^import ([\w.]+\.(\w+));", stub, re.M)}


# ---- the program -----------------------------------------------------------------------------------------------
def estate_files(project: Path) -> dict[str, str]:
    """DD name -> repository field, across the generated estate: where a DD name is bound to one dataset in every
    job (the job configs' Dd lists) and that dataset to one repository (the stubs' "<DSN> as BATCH SELECT"
    javadocs). For a program no generated job runs, whose stub maps no file."""
    base = next(project.glob("src/main/java/**/batch"), None)
    svc = next(project.glob("src/main/java/**/service"), None)
    if base is None or svc is None:
        return {}
    dsn_of: dict[str, set] = {}
    for f in base.glob("*.java"):
        for m in re.finditer(r'new Dd\("([A-Z0-9#@$]+)", "([^"]+)"', f.read_text(encoding="utf-8")):
            dsn_of.setdefault(m.group(1), set()).add(m.group(2))
    repo_of: dict[str, set] = {}
    for f in svc.glob("*.java"):
        text = f.read_text(encoding="utf-8")
        for m in re.finditer(r"(\S+) as BATCH SELECT \S+ at .*?\*/(.*?)(?=/\*\*|\Z)", text, re.S):
            r = re.search(r"\b(\w+Repository)\.", m.group(2))
            if r:
                repo_of.setdefault(m.group(1), set()).add(r.group(1))
    out = {}
    for dd, dsns in dsn_of.items():
        if len(dsns) == 1:
            repos = repo_of.get(next(iter(dsns)), set())
            if len(repos) == 1:
                out[dd] = next(iter(repos))
    return out


def eib_records() -> list:
    """DFHEIBLK, the EXEC interface block a CICS program sees (det/copy/DFHEIBLK.cpy)."""
    from gitgalaxy.tools.cobol_to_java.det.source import logical_lines

    raw = [
        "       IDENTIFICATION DIVISION.",
        "       PROGRAM-ID. GGEIB.",
        "       DATA DIVISION.",
        "       WORKING-STORAGE SECTION.",
        *(C.COPY / "DFHEIBLK.cpy").read_text(encoding="latin-1").splitlines(),
    ]
    return L.parse(logical_lines(raw, "DFHEIBLK.cpy"))  # fmt: skip


PERFORM_STACK = 255  # libcob's COB_STACK_SIZE: the nested PERFORMs `-fstack-check` allows


def _dto_size(gp, cls: str) -> int:
    """A generated DTO's record length, or 0 when the class has no DTO layout (its own record's size stands)."""
    try:
        return gp.dto(cls).size
    except Exception:
        return 0


def pointer_view_of(records: list) -> dict[str, str]:
    """#4771 (X47): the pure numeric views of a POINTER -- an elementary integer BINARY item that REDEFINES it and has nothing
    under it (ZECS001's CACHE-ADDRESS-X, `PIC S9(08) COMP`). The only uses of one that are modelled are the address
    idioms (`ADD|SUBTRACT n TO|FROM view`, `MOVE view TO view`: Gen.pointer_view_statement), which move the pointer along its
    block; the view is never read as a number. {view name: pointer name}, upper case."""
    items = [x for r in records for x in r.walk()]
    pointers = {x.name.upper() for x in items if x.usage == "POINTER" and x.occurs <= 1}
    out: dict[str, str] = {}
    by_name = {x.name.upper(): x for x in items}
    for x in items:
        if x.redefines and x.redefines.upper() in pointers:  # the view over the pointer (ZECS001)
            view, ptr = x, x.redefines.upper()
        elif x.usage == "POINTER" and x.occurs <= 1 and not x.children and x.redefines:  # #5856: the pointer over it
            view, ptr = by_name.get(x.redefines.upper()), x.name.upper()  # (CBSTM03A's TIOT-INDEX over BUMP-TIOT)
            if (
                view is None
                or view.redefines
                or sum(1 for y in items if (y.redefines or "").upper() == view.name.upper()) > 1
            ):
                continue  # (a second REDEFINES of the view could read the handle's bytes)
        else:
            continue
        runs = view.runs()  # S?9+, read from run lengths (#7169)
        digits = runs[1:] if runs[:1] == [("S", 1)] else runs
        if (
            view.usage == "BINARY"
            and view.occurs <= 1
            and not view.children
            and len(digits) == 1
            and digits[0][0] == "9"
        ):
            out[view.name.upper()] = ptr
    return out


def pointer_byte_view_of(records: list) -> dict[str, str]:
    """#6876 (X59): the byte views of a POINTER -- an elementary `PIC X(4)` item that REDEFINES a plain POINTER, nothing under
    it and nothing else overlaying either (CAADDR's WS-PTR-X). The only use modelled is the IBM test of an ADDRESS
    COMMAREA result against X'FF000000' (Gen.rel_pointer_bytes); the view's bytes are never read otherwise (a handle holds
    no address). {view name: pointer name}, upper case."""
    items = [x for r in records for x in r.walk()]
    out: dict[str, str] = {}
    for x in items:
        if not x.redefines or x.occurs > 1 or x.children or x.usage != "DISPLAY" or x.category != "ALPHANUMERIC":
            continue
        ptr = next((y for y in items if y.name.upper() == x.redefines.upper()), None)
        if ptr is None or ptr.usage != "POINTER" or ptr.occurs > 1 or ptr.children or ptr.redefines:
            continue
        over = [y for y in items if (y.redefines or "").upper() in (x.name.upper(), ptr.name.upper())]
        if len(over) == 1 and x.runs() == [("X", 4)]:
            out[x.name.upper()] = ptr.name.upper()
    return out


def overlaid_pointers(records: list) -> set[str]:
    """#4771 (X47): the POINTER items a REDEFINES overlays other than by a pure numeric view (pointer_view_of), or that sit
    in a group one overlays, or redefine something: their bytes can be read or changed as a number, which a handle does
    not model."""
    items = [x for r in records for x in r.walk()]
    views = pointer_view_of(records) | pointer_byte_view_of(records)
    redefined = {x.redefines.upper() for x in items if x.redefines and x.name.upper() not in views}
    out = set()
    for x in items:
        if x.usage != "POINTER":
            continue
        chain, p = [x], x.parent
        while p is not None:
            chain.append(p)
            p = p.parent
        over = [c for c in chain if c.redefines and views.get(c.redefines.upper()) != x.name.upper()]
        if {c.name.upper() for c in chain} & redefined or over:
            out.add(x.name.upper())
    return out


def pointer_views(records: list) -> set[str]:
    """#4771 (X47): the numeric items that REDEFINE a POINTER item (and what sits under them) -- a numeric view of an
    address (ZECS001's CACHE-ADDRESS-X, `ADD n TO` it). A pointer here holds a handle of a block, not a number, so a
    statement reading or changing one of these items would compute on handle bytes: such a statement is a hole."""
    items = [x for r in records for x in r.walk()]
    pointers = {x.name.upper() for x in items if x.usage == "POINTER"}
    out: set[str] = set()
    for x in items:
        if x.usage != "POINTER" and x.redefines and x.redefines.upper() in pointers:
            view = list(x.walk())
            if any(y.category == "NUMERIC" for y in view):  # a byte (PIC X) view stays bytes
                out.update(y.name.upper() for y in view)
    out.update(pointer_byte_view_of(records))  # #6876: a byte view is read only by Gen.rel_pointer_bytes
    return out | set(pointer_view_of(records))  # #5856: and the numeric item a POINTER redefines (BUMP-TIOT)


def write_only_pointers(records: list, proc) -> set[str]:
    """The POINTER items no statement reads (GenApp's SET WS-ADDR-DFHCOMMAREA TO ADDRESS OF DFHCOMMAREA, never used):
    named only as a SET ... TO ADDRESS OF target, and inside groups named only by INITIALIZE, with no REDEFINES over
    the pointer or its groups. Such a pointer's value cannot reach an output, so its SET and its INITIALIZE need no
    model of addresses. Any other mention -- a read, a group MOVE, a CALL / LINK of its record -- leaves it out."""
    items = [x for r in records for x in r.walk()]
    redefined = {x.redefines.upper() for x in items if x.redefines}
    out = set()
    for x in items:
        if x.usage != "POINTER" or x.occurs > 1:
            continue
        chain, p = [x], x.parent
        while p is not None:
            chain.append(p)
            p = p.parent
        names = {c.name.upper() for c in chain}
        if names & redefined or any(c.redefines for c in chain):
            continue
        ok = True
        for para in proc.paragraphs:
            for s in S.walk(para.body):
                words = set(re.findall(r"[A-Z0-9][A-Z0-9-]*", s.text.upper()))
                if not words & names:
                    continue
                if s.kind == "SET-POINTER" and s.data["target"] == x.name.upper():
                    continue
                if s.kind == "SET-NULL" and {r.name.upper() for r in s.data["targets"]} <= {x.name.upper()}:
                    continue  # #4270: SET pointer TO NULL writes the pointer, never reads it
                if s.kind == "INITIALIZE" and {r.name.upper() for r in s.data["refs"]} <= names - {x.name.upper()}:
                    continue
                ok = False
        if ok:
            out.add(x.name.upper())
    return out


COMP5_AUTO = contextvars.ContextVar("comp5_auto", default=False)  # translate() left zos_comp5 at its default
# #7646: the default switch found a program that reads the SQLCA as bytes: hold it big-endian though it has no other COMP-5
SQLCA_HOLD = contextvars.ContextVar("sqlca_hold", default=False)


class SqlcaBytesRead(Exception):
    """The default switch's first pass saw the SQLCA's COMP-5 bytes read (STRING SQLERRM OF SQLCA): translate() repeats
    the program held big-endian, so the bytes are z/OS's (register C7)."""


def _attach_companions(res: Result, package: str) -> Result:
    """Emit the `<Service>Port` interface (the service implements it) and, when a Port entry takes a typed record, the
    `RecordCodec` interface and the `<Service>Codec` implementing it for those records, as companion `Result`s."""
    port, updated_java = COMP.build_port_interface(res.service, package, res.java, res.record_layouts)
    link = COMP.link_entry(res.java, res.record_layouts)
    codec = COMP.build_codec_class(res.service, package, (link[1],) if link else ())
    files = [port] if codec is None else [port, COMP.build_record_codec_api(package), codec]
    res.java = updated_java
    for f in files:
        res.extra.append(Result(f.java, f.name, {"companion": f.kind, "for": res.service}))
    res.stats["companions"] = [f.name for f in files]
    return res


def translate(program: Path, copy_dirs: list[Path], stub: str, package: str,
              estate: dict[str, str] | None = None, project: Path | None = None,
              style: str = "dispatch", typed: bool = False, groups: bool = False,
              options: list[str] | None = None, unit: str | None = None, strict_copy: bool = False,
              layouts: Any = None, zos_comp5: bool | None = None,
              estate_corpus: str | None = None,
              idiomatic: bool = False, telemetry_counts: dict[str, int] | None = None,
              emit_companions: bool = False) -> Result:  # fmt: skip
    """`zos_comp5` (#7646, register C7; default None = True since slice 5, #7709, owner ruling B): hold COMP-5 items
    big-endian as z/OS does (the VALUE image, Cobol.swapZosComp5 in every entry) and lift the refusals of a COMP-5 item's bytes: the oracle's bytes are the reverse, a declared
    difference the proof must state. Left at the default, the switch acts only on a program that holds a COMP-5 item of
    2+ bytes (no wrapper, no refusal for one that does not: its port is byte-identical); a program it cannot serve (the refusals below) keeps the oracle's order; an explicit True acts on every
    program and refuses those, an explicit False is the GnuCOBOL-native what-if. A program using SQL, LE services, an estate CALL or a CICS LINK / XCTL stays
    refused (their COMP-5 fields are the runtime's, little-endian). `layouts` (#5649): the engine's record layouts (det.engine_layout.EngineLayouts) taken over the translator's
    own; a record that does not pair with the engine's fields refuses the program (LayoutDisagrees).
    `strict_copy` (#4486): refuse a COPY whose member sits in more than one library of the program's SYSLIB order
    (CopyUnresolved) instead of taking the first library's member, as the compiler does; each collision taken is a
    warning in `stats["warnings"]`. `unit` (#4462): the program of a multi-program source to translate (its PROGRAM-ID; None: the first), each
    nested or batch-compiled program on its own (det.source.program_unit). `style`: "dispatch" (paragraphs numbered, run by a PERFORM / GO TO dispatcher) or "structured" (paragraphs
    as named methods called directly, fields by their COBOL names) -- structured only where `structurable`.
    `typed` (B3): standalone WORKING-STORAGE items held as typed Java fields -- an alphanumeric item a String of
    its length, a binary integer a long -- where every use of the item has a typed form; an item used any other way
    (a reference modification, a STRING target, arithmetic, a file status ...) stays byte storage: translation
    stops at that use (LiftViolation) and is repeated without the item, so a lift never changes behaviour.    `groups` (with `typed`): items inside a group the program also uses whole (a COMMAREA, a record READ INTO) are
    typed too -- the group's bytes stay for those uses, packed from the typed fields before one and unpacked after
    a write; a typed number in a written group, or a write that can transfer control first, keeps byte storage.
    """
    if estate_corpus:  # #4714: resolve the estate's options via #4704's single resolver
        options = resolve_estate_options(estate_corpus, unit or program.stem.upper(), options)
    auto = zos_comp5 is None
    token = L.COMP5_BIG.set(auto or bool(zos_comp5))  # (sibling services translated below see it too)
    auto_token = COMP5_AUTO.set(auto)
    try:
        try:
            res = _translate_retry(program, copy_dirs, stub, package, estate, project, style, typed, groups, options,
                                   unit, strict_copy, layouts, set(), idiomatic, telemetry_counts)  # fmt: skip
            return _attach_companions(res, package) if emit_companions else res
        except SqlcaBytesRead:
            hold = SQLCA_HOLD.set(True)  # #7646: repeat held big-endian; a refusal below falls back as any program does
            try:
                res = _translate_retry(program, copy_dirs, stub, package, estate, project, style, typed, groups,
                                       options, unit, strict_copy, layouts, set(), idiomatic, telemetry_counts)  # fmt: skip
                return _attach_companions(res, package) if emit_companions else res
            except ValueError as e:
                if not str(e).startswith("COMP-5 held big-endian (zos_comp5):"):
                    raise
            finally:
                SQLCA_HOLD.reset(hold)
        except ValueError as e:
            if not (auto and str(e).startswith("COMP-5 held big-endian (zos_comp5):")):
                raise
        # the default switch meets a program it cannot serve (SQL, a foreign CALL, a converting container: its COMP-5 bytes
        # are the runtime's, little-endian): it keeps the oracle's order as before; an explicit True refuses (#7709)
        COMP5_AUTO.set(False)
        L.COMP5_BIG.set(False)
        res = _translate_retry(program, copy_dirs, stub, package, estate, project, style, typed, groups, options, unit,
                               strict_copy, layouts, set(), idiomatic, telemetry_counts)  # fmt: skip
        return _attach_companions(res, package) if emit_companions else res
    finally:
        COMP5_AUTO.reset(auto_token)
        L.COMP5_BIG.reset(token)


def _translate_retry(program, copy_dirs, stub, package, estate, project, style, typed, groups, options, unit,
                     strict_copy, layouts, excluded, idiomatic: bool = False,
                     telemetry_counts: dict[str, int] | None = None) -> Result:  # fmt: skip
    while True:
        out = _attempt(
            program,
            copy_dirs,
            stub,
            package,
            estate,
            project,
            style,
            typed,
            excluded,
            groups,
            options,
            unit,
            strict_copy,
            layouts,
            idiomatic,
            telemetry_counts,
        )
        if isinstance(out, Result):
            return out
        if out.names <= excluded:
            raise out
        excluded |= out.names


def trunc_mode(program: Path, options: list[str] | None = None, declared: str | None = None) -> str:
    """The TRUNC option in effect (#4102, #4706): STD, BIN or OPT -- the program's CBL / PROCESS cards over `options`
    (the compile step's PARM, as a case states it, or estate_options.effective_options(case).layers), else IBM's
    default, STD. The same resolver the oracle's cobc flags use (#4704)."""
    from gitgalaxy.core.compiler_options import DEFAULTS, effective_with_defaults
    from gitgalaxy.core.source_text import read_source

    eff = effective_with_defaults(
        options, read_source(program, declared=declared).text
    )  # (#4462: the estate's code page)
    mode = str(eff.get("TRUNC") or DEFAULTS["TRUNC"]).upper()
    return mode if mode in ("STD", "BIN", "OPT") else DEFAULTS["TRUNC"]


def trunc_std(program: Path, options: list[str] | None = None, declared: str | None = None) -> bool:
    """Whether binary items keep only their PICTURE's digits (#4102): TRUNC(STD), and TRUNC(OPT), which computes as
    STD and stops by name where a value would not fit its PICTURE (#4706, Cobol.swapTruncOpt)."""
    return trunc_mode(program, options, declared) != "BIN"


def arith_extend(program: Path, options: list[str] | None = None, declared: str | None = None) -> bool:
    """Whether the program is compiled with ARITH(EXTEND): its CBL / PROCESS cards over `options` (the compile step's
    PARM), else IBM's default, COMPAT -- the same resolver as TRUNC and NUMPROC (#4704)."""
    from gitgalaxy.core.compiler_options import effective_with_defaults
    from gitgalaxy.core.source_text import read_source

    eff = effective_with_defaults(options, read_source(program, declared=declared).text)
    return str(eff.get("ARITH") or "").upper() == "EXTEND"


def intdate_lilian(program: Path, options: list[str] | None = None, declared: str | None = None) -> bool:
    """Whether the program is compiled with INTDATE(LILIAN) (#4706): its CBL / PROCESS cards over `options` (the compile
    step's PARM), else IBM's default, ANSI -- the same resolver as TRUNC and ARITH (#4704)."""
    from gitgalaxy.core.compiler_options import effective_with_defaults
    from gitgalaxy.core.source_text import read_source

    eff = effective_with_defaults(options, read_source(program, declared=declared).text)
    return str(eff.get("INTDATE") or "").upper() == "LILIAN"


def with_intdate_lilian(java: str) -> str:
    """INTDATE(LILIAN) (#4706): the integer-date functions count from 1582-10-15, `Funcs.*Lilian`. Fixed at translation
    (no run-time switch): the option is the program's own, so a LINK or CALL into another program leaves it alone."""
    return java.replace("Funcs.integerOfDate(", "Funcs.integerOfDateLilian(").replace(
        "Funcs.dateOfInteger(", "Funcs.dateOfIntegerLilian("
    )


def numproc_pfd(program: Path, options: list[str] | None = None, declared: str | None = None) -> bool:
    """Whether the program runs under NUMPROC(PFD) (#4271): the NUMPROC option in effect -- its CBL / PROCESS cards over
    `options` (the compile step's PARM), else IBM's default, NOPFD. NUMPROC(MIG) is NOPFD: Enterprise COBOL 5 and 6 no
    longer support it and compile the default instead (Enterprise COBOL 6.4 Migration Guide, GC27-8715-03, Table 18;
    the equivalence harness refuses MIG for a case built by an earlier compiler: oracle_assumptions.md C5)."""
    from gitgalaxy.core.compiler_options import effective_with_defaults
    from gitgalaxy.core.source_text import read_source

    # #4704: the same resolver the oracle's cobc flags use
    eff = effective_with_defaults(
        options, read_source(program, declared=declared).text
    )  # (#4462: the estate's code page)
    return str(eff.get("NUMPROC") or "").upper() == "PFD"


def zonedata_mode(program: Path, options: list[str] | None = None, declared: str | None = None) -> str:
    """The ZONEDATA / INVDATA mode in effect (#4714): PFD, MIG or NOPFD -- the program's CBL / PROCESS cards over
    `options` (resolved by #4704), else IBM's default, PFD."""
    from gitgalaxy.core.compiler_options import effective_with_defaults
    from gitgalaxy.core.source_text import read_source

    eff = effective_with_defaults(options, read_source(program, declared=declared).text)
    raw = str(eff.get("ZONEDATA") or "").upper()
    if raw in ("PFD", "MIG", "NOPFD"):
        return raw
    inv = str(eff.get("INVDATA") or "").upper()
    if inv and inv not in ("NOINVDATA", "OFF"):
        return "NOPFD"
    return "PFD"


def resolve_estate_options(corpus: str | None, program_name: str, extra_options: list[str] | None = None) -> list[str]:
    """#4714: Resolve an estate's effective compiler option layers via #4704's single resolver."""
    from gitgalaxy.core.estate_options import effective_options

    case: dict[str, Any] = {"corpus": corpus, "program": program_name}
    if extra_options:
        case["compiler_options"] = list(extra_options)
    eff = effective_options(case)
    return list(eff.layers)


# #11412: programs entered with a raw LINKAGE image (equivalence `parm` "hex:<hex>"), not a PARM: a z/OS PARM is at
# most 100 bytes behind its halfword length, so a 732-byte MQTMC2 cannot ride one. An opt-in list keeps every other
# port's text unchanged (a size test alone moved 45 CBSA/CardDemo ports). MQSACB2 / MQSACB3 are entered with
# several USING records: the images are joined by `|`, one per record in USING order.
_RAW_LINKAGE_PROGRAMS = frozenset({"mqsatmc", "mqsacb2", "mqsacb3"})
_ENTRIES = re.compile(r"^    public (?:void runTask\(CicsTask task\)|int runBatch\(List<Dd> dds, String parm\)|"
                      r"int handleCall\([^)]*\)) \{$", re.M)  # fmt: skip


_FIELD_DECL = re.compile(r"^    private final Field (f\d+_\w+) = .*\n", re.M)
_FIELD_REF = re.compile(r"\bf\d+_\w+\b")


_ANY_FIELD_DECL = re.compile(r"^    private final Field (\w+) = .*\n", re.M)
_WORD = re.compile(r"\b[A-Za-z_]\w*\b")


def drop_unused_fields(java: str, names: set[str] | None = None) -> str:
    """Drop the Field of every item nothing in the class names (most are a copybook's or a map's items the program
    never touches). A Field is a view of its storage, built with no side effect, so the storage keeps every byte --
    its image, its length, every group move and record I/O -- and only the dead view goes. Repeated until nothing
    changes, so a Field named only by another dropped Field's declaration goes too.
    `names` (#10822): the structured style's item identifiers (camelCase, gen.ids), which the f<n>_ pattern misses;
    a word used anywhere else in the class, a comment's included, keeps its Field."""
    decl, ref = (_FIELD_DECL, _FIELD_REF) if names is None else (_ANY_FIELD_DECL, _WORD)
    while True:
        uses = Counter(ref.findall(java))
        out = "".join(
            ln
            if (m := decl.fullmatch(ln)) is None
            or uses[m.group(1)] > 1
            or (names is not None and m.group(1) not in names)
            else ""
            for ln in java.splitlines(keepends=True)
        )
        if out == java:
            return out
        java = out


def zos_comp5_refusal(gen: G.Gen, proc, calls: list, sibling_services: set[str]) -> str | None:
    """#7646 (C7): why a program cannot run with COMP-5 held big-endian, or None. The LE services (Dsntiac, Cee*) and a
    program outside this source read or write COMP-5 fields little-endian, so a program reaching them stays on the
    oracle's order. The SQLCA follows the order since #7709 (DetSql.putInt, the WHENEVER read); COMMAREA and container
    areas follow it since #7845 (the runtime copies their bytes as held), as do START FROM / RETRIEVE INTO and the TS / TD
    queue areas (pinned in test_det_port_zos_comp5_7646.py; a region page that differs from the program's stops the run
    on a byte outside both pages, never a substituted byte)."""
    for s in calls:
        for n in _targets(gen, s):
            if n in DLI.CALLS:  # #7646 slice 4: IMS DL/I is det.dli's DetDli, which moves the I/O area's bytes as held
                continue
            if n.startswith("CEE") or n == "DSNTIAC":
                return f"it CALLs {n} (an LE / Db2 runtime service reads COMP-5 little-endian)"
            if n not in sibling_services:
                return f"it CALLs {n}, a program outside this source (its COMP-5 bytes are in the oracle's order)"
    for p in proc.paragraphs:
        for st in S.walk(p.body):
            if st.kind != "EXEC":
                continue
            # #7845: a COMMAREA is a byte store like a container (the runtime copies its bytes as held), so a COMP-5
            # item in it crosses in the order the program holds it: no LINK / XCTL refusal
            # #7845: a container is a byte store (DetCics.containerData / put copy the field's storage as held), so a
            # COMP-5 item crosses in the order the program holds it -- z/OS's, here. Only a code-page conversion
            # (FROMCCSID / INTOCCSID / CONVERTST) rewrites bytes, and would garble the item's binary: that stays refused
            if re.match(r"(?is)\A\s*EXEC\s+CICS\s+(PUT|GET)(64)?\s+CONTAINER\b", st.text) and _CONTAINER_CONVERT.search(
                st.text
            ):
                for m in _CONTAINER_AREA.finditer(st.text):
                    why = _container_comp5(gen, m.group(2), m.group(1).upper())
                    if why:
                        return (
                            why.split(", and its bytes")[0] + ", and a code-page conversion rewrites its binary bytes"
                        )
    return None


_CONTAINER_CONVERT = re.compile(r"(?i)\b(FROMCCSID|INTOCCSID|CONVERTST)\b")
_CONTAINER_AREA = re.compile(r"(?is)\b(FROM|INTO)\s*\(\s*([A-Za-z0-9][\w-]*(?:\s+(?:OF|IN)\s+[A-Za-z0-9][\w-]*)*)")


def _container_comp5(gen: G.Gen, text: str, option: str) -> str | None:
    """#7646: why a CONTAINER's FROM / INTO area cannot be held big-endian -- its bytes cover a COMP-5 item (as a group
    holding it or a REDEFINES overlay), and the container's reader or writer is a program in the oracle's order -- or
    None. A text item that covers none (SEQPNT's account number, its RETURN-DATA) passes."""
    names = re.split(r"(?i)(?<!\s)\s++(?:OF|IN)\s+", text.strip())
    try:
        it = gen.resolve(E.Ref(name=names[0].upper(), qualifiers=[n.upper() for n in names[1:]]))
    except G.Untranslatable:  # unresolved: the plain path names it
        return None
    over = gen.overlaps_float(it, gen.comp5_held)
    if over is not None:
        return f"{option} CONTAINER: the area holds {over.name} COMP-5, and its bytes cross in the oracle's order"
    return None


def with_trunc(
    java: str,
    trunc: bool | str,
    pfd: bool = False,
    extend: bool = False,
    zos_comp5: bool = False,
    le_frame: bool = False,
) -> str:
    """Each entry (runTask / runBatch / handleCall) run with this program's TRUNC (Cobol.swapTruncBinary) and NUMPROC
    (Cobol.swapNumprocPfd, #4271), the caller's restored after it -- a LINK or CALL into a program compiled otherwise
    leaves the caller's as it was. `trunc`: "STD" / "BIN" / "OPT" (True / False: STD / BIN). TRUNC(OPT) (#4706) runs
    as STD with Cobol.swapTruncOpt on: a value that would not fit a binary receiver's PICTURE stops by name.
    ARITH(EXTEND) (`extend`, #4706) runs with Cobol.swapArithExtend on: an intermediate result past 30 digits stops.
    `le_frame` (#11114, register L8): the entry is an LE stack frame (Ceecond.enter / leave) for the condition handlers
    it registers; only a program calling CEEHDLR / CEEHDLU / CEESGL has one, so no other port changes."""
    mode = ("STD" if trunc else "BIN") if isinstance(trunc, bool) else trunc.upper()
    std = mode != "BIN"
    opt_on = (
        "\n        boolean optBefore = Cobol.swapTruncOpt(true);  // TRUNC(OPT): a value past the PICTURE stops"
        if mode == "OPT"
        else ""
    )
    opt_off = "            Cobol.swapTruncOpt(optBefore);\n" if mode == "OPT" else ""
    ext_on = (
        "\n        boolean extBefore = Cobol.swapArithExtend(true);  // ARITH(EXTEND): an intermediate past 30 digits stops"
        if extend
        else ""
    )
    ext_off = "            Cobol.swapArithExtend(extBefore);\n" if extend else ""
    if zos_comp5:  # #7646 (C7): COMP-5 big-endian for this program's entries, the caller's order restored after
        ext_on += "\n        boolean comp5Before = Cobol.swapZosComp5(true);  // COMP-5 as z/OS holds it (big-endian)"
        ext_off += "            Cobol.swapZosComp5(comp5Before);\n"
    if le_frame:
        ext_on += "\n        Object leFrame = __PACKAGE__.cobolrt.le.Ceecond.enter();  // LE stack frame (register L8)"
        ext_off += "            __PACKAGE__.cobolrt.le.Ceecond.leave(leFrame);\n"
    out, at = [], 0
    for m in _ENTRIES.finditer(java):
        end = _method_end(java, m.end())
        if end is None:
            continue
        body = java[m.end() : end]
        out.append(java[at : m.end()])
        out.append(
            f"\n        boolean truncBefore = Cobol.swapTruncBinary({'true' if std else 'false'});  // TRUNC"
            f"({'STD' if mode == 'STD' else 'BIN' if mode == 'BIN' else 'OPT'})"
            f"{opt_on}{ext_on}"
            f"\n        boolean pfdBefore = Cobol.swapNumprocPfd({'true' if pfd else 'false'});  // NUMPROC"
            f"({'PFD' if pfd else 'NOPFD'})\n        try {{"
        )
        out.append("\n".join(("    " + ln) if ln.strip() else ln for ln in body.split("\n")))
        out.append(
            f"    }} finally {{\n{opt_off}{ext_off}            Cobol.swapTruncBinary(truncBefore);\n"
            "            Cobol.swapNumprocPfd(pfdBefore);\n        }\n    "
        )
        at = end
    out.append(java[at:])
    return "".join(out)


def _method_end(java: str, start: int) -> int | None:
    """The offset of the `}` closing the method whose body starts at `start` (string and char literals skipped)."""
    depth, i, n = 1, start, len(java)
    while i < n:
        ch = java[i]
        if ch in "\"'":
            j = i + 1
            while j < n and java[j] != ch:
                j += 2 if java[j] == "\\" else 1
            i = j + 1
            continue
        if ch == "/" and java.startswith("//", i):
            i = java.find("\n", i)
            if i < 0:
                return None
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _attempt(*args) -> Result | G.LiftViolation:
    """One translation, or the lift that stopped it."""
    try:
        return _translate(*args)
    except G.LiftViolation as v:
        return v


def _view_names(it: L.Item) -> set[str]:
    """Every name one REDEFINES view answers to: its items' and their 88-level condition names (#10822)."""
    return {n for x in it.walk() for n in (x.name, *(c.name for c in x.conditions))}


def _dead_views(records: list, used: set[str]) -> set[int]:
    """The REDEFINES views (a redefined item and each item redefining it, below the 01 level) no procedure word names
    (#10822): `used` holds every word of the procedure division and every OCCURS DEPENDING ON object, so a view absent
    from it is read and written only through a group holding it (synced, or a lift violation) -- its bytes cannot
    hold a value the other view does not see."""
    dead: set[int] = set()
    by_name = {r.name: r for r in records if not r.redefines}
    for rec in records:  # 01-level views: a record and each record redefining it
        if rec.redefines:
            for view in (rec, by_name.get(rec.redefines)):
                if view is not None and not (_view_names(view) & used):
                    dead.add(id(view))
    for rec in records:
        for it in rec.walk():
            if not it.redefines or it.parent is None:
                continue
            target = next((x for x in it.parent.children if x.name == it.redefines), None)
            for view in (it, target):
                if view is not None and not (_view_names(view) & used):
                    dead.add(id(view))
    return dead


def _elementary_pair_aliases(rec: L.Item, dead: set[int]) -> tuple[set[int], set[int]]:
    """(aliases, holders) of the elementary pairs (#10822): a plain item and the plain items of its size that REDEFINE it.
    One of them, plain ALPHANUMERIC DISPLAY, is the holder and the only one typed -- the redefined item if it is one, else
    the first redefiner of a DISPLAY number. Any bytes round-trip through its String, which a number over non-digits or a
    sign overpunch would not (carddemo-acctupdate / cardupdate diffed). Every other view (an unsigned number, one with
    88s) is a synced alias of the holder's bytes. A family with a signed DISPLAY number stays bytes: reading one
    rewrites its sign byte (PUT_SIGN, #4662), which would leave the holder's String stale (carddemo-acctupdate). A view
    no word names is not a view here."""
    families: dict[int, list[L.Item]] = {}  # id(redefined item) -> it and the same-size plain items redefining it
    for x in rec.walk():
        if not x.redefines or x.parent is None:
            continue
        t = next((y for y in x.parent.children if y.name == x.redefines), None)
        if t is None or t.redefines or not (_alias_view(t) and _alias_view(x) and t.pic and x.pic and t.size == x.size):
            continue
        if id(t) not in dead and id(x) not in dead:
            families.setdefault(id(t), [t]).append(x)

    return _pair_views(families.values())


def _record_pair_aliases(records: list, dead: set[int]) -> tuple[set[int], set[int]]:
    """:func:`_elementary_pair_aliases` for 01 records (#10822): a plain 01 item and the 01 records REDEFINING it, when
    every named view of the family is a plain item of one size, or a table of text items of that size
    (:func:`_table_view`). A family with any other named view (another group, a shorter item) is left to the other REDEFINES rules: a holder typed here would not see that view's writes."""
    by_name = {r.name: r for r in records if not r.redefines}
    families: dict[str, list] = {}
    for r in records:
        if r.redefines and r.redefines in by_name:
            families.setdefault(r.redefines, [by_name[r.redefines]]).append(r)
    named = [[v for v in views if id(v) not in dead] for views in families.values()]
    return _pair_views(
        [
            vs
            for vs in named
            if len(vs) > 1 and all(((_alias_view(v) and v.pic) or _table_view(v)) and v.size == vs[0].size for v in vs)
        ]
    )


def _pair_views(families) -> tuple[set[int], set[int]]:
    """(aliases, holders) of families of same-size plain views (#10822): see :func:`_elementary_pair_aliases`. A
    redefined item no word names is not in its list, so a redefiner may come first."""

    def text(v: L.Item) -> bool:
        return not v.children and v.category in ("ALPHANUMERIC", "ALPHABETIC") and v.usage == "DISPLAY"

    aliases: set[int] = set()
    holders: set[int] = set()
    for views in families:
        t = views[0]
        if any(_signed_zoned(v) for v in views):
            continue
        holder = next((v for v in views if text(v)), None)
        if holder is None or (holder is not t and (t.category, t.usage) != ("NUMERIC", "DISPLAY")):
            continue
        holders.add(id(holder))
        aliases.update(id(v) for v in views if v is not holder)
    return aliases, holders


def _alias_view(v: L.Item) -> bool:
    """A REDEFINES view that is one plain item (#10822): no children, no OCCURS -- an alias of the other view's bytes."""
    return not v.children and v.occurs <= 1 and not v.depending


def _table_view(v: L.Item) -> bool:
    """A group view that is a table over text (#10822): an OCCURS below it, every item under it plain PIC X / A, none
    with its own REDEFINES. It and its items can be aliases of a typed String's bytes."""
    inner = [x for x in v.walk() if x is not v]
    if not inner or v.occurs > 1 or not any(x.occurs > 1 for x in inner):
        return False
    return all(
        not x.depending
        and not x.redefines
        and (x.children or (x.pic and x.usage == "DISPLAY" and x.category in ("ALPHANUMERIC", "ALPHABETIC")))
        and not x.justified
        for x in inner
    )


def _signed_zoned(v: L.Item) -> bool:
    """A signed zoned item (any sign position): reading it rewrites its sign byte (PUT_SIGN, #4662)."""
    return v.category == "NUMERIC" and v.usage == "DISPLAY" and v.signed


def _synced_alias(v: L.Item) -> bool:
    """A plain view that can stay an alias of a group's typed bytes (#10822): not signed zoned, whose read rewrites a
    byte that no unpack follows -- the typed field would keep the old one."""
    return _alias_view(v) and not _signed_zoned(v)


def redefines_aliases(records: list, used: set[str], lifted: dict[int, str]) -> dict[int, L.Item]:
    """{id(alias): group} (#10822): each named plain-item view of a REDEFINES whose group view holds typed items. A
    statement using the alias uses the group's bytes: gen.check_lift syncs the group around it (pack before, unpack
    after a write), as for a use of the group itself."""
    dead = _dead_views(records, used)
    tables = _record_pair_aliases(records, dead)[0]
    out: dict[int, L.Item] = {}

    def link(views: list) -> None:
        groups = [g for g in views if any(id(x) in lifted for x in g.walk())]  # (a typed elementary view too)
        if len(groups) != 1:
            return
        for v in views:
            if v is not groups[0] and id(v) not in dead:
                if _alias_view(v):
                    out[id(v)] = groups[0]
                elif id(v) in tables and _table_view(v):
                    out.update((id(x), groups[0]) for x in v.walk())

    by_name = {r.name: r for r in records if not r.redefines}
    families: dict[str, list] = {}
    inner: dict[int, list] = {}  # below the 01 level: a redefined item and every item redefining it, linked as one
    for r in records:
        if r.redefines and r.redefines in by_name:
            families.setdefault(r.redefines, [by_name[r.redefines]]).append(r)
        for x in r.walk():
            if x.redefines and x.parent is not None:
                target = next((t for t in x.parent.children if t.name == x.redefines), None)
                if target is not None:
                    inner.setdefault(id(target), [target]).append(x)
    for views in [*inner.values(), *families.values()]:
        link(views)
    return out


def used_words(lines: list, records: list) -> set[str]:
    """Every word of the procedure division (from its header on) and every OCCURS DEPENDING ON object: the names a
    program can reach an item by (#10822). A superset of its references -- a literal's word counts too -- so a view
    it leaves out is truly unnamed."""
    start = next((i for i, ln in enumerate(lines) if "PROCEDURE DIVISION" in ln.text.upper()), len(lines))
    words = {w for ln in lines[start:] for w in re.findall(r"[A-Z0-9][A-Z0-9-]*", ln.text.upper())}
    return words | {it.depending.upper() for r in records for it in r.walk() if it.depending}


# Prototype switches (java-likeness spike, branch proto/java-like): GITGALAXY_DET_PROTO=variants[,...]. Read at each
# translation so a survey / det_port run sets them by environment (workers inherit it). A switch that proves out is
# promoted: on by default where the structured (Java-like) style is asked for, `-name` turns it off.
_PROMOTED = frozenset({"beans", "ports"})  # #10913


def proto(name: str, structured: bool = False) -> bool:
    words = {w.strip() for w in os.environ.get("GITGALAXY_DET_PROTO", "").split(",")}
    return f"-{name}" not in words and (name in words or (structured and name in _PROMOTED))


def record_variants(records: list, used: set[str] | None, entered: bool = False) -> dict[int, tuple[int, int]]:
    """{id(record): (id(family target), view index)} (proto `variants`): a WORKING-STORAGE / LOCAL-STORAGE 01 record and
    the 01 records REDEFINING it, two or more of them named by the procedure division, every named one a group. Their
    items are typed per view; one view's typed fields are current at a time (gen: as<View>() / release<Family>()).
    A program `entered` by CALL gets none for LOCAL-STORAGE: a CALL sets it afresh (handleCall) and a view's cached
    state is not reset (#11114)."""
    if used is None or not proto("variants"):
        return {}
    dead = _dead_views(records, used)
    by_name = {r.name: r for r in records if not r.redefines}
    fams: dict[str, list] = {}
    for r in records:
        if r.redefines and r.redefines in by_name:
            fams.setdefault(r.redefines, [by_name[r.redefines]]).append(r)
    out: dict[int, tuple[int, int]] = {}
    for views in fams.values():
        named = [v for v in views if id(v) not in dead]
        if (
            len(named) < 2
            or any(not v.children for v in named)
            or views[0].section not in ("WORKING-STORAGE", "LOCAL-STORAGE")
            or (entered and views[0].section == "LOCAL-STORAGE")
            or any(v.section != views[0].section for v in views)
        ):
            continue
        for k, v in enumerate(views):
            if id(v) not in dead:
                out[id(v)] = (id(views[0]), k)
    return out


def liftable_with_reasons(
    records: list, excluded: set[str], rc: L.Item, used: set[str] | None = None, entered: bool = False
) -> tuple[dict[int, str], dict[int, str]]:
    """The WORKING-STORAGE / LOCAL-STORAGE items a typed field can hold (#4715): elementary, named, its name its own,
    no OCCURS above or at it, no REDEFINES at, above or overlapping it, not JUSTIFIED -- PIC X/A (a String), an
    unscaled binary integer (a long), or a PACKED / DISPLAY numeric (a BigDecimal).
    An item inside a group qualifies too: any use of the group as a whole is a LiftViolation (gen.field_expr).
    Returns ``(kinds, reasons)`` both keyed by ``id(item)``; every lifted item carries a safety justification.
    `used` (#10822, the program's :func:`used_words`): a REDEFINES (below the 01 level) whose other views no word
    names stops blocking -- only the one named view of those bytes is typed; any use of a group holding them is
    synced or a lift violation, as for any lifted item. A named view that is one plain item (no children, no OCCURS)
    does not block a group view of the same REDEFINES either: it is an alias of that group's bytes, and every use of
    it is synced as a use of the group (:func:`redefines_aliases`, gen.check_lift). A signed zoned one does block the
    bytes it covers: a read rewrites its sign byte."""
    names = Counter(it.name for r in records for it in r.walk())
    dead = _dead_views(records, used) if used is not None else set()
    out: dict[int, str] = {}
    reasons: dict[int, str] = {}
    images: dict[int, bytes] = {}
    # Top-level 01-level REDEFINES spans: a shorter 01-level record that REDEFINES `rec` only overlays
    # bytes [0, max_redef_end) of `rec`; items strictly past that span are provably disjoint (#4715).
    top_redef_end: dict[str, int] = {}
    redefiners: dict[str, list] = {}
    top_alias, top_holder = _record_pair_aliases(records, dead) if used is not None else (set(), set())
    variants = record_variants(
        records, used, entered
    )  # proto: 01 views of one family, each typed (one current at a time)
    for r in records:
        if r.redefines:
            redefiners.setdefault(r.redefines, []).append(r)
            if id(r) in variants:
                continue  # (proto `variants`: a named view of a variant family does not block the other views)
            if id(r) in top_alias or id(r) in top_holder:
                continue  # (#10822: a plain 01 pair: one view typed, the others synced aliases of its bytes)
            if used is not None and id(r) in dead:
                continue  # (#10822: an unnamed redefining record does not block its target's items)
            if used is not None and _synced_alias(r) and any(t.name == r.redefines and t.children for t in records):
                continue  # (#10822: a plain item redefining a group record is an alias of its bytes, synced)
            end = r.size * r.occurs
            if end > top_redef_end.get(r.redefines, 0):
                top_redef_end[r.redefines] = end
    target_of = {r.name: r for r in records if not r.redefines}
    for rec in records:
        if (
            rec is rc
            or rec.section not in ("WORKING-STORAGE", "LOCAL-STORAGE")
            or rec.name in ("DFHAID", "DFHBMSCA", "DFHEIBLK", "DIB")
            or id(rec) in top_alias  # an alias view: its holder is typed, its own items are that String's bytes
        ):
            continue
        if rec.redefines:
            # a redefiner record shares storage with its target: typed only when it is the one named view of those
            # bytes -- its target and every other record redefining it unnamed (#10822)
            others = [target_of.get(rec.redefines), *(r for r in redefiners[rec.redefines] if r is not rec)]
            if id(rec) in variants or id(rec) in top_holder:
                pass  # proto `variants`: every named view typed; gen keeps one current. Or a plain 01 pair's holder
            elif (
                used is None
                or id(rec) in dead
                or any(o is not None and id(o) not in dead and not (rec.children and _synced_alias(o)) for o in others)
            ):
                continue
        # each REDEFINES view's bytes, and the view: an item is blocked by a view over its bytes it is not inside,
        # unless no word names that view (#10822); without `used` every view blocks, the item's own included
        spans: list[tuple[int, int, int]] = []
        view_item: dict[int, L.Item] = {}
        pair: dict[int, int] = {}  # a view -> its REDEFINES (the redefined item's id)
        for x in rec.walk():
            if not x.redefines:
                continue
            target = next((t for t in x.parent.children if t.name == x.redefines), None) if x.parent else None
            views = (x, target) if used is not None else (x,)
            spans.extend((v.offset, v.offset + v.size * v.occurs, id(v)) for v in views if v is not None)
            for v in views:
                if v is not None:
                    view_item[id(v)] = v
                    pair[id(v)] = id(target) if target is not None else id(x)
        if rec.name in top_redef_end:
            spans.append((0, top_redef_end[rec.name], 0))
        ee_alias, ee_holder = _elementary_pair_aliases(rec, dead) if used is not None else (set(), set())
        for it in rec.walk():
            if it.children or not it.pic or it.name == "FILLER" or it.justified or names[it.name] > 1:
                continue
            if it.name in excluded or it.depending:
                continue
            a, chain = it, []
            while a is not None:
                chain.append(a)
                a = a.parent
            if any(x.occurs > 1 for x in chain) or (used is None and any(x.redefines for x in chain)):
                continue
            mine = {id(x) for x in chain}
            if id(it) in ee_alias or id(it) in top_alias:
                continue  # an alias view of an elementary pair: its holder is typed
            if any(id(x) in dead for x in chain):
                continue  # an unnamed view's own items: nothing names them, and its bytes stay the other view's
            lo, hi = it.offset, it.offset + it.size
            groups_of = {
                pair[id(c)] for c in chain if (c.children or (c is it and id(it) in ee_holder)) and id(c) in pair
            }
            if any(
                s < hi
                and lo < e
                and (
                    used is None
                    or (
                        v not in mine
                        and v not in dead
                        and not (v in view_item and _synced_alias(view_item[v]) and pair[v] in groups_of)
                    )
                )
                for s, e, v in spans
            ):  # overlapped by (or overlapping) a REDEFINES view still named, other than a plain-item alias
                continue
            aliased = bool(rec.redefines) or rec.name in redefiners or any(s < hi and lo < e for s, e, _v in spans)
            via = " (REDEFINES: every other view unnamed or a synced plain-item alias, #10822)" if aliased else ""
            if id(rec) in variants:
                via = " (proto variants: one 01 view of a REDEFINES family, current at a time)"
            if it.category in ("ALPHANUMERIC", "ALPHABETIC") and it.usage == "DISPLAY":
                out[id(it)] = "X"
                reasons[id(it)] = (
                    f"{rec.section} elementary {it.category} DISPLAY, no REDEFINES/OCCURS/JUSTIFIED overlap -> String{via}"
                )
            elif (
                it.category == "NUMERIC"
                and it.usage in ("BINARY", "COMP-5")
                and it.scale == 0
                and (it.signed or it.size < 8)
            ):  # an unsigned doubleword holds up to 2 ** 64 - 1, past a long (#4684)
                out[id(it)] = "BIN"
                reasons[id(it)] = (
                    f"{rec.section} elementary unscaled {it.usage} fitting signed 64-bit, no overlap -> long{via}"
                )
            elif it.category == "NUMERIC" and it.usage in ("PACKED", "DISPLAY"):
                # (proto `variants`: a view switch unpacks bytes another view wrote -- maybe no number -- so a variant
                # view decodes them at that boundary, #10822, and its initial bytes need not be a number)
                variant = id(rec) in variants
                image = images.setdefault(id(rec), L.image(rec))
                if variant or L.decode_number(it, image[it.offset : it.offset + it.size]) is not None:
                    out[id(it)] = "NUM"  # (else initial bytes that are no number of it: not lifted)
                    sign_note = " SIGN SEPARATE" if it.sign_separate else ""
                    valid = "decoded at the view boundary" if variant else "with valid initial value, no overlap"
                    reasons[id(it)] = (
                        f"{rec.section} elementary NUMERIC {it.usage}{sign_note} {valid} -> BigDecimal{via}"
                    )
    return out, reasons


def liftable(records: list, excluded: set[str], rc: L.Item) -> dict[int, str]:
    """The WORKING-STORAGE / LOCAL-STORAGE items a typed field can hold (see :func:`liftable_with_reasons`)."""
    return liftable_with_reasons(records, excluded, rc)[0]


_RUNTIME_CALL_RE = re.compile(r"\b(?:Cobol|Funcs|DetCics|DetSql|DetDli)\.[A-Za-z_]\w*\s*\(")


def _is_method_start(line: str) -> bool:
    """Linear-time check for a top-level class method header in generated Java (avoids regex backtracking)."""
    if not line.startswith(("    public ", "    private ", "    protected ")) or not line.endswith("{"):
        return False
    open_p = line.find("(")
    if open_p < 0:
        return False
    close_p = line.rfind(")")
    return close_p > open_p


def compute_readability(java: str, statements: int, lifted_by_kind: dict[str, int]) -> dict[str, Any]:
    """Per-port readability metrics (#4715): lifted-field share, runtime calls per statement, and method sizes."""
    fields_lifted = sum(lifted_by_kind.values())
    fields_byte_backed = 0
    runtime_calls = 0
    method_sizes: list[int] = []
    in_method = False
    depth = 0
    method_lines = 0
    for line in java.splitlines():
        if line.startswith("import "):
            continue
        if line.startswith("    private Field ") or line.startswith("    private final Field "):
            fields_byte_backed += 1
        runtime_calls += len(_RUNTIME_CALL_RE.findall(line))
        if not in_method:
            if _is_method_start(line):
                in_method = True
                depth = line.count("{") - line.count("}")
                method_lines = 1
                if depth <= 0:
                    method_sizes.append(method_lines)
                    in_method = False
        else:
            method_lines += 1
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                method_sizes.append(method_lines)
                in_method = False
    fields_total = fields_lifted + fields_byte_backed
    lifted_share = round(fields_lifted / fields_total, 4) if fields_total else 0.0
    calls_per_stmt = round(runtime_calls / statements, 3) if statements else 0.0
    if method_sizes:
        ordered = sorted(method_sizes)
        mid = len(ordered) // 2
        median_lines = ordered[mid] if len(ordered) % 2 == 1 else round((ordered[mid - 1] + ordered[mid]) / 2, 1)
        max_lines = ordered[-1]
    else:
        median_lines = 0
        max_lines = 0
    return {
        "fields_lifted": fields_lifted,
        "fields_byte_backed": fields_byte_backed,
        "fields_total": fields_total,
        "lifted_share": lifted_share,
        "runtime_calls": runtime_calls,
        "runtime_calls_per_statement": calls_per_stmt,
        "method_count": len(method_sizes),
        "method_lines_median": median_lines,
        "method_lines_max": max_lines,
        "lifted_by_kind": {k: lifted_by_kind.get(k, 0) for k in ("X", "BIN", "NUM")},
    }


def _pcs_figuratives(records: list[L.Item], gen: G.Gen) -> None:
    """#4539: a VALUE HIGH-VALUE / LOW-VALUE (not an 88's: that is a comparison, refused where it is used) under a
    PROGRAM COLLATING SEQUENCE that redefines it (Gen.fig_char) refuses the program by name: its initial bytes are
    laid out before any statement is translated."""
    for rec in records:
        for it in rec.walk():
            for v in it.values:
                if it.level != 88 and v[0] == "fig":
                    try:
                        gen.fig_char(v[1])
                    except G.Untranslatable as e:
                        raise L.LayoutError(f"line {it.line}: {it.name} VALUE {e}") from e


_SIBLING_CHAIN: list[str] = []  # the sibling units being translated, outermost first (a CALL cycle is refused)


def _targets(gen: G.Gen, call: S.Stmt) -> set[str]:
    """The programs a CALL can reach: its literal, or the names its identifier can hold (det.dyncall)."""
    if call.data.get("dynamic") is None:
        return {call.data["program"]} if call.data["program"] else set()
    with contextlib.suppress(dyncall.Unknown, G.Untranslatable):
        return {n for n in dyncall.values(gen, call) if n}
    return set()


@dataclass
class _Contract:
    """#5106: what a sibling's CALL entry takes: one `CobolRef<byte[]>` per USING item (the item's bytes: a group, a
    number and a text item alike; #11114: a BY VALUE item's are copied in and never back), its size, whether its body names it (an OMITTED item that is named
    is undefined behaviour on IBM), and whether it returns its RETURNING item (a number) as the entry's result."""

    res: Result
    sizes: list[int]
    named: list[bool]
    returns: bool
    shapes: list[str] = field(default_factory=list)  # #11114: each USING item's usage ("GROUP" for a group)
    modes: list[str] = field(default_factory=list)  # #11114: each USING item's "REFERENCE" or "VALUE"
    pointers: list[list[int]] = field(default_factory=list)  # #11114: the byte offsets of each item's POINTERs


def _null_test(tok: list[str], i: int) -> tuple[int, bool] | None:
    """#5106: the `ADDRESS OF item [IS] [NOT] EQUAL [TO] / = / <> NULL` at token `i`: (the index after it, whether it is the
    not-null form), or None where the tokens are not that relation."""
    if tok[i : i + 2] != ["ADDRESS", "OF"] or i + 2 >= len(tok):
        return None
    j = i + 3
    if tok[j : j + 1] == ["IS"]:
        j += 1
    neg = tok[j : j + 1] == ["NOT"]
    j += neg
    if tok[j : j + 1] in (["="], ["EQUAL"], ["EQUALS"], ["<>"]):
        neg ^= tok[j] == "<>"
        j += 1
        j += tok[j : j + 1] == ["TO"]
        if tok[j : j + 1] in (["NULL"], ["NULLS"]):
            return j + 1, neg
    return None


def _names_item(body: str, name: str) -> bool:
    """#5106: whether a sibling's body names the item other than as a test of its address: the only references an OMITTED
    item allows are `ADDRESS OF item = / NOT = NULL` and what sits inside the branch such an IF guards (the THEN of the
    not-null test, the ELSE of the null test; #11114). A period, an unrelated IF or the end of an enclosing statement
    is not guarded. IBM leaves any other reference to an OMITTED item undefined."""
    tok = re.findall(r"[A-Za-z0-9_-]+|[^\sA-Za-z0-9_-]+", re.sub(r"'[^']*'|\"[^\"]*\"", " ", body).upper())
    # one per open IF: [THEN is guarded, ELSE is guarded, past its ELSE, the statements opened inside it]
    frames: list[list] = []
    i = 0
    while i < len(tok):
        t = tok[i]
        if t == "ADDRESS":
            hit = _null_test(tok, i)
            if hit is not None and tok[i + 2] == name:
                i = hit[0]
                continue
        elif t == "IF":
            then = other = False
            hit = _null_test(tok, i + 1)
            if hit is not None and tok[i + 3] == name and tok[hit[0] : hit[0] + 1] not in (["AND"], ["OR"]):
                then, other, i = hit[1], not hit[1], hit[0] - 1
            frames.append([then, other, False, []])
        elif t == "ELSE":
            while frames and frames[-1][2]:  # ELSE binds to the innermost IF that has none yet
                frames.pop()
            if frames:
                frames[-1][2] = True
        elif t == "END-IF" and frames:
            frames.pop()
        elif t == ".":
            frames.clear()
        elif t in ("WHEN", "END-PERFORM", "END-EVALUATE", "END-SEARCH"):
            for f in frames:  # may end an IF that has no END-IF (an out-of-line PERFORM looks like an inline one)
                f[0] = f[1] = False
        elif t.startswith("END-"):
            for f in reversed(frames):
                if t[4:] in f[3]:
                    f[3].remove(t[4:])
                    break
                f[0] = f[1] = False  # the statement around this IF ends here
        elif t == name and not any(f[1] if f[2] else f[0] for f in frames):
            return True
        elif frames:
            frames[-1][3].append(t)
        i += 1
    return False


def _using_modes(header: str) -> list[str] | None:
    """#11114: each parameter's mode in a PROCEDURE DIVISION USING phrase (BY REFERENCE until BY VALUE says otherwise,
    either applying to what follows it); None for BY CONTENT, which is no parameter's mode."""
    modes: list[str] = []
    mode = "REFERENCE"
    for word in re.findall(r"[A-Z0-9][\w-]*", header.upper()):
        if word == "RETURNING":
            break
        if word == "CONTENT":
            return None
        if word in ("REFERENCE", "VALUE"):
            mode = word
        elif word not in ("USING", "BY"):
            modes.append(mode)
    return modes


def _by_value_item(item: Any) -> bool:
    """#11114: whether the entry takes this item BY VALUE: an elementary whole-number binary item, a POINTER or one byte
    of text (IBM LR, CALL: a group is never passed BY VALUE)."""
    if item.children or item.occurs != 1:
        return False
    if item.usage in ("BINARY", "COMP-5"):
        return item.symbols() <= {"9", "S"}
    return item.usage == "POINTER" or (item.category == "ALPHANUMERIC" and item.size == 1)


def _pointer_offsets(item: Any) -> list[int]:
    """#11114: where each POINTER of a USING record starts, every occurrence of the tables above it counted."""
    found: set[int] = set()

    def walk(it: Any, shift: int) -> None:
        for k in range(it.occurs):
            at = shift + k * it.size
            if it.usage == "POINTER" and not it.children:
                found.add(it.offset + at)
            for child in it.children:
                walk(child, at)

    walk(item, 0)
    return sorted(found)


def _sibling_service(sib: str, source_lines: list, program: Path, copy_dirs: list[Path], package: str,
                     estate: dict[str, str] | None, project: Path | None, style: str, typed: bool, groups: bool,
                     options: list[str] | None, strict_copy: bool, own: str,
                     layouts: Any = None) -> _Contract | str | None:  # fmt: skip
    """#5106: the service of a sibling program (a PROGRAM-ID of the same source), None where the CALL stays refused
    by name, or the reason the unit's own translation is refused (the CALL then names it). The forge makes no stub for it (D049), so the stub is made here: `<Name>Service` with the CALL entry
    `handleCall(CobolRef<byte[]> ...)`, one parameter per USING item. Only items whose bytes are the whole contract
    are taken: BY REFERENCE (the default), a record of fixed size that REDEFINES no other, with no OCCURS DEPENDING ON,
    INDEX or float (a fixed OCCURS, a POINTER and a REDEFINES inside it are bytes like the rest);
    #11114: BY VALUE, the items of _by_value_item; a unit that CALLs back into the chain, or one that is itself a CICS program is left refused.
    RETURNING takes a whole-number item of at most 9 digits (the entry's int result is that item, not RETURN-CODE)."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    lines = program_unit(source_lines, sib)
    text = " ".join(ln.text for ln in lines)
    header = re.search(r"\bPROCEDURE\s+DIVISION\b([^.]*)\.", text, re.I)
    modes = _using_modes(header.group(1)) if header else None
    if (header is None or modes is None or sib in _SIBLING_CHAIN
            or re.search(r"\bEXEC\s+CICS\b", text, re.I)):  # fmt: skip
        return None
    try:
        lowered = B.lower(lines, str(program))
        records = L.parse(lowered)
        if layouts is not None:
            layouts.apply(records, lowered)
        proc = S.parse(lines)
    except Exception as e:  # (the unit's own refusal: the CALL names it)
        return str(e)
    linkage = {r.name: r for r in records if r.section == "LINKAGE" and r.level == 1}
    items = [linkage.get(u) for u in proc.using]
    if len(modes) != len(items):
        return None
    for k, i in enumerate(items):
        if modes[k] == "VALUE":
            if i is None or i.redefines or not _by_value_item(i):
                return None
            continue
        if (
            i is None
            or i.redefines
            or i.occurs != 1
            or any(d.depending or d.usage in ("INDEX", "COMP-1", "COMP-2") for d in i.walk())
        ):
            return None
    ret = linkage.get(proc.returning) if proc.returning else None
    if proc.returning and (ret is None or ret.children or ret.category != "NUMERIC" or ret.occurs != 1
                           or ret.symbols() - set("9S") or ret.digits > 9):  # fmt: skip
        return None
    body = text[header.end() :]
    named = [_names_item(body, i.name.upper()) for i in items if i]
    cls = java_class_base(sib) + "Service"
    stub = (f"public class {cls} {{\n    public int handleCall("
            + ", ".join(f"CobolRef<byte[]> a{k}" for k in range(len(items))) + ") {\n        return 0;\n    }\n}\n")  # fmt: skip
    seeded = not _SIBLING_CHAIN
    if seeded:
        _SIBLING_CHAIN.append(
            own
        )  # (the program being translated is the chain's first: a call back into it is refused)
    _SIBLING_CHAIN.append(sib)
    try:
        res = translate(program, copy_dirs, stub, package, estate, project, style, typed, groups, options, sib,
                        strict_copy, layouts, None if COMP5_AUTO.get() else L.COMP5_BIG.get())  # fmt: skip
    except Exception as e:
        return str(e)
    finally:
        del _SIBLING_CHAIN[-2 if seeded else -1 :]
    shapes = [("GROUP" if i.children else i.usage) for i in items if i]
    pointers = [_pointer_offsets(i) for i in items if i]
    return _Contract(res, [i.size for i in items if i], named, ret is not None, shapes, modes, pointers)


# #11114: an LE condition handler's four parameters as ceecond.c passes them: the 12-byte condition token, the 4-byte
# token CEEHDLR copied, the result code (a 4-byte binary: BINARY / COMP / COMP-4, always big-endian, or COMP-5, which the
# port holds in the oracle's order under the CEE* retry, zos_comp5_refusal) and the 12-byte new condition
_LE_HANDLER_SIZES = [12, 4, 4, 12]
_PROC_POINTER = re.compile(
    r"(?i)(?<![\w-])\d\d?\s+([A-Z0-9][\w-]*)\s+(?:USAGE\s+(?:IS\s+)?)?PROCEDURE-POINTER(?![\w-])"
)


def _le_handler_why(c: _Contract) -> str | None:
    """#11114: why a sibling cannot be an LE condition handler SET TO ENTRY (register L8), or None."""
    if "VALUE" in c.modes:
        return "its USING items are BY VALUE, not as LE passes a handler its items"
    pointer = c.shapes[1:2] == ["POINTER"]  # the token handed to CEEHDLR may be an address
    sizes = [12, 8, 4, 12] if pointer else _LE_HANDLER_SIZES
    if c.returns or c.sizes != sizes:
        return "its USING items are not an LE handler's (12, 4 or a POINTER, 4 and 12 bytes, no RETURNING)"
    if c.shapes[2] not in ("BINARY", "COMP-5"):
        return f"its result code is {c.shapes[2]}, not a 4-byte binary item (BINARY, COMP, COMP-4 or COMP-5)"
    return None


def _le_pointers(gen: G.Gen, lines: list, proc) -> None:
    """#11114: the PROCEDURE-POINTER items, each refused (gen.le_ptr_why) when the procedure names it anywhere but as
    the target of SET TO ENTRY or the routine of CEEHDLR / CEEHDLU: its slot holds a handler, never bytes."""
    text = " ".join(ln.text for ln in lines)
    head = re.search(r"(?i)\bPROCEDURE\s+DIVISION\b", text)
    if head is None:
        return
    body = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text[head.end() :])
    stmts = [s for p in proc.paragraphs for s in S.walk(p.body)]
    for name in {m.group(1).upper() for m in _PROC_POINTER.finditer(text[: head.start()])}:
        uses = len(re.findall(rf"(?i)(?<![\w-]){re.escape(name)}(?![\w-])", body))
        known = sum(s.kind == "SETENTRY" and s.data["ptr"] == name for s in stmts)
        known += sum(
            s.kind == "CALL"
            and bool(_targets(gen, s))
            and _targets(gen, s) <= {"CEEHDLR", "CEEHDLU"}  # #11114: a dynamic CALL that can only hold CEEHDLU too
            and bool(s.data["args"])
            and isinstance(s.data["args"][0][1], E.Ref)
            and s.data["args"][0][1].name == name
            for s in stmts
        )
        if uses != known:
            gen.le_ptr_why[name] = (
                f"PROCEDURE-POINTER {name} is used outside SET TO ENTRY and CEEHDLR / CEEHDLU (its bytes are not modelled)"
            )
        else:
            gen.le_proc_ptrs.add(name)


def _le_token_pointers(gen: G.Gen, lines: list, proc) -> None:
    """#11114 (register L8): the items CEEHDLR takes as a token (gen.le_token_ptrs, a POINTER one holds an LE handle).
    In a CICS unit the value says why not: the item is also named outside SET TO ADDRESS OF and CEEHDLR, where the
    handle would reach the CICS pointer lane, which cannot read it."""
    text = " ".join(ln.text for ln in lines)
    head = re.search(r"(?i)\bPROCEDURE\s+DIVISION\b", text)
    if head is None:
        return
    body = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text[head.end() :])
    stmts = [s for p in proc.paragraphs for s in S.walk(p.body)]
    tokens = [
        s.data["args"][1][1].name
        for s in stmts
        if s.kind == "CALL" and s.data.get("program") == "CEEHDLR" and len(s.data.get("args", ())) > 1
        and isinstance(s.data["args"][1][1], E.Ref)
    ]  # fmt: skip
    for name in set(tokens):
        uses = len(re.findall(rf"(?i)(?<![\w-]){re.escape(name)}(?![\w-])", body))
        known = tokens.count(name) + sum(s.kind == "SET-POINTER" and s.data["target"] == name for s in stmts)
        gen.le_token_ptrs[name] = (
            f"the token {name} is a POINTER also used outside SET TO ADDRESS OF and CEEHDLR (an LE handle is no CICS "
            "address)"
            if gen.cics is not None and uses != known
            else None
        )


def _fits(records: list, call: S.Stmt, c: _Contract, anchors: frozenset[str] = frozenset()) -> bool:
    """#5106: whether this CALL passes what the sibling's entry takes: as many items, each BY REFERENCE or BY CONTENT (a
    copy) to a REFERENCE parameter and BY VALUE to a VALUE one (#11114), a BY VALUE item of the parameter's usage and
    length; a table element at a subscript must be elementary and of the parameter's length. Otherwise a whole data
    item at least as long as the sibling's (a shorter one would be read past its end; a longer one is exact, the
    sibling sees its prefix; #11114: a LINKAGE 01 record in `anchors`, re-addressed by SET ADDRESS OF, only names where
    the data starts, so the sibling's length is passed from there and checked at run time), OMITTED only where the sibling never names the item, and RETURNING a whole-number item
    exactly when the sibling returns one."""
    args = call.data["args"]
    if len(args) > len(c.sizes):
        return False
    # #11114 (L8, ASSUMED): a CALL that passes fewer items than the entry takes leaves the trailing ones OMITTED
    # (IBM: undefined; the entry's address of them is NULL), only for REFERENCE items it never names but to test
    if any(c.named[k] or c.modes[k] == "VALUE" for k in range(len(args), len(c.sizes))):
        return False
    for k, (mode, a) in enumerate(args):
        if a is None:
            if c.named[k]:
                return False
            continue
        by_value = c.modes[k] == "VALUE"
        if (mode == "VALUE") != by_value or not isinstance(a, E.Ref) or a.refmod:
            return False
        it = next((x for r in records for x in r.walk() if x.name == a.name), None)
        if it is None or it.redefines or (not a.subscripts and it.occurs != 1):
            return False
        if a.subscripts and (it.children or it.size != c.sizes[k]):
            return False
        if by_value:
            text = c.shapes[k] == "DISPLAY"
            same = it.category == "ALPHANUMERIC" if text else it.usage == c.shapes[k]
            if it.children or it.size != c.sizes[k] or not same:
                return False
            continue
        anchor = a.name in anchors and it.section == "LINKAGE" and it.level == 1
        if it.size < c.sizes[k] and not anchor:
            return False
    ret = call.data.get("returning")
    if (ret is not None) != c.returns:
        return False
    if ret is not None:
        it = next((x for r in records for x in r.walk() if x.name == ret.name), None)
        return it is not None and not (ret.subscripts or ret.refmod) and it.category == "NUMERIC" and not it.children
    return True


def _translate(program: Path, copy_dirs: list[Path], stub: str, package: str, estate: dict[str, str] | None,
               project: Path | None, style: str, typed: bool, excluded: set[str],
               groups: bool = False, options: list[str] | None = None, unit: str | None = None,
               strict_copy: bool = False, layouts: Any = None,
               idiomatic: bool = False, telemetry_counts: dict[str, int] | None = None) -> Result:  # fmt: skip
    # #4467: a COPY the translator resolves otherwise than the engine did refuses the program (CopyDisagrees)
    engine = engine_copies_from_ticket(project, program, strict_copy) if project is not None else None
    # #4462: one program of the source (the first, or `unit`): a nested or batch-compiled program is its own class
    source_lines = program_lines(program, [*copy_dirs, C.COPY], engine)
    lines = program_unit(source_lines, unit)
    # #5106: the other programs of the same source (DBB epscsmrd's EPSCSMRI / O / X): a CALL to one has no service to reach
    units = program_units(source_lines)
    own_name = (unit or units[0].name).upper()
    siblings = {u.name for u in units} - {own_name}
    # #5119 (X56): OS/VS COBOL's BLL cells and SERVICE RELOAD, lowered onto the pointer lane by IBM's own conversion
    lines = drop_unread_docsize(B.lower(lines, str(program)))  # #8331 (X33): a DOCSIZE nothing reads
    records = L.parse(lines)
    laid = None
    if layouts is not None:  # #5649: the engine's layouts, at the translator's POINTER width
        layouts.apply(records, lines)
        laid = {"engine": len(layouts.consumed), "own": len(layouts.own)}  # the records laid out by each
    is_cics = "runTask(CicsTask" in stub
    batch = has_batch(project)
    if is_cics:
        records += eib_records()
        # #7709: IBM's CICS translator adds `01 DFHCOMMAREA PIC X.` to LINKAGE when the program names it and defines none
        # (a COMMAREA-less task: EIBCALEN 0). Only a program that names it gets the record, so no other port moves.
        if not any(r.name == "DFHCOMMAREA" for r in records) and any(
            re.search(r"\bDFHCOMMAREA\b", ln.text, re.I) for ln in lines
        ):
            ca = L.Item(1, "DFHCOMMAREA", "LINKAGE", pic="X")
            L.layout(ca)
            records.append(ca)
    # RETURN-CODE: the special register, S9(4) BINARY
    rc = L.Item(1, "GG-RETURN-CODE", "WORKING-STORAGE", pic="S9(4)", usage="BINARY")
    L.layout(rc)
    records.append(rc)
    # #4462: each INDEXED BY index name, as an item of its own holding the occurrence number it points at (IBM's
    # index holds the displacement; every use the translator reads -- SET, a subscript, SEARCH, a comparison --
    # sees the occurrence number)
    declared = {it.name for r in records for it in r.walk()}
    for ix in [x for r in records for it in r.walk() for x in it.indexed_by]:
        if ix not in declared:
            declared.add(ix)
            # (initially 1, as GnuCOBOL sets it; IBM leaves it undefined until SET / SEARCH)
            idx = L.Item(1, ix, "WORKING-STORAGE", pic="S9(9)", usage="BINARY", values=[("num", Decimal(1))])
            L.layout(idx)
            records.append(idx)
    proc = S.parse(lines)
    bmp = None if is_cics or DLI.entry_pcbs(proc) is not None else DLI.bmp_pcbs(proc)  # #5857: a BMP's EXEC DLI
    if (bmp is not None or is_cics) and DLI.uses_exec(
        x.text for q in proc.paragraphs for x in S.walk(q.body) if x.kind == "EXEC"
    ):  # (#5233: a BMP that only CALLs CBLTDLI has no DIB)
        records += DLI.dib_records()  # #5278: EXEC DLI answers DIBSTAT (det/dli.py)
    # SORT-RETURN: the special register, S9(4) BINARY (IBM: 0 after a successful SORT / MERGE) -- only in a program
    # that sorts, releases or returns, or names it, so no other port's storage changes
    sorts = any(s.kind in ("SORT", "MERGE", "RELEASE", "RETURN") for p in proc.paragraphs for s in S.walk(p.body))
    named = any(re.search(r"\bSORT-RETURN\b", ln.text, re.I) for ln in lines)
    if (sorts or named) and not any(it.name == "SORT-RETURN" for r in records for it in r.walk()):
        srt = L.Item(1, "GG-SORT-RETURN", "WORKING-STORAGE", pic="S9(4)", usage="BINARY")
        L.layout(srt)
        records.append(srt)
    # #7524: JSON-CODE, the special register a JSON statement sets (0 after a success, IBM LR), S9(9) BINARY -- only in a
    # program that names it and has a JSON statement, so no other port's storage changes
    json_stmts = any(s.kind in ("JSONGEN", "JSONPARSE") for p in proc.paragraphs for s in S.walk(p.body))
    if (
        json_stmts
        and any(re.search(r"\bJSON-CODE\b", ln.text, re.I) for ln in lines)
        and not any(it.name == "JSON-CODE" for r in records for it in r.walk())
    ):
        jc = L.Item(1, "GG-JSON-CODE", "WORKING-STORAGE", pic="S9(9)", usage="BINARY")
        L.layout(jc)
        records.append(jc)
    # #7524: JSON-STATUS (PICTURE S9(9) USAGE BINARY VALUE 0, IBM LR), set by a JSON PARSE -- only in a program that has
    # one (IBM does not say JSON GENERATE sets it, so there the name stays unresolved and the port is refused)
    if (
        any(s.kind == "JSONPARSE" for p in proc.paragraphs for s in S.walk(p.body))
        and any(re.search(r"\bJSON-STATUS\b", ln.text, re.I) for ln in lines)
        and not any(it.name == "JSON-STATUS" for r in records for it in r.walk())
    ):
        js = L.Item(1, "GG-JSON-STATUS", "WORKING-STORAGE", pic="S9(9)", usage="BINARY")
        L.layout(js)
        records.append(js)
    # XML-CODE (PICTURE S9(9) USAGE BINARY, IBM LR), set by XML GENERATE / XML PARSE (registers X82 / X83)
    xml_stmts = any(s.kind in ("XMLGEN", "XMLPARSE") for p in proc.paragraphs for s in S.walk(p.body))
    if (
        xml_stmts
        and any(re.search(r"\bXML-CODE\b", ln.text, re.I) for ln in lines)
        and not any(it.name == "XML-CODE" for r in records for it in r.walk())
    ):
        xc = L.Item(1, "GG-XML-CODE", "WORKING-STORAGE", pic="S9(9)", usage="BINARY")
        L.layout(xc)
        records.append(xc)
    # XML-EVENT (PIC X(30), IBM LR) and XML-TEXT (PIC X(256) fixed buffer, register X83), set by XML PARSE
    has_xml_parse = any(s.kind == "XMLPARSE" for p in proc.paragraphs for s in S.walk(p.body))
    if (
        has_xml_parse
        and any(re.search(r"\bXML-EVENT\b", ln.text, re.I) for ln in lines)
        and not any(it.name == "XML-EVENT" for r in records for it in r.walk())
    ):
        xe = L.Item(1, "GG-XML-EVENT", "WORKING-STORAGE", pic="X(30)")
        L.layout(xe)
        records.append(xe)
    if (
        has_xml_parse
        and any(re.search(r"\bXML-TEXT\b", ln.text, re.I) for ln in lines)
        and not any(it.name == "XML-TEXT" for r in records for it in r.walk())
    ):
        xt = L.Item(1, "GG-XML-TEXT", "WORKING-STORAGE", pic="X(256)")
        L.layout(xt)
        records.append(xt)
    svc_m = re.search(r"public class (\w+)", stub)
    if svc_m is None:
        raise ValueError("the stub has no public class")
    service = svc_m.group(1)
    prog = G.Program(unit.upper() if unit else program.stem.upper(), service, package, records, proc)

    # storages: each 01 / 77 that is not a REDEFINES of another; the FD's records share the first one's
    roots: dict[int, L.Item] = {}
    fd_first: dict[str, L.Item] = {}
    for rec in records:
        if rec.record is not None and rec.record is not rec:
            roots[id(rec)] = rec.record
        elif rec.section == "FILE" and rec.fd:
            first = fd_first.setdefault(rec.fd, rec)
            roots[id(rec)] = first
        else:
            roots[id(rec)] = rec
    sizes: dict[int, int] = {}
    for rec in records:
        r = roots[id(rec)]
        sizes[id(r)] = max(sizes.get(id(r), 0), rec.size * rec.occurs)

    plan = jump_plan(proc, records) if style == "structured" else None
    structured = plan is not None
    gen = G.Gen(prog, structured)
    gen.ports = ports_mod.for_program(style == "structured")  # #10906 (`ports`)
    gen.comments = CM.read(program, engine)  # #10815
    if structured:
        gen.pruned_paras = _empty_structured_paras(proc)
        vars(gen).update(vars(plan))  # `guarded` too: perform_call counts each PERFORM
    gen.zos_comp5 = L.COMP5_BIG.get()
    comp5_idle = COMP5_AUTO.get()  # the default switch acts only where a COMP-5 item is held (#7709)
    gen.siblings = siblings
    hc0 = re.search(r"public int handleCall\(([^)]*)\)", stub)
    if hc0:  # #5106: a sibling's byte items, whose ADDRESS OF is NULL when the caller passed OMITTED
        kinds = [p.strip().rsplit(" ", 1)[0] for p in hc0.group(1).split(",") if p.strip()]
        gen.entry_items = {
            u: k
            for k, u in enumerate(x for x in proc.using if x != "BY")
            if k < len(kinds) and kinds[k] == "CobolRef<byte[]>"
        }
    gen.write_only_pointers = write_only_pointers(records, proc)
    gen.overlaid_pointers = overlaid_pointers(records)
    gen.pointer_views = pointer_views(records)
    gen.pointer_view_of = pointer_view_of(records)
    gen.pointer_byte_view_of = pointer_byte_view_of(records)
    # #4270: a floating-point expression under ARITH(EXTEND) is extended-precision HFP, refused (Gen.fnum)
    gen.arith_extend = arith_extend(program, options, engine.page(program) if engine is not None else None)
    # #4271: every COMP-1 / COMP-2 item's bytes, by storage, for the refusal of byte uses that overlap one
    for rec in records:
        gen.root_of[id(rec)] = id(roots[id(rec)])
        for it in rec.walk():
            if it.category == "FLOAT":
                gen.float_extents.setdefault(id(roots[id(rec)]), []).append((it, *G._extents(it)))
            elif it.usage == "COMP-5" and it.size > 1 and rec.name.upper() == "SQLCA":
                # #7646: the SQLCA's fields follow the order (DetSql); a read of its BYTES (STRING SQLERRM OF SQLCA) sees it
                gen.sqlca_extents.setdefault(id(roots[id(rec)]), []).append((it, *G._extents(it)))
            elif it.usage == "COMP-5" and it.size > 1 and rec.name.upper() != "SQLCA" and not L.COMP5_BIG.get():
                # #4271 (C7): its bytes are the oracle's order, not z/OS's. Not the SQLCA: the SQL lane hands the whole
                # group to DetSql, which sets its fields as numbers (a program that MOVEs it as bytes: sibling gap)
                gen.comp5_extents.setdefault(id(roots[id(rec)]), []).append((it, *G._extents(it)))
            elif it.usage == "COMP-5" and it.size > 1 and rec.name.upper() != "SQLCA":
                gen.comp5_held.setdefault(id(roots[id(rec)]), []).append((it, *G._extents(it)))
    if SQLCA_HOLD.get():  # the SQLCA's COMP-5 items are held too: its bytes are z/OS's (#7646)
        for root_id, held in gen.sqlca_extents.items():
            gen.comp5_held.setdefault(root_id, []).extend(held)
    if comp5_idle and not gen.comp5_held:
        gen.zos_comp5 = False  # #7709: the default acts only where a COMP-5 item is held; the SQLCA's order follows it
    lift_reasons_by_id: dict[int, str] = {}
    view_members: dict[int, list[str]] = {}  # proto `variants`: the typed items a view's class declares
    if typed:
        gen.sync_groups = groups
        used = used_words(lines, records)
        entered = "public int handleCall(" in stub
        gen.lifted, lift_reasons_by_id = liftable_with_reasons(
            records, excluded | {"GG-SORT-RETURN"}, rc, used, entered
        )
        gen.alias_of = redefines_aliases(records, used, gen.lifted)
        gen.variant = record_variants(records, used, entered)
        gen.variant_views = {}
        gen.variant_target = {id(r): r for r in records if any(f == id(r) for f, _k in gen.variant.values())}
        for rec in records:
            if id(rec) in gen.variant:
                fam, k = gen.variant[id(rec)]
                gen.variant_views.setdefault(fam, {})[k] = rec
                st = _storage_name(roots[id(rec)])
                for x in rec.walk():
                    if id(x) in gen.lifted:  # a typed item's bytes, for a statement that uses them (family released)
                        gen.variant_bytes[id(x)] = gen.factory(x, st, str(x.offset))
        view_members = qualify_view_items(gen)
    gen.alphabets, gen.program_collating = alphabets(lines)
    _pcs_figuratives(records, gen)
    gen.copy_dirs = [program.parent, *copy_dirs, C.COPY]
    # #4893: IMS enters it at ENTRY 'DLITCBL'; #5857: a BMP with EXEC DLI is entered by USING its I/O PCB and DB PCBs
    gen.dli_pcbs = bmp if bmp is not None else (None if is_cics else DLI.entry_pcbs(proc))  # (det/dli.py)
    gen.engine = engine
    gen.java_root = (project / "src/main/java") if project is not None else None
    gen.clock = "clock.currentDate()" if batch else "Funcs.currentDate(java.time.LocalDateTime.now())"
    if is_cics:
        if project is None:
            raise ValueError("a CICS program needs the generated project")
        gen.cics = C.Cics(gen, C.Generated(project, stub), package)
        gen.cics.region = C.region_page(engine.page(program) if engine is not None else None)  # #4528
        # #4414: HANDLE AID / PUSH HANDLE anywhere in the program, before its input commands are translated
        execs = [s.text for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "EXEC"]
        gen.cics.handle_aid = any(re.match(r"(?is)\A\s*EXEC\s+CICS\s+HANDLE\s+AID\b", t) for t in execs)
        gen.cics.handle_abend = any(re.match(r"(?is)\A\s*EXEC\s+CICS\s+HANDLE\s+ABEND\b", t) for t in execs)
        gen.cics.push_handle = any(re.match(r"(?is)\A\s*EXEC\s+CICS\s+(PUSH|POP)\s+HANDLE\b", t) for t in execs)
        # #5126 (X64): EIBDS is set by a file control command only in a program that reads it (a port that never does
        # keeps its text)
        plain = [s.text for p in proc.paragraphs for s in S.walk(p.body) if s.kind != "EXEC"]
        gen.cics.eibds_read = C.reads_eibds(plain)
        gen.cics.eibrcode_read = C.reads_eibrcode(plain)  # (#5126, X64: a file command then states a planned rcode)
    if gen.cics is not None:
        gen.dto_codecs = gen.cics
    elif project is not None:
        gen.dto_codecs_factory = lambda: C.Cics(gen, C.Generated(project, stub), package)
    if any(re.match(r"(?is)\A\s*EXEC\s+SQL\b", s.text) for p in proc.paragraphs for s in S.walk(p.body)
           if s.kind == "EXEC"):  # fmt: skip
        from gitgalaxy.tools.cobol_to_java.det.sql import Sql

        gen.sql = Sql(gen, prog.name, gen.java_root, "\n".join(ln.text for ln in lines))
        gen.sql.scan_whenever([s for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "EXEC"])  # #4269
    repos = stub_files(stub)
    imports = stub_imports(stub)
    # programs this one CALLs that have a service: the stub's ObjectProvider<XService> ... .handleCall(
    providers = []
    inferred: list[str] = []

    def callee_types(cls: str) -> list[str]:
        """The CALLed service's handleCall parameter types, from the estate (a contract DTO for a group item)."""
        svc = next(project.glob(f"src/main/java/**/service/{cls}Service.java"), None) if project is not None else None
        hc = re.search(r"public int handleCall\(([^)]*)\)", svc.read_text(encoding="utf-8")) if svc else None
        return [x.strip().rsplit(" ", 1)[0] for x in hc.group(1).split(",") if x.strip()] if hc else []

    for m in re.finditer(r"private final ObjectProvider<(\w+)Service> (\w+);", stub):
        if re.search(rf"\b{m.group(2)}\.getObject\(\)\.handleCall\(", stub):
            gen.callees[m.group(1).upper()] = m.group(2)
            gen.callee_types[m.group(1).upper()] = callee_types(m.group(1))
            providers.append((f"ObjectProvider<{m.group(1)}Service>", m.group(2)))
    # a CALLed program the stub does not wire (the CALL sits in a procedure copybook): its service in the estate,
    # when it has the CALL entry
    calls = [s for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "CALL"]
    called = {
        n for s in calls for n in _targets(gen, s)
    }  # (#4736: a CALL identifier's names; else refused at the statement)
    if project is not None:
        for prog_name in sorted(called - set(gen.callees)):
            from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

            cls = java_class_base(prog_name)
            svc = next(project.glob(f"src/main/java/**/service/{cls}Service.java"), None)
            if svc is not None and "public int handleCall(" in svc.read_text(encoding="utf-8"):
                field = cls[0].lower() + cls[1:] + "Service"
                gen.callees[prog_name] = field
                gen.callee_types[prog_name] = callee_types(cls)
                providers.append((f"ObjectProvider<{cls}Service>", field))
                inferred.append(f"CALL {prog_name} -> {cls}Service.handleCall: the estate's service for it")
    # #5106: a CALLed program of this same source: its own service, translated here from a stub the forge never made
    siblings_out: list[Result] = []
    sib_done: set[str] = set()
    # #11114: SET p TO ENTRY 'NAME' takes a handler-shaped sibling as an LE condition handler (register L8, ASSUMED)
    entries = {s.data["target"] for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "SETENTRY"}
    _le_pointers(gen, lines, proc)
    _le_token_pointers(gen, lines, proc)
    gen.le_labelled = sum((s.data.get("program") or "").startswith("GGCLESRP") for p in proc.paragraphs
                          for s in S.walk(p.body) if s.kind == "CALL")  # fmt: skip
    gen.le_registers = any(s.data.get("program") == "CEEHDLR" for p in proc.paragraphs for s in S.walk(p.body)
                           if s.kind == "CALL")  # fmt: skip
    for s in (s for p in proc.paragraphs for s in S.walk(p.body) if s.kind == "SETENTRY"):
        gen.le_setentry.setdefault(s.data["ptr"], set()).add(s.data["target"])
    if siblings:
        for sib in sorted(((called | entries) & siblings) - set(gen.callees)):
            done = _sibling_service(sib, source_lines, program, copy_dirs, package, estate, project, style, typed,
                                    groups, options, strict_copy, own_name, layouts)  # fmt: skip
            if done is None or isinstance(done, str):
                if done:
                    gen.sibling_why[sib] = done
                if sib in entries:
                    gen.le_entry_why[sib] = (
                        f"the sibling program is refused ({done})" if done
                        else "the sibling program's USING items are not ones the entry takes (OCCURS DEPENDING ON, a float ...)"
                    )  # fmt: skip
                continue  # (refused at the CALL, by name)
            if sib in entries:
                why = _le_handler_why(done)
                if why:
                    gen.le_entry_why[sib] = f"the sibling program {sib}: {why}"
                    if sib not in called:
                        continue
            res = done.res
            gen.sibling_counts[sib] = len(done.sizes)
            anchors = frozenset(s.data["record"].upper() for p in proc.paragraphs for s in S.walk(p.body)
                                if s.kind == "SET-ADDRESS")  # fmt: skip
            if not all(_fits(records, c, done, anchors) for c in calls if sib in _targets(gen, c)):
                continue  # a CALL that does not pass the sibling's contract: refused at the CALL, by name
            # #11114: a record with POINTERs crosses as a copy, checked against DetMvs's handles: a CICS task's pointers
            # are not those, so its CALL stays refused
            by_ref = any(p and m == "REFERENCE" for p, m in zip(done.pointers, done.modes, strict=True))
            if gen.cics is not None and sib not in entries and by_ref and any(sib in _targets(gen, c) for c in calls):
                continue
            fld = res.service[0].lower() + res.service[1:]
            gen.callees[sib] = fld
            gen.callee_types[sib] = ["CobolRef<byte[]>"] * len(done.sizes)
            gen.callee_returns[sib] = done.returns
            gen.callee_sizes[sib] = done.sizes
            gen.callee_modes[sib] = done.modes
            gen.callee_pointers[sib] = done.pointers
            gen.anchor_records = anchors
            if sib in entries and sib not in gen.le_entry_why:
                gen.le_entries[sib] = fld
                if done.shapes[1] == "POINTER":
                    gen.le_entry_pointer.add(sib)
                if done.shapes[2] == "BINARY" or "ZOS_COMP5=true" in res.stats.get("profile_fingerprint", ""):
                    gen.le_entry_big.add(sib)  # its result_code is held big-endian, as LE reads it on z/OS
            providers.append((f"ObjectProvider<{res.service}>", fld))
            siblings_out += [res, *res.extra]
            sib_done.add(sib)
            res.extra = []
            inferred.append(f"CALL {sib} -> {res.service}.handleCall: the sibling program of this source")
    if gen.zos_comp5:
        why = zos_comp5_refusal(gen, proc, calls, sib_done)
        if why:
            raise ValueError(f"COMP-5 held big-endian (zos_comp5): {why}")
    file_decls, file_inits, ctor_repos = [], [], []
    fds = fd_entries(lines)
    for fc in file_control(lines):
        fd = G.FileDef(fc["select"], fc["assign"], fc["organization"], fc["access"], fc["status"],
                       " ".join(fc["record_key"]) if fc["record_key"] else None)  # fmt: skip
        fd.fd = fc["select"]
        fd.relative_key = fc["relative_key"]
        recs = [r for r in records if r.section == "FILE" and r.fd == fc["select"]]
        if not recs:
            # the FD names the file by its SELECT name: match FD entries
            recs = [r for r in records if r.section == "FILE" and (r.fd or "").upper() == fc["select"]]
        if recs:
            fd.record = recs[0]
            fd.fd = recs[0].fd
        prog.files[fc["select"]] = fd
        if fds.get((fd.fd or fd.select).upper(), {}).get("sd"):
            # a sort file: no dataset, only SORT / MERGE / RELEASE / RETURN, through the active Sort
            fd.sort = True
            fd.why = "a sort file (SD): SORT / MERGE / RELEASE / RETURN only"
            if fd.record is not None:
                lengths = {r.size for r in records if r.section == "FILE" and r.fd == fd.fd}
                fd.sort_length, fd.sort_min_length = max(lengths), min(lengths)
            file_decls.append(f"    private Sort sort_{G.jname(fd.select)};")
            continue
        if fd.record is None:
            fd.why = "no FD record"
            continue
        if fc["record_key"]:
            try:
                fd.key_item = gen.resolve(
                    E.Ref(fc["record_key"][0], [q for q in fc["record_key"][1:] if q not in ("OF", "IN")])
                )
            except G.Untranslatable:
                fd.key_item = None
        # #4804: IBM (Enterprise COBOL Language Reference, RECORD KEY clause) requires a RECORD KEY / ALTERNATE RECORD
        # KEY item to be defined in a record description entry of that file; refused by name, never translated
        outside = _keys_outside_record(gen, fd, fc, records)
        if outside:
            fd.why = f"{outside} is not defined in a record of file {fd.select} (IBM: a key item is in the file's own record)"
            fd.key_item = None
            continue
        if not batch:
            fd.why = "the generated project has no batch package (CobolFiles) to run files through"
            continue
        storage = _storage_name(roots[id(fd.record)])
        v = G.jname(fd.select)
        reclen = sizes[id(roots[id(fd.record)])]
        clauses = fds.get((fd.fd or fd.select).upper(), {})
        varying = clauses.get("varying")
        # #4891: a CALLed program's DDs are those of the step that is running it, not the list it was built with
        step_dds = "datasets.bound(dds)" if re.search(r"public int handleCall\(", stub) else "dds"
        ksds_bounds = (
            None  # #11410: a variable-length KSDS (RECORD VARYING min TO max), kept as entities at the largest size
        )
        if varying is not None or clauses.get("mode_v"):
            # variable-length records: written at the DEPENDING ON item's length, framed as GnuCOBOL frames them
            if fd.organization not in ("SEQUENTIAL", "INDEXED") or varying is None or varying["depending"] is None:
                fd.why = ("variable-length records without RECORD VARYING ... DEPENDING ON" if fd.organization in
                          ("SEQUENTIAL", "INDEXED") else f"variable-length records, ORGANIZATION {fd.organization}")  # fmt: skip
                continue
            fd.varying = varying
            if fd.organization == "INDEXED":
                ksds_bounds = (varying["min"] or 1, varying["max"] or reclen)
            else:
                file_decls.append(f"    private DetFiles.DetFile {v};")
                fd.handle = (f"new DetFiles.VarSequential(files, {G.jstr(fd.dd)}, () -> datasets.path(dd({step_dds}, "
                             f"{G.jstr(fd.dd)})), {storage}, 0, {varying['min'] or 1}, {varying['max'] or reclen})")  # fmt: skip
                file_inits.append(f"        {v} = {fd.handle};")
                continue
        file_decls.append(f"    private DetFiles.DetFile {v};")
        if fd.organization in ("SEQUENTIAL", "LINE"):
            fd.handle = (f"new DetFiles.Sequential(files, {G.jstr(fd.dd)}, () -> datasets.path(dd({step_dds}, {G.jstr(fd.dd)})), "
                         f"{storage}, 0, {reclen})")  # fmt: skip
        elif fd.organization == "INDEXED":
            repo = repos.get(fd.select)
            if repo is None and estate and fd.dd in estate:
                repo = estate[fd.dd]  # the DD's dataset's repository elsewhere in the estate
                inferred.append(f"{fd.select} (DD {fd.dd}) -> {repo}: the dataset other jobs bind {fd.dd} to")
            if repo is None or fd.key_item is None:
                fd.why = (
                    "no repository for this file in the generated project" if repo is None else "no RECORD KEY item"
                )
                if _record_io(proc, fd, records):
                    continue
                # opened and closed, never read or written: its OPEN / CLOSE statuses are all the program sees
                fd.handle = f"new DetFiles.Unbound(files, {G.jstr(fd.dd)})"
                inferred.append(f"{fd.select}: no store bound; the program only opens and closes it")
                file_inits.append(f"        {v} = {fd.handle};")
                continue
            repo_cls = repo[0].upper() + repo[1:]
            entity = repo_cls[: -len("Repository")]
            fd.entity, fd.repository = entity, repo
            alternates = _alternate_keys(gen, fc)
            ctor_repos.append((repo_cls, repo))
            fd.handle = (f"new DetFiles.Indexed<{entity}>(files, {G.jstr(fd.dd)}, {storage}, 0, {reclen}, "
                         f"{fd.key_item.offset}, {fd.key_item.size}, {repo}::findAll, e -> e.toRecord(CS), "
                         f"b -> {entity}.fromRecord(b, CS), {repo}::save, CS)"
                + gen.find_by_id(entity, repo) + alternates
                + (".withSequentialRewrite()" if str(fc["access"]).upper() == "SEQUENTIAL" else "")
                + (f".withVarying({ksds_bounds[0]}, {ksds_bounds[1]}, {str(fc['access'] == 'SEQUENTIAL').lower()})" if ksds_bounds else ""))  # fmt: skip
        elif (
            fd.organization == "RELATIVE"
            and fd.relative_key is not None
            and fd.access in ("RANDOM", "DYNAMIC", "SEQUENTIAL")
        ):
            # #11410: a slot table over the dataset, read and written by the RELATIVE KEY item's value
            try:
                key_digits = gen.resolve(E.Ref(fd.relative_key[0], fd.relative_key[1:])).digits
            except G.Untranslatable:
                key_digits = 0
            fd.handle = (f"new DetFiles.Relative(files, {G.jstr(fd.dd)}, () -> datasets.path(dd({step_dds}, "
                         f"{G.jstr(fd.dd)})), {storage}, 0, {reclen})"
                         + (f".withKeyDigits({key_digits})" if key_digits else ""))  # fmt: skip
        else:
            fd.why = f"ORGANIZATION {fd.organization}" + (
                " ACCESS " + fd.access if fd.organization == "RELATIVE" else ""
            )
            continue
        file_inits.append(f"        {v} = {fd.handle};")

    # paragraphs
    para_code = []
    for i, p in enumerate(proc.paragraphs):
        gen.cur = i
        body = [x.replace("__PACKAGE__", package) for x in gen.paragraph(p, "        ")]
        notes = "".join(f"    // {c}".rstrip() + "\n" for c in gen.comments.for_paragraph(p.line, p.name))  # #10815
        if i in gen.again:  # det/loops.py: a GO TO back to its start is `continue again`
            body = ["        again: while (true) {", *("    " + x for x in body), "            break;", "        }"]
        if structured:
            para_code.append(
                f"{notes}    /** {p.name}. */\n    private void {gen.method(i)}() {{\n" + "\n".join(body) + "\n    }\n"
            )
        else:
            para_code.append(f"{notes}    /** {p.name}. */\n    private int p{i}() {{\n" + "\n".join(body) +
                             f"\n        return {i + 1};\n    }}\n")  # fmt: skip

    # #10905: a view's number no statement reads or sets gains nothing typed, and would release its family: bytes
    for x in [x for views in gen.variant_views.values() for v in views.values() for x in v.walk()]:
        if gen.lifted.get(id(x)) == "NUM" and id(x) not in gen.view_named:
            gen.violate(x)

    if gen.violations:  # a lifted item used through its bytes: translate again without lifting it
        raise G.LiftViolation(gen.violations)

    # a LINKed program's COMMAREA storage is its caller's: as long as the longest record a caller may pass (GenApp's
    # LGSTSQ declares 90 bytes, its callers pass their 99-byte error message, and the DTO fills all 99)
    if gen.cics is not None:
        dfh = next((r for r in records if r.section == "LINKAGE" and r.name == "DFHCOMMAREA"), None)
        if dfh is not None:
            classes = [x for x in dict.fromkeys([gen.cics.gp.contract, *gen.cics.gp.records.values()]) if x]
            longest = max([_dto_size(gen.cics.gp, c) for c in classes], default=0)
            sizes[id(roots[id(dfh)])] = max(sizes.get(id(roots[id(dfh)]), 0), longest)
    # fields (after the paragraphs: gen.ids is complete from the start; the constants come from the statements)
    storages: list[tuple[str, str]] = []
    comp_sqlca: list[str] = []  # #8121: a SQLCA declared COMP (IBM's copybook), not the COMP-5 stand-in
    seen = set()
    fillers = 0
    # a typed 01 item an alias shares, or a statement syncs (#10822): its bytes are used
    aliased = {id(g) for g in gen.alias_of.values()} | set(gen.synced)
    for rec in records:
        r = roots[id(rec)]
        if id(r) in seen or (
            id(r) in gen.lifted and id(r) not in aliased
        ):  # a lifted item is a typed field, not storage
            continue
        seen.add(id(r))
        if r.name.upper() == "FILLER" and r.section != "FILE":
            # #4767 (zECS ZECS001 declares `01 FILLER.` four times): no reference can name a FILLER, so unlike a repeated
            # real name nothing is ambiguous -- each group's named children are reached through their own storage
            fillers += 1
            if fillers > 1:
                r.storage_alias = f"FILLER_{r.line}"
        img = L.image(r) if r.section != "FILE" else b" " * sizes[id(r)]
        img = img.ljust(sizes[id(r)], b"\x00" if r.section != "FILE" else b" ")
        name = _storage_name(r)
        if any(n == name for n, _ in storages):
            # #4952: a second 01 of the same name (CBSA CRECUST declares HIGHEST-CUST-NUMBER twice). An unqualified
            # reference to it is ambiguous, so a program that compiles never names it: an elementary one is not
            # emitted (it would redeclare the Java field); a group's children would bind to the wrong storage.
            if r.children:
                raise ValueError(f"line {r.line}: a second 01 group named {r.name}: its items cannot be told apart")
            continue
        storages.append((name, base64.b64encode(img).decode("ascii")))
        if r.name.upper() == "SQLCA" and any(i.name.upper() == "SQLCODE" and i.usage != "COMP-5" for i in r.walk()):
            comp_sqlca.append(name)
    gen.comp_sqlca = bool(comp_sqlca)
    field_lines, inits = [], []
    local = [r for r in records if r.section == "LOCAL-STORAGE"]
    local_inits: list[str] = []
    field_notes: dict[str, list[str]] = {}  # #10815: a field's id -> the comments before its item
    lifted_decls: list[str] = []
    sync_methods = sync_code(gen, records, roots)
    if gen.skips:  # jumps: the GO TO a paragraph left with, for the call sequence to skip to (Gen.sequence)
        lifted_decls.append("    private int goTo = -1;")
        inits.append("        goTo = -1;")
    for rec in records:
        if not any(id(it) in gen.lifted for it in rec.walk()):
            continue
        image = L.image(rec)
        first_init = len(inits)
        for it in rec.walk():
            kind = gen.lifted.get(id(it))
            if kind is None:
                continue
            name = gen.ids[id(it)]
            img = image[it.offset : it.offset + it.size]
            item_notes = [f"    // {c}".rstrip() for c in gen.comments.for_item(it)]  # #10815
            if id(it) in view_members:  # declared by its view's class (variant_code); its VALUE is set here
                view_members[id(it)] = item_notes
            else:
                lifted_decls += item_notes
            if kind == "X":
                if id(it) not in view_members:
                    lifted_decls.append(f"    private String {name};  // {it.name} PIC {it.pic}")
                inits.append(f"        {name} = {G.jstr(img.decode('latin-1'))};")
            elif kind == "NUM":  # the VALUE's number (a numeric item lifted holds numbers only)
                value = L.decode_number(it, img)
                if id(it) not in view_members:
                    lifted_decls.append(f"    private BigDecimal {name};  // {it.name} PIC {it.pic} {it.usage}")
                number = "null" if value is None else f'new BigDecimal("{value}")'  # (None: a variant view only)
                if id(it) in view_members and value is not None:  # its bytes are the image: encode() leaves them
                    number = f"{name}_read = {number}"
                inits.append(f"        {name} = {number};")
            else:
                ivalue = int.from_bytes(img, L.comp5_order() if it.usage == "COMP-5" else "big", signed=it.signed)
                if id(it) not in view_members:
                    lifted_decls.append(f"    private long {name};  // {it.name} PIC {it.pic} {it.usage}")
                inits.append(f"        {name} = {ivalue}L;")
        if rec.section == "LOCAL-STORAGE":
            local_inits += inits[first_init:]
    view_decls, view_methods, view_inits, view_forms = variant_code(gen, roots, view_members)
    lifted_decls += view_decls
    sync_methods += view_methods
    inits += view_inits
    for rec in records:
        if id(rec) in gen.lifted:
            continue
        st = _storage_name(roots[id(rec)])
        for it in rec.walk():
            fid = gen.ids.get(id(it))
            if fid is None or id(it) in gen.lifted:
                continue
            if it.usage == "INDEX":  # #4270: a POINTER has a Field over its bytes (SET ... TO NULL, SET p TO q)
                continue
            try:
                field_lines.append(f"        {fid} = {gen.factory(it, st, str(it.offset))};")
            except G.Untranslatable:
                continue
            if fid not in field_notes:
                field_notes[fid] = gen.comments.for_item(it)
        for it in L.runtime_init(rec):
            fid = gen.ids.get(id(it))
            if fid:
                line = f"        Cobol.moveFigurative(Figurative.ZEROS, {fid}, CS);"
                inits.append(line)
                if rec.section == "LOCAL-STORAGE":
                    local_inits.append(line)

    # #11114: IBM allocates LOCAL-STORAGE on each invocation and sets its VALUE items again (LR, LOCAL-STORAGE SECTION)
    local_names = {_storage_name(roots[id(r)]) for r in local}
    fresh = [n for n, _ in storages if n in local_names]
    local_reset = [
        *([f"        {n}.unalias();" for n in fresh] if gen.uses_set_address else []),
        *[f"        System.arraycopy(IMAGE_{n}, 0, {n}.bytes, 0, IMAGE_{n}.length);" for n in fresh],
        *[f"        DetSql.sqlcaBigEndian({n});" for n in comp_sqlca if n in local_names],
        *local_inits,
    ]

    linkage = [r for r in records if r.section == "LINKAGE" and r.level == 1]
    extra_imports: list[str] = []
    using = [u for u in proc.using if u != "BY"]
    parm_code = []
    if isinstance(gen.dli_pcbs, DLI.BmpPcbs):  # #5857: the I/O PCB first (CMPAT=YES), then the DB PCBs
        names = [gen.dli_pcbs.io, *gen.dli_pcbs]
        parm_code = [f"        DetDli.enterBmp({', '.join(gen.field_expr(E.Ref(n)) for n in names)});"]
        extra_imports.append(f"{package}.cobolrt.dli.DetDli")
    elif gen.dli_pcbs is not None:  # #4893: IMS passes the PSB's PCBs, no PARM (DFSRRC00's PARM is IMS's own)
        parm_code = [f"        DetDli.enter({', '.join(gen.field_expr(E.Ref(n)) for n in gen.dli_pcbs)});"]
        extra_imports.append(f"{package}.cobolrt.dli.DetDli")
    elif using:
        u0 = next((r for r in linkage if r.name == using[0]), None)
        if u0 is not None:
            st = _storage_name(roots[id(u0)])
            # the PARM: a halfword length and the text (z/OS: the job step's PARM= string)
            parm_code = [
                '        byte[] parmText = (parm == null ? "" : parm).getBytes(CS);',
                f"        {st}.bytes[0] = (byte) (parmText.length >> 8);",
                f"        {st}.bytes[1] = (byte) parmText.length;",
                f"        System.arraycopy(parmText, 0, {st}.bytes, 2, Math.min(parmText.length, {st}.bytes.length - 2));",
            ]
            if program.stem.lower() in _RAW_LINKAGE_PROGRAMS:  # #11412: the record is passed whole
                copies: list[str] = []
                for k, name in enumerate(using):
                    raw_rec = next((x for x in linkage if x.name == name), None)
                    if raw_rec is None:
                        continue
                    bs = f"{_storage_name(roots[id(raw_rec)])}.bytes"
                    copies += [
                        f"            if (rawRecs.length > {k}) {{",
                        f"                byte[] raw{k} = java.util.HexFormat.of().parseHex(rawRecs[{k}]);",
                        f"                System.arraycopy(raw{k}, 0, {bs}, 0, Math.min(raw{k}.length, {bs}.length));",
                        "            }",
                    ]
                parm_code = [
                    '        if (parm != null && parm.startsWith("hex:")) {  // raw LINKAGE images (MQTMC2), no length',
                    '            String[] rawRecs = parm.substring(4).split("[|]");',
                    *copies,
                    "        } else {",
                    *("    " + line for line in parm_code),
                    "        }",
                ]

    # the CALL entry: the stub's handleCall signature -- a CobolRef<String> the text of a PIC X USING item, a
    # contract DTO (the call forge's type for a group USING item, IBM DBB EPSNBRVL's EPS-NUMBER-VALIDATION) carried
    # in and out of the item's storage by the COMMAREA codec a LINK uses (det/cics.py): BY REFERENCE, the caller's
    # object is filled with what the program left
    call_entry: list[str] = []
    call_codecs: list[str] = []
    hc = re.search(r"public int handleCall\(([^)]*)\)", stub)
    ret_item = next((r for r in linkage if r.name == proc.returning), None)  # #5106: the item a sibling returns
    if hc:
        params = [p.strip() for p in hc.group(1).split(",") if p.strip()]
        signature = ", ".join(f"{p.rsplit(' ', 1)[0]} arg{k + 1}" for k, p in enumerate(params))
        body_in: list[str] | None = None
        ins: list[str] = []
        body_out: list[str] = []
        # #4778: the items' bytes, when the caller passed them too (withCallAreas): each item's storage is its caller's
        # bytes -- every byte of the record, those no DTO property names (a FILLER, a table's occurrences past the
        # first) too -- and what the program leaves there goes back to them, BY REFERENCE
        areas_in: list[str] = []
        areas_out: list[str] = []
        for k, prm in enumerate(params):
            typ, _ = prm.rsplit(" ", 1)
            name = f"arg{k + 1}"  # the stub's own names may be a field's (LS-DATE -> lsDate): only the type matters
            item = next((r for r in linkage if k < len(using) and r.name == using[k]), None)
            if item is None:
                break
            f = gen.ids[id(item)]
            span = f"Math.min(areas[{k}].length, {f}.length())"
            areas_in.append(f"            System.arraycopy(areas[{k}], 0, {f}.storage().bytes, {f}.offset(), {span});")
            areas_out.append(f"            System.arraycopy({f}.storage().bytes, {f}.offset(), areas[{k}], 0, {span});")
            if typ == "CobolRef<byte[]>":  # #5106: a sibling's item, its bytes (an OMITTED item is a null ref)
                ins.append(f"        if ({name} != null && {name}.get() != null) {{")
                ins.append(
                    f"            System.arraycopy({name}.get(), 0, {f}.storage().bytes, {f}.offset(), "
                    f"Math.min({name}.get().length, {f}.length()));"
                )
                ins.append("        }")
                body_out.append(f"        if ({name} != null) {{")
                body_out.append(
                    f"            {name}.set(java.util.Arrays.copyOfRange({f}.storage().bytes, {f}.offset(), "
                    f"{f}.offset() + {f}.length()));"
                )
                body_out.append("        }")
                continue
            if typ == "CobolRef<String>":
                ins.append(f'        Cobol.move({name}.get() == null ? "" : {name}.get(), {f}, CS);')
                body_out.append(f"        {name}.set(Cobol.text({f}, CS));")
                continue
            if project is None or not re.fullmatch(r"[A-Z]\w*", typ):
                break
            try:
                cls = gen.codec_for(typ)
            except G.Untranslatable:
                break
            ins.append(f"        in_{cls}({name}, {f}.storage(), {f}.offset());")
            body_out.append(f"        fill_{cls}({name}, {f}.storage(), {f}.offset());")
        else:
            # the bytes, when passed, are the items (the objects carry only what their DTOs name); else the objects
            body_in = ["        byte[][] areas = callAreas;", "        callAreas = null;", "        if (areas != null) {",
                       *areas_in, "        } else {", *("    " + x for x in ins), "        }"]  # fmt: skip
            # #7485: the areas' bytes first -- fill_ reads signed DISPLAY fields (PUT_SIGN) and would rewrite one the
            # program never touched in the storage the caller gets back
            body_out = ["        if (areas != null) {", *areas_out, "        }", *body_out]

        if body_in is None:
            call_entry = [
                f"    public int handleCall({signature}) {{",
                '        throw new Hole("the CALL entry\'s parameters are not CobolRef<String>");',
                "    }",
                "",
            ]
        else:
            present = [f"        present = new boolean[] {{{', '.join(f'arg{k + 1} != null' for k in range(len(params)))}}};"] if gen.entry_tested else []  # fmt: skip
            call_entry = ["    private boolean[] present = new boolean[0];  // #5106: which USING items the caller passed (not OMITTED)", ""] if gen.entry_tested else []  # fmt: skip
            call_entry += ["    private byte[][] callAreas;  // #4778: the next handleCall's items as bytes (withCallAreas)", "",
                          "    /** #4778: the next handleCall's USING items as their caller's bytes too, one array per item, BY",
                          "     *  REFERENCE: the program runs over them -- every byte, those no DTO property names too -- and leaves",
                          "     *  its result there as well as in the objects. */",
                          "    public void withCallAreas(byte[]... areas) {", "        this.callAreas = areas;", "    }", "",
                          f"    public int handleCall({signature}) {{", *present, *local_reset, *body_in,
                          "        try {", f"            {'runAll()' if gen.structured else f'perform(0, {len(proc.paragraphs) - 1})'};",
                          "        } catch (Goback g) {", "            // GOBACK", "        }", *body_out,
                          f"        return Cobol.num({gen.ids[id(ret_item or rc)]}, CS).intValue();", "    }", ""]  # fmt: skip
        if "CobolRef" in hc.group(1):
            imports.setdefault("CobolRef", f"{package}.call.CobolRef")
            extra_imports.append(imports["CobolRef"])

    if gen.dto_codecs is not None and gen.dto_codecs is not gen.cics:
        for code in gen.dto_codecs.codecs.values():
            call_codecs += code
        if gen.dto_codecs.codecs:
            extra_imports.append(f"{package}.dto.contract.*")
    if providers:
        ctor_repos += providers
        extra_imports.append("org.springframework.beans.factory.ObjectProvider")
        # CobolRef only where a CALL passes text: a callee taking DTOs only has no `call` package in the estate
        if any(
            not ts or any(t.startswith("CobolRef<") for t in ts)
            for ts in (gen.callee_types.get(p, []) for p in gen.callees)
        ):
            extra_imports.append(f"{package}.call.CobolRef")
    if not is_cics and any(gen.id_methods.values()):
        extra_imports.append(f"{package}.entity.vsam.*")  # an entity's composite id class, for findById
    cics_members: list[str] = []
    cics_entry: list[str] = []
    if is_cics:
        if gen.cics is None:
            raise ValueError("a CICS program has no CICS translator")
        cics_members, cics_entry = _cics_parts(gen, records, roots, proc, stub)
        inferred += gen.cics.gp.inferred
        ctor_repos += list(gen.cics.repos.items())
        # the codecs added constants: none (they use their own literals)

    if any(f.sort for f in prog.files.values()) or gen.pcs_used or gen.sorts_table:
        extra_imports.append(f"{package}.cobolrt.Sort")
    if gen.uses_mvs:  # #5856 (A2): the z/OS control blocks a batch pointer addresses
        extra_imports.append(f"{package}.cobolrt.DetMvs")
    if gen.sql is not None:  # the generated Db2 repositories the statements run on
        ctor_repos += [(c, f) for c, f in gen.sql.repos.items()]
        extra_imports.append(f"{package}.cobolrt.sql.DetSql")
    consts = [f'    private static final BigDecimal {n} = new BigDecimal("{v}");' for v, n in gen.consts.items()]
    # ARITHMETIC-OSVS (#4287): libcob's decimal constants, their scale changed by use, set again at each entry
    consts += [f'    private final Cobol.Dc {n} = new Cobol.Dc("{v}");' for n, v in gen.dcs.values()]
    consts += gen.alter_fields  # #5560: one target slot per altered paragraph
    if gen.pcs_used:  # #4539: the PROGRAM COLLATING SEQUENCE its nonnumeric relation conditions compare under
        consts.append(f"    private static final Sort.Collating COLLATING = {gen.pcs_used};")
    n_para = len(proc.paragraphs)
    pkg = package
    imp = sorted({imports.get(c, f"{package}.repository.vsam.{c}") for c, _ in ctor_repos if c.endswith("Repository")} |
                 {imports.get(f.entity, f"{package}.entity.vsam.{f.entity}")
                  for f in prog.files.values() if f.entity})  # fmt: skip
    ctor_params = ", ".join(
        [f"{c} {f}" for c, f in dict.fromkeys(ctor_repos)]
        + (["DatasetResolver datasets", "CobolFiles files", "MainframeClock clock"] if batch else [])
    )
    # the PERFORM stack, GO TO bit and Goback live in cobolrt (DetProgram, #8486): a port keeps only the switch that
    # maps a paragraph number to its method
    depth_limit = (
        [
            "    {",
            f"        performLimit = {PERFORM_STACK};  // C20: a PERFORM nested past GnuCOBOL's stack check stops the run",
            "    }",
            "",
        ]
        if performs_cyclically(proc)
        else []
    )
    # a recursive structured program counts its PERFORMs itself, the whole program being the first (as the dispatcher's)
    entry = ["        resetPerform();", "        enterPerform();"] if gen.guarded else []
    dispatcher = [
        "    @Override",
        f"    protected int paragraphCount() {{ return {n_para}; }}",
        "",
        *depth_limit,
        "    @Override",
        "    protected int run(int i) {",
        "        switch (i) {",
        *[f"            case {i}: return p{i}();" for i in range(n_para)],
        '            default: throw new IllegalStateException("paragraph " + i);',
        "        }",
        "    }",
        "",
    ]
    field_decls = [  # #10815: each field with the programmer's comments before its item
        d
        for ln in dict.fromkeys(field_lines)
        for d in [
            *(f"    // {c}".rstrip() for c in field_notes.get(ln.split()[0], [])),
            f"    private final Field {ln.strip()}",
        ]
    ]
    out = [
        # a comment only: it declares the file a deterministic port, which GitGalaxy's aperture admits to a scan
        f"{DET_PORT_MARKER} COBOL {prog.name} ({program.name}), translated by rule, statement for statement",
        f"package {pkg}.service;",
        "",
        *(
            [
                f"import {pkg}.batch.CobolAbend;",
                f"import {pkg}.batch.CobolFiles;",
                f"import {pkg}.batch.DatasetResolver;",
                f"import {pkg}.batch.Dd;",
                f"import {pkg}.batch.MainframeClock;",
                f"import {pkg}.batch.Sysout;",
                f"import {pkg}.cobolrt.batch.DetFiles;",
            ]
            if batch
            else [f"import {pkg}.cobolrt.standalone.CobolAbend;", f"import {pkg}.cobolrt.standalone.Sysout;"]
        ),
        f"import {pkg}.cobolrt.Cobol;",
        f"import {pkg}.cobolrt.Field;",
        f"import {pkg}.cobolrt.Figurative;",
        f"import {pkg}.cobolrt.Funcs;",
        f"import {pkg}.cobolrt.DetProgram;",
        f"import {pkg}.cobolrt.Hole;",
        f"import {pkg}.cobolrt.Storage;",
        f"import {pkg}.entity.vsam.CobolRecords;",
        *(
            [
                f"import {pkg}.cics.CicsTask;",
                f"import {pkg}.cobolrt.cics.DetCics;",
                *(
                    [f"import {pkg}.cobolrt.cics.CommareaBinding;"]
                    if any("CommareaBinding.of(" in ln for ln in cics_entry)
                    else []
                ),
                # #4413: a package the generated project lacks (an estate with no screens: terminal I/O only) is
                # not imported -- javac refuses an import-on-demand of a package that does not exist
                *(
                    f"import {pkg}.{sub}.*;"
                    for sub in ("dto.screen", "dto.contract", "entity.vsam", "repository.vsam")
                    if project is None or any(project.glob(f"src/main/java/**/{sub.replace('.', '/')}/*.java"))
                ),
            ]
            if is_cics
            else []
        ),
        *[f"import {i};" for i in sorted(set(imp) | set(extra_imports))],
        "import java.math.BigDecimal;",
        "import java.nio.charset.Charset;",
        "import java.util.Base64;",
        "import java.util.List;",
        "import org.springframework.stereotype.Service;",
        "",
        *[f"// {c}".rstrip() for c in gen.comments.header],  # #10815: the program's own header comments
        "/**",
        f" * {prog.name}: a deterministic port (gitgalaxy/tools/cobol_to_java/det). Storage is the program's own bytes;",
        " * each statement is the runtime's (cobolrt) rule for it; untranslated statements throw Hole.",
        f" * Statements: {gen.stats['statements']}, translated {gen.stats['translated']}, holes {len(gen.stats['holes'])}.",
        *[f" * Inferred: {x}." for x in inferred],
        " */",
        "@Service",
        f"public class {service} extends DetProgram {{",
        "",
        "    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());",
        *consts,
        "",
        # (a string constant holds at most 65535 bytes: a large image is joined from pieces at class load; the
        # pieces sit one per line so no line outgrows a reader's or a scanner's line limit)
        *[_image_decl(n, b) for n, b in storages],
        *[f"    private final Storage {n} = new Storage(IMAGE_{n}.length);" for n, _ in storages],
        "",
        # each item declared and bound to its storage in one line, in record order (the storages are declared above)
        *field_decls,  # #10815: each field with the comments before its item
        *lifted_decls,
        *sync_methods,
        "",
        *[ln for code in gen.id_methods.values() if code for ln in code],
        *cics_members,
        *([x.replace("__PACKAGE__", package) for x in gen.ports.members()] if gen.ports is not None else []),
        *call_codecs,
        *file_decls,
        # FUNCTION RANDOM: the run unit's sequence, the oracle's generator (oracle_assumptions.md C12)
        *(["    private final Funcs.Random funcRandom = new Funcs.Random();"] if gen.uses_random else []),
        "",
        *[f"    private final {c} {f};" for c, f in dict.fromkeys(ctor_repos)],
        *(
            [
                "    private final DatasetResolver datasets;",
                "    private final CobolFiles files;",
                "    private final MainframeClock clock;",
            ]
            if batch
            else []
        ),
        "",
        f"    public {service}({ctor_params}) {{",
        *[f"        this.{f} = {f};" for _, f in dict.fromkeys(ctor_repos)],
        *(
            ["        this.datasets = datasets;", "        this.files = files;", "        this.clock = clock;"]
            if batch
            else []
        ),
        # a CALLed program's WORKING-STORAGE is set once and keeps its values from call to call
        *(["        initialState();"] if hc else []),
        # #5561: a CALLed program's files are its own for the life of the service (OPEN in one call, READ in the next):
        # the handles are built once here, no JCL DD list behind them (a sequential file has no DD to resolve yet)
        *(["        List<Dd> dds = List.of();", *file_inits] if hc and batch and file_inits else []),
        "    }",
        "",
    ]
    out += [
        "    /** WORKING-STORAGE (and every storage) as its VALUE clauses set it: each entry point starts from here. */",
        "    private void initialState() {",
        # #4767: a task's SET ADDRESS OF aliased a storage onto another's bytes; the service outlives the task, so the
        # next task starts from the storage's own bytes, not through the stale alias onto what it addressed
        *([f"        {n}.unalias();" for n, _ in storages] if gen.uses_set_address else []),
        *[f"        System.arraycopy(IMAGE_{n}, 0, {n}.bytes, 0, IMAGE_{n}.length);" for n, _ in storages],
        *[f"        DetSql.sqlcaBigEndian({n});" for n in comp_sqlca],
        *inits,
        # an entry point starts a run unit: a first FUNCTION RANDOM with no seed seeds zero (IBM; C12)
        *(["        funcRandom.reset();"] if gen.uses_random else []),
        *[f"        {n}.reset();" for n, _ in gen.dcs.values()],
        "    }",
        "",
    ]
    out += [
        "    /** The program run on its own (no JCL step, no CICS task, no caller): the PROCEDURE DIVISION from its",
        "     *  initial storage; RETURN-CODE. */",
        "    public int runProgram() {",
        "        initialState();",
        *([] if structured else ["        resetPerform();"]),
        *(
            ["        Object leFrame = __PACKAGE__.cobolrt.le.Ceecond.enter();  // LE stack frame (register L8)"]
            if gen.le_frame
            else []
        ),
        "        try {",
        f"            {'runAll()' if structured else f'perform(0, {n_para - 1})'};",
        "        } catch (Goback g) {",
        "            // the program ended",
        *(
            ["        } finally {", "            __PACKAGE__.cobolrt.le.Ceecond.leave(leFrame);"]
            if gen.le_frame
            else []
        ),
        "        }",
        f"        return Cobol.num({gen.ids[id(rc)]}, CS).intValue();",
        "    }",
        "",
        *call_entry,
        *cics_entry,
        "",
        *(
            [
                "    private static Dd dd(List<Dd> dds, String name) {",
                "        return dds.stream().filter(d -> name.equals(d.name())).findFirst().orElse(null);",
                "    }",
                "",
                "    /** The batch entry. */",
                "    public int runBatch(List<Dd> dds, String parm) {",
                *(["        DetSql.closeAll();  // a step's cursors are its own"] if gen.sql is not None else []),
                "        initialState();",
                *parm_code,
                *file_inits,
                "        try {",
                f"            {'runAll()' if structured else f'perform(0, {n_para - 1})'};",
                "        } catch (Goback g) {",
                "            // the program ended",
                "        }",
                *(
                    ["        DetDli.leave();  // the step ended: its databases, as it left them"]
                    if gen.dli_pcbs is not None
                    else []
                ),
                f"        return Cobol.num({gen.ids[id(rc)]}, CS).intValue();",
                "    }",
                "",
            ]
            if batch
            else []
        ),
        *(
            dispatcher
            if not structured
            else [
                *(depth_limit if gen.guarded else []),
                "    /** The PROCEDURE DIVISION: its paragraphs in order (each falls into the next). */",
                "    private void runAll() {",
                *entry,
                *gen.sequence(0, n_para - 1, "        "),
                "    }",
                "",
            ]
            if not gen.handle_exits
            else [
                "    /** The PROCEDURE DIVISION: its paragraphs in order (each falls into the next); a HANDLE exit taken",
                "     *  leaves them for the exit's paragraphs. */",
                "    private void runAll() {",
                "        try {",
                *gen.sequence(0, n_para - 1, "            "),
                "        } catch (Jump j) {",
                "            runFrom(j.to);",
                "        }",
                "    }",
                "",
                "    /** A HANDLE exit: its paragraphs, up to the one that ends the task (each path through it does). */",
                "    private void runFrom(int to) {",
                "        while (true) {",
                "            try {",
                "                switch (to) {",
                *[
                    line
                    for a, b in sorted(gen.handle_exits.items())
                    for line in (
                        f"                    case {a} -> {{",
                        *gen.sequence(a, b, "                        "),
                        "                    }",
                    )
                ],
                '                    default -> throw new IllegalStateException("no HANDLE exit at paragraph " + to);',
                "                }",
                "                return;",
                "            } catch (Jump j) {",
                "                to = j.to;",
                "            }",
                "        }",
                "    }",
                "",
                "    /** A HANDLE exit taken: control leaves for paragraph `to`. */",
                "    private static final class Jump extends RuntimeException {",
                "        private static final long serialVersionUID = 1L;",
                "        final int to;",
                "",
                "        Jump(int to) {",
                "            super(null, null, false, false);",
                "            this.to = to;",
                "        }",
                "    }",
                "",
            ]
        ),
        *(
            [
                "    /** A GO TO out of a nested PERFORM: the PERFORM it ends (or restarts) at paragraph `to` catches it. */",
                "    private static final class Leave extends RuntimeException {",
                "        private static final long serialVersionUID = 1L;",
                "        final int to;",
                "",
                "        Leave(int to) {",
                "            super(null, null, false, false);",
                "            this.to = to;",
                "        }",
                "    }",
                "",
            ]
            if structured and gen.leaves
            else []
        ),
        *para_code,
        *gen.cond_method_lines(),
        "}",
        "",
    ]
    stats = dict(gen.stats)
    stats["program"] = prog.name
    stats["style"] = "structured" if structured else "dispatch"  # what was applied: `style` asks, structurable decides
    stats["inferred"] = inferred
    stats["callees"] = sorted(gen.callees)  # #4803: the estate programs this one CALLs through a service's handleCall
    stats["warnings"] = list(engine.warnings) if engine is not None else []  # #4486: SYSLIB collisions taken
    stats["paragraph_methods"] = {
        p.name: (gen.method(i) if structured else f"p{i}") for i, p in enumerate(proc.paragraphs)
    }
    if laid is not None:
        stats["engine_layouts"] = laid
    java = "\n".join(out)
    if "Hfp." in java:  # #4271: the HFP runtime, imported only where a float is used (no other port changes)
        java = java.replace(
            f"import {pkg}.cobolrt.Funcs;\n", f"import {pkg}.cobolrt.Funcs;\nimport {pkg}.cobolrt.Hfp;\n", 1
        )
    if (
        "Accept.from(" in java or "Accept.sysin(" in java
    ):  # #4893: ACCEPT FROM DATE / DAY / TIME (#5106: SYSIN), imported only where it is used (no other port changes)
        java = java.replace(
            f"import {pkg}.cobolrt.Funcs;\n", f"import {pkg}.cobolrt.Accept;\nimport {pkg}.cobolrt.Funcs;\n", 1
        )
    if gen.sqlca_bytes and comp5_idle and not gen.zos_comp5:  # (the first pass of the default switch, #7646)
        raise SqlcaBytesRead(program.name)
    java = drop_unused_fields(java)
    java = read_variant_numbers(java, [gen.ids[i] for i in view_members if gen.lifted[i] == "NUM"])
    java = record_views(java, view_forms)  # #10905: a view no statement writes is a record
    if structured and typed:  # #10822: the Java-like profile's camelCase Fields too (P0 / P1 unchanged)
        java = drop_unused_fields(java, set(gen.ids.values()))
    page = engine.page(program) if engine is not None else None  # #4462: the card read in the declared code page
    tmode = trunc_mode(program, options, page)
    pfd = numproc_pfd(program, options, page)
    extend = arith_extend(program, options, page)
    lilian = intdate_lilian(program, options, page)
    zmode = zonedata_mode(program, options, page)
    dcomma = bool(getattr(prog, "decimal_comma", False))
    cpage = page or "IBM037"
    stats["cobolrt_version"] = "0.1.0"
    stats["profile_fingerprint"] = (
        f"TRUNC={tmode};NUMPROC={'PFD' if pfd else 'NOPFD'};ARITH={'EXTEND' if extend else 'COMPAT'};"
        f"ZOS_COMP5={'true' if gen.zos_comp5 else 'false'};INTDATE={'LILIAN' if lilian else 'ANSI'};"
        f"DECIMAL_POINT={'COMMA' if dcomma else 'PERIOD'};CODEPAGE={cpage};ZONEDATA={zmode}"
    )
    profile_const = (
        f"    public static final CobolProfile PROFILE = new CobolProfile("
        f"CobolProfile.TruncMode.{tmode}, "
        f"CobolProfile.NumprocMode.{'PFD' if pfd else 'NOPFD'}, "
        f"CobolProfile.ArithMode.{'EXTEND' if extend else 'COMPAT'}, "
        f"{'true' if gen.zos_comp5 else 'false'}, "
        f"{'true' if lilian else 'false'}, "
        f"{'true' if dcomma else 'false'}, "
        f"{G.jstr(cpage)}, "
        f"CobolProfile.ZonedataMode.{zmode});\n"
    )
    java = java.replace(
        f"import {pkg}.cobolrt.Funcs;\n",
        f"import {pkg}.cobolrt.CobolProfile;\nimport {pkg}.cobolrt.Funcs;\n",
        1,
    )
    java = java.replace(
        "    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());\n",
        f'    private static final Charset CS = Cobol.recordCharset(CobolRecords.charset());\n    public static final String COBOLRT_VERSION = "0.1.0";\n{profile_const}',
        1,
    )
    java = with_trunc(java, tmode, pfd, extend, gen.zos_comp5, gen.le_frame)
    java = java.replace("__PACKAGE__", pkg)  # (#11114: the LE frame and handler members name the runtime's package)
    if lilian:
        java = with_intdate_lilian(java)
    record_layouts: tuple[COMP.RecordLayout, ...] = ()
    if idiomatic or telemetry_counts is not None:
        idiom_stats: dict[str, Any] = {"pruned_empty_paras": len(gen.pruned_paras)}
        if idiomatic:
            java, promoted = IDIOM.promote_single_paragraph_locals(java)
            idiom_stats["promoted_locals"] = promoted
            java, param_changes = IDIOM.parameterize_leaf_methods(java)
            idiom_stats["parameterized_methods"] = param_changes
            dto = IDIOM.build_record_dtos(service, package, records)
            if dto is not None:
                dto_name, dto_java = dto
                siblings_out.append(Result(dto_java, dto_name, {"companion": "records", "for": service}))
                idiom_stats["record_dtos"] = dto_name
                record_layouts = tuple(
                    lay
                    for v in IDIOM.record_views(records)
                    if v.rec.section == "LINKAGE" and (lay := COMP.record_layout(v.type_name, v.rec, v.components))
                )
            if proto("enums", structured):  # #10907: a companion only, the port is unchanged
                enums = IDIOM.build_status_enums(service, package, records)
                if enums is not None:
                    siblings_out.append(Result(enums[1], enums[0], {"companion": "statuses", "for": service}))
                    idiom_stats["status_enums"] = enums[0]
            java, idiom_stats["literal_equals"] = IDIOM.plain_literal_equality(java)
            java, idiom_stats["field_equals"] = IDIOM.plain_field_equality(java)
            java, idiom_stats["figurative_equals"] = IDIOM.plain_figurative_equality(java)
            java, idiom_stats["byte_copies"] = IDIOM.plain_byte_copy(java)
            java, idiom_stats["figurative_fills"] = IDIOM.plain_figurative_fill(java)
            java, idiom_stats["text_moves"] = IDIOM.plain_text_move(java)
        if telemetry_counts is not None:
            java, rewrites = IDIOM.apply_exit_route(java, telemetry_counts)
            idiom_stats["exit_route_rewrites"] = len(rewrites)
        stats["idiomatic"] = idiom_stats
    lifted_by_kind = Counter(gen.lifted.values())
    stats["readability"] = compute_readability(java, int(stats.get("statements", 0)), dict(lifted_by_kind))
    if gen.lifted:
        lift_reasons: dict[str, str] = {}
        for rec in records:
            for it in rec.walk():
                if id(it) in gen.lifted and id(it) in lift_reasons_by_id:
                    lift_reasons[it.name] = lift_reasons_by_id[id(it)]
        if lift_reasons:
            stats["lift_reasons"] = dict(sorted(lift_reasons.items()))
    sql_hosts = tuple(gen.sql.host_layouts()) if gen.sql is not None else ()  # (#10921: after the Java is emitted)
    files = tuple(CT.file_layouts(prog.files, records))
    lowered_asm = program.suffix.lower() in ASSEMBLER_SUFFIXES  # (their lines number the lowered text)
    expanded = () if lowered_asm else tuple(source_lines)
    return Result(java, service, stats, siblings_out, record_layouts, sql_hosts, files, expanded)


def _record_io(proc: S.Procedure, fd: G.FileDef, records: list) -> bool:
    """Whether any READ / WRITE / REWRITE / START / DELETE touches the file (by its SELECT name or its records)."""
    names = {r.name for r in records if r.section == "FILE" and r.fd == fd.fd}
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind in ("READ", "START", "DELETE") and s.data.get("file") == fd.select:
                return True
            if s.kind in ("WRITE", "REWRITE") and s.data["record"].name in names:
                return True
            if s.kind == "HOLE" and re.match(rf"(?i)\A\s*DELETE\s+{re.escape(fd.select)}\b", s.text):
                return True
    return False


def sync_code(gen: G.Gen, records: list, roots: dict) -> list[str]:
    """pack_<group>() / unpack_<group>() for every group whose bytes a statement uses while items in it are typed:
    pack writes the typed fields into the bytes (and returns the group's field), unpack reads them back."""
    owner = {id(x): rec for rec in records for x in rec.walk()}
    out: list[str] = []
    for gid, g in gen.synced.items():
        inside = [x for x in g.walk() if id(x) in gen.lifted]
        if not inside:
            continue
        fid = gen.ids[gid]
        st = _storage_name(roots[id(owner[gid])])
        pack, unpack = [], []
        ret = gen.factory(g, st, str(g.offset)) if id(g) in gen.lifted else fid  # a typed elementary view: its bytes
        for x in inside:
            name, f = gen.ids[id(x)], gen.factory(x, st, str(x.offset))
            kind = gen.lifted[id(x)]
            if kind == "X":
                pack.append(f"        Cobol.putText({f}, {name}, CS);")
                unpack.append(f"        {name} = Cobol.text({f}, CS);")
            elif kind == "BIN":
                pack.append(f"        Cobol.putBinary({f}, {name});")  # its bytes as they are: no new value (#4749)
                unpack.append(f"        {name} = Cobol.num({f}, CS).longValue();")
            else:  # NUM: packed for a read; unpacked only after an INITIALIZE (gen.after_statement, #10822): any other
                # write of the group may leave its bytes no number, and such an item stays byte storage
                pack.append(f"        Cobol.store({f}, {name}, false, CS);")
                if gid in gen.initialized:
                    unpack.append(f"        {name} = Cobol.num({f}, CS);")
        out += [f"    /** {g.name}'s bytes, its typed fields written into them first. */",
                f"    private Field pack_{fid}() {{", *pack, f"        return {ret};", "    }", ""]  # fmt: skip
        if unpack:
            out += [f"    /** {g.name}'s typed fields, read back from its bytes (after a statement wrote them). */",
                    f"    private void unpack_{fid}() {{", *unpack, "    }", ""]  # fmt: skip
    for alias, fid in sorted(gen.alias_helpers.items()):  # #10822: an alias read in a condition
        out += [f"    /** {alias}'s bytes: the group it redefines (or is redefined by) packed first. */",
                f"    private Field packed_{alias}() {{", f"        pack_{fid}();", f"        return {alias};", "    }", ""]  # fmt: skip
    return out


def read_variant_numbers(java: str, names: list[str]) -> str:
    """proto `variants` (#10905): every read of a variant view's number (`recBView.bCount`) goes through its accessor,
    which refuses bytes that decoded to no number; an assignment to the field, and a comment line, stay as they are."""
    if not names:
        return java
    read = re.compile(rf"(?<![\w.])(?:{'|'.join(map(re.escape, names))})(?![\w(])(?!\s*=(?!=))")
    return "".join(
        ln if ln.lstrip().startswith("//") else read.sub(lambda m: f"{m.group(0)}Value()", ln)
        for ln in java.splitlines(keepends=True)
    )


class ViewForms(NamedTuple):
    """proto `variants` (#10905): one variant view's Java as a class, and as the record it may be instead."""

    obj: str  # the service's field holding the view
    cls: str
    now: str  # its family's "whose fields are current"
    as_class: str
    as_record: str  # the record and the service method that decodes one
    names: list[str]  # the X and BIN typed fields
    numbers: list[str]  # the NUM fields (read through <name>Value(): read_variant_numbers)
    shown: dict[str, str]  # a field DISPLAY reads -> the Field over its bytes
    slots: int  # what the record's constructor takes: a long is two


# a record component may not be named after these methods of Object, nor after the family interface's encode()
_NOT_COMPONENTS = frozenset(
    {"clone", "encode", "finalize", "getClass", "hashCode", "notify", "notifyAll", "toString", "wait"}
)
_MAX_SLOTS = 254  # the JVM's limit on a constructor's parameters
_INITIAL_STATE = "    private void initialState() {\n"


def record_views(java: str, views: list[ViewForms]) -> str:
    """proto `variants` (#10905 item 2): a view whose typed fields no statement writes (initialState's VALUEs aside:
    the bytes hold them) is a record, decoded whole by one call. Its bytes are what it holds, so encode() writes
    nothing and DISPLAY reads them as they are. A view some statement writes stays a class: a MOVE sets one field.
    Not RecordCodec (#10837): its encode() blanks the bytes no field names, and it does not read as the port does."""
    for v in views:
        start = java.index(_INITIAL_STATE)
        end = java.index("\n    }\n", start) + 1
        head, init, tail = java[:start], java[start:end], java[end:]
        every = [*v.names, *v.numbers]
        members = {*every, *(f"{n}Value" for n in v.numbers)}
        if len(members) != len(every) + len(v.numbers) or members & _NOT_COMPONENTS or v.slots > _MAX_SLOTS:
            continue
        of = rf"(?<![\w.]){v.obj}\.(?:{'|'.join(map(re.escape, every))})(?!\w)"
        write = re.compile(rf"{of}\s*(?:(?:[-+*/]|<<|>>>?)?=(?!=)|\+\+|--)")
        if any(write.search(ln) for ln in (head + tail).splitlines() if not ln.lstrip().startswith(("//", "*", "/*"))):
            continue
        current = f"        {v.now} = {v.obj};\n"
        was_current = current in init
        init = re.sub(rf"(?m)^        {v.obj}\.\w+ = .*\n", "", init.replace(current, ""))
        init += f"        {v.obj} = decode{v.cls}();\n" + (current if was_current else "")
        java = head + init + tail
        if v.as_class not in java:  # a pass rewrote the class's text: a record beside its reads would not compile
            raise AssertionError(f"variant view class {v.cls} not found")
        java = java.replace(v.as_class, v.as_record)
        java = java.replace(f"    private final {v.cls} {v.obj} = new {v.cls}();", f"    private {v.cls} {v.obj};")
        java = java.replace(f"        {v.obj}.decode();\n", f"        {v.obj} = decode{v.cls}();\n")
        for name, over in v.shown.items():
            java = java.replace(f"{v.obj}.{name}Field()", over)
        if v.names:
            read = re.compile(rf"(?<![\w.])({v.obj}\.(?:{'|'.join(map(re.escape, v.names))}))(?![\w(])")
            java = "".join(
                ln if ln.lstrip().startswith("//") else read.sub(r"\1()", ln) for ln in java.splitlines(keepends=True)
            )
    return java


def qualify_view_items(gen: G.Gen) -> dict[int, list[str]]:
    """proto `variants`: each typed item of a variant view is named through its view's object (`demoaoView.nameo`), so
    every use of it -- a statement, a group's pack / unpack, SEND MAP, its VALUE -- reads the view's own field. Returns
    {id(item): []}, to be filled with the comments its declaration carries (variant_code)."""
    members: dict[int, list[str]] = {}
    for _fam, views in sorted(gen.variant_views.items(), key=lambda kv: min(kv[1])):
        for _k, v in sorted(views.items()):
            typed = [x for x in v.walk() if id(x) in gen.lifted]
            obj = _view_object(gen, v)
            for x in typed:
                gen.ids[id(x)] = f"{obj}.{gen.ids[id(x)]}"
                members[id(x)] = []
    return members


def _view_object(gen: G.Gen, v: L.Item) -> str:
    """The Java name of a view's object: not the view's own id, which names the Field over its bytes."""
    name = (gen.ids.get(id(v)) or G.jname(v.name)) + "View"
    while name in gen.taken_names:
        name += "_"
    return name


def variant_code(
    gen: G.Gen, roots: dict, members: dict[int, list[str]]
) -> tuple[list[str], list[str], list[str], list[ViewForms]]:
    """proto `variants`: per family with a typed item, a sealed interface over its views and one class a view, holding
    that view's typed fields with decode() (from the bytes) and encode() (into them; bytes no field names are kept).
    Where a statement switched the family: the current view and the methods that move it (declarations, methods,
    initialState lines). A view's fields are current while `<family>Now` is its object; null: the bytes are. The target
    view (0) is current at the start: its typed fields hold its VALUEs, as its bytes do. Each view is returned in its
    record form too, for the one no statement writes (record_views)."""
    decls, methods, inits, forms = [], [], [], []
    live = {
        fam
        for fam, views in gen.variant_views.items()
        if any(id(x) in members for v in views.values() for x in v.walk())
    }
    for fam in sorted(live | gen.views_used, key=gen.release_method):
        target = gen.variant_target[fam]
        base = gen.release_method(fam)[len("release") :]
        low = base[:1].lower() + base[1:]
        family, now = f"{base}Views", f"{low}Now"
        views = sorted(gen.variant_views.get(fam, {}).items())
        objects = {k: _view_object(gen, v) for k, v in views}
        classes = {k: o[:1].upper() + o[1:] for k, o in objects.items()}
        decls += [f"    /** {target.name}'s REDEFINES views: one set of bytes, read and written by one view at a time. */",
                  f"    private sealed interface {family} permits {', '.join(classes.values())} {{",
                  "        void encode();", "    }", ""]  # fmt: skip
        for k, v in views:
            st = _storage_name(roots[id(v)])
            fields, down, up = [], [], []
            parts, args, values, shown = [], [], [], {}  # the record form
            names: list[str] = []
            numbers: list[str] = []
            for x in v.walk():
                if id(x) not in members:
                    continue
                kind = gen.lifted[id(x)]
                name, f = gen.ids[id(x)].split(".", 1)[1], gen.factory(x, st, str(x.offset))
                fields += ["    " + ln for ln in members[id(x)]]
                notes = ["    " + ln for ln in members[id(x)]]
                jtype = {"X": "String", "NUM": "BigDecimal"}.get(kind, "long")
                usage = "" if kind == "X" else f" {x.usage}"
                parts.append((notes, f"{jtype} {name}", f"{x.name} PIC {x.pic}{usage}"))
                (numbers if kind == "NUM" else names).append(name)
                if id(x) in gen.view_shown:
                    shown[name] = f
                if kind == "X":
                    fields.append(f"        String {name};  // {x.name} PIC {x.pic}")
                    up.append(f"Cobol.putText({f}, {name}, CS);")
                    down.append(f"{name} = Cobol.text({f}, CS);")
                    args.append(f"Cobol.text({f}, CS)")
                elif kind == "NUM":  # decoded here (#10822); bytes written only for a number set since
                    read = f"{name}_read"
                    fields += [
                        f"        BigDecimal {name};  // {x.name} PIC {x.pic} {x.usage}",
                        f"        BigDecimal {read};  // as decode() left it; null: the bytes are no number", "",
                        f"        BigDecimal {name}Value() {{",
                        f"            BigDecimal v = Cobol.valid({name}, {G.jstr(x.name)});",
                        "            // (never the decoded object itself: stored back, it is a number set)",
                        f"            return v == {read} ? new BigDecimal(v.toString()) : v;",
                        "        }",
                    ]  # fmt: skip
                    if id(x) in gen.view_shown:  # DISPLAY: the bytes, without giving up the view
                        fields += ["", f"        Field {name}Field() {{",
                                   f"            Field f = {f};",
                                   f"            if ({name} != {read}) {{",
                                   f"                Cobol.store(f, {name}, false, CS);",
                                   f"                {read} = {name};",
                                   "            }", "            return f;", "        }"]  # fmt: skip
                    up += [f"if ({name} != {read}) {{", f"    Cobol.store({f}, {name}, false, CS);", "}"]
                    # a copy: reading a signed zoned item rewrites its sign byte (as GnuCOBOL's arithmetic does)
                    copy = re.sub(r"^(Field\.\w+\()[^,]+, \d+, ", rf"\g<1>Storage.of({f}.raw()), 0, ", f)
                    args.append(f"Cobol.decoded({copy}, CS)")
                    values += ["", f"        BigDecimal {name}Value() {{",
                               f"            return new BigDecimal(Cobol.valid({name}, {G.jstr(x.name)}).toString());",
                               "        }"]  # fmt: skip
                    down += [f"{read} = Cobol.decoded({copy}, CS);",
                             f"{read} = {read} == null ? null : new BigDecimal({read}.toString());",
                             f"{name} = {read};"]  # fmt: skip
                else:  # BIN
                    fields.append(f"        long {name};  // {x.name} PIC {x.pic} {x.usage}")
                    if id(x) in gen.view_shown:  # DISPLAY: the bytes, without giving up the view
                        fields += ["", f"        Field {name}Field() {{",
                                   f"            Field f = {f};",
                                   f"            Cobol.putBinary(f, {name});",
                                   "            return f;", "        }"]  # fmt: skip
                    up.append(f"Cobol.putBinary({f}, {name});")
                    down.append(f"{name} = Cobol.num({f}, CS).longValue();")
                    args.append(f"Cobol.num({f}, CS).longValue()")
            title = f"    /** {target.name} seen as {v.name}. */"
            as_class = [title, f"    private final class {classes[k]} implements {family} {{", *fields]
            for method, body in (("decode", down), ("encode", up)):
                as_class += ["", *(["        @Override"] if method == "encode" else []),
                             f"        public void {method}() {{", *[f"            {ln}" for ln in body], "        }"]  # fmt: skip
            as_class += ["    }", ""]
            decls += as_class
            if not parts:
                continue
            as_record = [title, f"    private record {classes[k]}("]
            for i, (notes, component, comment) in enumerate(parts):
                comma = "," if i + 1 < len(parts) else ""
                as_record += [*notes, f"            {component}{comma}  // {comment}"]
            as_record += [f"    ) implements {family} {{", "        @Override", "        public void encode() {",
                          "            // never written: the bytes are what it holds", "        }", *values, "    }", "",
                          f"    private {classes[k]} decode{classes[k]}() {{", f"        return new {classes[k]}("]  # fmt: skip
            as_record += [f"            {a}{',' if i + 1 < len(args) else ');'}" for i, a in enumerate(args)]
            as_record += ["    }", ""]
            forms.append(ViewForms(objects[k], classes[k], now, "\n".join(as_class), "\n".join(as_record), names,
                                   numbers, shown, sum(2 if p[1].startswith("long ") else 1 for p in parts)))  # fmt: skip
        decls += [f"    private final {classes[k]} {objects[k]} = new {classes[k]}();" for k, _v in views]
        if fam not in gen.views_used:
            continue
        decls.append(f"    private {family} {now};  // whose fields are current; null: the bytes are")
        if 0 in objects:  # no statement names the target: it has no view, and the bytes are current at the start
            inits.append(f"        {now} = {objects[0]};")
        flush = gen.release_method(fam).replace("release", "flush", 1)
        methods += [f"    /** {target.name}'s bytes, the current view's typed fields written into them. */",
                    f"    private void {flush}() {{", f"        if ({now} != null) {{", f"            {now}.encode();",
                    "        }", "    }", "",
                    f"    /** {target.name}'s bytes current (a statement uses them as bytes). */",
                    f"    private void {gen.release_method(fam)}() {{", f"        {flush}();", f"        {now} = null;",
                    "    }", ""]  # fmt: skip
        for k, v in views:
            methods += [f"    /** {target.name} seen as {v.name}: its typed fields current. */",
                        f"    private void {gen.view_method(fam, k)}() {{", f"        if ({now} == {objects[k]}) {{",
                        "            return;", "        }", f"        {flush}();", f"        {objects[k]}.decode();",
                        f"        {now} = {objects[k]};", "    }", ""]  # fmt: skip
    return decls, methods, inits, forms


def _storage_name(rec: L.Item) -> str:
    return "s_" + G.jname(rec.storage_alias or rec.name)


def _cics_parts(gen: G.Gen, records: list, roots: dict, proc: S.Procedure,
                stub: str) -> tuple[list[str], list[str]]:  # fmt: skip
    """A CICS program's members (task, handlers, file stores, COMMAREA codecs) and its entries: runTask, and the
    stub's handleTransaction / handleLink kept for their callers."""
    cx = gen.cics
    if cx is None:
        raise ValueError("a CICS program has no CICS translator")
    aid = next((r for r in records if r.name == "DFHAID"), None)
    aid_cases: list[str] = []
    if aid is not None:
        aid_cases.extend(
            f'            case "{c.name[3:]}" -> Cobol.move({gen.ids[id(c)]}, {gen.eib("EIBAID")}, CS);'
            for c in aid.children
            if c.name.startswith("DFH") and gen.ids.get(id(c))
        )
    dfhca = next((r for r in records if r.section == "LINKAGE" and r.name == "DFHCOMMAREA"), None)
    ca_in: list[str] = []
    if dfhca is not None:
        st = _storage_name(roots[id(dfhca)])
        # #10910: the binding is cobolrt's CommareaBinding, one typed() for each DTO the task may carry
        ca_in = [f"        CommareaBinding ca = CommareaBinding.of(task, {st}, CS)"]
        for cls in [x for x in dict.fromkeys([cx.gp.contract, *cx.gp.records.values()]) if x]:
            # the DTO the task may carry: the program's contract, or a record's own DTO the harness passes
            if cls != cx.gp.contract and cls not in cx.codecs:
                continue
            try:
                cx.codec(cls)
            except C.CicsError as e:
                if cls != cx.gp.contract:
                    continue
                # the program's own COMMAREA cannot be carried (a POINTER under an OCCURS, register C9): the task
                # stops by name when it gets one, rather than run as if there were no COMMAREA
                hole = G.jstr(f"the COMMAREA {cls}: {e}")
                ca_in.append(f"                .typed({cls}.class, 0, (dto, area) -> {{ throw new Hole({hole}); }}, (dto, area) -> {{ }})")  # fmt: skip
                continue
            ca_in.append(f"                .typed({cls}.class, {cx.gp.dto(cls).size}, (dto, area) -> in_{cls}(dto, area, 0), "
                         f"(dto, area) -> fill_{cls}(dto, area, 0))")  # fmt: skip
        # #5053: a COMMAREA of another program's DTO (a RETURN TRANSID into a program the stub types `Object`: pc-wizard's
        # PCWIZ into PCCONF) is read through its layout -- the bytes of the record, in this port's page, as the program
        # reading another program's record through its own sees them (the facades' task.returned conversion, #4449)
        if cx.gp.contract is None:  # (a stub that types its COMMAREA takes no other class: the harness passes its own)
            ca_in.append("                .layouts()")
        ca_in += ["                .bind();",
                  "        caBack = ca::toCaller;"]  # fmt: skip
    else:
        # #4270 (GenApp's LGTESTP1-4: no DFHCOMMAREA, `IF EIBCALEN > 0 GO TO A-GAIN`): a program with no LINKAGE
        # COMMAREA still has EIBCALEN, the length of the area its task started with (the RETURN TRANSID COMMAREA it
        # left) -- only no storage to address it through. Its length is the DTO's the task carries.
        for cls in [x for x in dict.fromkeys([cx.gp.contract, *cx.gp.records.values()]) if x]:
            try:
                size = cx.gp.dto(cls).size
            except (OSError, C.CicsError):
                continue
            kw = "if" if not ca_in else "} else if"
            ca_in += [f"        {kw} (ca instanceof {cls}) {{", f"            calen = DetCics.eibCalen(task, {size});"]
        if ca_in:
            ca_in.append("        }")
        # #7589: untyped bytes (a LINK's area, or a scenario's commarea_hex) are EIBCALEN too, whatever the program's DTOs
        ca_in += ["        if (calen == 0 && task.linkArea() != null) {",
                  "            calen = DetCics.eibCalen(task, task.linkArea().length);",
                  "        }"]  # fmt: skip
    store_cases = [f'            case "{n}" -> {e};' for n, e in cx.stores.items()]
    members = [
        "    private CicsTask task;",
        # #4528: the region's code page, which TS items are in (only in a program that issues a TS command)
        *([f'    private static final Charset REGION = DetCics.region("{cx.region}");'] if cx.region_used else []),
        # HANDLE CONDITION labels; -1: IGNORE CONDITION (#4414)
        "    private final java.util.Map<String, Integer> handlers = new java.util.HashMap<>();",
        # #4414: HANDLE AID labels, and PUSH HANDLE's saved states -- only in a program that issues them
        *(
            ["    private final java.util.Map<String, Integer> aids = new java.util.HashMap<>();"]
            if cx.handle_aid or cx.push_handle
            else []
        ),
        *(
            ["    private final java.util.ArrayDeque<DetCics.Handlers> pushed = new java.util.ArrayDeque<>();"]
            if cx.push_handle
            else []
        ),
        "    private final java.util.Map<String, DetCics.Store<?>> stores = new java.util.HashMap<>();",
        "    private final java.util.Map<String, byte[]> heldKey = new java.util.HashMap<>();",
        "    /** Writes the COMMAREA's bytes back into the object the task carries (a LINKed program's is its caller's). */",
        "    private Runnable caBack = () -> { };",
        "",
        # #4534: a local LINK passes the caller's own storage (IBM, COMMAREA in LINK and XCTL commands: "the address
        # of the area is passed"), so what a LINKed program wrote there before an abend ended it stays the caller's.
        # Level 1 (a transaction, a DPL server's mirror task) keeps nothing: no local caller shares its COMMAREA.
        "    /** The program ends because of an abend: a LINKed program's COMMAREA writes stay its caller's. */",
        "    private Goback abended() { return DetCics.abended(task, caBack, Goback::new); }",
        "",
        *(
            [
                '    @SuppressWarnings("unchecked")',
                "    private <E> DetCics.Store<E> store(String name) {",
                # #6072: a name no region defines has no store and takes no record: its command answers FILENOTFOUND
                # (CicsTask.fileFault); the empty store lets the command's eager arguments (a WRITE's exists) run first
                # #7487: nor does a name the region does not define (another instance's ZC02FILE when only ZC01 is
                # installed): the template's shape (fileKey) never reaches a store the region has not defined
                "        if (CicsTask.undefinableFile(name) || task.undefinedInRegion(name)) {",
                "            return DetCics.Store.undefined(CS);",
                "        }",
                *(["        claimInstance(name);"] if FC.has_template(cx.stores) else []),
                f"        return (DetCics.Store<E>) stores.computeIfAbsent(name, n -> switch ({FC.file_key_call(cx.stores, 'n')}) {{",
                *store_cases,
                '            default -> throw new Hole("CICS file " + n + ": no store in the generated project");',
                "        });",
                "    }",
            ]
            if store_cases
            # #8486: a program that stores no file keeps the same one-line body in every service: it lives in cobolrt
            else [
                "    private <E> DetCics.Store<E> store(String name) { return DetCics.noStore(task, name, CS); }",
            ]
        ),
        "",
        *FC.file_key_method(cx.stores),
        "    private static final java.util.Map<String, Integer> PARAGRAPHS = java.util.Map.ofEntries(",
        # a name declared twice (COACTVWC's 0000-MAIN-EXIT) cannot be referenced unqualified: its first one
        ",\n".join(
            f'            java.util.Map.entry("{n}", {i})'
            for n, i in {p.name: i for i, p in reversed(list(enumerate(proc.paragraphs)))}.items()
        ),
        "    );",
        "",
        "    private static int paragraph(String name) { return DetCics.paragraph(PARAGRAPHS, name); }",
        "",
        "    /** A condition the command did not return in RESP: its HANDLE CONDITION label, or -1 (go on) when IGNOREd",
        "     *  (#4414); else CICS's default action -- -1 for one whose default is to ignore it (#4413: EOC); else the",
        '     *  ERROR label (#4502: IBM, HANDLE CONDITION: "if the default action for such a condition terminates the',
        '     *  task abnormally, and the condition ERROR has been specified, the action for ERROR is taken"); else an',
        "     *  abend, to this program's HANDLE ABEND exit or ending the task. */",
        "    private int condition(String cond) { return DetCics.resolveCondition(handlers, task, cond, PARAGRAPHS, this::abended); }",
        "",
        *(
            [
                "    /** #4414: after an input command, the HANDLE AID label of the key pressed (DetCics.aidLabel), else -1.",
                "     *  The command also raised a condition (resp): which IBM acts on first is not documented -- refused. */",
                "    private int aid(int resp) {",
                "        Integer h = DetCics.aidLabel(aids, task.aid());",
                "        if (h == null) {",
                "            return -1;",
                "        }",
                "        if (resp != 0) {",
                '            throw new IllegalStateException("HANDLE AID " + task.aid() + " and condition " + DetCics.condition(resp)',
                '                    + " on one input command: which CICS takes first is not documented");',
                "        }",
                "        return h;",
                "    }",
                "",
            ]
            if cx.handle_aid
            else []
        ),
    ]
    for code in cx.codecs.values():
        members += code
    entry = [
        "    /** One task of the program: the EIB and COMMAREA from the task, then the PROCEDURE DIVISION. */",
        "    public void runTask(CicsTask task) {",
        "        this.task = task;",
        *(["        DetSql.closeAll();  // a task's cursors are its own"] if gen.sql is not None else []),
        "        caBack = () -> { };",
        "        handlers.clear();",
        *(["        aids.clear();"] if cx.handle_aid or cx.push_handle else []),
        *(["        pushed.clear();"] if cx.push_handle else []),
        "        heldKey.clear();",
        "        initialState();",
        f"        Cobol.move(task.transid(), {gen.eib('EIBTRNID')}, CS);",
        # #4270 slice 2: the task's terminal (a START TERMID(EIBTRMID)), blanks for a task with none (as the stub's)
        f'        Cobol.move(task.termid() == null ? "" : task.termid(), {gen.eib("EIBTRMID")}, CS);',
        # #4270: the task's number, a fact the harness states (CicsTask.withTaskNumber; the stub's $GGCICS_TASKN)
        f"        Cobol.store({gen.eib('EIBTASKN')}, BigDecimal.valueOf(task.taskNumber()), false, CS);",
        "        java.time.LocalDateTime now = task.now();",
        f"        Cobol.store({gen.eib('EIBDATE')}, BigDecimal.valueOf((now.getYear() - 1900) * 1000L + now.getDayOfYear()), false, CS);",
        f"        Cobol.store({gen.eib('EIBTIME')}, BigDecimal.valueOf(now.getHour() * 10000L + now.getMinute() * 100L + now.getSecond()), false, CS);",
        '        switch (task.aid() == null ? "" : task.aid()) {',
        *aid_cases,
        "            default -> { }",
        "        }",
        *(
            ["        Object ca = task.hasCommarea() ? task.commarea(Object.class) : null;", "        int calen = 0;"]
            if dfhca is None
            else []
        ),
        *ca_in,
        f"        Cobol.store({gen.eib('EIBCALEN')}, BigDecimal.valueOf({'calen' if dfhca is None else 'ca.calen()'}), false, CS);",
        *(["        ca.run(() -> {"] if dfhca is not None else []),
        f"        {'    ' if dfhca is not None else ''}try {{",
        f"            {'    ' if dfhca is not None else ''}{'runAll()' if gen.structured else f'perform(0, {len(proc.paragraphs) - 1})'};",
        f"        {'    ' if dfhca is not None else ''}}} catch (Goback g) {{",
        f"            {'    ' if dfhca is not None else ''}// RETURN / XCTL / an abend ended the program",
        f"        {'    ' if dfhca is not None else ''}}}",
        *(["        });"] if dfhca is not None else []),
        "        if (!task.ended()) {",
        "            caBack.run();",
        "            task.returnTransid(null, null);  // a GOBACK is a RETURN",
        "        }",
        "    }",
        "",
    ]
    return members, entry + facades(stub, cx.passes_bytes, wide_shapes(cx))


def answer_lines(ret: str, own: str | None, codec: bool = False) -> list[str]:
    """#4695: the lines that answer handleTransaction of a program whose RETURN or XCTL can pass its COMMAREA as bytes
    (a LENGTH past the DTO, #4679: DetCics.commareaOut). The answer is then the program's own DTO read from them
    (wideAnswer: the layout of #4449, through the region page), the task keeping the bytes for the next one. Bytes no
    layout reads (wideAnswer: null) are answered as before: an Object answer (the flows present several records) keeps
    them, a typed one is refused by name by task.returned. An Object answer with no DTO of its own (`own` is None or
    Object) has nothing to read them through."""
    if ret == "Object" and own in (None, "Object"):
        return ["        return task.returned(Object.class);"]
    dto = own if ret == "Object" else ret
    read = f"wideAnswer(wide, {dto}.class)"
    # #5089: bytes no layout reads are read through the program's codec, where it has one -- for a typed answer, which
    # would be refused; an Object answer keeps the bytes, lossless (a DTO cannot hold a space in a numeric field)
    more = (["            if (read == null) {", f"                read = codecAnswer(wide, {dto}.class);", "            }"]
            if codec and ret != "Object" else [])  # fmt: skip
    if ret == "Object":
        return ["        Object answer = task.returned(Object.class);",
                "        if (answer instanceof byte[] wide) {",
                f"            Object read = {read};",
                *more,
                "            return read != null ? read : answer;",
                "        }",
                "        return answer;"]  # fmt: skip
    return ["        if (task.returned(Object.class) instanceof byte[] wide) {",
            f"            {ret} read = {read};",
            *more,
            "            if (read != null) {",
            "                return read;",
            "            }",
            "        }",
            f"        return task.returned({ret}.class);"]  # fmt: skip


WIDE_ANSWER = [
    "    // @facade-helper: a handleTransaction answer read from the COMMAREA bytes a RETURN passed (#4695)",
    "    /** #4695: the COMMAREA bytes a RETURN passed with a LENGTH past the DTO (the region's EBCDIC), read through",
    "     *  `type`'s layout (fromCommarea, #4449) in this port's page; null when `type` has no layout or the bytes are",
    "     *  shorter than its record. @facade-helper */",
    "    private static <T> T wideAnswer(byte[] ebcdic, Class<T> type) {",
    "        try {",
    '            return type.cast(type.getMethod("fromCommarea", byte[].class).invoke(null, (Object) DetCics.commareaIn(ebcdic, CS)));',
    "        } catch (ReflectiveOperationException e) {",
    "            return null;",
    "        }",
    "    }",
    "",
]


def wide_shapes(cx: C.Cics) -> dict[str, tuple[int, int]]:
    """#5089: for each DTO with a storage codec, (the bytes its object spans in the port's storage, the bytes its
    non-POINTER properties need): a RETURN whose LENGTH differs from the record passes that many bytes, and a DTO with
    no layout of its own is read from them through the codec. A POINTER the bytes do not reach was never passed (IBM:
    the next task sees EIBCALEN = LENGTH); it reads as NULL, the only pointer a COMMAREA carries (DetCics.pointerOut)."""
    out = {}
    for cls in cx.codecs:
        d = cx.gp.dto(cls)
        need = max([d.at(x.offset) + x.size * x.occurs for x in d.leaves if x.usage != "POINTER"]
                   + [d.at(off) + p.size for _, p, off in d.parts], default=0)  # fmt: skip
        out[cls] = (d.extent, need)
    return out


def codec_answer(shapes: dict[str, tuple[int, int]]) -> list[str]:
    """#5089: the facade helpers that read, and check, an answer through the program's storage codecs."""
    reads = []
    same = []
    for cls, (extent, need) in shapes.items():
        reads += [f"        if (type == {cls}.class) {{",
                  f"            return ebcdic.length < {need} ? null : type.cast(out_{cls}(wideStorage(ebcdic, {extent}), 0));",
                  "        }"]  # fmt: skip
        same += [f"        if (dto instanceof {cls} d) {{",
                 f"            Storage s = wideStorage(ebcdic, {extent});  // bytes no property names (FILLER) stay as passed",
                 f"            in_{cls}(d, s, 0);",
                 "            return wideSame(s, ebcdic);",
                 "        }"]  # fmt: skip
    return [
        "    // @facade-helper: a handleTransaction answer read through the storage codec (#5089)",
        "    /** #5089: the COMMAREA bytes a RETURN passed with a LENGTH that differs from the record, read through the",
        "     *  program's own codec: the bytes past the record are storage no one defined and are dropped, a POINTER the",
        "     *  LENGTH stops short of reads NULL; null when the bytes stop short of the non-POINTER properties or the",
        "     *  type has no codec. @facade-helper */",
        "    private <T> T codecAnswer(byte[] ebcdic, Class<T> type) {",
        *reads,
        "        return null;",
        "    }",
        "",
        "    private static Storage wideStorage(byte[] ebcdic, int extent) {",
        "        byte[] page = DetCics.commareaIn(ebcdic, CS);",
        "        Storage s = new Storage(extent);",
        "        System.arraycopy(page, 0, s.bytes, 0, Math.min(page.length, extent));",
        "        return s;",
        "    }",
        "",
        "    private static boolean wideSame(Storage s, byte[] ebcdic) {",
        "        byte[] page = DetCics.commareaIn(ebcdic, CS);",
        "        int n = Math.min(page.length, s.bytes.length);",
        "        return java.util.Arrays.equals(java.util.Arrays.copyOf(s.bytes, n), java.util.Arrays.copyOf(page, n));",
        "    }",
        "",
        "    /** #5089: whether `dto` is the record the COMMAREA bytes a RETURN passed hold: the DTO written back through the",
        "     *  codec over the passed bytes and compared with the bytes over the span both define (a record past LENGTH was never passed, bytes",
        "     *  past the record are undefined). @facade-helper */",
        "    public boolean wideSame(byte[] ebcdic, Object dto) {",
        *same,
        "        return false;",
        "    }",
        "",
    ]


def facades(stub: str, passes_bytes: bool = False, shapes: dict[str, tuple[int, int]] | None = None) -> list[str]:
    """The stub's handleTransaction / handleLink, kept for their callers (#4465): each runs the program -- one task of
    it in the region, as the generator's own facades do (#4343: CicsTask.region(), region.transaction / region.linked,
    region.run(task, NAME, this::runTask)) -- and returns what the generated signature says: the COMMAREA its RETURN
    passes on (task.returned) for a transaction, the caller's own `request`, changed by reference, for a LINK.

    A stub whose entry has no region facade (a channel program's handler, #4343) is one no task runtime carries: the
    entry stops by name rather than return as if the program had run (#4342: no generated entry that does nothing)."""
    name = re.search(r'region\.run\(task, ("(?:[^"\\]|\\.)*"), this::runTask\)', stub)
    out: list[str] = []
    wide = False
    typed = False  # #5089: a typed answer reads through the codec, so the helpers are emitted
    for meth in ("handleTransaction", "handleLink"):
        # #4870: handleTransaction has two overloads -- the DTO's, and the one carrying the COMMAREA's bytes in (and,
        # through lastAnswerBytes(), out) -- each rebuilt on its own
        for fm in re.finditer(rf"public (\S+) {meth}\(([^)]*)\)", stub):
            ret, params = fm.group(1), fm.group(2)
            req = re.search(r"(?<!\w)(\w++) request\b", params)
            arg = "request" if req else "null"
            area = re.search(r"byte\[\] (\w+)", params)
            if name is None:
                body = [(f'        throw new UnsupportedOperationException("{meth}: the program has no task facade (a '
                         'channel program); it runs as runTask");')]  # fmt: skip
            else:
                pre = []
                if area and req and req.group(1) == "Object":
                    # #5053: an Object request can be the byte[] a wide RETURN answered (the region's EBCDIC, #4695); the
                    # bytes beside it are in the port's page (lastAnswerBytes / lastLinkBytes): both at once is one
                    # COMMAREA in two charsets, so it stops by name rather than take either
                    pre = ["        if (request instanceof byte[] && " + area.group(1) + " != null) {",
                           '            throw new IllegalArgumentException("' + meth + ': the request is the COMMAREA as bytes '
                           '(the region\'s EBCDIC) and the bytes beside it are in the port\'s page: pass one");',
                           "        }"]  # fmt: skip
                # #5053: a LINK's byte overload hands the region the COMMAREA's bytes too (region.linked(.., area))
                task = (f"region.transaction(transid, {arg}{', ' + area.group(1) if area else ''})"
                        if meth == "handleTransaction"
                        else f"region.linked({name.group(1)}, {arg}{', ' + area.group(1) if area else ''})")  # fmt: skip
                body = [*pre, "        CicsTask.Region region = CicsTask.region();",
                        f"        CicsTask task = {task};",
                        f"        region.run(task, {name.group(1)}, this::runTask);"]  # fmt: skip
                if area and meth == "handleTransaction":
                    body.append("        lastAnswerBytes = task.returnedBytes();")
                if area and meth == "handleLink":  # #5053: the bytes the program left in the COMMAREA, if it took them
                    body += ["        byte[] left = task.linkAreaView();",
                             "        lastLinkBytes = task.linkAreaTaken() && left != null ? java.util.Arrays.copyOf(left, left.length) : null;"]  # fmt: skip
                if ret != "void" and meth == "handleTransaction" and passes_bytes:
                    body += (lines := answer_lines(ret, req.group(1) if req else None, bool(shapes)))
                    wide = wide or len(lines) > 1
                    typed = typed or (len(lines) > 1 and ret != "Object" and bool(shapes))
                elif ret != "void":
                    body.append("        return request;" if meth == "handleLink" and req and ret == req.group(1)
                                else f"        return task.returned({ret}.class);")  # fmt: skip
            out += [f"    public {ret} {meth}({params}) {{", *body, "    }", ""]
    if wide:
        out += WIDE_ANSWER
        if typed and shapes:
            out += codec_answer(shapes)
    # The bytes the byte-carrying overload answers: a field and its accessor, tagged for port_surface (#4870)
    if re.search(r"public byte\[\] lastAnswerBytes\(\)", stub):
        out += ["    // @facade-helper: the bytes the last byte-carrying handleTransaction answered",
                "    private byte[] lastAnswerBytes;",
                "",
                "    /** The bytes the last byte-carrying handleTransaction's RETURN passed on (a copy; null: none).",
                "     *  @facade-helper */",
                "    public byte[] lastAnswerBytes() { return DetCics.copyBytes(lastAnswerBytes); }",
                ""]  # fmt: skip
    if re.search(r"public byte\[\] lastLinkBytes\(\)", stub):  # #5053: the LINK's, as lastAnswerBytes is the RETURN's
        out += ["    // @facade-helper: the bytes the last byte-carrying handleLink's program left in the COMMAREA",
                "    private byte[] lastLinkBytes;",
                "",
                "    /** The bytes the last byte-carrying handleLink's program left in the LINK COMMAREA (a copy; null: it",
                "     *  took none -- its DTO is the COMMAREA). @facade-helper */",
                "    public byte[] lastLinkBytes() { return DetCics.copyBytes(lastLinkBytes); }",
                ""]  # fmt: skip
    # A program with a COMMAREA AND a channel (GenApp's LGASTAT1) also has a channel entry, handleChannel, which its
    # controller calls: kept so the project compiles, it stops by name -- no task runtime carries a channel's DTO in
    # (#4342: no generated entry that does nothing).
    m = re.search(r"public (\S+) handleChannel\(([^)]*)\)", stub)
    if m:
        out += [f"    public {m.group(1)} handleChannel({m.group(2)}) {{",
                ('        throw new UnsupportedOperationException("handleChannel: a channel entry has no task facade; '
                 'the program runs as runTask or handleTransaction / handleLink");'),
                "    }", ""]  # fmt: skip
    return out
