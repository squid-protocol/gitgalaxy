#!/usr/bin/env python3
"""Roll up the det-mutation ledgers' open `harness-gap` survivors by cause: a harness backlog.

A `harness-gap` survivor (tests/tools/det_mutation.py) is a mutant the proof runs but does not compare, so a
scenario cannot kill it: the harness (or the oracle stub, or the cobolrt runtime) has to change. The ledgers keep
them one mutant at a time; many share one cause, and one harness change settles every survivor of that cause in
every program. This tool groups them so the work can be picked by payoff.

    python tests/tools/harness_gap_rollup.py                       # CardDemo, markdown table, most survivors first
    python tests/tools/harness_gap_rollup.py --checklist           # `- [ ]` lines for the standing issue body
    python tests/tools/harness_gap_rollup.py --json                # machine-readable
    python tests/tools/harness_gap_rollup.py --prefix cbsa-        # another estate's cases
    python tests/tools/harness_gap_rollup.py --unclassified        # list the reasons no cause matches

Causes are matched by regex on each survivor's `reason` text, first match wins (CAUSES). A reason no cause matches
is listed as `unclassified`: add a cause for it rather than leaving it there. The causes describe where the gap is;
whether closing it means a harness change, an oracle-stub change or a runtime fix is in each cause's `fix`.

Read-only: it reads tests/equivalence/det_mutation_survivors/ and writes nothing. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SURVIVORS = REPO_ROOT / "tests" / "equivalence" / "det_mutation_survivors"
DEFAULT_PREFIX = "carddemo-"
UNCLASSIFIED = "unclassified"


@dataclass(frozen=True)
class Cause:
    key: str
    title: str
    fix: str
    patterns: tuple[str, ...]

    def matches(self, reason: str) -> bool:
        return any(re.search(p, reason, re.IGNORECASE | re.DOTALL) for p in self.patterns)


# First match wins: put the narrower causes first.
CAUSES: tuple[Cause, ...] = (
    Cause(
        "abend-ended-commarea",
        "A LINKed program's COMMAREA after an abend that ends the task: the port copies it back only on RETURN",
        "translator: copy the COMMAREA back when the program abends too, then compare it (#11664)",
        (r"copies the COMMAREA back only on RETURN",),
    ),
    Cause(
        "terminal-caller-object",
        "Only the padding of the Java caller's COMMAREA object moves: the COBOL value is the same",
        "none in the harness (it compares that object, #9630): no COBOL behaviour differs; an owner ruling, or keep open",
        (r"only the Java object's padding moves",),
    ),
    Cause(
        "db2-timestamp-blank",
        "Only Db2 for z/OS could read a blank inside a timestamp string differently (Db2 LUW reads the same instant)",
        "judge on Db2 for z/OS; or record and compare bound host-variable text on both legs (stricter than Db2's result)",
        (r"blank inside the timestamp string",),
    ),
    Cause(
        "file-open-state",
        "Runtime does not track a file's open/closed state",
        "runtime: CobolFiles answers status 47 (or 42/48) on a READ/WRITE of a closed file, as z/OS and GnuCOBOL do",
        (r"does not track open/closed", r"status 47"),
    ),
    Cause(
        "faulted-syncpoint-oracle-differs",
        "Faulted SYNCPOINT with no RESP: the oracle stub continues where the port abends",
        "oracle stub: abend an unhandled faulted SYNCPOINT (no RESP) as CICS does, so the input stops being port-differs",
        (r"faulted SYNCPOINT", r"faulted-SYNCPOINT", r"SYNCPOINT is faulted", r"only a faulted SYNCPOINT"),
    ),
    Cause(
        "mq-stub-options",
        "MQ get options the oracle stub does not model (CONVERT, FAIL-IF-QUIESCING, SYNCPOINT rollback)",
        "oracle stub: model GMO_CONVERT to another CCSID, a quiescing queue manager, and GMO_SYNCPOINT rollback",
        (r"MQGMO", r"GMO_CONVERT", r"GMO_SYNC", r"quiescing"),
    ),
    Cause(
        "call-case-no-fault-plan",
        "CALL case carries no fault plan, so DD names used only as fault-plan keys are never compared",
        "harness: let a CALL case carry a fault plan (as batch and CICS cases do)",
        (r"fault-plan key", r"CALL case carries calls and no fault plan"),
    ),
    Cause(
        "dto-call-entry",
        "CALL made with a typed DTO and no caller area is never run, and DTO fields written back are not compared",
        "harness: add a CALL entry that passes the DTO with no area and compare the DTO's fields after the call",
        (
            r"\bin_\w+ \(DTO getter",
            r"\bfill_\w+ \(DTO setter",
            r"DTO argument",
            r"DTO path",
            r"callAreas is reset",
            r"without a caller area",
            r"no caller area",
            # 2026-12-21 (#11415 sibling, cics-crucible): same mechanism, a different ledger's reason wording --
            # a REST/LINK entry's DTO is never exercised because the harness only drives scenarios with raw
            # COMMAREA bytes, so neither the DTO-only guard nor its return value is ever compared.
            r"DTO entry only",
            r"DTO return value only",
            r"Returned DTO only",
            r"DTO-only path",
            r"the harness never passes a DTO",
            r"no harness input calls",
            r"harness enters runTask with COMMAREA bytes only",
            r"never the returned DTO",
            r"DTO is never compared",
            r"not by harness bytes",
        ),
    ),
    Cause(
        "dto-mapping-not-asserted",
        "A DTO mapping method's (in_X()/fill_X()) result is computed but the harness never asserts or compares it",
        "harness: compare the DTO fields the mapping method writes, the same way #9172/#11017 added a request-object compare",
        (
            r"does not assert or compare typed DTO mapping results",
            # 2026-12-24 (#11664): compared by via:dto calls, but no call yet shows this particular change
            r"via:dto calls run this (?:DTO-to-record|record-to-DTO) copy",
        ),
    ),
    Cause(
        "web-close-fault-unplannable",
        "A failed WEB CLOSE cannot be stated as a fault, so nothing downstream of it is ever observed on that path",
        "harness/oracle stub: make a failed WEB CLOSE plannable as a fault (as other CICS commands' faults already are)",
        (r"WEB CLOSE cannot be stated",),
    ),
    Cause(
        "java-commarea-object",
        "A typed COMMAREA object a Java caller can read (XCTL target, or the input DTO written back) is not compared",
        "harness: compare the object's fields with the COMMAREA bytes (the XCTL target's is always compared; for the "
        "written-back input DTO add a `plain_entry` scenario, #9630)",
        (r"COMMAREA object", r"(?-i:WS-THIS-PROGCOMMAREA) part", r"program's own commarea part"),
    ),
    Cause(
        "typed-commarea-entry",
        "No scenario passes the program a typed DFHCOMMAREA, so the typed entry's copy-in and write-back are not compared",
        "harness/case: describe `commarea` in the case and add a `dto_entry` + `plain_entry` scenario with a filled "
        "record (#9630, #12011)",
        (r"typed COMMAREA entry", r"typed DFHCOMMAREA"),
    ),
    Cause(
        "bms-ps-attribute",
        "A SEND MAP's programmed-symbol byte (<f>P) is not compared",
        "harness: record <f>P on both sides of the SEND MAP compare",
        (r"compares attribute, colour and highlight only",),
    ),
    Cause(
        "raw-commarea-entry",
        "Raw byte[] COMMAREA entry is not exercised: scenarios enter with the typed DTO",
        "harness: a scenario kind that enters with a raw COMMAREA (including one longer than the record)",
        (r"raw byte\[\] COMMAREA",),
    ),
    Cause(
        "link-caller-commarea",
        "COMMAREA written back to a LINKing caller is not compared",
        "harness: compare the caller's COMMAREA bytes after a LINK (as #9172 does for the LINK request)",
        (r"write-back .*caller COMMAREA", r"compares no caller COMMAREA"),
    ),
    Cause(
        "standalone-entry",
        "Standalone runProgram() entry is never run: batch cases enter only through runBatch",
        "harness: a batch case variant that runs the program on its own (no JCL step), or rule the entry out of scope",
        (r"runProgram\(\)",),
    ),
    Cause(
        "batch-return-framing",
        "runBatch return value or error framing is not asserted",
        "harness: compare the batch entry's return value / error framing; re-read these reasons first, they are vague",
        (r"entry point dispatch in runBatch", r"auxiliary return value or error framing"),
    ),
    Cause(
        "global-state-after-return",
        "JVM-wide or thread-local state left after the program returns is not observed",
        "harness: run a second program (or task) after the first and compare what it sees",
        (r"JVM-wide setting", r"thread-local", r"after task termination"),
    ),
    Cause(
        "site-routine-noop",
        "Site routine modelled as a no-op on both sides, so its inputs are never seen",
        "oracle + runtime: record the site routine's arguments (e.g. MVSWAIT's wait value) as a compared output",
        (r"site routine",),
    ),
    Cause(
        "no-aid-non-linked",
        "Null AID is allowed only on a LINKed case",
        "harness: allow no_aid on a non-LINKed case (equivalence_cics.py)",
        (r"no_aid",),
    ),
    Cause(
        "refmod-past-field",
        "Reference modification past the field: IBM undefined, GnuCOBOL refuses (needs a ruling, not a harness change)",
        "owner: rule the mutant undefined-by-ibm (RULED_UNDEFINED), or keep it open",
        (r"reference modification past the field",),
    ),
)


def _ledgers(directory: Path, prefix: str) -> list[Path]:
    return sorted(p for p in directory.glob(f"{prefix}*.json") if p.is_file())


def classify(reason: str, causes: tuple[Cause, ...] = CAUSES) -> str:
    for cause in causes:
        if cause.matches(reason):
            return cause.key
    return UNCLASSIFIED


def collect(directory: Path | None = None, prefix: str = DEFAULT_PREFIX) -> list[dict[str, Any]]:
    """One row per `harness-gap` survivor: case, id, line, reason and its cause."""
    rows: list[dict[str, Any]] = []
    for path in _ledgers(directory or SURVIVORS, prefix):
        ledger = json.loads(path.read_text(encoding="utf-8"))
        case = ledger.get("case", path.stem)
        for s in ledger.get("survivors", []):
            if s.get("verdict") != "harness-gap":
                continue
            reason = s.get("reason", "")
            rows.append(
                {
                    "case": case,
                    "id": s.get("id"),
                    "line": s.get("line"),
                    "reason": reason,
                    "cause": classify(reason),
                }
            )
    return rows


def rollup(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per cause: survivor count and per-case counts, most survivors first; unclassified last."""
    by_key = {c.key: c for c in CAUSES}
    groups: dict[str, Counter[str]] = {}
    for r in rows:
        groups.setdefault(r["cause"], Counter())[r["case"]] += 1
    out = []
    for key, cases in groups.items():
        cause = by_key.get(key)
        out.append(
            {
                "cause": key,
                "title": cause.title if cause else "No cause matches the reason text: add one to CAUSES",
                "fix": cause.fix if cause else "",
                "survivors": sum(cases.values()),
                "cases": dict(sorted(cases.items(), key=lambda kv: (-kv[1], kv[0]))),
            }
        )
    out.sort(key=lambda g: (g["cause"] == UNCLASSIFIED, -g["survivors"], g["cause"]))
    return out


