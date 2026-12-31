#!/usr/bin/env python3
"""The LLM cleanup loop's one command (#10922, epic #10900): lay a cleaned Java port over a det port and prove it.

    python tests/tools/java_cleanup.py brief CASE --work W [--shared DIR ...] [--glossary F] [--corpus-dir D]
    python tests/tools/java_cleanup.py prove CASE --clean DIR --work W
    python tests/tools/java_cleanup.py summary --work W

`brief` writes W/CASE/cleanup/prompt.md, the cleanup prompt of one case (#10923): the cleanup brief, then the shared
classes and names the case's programs use, from a plan seeded over the case's whole estate. The plan and the glossary
stay in W/shared_domain/<corpus>/ and that glossary's names win on the next case, so one W per estate keeps every
cleanup on the same names (edit the glossary to rename). A class already written under a `--shared` directory (an
earlier case's `--clean`), or under a target of another program of the estate, is named with its path. Last comes the
case's must-not-change contract (#10921), from a det port `brief` makes into W (not with `--corpus-dir`).

`prove` det-ports CASE into W once (the P2 Java-like profile: the cobolrt, the project files and the comparison),
copies W/CASE/port, drops from the copy every det file a file of DIR replaces, lays DIR over it (DIR is laid out like
a det port: `service/`, `account/` ... under the modernized package, as in tests/java_targets/<case>/port), runs
`equivalence.py run CASE --port <copy>` and prints ONE verdict: `PROVED` with what was judged (runs, calls, or CICS
scenarios through runTask and through the facade), or `NOT PROVED` with the first failing run (the main run, a fault
run, an entry run, another database environment, or a CICS scenario through runTask and then through the facade), its
first differing part (COBOL value against the Java value) and the compile error when the Java does not build. Under a `NOT PROVED` it prints the COBOL
lines behind that field (cobol_source_line.py): a static lookup of the statements that set it, so candidates, not a
trace of the one that ran. `prove` also checks the cleaned port against the case's contract: a public entry of the det
service that the laid-over service no longer declares (same name, return and parameter types) is named and makes it
exit 1 even when PROVED, and each quirk the contract says another case compares is named, since this proof does not
cover it. The whole report stays in W/CASE/cleanup/proof/report.json. `--record` keeps the outcome of a target's full run
in its proof.json, which java_target_proofs.py compares with today's case and Java. Never edit the case or the harness to make a proof pass.

Every `prove` appends one row to W/cleanup_log.jsonl: the case, the iteration number, the seconds, the verdict, the
first difference and the spend. The spend is read from the Claude Code transcript of the agent running the command
(session_usage.py): the API messages since the `brief` or `prove` before it, each counted once. `brief` leaves that
starting mark in W/cleanup_marks.jsonl, so run it first. `tokens_in` is input + cache writes + cache reads. Where it
cannot be measured (no Claude Code session, no mark, subagents that cannot be told apart) the values are null and the
reason is logged; nothing is estimated. `--tokens-in`, `--tokens-out` and `--usd` override what is measured.
`summary` totals iterations, seconds, tokens and dollars per case: the feed for #10920's cost table.
Brief for the agent doing the cleanup: docs/java_like/cleanup_brief.md."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import java_target_proofs  # noqa: E402
import session_usage  # noqa: E402

PROFILE = ["--style", "structured", "--typed", "--groups", "--idiomatic"]
LOG_NAME = "cleanup_log.jsonl"
MARKS_NAME = "cleanup_marks.jsonl"
FIELDS_SHOWN = 4
CASES = TOOLS.parent / "equivalence"
TARGETS = TOOLS.parent / "java_targets"
BRIEF = TOOLS.parents[1] / "docs" / "java_like" / "cleanup_brief.md"


def replaced_by(clean: Path, det_port: Path) -> list[Path]:
    """The det files DIR replaces: for each `X.java` of DIR, the det file at the same relative path, and the det
    siblings of the same directory whose name starts with X (`Cbact01cService` also drops `Cbact01cServiceParas`)."""
    gone: set[Path] = set()
    for f in sorted(clean.rglob("*.java")):
        rel = f.relative_to(clean)
        d = det_port / rel.parent
        if d.is_dir():
            gone.update(p for p in d.glob(f"{f.stem}*.java") if p.is_file())
    return sorted(gone)


def lay_over(det_port: Path, clean: Path, dest: Path) -> list[str]:
    """`dest` = a copy of the det port without the files DIR replaces, DIR laid over it; the dropped files' names."""
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(det_port, dest)
    dropped = [p.relative_to(det_port).as_posix() for p in replaced_by(clean, det_port)]
    for rel in dropped:
        (dest / rel).unlink()
    shutil.copytree(clean, dest, dirs_exist_ok=True)
    return dropped


