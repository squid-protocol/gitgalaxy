# jcl_proc.py -- #8413 slice 2: resolve a job's procedure calls into the steps and DDs the system runs.
#
# `resolve_job(text, libraries, job)` returns, per EXEC of the job (a procedure call is one entry per procedure step,
# keyed `CALLSTEP.PROCSTEP`), the program, PARM, COND and the DSN-naming DDs after: symbolic parameters (EXEC value >
# PROC default > SET, Table 13; a nullified symbol is empty), EXEC `PARM.procstep=` / `COND.procstep=` overrides, `procstep.ddname`
# DD overrides and added DDs, INCLUDE, and the JCLLIB ORDER search (first library holding the member wins).
# `expand_flow_rows(rows, job, text, libraries)` splices a call's procedure steps (in-stream or library member) into `jcl_job_flow` rows as `CALLSTEP.PROCSTEP` so
# `jcl_flow.JclFlow` can answer `IF (CALLSTEP.PROCSTEP.RC = 0)`.
#
# Procedure search (JCL Reference, "Using a procedure", p. 26): the job's in-stream procedure first, then the JCLLIB ORDER
# libraries in the order coded ("JCLLIB", ORDER=, apostrophes removed and earlier SET symbols substituted); an INCLUDE group is searched the same way ("Considerations for using
# INCLUDE groups", p. 376). Duplicate symbols (p. 36-37): the first on an EXEC or a PROC statement wins, the last on a SET.
# Unqualified EXEC PARM= goes to the first procedure step only (the others' PARM are nullified); unqualified COND= to every step.
# A4: a nested procedure's steps are keyed CALLSTEP.PROCSTEP naming the PGM step itself (levels flattened, as the manual's
# "equivalent statements" do). Nested calls (15 levels), INCLUDE groups inside a procedure (and inside an INCLUDE group),
# and DD kind overrides (DUMMY / DSN=NULLFILE nullify a DSN, a DSN other than NULLFILE nullifies a DUMMY) are resolved.
# Refused by name (JclProcRefused): an unqualified PARM= / COND= together with the .procstep form on one call, a symbolic
# assigned nowhere, a * / DATA override of a DD that names a DSN (a SYSOUT override replaces it, #10086),
# a backward reference procstep.procstep.ddname or a modifying statement for a step that is absent or itself a call,
# EXEC PARM= / COND= on a call of a procedure that calls procedures, nesting past 15 levels (invalid, pp. 32, 376), an INCLUDE
# group holding JOB / PROC / PEND / JCLLIB (invalid, p. 376), a SET inside a procedure naming a symbol its EXEC / PROC assigns, or
# holding a symbol in its value (a group, job-level or in a procedure, is spliced whole, EXEC and SET included, p. 376), a member found
# in no library, an IF/THEN/ELSE construct inside a procedure (its relations name procedure steps the call renames). An OUTPUT statement in an INCLUDE group adds no DD and is skipped.
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from typing import Any

from gitgalaxy.core.job_flow import _parm, _split, _statements, _unquote, jcl_job_flow


class JclProcRefused(ValueError):
    """A construct this resolver does not carry: refused by name, never guessed."""


_SYMBOLIC = re.compile(r"&([A-Z@#$][A-Z0-9@#$]{0,7})\.?", re.I)
_AMPERSANDS = re.compile(rf"&&|{_SYMBOLIC.pattern}", re.I)
_COND_STEP = re.compile(r"(\(\s*\d+\s*,\s*[A-Z]{2}\s*,\s*)([A-Z@#$][A-Z0-9@#$]*)(\s*\))", re.I)


def _first_wins(ops: list[tuple[str | None, str]]) -> dict[str, str]:
    """Keyword operands with the first of a duplicated key kept (duplicate JCL symbols on EXEC / PROC, p. 36-37)."""
    out: dict[str, str] = {}
    for k, v in ops:
        if k and k not in out:
            out[k] = v
    return out


def _keyword(field: str, key: str) -> str:
    """The value of a keyword operand (`ORDER=(...)`, `MEMBER=X`) on a statement, empty when it is not coded."""
    return dict(_split(field)).get(key, "")


