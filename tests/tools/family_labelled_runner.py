#!/usr/bin/env python3
"""SOP-003 scoring core (#8863): turn frozen labels plus the engine's per-function counts into a cell's recall, precision and intervals.

This is the skeleton the pilot's P1 builds on. It has no model calls and no engine calls: it takes a labels file (format below) and a mapping of
the engine's per-function counts, and returns the numbers the protocol publishes. See docs/agents/labelled-sample-protocol.md (sections 2, 3, 8).

Labels file (JSON, committed beside the baseline; one file per language and phase):
  {"protocol": "SOP-003-v1", "language": "python", "family": "io", "phase": "R1" | "R2" | "P",
   "corpus_commit": "...", "engine_commit": "...", "prompt_version": "v1", "contract_sha256": "...",
   "items": [{"file": "a.py", "start": 10, "label": true|false}, ...]}      # label = the final adjudicated verdict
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


def wilson_lower(k: int, n: int, z: float = Z95) -> float | None:
    """Lower bound of the two-sided Wilson interval for k successes in n draws; None when n is 0."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - half) / denom)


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


def confusion(items: Iterable[Mapping], counts: Mapping[tuple[str, int], int]) -> dict:
    """tp, fp, fn, tn and unmatched, with presence = (engine count > 0)."""
    tp = fp = fn = tn = unmatched = 0
    for item in items:
        got = counts.get((item["file"], item["start"]))
        if got is None:
            unmatched += 1
            continue
        fired, label = got > 0, bool(item["label"])
        tp += fired and label
        fp += fired and not label
        fn += (not fired) and label
        tn += (not fired) and not label
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "unmatched": unmatched}


def rates(c: Mapping[str, int]) -> dict:
    """recall, precision and the score (the lower of the two, the parser cells' convention); None where undefined."""
    pos, fired = c["tp"] + c["fn"], c["tp"] + c["fp"]
    recall = c["tp"] / pos if pos else None
    precision = c["tp"] / fired if fired else None
    score = min(recall, precision) if recall is not None and precision is not None else (0.0 if pos or fired else None)
    return {
        "n_pos": pos,
        "n_fired": fired,
        "recall": recall,
        "precision": precision,
        "score": score,
        "recall_lo95_wilson": wilson_lower(c["tp"], pos),
        "precision_lo95_wilson": wilson_lower(c["tp"], fired),
    }


def cluster_bootstrap(
    items: list[Mapping], counts: Mapping[tuple[str, int], int], b: int = 2000, seed: int = 8863
) -> dict:
    """95% percentile intervals for recall, precision and score, resampling whole files (functions in one file are not independent)."""
    by_file: dict[str, list[Mapping]] = {}
    for item in items:
        by_file.setdefault(item["file"], []).append(item)
    files = sorted(by_file)
    if not files:
        return {}
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {"recall": [], "precision": [], "score": []}
    for _ in range(b):
        sample = [it for f in (rng.choice(files) for _ in files) for it in by_file[f]]
        r = rates(confusion(sample, counts))
        for k in draws:
            if r[k] is not None:
                draws[k].append(r[k])

    def pct(xs: list[float], q: float) -> float | None:
        if not xs:
            return None
        xs = sorted(xs)
        return xs[min(len(xs) - 1, max(0, round(q * (len(xs) - 1))))]

    return {k: [pct(v, 0.025), pct(v, 0.975)] for k, v in draws.items()}


def score_cell(doc: Mapping, counts: Mapping[tuple[str, int], int], bootstrap: int = 2000) -> dict:
    """The cell's published numbers. Unscored (with the reason) when more than MAX_UNMATCHED_RATE of the items are unmatched."""
    items = list(doc["items"])
    c = confusion(items, counts)
    total = len(items)
    unmatched_rate = c["unmatched"] / total if total else 0.0
    out = {
        "protocol": doc.get("protocol"),
        "language": doc.get("language"),
        "family": doc.get("family"),
        "labels_sha": labels_hash(doc),
        "unmatched": c["unmatched"],
        "unmatched_rate": round(unmatched_rate, 4),
    }
    if unmatched_rate > MAX_UNMATCHED_RATE:
        return {
            **out,
            "scored": False,
            "reason": f"unmatched rate {unmatched_rate:.1%} exceeds {MAX_UNMATCHED_RATE:.0%}",
        }
    matched = [i for i in items if (i["file"], i["start"]) in counts]
    return {
        **out,
        "scored": True,
        **c,
        **rates(c),
        "ci_cluster_bootstrap_95": cluster_bootstrap(matched, counts, bootstrap),
    }
