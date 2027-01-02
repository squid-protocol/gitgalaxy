"""The keyword-depth ledger (#12170): which family x language cells have been measured, how far, and with what evidence.

    python tests/tools/keyword_depth.py ledger init      # create a ledger file for each family that lacks one
    python tests/tools/keyword_depth.py ledger status    # counts per level; the next cells to work on
    python tests/tools/keyword_depth.py ledger render    # write the pages under docs/keyword_depth/ (git-ignored)
    python tests/tools/keyword_depth.py ledger predictions  # predicted ratings of unscored cells, and how they are doing
    python tests/tools/keyword_depth.py ledger audit     # what CI runs: problems in the ledger

What is stored and what is derived
----------------------------------
`tests/extraction/keyword_depth/ledger/<family>.json` holds only what a person decides: the child issue, the date the
group taxonomy was fixed, the rounds with their first-look scores, and per-cell attestations (inventory, review, lock).
Everything else is derived on each run, so it cannot go stale: the cells (the registry: a language that has a rule for
the family), the forms and their status (`cases.json`), and each cell's level.

The levels (never "proven"; report the count at each):

    V0  the language has a rule for the family
    V1  the family's group taxonomy is fixed (attested on the family)
    V2  vocabulary inventoried from an authority (attested on the cell, with the authorities)
    V3  a blind first set is committed, with plants and lookalikes
    V4  a hidden set is committed and a hidden round with its first-look score is recorded
    V5  added and dropped lines on real code read, independent review (attested on the cell)
    V6  locked: V5, and every remaining miss has a written reason (attested on the cell)

A cell's *reached* level is the highest rung with evidence; its *unbroken* level is the highest rung with every lower
rung evidenced. They differ when a rung was skipped, which the pages mark with `~` (round 1 and 2 cells have V3 and V4
but no V1 or V2). `predictions.json` holds predicted ratings for cells nobody has scored: an estimate made to rank work (SOP-007),
and they never change a level. The pages are never committed: every one carries totals, so any two PRs that changed a
cell conflicted (#12802). `generated_docs.py` renders them in CI and publishes them to the `generated` branch. Plan: `docs/keyword_depth/plan.md`; method: `docs/agents/keyword-depth-method.md`.
"""

from __future__ import annotations

import collections
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tests" / "extraction" / "keyword_depth" / "cases.json"
BATCH = ROOT / "tests" / "extraction" / "keyword_depth" / "batch"  # whole blind batches, one file per family
LEDGER = ROOT / "tests" / "extraction" / "keyword_depth" / "ledger"
DOCS = ROOT / "docs" / "keyword_depth"
WAVES = LEDGER / "waves.json"
PREDICTIONS = LEDGER / "predictions.json"
LEVELS = range(7)
ATTESTS = {"inventory", "review", "locked"}
ROUND_FIELDS = ("id", "date", "kind", "writer", "found", "total")
RENDERED = "<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->\n"

# Families outside the keyword sites' rank order: the summary page gives them no rank.
UNRANKED_FAMILIES = {"test_skip"}

# The child issue of each family (milestone "Vocabulary Depth"), as filed. A table, not arithmetic on the rank: the
# rank moves as languages gain rules, the issue numbers do not.
CHILD_ISSUES = {
    "branch": 12183,
    "io": 12184,
    "panics_and_aborts": 12185,
    "safety": 12186,
    "calls_out": 12187,
    "cleanup": 12188,
    "high_risk_execution": 12189,
    "safety_bypasses": 12190,
    "state_mutation": 12191,
    "reflection_metaprogramming": 12192,
    "debug_prints": 12193,
    "telemetry": 12194,
    "scientific": 12195,
    "events": 12196,
    "thread_sleeps": 12197,
    "test": 12198,
    "concurrency": 12199,
    "bitwise_ops": 12200,
    "listeners": 12201,
    "sync_locks": 12202,
    "explicit_casts": 12203,
    "ipc_rpc_bridges": 12204,
    "time_date_logic": 12205,
    "ui_framework": 12206,
    "comprehensions": 12207,
    "memory_alloc": 12208,
    "serialization_parsing": 12209,
    "regex_execution": 12210,
    "short_circuit": 12211,
    "pointers": 12212,
    "ssr_boundaries": 12213,
    "auth_middleware": 12214,
    "inline_asm": 12215,
    "system_config_mutation": 12216,
    "hardcoded_secrets": 12217,
    "exfiltration_camouflage": 12218,
    "lazy_evaluation": 12219,
    "llm_api": 12220,
    "vectorized_math": 12221,
    "rce_funnel": 12222,
    "lit_code_blocks": 12223,
    "lit_diagrams": 12224,
    "lit_links": 12225,
    "memory_scraping": 12226,
    "test_skip": 12231,
}

