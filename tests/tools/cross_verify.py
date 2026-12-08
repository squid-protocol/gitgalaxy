"""
Blind cross-verification of a COBOL answer key by a second reviewer model.

An answer key (tests/cobol_mainframe/answer_key/) starts `llm_verified`: the model
that drafted it checked it against the source. That model also wrote the draft
reader, so its blind spots and the key's are correlated. This tool gets a SECOND
reviewer to answer the same questions without seeing the key's answers, then
lists every place the two disagree, so each can be settled against the source.

    python tests/tools/cross_verify.py brief --corpus NAME [--live 35] [--programs 10] [--seed S] --out DIR [--stage DIR]
    python tests/tools/cross_verify.py grade --corpus NAME --dir DIR [--answers DIR/answers.json]
    python tests/tools/cross_verify.py sign  --corpus NAME --dir DIR --by "REVIEWER MODEL"
    python tests/tools/cross_verify.py census --corpus NAME --out DIR [--max-units 150] [--stage DIR]
    python tests/tools/cross_verify.py coverage --corpus NAME

CENSUS. For a corpus small enough to review in full, `census` packs EVERY program
(whole, never split) into batches of about --max-units units and writes a blind
brief per batch (DIR/batch_NN/brief.md; truth.json beside it as DIR/batch_NN.truth/) that asks every question for
its programs: all units, dead and live, in source order, plus the full PROGRAM-ID,
copybook, call and file lists. Each batch goes to its own fresh reviewer and is
graded and signed like a sample. Signing a census batch marks only its programs
(`verification.census`), and `coverage` reports how much of the key a clean census
has covered. At 100% the key's validated fields have been read twice,
independently, with every disagreement settled against the source. Use sampling
for corpora too large for that.

`brief` writes DIR/brief.md (the reviewer's whole task: source paths, the fixed-
format rules, the questions, the JSON reply shape) and, OUTSIDE DIR, truth.json (the
key's answers to exactly those questions -- never shown to the reviewer): in
--truth-out, else the sibling DIR.truth (#9240). The brief is
BLIND: the key's dead units are shuffled among an equal share of seeded live
controls and asked "reachable or not?", and PROGRAM-ID / copybooks / calls / files
are asked open-ended for a seeded program sample, so agreeing costs the reviewer
the same reading as disagreeing.

The reviewer is any model that can read files: a fresh-context agent given only
brief.md, or a different model family (e.g. Gemini through `agy -p`). It replies
with one JSON object, saved as DIR/answers.json.

`grade` writes DIR/grade.md and DIR/grade.json: per-task agreement, and every
disagreement with the key's value, the reviewer's value and its cited evidence.
Settle each against the source. Where the key is wrong, fix the key (and the
draft reader, with a test). Then record the ruling in DIR/rulings.json:
    {"<disagreement id>": {"verdict": "key_correct" | "key_fixed", "why": "..."}}

`sign` refuses unless every disagreement has a ruling and every `key_fixed` one
no longer disagrees when re-graded against the current key. It then sets each
program's `verification.tier` to `cross_verified` with `cross_by`, and records
the sample and its agreement in the key's top-level `cross_verification` list,
so the evidence behind the tier stays in the key.

Provenance (#9240): answers.json must say how it was made (`"made_by"`: read,
grep or script), and `sign --model ID` records that, the model id, the sha256 of
the brief.md the reviewer was given and the sample rule, as the record's `review`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mainframe_corpus as mc  # noqa: E402
from cobol_answer_key import keyed_dead, keyed_units  # noqa: E402 -- #4206: sibling programs' units

REPO_ROOT = mc.REPO_ROOT

FIXED_FORMAT_RULES = """COBOL fixed-format rules to apply: columns 1-6 are a sequence area (ignore any digits there), column 7 is
the indicator ('*' or '/' = comment line, ignore the whole line), Area A is columns 8-11 (paragraph and section
headers start there), columns 73-80 are an identification area (ignore). A paragraph header's separator period may
appear on a following line. The same paragraph name may be declared twice while nothing references it."""

# #4206: added to a brief only when it asks about a unit of a sibling program.
SIBLING_RULES = """A source file may hold several programs, each from its own IDENTIFICATION DIVISION to its END PROGRAM
(a program can also be nested inside another one). A unit written PROG:NAME is unit NAME of program PROG in that
file, and its entry point is the start of PROG's own PROCEDURE DIVISION; a bare unit name belongs to the file's first
program. Control never passes between programs by PERFORM, GO TO or fall-through."""

REACH_RULES = """Decide from control STRUCTURE only: treat every IF / EVALUATE / PERFORM UNTIL condition as able to
be true or false, and do not reason about what values data items can hold. Count as reaching a unit: PERFORM X; PERFORM A THRU B (every unit from A to B inclusive, but only as far as
control actually flows -- if A ends in a statement that never returns, units after it in the range are not reached
through that PERFORM); GO TO; falling through from the previous unit when that unit's execution can finish without
an unconditional transfer; EXEC CICS HANDLE ABEND/CONDITION/AID LABEL(x). Unconditional transfers that never fall
through: GOBACK, STOP RUN, EXIT PROGRAM, GO TO, EXEC CICS RETURN / XCTL / ABEND, and a PERFORM of a unit that itself
never returns. A unit reached only from unreachable code is unreachable. When a PERFORM range ends (its last unit
finishes), control returns to the PERFORM statement rather than falling into the next unit."""

# #9240: how a reviewer produced answers.json, least to most mechanical.
MADE_BY = ("read", "grep", "script")

MADE_BY_RULE = """
ALSO REQUIRED, at the top level of that same JSON object: "made_by", saying how you produced these answers:
"read" (you read the source), "grep" (you located them by text search) or "script" (a program or pipeline you wrote
produced them). If you used more than one, give the most mechanical (script over grep over read). Any of the three is
acceptable; an answers file without it is refused.
"""


def truth_dir_for(d: Path, truth_out: Path | None = None) -> Path:
    """Where the key's answers for reviewer directory `d` live: never inside `d` (#9240).

    `truth_out/<d.name>` when --truth-out is given, else the sibling `<d.name>.truth`.
    """
    return truth_out / d.name if truth_out else d.with_name(d.name + ".truth")


def write_truth(d: Path, truth: dict[str, Any], truth_out: Path | None = None) -> Path:
    """Write truth.json outside the reviewer-visible directory `d`; returns its path."""
    t = truth_dir_for(d, truth_out)
    t.mkdir(parents=True, exist_ok=True)
    path = t / "truth.json"
    path.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    return path


def write_batch(d: Path, brief: str, truth: dict[str, Any], truth_out: Path | None = None) -> Path:
    """Write the reviewer's brief.md (with the made_by rule) and the truth, which keeps the brief's hash."""
    path = d / "brief.md"
    path.write_text(brief + MADE_BY_RULE, encoding="utf-8")
    truth["brief_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return write_truth(d, truth, truth_out)


def answer_method(answers: dict[str, Any]) -> str:
    """The reviewer's `made_by`, or SystemExit: a review that does not say how it was made is not graded."""
    made_by = answers.get("made_by")
    if made_by not in MADE_BY:
        sys.exit(f'answers.json needs "made_by": one of {", ".join(MADE_BY)} (got {made_by!r}); ask the reviewer')
    return str(made_by)


