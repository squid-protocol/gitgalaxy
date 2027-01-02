"""
Call-graph accuracy, Level 2: resolution correctness (#3332, Epic #3265 step 5).

Level 1 (call_graph_accuracy.py) asks whether the engine found the right callee
NAMES. This asks whether the call resolver (core/call_resolver.py, #3328) linked
each name to the right DEFINITION, separately for the confident steps (the ones
function PageRank uses) and the ambiguous ones (which it deliberately does not).

  python   Against pyan3's call graph (a static, import- and self-aware
           analyser, in requirements.txt) in two lanes, each gated on its own:
           language-crucible's Python repos (flattened samples), and the
           unflattened python repos of tests/import_graph_corpus.json (flask,
           its package imports intact; the `import_graph` baseline section).
           pyan is a reference, not ground truth: it has its own misses. So each
           engine link whose two ends pyan also knows is one of
             agree        pyan has the same caller -> callee edge
             wrong        pyan has the caller call a DIFFERENT function of the
                          same name (the collision the resolver exists to defeat)
             unconfirmed  pyan has no edge from the caller to that name at all
           and precision is agree / (agree + wrong). Recall is the share of
           pyan's function->function edges that the engine linked confidently.
  typescript
           Against the TypeScript compiler's own type checker
           (tests/tools/ts_callgraph.js, typescript pinned at TYPESCRIPT_VERSION)
           on the pinned typescript repos of tests/import_graph_corpus.json
           (fetched by import_graph_accuracy.py --fetch-only). Same verdicts as
           python, plus one pyan cannot give:
             external     the checker resolved the call ONLY outside the repo
                          (`str.trim()` is String.prototype.trim), so an engine
                          link to a repo function of that name is wrong.
           Reported as strict precision, agree / (agree + wrong + external).
  cobol    Against the hand-verified answer keys (tests/cobol_mainframe/
           answer_key/): every confident link out of a COBOL paragraph must
           land on a real unit (name and line) of the same program, and never
           on a unit the key proves dead.

    python tests/tools/call_graph_resolution.py python [--samples 5]
    python tests/tools/call_graph_resolution.py python --ci           # gate vs the baseline
    python tests/tools/call_graph_resolution.py python --regenerate   # rewrite the baseline
    python tests/tools/call_graph_resolution.py typescript --ci       # needs node + typescript
    python tests/tools/call_graph_resolution.py cobol      # needs mainframe_corpus.py fetch+scan
    python tests/tools/call_graph_resolution.py all --json out.json

Every result is also reported PER KIND (#8161; not gated, nothing is baselined):
precision and recall share per resolver step (confident and ambiguous) and per
fcall kind (call, decorator, reference), the recall the ambiguous links alone
would add, and -- where the reference labels its edges (libclang: named, ctor,
dtor, conversion, operator, macro) -- named-call, labelled-kinds and
full-reference recall with the engine's misses by kind
(docs/calls_out_rule_contract.md, "Edge kinds"), and for C the `variant`
edges' verdicts with recall with and without them.

Each strict-precision miss (`fp:`) and recall miss (`fn:`) is also rolled into
a SHAPE FAMILY by how the call is written (`shape_family`), never by the callee's
name (#3641 step 1). The baselines hold the family counts and --ci fails a family
that grew (graph_ledger.family_regressions). --regenerate also copies them into
docs/self_scan/graph_comparison_ledger.json; --sync-ledger does only that copy,
from the committed baselines, with no scan and no reference tool (#10127).

Disagreements are leads to check against source (CLAUDE.md's
comparative-correctness rule), not verdicts.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
CRUCIBLE = Path(os.environ.get("LANGUAGE_CRUCIBLE_PATH", REPO_ROOT.parent / "language-crucible"))
BASELINE = REPO_ROOT / "tests" / "call_graph_resolution_baseline.json"

sys.path.insert(0, str(TOOLS))
import graph_ledger as gl  # noqa: E402
from callgraph_refs import BY_TOOL, REFERENCES, RefGraph, corpus_repos, reference_graph  # noqa: E402

# python keeps its original baseline name; every later language is <lang>
BASELINES = {
    lang: BASELINE if lang == "python" else REPO_ROOT / "tests" / f"call_graph_resolution_{lang}_baseline.json"
    for lang in REFERENCES
}
REFERENCE = {lang: r.tool for lang, r in REFERENCES.items()}
# The TypeScript checker the typescript baseline was measured with (CI installs it;
# a different version is warned about, and refused by --regenerate). Kept as a
# name for callers; the registry (callgraph_refs.REFERENCES) is the source.
TYPESCRIPT_VERSION = REFERENCES["typescript"].version

sys.path.insert(0, str(REPO_ROOT))
from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, RESOLUTION_OF_STEP  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402

# Gate tolerance, in percentage points, before --ci calls a drop a regression.
TOLERANCE_PP = 0.5
# The python metrics --ci gates (all higher-is-better).
GATED = ("confident_precision_pct", "recall_pct", "resolution_recall_pct")
# the resolver's own confident steps, so a new one is counted without an edit here
CONFIDENT = tuple(step for step, res in RESOLUTION_OF_STEP.items() if res in CONFIDENT_RESOLUTIONS)
AMBIGUOUS = ("nearest", "unseen", "receiver", "overload")
_LINE_SLACK = 3
# graph_ledger's (p_ok, p_bad, r_ok, r_bad) names: the family gate and tables read only the two totals
FAMILY_COUNTS = ("", "family_fp", "", "family_fn")
_LINES = re.compile(r"\r\n|\n|\r")

_LINKS_SQL = """
SELECT sfd.file_path, sfn.func_name, sfn.start_line, c.callee, c.step,
       dfd.file_path, dfn.func_name, dfn.start_line, c.kind
