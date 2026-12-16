#!/usr/bin/env python3
"""Reach count of JCL constructs in the burned estates (#4891, checklist c:446c2fa3).

Counts, per JCL member, which constructs appear: PROC calls, IF/THEN/ELSE, COND=, GDG
generations, the DD forms, PARM=, RESTART=/RD=, CHKPT=. It reads only the burned estates
(`estate4_draw.BURNED_NAMES`) and prints counts, never census or candidate repos.

    python tests/tools/jcl_reach.py            # markdown table on stdout
    python tests/tools/jcl_reach.py --json     # same data as JSON

A "job" is a member holding a JOB statement; every other `.jcl` / `.prc` / `.proc` member that
holds an EXEC or PROC statement is a "proc/step member". A construct counts a member once, however
many statements carry it. The reader is text-level (columns 1-71, `//*` comments dropped,
continuations joined, quoted strings blanked), so it counts what the source says, not what a
symbol expands to.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from gitgalaxy.core.source_text import read_source

ESTATES = [
    "aws-mainframe-modernization-carddemo",
    "cics-banking-sample-application-cbsa",
    "cics-genapp",
    "zecs",
    "dbb-mortgage-application",
    "cics-async-api-credit-card-application-example",
    "example-health-apis",
]
EXTS = {".jcl", ".prc", ".proc"}

_STR = re.compile(r"'[^']*'")
_STMT = re.compile(r"^//([A-Z0-9@#$]*)\s+([A-Z]+)(?:\s+(.*))?$", re.S)
_GDG = re.compile(r"DSN(?:AME)?=[^,\s]*\((?:[+-]\d+|0)\)")

CONSTRUCTS = [
    ("proc_call", "PROC call (EXEC name / PROC=)"),
    ("proc_def", "PROC / PEND definition"),
    ("include", "INCLUDE / JCLLIB"),
    ("if_then", "IF / THEN / ELSE"),
    ("cond", "COND= (EXEC or JOB)"),
    ("gdg", "GDG generation DSN"),
    ("dd_dummy", "DD DUMMY / NULLFILE"),
    ("dd_sysout", "DD SYSOUT"),
    ("dd_instream", "DD * / DATA (in-stream)"),
    ("dd_temp", "temporary dataset (&&name)"),
    ("dd_concat", "DD concatenation (unnamed DD)"),
    ("dd_disp", "DD DISP="),
    ("dd_other", "DDNAME= / SUBSYS= / PATH="),
    ("parm", "PARM="),
    ("restart", "RESTART= / RD="),
    ("chkpt", "CHKPT= / SYSCKEOV / CHKPT call"),
    ("symbolic", "SET / symbolic (&NAME)"),
]


def statements(text: str) -> list[str]:
    """Logical JCL statements: comments dropped, continuations joined, columns 73-80 cut."""
    out: list[str] = []
    cur: str | None = None
    for raw in text.splitlines():
        line = raw[:71].rstrip()
        if line.startswith("//*") or (line.startswith("/*") and cur is None):
            continue
        if cur is not None and line.startswith("//") and not line.startswith("//*"):
            cur += " " + line[2:].strip()
            if not cur.rstrip().endswith(","):
                out.append(cur)
                cur = None
            continue
        if line.startswith("//"):
            if line.rstrip().endswith(",") or _needs_more(line):
                cur = line
            else:
                out.append(line)
        else:
            cur = None
    if cur:
        out.append(cur)
    return out


def _needs_more(line: str) -> bool:
    return line.rstrip().endswith(",")


def member_constructs(text: str) -> tuple[bool, set[str]]:
    found: set[str] = set()
    is_job = False
    prev_dd = False
    for st in statements(text):
        s = _STR.sub("''", st)
        m = _STMT.match(s)
        if not m:
            continue
        name, verb, rest = m.group(1), m.group(2), m.group(3) or ""
        body = " ".join(rest.split())
        if verb == "JOB":
            is_job = True
        if verb == "EXEC":
            if re.match(r"(?:PROC=)?[A-Z0-9@#$]+(?:[, ]|$)", body) and not body.startswith("PGM="):
                found.add("proc_call")
            if "PGM=" not in body.split(",")[0] and body.startswith("PROC="):
                found.add("proc_call")
        if verb in ("PROC", "PEND"):
            found.add("proc_def")
        if verb in ("INCLUDE", "JCLLIB"):
            found.add("include")
        if verb in ("IF", "ELSE", "ENDIF") or (name == "" and verb == "IF"):
            found.add("if_then")
        if verb in ("EXEC", "JOB") and re.search(r"\bCOND=", body):
            found.add("cond")
        if verb == "SET" or ("&" in body and re.search(r"&[A-Z@#$][A-Z0-9@#$]*", body) and "&&" not in body):
            found.add("symbolic")
        if verb == "EXEC" and re.search(r"\bPARM=", body):
            found.add("parm")
        if verb == "JOB" and re.search(r"\bRESTART=", body):
            found.add("restart")
        if verb in ("JOB", "EXEC") and re.search(r"\bRD=", body):
            found.add("restart")
        if re.search(r"\bCHKPT=|\bSYSCKEOV\b", s) or name == "SYSCKEOV":
            found.add("chkpt")
        if verb == "DD":
            if name == "" and prev_dd:
                found.add("dd_concat")
            if re.match(r"DUMMY\b", body) or re.search(r"\bDSN=NULLFILE\b|\bDSNAME=NULLFILE\b", body):
                found.add("dd_dummy")
            if "SYSOUT=" in body:
                found.add("dd_sysout")
            if re.match(r"(\*|DATA)\b", body):
                found.add("dd_instream")
            if re.search(r"DSN(?:AME)?=&&", body):
                found.add("dd_temp")
            if re.search(r"\bDISP=", body):
                found.add("dd_disp")
            if re.search(r"\b(DDNAME|SUBSYS|PATH)=", body):
                found.add("dd_other")
            if _GDG.search(body):
                found.add("gdg")
            prev_dd = True
        else:
            prev_dd = False
    return is_job, found


def scan(corpora: Path) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for estate in ESTATES:
        root = corpora / estate
        row = {
            "jobs": 0,
            "other": 0,
            "job": dict.fromkeys(dict(CONSTRUCTS), 0),
            "other_c": dict.fromkeys(dict(CONSTRUCTS), 0),
        }
        if root.is_dir():
            for dp, _dn, fns in os.walk(root):
                if "/.git" in dp:
                    continue
                for fn in sorted(fns):
                    if Path(fn).suffix.lower() not in EXTS:
                        continue
                    text = read_source(Path(dp) / fn).text
                    is_job, found = member_constructs(text)
                    kind = "job" if is_job else "other"
                    if not is_job and not statements(text):
                        continue
                    row["jobs" if is_job else "other"] += 1
                    for c in found:
                        row[kind if is_job else "other_c"][c] += 1
        result[estate] = row
    return result


def render(result: dict[str, dict]) -> str:
    names = list(result)
    short = [
        n.replace("aws-mainframe-modernization-", "").replace("cics-banking-sample-application-", "") for n in names
    ]
    lines = []
    for kind, key, title in (
        ("jobs", "job", "Jobs (members holding a JOB statement)"),
        ("other", "other_c", "Proc / step members (no JOB statement)"),
    ):
        lines.append(f"**{title}**")
        lines.append("")
        lines.append("| Construct | " + " | ".join(short) + " | Total |")
        lines.append("| :--- |" + " ---: |" * (len(names) + 1))
        tot = sum(result[n][kind] for n in names)
        lines.append("| members | " + " | ".join(str(result[n][kind]) for n in names) + f" | {tot} |")
        for ck, label in CONSTRUCTS:
            vals = [result[n][key][ck] for n in names]
            lines.append(f"| {label} | " + " | ".join(str(v) for v in vals) + f" | {sum(vals)} |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--corpora", default=os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or str(REPO_ROOT / ".mainframe_corpora")
    )
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = scan(Path(args.corpora))
    print(json.dumps(result, indent=1) if args.json else render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