def _field_line(x: dict[str, Any], where: str) -> dict[str, Any] | None:
    fields = x.get("fields") or []
    kind = {"kind": x["kind"]} if x.get("kind") else {}  # a CICS event's verb: cobol_source_line reads it
    if x.get("missing"):
        return {"where": where, "record": x.get("record", x.get("event")), "field": "(record)",
                "cobol": "present" if x["missing"] == "java" else "missing",
                "java": "missing" if x["missing"] == "java" else "present"}  # fmt: skip
    if fields:
        return {"where": where, "record": x.get("record", x.get("event")), "field": fields[0]["field"],
                "cobol": fields[0]["cobol"], "java": fields[0]["java"], "more": len(fields) - 1, **kind}  # fmt: skip
    if "cobol" in x and "java" in x:  # a CICS event with no field list
        return {"where": where, "record": x.get("event"), "field": "(event)", "cobol": x["cobol"], "java": x["java"]}
    return None


def _run_difference(run: dict[str, Any], where: str) -> dict[str, Any] | None:
    """The first differing field of one run's report (the batch shape: outputs / sysout / return code)."""
    for dd, d in (run.get("outputs") or {}).items():
        if isinstance(d, dict) and d.get("diffs"):
            hit = _field_line(d["diffs"][0], f"{where}, {dd}")
            if hit:
                return hit
        sysout = (d or {}).get("sysout") if isinstance(d, dict) else None
        if sysout and sysout.get("diffs"):  # a CICS scenario's DISPLAY output
            x = sysout["diffs"][0]
            return {"where": f"{where}, {dd} DISPLAY", "record": x["line"], "field": "(line)",
                    "cobol": x["cobol"], "java": x["java"]}  # fmt: skip
    s = run.get("sysout") or {}
    if s.get("compared") and s.get("diffs"):
        x = s["diffs"][0]
        return {
            "where": f"{where}, SYSOUT",
            "record": x["line"],
            "field": "(line)",
            "cobol": x["cobol"],
            "java": x["java"],
        }
    rc, ab = run.get("return_code") or {}, run.get("abend") or {}
    if ab.get("cobol") != ab.get("java"):
        return {"where": where, "record": None, "field": "ABEND", "cobol": ab.get("cobol"), "java": ab.get("java")}
    if rc and rc.get("cobol") != rc.get("java"):
        return {
            "where": where,
            "record": None,
            "field": "RETURN-CODE",
            "cobol": rc.get("cobol"),
            "java": rc.get("java"),
        }
    return None


def _part(where: str, field: str, cobol: Any, java: Any, record: Any = None) -> dict[str, Any]:
    """A failing part of a proof that names no COBOL field, so no COBOL line is looked up for it."""
    return {"where": where, "record": record, "field": field, "cobol": cobol, "java": java, "no_line": True}


