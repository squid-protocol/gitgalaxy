# jcl_restart.py -- #8413 slice 4: which steps run when a job is resubmitted with JOB RESTART=.
#
# `restart_flow(rows, job, given)` takes the `job_flow.jcl_job_flow` rows (an in-stream procedure's steps are spliced in as
# `CALLSTEP.PROCSTEP` by `jcl_proc.expand_flow_rows`), reads the JOB statement's RESTART= and answers, per step, "skipped"
# (before the restart step: not executed), "run" or "bypass" (the restart step's or a later step's COND / IF kept it from
# starting). The answers in `tests/equivalence/jcl/restart/scenarios.json` were written from IBM's z/OS MVS JCL Reference
# (SA23-1385, the JOB statement's RESTART parameter) before this module ran on them.
# RESTART=* is the first step. RESTART=(step,checkid) is a deferred checkpoint restart: it needs a SYSCHK DD before the
# first EXEC and starts the same steps as a step restart. EXEC RD= (automatic restart during a run) does not move the
# restart; its value is checked (R, RNC, NR, NC) on the calling EXEC and on every procedure step (#8413).
# ASSUMED (A1, scenarios.json): a skipped step has no return code in the restarted run, so a bare COND / IF RC reads only
# the steps that executed in it.
# A COND test or IF relation naming a step before the restart step is false, and the restart step's own COND is false
# (z/OS 3.1 JCL Reference, JOB: RESTART cautions and EXEC: COND).
# Refused by name (JclRestartRefused): a step that is not in the job, a restart at a procedure's calling step with no
# procstepname, a restart step name that is not unique (also `C.procstep` where the job calls procedures twice from `C`),
# a checkid with no SYSCHK DD, an RD= value that is not R, RNC, NR or NC. The whole job's `jcl_flow.rows_refusal` is read
# before the skipped steps are dropped (JclFlowRefused). The batch forge starts its job at the same cut (`restart_cut`, #12139).
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from gitgalaxy.core.jcl_flow import JclFlow, JclFlowRefused, rows_refusal
from gitgalaxy.core.jcl_gdg import resolve_gdg
from gitgalaxy.core.jcl_proc import expand_flow_rows

_RD_VALUES = frozenset({"R", "RNC", "NR", "NC"})


class JclRestartRefused(ValueError):
    """A restart construct IBM's text does not settle, or that is invalid JCL: refused by name, never guessed."""


def restart_cut(
    job: str,
    restart: str | None,
    names: list[str],
    calls: set[str],
    repeated: set[str],
    checkid: str | None,
    has_syschk: bool,
) -> int:
    """The position in `names` (STEP or CALLSTEP.PROCSTEP, in order) of the step JOB RESTART= starts at; 0 with no
    RESTART. `calls`: the stepnames that call a procedure; `repeated`: those used by more than one call. The one rule
    `restart_flow` and the forged batch job (#12139) both read; a form IBM's text does not settle is refused."""
    star = restart == "*"
    if star:
        restart = names[0] if names else None
    if restart and "." not in restart and restart in calls:
        raise JclRestartRefused(
            f"RESTART={restart} names a procedure's calling step: stepname.procstepname is stated, no procstepname"
        )
    if restart and restart not in names:
        raise JclRestartRefused(f"RESTART={restart} is not a step of {job}")
    if checkid and not has_syschk:
        raise JclRestartRefused(f"RESTART checkid {checkid} needs a SYSCHK DD before the first EXEC")
    if restart and (names.count(restart) > 1 or (not star and restart.partition(".")[0] in repeated)):
        raise JclRestartRefused(f"RESTART={restart} is not unique in {job}: IBM leaves the restart step undetermined")
    return names.index(restart) if restart else 0


def restart_flow(
    rows: list[dict[str, Any]],
    job: str,
    given: dict[str, dict[str, Any]],
    text: str | None = None,
    libraries: Mapping[str, Mapping[str, str]] | None = None,
) -> dict[str, str]:
    """Per step of `job` (in order): "skipped", "run" or "bypass". `given`: per step that starts, its outcome.
    A procedure that is not in-stream is read from `libraries` along the job's JCLLIB ORDER in `text` (#8413)."""
    names, skipped, _flat, run, _checkid = _restart_run(rows, job, given, text, libraries)
    return {n: ("skipped" if n in skipped else run.actions[n]) for n in names}


