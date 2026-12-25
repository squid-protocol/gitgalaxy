#!/usr/bin/env python3
r"""
#4048: one evidence record per ported program -- the claim, the oracle, provenance, approval, staleness.

A record is `gitgalaxy-evidence/1` JSON, committed next to the port:

    tests/equivalence/<case>/evidence.json                        an equivalence case's port
    tests/cics_crucible/ports/<case>/<PROGRAM>/evidence.json      a CICS crucible port

and rendered (never edited) to docs/language_status/evidence/ -- git-ignored on main since #4825; evidence-pages.yml
publishes the pages to the `generated` branch. docs/language_status/evidence_records.md explains
the record; the schema is the one approved in the #4048 proposal.

**Status is computed, never stored.** A record stores the fingerprints of the inputs its proof ran against (the
port, the case, the corpus pin, the declared differences, the harness, the oracle, the generator). `status()`
recomputes them from the tree and names every input that changed. Tools write the evidence; only a person writes an
approval (`approve`, below -- and tests/cobol_mainframe/test_evidence.py fails if any other code path writes one).

Staleness policy (owner decision, #4048 Q1): a change to the port, its case, its corpus pin or its declared
differences makes the record stale and fails CI (test_every_committed_record_is_current). A change to the harness,
the oracle or the generator makes it stale too -- it is shown as stale, never as proven -- but it is re-proven by
the scheduled job (.github/workflows/evidence-refresh.yml: `evidence.py refresh --stale`), not by the PR.

Component fingerprints (#4731): the harness, the oracle and the generator are also fingerprinted per component (the
CICS stub and equivalence_cics.py, the Db2 layer, batch file I/O, the LE models, each det module and cobolrt runtime
class, ...; see COMPONENTS), and a record stores the components its target uses under `inputs.<input>.components`. A
record that holds them is stale on that input only when a component it uses changed; one that does not (proven before
#4731) keeps the whole-input comparison. `migrate` adds them where that is sound; `evidence_history.py replay` measures.

Unproven methods (#4255, owner decision Q7): proof_reach sorts the methods no proof runs into stubs, left as
generated, det_helper (#5082: a det translator's own helper -- runProgram, the in_X / out_X codecs ... -- in a file
marked as a det port; proven by the cells that reach its class) and ported_unproven (behaviour the port added that no
proof runs). PORTED_UNPROVEN_POLICY = "block": a
record with any ported_unproven method is NOT proven. "report" (the other value) keeps them as counts only. Stubs and
left-as-generated methods are always counts only.

    python tests/tools/evidence.py status [KEY ...] [--json] [--ci]     # computed status of every record
    python tests/tools/evidence.py prove KEY [KEY ...] | --all           # run the proof and write the record
    python tests/tools/evidence.py refresh --stale                       # re-prove every record that is stale
    python tests/tools/evidence.py migrate [KEY ...] [--check]           # #4731: component fingerprints for current records
    python tests/tools/evidence.py mutation                              # refresh `mutation` from mutation_scores.json
    python tests/tools/evidence.py render [--check]                      # docs/language_status/evidence/
    python tests/tools/evidence.py approve KEY --by NAME --for PURPOSE [--note TEXT]   # a person, at a terminal
    python tests/tools/evidence.py reject  KEY --by NAME --for PURPOSE --note TEXT

KEY is an equivalence case (`carddemo-dateutil`) or a crucible port (`crucible:ca-link-lengths/CALINK`).
`equivalence.py run CASE --record` writes the record of the run it just made.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import datetime
import fnmatch
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "tests" / "tools"
CASES = REPO_ROOT / "tests" / "equivalence"
CRUCIBLE_PORTS = REPO_ROOT / "tests" / "cics_crucible" / "ports"
CRUCIBLE_COVERAGE = REPO_ROOT / "tests" / "cics_crucible" / "coverage.json"
CORPORA = REPO_ROOT / "tests" / "cobol_mainframe" / "corpora.json"
MUTATION_SCORES = REPO_ROOT / "docs" / "language_status" / "mutation_scores.json"
RULES_CATALOGUE = REPO_ROOT / "docs" / "language_status" / "cobolrt_rules.json"
RULES_REL = "docs/language_status/cobolrt_rules.json"
PAGES = REPO_ROOT / "docs" / "language_status" / "evidence"
RECORD_NAME = "evidence.json"
FORMAT = "gitgalaxy-evidence/1"

# ---- the policy switch (#4048 Q7, owner decision 2026-10-04) --------------------------------------------------------
# "block": a port with any ported_unproven method (proof_reach: behaviour the port added that no proof runs) is not
# proven. "report": the methods are counted and shown, and do not change the status. Stubs and left-as-generated
# methods never block under either value. Changing this changes no record: status is computed from the record.
PORTED_UNPROVEN_POLICY = "block"
POLICIES = ("block", "report")

# What a person signs (#4048 Q5). The sign-off is accountability, not COBOL expertise: a named person, not a model,
# took responsibility for accepting this evidence for a stated purpose.
ATTESTATION = ("I reviewed this evidence summary (scenarios run, coverage, unproven methods, declared differences) "
               "and accept it for {purpose}.")  # fmt: skip

# ---- the inputs a proof is fingerprinted against ---------------------------------------------------------------------
INPUTS = ("port", "case", "corpus", "differences", "options", "harness", "oracle", "generator", "rules")
# Q1: stale here fails CI (the PR re-proves). #4704: "options" is the program's resolved compile / runtime options
# (gitgalaxy.core.estate_options.effective_options: installation defaults, the estate's PARM, the case's compiler_options,
# LE / Db2 / CICS options), so changing what an estate compiles or runs under makes its proofs stale. The program's own
# CBL / PROCESS cards are source: the corpus pin fixes them.
BLOCKING = ("port", "case", "corpus", "differences", "options")
SCHEDULED = (
    "harness",
    "oracle",
    "generator",
    "rules",
)  # Q1: stale here is re-proven by the scheduled job (#4713: rules)
MUTATION_INPUTS = ("port", "case", "corpus", "harness", "oracle")  # Q3: the generator alone keeps a score
HARNESS = ("tests/tools/equivalence.py", "tests/tools/equivalence_common.py", "tests/tools/equivalence_java.py",
           "tests/tools/equivalence_inputs.py", "tests/tools/equivalence_cics.py",
           "tests/tools/equivalence_cics_compare.py",
           "tests/tools/equivalence_cics_containers.py", "tests/tools/equivalence_cics_filecontrol.py",
           "tests/tools/equivalence_cics_conditions.py",
           "tests/tools/equivalence_cics_faults.py",
           "tests/tools/equivalence_cics_tempstorage.py",
           "tests/tools/equivalence_cics_taskcontrol.py",
           "tests/tools/equivalence_cics_counters.py",
           "tests/tools/equivalence_cics_program.py",
           "tests/tools/equivalence_cics_storage.py",
           "tests/tools/equivalence_cics_system.py",
           "tests/tools/equivalence_cics_tdqueue.py",
           "tests/tools/equivalence_cics_terminal.py",
           "tests/tools/equivalence_cics_web.py",
           "tests/tools/equivalence_cics_pointer.py",
           "tests/tools/equivalence_call.py",
           "tests/tools/equivalence_cache.py", "tests/tools/equivalence_db2.py", "tests/tools/equivalence_oracle.py",
           "tests/tools/cobol_coverage.py", "tests/tools/java_target_matrix.py",
           "tests/tools/equivalence_ims.py")  # fmt: skip
CRUCIBLE_HARNESS = (*HARNESS, "tests/tools/cics_crucible.py", "tests/tools/cics_crucible_compare.py")
ORACLE = ("tests/equivalence/gnucobol.Dockerfile", "tests/equivalence/gnucobol-db2.Dockerfile",
          "tests/equivalence/odbc_cli.pin",
          "tests/equivalence/cics/**", "tests/equivalence/le/**", "tests/equivalence/le_conditions/**",
          "tests/equivalence/faults/**",
          "tests/equivalence/db2/**", "tests/tools/equivalence_sql.py", "tests/equivalence/ims/ggdli.c")  # fmt: skip
GENERATOR = ("gitgalaxy/tools/cobol_to_java/**",)  # #4048 Q2 (default): the Java generator, not the whole engine
DET_SOURCE = "det-sweep"  # #4767: proof.source of a record built from the det-sweep ledger, not from a committed port
NOT_PORT = ("*/provenance.json", f"*/{RECORD_NAME}")
EMPTY_SHA = hashlib.sha256(b"").hexdigest()

_MODEL_NAMES = re.compile(r"(claude|gpt|gemini|copilot|codex|llama|mistral|\bbot\b|\[bot\]|agent|model|automation)",
                          re.I)  # fmt: skip


# ---- trees and digests ---------------------------------------------------------------------------------------------
def _git(*args: str, binary: bool = False) -> Any:
    proc = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, check=False)  # noqa: S603, S607
    if proc.returncode != 0:
        return None
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


@functools.lru_cache(maxsize=1)
def _files_now() -> tuple[str, ...]:
    """Every file of the working tree git would commit (tracked + untracked, not ignored), repo-relative."""
    out = _git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if out is None:
        raise RuntimeError("evidence: the repo's file list needs git (git ls-files)")
    return tuple(sorted({p for p in out.split("\0") if p and (REPO_ROOT / p).is_file()}))


@functools.lru_cache(maxsize=8)
def _files_at(commit: str) -> tuple[str, ...] | None:
    out = _git("ls-tree", "-r", "-z", "--name-only", commit)
    return None if out is None else tuple(sorted(p for p in out.split("\0") if p))


@functools.lru_cache(maxsize=4096)
def _match_cached(files: tuple[str, ...], patterns: tuple[str, ...], exclude: tuple[str, ...]) -> tuple[str, ...]:
    def matcher(pats: tuple[str, ...]) -> Any:
        exact = frozenset(pats)  # a path equal to the pattern matches even when it holds glob characters
        rx = re.compile("|".join(fnmatch.translate(p) for p in pats)).match if pats else None
        return lambda p: p in exact or (rx is not None and rx(p) is not None)

    hit, skip = matcher(patterns), matcher(exclude)
    return tuple(p for p in files if hit(p) and not skip(p))


def _match(files: tuple[str, ...], patterns: list[str], exclude: list[str]) -> list[str]:
    """The files a spec's patterns select (fnmatchcase or equal), minus its excludes. One compiled alternation per list
    and the result memoised per (files, spec): a ledger check asks for every case's specs over the same file list."""
    return list(_match_cached(tuple(files), tuple(patterns), tuple(exclude)))


_SNAPSHOT: dict[str, dict[Any, Any]] | None = None


@contextlib.contextmanager
def tree_snapshot() -> Iterator[None]:
    """#11762: treat the working tree as unchanging for this block, so tree_sha256 reads each file once however many
    cases share it (a report build read 1,000 files 238,000 times; minutes on a Windows runner). Nests: an inner block
    shares the outer one's reads, dropped when the outer block ends. Only around code that writes no fingerprinted
    file: an edit made inside the block is not seen until it ends."""
    global _SNAPSHOT
    if _SNAPSHOT is not None:
        yield
        return
    _SNAPSHOT = {"bytes": {}, "digest": {}}
    try:
        yield
    finally:
        _SNAPSHOT = None


def _tree_bytes(p: str) -> bytes:
    """A working-tree file's bytes, read once per tree_snapshot() block."""
    path = REPO_ROOT / p
    if _SNAPSHOT is None:
        return path.read_bytes()
    if path not in _SNAPSHOT["bytes"]:
        _SNAPSHOT["bytes"][path] = path.read_bytes()
    return _SNAPSHOT["bytes"][path]


def tree_sha256(paths: list[str], read: Any = None) -> str:
    """sha256 over sorted repo-relative paths, each fed as `path \\0 bytes \\0` (equivalence_cache.engine_hash's
    scheme, repo-relative so the digest is the same in every checkout)."""
    names = sorted(paths)
    snap = None if read else _SNAPSHOT  # (a caller's own reader, e.g. a historical commit, is never cached)
    key = (str(REPO_ROOT), tuple(names))
    if snap is not None and key in snap["digest"]:
        return snap["digest"][key]
    h = hashlib.sha256()
    for p in names:
        data = read(p) if read else _tree_bytes(p)
        h.update(p.encode() + b"\0" + data + b"\0")
    if snap is not None:
        snap["digest"][key] = h.hexdigest()
    return h.hexdigest()


