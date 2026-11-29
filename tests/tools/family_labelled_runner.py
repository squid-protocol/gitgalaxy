#!/usr/bin/env python3
"""SOP-003 scoring core (#8863): turn frozen labels plus the engine's per-function counts into a cell's recall, precision and intervals.

This is the skeleton the pilot's P1 builds on. It has no model calls and no engine calls: it takes labels files (format below) and a mapping of
the engine's per-function counts, and returns the numbers the protocol publishes. See docs/agents/labelled-sample-protocol.md (sections 2, 3, 8).

Each side of the score comes from its own sample, never from a pooled one (a pooled balanced sample biases both):
  recall     from the recall sample (phase R1, or a census pool): the share of labelled positives where the engine fired; items may carry a `weight`
  precision  from the precision sample (phase P): the share of engine-fired items labelled positive; the non-fired items in P exist for blinding only
The interval on each side is Wilson on the effective n (Kish, when weights are present); the file-cluster design effect is reported beside it, and the
score's interval is the conservative pair (min of the lower bounds, min of the upper bounds).

Labels file (JSON, committed beside the baseline; one file per language and phase):
  {"protocol": "SOP-003-v1", "language": "python", "family": "io", "phase": "R1" | "R2" | "P",
   "corpus_commit": "...", "engine_commit": "...", "prompt_version": "v1", "contract_sha256": "...",
   "items": [{"file": "a.py", "start": 10, "alias_start": 8 | null, "label": true|false, "weight": 1.0}, ...]}   # label = the adjudicated verdict
The engine join tries `start` then `alias_start` (a decorated function is reachable by its def line or its first decorator's line, as in family_oracle).
The engine counts are {(file, start): int}. An item with no engine entry is **unmatched**; unmatched items are reported and never silently dropped.
The labels hash covers the items, the contract text hash, the prompt version and the commits, so a changed label is detected before any comparison.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Iterable, Mapping

Z95 = 1.96  # two-sided 95%
MAX_UNMATCHED_RATE = 0.05  # protocol section 2: a cell with more unmatched than this is unscored


def wilson(k: float, n: float, z: float = Z95) -> tuple[float, float] | None:
    """Two-sided Wilson interval for k successes in n draws (n may be an effective, non-integer n); None when n is 0."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(max(0.0, p * (1 - p) / n + z * z / (4 * n * n)))
    return max(0.0, (centre - half) / denom), min(1.0, (centre + half) / denom)


def wilson_lower(k: float, n: float, z: float = Z95) -> float | None:
    """Lower bound of the two-sided Wilson interval; None when n is 0."""
    w = wilson(k, n, z)
    return None if w is None else w[0]


def labels_hash(doc: Mapping) -> str:
    """sha256 over the items and everything the labels depend on, in a canonical order."""
    keys = (
        "protocol",
        "language",
        "family",
        "phase",
        "corpus_commit",
        "engine_commit",
        "prompt_version",
        "contract_sha256",
    )
    body = {k: doc.get(k) for k in keys}
    body["items"] = sorted(
        ({"file": i["file"], "start": i["start"], "label": bool(i["label"])} for i in doc["items"]),
        key=lambda i: (i["file"], i["start"]),
    )
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()


def _engine_count(item: Mapping, counts: Mapping[tuple[str, int], int]) -> int | None:
    """The engine's count for an item: the def line first, then the first decorator's line; None when the engine has no such unit (unmatched)."""
    got = counts.get((item["file"], item["start"]))
    if got is None and item.get("alias_start") is not None:
        got = counts.get((item["file"], item["alias_start"]))
    return got


def _w(item: Mapping) -> float:
    return float(item.get("weight", 1.0))


def kish_n(weights: list[float]) -> float:
    """Effective sample size of weighted draws: (sum w)^2 / sum w^2; equals n when the weights are equal."""
    sw2 = sum(w * w for w in weights)
    return (sum(weights) ** 2 / sw2) if sw2 else 0.0


def unmatched(items: Iterable[Mapping], counts: Mapping[tuple[str, int], int]) -> int:
    return sum(_engine_count(i, counts) is None for i in items)