def resolve_gdg_restart(
    rows: list[dict[str, Any]],
    job: str,
    catalogs: dict[str, dict[str, Any]],
    given: dict[str, dict[str, Any]],
    text: str | None = None,
    libraries: Mapping[str, Mapping[str, str]] | None = None,
) -> tuple[dict[str, int], dict[str, dict[str, Any]]]:
    """The absolute generation each GDG DD of the restarted run names, and the catalog after it (#8413).
    Step restart (no checkid): `catalogs` is the catalog as the restart finds it, after the steps before the restart
    step rolled their generations in, and the relative numbers are the PRESENT ones (User's Guide p. 243, JCL Reference
    p. 431). Checkpoint restart (a checkid): `catalogs` is the catalog as the ORIGINAL run began, the steps before the
    restart step are taken as run (their generations created and cataloged) and the relative numbers are the ones that
    created them (User's Guide p. 243; ASSUMED A9 that this holds for the deferred form RESTART=(step,checkid)).
    A library procedure's steps (`text`, `libraries`: JCLLIB ORDER) are job steps for this, as an in-stream one's are."""
    _names, skipped, flat, run, checkid = _restart_run(rows, job, given, text, libraries)
    if checkid:
        return resolve_gdg(flat, job.upper(), catalogs, run, skipped=skipped)
    # a step restart: the steps before the restart step are not in the run, their DDs allocate nothing
    return resolve_gdg([r for r in flat if r.get("step_name") not in skipped], job.upper(), catalogs, run)


def _restart_run(
    rows: list[dict[str, Any]],
    job: str,
    given: dict[str, dict[str, Any]],
    text: str | None = None,
    libraries: Mapping[str, Mapping[str, str]] | None = None,
) -> tuple[list[str], set[str], list[dict[str, Any]], Any, str | None]:
    """-> (step names in order, the skipped step names, the expanded rows, the restarted run, the checkid)."""
    job = job.upper()
    mine: list[dict[str, Any]] = []
    inside = False
    for r in rows:
        if r["kind"] == "JOB":
            inside = r["name"] == job
        if inside:
            mine.append(r)
    head = mine[0]
    restart = head.get("restart")
    calls = {r["step_name"] for r in mine if r["kind"] == "STEP" and not r["in_proc"] and r["proc"]}
    flat = expand_flow_rows(rows, job, text, libraries)
    steps = [r for r in flat if r["kind"] == "STEP"]
    for r in [*steps, *(r for r in mine if r["kind"] == "STEP")]:
        if r.get("rd") and r["rd"].upper() not in _RD_VALUES:
            raise JclRestartRefused(f"RD={r['rd']} on step {r['step_name']}: IBM's RD takes R, RNC, NR or NC only")
    names = [s["step_name"] for s in steps]
    repeated = {s["step_name"].partition(".")[0] for s in steps if s.get("repeated_call")}
    cut = restart_cut(
        job,
        restart,
        names,
        calls,
        repeated,
        head.get("restart_checkid"),
        any(r["kind"] == "DD" and r["dd_name"] == "SYSCHK" for r in mine),
    )
    # the whole job's refusal, read before steps are dropped: a skipped step still makes a stepname not unique
    if why := rows_refusal([r for r in flat if r["kind"] == "STEP"]):
        raise JclFlowRefused(why)
    skipped = set(names[:cut])
    # IBM (JOB RESTART cautions, EXEC COND): a COND or IF relation naming a skipped step is false, and the restart step
    # (the first step to execute) has its COND evaluated false. Skipped rows are dropped, so a relation naming one reads
    # "did not start" and a COND test naming one is false; the first executed row loses its COND.
    flow_rows = [r for r in flat if r["kind"] != "STEP" or r["step_name"] not in skipped]
    first = next((r for r in flow_rows if r["kind"] == "STEP"), None)
    if first is not None and first.get("cond"):
        flow_rows = [({**r, "cond": None} if r is first else r) for r in flow_rows]
    run = JclFlow(flow_rows).run(job, given)
    return names, skipped, flat, run, head.get("restart_checkid")