def _substitute(text: str | None, values: Mapping[str, str]) -> str | None:
    """`&NAME.` -> value (the period ends the name and is consumed); `&NAME` followed by anything else -> value. `&&`
    is taken first and left as written (a temporary dataset's `&&NAME`, or a PARM's literal ampersand: `_passed`)."""
    if text is None:
        return None

    def sub(m: re.Match[str]) -> str:
        if m.group(1) is None:
            return m.group(0)
        name = m.group(1).upper()
        if name not in values:
            raise JclProcRefused(
                f"symbolic parameter &{name} is assigned nowhere: invalid, every JCL symbol coded must have a value (p. 37)"
            )
        return values[name]

    return _AMPERSANDS.sub(sub, text)


def _passed(parm: str | None, values: Mapping[str, str]) -> str | None:
    """The text a step's PARM passes the program: symbols substituted, apostrophes and parentheses taken off, then each
    `&&` made one `&` (JCL Reference, "Character sets": "The system treats double ampersands as a single character")."""
    text = _parm(_substitute(parm, values))
    return text if text is None else text.replace("&&", "&")


def _jcllib_order(stmts: list[tuple[int, str, str, str]]) -> list[str]:
    """The libraries a job's JCLLIB ORDER names, in order: each SET symbol assigned before the statement substituted and
    a library name's apostrophes removed (JCL Reference, JCLLIB ORDER: "Library names can be enclosed in apostrophes").
    ASSUMED: JCL symbols are substituted in ORDER as in any later statement (the JCLLIB pages re-read for this do not
    say). A symbol no earlier SET assigns, or a SET value that itself holds a symbol, is refused by name."""
    values: dict[str, str] = {}
    for _line, _name, op, field in stmts:
        if op == "SET":
            values.update({k.upper(): _parm(v, sublist=False) or "" for k, v in _split(field) if k})
        elif op == "JCLLIB":
            raw = _substitute(_keyword(field, "ORDER"), values) or ""
            if "&" in raw:
                raise JclProcRefused("a SET value holding a symbol, used in JCLLIB ORDER, is not answered")
            return [_unquote(x.strip()).upper() for x in raw.strip("()").split(",") if x.strip()]
    return []


def _find(member: str, order: list[str], libraries: Mapping[str, Mapping[str, str]]) -> str:
    for lib in order:
        if member in libraries.get(lib, {}):
            return libraries[lib][member]
    raise JclProcRefused(f"member {member} is in no library of ORDER={order}")


def _dd_keys(field: str) -> dict[str, str]:
    """A DD statement's keyword operands, plus `DUMMY` (bare DUMMY, or DSN=NULLFILE: same effect) and `*` (DD * / DATA)."""
    ops = _split(field)
    keyed = {k: v for k, v in ops if k}
    for k, v in ops:
        if not k and v.upper() == "DUMMY":
            keyed["DUMMY"] = ""
        elif not k and (v == "*" or v.upper() == "DATA"):
            keyed["*"] = ""
    if (keyed.get("DSN") or keyed.get("DSNAME") or "").upper() == "NULLFILE":
        keyed["DUMMY"] = ""
    return keyed


def _dd_dsn(dk: Mapping[str, str], values: Mapping[str, str]) -> str | None:
    """The DSN a DD names after symbol substitution; None for a DUMMY / NULLFILE DD or one with no DSN."""
    dsn = _substitute(dk.get("DSN") or dk.get("DSNAME"), values)
    return None if "DUMMY" in dk else dsn


_MAX_LEVELS = 15


def _include_statements(
    member: str, order: list[str], libraries: Mapping[str, Mapping[str, str]], depth: int = 1
) -> list[tuple[int, str, str, str]]:
    """The statements of INCLUDE group `member`, nested INCLUDEs spliced in place (the group replaces the statement)."""
    if depth > _MAX_LEVELS:
        raise JclProcRefused(f"INCLUDE nested past {_MAX_LEVELS} levels is invalid (p. 376)")
    out: list[tuple[int, str, str, str]] = []
    for st in _statements(_find(member, order, libraries)):
        if st[2] == "INCLUDE":
            out += _include_statements(_keyword(st[3], "MEMBER").upper(), order, libraries, depth + 1)
        elif st[2] in ("JOB", "PROC", "PEND", "JCLLIB"):
            raise JclProcRefused(f"an INCLUDE group cannot hold a {st[2]} statement (invalid, p. 376)")
        else:
            out.append(st)
    return out


