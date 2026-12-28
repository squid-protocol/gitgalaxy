"""Scan-cost gate (#11022): does this change make a real scan slower, or make it drop files?

Two scan-time regressions shipped without any test noticing (fixed in #11020):

* #8585 built a Chronometer in every parse worker; each one walked the repository's whole git history.
  Golden scans run with `GITGALAXY_DISABLE_GIT_HISTORY=1` on a corpus with no `.git`, so it cost nothing there
  and 2.5x on selenium.
* #10172 ran JavaScript's `args` rule over blanked module text: seconds per file, and react files past the 60 s
  failsafe were dropped as "unparsable". No crucible file had that shape, and a dropped file is no test failure.

Unit-level timing tests (`tests/_timing.py`, the ReDoS sweeps) time one rule on one payload. This gate times
the whole engine on a whole corpus, BASE against HEAD on the same runner in the same job, so the runner's speed
cancels out:

1. **Dropped files.** A file the base engine parsed that the head engine times out on, crashes on or no longer
   returns fails the gate. The scan's own 60 s per-file fuse is wall time, so at that limit a drop is a coin flip:
   language-crucible's checker.ts takes about 60 s on a slow runner and failed 15 PRs that did not touch it
   (#12359). Both engines therefore run with a fuse of `FUSE_S`, `FILE_RATIO` times the product's: a file that
   still trips it costs 3x any file the product can parse, and one below it is judged by its cost (2). A file that
   crosses the product's own 60 s is a warning.
2. **Per-file cost.** Each parse worker reports its own thread CPU per file (`GITGALAXY_FILE_COST_OUT`), which
   other workers on the machine do not stretch. A file that costs >= `FILE_MIN_S` and more than
   `FILE_RATIO` x its base cost (+ `FILE_SLACK_S`) fails: that is the react-shaped regression, invisible in
   a corpus total.
3. **Whole-scan CPU.** user+sys of the scan and its workers, base vs head. Over `TOTAL_FAIL` fails, over
   `TOTAL_WARN` warns. This is the Chronometer-shaped regression (cost outside any one file). The ratio is the
   lower of min/min and the median of the per-round ratios: a runner that slows down for good after the first scan
   leaves one fast base and no fast head, and min/min then reads a no-op change as 1.24x (#12359).

Timings are the minimum over rounds (noise only adds time, as in `tests/_timing.py`), and a round is only
repeated while something is over a limit, up to `MAX_ROUNDS`. Rounds interleave base and head.

    python tests/tools/scan_cost_gate.py run --base-engine ../base --head-engine . \\
        --target ../language-crucible/data --target /tmp/gate/stress --history-target /tmp/gate/history \\
        --summary "$GITHUB_STEP_SUMMARY"
    python tests/tools/scan_cost_gate.py prepare --out /tmp/gate --commits 30000

A base engine without the per-file hook (before this gate merged) is compared on outcomes it can see in the
audit's excluded queue and on whole-scan CPU only.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    import resource  # POSIX only: child-process CPU; the gate runs on Linux CI
except ImportError:  # pragma: no cover - Windows (#4934)
    resource = None  # type: ignore[assignment]

# Limits, stated once. The honest base/head CPU difference of a no-op change on one runner is a few percent.
TOTAL_WARN = 1.05
TOTAL_FAIL = 1.15
FILE_MIN_S = 0.5  # a file under this much CPU is never flagged: clock and GC noise dominate it
FILE_RATIO = 3.0
FILE_SLACK_S = 0.1
PRODUCT_FUSE_S = 60  # gitgalaxy.galaxyscope.FILE_FUSE_S (a test pins them equal)
FUSE_S = int(FILE_RATIO * PRODUCT_FUSE_S)
MAX_ROUNDS = 3
SCAN_TIMEOUT_S = 1800

EXCLUDED_QUEUE_KEY = "5. Unparsable Artifacts (Excluded Artifacts Queue)"
_DROP_WORDS = ("timeout", "timed out", "hardware failure")


def _is_drop(reason: str | None) -> bool:
    return bool(reason) and any(w in reason.lower() for w in _DROP_WORDS)


# --------------------------------------------------------------------------- measuring


def check_engine(engine: Path, python: str = sys.executable) -> None:
    """Fail loudly unless `PYTHONPATH=engine` really imports that checkout. An editable install of the other
    side, or a stray copy on sys.path, would otherwise compare one engine with itself and always pass."""
    proc = subprocess.run(  # noqa: S603
        [python, "-c", "import gitgalaxy, sys; sys.stdout.write(gitgalaxy.__file__)"],
        cwd=tempfile.gettempdir(),
        env={**os.environ, "PYTHONPATH": str(engine)},
        capture_output=True,
        text=True,
        check=True,
    )
    got = Path(proc.stdout).resolve()
    if not got.is_relative_to(engine.resolve()):
        raise RuntimeError(f"PYTHONPATH={engine} imported gitgalaxy from {got}, not from that checkout")


def measure(engine: Path, target: Path, history: bool, python: str = sys.executable) -> dict[str, Any]:
    """Scan `target` with the engine checked out at `engine`; CPU, wall, per-file costs and dropped files."""
    with tempfile.TemporaryDirectory(prefix="scan-cost-") as tmp:
        out_dir = Path(tmp) / "out"
        cost_path = Path(tmp) / "file_costs.json"
        env = {
            **os.environ,
            "PYTHONPATH": str(engine),
            "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER",
            "GITGALAXY_FILE_COST_OUT": str(cost_path),
            "GITGALAXY_FILE_FUSE_S": str(FUSE_S),
        }
        if history:
            env.pop("GITGALAXY_DISABLE_GIT_HISTORY", None)
        else:
            env["GITGALAXY_DISABLE_GIT_HISTORY"] = "1"
        if resource is None:
            raise RuntimeError("the scan-cost gate needs the POSIX resource module (child-process CPU)")
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        t0 = time.perf_counter()
        proc = subprocess.run(  # noqa: S603
            [python, "-m", "gitgalaxy.galaxyscope", str(target), "--output", str(out_dir) + os.sep],
            cwd=tmp,  # never the engine dir: `-m` must import the engine from PYTHONPATH, not a stray cwd copy
            env=env,
            capture_output=True,
            text=True,
            timeout=SCAN_TIMEOUT_S,
        )
        wall = time.perf_counter() - t0
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        if proc.returncode != 0:
            raise RuntimeError(f"scan failed ({engine}): {proc.stderr[-2000:]}")
        files = json.loads(cost_path.read_text(encoding="utf-8")) if cost_path.exists() else None
        dropped = set()
        audits = list(out_dir.glob("*_galaxy_audit.json"))
        if audits:
            audit = json.loads(audits[0].read_text(encoding="utf-8"))
            for entry in audit.get(EXCLUDED_QUEUE_KEY) or []:
                if isinstance(entry, dict) and _is_drop(str(entry.get("Diagnostic Reason", ""))):
                    dropped.add(str(entry.get("Path", "?")))
        if files is not None:
            dropped |= {p for p, (status, _cpu, reason) in files.items() if status != "success" and _is_drop(reason)}
        return {
            "cpu_s": (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime),
            "wall_s": wall,
            "files": files,
            "dropped": sorted(dropped),
        }


def merge_min(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Minimum over rounds: whole-scan CPU, and each file's CPU. Outcomes come from the first round (they are
    deterministic; a later round that disagrees is itself reported by the caller's drop check)."""
    out = {"cpu_s": min(r["cpu_s"] for r in runs), "wall_s": min(r["wall_s"] for r in runs), "rounds": len(runs)}
    out["cpu_rounds"] = [r["cpu_s"] for r in runs]
    out["dropped"] = sorted(set().union(*(set(r["dropped"]) for r in runs)))
    if all(r["files"] is not None for r in runs):
        files: dict[str, list[Any]] = {}
        for r in runs:
            for path, (status, cpu, reason) in r["files"].items():
                if path not in files:
                    files[path] = [status, cpu, reason]
                else:
                    files[path][1] = min(files[path][1], cpu)
        out["files"] = files
    else:
        out["files"] = None
    return out