def brief_hash(d: Path, truth: dict[str, Any]) -> str:
    """sha256 of the batch's brief.md, refused when it is gone or is not the one the truth was cut with.
    A truth.json written before the hash was kept takes the file as it is."""
    path = d / "brief.md"
    if not path.is_file():
        sys.exit(f"{path}: the brief the reviewer was given is needed to sign")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if truth.get("brief_sha256") not in (None, digest):
        sys.exit(f"{path}: changed since this batch was cut; sign with the brief the reviewer was given")
    return digest


def model_id(value: str) -> str:
    """argparse type for --model: an id such as the API's, not a description."""
    if not value or any(ch.isspace() for ch in value):
        raise argparse.ArgumentTypeError(f"a model id has no spaces (got {value!r})")
    return value


def review_record(
    d: Path, truth: dict[str, Any], answers: dict[str, Any], model: str, sample_rule: dict[str, Any]
) -> dict[str, Any]:
    """What `sign` keeps about the review itself (#9240)."""
    return {
        "model": model,
        "brief_sha256": brief_hash(d, truth),
        "made_by": answer_method(answers),
        "sample_rule": sample_rule,
    }


def method_mix(records: list[dict[str, Any]]) -> str:
    """How a key's signed reviews were made; records signed before #9240 say nothing."""
    mix = Counter((r.get("review") or {}).get("made_by", "not recorded") for r in records)
    return ", ".join(f"{name} {mix[name]}" for name in (*MADE_BY, "not recorded") if mix[name])