def _splice_body(
    body: list[tuple[int, str, str, str]], order: list[str], libraries: Mapping[str, Mapping[str, str]]
) -> list[tuple[int, str, str, str]]:
    """A procedure's statements with each INCLUDE replaced by its group (EXEC and SET included, p. 376)."""
    out: list[tuple[int, str, str, str]] = []
    for st in body:
        if st[2] == "INCLUDE":
            out += _include_statements(_keyword(st[3], "MEMBER").upper(), order, libraries)
        else:
            out.append(st)
    return out


def _apply_sets(text: str | None, local: Mapping[str, str]) -> str | None:
    """Substitute only the symbols a SET inside the procedure has assigned so far; any other symbol is left for the call."""
    if text is None or not local:
        return text
    return _AMPERSANDS.sub(lambda m: local.get((m.group(1) or "").upper(), m.group(0)), text)


def _splice_includes(
    stmts: list[tuple[int, str, str, str]], libraries: Mapping[str, Mapping[str, str]]
) -> list[tuple[int, str, str, str]]:
    """The job's statements with each job-level INCLUDE replaced by its group (EXEC and SET included, p. 376): symbol values
    a group's SET assigns hold for the statements after it. An INCLUDE inside an in-stream PROC .. PEND is left for the proc."""
    out: list[tuple[int, str, str, str]] = []
    order: list[str] = []
    in_proc = False
    for st in stmts:
        if st[2] == "JCLLIB":
            order = _jcllib_order(stmts)
        elif st[2] == "PROC":
            in_proc = True
        elif st[2] == "PEND":
            in_proc = False
        if st[2] == "INCLUDE" and not in_proc:
            out += _include_statements(_keyword(st[3], "MEMBER").upper(), order, libraries)
        else:
            out.append(st)
    return out


def _proc_body(stmts: list[tuple[int, str, str, str]]) -> tuple[dict[str, str], list[tuple[int, str, str, str]]]:
    """The PROC statement's defaults and the statements up to PEND (or the end of a library member)."""
    defaults: dict[str, str] = {}
    body: list[tuple[int, str, str, str]] = []
    for _line, _name, op, field in stmts:
        if op == "PROC":
            defaults = {k: _parm(v, sublist=False) or "" for k, v in _first_wins(_split(field)).items()}
        elif op == "PEND":
            break
        else:
            body.append((_line, _name, op, field))
    return defaults, body


def _job_statements(text: str, job: str) -> list[tuple[int, str, str, str]]:
    out: list[tuple[int, str, str, str]] = []
    inside = False
    for st in _statements(text):
        if st[2] == "JOB":
            inside = st[1] == job.upper()
        if inside:
            out.append(st)
    return out


def _step_dds(stmts: list[tuple[int, str, str, str]]):
    """Walk statements -> ordered steps [{name, pgm, proc, parm, cond, parm_over, cond_over, dd, dd_over}]."""
    steps: list[dict[str, Any]] = []
    # SET statements inside a procedure are in force for the statements after them (rule 4, p. 48)
    local: dict[str, str] = {}
    for _line, name, op, field in stmts:
        if op == "SET":
            for k, v in _split(field):
                if k:
                    local[k.upper()] = _parm(v, sublist=False) or ""
        elif op == "EXEC":
            ops = [(k, _apply_sets(v, local) or "") for k, v in _split(field)]
            keyed = _first_wins(ops)
            bare = [v for k, v in ops if not k]
            proc = (keyed.get("PROC") or (bare[0] if bare else "")).upper() if "PGM" not in keyed else ""
            steps.append(
                {
                    "name": name,
                    "pgm": keyed.get("PGM"),
                    "proc": proc,
                    "parm": keyed.get("PARM"),
                    "cond": keyed.get("COND"),
                    "keyed": keyed,
                    "sets": dict(local),
                    "dd": [],
                    "dd_over": [],
                }
            )
        elif op == "DD" and steps:
            keyed = {k: _apply_sets(v, local) or "" for k, v in _dd_keys(field).items()}
            ddname = name
            target = steps[-1]
            if "." in ddname:
                pstep, _, ddname = ddname.partition(".")
                if "." in ddname:
                    raise JclProcRefused(f"{name}: a backward reference procstep.procstep.ddname is invalid (rule 5)")
                target["dd_over"].append((pstep.upper(), ddname.upper(), keyed))
            elif ddname and target["proc"]:
                # #10086: no procstepname on a call: the step the previous override named, else (None) the first
                last = target["dd_over"][-1][0] if target["dd_over"] else None
                target["dd_over"].append((last, ddname.upper(), keyed))
            else:
                target["dd"].append((ddname.upper(), keyed))
    return steps