FROM fcall_data c
JOIN function_data sfn ON sfn.id = c.src_func_id
JOIN file_data sfd ON sfd.id = sfn.file_id
JOIN function_data dfn ON dfn.id = c.dst_func_id
JOIN file_data dfd ON dfd.id = dfn.file_id
"""


def _scan(root: Path) -> Path:
    """In-process scan of `root` with THIS checkout's engine; returns a DB copy's path."""
    sys.path.insert(0, str(REPO_ROOT))
    import gitgalaxy
    from gitgalaxy.galaxyscope import main as galaxyscope_main

    if Path(gitgalaxy.__file__).resolve().parents[1] != REPO_ROOT:
        raise SystemExit(f"engine import resolved to {gitgalaxy.__file__}, not {REPO_ROOT} -- set PYTHONPATH")
    out = Path(tempfile.mkdtemp(prefix="cgr_"))
    argv = sys.argv
    sys.argv = ["galaxyscope", str(root), "--output", str(out / "s.json"), "--db-only"]
    try:
        galaxyscope_main()
    finally:
        sys.argv = argv
    (db,) = out.glob("*_master.db")
    return db


def _extracted(db: Path) -> dict[tuple[str, str, int], set[str]]:
    """(path, name, start_line) -> the callee names calls_out_to holds."""
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT fd.file_path, fn.func_name, fn.start_line, fn.calls_out_to "
            "FROM function_data fn JOIN file_data fd ON fd.id = fn.file_id"
        ).fetchall()
    finally:
        conn.close()
    return {(p, n, int(line or 0)): set(json.loads(c or "[]")) for p, n, line, c in rows}


# #8161: the `variant` edges (fcall_candidates): every definition a C call ties across, one row each
_VARIANTS_SQL = """
SELECT sfd.file_path, sfn.func_name, sfn.start_line, dfd.file_path, dfn.func_name, dfn.start_line, v.platform
FROM fcall_candidates v
JOIN function_data sfn ON sfn.id = v.src_func_id
JOIN file_data sfd ON sfd.id = sfn.file_id
JOIN function_data dfn ON dfn.id = v.dst_func_id
JOIN file_data dfd ON dfd.id = dfn.file_id
"""


def _links(db: Path) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(_LINKS_SQL).fetchall()
    finally:
        conn.close()


def _variants(db: Path) -> list[tuple]:
    """#8161: the scan's `variant` edges; none when the DB predates the table."""
    conn = sqlite3.connect(db)
    try:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'fcall_candidates'"
        ).fetchone():
            return []
        return conn.execute(_VARIANTS_SQL).fetchall()
    finally:
        conn.close()


# #9042: the C function-pointer rows. A file-scope table's row has no caller function (only src_func_name),
# so _LINKS_SQL's caller join never returns it.
_POINTER_SQL = {
    "reference": """
SELECT sfd.file_path, dfd.file_path, c.src_func_name IS NOT NULL, c.step
FROM fcall_data c
JOIN file_data sfd ON sfd.id = c.src_file_id
JOIN file_data dfd ON dfd.id = c.dst_file_id
WHERE c.kind = 'reference' AND sfd.language = 'c'
""",
    "binding": """
SELECT fd.file_path, b.names_function
FROM fptr_binding_data b JOIN file_data fd ON fd.id = b.file_id
WHERE fd.language = 'c'
""",
    "dispatch": """
SELECT sfd.file_path, dfd.file_path, d.src_func_id, d.callee
FROM fcall_dispatch_candidates d
JOIN file_data sfd ON sfd.id = d.src_file_id
JOIN file_data dfd ON dfd.id = d.dst_file_id
WHERE sfd.language = 'c'
""",
}
_POINTER_KEYS = (
    "table_file",
    "table_import",
    "body_file",
    "body_import",
    "bindings",
    "bindings_naming_function",
    "dispatch_pairs",
    "dispatch_rows",
)


def _pointer_rows(db: Path, ref: RefGraph) -> collections.Counter:
    """#9042: one C scan's function-pointer rows, for the report; no reference scores them. A row with
    an end in a file `ref` does not score is left out, as an engine link is."""
    conn = sqlite3.connect(db)
    try:
        rows = {name: conn.execute(sql).fetchall() for name, sql in _POINTER_SQL.items()}
    finally:
        conn.close()
    out = collections.Counter(dict.fromkeys(_POINTER_KEYS, 0))
    for sp, dp, from_table, step in rows["reference"]:
        if not (ref.is_vendored(sp) or ref.is_vendored(dp)):
            out[f"{'table' if from_table else 'body'}_{step}"] += 1
    for path, names_function in rows["binding"]:
        if not ref.is_vendored(path):
            out["bindings"] += 1
            out["bindings_naming_function"] += int(bool(names_function))
    pairs = set()
    for sp, dp, src_func_id, callee in rows["dispatch"]:
        if not (ref.is_vendored(sp) or ref.is_vendored(dp)):
            out["dispatch_rows"] += 1
            pairs.add((sp, src_func_id, callee))
    out["dispatch_pairs"] = len(pairs)
    return out


# ----------------------------------------------------------------------------- shape families (#3641 step 1)

# a member access: `.`, `?.`, `->`, `?->`, `::`
_ACCESS = r"(?:\?->|->|\?\.|::|\.)"
# receivers that name the caller's own object or class
_SELF = frozenset({"self", "this", "cls", "super", "$this", "Self", "static", "parent", "base"})
_SHAPE_FAMILY = {
    "bare": "bare-name-call",
    "qualified": "receiver-qualified-call",
    "chained": "chained-call",
    "constructor": "constructor-call",
    "spread": "spread-call",
    "spread-qualified": "spread-call",
    "template": "template-call",
    "other": "other-call-shape",
}


def call_shape(line: str, name: str) -> tuple[str, str]:
    """(shape, receiver) of the call to `name` on a source line, keyed on the CALLEE --
    `requestedCases.push(...parseCaseValue(v))` is a spread call of parseCaseValue, not a
    call qualified by requestedCases. Shapes: template, spread, constructor, qualified
    (receiver = the chain's head identifier), chained (`).name(`), bare, other."""
    n = re.escape(name)
    m = re.search(rf"(\.\.\.\s*)?(new\s+)?((?:[\w$]+\s*{_ACCESS}\s*)*)(\)\s*{_ACCESS}\s*)?(?<![\w$]){n}\s*[(<`]", line)
    if not m:
        return "other", ""
    spread, new, chain, chained = m.group(1), m.group(2), m.group(3), m.group(4)
    head = re.split(_ACCESS, chain)[0].strip() if chain else ""
    before = line[: m.start()]
    if "${" in before and before.rfind("${") > before.rfind("}"):
        return "template", head
    if spread:
        return ("spread-qualified" if head else "spread"), head
    if new:
        return "constructor", head
    if chained:
        return "chained", ""
    if head:
        return "qualified", head
    return "bare", ""


