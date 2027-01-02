# ==============================================================================
# GitGalaxy Core: Mainframe Invocation Resolver (#3200)
#
# PURPOSE:
# `mainframe_boundary.py` reads one file and produces NAMES -- "this LINK runs
# ABNDPROC". This module sees the whole repository and answers "and ABNDPROC is
# src/base/cobol_src/ABNDPROC.cbl". It turns the per-file call sites into
# resolved rows plus the `call`/`exec` edges that join #2992's edge_data.
#
# WHY NOT `NetworkRiskSensor._resolve_target`:
# Two different relations with two different truths.
#   - An IMPORT names a FILE (`COPY CUSTCOPY` -> CUSTCOPY.cpy), so the import
#     resolver matches on path and stem, and a candidate that declares a
#     PROGRAM-ID is DISQUALIFIED: a copybook is a fragment, never a program
#     (#3199).
#   - A CALL names a PROGRAM (`CALL 'SAM2'` -> whichever file declares
#     PROGRAM-ID SAM2), which is the class_data name, not the filename. Those
#     usually coincide and sometimes do not, and a stem lookup cannot tell a
#     program from a copybook that happens to share its name.
# So resolution here is PROGRAM-ID first, and when a PROGRAM-ID is shared by
# several files (zopeneditor's COBOL/SAM2.cbl and multiroot/sam/SAM2.cbl) the
# NEAREST one wins -- the reading the answer key records, and the one that
# matches how the target is really chosen, by library concatenation order at
# link-edit or CICS-install time. Both resolvers now break a tie on proximity
# (core/path_proximity.py), but they still disagree about what a tie MEANS: a
# call picks one, an import that is still ambiguous draws nothing.
#
# THE EDGES ARE A SEPARATE KIND, AND SINCE #3237 THEY ARE IN THE GRAPH.
# `edge_kind` is 'call'/'exec', never 'import'. #3200 kept them out of the
# DiGraph so it could ship with a zero-diff golden master; #3333 then put
# confident function calls into every other language's graph, which left this
# family the one exception (CBSA's ABNDPROC, LINKed from 23 programs, ranked 0).
# #3237 settled it the #3333 way: every RESOLVED edge here -- a static or
# VALUE-resolved CALL, a LINK / XCTL, an EXEC PGM= or of a procedure -- joins the graph at
# CALL_EDGE_WEIGHT wherever no import or function call already joins the pair
# (NetworkRiskSensor.build_dependency_graph), so pagerank_score, popularity,
# internal_dependency_links, betweenness and blast radius count runtime
# invocation for mainframe code as they do for every language. An unresolved
# target has no edge, so it adds nothing. An error-path LINK (ABNDPROC, the
# abend handler) counts like any other: no language's graph knows which calls
# are error paths. edge_data keeps one row per (src, dst, kind) from this list;
# a pair is counted once in the graph, so #2992's reconciliation is "distinct
# neighbours over every kind == internal_dependency_links / popularity", which
# tests/tools_recorders/test_edge_data.py asserts.
# ==============================================================================
from pathlib import Path
from typing import Any

from gitgalaxy.core.mainframe_boundary import TRANSACTION_ROUTING_VERBS
from gitgalaxy.core.path_proximity import nearest_path
from gitgalaxy.core.unicode_paths import nfc

# Languages whose `classes` entries are program declarations a call can target.
# cobol only today: a JCL `EXEC PGM=` and a COBOL `CALL` both name a COBOL
# program. pli/rexx declare callable units too, but neither is a documented
# target of these verbs yet, so widening this is a measured change, not a guess.
#
# #3199 reads the same fact from the other side: if a `classes` entry here is a
# whole program, then a candidate file that has one is not a copybook, which is
# how `COPY ACCTCTRL` tells ACCTCTRL.cpy from the ACCTCTRL.cbl beside it. Adding
# a language here therefore has to be right for both readings.
PROGRAM_DECLARING_LANGUAGES = ("cobol",)

