"""
Measure the C function-pointer design questions of #9042 against libclang. Report only: no engine, gate or golden
reads or writes. Background: docs/c_indirect_calls_design.md.

    python tests/tools/c_fptr_measure.py <repo> [--db scan_master.db] [--json out.json] [--samples 10]

Q1  A text PROTOTYPE of the proposed reference rule: a repo function named bare inside a file-scope `= {...}`
    initializer (`initializer`), as a field assignment's right side (`assignment`), or as a call argument
    (`argument`). Each hit is resolved by an approximation of the resolver's ladder (file, import, unique;
    several = no edge; another file's `static` is not visible), then judged by what libclang says the name is on
    that line:
      correct       that function, at that definition
      wrong-target  a function, another definition
      wrong:<kind>  not a function there (parameter, local, global, member, constant)
      unjudged      libclang saw no reference there (inactive #if, a parse error): read it by hand
    No shadow filter is applied, so wrong:parameter / wrong:local is what that filter has to remove.
Q3  Every call libclang resolves to a parameter, local or global VARIABLE (`fp(x)`, `(*fp)(x)`), and what the
    engine's scan holds for that caller and name: a confident edge is a false link.

libclang parses each .c once per platform macro it names, as tests/tools/clang_callgraph.py does. Code under an
`#if` no parse enables is invisible to it, so Q3 counts nothing there.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO_ROOT))

import clang_callgraph as cc  # noqa: E402

from gitgalaxy.core.call_resolver import (  # noqa: E402
    C_STATIC_SHAPE,
    CONFIDENT_RESOLUTIONS,
    RESOLUTION_OF_STEP,
    _c_visibility,
)
from gitgalaxy.core.source_text import read_source  # noqa: E402

SHAPES = ("initializer", "assignment", "argument")
EDGE_STEPS = ("file", "import", "unique")
# the strongest label wins when one line names a thing twice (`h->read_cb = read_cb;`: member and parameter)
NON_FUNCTION = ("parameter", "local", "global", "constant", "member")

_NOT_CODE = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.S)
_DIRECTIVE = re.compile(r"^[ \t]*\#(?:[^\n]*\\\n)*[^\n]*", re.M)
_BARE_NAME = re.compile(r"(?<![\w.])(?<!->)([A-Za-z_]\w*)(?![\w \t\n]*[(=.\[]|\s*->)")
_ASSIGNMENT = re.compile(r"(?:->|\.)\s*\w+\s*=\s*&?\s*([A-Za-z_]\w*)\s*;")
_ARGUMENT = re.compile(r"[(,]\s*&?\s*([A-Za-z_]\w*)\s*(?=[,)])")


# ------------------------------------------------------------------------------------------------ the prototype


def code_only(text: str) -> str:
    """`text` with comments, literals and preprocessor lines blanked; offsets and line numbers are kept."""

    def blank(m: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    return _DIRECTIVE.sub(blank, _NOT_CODE.sub(blank, text))


def _blocks(code: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """The spans of file-scope `= {...}` initializers, and of every other top-level `{...}` (bodies)."""
    inits: list[tuple[int, int]] = []
    bodies: list[tuple[int, int]] = []
    depth, start, is_init, last = 0, 0, False, ""
    for i, ch in enumerate(code):
        if ch == "{":
            if depth == 0:
                start, is_init = i, last == "="
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                (inits if is_init else bodies).append((start, i + 1))
        if not ch.isspace():
            last = ch
    return inits, bodies


def references(text: str, names: set[str]) -> list[tuple[str, str, int]]:
    """(shape, name, line) for each place the prototype rule reads one of `names` as a function value."""
    code = code_only(text)
    inits, bodies = _blocks(code)
    found: set[tuple[str, str, int]] = set()
    for shape, pattern, spans in (
        ("initializer", _BARE_NAME, inits),
        ("assignment", _ASSIGNMENT, bodies),
        ("argument", _ARGUMENT, bodies),
    ):
        for start, end in spans:
            for m in pattern.finditer(code, start, end):
                if m.group(1) in names:
                    found.add((shape, m.group(1), code.count("\n", 0, m.start(1)) + 1))
    return sorted(found)


def resolve(defs: list[tuple[str, str]], path: str, closure: set[str], visible: set[str]) -> tuple[str, str]:
    """(step, definition file) for a name written in `path`; `defs` is [(file, def_shape)] of that name."""
    seen = [f for f, shape in defs if shape != C_STATIC_SHAPE or f == path or f in closure]
    if path in seen:
        return "file", path
    in_view = sorted({f for f in seen if f in visible})
    if len(in_view) == 1:
        return "import", in_view[0]
    if len(seen) == 1:
        return "unique", seen[0]
    return ("ambiguous" if seen else "hidden"), ""


# ------------------------------------------------------------------------------------------------ the scan


def load_scan(db: Path) -> dict[str, Any]:
    conn = sqlite3.connect(db)
    try:
        files = {p for (p,) in conn.execute("SELECT file_path FROM file_data")}
        defs: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for path, name, shape in conn.execute(
            "SELECT f.file_path, n.func_name, n.def_shape FROM function_data n JOIN file_data f ON f.id = n.file_id"
        ):
            if path.endswith((".c", ".h")) and shape != "signature":
                defs[name].append((path, shape or ""))
        imports: dict[str, set[str]] = defaultdict(set)
        for src, dst in conn.execute(
            "SELECT s.file_path, d.file_path FROM edge_data e JOIN file_data s ON s.id = e.src_file_id "
            "JOIN file_data d ON d.id = e.dst_file_id WHERE e.edge_kind = 'import'"
        ):
            imports[src].add(dst)
        links = list(
            conn.execute(
                # by src_func_id, as call_graph_resolution does: src_func_name is NULL for a function's own call
                "SELECT f.file_path, n.func_name, c.callee, c.step FROM fcall_data c "
                "JOIN function_data n ON n.id = c.src_func_id JOIN file_data f ON f.id = n.file_id "
                "WHERE c.kind = 'call'"
            )
        )
        candidates = set(
            conn.execute(
                "SELECT f.file_path, n.func_name, v.callee FROM fcall_candidates v "
                "JOIN function_data n ON n.id = v.src_func_id JOIN file_data f ON f.id = n.file_id"
            )
        )
        external = set(
            conn.execute("SELECT f.file_path, e.callee FROM fcall_external e JOIN file_data f ON f.id = e.src_file_id")
        )
    finally:
        conn.close()
    return {
        "files": files,
        "defs": dict(defs),
        "imports": dict(imports),
        "links": links,
        "candidates": candidates,
        "external": external,
    }


# ------------------------------------------------------------------------------------------------ the reference


def _unwrap(node, kinds):
    """The expression under parentheses, implicit casts and `*` / `&`."""
    while node is not None and node.kind in (kinds.UNEXPOSED_EXPR, kinds.PAREN_EXPR, kinds.UNARY_OPERATOR):
        node = next(iter(node.get_children()), None)
    return node


def clang_truth(repo: Path) -> dict[str, Any]:
    """What libclang says each name is, per (file, line, name), and every call through a variable."""
    from clang import cindex

    repo = repo.resolve()
    kinds = cindex.CursorKind
    static = cindex.StorageClass.STATIC
    paths = list(cc._walk(repo, frozenset({".git"})))
    builtin = cc.builtin_include()
    args = ["-x", "c", "-w", "-ferror-limit=0", f"-I{repo}"]
    args += [f"-I{d}" for d in sorted({str(p.parent) for p in paths if p.suffix == ".h"})]
    args += [f"-I{repo / 'include'}"] if (repo / "include").is_dir() else []  # `#include <pkg/x.h>`
    args += [f"-idirafter{builtin}"] if builtin else []

    functions: dict[tuple[str, int, str], set[str]] = defaultdict(set)  # site -> static targets' files, or "extern"
    others: dict[tuple[str, int, str], set[str]] = defaultdict(set)
    external_defs: dict[str, set[str]] = defaultdict(set)
    init_refs: set[tuple[str, int, str]] = set()  # function values inside a file-scope aggregate initializer
    pointer_calls: set[tuple[str, str, int, str, str, str]] = set()
    direct_calls: set[tuple[str, str, str]] = set()
    fatal: set[str] = set()

    def site(cursor, name: str) -> tuple[str, int, str] | None:
        loc = cursor.location
        rel = cc._rel(repo, loc.file.name if loc.file else None)
        return (rel, loc.line, name) if rel else None

    def variable_label(decl) -> str:
        if decl.kind == kinds.PARM_DECL:
            return "parameter"
        parent = decl.semantic_parent
        return "global" if parent is None or parent.kind == kinds.TRANSLATION_UNIT else "local"

    def label(node, aggregate: bool, callee_ids: set) -> None:
        target = node.referenced
        if target is None:
            return
        where = site(node, node.spelling)
        if where is None:
            return
        if node.kind == kinds.MEMBER_REF_EXPR:
            others[where].add("member")
        elif target.kind == kinds.FUNCTION_DECL:
            body = target.get_definition()
            home = cc._rel(repo, body.location.file.name) if body is not None and body.location.file else None
            functions[where].add(home or "static" if target.storage_class == static else "extern")
            if aggregate and (node.location.line, node.location.column) not in callee_ids:
                init_refs.add(where)
        elif target.kind in (kinds.PARM_DECL, kinds.VAR_DECL):
            others[where].add(variable_label(target))
        elif target.kind == kinds.ENUM_CONSTANT_DECL:
            others[where].add("constant")

    def call(node, caller: tuple[str, str]) -> None:
        first = next(iter(node.get_children()), None)
        wrapper = first
        while wrapper is not None and wrapper.kind == kinds.UNEXPOSED_EXPR:  # the implicit decay over `(*fp)`
            wrapper = next(iter(wrapper.get_children()), None)
        deref = wrapper is not None and wrapper.kind == kinds.PAREN_EXPR
        inner = _unwrap(first, kinds)
        if inner is None or inner.kind != kinds.DECL_REF_EXPR or inner.referenced is None:
            return
        target = inner.referenced
        if target.kind == kinds.FUNCTION_DECL:
            direct_calls.add((*caller, inner.spelling))
        elif target.kind in (kinds.PARM_DECL, kinds.VAR_DECL):
            form = "(*fp)(x)" if deref else "fp(x)"
            pointer_calls.add((*caller, node.location.line, inner.spelling, variable_label(target), form))

    def walk(top, caller: tuple[str, str] | None, aggregate: bool) -> None:
        stack = [top]
        callees: set = set()
        while stack:
            node = stack.pop()
            if node.kind == kinds.CALL_EXPR:
                if caller is not None:
                    call(node, caller)
                inner = _unwrap(next(iter(node.get_children()), None), kinds)
                if inner is not None:
                    callees.add((inner.location.line, inner.location.column))
            elif node.kind in (kinds.DECL_REF_EXPR, kinds.MEMBER_REF_EXPR):
                label(node, aggregate, callees)
            stack.extend(reversed(list(node.get_children())))

    index = cindex.Index.create()
    for src in (p for p in paths if p.suffix == ".c"):
        text = read_source(src).text
        windows_only = cc._is_windows_source(repo, src)
        parses = [] if windows_only else [args]
        for group, (macros, trigger) in cc.PLATFORMS.items():
            if (windows_only and group == cc.WINDOWS) or (not windows_only and trigger.search(text)):
                parses.append([*args, *macros, *(["-D_MSC_VER=1800"] if windows_only else [])])
        for parse_args in parses:
            tu = index.parse(str(src), args=parse_args)
            if any(d.severity >= cindex.Diagnostic.Fatal for d in tu.diagnostics):
                fatal.add(cc._rel(repo, str(src)) or str(src))
            for top in tu.cursor.get_children():
                loc = top.location
                rel = cc._rel(repo, loc.file.name if loc.file else None)
                if not rel:
                    continue
                if top.kind == kinds.FUNCTION_DECL and top.is_definition():
                    if top.storage_class != static:
                        external_defs[top.spelling].add(rel)
                    walk(top, (rel, top.spelling), False)
                elif top.kind == kinds.VAR_DECL:
                    shape = top.type.get_canonical().kind
                    aggregate = shape in (
                        cindex.TypeKind.RECORD,
                        cindex.TypeKind.CONSTANTARRAY,
                        cindex.TypeKind.INCOMPLETEARRAY,
                    )
                    walk(top, None, aggregate)
    return {
        "functions": dict(functions),
        "others": dict(others),
        "external_defs": dict(external_defs),
        "init_refs": init_refs,
        "pointer_calls": pointer_calls,
        "direct_calls": direct_calls,
        "fatal": fatal,
    }


# ------------------------------------------------------------------------------------------------ the verdicts


def verdict(where: tuple[str, int, str], target: str, truth: dict[str, Any]) -> str:
    homes = truth["functions"].get(where)
    if homes:
        extern = "extern" in homes and target in truth["external_defs"].get(where[2], ())
        return "correct" if extern or target in homes else "wrong-target"
    labels = truth["others"].get(where, set())
    return next((f"wrong:{kind}" for kind in NON_FUNCTION if kind in labels), "unjudged")


def score_references(sources: dict[str, str], scan: dict[str, Any], truth: dict[str, Any]) -> dict[str, Any]:
    """Q1: every prototype hit with its step and verdict, and the recall over libclang's initializer references."""
    names = set(scan["defs"])
    stems: dict[str, list[str]] = defaultdict(list)
    for p in sorted(scan["files"]):
        if p.endswith(".c"):
            stems[p.rsplit("/", 1)[-1].rsplit(".", 1)[0]].append(p)
    closures: dict[str, set[str]] = {}
    hits: list[tuple[str, str, str, int, str]] = []  # shape, step, path, line, name
    verdicts: list[str] = []
    for path, text in sorted(sources.items()):
        found = references(text, names)
        if not found:
            continue
        visible, _, closure = _c_visibility(scan["imports"], path, "c", stems, closures)
        for shape, name, line in found:
            step, target = resolve(scan["defs"][name], path, closure, visible)
            hits.append((shape, step, path, line, name))
            verdicts.append(verdict((path, line, name), target, truth) if step in EDGE_STEPS else "no-edge")
    table: dict[str, dict[str, Counter]] = {shape: defaultdict(Counter) for shape in SHAPES}
    for (shape, step, *_), v in zip(hits, verdicts, strict=True):
        table[shape][step][v] += 1
    # a line libclang reads as a function value in an aggregate initializer, of a function the repo defines
    wanted = {w for w in truth["init_refs"] if w[2] in names}
    linked = {
        (path, line, name)
        for (shape, _, path, line, name), v in zip(hits, verdicts, strict=True)
        if shape == "initializer" and v == "correct"
    }
    return {
        "table": {shape: {step: dict(c) for step, c in steps.items()} for shape, steps in table.items()},
        "recall": {
            "found": len(wanted & linked),
            "of": len(wanted),
            "missed": [list(w) for w in sorted(wanted - linked)],
        },
        "hits": [[*h, v] for h, v in zip(hits, verdicts, strict=True)],
    }


