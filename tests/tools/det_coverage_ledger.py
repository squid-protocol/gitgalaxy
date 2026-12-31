#!/usr/bin/env python3
"""#4270: the det sweep's coverage, committed -- so main can see it.

    python tests/tools/det_coverage_ledger.py update SWEEP [SWEEP ...]   # write tests/equivalence/det_sweep_coverage/<CASE>.json
    python tests/tools/det_coverage_ledger.py check  SWEEP [SWEEP ...]   # the ratchet CI's det-sweep applies
    python tests/tools/det_coverage_ledger.py migrate                    # #4731: add component fingerprints to current entries
    python tests/tools/det_coverage_ledger.py split --all | --base REV   # #4789: the retired single file -> per-case files

SWEEP is a `proof_sweep.py --det-only` work directory (or its sweep.json): per case the proof's coverage line,
"proven on N scenarios, covering P/L paragraphs and B/T branches" -- or "N runs" for a batch case and "N calls" for a
CALL case (#5008: their harnesses count their own proof units; the ledger's `scenarios` is that count). The ledger keeps those numbers for each PROVEN
case, keyed to the fingerprints of the inputs the COBOL-side coverage depends on (tests/tools/evidence.py's: the case
directory, the corpus pin, the harness, the oracle -- not the Java generator, which cannot change what the COBOL runs):

  {"format": "det-sweep-coverage/1", "about": ..., "cases": {CASE: {"scenarios": N,
     "paragraphs": {"covered": P, "live": L}, "branches": {"covered": B, "total": T},
     "inputs": {"case": SHA, "corpus": SHA, "harness": SHA, "oracle": SHA,
                "components": {"harness": {COMPONENT: SHA}, "oracle": {COMPONENT: SHA}}}}}}

#4731: `components` holds the fingerprints of the harness / oracle components the case uses (tests/tools/evidence.py
COMPONENTS: the CICS stub and equivalence_cics.py, the Db2 layer, batch file I/O, ...). An entry that has them is stale on
harness / oracle only when a component it uses changed; one written before them (no `components`) keeps the whole-input
comparison until `update` rewrites it, or `migrate` adds them while the entry is current on the whole input.

#6072: an entry also holds `uncovered` -- {"paragraphs": ["NAME:line", ...], "branches": ["line:outcome", ...]}, the live
paragraphs and branch outcomes the proof did not reach, present only when there are some (tests/tools/ladder_gaps.py
reads it). Entries written before it have none until the next `update`; `check` only warns on a difference.

Every number in it is read off a sweep's coverage line, none is computed or written by hand. A reader
(proof_blockers.py) trusts an entry as CURRENT only while `fresh_coverage()`; a missing entry is "unknown". #4730: a
stale entry stays readable through `last_coverage()` (the evidence report shows it as the last measurement, marked
stale) unless a BLOCKING input (case, corpus) changed, which makes it unknown as before. `update` also records
`measured_at`, the commit the numbers were measured at. #4758: an entry exists only while the last sweep that ran its
case proved it (`update` drops the entry of a case a sweep ran and did not prove), so it is also the case's det verdict:
the evidence report reads a Db2 case's verdict from it (CI's per-PR det-sweep skips Db2; the scheduled evidence
refresh's db2 job sweeps them), current or stale like its coverage.

The check (run by `proof_sweep.py --aggregate` in CI's det-sweep, after the verdict ratchet): for every proven case
in the sweep, the ledger must hold its numbers. It FAILS on a missing entry, on numbers the sweep disagrees with, and on
a stale case / corpus fingerprint (the change that moved them re-proves the case: refresh); a stale harness / oracle
fingerprint only warns (a scheduled refresh), as evidence records do. It also fails on an entry for a case that does
not exist. A case the sweep proved with no coverage line cannot be checked and is reported; one whose coverage line this
module cannot read FAILS (#5008: a wording it did not know kept every batch and CALL case out of the ledger, warned only).

#8033: RECEIPTS. A harness / oracle change stales every entry at once while no number moves (#7919: 270 of its 363 files
were fingerprint-only), and committing the new fingerprints made the Evidence Refresh bot PR large and conflict with
whatever merged meanwhile. `update --receipts` (the refresh) therefore leaves an entry on main as it is when the sweep
reproduced its claim (every field but `inputs` / `measured_at`) and only its harness / oracle fingerprints moved, and
writes a RECEIPT instead -- {CASE: {"claim": digest of the claim, "inputs": the fingerprints now, "measured_at": sha}}
in tests/equivalence/det_sweep_receipts.json, a file git ignores on main and the refresh publishes to the `generated`
branch (tests/tools/generated_branch.py). `load()` applies a receipt that matches its entry's claim and BLOCKING
fingerprints, so a reader that fetched the file sees the entry as re-checked; one that did not sees main's entry, stale
on harness / oracle only, as before (a warning, never a failure). A claim change, a case / corpus change, an unproven
case: the entry is rewritten on main as before, by PR, and its receipt is dropped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import infeasible_outcomes as io  # noqa: E402

CASES = REPO / "tests" / "equivalence"
LEDGER_DIR = CASES / "det_sweep_coverage"  # #4789: one <CASE>.json per case
LEGACY = CASES / "det_sweep_coverage.json"  # the retired single file (det-sweep-coverage/1)
FORMAT = "det-sweep-coverage/2"
INPUTS = ("case", "corpus", "harness", "oracle")
COMPONENT_INPUTS = ("harness", "oracle")  # #4731: also fingerprinted per component (evidence.py COMPONENTS)
BLOCKING = ("case", "corpus")  # stale here: the change re-proves the case, so the ledger is refreshed in the same PR
RECEIPTS = CASES / "det_sweep_receipts.json"  # #8033: published to the `generated` branch; git-ignored on main
RECEIPTS_FORMAT = "det-sweep-receipts/1"
_NOT_CLAIM = ("inputs", "measured_at", "format")  # what a receipt may restate; everything else is the entry's claim
# #5008: the unit is the harness's (cobol_coverage.claim's `what`): scenario (CICS), run (batch), call (CALL).
_LINE = re.compile(r"proven on (\d+) (?:scenario|run|call)s?, covering (\d+)/(\d+) paragraphs and (\d+)/(\d+) branches")


def parse_line(line: str) -> dict[str, Any] | None:
    """A sweep row's coverage line -> the ledger's numbers (None for a case not proven or with no line)."""
    m = _LINE.search(line or "")
    if not m:
        return None
    n, pc, pl, bc, bt = (int(x) for x in m.groups())
    return {"scenarios": n, "paragraphs": {"covered": pc, "live": pl}, "branches": {"covered": bc, "total": bt}}


def linked_counts(coverage: Any) -> dict[str, Any]:
    """#5084: a coverage.json's `linked` section (cobol_coverage.linked_coverage) -> {PROGRAM: {paragraphs, branches}}
    counts of the programs the case's main program LINKs / CALLs; a program whose measurement failed is left out
    (unknown, never a clean zero)."""
    out = {}
    for name, s in sorted(((coverage or {}).get("linked") or {}).items()):
        try:
            p, b = s["paragraphs"], s["branches"]
            out[name] = {"paragraphs": {"covered": p["covered"], "live": p["live"]},
                         "branches": {"covered": b["covered"], "total": b["total"]}}  # fmt: skip
        except (KeyError, TypeError):
            continue
    return out


def uncovered_lists(row: dict[str, Any]) -> dict[str, list[str]]:
    """#6072: a sweep row's uncovered live paragraphs ("NAME:line") and branch outcomes ("line:outcome") -- what a
    ladder slice must close, so planners (ladder_gaps.py) see it without a sweep. A key is there only when non-empty."""
    out = {"paragraphs": list(row.get("uncovered_paragraphs") or []), "branches": list(row.get("uncovered") or [])}
    return {k: v for k, v in out.items() if v}


def fingerprints(case: str) -> dict[str, Any]:
    """The case's input fingerprints in the tree now (tests/tools/evidence.py's scheme), plus (#4731) under `components`
    the per-component fingerprints of the harness / oracle components the case uses."""
    import evidence as ev  # noqa: PLC0415 -- git-backed; only when a ledger is written / checked

    now = ev.compute_inputs(ev.equivalence_target(case))
    return {**{name: now[name]["sha256"] for name in INPUTS},
            "components": {name: now[name]["components"] for name in COMPONENT_INPUTS}}  # fmt: skip


def path_of(case: str, directory: Path | None = None) -> Path:
    """#4789: the file of a case's entry."""
    return (directory or LEDGER_DIR) / f"{case}.json"


def load(directory: Path | None = None, receipts: bool = True) -> dict[str, dict[str, Any]]:
    """{CASE: entry} from the per-case files (#4789); {} when there are none. #8033: for the committed ledger (no
    `directory`), with the receipts in RECEIPTS applied (`receipts=False`: the files exactly as committed, what `update`
    builds on)."""
    out = {}
    for f in sorted((directory or LEDGER_DIR).glob("*.json")) if (directory or LEDGER_DIR).is_dir() else ():
        entry = json.loads(f.read_text(encoding="utf-8"))
        entry.pop("format", None)
        out[f.stem] = entry
    return apply_receipts(out, load_receipts()) if receipts and directory is None else out


def claim(entry: dict[str, Any]) -> dict[str, Any]:
    """#8033: what an entry claims (the numbers, uncovered and linked lists): every field a receipt may not restate."""
    return {k: v for k, v in entry.items() if k not in _NOT_CLAIM}


def claim_digest(entry: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(claim(entry), sort_keys=True).encode("utf-8")).hexdigest()


def load_receipts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    """#8033: {CASE: receipt} from the receipts file (fetched from the `generated` branch); {} when there is none or it
    cannot be read (a reader then sees the committed entries, as before receipts)."""
    try:
        data = json.loads((path or RECEIPTS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cases = data.get("cases") if isinstance(data, dict) and data.get("format") == RECEIPTS_FORMAT else None
    return {c: r for c, r in cases.items() if isinstance(r, dict)} if isinstance(cases, dict) else {}


def write_receipts(receipts: dict[str, dict[str, Any]], path: Path | None = None) -> None:
    """Deterministic, so an unchanged set is an unchanged file (and `generated_branch.py publish` commits nothing)."""
    about = ("#8033: det-sweep coverage ledger receipts -- for each case, the input fingerprints its committed entry "
             "(tests/equivalence/det_sweep_coverage/) was last re-checked against with the same claim. Written by "
             "`det_coverage_ledger.py update --receipts` in Evidence Refresh; published to the `generated` branch.")  # fmt: skip
    text = json.dumps({"format": RECEIPTS_FORMAT, "about": about, "cases": dict(sorted(receipts.items()))}, indent=1)
    (path or RECEIPTS).write_text(text + "\n", encoding="utf-8")


def apply_receipts(ledger: dict[str, dict[str, Any]], receipts: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """`ledger` with each matching receipt's fingerprints (and `measured_at`) in place of the entry's. A receipt matches
    when it was taken for the entry's claim and its BLOCKING fingerprints are the entry's: a later PR that changed the
    case (or its numbers) rewrote the entry, so an older receipt no longer describes it and is ignored."""
    out = {}
    for case, entry in ledger.items():
        r = receipts.get(case)
        held = entry.get("inputs") or {}
        inputs = (r or {}).get("inputs")
        if (r and isinstance(inputs, dict) and r.get("claim") == claim_digest(entry)
                and all(inputs.get(n) == held.get(n) for n in BLOCKING)):  # fmt: skip
            entry = {**entry, "inputs": inputs, **({"measured_at": r["measured_at"]} if r.get("measured_at") else {})}
        out[case] = entry
    return out


def render(entry: dict[str, Any]) -> str:
    """A case file's text: deterministic, so an unchanged entry is an unchanged file."""
    return json.dumps({"format": FORMAT, **entry}, indent=1) + "\n"


def stale(entry: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """The inputs whose fingerprint differs from the tree's. #4731: a harness / oracle fingerprint that differs is stale
    only when a component the case uses changed (an entry written before components kept none: the whole input decides)."""
    held = entry.get("inputs") or {}
    out = []
    for n in INPUTS:
        if held.get(n) == now.get(n):
            continue
        before, after = (held.get("components") or {}).get(n), (now.get("components") or {}).get(n)
        if isinstance(before, dict) and isinstance(after, dict) and all(before.get(c) == v for c, v in after.items()):
            continue
        out.append(n)
    return out


def fresh_coverage(case: str, ledger: dict[str, dict[str, Any]]) -> tuple[int, int, int, int] | None:
    """(paragraphs covered, live, branches covered, total) of a case whose entry is fresh in the tree, else None."""
    last = last_coverage(case, ledger)
    return last["coverage"] if last and not last["stale_inputs"] else None


def measured_at(entry: dict[str, Any]) -> str | None:
    """The commit an entry was measured at: the `measured_at` recorded by `update` (None for an older entry)."""
    sha = entry.get("measured_at")
    return sha if isinstance(sha, str) and sha else None


def last_coverage(case: str, ledger: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """#4730: the case's LAST MEASURED coverage and whether it is still current, or None (no entry / no case).

    {"coverage": (P covered, live, B covered, total), "stale_inputs": [...], "blocking": bool, "measured_at": sha|None}.
    stale_inputs lists the changed fingerprints; `blocking` is True when a BLOCKING one (case, corpus) changed: that
    is a real change to the program, the numbers no longer describe it, and a reader must treat it as unknown. A
    stale harness / oracle only means "not re-checked since": the numbers are still the last measurement."""
    entry = ledger.get(case)
    if not entry or not (CASES / case / "case.json").is_file():
        return None
    try:
        bad = stale(entry, fingerprints(case))
    except (RuntimeError, KeyError, OSError):
        return None
    p, b = entry["paragraphs"], entry["branches"]
    return {"coverage": (p["covered"], p["live"], b["covered"], b["total"]), "stale_inputs": bad,
            "blocking": any(n in BLOCKING for n in bad), "measured_at": measured_at(entry),
            **({"linked": entry["linked"]} if entry.get("linked") else {}),
            **({"runtime_rules": entry["runtime_rules"]} if entry.get("runtime_rules") else {})}  # fmt: skip


def sweep_rows(dirs: list[Path]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in dirs:
        f = d / "sweep.json" if d.is_dir() else d
        out.update(json.loads(f.read_text(encoding="utf-8")).get("det", {}))
    return out


def build(det: dict[str, dict[str, Any]], old: dict[str, dict[str, Any]],
          receipts: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:  # fmt: skip
    """`old` with the entries of the sweep's proven cases rewritten, the entry of a case the sweep ran and did NOT prove
    dropped (#4758: an entry means its last sweep proved it, so the evidence report reads a Db2 case's verdict from it),
    the cases the sweep did not run kept (a push refresh skips Db2), and an entry for a case no longer in the tree
    dropped.

    #8033 `receipts` (a dict, updated in place; None: no receipts, every moved fingerprint is rewritten as before): an
    entry whose claim the sweep reproduced and whose only moved fingerprints are harness / oracle is kept as committed and
    its new fingerprints go to `receipts[case]`; every other rewrite or drop also drops the case's receipt."""
    cases = {c: e for c, e in old.items() if (CASES / c / "case.json").is_file()}
    if receipts is not None:
        for gone in [c for c in receipts if c not in cases]:
            receipts.pop(gone)
    head = _head()
    for case, row in sorted(det.items()):
        if not row.get("proved"):
            cases.pop(case, None)
            if receipts is not None:
                receipts.pop(case, None)
            continue
        nums = parse_line(row.get("coverage", ""))
        if nums is not None:
            gaps = uncovered_lists(row)
            new = {**nums, **({"linked": row["linked"]} if row.get("linked") else {}),
                   **({"uncovered": gaps} if gaps else {}),
                   **({"runtime_rules": row["runtime_rules"]} if row.get("runtime_rules") else {}),
                   "inputs": fingerprints(case)}  # fmt: skip
            prev = cases.get(case)
            # Same numbers from the same inputs: the entry is kept as it is, `measured_at` included (still true: those
            # inputs gave those numbers at that commit). Otherwise every refresh restamps every entry, the bot's own merge
            # triggers the next refresh, and the ledger never settles (every open PR touching it goes dirty).
            if prev is not None and {k: v for k, v in prev.items() if k != "measured_at"} == new:
                if receipts is not None:
                    receipts.pop(case, None)  # the committed entry is itself current: a receipt would only repeat it
                continue
            if (receipts is not None and prev is not None and claim(prev) == claim(new)
                    and all((prev.get("inputs") or {}).get(n) == new["inputs"].get(n) for n in BLOCKING)):  # fmt: skip
                receipts[case] = {"claim": claim_digest(new), "inputs": new["inputs"],
                                  **({"measured_at": head} if head else {})}  # fmt: skip
                continue
            cases[case] = {**new, **({"measured_at": head} if head else {})}
            if receipts is not None:
                receipts.pop(case, None)
    return dict(sorted(cases.items()))


def check(det: dict[str, dict[str, Any]], ledger: dict[str, dict[str, Any]],
          recheck: bool = False) -> tuple[list[str], list[str]]:  # fmt: skip
    """(problems, warnings) of the sweep against the ledger. `recheck` (#5084): the sweep re-checked these cases' counts,
    so an entry still fingerprinted to an older harness / oracle is a problem too (re-record it), not a warning."""
    problems, warnings = [], []
    if LEGACY.exists():
        problems.append(legacy_problem())
    if _ignored(path_of("any-case")):
        problems.append(
            f"coverage ledger: {LEDGER_DIR.relative_to(REPO)}/*.json is git-ignored, so it cannot be committed"
        )
    fix = "python tests/tools/det_coverage_ledger.py update <the sweep's DIR(s)>"
    for case in sorted(ledger):
        if not (CASES / case / "case.json").is_file():
            problems.append(f"coverage ledger: {case}: no such case any more -- {fix}")
    # #12653: held against every committed entry, not only the swept ones, so a partial sweep cannot miss one
    problems += io.contradictions(ledger, io.load(CASES / io.LEDGER.name))
    for case, row in sorted(det.items()):
        if not row.get("proved"):
            continue
        line = row.get("coverage", "")
        nums = parse_line(line)
        if nums is None and line:
            problems.append(f"coverage ledger: {case}: proven, but its coverage line is not understood ({line!r}): "
                            f"det_coverage_ledger.parse_line must read it, or the case never gets an entry")  # fmt: skip
            continue
        if nums is None:
            warnings.append(f"coverage ledger: {case}: proven with no coverage line; cannot be checked")
            continue
        entry = ledger.get(case)
        if entry is None:
            problems.append(f"coverage ledger: {case}: no entry -- {fix}")
            continue
        got = {k: entry.get(k) for k in nums}
        if got != nums:
            problems.append(f"coverage ledger: {case}: the sweep covered {_show(nums)}, the ledger has {_show(got)} "
                            f"-- coverage moved: if intended, {fix}")  # fmt: skip
        if row.get("linked"):  # #5084: the LINKed / CALLed programs' counts
            if "linked" not in entry:
                warnings.append(f"coverage ledger: {case}: no LINKed-program counts yet; {fix}")
            elif entry["linked"] != row["linked"]:
                problems.append(f"coverage ledger: {case}: the LINKed programs' coverage moved ({row['linked']} vs the "
                                f"ledger's {entry['linked']}) -- if intended, {fix}")  # fmt: skip
        if row.get("uncovered") is not None and uncovered_lists(row) != (entry.get("uncovered") or {}):
            warnings.append(f"coverage ledger: {case}: its uncovered lists differ from the sweep's; {fix}")
        now = fingerprints(case)
        bad = stale(entry, now)
        if [n for n in bad if n in BLOCKING] or (bad and recheck):
            problems.append(f"coverage ledger: {case}: stale ({', '.join(bad)} changed) -- {fix}")
        elif bad:
            warnings.append(f"coverage ledger: {case}: stale ({', '.join(bad)} changed); refresh when convenient")
    return problems, warnings


def _head() -> str | None:
    """HEAD's sha: the commit a refreshed entry is measured at (#4730; the report's "stale since", never a date)."""
    import subprocess  # noqa: PLC0415

    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],  # noqa: S603, S607
                       capture_output=True, text=True, check=False)  # fmt: skip
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def _ignored(path: Path) -> bool:
    """git would ignore the file (a `*.json` ignore rule once kept the ledger out of PR #4606)."""
    import subprocess  # noqa: PLC0415

    return subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", "--no-index", str(path)],  # noqa: S603, S607
                          capture_output=True, check=False).returncode == 0  # fmt: skip


SPLIT_RECIPE = (
    "the single-file coverage ledger tests/equivalence/det_sweep_coverage.json is retired (#4789: one file per case under "
    "tests/equivalence/det_sweep_coverage/). Move your branch's entries over: while merging origin/main (the modify/delete "
    "conflict), run\n"
    '    python tests/tools/det_coverage_ledger.py split --base "$(git merge-base HEAD MERGE_HEAD)"\n'
    "    git add -A tests/equivalence/det_sweep_coverage.json tests/equivalence/det_sweep_coverage/\n"
    '(after the merge is committed: --base "$(git merge-base HEAD^1 HEAD^2)"), or delete the file and re-run '
    "`det_coverage_ledger.py update <your sweep DIR(s)>`."
)


def legacy_problem() -> str:
    return f"coverage ledger: {SPLIT_RECIPE}"


def _show(n: dict[str, Any]) -> str:
    try:
        return (f"{n['scenarios']} scenarios, {n['paragraphs']['covered']}/{n['paragraphs']['live']} paragraphs, "
                f"{n['branches']['covered']}/{n['branches']['total']} branches")  # fmt: skip
    except (KeyError, TypeError):
        return "?"


def write(cases: dict[str, dict[str, Any]], directory: Path | None = None) -> list[str]:
    """Make the per-case files exactly `cases` (#4789): write a file only when its text changes, delete the file of a case
    not in `cases`. Returns the cases whose file changed."""
    directory = directory or LEDGER_DIR
    directory.mkdir(parents=True, exist_ok=True)
    changed = []
    for case, entry in sorted(cases.items()):
        f, text = path_of(case, directory), render(entry)
        if not f.is_file() or f.read_text(encoding="utf-8") != text:
            f.write_text(text, encoding="utf-8")
            changed.append(case)
    for f in sorted(directory.glob("*.json")):
        if f.stem not in cases:
            f.unlink()
            changed.append(f.stem)
    return changed


def legacy_cases(text: str) -> dict[str, dict[str, Any]]:
    """The entries of a det-sweep-coverage/1 single file."""
    return dict(json.loads(text).get("cases", {}))


def _show_at(rev: str, path: Path) -> str | None:
    import subprocess  # noqa: PLC0415

    r = subprocess.run(["git", "-C", str(REPO), "show", f"{rev}:{path.relative_to(REPO).as_posix()}"],  # noqa: S603, S607
                       capture_output=True, text=True, check=False)  # fmt: skip
    return r.stdout if r.returncode == 0 else None


def split(base: str | None, legacy: Path | None = None, directory: Path | None = None) -> list[str]:
    """#4789: move the retired single file's entries into the per-case files, then delete it. Returns the cases changed.

    base None (`--all`): the per-case files become exactly the single file's entries (the one-shot migration; re-run it
    after merging a main that still changed the single file). base REV (`--base`): only the entries the single file
    changed since REV (added, rewritten or dropped) are applied to the per-case files; every other case keeps the file
    main has. That is the merge of a branch from before #4789: REV is the merge base, where the single file still
    existed, so the branch's own sweeps land and main's newer entries for other cases stay."""
    legacy = legacy or LEGACY
    if not legacy.is_file():
        raise SystemExit(f"split: no {legacy.relative_to(REPO)} -- nothing to move")
    mine = legacy_cases(legacy.read_text(encoding="utf-8"))
    if base is None:
        cases = mine
    else:
        text = _show_at(base, legacy)
        if text is None:
            raise SystemExit(f"split: {base} has no {legacy.relative_to(REPO)}: --base must be the merge base from BEFORE "
                             f"the merge (the commit your branch started from), where the single file still existed")  # fmt: skip
        then, cases = legacy_cases(text), load(directory)
        for case in sorted(set(mine) | set(then)):
            if mine.get(case) == then.get(case):
                continue
            if case in mine:
                cases[case] = mine[case]
            else:
                cases.pop(case, None)
    changed = write(cases, directory)
    legacy.unlink()
    return changed


def migrate(ledger: dict[str, dict[str, Any]], history: bool = True) -> dict[str, dict[str, Any]]:
    """#4731: `ledger` with the per-component fingerprints added to every entry that has none AND whose harness / oracle
    fingerprints equal the tree's (so those are the components it was measured against), or equal those of the commit it
    was `measured_at` (evidence_history.ledger_components). Nothing else changes; any other entry is left for the next
    sweep's `update`."""
    out = {}
    for case, entry in ledger.items():
        inputs = entry.get("inputs") or {}
        if "components" not in inputs and (CASES / case / "case.json").is_file():
            now = fingerprints(case)
            comps = now["components"] if all(inputs.get(n) == now[n] for n in INPUTS) else None
            if comps is None and history:  # the commit the entry was measured at, if its files reproduce the entry
                import evidence_history  # noqa: PLC0415

                comps = evidence_history.ledger_components(case, entry)
            if comps is not None:
                entry = {**entry, "inputs": {**inputs, "components": comps}}
        out[case] = entry
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("update", "check", "migrate", "split"))
    ap.add_argument("sweep", type=Path, nargs="*", help="proof_sweep.py work directories (or sweep.json files)")
    how = ap.add_mutually_exclusive_group()
    how.add_argument(
        "--all", action="store_true", help="split: every entry of the single file (the one-shot migration)"
    )
    how.add_argument("--base", metavar="REV", help="split: only the entries the single file changed since REV")
    ap.add_argument("--receipts", action="store_true",
                    help="update (#8033, Evidence Refresh): a harness / oracle-only move is written to "
                    "tests/equivalence/det_sweep_receipts.json (published to the generated branch), not to the committed entry")  # fmt: skip
    args = ap.parse_intermixed_args(argv)  # #8033: `update --receipts SWEEP...` (a flag between the positionals)
    where = LEDGER_DIR.relative_to(REPO)
    if args.mode == "split":  # #4789
        if not (args.all or args.base):
            ap.error("split needs --all (the whole single file) or --base REV (only what your branch changed)")
        changed = split(None if args.all else args.base)
        print(f"{where}/: {len(changed)} case file(s) written or removed; {LEGACY.relative_to(REPO)} deleted -- now "
              f"git add -A {LEGACY.relative_to(REPO)} {where}/")  # fmt: skip
        return 0
    if LEGACY.exists() and args.mode in ("update", "migrate"):
        print(legacy_problem(), file=sys.stderr)
        return 1
    import evidence as ev  # noqa: PLC0415

    # #11762: each mode below fingerprints every case before it writes, and writes no fingerprinted file
    if args.mode == "migrate":  # #4731: no sweep needed
        old = load(receipts=False)
        with ev.tree_snapshot():
            cases = migrate(old)
        write(cases)
        print(f"{where}/: {sum(1 for c in cases if cases[c] != old[c])} of {len(cases)} entries migrated")
        return 0
    if not args.sweep:
        ap.error("update / check need the sweep's work directories")
    det = sweep_rows(args.sweep)
    if args.mode == "update":
        receipts = load_receipts() if args.receipts else None
        with ev.tree_snapshot():
            cases = build(det, load(receipts=False), receipts)
        changed = write(cases)
        print(f"{where}/: {len(cases)} cases, {len(changed)} file(s) written or removed")
        if receipts is not None:
            write_receipts(receipts)
            print(f"{RECEIPTS.name}: {len(receipts)} receipt(s) (#8033: publish it to the generated branch)")
        return 0
    if args.receipts:
        ap.error("--receipts is for update")
    with ev.tree_snapshot():
        problems, warnings = check(det, load())
    for w in warnings:
        print(f"warning: {w}")
    for p in problems:
        print(p)
    print("coverage ledger: as expected" if not problems else f"coverage ledger: {len(problems)} unexpected")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