def shape_family(line: str, callee: str) -> str:
    """The family of the call to `callee` as `line` writes it. The callee's name picks the call out of
    the line and never names the family. `callee-not-written`: the line does not spell it at all."""
    word = rf"(?<![\w$]){re.escape(callee)}(?![\w$])"
    if not re.search(word, line):
        return "callee-not-written"
    shape, head = call_shape(line, callee)
    if shape == "qualified":
        if head in _SELF:
            return "self-receiver-call"
        if re.search(rf"::\s*{word}", line):
            return "scoped-call"
    return _SHAPE_FAMILY[shape]


def _php_new(name: str) -> str:
    """PHP's construction of `name` as the source writes it: `new Name;` needs no parentheses, and the class may
    be namespace-qualified (`new \\App\\Name(`). `new Name::$cls` names no class here."""
    return rf"(?<![\w$])new\s+\\?(?:\w+\\)*{re.escape(name)}(?![\w$\\])(?!\s*::)"


def _bare(name: str) -> str:
    """A reference callee as the engine spells it: no `Cls::` prefix, no template arguments
    (libclang names an out-of-class definition `Foo::bar`; the engine's call names are bare)."""
    return re.sub(r"<[^<>]*>", "", name).rsplit("::", 1)[-1]


class _Source:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._cache: dict[str, list[str]] = {}

    def line(self, path: str, line: int) -> str:
        if path not in self._cache:
            try:
                self._cache[path] = _LINES.split(read_source(self.root / path).text)
            except OSError:
                self._cache[path] = []
        lines = self._cache[path]
        return lines[line - 1].strip() if 0 < line <= len(lines) else ""

    def find_call(self, path: str, start: int, end: int, name: str) -> int | None:
        """The first line in [start, end] that calls `name`."""
        written = rf"(?<![\w$]){re.escape(name)}\s*[(<]"
        pat = re.compile(f"{written}|{_php_new(name)}" if path.endswith(".php") else written)
        for ln in range(start, end + 1):
            if pat.search(self.line(path, ln)):
                return ln
        return None


def _site_family(src: _Source, path: str, span: tuple[int, int], caller: str, callee: str) -> str:
    """The family of the caller's first call to `callee` inside its span. A function calling its own
    name starts below its declaration line, which spells that name too."""
    start, end = span
    if callee == caller and end > start:
        start += 1
    line = src.find_call(path, start, end, callee)
    if line is None:
        return "callee-not-written"
    text = src.line(path, line)
    if path.endswith(".php") and re.search(_php_new(callee), text):
        return "constructor-call"
    return shape_family(text, callee)


def _spans(db: Path) -> dict[tuple[str, str, int], tuple[int, int]]:
    """(path, name, start_line) -> the function's (first, last) line."""
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT fd.file_path, fn.func_name, fn.start_line, fn.loc "
            "FROM function_data fn JOIN file_data fd ON fd.id = fn.file_id"
        ).fetchall()
    finally:
        conn.close()
    return {
        (p, n, int(line or 0)): (int(line or 0), int(line or 0) + max(int(loc or 1), 1) - 1) for p, n, line, loc in rows
    }


# ----------------------------------------------------------------------------- scoring


def _to_pyan(defs: dict[tuple[str, str], list[int]], path: str, name: str, line: int):
    """An engine function (repo-relative path) to pyan's key, by name then nearest line."""
    lines = defs.get((path, name))
    if not lines:
        return None
    best = min(lines, key=lambda x: abs(x - line))
    return (path, name, best) if abs(best - line) <= _LINE_SLACK else None


# Languages with overloading: several same-named units in one class, chosen by argument
# types the engine does not see. Their results also report an overload-blind view (#3783).
OVERLOADED_LANGS = frozenset({"java", "cpp", "csharp", "kotlin"})


def _same_file_overload(ref: RefGraph, ks: tuple, kd: tuple) -> bool:
    """A `wrong` link whose target shares its file and name with a reference target of the
    same caller: the right method, a different overload of it."""
    return any(t[0] == kd[0] for t in ref.by_name.get((ks, kd[1]), ()))


def _verdict(ref: RefGraph, ks: tuple, kd: tuple) -> str:
    if (ks, kd) in ref.edges:
        return "agree"
    if ref.by_name.get((ks, kd[1])):
        return "wrong"
    if (ks, kd[1]) in ref.external:
        return "external"
    return "unconfirmed"


def _direct_edges(reference: str, ref: RefGraph, edges: set[tuple]) -> set[tuple]:
    """The reference edges direct-call recall is taken over: a call whose text names its callee (kind `named`).

    For C also only a callee name the reference defines in ONE file: with several (one per platform, or unrelated
    `static` helpers) which file is meant depends on the build, and the engine keeps every copy as a `variant` row.
    The rule reads the reference alone, never what the engine linked, so it drops hits and misses alike."""
    out = {e for e in edges if ref.kind(e) == "named"}
    if reference == REFERENCE["c"]:
        files = collections.Counter(name for _path, name in ref.defs)
        out = {e for e in out if files[e[1][1]] == 1}
    return out