# --------------------------------------------------------------------------- judging


def cpu_ratio(base: dict[str, Any], head: dict[str, Any]) -> float:
    """Head / base whole-scan CPU: the lower of min/min and the median over the rounds' own ratios."""
    ratio = head["cpu_s"] / base["cpu_s"] if base["cpu_s"] > 0 else 1.0
    pairs = [h / b for b, h in zip(base.get("cpu_rounds") or [], head.get("cpu_rounds") or []) if b > 0]
    return min(ratio, statistics.median(pairs)) if pairs else ratio


def judge(base: dict[str, Any], head: dict[str, Any]) -> dict[str, Any]:
    """The verdict for one target: lists of failures and warnings, plus the numbers behind them."""
    fails: list[str] = []
    warns: list[str] = []
    new_drops = sorted(set(head["dropped"]) - set(base["dropped"]))
    if new_drops:
        fails.append(f"{len(new_drops)} file(s) newly dropped (timeout / crash): " + ", ".join(new_drops[:10]))
    if base["files"] is not None and head["files"] is not None:
        gone = sorted(
            p for p, v in base["files"].items() if v[0] == "success" and p not in head["files"] and p not in new_drops
        )
        if gone:
            fails.append(f"{len(gone)} file(s) the base parsed are missing from the head scan: " + ", ".join(gone[:10]))
    slow: list[tuple[float, str, float, float]] = []
    if base["files"] is not None and head["files"] is not None:
        for path, (_status, h_cpu, _reason) in head["files"].items():
            b = base["files"].get(path)
            if b is None:
                continue
            b_cpu = b[1]
            if h_cpu >= FILE_MIN_S and h_cpu > FILE_RATIO * b_cpu + FILE_SLACK_S:
                slow.append((h_cpu / max(b_cpu, 1e-3), path, b_cpu, h_cpu))
        slow.sort(reverse=True)
        if slow:
            fails.append(
                f"{len(slow)} file(s) over {FILE_RATIO:g}x their base CPU: "
                + ", ".join(f"{p} {b:.2f}s->{h:.2f}s" for _r, p, b, h in slow[:10])
            )
        crossed = [
            f"{path} {base['files'][path][1]:.0f}s->{v[1]:.0f}s"
            for path, v in sorted(head["files"].items())
            if path in base["files"] and base["files"][path][1] < PRODUCT_FUSE_S <= v[1]
        ]
        if crossed:
            warns.append(
                f"over the scan's {PRODUCT_FUSE_S} s per-file limit on this runner: " + ", ".join(crossed[:10])
            )
    ratio = cpu_ratio(base, head)
    if ratio > TOTAL_FAIL:
        fails.append(f"whole-scan CPU {ratio:.2f}x base ({base['cpu_s']:.1f}s -> {head['cpu_s']:.1f}s)")
    elif ratio > TOTAL_WARN:
        warns.append(f"whole-scan CPU {ratio:.2f}x base ({base['cpu_s']:.1f}s -> {head['cpu_s']:.1f}s)")
    return {"ratio": ratio, "fails": fails, "warns": warns, "slow": slow[:20], "new_drops": new_drops}


