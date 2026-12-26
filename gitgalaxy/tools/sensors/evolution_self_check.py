# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Scan-mode self-checks for `gitgalaxy evolution --db` (#8717).

Compares a finished scan DB against git and an independent tree-sitter parse of the same
snapshot (when `tree-sitter-language-pack` is installed; degrades cleanly with an info row
when absent so zero-dependency installs still work). Pure checks: nothing alters a figure.
"""

from __future__ import annotations

import collections
import io
import posixpath
import re
import subprocess
import tarfile
from pathlib import Path
from typing import Any

from gitgalaxy.core.source_text import decode_bytes
from gitgalaxy.tools.sensors import reach

EXTS: dict[str, tuple[str, ...]] = {
    "c": (".c", ".h", ".cc", ".cpp", ".hpp"),
    "go": (".go",),
    "python": (".py",),
    "rust": (".rs",),
}
TS_LANG: dict[str, str] = {
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".go": "go",
    ".py": "python",
    ".rs": "rust",
}

# Directory names the scanner skips by default (`IGNORED_DIRECTORIES`) that are also ordinary source dirs (#8708).
AMBIGUOUS_SKIPPED: frozenset[str] = frozenset(
    {
        "log",
        "logs",
        "tmp",
        "temp",
        "docs",
        "DOCS",
        "classes",
        "target",
        "build",
        "_build",
        "dist",
        "obj",
        "site",
        "legal",
        "license",
        "licenses",
        "LICENSE",
        "LICENSES",
    }
)
VENDORED: frozenset[str] = frozenset(
    {
        "third_party",
        "thirdparty",
        "3rdparty",
        "3rd_party",
        "third-party",
        "3rd-party",
        "vendor",
        "vendored",
        "node_modules",
        "bower_components",
        "jspm_packages",
        "Pods",
        "Carthage",
        ".git",
        "__pycache__",
        "venv",
        ".venv",
        "site-packages",
    }
)

# Standing ratings measured against compiler-grade references (`reach_vs_treesitter.md`).
STANDING: dict[str, dict[str, Any]] = {
    "c": {
        "reference": "libclang",
        "precision": 0.89,
        "recall": 0.70,
        "tree_sitter_recall": 0.83,
        "note": "6 valid C repositories; 61% recall on 7 small repositories with libclang gaps",
    },
    "python": {
        "reference": "pyan3",
        "precision": 0.53,
        "recall": 0.65,
        "tree_sitter_recall": 0.48,
        "note": "one to three repositories",
    },
    "go": {
        "reference": "golang.org/x/tools VTA",
        "precision": 0.81,
        "recall": 0.64,
        "tree_sitter_recall": 0.64,
        "note": "one to three repositories",
    },
    "rust": {
        "reference": "rust-analyzer",
        "precision": 0.58,
        "recall": 0.67,
        "tree_sitter_recall": 0.63,
        "note": "one to three repositories",
    },
}

_INC = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"<\r\n]+)[>"]', re.M)
_PYIMP = re.compile(rb"^[ \t]*(?:from[ \t]+([.\w]+)[ \t]+import[ \t]+([\w, *]+)|import[ \t]+([\w., ]+))", re.M)
_GO_MOD = re.compile(rb"^module[ \t]+(\S+)", re.M)
_GO_BLOCK = re.compile(rb"import[ \t]*\(([^()]*)\)", re.S)
_GO_LINE = re.compile(rb'^[ \t]*(?:[\w.]+[ \t]+)?"([^"\r\n]+)"', re.M)
_GO_SINGLE = re.compile(rb'^[ \t]*import[ \t]+(?:[\w.]+[ \t]+)?"([^"\r\n]+)"', re.M)
_RS_MOD = re.compile(rb"^[ \t]*(?:pub(?:\([^()\r\n]*\))?[ \t]+)?mod[ \t]+(\w+)[ \t]*;", re.M)
_RS_USE = re.compile(rb"^[ \t]*(?:pub(?:\([^()\r\n]*\))?[ \t]+)?use[ \t]+(\w+)::([\w:]*)", re.M)


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(  # noqa: S603
        ["git", "-c", "core.quotepath=off", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        check=False,
    )
    return decode_bytes(res.stdout) if res.returncode == 0 else ""


def scan_coverage(repo: Path, commit: str, db: str | Path, lang: str) -> dict[str, Any]:
    """Code files at `commit` that the scan did not read, separating vendored dirs and default-ignored names (#8708)."""
    exts = EXTS.get(lang, ())
    tree = [f for f in _git(repo, "ls-tree", "-r", "--name-only", commit).splitlines() if exts and f.endswith(exts)]
    con = reach.open_scan_db(db)
    try:
        seen = {p for (p,) in con.execute("SELECT file_path FROM file_data")}
        has_excl = con.execute("SELECT name FROM sqlite_master WHERE name='excluded_artifacts'").fetchone() is not None
        excl = {p for (p,) in con.execute("SELECT file_path FROM excluded_artifacts")} if has_excl else set()
    finally:
        con.close()
    missing = [f for f in tree if f not in seen and f not in excl]
    vend = [f for f in missing if any(p in VENDORED for p in f.split("/")[:-1])]
    vend_set = set(vend)
    unexp = [f for f in missing if f not in vend_set]
    by: collections.Counter[str] = collections.Counter()
    for f in unexp:
        by["/".join(f.split("/")[:-1][:3]) or "."] += 1
    amb = {k for k in by if any(p in AMBIGUOUS_SKIPPED for p in k.split("/"))}
    return {
        "code_files": len(tree),
        "scanned": len(tree) - len(missing),
        "recorded_excluded": sum(1 for f in tree if f in excl),
        "missing": len(missing),
        "vendored_on_purpose": len(vend),
        "unexplained": len(unexp),
        "top_missing": [{"directory": k, "files": v, "default_ignore_name": k in amb} for k, v in by.most_common(8)],
    }


def read_items(repo: Path, commit: str, lang: str) -> list[tuple[str, bytes]]:
    """Read `(path, bytes)` for source files of `lang` at `commit` via one `git archive`."""
    exts = EXTS.get(lang, ())
    if not exts:
        return []
    raw = subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), "archive", "--format=tar", commit],  # noqa: S607
        capture_output=True,
        check=False,
    ).stdout
    if not raw:
        return []
    items: list[tuple[str, bytes]] = []
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        for m in tf:
            if m.isfile() and (m.name.endswith(exts) or (lang == "go" and m.name == "go.mod")) and m.size < 2_000_000:
                fh = tf.extractfile(m)
                if fh is not None:
                    items.append((m.name, fh.read()))
    return items