def _scenario_difference(o: dict[str, Any], where: str) -> dict[str, Any] | None:
    """The first failing part of one CICS scenario, on either side of the proof. The parts, and when each fails, are
    those of equivalence_cics.evaluate_cics_outputs and judge_facade."""
    if o.get("equal") != o.get("records") and o.get("diffs"):
        hit = _field_line(o["diffs"][0], where)
        if hit:
            return hit
    hit = _run_difference({"outputs": {"": o}}, where)
    if hit:
        return hit
    for fname, f in (o.get("files") or {}).items():
        if f.get("equal") != f.get("records") and f.get("diffs"):
            hit = _field_line(f["diffs"][0], f"{where}, {fname}")
            if hit:
                return hit
    fired = o.get("fired")
    if fired is not None and (not fired.get("cobol") or fired.get("cobol") != fired.get("java")):
        return _part(f"{where}, faults fired", "(fired)", fired.get("cobol"), fired.get("java"))
    sql = o.get("sql") or {}
    if sql.get("equal") != sql.get("statements"):
        x = (sql.get("diffs") or [{}])[0]
        hit = _field_line({**x, "record": x.get("statement")}, f"{where}, SQL") or _part(
            f"{where}, SQL", "(statements answered alike)", sql.get("statements"), sql.get("equal")
        )
        return {**hit, "unit": "statement", "no_line": True}
    x6 = o.get("x6")
    if x6 and not x6.get("ok"):
        return _part(f"{where}, only one side refused", f"({x6.get('assumes')})", x6.get("cobol"), x6.get("java"))
    area = o.get("link_area") or {}
    if area.get("equal") is False:
        return _part(f"{where}, LINK area", "(bytes)", area.get("cobol", area.get("why")), area.get("java", ""))
    moved = o.get("caller_bytes")
    if moved:
        return _part(f"{where}, caller's COMMAREA", "(bytes)", moved.get("cobol"), moved.get("java"))
    kept = o.get("caller_object")  # #9630: the DTO a plain_entry caller passed, field by field
    if kept:
        return _field_line(kept, f"{where}, caller's request object")
    if o.get("equal") != o.get("records"):
        return _part(where, "(events)", f"{o.get('records')} events", f"{o.get('equal')} equal")
    return None


def _facade_difference(facade: dict[str, Any], program: str) -> dict[str, Any] | None:
    """The first failure of the java-facade side (#4449). Read after every runTask scenario, so a hit here means the
    runTask side proves."""
    note = "the runTask side proves"
    if facade.get("error"):
        return {
            "where": "facade run",
            "record": None,
            "field": "(java run)",
            "cobol": "",
            "java": facade["error"],
            "note": note,
        }
    for name, o in (facade.get("outputs") or {}).items():
        if o.get("pass", True):
            continue
        entries = sorted(
            o.get("entries") or [], key=lambda e: (e.get("program") != program, e.get("method") == "runTask")
        )
        by = f" ({entries[0].get('program')}.{entries[0].get('method')})" if entries else ""
        where = f"scenario {name} through the facade{by}"
        if o.get("refused"):
            hit: dict[str, Any] = {**_part(where, "(refused)", "", o["refused"]), "refused": True}
        else:
            hit = _scenario_difference(o, where) or _part(where, "(run)", "", "differs")
        return {**hit, "note": note}
    return None


def first_difference(report: dict[str, Any]) -> dict[str, Any] | None:
    """The first failing run of a report.json and its first differing part, or None. A batch report names the main
    run, then each fault, entry and further database-environment run; a CICS report names each scenario (its key in
    `outputs`) through runTask, then through the facade."""
    if report.get("java_failed"):
        return {"where": "build", "record": None, "field": "(java build)", "cobol": "", "java": report.get("error", "")}
    batch = "faults" in report or "entries" in report or "return_code" in report
    if batch:
        hit = _run_difference(report, "main run")
        if hit:
            return hit
        for f in report.get("faults", []):
            if not f.get("ok"):
                return _run_difference(f, f"fault run {f['name']}") or {
                    "where": f"fault run {f['name']}", "record": None, "field": "(run)",
                    "cobol": "", "java": f.get("summary", "differs")}  # fmt: skip
        for e in report.get("entries", []):
            if not e.get("ok"):
                return _run_difference(e, f"entry run {e['method']}()") or {
                    "where": f"entry run {e['method']}()", "record": None, "field": "(run)",
                    "cobol": "", "java": e.get("summary", "differs")}  # fmt: skip
        for e in report.get("environments", [])[1:]:  # the first is the main run
            if not e.get("ok"):
                where = f"environment {e.get('name')}"
                return _run_difference(e, where) or _part(where, "(run)", "", "differs")
        return None
    for name, o in (report.get("outputs") or {}).items():
        if not isinstance(o, dict):
            continue
        hit = _scenario_difference(o, f"scenario {name}")
        if hit:
            return hit
    return _facade_difference(report.get("facade") or {}, str(report.get("program")))


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'s' if n != 1 else ''}"