def timing_only(verdict: dict[str, Any]) -> bool:
    """True when every failure is a timing one, which another round can settle; drops are final."""
    return not verdict["new_drops"] and all("missing from the head" not in f for f in verdict["fails"])


# --------------------------------------------------------------------------- orchestration


def run_gate(base_engine: Path, head_engine: Path, targets: list[tuple[str, Path, bool]]) -> list[dict[str, Any]]:
    for engine in (base_engine, head_engine):
        check_engine(engine)
    results = []
    for name, target, history in targets:
        base_runs: list[dict[str, Any]] = []
        head_runs: list[dict[str, Any]] = []
        verdict: dict[str, Any] = {}
        for _ in range(MAX_ROUNDS):
            # Interleave, and alternate who goes first, so neither engine always gets the warm page cache.
            pair = [(base_engine, base_runs), (head_engine, head_runs)]
            if len(base_runs) % 2:
                pair.reverse()
            for engine, sink in pair:
                sink.append(measure(engine, target, history))
            base, head = merge_min(base_runs), merge_min(head_runs)
            verdict = judge(base, head)
            if not verdict["fails"] or not timing_only(verdict):
                break
        results.append({"target": name, "base": base, "head": head, **verdict})
    return results


def render(results: list[dict[str, Any]]) -> str:
    lines = [
        "## Scan-cost gate (#11022)",
        "",
        "| target | base CPU | head CPU | ratio | rounds | verdict |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        verdict = "FAIL" if r["fails"] else ("warn" if r["warns"] else "ok")
        lines.append(
            f"| {r['target']} | {r['base']['cpu_s']:.1f}s | {r['head']['cpu_s']:.1f}s | {r['ratio']:.2f}x "
            f"| {r['base']['rounds']} | {verdict} |"
        )
    for r in results:
        lines.extend(f"- **FAIL** {r['target']}: {msg}" for msg in r["fails"])
        lines.extend(f"- warn {r['target']}: {msg}" for msg in r["warns"])
    if any(r["base"]["files"] is None for r in results):
        lines.append("")
        lines.append("_The base engine predates the per-file hook: per-file costs were not compared._")
    lines.append("")
    lines.append(
        f"Limits: whole-scan CPU fail > {TOTAL_FAIL:g}x, warn > {TOTAL_WARN:g}x; a file fails at >= {FILE_MIN_S:g}s "
        f"and > {FILE_RATIO:g}x base + {FILE_SLACK_S:g}s; any newly dropped file fails. Minimum over rounds."
    )
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- synthetic history


def make_history(out: Path, commits: int, files: int = 40, hot: int = 4) -> None:
    """A small repository with a long history, built with `git fast-import` (seconds, no clone): the shape that
    made per-worker history walks expensive (#8585). Deterministic: fixed names, dates and contents."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(out)], check=True)  # noqa: S603,S607
    stream: list[bytes] = []
    for i in range(commits):
        who = f"dev{i % 7} <dev{i % 7}@example.invalid> {1_600_000_000 + i * 3600} +0000"
        msg = f"change {i}\n".encode()
        stream.append(b"commit refs/heads/main\n")
        stream.append(f"mark :{i + 1}\nauthor {who}\ncommitter {who}\n".encode())
        stream.append(b"data %d\n%s" % (len(msg), msg))
        if i:
            stream.append(f"from :{i}\n".encode())
        # The first commit adds every file; later ones touch only a few hot files. A history walk that stops once it
        # has seen every current file (the Chronometer's coverage stop) must then go all the way back to the root,
        # as it does on a real repository's untouched old files.
        for k in ((i * 7) % hot, (i * 3 + 1) % hot) if i else range(files):
            body = (
                f"def handler_{k}(value, scale={i % 9 + 1}):\n"
                f"    total = 0\n    for step in range(value):\n        if step % {k % 5 + 2} == 0:\n"
                f"            total += step * scale\n    return total  # rev {i}\n"
            ).encode()
            stream.append(f"M 100644 inline pkg/mod_{k:02d}.py\ndata {len(body)}\n".encode() + body + b"\n")
        stream.append(b"\n")
    subprocess.run(["git", "fast-import", "--quiet"], cwd=out, input=b"".join(stream), check=True)  # noqa: S607
    subprocess.run(["git", "checkout", "-q", "-f", "main"], cwd=out, check=True)  # noqa: S607


# --------------------------------------------------------------------------- stress corpus


def make_stress(out: Path) -> None:
    """Small synthetic files in the shapes that have blown up a real scan, written fresh each run (deterministic,
    no third-party code). Add a shape here whenever a corpus scan finds a new one."""
    if out.exists():
        shutil.rmtree(out)
    (out / "src").mkdir(parents=True)
    (out / "data").mkdir()
    # #10172: a typed (Flow/TS generic) exported function leaves `export function` + a run of blanked lines in the
    # module-level calls unit; JavaScript's `args` rule backtracked for ~10 s per 100-line file there.
    js = ['import * as Scheduler from "scheduler";', ""]
    for i in range(3):
        js.append(f"export function makeQueue{i}<T>(limit: number) {{")
        js += [f"  const slot{j}: T | null = limit > {j} ? null : null;" for j in range(30)]
        js += ["  return { slot0 };", "}", ""]
    (out / "src" / "queue.js").write_text("\n".join(js) + "\n", encoding="utf-8")
    # The long-line secret pass (#11020): one ~0.6 MB line of serialized data, every line-wide pattern runs on it.
    cells = [
        f'{{"c":"{chr(97 + i % 26)}","fg":{{"r":{i * 37 % 256},"g":{i * 91 % 256},"b":{i * 53 % 256}}},'
        f'"bg":"Background","flags":"","extra":null}}'
        for i in range(6000)
    ]
    (out / "data" / "grid.json").write_text(
        '{"raw":{"inner":[{"inner":[' + ",".join(cells) + '],"occ":80}]}}', encoding="utf-8"
    )


def prepare(out: Path, commits: int) -> None:
    make_stress(out / "stress")
    make_history(out / "history", commits)


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="measure base and head, judge, write the summary; exit 1 on a failure")
    r.add_argument("--base-engine", type=Path, required=True)
    r.add_argument("--head-engine", type=Path, required=True)
    r.add_argument("--target", type=Path, action="append", default=[], help="scanned with git history off")
    r.add_argument("--history-target", type=Path, action="append", default=[], help="scanned with git history on")
    r.add_argument("--summary", type=Path, help="append the markdown report here (e.g. $GITHUB_STEP_SUMMARY)")
    r.add_argument("--json", type=Path, help="write the full results here")
    h = sub.add_parser(
        "prepare", help="build the synthetic stress corpus (OUT/stress) and long-history repo (OUT/history)"
    )
    h.add_argument("--out", type=Path, required=True)
    h.add_argument("--commits", type=int, default=30000)
    args = ap.parse_args(argv)

    if args.cmd == "prepare":
        prepare(args.out, args.commits)
        return 0
    # Absolute: each scan runs from a temporary cwd (see measure), where a relative target would not exist.
    targets = [(t.name or str(t), t.resolve(), False) for t in args.target]
    targets += [(f"{t.name} (git history)", t.resolve(), True) for t in args.history_target]
    if not targets:
        ap.error("give at least one --target or --history-target")
    results = run_gate(args.base_engine.resolve(), args.head_engine.resolve(), targets)
    report = render(results)
    print(report)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as fh:
            fh.write(report)
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, default=list), encoding="utf-8")
    return 1 if any(r["fails"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
