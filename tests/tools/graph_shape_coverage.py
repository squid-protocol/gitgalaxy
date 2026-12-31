#!/usr/bin/env python3
"""The state of calls and imports: every shape real code writes, how often, and what the shape catalog covers.

Two steps, because the counting is slow and the statuses change with every catalog edit:

    mine     walk large local source trees with the shape miner's extractors (graph_shape_miner.EXTRACTORS) and
             record, per language, each shape key's occurrences, the repositories that write it and its family, in
             docs/graph_shapes/pool_counts.json (committed). Hours over the whole corpus pool; run it by hand.
    render   join that snapshot with the live catalogs (tests/graph_shapes/<lang>/catalog.toml) into
             docs/graph_shapes/coverage.md, coverage.svg, cross_language.svg and one <lang>.svg per language. A pure
             function of committed files: generated_docs.py renders it on every push to main and publishes it to
             `generated`.

A shape's status comes from the catalog cases that carry its key:

    supported        every case draws its `expect` (a `truth-bug` case counts here: the engine is right)
    partial          some cases supported, some `gap`
    gap              only `gap` cases: a known engine gap, with its issue
    out-of-contract  only `out-of-contract` cases: deliberately not drawn
    untested         no case: real code writes it, nothing pins it

"Supported" means the catalog's fixture for the shape passes. It is not a claim that every real occurrence resolves:
the accuracy tools (call_graph_accuracy.py, import_graph_accuracy.py, call_graph_resolution.py) measure that.

    python tests/tools/graph_shape_coverage.py mine /nvme-data/gitgalaxy-data --crucible <language-crucible> --jobs 8
    python tests/tools/graph_shape_coverage.py render            # write the pages into docs/graph_shapes (git-ignored)
    python tests/tools/graph_shape_coverage.py table             # the per-language summary as markdown, to stdout

`mine` needs tree-sitter-language-pack at CI's pin (ci/requirements/treesitter.txt); `render` needs neither it nor a
scan. See .claude/skills/graph-shape-gaps/SKILL.md.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import signal
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from html import escape
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import chart_scale  # noqa: E402
import graph_shapes  # noqa: E402

OUT_DIR = REPO_ROOT / "docs" / "graph_shapes"
SNAPSHOT = OUT_DIR / "pool_counts.json"
MAX_BYTES = 2_000_000  # a larger file is generated or minified: skipped, and counted as skipped
FILE_SECONDS = (
    60  # a file the extractor needs longer for (a bundled or minified file under MAX_BYTES) is skipped, counted
)

GRAPHS = ("calls", "imports")
STATUSES = ("supported", "partial", "gap", "out-of-contract", "untested")
STATUS_LABEL = {
    "supported": "Supported",
    "partial": "Partly supported",
    "gap": "Known gap",
    "out-of-contract": "Out of contract",
    "untested": "Untested",
}
# Status palette: the scale every validation chart shares (chart_scale.py).
FILL = {
    "supported": chart_scale.BLUE,
    "partial": chart_scale.AMBER,
    "gap": chart_scale.RED,
    "out-of-contract": chart_scale.NO_SCORE,
    "untested": chart_scale.UNTESTED,
}
BAR_ORDER = ("untested", "out-of-contract", "gap", "partial", "supported")  # worst to best, left to right
STROKE = {"untested": "#6b6f7b"}
TOP_BARS = 80  # bars drawn per panel; the rest are summarised under the panel


# ------------------------------------------------------------------------------------------------ mine


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _by_name(path: Path) -> str:
    """Sort key: bare `sorted()` over paths ignores case on Windows only, so the order would differ by platform."""
    return path.name


def _roots(pool: Path | None, crucible: Path | None) -> list[tuple[Path, str]]:
    """(directory, repository label) for every repository to mine. A crucible repository the pool also holds (same
    name once case and punctuation are dropped) is left out, so it is not counted twice."""
    roots: list[tuple[Path, str]] = []
    seen: set[str] = set()
    if pool is not None:
        for top in sorted((p for p in pool.iterdir() if p.is_dir() and not p.is_symlink()), key=_by_name):
            if top.name.startswith(("corpus_", "npm_top", "pypi_top")):
                subs = sorted((p for p in top.iterdir() if p.is_dir() and not p.is_symlink()), key=_by_name)
                roots += [(p, f"{top.name}/{p.name}") for p in subs]
                seen |= {_norm(p.name) for p in subs}
            else:
                roots.append((top, top.name))
                seen.add(_norm(top.name))
    if crucible is not None:
        for lang_dir in sorted((p for p in (crucible / "data").iterdir() if p.is_dir()), key=_by_name):
            for repo in sorted((p for p in lang_dir.iterdir() if p.is_dir()), key=_by_name):
                if _norm(repo.name) not in seen:
                    roots.append((repo, f"language-crucible/{lang_dir.name}/{repo.name}"))
    return roots


def _files(root: Path, suffixes: tuple[str, ...], skip: frozenset[str]) -> Iterator[Path]:
    import graph_shape_miner as miner

    for here, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        for name in sorted(names):
            path = Path(here, name)
            if miner.named_by(path, suffixes) and not path.is_symlink():
                yield path


class _SlowFileError(Exception):
    """The extractor took longer than FILE_SECONDS on one file."""


@contextlib.contextmanager
def _file_limit() -> Iterator[None]:
    """Raise _SlowFileError in the block after FILE_SECONDS, and put the previous handler back. Windows has no
    SIGALRM: there the block runs unbounded."""
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def _too_slow(*_: object) -> None:
        raise _SlowFileError

    old = signal.signal(signal.SIGALRM, _too_slow)
    signal.setitimer(signal.ITIMER_REAL, FILE_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def _source_files(
    lang: str, roots: list[tuple[Path, str]], suffixes: tuple[str, ...], skip: frozenset[str]
) -> Iterator[tuple[Path, str]]:
    """(file, repository label) in order. While a repository's files are read, the extractor knows the names all of
    them declare (`graph_shape_miner.project_names`), so an array of another file is no call."""
    import graph_shape_miner as miner

    for root, label in roots:
        paths = [p for p in _files(root, suffixes, miner.SKIP_DIRS) if str(p) not in skip]
        with miner.project_names(lang, (p for p in paths if p.stat().st_size <= MAX_BYTES)):
            for path in paths:
                yield path, label


def mine_language(
    lang: str, roots: list[tuple[Path, str]], skip: frozenset[str] = frozenset(), marker: Path | None = None
) -> dict[str, Any]:
    """One language's counts over every root: occurrences, repositories and family per shape key. Before each parse
    the file's path is written to `marker`, so a parser that aborts the process (a C assertion in a grammar's
    scanner) can be named and skipped by the caller."""
    import graph_shape_miner as miner

    suffixes, extract = miner.EXTRACTORS[lang]
    counts: Counter[str] = Counter()
    families: dict[str, Counter[str]] = defaultdict(Counter)
    repos: dict[str, set[str]] = defaultdict(set)
    files = errors = skipped = slow = 0
    mark = marker.open("w", encoding="utf-8") if marker else None
    for path, label in _source_files(lang, roots, suffixes, skip):
        try:
            if path.stat().st_size > MAX_BYTES:
                skipped += 1
                continue
            if mark:
                mark.seek(0)
                mark.write(str(path))
                mark.truncate()
                mark.flush()
            with _file_limit():
                shapes = extract(path.read_bytes())
        except _SlowFileError:  # 2026-12-09: one bundled Next.js file held JavaScript for over half an hour
            slow += 1
            continue
        except Exception:  # one unreadable or unparsable file must not end an hours-long run
            errors += 1
            continue
        files += 1
        for shape in shapes:
            counts[shape.key] += 1
            families[shape.key][shape.family] += 1
            repos[shape.key].add(label)
    if mark:
        mark.close()
    writers = set().union(*repos.values()) if repos else set()
    return {
        "files": files,
        "repos": len(writers),
        "errors": errors,
        "crashed": len(skip),
        "skipped_large": skipped,
        "skipped_slow": slow,
        "shapes": {
            key: [n, len(repos[key]), families[key].most_common(1)[0][0]]
            for key, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        },
    }


MAX_CRASHES = 50  # files that abort a parser, per language, before the language is given up


def _mine_isolated(lang: str, roots_file: Path, work: Path) -> dict[str, Any]:
    """Mine one language in a child process; when the child dies, skip the file it was parsing and run again."""
    import subprocess

    skip: list[str] = []
    marker, result, skip_file = work / f"{lang}.at", work / f"{lang}.json", work / f"{lang}.skip"
    for _ in range(MAX_CRASHES + 1):
        skip_file.write_text("\n".join(skip), encoding="utf-8")
        cmd = [sys.executable, __file__, "mine-one", lang, str(roots_file), str(skip_file), str(marker), str(result)]
        if subprocess.run(cmd, check=False).returncode == 0:  # noqa: S603 -- our own script, our own arguments
            return json.loads(result.read_text(encoding="utf-8"))
        crashed = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
        if not crashed or crashed in skip:
            raise RuntimeError(f"{lang}: the miner died outside a parse (marker {crashed!r})")
        print(f"{lang}: the parser aborted on {crashed}; skipping it", file=sys.stderr)
        skip.append(crashed)
    raise RuntimeError(f"{lang}: more than {MAX_CRASHES} files abort the parser")


def mine(pool: Path | None, crucible: Path | None, langs: list[str], jobs: int, out: Path, note: str) -> None:
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    import graph_shape_miner as miner
    import tree_sitter_language_pack as pack

    roots = _roots(pool, crucible)
    langs = langs or sorted(set(miner.EXTRACTORS) - miner.PROFILE_ROUTED)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        roots_file = work / "roots.json"
        roots_file.write_text(json.dumps([[str(p), label] for p, label in roots]), encoding="utf-8")
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            results = dict(zip(langs, ex.map(lambda lang: _mine_isolated(lang, roots_file, work), langs), strict=True))
    old = json.loads(out.read_text()) if out.is_file() else {"languages": {}}
    data = {
        "about": {
            "sources": note,
            "repositories": len(roots),
            "parser_pack": getattr(pack, "__version__", "unknown"),
            "max_file_bytes": MAX_BYTES,
        },
        "languages": {**old.get("languages", {}), **results},
    }
    data["languages"] = dict(sorted(data["languages"].items()))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_dump(data), encoding="utf-8", newline="\n")
    for lang in langs:
        r = results[lang]
        print(
            f"{lang}: {r['files']} files, {r['repos']} repos, {len(r['shapes'])} shapes, {r['errors']} errors, "
            f"{r['crashed']} parser aborts"
        )


def _mine_one_main(lang: str, roots_file: str, skip_file: str, marker: str, result: str) -> int:
    roots = [(Path(p), label) for p, label in json.loads(Path(roots_file).read_text(encoding="utf-8"))]
    skip = frozenset(x for x in Path(skip_file).read_text(encoding="utf-8").splitlines() if x)
    Path(result).write_text(json.dumps(mine_language(lang, roots, skip, Path(marker))), encoding="utf-8")
    return 0


def _dump(data: dict[str, Any]) -> str:
    """JSON with one line per shape, so a re-mine diffs by shape."""
    lines = ["{", f' "about": {json.dumps(data["about"], sort_keys=True)},', ' "languages": {']
    langs = list(data["languages"].items())
    for i, (lang, d) in enumerate(langs):
        head = {k: v for k, v in d.items() if k != "shapes"}
        lines.append(f"  {json.dumps(lang)}: {{")
        lines += [f"   {json.dumps(k)}: {json.dumps(v)}," for k, v in sorted(head.items())]
        lines.append('   "shapes": {')
        shapes = list(d["shapes"].items())
        lines += [
            f"    {json.dumps(k)}: {json.dumps(v)}{',' if j < len(shapes) - 1 else ''}"
            for j, (k, v) in enumerate(shapes)
        ]
        lines.append("   }")
        lines.append("  }" + ("," if i < len(langs) - 1 else ""))
    lines += [" }", "}"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ join


def graph_of(key: str) -> str:
    return "imports" if key.startswith("import:") else "calls"


def shape_status(lang: str) -> dict[str, tuple[str, list[str]]]:
    """shape key -> (status, the catalog ids that carry it)."""
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in graph_shapes.load_catalog(lang):
        if case.get("shape"):
            by_key[case["shape"]].append(case)
    out = {}
    for key, cases in by_key.items():
        kinds = {"supported" if c["status"] == "truth-bug" else c["status"] for c in cases}
        if kinds == {"supported"} or kinds == {"supported", "out-of-contract"}:
            status = "supported"
        elif "supported" in kinds:
            status = "partial"
        elif "gap" in kinds:
            status = "gap"
        else:
            status = "out-of-contract"
        out[key] = (status, sorted(c["id"] for c in cases))
    return out


def catalog_langs() -> list[str]:
    root = REPO_ROOT / "tests" / "graph_shapes"
    return sorted(p.parent.name for p in root.glob("*/catalog.toml"))


def load(snapshot: Path = SNAPSHOT) -> dict[str, Any]:
    """Per language and graph: rows (key, count, repos, family, status, ids), most-written first, plus totals."""
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    out: dict[str, Any] = {"about": data["about"], "languages": {}}
    for lang in catalog_langs():
        mined = data["languages"].get(lang)
        if mined is None:
            continue
        status = shape_status(lang)
        lang_out: dict[str, Any] = {"files": mined["files"], "repos": mined["repos"]}
        for graph in GRAPHS:
            rows = []
            for key, (n, repos, family) in mined["shapes"].items():
                if graph_of(key) != graph:
                    continue
                st, ids = status.get(key, ("untested", []))
                rows.append({"key": key, "count": n, "repos": repos, "family": family, "status": st, "ids": ids})
            rows.sort(key=lambda r: (-r["count"], r["key"]))
            uses: Counter[str] = Counter()
            shapes: Counter[str] = Counter()
            for r in rows:
                uses[r["status"]] += r["count"]
                shapes[r["status"]] += 1
            unseen = sorted(k for k in status if graph_of(k) == graph and k not in mined["shapes"])
            lang_out[graph] = {
                "rows": rows,
                "uses": uses,
                "shapes": shapes,
                "total": sum(uses.values()),
                "unseen": unseen,
            }
        out["languages"][lang] = lang_out
    out["cross_language"] = cross_language(out)
    return out


# Same-language include/macro suffixes that collide with another language's extractor suffix.
_SAME_LANG_SUFFIXES: dict[str, frozenset[str]] = {
    "assembly": frozenset({".inc"}),
    "cobol": frozenset({".cpy"}),
    "easytrieve": frozenset({".mac"}),
    "fortran": frozenset({".inc"}),
    "hlasm": frozenset({".mac"}),
    "jcl": frozenset({".prc", ".proc"}),
    "pli": frozenset({".inc", ".plinc"}),
}


def _file_language(path_str: str, catalog_lang: str) -> str | None:
    """Best catalog language for a fixture file path, or None for non-source assets (images, archives, data)."""
    import graph_shape_miner as miner

    p = Path(path_str)
    suffix = p.suffix.lower()
    if suffix in _SAME_LANG_SUFFIXES.get(catalog_lang, frozenset()):
        return catalog_lang
    sufs, _ = miner.EXTRACTORS.get(catalog_lang, ((), None))
    if sufs and miner.named_by(p, sufs):
        return catalog_lang
    matches = [
        lang for lang, (s, _) in miner.EXTRACTORS.items() if lang not in miner.PROFILE_ROUTED and miner.named_by(p, s)
    ]
    if len(matches) == 1:
        return matches[0]
    if suffix == ".h" and "c" in matches:
        return "c"
    if suffix in (".cbl", ".cob") and "cobol" in matches:
        return "cobol"
    return matches[0] if matches else None


def _edge_files(edge: str) -> tuple[str, str] | None:
    if " -> " not in edge:
        return None
    lhs, rhs = edge.split(" -> ", 1)
    src = lhs.split(":", 1)[0]
    rhs_clean = re.sub(r"\s+\[[^\]]+\]$", "", rhs)
    dst = rhs_clean.split(":", 1)[0]
    return src, dst


def cross_language(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Edges across languages (plus CICS program transfers), joined with mined pool counts."""
    by_boundary: dict[str, dict[str, Any]] = {}
    for lang in catalog_langs():
        mined_rows: dict[str, dict[str, Any]] = {}
        if lang in data["languages"]:
            for graph in GRAPHS:
                for r in data["languages"][lang][graph]["rows"]:
                    mined_rows[r["key"]] = r
        statuses = shape_status(lang)
        for case in graph_shapes.load_catalog(lang):
            if case.get("decoy"):
                continue
            shape = case.get("shape", "")
            boundaries: set[str] = set()
            for edge in case.get("expect") or []:
                files = _edge_files(edge)
                if files is None:
                    continue
                src_lang = _file_language(files[0], lang)
                dst_lang = _file_language(files[1], lang)
                if src_lang is None or dst_lang is None:
                    continue
                if src_lang != dst_lang:
                    boundaries.add(f"{src_lang} -> {dst_lang}")
                elif shape.startswith("call:cics-"):
                    boundaries.add(f"{src_lang} -> {dst_lang} (CICS)")
            for boundary in boundaries:
                entry = by_boundary.setdefault(
                    boundary,
                    {"boundary": boundary, "shapes": {}, "cases": {}, "gap_ids": set()},
                )
                norm_st = "supported" if case["status"] == "truth-bug" else case["status"]
                entry["cases"][case["id"]] = norm_st
                if norm_st == "gap":
                    entry["gap_ids"].add(case["id"])
                if shape:
                    st, ids = statuses.get(shape, (norm_st, [case["id"]]))
                    mr = mined_rows.get(shape)
                    entry["shapes"][(lang, shape)] = {
                        "lang": lang,
                        "key": shape,
                        "status": st,
                        "ids": ids,
                        "count": mr["count"] if mr else 0,
                        "repos": mr["repos"] if mr else 0,
                    }

    rows: list[dict[str, Any]] = []
    for entry in by_boundary.values():
        uses: Counter[str] = Counter()
        shape_counts: Counter[str] = Counter()
        for s in entry["shapes"].values():
            uses[s["status"]] += s["count"]
            shape_counts[s["status"]] += 1
        case_counts = Counter(entry["cases"].values())
        rows.append(
            {
                "boundary": entry["boundary"],
                "shapes": shape_counts,
                "shape_total": len(entry["shapes"]),
                "cases": case_counts,
                "case_total": len(entry["cases"]),
                "uses": uses,
                "total": sum(uses.values()),
                "gap_ids": sorted(entry["gap_ids"]),
            }
        )
    rows.sort(key=lambda r: (-r["total"], -r["case_total"], r["boundary"]))
    return rows