def proved_text(report: dict[str, Any]) -> str:
    """What a passing proof judged."""
    if report.get("kind") == "call":
        return f"PROVED ({_count(report['outputs']['CALLS']['records'], 'call')})"
    if report.get("kind") != "cics":
        return f"PROVED ({_count(report.get('runs', 1), 'run')})"
    parts = [f"{_count(len(report.get('outputs') or {}), 'scenario')} through runTask"]
    facade = report.get("facade")
    if facade:
        entered = {s for e in facade.get("entry_points") or [] for s in e.get("scenarios", [])}
        parts.append(
            f"{len(facade.get('outputs') or {})} through the facade, {len(entered)} entered by a facade method"
        )
    if report.get("refused"):
        parts.append(f"{len(report['refused'])} not judged")
    return f"PROVED ({'; '.join(parts)})"


def verdict_text(report: dict[str, Any]) -> str:
    """The one verdict `prove` prints."""
    if report.get("proven"):
        return proved_text(report)
    d = first_difference(report)
    if d is None:
        return "NOT PROVED: " + str(report.get("error") or "the report names no difference (read report.json)")
    unit = d.get("unit") or ("line" if d["field"] == "(line)" else "record")
    note = f" ({d['note']})" if d.get("note") else ""
    rec = f" {unit} {d['record']}" if d.get("record") is not None else ""
    more = f" (+{d['more']} more fields)" if d.get("more") else ""
    if d["where"] == "build":
        return f"NOT PROVED: the Java does not build:\n{str(d['java'])[:1500]}"
    if d["where"] == "facade run":
        return f"NOT PROVED: the facade run failed{note}:\n{str(d['java'])[:1500]}"
    if d.get("refused"):
        return f"NOT PROVED: {d['where']} refused: {d['java']}{note}"
    field = "" if d["field"] == "(line)" else f", {d['field']}"
    return f"NOT PROVED: {d['where']}{rec}{field}: COBOL `{d['cobol']}`, Java `{d['java']}`{more}{note}"


def read_log(work: Path, name: str = LOG_NAME) -> list[dict[str, Any]]:
    f = work / name
    if not f.is_file():
        return []
    return [json.loads(ln) for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()]


def append_log(work: Path, row: dict[str, Any], name: str = LOG_NAME) -> None:
    work.mkdir(parents=True, exist_ok=True)
    with (work / name).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def mark_start(work: Path, case: str) -> str:
    """Record where the spend of the next `prove` starts; the reason when it cannot be, else an empty string."""
    try:
        path, why = session_usage.locate(("java_cleanup", case))
        if path is None:
            return why
        append_log(work, {"case": case, "transcript": path.name, "usage_until": session_usage.now()}, MARKS_NAME)
        return ""
    except Exception as e:  # the prompt is written whether or not its spend can be measured
        return f"{type(e).__name__}: {e}"


def measure(work: Path, case: str) -> dict[str, Any]:
    """The spend since the last mark or `prove` of this agent's transcript (any case: nothing is counted twice)."""
    try:
        path, why = session_usage.locate(("java_cleanup", case))
        if path is None:
            return {"usage_missing": why}
        until = session_usage.now()
        here = {"transcript": path.name, "usage_until": until}
        marks = [
            session_usage.parse_time(r["usage_until"])
            for r in read_log(work, MARKS_NAME) + read_log(work)
            if r.get("transcript") == path.name
        ]
        if not marks:
            return {**here, "usage_missing": "no `brief` or earlier `prove` by this agent in --work"}
        used = session_usage.totals(session_usage.messages([path]), max(marks), session_usage.parse_time(until))
        if not used["models"]:
            return {**here, "usage_missing": "no API message since the last `brief` or `prove`"}
        written = used["cache_write_5m"] + used["cache_write_1h"]
        return {**here, "tokens_in": used["input"] + written + used["cache_read"], "tokens_cache_write": written,
                "tokens_cache_read": used["cache_read"], "tokens_out": used["output"], "usd": used["usd"],
                "model": ", ".join(used["models"])}  # fmt: skip
    except Exception as e:  # never changes the verdict
        return {"usage_missing": f"{type(e).__name__}: {e}"}