# #3495: languages whose call target is an executable UNIT, not a `classes` entry.
# An HLASM program is named by its control section -- `name CSECT` / `RSECT` /
# `START`, or `name DFHEIENT` for a command-level CICS program -- which the hlasm
# func_start rule yields as the file's functions; its `classes` are DSECTs,
# storage layouts no verb can call. Without it walmartlabs/zECS's COBOL
# `LINK PROGRAM('ZECS002')` never reached ZECS002.asm. Kept apart from
# PROGRAM_DECLARING_LANGUAGES because #3199 reads that tuple as "this file is a
# program, not a copybook", which a unit-bearing HLASM macro member is not.
UNIT_DECLARED_PROGRAM_LANGUAGES = ("hlasm",)

# #3491: a PL/I program is reached two ways. CICS LINK / XCTL name the LOAD
# MODULE -- the member, i.e. the file stem (navikt/DSF `XCTL PROGRAM('R0010420')`
# runs R0010420.pli, whose main procedure is labelled R001B1) -- and a `CALL`
# names an ENTRY, the outermost procedure's label (DSF's `CALL P9956_BER_G_CICS`
# reaches the member R0019956.pli that defines it). Internal procedures are
# never indexed: calling one stays a function-level edge.
MEMBER_NAMED_PROGRAM_LANGUAGES = ("pli", "rexx")

# #5736: a SQL `CALL name` names a routine another SQL file creates, never a COBOL
# program: sites from these languages resolve against a SQL-only index.
SQL_ROUTINE_LANGUAGES = ("db2_sql", "postgresql")

# `CALL`/`LINK`/`XCTL` are COBOL-side invocations; `EXEC PGM` is JCL's.
_EXEC_VERBS = ("EXEC PGM",)

# #10724: the CICS program transfers, with the `fcall_data` kind each one is. No
# `calls_out` carries them (EXEC blocks are masked there), so `unit_call_sites`
# draws their unit-level row. LINK and LOAD return; XCTL does not.
_UNIT_ROW_KINDS = {"LINK": "call", "XCTL": "transfer", "LOAD": "call", "REXX_HOST": "call"}