def _ts_name(node: Any, src: bytes) -> str | None:
    cur = node
    for _ in range(12):
        if cur is None:
            return None
        if cur.type in ("identifier", "field_identifier", "type_identifier", "property_identifier"):
            return decode_bytes(src[cur.start_byte : cur.end_byte])
        if cur.type in ("qualified_identifier", "scoped_identifier"):
            nm = cur.child_by_field_name("name")
            cur = nm if nm is not None else (cur.children[-1] if cur.children else None)
            continue
        nxt = cur.child_by_field_name("declarator") or cur.child_by_field_name("name")
        if nxt is None and cur.type == "parenthesized_declarator":
            nxt = next((c for c in cur.children if c.is_named), None)
        cur = nxt
    return None


def tree_sitter_baseline(items: list[tuple[str, bytes]], db: str | Path) -> dict[str, Any] | None:
    """Compare the scan DB with an independent tree-sitter name-matching parse (returns None if unavailable)."""
    if not items:
        return None
    try:
        from tree_sitter_language_pack import get_parser  # type: ignore[import-not-found]
    except ImportError:
        return None

    parsers: dict[str, Any] = {}
    parsed: list[tuple[str, list[str], dict[str, list[str]]]] = []
    for path, data in items:
        ext = "." + path.rsplit(".", 1)[-1]
        ts_lang = TS_LANG.get(ext)
        if not ts_lang:
            continue
        parser = parsers.get(ts_lang)
        if parser is None:
            parser = get_parser(ts_lang)
            parsers[ts_lang] = parser
        tree = parser.parse(data)
        defs: list[str] = []
        calls: dict[str, set[str]] = collections.defaultdict(set)
        stack: list[tuple[Any, str | None]] = [(tree.root_node, None)]
        while stack:
            n, fn = stack.pop()
            t = n.type
            if t in ("function_definition", "function_declaration", "method_declaration", "function_item"):
                d_node = n.child_by_field_name("declarator") if ts_lang in ("c", "cpp") else n
                nm = (
                    _ts_name(d_node, data) if ts_lang in ("c", "cpp") else _ts_name(n.child_by_field_name("name"), data)
                )
                if nm:
                    defs.append(nm)
                    fn = nm
            elif t in ("call_expression", "call") and fn:
                f_node = n.child_by_field_name("function")
                cn = None
                if f_node is not None:
                    if f_node.type in ("identifier", "scoped_identifier", "qualified_identifier"):
                        cn = _ts_name(f_node, data)
                    elif f_node.type in ("field_expression", "selector_expression", "attribute", "member_expression"):
                        fld = f_node.child_by_field_name("field") or f_node.child_by_field_name("attribute")
                        cn = _ts_name(fld, data) if fld is not None else None
                if cn:
                    calls[fn].add(cn)
            stack.extend((child, fn) for child in n.children)
        parsed.append((path, defs, {k: sorted(v) for k, v in calls.items()}))

    con = reach.open_scan_db(db)
    try:
        files = dict(con.execute("SELECT id, file_path FROM file_data"))
        gg_funcs = {
            (files[f], n.split("::")[-1])
            for f, n in con.execute("SELECT file_id, func_name FROM function_data")
            if f in files
        }
        ids = {
            fid: (files[f], n.split("::")[-1])
            for fid, f, n in con.execute("SELECT id, file_id, func_name FROM function_data")
            if f in files
        }
        has_fcall = con.execute("SELECT name FROM sqlite_master WHERE name='fcall_data'").fetchone() is not None
        gg_edges: set[tuple[tuple[str, str], tuple[str, str]]] = set()
        if has_fcall:
            for s, d in con.execute(
                "SELECT src_func_id, dst_func_id FROM fcall_data "
                "WHERE kind = 'call' AND dst_func_id IS NOT NULL AND COALESCE(candidates, 1) <= 1"
            ):
                if s in ids and d in ids and ids[s] != ids[d]:
                    gg_edges.add((ids[s], ids[d]))
    finally:
        con.close()

    scanned_paths = set(files.values())
    ts_defs: set[tuple[str, str]] = set()
    defs_by_name: dict[str, list[str]] = collections.defaultdict(list)
    for path, defs, _ in parsed:
        if path not in scanned_paths:
            continue
        for d in set(defs):
            ts_defs.add((path, d))
            defs_by_name[d].append(path)

    ts_edges: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    ambiguous = 0
    for path, _, calls_map in parsed:
        if path not in scanned_paths:
            continue
        for fn, cs in calls_map.items():
            for c in cs:
                cand = defs_by_name.get(c, [])
                if len(cand) == 1:
                    tgt = cand[0]
                elif path in cand and cand.count(path) == 1:
                    tgt = path
                else:
                    ambiguous += int(bool(cand))
                    continue
                if (path, fn) != (tgt, c):
                    ts_edges.add(((path, fn), (tgt, c)))

    both_fn = gg_funcs & ts_defs
    gg_e = {e for e in gg_edges if e[0] in ts_defs and e[1] in ts_defs}
    ts_e = {e for e in ts_edges if e[0] in gg_funcs and e[1] in gg_funcs}
    inter = gg_e & ts_e
    fp_gg = {(a[0], b[0]) for a, b in gg_e if a[0] != b[0]}
    fp_ts = {(a[0], b[0]) for a, b in ts_e if a[0] != b[0]}
    return {
        "functions": {
            "tree_sitter": len(ts_defs),
            "gitgalaxy": len(gg_funcs),
            "both": len(both_fn),
            "recall": len(both_fn) / max(len(ts_defs), 1),
            "precision": len(both_fn) / max(len(gg_funcs), 1),
        },
        "edges": {
            "baseline": len(ts_e),
            "gitgalaxy": len(gg_e),
            "both": len(inter),
            "recall": len(inter) / max(len(ts_e), 1),
            "precision": len(inter) / max(len(gg_e), 1),
            "ambiguous_calls_skipped_by_baseline": ambiguous,
        },
        "file_pairs": {
            "baseline": len(fp_ts),
            "gitgalaxy": len(fp_gg),
            "both": len(fp_gg & fp_ts),
            "recall": len(fp_gg & fp_ts) / max(len(fp_ts), 1),
            "precision": len(fp_gg & fp_ts) / max(len(fp_gg), 1),
        },
        "files_parsed": len(parsed),
    }