def recall_side(items: Iterable[Mapping], counts: Mapping[tuple[str, int], int]) -> dict:
    """Recall from the recall sample: weighted share of labelled positives where the engine fired. Interval: Wilson on the Kish effective n."""
    pos = [(i, _engine_count(i, counts)) for i in items if i["label"]]
    pos = [(i, c) for i, c in pos if c is not None]
    total = sum(_w(i) for i, _ in pos)
    hit = sum(_w(i) for i, c in pos if c > 0)
    n_eff = kish_n([_w(i) for i, _ in pos])
    value = hit / total if total else None
    ci = wilson(value * n_eff, n_eff) if value is not None else None
    return {"n_pos": len(pos), "n_eff": round(n_eff, 2), "recall": value, "recall_ci95": list(ci) if ci else None}


def precision_side(items: Iterable[Mapping], counts: Mapping[tuple[str, int], int]) -> dict:
    """Precision from the precision sample: the share of engine-fired items labelled positive. Non-fired items are ignored here (blinding only)."""
    fired = [(i, _engine_count(i, counts)) for i in items]
    fired = [i for i, c in fired if c is not None and c > 0]
    total = sum(_w(i) for i in fired)
    good = sum(_w(i) for i in fired if i["label"])
    n_eff = kish_n([_w(i) for i in fired])
    value = good / total if total else None
    ci = wilson(value * n_eff, n_eff) if value is not None else None
    return {
        "n_fired": len(fired),
        "n_eff": round(n_eff, 2),
        "precision": value,
        "precision_ci95": list(ci) if ci else None,
    }


def design_effect(items: list[Mapping], statistic, b: int = 500, seed: int = 8863) -> float | None:
    """Ratio of the file-cluster bootstrap variance of `statistic(items)` to its simple-random-sampling variance; above 1 means clustering matters."""
    by_file: dict[str, list[Mapping]] = {}
    for it in items:
        by_file.setdefault(it["file"], []).append(it)
    files = sorted(by_file)
    base = statistic(items)
    if len(files) < 2 or base is None:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(b):
        sample = [it for f in (rng.choice(files) for _ in files) for it in by_file[f]]
        v = statistic(sample)
        if v is not None:
            vals.append(v)
    if len(vals) < 2:
        return None
    mean = sum(vals) / len(vals)
    var_cluster = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
    var_srs = base * (1 - base) / len(items)
    return None if var_srs == 0 else round(var_cluster / var_srs, 3)


def score_cell(r_doc: Mapping, p_doc: Mapping, counts: Mapping[tuple[str, int], int]) -> dict:
    """One cell's published numbers from its recall sample and its precision sample. Unscored (with the reason) when either sample has more than
    MAX_UNMATCHED_RATE of its items unmatched. The score is the lower of the two sides; its interval is (min of lower bounds, min of upper bounds)."""
    r_items, p_items = list(r_doc["items"]), list(p_doc["items"])
    out = {
        "protocol": r_doc.get("protocol"),
        "language": r_doc.get("language"),
        "family": r_doc.get("family"),
        "labels_sha": {"recall": labels_hash(r_doc), "precision": labels_hash(p_doc)},
    }
    for name, items in (("recall", r_items), ("precision", p_items)):
        n_un = unmatched(items, counts)
        rate = n_un / len(items) if items else 0.0
        out[f"unmatched_{name}"] = {"n": n_un, "rate": round(rate, 4)}
        if rate > MAX_UNMATCHED_RATE:
            return {
                **out,
                "scored": False,
                "reason": f"{name} sample: unmatched rate {rate:.1%} exceeds {MAX_UNMATCHED_RATE:.0%}",
            }
    rec, prec = recall_side(r_items, counts), precision_side(p_items, counts)
    out.update(rec)
    out.update(prec)
    r, p = rec["recall"], prec["precision"]
    out["scored"] = r is not None and p is not None
    out["score"] = min(r, p) if out["scored"] else None
    if out["scored"]:
        lo = min(rec["recall_ci95"][0], prec["precision_ci95"][0])
        hi = min(rec["recall_ci95"][1], prec["precision_ci95"][1])
        out["score_ci95"] = [lo, hi]
    out["design_effect_recall"] = design_effect(
        [i for i in r_items if i["label"] and _engine_count(i, counts) is not None],
        lambda xs: (sum(_engine_count(i, counts) > 0 for i in xs) / len(xs)) if xs else None,
    )
    return out