def json_sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---- #4731: component fingerprints ---------------------------------------------------------------------------------
# One harness / oracle / generator fingerprint covering everything staled every record on any edit. Each of those three
# inputs is now ALSO fingerprinted per component (a partition of the same files: every file is in exactly one
# component, the remainder in "<input>:core"), and a record stores the components ITS target uses. A record whose
# stored input carries `components` is stale on that input only when a component it uses changed; one without them
# (proven before #4731) keeps the whole-input comparison until it is re-proven or migrated (`evidence.py migrate`).
# Conservative by construction: a component is unused only where the code path is known not to run for the target
# (the `why` of each below, pinned by tests/cobol_mainframe/test_evidence_components.py); whatever is not attributable
# is "<input>:core", used by every target, and a crucible port uses every component.
#
# What the generator input is for a record: the proof generates the WHOLE estate's Java with the cobol-to-java controller
# and its forges (core: every forge, java_target, CicsSpec ... -- a forge change can break any case's build, so no case is
# spared it), overlays the port, and runs it. The deterministic translator (det/*.py) and its runtime (det/cobolrt) run
# in a record's proof only for a case that LINKs programs (equivalence_java.linked_programs: P.translate), and the
# harness imports a few det modules (source; cvda / cics through equivalence_cics). A port that names a runtime class
# ships it. Everything else under det/ is unused by a record whose case does neither.
COMPONENT_INPUTS = ("harness", "oracle", "generator")
RT_DIR = "gitgalaxy/tools/cobol_to_java/det/cobolrt/"
DET_DIR = "gitgalaxy/tools/cobol_to_java/det/"
_ALWAYS_DET = ("__init__", "source")  # the package; equivalence_common imports det.source (bms_copybooks): any case
_CICS_DET = ("cics", "cvda")  # equivalence_cics imports them: wherever harness:cics is used


@dataclass
class Use:
    """What decides whether a target uses a component: its kind, Db2 flag, LINKed programs and (generator) its port's Java."""

    kind: str
    db2: bool
    programs: bool = False
    port_text: Callable[[], str] = lambda: ""
    ims: bool = False  # #4893: a batch DL/I case (its "ims" section)

    @property
    def crucible(self) -> bool:
        return self.kind == "crucible"

    @property
    def online(self) -> bool:
        return self.kind in ("cics", "crucible")

    @property
    def cics_harness(self) -> bool:
        return self.kind != "batch" or self.db2

    @property
    def det_all(self) -> bool:
        return self.crucible or self.programs


@dataclass(frozen=True)
class Component:
    name: str
    input: str
    paths: tuple[str, ...]
    uses: Callable[[Use], bool]
    why: str = ""


# Everything else of each input is "<input>:core", used by every target.
COMPONENTS: tuple[Component, ...] = (
    Component(
        "harness:cics",
        "harness",
        (
            "tests/tools/equivalence_cics.py",
            "tests/tools/equivalence_cics_compare.py",
            "tests/tools/equivalence_cics_containers.py",
            "tests/tools/equivalence_cics_filecontrol.py",
            "tests/tools/equivalence_cics_conditions.py",
            "tests/tools/equivalence_cics_faults.py",
            "tests/tools/equivalence_cics_tempstorage.py",
            "tests/tools/equivalence_cics_taskcontrol.py",
            "tests/tools/equivalence_cics_counters.py",
            "tests/tools/equivalence_cics_program.py",
            "tests/tools/equivalence_cics_storage.py",
            "tests/tools/equivalence_cics_system.py",
            "tests/tools/equivalence_cics_tdqueue.py",
            "tests/tools/equivalence_cics_terminal.py",
            "tests/tools/equivalence_cics_web.py",
            "tests/tools/equivalence_cics_pointer.py",
        ),  # #5274: its families
        lambda u: u.cics_harness,
        "run_case for kind cics; batch Db2 SQL faults and call arg encoding import it; a plain batch run never does",
    ),
    Component(
        "harness:call",
        "harness",
        ("tests/tools/equivalence_call.py",),
        lambda u: u.kind in ("call", "crucible"),
        "run_case for kind call only",
    ),
    Component(
        "harness:db2",
        "harness",
        ("tests/tools/equivalence_db2.py",),
        lambda u: u.db2 or u.crucible,
        "the Db2 container / tables / JDBC props: Db2 cases only",
    ),
    Component(
        "harness:crucible",
        "harness",
        ("tests/tools/cics_crucible.py", "tests/tools/cics_crucible_compare.py"),
        lambda u: u.crucible,
        "the crucible runner",
    ),
    Component(
        "oracle:image-db2",
        "oracle",
        ("tests/equivalence/gnucobol-db2.Dockerfile", "tests/equivalence/odbc_cli.pin"),
        lambda u: u.db2,
        "the Db2 CLI layer of the oracle image",
    ),
    Component(
        "oracle:le",
        "oracle",
        ("tests/equivalence/le/**",),
        lambda u: True,
        "the LE service models (CEEDAYS, COBDATFT) are linked into every batch, call and CICS program",
    ),
    Component(
        "oracle:le-conditions",
        "oracle",
        ("tests/equivalence/le_conditions/**",),
        lambda u: u.kind == "call" or _names(u, "Ceecond"),
        "#11114 (L8): ceecond.c and ggframes.c are linked only into a program that calls CEEHDLR / CEEHDLU / CEESGL: "
        "a port naming Ceecond, and every CALL-interface case (the kind that holds the component when no port does)",
    ),
    Component(
        "oracle:cics-stub",
        "oracle",
        ("tests/equivalence/cics/**",),
        lambda u: u.online,
        "ggcics.c, its spec and the DFH copybooks: linked into CICS tasks only",
    ),
    Component(
        "oracle:db2",
        "oracle",
        ("tests/equivalence/db2/**", "tests/tools/equivalence_sql.py"),
        lambda u: u.db2,
        "ggsql.c / ggsqlrun.c, the Db2 units of work and the SQL precompiler: Db2 cases only",
    ),
    Component(
        "harness:ims",
        "harness",
        ("tests/tools/equivalence_ims.py",),
        lambda u: u.ims,
        "the DL/I databases' DBD / PSB reading, seeds and comparison: IMS cases only",
    ),
    Component(
        "oracle:ims",
        "oracle",
        ("tests/equivalence/ims/ggdli.c",),
        lambda u: u.ims,
        "ggdli.c, the DL/I model: linked into IMS cases only",
    ),
    Component(
        "oracle:file-io",
        "oracle",
        ("tests/equivalence/faults/ggfault.c",),
        lambda u: u.kind == "batch",
        "the LD_PRELOAD file I/O fault injector: batch steps only",
    ),
)


def _names(u: Use, *stems: str) -> bool:
    text = u.port_text()
    words = _words(text)  # a stem of word characters is named exactly when it is one of the text's \w+ runs
    return any(s in words if _WORD.fullmatch(s) else re.search(rf"\b{s}\b", text) for s in stems)


_WORD = re.compile(r"\w+")


@functools.lru_cache(maxsize=64)
def _words(text: str) -> frozenset[str]:
    return frozenset(_WORD.findall(text))