def score_pointer_calls(scan: dict[str, Any], truth: dict[str, Any]) -> dict[str, Any]:
    """Q3: what the engine holds for each call through a variable."""
    steps: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for path, caller, callee, step in scan["links"]:
        steps[(path, caller, callee)].add(step)
    rows = []
    for path, caller, line, name, kind, form in sorted(truth["pointer_calls"]):
        key = (path, caller, name)
        confident = any(RESOLUTION_OF_STEP.get(s) in CONFIDENT_RESOLUTIONS for s in steps.get(key, ()))
        if confident and key in truth["direct_calls"]:
            held = "also-called-directly"  # an inner block shadows the function: the edge is not (only) false
        elif confident:
            held = "false-link"
        elif key in steps or key in scan["candidates"]:
            held = "candidate"
        elif (path, name) in scan["external"]:
            held = "external"
        else:
            held = "not-recorded"
        rows.append([path, caller, line, name, kind, form, name in scan["defs"], held])
    return {
        "sites": len(rows),
        "by_kind": dict(Counter(f"{r[4]} {r[5]}" for r in rows)),
        "name_is_a_repo_function": sum(r[6] for r in rows),
        "held": dict(Counter(r[7] for r in rows)),
        "held_when_name_collides": dict(Counter(r[7] for r in rows if r[6])),
        "rows": rows,
    }


