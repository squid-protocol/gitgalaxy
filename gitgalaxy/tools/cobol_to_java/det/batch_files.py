"""FILE-CONTROL and FD entries, and the DetFiles handle each file runs through in a det port, out of
`det/program.py` (#7444).

`file_handles` is the part of `program._translate` that binds each SELECT: a sort file, a sequential, variable-length,
indexed (KSDS, alternate keys, varying) or relative file, or the reason it stays refused (`fd.why`).
`program.py` imports every name back, so `program.file_control` and the rest still resolve."""

from __future__ import annotations

import re
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import expr as E
from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.source import Line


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


def file_handles(
    *,
    gen: G.Gen,
    prog: G.Program,
    proc: S.Procedure,
    records: list,
    lines: list,
    roots: dict,
    sizes: dict[int, int],
    stub: str,
    repos: dict[str, str],
    estate: dict[str, str] | None,
    batch: bool,
    inferred: list[str],
) -> tuple[list[str], list[str], list]:
    """Each FILE-CONTROL file of the program as a `G.FileDef` in `prog.files`, with its DetFiles handle or the reason
    it has none (`fd.why`). Returns (field declarations, constructor inits, repositories the constructor takes);
    appends to `inferred` the bindings read from the estate."""
    from gitgalaxy.tools.cobol_to_java.det.program import _storage_name  # (the host: late-bound)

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
    return file_decls, file_inits, ctor_repos