def spend(measured: dict[str, Any], stated: dict[str, Any]) -> dict[str, Any]:
    """The row's spend fields: what the caller states wins over what was measured."""
    given = {k: v for k, v in stated.items() if v is not None}
    out = {"tokens_in": None, "tokens_out": None, "usd": None, **measured, **given}
    if "tokens_in" in given:
        out.pop("tokens_cache_write", None)
        out.pop("tokens_cache_read", None)
    sources = (["transcript"] if "model" in measured else []) + (["caller"] if given else [])
    if len(given) == len(stated):
        sources = ["caller"]
        out.pop("usage_missing", None)
    if sources:
        out["usage_source"] = "+".join(sources)
    return out


def spend_line(row: dict[str, Any]) -> str:
    if row["tokens_in"] is None and row["tokens_out"] is None and row["usd"] is None:
        return f"spend: not measured ({row.get('usage_missing')})"
    usd = "not priced" if row["usd"] is None else f"${row['usd']}"
    return f"spend: {row['tokens_in']} tokens in, {row['tokens_out']} out, {usd} ({row.get('usage_source')})"


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = out.setdefault(r["case"], {"iterations": 0, "seconds": 0.0, "tokens_in": 0, "tokens_out": 0,
                                       "usd": 0.0, "proved": False})  # fmt: skip
        s["iterations"] += 1
        s["seconds"] = round(s["seconds"] + (r.get("seconds") or 0), 1)
        s["tokens_in"] += r.get("tokens_in") or 0
        s["tokens_out"] += r.get("tokens_out") or 0
        s["usd"] = round(s["usd"] + (r.get("usd") or 0), 4)
        if r.get("tokens_in", 0) is None:
            s["not_measured"] = s.get("not_measured", 0) + 1
        elif r.get("usd", 0) is None:
            s["not_priced"] = s.get("not_priced", 0) + 1
        if r.get("proved") and not s["proved"]:
            s["proved"] = True
            s["iterations_to_proof"] = s["iterations"]
    return out


def _det_port(case: str, work: Path, translate_only: bool = False) -> Path:
    port = work / case / "port"
    if not (port / "service").is_dir():
        cmd = [sys.executable, str(TOOLS / "det_port.py"), "run", case, "--work", str(work), *PROFILE]
        cmd += ["--emit-contract", *(["--translate-only"] if translate_only else [])]  # #10921
        subprocess.run(cmd, check=True)
    if not port.is_dir():
        raise SystemExit(f"{case}: det_port left no port at {port}")
    return port


def load_case(name: str) -> dict[str, Any]:
    """A case by name: its case.json, or the job case of that name (as `equivalence.load_case` finds it)."""
    path = CASES / name / "case.json"
    if not path.is_file():
        path = CASES / "jobs" / f"{name}.json"
    if not path.is_file():
        raise SystemExit(f"{name}: no such case under {CASES}")
    case: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return case


def case_sources(name: str, case: dict[str, Any]) -> list[tuple[str, str, list[str]]]:
    """(program source as the case writes it, the case that names it, its copy directories) for every COBOL source a
    case runs: its own, its linked and child programs', its subprograms, and those of each case a job step names."""
    found = [case.get("program_source")]
    found += [p.get("program_source") for p in case.get("programs") or []]
    found += list(case.get("subprograms") or [])
    # the directories det_port translates with: the case's own (else app/cpy), then its DCLGEN members
    dirs = [*case.get("copy_dirs", ["app/cpy"]), *(case.get("db2") or {}).get("include_dirs", [])]
    out = [(p, name, dirs) for p in found if p]
    for step in case.get("steps") or []:
        # an IDCAMS step runs no COBOL: its `case` only names the step, there is no such case.json
        if "case" in step and "idcams" not in step:
            out += case_sources(step["case"], load_case(step["case"]))
    return out


def case_programs(case: dict[str, Any]) -> list[str]:
    """Every COBOL source a case runs, as the case writes it."""
    return list(dict.fromkeys(p for p, _, _ in case_sources("", case)))


