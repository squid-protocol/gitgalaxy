#!/usr/bin/env python3
"""Which call/import-graph work to do next: every open gap and untested shape, ranked by what it unlocks.

The scoreboard (graph_shape_coverage.py) says what the catalog covers. This ranks what is left, so churn can work
the graph-shape gaps for a long while without anyone choosing the order:

    score of a slice = language weight x graph weight x share of that language's real uses the slice unlocks

- **language weight**: the language's share of the corpus the archetype brains were trained on (so C and TypeScript
  outrank Erlang), floored for the COBOL / JCL family by owner policy.
- **share unlocked**: of the language's uses of calls (or imports) mined from the pool, the part written in the shapes
  of the slice. A language whose graph is missing at the root unlocks most of its own uses with one issue, so a small
  language still ranks high when its gap is total. One repository counts for at most `per_repo_cap` uses of a shape.
- **slice**: one engine-fix issue's `gap` cases in one language and graph (a *fix* slice, full value), or the most
  written untested shapes of a language and graph (a *probe* slice: write catalog cases, discounted by the rate at
  which tested shapes turned out to be gaps).

The knobs are in tests/graph_shapes/priority.toml. Scores are in percentage points of all corpus-weighted uses.

    python tests/tools/graph_shape_priority.py rank --top 40       # the ranked slices and per-language totals
    python tests/tools/graph_shape_priority.py issue-body --top 40 # the anchor issue's checklist
    python tests/tools/graph_shape_priority.py issue-body --keep old_body.md   # regenerate, keep ticks on unchanged work

`graph_shape_coverage.build()` renders the same ranking into the generated page docs/graph_shapes/priority.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import graph_shape_coverage as gsc  # noqa: E402
import graph_shapes  # noqa: E402

CONFIG = REPO_ROOT / "tests" / "graph_shapes" / "priority.toml"
BRAIN = REPO_ROOT / "gitgalaxy" / "standards" / "archetype_brains" / "file_archetype_brain.json"
# a ticked line: its visible work text, and its marker (`<slice id>@<work digest>`; bodies written before the digest
# carry the slice id alone)
TICK = re.compile(r"^- \[x\] .*?\): (.*?) <!--gp:([^ @]+)(?:@([0-9a-f]+))?-->", re.I | re.M)


def config(path: Path = CONFIG) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def language_weights(langs: list[str], cfg: dict[str, Any], brain: Path = BRAIN) -> dict[str, float]:
    """Language -> share of the weighted total (sums to 1 over `langs`): corpus volume, floored by policy."""
    mix = json.loads(brain.read_text(encoding="utf-8"))["provenance"]["language_mix"]
    total = sum(mix.values())
    lw = cfg["language_weight"]
    raw = {}
    for lang in langs:
        share = mix.get(lang, 0) / total if lang in mix else lw["unlisted"]
        raw[lang] = max(share, lw.get("floor", {}).get(lang, 0.0))
    norm = sum(raw.values())
    return {lang: v / norm for lang, v in raw.items()}


def _gap_issues(lang: str) -> dict[str, list[int]]:
    """shape key -> the engine-fix issues of its `gap` cases."""
    out: dict[str, set[int]] = defaultdict(set)
    for case in graph_shapes.load_catalog(lang):
        if case.get("shape") and case["status"] == "gap" and case.get("issue"):
            out[case["shape"]].add(int(case["issue"]))
    return {k: sorted(v) for k, v in out.items()}


def _case_ids(row_ids: list[str], lang: str, issue: int) -> list[str]:
    gaps = {c["id"] for c in graph_shapes.load_catalog(lang) if c["status"] == "gap" and c.get("issue") == issue}
    return [i for i in row_ids if i in gaps]


def slices(data: dict[str, Any], cfg: dict[str, Any], weights: dict[str, float]) -> list[dict[str, Any]]:
    """Every fix and probe slice with its score, best first."""
    cap = cfg["uses"]["per_repo_cap"]
    partial = cfg["uses"]["partial_factor"]
    heads = cfg["probe"]["heads"]
    # one pass: effective uses per row, totals per (language, graph), and the pooled gap rate of tested shapes
    eff: dict[tuple[str, str], list[tuple[dict[str, Any], float]]] = {}
    pooled: dict[str, list[float]] = {g: [0.0, 0.0] for g in gsc.GRAPHS}  # [gap uses, tested uses]
    own: dict[tuple[str, str], list[float]] = {}
    for lang, d in data["languages"].items():
        for graph in gsc.GRAPHS:
            rows = [(r, float(min(r["count"], cap * max(r["repos"], 1)))) for r in d[graph]["rows"]]
            eff[(lang, graph)] = rows
            g = t = 0.0
            for r, e in rows:
                if r["status"] in ("supported", "partial", "gap"):
                    t += e
                    g += e if r["status"] == "gap" else (partial * e if r["status"] == "partial" else 0.0)
            own[(lang, graph)] = [g, t]
            pooled[graph][0] += g
            pooled[graph][1] += t
    out: list[dict[str, Any]] = []
    for (lang, graph), rows in eff.items():
        total = sum(e for _, e in rows)
        if not total or lang not in weights:
            continue
        gw = cfg["graphs"][graph]
        issues = _gap_issues(lang)
        fix: dict[int, dict[str, Any]] = {}
        untested = []
        for r, e in rows:
            if r["status"] in ("gap", "partial"):
                factor = 1.0 if r["status"] == "gap" else partial
                owners = issues.get(r["key"]) or [0]
                for issue in owners:
                    s = fix.setdefault(issue, {"shapes": [], "uses": 0.0, "ids": []})
                    s["shapes"].append((r["key"], r["count"], r["repos"]))
                    s["uses"] += e * factor / len(owners)
                    s["ids"] += _case_ids(r["ids"], lang, issue) if issue else r["ids"]
            elif r["status"] == "untested":
                untested.append((r, e))
        for issue, s in fix.items():
            share = s["uses"] / total
            out.append(
                {
                    "id": f"{issue}/{lang}/{graph}",
                    "kind": "fix",
                    "issue": issue,
                    "lang": lang,
                    "graph": graph,
                    "shapes": s["shapes"],
                    "ids": sorted(set(s["ids"])),
                    "share": share,
                    "score": 100 * weights[lang] * gw * share,
                }
            )
        head = sorted(untested, key=lambda x: (-x[1], x[0]["key"]))[:heads]
        if head:
            g, t = own[(lang, graph)]
            pg, pt = pooled[graph]
            k = cfg["probe"]["smoothing"]
            prior = (g + k * (pg / pt if pt else 0.0)) / (t + k)
            share = sum(e for _, e in head) / total
            out.append(
                {
                    "id": f"probe/{lang}/{graph}",
                    "kind": "probe",
                    "issue": 0,
                    "lang": lang,
                    "graph": graph,
                    "shapes": [(r["key"], r["count"], r["repos"]) for r, _ in head],
                    "ids": [],
                    "share": share,
                    "prior": prior,
                    "score": 100 * weights[lang] * gw * share * prior,
                }
            )
    out.sort(key=lambda s: (-s["score"], s["id"]))
    return out


def ranked(snapshot: Path = gsc.SNAPSHOT, cfg_path: Path = CONFIG, brain: Path = BRAIN) -> dict[str, Any]:
    data = gsc.load(snapshot)
    cfg = config(cfg_path)
    weights = language_weights(sorted(data["languages"]), cfg, brain)
    return {"data": data, "cfg": cfg, "weights": weights, "slices": slices(data, cfg, weights)}


# ------------------------------------------------------------------------------------------------ output


def pct(share: float) -> str:
    """A slice's share of its own language's uses (comparable across languages, unlike a raw count)."""
    return f"{100 * share:.1f}%" if share >= 0.001 else "<0.1%"


def pp(x: float) -> str:
    return f"{x:.3f}" if x < 1 else f"{x:.2f}"


def _shape_list(s: dict[str, Any], n: int = 3) -> str:
    keys = [f"`{k}`" for k, _, _ in s["shapes"][:n]]
    more = len(s["shapes"]) - n
    return ", ".join(keys) + (f" and {more} more" if more > 0 else "")


def what(s: dict[str, Any]) -> str:
    if s["kind"] == "probe":
        return f"probe: write catalog cases for the {len(s['shapes'])} most-written untested shapes ({_shape_list(s)})"
    ids = s["ids"]
    shown = ", ".join(ids[:4]) + (f" and {len(ids) - 4} more" if len(ids) > 4 else "")
    return f"#{s['issue']}: {shown or 'its gap cases'} ({_shape_list(s)})"


def work_digest(s: dict[str, Any]) -> str:
    """The work a slice asks for: its gap cases, or else its shapes. Counts and scores do not change it."""
    work = sorted(s["ids"]) or sorted(k for k, _, _ in s["shapes"])
    return hashlib.sha256("\n".join(work).encode()).hexdigest()[:8]


def _is_done(s: dict[str, Any], ticks: list[tuple[str, str, str]]) -> bool:
    """A slice id is only (issue or probe, language, graph) and is used again by later work, so the tick carries only
    when the work matches too: the digest, or for a marker without one, the line's visible work text."""
    return any(
        sid == s["id"] and (digest == work_digest(s) if digest else text == what(s)) for text, sid, digest in ticks
    )


