#!/usr/bin/env python3
"""Job-stream mutation testing for JCL equivalence replacements (#4508).

Mutates the two layers of a migrated JCL job stream's Java replacement and checks that the
equivalence harness kills the mutants:

1. `orchestration` -- mutates `JclConditions.java` (emitted by `BatchForge` to evaluate JOB/EXEC
   `COND=`, `IF/THEN/ELSE`, `EVEN`/`ONLY`, and abend flush across a job's steps), compiles each
   mutant with `javac`, and runs the job-flow scenarios (`tests/equivalence/jcl/fixture/scenarios.json`
   and `tests/equivalence/jcl/ifelse/scenarios.json`, or any supplied JCL + scenario pairs).
2. `step` -- mutates a step's Java port (`mutation.all_mutants`) and re-runs the job case through
   `equivalence_job.run_case(..., step_ports={step: mutant_port}, reuse=baseline)` without
   re-running the COBOL oracle, checking that the job harness detects the difference in return code,
   step outputs, or downstream fed datasets.

    python3 tests/tools/equivalence_job_mutation.py orchestration [--sample N] [--out DIR]
    python3 tests/tools/equivalence_job_mutation.py step JOB_CASE STEP_CASE --baseline DIR [--port DIR] [--sample N] [--out DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import equivalence_job as eq_job  # noqa: E402
import mutation as mut  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge_mod  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

PKG = "com.gitgalaxy.batch"
DEFAULT_FIXTURES = (
    (REPO / "tests/equivalence/jcl/fixture/FLOW.jcl", REPO / "tests/equivalence/jcl/fixture/scenarios.json"),
    (REPO / "tests/equivalence/jcl/ifelse/FLOW.jcl", REPO / "tests/equivalence/jcl/ifelse/scenarios.json"),
)
DEFAULT_OPS = {"ROR", "COR", "NEG", "RET"}

# Driver that exercises JclConditions.bypassed(...) with full COND, IF/ELSE chain, and abend state.
ORCH_DRIVER = """package {pkg};

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;

/** Line: key TAB step|jobCond|cond|ifCond|chain|given ...
 *  chain is empty or semicolon-separated line~cond~inElse entries.
 *  given is rc:N, abend:CODE, or - (not executed). */