# The hidden-set first looks of rounds 1 and 2 (2026-12-26), as recorded on #12170.
SEED_ROUNDS = {
    "cleanup": (124, 143, 54, "#12175"),
    "sync_locks": (122, 134, 48, "#12175"),
    "high_risk_execution": (97, 115, 54, "#12178"),
    "reflection_metaprogramming": (98, 110, 43, "#12178"),
    "listeners": (95, 99, 40, "#12178"),
    "concurrency": (104, 116, 66, "#12178"),
    "test_skip": (63, 65, 27, "#12178"),
}  # fmt: skip


def load_cases() -> list[dict[str, Any]]:
    """Every committed blind case: cases.json, then the batches (marked `batch`, so the pages count them without listing each form)."""
    return json.loads(CASES.read_text(encoding="utf-8")) + load_batch()


def load_batch() -> list[dict[str, Any]]:
    return [
        {**case, "batch": True}
        for path in sorted(BATCH.glob("*.json"))
        for case in json.loads(path.read_text(encoding="utf-8"))
    ]


def load_waves() -> dict[str, list[str]]:
    return json.loads(WAVES.read_text(encoding="utf-8"))


def load_predictions() -> dict[str, Any]:
    return json.loads(PREDICTIONS.read_text(encoding="utf-8"))


def band(chance: float, predictions: dict[str, Any]) -> str:
    """The rating for a predicted chance that the cell is bad."""
    if chance >= predictions["bands"]["likely_bad_min"]:
        return "likely bad"
    return "likely good" if chance <= predictions["bands"]["likely_good_max"] else "unsure"


def shown_ratings(predictions: dict[str, Any]) -> dict[str, dict[str, tuple[str, float]]]:
    """{language: {family: (rating, chance)}} for the charts (SOP-007): no "unsure" cell, and none that has been scored since."""
    shown: dict[str, dict[str, tuple[str, float]]] = {}
    for family, langs in predictions["cells"].items():
        for lang, chance in langs.items():
            rating = band(chance, predictions)
            if rating != "unsure" and f"{family}/{lang}" not in predictions["outcomes"]:
                shown.setdefault(lang, {})[family] = (rating, chance)
    return shown


