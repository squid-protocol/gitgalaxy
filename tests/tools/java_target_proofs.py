#!/usr/bin/env python3
"""Are the readable Java targets still proved on today's cases?

A target (`tests/java_targets/<name>/port`) is proved by hand with `java_cleanup.py prove`, and nothing runs it again when
its case grows. The account update passed 249 of 249 scenarios on 2026-12-12; by 2026-12-31 its case had 321 and it failed 4.

    python tests/tools/java_target_proofs.py                       # what is out of date, and why
    python tests/tools/java_target_proofs.py --base origin/main    # the pull request check (small-audits.yml)
    python tests/tools/java_target_proofs.py --issue [--dry-run]   # the nightly issue (doc-drift.yml)

`java_cleanup.py prove CASE ... --record` writes `tests/java_targets/<name>/proof.json` when the proof passes: per case the
fingerprint of the case, the fingerprint of the Java (the target's own and its `--shared` directories), the verdict and the
day. `{"not_a_target": "<why>"}` marks a directory that no case proves by itself, `"skipped": {CASE: WHY}` a case of the
same program the target is not meant to pass.

A case is current when both fingerprints still match; its `evidence.json`, a result, is in neither. `--base` fails only on
a target whose Java this pull request changes: prove it again. A pull request that changes a case gets a notice, not a
failure; the nightly issue keeps it in view. Not fingerprinted: the harness, the oracle and the cobolrt, which
`evidence.py` tracks for the rule-based ports."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import doc_drift_issues  # noqa: E402

REPO = TOOLS.parents[1]
CASES = REPO / "tests" / "equivalence"
TARGETS = REPO / "tests" / "java_targets"
RECORD = "proof.json"
TITLE = "Java targets: proof out of date"
LABEL = "area:translator"
# files of a case that no run reads; evidence.json is what a run wrote, so renewing it changes no input
NOT_COMPARED = {"LICENSE", "NOTICE", "README.md", "evidence.json"}


def _digest(parts: list[tuple[str, bytes]]) -> str:
    h = hashlib.sha256()
    for name, data in parts:
        h.update(name.encode() + b"\0" + hashlib.sha256(data.replace(b"\r\n", b"\n")).digest())
    return h.hexdigest()[:16]


def case_fingerprint(case_dir: Path) -> str:
    """Everything in the case but its notes: a reworded note does not make a proof stale."""
    parts = []
    for f in sorted(p for p in case_dir.rglob("*") if p.is_file()):
        rel = f.relative_to(case_dir).as_posix()
        if rel in NOT_COMPARED:
            continue
        data = f.read_bytes()
        if rel == "case.json":
            case = json.loads(data)
            case.pop("notes", None)
            data = json.dumps(case, sort_keys=True).encode()
        parts.append((rel, data))
    return _digest(parts)


def java_fingerprint(ports: list[Path]) -> str:
    return _digest([(f"{n}/{f.relative_to(port).as_posix()}", f.read_bytes())
                    for n, port in enumerate(ports) for f in sorted(port.rglob("*.java"))])  # fmt: skip


def load(target: Path) -> dict[str, Any]:
    f = target / RECORD
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def _save(target: Path, record: dict[str, Any]) -> None:
    record["cases"] = dict(sorted(record.get("cases", {}).items()))
    (target / RECORD).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def recordable(clean: Path, shared: list[Path], faults: str, first_difference: bool) -> str:
    """Why this proof cannot be recorded; empty when it can."""
    if faults != "all" or first_difference:
        return "a partial run is no proof to record: use neither --faults nor --first-difference"
    for d in (clean, *shared):
        full = d.resolve()
        if full.name != "port" or full.parent.parent != TARGETS.resolve():
            return f"{d} is not tests/java_targets/<name>/port"
    return ""


def before(case: str, clean: Path, shared: list[Path]) -> dict[str, Any]:
    """The entry to record, taken before the proof runs, so an edit during the run leaves it stale and not wrongly current."""
    return {"case": case_fingerprint(CASES / case), "java": java_fingerprint([*shared, clean]),
            "shared": [d.resolve().parent.name for d in shared]}  # fmt: skip


def write(case: str, clean: Path, entry: dict[str, Any], proved: bool, text: str) -> str:
    """Records a proof that passed; one that failed drops what was recorded for the case."""
    target = clean.resolve().parent
    record = load(target)
    if proved:
        record.setdefault("cases", {})[case] = {**entry, "result": text, "proved": time.strftime("%Y-%m-%d")}
    elif record.get("cases", {}).pop(case, None) is None:
        return "nothing recorded: not proved"
    _save(target, record)
    return f"{'recorded in' if proved else 'dropped from'} {target.name}/{RECORD}"


def _programs() -> dict[tuple[str, str], list[str]]:
    """(corpus, program source) -> the cases that run it."""
    out: dict[tuple[str, str], list[str]] = {}
    for f in sorted(CASES.glob("*/case.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        out.setdefault((c.get("corpus", ""), c.get("program_source", "")), []).append(f.parent.name)
    return out


def problems(target: Path, siblings: dict[tuple[str, str], list[str]]) -> list[dict[str, str]]:
    """What is out of date about one target: `{"kind", "text"}`; the kinds are record, java and case."""
    record = load(target)
    if record.get("not_a_target"):
        return []
    proofs = record.get("cases", {})
    if not proofs:
        return [{"kind": "record", "text": "no proof is recorded"}]
    out = []
    known = {*proofs, *record.get("skipped", {})}
    for case, p in proofs.items():
        if not (CASES / case / "case.json").is_file():
            out.append({"kind": "case", "text": f"`{case}` no longer exists"})
            continue
        since = f"since it was proved on {p['proved']}"
        ports = [target.parent / s / "port" for s in p["shared"]] + [target / "port"]
        if java_fingerprint(ports) != p["java"]:
            out.append({"kind": "java", "text": f"`{case}`: the Java changed {since}"})
        if case_fingerprint(CASES / case) != p["case"]:
            out.append({"kind": "case", "text": f"`{case}`: the case changed {since}"})
        c = json.loads((CASES / case / "case.json").read_text(encoding="utf-8"))
        source = c.get("program_source", "")
        if source.startswith("@case/"):  # the case's own driver, such as a sort step's: no other case runs it
            continue
        for other in siblings.get((c.get("corpus", ""), source), []):
            if other not in known:
                known.add(other)
                out.append({"kind": "case", "text": f"`{other}` runs the same program and was never proved"})
    return out


def stale() -> dict[str, list[dict[str, str]]]:
    siblings = _programs()
    found = {p.parent.name: problems(p.parent, siblings) for p in sorted(TARGETS.glob("*/port"))}
    return {name: ps for name, ps in found.items() if ps}


def touched(changed: list[str], target: Path) -> bool:
    """Whether the changed files hold Java the target is proved with, or its record."""
    used = {target.name, *(s for p in load(target).get("cases", {}).values() for s in p["shared"])}
    return any(f.startswith(f"tests/java_targets/{u}/port/") for f in changed for u in used) or (
        f"tests/java_targets/{target.name}/{RECORD}" in changed
    )


def split(found: dict[str, list[dict[str, str]]], changed: list[str]) -> tuple[list[str], list[str]]:
    """(failures, notices) of a pull request: it answers for the Java it changes, and is told about the cases it changes."""
    fail, note = [], []
    for name, ps in found.items():
        ours = touched(changed, TARGETS / name)
        for p in ps:
            line = f"{name}: {p['text']}"
            if ours:
                fail.append(line)
            elif p["kind"] == "case" and any(
                f"tests/equivalence/{c}/" in f for f in changed for c in _named(p["text"])
            ):
                note.append(line)
    return fail, note


def _named(text: str) -> list[str]:
    return text.split("`")[1::2]


def check(base: str) -> int:
    cmd = ["git", "diff", "--name-only", f"{base}...HEAD"]
    diff = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=REPO, check=True)  # noqa: S603
    fail, note = split(stale(), diff.stdout.splitlines())
    for line in note:
        print(f"::notice title=Java target proof out of date::{line}")
    for line in fail:
        print(f"::error title=Java target not proved::{line}")
    if fail:
        print("Prove each one again: java_cleanup.py prove CASE --shared ... --clean ... --work W --record")
    else:
        print(f"java-target-proofs: OK ({len(note)} notice(s))")
    return 1 if fail else 0


def issue_body(found: dict[str, list[dict[str, str]]]) -> str:
    intro = (
        f"{len(found)} readable Java target(s) are not proved on today's cases. Written each night by "
        "`tests/tools/java_target_proofs.py`; the issue closes when the list is empty."
    )
    how = (
        "For each: run `java_cleanup.py prove CASE --work W --clean tests/java_targets/<name>/port --record` (its README "
        "has the `--shared` directories). If it fails, fix the target from the COBOL; never change the case."
    )
    lines = [intro, "", how, ""]
    for name, ps in found.items():
        lines.append(f"- [ ] `{name}`: " + "; ".join(p["text"] for p in ps))
    return "\n".join(lines) + "\n"


def decide(found: dict[str, list[dict[str, str]]], current: dict[str, Any] | None) -> dict[str, Any] | None:
    """The one change the issue needs, or None."""
    if not found:
        return {"op": "close", "number": current["number"]} if current else None
    body = issue_body(found)
    if current is None:
        return {"op": "create", "body": body}
    return (
        None
        if (current["body"] or "").strip() == body.strip()
        else {"op": "update", "number": current["number"], "body": body}
    )


def issue(repo: str, dry: bool) -> int:
    gh = doc_drift_issues.gh
    items = gh("api", f"repos/{repo}/issues?state=open&labels={LABEL}&per_page=100", "--paginate", "--slurp") or []
    current = next((i for page in items for i in page if i["title"] == TITLE and "pull_request" not in i), None)
    act = decide(stale(), current)
    print(json.dumps(act, indent=2) if act else "nothing to change")
    if dry or not act:
        return 0
    if act["op"] == "create":
        gh(
            "api",
            f"repos/{repo}/issues",
            "-f",
            f"title={TITLE}",
            "-f",
            f"body={act['body']}",
            "-f",
            f"labels[]={LABEL}",
        )
    elif act["op"] == "update":
        gh("api", "-X", "PATCH", f"repos/{repo}/issues/{act['number']}", "-f", f"body={act['body']}")
    else:
        gh(
            "api",
            "-X",
            "PATCH",
            f"repos/{repo}/issues/{act['number']}",
            "-f",
            "state=closed",
            "-f",
            "state_reason=completed",
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", help="the pull request's base: fail on what this branch changed and did not prove")
    ap.add_argument("--issue", action="store_true", help="open, update or close the nightly issue")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", default=os.environ.get("REPO", "squid-protocol/gitgalaxy"))
    a = ap.parse_args(argv)
    if a.base:
        return check(a.base)
    if a.issue:
        return issue(a.repo, a.dry_run)
    found = stale()
    for name, ps in found.items():
        for p in ps:
            print(f"{name}: {p['text']}")
    print(f"{len(found)} target(s) out of date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