def _pct(part: float, whole: float) -> str:
    if not whole:
        return "-"
    p = 100 * part / whole
    return f"{p:.1f}%" if p < 99.95 else "100%"


# ------------------------------------------------------------------------------------------------ svg

_STYLE = """<style>
  .surface { fill: #0f1117; }
  .title { font: 600 15px system-ui, sans-serif; fill: #f0efec; }
  .sub { font: 11px system-ui, sans-serif; fill: #c3c2b7; }
  .head { font: 600 12px system-ui, sans-serif; fill: #f0efec; }
  .small { font: 10px system-ui, sans-serif; fill: #c3c2b7; }
  .axis { font: 9px system-ui, sans-serif; fill: #8f8e86; }
  .seg { font: 600 10px system-ui, sans-serif; fill: #0f1117; }
  .grid { stroke: #22252e; stroke-width: 1; }
  .base { stroke: #3a3d46; stroke-width: 1; }
</style>"""


def _rect(x: float, y: float, w: float, h: float, status: str, title: str = "", rx: float = 0) -> str:
    stroke = f' stroke="{STROKE[status]}" stroke-width="1"' if status in STROKE else ""
    tip = f"<title>{escape(title)}</title>" if title else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0.5):.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{FILL[status]}"{stroke}>{tip}</rect>'
    )