def sample_rule(truth: dict[str, Any]) -> dict[str, Any]:
    """How this batch's questions were drawn."""
    names = ("mode", "seed", "sample_live", "sample_programs", "batch", "of", "max_units")
    rule = {k: truth[k] for k in names if truth.get(k) is not None}
    if truth.get("mode", "sample") == "sample":
        rule["always"] = "every dead unit; every program with a verification note"
    return rule


# #9240: a batch whose disagreement rate is far out is usually a plan or tooling bug, not a finding. Far out: at
# least FAR_MIN disagreements and a rate above FAR_FACTOR times the median of the other graded batches, that limit
# held between FAR_FLOOR and FAR_CEILING. The median keeps two bad batches from hiding each other, and the ceiling
# still warns when most of the run is bad.
FAR_MIN, FAR_FACTOR, FAR_FLOOR, FAR_CEILING = 5, 3, 0.10, 0.50


def mark_run(g: dict[str, Any], truth: dict[str, Any]) -> dict[str, Any]:
    """Add to a grade what says which run and which brief it grades, so only like batches are compared."""
    g["run"] = [truth.get("corpus"), truth.get("suite") or truth.get("mode"), truth.get("of")]
    g["brief_sha256"] = truth.get("brief_sha256")
    return g


def _counts(g: dict[str, Any]) -> tuple[int, int]:
    return len(g["disagreements"]), sum(t["asked"] for t in g["tasks"].values())


