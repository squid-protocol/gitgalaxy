#!/usr/bin/env python3
"""#4628: mutation testing of the DET ports, and every survivor accounted for (evidence level L5, #4601).

The evidence ladder's L5 (owner decision on #4601, 2026-10-07) is "L4 + every surviving mutant accounted for":
`tests/tools/mutation.py` (#4047) run on the deterministic translator's port of a case -- the same operators, fast
mode and seeded sample -- and each mutant the proof does not kill either killed by a strengthened scenario or stated
`equivalent` / `unreachable` with its reason, reviewed by the owner (the #4602 pattern).

    python tests/tools/det_mutation.py run CASE [CASE ...] --work DIR [--sample 150] [--seed 0] [--jobs 3]
        [--density 0.1 [--floor 5]]                                      # a sample that follows the code: policy section 14
    python tests/tools/det_mutation.py record CASE RUN_DIR PORT_DIR      # a mutation.py run dir -> the ledger
    python tests/tools/det_mutation.py refresh [CASE ...] --work DIR     # an input moved: same port? carry the verdicts
        [--run-moved [--budget-min N]]                                   # ... and `run` the ports that moved (#5862)
        [--receipts]                                                     # ... fingerprint-only moves: a receipt (#8033)
    python tests/tools/det_mutation.py rejudge CASE ... --match REGEX --work DIR [--drop-refuted]  # a new harness kill
    python tests/tools/det_mutation.py receipts [FILE ...]               # merge shards' receipts files, prune (#8033)
    python tests/tools/det_mutation.py sibling CASE SIBLING --work DIR   # re-judge CASE's survivors on a sibling case
    python tests/tools/det_mutation.py fetch                             # the latest published runs (not on main)
    python tests/tools/det_mutation.py check                             # the notes' form; claims the run disputes warn
    python tests/tools/det_mutation.py stale-check [--vs REF]            # stale runs (reported); exit 1: a bad new note
    python tests/tools/det_mutation.py table [CASE ...]                  # per program, as the PR table
    python tests/tools/det_mutation.py survivors [CASE ...]              # the survivors and their stated verdicts
    python tests/tools/det_mutation.py state CASE TRIAGE.json --attempts DIR/attempts.json  # {id: {verdict, reason}}
        # an `equivalent` / `unreachable` verdict needs an attack on record: tests/tools/survivor_attack.py

L5 floats (owner 2026-12-22): it is read at report time from the latest published run and the notes on main. No
commit holds it, no PR is needed to earn or keep it, and no test or CI job asserts it. It slides like L0-L4 (owner
2026-12-28): a stale run keeps the level it measured, shown stale, until it is re-measured; a missing or unreadable run
reads as L4 ("not measured"), and only a run with an unaccounted survivor takes a program below L5. What a run finds
(a stated claim killed, a sibling kill lost) is a report warning, never a failed night.

One <CASE>.json per case in each of:

  tests/equivalence/det_mutation/ -- the runs, written only by `run` / `record` / `refresh`: per case the counts, every
    judged mutant's verdict, the survivors in full, and the fingerprints of what the score depends on. git-ignored on
    main; Evidence Refresh publishes it to the `generated` branch and `fetch` reads it back (a new case's first run:
    `run`, then `generated_branch.py publish --message ... tests/equivalence/det_mutation/CASE.json`). A run is
    current while `BLOCKING` (the case and the corpus pin) match the tree; the det port's bytes are checked by
    `refresh`, which translates. The generator, harness, oracle and the notes (`INFO`) are recorded and their drift
    does not stale it. `port` covers the translated program only: the cobolrt runtime is never mutated. A port whose
    program moved is carried (#5862): a mutant keeps its id while its line does, so `refresh` runs the new ones and
    keeps the other verdicts. A move too large to carry marks the entry stale (`port`) until `run`.

  tests/equivalence/det_mutation_outside/ -- kills only data too large for case.json can show (#11193), committed.
    Written only by `outside CASE MUTANT --test PATH --work DIR`, which runs a test registered in `OUTSIDE_PROOFS`
    (opt-in: the test needs what it says it needs) and records the kill only when every one of its tests passed, none
    skipped. It counts while the test, the case, the corpus and the port's bytes are the recorded ones; after that the
    note on the mutant holds the case down again. Keep that note.

  tests/equivalence/det_mutation_auto/ -- the verdicts the nightly settled from the port's text
    (`survivor_attack.py facts-all --auto-state --machine`); published and fetched like the runs.

  tests/equivalence/det_mutation_survivors/ -- the notes, on main, written by a person to raise a case (never because
    CI asks): per case, a surviving mutant (by id, with
    the Java line before / after) and its verdict, `equivalent` (the change cannot alter anything the program
    shows: an initial value overwritten before use, a pad the field's width truncates) or `unreachable` (no input
    gets there: an entry point the case's kind never calls is out of scope already; this is code after a transfer,
    a guard every path has satisfied), the reason, and `tried`: what it held against (tests/tools/survivor_attack.py;
    entries from before 2026-11-01 have none). Proposed in the PR, reviewed by the owner.

    A survivor may be killed by a SIBLING case (#6166): another case of the same program that enters it another way
    (COUSR00C by LINK, `linked` being a case-level flag). `sibling` runs the case's recorded survivors on the sibling's
    case.json against the case's own det port; a kill moves the mutant to `killed`, is recorded under the entry's
    `siblings` with the sibling case's fingerprint (a moved sibling stales the entry), and drops its stated verdict.

Receipts (#8033): when only fingerprints moved, `refresh --receipts` leaves the entry alone and records the new
fingerprints in tests/equivalence/det_mutation_receipts.json (published and fetched with the runs); `load` applies a
matching receipt.

    A run that KILLS a stated mutant warns: the claim was wrong, remove the note.

Scope (`SCOPE`): a det port's service file carries every entry point the translator writes; the ones the case's kind
never calls (a CICS program's runProgram / runBatch) are left out before sampling and counted as out of scope.
The cobolrt runtime is never mutated (tests/cobol_mainframe/test_cobolrt.py checks it against GnuCOBOL).
"""

from __future__ import annotations

import argparse
import ast
import collections
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))
import job_cores  # noqa: E402


def _default_jobs() -> int:
    return job_cores.default_jobs(8)


CASES = REPO / "tests" / "equivalence"
LEDGER_DIRS = {"det_mutation", "det_mutation_survivors", "det_mutation_auto", "det_mutation_outside"}  # not cases
LEDGER = CASES / "det_mutation"  # one <CASE>.json per case (like det_sweep_coverage/, #4789: PRs do not collide)
SURVIVORS = CASES / "det_mutation_survivors"  # one <CASE>.json per case: the notes people write, on main
# verdicts the nightly settled from the port's text: like LEDGER, git-ignored on main and published to `generated`
AUTO = CASES / "det_mutation_auto"
FORMAT = "det-mutation/1"
# #11193: kills proven outside the case run (data too large for case.json), one <CASE>.json per case, committed, written
# only by `outside` from a real run of a registered test. Read over the run at report time (`apply_outside`)
OUTSIDE = CASES / "det_mutation_outside"
OUTSIDE_FORMAT = "det-mutation-outside/1"
# the only tests whose pass is a kill: test path -> (case, the env var that opts in, the tests a real run passes). The
# test names its mutant in module constants DEFAULT (the port's text) and MUTANT (what it puts there)
OUTSIDE_PROOFS = {
    "tests/cobol_mainframe/test_cbpaup0c_50m_11193.py": ("carddemo-cbpaup0c", "GITGALAXY_DLI_50M", 2),
    "tests/cobol_mainframe/test_cbpaup0c_10m_chkp_11193.py": ("carddemo-cbpaup0c", "GITGALAXY_DLI_10M", 2),
}
OUTSIDE_FIELDS = ("id", "op", "line", "before", "after", "test", "test_sha", "port", "runtime", "inputs", "passed",
                  "seconds", "commit", "date")  # fmt: skip
RECEIPTS = CASES / "det_mutation_receipts.json"  # #8033: published to the `generated` branch; git-ignored on main
RECEIPTS_FORMAT = "det-mutation-receipts/1"

# A judging run that kills EVERY mutant it judged is a broken judge, not a strong proof (#7954, 2026-11-18): the one-JVM
# runner lost the X23 stop mark and reported all of UPDCUST's and ABNDPROC's mutants killed with no killer, and it also
# turned 456 stated verdicts into "the claim is wrong". Over the 131 committed ledgers no case with 20 or more judged
# mutants has fewer than 2 survivors (the highest kill rate is 98%), so 30 judged and none surviving is refused.
ALL_KILLED_MIN = 30
ALLOW_ALL_KILLED_ENV = "GITGALAXY_DETMUT_ALLOW_ALL_KILLED"


def all_killed_reason(results: list[dict[str, Any]]) -> str | None:
    """Why a judging run is not written as a ledger entry, or None: ALL_KILLED_MIN or more mutants judged (killed or
    survived) and not one survived. Set GITGALAXY_DETMUT_ALLOW_ALL_KILLED=1 once a person has checked the run."""
    if os.environ.get(ALLOW_ALL_KILLED_ENV):
        return None
    judged = [r for r in results if r["verdict"] in ("killed", "survived")]
    if len(judged) < ALL_KILLED_MIN or any(r["verdict"] == "survived" for r in judged):
        return None
    return (f"all {len(judged)} judged mutants were killed and none survived: no committed ledger of {ALL_KILLED_MIN} or "
            f"more judged mutants looks like that, so the judge is suspect (a scenario only the port refuses counted as a "
            f"failure, a run the harness cannot judge). Compare a sample with `mutation.py run --no-one-jvm` first; "
            f"set {ALLOW_ALL_KILLED_ENV}=1 to write it anyway")  # fmt: skip


SURVIVORS_FORMAT = "det-mutation-survivors/1"
INPUTS = ("port", "generator", "case", "corpus", "harness", "oracle", "survivors")
# what decides a recorded score: a moved one makes the entry stale. The generator / harness / oracle fingerprints are
# whole-tree hashes kept as information (`drifted`); the port's bytes are what they could change, checked by `refresh`
BLOCKING = ("case", "corpus")
# a note is applied when the report is read, so writing one never stales the run
INFO = ("generator", "harness", "oracle", "survivors")
UNDEFINED = "undefined-by-ibm"
VERDICTS = {
    "equivalent": "the change cannot alter anything the program shows (output, screen, files, COMMAREA, abend)",
    "unreachable": "no input of the program reaches the changed code",
    # accounted, but NOT killed and not equivalent: only an input IBM leaves undefined kills it (owner ruling 2026-11-03,
    # #7495 / #7607, extending mainframe-evidence-policy rule 7 from branch outcomes to mutants; 2026-12-15 adds the over-long input)
    UNDEFINED: "only non-digit data in a numeric USAGE DISPLAY item, or an over-long input (out-of-range field reads), "
    "kills it (or an input an owner ruling names, RULED_UNDEFINED), and IBM documents no result for that",
    # triaged but NOT accounted for: the survivor is a real weakness of the proof, kept with what would kill it
    "harness-gap": "the change alters behaviour the proof runs but does not compare (open: the harness must)",
    "case-gap": "an input the case lacks would kill it (open: strengthen the case)",
}
ACCOUNTED = ("equivalent", "unreachable", UNDEFINED)
# The verdicts that are triaged but NOT accounted: open work by their own text. Derived from VERDICTS so a new
# verdict joins one list or the other and neither can drift from the schema.
GAPS = tuple(v for v in VERDICTS if v not in ACCOUNTED)
# The mutants an owner ruling names `undefined-by-ibm` although no kill can be recorded. By (case, id): each needs its
# own ruling (mainframe-evidence-policy.md section 7). The value is (the result the attack on the ruled input answers,
# the ruling): `port-differs` where the unmutated port already differs from the COBOL run, `refused` where the oracle
# refuses the input itself, `survived` where both sides stop at the reference IBM leaves undefined.
RULED_UNDEFINED = {
    ("carddemo-intcalc", "8b0eeee56a"): (
        "port-differs",
        "owner ruling 2026-12-17 (o545, #11193): CBACT04C's empty PARM",
    ),
    ("carddemo-cbstm03b", "b0a0dbd3bf"): ("refused", "owner ruling 2026-12-21 (o571, #11193): CBSTM03B's KEY-LN 26"),
    ("carddemo-cbstm03a", "f6287a0ed1"): (
        "port-differs",
        "owner ruling 2026-12-22 (#11193): CBSTM03A's non-numeric ACCT-ID",
    ),
    ("carddemo-acctupdate", "e56d69dc07"): (
        "survived",
        "owner ruling 2026-12-31 (#11193): COACTUPC's DFHCOMMAREA past EIBCALEN",
    ),
}
# what must stand behind an accounted verdict in `state`: an attack the mutant survived, or a fact of the port's own
# text (tests/tools/survivor_attack.py). A verdict is a claim about every input; a reason alone does not show that
# no-entry-path / constant-unused: the port's text (survivor_attack.py facts); solver-unreachable: branch_solver.py found no
# input of the program that enters any paragraph the `unreachable` reason names; solver-unread: no reachable statement
# uses the item whose Field declaration the mutant changes (#4175)
# solver-unobservable: field_observability.py shows no input can tell a Field-declaration mutant apart (#4175)
# local-unread / never-populated / store-dominates-read / subfield-unset: generated infrastructure the port's text shows
# nothing reads or can reach (a dead local map, a map no code puts into, an initialiser every read follows a store of,
# a subfields() name no cursor or attribute byte can reach) (#7955)
# dead-after-throw / flow-plumbing: PERFORM and HANDLE CONDITION dispatch the port's own control flow shows no input can
# take (a return after an unconditional Goback throw; a perform() tail no paragraph returns into; a `to >= 0` jump with
# no handler label) (#7955)
# map-length-scale: a map length item only stored as a text length and read as == -1 (#7955)
# goto-flag-bit: the dispatcher's GO TO flag moved to another single bit; it is only ORed on, tested and cleared (#7955)
# return-area-cut: a RETURN's raw COMMAREA area sized differently but still >= its LENGTH, which cuts it (#7955)
# eib-resp-unread: a store into a DFHEIBLK item the program never reads (EIBRESP / EIBRESP2), its response local and its
# declaration moved onto bytes no read EIB item covers (#7955)
# annotation-text / inert-image: a @SuppressWarnings value (javac lint only); an initial storage image nothing observes
# (an all-zero image of read-only items, or image bytes no named item covers); the paragraph switch's default arm and
# the PERFORM stack's capacity are flow-plumbing too (#7955)
# eib-calen-unread: the entry chain's `calen` local (one assignment per COMMAREA class, its start and the calen == 0 test)
# only feeds a store into EIBCALEN, which nothing reads (#7955)
# caback-noop: `caBack.run()` deleted where caBack is only ever the no-op `() -> { }` (a program with no COMMAREA) (#9630)
# caback-after-end: the runTask tail's `caBack.run()` (under `if (!task.ended())`) deleted where every Goback follows a RETURN / NORMAL XCTL (#9630)
# return-tail-deleted: the `task.returnTransid(null, null)` of a GOBACK deleted from the runTask tail (guard never true) or from the paragraph (the tail repeats it) (#11612)
# caback-commarea-unwritten: `caBack.run()` deleted where the program never writes its LINKAGE area (read only as a Cobol.move source), so the hand-back returns the caller's own bytes (#9630)
# zero-image-read: a Field.binary declaration of an item only read from a storage whose image is all zero (#7955)
# zero-offset: `.offset() + 0` changed to `.offset() - 0` and nothing else: the same int (#11193)
# return-code-unread: the generated RETURN-CODE shadow (GG_RETURN_CODE) declaration or image copy changed in a CICS case, where only runProgram / runBatch read it and a CICS task never enters either (#11612)
# standalone-entry: a mutant in runProgram() of a `call` case whose handleCall takes a USING item: a run with no caller has no COBOL run (#11664)
ATTACK_SETTLED = (
    "no-entry-path",
    "standalone-entry",
    "constant-unused",
    "solver-unreachable",
    "solver-unread",
    "solver-unobservable",
    "local-unread",
    "never-populated",
    "store-dominates-read",
    "subfield-unset",
    "zero-image-read",
    "zero-offset",
    "dead-after-throw",
    "flow-plumbing",
    "annotation-text",
    "inert-image",
    "map-length-scale",
    "goto-flag-bit",
    "return-area-cut",
    "eib-resp-unread",
    "eib-calen-unread",
    "return-code-unread",
    "caback-noop",
    "caback-after-end",
    "return-tail-deleted",
    "caback-commarea-unwritten",
    "refusal-text",
    "exception-ctor",
    "runtime-identical",  # #11193: a change cobolrt provably ignores (survivor_attack.py put_binary_layout, ...)
)
ATTACK_HELD = ("survived", *ATTACK_SETTLED)
# `unreachable` is about the program, never the tests: code a test does not call is a case or harness gap
TESTS_NOT_PROGRAM = re.compile(
    r"test runner|\bharness\b|equivalence (?:test|runner|proof)|no (?:current |existing )?(?:scenario|test)|"
    r"(?:scenario|test|proof|case)s? (?:do|does|did|can|could)(?:es)?(?:n't| not| never)|"
    r"(?:scenario|test|proof|case)s? (?:never|lacks?|has no|have no)|"
    r"never (?:called|driven|exercised|reached) by (?:the|a|any) (?:test|proof|case|scenario|runner)",
    re.I,
)
VAGUE_REASON = re.compile(r"sound technical|no observable|does(?: not|n't) (?:affect|matter)|cannot affect|no effect|"
                          r"identical (?:behaviou?r|statements?|output)|dead (?:code|logic|condition)", re.I)  # fmt: skip