def _score(reference: str, repos, samples: int = 0) -> dict[str, Any]:
    """Engine links vs a reference graph. `repos` yields (name, RefGraph, engine db[, repo root]);
    with a root, each strict-precision and recall miss is also counted by shape family."""
    totals = {g: collections.Counter() for g in ("confident", "ambiguous", "decorator", "reference", "ctor")}
    recall_dec_hits = recall_all_hits = 0
    recall_hits = recall_total = 0
    recall_overload_hits = 0
    named_hits = named_total = 0
    wrong_examples: list[str] = []
    external_examples: list[str] = []
    per_repo = {}
    # per-kind reporting (#8161, not gated): verdicts and recall per resolver step and per fcall kind, the
    # recall an ambiguous link would add, and the reference's edges by call kind (clang_callgraph labels them)
    by_step: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    step_hits: collections.Counter = collections.Counter()
    fkind_hits: collections.Counter = collections.Counter()
    ambiguous_hits = 0
    ref_kind_edges: collections.Counter = collections.Counter()
    ref_kind_hits: collections.Counter = collections.Counter()
    # #8161: `variant` edges (report-only): their verdicts, and recall with them added to the confident links
    variant_counts: collections.Counter = collections.Counter()
    recall_variant_hits = 0
    direct_hits = direct_total = 0
    labelled = False
    pyan_denom: collections.Counter = collections.Counter()
    families: collections.Counter = collections.Counter()
    bucketed = False
    for repo_name, ref, db, *root in repos:
        defs, edges, by_name = ref.defs, ref.edges, ref.by_name
        src = _Source(root[0]) if root else None
        spans = _spans(db) if root else {}
        bucketed = bucketed or bool(root)
        mine: set[tuple] = set()
        mine_dec: set[tuple] = set()
        mine_ref: set[tuple] = set()
        mine_ctor: set[tuple] = set()  # #8161 (P3): C++ constructions the text does not write as a call
        mine_amb: set[tuple] = set()
        by_step_links: dict[str, set[tuple]] = collections.defaultdict(set)
        repo_counts = {g: collections.Counter() for g in totals}
        for sp, sn, sl, _callee, step, dp, dn, dl, kind in _links(db):
            if ref.is_vendored(sp) or ref.is_vendored(dp):
                continue  # a vendored copy the gate does not score (the corpus entry's callgraph_vendored)
            if kind in ("decorator", "reference", "ctor"):
                # decorated function -> decorator, function -> a function it uses as a
                # value: each its own precision and recall line; the gated call
                # metrics below stay calls-only
                ks, kd = _to_pyan(defs, sp, sn, sl), _to_pyan(defs, dp, dn, dl)
                if step not in CONFIDENT:
                    continue
                if ks is None or kd is None:
                    repo_counts[kind]["unmapped"] += 1
                    continue
                {"decorator": mine_dec, "reference": mine_ref, "ctor": mine_ctor}[kind].add((ks, kd))
                repo_counts[kind][_verdict(ref, ks, kd)] += 1
                continue
            if kind not in (None, "call"):
                continue
            group = "confident" if step in CONFIDENT else "ambiguous" if step in AMBIGUOUS else None
            if group is None:
                continue
            ks, kd = _to_pyan(defs, sp, sn, sl), _to_pyan(defs, dp, dn, dl)
            if ks is None or kd is None:
                repo_counts[group]["unmapped"] += 1
                by_step[step]["unmapped"] += 1
                continue
            (mine if group == "confident" else mine_amb).add((ks, kd))
            by_step_links[step].add((ks, kd))
            verdict = _verdict(ref, ks, kd)
            by_step[step][verdict] += 1
            if group == "confident" and verdict == "wrong" and len(wrong_examples) < samples:
                other = sorted(by_name[(ks, kd[1])])[0]
                wrong_examples.append(f"{repo_name}: {sp}:{sn} -> {dp}:{dl} ({reference}: {other[0]}:{other[2]})")
            if group == "confident" and verdict == "external" and len(external_examples) < samples:
                external_examples.append(f"{repo_name}: {sp}:{sn} -> {dp}:{dn}@{dl} ({reference}: outside the repo)")
            repo_counts[group][verdict] += 1
            overload = verdict == "wrong" and _same_file_overload(ref, ks, kd)
            if overload:
                repo_counts[group]["wrong_overload"] += 1
            if src is not None and group == "confident" and verdict in ("wrong", "external"):
                line = int(sl or 0)
                span = spans.get((sp, sn, line), (line, line))
                family = "wrong-overload" if overload else _site_family(src, sp, span, _bare(sn), _bare(str(_callee)))
                families[f"fp:{family}"] += 1
        mine_var: set[tuple] = set()
        for sp, sn, sl, dp, dn, dl, _platform in _variants(db):
            if ref.is_vendored(sp) or ref.is_vendored(dp):
                continue
            ks, kd = _to_pyan(defs, sp, sn, sl), _to_pyan(defs, dp, dn, dl)
            if ks is None or kd is None:
                variant_counts["unmapped"] += 1
                continue
            mine_var.add((ks, kd))
            variant_counts[_verdict(ref, ks, kd)] += 1
        mapped_edges = {e for e in edges if e[1][1]}
        recall_variant_hits += len(mapped_edges & (mine | mine_var))
        recall_total += len(mapped_edges)
        recall_hits += len(mapped_edges & mine)
        # the same edge up to the overload: the engine linked this caller to a unit of the
        # callee's name in the callee's file
        mine_overload = {(ks, (kd[0], kd[1])) for ks, kd in mine}
        recall_overload_hits += sum(1 for ks, kd in mapped_edges if (ks, (kd[0], kd[1])) in mine_overload)
        recall_dec_hits += len(mapped_edges & (mine | mine_dec))
        recall_all_hits += len(mapped_edges & (mine | mine_dec | mine_ref | mine_ctor))
        for step, linked in by_step_links.items():
            step_hits[step] += len(mapped_edges & linked)
        for fkind, linked in (("call", mine), ("decorator", mine_dec), ("reference", mine_ref), ("ctor", mine_ctor)):
            fkind_hits[fkind] += len(mapped_edges & linked)
        ambiguous_hits += len((mapped_edges & mine_amb) - mine)
        labelled = labelled or bool(ref.kinds)
        direct = _direct_edges(reference, ref, mapped_edges)
        direct_total += len(direct)
        direct_hits += len(direct & mine)
        for e in mapped_edges:
            ref_kind_edges[ref.kind(e)] += 1
            # a labelled kind is reached by a call edge or (#8161 P3) the engine's `ctor` edge
            ref_kind_hits[ref.kind(e)] += e in mine or (ref.kind(e) != "named" and e in mine_ctor)
        # Resolution recall: only reference edges whose callee NAME the engine extracted
        # for that caller -- the resolver's own share, apart from Level 1's misses
        # and from pyan's reference edges (a function passed or returned, which the
        # #3327 contract does not count as a call).
        extracted = {}
        caller_at: dict[tuple, tuple[str, tuple[int, int]]] = {}  # reference key -> the engine's file and span
        for (p, n, line), names in _extracted(db).items():
            k = _to_pyan(defs, p, n, line)
            if k is not None:
                extracted.setdefault(k, set()).update(names)
                if (p, n, line) in spans:
                    caller_at.setdefault(k, (p, spans[(p, n, line)]))
        if src is not None:
            for ks, kd in mapped_edges - mine:
                callee = _bare(kd[1])
                sites = ref.sites.get((ks, kd))
                if ks not in extracted:
                    family = "caller-not-extracted"
                elif kd[1] not in extracted[ks] and callee not in extracted[ks]:
                    family = "not-extracted"  # Level 1's miss
                elif sites:
                    family = shape_family(src.line(ks[0], min(sites)), callee)
                elif ks in caller_at:
                    path, span = caller_at[ks]
                    family = _site_family(src, path, span, _bare(ks[1]), callee)
                else:
                    family = "callee-not-written"
                families[f"fn:{family}"] += 1
        named = {e for e in mapped_edges if e[1][1] in extracted.get(e[0], ())}
        named_total += len(named)
        named_hits += len(named & mine)
        if reference == "pyan3":
            for e in mapped_edges:
                ks, kd = e
                if e in mine:
                    pyan_denom["linked_call"] += 1
                elif e in mine_dec:
                    pyan_denom["linked_decorator"] += 1
                elif e in mine_ref:
                    pyan_denom["linked_reference"] += 1
                elif e in mine_amb:
                    pyan_denom["ambiguous_call"] += 1
                elif (ks, (kd[0], kd[1])) in mine_overload:
                    # Same (file, name) linked at a different line (e.g. @property getter vs @prop.setter)
                    pyan_denom["artifact_line_mismatch"] += 1
                elif kd[1] == "__init__" and "__init__" not in extracted.get(ks, ()):
                    # pyan3 links methods using `self` to Class.__init__ without an instantiation call
                    pyan_denom["artifact_init_self"] += 1
                elif kd[1] in extracted.get(ks, ()):
                    pyan_denom["missed_unlinked"] += 1
                else:
                    pyan_denom["missed_unextracted"] += 1
        for g in totals:
            totals[g].update(repo_counts[g])
        per_repo[repo_name] = {g: dict(c) for g, c in repo_counts.items()}

    def rates(c: collections.Counter) -> dict[str, Any]:
        judged = c["agree"] + c["wrong"]
        strict = judged + c["external"]
        return {
            **dict(c),
            "precision_pct": round(100.0 * c["agree"] / judged, 1) if judged else None,
            "wrong_target_pct": round(100.0 * c["wrong"] / judged, 1) if judged else None,
            # also counts a link the reference proves goes outside the repo as wrong
            "strict_precision_pct": round(100.0 * c["agree"] / strict, 1) if strict else None,
            # a different overload of the right method counted as right
            "overload_blind_precision_pct": round(100.0 * (c["agree"] + c["wrong_overload"]) / judged, 1)
            if judged
            else None,
        }

    def share(n: int, d: int) -> float | None:
        return round(100.0 * n / d, 1) if d else None

    kinds: dict[str, Any] = {
        "by_step": {
            step: {
                **rates(c),
                "group": "confident" if step in CONFIDENT else "ambiguous",
                "recall_hits": step_hits[step],
                # the share of reference edges a link of this step lands on (an ambiguous step's: if promoted)
                "recall_pct": share(step_hits[step], recall_total),
            }
            for step, c in sorted(by_step.items())
        },
        "by_fcall_kind": {
            fkind: {**rates(c), "recall_hits": fkind_hits[fkind], "recall_pct": share(fkind_hits[fkind], recall_total)}
            for fkind, c in (
                ("call", totals["confident"]),
                ("decorator", totals["decorator"]),
                ("reference", totals["reference"]),
                ("ctor", totals["ctor"]),
            )
        },
        # reference edges only an ambiguous link reaches: what promoting every ambiguous guess would add
        "ambiguous_recall_pct": share(ambiguous_hits, recall_total),
    }
    if sum(variant_counts.values()):
        # #8161: the `variant` edges (all definitions a C call ties across): verdicts, and recall with them
        kinds["variant"] = rates(variant_counts)
        kinds["recall_with_variants_pct"] = share(recall_variant_hits, recall_total)
    if labelled:
        # the reference's edges by call kind (clang_callgraph): named calls, and the calls the text does not name
        kinds["reference_kinds"] = {
            k: {
                "edges": ref_kind_edges[k],
                "linked": ref_kind_hits[k],
                "missed": ref_kind_edges[k] - ref_kind_hits[k],
                "recall_pct": share(ref_kind_hits[k], ref_kind_edges[k]),
            }
            for k in sorted(ref_kind_edges, key=lambda k: (-ref_kind_edges[k], k))
        }
        labelled_edges = sum(n for k, n in ref_kind_edges.items() if k != "named")
        labelled_hits = sum(n for k, n in ref_kind_hits.items() if k != "named")
        kinds["recall_named_pct"] = share(ref_kind_hits["named"], ref_kind_edges["named"])
        kinds["recall_labelled_kinds_pct"] = share(labelled_hits, labelled_edges)
        kinds["direct_recall_pct"] = share(direct_hits, direct_total)
        kinds["direct_edges"] = direct_total
    if reference == "pyan3" and pyan_denom:
        artifacts = pyan_denom["artifact_init_self"] + pyan_denom["artifact_line_mismatch"]
        adj_denom = recall_total - artifacts
        kinds["pyan_denominator"] = dict(pyan_denom)
        kinds["recall_adjusted_pct"] = share(recall_all_hits, adj_denom)

    if bucketed:
        # the family counts sum to family_fp (strict-precision misses) and family_fn (recall misses)
        kinds["families"] = dict(sorted(families.items()))
        kinds["family_fp"] = totals["confident"]["wrong"] + totals["confident"]["external"]
        kinds["family_fn"] = recall_total - recall_hits

    return {
        **kinds,
        "reference": reference,
        "confident": rates(totals["confident"]),
        "ambiguous": rates(totals["ambiguous"]),
        "recall_pct": round(100.0 * recall_hits / recall_total, 1) if recall_total else None,
        "recall_overload_blind_pct": round(100.0 * recall_overload_hits / recall_total, 1) if recall_total else None,
        # calls + decorator edges (decorated function -> decorator), not gated
        "decorator": rates(totals["decorator"]),
        "recall_with_decorators_pct": round(100.0 * recall_dec_hits / recall_total, 1) if recall_total else None,
        # calls + decorators + references (function names used as values), not gated
        "reference_edges": rates(totals["reference"]),
        "recall_all_kinds_pct": round(100.0 * recall_all_hits / recall_total, 1) if recall_total else None,
        "resolution_recall_pct": round(100.0 * named_hits / named_total, 1) if named_total else None,
        "named_pyan_edges": named_total,
        "pyan_edges": recall_total,
        "per_repo": per_repo,
        "wrong_examples": wrong_examples,
        "external_examples": external_examples,
    }