public final class OrchDrive {
    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String line;
        while ((line = in.readLine()) != null) {
            String[] f = line.split("\\t");
            Map<String, Integer> rcs = new LinkedHashMap<>();
            Map<String, String> abends = new LinkedHashMap<>();
            Map<String, Boolean> frozen = new HashMap<>();
            StringBuilder out = new StringBuilder(f[0]);
            for (int i = 1; i < f.length; i++) {
                String[] p = f[i].split("\u001f", -1);
                String name = p[0], jobCond = nul(p[1]), cond = nul(p[2]), ifCond = nul(p[3]);
                String[][] chain = parseChain(p[4]);
                String given = p[5];
                String action;
                if (JclConditions.bypassed(jobCond, cond, ifCond, chain, rcs, abends, frozen)) {
                    action = "bypass";
                } else {
                    if (given.startsWith("rc:")) {
                        rcs.put(name, Integer.parseInt(given.substring(3)));
                    } else if (given.startsWith("abend:")) {
                        abends.put(name, given.substring(6));
                    }
                    action = "run";
                }
                out.append('\\t').append(name).append('=').append(action);
            }
            System.out.println(out);
        }
    }

    private static String nul(String s) {
        return s.isEmpty() ? null : s;
    }

    private static String[][] parseChain(String s) {
        if (s.isEmpty()) {
            return null;
        }
        String[] entries = s.split("\u001e");
        String[][] out = new String[entries.length][3];
        for (int i = 0; i < entries.length; i++) {
            String[] parts = entries[i].split("\u001d", -1);
            out[i][0] = parts[0];
            out[i][1] = parts[1];
            out[i][2] = parts[2];
        }
        return out;
    }
}
"""

_CALL_CHAIN = re.compile(
    r'steps\.\w+\(("(?:[^"\\]|\\.)*"|null), ("(?:[^"\\]|\\.)*"), ("(?:[^"\\]|\\.)*"|null), '
    r'("(?:[^"\\]|\\.)*"|null), ("(?:[^"\\]|\\.)*"|null)'
)
_IF_CHAIN_CONST = re.compile(r"static final String\[\]\[\] IF_(\w+) = new String\[\]\[\]\{(.*?)\};")
_IF_ENTRY = re.compile(r'\{"([^"]*)",\s*"((?:[^"\\]|\\.)*)",\s*"(true|false)"\}')


def _unq(g: str) -> str | None:
    return None if g == "null" else json.loads(g)


def _plan_jobs_from_jcl(jcl_text: str, filename: str) -> dict[str, list[dict[str, Any]]]:
    """Parse JCL with `job_flow`, forge each job with `BatchForge`, and read back its step guards."""
    rows = job_flow.jcl_job_flow(jcl_text)
    jobs: dict[str, list[dict[str, Any]]] = {}
    by_job: dict[str, list[dict[str, Any]]] = {}
    job_conds: dict[str, str | None] = {}
    cur_job = ""
    for r in rows:
        if r["kind"] == "JOB":
            cur_job = r["name"]
            job_conds[cur_job] = r.get("cond")
            by_job.setdefault(cur_job, [])
        elif r["kind"] == "STEP" and not r.get("in_proc") and cur_job:
            by_job[cur_job].append(r)

    for jname, jsteps in by_job.items():
        if not jsteps:
            continue
        progs = {(s.get("program") or s.get("proc") or "STUB").upper() for s in jsteps}
        skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in sorted(progs)}
        fact = {
            "file": filename,
            "job": jname,
            "cond": job_conds.get(jname),
            "steps": [
                {
                    "ordinal": s["step_ordinal"],
                    "step": s["step_name"],
                    "program": (s.get("program") or s.get("proc") or "STUB").upper(),
                    "proc": s.get("proc"),
                    "cond": s.get("cond"),
                    "if_cond": s.get("if_cond"),
                    "if_chain": s.get("if_chain"),
                    "line": s.get("line", 1),
                }
                for s in jsteps
            ],
        }
        sections = {"job_steps": {"facts": [fact]}, "job_dds": {"facts": []}}
        forge = BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))
        sources = forge.sources()
        if not sources:
            continue
        (src_map,) = sources.values()
        cfg = next((t for k, t in src_map.items() if k.endswith("JobConfig")), "")
        chains: dict[str, list[tuple[str, str, str]]] = {}
        for ln in cfg.splitlines():
            m = _IF_CHAIN_CONST.search(ln)
            if m:
                chains[m.group(1)] = [
                    (e[0], json.loads(f'"{e[1]}"'), e[2]) for e in _IF_ENTRY.findall(m.group(2))
                ]
        planned: list[dict[str, Any]] = []
        for ln in cfg.splitlines():
            m = _CALL_CHAIN.search(ln)
            if m:
                name, jcl_name, jc, c, ic = (_unq(g) for g in m.groups())
                const = re.sub(r"\W", "_", jcl_name or name or "").upper()
                planned.append({
                    "name": name,
                    "job_cond": jc,
                    "cond": c,
                    "if_cond": ic,
                    "if_chain": chains.get(const, []),
                })
        if planned:
            jobs[jname] = planned
    return jobs


def _scenario_lines(
    fixtures: list[tuple[Path, Path]],
) -> tuple[list[str], dict[str, dict[str, str]]]:
    """Build driver stdin lines and expected {scenario_id: {step: action}} from JCL + scenario fixtures."""
    lines: list[str] = []
    expected: dict[str, dict[str, str]] = {}
    for jcl_path, scen_path in fixtures:
        jcl_text = jcl_path.read_text(encoding="utf-8")
        doc = json.loads(scen_path.read_text(encoding="utf-8"))
        plans = _plan_jobs_from_jcl(jcl_text, jcl_path.name)
        for sc in doc.get("scenarios", []):
            jname = sc["job"]
            if jname not in plans:
                continue
            sid = f"{jcl_path.parent.name}:{sc['id']}"
            given = sc.get("given") or {}
            parts = [sid]
            for st in plans[jname]:
                nm = st["name"]
                g = given.get(nm)
                if not g:
                    g_tok = "-"
                elif "abend" in g:
                    g_tok = f"abend:{g['abend']}"
                else:
                    g_tok = f"rc:{g['rc']}"
                chain_tok = "\x1e".join(f"{ln}\x1d{cond}\x1d{in_else}" for ln, cond, in_else in st["if_chain"])
                parts.append(
                    "\x1f".join([
                        nm,
                        st["job_cond"] or "",
                        st["cond"] or "",
                        st["if_cond"] or "",
                        chain_tok,
                        g_tok,
                    ])
                )
            lines.append("\t".join(parts))
            expected[sid] = dict(sc["expect"])
    return lines, expected


def _compile_and_run_orch(
    jcl_conditions_src: str, lines: list[str], work: Path, timeout: float = 15.0
) -> tuple[str, dict[str, dict[str, str]] | str]:
    """Compile `JclConditions.java` + `OrchDrive.java` and run all scenarios.
    Returns `("ok", {sid: {step: action}})` or `("compile_error"|"runtime_error"|"timeout", message)`."""
    pkg_dir = work / "src" / "com" / "gitgalaxy" / "batch"
    classes = work / "classes"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    classes.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "JclConditions.java").write_text(jcl_conditions_src, encoding="utf-8")
    (pkg_dir / "OrchDrive.java").write_text(ORCH_DRIVER.replace("{pkg}", PKG), encoding="utf-8")
    try:
        comp = subprocess.run(  # noqa: S603
            ["javac", "-encoding", "UTF-8", "-d", str(classes), *map(str, sorted(pkg_dir.glob("*.java")))],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", "javac timed out"
    if comp.returncode != 0:
        return "compile_error", comp.stderr.strip()
    try:
        run = subprocess.run(  # noqa: S603
            ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{PKG}.OrchDrive"],  # noqa: S607
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", "java timed out"
    if run.returncode != 0:
        return "runtime_error", run.stderr.strip()
    got: dict[str, dict[str, str]] = {}
    for ln in run.stdout.splitlines():
        cols = ln.split("\t")
        got[cols[0]] = dict(c.split("=", 1) for c in cols[1:])
    return "ok", got


def _orchestration_diff(expected: dict[str, dict[str, str]], got: dict[str, dict[str, str]]) -> list[str]:
    """Scenario IDs whose actual step run/bypass actions differ from `expected`."""
    return [sid for sid, want in expected.items() if got.get(sid) != want]


def mutate_orchestration(
    work: Path,
    *,
    fixtures: list[tuple[Path, Path]] | None = None,
    ops: set[str] | None = None,
    sample_n: int | None = None,
    seed: int = 0,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Mutate the forged `JclConditions.java` orchestration replacement and score kills against JCL scenarios."""
    if shutil.which("javac") is None or shutil.which("java") is None:
        raise RuntimeError("javac / java not found on PATH")
    use_fixtures = list(fixtures) if fixtures is not None else list(DEFAULT_FIXTURES)
    use_ops = set(ops) if ops is not None else set(DEFAULT_OPS)
    lines, expected = _scenario_lines(use_fixtures)
    if not expected:
        raise RuntimeError("no JCL scenarios loaded from fixtures")

    orig_src = forge_mod._RUNTIME["JclConditions"].replace("{pkg}", PKG)
    work.mkdir(parents=True, exist_ok=True)
    status, base_out = _compile_and_run_orch(orig_src, lines, work / "baseline", timeout=timeout)
    if status != "ok" or not isinstance(base_out, dict):
        raise RuntimeError(f"baseline JclConditions failed ({status}): {base_out}")
    base_diffs = _orchestration_diff(expected, base_out)
    if base_diffs:
        raise RuntimeError(f"baseline JclConditions disagreed on {len(base_diffs)} scenarios: {base_diffs[:5]}")

    every = mut.mutants_of("JclConditions.java", orig_src, use_ops)
    chosen = mut.sample(every, sample_n, seed)
    results: list[dict[str, Any]] = []
    for m in chosen:
        mutated = orig_src[: m.offset] + m.replacement + orig_src[m.offset + m.length :]
        mw = work / "mutants" / m.id
        st, out = _compile_and_run_orch(mutated, lines, mw, timeout=timeout)
        if st == "compile_error":
            verdict = "compile_error"
            killers: list[str] = []
        elif st in ("runtime_error", "timeout"):
            verdict = "killed"
            killers = [st]
        elif isinstance(out, dict):
            killers = _orchestration_diff(expected, out)
            verdict = "killed" if killers else "survived"
        else:
            verdict = "killed"
            killers = [st]
        results.append({
            "id": m.id,
            "file": m.file,
            "line": m.line,
            "op": m.op,
            "before": m.before.strip(),
            "after": m.after.strip(),
            "status": verdict,
            "killers": killers[:10],
        })
    killed = sum(1 for r in results if r["status"] == "killed")
    survived = sum(1 for r in results if r["status"] == "survived")
    compile_errors = sum(1 for r in results if r["status"] == "compile_error")
    effective = killed + survived
    report: dict[str, Any] = {
        "kind": "job_orchestration_mutation",
        "target": "JclConditions.java",
        "scenarios": len(expected),
        "total_enumerated": len(every),
        "tested": len(results),
        "killed": killed,
        "survived": survived,
        "compile_error": compile_errors,
        "kill_pct": round(100.0 * killed / effective, 1) if effective else None,
        "results": results,
    }
    (work / "mutation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def mutate_job_step(
    api: Any,
    job: dict[str, Any],
    step_case: str,
    port_dir: Path,
    baseline_work: Path,
    work: Path,
    *,
    ops: set[str] | None = None,
    sample_n: int | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    """Mutate one step's Java port and re-run the job case with `--reuse` against `baseline_work`."""
    if step_case not in eq_job.step_names(job):
        raise ValueError(f"step {step_case!r} is not in job {job.get('name')!r}")
    use_ops = set(ops) if ops is not None else set(DEFAULT_OPS)
    every = mut.all_mutants(port_dir, use_ops)
    chosen = mut.sample(every, sample_n, seed)
    work.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for m in chosen:
        mw = work / "mutants" / m.id
        mutant_port = mut.write_mutant(port_dir, m, mw / "port")
        run_work = mw / "run"
        try:
            rc = eq_job.run_case(
                api,
                job,
                run_work,
                port=True,
                step_ports={step_case: mutant_port},
                reuse=baseline_work,
            )
        except (RuntimeError, SystemExit) as e:
            results.append({
                "id": m.id,
                "file": m.file,
                "line": m.line,
                "op": m.op,
                "status": "killed",
                "killers": [f"error: {e}"],
            })
            continue
        killers: list[str] = []
        rep_path = run_work / "report.json"
        if rep_path.is_file():
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            killers = [s["case"] for s in rep.get("steps", []) if not s.get("ok")]
        verdict = "killed" if rc != 0 else "survived"
        results.append({
            "id": m.id,
            "file": m.file,
            "line": m.line,
            "op": m.op,
            "before": m.before.strip(),
            "after": m.after.strip(),
            "status": verdict,
            "killers": killers,
        })
    killed = sum(1 for r in results if r["status"] == "killed")
    survived = sum(1 for r in results if r["status"] == "survived")
    effective = killed + survived
    report: dict[str, Any] = {
        "kind": "job_step_mutation",
        "job": job.get("name"),
        "step": step_case,
        "total_enumerated": len(every),
        "tested": len(results),
        "killed": killed,
        "survived": survived,
        "kill_pct": round(100.0 * killed / effective, 1) if effective else None,
        "results": results,
    }
    (work / "mutation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_orch = sub.add_parser("orchestration", help="Mutate forged JclConditions.java against JCL scenarios")
    p_orch.add_argument("--sample", type=int, default=None, help="Randomly sample N mutants (deterministic)")
    p_orch.add_argument("--seed", type=int, default=0)
    p_orch.add_argument("--ops", nargs="+", default=sorted(DEFAULT_OPS))
    p_orch.add_argument("--out", type=Path, default=None)

    p_step = sub.add_parser("step", help="Mutate one step's Java port and re-run the job case with reuse")
    p_step.add_argument("job_case", help="Job case name under tests/equivalence/jobs/")
    p_step.add_argument("step_case", help="Step case name within the job")
    p_step.add_argument("--baseline", type=Path, required=True, help="Baseline job run directory (--keep)")
    p_step.add_argument("--port", type=Path, default=None, help="Port directory for step_case")
    p_step.add_argument("--sample", type=int, default=None)
    p_step.add_argument("--seed", type=int, default=0)
    p_step.add_argument("--ops", nargs="+", default=sorted(DEFAULT_OPS))
    p_step.add_argument("--out", type=Path, default=None)

    args = ap.parse_args(argv)
    work = args.out or Path(tempfile.mkdtemp(prefix="job_mut_"))
    if args.cmd == "orchestration":
        rep = mutate_orchestration(work, ops=set(args.ops), sample_n=args.sample, seed=args.seed)
        print(
            f"orchestration mutation ({rep['target']}, {rep['scenarios']} scenarios): "
            f"{rep['killed']}/{rep['killed'] + rep['survived']} killed ({rep['kill_pct']}%), "
            f"{rep['compile_error']} compile errors -- {work / 'mutation_report.json'}"
        )
        return 0 if rep["killed"] > 0 else 1

    import equivalence as eq

    job = eq.load_case(args.job_case)
    port_dir = args.port or mut.port_dir(args.step_case)
    rep = mutate_job_step(
        eq,
        job,
        args.step_case,
        port_dir,
        args.baseline,
        work,
        ops=set(args.ops),
        sample_n=args.sample,
        seed=args.seed,
    )
    print(
        f"step mutation ({rep['job']}.{rep['step']}): "
        f"{rep['killed']}/{rep['killed'] + rep['survived']} killed ({rep['kill_pct']}%) "
        f"-- {work / 'mutation_report.json'}"
    )
    return 0 if rep["killed"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