def language_table(r: dict[str, Any]) -> str:
    by_lang: dict[str, dict[str, float]] = defaultdict(lambda: {"fix": 0.0, "probe": 0.0})
    for s in r["slices"]:
        by_lang[s["lang"]][s["kind"]] += s["score"]
    rows = sorted(by_lang.items(), key=lambda kv: -(kv[1]["fix"] + kv[1]["probe"]))
    out = [
        "| language | corpus weight | known-gap score | probe score |",
        "|---|---:|---:|---:|",
    ]
    for lang, v in rows[:25]:
        out.append(f"| {lang} | {100 * r['weights'][lang]:.2f}% | {pp(v['fix'])} | {pp(v['probe'])} |")
    return "\n".join(out)


def rank_markdown(r: dict[str, Any], top: int = 40) -> str:
    sl = r["slices"]
    total = sum(s["score"] for s in sl) or 1.0
    run = 0.0
    out = [
        "| # | score | % of language uses | cumulative | language | graph | work |",
        "|---:|---:|---:|---:|---|---|---|",
    ]
    for i, s in enumerate(sl[:top], 1):
        run += s["score"]
        out.append(
            f"| {i} | {pp(s['score'])} | {pct(s['share'])} | {100 * run / total:.0f}% | {s['lang']} | {s['graph']} | "
            f"{what(s)} |"
        )
    return "\n".join(out)