def _legend(x: float, y: float) -> list[str]:
    out = []
    for status in BAR_ORDER:
        out.append(_rect(x, y - 9, 10, 10, status, rx=2))
        out.append(f'<text class="small" x="{x + 14:.1f}" y="{y:.1f}">{STATUS_LABEL[status]}</text>')
        x += 24 + 6.2 * len(STATUS_LABEL[status])
    return out


def _strip(x: float, y: float, w: float, h: float, g: dict[str, Any]) -> list[str]:
    """A 100% bar of the graph's uses by status, segments worst to best, a 2px gap between them."""
    out, total = [], g["total"]
    if not total:
        return [f'<text class="small" x="{x}" y="{y + h - 3}">not written in the mined sources</text>']
    cx = x
    for status in BAR_ORDER:
        n = g["uses"].get(status, 0)
        if not n:
            continue
        sw = w * n / total
        tip = f"{STATUS_LABEL[status]}: {n:,} of {total:,} uses ({_pct(n, total)}), {g['shapes'][status]} shapes"
        out.append(_rect(cx, y, max(sw - 2, 0.5), h, status, tip))
        if sw > 46 and status == "supported":
            out.append(
                f'<text class="seg" x="{cx + sw - 6:.1f}" y="{y + h - 4:.1f}" text-anchor="end" style="fill:#ffffff">{_pct(n, total)}</text>'
            )
        elif sw > 46 and status != "untested":
            out.append(f'<text class="seg" x="{cx + 4:.1f}" y="{y + h - 4:.1f}">{_pct(n, total)}</text>')
        elif sw > 46:
            out.append(f'<text class="small" x="{cx + 4:.1f}" y="{y + h - 4:.1f}">{_pct(n, total)}</text>')
        cx += sw
    return out