def score_language(lang: str, samples: int = 0, use_cache: bool = True, corpus: str | None = None) -> dict[str, Any]:
    """Engine links vs `lang`'s registered reference (callgraph_refs.REFERENCES) on
    its corpus: language-crucible for python, the pinned tests/import_graph_corpus.json
    repos for the rest. Not language-crucible for those: its samples are flattened
    into one directory per repo, so no relative import resolves and a compiler
    reference would know almost nothing. `corpus` picks another lane (python's
    `import_graph` lane: flask as the repo it is, its package imports intact, #8161)."""
    ref = REFERENCES[lang]
    versions: set[str] = set()
    pointers: collections.Counter = collections.Counter()

    def repos():
        for name, path in corpus_repos(lang, corpus):
            graph, version = reference_graph(lang, path, use_cache)
            versions.add(version)
            db = _scan(path)
            if lang == "c":
                # Counter.update adds and keeps a zero count; `+=` would drop it
                pointers.update(_pointer_rows(db, graph))
            yield name, graph, db, path

    result = _score(ref.tool, repos(), samples)
    if lang == "c":
        result["c_pointer_rows"] = dict(pointers)
    result["reference_version"] = ", ".join(sorted(versions))
    result["lang"] = lang
    if corpus is None:
        # each further lane is scored and baselined on its own (a section of the language's baseline)
        result["lanes"] = {c: score_language(lang, samples, use_cache, c) for c in ref.extra_corpora}
    return result