def _gg_import_edges(db: str | Path) -> tuple[set[tuple[str, str]], set[str]]:
    con = reach.open_scan_db(db)
    try:
        files = dict(con.execute("SELECT id, file_path FROM file_data"))
        has_edges = con.execute("SELECT name FROM sqlite_master WHERE name='edge_data'").fetchone() is not None
        gg = (
            {
                (files[a], files[b])
                for a, b in con.execute("SELECT src_file_id, dst_file_id FROM edge_data WHERE edge_kind = 'import'")
                if a in files and b in files and files[a] != files[b]
            }
            if has_edges
            else set()
        )
    finally:
        con.close()
    return gg, set(files.values())


def _go_imports(items: list[tuple[str, bytes]], db: str | Path) -> dict[str, Any] | None:
    """Go imports are package-level: compare `(importing dir, imported dir)` inside the module prefix."""
    paths = [p for p, _ in items if p.endswith(".go")]
    gm = dict(items).get("go.mod")
    mm = _GO_MOD.search(gm or b"")
    if not paths or not mm:
        return None
    prefix = decode_bytes(mm.group(1)).strip()
    dirs = {posixpath.dirname(p) for p in paths}
    go_items = [(p, d) for p, d in items if p.endswith(".go")]
    edges: set[tuple[str, str]] = set()
    for path, data in go_items:
        imps = [m for b in _GO_BLOCK.findall(data) for m in _GO_LINE.findall(b)] + _GO_SINGLE.findall(data)
        src_dir = posixpath.dirname(path)
        for imp_b in imps:
            ip = decode_bytes(imp_b)
            if prefix and (ip == prefix or ip.startswith(prefix + "/")):
                dst_dir = ip[len(prefix) :].lstrip("/")
                if dst_dir in dirs and dst_dir != src_dir:
                    edges.add((src_dir, dst_dir))
    gg, scanned = _gg_import_edges(db)
    pset = {p for p, _ in go_items}
    gg_d = {
        (posixpath.dirname(a), posixpath.dirname(b))
        for a, b in gg
        if a in pset and b in pset and posixpath.dirname(a) != posixpath.dirname(b)
    }
    scanned_dirs = {posixpath.dirname(p) for p in scanned}
    b_d = {e for e in edges if e[0] in scanned_dirs and e[1] in scanned_dirs}
    both = gg_d & b_d
    return {
        "level": "package (directory) pairs",
        "baseline": len(b_d),
        "gitgalaxy": len(gg_d),
        "both": len(both),
        "recall": len(both) / max(len(b_d), 1),
        "precision": len(both) / max(len(gg_d), 1),
        "gitgalaxy_only_examples": [{"from": a, "to": b} for a, b in sorted(gg_d - b_d)[:3]],
    }