@functools.lru_cache(maxsize=4096)
def _java_code(text: str) -> str:
    """Java source without comments (a class named in a comment is not a reference)."""
    return re.sub(r"(?<![:\"'])//[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


@functools.lru_cache(maxsize=256)
def det_imports(source: str) -> frozenset[str]:
    """The det/ modules a det module's source imports, anywhere in it (a function-level import counts)."""
    import ast  # noqa: PLC0415

    pkg = "gitgalaxy.tools.cobol_to_java.det"
    out: set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return frozenset()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            m = n.module or ""
            if n.level:
                out |= {m.split(".")[0]} if m else {a.name for a in n.names}
            elif m == pkg:
                out |= {a.name for a in n.names}
            elif m.startswith(pkg + "."):
                out.add(m[len(pkg) + 1 :].split(".")[0])
        elif isinstance(n, ast.Import):
            out |= {a.name[len(pkg) + 1 :].split(".")[0] for a in n.names if a.name.startswith(pkg + ".")}
    return frozenset(out)


@functools.lru_cache(maxsize=256)
def _partition(
    input_name: str, matched: tuple[str, ...]
) -> tuple[dict[str, list[str]], dict[str, str], dict[str, str]]:
    """(component -> its files, runtime classes, det modules) of an input's matched files: pure in its arguments, and
    the same for every target and edit that matches the same files, so memoised (callers only read the result)."""
    left = set(matched)
    parts: dict[str, list[str]] = {}
    for c in COMPONENTS:
        if c.input == input_name:
            hit = [p for p in sorted(left) if any(p == pat or fnmatch.fnmatchcase(p, pat) for pat in c.paths)]
            if hit:
                parts[c.name] = hit
                left -= set(hit)
    rt: dict[str, str] = {}  # generator: the runtime classes, then the det modules
    det: dict[str, str] = {}
    if input_name == "generator":
        rt = {p: p[len(RT_DIR) :] for p in sorted(left) if p.startswith(RT_DIR)}
        det = {p: p[len(DET_DIR) :][:-3] for p in sorted(left)
               if p.startswith(DET_DIR) and p.endswith(".py") and "/" not in p[len(DET_DIR) :]}  # fmt: skip
        left -= set(rt) | set(det)
    if left:
        parts[f"{input_name}:core"] = sorted(left)
    return parts, rt, det


def component_shas(
    input_name: str, matched: list[str], t: Target, files: tuple[str, ...], read: Any = None
) -> dict[str, str]:
    """{component: sha256} of the components of `input_name` this target USES, over the input's matched files."""
    parts, rt, det = _partition(input_name, tuple(matched))

    def source(p: str) -> str:
        return (read(p) if read else _tree_bytes(p)).decode("utf-8", "replace")

    def port_text() -> str:
        return " ".join(
            _java_code(source(p))
            for p in _match(files, t.specs["port"]["paths"], t.specs["port"]["exclude"])
            if p.endswith(".java")
        )

    u = Use(t.kind, t.db2, t.programs, functools.lru_cache(maxsize=1)(port_text), t.ims)
    out: dict[str, str] = {}
    for c in COMPONENTS:
        if c.name in parts and (u.crucible or c.uses(u)):
            out[c.name] = tree_sha256(parts[c.name], read)
    if f"{input_name}:core" in parts:
        out[f"{input_name}:core"] = tree_sha256(parts[f"{input_name}:core"], read)
    if det:
        used = (
            set(det.values())
            if u.det_all
            else _closure(
                {*_ALWAYS_DET, *(_CICS_DET if u.cics_harness else ())},
                {m: det_imports(source(p)) for p, m in det.items()},
            )
        )
        for p, m in det.items():
            if m in used:
                out[f"generator:det/{m}"] = tree_sha256([p], read)
    if rt:
        stems = {Path(rel).stem: p for p, rel in rt.items() if rel.endswith(".java")}
        code = {s: _java_code(source(p)) for s, p in stems.items()}
        used = set(stems) if u.det_all else _closure({s for s in stems if _names(u, s)}, _rt_edges(tuple(code.items())))
        for p, rel in rt.items():
            if not rel.endswith(".java") or Path(rel).stem in used or u.det_all:  # (a non-Java file there: with them)
                out[f"generator:cobolrt/{rel}"] = tree_sha256([p], read)
    return dict(sorted(out.items()))


@functools.lru_cache(maxsize=32)
def _rt_edges(code: tuple[tuple[str, str], ...]) -> dict[str, set[str]]:
    """{runtime class: the runtime classes its code names}."""
    return {s: {x for x, _ in code if _names_class(x, c)} for s, c in code}


@functools.lru_cache(maxsize=65536)
def _names_class(stem: str, code: str) -> bool:
    """Whether `code` names the runtime class `stem` (memoised per pair: an edit re-reads one class, not all of them)."""
    return re.search(rf"\b{stem}\b", code) is not None


def _closure(roots: set[str], edges: dict[str, set[str]]) -> set[str]:
    seen, todo = set(roots), list(roots)
    while todo:
        for nxt in edges.get(todo.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


# ---- what a record is about ------------------------------------------------------------------------------------------
@dataclass
class Target:
    key: str  # "carddemo-dateutil" | "crucible:ca-link-lengths/CALINK"
    kind: str  # batch | call | cics | crucible
    case: str
    program: str
    record: Path
    port_dir: Path  # this program's own port tree
    specs: dict[str, dict[str, Any]] = field(default_factory=dict)
    corpus: dict[str, str] = field(default_factory=dict)
    db2: bool = False
    ims: bool = False  # #4893: the case states IMS DL/I databases
    programs: bool = False  # the case LINKs programs, whose Java the proof translates with det (linked_programs)

    @property
    def slug(self) -> str:
        return self.case if self.kind != "crucible" else f"crucible-{self.case}-{self.program}"


def rel_path(p: Path) -> str:
    return p.resolve().relative_to(REPO_ROOT).as_posix()


@functools.lru_cache(maxsize=1)
def _corpus_refs() -> dict[str, str]:
    return {c["name"]: c["ref"] for c in json.loads(CORPORA.read_text(encoding="utf-8"))["corpora"]}


def _crucible_pin() -> str:
    sys.path.insert(0, str(REPO_ROOT / "tests"))
    from _cics_crucible_pin import PINNED_REF  # noqa: PLC0415 -- the pin, read when a crucible record needs it

    return str(PINNED_REF)


def _case_json(case: str) -> dict[str, Any]:
    return dict(json.loads((CASES / case / "case.json").read_text(encoding="utf-8")))


def equivalence_target(case: str) -> Target:
    data = _case_json(case)
    port_case = data.get("port_from", case)
    ports = [port_case, *data.get("uses_ports", [])]
    linked = data.get("programs", [])
    ported = (  # #5162: the cases with a port and their program, read once per target, not once per LINKed program
        {
            other: _case_json(other).get("program", "").upper()
            for other in sorted(p.parent.name for p in CASES.glob("*/case.json"))
            if (CASES / other / "port").is_dir()
        }
        if linked
        else {}
    )
    for extra in linked:  # #4188: a LINKed program's committed model port runs in the proof
        prog = extra["program"].upper()
        for other, other_program in ported.items():
            if other not in ports and other_program == prog:
                ports.append(other)
    corpus = data["corpus"]
    specs = {
        "port": {"paths": [f"tests/equivalence/{c}/port/**" for c in ports], "exclude": list(NOT_PORT)},
        "case": {"paths": [f"tests/equivalence/{case}/**"],
                 "exclude": [f"tests/equivalence/{case}/port/**", f"tests/equivalence/{case}/LICENSE",
                             f"tests/equivalence/{case}/NOTICE", f"tests/equivalence/{case}/{RECORD_NAME}"]},
        "harness": {"paths": list(HARNESS), "exclude": []},
        "oracle": {"paths": list(ORACLE), "exclude": []},
        "generator": {"paths": list(GENERATOR), "exclude": ["*/__pycache__/*"]},
    }  # fmt: skip
    return Target(key=case, kind=data.get("kind", "batch"), case=case, program=data["program"].upper(),
                  record=CASES / case / RECORD_NAME, port_dir=CASES / port_case / "port", specs=specs,
                  corpus={"name": corpus, "ref": _corpus_refs().get(corpus, "")}, db2=bool(data.get("db2")),
                  ims=bool(data.get("ims")), programs=bool(data.get("programs")))  # fmt: skip


def crucible_target(case: str, program: str) -> Target:
    base = f"tests/cics_crucible/ports/{case}"
    specs = {
        # the proof lays every sibling port of the case (a LINK / XCTL runs the sibling's Java)
        "port": {"paths": [f"{base}/*/overlay/**"], "exclude": []},
        "case": {"paths": [f"tests/cics_crucible/strengthened/{case}/**"], "exclude": []},  # #4049, when it exists
        "harness": {"paths": list(CRUCIBLE_HARNESS), "exclude": []},
        "oracle": {"paths": [], "exclude": []},  # the crucible's expected logs: they are the corpus, at the pin
        "generator": {"paths": list(GENERATOR), "exclude": ["*/__pycache__/*"]},
    }
    return Target(key=f"crucible:{case}/{program}", kind="crucible", case=case, program=program,
                  record=CRUCIBLE_PORTS / case / program / RECORD_NAME, port_dir=CRUCIBLE_PORTS / case / program / "overlay",
                  specs=specs, corpus={"name": "cics-crucible", "ref": _crucible_pin()})  # fmt: skip


def target(key: str) -> Target:
    if key.startswith("crucible:"):
        case, _, program = key[len("crucible:") :].partition("/")
        return crucible_target(case, program.upper())
    return equivalence_target(key)


def targets() -> list[Target]:
    """Every committed port: the equivalence cases with a port/, then the crucible ports."""
    out = [equivalence_target(p.parent.name) for p in sorted(CASES.glob("*/port")) if p.is_dir()]
    out += [
        crucible_target(p.parent.name, p.name) for p in sorted(CRUCIBLE_PORTS.glob("*/*")) if (p / "overlay").is_dir()
    ]
    return out


def det_targets() -> list[Target]:
    """#4767: the equivalence cases with no committed port whose record is the det port's (proof.source == det-sweep)."""
    out = []
    for p in sorted(CASES.glob("*/" + RECORD_NAME)):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if (rec.get("proof") or {}).get("source") == DET_SOURCE and (p.parent / "case.json").is_file():
            out.append(equivalence_target(p.parent.name))
    return out


def port_files(t: Target) -> list[str]:
    """The program's own port files (repo-relative): the overlay tree the record's claim is about."""
    root = rel_path(t.port_dir)
    return _match(_files_now(), [f"{root}/**"], list(NOT_PORT))


def options_input(t: Target) -> dict[str, Any]:
    """#4704: the fingerprint of the program's resolved options -- read from the estate options file and the case in the
    tree now (not from `files`: a historical commit's mutation score does not use this input). `sha256` hashes every
    value (no provenance: a changed note is not a changed option); `semantic_sha256` only the options cobc and the det
    port act on; `legacy_semantic_sha256` the same without the estate's file, which is what a record written before
    this input existed was proven under (see changed)."""
    from gitgalaxy.core.estate_options import effective_options  # noqa: PLC0415 -- the resolver, read when a record needs it

    case = {} if t.kind == "crucible" else _case_json(t.case)
    eff = effective_options(case, program=t.program)
    fp = eff.fingerprint()
    legacy = effective_options(case, estate={}, program=t.program)
    return {"sha256": json_sha256(fp), "semantic_sha256": json_sha256(fp["semantic"]),
            "legacy_semantic_sha256": json_sha256(legacy.semantic()), "estate": fp["estate"], "effective": fp,
            "runtime_sha256": json_sha256(fp["runtime"])}  # fmt: skip


def runtime_line(options: dict[str, Any] | None) -> str | None:
    """#4707: the LE / Db2 / CICS options a record's proof ran under, as one line: the hash of the runtime section
    (computed from `effective.runtime`, so a record that stores no `runtime_sha256` shows the same), the option count
    per section and every `section.NAME=value`. None when the record holds none (proven before #4704 / #4707)."""
    runtime = ((options or {}).get("effective") or {}).get("runtime") or {}
    runtime = {sec: items for sec, items in runtime.items() if items}
    if not runtime:
        return None
    counts = ", ".join(f"{sec} {len(items)}" for sec, items in sorted(runtime.items()))
    values = ", ".join(f"{sec}.{k}={v}" for sec, items in sorted(runtime.items()) for k, v in sorted(items.items()))
    return f"`{json_sha256(runtime)[:16]}` ({counts}): {values}"


def compiler_line(options: dict[str, Any] | None) -> str | None:
    """#4707: the compiler options a record's proof ran under, as one line: the hash of the semantic section (the
    options cobc and the det port act on; computed from `effective.semantic`, so a record that stores no
    `semantic_sha256` shows the same), the count and every `NAME=value`. None when the record holds none."""
    semantic = ((options or {}).get("effective") or {}).get("semantic") or {}
    if not semantic:
        return None
    values = ", ".join(f"{k}={v}" for k, v in sorted(semantic.items()))
    return f"`{json_sha256(semantic)[:16]}` ({len(semantic)}): {values}"


def spec_inputs(t: Target, files: Any, read: Any = None, names: Any = None) -> dict[str, Any]:
    """The fingerprints of the target's file-spec inputs (port, case, harness, oracle, generator) over `files`; the
    harness / oracle / generator ones carry their per-component fingerprints (#4731). `names`: only those inputs."""
    out: dict[str, Any] = {}
    for name, spec in t.specs.items():
        if names is not None and name not in names:
            continue
        matched = _match(files, spec["paths"], spec["exclude"])
        out[name] = {"paths": spec["paths"], "files": len(matched), "sha256": tree_sha256(matched, read)}
        if name in COMPONENT_INPUTS:  # #4731: the same files, per component (those this target uses)
            out[name]["components"] = component_shas(name, matched, t, files, read)
    return out


def rules_input(exercised_rules: Iterable[str] | None = None, read: Any = None) -> dict[str, Any]:
    """#4713: Fingerprint of docs/language_status/cobolrt_rules.json, plus per-rule digests for exercised rules."""
    if read is not None:
        raw = read(RULES_REL)
    else:
        raw = _tree_bytes(str(RULES_CATALOGUE)) if RULES_CATALOGUE.is_file() else b""
    out: dict[str, Any] = {"path": RULES_REL, "sha256": hashlib.sha256(raw).hexdigest()}
    ids = sorted({str(r) for r in (exercised_rules or ()) if r})
    if ids and raw:
        try:
            cat = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            cat = {}
        by_id = {r["id"]: r for r in cat.get("rules", []) if isinstance(r, dict) and "id" in r}
        out["by_id"] = {rid: json_sha256(by_id.get(rid)) for rid in ids}
    return out


def compute_inputs(t: Target, differences: list[Any] | None = None, files: Any = None,
                   read: Any = None, exercised_rules: Iterable[str] | None = None) -> dict[str, Any]:  # fmt: skip
    """The fingerprints of the target's inputs in the tree now (or, with files / read, at a commit)."""
    files = files if files is not None else _files_now()
    out = spec_inputs(t, files, read)
    out["corpus"] = {**t.corpus, "sha256": json_sha256(t.corpus)}
    out["differences"] = {"sha256": json_sha256(differences or [])}
    out["options"] = options_input(t)
    out["rules"] = rules_input(exercised_rules, read=read)
    out["digest"] = json_sha256({k: out[k]["sha256"] for k in INPUTS})
    return out


def inputs_at(t: Target, commit: str) -> dict[str, Any] | None:
    """compute_inputs at an earlier commit (git history), for a mutation score judged there; None without it."""
    files = _files_at(commit)
    if files is None:
        return None

    def read(p: str) -> bytes:
        return _git("show", f"{commit}:{p}", binary=True) or b""

    at = Target(**{**t.__dict__, "corpus": dict(t.corpus)})
    if t.kind == "crucible":
        # the manifest, or (a commit from before it) the legacy one-line constant
        pins = _git("show", f"{commit}:tests/crucible_pins.toml")
        m = re.search(r'^\[cics\]\n(?:(?!\[).*\n)*?ref = "(.*)"', pins or "", re.M)
        if not m:
            m = re.search(r'^PINNED_REF = "(.*)"', _git("show", f"{commit}:tests/_cics_crucible_pin.py") or "", re.M)
        at.corpus["ref"] = m.group(1) if m else ""
    else:
        manifest = _git("show", f"{commit}:tests/cobol_mainframe/corpora.json")
        refs = {c["name"]: c["ref"] for c in json.loads(manifest)["corpora"]} if manifest else {}
        at.corpus["ref"] = refs.get(t.corpus["name"], "")
    return compute_inputs(at, [], files, read)


def changed(stored: dict[str, Any] | None, now: dict[str, Any], names: tuple[str, ...] = INPUTS) -> list[str]:
    if not stored:
        return list(names)
    out = []
    for n in names:
        if n == "options" and not stored.get(n):
            # #4704: a record from before this input existed was proven under the harness's own reading of the options
            # (IBM's defaults, the case's compiler_options, the program's cards): still current while the estate's file
            # changes no option the harness acts on. The next proof stores the full input.
            if now[n]["semantic_sha256"] != now[n]["legacy_semantic_sha256"]:
                out.append(n)
        elif n == "rules":
            # #4713: a record from before this input existed stays current until its next proof records `rules`.
            # Once recorded, changing any exercised rule's catalogue entry (or the whole catalogue when `by_id` is absent)
            # marks the record stale on `rules`.
            sr = stored.get(n)
            if not sr:
                continue
            if sr.get("sha256") != now[n]["sha256"]:
                s_by, n_by = sr.get("by_id"), now[n].get("by_id")
                if isinstance(s_by, dict) and isinstance(n_by, dict):
                    if any(s_by.get(rid) != n_by.get(rid) for rid in s_by):
                        out.append(n)
                else:
                    out.append(n)
        elif (stored.get(n) or {}).get("sha256") != now[n]["sha256"]:
            comps = component_changed(stored.get(n) or {}, now[n])
            if comps is None or comps:  # (None: a whole-input record; [] only a component this target never uses)
                out.append(n)
    return out


def component_changed(stored: dict[str, Any], now: dict[str, Any]) -> list[str] | None:
    """#4731: the components (that the tree's target uses) whose fingerprint differs from the record's; None when the
    comparison cannot be made per component (a record proven before #4731 stored none: the whole input then decides),
    [] when the whole input changed but no component this target uses did. A used component the record does not
    hold counts as changed."""
    sc, nc = stored.get("components"), now.get("components")
    if not isinstance(sc, dict) or not isinstance(nc, dict):
        return None
    return sorted(c for c, sha in nc.items() if sc.get(c) != sha)


# ---- the sections tools write ----------------------------------------------------------------------------------------
def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def harness_commit() -> str:
    head = (_git("rev-parse", "HEAD") or "").strip()
    # tracked files only: the records this run writes (untracked until committed) are not the harness
    dirty = (_git("status", "--porcelain", "--untracked-files=no", "--", "tests/tools", "tests/equivalence",
                  "tests/cics_crucible", "gitgalaxy/tools/cobol_to_java") or "").strip()  # fmt: skip
    return head + ("+uncommitted" if dirty else "")


def proof_section(t: Target, report: dict[str, Any], digest: str) -> dict[str, Any]:
    outputs: dict[str, Any] = {}
    for name, o in (report.get("outputs") or {}).items():
        outputs[name] = {"equal": o.get("equal"), "records": o.get("records", o.get("events"))}
        if o.get("commands"):  # #5229: the CICS commands the scenario's COBOL run executed (the reach's input)
            outputs[name]["commands"] = list(o["commands"])
        if o.get("judged_to"):  # #4173 / #4607 (X6): a task compared only up to a LINK not run or a refused WRITEQ
            outputs[name]["judged_to"] = o["judged_to"]
            if o.get("x6"):  # #4270: or X23, a reference past a stated EIBCALEN
                outputs[name]["assumes"] = o["x6"].get("assumes", "X6")
        elif o.get("x6_padded"):  # X6 (ASSUMED, owner 2026-10-21): the task ran on through a WRITEQ past FROM
            outputs[name]["assumes"], outputs[name]["x6_padded"] = "X6", o["x6_padded"]
    envs = [e["name"] for e in report.get("environments") or []]
    rc = report.get("return_code") or {}
    sysout = report.get("sysout")
    if t.kind == "batch":
        runs, faults = report.get("runs", 1), len(report.get("faults") or [])
    elif t.kind == "call":
        runs, faults = 1, 0
    else:  # cics, crucible: one run per scenario; a scenario with an injected fault is a fault run
        runs = len(outputs)
        faults = sum(1 for o in (report.get("outputs") or {}).values() if o.get("fired") or o.get("sql_faults"))
    return {
        "at": _now_ts(),
        "verdict": "proven" if report.get("proven") else "not-proven",
        "runs": runs, "fault_runs": faults,
        # #4048 follow-up: the batch step run once more through each of these methods (equivalence.py entry runs)
        **({"entry_runs": [e["method"] for e in report["entries"]]} if report.get("entries") else {}),
        "environments": envs if len(envs) > 1 else None,
        "outputs": outputs,
        "return_code_equal": (rc.get("cobol") == rc.get("java")) if rc else None,
        "sysout_compared": sysout.get("compared") if isinstance(sysout, dict) else None,
        "attributes_compared": None,  # #4053: not reported by the harness yet
        "java_failed": bool(report.get("java_failed")),
        # #4449: a CICS port proven through its deployed entry points too (equivalence_cics java-facade side)
        **({"facade": facade_summary(report["facade"])} if report.get("facade") is not None else {}),
        "harness_commit": harness_commit(),
        "inputs_digest": digest,
    }  # fmt: skip


def facade_summary(fc: dict[str, Any]) -> dict[str, Any]:
    """#4449: the java-facade side of a CICS proof, as the record keeps it."""
    outs = fc.get("outputs") or {}
    failed = [{"scenario": n, "why": ("refused: " + o["refused"]) if o.get("refused") else
               f"differs ({o['equal']}/{o['records']} events equal{', files differ' if o.get('files') else ''})"}
              for n, o in sorted(outs.items()) if not o.get("pass")]  # fmt: skip
    return {"verdict": "proven" if fc.get("proven") else "not-proven", "runs": len(outs),
            "passed": sum(1 for o in outs.values() if o.get("pass")),
            "entry_points": [e["method"] for e in fc.get("entry_points") or []],
            "failed": failed, "error": (fc.get("error") or "")[-500:] or None}  # fmt: skip


_FACADE = re.compile(r"public\s+[\w<>.]+\s+(handleTransaction|handleLink)\s*\(")


def port_facades(t: Target) -> list[str]:
    """#4449: the deployed entry points (Spring facades) a CICS equivalence port's own files declare."""
    if t.kind != "cics" or not t.port_dir.is_dir():
        return []
    return sorted({m for f in sorted(t.port_dir.rglob("*.java"), key=lambda q: q.parts)
                   for m in _FACADE.findall(f.read_text(encoding="utf-8"))})  # fmt: skip


def coverage_section(t: Target, report: dict[str, Any], digest: str) -> dict[str, Any] | None:
    if t.kind == "crucible":
        return crucible_coverage(t, sorted((report.get("outputs") or {}).keys()), digest)
    c = report.get("coverage")
    if not c or "paragraphs" not in c:
        return None
    br = c.get("branches") or {}
    return {"paragraphs": {"covered": c["paragraphs"].get("covered"), "live": c["paragraphs"].get("live")},
            "branches": {"covered": br.get("covered"), "total": br.get("total")},
            "uncovered_branches": [{k: u.get(k) for k in ("line", "kind", "outcome", "unit")}
                                   for u in br.get("uncovered") or []],
            "handler_labels": {k: (c.get("handler_labels") or {}).get(k) for k in ("covered", "total")},
            "source": "the proof's own traced COBOL runs (cobol_coverage.py)", "inputs_digest": digest}  # fmt: skip


def crucible_coverage(t: Target, scenarios: list[str], digest: str) -> dict[str, Any] | None:
    """From tests/cics_crucible/coverage.json (#4023): what the program's proof scenarios execute on the COBOL side."""
    ledger = json.loads(CRUCIBLE_COVERAGE.read_text(encoding="utf-8")).get("programs", {})
    rec = ledger.get(f"{t.case}/{t.program}")
    if rec is None:
        return None
    units: set[str] = set()
    outcomes: set[str] = set()
    for sid in scenarios:
        hit = rec["scenarios"].get(sid) or {}
        units.update(hit.get("units", []))
        outcomes.update(hit.get("outcomes", []))
    return {"paragraphs": {"covered": len(units), "live": rec["live"]},
            "branches": {"covered": len(outcomes), "total": rec["outcomes"]},
            "uncovered_branches": None, "handler_labels": None,
            "source": f"tests/cics_crucible/coverage.json#programs/{t.case}/{t.program}",
            "ledger_sha256": json_sha256(rec), "inputs_digest": digest}  # fmt: skip


def _generated_originals(work: Path | None) -> list[Path]:
    """The generated services the port replaced in the proof's project (equivalence_java / cics_crucible keep them
    under generated_before_overlay/ when they lay the overlay)."""
    if work is None or not work.is_dir():
        return []
    return [p for d in work.rglob("generated_before_overlay") if d.is_dir() for p in d.rglob("*.java")]


def reach_section(t: Target, work: Path | None = None, entries: Iterable[str] = ()) -> dict[str, Any]:
    """#4255: which of the port's methods the proof runs (proof_reach), sorted into its four kinds (#5082: det_helper). `entries`:
    the methods the proof also drove the program through (a batch case's entry runs), roots beside PROOF_ROOTS."""
    from gitgalaxy.tools.cobol_to_java import proof_reach  # noqa: PLC0415 -- the engine's, only when a record is made

    own = [REPO_ROOT / p for p in port_files(t) if p.endswith(".java")]
    originals = _generated_originals(work)
    names = {p.name for p in own}
    generated = [p for p in originals if p.name in names]
    report = proof_reach.analyse(own, roots=(*proof_reach.PROOF_ROOTS, *entries), generated=generated)
    unproven = []
    for cls, r in sorted(report.items()):
        for m in r["unproven"]:
            kind = ("stub" if m["stub"] else "left_as_generated" if m["generated"]
                    else "det_helper" if m["det_helper"] else "ported_unproven")  # fmt: skip
            unproven.append({"class": cls, "method": m["method"], "line": m["line"], "kind": kind})
    counts = {
        k: sum(1 for m in unproven if m["kind"] == k)
        for k in ("stub", "left_as_generated", "det_helper", "ported_unproven")
    }
    return {"entry_points": sorted({root for r in report.values() for root in r["roots"]}),
            "unproven": unproven, "counts": counts,
            "generated_compared": bool(generated),  # False: "left as generated" could not be told from "ported"
            "port_sha256": tree_sha256(port_files(t))}  # fmt: skip


def oracle_section(t: Target, fp: dict[str, Any] | None) -> dict[str, Any]:
    if t.kind == "crucible":
        return {"kind": "crucible-expected-logs",
                "source": f"cics-crucible {t.corpus['ref']}: each scenario's hand-written expected event log, derived "
                          "from IBM's documentation (its SPEC.md); the java-ported side (runTask) and the java-facade side "
                          "(the deployed entry points, #4343) are compared with it exactly",
                "compiler": None, "image": None, "models": [], "assumptions": None}  # fmt: skip
    case = _case_json(t.case)
    models = _match(_files_now(), list(ORACLE), [])
    return {"kind": "gnucobol-models",
            "compiler": (fp or {}).get("cobc"), "package": (fp or {}).get("gnucobol3"),
            "flags": "-std=ibm -fsign=EBCDIC", "compiler_options": case.get("compiler_options"),
            "image": ({"name": fp["image"]["name"], "id": fp["image"]["id"], "base": fp.get("base"),
                       "matches_pin": fp.get("matches_pin"), "mismatches": fp.get("mismatches")} if fp else None),
            "models": [{"path": p, "sha256": hashlib.sha256((REPO_ROOT / p).read_bytes()).hexdigest()} for p in models],
            "assumptions": None}  # fmt: skip


def provenance_section(t: Target) -> dict[str, Any]:
    prov_path = (t.port_dir / "provenance.json") if t.kind != "crucible" else t.port_dir.parent / "provenance.json"
    if not prov_path.is_file():  # #4048 Q6 (default): a hand port -- a person, named by git where it can be
        first = (
            (_git("log", "--diff-filter=A", "--format=%an|%h|%as", "--", rel_path(t.port_dir)) or "")
            .strip()
            .splitlines()
        )
        author, commit, day = (first[-1].split("|") + ["", "", ""])[:3] if first else ("", "", "")
        return {"written_by": "person", "author": author or None, "first_commit": commit or None,
                "first_committed": day or None, "model": None, "provenance_file": None,
                "note": "a hand port: no porting-loop provenance; author and date from the git history"}  # fmt: skip
    p = json.loads(prov_path.read_text(encoding="utf-8"))
    attempts = p.get("attempts")
    out = {"written_by": "model" if p.get("model") else "det" if p.get("translator") == "det" else "person",
           "model": p.get("model"),
           "backend": p.get("backend") if p.get("backend") != "command" else p.get("command"),
           "attempt": p.get("attempt"), "attempts": len(attempts) if isinstance(attempts, list) else attempts,
           "ticket_sha256": p.get("ticket_sha256"), "porting_rules_sha256": p.get("porting_rules_sha256"),
           "proposed_at": p.get("proposed") or p.get("proposed_at"),
           "generator_version": p.get("generator_version"),  # not recorded by the loop today
           "edited_after": p.get("edited_after"),
           "provenance_file": {"path": rel_path(prov_path), "format": p.get("format"),
                               "sha256": hashlib.sha256(prov_path.read_bytes()).hexdigest()}}  # fmt: skip
    if t.kind == "crucible":
        proof = p.get("proof") or {}
        again = proof.get("reproven") or []
        out["crucible_ref_proven"] = (again[-1] if again else proof).get("crucible_ref")
    return out


def _score(n: int, d: int) -> str:
    return f"{n}/{d}"


def mutation_section(t: Target, existing_mutation: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The port's entry of docs/language_status/mutation_scores.json (#4047), with the inputs it was judged against
    (recomputed at its commit from git history; None in a shallow clone)."""
    if not MUTATION_SCORES.is_file():
        return None
    case_key = t.case if t.kind != "crucible" else f"crucible:{t.case}"
    ports = json.loads(MUTATION_SCORES.read_text(encoding="utf-8"))["ports"]
    e = next((p for p in ports if p["case"] == case_key and p["program"].upper() == t.program), None)
    if e is None:
        return None
    tot = e["total"]
    judged = tot["killed"] + tot["survived"]
    commit = e.get("rejudged", {}).get("commit") or e["commit"]
    at = inputs_at(t, commit)
    inputs = {k: {"sha256": at[k]["sha256"]} for k in MUTATION_INPUTS} if at else None
    if inputs is None:
        old_mut = existing_mutation if existing_mutation is not None else ((load(t) or {}).get("mutation") or {})
        old_commit = (old_mut.get("rejudged") or {}).get("commit") or old_mut.get("commit")
        if old_commit == commit and old_mut.get("inputs"):
            inputs = old_mut["inputs"]
    return {
        "commit": e["commit"],
        "rejudged": e.get("rejudged"),
        "seed": e.get("seed"),
        "mode": e.get("mode"),
        "mutants": e["mutants"],
        "chosen": e["chosen"],
        "killed": tot["killed"],
        "survived": tot["survived"],
        "stillborn": tot["stillborn"],
        "survivors": {k: tot.get(k, 0) for k in ("case_gap", "harness_gap", "equivalent", "unreachable", "untriaged")}
        | ({"declared_difference": tot["declared_difference"]} if tot.get("declared_difference") else {}),  # #5401
        "score_raw": _score(tot["killed"], judged),
        "score_adjusted": _score(tot["killed"], judged - tot.get("equivalent", 0) - tot.get("unreachable", 0)),
        "source": f"docs/language_status/mutation_scores.json#{case_key}/{t.program}",
        "inputs": inputs,
    }


# ---- the record --------------------------------------------------------------------------------------------------------
def new_record(t: Target) -> dict[str, Any]:
    return {"format": FORMAT, "case": t.key if t.kind != "crucible" else f"crucible:{t.case}", "program": t.program,
            "kind": t.kind, "port": None, "inputs": None, "proof": None, "coverage": None, "reach": None,
            "mutation": None, "differences": [], "oracle": None, "provenance": None, "approvals": []}  # fmt: skip


def committed(t: Target) -> dict[str, Any] | None:
    """The record as its file has it (no receipt): what a writer starts from."""
    return json.loads(t.record.read_text(encoding="utf-8")) if t.record.is_file() else None


def load(t: Target) -> dict[str, Any] | None:
    """`committed`, and for one of the repo's own records a matching receipt's fingerprints in place of its own."""
    rec = committed(t)
    if rec is None or not (t.record.is_relative_to(CASES) or t.record.is_relative_to(CRUCIBLE_PORTS)):
        return rec
    receipt = load_receipts().get(t.key)
    return apply_receipt(rec, receipt) if receipt and receipt_applies(rec, receipt) else rec


# ---- receipts (#8033) ------------------------------------------------------------------------------------------------
# A re-proof that moved only fingerprints and timestamps leaves the record on main as it is: the new values go to a
# receipts file published on the `generated` branch, and load() lays them over the record. Everything else is a claim.
RECEIPTS = CASES / "evidence_receipts.json"
RECEIPTS_FORMAT = "evidence-receipts/1"
_RECEIPT_FIELDS = ("inputs", "proof.at", "proof.harness_commit", "proof.inputs_digest", "coverage.inputs_digest",
                   "oracle.models", "oracle.image.id")  # fmt: skip
_DET_RECEIPT_FIELDS = ("proof.det_sweep.ledger_sha256", "proof.det_sweep.measured_at",
                       "proof.det_sweep.stale_inputs", "coverage.source")  # a det record's: they name the sweep's commit  # fmt: skip


def _slots(rec: dict[str, Any]) -> Iterable[tuple[str, dict[str, Any], str]]:
    """(field, the dict that holds it, its key) for each receipt field the record has."""
    det = (rec.get("proof") or {}).get("source") == DET_SOURCE
    for field in (*_RECEIPT_FIELDS, *(_DET_RECEIPT_FIELDS if det else ())):
        *parents, key = field.split(".")
        node: Any = rec
        for name in parents:
            node = node.get(name) if isinstance(node, dict) else None
        if isinstance(node, dict) and key in node:
            yield field, node, key


def claim_digest(rec: dict[str, Any]) -> str:
    """sha256 of what the record claims: everything but the receipt fields' values and the approvals (a person's)."""
    claim = json.loads(json.dumps(rec))
    claim.pop("approvals", None)
    for _, node, key in _slots(claim):
        node[key] = "*"  # the value only: a field that appears or goes is a change of claim
    return json_sha256(claim)


def receipt_for(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any] | None:
    """The receipt that stands for `new` over the committed `old`, or None when the record has to be rewritten: its
    claim or a BLOCKING fingerprint moved."""
    claim = claim_digest(new)
    held, now = old.get("inputs") or {}, new.get("inputs") or {}
    if claim != claim_digest(old) or any(held.get(n) != now.get(n) for n in BLOCKING):
        return None
    return {"claim": claim, "at": (new.get("proof") or {}).get("at"),
            "fields": {field: node[key] for field, node, key in _slots(new)}}  # fmt: skip


def receipt_applies(rec: dict[str, Any], receipt: dict[str, Any]) -> bool:
    """The receipt was taken for the record's claim and BLOCKING fingerprints, and is no older than the record: a
    change that rewrote the record leaves an older receipt describing nothing, and it is ignored."""
    fields = receipt.get("fields")
    inputs = fields.get("inputs") if isinstance(fields, dict) else None
    held = rec.get("inputs") or {}
    return (isinstance(inputs, dict) and receipt.get("claim") == claim_digest(rec)
            and all(inputs.get(n) == held.get(n) for n in BLOCKING)
            and str(receipt.get("at") or "") >= str((rec.get("proof") or {}).get("at") or ""))  # fmt: skip


def apply_receipt(rec: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
    out = json.loads(json.dumps(rec))
    for field, node, key in list(_slots(out)):
        if field in receipt["fields"]:
            node[key] = receipt["fields"][field]
    return out


def read_receipts_file(path: Path | None = None) -> dict[str, Any]:
    """{"records": {key: receipt}, "refreshed": stamp or None}; empty when there is no file or it cannot be read (a
    reader then sees the committed records)."""
    try:
        data = json.loads((path or RECEIPTS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or data.get("format") != RECEIPTS_FORMAT:
        data = {}
    records, stamp = data.get("records"), data.get("refreshed")
    return {"records": {k: r for k, r in records.items() if isinstance(r, dict)} if isinstance(records, dict) else {},
            "refreshed": stamp if isinstance(stamp, dict) else None}  # fmt: skip


_receipts_cache: dict[tuple[str, int, int], dict[str, Any]] = {}


def load_receipts() -> dict[str, Any]:
    """The records' receipts of RECEIPTS, parsed once per version of the file (load() is called per record)."""
    try:
        st = RECEIPTS.stat()
    except OSError:
        return {}
    version = (str(RECEIPTS), st.st_mtime_ns, st.st_size)
    if version not in _receipts_cache:
        _receipts_cache.clear()
        _receipts_cache[version] = read_receipts_file()["records"]
    return _receipts_cache[version]


def write_receipts(records: dict[str, Any], stamp: dict[str, Any] | None) -> None:
    """Deterministic, so an unchanged set is an unchanged file (and `generated_branch.py publish` commits nothing)."""
    about = ("#8033: evidence record receipts -- per record, the fingerprints and times its committed evidence.json was "
             "last re-proven with, the claim unchanged; `refreshed` names the last full Evidence Refresh that needed "
             "nothing on main (release_evidence_gate.py). Written in Evidence Refresh; on the `generated` branch.")  # fmt: skip
    body = {"format": RECEIPTS_FORMAT, "about": about, "refreshed": stamp, "records": dict(sorted(records.items()))}
    RECEIPTS.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    _receipts_cache.clear()


def keep_receipt(t: Target, before: bytes | None) -> bool:
    """After a re-proof of `t`: when only receipt fields moved from `before`, put the record's bytes back and keep the
    new values as its receipt. True when it did."""
    new = committed(t)
    if before is None or new is None:
        return False
    receipt = receipt_for(json.loads(before.decode("utf-8")), new)
    if receipt is None:
        return False
    t.record.write_bytes(before)
    held = read_receipts_file()
    write_receipts({**held["records"], t.key: receipt}, held["refreshed"])
    return True


def merge_receipts(files: list[Path], refreshed: str | None = None) -> int:
    """The current receipts and each shard's `files`, the newest per record (`at`), into the receipts file; those the
    committed records no longer need (they do not apply, or say what the record says) are dropped. `refreshed`: the
    commit of a full refresh that needed nothing on main."""
    held = read_receipts_file()
    best, stamp = held["records"], held["refreshed"]
    for f in files:
        for key, r in read_receipts_file(f)["records"].items():
            if key not in best or str(r.get("at") or "") >= str(best[key].get("at") or ""):
                best[key] = r
    records = {t.key: committed(t) for t in [*targets(), *det_targets()]}
    kept = {k: r for k, r in best.items()
            if (rec := records.get(k)) and receipt_applies(rec, r) and apply_receipt(rec, r) != rec}  # fmt: skip
    if refreshed:
        stamp = {"commit": refreshed, "at": _now_ts()}
    write_receipts(kept, stamp)
    print(f"evidence records: {len(kept)} receipt(s) kept of {len(best)}, from {len(files)} file(s)")
    return 0


def save(t: Target, rec: dict[str, Any]) -> None:
    """Write the tool-owned sections. The approvals on disk are kept exactly as they are: a tool never writes one."""
    old = committed(t)
    rec = {**rec, "approvals": (old or {}).get("approvals", [])}
    t.record.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def record_proof(t: Target, report: dict[str, Any], work: Path | None = None) -> dict[str, Any]:
    """Write the record of a proof that just ran on the committed port and case (report = its report.json)."""
    rec = committed(t) or new_record(t)
    # #4706: the options the harness found this port's proof cannot claim (equivalence_common.option_differences)
    # are its declared differences of kind "option", replaced by every proof; any other declared difference stays
    rec["differences"] = [
        d for d in rec.get("differences") or [] if not (isinstance(d, dict) and d.get("kind") in ("option", "declared"))
    ]
    rec["differences"] += report.get("option_differences") or []
    rec["differences"] += report.get("declared_differences") or []  # #7646: the case's declared_differences
    rt_rules = report.get("runtime_rules")
    exercised_ids = sorted((rt_rules or {}).get("counts", {})) or None
    inputs = compute_inputs(t, rec.get("differences"), exercised_rules=exercised_ids)
    own = port_files(t)
    rec.update({
        "port": {"paths": own, "sha256": tree_sha256(own),
                 "entry_points": None},  # filled from reach below
        "inputs": inputs,
        "proof": proof_section(t, report, inputs["digest"]),
        "coverage": coverage_section(t, report, inputs["digest"]),
        "reach": reach_section(t, work, [e["method"] for e in report.get("entries") or []]
                               + [e["method"] for e in (report.get("facade") or {}).get("entry_points") or []]),
        "mutation": mutation_section(t, rec.get("mutation")),
        "oracle": oracle_section(t, report.get("oracle")),
        "provenance": provenance_section(t),
    })  # fmt: skip
    if rt_rules:
        rec["runtime_rules"] = rt_rules
    else:
        rec.pop("runtime_rules", None)
    rec["port"]["entry_points"] = rec["reach"]["entry_points"]
    save(t, rec)
    return rec


def det_only(t: Target) -> bool:
    """#4767 (owner 2026-10-30): an equivalence case with no committed port files is judged by its det port."""
    return t.kind != "crucible" and not port_files(t)


def ledger_uncovered(entry: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The det-sweep ledger entry's uncovered branch outcomes ("704:false", "202:WHEN@209") as record rows, or None when
    the entry keeps no list. The ledger names no unit or kind, so those are None. Before this the record wrote [], so
    every stated infeasible outcome looked reached once the report read the record (zECS ECS001 L5 -> L1)."""
    listed = (entry.get("uncovered") or {}).get("branches")
    if listed is None:
        return None
    rows = []
    for u in listed:
        ln, _, outcome = str(u).partition(":")
        rows.append({"line": int(ln), "kind": None, "outcome": outcome, "unit": None})
    return rows


def record_det_port(t: Target, ledger: dict[str, Any] | None = None, mutation: Any = None) -> dict[str, Any]:
    """Write the record of a case's DET port from the det-sweep coverage ledger (tests/equivalence/det_sweep_coverage).

    The ledger entry exists only while the last sweep proved the case, so it is the det verdict; its paragraph and branch
    coverage, scenario count and measuring commit become the proof and coverage sections, and the det-mutation ledger's
    numbers are added when the case has an entry. The record names its source (proof.source) and the same staleness
    rule applies: the inputs are those of any record. Raises ValueError when the ledger cannot back a record: no entry
    (the sweep did not prove it), or the case or corpus moved since it was measured."""
    import det_coverage_ledger as dcl

    ledger = dcl.load() if ledger is None else ledger
    last = dcl.last_coverage(t.case, ledger)
    if last is None:
        raise ValueError(f"{t.case}: no det-sweep coverage ledger entry (the last sweep did not prove it)")
    if last["blocking"]:
        raise ValueError(f"{t.case}: the det-sweep ledger is stale on {', '.join(last['stale_inputs'])}: re-sweep it")
    entry = ledger[t.case]
    pc, pl, bc, bt = last["coverage"]
    rec = committed(t) or new_record(t)
    rt_rules = entry.get("runtime_rules")
    exercised_ids = sorted((rt_rules or {}).get("counts", {})) or None
    inputs = compute_inputs(t, rec.get("differences"), exercised_rules=exercised_ids)
    if mutation is None:
        import det_mutation as dm

        mutation = dm.measured(t.case, t.program)
    det = {"ledger": rel_path(dcl.path_of(t.case)), "ledger_sha256": json_sha256(entry),
           "measured_at": last["measured_at"], "stale_inputs": last["stale_inputs"],  # harness / oracle: not re-checked
           "scenarios": entry["scenarios"]}  # fmt: skip
    rec.update({
        "port": {"paths": [], "sha256": EMPTY_SHA, "entry_points": [], "det_port": True},
        "inputs": inputs,
        "proof": {"at": _now_ts(), "verdict": "proven", "source": DET_SOURCE, "runs": entry["scenarios"],
                  "fault_runs": None, "environments": None, "outputs": {}, "java_failed": False,
                  "det_sweep": det, "harness_commit": harness_commit(), "inputs_digest": inputs["digest"]},
        "coverage": {"paragraphs": {"covered": pc, "live": pl}, "branches": {"covered": bc, "total": bt},
                     "uncovered_branches": ledger_uncovered(entry), "handler_labels": {"covered": None, "total": None},
                     "source": f"det sweep at {last['measured_at'] or 'an unknown commit'} (det_coverage_ledger.py)",
                     "inputs_digest": inputs["digest"]},
        "reach": None,
        "oracle": {"kind": "gnucobol-models", "compiler": None, "source": "the det sweep's GnuCOBOL runs", "image": None},
        "provenance": {"written_by": "det", "model": None, "author": None,
                       "note": "the det port: generated by the translator on every run, no committed port"},
    })  # fmt: skip
    rec["mutation"] = None
    if mutation:
        rec["proof"]["det_mutation"] = {k: mutation.get(k) for k in ("score", "survived", "accounted", "unaccounted",
                                                                      "l5", "current") if k in mutation}  # fmt: skip
    if rt_rules:
        rec["runtime_rules"] = rt_rules
    else:
        rec.pop("runtime_rules", None)
    save(t, rec)
    return rec


def record_equivalence_run(case: str, work: Path) -> dict[str, Any]:
    """`equivalence.py run CASE --record`: the record of the run in `work`."""
    report = json.loads((work / "report.json").read_text(encoding="utf-8"))
    return record_proof(equivalence_target(case), report, work)


def refresh_mutation(keys: list[str] | None = None) -> list[str]:
    """Re-read every record's `mutation` from mutation_scores.json (mutation_scores.py build calls this)."""
    done = []
    # a port_from case (e.g. carddemo-tranview-generated) has a record but no port/ of its own: not in targets()
    own = targets()
    shared = [
        equivalence_target(p.parent.name)
        for p in sorted(CASES.glob("*/case.json"))
        if "port_from" in _case_json(p.parent.name) and (p.parent / RECORD_NAME).is_file()
    ]
    for t in [*own, *(s for s in shared if s.key not in {o.key for o in own})]:
        if keys and t.key not in keys:
            continue
        rec = committed(t)
        if rec is None:
            continue
        rec["mutation"] = mutation_section(t, rec.get("mutation"))
        save(t, rec)
        done.append(t.key)
    return done


# ---- status: computed, never stored --------------------------------------------------------------------------------------
def status(rec: dict[str, Any] | None, t: Target, *, live: bool = True,
           policy: str = PORTED_UNPROVEN_POLICY) -> dict[str, Any]:  # fmt: skip
    """{"status", "reasons", "stale", "blocking", "approved"}. live=False judges the record alone (the rendered page):
    no comparison with the tree."""
    if policy not in POLICIES:
        raise ValueError(f"PORTED_UNPROVEN_POLICY must be one of {POLICIES}, not {policy!r}")
    if rec is None:
        return {"status": "no-record", "reasons": ["no evidence record"], "stale": [], "blocking": [],
                "approved": None, "sections": {}}  # fmt: skip
    reasons: list[str] = []
    stale: list[str] = []
    sections: dict[str, str] = {}
    exercised_ids = sorted(((rec.get("runtime_rules") or {}).get("counts") or {}).keys()) or None
    now = compute_inputs(t, rec.get("differences"), exercised_rules=exercised_ids) if live else None
    proof = rec.get("proof")
    if now is not None and proof:
        stale = changed(rec.get("inputs"), now)
        if proof.get("inputs_digest") != (rec.get("inputs") or {}).get("digest"):
            stale = list(INPUTS)
    blocking = [s for s in stale if s in BLOCKING]
    components = {n: c for n in stale if n in COMPONENT_INPUTS and now is not None
                  and (c := component_changed((rec.get("inputs") or {}).get(n) or {}, now[n])) is not None}  # fmt: skip
    reach = rec.get("reach") or {}
    ported = [m for m in reach.get("unproven", []) if m["kind"] == "ported_unproven"]
    if now is not None and reach and reach.get("port_sha256") != tree_sha256(port_files(t)):
        sections["reach"] = "stale: the port changed since"
    against = now if now is not None else rec.get("inputs")  # the tree now, or (live=False) the proof's own inputs
    mut = rec.get("mutation")
    if mut and mut.get("inputs") and against:
        moved = [k for k in MUTATION_INPUTS if mut["inputs"][k]["sha256"] != (against.get(k) or {}).get("sha256")]
        if moved:
            sections["mutation"] = f"stale: {', '.join(moved)} changed since it was judged ({mut['commit']})"
    elif mut:
        sections["mutation"] = "not checked: its commit's inputs are unknown (no git history)"
    if not proof:
        st = "not-proven"
        reasons.append("never proven")
    elif proof["verdict"] != "proven":
        st = "not-proven"
        fc = proof.get("facade") or {}
        reasons.append(
            "the proof failed"
            + (" (the Java side did not build or run)" if proof.get("java_failed") else "")
            + (
                f" through its deployed entry points (java-facade: {fc['passed']}/{fc['runs']} scenarios pass"
                + (", the run failed" if fc.get("error") else "")
                + ")"
                if fc.get("verdict") == "not-proven"
                else ""
            )
        )
    elif t.kind == "cics" and proof.get("facade") is None and port_facades(t):
        st = "not-proven"  # #4449: a CICS online port is proven through its deployed entry points too
        reasons.append(f"not proven through its deployed entry points ({' / '.join(port_facades(t))}): the proof "
                       "predates the java-facade side (#4449); re-prove it")  # fmt: skip
    elif ported and policy == "block":
        st = "not-proven"
        names = ", ".join(sorted({m["method"] for m in ported}))
        reasons.append(f"{len(ported)} ported_unproven method{'s' if len(ported) != 1 else ''} ({names})")
    elif stale:
        st = "stale"
    else:
        st = "proven"
    if stale:
        reasons.append(f"stale: {', '.join(stale)} changed since the proof")
    approved = None
    for a in reversed(rec.get("approvals") or []):
        cur = a.get("inputs_digest") == (rec.get("inputs") or {}).get("digest") and not stale
        approved = {"by": a["by"], "at": a["at"], "decision": a["decision"], "for": a.get("purpose"), "current": cur}
        break
    if st == "proven":
        st = "proven, approved" if approved and approved["current"] and approved["decision"] == "approved" \
            else "proven, unapproved"  # fmt: skip
        if approved and not approved["current"]:
            reasons.append(f"{approved['decision']} by {approved['by']} for an earlier version")
    return {"status": st, "reasons": reasons, "stale": stale, "blocking": blocking, "approved": approved,
            "sections": sections, "policy": policy, "stale_components": components}  # fmt: skip


# ---- the claim (derived, never typed) ---------------------------------------------------------------------------------
def claim(rec: dict[str, Any], st: dict[str, Any]) -> str:
    p = rec.get("proof") or {}
    prog = rec["program"]
    if not p:
        return f"**{prog}**: no proof has been recorded. Status: **{st['status']}**."
    ds = p.get("det_sweep")
    if p.get("source") == DET_SOURCE and ds:
        c = rec.get("coverage") or {}
        cov = (
            (
                f" covering {c['paragraphs']['covered']}/{c['paragraphs']['live']} paragraphs and "
                f"{c['branches']['covered']}/{c['branches']['total']} branches"
            )
            if c
            else ""
        )
        dm = p.get("det_mutation")
        tail = f"Status: **{st['status']}**" + (" (" + "; ".join(st["reasons"]) + ")" if st["reasons"] else "") + "."
        return (f"**{prog}** (det port, no committed port; source: det sweep at {ds.get('measured_at') or 'unknown'}): "
                f"{p['verdict']} on **{p['runs']} scenarios**{cov}, against GnuCOBOL + the harness's models."
                + (f" Det-port mutation score {dm['score']}." if dm and dm.get("score") is not None else "")
                + (f" Not re-checked since the sweep: {', '.join(ds['stale_inputs'])}." if ds.get("stale_inputs") else "")
                + " " + tail)  # fmt: skip
    outs = p.get("outputs") or {}
    equal = sum(o.get("equal") or 0 for o in outs.values())
    total = sum(o.get("records") or 0 for o in outs.values())
    diffs = rec.get("differences") or []
    how = "byte-identical" if not diffs else f"equal under {len(diffs)} declared difference(s)"
    unit = {"call": "calls", "cics": "scenarios", "crucible": "scenarios"}.get(rec["kind"], "runs")
    n = p["runs"] if rec["kind"] != "call" else total
    o = rec.get("oracle") or {}
    oracle = (f"{o.get('compiler') or 'GnuCOBOL'} + the harness's models" if o.get("kind") == "gnucobol-models"
              else "the crucible's hand-written expected logs (derived from IBM's documentation)")  # fmt: skip
    parts = [f"**{prog}**: {how if p['verdict'] == 'proven' else 'NOT equal'} on **{n} {unit}** "
             f"({p['fault_runs']} fault runs{', ' + str(len(p['entry_runs'])) + ' entry runs' if p.get('entry_runs') else ''}"
             f"{', ' + str(len(p['environments'])) + ' environments' if p.get('environments') else ''}; "
             f"{equal}/{total} compared records equal), against **{oracle}**."]  # fmt: skip
    c = rec.get("coverage")
    if c:
        parts.append(f"COBOL coverage **{c['paragraphs']['covered']}/{c['paragraphs']['live']} paragraphs, "
                     f"{c['branches']['covered']}/{c['branches']['total']} branches**.")  # fmt: skip
    m = rec.get("mutation")
    if m:
        s = m["survivors"]
        note = st["sections"].get("mutation", "")
        parts.append(f"Mutation score **{m['score_raw']} raw, {m['score_adjusted']} adjusted** ({m['survived']} "
                     f"survivors: {s['case_gap']} case gaps, {s['harness_gap']} harness gaps, {s['equivalent']} "
                     f"equivalent, {s['unreachable']} unreachable, {s['untriaged']} untriaged"
                     + (f", {s['declared_difference']} declared difference" if s.get("declared_difference") else "") + ")"
                     + (f" -- **{note}**" if note.startswith("stale") else "") + ".")  # fmt: skip
    fc = p.get("facade")
    if fc:
        parts.append(f"Through its deployed entry points (java-facade, #4449): **{fc['passed']}/{fc['runs']} "
                     f"scenarios pass**" + (f", entered by {' / '.join(fc['entry_points'])}" if fc["entry_points"]
                                            else "") + ".")  # fmt: skip
    r = rec.get("reach")
    if r:
        k = r["counts"]
        ported = sorted({x["method"] for x in r["unproven"] if x["kind"] == "ported_unproven"})
        parts.append(f"Proven through **{' / '.join(r['entry_points']) or '(no entry point)'}** only; "
                     f"**{k['ported_unproven']} ported method(s) that no proof runs**"
                     + (f" ({', '.join(ported)})" if ported else "")
                     + f", {k['left_as_generated']} left as generated, {k.get('det_helper', 0)} det helpers (proven by the cells "
                     f"that reach their class), {k['stub']} stubs.")  # fmt: skip
    tail = f"Status: **{st['status']}**"
    if st["reasons"]:
        tail += " (" + "; ".join(st["reasons"]) + ")"
    a = st.get("approved")
    if a and a["current"]:
        tail += f"; {a['decision']} by {a['by']} on {a['at'][:10]} for {a['for']}"
    parts.append(tail + ".")
    return " ".join(parts)


# ---- approval: a person, at a terminal ----------------------------------------------------------------------------------
class ApprovalRefused(RuntimeError):
    pass


def _check_approver(by: str, purpose: str, interactive: bool) -> None:
    if not by.strip() or _MODEL_NAMES.search(by):
        raise ApprovalRefused(
            f"--by {by!r}: an approval names the person who takes responsibility, not a tool or model"
        )
    if not purpose.strip():
        raise ApprovalRefused("--for: say what the evidence is accepted for (e.g. 'the Q4 pilot cut-over')")
    if not interactive:
        raise ApprovalRefused("approve / reject run only at a terminal (stdin and stdout a TTY): a person signs, "
                              "never a script, a CI job or a model")  # fmt: skip


def _append_approval(t: Target, rec: dict[str, Any], entry: dict[str, Any]) -> None:
    """THE one place an approval is written (test_no_tool_writes_an_approval holds every other path to it)."""
    rec.setdefault("approvals", []).append(entry)
    t.record.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def sign(t: Target, by: str, purpose: str, decision: str, note: str | None, *, interactive: bool,
         confirm: Any = input) -> dict[str, Any]:  # fmt: skip
    _check_approver(by, purpose, interactive)
    rec = load(t)
    st = status(rec, t)
    if rec is None or (decision == "approved" and not st["status"].startswith("proven")):
        raise ApprovalRefused(f"{t.key}: {st['status']} ({'; '.join(st['reasons'])}) -- only a current proof can be "
                              "approved; re-prove it first (evidence.py prove). A record stale only in fingerprints "
                              "may have a published receipt: python tests/tools/generated_branch.py fetch "
                              f"{rel_path(RECEIPTS)}")  # fmt: skip
    if decision == "rejected" and not (note or "").strip():
        raise ApprovalRefused("reject: --note says why")
    text = claim(rec, st)
    attests = ATTESTATION.format(purpose=purpose.strip())
    print(f'\n{text}\n\nYou ({by}) attest: "{attests}"\nDecision: {decision}.')
    typed = confirm(f"Type your name exactly as given to --by ({by}) to sign, anything else to stop: ")
    if typed.strip() != by.strip():
        raise ApprovalRefused("not signed: the name typed does not match --by")
    entry = {"by": by.strip(), "at": _now_ts(), "decision": decision, "purpose": purpose.strip(),
             "attests": attests, "inputs_digest": rec["inputs"]["digest"], "status": st["status"],
             "claim": text, "note": note}  # fmt: skip
    _append_approval(t, rec, entry)
    return entry


# ---- the rendered pages ---------------------------------------------------------------------------------------------------
def render_page(t: Target, rec: dict[str, Any]) -> str:
    st = status(rec, t, live=False)
    p, inp = rec.get("proof") or {}, rec.get("inputs") or {}
    lines = [f"# Evidence: {rec['program']} ({rec['case']})", "",
             "<!-- generated by tests/tools/evidence.py render from "
             f"{rel_path(t.record)}; do not edit -->", "",
             claim(rec, st), "",
             f"The status above judges the record alone (policy: ported_unproven = {st['policy']}). Whether the tree "
             f"has moved since the proof is computed live: `python tests/tools/evidence.py status {t.key}`.", "",
             "| | |", "|---|---|",
             f"| proof | {p.get('verdict', '-')} at {p.get('at', '-')}, harness `{p.get('harness_commit', '-')}` |",
             f"| inputs digest | `{inp.get('digest', '-')}` |"]  # fmt: skip
    for k in INPUTS:
        v = inp.get(k) or {}
        if k in ("options", "rules") and not v:
            continue  # #4704 / #4713: proven before this input existed
        what = f"{v['name']} @ `{v['ref']}`" if k == "corpus" else (f"{v.get('files')} files" if "files" in v else "")
        lines.append(f"| {k} | {what} `{(v.get('sha256') or '-')[:16]}` |")
        if k == "options" and (rl := runtime_line(v)):  # #4707: only when the record holds runtime options
            lines.append(f"| runtime options | {rl} |")
        if k == "options" and (cl := compiler_line(v)):  # #4707: only when the record holds compiler options
            lines.append(f"| compiler options | {cl} |")
    o = rec.get("oracle") or {}
    img = o.get("image") or {}
    lines.append(f"| oracle run | {o.get('kind', '-')}: {o.get('compiler') or o.get('source', '-')}"
                 + (f", image `{(img.get('id') or '')[:19]}` (matches pin: {img.get('matches_pin')})" if img else "")
                 + " |")  # fmt: skip
    pv = rec.get("provenance") or {}
    who = (f"model `{pv.get('model')}`, attempt {pv.get('attempt')}" if pv.get("written_by") == "model"
           else "the det translator (no committed port)" if pv.get("written_by") == "det"
           else f"person ({pv.get('author') or 'unknown'})")  # fmt: skip
    lines.append(f"| written by | {who} |")
    lines += ["", "## Proof outputs", "", "| output | equal | compared |", "|---|---|---|"]
    for k, v in sorted((p.get("outputs") or {}).items()):
        refusal = (f" (assumes {v['assumes']}: a WRITEQ past FROM, padded)" if v.get("x6_padded")
                   else f" (judged up to the refusal: {v['assumes']})" if v.get("assumes") else "")  # fmt: skip
        lines.append(f"| {k} | {v['equal']} | {v['records']}{refusal} |")
    x6 = sorted(k for k, v in (p.get("outputs") or {}).items() if v.get("assumes") == "X6" and not v.get("x6_padded"))
    if x6:  # owner decision on #4607: the proof states X6 as an assumption of these tasks
        lines += ["", f"Assumes oracle_assumptions.md X6 for {len(x6)} task(s) ({', '.join(x6)}): each is compared up "
                  "to a WRITEQ whose LENGTH runs past its FROM area, refused on both sides; what z/OS writes there and "
                  "what the task does after it are not claimed (not settled on z/OS, #4050)."]  # fmt: skip
    pad = sorted(k for k, v in (p.get("outputs") or {}).items() if v.get("x6_padded"))
    if pad:  # owner decision 2026-10-21: the padded WRITEQ is an assumption of every task that runs it
        lines += ["", f"Assumes oracle_assumptions.md X6 for {len(pad)} task(s) ({', '.join(pad)}): each ran a WRITEQ "
                  "whose LENGTH runs past its FROM area, written on both sides as FROM's bytes then spaces (ASSUMED); "
                  "z/OS writes the storage that follows FROM, which is not claimed (not settled on z/OS, #4050)."]  # fmt: skip
    x22 = sorted(k for k, v in (p.get("outputs") or {}).items() if v.get("assumes") == "X23")
    if x22:  # #4270: a task given a COMMAREA of a stated length that referenced past it
        lines += ["", f"Assumes oracle_assumptions.md X23 for {len(x22)} task(s) ({', '.join(x22)}): each is given a "
                  "COMMAREA shorter than its record and compared up to a reference past EIBCALEN, refused on both "
                  "sides; what z/OS shows there (the storage that follows the area) is not claimed."]  # fmt: skip
    fc = p.get("facade")
    if fc:  # #4449
        lines += ["", "## Through the deployed entry points (java-facade, #4449)", "",
                  f"{fc['passed']}/{fc['runs']} scenarios pass, entered by "
                  f"{' / '.join(fc['entry_points']) or '(no passing scenario)'}."]  # fmt: skip
        if fc.get("failed"):
            lines += ["", "| scenario | why it fails |", "|---|---|"]
            lines += [f"| {f['scenario']} | {f['why']} |" for f in fc["failed"]]
    r = rec.get("reach") or {}
    if r.get("unproven"):
        lines += ["", "## Methods no proof runs (#4255)", "", "| class | method | line | kind |", "|---|---|---|---|"]
        lines += [f"| {m['class']} | `{m['method']}` | {m['line']} | {m['kind']} |" for m in r["unproven"]]
    c = rec.get("coverage") or {}
    if c.get("uncovered_branches"):
        lines += ["", "## Uncovered branches", "", "| line | kind | outcome | paragraph |", "|---|---|---|---|"]
        lines += [
            f"| {u['line']} | {u['kind'] or ''} | {u['outcome']} | {u['unit'] or ''} |" for u in c["uncovered_branches"]
        ]
    rr = rec.get("runtime_rules") or {}
    if rr.get("rules"):
        lines += ["", "## Runtime rules (#4713)", "", rr.get("summary", ""), "",
                  "| rule | hits | status | calibration | title |", "|---|---:|---|---|---|"]  # fmt: skip
        lines += [
            f"| `{x['id']}` | {x['hits']} | {x['status']} | {x['calibration']} | {x.get('title', '')} |"
            for x in rr["rules"]
        ]
    lines += ["", "## Approvals", ""]
    if not rec.get("approvals"):
        lines.append(
            "None. A person approves with `evidence.py approve` (see docs/language_status/evidence_records.md)."
        )
    for a in rec.get("approvals") or []:
        lines.append(f"- {a['decision']} by **{a['by']}** at {a['at']} for {a.get('purpose')}: \"{a.get('attests')}\""
                     + (f" -- {a['note']}" if a.get("note") else ""))  # fmt: skip
    return "\n".join(lines) + "\n"


def render_index(recs: list[tuple[Target, dict[str, Any] | None]]) -> str:
    lines = ["# Evidence records", "",
             "<!-- generated by tests/tools/evidence.py render; do not edit -->", "",
             "One record per ported program (#4048): docs/language_status/evidence_records.md explains them. The "
             f"status column judges each record alone (policy: ported_unproven = {PORTED_UNPROVEN_POLICY}); run "
             "`python tests/tools/evidence.py status` for staleness against the tree.", "",
             "| program | case | kind | status | why | runs | coverage (para / branch) | mutation (raw / adj) | " +
             "ported unproven | approved |", "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for t, rec in recs:
        if rec is None:
            lines.append(f"| {t.program} | {t.key} | {t.kind} | no record | | | | | | |")
            continue
        st = status(rec, t, live=False)
        p, c, m, r = rec.get("proof") or {}, rec.get("coverage"), rec.get("mutation"), rec.get("reach") or {}
        cov = (
            f"{c['paragraphs']['covered']}/{c['paragraphs']['live']} / {c['branches']['covered']}/{c['branches']['total']}"
            if c
            else "-"
        )
        mut = f"{m['score_raw']} / {m['score_adjusted']}" if m else "-"
        a = st["approved"]
        lines.append(f"| [{t.program}]({t.slug}.md) | {t.key} | {t.kind} | {st['status']} | {'; '.join(st['reasons'])} "
                     f"| {p.get('runs', '-')} | {cov} | {mut} | {(r.get('counts') or {}).get('ported_unproven', '-')} "
                     f"| {a['by'] + ' (' + a['at'][:10] + ')' if a and a['current'] else '-'} |")  # fmt: skip
    return "\n".join(lines) + "\n"


def write_pages() -> int:
    pages = rendered()
    PAGES.mkdir(parents=True, exist_ok=True)
    for p in PAGES.glob("*.md"):
        if p not in pages:
            p.unlink()
    for p, text in pages.items():
        p.write_text(text, encoding="utf-8")
    return len(pages)


def rendered() -> dict[Path, str]:
    recs = [(t, load(t)) for t in targets()]
    out = {PAGES / "README.md": render_index(recs)}
    for t, rec in recs:
        if rec is not None:
            out[PAGES / f"{t.slug}.md"] = render_page(t, rec)
    return out


# ---- validation (no dependency: the shape every record must have) -------------------------------------------------------
_SHA = re.compile(r"^[0-9a-f]{64}$")


def validate(rec: dict[str, Any]) -> list[str]:
    errs = []
    need = ("format", "case", "program", "kind", "port", "inputs", "proof", "coverage", "reach", "mutation",
            "differences", "oracle", "provenance", "approvals")  # fmt: skip
    errs += [f"missing `{k}`" for k in need if k not in rec]
    if rec.get("format") != FORMAT:
        errs.append(f"format is {rec.get('format')!r}, not {FORMAT!r}")
    if rec.get("kind") not in ("batch", "call", "cics", "crucible"):
        errs.append(f"kind {rec.get('kind')!r}")
    inp = rec.get("inputs") or {}
    for k in INPUTS:
        if k in ("options", "rules") and k not in inp:
            continue  # #4704 / #4713: a record proven before this input existed; its next proof stores it
        if not _SHA.match(str((inp.get(k) or {}).get("sha256", ""))):
            errs.append(f"inputs.{k}.sha256 is not a sha256")
    for k in COMPONENT_INPUTS:  # #4731: optional; a record proven before it has none
        comps = (inp.get(k) or {}).get("components")
        if comps is not None and not (isinstance(comps, dict) and all(_SHA.match(str(v)) for v in comps.values())):
            errs.append(f"inputs.{k}.components is not a map of sha256")
    if not _SHA.match(str(inp.get("digest", ""))):
        errs.append("inputs.digest is not a sha256")
    p = rec.get("proof")
    if p is not None:
        if p.get("verdict") not in ("proven", "not-proven"):
            errs.append(f"proof.verdict {p.get('verdict')!r}")
        for k in ("at", "runs", "fault_runs", "outputs", "harness_commit", "inputs_digest"):
            if k not in p:
                errs.append(f"proof.{k} missing")
    r = rec.get("reach")
    if r is not None:
        for m in r.get("unproven", []):
            if m.get("kind") not in ("stub", "left_as_generated", "det_helper", "ported_unproven"):
                errs.append(f"reach.unproven kind {m.get('kind')!r}")
    if not isinstance(rec.get("differences"), list):
        errs.append("differences is not a list")
    for i, a in enumerate(rec.get("approvals") or []):
        for k in ("by", "at", "decision", "purpose", "attests", "inputs_digest", "claim"):
            if k not in a:
                errs.append(f"approvals[{i}].{k} missing")
        if a.get("decision") not in ("approved", "rejected"):
            errs.append(f"approvals[{i}].decision {a.get('decision')!r}")
    return errs


def migrate_components(keys: list[str] | None = None, write: bool = True, history: bool = True) -> dict[str, list[str]]:
    """#4731: add the per-component fingerprints to the records proven before them -- only where that is sound. An input
    whose stored fingerprint EQUALS the tree's was proven against exactly this tree, so the tree's component
    fingerprints are the ones it was proven against. An input stale on the whole (the tree moved on since) is migrated
    only if some commit's files reproduce its stored fingerprint byte for byte (evidence_history.components_from_history:
    the files the proof ran against, so their component fingerprints are the proof's); if none does (a shallow clone, a
    commit no longer reachable) it keeps the whole-input comparison and the scheduled re-proof (`refresh --stale`)
    stores the components. Nothing else in the record changes (digest, proof, approvals). Returns {key: [inputs]}."""
    done: dict[str, list[str]] = {}
    for t in targets():
        if keys and t.key not in keys:
            continue
        rec = committed(t)
        if not rec or not rec.get("proof") or not rec.get("inputs"):
            continue
        now = compute_inputs(t, rec.get("differences"))
        todo = [n for n in COMPONENT_INPUTS if "components" not in (rec["inputs"].get(n) or {})]
        moved = []
        for n in list(todo):
            held = rec["inputs"].get(n) or {}
            if held.get("sha256") == now[n]["sha256"]:
                rec["inputs"][n] = {**held, "components": now[n]["components"]}
                moved.append(n)
                todo.remove(n)
        if todo and history:
            import evidence_history  # noqa: PLC0415 -- git history, only for a record that is stale on the whole

            for n, comps in evidence_history.components_from_history(t, rec, todo).items():
                rec["inputs"][n] = {**rec["inputs"][n], "components": comps}
                moved.append(n)
        if moved:
            done[t.key] = moved
            if write:
                save(t, rec)
    return done


# ---- running proofs ----------------------------------------------------------------------------------------------------
def prove(
    t: Target,
    work_root: Path,
    crucible: Path | None = None,
    offline: bool = False,
    one_jvm: bool = True,
) -> dict[str, Any]:
    """Run the target's proof on the committed port and case, and write its record. An infrastructure failure (no
    report at all) leaves the record as it was and is returned as {"error": ...}."""
    work = work_root / t.slug
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (str(REPO_ROOT), os.environ.get("PYTHONPATH")) if p)}
    if t.kind == "crucible":
        report_dir, keep = work / "report", work / "keep"
        argv = [sys.executable, str(TOOLS / "cics_crucible.py"), "--cases", t.case, "--program", t.program,
                "--sides", "java-ported", "java-facade",  # #4343: runTask, and the deployed entry points
                "--report-dir", str(report_dir), "--keep", str(keep)]  # fmt: skip
        if crucible:
            argv += ["--crucible", str(crucible)]
        if offline:
            argv.append("--offline")
        proc = subprocess.run(argv, capture_output=True, text=True, check=False, env=env)  # noqa: S603
        report_file = report_dir / "report.json"
        if not report_file.is_file():
            return {"key": t.key, "error": (proc.stderr or proc.stdout).strip()[-2000:]}
        rec = record_proof(t, json.loads(report_file.read_text(encoding="utf-8")), keep)
    elif det_only(t):  # #4767: no committed port; the det port's record, from the det-sweep ledger
        try:
            rec = record_det_port(t)
        except ValueError as e:
            return {"key": t.key, "error": str(e)}
    else:
        argv = [sys.executable, str(TOOLS / "equivalence.py"), "run", t.case, "--keep", str(work), "--record"]
        if one_jvm:
            argv.append("--one-jvm")
        proc = subprocess.run(argv, capture_output=True, text=True, check=False, env=env)  # noqa: S603
        if not (work / "report.json").is_file() or not t.record.is_file():
            return {"key": t.key, "error": (proc.stderr or proc.stdout).strip()[-2000:]}
        rec = load(t) or {}
    return {"key": t.key, "status": status(rec, t)}


# ---- CLI ----------------------------------------------------------------------------------------------------------------
def _pick(keys: list[str], all_: bool) -> list[Target]:
    if all_ or not keys:
        return [*targets(), *det_targets()]  # #4767: and the det-port records of the cases with no committed port
    return [target(k) for k in keys]


def _parse_shard(text: str) -> tuple[int, int]:
    """ "I/N" (1-based) -> (I, N)."""
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"--shard wants I/N (e.g. 2/4), not {text!r}") from None
    if not 1 <= i <= n:
        raise argparse.ArgumentTypeError(f"--shard {text}: I must be 1..N")
    return i, n


def _positive_int(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--jobs wants a positive integer, not {text!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"--jobs must be >= 1, not {text!r}")
    return n


def ledgered_facade_only(key: str, rec: dict[str, Any] | None, ledger: Path | None = None) -> str | None:
    """#6680: the issue that owns a record's failure when that failure is exactly its ledgered java-facade set
    (tests/equivalence/facade_baseline.json): runTask side passed, the facade ran, and the failing scenarios equal the
    ledger's. Anything else (a new or fixed failure, a Java or run error) returns None and keeps failing."""
    proof = (rec or {}).get("proof") or {}
    fc = proof.get("facade") or {}
    if (
        proof.get("verdict") != "not-proven"
        or proof.get("java_failed")
        or fc.get("verdict") != "not-proven"
        or fc.get("error")
    ):
        return None
    path = ledger or CASES / "facade_baseline.json"
    entry = (json.loads(path.read_text(encoding="utf-8")).get("cases") or {}).get(key) if path.is_file() else None
    if (
        not entry
        or not entry.get("issue")
        or sorted(f["scenario"] for f in fc.get("failed") or []) != sorted(entry["scenarios"])
    ):
        return None
    return str(entry["issue"])


def _selected(args: argparse.Namespace, say: Callable[[str], None] = print) -> list[Target]:
    """The targets a prove / refresh run proves: what the keys, --skip-db2 / --only-db2 and --stale leave, then (#4744) the
    --shard slice of that. Every shard sees the same tree, so the same list: slice I of N is every N-th record of it, in
    the order of targets(), and the slices together are exactly the unsharded selection."""
    out = []
    for t in _pick(args.keys, args.all):
        if args.skip_db2 and t.db2:
            say(f"{t.key}: skipped (Db2)")
            continue
        if args.only_db2 and not t.db2:
            continue
        if args.cmd == "refresh" and args.stale:
            st = status(load(t), t)
            if st["status"] != "no-record" and not st["stale"]:
                continue
        out.append(t)
    if args.shard:
        i, n = args.shard
        out = out[i - 1 :: n]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("keys", nargs="*")
    s.add_argument("--json", action="store_true")
    s.add_argument("--ci", action="store_true", help="exit 1 when a record is stale on a blocking input (Q1)")
    for name in ("prove", "refresh"):
        p = sub.add_parser(name)
        p.add_argument("keys", nargs="*")
        p.add_argument("--all", action="store_true")
        p.add_argument("--stale", action="store_true", help="refresh: only records stale on any input, or missing")
        p.add_argument("--work", type=Path, help="keep the proofs' work trees here")
        p.add_argument("--crucible", type=Path, help="the cics-crucible checkout (at the pin)")
        p.add_argument("--offline", action="store_true")
        p.add_argument("--skip-db2", action="store_true", help="leave the Db2 cases (they need a Db2 container)")
        p.add_argument("--only-db2", action="store_true", help="only the Db2 cases (#4733: Evidence Refresh's Db2 job)")
        p.add_argument("--receipts", action="store_true",
                       help="#8033: leave a record whose claim did not move as it is and write a receipt for it")  # fmt: skip
        p.add_argument("--shard", type=_parse_shard, metavar="I/N",
                       help="only the I-th of N slices of the records this run would prove (#4744: parallel runners)")  # fmt: skip
        p.add_argument("--jobs", type=_positive_int, default=1, metavar="N",
                       help="run up to N independent proofs in parallel (Db2 targets stay serialized)")  # fmt: skip
        p.add_argument("--one-jvm", action=argparse.BooleanOptionalAction, default=True,
                       help="run each equivalence proof's Java runs in one session JVM (default on; --no-one-jvm for one per run)")  # fmt: skip
    sub.add_parser("mutation")
    rc = sub.add_parser("receipts", help="#8033: merge receipts files into the published one and prune it")
    rc.add_argument("files", nargs="*", type=Path)
    rc.add_argument("--refreshed", metavar="SHA", help="a full refresh of SHA needed nothing on main: stamp it")
    m = sub.add_parser("migrate", help="#4731: add per-component fingerprints to the records that are current on them")
    m.add_argument("keys", nargs="*")
    m.add_argument("--check", action="store_true", help="write nothing; exit 1 when a record could be migrated")
    m.add_argument("--no-history", action="store_true", help="only records that are current on the input (no git log)")
    r = sub.add_parser("render")
    r.add_argument("--check", action="store_true", help="exit 1 when a page is not current")
    for name in ("approve", "reject"):
        a = sub.add_parser(name)
        a.add_argument("key")
        a.add_argument("--by", required=True, help="your name: the person who takes responsibility")
        a.add_argument("--for", dest="purpose", required=True, help="what the evidence is accepted for")
        a.add_argument("--note")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        with tree_snapshot():
            rows = [(t, status(load(t), t)) for t in _pick(args.keys, False)]
        if args.json:
            for t, st in rows:  # #4707: only when the record holds runtime / compiler options
                opts = (((load(t) or {}).get("inputs")) or {}).get("options")
                if rl := runtime_line(opts):
                    st["runtime_options"] = rl
                if cl := compiler_line(opts):
                    st["compiler_options"] = cl
            print(json.dumps({t.key: st for t, st in rows}, indent=1))
        else:
            for t, st in rows:
                print(f"{t.key:45} {st['status']:20} {'; '.join(st['reasons'])}")
        bad = [t.key for t, st in rows if st["blocking"]]
        if args.ci and bad:
            print(f"\n{len(bad)} record(s) stale on the port, case, corpus or differences: re-prove them in this PR "
                  f"(python tests/tools/evidence.py prove {' '.join(bad)})", file=sys.stderr)  # fmt: skip
            return 1
        return 0
    if args.cmd in ("prove", "refresh"):
        if args.only_db2 and args.skip_db2:
            ap.error("--only-db2 and --skip-db2 leave out each other's cases")
        work = (args.work or Path(tempfile.mkdtemp(prefix="evidence_"))).resolve()
        selected = _selected(args)
        prove_kw = {"one_jvm": args.one_jvm} if not args.one_jvm else {}
        db2_lock = threading.Lock()

        receipts_lock = threading.Lock()

        def _run_one(target: Target) -> dict[str, Any]:
            before = target.record.read_bytes() if args.receipts and target.record.is_file() else None
            if target.db2:
                with db2_lock:
                    got = prove(target, work, args.crucible, args.offline, **prove_kw)
            else:
                got = prove(target, work, args.crucible, args.offline, **prove_kw)
            if "error" not in got:
                with receipts_lock:  # written per record, so a job that times out keeps what it proved
                    keep_receipt(target, before)
            return got

        if args.jobs <= 1 or len(selected) <= 1:
            results = [(t, _run_one(t)) for t in selected]
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs, len(selected))) as pool:
                futs = [(t, pool.submit(_run_one, t)) for t in selected]
                results = [(t, fut.result()) for t, fut in futs]

        failed = 0
        for t, got in results:
            if "error" in got:
                failed += 1
                print(f"{t.key}: NOT RUN -- {got['error'].splitlines()[-1] if got['error'] else 'no report'}")
                continue
            st = got["status"]
            rec = load(t)
            owner = ledgered_facade_only(t.key, rec)  # #6680: a failure already ledgered is reported, not new
            failed += ((rec or {}).get("proof") or {}).get("verdict") != "proven" and owner is None
            print(
                f"{t.key}: {st['status']} {'; '.join(st['reasons'])}" + (f" (ledgered under {owner})" if owner else "")
            )
        write_pages()
        return 1 if failed else 0
    if args.cmd == "migrate":
        done = migrate_components(args.keys, write=not args.check, history=not args.no_history)
        for k, ins in sorted(done.items()):
            print(f"{k}: {', '.join(ins)}")
        print(f"{len(done)} record(s) {'could be' if args.check else ''} migrated to component fingerprints")
        return 1 if args.check and done else 0
    if args.cmd == "receipts":
        return merge_receipts(args.files, args.refreshed)
    if args.cmd == "mutation":
        done = refresh_mutation()
        write_pages()
        print(f"mutation sections refreshed: {len(done)} records")
        return 0
    if args.cmd == "render":
        pages = rendered()
        if args.check:
            bad = [p for p, text in pages.items() if not p.is_file() or p.read_text(encoding="utf-8") != text]
            extra = [p for p in PAGES.glob("*.md") if p not in pages]
            for p in bad + extra:
                print(f"not current: {rel_path(p)}")
            return 1 if bad or extra else 0
        print(f"rendered {write_pages()} pages under {rel_path(PAGES)}")
        return 0
    # approve / reject
    t = target(args.key)
    try:
        sign(t, args.by, args.purpose, "approved" if args.cmd == "approve" else "rejected", args.note,
             interactive=sys.stdin.isatty() and sys.stdout.isatty())  # fmt: skip
    except ApprovalRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    write_pages()
    print(f"{t.key}: {args.cmd}d by {args.by}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