def _declared_programs(f: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """The programs this file declares: (NAME, "class" / "function", the declaring unit).

    #3815: names are NFC and upper-cased, as the stored paths are, so a name spelled
    decomposed in the source (or on a macOS-exported file name) meets the composed one."""
    lang = str(f.get("lang_id", "")).lower()
    if lang in MEMBER_NAMED_PROGRAM_LANGUAGES:
        functions = f.get("functions", []) or []
        if not functions:  # a member with no procedure is %INCLUDE text, not a program
            return []
        # The outermost procedure opens first (`functions` is ordered by size).
        outer = min(functions, key=lambda fn: int(fn.get("start_line") or 0))
        names = {nfc(Path(f.get("path", "")).stem.upper()), nfc(str(outer.get("name", "")).strip().upper())}
        return [(n, "function", outer) for n in sorted(names) if n]
    if lang in UNIT_DECLARED_PROGRAM_LANGUAGES:
        kind, key = "function", "functions"
    elif lang in PROGRAM_DECLARING_LANGUAGES:
        kind, key = "class", "classes"
    else:
        return []
    named = ((str(u.get("name", "")).strip().upper(), u) for u in f.get(key, []) or [])
    return [(nfc(name), kind, u) for name, u in named if name]


def entry_point_programs(f: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """#10729: (ENTRY NAME, the declaring program's `classes` unit) for each `ENTRY 'X'` of a COBOL file.

    An ENTRY statement gives its program a second name a CALL can use (Enterprise COBOL
    Language Reference, ENTRY statement). The owner is the last program that opens at or
    before the statement: a contained program may not have one, so batched programs are
    the only way a member holds several owners."""
    if str(f.get("lang_id", "")).lower() not in PROGRAM_DECLARING_LANGUAGES:
        return []
    programs = sorted(f.get("classes", []) or [], key=lambda c: int(c.get("start_line") or 0))
    found: list[tuple[str, dict[str, Any]]] = []
    for row in f.get("entry_points", []) or []:
        if row.get("kind") != "ENTRY" or not row.get("entry_name"):
            continue
        owners = [c for c in programs if int(c.get("start_line") or 0) <= int(row.get("line") or 0)]
        if owners:
            found.append((nfc(str(row["entry_name"]).upper()), owners[-1]))
    return found


def _entry_index(parsed_files: list[dict[str, Any]]) -> dict[str, list[str]]:
    """#10729: ENTRY name -> the paths declaring it. Read only for a CALL no PROGRAM-ID answers."""
    index: dict[str, list[str]] = {}
    for f in parsed_files:
        for name, _unit in entry_point_programs(f):
            index.setdefault(name, []).append(f.get("path", ""))
    return index


def program_index(parsed_files: list[dict[str, Any]]) -> dict[str, list[str]]:
    """PROGRAM-ID (upper-cased, NFC) -> the paths declaring it, in scan order."""
    index: dict[str, list[str]] = {}
    for f in parsed_files:
        for name, _kind, _unit in _declared_programs(f):
            index.setdefault(name, []).append(f.get("path", ""))
    return index


def _sql_routine_index(parsed_files: list[dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """#5736: dialect -> routine name (upper-cased, NFC, unquoted) -> the SQL files of that dialect creating it."""
    index: dict[str, dict[str, list[str]]] = {}
    for f in parsed_files:
        lang = str(f.get("lang_id", "")).lower()
        if lang not in SQL_ROUTINE_LANGUAGES:
            continue
        for fn in f.get("functions", []) or []:
            name = str(fn.get("name", "")).strip().strip('"').upper()
            if name:
                index.setdefault(lang, {}).setdefault(nfc(name), []).append(f.get("path", ""))
    return index


def _pli_included_procedures(parsed_files: list[dict[str, Any]]) -> set[str]:
    """#3491: names that are only ever NESTED PL/I procedures. navikt/DSF splits a
    program into %INCLUDE members (R00153NC.pli is pasted into R0015301.pli), and a
    member calls its includer's internal procedures (`CALL P020_SKRIV_BARN_AV_TRANHIST`,
    defined inside R0015301). After include expansion that is an internal call, a
    function-level edge -- not a program call site -- so it is dropped here, where
    the whole repository is visible. A name some file declares as its OUTERMOST
    procedure (an entry another program can CALL) is never dropped."""
    nested: set[str] = set()
    outer: set[str] = set()
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() not in MEMBER_NAMED_PROGRAM_LANGUAGES:
            continue
        functions = sorted(f.get("functions", []) or [], key=lambda fn: int(fn.get("start_line") or 0))
        for i, fn in enumerate(functions):
            name = str(fn.get("name", "")).strip().upper()
            (outer if i == 0 else nested).add(name)
    return nested - outer


def _declares_siblings(f: dict[str, Any]) -> bool:
    """#4447: True when this COBOL member declares more than one program (nested programs
    or several in one source member), so a CALL naming one of them may be a sibling call."""
    if str(f.get("lang_id", "")).lower() not in PROGRAM_DECLARING_LANGUAGES:
        return False
    names = {str(c.get("name", "")).strip().upper() for c in f.get("classes", []) or []}
    return len(names - {""}) > 1


def _pick_program(
    candidates: list[str],
    target: str,
    src_path: str,
    ambiguities: list[dict[str, Any]] | None = None,
) -> str | None:
    """The file a call to `target` runs, among the `candidates` declaring that name (#4419).

    Real estates keep forks of a program (`ORDV#OLD`, `ORDVAL2`) whose source still says
    the original PROGRAM-ID, so several members hold it. The program object a CALL loads is
    built from the member of that name (Enterprise COBOL Programming Guide: the PROGRAM-ID
    must equal the program object's name), so a member whose stem IS the target is the
    evidence and wins, nearest first. When no member is named for it the old rule stands --
    the nearest declarer -- but the pick is a guess, so it is recorded in `ambiguities`
    (for the scan summary) instead of being made silently. One candidate is never ambiguous."""
    if len(candidates) <= 1:
        return nearest_path(candidates, src_path)
    name = nfc(target.upper())
    named = [c for c in candidates if nfc(Path(c).stem.upper()) == name]
    if named:
        return nearest_path(named, src_path)
    chosen = nearest_path(candidates, src_path)
    if ambiguities is not None and chosen is not None:
        ambiguities.append(
            {"src_path": src_path, "target": name, "chosen": chosen, "candidates": sorted(set(candidates))}
        )
    return chosen


def resolve_invocations(
    parsed_files: list[dict[str, Any]],
    ambiguities: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Resolve every extracted call site, and aggregate the resolved ones into edges.

    Returns `(call_sites, edges)`:
      - `call_sites` is EVERY site, resolved or not. A site whose target name could
        not be read (a CALL through an identifier with no VALUE clause) keeps
        `target: None`; one whose target is not a program in this repository
        (`CALL 'CEEGMT'`, `EXEC PGM=IEFBR14`) keeps its target and gets
        `resolved_path: None`. That is #3200's "unresolved targets are recorded
        nowhere", answered: they are rows, not silence.
      - `edges` is one row per (src, dst, kind) pair with a `call_sites` count,
        shaped like #2992's import edges so edge_data takes them unchanged. It
        also holds an `exec` edge per JCL step running a procedure member (#10727),
        which has no `call_sites` row.

    `ambiguities`, when given, collects the sites whose PROGRAM-ID several members declare
    and none is named for (#4419): src_path, target, the chosen path and all candidates.
    """
    index = program_index(parsed_files)
    sql_index = _sql_routine_index(parsed_files)
    entry_index = _entry_index(parsed_files)
    included = _pli_included_procedures(parsed_files)
    sites: list[dict[str, Any]] = []
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    for f in parsed_files:
        src_path = f.get("path", "")
        is_pli = str(f.get("lang_id", "")).lower() in MEMBER_NAMED_PROGRAM_LANGUAGES
        lang = str(f.get("lang_id", "")).lower()
        site_index = sql_index.get(lang, {}) if lang in SQL_ROUTINE_LANGUAGES else index
        for site in f.get("call_sites", []) or []:
            target = site.get("target")
            if is_pli and site.get("verb") == "CALL" and str(target or "").upper() in included:
                continue  # an internal procedure of the program that %INCLUDEs this member
            resolved = None
            # A TRANSID-routing site's target is a transaction id, not a program:
            # it resolves through the CSD map (resolve_transactions), so it is
            # never matched against the PROGRAM-ID index here. It still rides in
            # call_site_data as a row, just with no program destination.
            if target and site.get("verb") not in TRANSACTION_ROUTING_VERBS:
                name = nfc(str(target).upper())
                candidates = site_index.get(name, [])
                # #10729: only CALL reaches an alternate entry point; LINK, XCTL and EXEC PGM name a program.
                if not candidates and site.get("verb") == "CALL" and lang not in SQL_ROUTINE_LANGUAGES:
                    candidates = entry_index.get(name, [])
                resolved = _pick_program(candidates, str(target), src_path, ambiguities)
                # A program calling itself is recursion, not an edge: the
                # import graph drops self-edges for the same reason. #4447: but a member
                # that holds SEVERAL programs (nested / batched, `END PROGRAM`-closed) can
                # CALL a sibling declared in the same member -- the target IS this member,
                # and the site resolves to it (the answer key's `resolves_to`). The pair
                # still draws no edge below (a file does not depend on itself).
                if resolved == src_path and not _declares_siblings(f):
                    resolved = None

            record = dict(site)
            record["src_path"] = src_path
            record["resolved_path"] = resolved
            sites.append(record)

            if not resolved or resolved == src_path:
                continue
            kind = "exec" if site.get("verb") in _EXEC_VERBS else "call"
            _add_site(edges, src_path, resolved, kind)

    for src_path, dst_path in _procedure_calls(parsed_files):
        _add_site(edges, src_path, dst_path, "exec")

    ordered = sorted(edges.values(), key=lambda e: (e["src"], e["dst"], e["edge_kind"]))
    return sites, ordered


def _procedure_calls(parsed_files: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """#10727: (caller path, procedure member path) for each JCL step that runs a procedure member.

    `EXEC name` / `EXEC PROC=name` (z/OS MVS JCL Reference, EXEC statement). A procedure
    member is a JCL file with a step and no JOB statement, named by its file stem; among
    several the nearest wins. An in-stream procedure of the same job takes precedence, so
    such a call reaches no member. Read from `job_flow`, so a call adds no call_site row."""
    members: dict[str, list[str]] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "jcl":
            continue
        kinds = {r.get("kind") for r in f.get("job_flow", []) or []}
        if "STEP" in kinds and "JOB" not in kinds:
            path = f.get("path", "")
            members.setdefault(nfc(Path(path).stem.upper()), []).append(path)

    calls: list[tuple[str, str]] = []
    for f in parsed_files:
        src_path = f.get("path", "")
        instream: set[str] = set()  # in-stream procedures the current job has defined so far
        # A library member is found by its member name, so the label on its own PROC statement defines nothing
        # (CardDemo's TRANREPT.prc opens with `//REPROC PROC` and then runs the member REPROC).
        in_job = any(row.get("kind") == "JOB" for row in f.get("job_flow", []) or [])
        for row in f.get("job_flow", []) or []:
            if row.get("kind") == "JOB":
                instream = set()
                continue
            if row.get("in_proc") and in_job:
                instream.add(nfc(str(row["in_proc"]).upper()))
            name = nfc(str(row.get("proc") or "").upper())
            if row.get("kind") != "STEP" or not name or name in instream:
                continue
            resolved = nearest_path(members.get(name, []), src_path)
            if resolved and resolved != src_path:
                calls.append((src_path, resolved))
    return calls


def _add_site(edges: dict[tuple[str, str, str], dict[str, Any]], src: str, dst: str, kind: str) -> None:
    """Count one call site on the (src, dst, kind) edge: one unit of weight per site, matching
    the import edge's "1.0 per plain import". The graph weighs the edge at CALL_EDGE_WEIGHT,
    as a function call (#3237)."""
    edge = edges.setdefault(
        (src, dst, kind), {"src": src, "dst": dst, "edge_kind": kind, "weight": 0.0, "call_sites": 0}
    )
    edge["weight"] += 1.0
    edge["call_sites"] += 1


def _enclosing_unit(f: dict[str, Any], line: int) -> dict[str, Any] | None:
    """The innermost function (paragraph, procedure, CSECT) of `f` holding `line`."""
    holding = []
    for fn in f.get("functions", []) or []:
        start = int(fn.get("start_line") or 0)
        end = int(fn.get("end_line") or 0) or start + int(fn.get("loc") or 0) - 1
        if start <= line <= end:
            holding.append(fn)
    return max(holding, key=lambda fn: int(fn.get("start_line") or 0), default=None)


def unit_call_sites(
    parsed_files: list[dict[str, Any]],
    sites: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """#10724: the unit-level rows for literal CICS LINK / XCTL sites, shaped like `resolve_calls` sites.

    `sites` is `resolve_invocations`' list and `fcall_sites` the rows the call resolver
    already made: a unit that also reaches the program by CALL keeps that one row. Only a
    LITERAL operand: a variable one, even with a VALUE clause, would need data flow."""
    by_path = {f.get("path", ""): f for f in parsed_files}
    declared: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
    paths: dict[str, set[str]] = {}
    for f in parsed_files:
        for name, dst_kind, unit in _declared_programs(f):
            declared.setdefault((f.get("path", ""), name), (dst_kind, unit))
            paths.setdefault(name, set()).add(f.get("path", ""))

    def key(path: str, name: str, line: int, callee: str) -> tuple[str, str, int, str]:
        return path, name, line, nfc(callee.upper())

    seen = {key(s["src_path"], s["src_name"], s["src_line"], str(s["callee"])) for s in fcall_sites}

    # `call` first: a unit that both LINKs and XCTLs one program keeps the `call` row.
    # Also include aliased PL/I CALLs (FETCH ... TITLE / EXTERNAL('name'), where target != operand).
    def _is_unit_site(s: dict[str, Any]) -> bool:
        if s.get("form") != "literal" or not s.get("resolved_path"):
            return False
        if s.get("verb") in _UNIT_ROW_KINDS:
            return True
        return s.get("verb") == "CALL" and bool(s.get("target")) and s.get("target") != s.get("operand")

    wanted = sorted(
        (s for s in sites if _is_unit_site(s)),
        key=lambda s: _UNIT_ROW_KINDS.get(s["verb"], "call") != "call",
    )
    rows: list[dict[str, Any]] = []
    for site in wanted:
        src_path, dst_path, callee = site["src_path"], site["resolved_path"], str(site["target"])
        caller = _enclosing_unit(by_path[src_path], int(site.get("line") or 0))
        if caller is None:
            continue
        src_name, src_line = str(caller.get("name") or ""), int(caller.get("start_line") or 0)
        row_key = key(src_path, src_name, src_line, callee)
        if row_key in seen:
            continue
        seen.add(row_key)
        name = nfc(callee.upper())
        dst_kind, dst = declared[(dst_path, name)]
        # As `_pick_program`: one declarer is `unique`, a member named for the target
        # is evidence, and any other pick among several is a guess.
        if len(paths[name]) == 1:
            step, resolution = "unique", "unique"
        elif nfc(Path(dst_path).stem.upper()) == name:
            step, resolution = "proximate", "unique"
        else:
            step, resolution = "nearest", "ambiguous"
        rows.append(
            {
                "src_path": src_path,
                "src_name": src_name,
                "src_line": src_line,
                "src_synthetic": bool(caller.get("is_synthetic_slice")),
                "callee": callee,
                "kind": _UNIT_ROW_KINDS.get(site["verb"], "call"),
                "qualifier": "",
                "step": step,
                "resolution": resolution,
                "candidates": len(paths[name]),
                "dst_path": dst_path,
                "dst_name": str(dst.get("name") or ""),
                "dst_line": int(dst.get("start_line") or 0),
                "dst_kind": dst_kind,
                "dst_class_path": None,
                "dst_class_name": None,
            }
        )
    # CALL-PLI-020: EXEC SQL CALL [schema.]proc in embedded SQL (already extracted into sql_statements).
    for f in parsed_files:
        src_path = f.get("path", "")
        for stmt in f.get("sql_statements", []) or []:
            if stmt.get("verb") != "CALL" or not stmt.get("routine"):
                continue
            callee = str(stmt["routine"]).rsplit(".", 1)[-1].strip()
            name = nfc(callee.upper())
            if not name or name not in paths:
                continue
            dst_path = _pick_program(sorted(paths[name]), callee, src_path)
            if not dst_path or dst_path == src_path or (dst_path, name) not in declared:
                continue
            caller = _enclosing_unit(f, int(stmt.get("line") or 0))
            if caller is None:
                continue
            src_name, src_line = str(caller.get("name") or ""), int(caller.get("start_line") or 0)
            row_key = key(src_path, src_name, src_line, callee)
            if row_key in seen:
                continue
            seen.add(row_key)
            dst_kind, dst = declared[(dst_path, name)]
            if len(paths[name]) == 1:
                step, resolution = "unique", "unique"
            elif nfc(Path(dst_path).stem.upper()) == name:
                step, resolution = "proximate", "unique"
            else:
                step, resolution = "nearest", "ambiguous"
            rows.append(
                {
                    "src_path": src_path,
                    "src_name": src_name,
                    "src_line": src_line,
                    "src_synthetic": bool(caller.get("is_synthetic_slice")),
                    "callee": callee,
                    "kind": "call",
                    "qualifier": "",
                    "step": step,
                    "resolution": resolution,
                    "candidates": len(paths[name]),
                    "dst_path": dst_path,
                    "dst_name": str(dst.get("name") or ""),
                    "dst_line": int(dst.get("start_line") or 0),
                    "dst_kind": dst_kind,
                    "dst_class_path": None,
                    "dst_class_name": None,
                }
            )
    # CALL-HLASM-015: EXEC CICS START TRANSID('TRN1') routed through a CSD DEFINE TRANSACTION -> PROGRAM.
    tx_map: dict[str, tuple[str, str]] = {}
    for txn in resolve_transactions(parsed_files):
        tid = nfc(str(txn.get("transid") or "").upper())
        pgm = nfc(str(txn.get("program") or "").upper())
        rpath = txn.get("resolved_path")
        if tid and pgm and rpath:
            tx_map.setdefault(tid, (rpath, pgm))
    if tx_map:
        for site in sites:
            if site.get("verb") != "START TRANSID" or site.get("form") != "literal" or not site.get("target"):
                continue
            hit = tx_map.get(nfc(str(site["target"]).upper()))
            if not hit:
                continue
            dst_path, name = hit
            src_path = site["src_path"]
            if dst_path == src_path or (dst_path, name) not in declared:
                continue
            caller = _enclosing_unit(by_path[src_path], int(site.get("line") or 0))
            if caller is None:
                continue
            src_name, src_line = str(caller.get("name") or ""), int(caller.get("start_line") or 0)
            row_key = key(src_path, src_name, src_line, name)
            if row_key in seen:
                continue
            seen.add(row_key)
            dst_kind, dst = declared[(dst_path, name)]
            if len(paths[name]) == 1:
                step, resolution = "unique", "unique"
            elif nfc(Path(dst_path).stem.upper()) == name:
                step, resolution = "proximate", "unique"
            else:
                step, resolution = "nearest", "ambiguous"
            rows.append(
                {
                    "src_path": src_path,
                    "src_name": src_name,
                    "src_line": src_line,
                    "src_synthetic": bool(caller.get("is_synthetic_slice")),
                    "callee": name,
                    "kind": "call",
                    "qualifier": "",
                    "step": step,
                    "resolution": resolution,
                    "candidates": len(paths[name]),
                    "dst_path": dst_path,
                    "dst_name": str(dst.get("name") or ""),
                    "dst_line": int(dst.get("start_line") or 0),
                    "dst_kind": dst_kind,
                    "dst_class_path": None,
                    "dst_class_name": None,
                }
            )
    return rows


def resolve_transactions(parsed_files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve each CSD transaction's PROGRAM to the file that declares it (#3211-followup).

    A `DEFINE TRANSACTION(TTTT) ... PROGRAM(PPPP)` record (extracted from a `.csd`
    deck or a DFHCSDUP SYSIN inside a JCL job) names a program by PROGRAM-ID, the
    same relation `resolve_invocations` resolves for a CALL -- so it reuses the
    PROGRAM-ID index and the nearest-match tie-break. Each returned record keeps
    the transaction fields and adds `src_path` (the deck that defines it) and
    `resolved_path` (the program's file, or None for a program not in this
    repository -- a system transaction or one whose module is external).

    Unlike calls, a transaction never self-resolves: a CSD deck is not a program,
    so `resolved_path == src_path` cannot happen and is not special-cased.
    """
    index = program_index(parsed_files)
    out: list[dict[str, Any]] = []
    for f in parsed_files:
        src_path = f.get("path", "")
        for txn in f.get("transaction_defs", []) or []:
            program = txn.get("program")
            resolved = (
                _pick_program(index.get(nfc(str(program).upper()), []), str(program), src_path) if program else None
            )
            record = dict(txn)
            record["src_path"] = src_path
            record["resolved_path"] = resolved
            out.append(record)
    out.sort(key=lambda t: (t.get("src_path", ""), int(t.get("line", 0) or 0), t.get("transid", "")))
    return out