def _rust_imports(items: list[tuple[str, bytes]], db: str | Path) -> dict[str, Any] | None:
    """Rust: `mod x;`, `use crate::...`, and workspace crate roots (`*/src/lib.rs`) against `edge_data`."""
    rs_items = [(p, d) for p, d in items if p.endswith(".rs")]
    if not rs_items:
        return None
    pset = {p for p, _ in rs_items}
    edges: set[tuple[str, str]] = set()
    for p, data in rs_items:
        base = (
            posixpath.dirname(p)
            if posixpath.basename(p) in ("lib.rs", "main.rs", "mod.rs")
            else posixpath.join(posixpath.dirname(p), posixpath.basename(p)[:-3])
        )
        for m in _RS_MOD.findall(data):
            nm = decode_bytes(m)
            for cand in (
                posixpath.join(base, f"{nm}.rs").lstrip("/"),
                posixpath.join(base, nm, "mod.rs").lstrip("/"),
            ):
                if cand in pset and cand != p:
                    edges.add((p, cand))
                    break

    roots: dict[str, str] = {}
    for p in pset:
        if p.endswith("/src/lib.rs") or p == "src/lib.rs":
            cdir = p[: -len("/src/lib.rs")] if p != "src/lib.rs" else ""
            roots[(cdir.split("/")[-1] or "crate").replace("-", "_")] = p

    for p, data in rs_items:
        src_root = (
            p.split("/src/")[0] + "/src" if "/src/" in p else ("src" if p.startswith("src/") else posixpath.dirname(p))
        )
        for first_b, rest_b in _RS_USE.findall(data):
            first = decode_bytes(first_b)
            segs = [x for x in decode_bytes(rest_b).split("::") if x]
            if first == "crate":
                cur = src_root
                tgt = None
                for sg in segs:
                    c1 = posixpath.join(cur, f"{sg}.rs").lstrip("/")
                    c2 = posixpath.join(cur, sg, "mod.rs").lstrip("/")
                    if c1 in pset:
                        tgt = c1
                        break
                    if c2 in pset:
                        tgt = c2
                        break
                    cur = posixpath.join(cur, sg)
                if tgt and tgt != p:
                    edges.add((p, tgt))
            elif first in roots and roots[first] != p:
                edges.add((p, roots[first]))

    gg, scanned = _gg_import_edges(db)
    gg_c = {e for e in gg if e[0] in pset and e[1] in pset}
    b_c = {e for e in edges if e[0] in scanned and e[1] in scanned}
    both = gg_c & b_c
    return {
        "level": "files",
        "baseline": len(b_c),
        "gitgalaxy": len(gg_c),
        "both": len(both),
        "recall": len(both) / max(len(b_c), 1),
        "precision": len(both) / max(len(gg_c), 1),
        "gitgalaxy_only_examples": [{"from": a, "to": b} for a, b in sorted(gg_c - b_c)[:3]],
    }