def _bars(x: float, y: float, w: float, h: float, rows: list[dict[str, Any]]) -> list[str]:
    """One bar per shape, most-written first, on a log scale; at most TOP_BARS."""
    out: list[str] = []
    shown = rows[:TOP_BARS]
    if not shown:
        return out
    top = math.ceil(math.log10(max(shown[0]["count"], 10)))
    for k in range(top + 1):
        gy = y + h - h * k / top
        out.append(f'<line class="grid" x1="{x}" x2="{x + w}" y1="{gy:.1f}" y2="{gy:.1f}"/>')
        out.append(f'<text class="axis" x="{x - 4}" y="{gy + 3:.1f}" text-anchor="end">{10**k:,}</text>')
    step = w / max(len(shown), 20)
    bw = max(step - 2, 1)
    for i, r in enumerate(shown):
        bh = max(h * math.log10(max(r["count"], 1)) / top, 1.5)
        ids = f"; {', '.join(r['ids'])}" if r["ids"] else ""
        tip = f"{r['key']}: {r['count']:,} uses in {r['repos']} repos ({r['family']}); {STATUS_LABEL[r['status']]}{ids}"
        out.append(_rect(x + i * step, y + h - bh, bw, bh, r["status"], tip, rx=min(2, bw / 2)))
    out.append(f'<line class="base" x1="{x}" x2="{x + w}" y1="{y + h}" y2="{y + h}"/>')
    return out