def _load_proc(name: str, instream: Mapping[str, Any], order: list[str], libraries: Mapping[str, Mapping[str, str]]):
    if name in instream:
        return instream[name]  # p. 26
    return _proc_body(_statements(_find(name, order, libraries)))


def _expand_call(
    call: dict[str, Any],
    defaults: dict[str, str],
    body: list[tuple[int, str, str, str]],
    set_values: dict[str, str],
    order: list[str] | None = None,
    libraries: Mapping[str, Mapping[str, str]] | None = None,
    instream: Mapping[str, Any] | None = None,
    depth: int = 1,
) -> dict[str, dict[str, Any]]:
    """The steps of one procedure call, each procedure step keyed `CALLSTEP.PROCSTEP`. `set_values` is the symbol layer
    the call inherits (SET values at level 0, the calling procedure's values when nested: Table 13 rule 5)."""
    order, libraries, instream = order or [], libraries or {}, instream or {}
    keyed = call["keyed"]
    reserved = {"PROC", "PGM", "PARM", "COND", "RD", "ACCT", "TIME", "REGION", "ADDRSPC", "DYNAMNBR", "CCSID"}
    exec_values = {
        k: _substitute(_parm(v, sublist=False) or "", set_values) or ""
        for k, v in keyed.items()
        if k not in reserved and "." not in k
    }
    for kw in ("PARM", "COND"):
        if call["proc"] and kw in keyed and any(k.startswith(f"{kw}.") for k in keyed):
            raise JclProcRefused(f"{kw}= together with {kw}.procstep= on one call: precedence is not answered")
    values = {**set_values, **defaults, **exec_values}
    body = _splice_body(body, order, libraries)
    for _l, _n, bop, bfield in body:
        if bop != "SET":
            continue
        for k, v in _split(bfield):
            if k and (k.upper() in defaults or k.upper() in exec_values):
                raise JclProcRefused(
                    f"SET {k} inside a procedure whose call or PROC statement assigns it is not answered"
                )
            if k and "&" in v:
                raise JclProcRefused(f"SET {k} inside a procedure with a symbol in its value is not answered")
    proc_steps = _step_dds(body)
    by_name = {ps["name"].upper(): ps for ps in proc_steps}
    first = proc_steps[0]["name"].upper() if proc_steps else ""
    dd_over = [(pstep or first, ddn, dk) for pstep, ddn, dk in call["dd_over"]]
    for pstep, ddn, _dk in dd_over:
        if pstep not in by_name or by_name[pstep]["proc"]:
            raise JclProcRefused(
                f"{pstep}.{ddn} modifies a step that is absent from the procedure or itself calls one (rule 3)"
            )
    calls_inside = any(ps["proc"] for ps in proc_steps)
    if calls_inside and ("PARM" in keyed or "COND" in keyed):
        raise JclProcRefused("EXEC PARM= / COND= on a call of a procedure that calls procedures is not answered")
    out: dict[str, dict[str, Any]] = {}
    for index, ps in enumerate(proc_steps):
        if ps["proc"]:
            if depth >= _MAX_LEVELS:
                raise JclProcRefused(f"procedure nesting past {_MAX_LEVELS} levels is invalid (p. 32)")
            if any(k in keyed for k in (f"PARM.{ps['name']}", f"COND.{ps['name']}")):
                raise JclProcRefused(
                    "PARM.procstep= / COND.procstep= naming a step that calls a procedure is not answered"
                )
            inner_defaults, inner_body = _load_proc(ps["proc"], instream, order, libraries)
            inner = _expand_call(
                ps, inner_defaults, inner_body, {**values, **ps["sets"]}, order, libraries, instream, depth + 1
            )
            for ikey, ival in inner.items():  # A4: levels flattened under the outermost call step
                out[f"{call['name']}.{ikey.partition('.')[2]}"] = ival
            continue
        key = f"{call['name']}.{ps['name']}"
        parm = keyed.get(f"PARM.{ps['name']}", ps["parm"])
        cond = keyed.get(f"COND.{ps['name']}", ps["cond"])
        if (
            "PARM" in keyed
        ):  # JCL Reference, EXEC PARM: only the first procedure step gets it, later steps' PARM are nullified
            parm = (keyed["PARM"] or None) if index == 0 else None
        if "COND" in keyed:  # EXEC COND: replaces the step's COND, or is added where it has none: every procedure step
            cond = keyed["COND"] or None
        dds: dict[str, str | None] = {}
        for ddn, dk in ps["dd"]:
            dds[ddn] = _dd_dsn(dk, values)
        for pstep, ddn, dk in dd_over:
            if pstep != ps["name"].upper():
                continue
            if "DUMMY" in dk:  # DUMMY / DSN=NULLFILE on an override nullifies everything but DCB, the DSN included
                dds[ddn] = None
                continue
            if "SYSOUT" in dk and not (dk.get("DSN") or dk.get("DSNAME")) and "*" not in dk:
                dds[ddn] = (
                    None  # #10086: SYSOUT replaces the procedure DD's DSN (they are exclusive); a SYSOUT DD names none
                )
                continue
            if ("PATH" in dk or "SUBSYS" in dk) and not (dk.get("DSN") or dk.get("DSNAME")):
                dds[ddn] = None  # #10086: PATH= / SUBSYS= take the data set's place, which is then not bound
                continue
            if ("SYSOUT" in dk or "*" in dk) and (dds.get(ddn) or dk.get("DSN") or dk.get("DSNAME")):
                raise JclProcRefused(
                    "a * / DATA override of a DD that names a DSN (or a SYSOUT that names one) is not answered"
                )
            dsn = dk.get("DSN") or dk.get("DSNAME")
            if dsn is not None or ddn not in dds:
                dds[ddn] = _substitute(
                    dsn, values
                )  # an added DD lands after the procedure's own; a DSN replaces in place
        out[key] = {
            "pgm": ps["pgm"],
            "parm": _passed(parm, values),
            "cond": _substitute(cond, values),
            "dd": {k: v for k, v in dds.items() if v is not None},
        }
    return out


