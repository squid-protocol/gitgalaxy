#!/usr/bin/env python3
"""Whether a pull request needs the Python audits (the plan step of ruff-audit.yml, mypy-audit.yml, small-audits.yml, gitgalaxy.yml, #6278).

    python tests/tools/audit_skip_plan.py --profile lint|small|gate [--event pull_request] [--base origin/main]
                                          [--files FILE ...] [--labels a,b] [--github-output PATH]

The three audits are required (or share a slot with one), so their workflows cannot take a path filter: they always
start, report, and this step decides whether the install and the audit run (`none`) or not (`full`). Their jobs and steps
are gated on the output, never the workflow trigger, so a `none` PR still gets a green check.

`none` needs every changed file to be docs the profile provably does not read, by the classifier's area() AND an
extension that no audit lints, type-checks or loads as config:

* `lint` (ruff, mypy: they read .py / .pyi under the repo and pyproject.toml): `prose`, `test-read-doc`, `agent-config`.
* `small` (dead-key, ast-accuracy, signal-contract, golden-master guard: they read tests/, docs/signal_contracts.md and the
  whole engine): the `lint` areas minus `SMALL_READS`, the one doc they open (the four scripts name no other .md, so a
  README or a register page is not their input; they are not the tests that read it, the suite plan runs those).

* `gate` (gitgalaxy.yml's pre-gate: Vault Sentinel, X-Ray, Import Policy Gate scan code and manifests): the `lint`
  areas. The workflow used to ignore `docs/**` altogether; it now asks this plan instead, so prose outside docs/ skips too.
  Its secret and import checks judge one file at a time, so a pull request is `changed`: they read a copy of its changed
  files (`--stage DIR`, same relative paths, so the path allowlists apply) instead of all 8,000, 7 minutes of the job's 7.5.
  A change to the checks, their configuration or the action (GATE_CODE) is still `full`, and so is the daily run on main.

Anything else, a `.py` / `.pyi` / `.toml` / `.json` / `.txt` / `.yml` / `.sh` file even under docs or .claude, a rename from
such a file, the `shepherd:full` label, an unreadable or empty diff, and every event that is not a pull_request is `full`.
Prints JSON {mode, reason}; with --github-output appends mode=none|full (gate: also changed) and target=<what to scan>. Stdlib only: it runs before anything is installed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_classifier  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
FULL_LABEL = "shepherd:full"
PROFILES = {
    "lint": ("prose", "test-read-doc", "agent-config"),
    "small": ("prose", "test-read-doc", "agent-config"),
    "gate": ("prose", "test-read-doc", "agent-config"),
}
# docs a profile's audit opens itself (signal_contract_audit.py --ci re-renders and compares RENDER_PATH)
PROFILE_READS = {"small": ("docs/signal_contracts.md",)}
# What decides the pre-gate's verdicts: a change here can move the verdict on a file the pull request did not touch.
GATE_CODE = (
    "gitgalaxy/security/",
    "gitgalaxy/tools/supply_chain_security/",
    "gitgalaxy/standards/config_resolver.py",
    "gitgalaxy/standards/gitgalaxy_config.py",
    "gitgalaxy/core/aperture.py",
    "gitgalaxy/core/source_text.py",
    ".galaxyscope.yaml",
    ".github/workflows/gitgalaxy.yml",
    "action.yml",
    "tests/tools/audit_skip_plan.py",
)
# a file the audits could read as code or config, wherever it sits (docs/x.py, .claude/hooks/y.sh ...)
CODE_SUFFIXES = (".py", ".pyi", ".toml", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".cfg", ".ini", ".sh", ".ipynb")


def plan(files: list[str], event: str, profile: str, labels: tuple[str, ...] = (), refs: dict | None = None) -> dict:
    full = {"mode": "full"}
    if event != "pull_request":
        return {**full, "reason": f"{event}: always the full audit"}
    if FULL_LABEL in labels:
        return {**full, "reason": f"label {FULL_LABEL}"}
    if not files:
        return {**full, "reason": "no changed files found (the diff is unreadable or empty)"}
    refs = change_classifier.load() if refs is None else refs
    allowed = PROFILES[profile]
    reads = PROFILE_READS.get(profile, ())
    reach = sorted(
        f
        for f in files
        if f in reads or f.lower().endswith(CODE_SUFFIXES) or change_classifier.area(f, refs) not in allowed
    )
    if reach and profile == "gate" and not any(f.startswith(GATE_CODE) for f in files):
        return {"mode": "changed", "reason": f"the secret and import checks read the {len(files)} changed file(s)"}
    if reach:
        return {**full, "reason": f"{len(reach)} changed file(s) can reach the {profile} audits, first: {reach[0]}"}
    return {"mode": "none", "reason": f"every changed file is {'/'.join(allowed)} no {profile} audit reads"}


def stage(files: list[str], out: Path, root: Path = REPO_ROOT) -> int:
    """Copy the changed files that still exist to `out` under their own relative paths; how many were copied. A link is
    copied as a link, and nothing outside the repository is read."""
    copied = 0
    for f in sorted(set(files)):
        src = root / f
        if ".." in Path(f).parts or not (src.is_symlink() or src.is_file()):
            continue  # deleted, or the old name of a rename
        dst = out / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst, follow_symlinks=False)
        copied += 1
    return copied


def changed_files(base: str) -> list[str]:
    proc = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=REPO_ROOT,  # noqa: S603, S607
                          capture_output=True, text=True, check=False)  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git diff failed")
    return [ln for ln in proc.stdout.splitlines() if ln.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", choices=sorted(PROFILES), required=True)
    ap.add_argument("--event", default="pull_request")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--files", nargs="*", help="the changed files, instead of git diff --name-only BASE...HEAD")
    ap.add_argument("--labels", default="", help="comma-separated PR labels")
    ap.add_argument("--github-output", type=Path, help="append mode=none|full for later steps")
    ap.add_argument("--stage", type=Path, help="gate: copy the changed files here when the mode is `changed`")
    args = ap.parse_args()
    files: list[str] = []
    try:
        files = (
            args.files if args.files is not None else (changed_files(args.base) if args.event == "pull_request" else [])
        )
        p = plan(files, args.event, args.profile, tuple(x for x in args.labels.split(",") if x))
    except RuntimeError as e:  # cannot tell what changed: everything
        p = {"mode": "full", "reason": f"cannot diff ({e})"}
    target = "."
    if p["mode"] == "changed":
        if args.stage and stage(files, args.stage):
            target = str(args.stage)
        else:  # nowhere to put them, or only deletions: the whole tree, as before
            p = {**p, "mode": "full"}
    print(json.dumps({**p, "target": target}, indent=1))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as fh:
            fh.write(f"mode={p['mode']}\n" + (f"target={target}\n" if args.profile == "gate" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