def score_python(samples: int = 0) -> dict[str, Any]:
    return score_language("python", samples)


def score_typescript(samples: int = 0) -> dict[str, Any]:
    return score_language("typescript", samples)


# ----------------------------------------------------------------------------- cobol / answer keys


def score_cobol() -> dict[str, Any]:
    sys.path.insert(0, str(TOOLS))
    import mainframe_corpus as mc
    from cobol_answer_key import keyed_dead, keyed_unit_name, keyed_units, sibling_at

    out: dict[str, Any] = {}
    for corpus in mc.load_manifest():
        key_path = corpus.get("answer_key")
        if not key_path:
            continue
        db = mc.cache_root() / "_scans" / corpus["name"]
        dbs = sorted(db.glob("*/*_master.db"), key=lambda p: p.stat().st_mtime)
        if not dbs:
            out[corpus["name"]] = "not scanned: run mainframe_corpus.py fetch+scan"
            continue
        key = json.loads((REPO_ROOT / key_path).read_text())
        programs = key.get("programs", {})
        c = collections.Counter()
        bad: list[str] = []
        for sp, sn, sl, _callee, step, dp, dn, dl, _kind in _links(dbs[-1]):
            prog = programs.get(sp)
            if prog is None or step not in CONFIDENT:
                continue
            c["links"] += 1
            # #4206: a sibling program's units are `PROG:NAME`, placed by line.
            units = {(u["name"].upper(), int(u["line"])) for u in keyed_units(prog)}
            dead = {n.upper() for n in keyed_dead(prog)}
            dn = keyed_unit_name(prog, str(dn).upper(), int(dl))
            if dp != sp or sibling_at(prog, int(sl or 0)) != sibling_at(prog, int(dl)):
                c["other_program"] += 1
                bad.append(f"{sp}:{sn} -> {dp}:{dn}")
            elif (str(dn).upper(), int(dl)) not in units:
                c["not_a_unit"] += 1
                bad.append(f"{sp}:{sn} -> {dn}@{dl}")
            elif str(dn).upper() in dead:
                c["into_dead_unit"] += 1
                bad.append(f"{sp}:{sn} -> dead {dn}")
            else:
                c["correct"] += 1
        out[corpus["name"]] = {
            **dict(c),
            "correct_pct": round(100.0 * c["correct"] / c["links"], 1) if c["links"] else None,
            "issues": bad[:10],
        }
    return out


def gated_metrics(py: dict[str, Any]) -> dict[str, Any]:
    """The flat, baseline-able view of a _score result (python or typescript)."""
    out = {
        "confident_precision_pct": py["confident"]["precision_pct"],
        "confident_judged": py["confident"].get("agree", 0) + py["confident"].get("wrong", 0),
        "ambiguous_precision_pct": py["ambiguous"]["precision_pct"],
        "recall_pct": py["recall_pct"],
        "resolution_recall_pct": py["resolution_recall_pct"],
        "pyan_edges": py["pyan_edges"],
        # decorator edges (kind='decorator'): reported and baselined, not gated
        "decorator_precision_pct": (py.get("decorator") or {}).get("precision_pct"),
        "decorator_judged": (py.get("decorator") or {}).get("agree", 0) + (py.get("decorator") or {}).get("wrong", 0),
        "recall_with_decorators_pct": py.get("recall_with_decorators_pct"),
        "reference_precision_pct": (py.get("reference_edges") or {}).get("precision_pct"),
        "reference_judged": (py.get("reference_edges") or {}).get("agree", 0)
        + (py.get("reference_edges") or {}).get("wrong", 0),
        "recall_all_kinds_pct": py.get("recall_all_kinds_pct"),
    }
    ref = BY_TOOL.get(str(py.get("reference")))
    if ref is not None and ref.reports_external:
        # the checker's extra verdict: a confident link it proves leaves the repo.
        # Reported and baselined, not gated (yet).
        out["confident_external"] = py["confident"].get("external", 0)
        out["confident_strict_precision_pct"] = py["confident"].get("strict_precision_pct")
        out["confident_unmapped"] = py["confident"].get("unmapped", 0)
        out["reference_version"] = py.get("reference_version")
        for k in ("decorator_precision_pct", "decorator_judged", "recall_with_decorators_pct"):
            out.pop(k)
        for k in ("reference_precision_pct", "reference_judged", "recall_all_kinds_pct"):
            out.pop(k)
    if "direct_recall_pct" in py:
        # reported and baselined, not gated: recall over direct calls only (_direct_edges)
        out["direct_recall_pct"] = py["direct_recall_pct"]
        out["direct_edges"] = py["direct_edges"]
    if "families" in py:
        out.update({k: py[k] for k in ("families", "family_fp", "family_fn")})
    if "pyan_denominator" in py:
        out["pyan_denominator"] = py["pyan_denominator"]
        out["recall_adjusted_pct"] = py.get("recall_adjusted_pct")
    for lane, scored in (py.get("lanes") or {}).items():
        out[lane] = gated_metrics(scored)
    if py.get("lang") in OVERLOADED_LANGS:
        # reported and baselined, not gated: how much of `wrong` is only the overload choice
        out["confident_wrong_overload"] = py["confident"].get("wrong_overload", 0)
        out["confident_overload_blind_precision_pct"] = py["confident"].get("overload_blind_precision_pct")
        out["recall_overload_blind_pct"] = py.get("recall_overload_blind_pct")
    return out


def lanes(lang: str) -> tuple[str, ...]:
    """The further corpora `lang` is scored on, each a section of its baseline (python: `import_graph`)."""
    return REFERENCES[lang].extra_corpora if lang in REFERENCES else ()