MIN_REASON = 40  # characters: a reason names the field, the line and why
FILES = "service/*.java"  # the translated program(s); never the cobolrt runtime
# entry points the case's kind never calls: their mutants are out of scope (not sampled, not scored)
SCOPE = {"cics": ("runProgram", "runBatch", "dd"), "batch": ("runTask", "handleTransaction", "handleLink"),
         "call": ("runTask", "handleTransaction", "handleLink", "runBatch", "dd")}  # fmt: skip
ABOUT = ("#4628: mutation testing of each det port (tests/tools/mutation.py on `det_port.py run --translate-only`'s "
         "port, fast mode, seeded sample), written only by tests/tools/det_mutation.py. An entry is trusted only while "
         "its fingerprints match the tree; stale or missing is unknown. Survivors are accounted for in "
         "det_mutation_survivors/ (reviewed).")  # fmt: skip
SURVIVORS_ABOUT = ("#4628: each surviving det-port mutant stated `equivalent` or `unreachable`, with the Java change and "
                   "why it cannot alter observable behaviour; proposed in a PR, reviewed by the owner. A run that kills a "
                   "stated mutant fails (the claim was wrong). Ids are mutation.py's; before / after are the Java line.")  # fmt: skip


# ---- the det port and its fingerprints ------------------------------------------------------------------------------
def _java_sha(port: Path, runtime: bool) -> str:
    """sha256 over the det port's .java files (path \\0 bytes \\0, sorted), the cobolrt runtime's or the rest."""
    h = hashlib.sha256()
    for f in sorted(port.rglob("*.java")):
        rel = f.relative_to(port)
        if (rel.parts[0] == "cobolrt") == runtime:
            h.update(rel.as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def port_sha(port: Path) -> str:
    """The det port's translated program: what the mutants are cut from (`FILES`), without the cobolrt runtime."""
    return _java_sha(port, runtime=False)


def runtime_sha(port: Path) -> str:
    """The det port's copy of the cobolrt runtime."""
    return _java_sha(port, runtime=True)


def fingerprints(case: str) -> dict[str, Any]:
    """The case's inputs in the tree now, but `port` (the det port is not committed: `port_sha`): per input its
    sha256 and, for the harness / oracle / generator, the per-component fingerprints of what the case's target uses
    (evidence.py's, #4731)."""
    import evidence as ev  # (git-backed: only when a ledger is written / read)

    now = ev.compute_inputs(ev.equivalence_target(case))
    out = {name: {k: now[name][k] for k in ("sha256", "components") if k in now[name]} for name in INPUTS
           if name not in ("port", "survivors")}  # fmt: skip
    out["survivors"] = {"sha256": survivors_sha(case)}
    return out


def survivors_sha(case: str) -> str:
    """sha256 of the case's stated survivors (the reviewed list), canonical JSON: a hand edit moves it."""
    body = json.dumps(load_survivors(case=case).get(case, []), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _sha(v: Any) -> Any:
    return v.get("sha256") if isinstance(v, dict) else v


def _moved(entry: dict[str, Any], now: dict[str, Any], names: tuple[str, ...]) -> list[str]:
    """The `names` inputs whose fingerprint differs from the tree's. As for an evidence record (#4731), an input whose
    components the entry stores differs only when a component the case's target uses changed. An input the entry
    never recorded (a ledger older than the `survivors` fingerprint) is not counted."""
    import evidence as ev

    held = entry.get("inputs") or {}
    comps = entry.get("components") or {}
    out = []
    for n in names:
        if n not in held or held[n] == _sha(now.get(n)):
            continue
        cur = now.get(n)
        moved = (ev.component_changed({"components": comps[n]}, cur)
                 if n in comps and isinstance(cur, dict) else None)  # fmt: skip
        if moved is None or moved:
            out.append(n)
    return out


def sibling_moved(entry: dict[str, Any]) -> list[str]:
    """The sibling cases (#6166) whose case.json is not the one their recorded kills were judged on."""
    return [f"sibling:{n}" for n, s in sorted((entry.get("siblings") or {}).items())
            if s.get("case") != fingerprints(n)["case"]["sha256"]]  # fmt: skip


def stale(entry: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """The inputs that make the entry stale (#5862): a `BLOCKING` one (case, corpus, survivors list) whose fingerprint
    differs from the tree's, or `port` when `refresh` found the det port's bytes moved. The generator, harness and
    oracle alone never stale it (`drifted`): `refresh` compares the port's bytes, which is what they could change."""
    return _moved(entry, now, BLOCKING) + (["port"] if entry.get("port_moved") else []) + sibling_moved(entry)


def drifted(entry: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """The `INFO` inputs (generator, harness, oracle) that differ from the tree's: recorded, not staling (#5862)."""
    return _moved(entry, now, INFO)


def case_kind(case: str) -> str:
    return str(json.loads((CASES / case / "case.json").read_text(encoding="utf-8")).get("kind", "batch"))


def member_spans(text: str, names: tuple[str, ...]) -> list[tuple[int, int]]:
    """(first line, last line), 1-based, of each class member named in `names` (a method: its signature to its
    closing brace)."""
    import mutation as mu

    mask, _ = mu.code_mask(text)
    spans = []
    for m in re.finditer(r"(?m)^    (?:public|private|protected)[^;{=\n]*?\b(\w+)\(", text):
        if m.group(1) not in names:
            continue
        open_at = next((k for k in range(m.end(), len(text)) if mask[k] and text[k] == "{"), None)
        if open_at is None:
            continue
        depth, end = 0, None
        for k in range(open_at, len(text)):
            if not mask[k]:
                continue
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            if depth == 0:
                end = k
                break
        if end is not None:
            spans.append((text.count("\n", 0, m.start()) + 1, text.count("\n", 0, end) + 1))
    return spans


CALLEE_ENTRY_POINTS = ("runTask", "runProgram", "runBatch", "handleTransaction", "handleLink", "handleCall")
_OBJECT_PROVIDER_FIELD = re.compile(r"\bprivate\s+final\s+ObjectProvider<(\w+)>\s+(\w+);")
_GETOBJECT_CALL = re.compile(r"\b(\w+)\.getObject\(\)\.(\w+)\s*\(")
_PUBLIC_CLASS = re.compile(r"(?m)^public class (\w+)")


def callee_invoked_entry_points(texts: dict[str, str]) -> dict[str, set[str]]:
    """{callee class: entry points of CALLEE_ENTRY_POINTS another port file invokes on it via
    `<field>.getObject().<method>(...)`, `field`'s declared type being an `ObjectProvider<that class>` (#11610: a
    CALLed subprogram gets every Java-only entry point sampled today even when its one caller never uses it --
    CBSTM03A reaches CBSTM03B only through `handleCall`, so CBSTM03B's `runProgram` / `runBatch` are dead for that
    case). Only a FOREIGN file's call counts: a class calling itself (self-recursive CALL) never narrows its own
    entry points -- the harness's real entry for the case's own top-level program never shows up as a `.getObject()`
    call inside the port at all, so that stays governed by the case's own SCOPE alone."""
    own_class = {rel: m.group(1) for rel, text in texts.items() if (m := _PUBLIC_CLASS.search(text))}
    invoked: dict[str, set[str]] = {}
    for rel, text in texts.items():
        fields = {field: cls for cls, field in _OBJECT_PROVIDER_FIELD.findall(text)}  # declared in this file
        for m in _GETOBJECT_CALL.finditer(text):
            cls = fields.get(m.group(1))
            if cls and m.group(2) in CALLEE_ENTRY_POINTS and cls != own_class.get(rel):
                invoked.setdefault(cls, set()).add(m.group(2))
    return invoked


_DYNAMIC_LINK = re.compile(r'\btask\.link\(\s*(?!["\s])')
_DYNAMIC_XCTL = re.compile(r'\btask\.xctl\(\s*(?!["\s])')


def dispatched(texts: dict[str, str], root: str, services: dict[str, str], children: set[str]) -> set[str] | None:
    """The programs a CICS case can run, from its port's text (#11612), or None when that cannot be told. The harness
    runs `root` (runTask, so its XCTL is only recorded); it runs another program only through Programs.run, which a
    LINK (and the XCTLs inside it) and a RUN TRANSID child reach, or through a direct call of its service. `services`:
    {PROGRAM: service class name}; `texts`: {service class name: source}. Any mention of a program that is not an XCTL
    from a program nothing LINKed to keeps it."""
    seen: dict[str, bool] = {}  # program -> runs under a LINK, where its XCTL is followed
    queue = [(root, False)] + [(p, True) for p in children]
    while queue:
        program, linked = queue.pop()
        if program in seen and (seen[program] or not linked):
            continue
        seen[program] = linked
        text = texts.get(services.get(program, ""))
        if text is None or _DYNAMIC_LINK.search(text) or (linked and _DYNAMIC_XCTL.search(text)):
            return None
        if not linked:
            text = re.sub(r'\btask\.xctl\(\s*"[^"]*"', "task.xctl(", text)
        for other, cls in services.items():
            if other != program and (re.search(rf'"{re.escape(other)}\s*"|\b{cls}\b', text)):
                queue.append((other, True))
    return set(seen)


def never_dispatched(case: str, port: Path) -> dict[str, str]:
    """{port file: the case that judges it} for the case's other programs it can never dispatch (#11612): each is the
    own program of another case with a mutation ledger, which is where its code is judged."""
    import equivalence_cics as cics
    import equivalence_java as ej

    path = CASES / case / "case.json"
    spec = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    others = [str(x["program"]).upper() for x in spec.get("programs", [])]
    if spec.get("kind") != "cics" or not others:
        return {}
    root = str(spec["program"]).upper()
    services = {p: ej._service_class(p) for p in [root, *others]}
    files = {f.stem: f for f in port.glob(FILES)}
    texts = {name: f.read_text(encoding="utf-8") for name, f in files.items()}
    runs = dispatched(texts, root, services, set(cics.case_child_programs(spec).values()))
    if runs is None:
        return {}
    judged: dict[str, str] = {}
    for name in sorted(committed()):
        f = CASES / name / "case.json"
        other = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        if other.get("kind") == "cics" and other.get("corpus") == spec.get("corpus"):
            judged.setdefault(str(other.get("program", "")).upper(), name)
    return {
        files[services[p]].relative_to(port).as_posix(): judged[p]
        for p in others
        if p not in runs and p in judged and services[p] in files
    }


def method_spans(text: str, cls: str) -> list[tuple[int, int]]:
    """Every method's lines, the constructor apart: it and the field initializers run when the service is built."""
    import survivor_attack as sa

    return [span for name, spans in sa.methods(text).items() if name != cls for span in spans]


def scope_filter(kind: str, port: Path, case: str | None = None) -> Callable[[list[Any]], list[Any]]:
    """mutation.run's `select`: drops the mutants inside the entry points `kind` never calls, and (#11610) inside a
    called subprogram's entry points no other port file ever invokes, and (#11612) inside every method of a program
    `case` never dispatches."""
    texts = {f.relative_to(port).as_posix(): f.read_text(encoding="utf-8") for f in port.glob(FILES)}
    names = SCOPE.get(kind, ())
    spans = {rel: member_spans(text, names) for rel, text in texts.items()}
    invoked = callee_invoked_entry_points(texts)
    for rel, text in texts.items():
        cls_m = _PUBLIC_CLASS.search(text)
        used = invoked.get(cls_m.group(1)) if cls_m else None
        if used:  # a callee this port calls through only some of its entry points: the rest are dead for this case
            unused = tuple(n for n in CALLEE_ENTRY_POINTS if n not in used)
            spans[rel] = spans[rel] + member_spans(text, unused)
    for rel in never_dispatched(case, port) if case else ():
        spans[rel] = spans[rel] + method_spans(texts[rel], Path(rel).stem)

    def select(mutants: list[Any]) -> list[Any]:
        return [m for m in mutants if not any(a <= m.line <= b for a, b in spans.get(m.file, []))]

    return select


# ---- the ledgers -----------------------------------------------------------------------------------------------------
def _case_files(path: Path, case: str | None) -> list[Path]:
    """The per-case files a reader opens: `case`'s alone, or every case's. A question about one case must not read
    them all (#11750: that was most of a live evidence report build, and timed out a CI leg)."""
    if case is None:
        return sorted(path.glob("*.json")) if path.is_dir() else []
    f = path / f"{case}.json"
    return [f] if f.is_file() else []


def committed(path: Path | None = None, case: str | None = None) -> dict[str, dict[str, Any]]:
    """{case: ledger entry} as the files path/<CASE>.json have them (no receipts); with `case`, that case's alone."""
    out = {}
    for f in _case_files(path or LEDGER, case):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))["entry"]
        except (OSError, ValueError, KeyError, TypeError):  # an unreadable result reads as not measured
            print(f"det mutation: warning: {f.name} cannot be read: {f.stem} is not measured", file=sys.stderr)
    return out


def load(path: Path | None = None, case: str | None = None) -> dict[str, dict[str, Any]]:
    """`committed`, and for the repo's own ledger each matching receipt's fingerprints in place of the entry's."""
    ledger = committed(path, case)
    if path is None or path == LEDGER:
        return apply_receipts(ledger, load_receipts())
    return ledger


# ---- receipts (#8033) ------------------------------------------------------------------------------------------------
def claim_digest(entry: dict[str, Any]) -> str:
    """sha256 of what the entry claims: everything but the fingerprints (`inputs`, `components`)."""
    claim = {k: v for k, v in entry.items() if k not in ("inputs", "components")}
    return hashlib.sha256(json.dumps(claim, sort_keys=True).encode("utf-8")).hexdigest()


def receipt_applies(entry: dict[str, Any], receipt: dict[str, Any]) -> bool:
    """The receipt was taken for the entry's claim and its BLOCKING fingerprints are the entry's: a change that rewrote
    the entry leaves an older receipt describing nothing, and it is ignored."""
    held, inputs = entry.get("inputs") or {}, receipt.get("inputs")
    return (isinstance(inputs, dict) and receipt.get("claim") == claim_digest(entry)
            and all(inputs.get(n) == held.get(n) for n in BLOCKING))  # fmt: skip


def apply_receipts(ledger: dict[str, dict[str, Any]], receipts: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """`ledger` with each applicable receipt's fingerprints in place of the entry's."""
    out = {}
    for case, entry in ledger.items():
        r = receipts.get(case)
        if r and receipt_applies(entry, r):
            entry = {**entry, "inputs": r["inputs"], **({"components": r["components"]} if r.get("components") else {})}
        out[case] = entry
    return out


def load_receipts(path: Path | None = None) -> dict[str, dict[str, Any]]:
    """{case: receipt} from a receipts file; {} when there is none or it cannot be read (a reader then sees the
    committed entries)."""
    try:
        data = json.loads((path or RECEIPTS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cases = data.get("cases") if isinstance(data, dict) and data.get("format") == RECEIPTS_FORMAT else None
    return {c: r for c, r in cases.items() if isinstance(r, dict)} if isinstance(cases, dict) else {}


def write_receipts(receipts: dict[str, dict[str, Any]], path: Path | None = None) -> None:
    """Deterministic, so an unchanged set is an unchanged file (and `generated_branch.py publish` commits nothing)."""
    about = ("#8033: det-port mutation ledger receipts -- per case, the fingerprints its committed entry "
             "(tests/equivalence/det_mutation/) was last re-checked against with the same claim. Written by "
             "`det_mutation.py refresh --receipts` in Evidence Refresh; published to the `generated` branch.")  # fmt: skip
    body = {"format": RECEIPTS_FORMAT, "about": about, "cases": dict(sorted(receipts.items()))}
    (path or RECEIPTS).write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")


def merge_receipts(files: list[Path]) -> int:
    """The current receipts and each shard's `files`, the newest per case (`at`), into the receipts file; those the
    committed entries no longer need (they do not apply, or say what the entry says) are dropped."""
    best = load_receipts()
    for f in files:
        for case, r in load_receipts(f).items():
            if case not in best or str(r.get("at") or "") >= str(best[case].get("at") or ""):
                best[case] = r
    ledger = committed()
    kept = {c: r for c, r in best.items()
            if c in ledger and receipt_applies(ledger[c], r) and apply_receipts({c: ledger[c]}, {c: r})[c] != ledger[c]}  # fmt: skip
    write_receipts(kept)
    print(f"det mutation: {len(kept)} receipt(s) kept of {len(best)}, from {len(files)} file(s)")
    return 0


def _entries(path: Path, case: str | None = None) -> dict[str, list[dict[str, Any]]]:
    out = {}
    for f in _case_files(path, case):
        out[f.stem] = json.loads(f.read_text(encoding="utf-8"))["survivors"]
    return out


def load_auto(case: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """{case: machine-settled survivors}; an unreadable set is none (the case then reads lower, never an error)."""
    try:
        return _entries(AUTO, case)
    except (OSError, ValueError, KeyError, TypeError):
        print("det mutation: warning: the machine-settled verdicts cannot be read", file=sys.stderr)
        return {}


# ---- carrying a verdict to a re-keyed mutant ---------------------------------------------------------------------------
# A mutant's id hashes its line's text, its column (indentation included) and which copy of an identical line it is, so
# the same change to the same line gets a new id when the translator indents it or adds a line like it, and its verdict
# stops applying. Over 2026-10-18..12-22, 2,132 of 6,997 orphaned accounted verdicts had a survivor with the identical
# line before / after; a match that was also the only one never disagreed with a later restatement (1,775 of 1,775).
CARRIABLE = ("equivalent", "unreachable")  # `undefined-by-ibm` is ruled per mutant id; a gap is open work
_METHOD = re.compile(r"^\s*(?:(?:public|private|protected|static|final|synchronized)\s+)*(?:[\w<>\[\].,]+\s+)?(\w+)"
                     r"\s*\([^;]*\)\s*(?:throws [\w., ]+)?\{")  # fmt: skip
_NOT_A_METHOD = {"if", "for", "while", "switch", "catch", "synchronized"}


def method_lines(text: str) -> list[str]:
    """For each line of a Java file, the method it is in (the last one declared at or above it; "" before the first)."""
    out, cur = [], ""
    for line in text.splitlines():
        m = _METHOD.match(line)
        if m and m.group(1) not in _NOT_A_METHOD:
            cur = m.group(1)
        out.append(cur)
    return out


def stamp_sites(entry: dict[str, Any], mutants: list[Any], port: Path) -> dict[str, Any]:
    """Each survivor's `method`, and `twins`: how many mutants of the port make the same change to the same line in
    that method (1: the line names the site). A survivor the port does not have keeps what it had."""
    methods = {f: method_lines((port / f).read_text(encoding="utf-8")) for f in {m.file for m in mutants}}

    def site(m: Any) -> tuple[str, ...]:
        return (m.file, methods[m.file][m.line - 1], m.op, m.before.strip(), m.after.strip())

    count = collections.Counter(site(m) for m in mutants)
    now = {m.id: m for m in mutants}
    for s in entry.get("survived", []):
        if m := now.get(s["id"]):
            s["method"], s["twins"] = site(m)[1], count[site(m)]
    return entry


def _site(s: dict[str, Any]) -> tuple[Any, ...]:
    return (s.get("file"), s.get("method"), s.get("op"), s["before"].strip(), s["after"].strip())


def carried(old: dict[str, Any], new: dict[str, Any], stated_by_id: dict[str, dict[str, Any]],
            notes: set[str]) -> list[dict[str, Any]]:  # fmt: skip
    """The verdicts of `old`'s survivors that move to a new id in `new`. Only when nothing is in doubt: the old id is
    gone, the new one was never judged and has no verdict, both sites are the only one of their kind in their port
    (`twins` 1) with the same file, method, operator and line before / after, and the verdict is in CARRIABLE and was
    stated for that very line. An entry from before `twins` carries nothing."""
    judged_before = _judged(old) | set((old.get("every") or "").split())
    still = _judged(new) | set((new.get("every") or "").split())
    gone = {_site(s): s for s in old.get("survived", []) if s.get("twins") == 1 and s["id"] not in still}
    out = []
    for s in new.get("survived", []):
        was = gone.get(_site(s))
        if s.get("twins") != 1 or s["id"] in judged_before or s["id"] in stated_by_id or was is None:
            continue
        e = stated_by_id.get(was["id"])
        if (
            not e
            or e.get("verdict") not in CARRIABLE
            or (e.get("before"), e.get("after")) != (was["before"], was["after"])
        ):
            continue
        root = e.get("carried_from", e["id"])
        out.append({**e, "id": s["id"], "line": s["line"], "before": s["before"], "after": s["after"],
                    "carried_from": root, "carried_note": e.get("carried_note", root in notes)})  # fmt: skip
    return out


def carry(case: str, old: dict[str, Any] | None, new: dict[str, Any]) -> int:
    """Write `carried`'s verdicts beside the runs (AUTO, published with them; never into the notes). How many."""
    if not old:
        return 0
    notes = {e["id"] for e in _entries(SURVIVORS, case).get(case, [])}
    moved = carried(old, new, stated(case, load_survivors(case=case)), notes)
    if moved:
        live = {s["id"] for s in new.get("survived", [])}
        auto = {e["id"]: e for e in load_auto(case).get(case, []) if e["id"] in live}
        auto.update({e["id"]: e for e in moved})
        write_survivors(case, sorted(auto.values(), key=lambda e: (e["line"], e["id"])), AUTO)
        print(f"{case}: {len(moved)} verdict(s) carried to a re-keyed mutant on the same line")
    return len(moved)


def _stands(e: dict[str, Any], notes: dict[str, dict[str, Any]]) -> bool:
    """A verdict carried from a note stands only while that note does: removing or changing the note takes it along."""
    if not e.get("carried_note"):
        return True
    note = notes.get(str(e.get("carried_from")))
    return bool(note) and all(note.get(k) == e.get(k) for k in ("verdict", "before", "after"))


def load_survivors(path: Path | None = None, case: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """{case: stated survivors}, from path/<CASE>.json (with `case`, that case's alone);
    for the repo's own notes, the machine-settled verdicts too (a note about the same mutant wins)."""
    path = path or SURVIVORS
    out = _entries(path, case)
    if path == SURVIVORS:
        for name, entries in load_auto(case).items():
            noted = {e.get("id"): e for e in out.get(name, [])}
            out[name] = [*out.get(name, []), *(e for e in entries if e.get("id") not in noted and _stands(e, noted))]
    return out


def write(case: str, entry: dict[str, Any], path: Path = LEDGER) -> None:
    """The case's ledger entry, as path/<CASE>.json."""
    path.mkdir(parents=True, exist_ok=True)
    body = {"format": FORMAT, "issue": "#4628", "about": ABOUT, "case": case, "entry": entry}
    dest = path / f"{case}.json"
    tmp = path / f".{case}.{threading.get_ident()}.tmp"
    tmp.write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    tmp.replace(dest)


def write_survivors(case: str, entries: list[dict[str, Any]], path: Path = SURVIVORS) -> None:
    """The case's reviewed survivors, as path/<CASE>.json (removed when none is left). A machine-settled verdict that
    `load_survivors` merged in is not written back into the notes."""
    f = path / f"{case}.json"
    if path == SURVIVORS:
        machine = load_auto(case).get(case, [])
        entries = [e for e in entries if e not in machine]
    if not entries:
        f.unlink(missing_ok=True)
        return
    path.mkdir(parents=True, exist_ok=True)
    body = {"format": SURVIVORS_FORMAT, "issue": "#4628", "about": SURVIVORS_ABOUT, "verdicts": VERDICTS,
            "case": case, "survivors": entries}  # fmt: skip
    f.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def stated(case: str, survivors: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, dict[str, Any]]:
    """The case's stated survivors, by mutant id."""
    return {e["id"]: e for e in (load_survivors(case=case) if survivors is None else survivors).get(case, [])}


def entry_from_run(case: str, run: dict[str, Any], port: Path, out_of_scope: int) -> dict[str, Any]:
    """A ledger entry from mutation.py's mutation.json (`run`) for the det port `port`."""
    import evidence as ev

    results = run["results"]
    now = fingerprints(case)
    by = {v: [r for r in results if r["verdict"] == v] for v in ("killed", "timeout", "survived", "stillborn",
                                                                  "error", "pending")}  # fmt: skip
    return {
        "program": run.get("program"),
        "commit": ev.harness_commit(),
        "date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "mode": run.get("mode"),
        "seed": run.get("seed"),
        "mutants": run["mutants"],
        "out_of_scope": out_of_scope,
        "chosen": run["chosen"],
        "coverage": run.get("coverage"),
        # the run's own cost (the sum over its mutants): the nightly budget plans a re-run by it, not by a flat rate
        "mutant_seconds": sum(int(r.get("seconds") or 0) for r in results),
        "counts": {v: len(rs) for v, rs in by.items()},
        "killed": sorted(r["id"] for r in by["killed"] + by["timeout"]),
        "stillborn": sorted(r["id"] for r in by["stillborn"]),
        "survived": [{k: r[k] for k in ("id", "op", "file", "line", "before", "after")} for r in by["survived"]],
        "inputs": {"port": port_sha(port), "runtime": runtime_sha(port), **{n: v["sha256"] for n, v in now.items()}},
        "components": {n: v["components"] for n, v in now.items() if "components" in v},
    }


def refuted(case: str, entry: dict[str, Any], survivors: dict[str, list[dict[str, Any]]] | None = None) -> list[str]:
    """The stated `equivalent` / `unreachable` mutants of `case` the entry's run killed: wrong claims. (A killed
    `case-gap` / `harness-gap` entry is the gap closed: its entry is simply removed.)"""
    entry = apply_outside(case, entry)
    killed = {*entry.get("killed", []), *entry.get("outside_killed", [])}
    return sorted(i for i, e in stated(case, survivors).items() if i in killed and e.get("verdict") in ACCOUNTED)


def orphaned(case: str, entry: dict[str, Any], survivors: dict[str, list[dict[str, Any]]] | None = None
             ) -> list[str]:  # fmt: skip
    """The `harness-gap` / `case-gap` entries of `case` that no run still measures: their mutant is neither a live
    survivor of the entry nor one it killed (owner ruling 2026-12-21, #11662).

    A ledger is a superset of the entry's survivors and nothing drops an entry when its mutant leaves the sample, so
    `account` -- which walks the entry's `survived` -- never reads these. That let a case reach L5 holding a named,
    open gap whose weakness nothing had re-checked: the port moved, the mutation site changed id, and the gap went
    quiet instead of being closed. Each one is resolved by deleting the entry (the gap really is closed) or by
    re-triaging it against today's port; until then the case is not L5.

    A gap entry whose mutant the entry *killed* is not orphaned: the kill is the evidence that the gap closed. Its
    entry is stale bookkeeping to delete (see `refuted`'s note), and `tests/tools/l5_gap_report.py` lists those."""
    entry = apply_outside(case, entry)
    live = {s["id"] for s in entry.get("survived", [])}
    killed = {*entry.get("killed", []), *entry.get("outside_killed", [])}
    return sorted(
        i for i, e in stated(case, survivors).items() if e.get("verdict") in GAPS and i not in live and i not in killed
    )


def account(case: str, entry: dict[str, Any], survivors: dict[str, list[dict[str, Any]]] | None = None
            ) -> tuple[list[str], list[str]]:  # fmt: skip
    """(accounted, unaccounted) survivor ids of the entry: a survivor is accounted for by a stated `equivalent` /
    `unreachable` entry with its id and the same Java line before / after (a `harness-gap` / `case-gap` entry is
    triaged, not accounted for)."""
    st = stated(case, survivors)
    entry = apply_outside(case, entry)
    ok, open_ = [], []
    for s in entry.get("survived", []):
        e = st.get(s["id"])
        same = e and e.get("before") == s["before"] and e.get("after") == s["after"]
        (ok if same and e["verdict"] in ACCOUNTED else open_).append(s["id"])
    return ok, open_


# Evidence policy section 14: what an L5 sample takes of every unit of code (a method, or a class's fields)
L5_DENSITY, L5_FLOOR = 0.1, 5


def ran_all(entry: dict[str, Any]) -> bool:
    """Every mutant in scope was run: no sample."""
    return bool(entry.get("mutants")) and (entry.get("chosen") or 0) >= entry["mutants"]


def follows_the_code(entry: dict[str, Any]) -> bool:
    """The entry's run is enough for L5 as section 14 defines it: every mutant, or a sample of every unit of code. An
    entry without `sampling` is the older sampler's: a flat number, so a large program had whole methods with none."""
    s = entry.get("sampling") or {}
    return ran_all(entry) or ((s.get("density") or 0) >= L5_DENSITY and (s.get("floor") or 0) >= L5_FLOOR)


def summary(case: str, entry: dict[str, Any], survivors: dict[str, list[dict[str, Any]]] | None = None
            ) -> dict[str, Any]:  # fmt: skip
    entry = apply_outside(case, entry)
    by_test = {r.get("id"): r.get("test") for r in outside_records(case)}
    out_kills = [f"{i} ({by_test.get(i)})" for i in entry.get("outside_killed", [])]
    c = entry["counts"]
    caught = c.get("killed", 0) + c.get("timeout", 0)
    survived = c.get("survived", 0)
    ok, open_ = account(case, entry, survivors)
    judged = caught + survived
    st = stated(case, survivors)
    und = [f"{i} ({st[i]['undefined']['item']}: {st[i]['undefined']['input']})" for i in ok
           if st[i]["verdict"] == UNDEFINED and isinstance(st[i].get("undefined"), dict)]  # fmt: skip
    orph = orphaned(case, entry, survivors)
    lost = list(entry.get("lost_kills") or [])  # sibling kills a refresh found no longer die (`run` clears them)
    l5 = bool(judged) and not open_ and not c.get("pending") and not c.get("error") and not orph and not lost
    return {"case": case, "program": entry.get("program"), "score": round(caught / judged, 4) if judged else None,
            "killed": caught, "survived": survived, "stillborn": c.get("stillborn", 0), "error": c.get("error", 0),
            "pending": c.get("pending", 0), "accounted": len(ok), "unaccounted": len(open_),
            "chosen": entry.get("chosen"), "mutants": entry.get("mutants"), "seed": entry.get("seed"),
            "refuted": refuted(case, entry, survivors), "orphaned_gaps": orph,
            **({"undefined_by_ibm": und} if und else {}), **({"lost_kills": lost} if lost else {}),
            **({"outside_kills": out_kills} if out_kills else {}),
            "l5": l5, "l6": l5 and ran_all(entry), "old_rule": not follows_the_code(entry)}  # fmt: skip


def measured(case: str, program: str | None = None) -> dict[str, Any] | None:
    """The case's det-port mutation result, fresh or stale, or None (no entry, or the entry is another program's):
    `summary`'s keys plus `current` (every fingerprint matches the tree) and `stale_inputs` (the ones that moved;
    ["unknown"] when the fingerprints cannot be computed); `drifted` (only when non-empty) lists the generator /
    harness / oracle inputs that differ from the tree, which do not stale it (#5862)."""
    entry = load(case=case).get(case)
    if not entry or not (CASES / case / "case.json").is_file():
        return None
    if program and entry.get("program") and str(entry["program"]).upper() != program.upper():
        return None
    info: list[str] = []
    try:
        now = fingerprints(case)
        moved, info = stale(entry, now), drifted(entry, now)
    except (RuntimeError, KeyError, OSError):
        moved = ["unknown"]
    return {**summary(case, entry), "current": not moved, "stale_inputs": moved, **({"drifted": info} if info else {})}


def status(case: str, program: str | None = None) -> dict[str, Any] | None:
    """The evidence report's L5 hook (#4603): the case's det-port mutation result while its ledger entry is fresh
    (the case, corpus and survivors list unchanged and the port not found moved; #5862), else None (missing, stale, or for another program). Keys: score (caught / judged, 0-1), killed (killed +
    timeout), survived, stillborn, accounted / unaccounted (survivors with / without a reviewed verdict), chosen /
    mutants / seed (the sample), refuted (stated mutants the run killed), orphaned_gaps (gap entries no run still
    measures, #11662), and l5: every survivor accounted for, no error, no refuted claim, no orphaned gap."""
    s = measured(case, program)
    return s if s and s["current"] else None


def describe(s: dict[str, Any] | None) -> str:
    """One line for a report: the raw score beside the accounting (the owner's rule: the raw score always shows). A
    stale result (`measured`'s) is shown as the last measurement, marked stale."""
    if s is None:
        return "not measured (no det_mutation/ entry)"
    score = f"{100 * s['score']:.0f}%" if s["score"] is not None else "n/a"
    acc = (f"every survivor accounted for ({s['accounted']})" if s["l5"]
           else f"{s['unaccounted']} of {s['survived']} survivors unaccounted"
           + (f", {len(s['refuted'])} stated claims refuted" if s["refuted"] else "")
           + (f", {len(s['orphaned_gaps'])} gap entries no run still measures (#11662: delete or re-triage them)"
              if s.get("orphaned_gaps") else "")
           + (f", {len(s['lost_kills'])} sibling kills no longer die (re-run the case)"
              if s.get("lost_kills") else ""))  # fmt: skip
    if s.get("undefined_by_ibm"):
        acc += (f", of which {len(s['undefined_by_ibm'])} undefined by IBM (owner rulings 2026-11-03, 2026-12-15, 2026-12-17, 2026-12-21, 2026-12-22, 2026-12-29, 2026-12-31; not killed, "
                f"not equivalent): {'; '.join(s['undefined_by_ibm'])}")  # fmt: skip
    if s.get("outside_kills"):
        acc += f"; killed by a proof outside the case run: {'; '.join(s['outside_kills'])}"
    line = (f"raw {score} ({s['killed']}/{s['killed'] + s['survived']} caught; {s['chosen']} of {s['mutants']} "
            f"mutants, seed {s['seed']}{', old rule' if s['l5'] and s.get('old_rule') else ''}); {acc}")  # fmt: skip
    if s.get("current") is False:
        line = f"stale ({', '.join(s['stale_inputs'])} moved), last measured: {line}"
    elif s.get("drifted"):
        line += f" (recorded {', '.join(s['drifted'])} differ from the tree; the port's bytes are checked by refresh)"
    return line


# ---- kills proven outside the case run (#11193) -----------------------------------------------------------------------
def outside_records(case: str) -> list[dict[str, Any]]:
    """The case's recorded outside kills; none when the file is missing or unreadable."""
    try:
        body = json.loads((OUTSIDE / f"{case}.json").read_text(encoding="utf-8"))
        if body.get("format") != OUTSIDE_FORMAT or body.get("case") != case:
            return []
        return [r for r in body.get("kills", []) if isinstance(r, dict)]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def is_the_edit(test: Path, before: str, after: str) -> bool:
    """The test's mutant is this one: replacing its DEFAULT by its MUTANT turns the line `before` into `after`."""
    const = {}
    for node in ast.parse(test.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            const.update({t.id: node.value.value for t in node.targets if isinstance(t, ast.Name)})
    old, new = const.get("DEFAULT"), const.get("MUTANT")
    if not isinstance(old, str) or not isinstance(new, str) or not old or old == new:
        return False
    return before.count(old) == 1 and before.replace(old, new) == after


def outside_stale(case: str, record: dict[str, Any], entry: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """Why the record does not count for the run `entry` against the tree `now` (empty: it counts). It is held to what a
    kill of the run is (the case, the corpus, the port's bytes) and to the test that showed it."""
    missing = [f for f in OUTSIDE_FIELDS if record.get(f) in (None, "", [])]
    if missing:
        return [f"lacks {', '.join(missing)}"]
    proof = OUTSIDE_PROOFS.get(record["test"])
    if proof is None or proof[0] != case:
        return ["test not registered for the case"]
    test = REPO / record["test"]
    if not test.is_file() or _digest(test) != record["test_sha"]:
        return ["test"]
    if any(n not in record["inputs"] for n in BLOCKING):
        return [f"lacks the {' / '.join(BLOCKING)} fingerprints"]
    out = _moved(record, now, BLOCKING)
    if entry.get("port_moved") or entry.get("inputs", {}).get("port") != record["port"]:
        out.append("port")
    if record["id"] not in str(entry.get("every") or "").split():
        out.append("no such mutant in the run's port")
    if not is_the_edit(test, record["before"], record["after"]):
        out.append("not the test's mutant")
    return out


def apply_outside(case: str, entry: dict[str, Any]) -> dict[str, Any]:
    """`entry` with the case's current outside kills read as kills (a copy; the run itself is never rewritten): a live
    survivor moves to `killed`, and `outside_killed` names them all, sampled or not. Anything that cannot be checked
    counts nothing."""
    records = outside_records(case)
    if not records:
        return entry
    try:
        now = fingerprints(case)
    except (RuntimeError, KeyError, OSError):
        return entry
    out = json.loads(json.dumps(entry))  # (a copy)
    covered = set()
    for r in records:
        try:
            if outside_stale(case, r, entry, now):
                continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError):
            continue
        live = [s for s in out.get("survived", []) if s["id"] == r["id"]]
        if r["id"] in out.get("stillborn", []) or any(
            (s["before"], s["after"]) != (r["before"], r["after"]) for s in live
        ):
            continue
        covered.add(r["id"])
        if live:
            out["survived"] = [s for s in out["survived"] if s["id"] != r["id"]]
            out["killed"] = sorted({*out.get("killed", []), r["id"]})
            out["counts"]["survived"] -= 1
            out["counts"]["killed"] = out["counts"].get("killed", 0) + 1
    if covered:
        out["outside_killed"] = sorted(covered)
    return out


def problems_in_outside() -> list[str]:
    """What is wrong with the committed records' form (a stale one is not wrong: it just does not count)."""
    out = []
    for f in sorted(OUTSIDE.glob("*.json")):
        case = f.stem
        records = outside_records(case)
        if not records or not (CASES / case / "case.json").is_file():
            out.append(f"det mutation outside: {f.name}: not a {OUTSIDE_FORMAT} file of an existing case with kills")
        for r in records:
            missing = [k for k in OUTSIDE_FIELDS if r.get(k) in (None, "", [])]
            if missing:
                out.append(f"det mutation outside: {case}: {r.get('id')} lacks {', '.join(missing)}")
            elif OUTSIDE_PROOFS.get(r["test"], ("",))[0] != case:
                out.append(
                    f"det mutation outside: {case}: {r['id']}: {r['test']} is not a registered proof of the case"
                )
    return out


def passed_tests(report: Path, expected: int) -> list[str] | None:
    """The names of the tests in a junit report when exactly `expected` ran and every one passed, else None (a skip is
    not a pass)."""
    try:
        cases = list(ElementTree.parse(report).getroot().iter("testcase"))  # noqa: S314 -- pytest wrote it, just now
    except (OSError, ElementTree.ParseError):
        return None
    if len(cases) != expected or any(c.find(t) is not None for c in cases for t in ("failure", "error", "skipped")):
        return None
    return sorted(c.get("name", "") for c in cases)


def outside(case: str, mutant: str, test: str, work: Path) -> int:
    """Run the registered proof `test` and record that it kills `mutant`; 1, and nothing recorded, unless every check
    holds."""
    import evidence as ev
    import mutation as mu

    def refuse(why: str) -> int:
        print(f"{case}: {mutant}: not recorded: {why}")
        return 1

    proof = OUTSIDE_PROOFS.get(test)
    path = REPO / test
    if proof is None or proof[0] != case or not path.is_file():
        return refuse(f"{test} is not a registered proof of this case in the tree")
    _, variable, expected = proof
    sha, before = _digest(path), fingerprints(case)
    port = _run_translate([case], work, 1) / case / "port"
    if not port.is_dir():
        return refuse("no det port (the translation failed)")
    every = scope_filter(case_kind(case), port, case)(mu.all_mutants(port, set(mu.OPERATORS), FILES))
    found = next((m for m in every if m.id == mutant), None)
    if found is None:
        return refuse("no such mutant in today's port")
    if not is_the_edit(path, found.before, found.after):
        return refuse(f"the test does not make this edit: {found.before!r} -> {found.after!r}")
    report = work / "outside.xml"
    report.unlink(missing_ok=True)
    env = {**os.environ, variable: "1", "PYTHONPATH": str(REPO)}
    argv = [sys.executable, "-m", "pytest", "-s", "-q", "-p", "no:cacheprovider", test, f"--junitxml={report}"]
    start = time.monotonic()
    rc = subprocess.run(argv, cwd=REPO, env=env, check=False).returncode  # noqa: S603
    passed = passed_tests(report, expected)
    if rc or passed is None:
        return refuse(f"the run did not pass all {expected} tests (exit {rc}; a skipped test is not a pass)")
    now = fingerprints(case)
    if _digest(path) != sha or any(now[n]["sha256"] != before[n]["sha256"] for n in BLOCKING):
        return refuse("the test or the case changed during the run")
    record = {
        **{k: getattr(found, k) for k in ("id", "op", "line", "before", "after")},
        "test": test,
        "test_sha": sha,
        "port": port_sha(port),
        "runtime": runtime_sha(port),
        "inputs": {n: v["sha256"] for n, v in now.items()},
        "components": {n: v["components"] for n, v in now.items() if "components" in v},
        "passed": passed,
        "seconds": int(time.monotonic() - start),
        "commit": ev.harness_commit(),
        "date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
    }
    kills = sorted([r for r in outside_records(case) if r.get("id") != mutant] + [record], key=lambda r: r["id"])
    OUTSIDE.mkdir(parents=True, exist_ok=True)
    body = {"format": OUTSIDE_FORMAT, "issue": "#11193", "case": case, "kills": kills}
    (OUTSIDE / f"{case}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    print(f"{case}: {mutant}: killed by {test}, recorded")
    return 0


# ---- the checks ------------------------------------------------------------------------------------------------------
def _tracked(path: Path) -> bool:
    return subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", str(path)],  # noqa: S603, S607
                          capture_output=True, check=False).returncode == 0  # fmt: skip


def problems_in_survivors(survivors: dict[str, list[dict[str, Any]]]) -> list[str]:
    out = []
    for case, entries in sorted(survivors.items()):
        if not (CASES / case / "case.json").is_file():
            out.append(f"det mutation survivors: {case}: no such case")
        seen = set()
        for e in entries:
            missing = [
                f for f in ("id", "op", "line", "before", "after", "verdict", "reason") if e.get(f) in (None, "")
            ]
            if missing:
                out.append(f"det mutation survivors: {case}: an entry lacks {', '.join(missing)}: {e.get('id')}")
                continue
            if e["verdict"] not in VERDICTS:
                out.append(f"det mutation survivors: {case}: {e['id']}: unknown verdict {e['verdict']!r}")
            if e["verdict"] == UNDEFINED:
                u = e.get("undefined")
                if not isinstance(u, dict) or not all(str(u.get(k) or "").strip() for k in ("item", "input")):
                    out.append(f"det mutation survivors: {case}: {e['id']}: `{UNDEFINED}` needs undefined.item and "
                               "undefined.input (the item and the non-digit or over-long input that kills it)")  # fmt: skip
            if e["id"] in seen:
                out.append(f"det mutation survivors: {case}: {e['id']} listed twice")
            seen.add(e["id"])
    return out


def check(ledger: dict[str, dict[str, Any]] | None = None, survivors: dict[str, list[dict[str, Any]]] | None = None,
          tracked: bool = True) -> tuple[list[str], list[str]]:  # fmt: skip
    """(problems, warnings). A problem is in what main holds: a note's form, a note for a case that is not there, a note
    file git does not track. What the latest run says about a note (killed, not judged, another Java line) only warns:
    the run is not on main and moves with the translator."""
    ledger = load() if ledger is None else ledger
    survivors = load_survivors() if survivors is None else survivors
    problems: list[str] = []
    warnings: list[str] = []
    if tracked:
        files = sorted(SURVIVORS.glob("*.json"))
        problems += [f"det mutation: {f.relative_to(REPO)} is not a committed file (git-ignored?)" for f in files
                     if not _tracked(f)]  # fmt: skip
    problems += problems_in_survivors(survivors) + problems_in_outside()
    if tracked:
        problems += [f"det mutation: {f.relative_to(REPO)} is not a committed file (git-ignored?)"
                     for f in sorted(OUTSIDE.glob("*.json")) if not _tracked(f)]  # fmt: skip
    for case in sorted(ledger):
        if not (CASES / case / "case.json").is_file():
            warnings.append(f"det mutation: {case}: measured, but no such case any more")
    for case, entries in sorted(survivors.items()):
        entry = ledger.get(case)
        if entry is None:
            warnings.append(f"det mutation survivors: {case}: stated, but no run in the ledger")
            continue
        for i in refuted(case, entry, survivors):
            warnings.append(f"det mutation survivors: {case}: {i} is stated {stated(case, survivors)[i]['verdict']}, "
                            f"but the run killed it: the claim is wrong -- remove the note")  # fmt: skip
        judged = {s["id"]: s for s in entry.get("survived", [])}
        covered = set(apply_outside(case, entry).get("outside_killed", []))
        for e in entries:
            if e["id"] in covered:  # (keep the note: it is what holds the case down if the record goes stale)
                continue
            s = judged.get(e["id"])
            if s is None and e["id"] in entry.get("killed", []) and e.get("verdict") not in ACCOUNTED:
                warnings.append(f"det mutation survivors: {case}: {e['id']} ({e['verdict']}) is killed now: drop it")
            elif s is None and e["id"] not in entry.get("killed", []):
                warnings.append(f"det mutation survivors: {case}: {e['id']} not judged by the ledger's run")
            elif s is not None and (s["before"], s["after"]) != (e.get("before"), e.get("after")):
                warnings.append(f"det mutation survivors: {case}: {e['id']}: the stated line differs from the run's")
    for case in sorted(f.stem for f in OUTSIDE.glob("*.json")):
        if case in ledger:
            covered = set(apply_outside(case, ledger[case]).get("outside_killed", []))
            warnings += [f"det mutation outside: {case}: {r.get('id')} does not count now: re-run `outside`"
                         for r in outside_records(case) if r.get("id") not in covered]  # fmt: skip
    return problems, warnings


# ---- running ---------------------------------------------------------------------------------------------------------
def translate(cases: list[str], work: Path) -> Path:
    """The det ports of `cases`, translated by this checkout (det_port.py run --translate-only) under work/det."""
    return _translate_impl(cases, work, _default_jobs())


_ORIGINAL_TRANSLATE = translate


def _translate_impl(cases: list[str], work: Path, jobs: int) -> Path:
    det = work / "det"
    argv = [sys.executable, str(TOOLS / "det_port.py"), "run", *cases, "--translate-only", "--jobs", str(jobs),
            "--work", str(det)]  # fmt: skip
    subprocess.run(argv, cwd=REPO, check=True)  # noqa: S603
    return det


def _run_translate(cases: list[str], work: Path, jobs: int) -> Path:
    return _translate_impl(cases, work, jobs) if translate is _ORIGINAL_TRANSLATE else translate(cases, work)


def code_units(port: Path) -> Callable[[Any], str]:
    """The unit of code a mutant is in: its file and method, or `<fields>` outside every method."""
    import survivor_attack as sa

    spans = {f.relative_to(port).as_posix(): sa.methods(f.read_text(encoding="utf-8")) for f in port.glob(FILES)}
    return lambda m: f"{m.file}:{sa.enclosing(spans[m.file], m.line) or '<fields>'}"


def by_code(port: Path, sampling: dict[str, Any], seed: int) -> Callable[[list[Any]], list[Any]]:
    import mutation as mu

    unit = code_units(port)
    return lambda every: mu.sample_by_code(every, unit, sampling["density"], sampling["floor"], seed)


def record(case: str, run_dir: Path, port: Path, sampling: dict[str, Any] | None = None) -> int:
    """Write the case's ledger entry from a mutation.py run directory; 1 when the run killed a stated mutant."""
    import mutation as mu

    run = json.loads((run_dir / "mutation.json").read_text(encoding="utf-8"))
    if why := all_killed_reason(run["results"]):
        print(f"{case}: not recorded: {why}")
        return 1
    every = mu.all_mutants(port, set(mu.OPERATORS), FILES)
    in_scope = scope_filter(case_kind(case), port, case)(every)
    entry = {
        **entry_from_run(case, run, port, len(every) - len(in_scope)),
        "every": " ".join(sorted(m.id for m in in_scope)),
        **({"sampling": sampling} if sampling else {}),
    }
    import tempfile

    try:
        import fcntl  # (POSIX; two runs recording at once must not lose an entry)
    except ImportError:  # Windows: no concurrent runs there, write unlocked
        fcntl = None
    with (Path(tempfile.gettempdir()) / "gitgalaxy-det-mutation.lock").open("w") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        stamp_sites(entry, every, port)
        old = committed().get(case)
        write(case, entry)
        carry(case, old, entry)
    s = summary(case, entry)
    print(_row(s))
    for i in s["refuted"]:
        print(f"{case}: warning: {i} is stated {stated(case)[i]['verdict']} but this run killed it: the claim is wrong")
    return 0


def run(cases: list[str], work: Path, sample: int | None, seed: int, jobs: int, full: bool,
        case_jobs: int = 1, sampling: dict[str, Any] | None = None) -> int:  # fmt: skip
    """`sampling`: {"density", "floor"} of a sample that follows the code; `sample` is then not read."""
    import mutation as mu

    det = _run_translate(cases, work, max(jobs, case_jobs))

    def _run_one(case: str) -> int:
        port = det / case / "port"
        if not port.is_dir():
            print(f"{case}: no det port (translation failed: see {det / 'summary.json'})")
            return 1
        try:
            mu.run(case, work / case, jobs, sample, seed, set(mu.OPERATORS), None, False, full, port=port,
                   files=FILES, select=scope_filter(case_kind(case), port, case), one_jvm=not full,
                   **({"choose": by_code(port, sampling, seed)} if sampling else {}))  # fmt: skip
        except SystemExit as e:  # the det port is not proven: nothing to measure; the batch goes on
            print(f"{case}: {e}")
            return 1
        return record(case, work / case, port, *([sampling] if sampling else []))

    if case_jobs <= 1 or len(cases) <= 1:
        rc = 0
        for case in cases:
            rc |= _run_one(case)
        return rc
    rc = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(case_jobs, len(cases))) as pool:
        for res in pool.map(_run_one, cases):
            rc |= res
    return rc


def apply_sibling(case: str, sib: str, results: list[dict[str, Any]]) -> int:
    """Record a sibling run's verdicts (mutation.py results for the case's survivors, judged on `sib`'s case.json
    against the case's det port): the kills leave `survived`, the entry notes them under `siblings`, and their stated
    verdicts are dropped. 1 when the run killed nothing, or a survivor was not judged."""
    entry = load(case=case)[case]
    merged = merge_survivors(entry, results)
    if merged is None:
        print(f"{case}: the sibling run did not judge every survivor with the same line: re-run the case")
        return 1
    before = {s["id"] for s in entry["survived"]}
    killed = sorted(before - {s["id"] for s in merged["survived"]})
    siblings = merged.setdefault("siblings", {})
    siblings[sib] = {"case": fingerprints(sib)["case"]["sha256"], "ran": len(before), "killed": killed,
                     "date": datetime.datetime.now(datetime.timezone.utc).date().isoformat()}  # fmt: skip
    write(case, merged)
    mine = [e for e in load_survivors(case=case).get(case, []) if e["id"] not in killed]
    write_survivors(case, mine)
    merged["inputs"]["survivors"] = survivors_sha(case)
    write(case, merged)
    print(f"{case}: {sib} ran {len(before)} survivors, killed {len(killed)}: {' '.join(killed) or '-'}")
    print(_row(summary(case, merged)))
    return 0 if killed else 1


def pad_unreached(case: str, results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """A sibling of another kind never runs the entry points its kind leaves out of scope (a `call` case drops `dd` and
    `runBatch`): a survivor there was not judged, so it stays a survivor (#11193). Returns the results padded with a
    `survived` row per such survivor, and how many."""
    got = {r["id"] for r in results}
    miss = [s for s in (load(case=case).get(case) or {}).get("survived", []) if s["id"] not in got]
    return results + [{**s, "verdict": "survived"} for s in miss], len(miss)


def sibling(case: str, sib: str, work: Path, jobs: int) -> int:
    """Judge the case's recorded survivors on the sibling case's case.json, against the case's own det port."""
    import mutation as mu

    ids = {s["id"] for s in (load(case=case).get(case) or {}).get("survived", [])}
    if not ids:
        raise SystemExit(f"{case}: no survivors in the ledger")
    if not (CASES / sib / "case.json").is_file():
        raise SystemExit(f"{sib}: no such case")
    port = translate([case], work) / case / "port"
    if not port.is_dir():
        raise SystemExit(f"{case}: no det port (translation failed)")
    mu.run(sib, work / sib, jobs, None, 0, set(mu.OPERATORS), None, False, False, port=port, files=FILES,
           select=lambda ms: [m for m in ms if m.id in ids], one_jvm=True)  # fmt: skip
    run = json.loads((work / sib / "mutation.json").read_text(encoding="utf-8"))
    results, unreached = pad_unreached(case, run["results"])
    if unreached:
        print(f"{case}: {unreached} survivors lie in entry points {sib}'s kind never calls: they stay survivors")
    return apply_sibling(case, sib, results)


def renew_siblings(entry: dict[str, Any], verdicts: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Take the re-judged sibling kills (#6166): `verdicts` is {sibling: mutation.py results for its recorded `killed`
    ids}. A sibling whose every kill still kills gets its fingerprint renewed in `entry` (in place); the ids that no
    longer die on it are returned as `sibling:id` (the entry's kill claim is wrong: the sibling is left stale, the
    entry records them as `lost_kills`, which withholds L5, and the refresh warns). A lost kill on a sibling whose
    case.json did not move (the port did, #11153) loses its fingerprint,
    or the next refresh would find nothing stale."""
    lost: list[str] = []
    for name, results in sorted(verdicts.items()):
        rec = entry["siblings"][name]
        got = {r["id"]: r["verdict"] for r in results}
        bad = [i for i in rec["killed"] if got.get(i) not in ("killed", "timeout")]
        if bad:
            lost += [f"{name}:{i}" for i in bad]
            if rec["case"] == fingerprints(name)["case"]["sha256"]:
                rec["case"] = ""
            continue
        rec["case"] = fingerprints(name)["case"]["sha256"]
        rec["date"] = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    return lost


def siblings_to_rejudge(entry: dict[str, Any], port_moved: bool) -> list[str]:
    """The sibling cases whose recorded kills must be run again: all of them when the case's det port moved (a kill is
    a claim about that port, #11153: the change can make a mutant equivalent), else those whose case.json moved."""
    if port_moved:
        return sorted(entry.get("siblings") or {})
    return [tag.removeprefix("sibling:") for tag in sibling_moved(entry)]


def rejudge_siblings(
    entry: dict[str, Any], port: Path, work: Path, names: list[str], jobs: int | None = None
) -> list[str]:
    """Run the recorded kills of each of the `names` sibling cases against the case's det port; see `renew_siblings`."""
    import mutation as mu

    n_jobs = jobs if jobs is not None else _default_jobs()
    verdicts: dict[str, list[dict[str, Any]]] = {}
    for name in names:
        ids = set(entry["siblings"][name]["killed"])
        res = mu.run(name, work / name / "rejudge", n_jobs, None, entry["seed"], set(mu.OPERATORS), None, False, False,
                     port=port, files=FILES, select=lambda ms, ids=ids: [m for m in ms if m.id in ids],
                     one_jvm=True)  # fmt: skip
        verdicts[name] = res["results"]
    return renew_siblings(entry, verdicts)


def merge_survivors(entry: dict[str, Any], rerun: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The entry with its recorded survivors replaced by `rerun`'s verdicts (mutation.py results, same seed and port):
    a survivor still surviving with the same Java line before / after stays; a killed one moves to `killed` (a timeout
    counts as killed, as in `entry_from_run`); an error / pending one stays listed and is counted, so L5 is withheld.
    The killed and stillborn lists are carried. None when a survivor was not re-run or its line moved (not the same
    mutant: re-run the case)."""
    got = {r["id"]: r for r in rerun}
    out = json.loads(json.dumps(entry))  # (a copy)
    counts = out["counts"]
    kept, killed = [], list(out.get("killed", []))
    for s in entry.get("survived", []):
        r = got.get(s["id"])
        if r is None or any(r.get(k, s[k]) != s[k] for k in ("before", "after")):
            return None
        v = r["verdict"]
        if v == "survived":
            kept.append(s)
            continue
        counts["survived"] -= 1
        counts[v] = counts.get(v, 0) + 1
        if v in ("killed", "timeout"):
            killed.append(s["id"])
        else:  # error / pending: not a verdict to carry
            kept.append(s)
    out["survived"] = kept
    out["killed"] = sorted(set(killed))
    return out


def _outdated(entry: dict[str, Any], now: dict[str, Any]) -> bool:
    """A blocking input moved, or a generator / harness / oracle drifted (the port's bytes need comparing)."""
    return bool(stale(entry, now) or drifted(entry, now))


def mutant_ids(case: str, port: Path) -> set[str]:
    """The ids of the case's mutants in scope in `port`."""
    import mutation as mu

    return {m.id for m in scope_filter(case_kind(case), port, case)(mu.all_mutants(port, set(mu.OPERATORS), FILES))}


FRESH_FLOOR, FRESH_SHARE = 40, 0.25  # more new mutants than this, and more than this share of them: a full `run`


def fresh_mutants(entry: dict[str, Any], every: set[str]) -> list[str] | None:
    """The mutants of a moved port the entry's port did not have; None when the move is too large to carry, or the
    entry predates `every`."""
    known = set((entry.get("every") or "").split())  # (one string: a ledger is not a list of thousands of lines)
    fresh = sorted(every - known)
    if not known or len(fresh) > max(FRESH_FLOOR, FRESH_SHARE * len(every)):
        return None
    # a sampled entry samples its new mutants too (ids are hashes: repeatable)
    rate = entry["chosen"] / entry["mutants"]
    return fresh if rate >= 1 else [i for i in fresh if int(i, 16) < rate * 16 ** len(i)]


def rebase_entry(entry: dict[str, Any], every: set[str]) -> dict[str, Any]:
    """The entry without the mutants the moved port no longer has."""
    out = json.loads(json.dumps(entry))  # (a copy)
    out["killed"] = [i for i in out.get("killed", []) if i in every]
    out["stillborn"] = [i for i in out.get("stillborn", []) if i in every]
    out["survived"] = [s for s in out.get("survived", []) if s["id"] in every]
    siblings = out.get("siblings") or {}
    for name, rec in list(siblings.items()):  # (a sibling's kills are mutant ids of this port too: #11007)
        rec["killed"] = [i for i in rec.get("killed", []) if i in every]
        if not rec["killed"]:
            del siblings[name]
    counts = out["counts"]
    counts["timeout"] = min(counts.get("timeout", 0), len(out["killed"]))
    counts["killed"] = len(out["killed"]) - counts["timeout"]
    counts["stillborn"], counts["survived"] = len(out["stillborn"]), len(out["survived"])
    out["mutants"] = len(every)
    out["chosen"] = len(out["killed"]) + len(out["stillborn"]) + len(out["survived"])
    return out


def resync_lines(entry: dict[str, Any], port: Path) -> dict[str, Any]:
    """The entry's survivors with the Java line the moved port has now. An id is a hash of the change, not of its line:
    a carried survivor kept the line of the port it was recorded on, and every tool reading it by line (survivor_attack
    `facts`) then read the wrong text, or past the file's end."""
    import mutation as mu

    every = mu.all_mutants(port, set(mu.OPERATORS), FILES)
    now = {m.id: m for m in every}
    for s in entry.get("survived", []):
        m = now.get(s["id"])
        if m is not None and (m.before.strip(), m.after.strip()) == (s["before"].strip(), s["after"].strip()):
            s["line"], s["file"] = m.line, m.file
    return stamp_sites(entry, every, port)


def add_fresh(entry: dict[str, Any], rerun: list[dict[str, Any]], fresh: list[str]) -> dict[str, Any] | None:
    """The entry with the verdicts of the new mutants; None when one has no verdict to record (the entry stays stale).
    A new survivor is listed like any other, so L5 is withheld until it is accounted for."""
    got = {r["id"]: r for r in rerun}
    out = json.loads(json.dumps(entry))  # (a copy)
    for i in fresh:
        r = got.get(i)
        v = r["verdict"] if r else None
        if v not in ("killed", "timeout", "survived", "stillborn"):
            return None
        out["counts"][v] = out["counts"].get(v, 0) + 1
        if v == "survived":
            out["survived"].append({k: r[k] for k in ("id", "op", "file", "line", "before", "after")})
        else:
            out["stillborn" if v == "stillborn" else "killed"].append(i)
    out["killed"], out["stillborn"] = sorted(out["killed"]), sorted(out["stillborn"])
    out["chosen"] += len(fresh)
    return out


SECONDS_PER_MUTANT = 10  # measured on the nightly lane: 150 mutants in 18-26 min, 490 of ASYNCPNT's 1992 in 78 min


def run_seconds(entry: dict[str, Any], jobs: int) -> float:
    """What a full `run` of the entry's case is expected to take: the flat rate, or the case's own last run when that
    was slower (`mutant_seconds` over `jobs` workers). 2026-12-28: PAUDBLOD took 124 min and PAUDBUNL ran past the
    step's limit and turned the night red, both planned at ~1 min a mutant-batch by the flat rate alone."""
    flat = (entry.get("chosen") or 0) * SECONDS_PER_MUTANT
    return max(flat, (entry.get("mutant_seconds") or 0) / max(1, jobs))


def rerun_moved(cases: list[str], work: Path, budget_min: float | None = None,
                clock: Callable[[], float] = time.monotonic, jobs: int | None = None) -> tuple[list[str], int]:  # fmt: skip
    """`run` each case whose det port moved, with the sample, seed and mode its ledger entry was cut with (so the new
    score is comparable), oldest entry first; no new case starts once `budget_min` minutes are spent (None: no limit),
    and a case its own size says cannot fit what is left is passed over, so it cannot run into the job's time limit and
    take the night with it. A fresh `record` drops `port_moved`. Returns (the cases still flagged, the worst `run` status): a case left for
    the next night, or one whose run failed, keeps its flag (#5862)."""
    ledger = load()
    order = sorted(cases, key=lambda c: (str(ledger[c].get("date") or ""), c))
    n_jobs = jobs if jobs is not None else _default_jobs()
    start, rc, slowest, took, failed, passed = clock(), 0, 0.0, [], [], []
    for i, case in enumerate(order):
        used = clock() - start
        if budget_min is not None and used + slowest >= budget_min * 60:  # (the slowest case so far must still fit)
            print(f"det mutation: budget of {budget_min:g} min spent: {', '.join(order[i:])} left for the next run")
            break
        e = ledger[case]
        if budget_min is not None and used + run_seconds(e, n_jobs) >= budget_min * 60:
            passed.append(case)
            continue
        t0 = clock()
        rc_case = run([case], work, None if ran_all(e) else e.get("chosen") or None, e.get("seed") or 0, n_jobs, e.get("mode") == "full",
                      **({"sampling": e["sampling"]} if e.get("sampling") else {}))  # fmt: skip
        secs = clock() - t0
        slowest = max(slowest, secs)
        took.append(secs)
        if rc_case:
            failed.append(case)
        rc |= rc_case
        print(f"det mutation: {case} ran in {secs / 60:.1f} min ({'failed' if rc_case else 'ok'})")
    if passed:
        print(f"det mutation: too large for what was left of {budget_min:g} min: {', '.join(passed)}")
    now = load()
    left = [c for c in order if (now.get(c) or {}).get("port_moved")]
    print(f"det mutation: {len(order)} moved, {len(took)} run in {sum(took) / 60:.1f} min "
          f"(slowest {slowest / 60:.1f}), {len(failed)} failed, {len(left)} still flagged")  # fmt: skip
    return left, rc


def rejudge(cases: list[str], match: str, work: Path, jobs: int | None = None, drop_refuted: bool = False) -> int:
    """#11612: re-run only the recorded survivors whose `before` line matches the regex `match`. A new harness kill
    never re-judges them: `harness` is an INFO input, so `refresh` only renews its fingerprint. Only for an entry with
    nothing stale and the same det port bytes (else `refresh` / `run` first). The other survivors are carried. A killed
    stated `equivalent` / `unreachable` mutant was a wrong claim: `drop_refuted` removes it from the survivors file (and
    renews that fingerprint), else exit 1. Exit 1 also: a case skipped or refused."""
    import evidence as ev
    import mutation as mu

    pattern = re.compile(match)
    ledger = load()
    n_jobs = jobs if jobs is not None else _default_jobs()
    picked = {c: [x for x in ledger.get(c, {}).get("survived", []) if pattern.search(x["before"])] for c in cases}
    rc, todo = 0, []
    for case in cases:
        if not picked[case]:
            print(f"{case}: no recorded survivor matches")
        elif moved := stale(ledger[case], fingerprints(case)):
            print(f"{case}: skipped, stale ({', '.join(moved)}): refresh it first")
            rc = 1
        else:
            todo.append(case)
    if not todo:
        return rc
    det = _run_translate(todo, work, n_jobs)
    for case in todo:
        entry, port = ledger[case], det / case / "port"
        if not port.is_dir() or port_sha(port) != entry["inputs"]["port"]:
            print(f"{case}: skipped, the det port changed: refresh it first")
            rc = 1
            continue
        ids = {x["id"] for x in picked[case]}
        only = work / case / "survivors"
        only.mkdir(parents=True, exist_ok=True)
        results = [{"id": i, "verdict": "survived"} for i in sorted(ids)]
        (only / "mutation.json").write_text(json.dumps({"results": results}), encoding="utf-8")
        try:
            res = mu.run(case, work / case / "rerun", n_jobs, None, entry["seed"], set(mu.OPERATORS), None, False,
                         entry.get("mode") == "full", only=only, port=port, files=FILES,
                         select=scope_filter(case_kind(case), port, case), one_jvm=entry.get("mode") != "full")  # fmt: skip
        except SystemExit as e:  # the det port is not proven now: nothing to carry
            print(f"{case}: {e}")
            rc = 1
            continue
        if why := all_killed_reason(res["results"]):
            print(f"{case}: not renewed: {why}")
            rc = 1
            continue
        others = [{"id": x["id"], "verdict": "survived"} for x in entry["survived"] if x["id"] not in ids]
        merged = merge_survivors(entry, [*res["results"], *others])
        if merged is None:
            print(f"{case}: a picked survivor was not re-run or moved: re-run (det_mutation.py run {case})")
            rc = 1
            continue
        killed = sorted(ids & set(merged["killed"]))
        print(f"{case}: {len(killed)} of {len(ids)} matching survivor(s) now killed")
        if not killed:
            continue
        merged["refreshed"] = {"from": entry.get("date"), "survivors_rerun": len(ids), "fresh": 0, "stale": []}
        merged["date"] = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        merged["commit"] = ev.harness_commit()
        if wrong := refuted(case, merged):
            print(f"{case}: warning: a stated claim is wrong, the run killed {', '.join(wrong)}")
            if drop_refuted:
                write_survivors(case, [e for e in load_survivors(case=case).get(case, []) if e["id"] not in wrong])
                merged["inputs"]["survivors"] = survivors_sha(case)
        write(case, merged)
    return rc


def is_db2(case: str) -> bool:
    """A case with a "db2" section: its baseline proof needs IBM's Db2 container (#9209)."""
    return "db2" in json.loads((CASES / case / "case.json").read_text(encoding="utf-8"))


def _shard_arg(text: str) -> tuple[int, int]:
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"--shard wants I/N (e.g. 2/3), not {text!r}") from None
    if not 1 <= i <= n:
        raise argparse.ArgumentTypeError(f"--shard {text}: I must be 1..N")
    return i, n


def rerun_cost(entry: dict[str, Any]) -> int:
    """The mutants a refresh of `entry` may re-run: its recorded survivors (all re-run when its own inputs moved), plus one
    for the translation -- the weight shards are balanced by (COSGN00C's 718 survivors took ~100 min on 2026-11-07)."""
    return len(entry.get("survived") or []) + 1


def shard_cases(cases: list[str], ledger: dict[str, dict[str, Any]], shard: tuple[int, int] | None) -> list[str]:
    """The `cases` of shard I of N (1-based): largest rerun_cost first, each to the least-loaded shard (ties: the lower
    shard), so every shard computes the same split from the same ledger. `cases` order is kept. None: all of them."""
    if shard is None:
        return list(cases)
    i, n = shard
    loads, mine = [0] * n, set()
    for case in sorted(cases, key=lambda c: (-rerun_cost(ledger[c]), c)):
        k = min(range(n), key=lambda j: (loads[j], j))
        loads[k] += rerun_cost(ledger[case])
        if k == i - 1:
            mine.add(case)
    return [c for c in cases if c in mine]


def refresh(cases: list[str], work: Path, run_moved: bool = False, budget_min: float | None = None,
            shard: tuple[int, int] | None = None, jobs: int | None = None, case_jobs: int = 1,
            skip_db2: bool = False, receipts: bool = False) -> int:  # fmt: skip
    """Renew each stale or drifted entry whose det port bytes did not move (#5862). Only generator / harness / oracle
    drifted: translate again, compare the port's bytes, renew the fingerprints. Case / corpus / survivors list moved:
    re-run only the recorded survivors (same seed, operators, scope and mode) and carry the other verdicts; a survivor that now dies drops out of the survivors (a stated
    `equivalent` / `unreachable` one is a wrong claim: exit 1), one still surviving with the same Java line before /
    after keeps its stated verdict. Mutants killed before are not re-proven (a case weakened since would not show).
    The translated program moved: carry the verdicts of the mutants it still has and run the new ones, within
    `budget_min` (a new survivor withholds L5 until it is accounted for). A move too large to carry marks the entry stale (`port_moved`: `run` records it
    afresh). Exit 1: an error, a survivor not re-run (a wrong claim or a lost sibling kill only warns). Exit 2: only
    that a port moved (a person runs `run`); the
    scheduled lane (evidence-refresh.yml) warns on 2 and fails on 1. With `run_moved` the moved ports are run again
    here (`rerun_moved`, within `budget_min`), so exit 2 is left only for the cases the budget did not reach.

    The budget counts from the start (the translation too), and a case whose re-run (its survivors and new mutants, at
    SECONDS_PER_MUTANT) cannot fit what is left is left for the next run before it starts: one large case once ran past the
    job's limit and cancelled the night (2026-11-07). `shard` (I, N): only shard I's share of the stale cases (shard_cases).
    With `receipts` (#8033), an entry that only moved fingerprints is left as committed and gets a receipt."""
    import evidence as ev
    import mutation as mu

    start = time.monotonic()
    n_jobs = jobs if jobs is not None else _default_jobs()
    ledger = load()
    todo = [c for c in (cases or sorted(ledger))
            if c in ledger and (CASES / c / "case.json").is_file() and _outdated(ledger[c], fingerprints(c))]  # fmt: skip
    if skip_db2:  # #9209: a job with no Db2 container cannot prove a Db2 case's baseline (refuted, exit 1)
        db2 = [c for c in todo if is_db2(c)]
        todo = [c for c in todo if c not in db2]
        if db2:
            print(f"det mutation: {len(db2)} stale Db2 ledger(s) left for a run with Db2: {', '.join(db2)}")
    if shard is not None:
        every_stale, todo = todo, shard_cases(todo, ledger, shard)
        print(f"det mutation: shard {shard[0]}/{shard[1]}: {len(todo)} of the {len(every_stale)} stale ledger(s)")
    if not todo:
        print("det mutation: nothing stale")
        return 0
    print(f"det mutation: {len(todo)} of {len(ledger)} ledger(s) stale")
    det = _run_translate(todo, work, max(n_jobs, case_jobs))
    as_committed = committed() if receipts else {}
    taken = load_receipts() if receipts else {}
    lock = threading.Lock()
    rc, port_moved, moved_ports = 0, False, []

    def _refresh_one(case: str) -> tuple[int, bool, str | None]:
        entry, port = ledger[case], det / case / "port"
        old = json.loads(json.dumps(entry))  # (as it was: `carry` matches its survivors against the renewed ones)
        every = mutant_ids(case, port) if port.is_dir() else set()
        same_port = port.is_dir() and port_sha(port) == entry["inputs"]["port"]
        fresh = None if not port.is_dir() else [] if same_port else fresh_mutants(entry, every)
        if fresh is None:
            print(f"{case}: the det port changed: re-run (det_mutation.py run {case} --work DIR)")
            if port.is_dir() and not entry.get("port_moved"):  # stale until `run` records the new port
                write(case, {**entry, "port_moved": True})
            return 0, True, case if port.is_dir() else None
        if budget_min is not None and time.monotonic() - start >= budget_min * 60:
            print(f"{case}: left for the next run: the budget of {budget_min:g} min is spent")
            return 0, True, None
        if not same_port:
            entry = rebase_entry(entry, every)
            print(f"{case}: the program moved: {len(fresh)} new mutant(s) to run")
        now = fingerprints(case)
        moved = [m for m in stale(entry, now) if m != "port"]  # (the port is dealt with above)
        info = drifted(entry, now)
        own = [m for m in moved if not m.startswith("sibling:")]  # (a moved sibling re-judges its own kills below)
        again = [s["id"] for s in entry.get("survived", [])] if own else []
        siblings = siblings_to_rejudge(entry, not same_port)
        kills = sum(len(entry["siblings"][s]["killed"]) for s in siblings)
        need = (len(again) + len(fresh) + kills) * SECONDS_PER_MUTANT
        if budget_min is not None and (fresh or again or kills) and time.monotonic() - start + need >= budget_min * 60:
            print(f"{case}: left for the next run: re-running {len(again) + len(fresh) + kills} mutant(s) (~{need / 60:.0f} min) "
                  f"does not fit what is left of the budget of {budget_min:g} min")  # fmt: skip
            return 0, True, None
        if fresh or again:
            only = work / case / "survivors"
            only.mkdir(parents=True, exist_ok=True)
            results = [{"id": i, "verdict": "survived"} for i in [*again, *fresh]]
            (only / "mutation.json").write_text(json.dumps({"results": results}), encoding="utf-8")
            try:
                res = mu.run(case, work / case / "rerun", n_jobs, None, entry["seed"], set(mu.OPERATORS), None, False,
                             entry.get("mode") == "full", only=only, port=port, files=FILES,
                             select=scope_filter(case_kind(case), port, case),
                             one_jvm=entry.get("mode") != "full")  # fmt: skip
            except SystemExit as e:  # the det port is not proven now: nothing to carry
                print(f"{case}: {e}")
                return 1, False, None
            if why := all_killed_reason(res["results"]):
                print(f"{case}: not renewed: the re-run of {len(again) + len(fresh)} mutant(s): {why}")
                return 1, False, None
            merged = merge_survivors(entry, res["results"]) if again else entry
            merged = merged and add_fresh(merged, res["results"], fresh)
            if merged is None:
                print(f"{case}: a recorded survivor was not re-run or moved: re-run (det_mutation.py run {case})")
                return 1, False, None
            merged["refreshed"] = {"from": entry.get("date"), "survivors_rerun": len(again),
                                   "fresh": len(fresh), "stale": moved}  # fmt: skip
            merged["date"] = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            merged["commit"] = ev.harness_commit()
            if res.get("coverage"):
                merged["coverage"] = res["coverage"]
            entry = merged
        try:
            lost = rejudge_siblings(entry, port, work, siblings, jobs=n_jobs)
        except SystemExit as e:  # the det port is not proven on the sibling case: its kills cannot be judged
            print(f"{case}: {e}")
            return 1, False, None
        for i in lost:  # a finding for the report, not a failed night (L5 floats, owner 2026-12-28)
            print(
                f"{case}: warning: sibling kill {i} no longer dies: re-run `run {case}`, then "
                f"`sibling {case} <sibling>` (`sibling` alone only judges survivors)"
            )
        case_rc = 0
        if lost:  # a kill the entry no longer has: L5 is withheld until `run` measures the case again
            entry["lost_kills"] = lost
        else:
            entry.pop("lost_kills", None)
        entry.pop("port_moved", None)  # (the entry speaks for this port again)
        resync_lines(entry, port)
        entry["every"], entry["inputs"]["port"] = " ".join(sorted(every)), port_sha(port)
        entry["inputs"]["runtime"] = runtime_sha(port)
        for n, v in now.items():
            entry["inputs"][n] = v["sha256"]
            if "components" in v:
                entry.setdefault("components", {})[n] = v["components"]
        held = as_committed.get(case)
        digest = claim_digest(held) if held else None
        receipt = {"claim": digest, "inputs": entry["inputs"], "components": entry.get("components", {}),
                   "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}  # fmt: skip
        only_fingerprints = held is not None and claim_digest(entry) == digest and receipt_applies(held, receipt)
        if not only_fingerprints:
            write(case, entry)
            carry(case, old, entry)
        s = summary(case, entry)
        with lock:
            taken.pop(case, None)
            if only_fingerprints:
                taken[case] = receipt
            print(
                f"{case}: renewed ({', '.join(moved + info)}){'' if same_port else ', program moved'}"
                f"{', receipt only' if only_fingerprints else ''}; {_row(s)}"
            )
            for i in s["refuted"]:
                print(
                    f"{case}: warning: {i} is stated {stated(case)[i]['verdict']} but the re-run killed it: the claim "
                    "is wrong"
                )
        return case_rc, False, None

    if case_jobs <= 1 or len(todo) <= 1 or budget_min is not None:
        outcomes = [_refresh_one(c) for c in todo]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(case_jobs, len(todo))) as pool:
            outcomes = list(pool.map(_refresh_one, todo))
    for case_rc, moved_flag, moved_case in outcomes:
        rc |= case_rc
        port_moved |= moved_flag
        if moved_case is not None:
            moved_ports.append(moved_case)
    if receipts:
        write_receipts(taken)
    if run_moved and moved_ports:
        spent = (time.monotonic() - start) / 60
        left, rc_run = rerun_moved(moved_ports, work, None if budget_min is None else max(0, budget_min - spent))
        rc |= rc_run
        port_moved = bool(left)
    return rc or (2 if port_moved else 0)


def changed_cases(ref: str) -> set[str] | None:
    """The cases whose input files differ from `ref`'s merge base (what this PR changes), or None when git cannot say.
    Output files inside the case directory (`evidence.json`, `evidence.md`, refreshed by evidence-refresh.yml) are not
    case inputs (matching `evidence.py` `compute_inputs`), so refreshing a record does not flag the case as changed."""
    base = subprocess.run(["git", "merge-base", ref, "HEAD"], cwd=REPO, capture_output=True, text=True, check=False)
    if base.returncode:
        return None
    diff = subprocess.run(["git", "diff", "--name-only", base.stdout.strip(), "--", "tests/equivalence"], cwd=REPO,
                          capture_output=True, text=True, check=False)  # fmt: skip
    if diff.returncode:
        return None
    return {
        parts[2]
        for f in diff.stdout.split()
        if len(parts := f.split("/")) > 3
        and parts[2] not in LEDGER_DIRS
        and parts[3] not in ("evidence.json", "evidence.md")
    }


def _judged(entry: dict[str, Any]) -> set[str]:
    """The ids of the mutants an entry's run judged: killed (with timeouts), stillborn and survived."""
    return set(entry.get("killed", [])) | set(entry.get("stillborn", [])) | {s["id"] for s in entry.get("survived", [])}


def _at_ref(ref: str, path: Path) -> dict[str, Any] | None:
    """The JSON file `path` as `ref` has it, or None (the file is new there, or git cannot say)."""
    rel = path.relative_to(REPO).as_posix()
    got = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=REPO, capture_output=True, text=True, check=False)  # noqa: S603, S607
    return json.loads(got.stdout) if got.returncode == 0 else None


def regressions(case: str, entry: dict[str, Any] | None, survivors: list[dict[str, Any]],
                old_survivors: list[dict[str, Any]]) -> list[str]:  # fmt: skip
    """What a change does to a case's notes that it must not: a new `equivalent` / `unreachable` verdict with no `tried`
    came round `state`, which requires an attack; one template on many mutants; code said not to run that the proof
    covers (2026-11-07: #7981 stated 2,040 survivors from ~5 templates). `entry`: the latest run, for its coverage, or
    None. No level is asserted here: a case's level follows the latest run."""
    out = []
    known = {(e.get("before"), e.get("after"), e.get("verdict")) for e in old_survivors}
    bare = [e["id"] for e in survivors if e.get("verdict") in ACCOUNTED and not e.get("tried")
            and (e.get("before"), e.get("after"), e.get("verdict")) not in known]  # fmt: skip
    if bare:
        out.append(f"{case}: {len(bare)} new verdicts with no attack on record, e.g. {', '.join(bare[:3])}: use "
                   "`survivor_attack.py`, then `det_mutation.py state --attempts`")  # fmt: skip
    # the reasons this change writes (a carried verdict keeps its words)
    worded = {(e.get("before"), e.get("after"), e.get("verdict"), e.get("reason")) for e in old_survivors}
    fresh = {e["id"] for e in survivors
             if (e.get("before"), e.get("after"), e.get("verdict"), e.get("reason")) not in worded}  # fmt: skip
    if fresh:
        out += [p.replace("det mutation survivors: ", "") for p in template_problems(case, survivors, fresh)]
        coverage = (entry or {}).get("coverage")
        said = [e["id"] for e in survivors if e["id"] in fresh and e.get("verdict") not in ACCOUNTED
                and coverage_problems(str(e.get("reason")), coverage)]  # fmt: skip
        if said:
            out.append(f"{case}: {len(said)} new reasons say the code does not run, e.g. {', '.join(said[:3])}, but "
                       f"the proof is {_COVERAGE.search(coverage or '').group(0)}: name the output not compared or "  # type: ignore[union-attr]
                       "the input that would separate them")  # fmt: skip
        for e in survivors:
            if e["id"] in fresh and e.get("verdict") in ("equivalent", "unreachable"):
                out += [f"{case}: {e['id']}: {p}" for p in instrument_problems(str(e.get("reason")))]
    return out


def changed_ledgers(ref: str) -> set[str]:
    """The cases whose notes differ from `ref`'s merge base (`changed_cases` leaves these out: a note is not a case
    input)."""
    base = subprocess.run(["git", "merge-base", ref, "HEAD"], cwd=REPO, capture_output=True, text=True, check=False)  # noqa: S603, S607
    if base.returncode:
        return set()
    diff = subprocess.run(["git", "diff", "--name-only", base.stdout.strip(), "--",  # noqa: S603, S607
                           SURVIVORS.relative_to(REPO).as_posix()], cwd=REPO, capture_output=True, text=True,
                          check=False)  # fmt: skip
    return {Path(f).stem for f in diff.stdout.split() if f.endswith(".json")}


def note_regressions(ref: str, scope: set[str]) -> list[str]:
    """`regressions` for the notes this branch changes against `ref`."""
    out = []
    ledger, survivors = load(), _entries(SURVIVORS)
    for case in sorted(scope):
        old = _at_ref(ref, SURVIVORS / f"{case}.json") or {}
        out += regressions(case, ledger.get(case), survivors.get(case, []), old.get("survivors", []))
    return out


def stale_check(ref: str | None = None) -> int:
    """Exit 1 only for what a branch's own notes do wrong (`regressions`, with `ref`). A stale run is reported and never
    fails: the case reads below L5 until the nightly lane (evidence-refresh.yml) measures it again."""
    ledger = load()
    bad = note_regressions(ref, changed_ledgers(ref)) if ref else []
    for problem in bad:
        print(f"det mutation: {problem}")
    old: list[str] = []
    for case in sorted(ledger):
        if not (CASES / case / "case.json").is_file():
            continue
        try:
            moved = stale(ledger[case], fingerprints(case))
        except (RuntimeError, KeyError, OSError):
            moved = ["unknown"]
        if moved:
            old.append(case)
    if old:
        print(f"det mutation: {len(old)} stale run(s), read below L5 until re-measured: {', '.join(old)}")
    print("det mutation: ok" if not bad else f"det mutation: {len(bad)} problem(s) in this branch's notes")
    return 1 if bad else 0


def fetch(root: Path = REPO, remote: str = "origin") -> list[str]:
    """Put the published runs (LEDGER, AUTO and the receipts) in the working tree, over any local ones. Until the first
    publish, the runs come from the last commit that tracked them (needs history; a shallow checkout gets none, and
    every case then reads as not measured)."""
    import generated_branch as gb

    def listed(rev: str, directory: str) -> list[str]:
        got = subprocess.run(["git", "ls-tree", "-r", "--name-only", rev, "--", directory], cwd=root,  # noqa: S603, S607
                             capture_output=True, text=True, check=False)  # fmt: skip
        return got.stdout.split() if got.returncode == 0 else []

    tip = gb.fetch_tip(root, remote)
    dirs = [p.relative_to(REPO).as_posix() for p in (LEDGER, AUTO)]
    sources = [(tip, f) for d in dirs for f in listed(tip, d)] if tip else []
    if not any(f.startswith(dirs[0] + "/") for _, f in sources):
        # the newest commit that took runs away, and whichever of its parents still had them: `-m` sees a merge that
        # deleted what the other side had restated (a squash on main has one parent, the main it landed on)
        gone = subprocess.run(["git", "log", "-1", "-m", "--format=%H %P", "--diff-filter=D", "HEAD", "--", dirs[0]],  # noqa: S603, S607
                              cwd=root, capture_output=True, text=True, check=False).stdout.split("\n")[0].split()  # fmt: skip
        commit, parents = (gone[0], gone[1:]) if gone else ("", [])
        for n in range(len(parents), 0, -1):  # the last parent first: what was merged in is the newer
            if had := listed(f"{commit}^{n}", dirs[0]):
                sources += [(f"{commit}^{n}", f) for f in had]
                break
    if tip:
        rel = RECEIPTS.relative_to(REPO).as_posix()
        sources += [(tip, rel)] if listed(tip, rel) else []
    done = []
    for rev, rel in sources:
        data = gb.read_at(rev, rel, root)
        if data is None:
            continue
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
        done.append(rel)
    return done


# ---- handing runs between CI jobs (#11193) ---------------------------------------------------------------------------
# A night's shard starts from the runs published when it fetched them and finishes hours later. Its ledger may only
# replace the published one it was derived from: a run published meanwhile is newer work, and copying the shard's files
# over it lost a whole re-run (#12380, overwritten on 2026-12-28).
def _run_files(root: Path) -> dict[str, Path]:
    """Every run ledger under `root`, by repo-relative path: regular .json files only, no symlinks."""
    out = {}
    for d in (LEDGER, AUTO):
        for f in sorted((root / d.relative_to(REPO)).glob("*.json")):
            if f.is_file() and not f.is_symlink():
                out[f.relative_to(root).as_posix()] = f
    return out


def _digest(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def snapshot(dest: Path, root: Path = REPO) -> None:
    """Record which run ledgers are in the tree now: what `stage` compares against."""
    dest.write_text(json.dumps({rel: _digest(f) for rel, f in _run_files(root).items()}) + "\n", encoding="utf-8")


def stage(base: Path, out: Path, name: str, root: Path = REPO) -> list[str]:
    """Copy the ledgers written since `snapshot` to out/records/, and what each replaced to out/base-<name>.json."""
    held = json.loads(base.read_text(encoding="utf-8"))
    written = {}
    for rel, f in _run_files(root).items():
        if held.get(rel) == _digest(f):
            continue
        written[rel] = held.get(rel)
        (out / "records" / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / "records" / rel).write_bytes(f.read_bytes())
    out.mkdir(parents=True, exist_ok=True)
    (out / f"base-{name}.json").write_text(json.dumps(written) + "\n", encoding="utf-8")
    return list(written)


def adopt(src: Path, root: Path = REPO) -> list[str]:
    """Put staged ledgers (src/records/) into the tree, each only where the tree still holds the one it was derived from
    (src/base-*.json) or none. A ledger with no record of its base is not adopted over an existing one: the published run
    stays, and a case it leaves stale reads L4 until the next night. Returns the paths written."""
    bases: dict[str, set[str | None]] = {}
    for f in sorted(src.glob("base-*.json")):
        for rel, digest in json.loads(f.read_text(encoding="utf-8")).items():
            bases.setdefault(rel, set()).add(digest)
    done = []
    for rel, f in _run_files(src / "records").items():
        dest = root / rel
        if dest.is_symlink():
            continue
        if dest.exists():
            now = _digest(dest)
            if now == _digest(f):
                continue
            if now not in bases.get(rel, set()):
                print(f"::warning title=det mutation::{rel} was published again after this run started: the published "
                      "one is kept", file=sys.stderr)  # fmt: skip
                continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(f.read_bytes())
        done.append(rel)
    return done


# "Nothing shows it" is a statement about our instrument, not about the program. Five MQGMO-WAITINTERVAL mutants were
# stated on what the MQ stub does with the interval; all five died once the stub recorded it (#12118). So a reason may
# not rest on what a stub or model does with a value the program hands it (MODEL_USES), and "the proof does not compare
# it" (NOT_COMPARED) needs a fact about the program beside it (PROGRAM_FACT): a field no statement reads.
_MODEL = r"\b(?:stub|twin|(?:oracle|queue|MQ|CICS|IMS|DL/I|Db2) model|the runtime|harness)\b"
MODEL_USES = re.compile(
    _MODEL + r"(?: itself)? (?:only )?(?:(?:reads?|uses?|acts on|checks?|looks at|honou?rs|works on)\b[^.;]{0,60}"
    r"\b(?:only|fixed)\b|(?:ignores?|discards?)\b|"
    r"(?:does not|doesn't|never) (?:read|use|act on|check|look at|honou?r|record|keep|log|capture|model)\b)",
    re.I,
)
NOT_COMPARED = re.compile(
    r"\b(?:proof|harness|comparison|equivalence run)\b[^.;]{0,20}\b(?:compares? (?:no|neither|only)\b|"
    r"(?:does not|doesn't|never) compares?\b)|"
    r"\bnot (?:compared|recorded|captured|logged)\b|"
    r"\b(?:never|nor) (?:compared|recorded|captured|logged) by (?:the|either|any) (?:proof|harness|comparison|stub)\b|"
    r"\bno (?:output|event|record) (?:carries|holds|shows)\b",
    re.I,
)
PROGRAM_FACT = re.compile(
    r"\b(?:never|not|nor|nothing|nowhere|no (?:other |later )?(?:statement|paragraph|caller)|neither)\b[^.;]{0,60}"
    r"\b(?:reads?|read|references?|referenced|names?|named|tests?|tested|runs?|called|performed)\b|"
    r"\b(?:reads?|references?|names?) (?:no|neither|only|nowhere)\b|\bread nowhere\b|"
    r"\b(?:overwrit\w+|stored|assigned|set|reinitiali[sz]\w+|moved?) (?:\w+ ){0,4}(?:before|first)\b|"
    r"\b(?:has|have|issues?) no\b[^.;]{0,80}\bthat (?:reads?|names?|uses?)\b|"
    r"\bnever returns\b|\balways\b",
    re.I,
)


def instrument_problems(reason: str) -> list[str]:
    """A reason that says what our stub, model or comparison does with the value, not why the program cannot show it."""
    fix = "state `harness-gap` and make the harness record it, or name the statement that makes the value dead"
    if m := MODEL_USES.search(reason):
        return [f"it rests on what our model does ({m.group(0)!r}), not on the program: the value leaves the program, and "
                f"a harness that recorded it could show the change (#12118): {fix}"]  # fmt: skip
    if (m := NOT_COMPARED.search(reason)) and not PROGRAM_FACT.search(reason):
        return [f"{m.group(0)!r} says what the proof compares, not what the program does: {fix}"]
    return []


def reason_problems(verdict: str, reason: str, coverage: str | None = None) -> list[str]:
    """Why a stated reason does not support its verdict, or []. A cheap floor, not a proof: a reason that passes can
    still be wrong. `coverage`: the ledger entry's (`proven on N runs, covering P/P paragraphs and B/B branches`)."""
    out = []
    if verdict == "unreachable" and TESTS_NOT_PROGRAM.search(reason):
        out.append("it says what the tests do, and `unreachable` is about the program: state `case-gap` or "
                   "`harness-gap`, or show that no input of the program gets there")  # fmt: skip
    if verdict in ACCOUNTED and len(reason.strip()) < MIN_REASON:
        out.append(f"shorter than {MIN_REASON} characters: name the field or method and why")
    if verdict in ("equivalent", "unreachable"):
        out += instrument_problems(reason)
    if verdict not in ACCOUNTED:  # an accounted verdict is held to its attack; a gap to what its reason says ran
        out += coverage_problems(reason, coverage)
    return out


# A survivor on code the proof runs is an output the proof does not compare, or an input that does not separate the
# two; it is not "unexercised". The ledger's coverage line says what ran (owner 2026-11-07, after #7981's 1,196
# "condition ... is unexercised" reasons on a proof covering 25/25 paragraphs).
UNEXERCISED = re.compile(r"\bun-?exercised\b|\bnot (?:been )?(?:exercised|executed|reached|run)\b|"
                         r"\bnever (?:exercised|executed|reached|runs?)\b|\bunreached\b", re.I)  # fmt: skip
_BRANCH_CLAIM = re.compile(r"\bbranch|\bELSE\b|\bWHEN\b|\b(?:true|false) (?:side|arm|outcome)", re.I)
_COVERAGE = re.compile(r"covering (\d+)/(\d+) paragraphs(?: and (\d+)/(\d+) branches)?")


def coverage_problems(reason: str, coverage: str | None) -> list[str]:
    """A reason that says the mutated code does not run, where the ledger's proof covers every paragraph. A claim about
    one branch stands while the proof leaves branches uncovered: name the branch."""
    m = _COVERAGE.search(coverage or "")
    if not m or m.group(1) != m.group(2) or not UNEXERCISED.search(reason):
        return []
    branches_left = m.group(3) is not None and m.group(3) != m.group(4)
    if branches_left and _BRANCH_CLAIM.search(reason):
        return []
    return [f"it says the code is not exercised, but the proof is {m.group(0)}: a survivor on code that runs needs the "
            "output the proof does not compare, or the input that would separate them, named"]  # fmt: skip


# The same reason on many survivors is one claim copied, not each mutant read. A reason's template is its text with
# quoted code, method calls and numbers taken out. Mutants of one Java line may share a fact; one template on more
# than TEMPLATE_MAX of a case's lines is refused unless each was attacked (`tried`: `facts` writes the same words for
# the same fact, and parallel mutants -- one per PF key -- held against the same inputs read alike). What it stops is
# unattacked labels written in bulk. An unstated survivor is open already: no reason is owed.
TEMPLATE_MAX = 10
_QUOTED = re.compile(r"(?<![\w'])'[^'\n]*'(?![\w'])|`[^`\n]*`|\"[^\"\n]*\"")
_CALLED = re.compile(r"\b[\w.$]+\(\)")
_DIGITS = re.compile(r"\d+")


def reason_template(reason: str) -> str:
    t = _CALLED.sub("M()", _QUOTED.sub("Q", reason))
    return " ".join(_DIGITS.sub("N", t).lower().split())


def attacked(entry: dict[str, Any]) -> bool:
    """An attack or a `facts` settlement is on record: a shared reason is then not a copied claim."""
    return bool(entry.get("tried"))


def template_problems(case: str, entries: list[dict[str, Any]], only: set[str] | None = None) -> list[str]:
    """One line per reason template the case's unattacked survivors share on more than TEMPLATE_MAX Java lines. `only`: report a template only when one of these ids uses it (a PR's new or changed entries)."""
    groups: dict[str, list[str]] = collections.defaultdict(list)
    lines: dict[str, set[Any]] = collections.defaultdict(set)
    for e in entries:
        if not attacked(e):
            t = reason_template(str(e.get("reason") or ""))
            groups[t].append(e["id"])
            lines[t].add(e.get("line", e["id"]))
    out = []
    for template, ids in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(lines[template]) > TEMPLATE_MAX and (only is None or only & set(ids)):
            out.append(f"det mutation survivors: {case}: {len(ids)} survivors on {len(lines[template])} lines share "
                       f"one reason ({template[:90]!r}), e.g. {', '.join(ids[:3])}: give each its own reason, attack them "
                       "(`survivor_attack.py try`, then `state --attempts`), or leave them unstated: an unstated "
                       "survivor is open already")  # fmt: skip
    return out


def attempt_problems(verdict: str, attempts: list[dict[str, Any]], ruled: str | None = None) -> list[str]:
    """Why the attempts on record do not support an accounted verdict, or []. A kill always wins. `ruled`: for a mutant
    in RULED_UNDEFINED, the attack result on the ruled input that is its evidence in place of a kill."""
    if verdict not in ACCOUNTED:
        return []
    results = {a.get("result") for a in attempts}
    if verdict == UNDEFINED and ruled:
        return [] if ruled in results else [f"no `{ruled}` attack on record: `try` the ruled input first"]
    if verdict == UNDEFINED:  # the kill on the oracle IS the evidence: IBM leaves that input undefined
        return (
            [] if "killed" in results else ["no killing attack on record: `try` the non-digit or over-long input first"]
        )
    if "killed" in results:
        return ["an attack killed it: add that input to the case instead of stating a verdict"]
    if "port-differs" in results:
        return ["the port differs from the COBOL on an attack's input: report that first"]
    if not results & set(ATTACK_HELD):
        return ["no attack on record: run `survivor_attack.py facts`, or `try` an input, first"]
    return []


def state(case: str, triage: dict[str, dict[str, Any]], attempts: dict[str, list[dict[str, Any]]] | None = None,
          machine: bool = False) -> int:  # fmt: skip
    """Write verdicts for the case's surviving mutants into the survivor list, the Java line before / after taken
    from the ledger's run (an id the run did not see survive is refused). An `equivalent` / `unreachable` verdict needs
    a reason that says something about the program and an attack it held against (`attempts`, written by
    tests/tools/survivor_attack.py), recorded in the entry's `tried`; `case-gap` / `harness-gap` need neither.
    `machine`: the verdicts were settled by a tool (the nightly lane) and go to AUTO, not into the notes."""
    run = load(case=case).get(case) or {}
    survived = {s["id"]: s for s in run.get("survived", [])}
    unknown = sorted(set(triage) - set(survived))
    if unknown:
        raise SystemExit(f"{case}: not survivors of the ledger's run: {', '.join(unknown)}")
    attempts = attempts or {}
    refused = [f"{case} {i}: {p}" for i, t in sorted(triage.items())
               for p in [*reason_problems(t["verdict"], t["reason"], run.get("coverage")),
                         *attempt_problems(t["verdict"], attempts.get(i, []), RULED_UNDEFINED.get((case, i), (None,))[0])]]  # fmt: skip
    all_ = load_survivors()
    mine = {e["id"]: e for e in all_.get(case, [])}
    proposed = {**mine, **{i: {"id": i, "line": survived[i]["line"], "verdict": t["verdict"], "reason": t["reason"],
                               "tried": [a.get("result") for a in attempts.get(i, [])]}
                           for i, t in triage.items()}}  # fmt: skip
    refused += template_problems(case, list(proposed.values()), set(triage))
    if refused:
        raise SystemExit("\n".join(refused))
    for i, t in triage.items():
        s = survived[i]
        mine[i] = {"id": i, "op": s["op"], "line": s["line"], "before": s["before"], "after": s["after"],
                   "verdict": t["verdict"], "reason": t["reason"]}  # fmt: skip
        if t.get("undefined"):
            mine[i]["undefined"] = t["undefined"]
        held = [a for a in attempts.get(i, []) if a.get("result") in ATTACK_HELD]
        if t["verdict"] == UNDEFINED:
            shown = RULED_UNDEFINED.get((case, i), ("killed",))[0]
            mine[i]["tried"] = sorted({n for a in attempts.get(i, []) if a.get("result") == shown
                                       for n in a.get("inputs") or [shown]})  # fmt: skip
        elif held:  # an accounted verdict's attack, or the attack a gap stays open after
            mine[i]["tried"] = sorted({n for a in held for n in a.get("inputs") or [str(a["result"])]})
    entries = sorted(mine.values(), key=lambda e: (e["line"], e["id"]))
    problems = problems_in_survivors({case: entries})
    if problems:
        raise SystemExit("\n".join(problems))
    if machine:
        auto = {e["id"]: e for e in load_auto(case).get(case, []) if e["id"] in survived}
        auto.update({i: mine[i] for i in triage})
        write_survivors(case, sorted(auto.values(), key=lambda e: (e["line"], e["id"])), AUTO)
    else:
        write_survivors(case, entries)
    entry = load(case=case)[case]
    if not machine and "survivors" in (entry.get("inputs") or {}):  # the person just reviewed these against the run
        entry["inputs"]["survivors"] = survivors_sha(case)
        write(case, entry)
    s = summary(case, entry)
    print(_row(s))
    return 0


# ---- tables ----------------------------------------------------------------------------------------------------------
def _row(s: dict[str, Any]) -> str:
    score = f"{100 * s['score']:.0f}%" if s["score"] is not None else "n/a"
    return (f"| {s['program']} ({s['case']}) | {s['chosen']}/{s['mutants']} (seed {s['seed']}) | {s['killed']} | "
            f"{s['survived']} | {s['stillborn']} | {s['accounted']} | {s['unaccounted']} | "
            f"{s['killed']}/{s['killed'] + s['survived']} ({score}) | {'yes' if s['l5'] else 'no'} |")  # fmt: skip


def table(cases: list[str] | None = None) -> str:
    rows = [("| program (case) | mutants run / in scope | killed | survived | stillborn | stated equivalent / "
             "unreachable | unaccounted | raw score | L5 |"), "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for case, entry in sorted(load().items()):
        if not cases or case in cases:
            rows.append(_row(summary(case, entry)))
    return "\n".join(rows)


def survivors_table(cases: list[str] | None = None) -> str:
    rows = ["| case | mutant | op | Java line, before -> after | verdict | why |", "|---|---|---|---|---|---|"]
    for case, entry in sorted(load().items()):
        if cases and case not in cases:
            continue
        st = stated(case)
        for s in entry.get("survived", []):
            e = st.get(s["id"], {})
            before, after = (x.replace("|", "\\|") for x in (s["before"], s["after"]))
            rows.append(f"| {case} | `{s['id']}` | {s['op']} | {s['line']}: `{before}` -> `{after}` | "
                        f"{e.get('verdict', '**open**')} | {e.get('reason', '')} |")  # fmt: skip
    return "\n".join(rows)


def rescope_entry(entry: dict[str, Any], mutants: list[Any], in_scope: set[str]) -> dict[str, Any] | str:
    """`entry` without the mutants no longer in scope, no run needed; a string says why not. `mutants`: every mutant of
    today's port (one the port no longer has stays: nothing says where it was). A kill of the case's
    own (not a sibling's) on a mutant leaving scope proves its code ran: refused."""
    ids = {m.id for m in mutants}
    every = set((entry.get("every") or "").split())
    if not every:
        return "the entry has no `every`: run the case"
    gone = every & ids - in_scope
    sibling = {i for s in (entry.get("siblings") or {}).values() for i in s["killed"]}
    if ran := sorted(gone & set(entry.get("killed", [])) - sibling):
        return f"its own run killed {', '.join(ran[:5])}, so that code runs: the scope is wrong"
    out = json.loads(json.dumps(entry))  # (a copy)
    out["survived"] = [s for s in entry.get("survived", []) if s["id"] not in gone]
    lost = {"survived": len(entry.get("survived", [])) - len(out["survived"])}
    for key in ("killed", "stillborn"):
        out[key] = [i for i in entry.get(key, []) if i not in gone]
        lost[key] = len(entry.get(key, [])) - len(out[key])
    for key, n in lost.items():
        out["counts"][key] -= n
    for s in (out.get("siblings") or {}).values():
        s["killed"] = [i for i in s["killed"] if i not in gone]
    out["every"] = " ".join(sorted(every - gone))
    out["mutants"] -= len(gone)
    out["chosen"] -= sum(lost.values())
    out["out_of_scope"] += len(gone)
    return out


def rescope(cases: list[str], work: Path, jobs: int) -> int:
    """#11612: apply a scope that shrank to the committed ledgers: translate, drop the mutants and their verdicts."""
    import mutation as mu

    rc = 0
    translated = _run_translate(cases, work, jobs)
    for case in cases:
        port = translated / case / "port"
        mutants = mu.all_mutants(port, set(mu.OPERATORS), FILES)
        entry = load(case=case)[case]
        out = rescope_entry(entry, mutants, {m.id for m in scope_filter(case_kind(case), port, case)(mutants)})
        if isinstance(out, str):
            print(f"{case}: not rescoped: {out}")
            rc = 1
            continue
        gone = out["out_of_scope"] - entry["out_of_scope"]
        if not gone:
            print(f"{case}: scope unchanged")
            continue
        left = set(entry["every"].split()) - set(out["every"].split())
        write(case, out)
        write_survivors(case, [e for e in load_survivors(case=case).get(case, []) if e["id"] not in left])
        out["inputs"]["survivors"] = survivors_sha(case)
        write(case, out)
        print(f"{case}: {gone} mutants out of scope, {len(entry['survived']) - len(out['survived'])} of them survivors")
        print(_row(summary(case, out)))
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("cases", nargs="+")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--sample", type=int, default=150, help="mutants per port (default 150; 0: all)")
    r.add_argument("--density", type=float, help="instead of --sample: this share of every method's mutants")
    r.add_argument("--floor", type=int, default=5, help="with --density: at least this many per method (default 5)")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs())
    r.add_argument("--case-jobs", type=int, default=1, help="cases to run concurrently")
    r.add_argument("--full", action="store_true", help="prove each mutant from scratch (mutation.py --full)")
    rec = sub.add_parser("record")
    rec.add_argument("case")
    rec.add_argument("run_dir", type=Path)
    rec.add_argument("port", type=Path)
    rf = sub.add_parser("refresh")
    rf.add_argument("cases", nargs="*")
    rf.add_argument("--work", type=Path, required=True)
    rf.add_argument("--run-moved", action="store_true", help="run the cases whose det port moved (oldest first)")
    rf.add_argument(
        "--budget-min", type=float, help="start no case that cannot finish within this many minutes of the start"
    )
    rf.add_argument(
        "--shard", type=_shard_arg, metavar="I/N", help="only shard I of N of the stale cases (balanced by survivors)"
    )
    rf.add_argument("--skip-db2", action="store_true", help="leave the Db2 cases' ledgers for a run with Db2 (#9209)")
    rf.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs())
    rf.add_argument("--case-jobs", type=int, default=1, help="stale cases to refresh concurrently")
    rf.add_argument("--receipts", action="store_true", help="fingerprint-only moves become receipts, not ledger edits")
    rj = sub.add_parser("rejudge")
    rj.add_argument("cases", nargs="+")
    rj.add_argument("--match", required=True, help="regex on the survivor's Java line before the mutation")
    rj.add_argument("--work", type=Path, required=True)
    rj.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs())
    rj.add_argument("--drop-refuted", action="store_true", help="remove the stated claims the run proved wrong")
    mr = sub.add_parser("receipts")
    mr.add_argument("files", nargs="*", type=Path, help="receipts files to merge (one per shard)")
    ou = sub.add_parser("outside")
    ou.add_argument("case")
    ou.add_argument("mutant")
    ou.add_argument("--test", required=True, choices=sorted(OUTSIDE_PROOFS))
    ou.add_argument("--work", type=Path, required=True)
    sb = sub.add_parser("sibling")
    sb.add_argument("case")
    sb.add_argument("sibling")
    sb.add_argument("--work", type=Path, required=True)
    sb.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs())
    rs = sub.add_parser("rescope")
    rs.add_argument("cases", nargs="+")
    rs.add_argument("--work", type=Path, required=True)
    rs.add_argument("--jobs", type=job_cores.jobs, default=_default_jobs())
    sub.add_parser("check")
    sub.add_parser("fetch", help="put the published runs in the working tree (they are not on main)")
    sn = sub.add_parser("snapshot", help="record the run ledgers in the tree, before a run writes more")
    sn.add_argument("dest", type=Path)
    sg = sub.add_parser("stage", help="copy the ledgers written since `snapshot`, with what each replaced")
    sg.add_argument("base", type=Path)
    sg.add_argument("out", type=Path)
    sg.add_argument("name")
    ad = sub.add_parser("adopt", help="put staged ledgers in the tree unless a newer run is there; prints those put")
    ad.add_argument("src", type=Path)
    sc = sub.add_parser("stale-check")
    sc.add_argument("--vs", metavar="REF", help="only the cases this branch changes against REF (merge base)")
    t = sub.add_parser("table")
    t.add_argument("cases", nargs="*")
    st = sub.add_parser("state")
    st.add_argument("case")
    st.add_argument("triage", type=Path, help="a JSON file {mutant id: {verdict, reason}}")
    st.add_argument("--attempts", type=Path, help="survivor_attack.py's DIR/attempts.json")
    sv = sub.add_parser("survivors")
    sv.add_argument("cases", nargs="*")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        return run(args.cases, args.work, args.sample or None, args.seed, args.jobs, args.full, case_jobs=args.case_jobs,
                   sampling={"density": args.density, "floor": args.floor} if args.density is not None else None)  # fmt: skip
    if args.cmd == "record":
        return record(args.case, args.run_dir, args.port)
    if args.cmd == "refresh":
        return refresh(args.cases, args.work, args.run_moved, args.budget_min, args.shard,
                       jobs=args.jobs, case_jobs=args.case_jobs, skip_db2=args.skip_db2, receipts=args.receipts)  # fmt: skip
    if args.cmd == "rejudge":
        return rejudge(args.cases, args.match, args.work, args.jobs, args.drop_refuted)
    if args.cmd == "receipts":
        return merge_receipts(args.files)
    if args.cmd == "outside":
        return outside(args.case, args.mutant, args.test, args.work)
    if args.cmd == "sibling":
        return sibling(args.case, args.sibling, args.work, args.jobs)
    if args.cmd == "rescope":
        return rescope(args.cases, args.work, args.jobs)
    if args.cmd == "fetch":
        print(f"det mutation: {len(fetch())} published file(s) fetched")
        return 0
    if args.cmd == "snapshot":
        snapshot(args.dest)
        return 0
    if args.cmd == "stage":
        print(f"det mutation: {len(stage(args.base, args.out, args.name))} ledger(s) staged", file=sys.stderr)
        return 0
    if args.cmd == "adopt":
        for rel in adopt(args.src):
            print(rel)
        return 0
    if args.cmd == "stale-check":
        return stale_check(args.vs)
    if args.cmd == "table":
        print(table(args.cases or None))
        return 0
    if args.cmd == "state":
        tried = json.loads(args.attempts.read_text(encoding="utf-8")) if args.attempts else {}
        return state(args.case, json.loads(args.triage.read_text(encoding="utf-8")), tried)
    if args.cmd == "survivors":
        print(survivors_table(args.cases or None))
        return 0
    problems, warnings = check()
    for w in warnings:
        print(f"warning: {w}")
    for p in problems:
        print(p)
    print("det mutation: ok" if not problems else f"det mutation: {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