def import_baseline(items: list[tuple[str, bytes]], db: str | Path, lang: str) -> dict[str, Any] | None:
    """Compare `#include` (C), `import` (Python/Go), or `mod`/`use` (Rust) against `edge_data` imports."""
    if lang == "go":
        return _go_imports(items, db)
    if lang == "rust":
        return _rust_imports(items, db)
    if lang not in ("c", "python") or not items:
        return None
    allp = [p for p, _ in items]
    pset = set(allp)
    ambiguous = 0
    edges: set[tuple[str, str]] = set()
    if lang == "c":
        by_tail: dict[str, list[str]] = collections.defaultdict(list)
        for p in allp:
            parts = p.split("/")
            for i in range(len(parts)):
                by_tail["/".join(parts[i:])].append(p)
        for path, data in items:
            for kind, name_b in _INC.findall(data):
                nm = decode_bytes(name_b).strip()
                tgt = None
                if kind == b'"':
                    cand = posixpath.normpath(posixpath.join(posixpath.dirname(path), nm))
                    if cand in pset:
                        tgt = cand
                if tgt is None:
                    cands = by_tail.get(nm, [])
                    if len(cands) == 1:
                        tgt = cands[0]
                    elif len(cands) > 1:
                        ambiguous += 1
                if tgt and tgt != path:
                    edges.add((path, tgt))
    else:
        mod: dict[str, set[str]] = collections.defaultdict(set)
        for p in allp:
            stem = p[:-3]
            dotted = (
                stem[: -len("/__init__")].replace("/", ".") if stem.endswith("/__init__") else stem.replace("/", ".")
            )
            parts = dotted.split(".")
            for i in range(len(parts)):
                mod[".".join(parts[i:])].add(p)

        def _look(m: str) -> str | None:
            c = mod.get(m, set())
            return next(iter(c)) if len(c) == 1 else (None if not c else "AMBIG")

        for path, data in items:
            here = posixpath.dirname(path)
            for frm_b, names_b, imp_b in _PYIMP.findall(data):
                cands_py: list[str] = []
                if imp_b:
                    cands_py = [x.strip().split(" as ")[0].strip() for x in decode_bytes(imp_b).split(",")]
                else:
                    f = decode_bytes(frm_b)
                    if f.startswith("."):
                        up = len(f) - len(f.lstrip("."))
                        base_dir = here
                        for _ in range(up - 1):
                            base_dir = posixpath.dirname(base_dir)
                        rest = f.lstrip(".")
                        cands_py = [f"{base_dir}/{rest.replace('.', '/')}" if rest else base_dir]
                        for nm in (x.strip().split(" as ")[0] for x in decode_bytes(names_b).split(",")):
                            cands_py.append(f"{base_dir}/{rest.replace('.', '/') + '/' if rest else ''}{nm}")
                        for cdir in cands_py:
                            for t in (cdir + ".py", cdir + "/__init__.py"):
                                t_norm = t.lstrip("/")
                                if t_norm in pset and t_norm != path:
                                    edges.add((path, t_norm))
                                    break
                        continue
                    cands_py = [f, *(f"{f}.{x.strip().split(' as ')[0]}" for x in decode_bytes(names_b).split(","))]
                for c in cands_py:
                    res = _look(c)
                    if res == "AMBIG":
                        ambiguous += 1
                    elif res and res != path:
                        edges.add((path, res))

    con = reach.open_scan_db(db)
    try:
        files = dict(con.execute("SELECT id, file_path FROM file_data"))
        has_edges = con.execute("SELECT name FROM sqlite_master WHERE name='edge_data'").fetchone() is not None
        gg = (
            {
                (files[a], files[b])
                for a, b in con.execute("SELECT src_file_id, dst_file_id FROM edge_data WHERE edge_kind = 'import'")
                if a in files and b in files and files[a] != files[b]
            }
            if has_edges
            else set()
        )
    finally:
        con.close()
    scanned = set(files.values())
    gg_c = {e for e in gg if e[0] in pset and e[1] in pset}
    b_c = {e for e in edges if e[0] in scanned and e[1] in scanned}
    both = gg_c & b_c
    return {
        "level": "files",
        "baseline": len(b_c),
        "gitgalaxy": len(gg_c),
        "both": len(both),
        "recall": len(both) / max(len(b_c), 1),
        "precision": len(both) / max(len(gg_c), 1),
        "ambiguous_includes_skipped_by_baseline": ambiguous,
        "gitgalaxy_only_examples": [{"from": a, "to": b} for a, b in sorted(gg_c - b_c)[:3]],
    }