def regressions(current: dict[str, Any], baseline: dict[str, Any], lang: str = "python") -> list[str]:
    out = [
        f"{lang}: {m} {baseline[m]} -> {current.get(m)}"
        for m in GATED
        if baseline.get(m) is not None and (current.get(m) or 0.0) < baseline[m] - TOLERANCE_PP
    ]
    for lane in lanes(lang):
        if isinstance(baseline.get(lane), dict):
            if not isinstance(current.get(lane), dict):
                out.append(f"{lang} ({lane}): no longer measured")
                continue
            out += [f"{lang} ({lane}): {m} {baseline[lane][m]} -> {current[lane].get(m)}"
                    for m in GATED
                    if baseline[lane].get(m) is not None
                    and (current[lane].get(m) or 0.0) < baseline[lane][m] - TOLERANCE_PP]  # fmt: skip
    # a shape family that grew, even with precision and recall inside tolerance; a baseline without
    # `families` is skipped
    for label, cur, base in _sections(current, baseline, lang):
        out += gl.family_regressions({label: cur}, {label: base}, FAMILY_COUNTS, TOLERANCE_PP)
    return out


def _sections(current: dict[str, Any], baseline: dict[str, Any], lang: str):
    """(label, current row, baseline row) for the language and each lane both sides have."""
    yield lang, current, baseline
    for lane in lanes(lang):
        if isinstance(current.get(lane), dict) and isinstance(baseline.get(lane), dict):
            yield f"{lang} ({lane})", current[lane], baseline[lane]