def resolve_job(text: str, libraries: Mapping[str, Mapping[str, str]], job: str) -> dict[str, dict[str, Any]]:
    """Every EXEC of `job`, resolved. `libraries`: {library: {member: JCL text}}."""
    stmts = _splice_includes(_job_statements(text, job), libraries)
    order: list[str] = []
    instream: dict[str, tuple[dict[str, str], list[tuple[int, str, str, str]]]] = {}
    main: list[tuple[int, str, str, str]] = []
    i = 0
    while i < len(stmts):
        _line, name, op, _field = stmts[i]
        if op == "JCLLIB":
            order = _jcllib_order(stmts)
        elif op == "PROC":
            j = i + 1
            while j < len(stmts) and stmts[j][2] != "PEND":
                j += 1
            instream[name.upper()] = _proc_body(stmts[i : j + 1])
            i = j
        else:
            main.append(stmts[i])
        i += 1
    out: dict[str, dict[str, Any]] = {}
    walk: list[tuple[int, str, str, str]] = []
    # SET applies to the statements after it: resolve each step with the SET values in force where it is coded
    pending_sets: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for st in main:
        if st[2] == "SET":
            current = {**current, **{k: _parm(v, sublist=False) or "" for k, v in _split(st[3]) if k}}
        elif st[2] == "EXEC":
            pending_sets.append(dict(current))
        walk.append(st)
    steps = _step_dds([s for s in walk if s[2] != "SET"])
    for call, in_force in zip(steps, pending_sets, strict=True):
        if call["proc"]:
            defaults, body = _load_proc(call["proc"], instream, order, libraries)
            out.update(_expand_call(call, defaults, body, in_force, order, libraries, instream))
        else:
            values = in_force
            out[call["name"]] = {
                "pgm": call["pgm"],
                "parm": _passed(call["parm"], values),
                "cond": _substitute(call["cond"], values),
                "dd": {k: v for k, v in ((n, _dd_dsn(d, values)) for n, d in call["dd"]) if v},
            }
    return out