def _tail(rows: list[dict[str, Any]], total: int) -> str:
    rest = rows[TOP_BARS:]
    if not rest:
        return f"All {len(rows)} shapes drawn."
    n = sum(r["count"] for r in rest)
    by = Counter(r["status"] for r in rest)
    parts = ", ".join(f"{by[s]} {STATUS_LABEL[s].lower()}" for s in STATUSES if by[s])
    return f"Not drawn: {len(rest)} rarer shapes, {_pct(n, total)} of uses ({parts})."


def _language_panel(lang: str, d: dict[str, Any], about: dict[str, Any]) -> tuple[list[str], int]:
    """One language's panel as svg parts and its height, in the panel's own coordinates (0, 0 at its top left)."""
    W, left, right = 980, 64, 24
    pw = W - left - right
    parts: list[str] = []
    y = 28
    parts.append(
        f'<text class="title" x="20" y="{y}">{escape(lang)}: call and import shapes in real code, and what '
        f"the shape catalog covers</text>"
    )
    y += 18
    parts.append(
        f'<text class="sub" x="20" y="{y}">{d["files"]:,} files in {d["repos"]} repositories. '
        f"One bar per shape, most-written first (log scale); colour = the shape's status in "
        f"tests/graph_shapes/{escape(lang)}/catalog.toml.</text>"
    )
    y += 22
    parts += _legend(20, y)
    y += 18
    for graph, bar_h in (("calls", 150), ("imports", 90)):
        g = d[graph]
        u, t = g["uses"], g["total"]
        y += 10
        parts.append(
            f'<text class="head" x="20" y="{y}">{graph.capitalize()}: {len(g["rows"])} shapes, {t:,} uses. '
            f"Supported {_pct(u.get('supported', 0), t)}, partly {_pct(u.get('partial', 0), t)}, known gap "
            f"{_pct(u.get('gap', 0), t)}, untested {_pct(u.get('untested', 0), t)}</text>"
        )
        y += 8
        parts += _strip(left, y, pw, 16, g)
        y += 28
        if g["rows"]:
            parts += _bars(left, y, pw, bar_h, g["rows"])
            y += bar_h + 16
            parts.append(f'<text class="small" x="{left}" y="{y}">{escape(_tail(g["rows"], g["total"]))}</text>')
            y += 10
        y += 14
    y += 4
    parts.append(
        f'<text class="axis" x="20" y="{y}">Supported = the catalog fixture for the shape passes, not a '
        f"measured accuracy. Counts: {escape(str(about.get('sources', '')))}.</text>"
    )
    y += 12
    return parts, y


def language_svg(lang: str, d: dict[str, Any], about: dict[str, Any]) -> str:
    W = 980
    parts, H = _language_panel(lang, d, about)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="{escape(lang)} graph shape coverage">\n{_STYLE}\n'
        f'<rect class="surface" width="{W}" height="{H}"/>\n' + "\n".join(parts) + "\n</svg>\n"
    )


GROUP = 5  # languages per group image


def language_order(data: dict[str, Any]) -> list[str]:
    """Languages by mined uses (calls + imports), most first: the order of the overview and the group images."""
    langs = data["languages"]
    return sorted(langs, key=lambda lang: (-(langs[lang]["calls"]["total"] + langs[lang]["imports"]["total"]), lang))