def render(current: dict[str, Any], lang: str = "python") -> str:
    def pct(v: Any) -> str:
        return "n/a" if v is None else f"{v}%"

    def row(label: str, m: dict[str, Any]) -> str:
        return (
            f"| {label} | {reference} | {pct(m['confident_precision_pct'])} ({m['confident_judged']} judged) | "
            f"{pct(m['ambiguous_precision_pct'])} | {pct(m['recall_pct'])} | "
            f"{pct(m['resolution_recall_pct'])} |"
        )

    reference = REFERENCE[lang]
    lines = [
        "| language | reference | confident precision | ambiguous precision | recall | resolution recall |",
        "|---|---|---|---|---|---|",
        row(lang if not lanes(lang) else f"{lang} ({REFERENCES[lang].corpus})", current),
        *(row(f"{lang} ({lane})", current[lane]) for lane in lanes(lang) if isinstance(current.get(lane), dict)),
    ]
    if current.get("confident_strict_precision_pct") is not None:
        lines.append(
            f"\nconfident links {reference} resolves outside the repo (not gated): {current['confident_external']}; "
            f"strict precision counting them wrong {pct(current['confident_strict_precision_pct'])}; "
            f"unmapped (an end {reference} has no function for) {current['confident_unmapped']}"
        )
    if current.get("direct_recall_pct") is not None:
        lines.append(
            f"\ndirect-call recall (not gated): {pct(current['direct_recall_pct'])} of {current['direct_edges']} direct "
            f"calls, out of {current['pyan_edges']} reference edges in all"
        )
    if current.get("confident_overload_blind_precision_pct") is not None:
        lines.append(
            f"\noverloads (not gated): {current['confident_wrong_overload']} of the wrong links are a different "
            f"overload of the right method; counting those right, precision "
            f"{pct(current['confident_overload_blind_precision_pct'])}, recall {pct(current['recall_overload_blind_pct'])}"
        )
    if current.get("decorator_precision_pct") is not None:
        lines.append(
            f"\ndecorator edges (not gated): precision {pct(current['decorator_precision_pct'])} "
            f"({current['decorator_judged']} judged); recall with decorators {pct(current['recall_with_decorators_pct'])}"
        )
    if current.get("reference_precision_pct") is not None:
        lines.append(
            f"reference edges (not gated): precision {pct(current['reference_precision_pct'])} "
            f"({current['reference_judged']} judged); recall, all kinds {pct(current['recall_all_kinds_pct'])}"
        )
    rows = {
        label: {
            "top_families": [
                {"cause": c, "count": n} for c, n in sorted(m["families"].items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "family_fp": m["family_fp"],
            "family_fn": m["family_fn"],
        }
        for label, m, _ in _sections(current, current, lang)
        if "families" in m
    }
    if rows:
        lines.append("\n" + gl.render_families(rows, FAMILY_COUNTS))
    return "\n".join(lines)


def render_kinds(full: dict[str, Any], label: str) -> str:
    """The per-kind view of one _score result (#8161): reported, never gated."""

    def pct(v: Any) -> str:
        return "n/a" if v is None else f"{v}%"

    lines = [
        f"\n{label} by resolver step (not gated): judged = agree + wrong; recall share = reference edges a link of "
        "that step lands on (an ambiguous step's: if it were promoted)",
        "| step | group | judged | precision | strict precision | unmapped | recall share |",
        "|---|---|---|---|---|---|---|",
    ]
    for step, m in (full.get("by_step") or {}).items():
        lines.append(
            f"| {step} | {m['group']} | {m.get('agree', 0) + m.get('wrong', 0)} | {pct(m['precision_pct'])} | "
            f"{pct(m['strict_precision_pct'])} | {m.get('unmapped', 0)} | {pct(m['recall_pct'])} |"
        )
    fk = full.get("by_fcall_kind") or {}
    lines.append(
        "fcall kinds (confident; not gated): "
        + "; ".join(
            f"{k} precision {pct(m['precision_pct'])} ({m.get('agree', 0) + m.get('wrong', 0)} judged), recall share "
            f"{pct(m['recall_pct'])}"
            for k, m in fk.items()
            if m.get("agree", 0) + m.get("wrong", 0) or m["recall_hits"]
        )
        + f"; ambiguous links alone would add {pct(full.get('ambiguous_recall_pct'))} recall"
    )
    var = full.get("variant")
    if var:
        lines.append(
            f"variant edges (not gated): {var.get('agree', 0) + var.get('wrong', 0)} judged, "
            f"{pct(var['precision_pct'])} agree, {var.get('unmapped', 0)} unmapped; recall "
            f"{pct(full.get('recall_pct'))} without them, {pct(full.get('recall_with_variants_pct'))} with them"
        )
    rk = full.get("reference_kinds")
    if rk:
        lines += [
            f"\nreference edges by call kind (not gated): named-call recall {pct(full.get('recall_named_pct'))}, "
            f"labelled-kinds recall {pct(full.get('recall_labelled_kinds_pct'))}, full-reference recall "
            f"{pct(full.get('recall_pct'))}",
            "| kind | reference edges | linked | missed | recall |",
            "|---|---|---|---|---|",
            *(
                f"| {k} | {m['edges']} | {m['linked']} | {m['missed']} | {pct(m['recall_pct'])} |"
                for k, m in rk.items()
            ),
        ]
    pd = full.get("pyan_denominator")
    if pd:
        lines += [
            (
                f"\npyan3 denominator breakdown (not gated; artifact-adjusted recall all kinds "
                f"{pct(full.get('recall_adjusted_pct'))}):"
            ),
            "| category | edges | share |",
            "|---|---|---|",
            *(
                f"| {k} | {v} | {pct(round(100.0 * v / full['pyan_edges'], 1) if full.get('pyan_edges') else None)} |"
                for k, v in sorted(pd.items(), key=lambda kv: (-kv[1], kv[0]))
            ),
        ]
    p = full.get("c_pointer_rows")
    if p:
        lines.append(
            f"\nC function-pointer rows (report only; libclang's call graph does not score them): `reference` rows "
            f"from file-scope tables {p['table_file']} `file` / {p['table_import']} `import`, from functions "
            f"{p['body_file']} `file` / {p['body_import']} `import`; field bindings {p['bindings']} "
            f"({p['bindings_naming_function']} naming a function); dispatch candidates {p['dispatch_rows']} rows "
            f"for {p['dispatch_pairs']} caller/callee pairs"
        )
    return "\n".join(lines)


def _ledger_families(lang: str, row: dict[str, Any]) -> None:
    """The language's families, and each lane's, into the graph comparison ledger."""
    gl.merge_resolution_families({label: cur for label, cur, _ in _sections(row, row, lang)}, gl.LEDGER)


def _sync_ledger(mode: str) -> int:
    for lang in sorted(REFERENCES):
        if mode not in (lang, "all"):
            continue
        if not BASELINES[lang].exists():
            print(f"call_graph_resolution: FAIL -- no {lang} baseline; run --regenerate")
            return 1
        _ledger_families(lang, json.loads(BASELINES[lang].read_text()))
        print(f"call_graph_resolution: {lang} shape families copied into the ledger")
    return 0


def _gate(
    lang: str,
    current: dict[str, Any],
    a: argparse.Namespace,
    version: str | None = None,
    full: dict[str, Any] | None = None,
) -> int:
    baseline_path = BASELINES[lang]
    table = render(current, lang)
    if full is not None:
        table += render_kinds(full, lang if not lanes(lang) else f"{lang} ({REFERENCES[lang].corpus})")
        for lane, sub in (full.get("lanes") or {}).items():
            table += render_kinds(sub, f"{lang} ({lane})")
    print(table)
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as fh:
            fh.write(f"### Call resolution (Level 2: {lang} engine links vs {REFERENCE[lang]})\n\n" + table + "\n\n")
    # #2682: an audit that measured nothing must not pass.
    if (a.ci or a.regenerate) and not all(
        m["confident_judged"] for m in (current, *(current[lane] for lane in lanes(lang) if lane in current))
    ):
        print(f"call_graph_resolution: FAIL -- no confident {lang} link was judged (scan, reference or corpus problem)")
        return 1
    pinned = REFERENCES[lang].version
    if version and version != pinned:
        msg = f"{REFERENCE[lang]} {version} is not the pinned {pinned}; numbers are not comparable to the baseline"
        if a.regenerate:
            print(f"call_graph_resolution: FAIL -- {msg}")
            return 1
        print(f"call_graph_resolution: WARNING -- {msg}")
    if a.regenerate:
        baseline_path.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n")
        print(f"call_graph_resolution: baseline rewritten -> {baseline_path.relative_to(REPO_ROOT)}")
        _ledger_families(lang, current)
        return 0
    if a.ci:
        if not baseline_path.exists():
            print(f"call_graph_resolution: no {lang} baseline; run --regenerate")
            return 1
        bad = regressions(current, json.loads(baseline_path.read_text()), lang)
        if bad:
            print("call_graph_resolution: REGRESSION\n  " + "\n  ".join(bad))
            return 1
        print(f"call_graph_resolution: OK -- no gated {lang} metric dropped beyond the baseline tolerance.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=(*sorted(REFERENCES), "cobol", "all"))
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--json", metavar="PATH")
    ap.add_argument("--ci", action="store_true", help="fail on a drop beyond the baseline tolerance")
    ap.add_argument("--regenerate", action="store_true", help="rewrite the committed baseline(s)")
    ap.add_argument("--sync-ledger", action="store_true", help="copy the baselines' families into the ledger; no scan")
    ap.add_argument("--no-cache", action="store_true", help="rebuild the reference graphs (callgraph_refs cache)")
    ap.add_argument("--summary", metavar="PATH", help="append the tables here (e.g. $GITHUB_STEP_SUMMARY)")
    a = ap.parse_args(argv)
    if (a.ci or a.regenerate or a.sync_ledger) and a.mode == "cobol":
        print(
            "call_graph_resolution: --ci/--regenerate/--sync-ledger take the reference languages "
            "(cobol is gated by the ground-truth ledger)"
        )
        return 2
    if a.sync_ledger:
        if a.ci or a.regenerate:
            ap.error("--sync-ledger measures nothing; run it without --ci / --regenerate")
        return _sync_ledger(a.mode)
    result: dict[str, Any] = {}
    for lang in sorted(REFERENCES):
        if a.mode in (lang, "all"):
            result[lang] = score_language(lang, a.samples, use_cache=not a.no_cache)
    if a.mode in ("cobol", "all"):
        result["cobol"] = score_cobol()

    def brief(v: dict[str, Any]) -> dict[str, Any]:
        out = {kk: vv for kk, vv in v.items() if kk not in ("per_repo", "lanes")}
        if isinstance(v.get("lanes"), dict):
            out["lanes"] = {lane: brief(sub) for lane, sub in v["lanes"].items()}
        return out

    print(json.dumps({k: brief(v) if k in REFERENCES else v for k, v in result.items()}, indent=2))
    if a.json:
        Path(a.json).write_text(json.dumps(result, indent=2) + "\n")
    rc = 0
    for lang in sorted(REFERENCES):
        if lang in result:
            rc |= _gate(lang, gated_metrics(result[lang]), a, result[lang].get("reference_version"), result[lang])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