def cobol_lines(name: str, difference: dict[str, Any]) -> list[str]:
    """The COBOL lines behind a difference (cobol_source_line.locate), or one line that says why there are none."""
    try:
        import cobol_source_line
        from equivalence_common import bms_dir, copy_dir

        case = load_case(name)
        root = _corpus_dir(case["corpus"])
        maps = bms_dir(root)  # symbolic maps the estate does not check in
        sources = []
        for program, owner, dirs in case_sources(name, case):
            path = CASES / owner / program[len("@case/") :] if program.startswith("@case/") else root / program
            sources.append((path, [*(copy_dir(root, d) for d in dirs), maps]))
        return cobol_source_line.locate(sources, difference)
    except (Exception, SystemExit) as e:  # a missing corpus exits: the verdict must still be printed
        return [f"COBOL line: not located ({type(e).__name__}: {e})"]


def written_classes(corpus: str, programs: list[str], shared: list[Path]) -> dict[str, list[str]]:
    """Class name -> the files that already declare it: every `.java` under the `shared` directories, and under each
    hand-written target of this estate. A target of one of this case's own programs is left out: it is the answer."""
    roots = list(shared)
    for target in sorted(TARGETS.glob("*/port")):
        name = target.parent.name
        if not ((CASES / name / "case.json").is_file() or (CASES / "jobs" / f"{name}.json").is_file()):
            continue
        other = load_case(name)
        if other.get("corpus") == corpus and not set(case_programs(other)) & set(programs):
            roots.append(target)
    out: dict[str, list[str]] = {}
    for root in roots:
        for f in sorted(root.rglob("*.java")):
            out.setdefault(f.stem, []).append(str(f.resolve()))
    return {name: list(dict.fromkeys(paths)) for name, paths in out.items()}  # a target also passed as --shared


def _corpus_dir(name: str) -> Path:
    import mainframe_corpus

    return mainframe_corpus.require_clone(mainframe_corpus.select([name])[0])


def contract_section(case: str, work: Path, make: bool) -> str:
    """The case's must-not-change contract (#10921) for the prompt, or why the prompt has none: never an error."""
    why = "`--corpus-dir` was given, so no det port was made"
    if make:
        why = "the det port in --work has none (it was made before contracts were written: delete it and run again)"
        try:
            _det_port(case, work, translate_only=True)
        except (Exception, SystemExit) as e:  # the prompt is still written
            why = f"the det port could not be made ({type(e).__name__}: {e})"
    found = sorted((work / case / "port" / "contract").glob("*.md"))
    if not found:
        return f"\n## Must-not-change contract\n\nNot included: {why}.\n"
    return "".join("\n" + f.read_text(encoding="utf-8") for f in found)


def _entry_shape(header: str) -> str:
    """A method header `R name(A a, B<C, D> b)` as `R name(A, B<C,D>)`: parameter names, `final` and annotations apart."""
    head, _, params = header.partition("(")
    types: list[str] = []
    depth, part = 0, ""
    for ch in params.rpartition(")")[0] + ",":
        depth += (ch == "<") - (ch == ">")
        if ch == "," and not depth:
            words = [w for w in part.split() if w != "final" and not w.startswith("@")]
            if words:
                types.append("".join(words[:-1]))
            part = ""
        else:
            part += ch
    return f"{' '.join(head.split())}({', '.join(types)})"


def _public_headers(java: str) -> set[str]:
    """The shape of every public method of a hand-written class, whose header may wrap over several lines."""
    out: set[str] = set()
    header = ""
    for line in java.splitlines():
        text = line.split("//")[0].strip()
        if not header and not text.startswith("public "):
            continue
        header = f"{header} {text}".strip()
        if "{" in text or ";" in text:
            sig = header[len("public ") :].split("{")[0]
            if "(" in sig and " class " not in f" {sig.split('(')[0]} ":
                out.add(_entry_shape(sig[: sig.rfind(")") + 1]))
            header = ""
    return out