def prediction_tally(predictions: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Per rating: the cells rated, how many have an outcome, and how many of those were bad (under half found)."""
    counts = {name: {"cells": 0, "scored": 0, "bad": 0} for name in ("likely bad", "unsure", "likely good")}
    for family, langs in predictions["cells"].items():
        for lang, chance in langs.items():
            row = counts[band(chance, predictions)]
            row["cells"] += 1
            outcome = predictions["outcomes"].get(f"{family}/{lang}")
            if outcome:
                row["scored"] += 1
                row["bad"] += 2 * outcome["found"] < outcome["total"]
    return counts


def predictions_text(predictions: dict[str, Any], family: str | None = None, lang: str | None = None) -> str:
    """The rated cells, most likely bad first, then how each rating has done so far."""
    lines = []
    rated = [(c, f, code) for f, langs in predictions["cells"].items() for code, c in langs.items()]
    for chance, name, code in sorted(rated, key=lambda row: (-row[0], row[1], row[2])):
        if (family and name != family) or (lang and code != lang):
            continue
        key = f"{name}/{code}"
        outcome = predictions["outcomes"].get(key)
        seen = f"  scored {outcome['found']}/{outcome['total']}" if outcome else ""
        flag = "  high count: read real matches" if key in predictions["high_count"] else ""
        lines.append(f"{name:<28} {code:<14} {band(chance, predictions):<12} {chance:.0%}{seen}{flag}")
    lines.append(f"{len(lines)} cell(s)")
    for name, row in prediction_tally(predictions).items():
        lines.append(f"{name}: {row['cells']} cells, {row['scored']} scored since, {row['bad']} of those bad")
    return "\n".join(lines)


def prediction_problems(predictions: dict[str, Any]) -> list[str]:
    problems = []
    for family, langs in predictions["cells"].items():
        problems += [f"predictions: {family}/{lang} is not a chance" for lang, c in langs.items() if not 0 <= c <= 1]
    for key, row in predictions["outcomes"].items():
        family, _, lang = key.partition("/")
        if lang not in predictions["cells"].get(family, {}):
            problems.append(f"predictions: outcome for {key}, which was never rated")
        if not row.get("date") or not row.get("total") or not 0 <= row.get("found", -1) <= row["total"]:
            problems.append(f"predictions: outcome for {key} needs a date, and found out of total")
    return problems


def wave_of(lang: str, waves: dict[str, list[str]]) -> int:
    """1 = the core languages, 2 = the CICS-estate languages, 3 = everything else."""
    return 1 if lang in waves["1"] else 2 if lang in waves["2"] else 3


def registry(case_families: set[str]) -> tuple[list[str], dict[str, list[str]], dict[str, Any]]:
    """(families in rank order, {family: languages with a rule}, {family: its contract}).

    The families are the `site` contracts plus any family that has committed cases (`test_skip` is an annotation).
    Rank is breadth (languages with a rule), then name; the non-site families follow, in name order.
    """
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
    from gitgalaxy.standards.signal_contracts import CONTRACTS

    site = [name for name, row in CONTRACTS.items() if row.kind == "site"]
    extra = sorted(case_families - set(site))
    cells = {
        family: sorted(lang for lang, d in LANGUAGE_DEFINITIONS.items() if (d.get("rules") or {}).get(family))
        for family in [*site, *extra]
    }
    ranked = sorted(site, key=lambda family: (-len(cells[family]), family))
    return [*ranked, *extra], cells, {family: CONTRACTS[family] for family in cells}


def load_ledger(family: str) -> dict[str, Any]:
    return json.loads((LEDGER / f"{family}.json").read_text(encoding="utf-8"))


def blank_ledger(family: str) -> dict[str, Any]:
    ledger: dict[str, Any] = {
        "family": family,
        "child_issue": CHILD_ISSUES.get(family),
        "taxonomy": None,
        "rounds": [],
        "cells": {},
    }
    if family in SEED_ROUNDS:
        found, total, old_found, pr = SEED_ROUNDS[family]
        ledger["rounds"].append({
            "id": f"{family}-hidden-2026-12-26", "date": "2026-12-26", "kind": "hidden", "writer": "gemini-4-neon-high",
            "found": found, "total": total, "old_found": old_found, "old_total": total, "pr": pr,
            "rules_sha": None, "set_sha256": None,
            "note": "First look of the hidden set, recorded from #12170 before the ledger existed; no frozen-rules sha or set hash was kept.",
        })  # fmt: skip
    return ledger


def cell_facts(cases: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Per (family, language): the committed cases counted by set and by what they showed."""
    facts: dict[tuple[str, str], dict[str, Any]] = {}
    for case in cases:
        fact = facts.setdefault(
            (case["family"], case["lang"]),
            {
                "first": 0,
                "holdout": 0,
                "plants": 0,
                "lookalikes": 0,
                "xfail": 0,
                "hidden_plants": 0,
                "groups": collections.Counter(),
            },
        )
        fact[case["set"]] += 1
        fact["hidden_plants"] += case["set"] == "holdout" and bool(case["expected"])
        fact["plants" if case["expected"] else "lookalikes"] += 1
        fact["xfail"] += bool(case.get("xfail"))
        if not case.get("batch"):  # a batch author named its groups freely: they are not the taxonomy's
            fact["groups"][case["group"]] += 1
    return facts


def levels(ledger: dict[str, Any], lang: str, fact: dict[str, Any] | None) -> tuple[int, int]:
    """(reached, unbroken) level of one cell."""
    attest = (ledger["cells"].get(lang) or {}).get("attest", {})
    hidden = any(row["kind"] == "hidden" for row in ledger["rounds"])
    fact = fact or {}
    held = {
        0: True,
        1: bool(ledger["taxonomy"]),
        2: "inventory" in attest,
        3: bool(fact.get("first") and fact.get("plants") and fact.get("lookalikes")),
        4: bool(fact.get("hidden_plants", fact.get("holdout"))) and hidden,  # only lookalikes: nothing to find
        5: "review" in attest,
        6: "review" in attest and "locked" in attest,
    }  # fmt: skip
    reached = max(level for level in LEVELS if held[level])
    unbroken = next((level - 1 for level in LEVELS if not held[level]), 6)
    return reached, unbroken


def cell_look(ledger: dict[str, Any], lang: str) -> dict[str, Any] | None:
    """The latest hidden first look that covers one cell (SOP-003): its round, and `counts` = [found, plants, false hits, lookalikes].
    `counts` is None when that round kept only the family's total (`langs` then says which languages it covered)."""
    for row in reversed(ledger["rounds"]):
        if row["kind"] == "hidden" and lang in row.get("cells", row.get("langs", ())):
            counts = row.get("cells", {}).get(lang)
            return {"round": row, "counts": counts} if counts is None or counts[1] else None
    return None


def family_look(ledger: dict[str, Any]) -> tuple[int, int, int | None] | None:
    """(found, total, found by the old rules) over the hidden rounds of the family's latest day; None without one."""
    hidden = [row for row in ledger["rounds"] if row["kind"] == "hidden"]
    if not hidden:
        return None
    last = [row for row in hidden if row["date"] == max(r["date"] for r in hidden)]
    known = all(row.get("old_found") is not None for row in last)
    return (
        sum(r["found"] for r in last),
        sum(r["total"] for r in last),
        sum(r["old_found"] for r in last) if known else None,
    )


def all_cells() -> dict[str, Any]:
    """Everything derived from the registry, the cases and the ledger files, for status, render and audit."""
    cases = load_cases()
    order, cells, contracts = registry({case["family"] for case in cases})
    facts = cell_facts(cases)
    ledgers = {family: load_ledger(family) for family in order if (LEDGER / f"{family}.json").exists()}
    return {
        "order": order, "cells": cells, "contracts": contracts, "facts": facts, "ledgers": ledgers,
        "cases": cases, "waves": load_waves(), "predictions": load_predictions(),
    }  # fmt: skip


def level_of(data: dict[str, Any], family: str, lang: str) -> tuple[int, int]:
    return levels(data["ledgers"][family], lang, data["facts"].get((family, lang)))


def tally(data: dict[str, Any], family: str | None = None, wave: int | None = None) -> list[int]:
    """Cells at each reached level (a list of seven counts), for one family and/or wave or for all."""
    counts = [0] * 7
    for name in data["order"] if family is None else [family]:
        for lang in data["cells"][name]:
            if wave is None or wave_of(lang, data["waves"]) == wave:
                counts[level_of(data, name, lang)[0]] += 1
    return counts


def cell_label(data: dict[str, Any], family: str, lang: str) -> str:
    reached, unbroken = level_of(data, family, lang)
    return f"V{reached}" + ("~" if unbroken < reached else "")


def audit(data: dict[str, Any] | None = None) -> list[str]:
    """Problems with the ledger; an empty list passes."""
    data = data or all_cells()
    problems: list[str] = prediction_problems(data["predictions"])
    for family in data["order"]:
        ledger = data["ledgers"].get(family)
        if ledger is None:
            problems.append(f"{family}: no ledger file (run `ledger init`)")
            continue
        if ledger["family"] != family:
            problems.append(f"{family}: the file names {ledger['family']}")
        issue = CHILD_ISSUES.get(family)
        if issue is None:
            problems.append(f"{family}: no entry in CHILD_ISSUES (file the child issue and add it)")
        elif ledger.get("child_issue") != issue:
            problems.append(f"{family}: child_issue is {ledger.get('child_issue')}, the family's issue is {issue}")
        for lang, cell in ledger["cells"].items():
            if lang not in data["cells"][family]:
                problems.append(f"{family}/{lang}: attested, but {lang} has no rule for {family}")
            for key, value in (cell.get("attest") or {}).items():
                if key not in ATTESTS:
                    problems.append(f"{family}/{lang}: unknown attestation {key!r}")
                elif not value.get("date") or (key == "review" and not value.get("by")):
                    problems.append(
                        f"{family}/{lang}: {key} needs a date" + (" and a reviewer" if key == "review" else "")
                    )
            attest = cell.get("attest") or {}
            fact = data["facts"].get((family, lang), {})
            if "locked" in attest and "review" not in attest:
                problems.append(f"{family}/{lang}: locked without a review")
            if "locked" in attest and fact.get("xfail") and not attest["locked"].get("note"):
                problems.append(f"{family}/{lang}: locked with {fact['xfail']} open xfail(s) and no note saying why")
        for row in ledger["rounds"]:
            sums = [sum(counts[k] for counts in row.get("cells", {}).values()) for k in (0, 1)]
            if "cells" in row and sums != [row["found"], row["total"]]:
                problems.append(
                    f"{family}: round {row.get('id')} cells add up to {sums}, not {row['found']}/{row['total']}"
                )
            absent = [key for key in ROUND_FIELDS if row.get(key) in (None, "")]
            if absent:
                problems.append(f"{family}: round {row.get('id')} lacks {', '.join(absent)}")
        if ledger["taxonomy"] and not (ledger["taxonomy"].get("date") and ledger["taxonomy"].get("by")):
            problems.append(f"{family}: taxonomy needs a date and who fixed it")
    if any(family not in data["ledgers"] for family in data["order"]):
        return problems
    for (family, lang), fact in data["facts"].items():
        if lang not in data["cells"].get(family, []):
            problems.append(f"{family}/{lang}: committed cases, but {lang} has no rule for {family}")
        ledger = data["ledgers"].get(family)
        if fact["holdout"] and ledger and not any(row["kind"] == "hidden" for row in ledger["rounds"]):
            problems.append(f"{family}/{lang}: a hidden set is committed but {family} has no hidden round recorded")
    return problems


def init() -> list[str]:
    data = all_cells()
    LEDGER.mkdir(parents=True, exist_ok=True)
    made = []
    for family in data["order"]:
        path = LEDGER / f"{family}.json"
        if not path.exists():
            write_ledger(path, blank_ledger(family))
            made.append(family)
    return made


def write_ledger(path: Path, ledger: dict[str, Any]) -> None:
    path.write_text(json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _pct(found: int, total: int) -> str:
    return f"{found}/{total} ({100 * found // total}%)"


def status_text(data: dict[str, Any]) -> str:
    total = tally(data)
    lines = [
        f"{sum(total)} cells in {len(data['order'])} families; reached level: "
        + "  ".join(f"V{n}={c}" for n, c in enumerate(total))
    ]
    for wave in (1, 2, 3):
        counts = tally(data, wave=wave)
        lines.append(f"  wave {wave}: {sum(counts)} cells; " + "  ".join(f"V{n}={c}" for n, c in enumerate(counts)))
    nxt = []
    for family in data["order"]:
        left = sum(
            1
            for lang in data["cells"][family]
            if wave_of(lang, data["waves"]) == 1 and level_of(data, family, lang)[0] < 4
        )
        if left:
            nxt.append((family, left))
    lines.append("next (wave 1 cells below V4, in rank order): " + ", ".join(f"{f} {n}" for f, n in nxt[:8]))
    return "\n".join(lines)


def cells_text(
    data: dict[str, Any],
    level: int | None = None,
    family: str | None = None,
    lang: str | None = None,
    wave: int | None = None,
    at_least: bool = False,
) -> str:
    """One line per cell matching the filters: who is at which level. `level` is the reached level (`at_least`: that or higher)."""
    lines = []
    for name in data["order"]:
        if family and name != family:
            continue
        for code in data["cells"][name]:
            if (lang and code != lang) or (wave and wave_of(code, data["waves"]) != wave):
                continue
            reached = level_of(data, name, code)[0]
            if level is not None and (reached < level if at_least else reached != level):
                continue
            lines.append(f"{name:<28} {code:<14} wave {wave_of(code, data['waves'])}  {cell_label(data, name, code)}")
    lines.append(f"{len(lines)} cell(s)")
    return "\n".join(lines)


def page_names(data: dict[str, Any]) -> list[str]:
    """Every page the ledger renders, relative to `docs/keyword_depth/`."""
    return ["matrix.md", "log.md", *(f"families/{family}.md" for family in data["order"] if family in data["ledgers"])]


def render_page(data: dict[str, Any], name: str) -> str:
    """One page of `page_names`."""
    if name == "matrix.md":
        return render_matrix(data)
    if name == "log.md":
        return render_log(data)
    return render_family(data, Path(name).stem)


def rendered(data: dict[str, Any]) -> dict[Path, str]:
    """Every page the ledger renders, by path."""
    return {DOCS / name: render_page(data, name) for name in page_names(data)}


def render_matrix(data: dict[str, Any]) -> str:
    waves = data["waves"]
    out = [RENDERED, "# Keyword depth: the matrix (#12170)\n",
           ("One cell is one family in one language that has a rule for it. `V0`-`V6` is the highest rung with evidence "
            "(ladder in `tests/tools/keyword_depth_ledger.py`); `~` marks a cell that skipped a lower rung. Counts are of cells, "
            "never a claim of correctness.\n"),
           "## All cells\n", "| | cells | " + " | ".join(f"V{n}" for n in LEVELS) + " |", "|---|---:|" + "---:|" * 7]  # fmt: skip
    for name, wave in (
        ("all waves", None),
        ("wave 1: core languages", 1),
        ("wave 2: CICS-estate languages", 2),
        ("wave 3: the rest", 3),
    ):
        counts = tally(data, wave=wave)
        out.append(f"| {name} | {sum(counts)} | " + " | ".join(str(c) for c in counts) + " |")
    out += ["", "## By family, in rank order\n",
            "| rank | family | issue | languages | " + " | ".join(f"V{n}" for n in LEVELS) + " | hidden first look, latest day |",
            "|---:|---|---|---:|" + "---:|" * 7 + "---|"]  # fmt: skip
    site = 0
    for family in data["order"]:
        ledger = data["ledgers"][family]
        rank = "-" if family in UNRANKED_FAMILIES else str(site := site + 1)
        counts = tally(data, family)
        seen = family_look(ledger)
        look = f"{seen[0]}/{seen[1]}" + (f" (was {seen[2]})" if seen[2] is not None else "") if seen else "-"
        out.append(
            f"| {rank} | [`{family}`](families/{family}.md) | #{ledger['child_issue']} | {len(data['cells'][family])} | "
            + " | ".join(str(c) for c in counts)
            + f" | {look} |"
        )
    core = waves["1"]
    out += [
        "",
        "## Wave 1 grid: the 12 core languages\n",
        "| family | " + " | ".join(core) + " |",
        "|---|" + "---|" * len(core),
    ]
    for family in data["order"]:
        row = [cell_label(data, family, lang) if lang in data["cells"][family] else "-" for lang in core]
        if any(cell != "-" for cell in row):
            out.append(f"| `{family}` | " + " | ".join(row) + " |")
    return "\n".join([*out, *render_predictions(data["predictions"])]) + "\n"


def render_predictions(predictions: dict[str, Any]) -> list[str]:
    """The predicted-rating section of the matrix page. Reads only predictions.json, so a rule change never makes it stale."""
    by_family = {
        family: collections.Counter(band(chance, predictions) for chance in langs.values())
        for family, langs in predictions["cells"].items()
    }
    out = ["", "## Predicted ratings (SOP-007: made to rank work)\n",
           (f"Made {predictions['date']} for cells with no blind score, and frozen: a rating is never re-fitted to match a result. "
            f"Bad means {predictions['bad_means']}. Back-test: {predictions['backtest']}. "
            "These ratings do not change a cell's level. Caveats: `docs/agents/predicted-rating-protocol.md`. List them with `keyword_depth.py ledger predictions`.\n"),
           "| rating | cells | scored since | of those, bad |", "|---|---:|---:|---:|"]  # fmt: skip
    for name, row in prediction_tally(predictions).items():
        out.append(f"| {name} | {row['cells']} | {row['scored']} | {row['bad']} |")
    out += ["", "| family | likely bad | unsure | likely good |", "|---|---:|---:|---:|"]
    for family, row in sorted(by_family.items(), key=lambda item: (-item[1]["likely bad"], item[0])):
        out.append(f"| `{family}` | {row['likely bad']} | {row['unsure']} | {row['likely good']} |")
    return out


def render_log(data: dict[str, Any]) -> str:
    rows = sorted(
        ((row["date"], family, row) for family, ledger in data["ledgers"].items() for row in ledger["rounds"]),
        key=lambda item: item[:2],  # two rounds of one family on one day keep their order; never compare the dicts
    )
    out = [RENDERED, "# Keyword depth: the round log (#12170)\n",
           ("One row per round: who wrote the cases, what the score was, and what is on record to check it. A missing sha or hash means "
            "the round predates the ledger.\n"),
           "| date | family | kind | writer | score | rules before | frozen-rules sha | set sha256 | PR |", "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for date, family, row in rows:
        before = _pct(row["old_found"], row["old_total"]) if row.get("old_found") is not None else "-"
        out.append(
            f"| {date} | `{family}` | {row['kind']} | {row['writer']} | {_pct(row['found'], row['total'])} | {before} | "
            f"{row.get('rules_sha') or '-'} | {row.get('set_sha256') or '-'} | {row.get('pr') or '-'} |"
        )
    return "\n".join(out) + "\n"


def render_family(data: dict[str, Any], family: str) -> str:
    ledger, contract = data["ledgers"][family], data["contracts"][family]
    langs = data["cells"][family]
    out = [RENDERED, f"# Keyword depth: `{family}`\n", f"Child issue #{ledger['child_issue']} (epic #12170). Contract status `{contract.status}`; doc `{contract.doc}`.\n",
           f"> {contract.contract}\n"]  # fmt: skip
    if contract.rulings:
        out += ["Owner rulings:\n", *(f"- {ruling}" for ruling in contract.rulings), ""]
    taxonomy = ledger["taxonomy"]
    out.append(
        "Group taxonomy: "
        + (f"fixed {taxonomy['date']} by {taxonomy['by']}." if taxonomy else "not yet fixed (V1).")
        + "\n"
    )
    out += ["## Rounds\n"]
    if ledger["rounds"]:
        out += ["| date | kind | writer | score | rules before | PR |", "|---|---|---|---|---|---|"]
        for row in ledger["rounds"]:
            before = _pct(row["old_found"], row["old_total"]) if row.get("old_found") is not None else "-"
            out.append(
                f"| {row['date']} | {row['kind']} | {row['writer']} | {_pct(row['found'], row['total'])} | {before} | {row.get('pr') or '-'} |"
            )
    else:
        out.append("None yet.")
    out += [
        "",
        "## Cells\n",
        "`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.\n",
        "| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lang in langs:
        fact = data["facts"].get((family, lang), {})
        look = cell_look(ledger, lang)
        counts = look["counts"] if look else None
        score = f"{counts[0]}/{counts[1]} | {counts[2]}/{counts[3]}" if counts else f"{'family' if look else '-'} | -"
        out.append(
            f"| {lang} | {wave_of(lang, data['waves'])} | {cell_label(data, family, lang)} | {score} | {fact.get('first', 0)} | {fact.get('holdout', 0)} | "
            f"{fact.get('plants', 0)} | {fact.get('lookalikes', 0)} | {fact.get('xfail', 0)} |"
        )
    groups = collections.defaultdict(dict)
    for (name, lang), fact in sorted(data["facts"].items()):
        if name == family:
            for group, count in fact["groups"].items():
                groups[group][lang] = count
    if groups:
        measured = sorted({lang for row in groups.values() for lang in row})
        out += ["", "## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)\n",
                "| group | " + " | ".join(measured) + " |", "|---|" + "---:|" * len(measured)]  # fmt: skip
        for group in sorted(groups):
            out.append(
                f"| {group or '(none)'} | " + " | ".join(str(groups[group].get(lang, ".")) for lang in measured) + " |"
            )
        out += [
            "",
            "## Forms\n",
            "Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.\n",
        ]
        for lang in measured:
            out += [f"### {lang}\n", "| case | set | group | form | status |", "|---|---|---|---|---|"]
            for case in data["cases"]:
                if case["family"] == family and case["lang"] == lang and not case.get("batch"):
                    if case["expected"]:
                        status = "missed" if case.get("xfail") else "counted"
                    else:
                        status = "false hit" if case.get("xfail") else "left alone"
                    form = case["form"].replace("|", "\\|")
                    out.append(
                        f"| `{case['id']}` | {case['set']} | {case['group']} | {form} | {status}{' (ruled: ' + case['ruling'] + ')' if case.get('ruling') else ''} |"
                    )
            out.append("")
    if batch := sum(bool(case.get("batch")) and case["family"] == family for case in data["cases"]):
        out += [
            "",
            f"{batch:,} more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/{family}.json`.",
        ]
    return "\n".join(out) + "\n"