def measure(repo: Path, db: Path) -> dict[str, Any]:
    repo = repo.resolve()
    scan = load_scan(db)
    truth = clang_truth(repo)
    sources = {
        p: read_source(repo / p).text for p in scan["files"] if p.endswith((".c", ".h")) and (repo / p).is_file()
    }
    return {
        "c_files": len(sources),
        "fatal_parses": len(truth["fatal"]),
        "q1": score_references(sources, scan, truth),
        "q3": score_pointer_calls(scan, truth),
    }


def render(result: dict[str, Any], samples: int) -> str:
    q1, q3 = result["q1"], result["q3"]
    out = [f"C files {result['c_files']}, translation units with a fatal diagnostic {result['fatal_parses']}", "Q1"]
    out += [
        f"  {shape:<11} {step:<9} " + ", ".join(f"{k} {n}" for k, n in sorted(q1["table"][shape][step].items()))
        for shape in SHAPES
        for step in (*EDGE_STEPS, "ambiguous", "hidden")
        if step in q1["table"][shape]
    ]
    out.append(f"  initializer recall: {q1['recall']['found']} of {q1['recall']['of']}")
    out += [f"    missed: {path}:{line} {name}" for path, line, name in q1["recall"]["missed"][:samples]]
    for bad in ("wrong", "unjudged"):
        for h in [h for h in q1["hits"] if h[5].startswith(bad)][:samples]:
            out.append(f"    {h[5]}: {h[2]}:{h[3]} {h[4]} ({h[0]}, {h[1]})")
    out.append("Q3")
    for key in ("sites", "by_kind", "name_is_a_repo_function", "held", "held_when_name_collides"):
        out.append(f"  {key}: {q3[key]}")
    for r in [r for r in q3["rows"] if r[6]][:samples]:
        out.append(f"    {r[7]}: {r[0]}:{r[2]} {r[1]} -> {r[3]} ({r[4]})")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", type=Path)
    ap.add_argument("--db", type=Path, help="a scan of this repo (default: scan it with this checkout's engine)")
    ap.add_argument("--json", type=Path, help="write every hit and row here")
    ap.add_argument("--samples", type=int, default=10)
    args = ap.parse_args(argv)
    if cc.libclang_version() is None:
        raise SystemExit(f"c_fptr_measure: libclang is not installed -- {cc._install_hint()}")
    db = args.db
    if db is None:
        import call_graph_resolution as cgr

        db = cgr._scan(args.repo.resolve())
    result = measure(args.repo, db)
    if args.json:
        args.json.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(render(result, args.samples))
    return 0


if __name__ == "__main__":
    sys.exit(main())