def _flat_steps(
    name: str,
    procs: dict[str, list[dict[str, Any]]],
    dd_rows: list[dict[str, Any]],
    job: str,
    text: str | None,
    libraries: Mapping[str, Mapping[str, str]] | None,
    depth: int,
) -> list[dict[str, Any]]:
    """The executing steps of procedure `name`, a nested call replaced by the called procedure's steps (A4: levels
    flattened, each step keeps its own name). A library member is read once; its DD rows are appended to `dd_rows`."""
    if name not in procs:
        if text is None or libraries is None:
            raise JclProcRefused(f"procedure {name} is not in-stream and no libraries were given")
        member = _find(name, _jcllib_order(_job_statements(text, job)), libraries)
        read = jcl_job_flow(member)
        procs[name] = [m for m in read if m["kind"] == "STEP" and m["in_proc"]]
        # the member's DDs, as an in-stream procedure's are among the job's rows: a DD reader (GDG) finds them there
        dd_rows.extend(m for m in read if m["kind"] == "DD" and m["in_proc"])
    steps: list[dict[str, Any]] = []
    for ps in procs[name]:
        if not ps["proc"]:
            steps.append(ps)
            continue
        if depth >= _MAX_LEVELS:
            raise JclProcRefused(f"procedure nesting past {_MAX_LEVELS} levels is invalid (p. 32)")
        steps.extend(_flat_steps(ps["proc"], procs, dd_rows, job, text, libraries, depth + 1))
    return steps


def _merge_override(
    r: dict[str, Any], call_steps: dict[str, dict[str, Any]], out: list[dict[str, Any]], calls_of: dict[str, int]
) -> bool:
    """Apply a call's `procstep.ddname` DD row to the procedure's DD row in `out` (JCL Reference pp. 28-29: the override
    merges its parameters into the overridden statement, adds a DD the procedure lacks, and DUMMY nullifies all but
    DCB). True when `r` was handled (the caller does not append it again)."""
    ps = call_steps[r["step_name"]]
    owner = ps["in_proc"]
    replaces = r["kind"] == "UNCARRIED" and r.get("name") is not None  # #10086: a PATH= / SUBSYS= override
    # #10086: DSN, SYSOUT, PATH and SUBSYS also take the place of a procedure DUMMY or SYSOUT
    kinds = ("DD", "DUMMY", "SYSOUT") if replaces or r["kind"] in ("DD", "SYSOUT") else ("DD",)
    at = next(
        (
            i
            for i, d in enumerate(out)
            if d["kind"] in kinds
            and d["in_proc"] == owner
            and d["step_name"] == ps["step_name"]
            and d["dd_name"] == r["dd_name"]
        ),
        None,
    )
    target = out[at] if at is not None else None
    if r["kind"] not in ("DD", "DD_DISP", "DUMMY", "SYSOUT") and not replaces:
        return False  # TEMP / INSTREAM overrides are kept as rows, as before
    if r["kind"] == "DD_DISP" and target is None:
        return False
    if (r.get("generation") is not None or (target or {}).get("generation") is not None) and calls_of.get(owner, 0) > 1:
        raise JclProcRefused(
            f"{r['step_name']}.{r['dd_name']}: a GDG DD override on a procedure called more than once is not answered"
        )
    # #10086: `SYSOUT=` with no value and PATH=/dev/null leave a procedure DUMMY in effect (JCL Reference, DD DUMMY)
    if r.get("name") in ("NULLSYSOUT", "NULLPATH") and target is not None and target["kind"] == "DUMMY":
        return True
    moved = dict(r, step_name=ps["step_name"], in_proc=owner)
    if r["kind"] == "SYSOUT" or replaces:
        if target is not None and target.get("generation") is not None:
            out[at] = dict(target, sysout_over=True)  # type: ignore[index]
        elif target is not None and (replaces or target["kind"] != "DD"):
            out[at] = moved  # type: ignore[index]
        elif target is not None:
            del out[at]  # type: ignore[arg-type]  # #10086: SYSOUT replaces the data set (exclusive with DSN)
        elif replaces:
            out.append(moved)
        return True
    if r["kind"] == "DUMMY":
        if target is not None:
            del out[at]  # type: ignore[arg-type]
        return True
    if target is not None and target["kind"] != "DD":
        target = None  # #10086: a DSN replaces a DUMMY or SYSOUT whole
    new = dict(target) if target is not None else moved
    if r["kind"] == "DD":
        new.update(dsn=r["dsn"], generation=r["generation"])
    if r["kind"] == "DD_DISP" or r.get("disp_coded"):
        for k in ("disp", "disp_normal", "disp_abnormal"):
            new.pop(k, None)
            if k in r:
                new[k] = r[k]
        new.pop("disp_coded", None)
    if at is not None:
        out[at] = new
    else:
        out.append(new)
    return True