def _cases_text(cases: dict[str, int], prefix: str) -> str:
    return ", ".join(f"{c.removeprefix(prefix)} {n}" for c, n in cases.items())


def render_table(groups: list[dict[str, Any]], prefix: str) -> str:
    total = sum(g["survivors"] for g in groups)
    ncases = len({c for g in groups for c in g["cases"]})
    lines = [
        f"{total} `harness-gap` survivors in {ncases} `{prefix}*` ledgers, {len(groups)} causes.",
        "",
        "| cause | survivors | cases | what closes it |",
        "|---|---:|---|---|",
    ]
    lines.extend(
        f"| `{g['cause']}`: {g['title']} | {g['survivors']} | {_cases_text(g['cases'], prefix)} | {g['fix']} |"
        for g in groups
    )
    return "\n".join(lines)


def render_checklist(groups: list[dict[str, Any]], prefix: str) -> str:
    return "\n".join(
        f"- [ ] `{g['cause']}` ({g['survivors']}: {_cases_text(g['cases'], prefix)}): {g['title']}. Fix: {g['fix']}"
        for g in groups
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--prefix", default=DEFAULT_PREFIX, help="case-name prefix of the ledgers (default: carddemo-)")
    ap.add_argument("--dir", type=Path, default=None, help="survivors directory (default: the committed one)")
    fmt = ap.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="print the rollup as JSON")
    fmt.add_argument("--checklist", action="store_true", help="print one `- [ ]` line per cause")
    fmt.add_argument("--unclassified", action="store_true", help="list survivors whose reason matches no cause")
    args = ap.parse_args(argv)

    rows = collect(args.dir, args.prefix)
    if args.unclassified:
        for r in rows:
            if r["cause"] == UNCLASSIFIED:
                print(f"{r['case']} {r['id']} line {r['line']}: {r['reason']}")
        return 0
    groups = rollup(rows)
    if args.json:
        print(json.dumps({"prefix": args.prefix, "causes": groups}, indent=1))
    elif args.checklist:
        print(render_checklist(groups, args.prefix))
    else:
        print(render_table(groups, args.prefix))
    return 0


if __name__ == "__main__":
    sys.exit(main())