def page(snapshot: Path = gsc.SNAPSHOT) -> str:
    """docs/graph_shapes/priority.md, a pure function of the committed snapshot, catalogs, config and brain."""
    r = ranked(snapshot)
    sl = r["slices"]
    fix = sum(s["score"] for s in sl if s["kind"] == "fix")
    probe = sum(s["score"] for s in sl if s["kind"] == "probe")
    about = r["data"]["about"]
    return "\n".join(
        [
            "# What to fix next in the call and import graph",
            "",
            "<!-- Generated by `python tests/tools/graph_shape_coverage.py render` (generated_docs.py). Do not edit. -->",
            "",
            (
                "Every open gap and untested shape, ranked by language popularity first and then by how much of that language's "
                "real code the work unlocks. `tests/tools/graph_shape_priority.py` computes it; the knobs are "
                "`tests/graph_shapes/priority.toml`. Churn works the anchor issue's checklist in this order."
            ),
            "",
            (
                "- **score** = language weight x graph weight x the share of that language's uses of calls (or imports) "
                "the slice unlocks (the **% of language uses** column, a percentage of that language's own uses, so comparable across languages), in percentage points of all corpus-weighted uses."
            ),
            (
                "- **language weight** = the language's share of the corpus the archetype brains trained on, so C outranks "
                "Erlang, unless an Erlang gap covers nearly all of Erlang's calls and the language is not tiny."
            ),
            (
                "- **fix** slices are one engine-fix issue's known gap cases in one language. **probe** slices write catalog "
                "cases for a language's most-written untested shapes, scored at the rate tested shapes turned out to be "
                "gaps (an untested shape may already work)."
            ),
            (
                f"- Counts: {about.get('sources', '')}; one repository counts for at most "
                f"{r['cfg']['uses']['per_repo_cap']} uses of a shape."
            ),
            "",
            (
                f"Total on the table: {pp(fix)} points of known gaps and {pp(probe)} points of expected gaps behind "
                "untested shapes."
            ),
            "",
            "## The next 60 slices",
            "",
            rank_markdown(r, 60),
            "",
            "## By language",
            "",
            language_table(r),
            "",
        ]
    )