def expand_flow_rows(
    rows: list[dict[str, Any]],
    job: str,
    text: str | None = None,
    libraries: Mapping[str, Mapping[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """The rows of `job` (JOB row first) with each procedure call replaced by its steps `CALLSTEP.PROCSTEP` (the call's
    IF condition kept, COND tests inside the procedure re-pointed at the qualified names, `COND.procstep=` applied). A
    call on an unnamed EXEC is qualified `<n>UNNAMED`, n counting the job's unnamed calls. The steps of a calling
    stepname the job uses for more than one call are marked `repeated_call` (the key is otherwise absent).
    An in-stream procedure is used first (p. 26); otherwise, given the job's `text` and the `libraries`, the member is
    searched along the job's JCLLIB ORDER (first library wins, JCLLIB ORDER) and its steps are read as the in-stream ones are."""
    mine: list[dict[str, Any]] = []
    inside = False
    for r in rows:
        if r["kind"] == "JOB":
            inside = r["name"] == job.upper()
        if inside:
            mine.append(r)
    rows = mine
    procs: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if r["kind"] == "STEP" and r["in_proc"]:
            procs.setdefault(r["in_proc"], []).append(r)
    out: list[dict[str, Any]] = []
    call_steps: dict[str, dict[str, Any]] = {}  # the latest call's procedure steps by name: its DD overrides follow it
    calls_of: dict[str, int] = {}
    # #10086: the calling step's name, and the procedure step an override without a procstepname goes to (JCL
    # Reference, "Adding an OUTPUT JCL or DD statement": the one the previous statement named, else the first)
    caller: str | None = None
    over_step = ""
    for r in rows:
        if r["kind"] == "STEP" and not r["in_proc"] and r["proc"]:
            calls_of[r["proc"]] = calls_of.get(r["proc"], 0) + 1
    named = Counter(r["step_name"] for r in rows if r["kind"] == "STEP" and not r["in_proc"] and r["proc"])
    unnamed = 0
    for r in rows:
        if r["kind"] != "STEP" or r["in_proc"]:
            if r["kind"] == "STEP":
                continue
            if not r["in_proc"] and call_steps:
                if r["step_name"] in call_steps:
                    over_step = r["step_name"]
                elif (
                    r["step_name"] == caller
                    and r.get("dd_name")
                    and (r["kind"] in ("DD", "DD_DISP", "DUMMY", "SYSOUT") or (r["kind"] == "UNCARRIED" and r["name"]))
                ):
                    r = dict(r, step_name=over_step)
            if not r["in_proc"] and r["step_name"] in call_steps and _merge_override(r, call_steps, out, calls_of):
                continue
            if r["kind"] != "DD_DISP":
                out.append(r)
            continue
        if not r["proc"]:
            call_steps = {}
            out.append(r)
            continue
        call = caller = r["step_name"]
        if not call:  # an unnamed EXEC: each such call needs its own qualifier, one no JCL name can spell (digit first)
            unnamed += 1
            call = f"{unnamed}UNNAMED"
        steps = _flat_steps(r["proc"], procs, out, job, text, libraries, 1)
        call_steps = {ps["step_name"]: ps for ps in steps}
        over_step = steps[0]["step_name"] if steps else ""
        over = {o["step"]: o["cond"] for o in r.get("cond_overrides", [])}
        if (over or r.get("cond")) and any(ps["proc"] for ps in procs[r["proc"]]):
            raise JclProcRefused(
                "EXEC COND= / COND.procstep= on a call of a procedure that calls procedures is not answered"
            )
        for ps in steps:
            if ps.get("if_cond"):
                # the procedure's own IF/THEN/ELSE: its relations name procedure steps, which the call renames; silently
                # dropping the IF would run a bypassed step, so it is refused by name
                raise JclProcRefused(
                    f"{call}.{ps['step_name']}: an IF/THEN/ELSE construct inside a procedure is not answered here"
                )
            cond = over.get(ps["step_name"], ps["cond"])
            if cond:
                cond = _COND_STEP.sub(rf"\g<1>{call}.\g<2>\g<3>", cond)
            # EXEC COND on the call replaces every procedure step's COND; it names job steps as written
            if r.get("cond"):
                if over:
                    raise JclProcRefused(
                        "an unqualified COND= together with COND.procstep= on one call is not answered"
                    )
                cond = r["cond"]
            row = dict(ps, step_name=f"{call}.{ps['step_name']}", cond=cond, if_cond=r["if_cond"])
            row.pop("if_chain", None)
            if r.get("if_chain"):
                row["if_chain"] = r["if_chain"]
            if r["step_name"] and named[r["step_name"]] > 1:
                row["repeated_call"] = True
            out.append(row)
    return out