def group_names(data: dict[str, Any]) -> list[str]:
    return [f"group-{i + 1:02d}.svg" for i in range(-(-len(data["languages"]) // GROUP))]


def group_svg(data: dict[str, Any], index: int) -> str:
    """Five languages' panels stacked in one image (the images are tall, so they come in groups)."""
    order = language_order(data)
    chunk = order[index * GROUP : (index + 1) * GROUP]
    W, head = 980, 44
    parts = [
        (
            f'<text class="title" x="20" y="28">Languages {index * GROUP + 1} to {index * GROUP + len(chunk)} of '
            f"{len(order)} (by mined uses): {escape(', '.join(chunk))}</text>"
        )
    ]
    y = head
    for lang in chunk:
        panel, h = _language_panel(lang, data["languages"][lang], data["about"])
        parts.append(f'<g transform="translate(0,{y})">' + "\n".join(panel) + "</g>")
        y += h + 16
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}" role="img" '
        f'aria-label="graph shape coverage, languages {index * GROUP + 1} to {index * GROUP + len(chunk)}">\n'
        f'{_STYLE}\n<rect class="surface" width="{W}" height="{y}"/>\n' + "\n".join(parts) + "\n</svg>\n"
    )


def _uses_line(g: dict[str, Any]) -> str:
    t = g["total"]
    if not t:
        return "none mined"
    return ", ".join(f"{STATUS_LABEL[s].lower()} {_pct(g['uses'][s], t)}" for s in STATUSES if g["uses"].get(s))


def language_md(lang: str, d: dict[str, Any], about: dict[str, Any], next_up: list[str]) -> str:
    """docs/graph_shapes/<lang>.md: one language's page, a stable thing to link from a language status update."""
    out = [
        f"# {lang}: call and import graph coverage",
        "",
        "<!-- Generated by `python tests/tools/graph_shape_coverage.py render` (generated_docs.py). Do not edit. -->",
        "",
        (
            f"{d['files']:,} files in {d['repos']} repositories mined. Catalog: "
            f"[`tests/graph_shapes/{lang}/catalog.toml`](../../tests/graph_shapes/{lang}/catalog.toml). "
            "All languages: [coverage](coverage.md), [what to fix next](priority.md)."
        ),
        "",
        "| graph | shapes | uses | share of uses by status |",
        "|---|---:|---:|---|",
    ]
    out += [f"| {g} | {len(d[g]['rows'])} | {d[g]['total']:,} | {_uses_line(d[g])} |" for g in GRAPHS]
    out += ["", f"![{lang}]({lang}.svg)", ""]
    if next_up:
        out += ["## Next in the priority order", "", *[f"- {line}" for line in next_up], ""]
    gaps = [r for graph in GRAPHS for r in d[graph]["rows"] if r["status"] in ("gap", "partial")]
    if gaps:
        out += [
            "## Known gaps by uses",
            "",
            "| shape | uses | repos | status | cases |",
            "|---|---:|---:|---|---|",
            *[
                f"| `{r['key']}` | {r['count']:,} | {r['repos']} | {STATUS_LABEL[r['status']]} | {', '.join(r['ids'])} |"
                for r in sorted(gaps, key=lambda r: -r["count"])[:20]
            ],
            "",
        ]
    todo = [r for graph in GRAPHS for r in d[graph]["rows"] if r["status"] == "untested"]
    todo.sort(key=lambda r: (-r["repos"], -r["count"], r["key"]))
    if todo:
        out += [
            "## Most-written untested shapes (most repositories first)",
            "",
            "| shape | uses | repos | family |",
            "|---|---:|---:|---|",
            *[f"| `{r['key']}` | {r['count']:,} | {r['repos']} | {r['family']} |" for r in todo[:20]],
            "",
        ]
    unseen = d["calls"]["unseen"] + d["imports"]["unseen"]
    if unseen:
        out += [f"Catalog shapes not seen in the mined sources: {len(unseen)}.", ""]
    out.append(f"Counts: {about.get('sources', '')}.")
    return "\n".join(out) + "\n"


def overview_svg(data: dict[str, Any]) -> str:
    langs = data["languages"]
    order = language_order(data)
    W, row, top = 980, 20, 92
    name_w, gap = 110, 24
    col_w = (W - 20 - name_w - gap - 20) / 2
    parts = [
        (
            '<text class="title" x="20" y="28">Graph shapes: the share of real calls and imports a catalog case covers'
            "</text>"
        ),
        (
            '<text class="sub" x="20" y="46">Each bar is 100% of a language\'s mined uses, split by the status of the '
            "shape they are written in. Languages by uses, most first.</text>"
        ),
        *_legend(20, 66),
        f'<text class="head" x="{20 + name_w}" y="{top - 6}">Calls</text>',
        f'<text class="head" x="{20 + name_w + col_w + gap}" y="{top - 6}">Imports</text>',
    ]
    y = top
    for lang in order:
        d = langs[lang]
        parts.append(f'<text class="small" x="20" y="{y + 12}">{escape(lang)}</text>')
        parts += _strip(20 + name_w, y, col_w, 14, d["calls"])
        parts += _strip(20 + name_w + col_w + gap, y, col_w, 14, d["imports"])
        y += row
    H = y + 22
    parts.append(
        f'<text class="axis" x="20" y="{y + 12}">Supported = the catalog fixture passes, not a measured '
        f"accuracy. Counts: {escape(str(data['about'].get('sources', '')))}.</text>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="graph shape coverage by language">\n{_STYLE}\n'
        f'<rect class="surface" width="{W}" height="{H}"/>\n' + "\n".join(parts) + "\n</svg>\n"
    )


def cross_language_svg(rows: list[dict[str, Any]], about: dict[str, Any]) -> str:
    W, row, top = 980, 22, 92
    name_w, meta_w, gap = 185, 165, 16
    bar_w = W - 20 - name_w - gap - meta_w - 20
    parts = [
        '<text class="title" x="20" y="28">Cross-language and CICS edges: catalog coverage by boundary</text>',
        (
            '<text class="sub" x="20" y="46">Edges whose caller and target are in different languages, plus CICS '
            "program transfers. Bar = share of mined uses (or catalog cases when unmined).</text>"
        ),
        *_legend(20, 66),
        f'<text class="head" x="20" y="{top - 6}">Boundary</text>',
        f'<text class="head" x="{20 + name_w}" y="{top - 6}">Status</text>',
        f'<text class="head" x="{20 + name_w + bar_w + gap}" y="{top - 6}">Volume</text>',
    ]
    y = top
    if not rows:
        parts.append(f'<text class="small" x="20" y="{y + 12}">no cross-language cases in the catalogs</text>')
        y += row
    for r in rows:
        parts.append(f'<text class="small" x="20" y="{y + 12}">{escape(r["boundary"])}</text>')
        if r["total"]:
            strip_g = {"uses": r["uses"], "shapes": r["shapes"], "total": r["total"]}
            meta = f"{r['total']:,} uses · {r['case_total']} cases"
        else:
            strip_g = {"uses": r["cases"], "shapes": r["shapes"], "total": r["case_total"]}
            meta = f"{r['case_total']} cases (unmined)"
        parts += _strip(20 + name_w, y, bar_w, 14, strip_g)
        parts.append(f'<text class="small" x="{20 + name_w + bar_w + gap}" y="{y + 12}">{escape(meta)}</text>')
        y += row
    H = y + 22
    parts.append(
        f'<text class="axis" x="20" y="{y + 12}">Supported = the catalog fixture passes, not a measured '
        f"accuracy. Counts: {escape(str(about.get('sources', '')))}.</text>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="cross-language graph shape coverage">\n{_STYLE}\n'
        f'<rect class="surface" width="{W}" height="{H}"/>\n' + "\n".join(parts) + "\n</svg>\n"
    )


def cross_language_table(rows: list[dict[str, Any]]) -> str:
    out = [
        "| boundary | shapes | cases | uses | supported | partly | known gap | out of contract |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        counts = r["uses"] if r["total"] else r["cases"]
        whole = r["total"] if r["total"] else r["case_total"]
        uses_cell = f"{r['total']:,}" if r["total"] else "-"
        cells = [
            f"`{r['boundary']}`",
            str(r["shape_total"]),
            str(r["case_total"]),
            uses_cell,
            *(_pct(counts.get(s, 0), whole) for s in ("supported", "partial", "gap", "out-of-contract")),
        ]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ markdown


def table(data: dict[str, Any]) -> str:
    out = [
        (
            "| language | files | repos | call shapes | calls supported | partly | known gap | untested | import shapes | "
            "imports supported | partly | known gap | untested |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lang, d in data["languages"].items():
        cells = [f"[{lang}]({lang}.md)", f"{d['files']:,}", str(d["repos"])]
        for graph in GRAPHS:
            g = d[graph]
            cells += [str(len(g["rows"]))]
            cells += [_pct(g["uses"].get(s, 0), g["total"]) for s in ("supported", "partial", "gap", "untested")]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def markdown(data: dict[str, Any]) -> str:
    about = data["about"]
    out = [
        "# The state of calls and imports",
        "",
        "<!-- Generated by `python tests/tools/graph_shape_coverage.py render` (generated_docs.py). Do not edit. -->",
        "",
        "Every import and call **shape** the shape miner finds in real code, how often it is written, and whether the",
        "[shape catalog](../../tests/graph_shapes/README.md) has a case for it. A shape is structure only, never a name",
        "(`call:selector+in-lambda`). Colour is the shape's status: **supported** (its catalog cases pass), **partly**",
        "(some pass, some are known gaps), **known gap** (a case records the engine drawing the wrong edges, with its",
        "issue), **out of contract** (deliberately not drawn) and **untested** (no case yet).",
        "",
        "The goal is green: a known gap closes when its engine fix lands, and an untested shape turns green or orange",
        'when someone writes its case (`.claude/skills/graph-shape-gaps/SKILL.md`). "Supported" means the fixture',
        "passes, not that every real occurrence resolves: the accuracy tools measure that",
        "([graph accuracy](../graph_accuracy.md)).",
        "",
        (
            f"Counts: {about.get('sources', '')}; {about.get('repositories', '?')} repositories, parser pack "
            f"{about.get('parser_pack', '?')}, files over {about.get('max_file_bytes', 0) // 1_000_000} MB skipped. The"
        ),
        "snapshot is `docs/graph_shapes/pool_counts.json`, refreshed by hand with `graph_shape_coverage.py mine`; the",
        "statuses are read from the catalogs at render time.",
        "",
        "![coverage by language](coverage.svg)",
        "",
        table(data),
    ]
    cross = data.get("cross_language") or []
    if cross:
        out += [
            "## Cross-language edges",
            "",
            "Edges whose caller and target are in different languages, plus CICS program transfers",
            "(`EXEC CICS LINK` / `XCTL` / `LOAD` / `START`). Percentages are by mined uses where available, else",
            "by catalog cases.",
            "",
            "![cross-language edges](cross_language.svg)",
            "",
            cross_language_table(cross),
        ]
        gap_lines = [f"`{r['boundary']}`: {', '.join(r['gap_ids'])}" for r in cross if r["gap_ids"]]
        if gap_lines:
            out += ["Known cross-language gaps: " + "; ".join(gap_lines) + ".", ""]
    order = language_order(data)
    out += ["## By language", "", "Each language has its own page (distribution, known gaps, next catalog cases)."]
    out += ["The images below show five languages each, most mined uses first.", ""]
    for i, name in enumerate(group_names(data)):
        chunk = order[i * GROUP : (i + 1) * GROUP]
        out += [f"### {', '.join(chunk)}", "", f"![languages {i * GROUP + 1} to {i * GROUP + len(chunk)}]({name})", ""]
        out += ["Pages: " + ", ".join(f"[{lang}]({lang}.md)" for lang in chunk), ""]
    return "\n".join(out)


_BUILT: dict[str, dict[str, str]] = {}


def _fingerprint(snapshot: Path) -> str:
    import hashlib

    h = hashlib.sha256(snapshot.read_bytes())
    for lang in catalog_langs():
        h.update(graph_shapes.catalog_path(lang).read_bytes())
    for extra in ("tests/graph_shapes/priority.toml", "gitgalaxy/standards/archetype_brains/file_archetype_brain.json"):
        h.update((REPO_ROOT / extra).read_bytes())
    return h.hexdigest()


def build(snapshot: Path = SNAPSHOT) -> dict[str, str]:
    """File name (under docs/graph_shapes/) -> text, for generated_docs.py and `render`. generated_docs.py asks once
    per page (about 40), twice each: the pages are built once per distinct input (the snapshot and the catalogs)."""
    key = _fingerprint(snapshot)
    if key not in _BUILT:
        data = load(snapshot)
        files = {
            "coverage.md": markdown(data),
            "coverage.svg": overview_svg(data),
            "cross_language.svg": cross_language_svg(data["cross_language"], data["about"]),
        }
        files |= {f"{lang}.svg": language_svg(lang, d, data["about"]) for lang, d in data["languages"].items()}
        files |= {name: group_svg(data, i) for i, name in enumerate(group_names(data))}
        import graph_shape_priority  # the ranking reads this module's load(); imported late for that cycle

        ranking = graph_shape_priority.ranked(snapshot)
        files["priority.md"] = graph_shape_priority.page(snapshot)
        for lang, d in data["languages"].items():
            lines = [
                f"{s['graph']}: {graph_shape_priority.what(s)} ({graph_shape_priority.pct(s['share'])} of its {s['graph']}, score {graph_shape_priority.pp(s['score'])})"
                for s in ranking["slices"]
                if s["lang"] == lang
            ][:5]
            files[f"{lang}.md"] = language_md(lang, d, data["about"], lines)
        _BUILT[key] = files
    return dict(_BUILT[key])


def page_names(snapshot: Path = SNAPSHOT) -> list[str]:
    langs = set(json.loads(snapshot.read_text(encoding="utf-8"))["languages"]) & set(catalog_langs())
    return [
        "coverage.md",
        "coverage.svg",
        "cross_language.svg",
        "priority.md",
        *(f"group-{i + 1:02d}.svg" for i in range(-(-len(langs) // GROUP))),
        *(f"{lang}.svg" for lang in sorted(langs)),
        *(f"{lang}.md" for lang in sorted(langs)),
    ]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["mine-one"]:  # internal: one language in its own process (see _mine_isolated)
        return _mine_one_main(*argv[1:6])
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mine", help="count shapes in local source trees into the snapshot (slow)")
    m.add_argument("pool", type=Path, nargs="?", help="a directory of repositories (the corpus pool)")
    m.add_argument("--crucible", type=Path, help="a language-crucible checkout (its data/<lang>/<repo>)")
    m.add_argument("--lang", action="append", default=[], help="only this language (repeatable); others are kept")
    m.add_argument("--jobs", type=int, default=4)
    m.add_argument("--note", default="", help="what was mined, for the pages (default: the paths given)")
    m.add_argument("--out", type=Path, default=SNAPSHOT)
    r = sub.add_parser("render", help="write the pages into docs/graph_shapes (git-ignored)")
    r.add_argument("--out", type=Path, default=OUT_DIR)
    sub.add_parser("table", help="the per-language summary, as markdown")
    a = ap.parse_args(argv)
    if a.cmd == "mine":
        if a.pool is None and a.crucible is None:
            ap.error("give a pool directory, --crucible, or both")
        note = a.note or " + ".join(str(p) for p in (a.pool, a.crucible) if p)
        mine(a.pool, a.crucible, a.lang, a.jobs, a.out, note)
    elif a.cmd == "render":
        a.out.mkdir(parents=True, exist_ok=True)
        files = build()
        for name, text in files.items():
            (a.out / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(files)} files to {a.out}")
    else:
        sys.stdout.write(table(load()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