def scan_checks(
    repo: Path,
    commit: str,
    db: str | Path,
    lang: str,
    validate: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Run coverage, import-baseline, and tree-sitter self-checks for the latest snapshot."""
    if not validate:
        return [], None
    rows: list[dict[str, Any]] = []
    cov = scan_coverage(repo, commit, db, lang)
    miss = cov["unexplained"] / max(cov["code_files"] - cov["vendored_on_purpose"], 1)
    detail_cov = (
        f"Not read and not vendored: {cov['unexplained']:,} files, largest groups "
        + ", ".join(
            f"{d['directory']} ({d['files']})"
            + (" [directory name is on the scanner's default ignore list, #8708]" if d["default_ignore_name"] else "")
            for d in cov["top_missing"][:4]
        )
        if cov["unexplained"]
        else "Every code file at the scanned commit is in the scan, apart from vendored directories left out on purpose."
    )
    rows.append(
        {
            "id": "coverage",
            "what": "Code files the scan read",
            "value": (
                f"{cov['scanned']:,} of {cov['code_files']:,} code files"
                + (
                    f"; {cov['vendored_on_purpose']:,} vendored on purpose, {cov['unexplained']:,} unexplained"
                    if cov["missing"]
                    else ""
                )
            ),
            "status": "ok" if miss < 0.02 else ("warn" if miss < 0.1 else "fail"),
            "detail": detail_cov,
            "data": cov,
        }
    )

    items = read_items(repo, commit, lang)
    imp = import_baseline(items, db, lang)
    if imp:
        rows.append(
            {
                "id": "imports",
                "what": "Import graph vs a text-and-path baseline",
                "value": (
                    f"GitGalaxy found {imp['recall'] * 100:.0f}% of the baseline's {imp['baseline']:,} edges; "
                    f"{imp['precision'] * 100:.0f}% of its {imp['gitgalaxy']:,} edges are in the baseline"
                ),
                "status": "ok" if imp["recall"] >= 0.9 else ("warn" if imp["recall"] >= 0.75 else "fail"),
                "detail": (
                    f"Baseline at the level of {imp.get('level', 'files')}: "
                    "unique #include (C/C++), import (Python), module-local package import (Go), or mod/use (Rust)."
                ),
                "data": imp,
            }
        )

    base = tree_sitter_baseline(items, db)
    if base:
        f = base["functions"]
        e = base["edges"]
        fp = base["file_pairs"]
        rows.append(
            {
                "id": "functions",
                "what": "Functions found vs a tree-sitter parse",
                "value": f"recall {f['recall'] * 100:.0f}%, precision {f['precision'] * 100:.0f}%",
                "status": "ok" if f["recall"] >= 0.9 else ("warn" if f["recall"] >= 0.75 else "fail"),
                "detail": (
                    f"{f['both']:,} of {f['tree_sitter']:,} function definitions found by a plain parse are in the scan; "
                    f"{f['gitgalaxy'] - f['both']:,} scan functions the parse did not find."
                ),
                "data": f,
            }
        )
        rec = e["recall"]
        status_e = "ok" if rec >= 0.85 else ("warn" if rec >= 0.65 else "fail")
        rows.append(
            {
                "id": "calls",
                "what": "Call edges found vs a tree-sitter name-matching baseline",
                "value": (
                    f"GitGalaxy found {rec * 100:.0f}% of the baseline's {e['baseline']:,} edges; "
                    f"{e['precision'] * 100:.0f}% of its {e['gitgalaxy']:,} edges are in the baseline"
                ),
                "status": status_e,
                "detail": (
                    "Baseline: each call to a name that exactly one function defines (or one in the same file) is an edge; "
                    "calls through function pointers, fields and macros are not. Treat hub lists, repair radius and call counts as lower bounds."
                ),
                "data": e,
            }
        )
        rows.append(
            {
                "id": "filepairs",
                "what": "Cross-file call pairs (what `gitgalaxy reach` counts)",
                "value": f"recall {fp['recall'] * 100:.0f}%, precision {fp['precision'] * 100:.0f}% against the baseline",
                "status": "ok" if fp["recall"] >= 0.85 else ("warn" if fp["recall"] >= 0.65 else "fail"),
                "detail": "The same comparison at file level.",
                "data": fp,
            }
        )
    elif items:
        rows.append(
            {
                "id": "treesitter_missing",
                "what": "Independent tree-sitter parse",
                "value": "skipped (tree-sitter-language-pack not installed)",
                "status": "info",
                "detail": "Install optional extra `gitgalaxy[tri-comparison]` to enable the tree-sitter call-graph self-check.",
            }
        )
    return rows, base


def rating(rows: list[dict[str, Any]], lang: str) -> dict[str, Any] | None:
    """Live agreement rating on this repository + standing compiler-grade rating from research."""
    order = {"ok": 0, "info": 0, "warn": 1, "fail": 2}
    cg = [r for r in rows if r["id"] in ("calls", "filepairs", "functions", "coverage", "imports")]
    if not cg:
        return None
    worst = max(cg, key=lambda r: order[r["status"]])
    label = {"ok": "Good", "warn": "Fair", "fail": "Limited"}[worst["status"]]
    st = STANDING.get(lang)
    st_label = None
    if st:
        st_label = "Good" if st["recall"] >= 0.85 else ("Fair" if st["recall"] >= 0.65 else "Limited")
    text = (
        f"Consistency with an independent check on this repository: {label}. "
        "(A name-matching check does not predict compiler-grade recall.)"
    )
    if st:
        text += (
            f" Standing rating against a compiler-grade reference ({st['reference']}), from research on pinned "
            f"{lang.upper() if lang == 'c' else lang} repositories: {st_label} "
            f"(precision {st['precision'] * 100:.0f}%, recall {st['recall'] * 100:.0f}%; "
            f"tree-sitter name matcher recall {st['tree_sitter_recall'] * 100:.0f}%). "
            "Every standing recall is below 85%, so hub lists, repair radius and call counts are lower bounds."
        )
    return {
        "label": label,
        "worst_check": worst["id"],
        "standing": st,
        "standing_label": st_label,
        "text": text,
    }