def batch_rates(d: Path, g: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """{batch: (disagreements, asked)} for `d` and its graded sibling batches of the same run. A sibling re-cut
    since it was graded is left out: its grade.json answers other questions."""
    rates = {d.name: _counts(g)}
    if re.fullmatch(r"batch_\d+", d.name):
        for path in d.parent.glob("batch_*/grade.json"):
            name, brief = path.parent.name, path.parent / "brief.md"
            if name == d.name or not re.fullmatch(r"batch_\d+", name) or not brief.is_file():
                continue
            other = json.loads(path.read_text(encoding="utf-8"))
            if other.get("run") != g.get("run"):
                continue
            if other.get("brief_sha256") == hashlib.sha256(brief.read_bytes()).hexdigest():
                rates[name] = _counts(other)
    return dict(sorted(rates.items()))


def far_out(rates: dict[str, tuple[int, int]]) -> list[str]:
    """The batches whose disagreement rate stands out (see FAR_MIN above)."""
    out = []
    for name, (bad, asked) in rates.items():
        others = [b / a for n, (b, a) in rates.items() if n != name and a]
        usual = FAR_FACTOR * median(others) if others else 0.0
        if bad >= FAR_MIN and bad > asked * min(FAR_CEILING, max(FAR_FLOOR, usual)):
            out.append(name)
    return out


def rates_md(d: Path, g: dict[str, Any]) -> str:
    """The per-batch rate table `grade` appends to grade.md; advisory, it changes no verdict."""
    rates = batch_rates(d, g)
    lines = [
        "",
        "## Disagreement rate by graded batch",
        "",
        "| batch | disagreements | asked | rate |",
        "|---|---|---|---|",
    ]
    lines += [f"| {n} | {b} | {a} | {b / a if a else 0:.1%} |" for n, (b, a) in rates.items()]
    for name in far_out(rates):
        lines += [
            "",
            f"**WARNING: {name} is far out.** Check its plan (paths, windows, generated copies) before ruling.",
        ]
    return "\n".join(lines) + "\n"


def truth_path(d: Path, truth_dir: Path | None = None) -> Path:
    """truth.json for batch `d`: --truth-dir, else the sibling `.truth` dir, else the legacy `d/truth.json`."""
    if truth_dir:
        return truth_dir / "truth.json"
    sib = truth_dir_for(d) / "truth.json"
    return sib if sib.is_file() else d / "truth.json"


def load_key(corpus: dict[str, Any]) -> dict[str, Any]:
    if not corpus.get("answer_key"):
        sys.exit(f"{corpus['name']} has no answer key")
    return json.loads((REPO_ROOT / corpus["answer_key"]).read_text(encoding="utf-8"))


def _norm_operand(op: str) -> str:
    """Quotes, case and blank padding dropped: CICS pads program names to 8, so
    `'INQCUST '` and `INQCUST` name the same program. A subscript on an identifier
    is dropped too: `CDEMO-MENU-OPT-PGMNAME(WS-OPTION)` is the table
    CDEMO-MENU-OPT-PGMNAME, which is what the key records."""
    op = op.strip()
    if not op.startswith(("'", '"')):
        op = re.sub(r"\s*\(.*\)\s*$", "", op)
    return op.strip("'\"").strip().upper()


def key_answers(
    key: dict[str, Any], units: list[tuple[str, str]], sample: list[str], b_programs: list[str] | None = None
) -> dict[str, Any]:
    """The key's answers to a fixed question set: `units` for task A (in order),
    `b_programs` (default: every program) for B, and `sample` for C/D/E."""
    progs = key["programs"]
    b_set = set(progs) if b_programs is None else set(b_programs)
    return {
        "A": [
            {"n": i + 1, "program": p, "unit": n, "reachable": n not in keyed_dead(progs[p])}
            for i, (p, n) in enumerate(units)
        ],
        "B": {p: v["program_id"] for p, v in sorted(progs.items()) if p in b_set},
        "C": {
            p: sorted({(c["name"], c["resolves_to"]) for c in progs[p]["copybooks"]}, key=lambda t: (t[0], t[1] or ""))
            for p in sample
        },
        "D": {p: sorted({(c["verb"], _norm_operand(c["operand"])) for c in progs[p]["calls"]}) for p in sample},
        "E": {p: sorted({(f["dd"], tuple(f["modes"])) for f in progs[p]["files"]}) for p in sample},
    }


def _tup(x: Any) -> Any:
    return tuple(_tup(i) for i in x) if isinstance(x, (list, tuple)) else x


def build(key: dict[str, Any], repo: Path, live: int, programs: int, seed: int) -> tuple[str, dict[str, Any]]:
    """(brief markdown, truth). Deterministic for a given key and seed."""
    rng = random.Random(seed)
    progs = key["programs"]
    dead = sorted((p, n) for p, v in progs.items() for n in keyed_dead(v))
    live_pool = sorted(
        {(p, u["name"]) for p, v in progs.items() for u in keyed_units(v) if u["name"] not in keyed_dead(v)}
    )
    units = dead + rng.sample(live_pool, min(max(live, len(dead)), len(live_pool)))
    rng.shuffle(units)
    sample = sorted(rng.sample(sorted(progs), min(programs, len(progs))))
    # Programs whose verification notes record a finding are the likeliest to be
    # wrong; always include them, so a finding is re-checked blind.
    sample = sorted(set(sample) | {p for p, v in progs.items() if v["verification"].get("notes")})
    meta = {"seed": seed, "mode": "sample", "sample_live": live, "sample_programs": programs}
    return render(key, repo, units, sample, None, meta)


def census_batches(key: dict[str, Any], max_units: int) -> list[list[str]]:
    """Every program, packed whole into batches of about `max_units` units
    (a program larger than that gets a batch of its own), largest first."""
    progs = sorted(key["programs"], key=lambda p: (-len(keyed_units(key["programs"][p])), p))
    batches: list[list[str]] = []
    sizes: list[int] = []
    for p in progs:
        n = len({u["name"] for u in keyed_units(key["programs"][p])})
        for i, size in enumerate(sizes):
            if size + n <= max_units:
                batches[i].append(p)
                sizes[i] += n
                break
        else:
            batches.append([p])
            sizes.append(n)
    return [sorted(b) for b in batches]


def build_census(key: dict[str, Any], repo: Path, batch: list[str], index: int, of: int) -> tuple[str, dict[str, Any]]:
    """A blind brief asking EVERY question for the programs in `batch`: every unit's
    reachability (dead and live together, in source order, so position gives
    nothing away), the PROGRAM-ID, and the full copybook / call / file lists."""
    units: list[tuple[str, str]] = []
    for p in batch:
        seen: set[str] = set()
        for u in keyed_units(key["programs"][p]):
            if u["name"] not in seen:
                seen.add(u["name"])
                units.append((p, u["name"]))
    return render(key, repo, units, batch, batch, {"mode": "census", "batch": index, "of": of})


def render(
    key: dict[str, Any],
    repo: Path,
    units: list[tuple[str, str]],
    sample: list[str],
    b_programs: list[str] | None,
    meta: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    truth = {
        "corpus": key["corpus"],
        "ref": key["ref"],
        "seed": meta.get("seed"),
        "root": str(repo),
        **meta,
        **key_answers(key, units, sample, b_programs),
    }
    ul = "\n".join(f"{t['n']}. {repo / t['program']} :: {t['unit']}" for t in truth["A"])
    listing = "\n".join(str(repo / p) for p in sample)
    all_progs = "\n".join(str(repo / p) for p in truth["B"])
    rules = FIXED_FORMAT_RULES + ("\n\n" + SIBLING_RULES if any(":" in t["unit"] for t in truth["A"]) else "")
    brief = f"""You are independently verifying facts about real IBM mainframe COBOL source code, as a second reviewer.
Read the source files yourself. They are all under the repository root {repo} (absolute paths below);
read only inside that directory. Do NOT edit or create any files except your answers file, and do not look for any
existing answer key or analysis of this code: the point is an independent reading. Read the COBOL source directly
(grep/sed/cat or a file reader).

{rules}

TASK A -- reachability. For each numbered PROCEDURE DIVISION unit (paragraph or section), decide whether control can
EVER reach it when the program runs from its entry point (the start of the PROCEDURE DIVISION). {REACH_RULES}
{ul}

TASK B -- PROGRAM-ID. For each file, the program name its (first) PROGRAM-ID paragraph declares:
{all_progs}

TASK C -- copybooks. For each file below, every COPY member and every EXEC SQL INCLUDE member that is not commented
out, and the repository file it resolves to: a file in the repository whose base name equals the member (any of the
extensions .cpy .CPY .copy .dcl), repo-relative, or null when no such file exists in the repository (CICS-, DB2-,
MQ- or LE-supplied members, BMS-generated maps). If several repository files match, give the one nearest the program.

TASK D -- program calls. For each file below, every executable (not commented-out) CALL statement and every EXEC
CICS LINK / XCTL PROGRAM(...), with its operand exactly as written (a quoted literal, or an identifier). Not
RETURN TRANSID, not END-CALL.

TASK E -- files. For each file below, every non-commented SELECT ... ASSIGN TO <name>, reported as the DD name (the
ASSIGN name with any UT-S- or UR-S- prefix removed), and the OPEN modes (INPUT / OUTPUT / I-O / EXTEND) that
non-commented OPEN statements actually use on it.

Files for tasks C, D and E:
{listing}

OUTPUT: reply with ONLY one JSON object, no prose before or after, of this shape (paths repo-relative):
{{"A": [{{"n": 1, "reachable": true, "evidence": "line numbers and the statement that reaches it, or why nothing does"}}, ...all {len(units)} items...],
 "B": {{"<path>": "PROGNAME", ...}},
 "C": {{"<path>": [{{"member": "X", "resolves_to": "relative/path or null", "line": 123}}, ...]}},
 "D": {{"<path>": [{{"verb": "CALL"|"LINK"|"XCTL", "operand": "'LIT' or IDENT", "line": 123}}, ...]}},
 "E": {{"<path>": [{{"dd": "DDNAME", "modes": ["INPUT"]}}, ...]}}}}
"""
    return brief, truth


def _rel(path: str, repo: Path) -> str:
    # Compared with `/` on every OS: on Windows `str(Path("/repo"))` has
    # backslashes, and so do the answer paths, so a `/`-only root never matched.
    p = str(path).replace("\\", "/")
    root = str(repo).replace("\\", "/").rstrip("/") + "/"
    return p[len(root) :] if p.startswith(root) else p


def grade(truth: dict[str, Any], answers: dict[str, Any], repo: Path) -> dict[str, Any]:
    """Every disagreement between the reviewer and the key, with a stable id."""
    out: dict[str, Any] = {"tasks": {}, "disagreements": []}

    def add(task: str, ident: str, key_value: Any, reviewer: Any, evidence: str = "") -> None:
        out["disagreements"].append(
            {"id": f"{task}:{ident}", "task": task, "key": key_value, "reviewer": reviewer, "evidence": evidence}
        )

    got_a = {int(a["n"]): a for a in answers.get("A", []) if isinstance(a, dict) and "n" in a}
    agree = 0
    for t in truth["A"]:
        a = got_a.get(t["n"])
        if a is not None and bool(a.get("reachable")) == t["reachable"]:
            agree += 1
            continue
        add(
            "A",
            f"{t['program']}::{t['unit']}",
            "reachable" if t["reachable"] else "unreachable",
            None if a is None else ("reachable" if a.get("reachable") else "unreachable"),
            "" if a is None else str(a.get("evidence", "")),
        )
    out["tasks"]["A"] = {"agree": agree, "asked": len(truth["A"])}

    got_b = {_rel(k, repo): v for k, v in (answers.get("B") or {}).items()}
    agree = 0
    for p, pid in truth["B"].items():
        if str(got_b.get(p, "")).strip().upper() == pid.upper():
            agree += 1
        else:
            add("B", p, pid, got_b.get(p))
    out["tasks"]["B"] = {"agree": agree, "asked": len(truth["B"])}

    def keyed(task: str, norm) -> None:
        got = {_rel(k, repo): v for k, v in (answers.get(task) or {}).items()}
        agree = asked = 0
        for p, want in truth[task].items():
            want_set = {_tup(w) for w in want}
            have = {norm(r, repo) for r in got.get(p, []) if isinstance(r, dict)}
            for item in sorted(want_set | have, key=str):
                asked += 1
                if item in want_set and item in have:
                    agree += 1
                else:
                    add(
                        task,
                        f"{p}::{item}",
                        "present" if item in want_set else "absent",
                        "present" if item in have else "absent",
                    )
        out["tasks"][task] = {"agree": agree, "asked": asked}

    keyed(
        "C",
        lambda r, repo: (
            str(r.get("member", "")).upper(),
            _rel(r["resolves_to"], repo) if r.get("resolves_to") else None,
        ),
    )
    keyed("D", lambda r, repo: (str(r.get("verb", "")).upper(), _norm_operand(str(r.get("operand", "")))))
    keyed(
        "E", lambda r, repo: (str(r.get("dd", "")).upper(), tuple(sorted(str(m).upper() for m in r.get("modes", []))))
    )
    return out


def _md(g: dict[str, Any], corpus: str) -> str:
    lines = [f"# Cross-verification: {corpus}", "", "| task | agree | asked |", "|---|---|---|"]
    lines += [f"| {t} | {v['agree']} | {v['asked']} |" for t, v in g["tasks"].items()]
    lines += ["", f"**{len(g['disagreements'])} disagreement(s)** to settle against the source:", ""]
    lines += [
        f"- `{d['id']}` -- key: {d['key']}, reviewer: {d['reviewer']}"
        + (f" -- {d['evidence']}" if d["evidence"] else "")
        for d in g["disagreements"]
    ]
    return "\n".join(lines) + "\n"


def parse_answers(text: str) -> dict[str, Any]:
    """The reviewer's JSON object, tolerating prose or a ``` fence around it."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the reviewer's answers")
    return json.loads(m.group(0))


def sign(
    key: dict[str, Any],
    truth: dict[str, Any],
    g: dict[str, Any],
    rulings: dict[str, Any],
    by: str,
    at: str | None = None,
    review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The key, re-tiered `cross_verified` -- or SystemExit naming what is unsettled."""
    unruled = [d["id"] for d in g["disagreements"] if d["id"] not in rulings]
    if unruled:
        sys.exit(f"{len(unruled)} disagreement(s) have no ruling in rulings.json: {unruled[:5]}")
    fixed_still = [d["id"] for d in g["disagreements"] if rulings[d["id"]].get("verdict") == "key_fixed"]
    if fixed_still:
        sys.exit(
            f"ruled key_fixed but the current key still disagrees (re-run brief/grade after the fix): {fixed_still[:5]}"
        )
    bad = [i for i, r in rulings.items() if r.get("verdict") not in ("key_correct", "key_fixed") or not r.get("why")]
    if bad:
        sys.exit(f"rulings need verdict key_correct|key_fixed and a why: {bad[:5]}")
    at = at or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    census = truth.get("mode") == "census"
    # A sample vouches for the key as a whole; a census batch only for the
    # programs it asked every question about.
    covered = sorted(truth["B"]) if census else sorted(key["programs"])
    for rel in covered:
        v = key["programs"][rel]["verification"]
        v["tier"] = "cross_verified"
        v["cross_by"] = v.get("cross_by") or by
        v["cross_at"] = v.get("cross_at") or at
        if census:
            v["census"] = {"by": by, "at": at}
    record: dict[str, Any] = {
        "by": by,
        "at": at,
        "mode": truth.get("mode", "sample"),
        "tasks": g["tasks"],
        "rulings": {i: rulings[i] for i in sorted(rulings)},
    }
    if census:
        record["programs"] = covered
    else:
        record["seed"] = truth["seed"]
    if review:
        record["review"] = review
    key.setdefault("cross_verification", []).append(record)
    return key


def coverage(key: dict[str, Any]) -> dict[str, Any]:
    """How much of the key a clean blind census has covered: programs and units."""
    progs = key["programs"]
    done = [p for p, v in progs.items() if v["verification"].get("census")]
    units = sum(len({u["name"] for u in keyed_units(v)}) for v in progs.values())
    units_done = sum(len({u["name"] for u in keyed_units(progs[p])}) for p in done)
    return {
        "programs": [len(done), len(progs)],
        "units": [units_done, units],
        "missing": sorted(set(progs) - set(done)),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brief")
    b.add_argument("--corpus", required=True)
    b.add_argument("--live", type=int, default=35)
    b.add_argument("--programs", type=int, default=10)
    b.add_argument("--seed", type=int, default=3210)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument(
        "--truth-out",
        type=Path,
        help="where truth.json goes (TRUTH_OUT/<name of the reviewer dir>/truth.json); default: the sibling "
        "'<reviewer dir>.truth'. It is never written into the reviewer-visible directory (#9240)",
    )
    b.add_argument(
        "--stage",
        type=Path,
        help="copy the corpus (source only, no .git) here and point the brief at the copy, so the reviewer "
        "works in a directory with no engine, key or tooling anywhere above it",
    )
    c = sub.add_parser("census")
    c.add_argument("--corpus", required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--max-units", type=int, default=150)
    c.add_argument("--stage", type=Path, help="as for brief")
    c.add_argument("--truth-out", type=Path, help="as for brief")
    cov = sub.add_parser("coverage")
    cov.add_argument("--corpus", required=True)
    for name in ("grade", "sign"):
        s = sub.add_parser(name)
        s.add_argument("--corpus", required=True)
        s.add_argument("--dir", type=Path, required=True)
        s.add_argument("--answers", type=Path)
        s.add_argument(
            "--truth-dir", type=Path, help="directory holding truth.json (default: sibling .truth, else --dir)"
        )
        if name == "sign":
            s.add_argument("--by", required=True)
            s.add_argument("--model", required=True, type=model_id, help="the reviewer's model id (#9240)")
    args = ap.parse_args()

    (corpus,) = mc.select([args.corpus])
    key = load_key(corpus)
    repo = mc.require_clone(corpus)
    if args.cmd == "coverage":
        c = coverage(key)
        print(
            f"{corpus['name']}: census covers {c['programs'][0]}/{c['programs'][1]} programs, "
            f"{c['units'][0]}/{c['units'][1]} units"
        )
        for p in c["missing"]:
            print(f"  not yet: {p}")
        return 0 if not c["missing"] else 1
    if args.cmd in ("brief", "census") and args.stage:
        import shutil

        staged = args.stage.resolve() / corpus["name"]
        if staged.exists():
            shutil.rmtree(staged)
        shutil.copytree(repo, staged, ignore=shutil.ignore_patterns(".git"))
        repo = staged
    if args.cmd == "census":
        batches = census_batches(key, args.max_units)
        for i, batch in enumerate(batches, 1):
            d = args.out / f"batch_{i:02d}"
            d.mkdir(parents=True, exist_ok=True)
            brief, truth = build_census(key, repo, batch, i, len(batches))
            truth["max_units"] = args.max_units
            write_batch(d, brief, truth, args.truth_out)
            print(f"{d}: {len(batch)} programs, {len(truth['A'])} units")
        return 0
    if args.cmd == "brief":
        brief, truth = build(key, repo, args.live, args.programs, args.seed)
        args.out.mkdir(parents=True, exist_ok=True)
        write_batch(args.out, brief, truth, args.truth_out)
        print(
            f"{args.out / 'brief.md'}: {len(truth['A'])} units, {len(truth['B'])} PROGRAM-IDs, {len(truth['C'])} programs for C/D/E"
        )
        return 0

    truth = json.loads(truth_path(args.dir, args.truth_dir).read_text(encoding="utf-8"))
    repo = Path(truth.get("root") or repo)  # the tree the reviewer was pointed at
    answers = parse_answers((args.answers or args.dir / "answers.json").read_text(encoding="utf-8"))
    answer_method(answers)
    g = grade(truth, answers, repo)
    if args.cmd == "grade":
        mark_run(g, truth)
        (args.dir / "grade.json").write_text(json.dumps(g, indent=2) + "\n", encoding="utf-8")
        md = _md(g, corpus["name"]) + rates_md(args.dir, g)
        (args.dir / "grade.md").write_text(md, encoding="utf-8")
        print(md)
        return 0 if not g["disagreements"] else 1

    # sign: re-grade the SAME questions against the CURRENT key, so a key_fixed
    # ruling is only accepted once the fix is actually in the key.
    current = dict(
        truth,
        **key_answers(key, [(t["program"], t["unit"]) for t in truth["A"]], sorted(truth["C"]), sorted(truth["B"])),
    )
    g = grade(current, answers, repo)
    rulings_path = args.dir / "rulings.json"
    rulings = json.loads(rulings_path.read_text(encoding="utf-8")) if rulings_path.is_file() else {}
    review = review_record(args.dir, truth, answers, args.model, sample_rule(truth))
    signed = sign(key, truth, g, rulings, args.by, review=review)
    (REPO_ROOT / corpus["answer_key"]).write_text(json.dumps(signed, indent=2) + "\n", encoding="utf-8")
    covered = signed["cross_verification"][-1].get("programs") or signed["programs"]
    print(f"{corpus['answer_key']}: {len(covered)} program(s) signed by {args.by} ({truth.get('mode', 'sample')})")
    print(f"how the signed reviews were made: {method_mix(signed['cross_verification'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