def check_contract(case: str, det: Path, port: Path) -> tuple[list[str], list[str]]:
    """What `port` (the laid-over copy) loses of the det port's contract: (missing entry points, the lines to print).
    A det port with no contract is said, not failed: nothing was checked."""
    found = sorted((det / "contract").glob("*.json"))
    if not found:
        return [], ["contract: the det port has none, so it was not checked"]
    missing: list[str] = []
    lines: list[str] = []
    for f in found:
        contract = json.loads(f.read_text(encoding="utf-8"))
        have: set[str] = set()
        for java in port.rglob(f"{contract['service']}.java"):
            have |= _public_headers(java.read_text(encoding="utf-8"))
        missing += [e for e in contract["entry_points"] if _entry_shape(e) not in have]
        lines += [
            f"contract: quirk `{q['id']}` (line {q['line']}) is compared by case `{q['case']}`, not by this proof"
            for q in contract["quirks"]
            if q["case"] != case
        ]
    lines = [f"contract: entry point missing from the cleaned service: `{e}`" for e in missing] + lines
    return missing, lines


def brief(args: argparse.Namespace) -> int:
    repo = str(TOOLS.parents[1])
    if repo not in sys.path:
        sys.path.insert(0, repo)  # before gitgalaxy: a shared venv may hold another checkout's editable install
    from gitgalaxy.tools.cobol_to_java import shared_domain

    case = load_case(args.case)
    programs = case_programs(case)
    corpus = case["corpus"]
    for d in args.shared:
        if not d.is_dir():
            raise SystemExit(f"--shared {d}: not a directory")
    root: Path = args.corpus_dir or _corpus_dir(corpus)
    out = args.work / "shared_domain" / corpus
    glossary_file = out / "glossary.json"
    if args.glossary and not args.glossary.is_file():
        raise SystemExit(f"--glossary {args.glossary}: not a file")
    reviewed = args.glossary or (glossary_file if glossary_file.is_file() else None)
    previous = json.loads(reviewed.read_text(encoding="utf-8")) if reviewed else None
    plan, glossary = shared_domain.seed(root, previous=previous)
    out.mkdir(parents=True, exist_ok=True)
    for file, data in ((out / "domain_plan.json", plan), (glossary_file, glossary)):
        file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    section = shared_domain.prompt_section(plan, programs, written_classes(corpus, programs, args.shared))
    outside = [p for p in programs if not (root / p).is_file()]
    for p in outside:  # `@case/...`: a program the case carries, or a path the estate does not hold
        section += (
            f"\n- **Not in the plan:** `{p}` is not a file of the estate; read its records from its own source.\n"
        )
    section += contract_section(args.case, args.work, make=args.corpus_dir is None)
    prompt = args.work / args.case / "cleanup" / "prompt.md"
    prompt.parent.mkdir(parents=True, exist_ok=True)
    head = f"\n## This case\n\n`{args.case}` (estate `{corpus}`): " + ", ".join(f"`{p}`" for p in programs) + "\n\n"
    prompt.write_text(BRIEF.read_text(encoding="utf-8") + head + section, encoding="utf-8")
    print(f"prompt: {prompt}")
    print(f"glossary: {glossary_file}")
    why = mark_start(args.work, args.case)
    if why:
        print(f"spend: will not be measured ({why})")
    return 0