def issue_body(r: dict[str, Any], top: int = 40, keep: str = "") -> str:
    ticks = TICK.findall(keep)
    sl = r["slices"][:top]
    lines = []
    for s in sl:
        mark = "x" if _is_done(s, ticks) else " "
        lines.append(
            f"- [{mark}] **{s['lang']} {s['graph']}** ({pct(s['share'])} of its {s['graph']}, score {pp(s['score'])}): "
            f"{what(s)} <!--gp:{s['id']}@{work_digest(s)}-->"
        )
    return "\n".join(
        [
            "## Purpose",
            (
                "Work the call- and import-graph gaps in the order that unlocks the most real code, so churn can run through "
                "them for a long while without anyone choosing. The order is computed, not curated: "
                "`python tests/tools/graph_shape_priority.py rank` (page: `generated/docs/graph_shapes/priority.md`)."
            ),
            "",
            (
                "**score** = language weight (share of the archetype-training corpus, so C before Erlang; COBOL/JCL floored "
                "by owner policy) x graph weight (calls 0.5, imports 0.5) x the share of that language's real uses the slice "
                "unlocks. A small language ranks high only when one issue unlocks most of its own code."
            ),
            "",
            "## How a worker takes a line",
            "- Take the **first unticked line**. One line = one slice = one PR.",
            (
                "- A line naming an issue (`#N: CALL-XX-NNN, ...`) is the `gap` cases of that engine-fix issue in that "
                "language. Follow the `graph-shape-gaps` skill: fix the mechanism, flip those cases to `supported`."
            ),
            (
                "- A `probe` line writes catalog cases for the named untested shapes (graph-shape-gaps skill, step 2 and the "
                "catalog README). A case that fails becomes a `gap` under the mechanism's issue and shows up as a fix slice."
            ),
            "- Tick the line when its cases are `supported` or ruled `out-of-contract` with a `why`.",
            "",
            "## Regenerating (after a merge, a pool re-mine or a retrain)",
            "```bash",
            "gh issue view <this> --json body -q .body > old.md",
            "python tests/tools/graph_shape_priority.py issue-body --top 40 --keep old.md > new.md",
            "gh issue edit <this> --body-file new.md",
            "```",
            (
                "A tick stays while its line asks for the same cases or shapes; new work under an old line starts "
                "unticked. Slices whose cases all flipped drop out; new gaps slot in by score."
            ),
            "",
            "## Order of work",
            *lines,
            "",
            "## Notes",
            (
                "- Counts come from the pool mine (`docs/graph_shapes/pool_counts.json`); refresh it only when extractors or "
                "the pool change."
            ),
            "- Knobs: `tests/graph_shapes/priority.toml` (per-repository cap, graph weights, probe discount, floors).",
            "- Putting this issue in a churn focus is the owner's call (`churn focus add`).",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_rank = sub.add_parser("rank", help="the ranked slices and the per-language totals")
    a_rank.add_argument("--top", type=int, default=40)
    a_body = sub.add_parser("issue-body", help="the anchor issue body, with the ranked checklist")
    a_body.add_argument("--top", type=int, default=40)
    a_body.add_argument("--keep", type=Path, help="the issue's current body: ticks on unchanged work are kept")
    a = ap.parse_args(argv)
    r = ranked()
    if a.cmd == "rank":
        sys.stdout.write(rank_markdown(r, a.top) + "\n\n" + language_table(r) + "\n")
    else:
        keep = a.keep.read_text(encoding="utf-8") if a.keep else ""
        sys.stdout.write(issue_body(r, a.top, keep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