def prove(args: argparse.Namespace) -> int:
    work: Path = args.work
    clean: Path = args.clean
    if not clean.is_dir():
        raise SystemExit(f"--clean {clean}: not a directory")
    entry = None
    if args.record:
        why = java_target_proofs.recordable(clean, args.shared, args.faults, args.first_difference)
        if why:
            raise SystemExit(f"--record: {why}")
        entry = java_target_proofs.before(args.case, clean, args.shared)
    det = _det_port(args.case, work)
    run_dir = work / args.case / "cleanup"
    # what several targets of an estate share is laid down first, so each target keeps only its own files
    base = det
    for n, shared in enumerate(args.shared):
        if not shared.is_dir():
            raise SystemExit(f"--shared {shared}: not a directory")
        lay_over(base, shared, run_dir / f"shared-{n}")
        base = run_dir / f"shared-{n}"
    dropped = lay_over(base, clean, run_dir / "port")
    keep = run_dir / "proof"
    shutil.rmtree(keep, ignore_errors=True)
    t0 = time.monotonic()
    cmd = [sys.executable, str(TOOLS / "equivalence.py"), "run", args.case, "--port", str(run_dir / "port"),
           "--keep", str(keep), "--faults", args.faults]  # fmt: skip
    if args.first_difference:
        cmd.append("--first-difference")
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="backslashreplace")
    seconds = round(time.monotonic() - t0, 1)
    rf = keep / "report.json"
    report = json.loads(rf.read_text(encoding="utf-8")) if rf.is_file() else {}
    if not report:
        report = {"proven": False, "error": (p.stdout + p.stderr).strip()[-1500:] or f"exit {p.returncode}"}
    text = verdict_text(report)
    proved = bool(report.get("proven"))
    diff = None if proved else first_difference(report)
    lines = cobol_lines(args.case, diff) if diff and not diff.get("no_line") else []
    if diff:
        diff["cobol_lines"] = lines
    iteration = sum(1 for r in read_log(work) if r["case"] == args.case) + 1
    stated = {"tokens_in": args.tokens_in, "tokens_out": args.tokens_out, "usd": args.usd}
    row = {"case": args.case, "iteration": iteration, "seconds": seconds, "proved": proved,
           "first_difference": diff, "note": args.note, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           **spend(measure(work, args.case), stated)}  # fmt: skip
    missing, contract_lines = check_contract(args.case, det, run_dir / "port")
    if missing:
        row["missing_entry_points"] = missing
    append_log(work, row)
    print(f"{args.case} iteration {iteration} ({seconds}s; replaced {len(dropped)} det file(s)): {text}")
    for ln in lines:
        print(f"  {ln}")
    for ln in contract_lines:
        print(f"  {ln}")
    print(spend_line(row))
    print(f"report: {rf}")
    if entry is not None and not dropped:
        print(
            "not recorded: the target replaces no file of this case's port, so the rule-based Java was proved, not the target"
        )
    elif entry is not None:
        print(java_target_proofs.write(args.case, clean, entry, proved, text))
    return 0 if proved and not missing else 1


def summary(args: argparse.Namespace) -> int:
    for case, s in summarize(read_log(args.work)).items():
        proof = f", proved at iteration {s['iterations_to_proof']}" if s["proved"] else ", not proved"
        gaps = "".join(f", {s[k]} {k.replace('_', ' ')}" for k in ("not_measured", "not_priced") if k in s)
        print(f"{case}: {s['iterations']} iterations, {s['seconds']}s, {s['tokens_in']} tokens in, "
              f"{s['tokens_out']} out, ${s['usd']}{gaps}{proof}")  # fmt: skip
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brief")
    b.add_argument("case")
    b.add_argument("--work", type=Path, required=True)
    b.add_argument("--shared", type=Path, action="append", default=[], help="an earlier cleanup's --clean directory")
    b.add_argument("--glossary", type=Path, help="a reviewed glossary.json (default: the one already in --work)")
    b.add_argument("--corpus-dir", type=Path, help="the estate's root (default: the case's pinned corpus)")
    p = sub.add_parser("prove")
    p.add_argument("case")
    p.add_argument(
        "--clean", type=Path, required=True, help="the cleaned port (laid out like tests/java_targets/<case>/port)"
    )
    p.add_argument("--shared", type=Path, action="append", default=[],
                   help="classes several targets share (laid out like --clean), laid over the det port first")  # fmt: skip
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--faults", default="all")
    p.add_argument("--first-difference", action="store_true", help="stop at the first run that differs (faster loop)")
    p.add_argument("--record", action="store_true", help="keep the outcome in the target's proof.json")
    p.add_argument("--tokens-in", type=int, help="override the measured count")
    p.add_argument("--tokens-out", type=int, help="override the measured count")
    p.add_argument("--usd", type=float, help="override the measured dollars")
    p.add_argument("--note", default="")
    s = sub.add_parser("summary")
    s.add_argument("--work", type=Path, required=True)
    args = ap.parse_args(argv)
    return {"brief": brief, "prove": prove, "summary": summary}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
