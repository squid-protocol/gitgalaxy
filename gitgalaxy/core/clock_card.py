# ==============================================================================
# GitGalaxy Core: The Clock Card — Per-Repo Temporal Profile (#11525)
#
# PURPOSE:
# Synthesizes all time-management channels of epic #11518 into one per-repo
# architectural profile:
#   1. Rung                — time-blind (0) / time-aware (1) / time-arbitrating (2),
#                            with deterministic channel evidence.
#   2. Stance              — owns an executive, delegates to a named runtime, or
#                            neither (plus the mandatory delegation caveat).
#   3. Shape mixture       — normalized blend across linear / reactive / queued /
#                            clockwork / preemptive (ratios, never raw LOC counts).
#   4. The budget          — what this system rations and how much of it there is
#                            (from #11519 scarcity bounds, ratios + literal table).
#   5. Preference ordering — three unscored lists:
#                              * inside_locks    (treated as precious)
#                              * carries_retries (expected to fail)
#                              * no_timeout      (never imagined hanging)
#
# Part of #11518 (the time-management axis). Gated by #11526 (separation test).
#
# DISCIPLINE:
#   - Ratios and bounds only; never raw site counts that proxy for LOC.
#   - Architectural description only; never mutates risk_vector or threat scores.
#   - Fully deterministic (sorted keys, sorted lists, no wall-clock timestamps).
# ==============================================================================
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from gitgalaxy.core.dispatch_role import DELEGATION_CAVEAT

SHAPE_NAMES: tuple[str, ...] = ("linear", "reactive", "queued", "clockwork", "preemptive")

RUNG_TIME_BLIND = "time-blind"
RUNG_TIME_AWARE = "time-aware"
RUNG_TIME_ARBITRATING = "time-arbitrating"

RUNG_NUMBERS: dict[str, int] = {
    RUNG_TIME_BLIND: 0,
    RUNG_TIME_AWARE: 1,
    RUNG_TIME_ARBITRATING: 2,
}

STATIC_CLOCK_CARD_CAVEAT = (
    "Static analysis recovers syntactic timers, bounds, and dispatch loops, not runtime "
    "periodicity or external infra budgets (Helm values, container limits, external schedulers)."
)

# Non-code languages excluded from the production file denominator (JCL and CSD are kept
# because mainframe batch job control and CICS definitions carry primary temporal structure).
_NON_CODE_LANGS: frozenset[str] = frozenset(
    {
        "bms",
        "cmake",
        "css",
        "csv",
        "dockerfile",
        "hcl",
        "html",
        "ini",
        "json",
        "less",
        "makefile",
        "markdown",
        "md",
        "plaintext",
        "rst",
        "scss",
        "terraform",
        "text",
        "toml",
        "xml",
        "yaml",
        "yml",
    }
)

_NON_PROD_SEGMENTS: frozenset[str] = frozenset(
    {
        "__tests__",
        "bench",
        "benchmark",
        "benchmarks",
        "demo",
        "demos",
        "doc",
        "docs",
        "example",
        "examples",
        "fixture",
        "fixtures",
        "mock",
        "mocks",
        "sample",
        "samples",
        "sandbox",
        "spec",
        "specs",
        "test",
        "testdata",
        "tests",
    }
)

_CLOCKWORK_VERB_HINTS = re.compile(
    r"(?:waitlist|delay|timer|ticker|cron|schedule|interval|sleep|after|beat|tick|periodic)",
    re.IGNORECASE,
)

_QUEUE_CONSTRUCT_HINTS = re.compile(
    r"(?:queue|worker|broker|channel|chan|pool|semaphore|backoff|retry|dequeue|enqueue|lease|ttl|stalled)",
    re.IGNORECASE,
)

_MAIN_ENTRY_NAMES: frozenset[str] = frozenset({"main", "__main__", "run", "cli"})

_TOP_PREF_ITEMS = 15
_TOP_BUDGET_LITERALS = 12


def _is_non_prod_path(path: str) -> bool:
    parts = [p.lower() for p in PurePosixPath(path.replace("\\", "/")).parts]
    if any(seg in _NON_PROD_SEGMENTS for seg in parts[:-1]):
        return True
    name = parts[-1] if parts else ""
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith("_test.go")
        or name.endswith(".test.js")
        or name.endswith(".test.ts")
        or name.endswith(".spec.js")
        or name.endswith(".spec.ts")
    )


def _is_code_file(f: dict[str, Any]) -> bool:
    lang = str(f.get("language") or f.get("lang_id") or "").lower().strip()
    if lang in _NON_CODE_LANGS:
        return False
    return bool(lang)


def _select_scope_files(parsed_files: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Return (production_code_files, used_test_fallback)."""
    code_files = [f for f in (parsed_files or []) if _is_code_file(f)]
    if not code_files:
        return [], False
    prod_files = [f for f in code_files if not _is_non_prod_path(str(f.get("path") or ""))]
    if prod_files:
        return prod_files, False
    return code_files, True


def _build_schema_index() -> dict[str, int]:
    """Lazily map SIGNAL_SCHEMA names to list indices."""
    try:
        from gitgalaxy.metrics.signal_processor import SignalProcessor

        return {name: idx for idx, name in enumerate(SignalProcessor.SIGNAL_SCHEMA)}
    except Exception:
        return {}


def _file_signal_count(f: dict[str, Any], sig: str, schema_index: dict[str, int]) -> int:
    """Read a signal count from a parsed file dict (equations, hit_vector, or function sum)."""
    count = 0
    eq = f.get("equations")
    if isinstance(eq, dict) and sig in eq:
        count = max(count, int(eq.get(sig, 0) or 0))
    hv = f.get("hit_vector")
    if isinstance(hv, dict) and sig in hv:
        count = max(count, int(hv.get(sig, 0) or 0))
    elif isinstance(hv, list):
        idx = schema_index.get(sig)
        if idx is not None and idx < len(hv):
            count = max(count, int(hv[idx] or 0))
    func_sum = 0
    for func in f.get("functions") or ():
        if not isinstance(func, dict) or func.get("is_synthetic_slice"):
            continue
        fhv = func.get("hit_vector")
        if isinstance(fhv, dict):
            func_sum += int(fhv.get(sig, 0) or 0)
    return max(count, func_sum)


def _has_main_entry(f: dict[str, Any]) -> bool:
    funcs = f.get("functions") or []
    for fn in funcs:
        name = str(fn.get("name") or "").lower().strip()
        if name in _MAIN_ENTRY_NAMES:
            return True
    path_name = PurePosixPath(str(f.get("path") or "")).stem.lower()
    return path_name in {"main", "__main__", "cli"}


def _classify_stance(dispatch_role: dict[str, Any]) -> dict[str, Any]:
    classification = str(dispatch_role.get("classification") or "guest")
    runtime_stance = str(dispatch_role.get("runtime_stance") or "passive")
    delegated_runtimes = sorted({str(r) for r in (dispatch_role.get("delegated_runtimes") or []) if r})
    host_components = sorted({str(c) for c in (dispatch_role.get("host_components") or []) if c})

    if classification == "host":
        label = "owns_executive"
    elif classification == "mixed":
        label = "mixed_executive_and_delegated" if delegated_runtimes else "mixed_executive"
    elif delegated_runtimes or runtime_stance in {"delegated", "reactive"}:
        label = "delegates_to_runtime"
    else:
        label = "neither"

    return {
        "label": label,
        "dispatch_classification": classification,
        "runtime_stance": runtime_stance,
        "delegated_runtimes": delegated_runtimes,
        "host_components": host_components,
        "delegation_caveat": str(dispatch_role.get("caveat") or DELEGATION_CAVEAT),
    }


def _file_shape_votes(
    f: dict[str, Any],
    yield_lock_files: set[str],
    yield_surrender_files: set[str],
    schema_index: dict[str, int],
) -> dict[str, float]:
    """Compute a unit-scale per-file shape evidence vector (bounded in [0, 1] per shape)."""
    votes: dict[str, float] = dict.fromkeys(SHAPE_NAMES, 0.0)
    path = str(f.get("path") or "")
    lang = str(f.get("language") or f.get("lang_id") or "").lower().strip()

    bounds = f.get("scarcity_bounds") or []
    bound_kinds = {str(b.get("bound_kind") or "") for b in bounds}
    bound_constructs = " ".join(str(b.get("construct") or "") for b in bounds)

    verbs = f.get("temporal_verbs") or []
    verb_names = {str(v.get("verb") or "") for v in verbs}

    sites = f.get("dispatch_role_sites") or []
    host_kinds = {str(s.get("kind") or "") for s in sites if s.get("role") == "host"}
    del_sites = [s for s in sites if s.get("role") == "delegated"]
    guest_kinds = {str(s.get("kind") or "") for s in sites if s.get("role") == "guest"}

    cics_cmds = f.get("cics_commands") or []
    mq_calls = f.get("mq_calls") or []
    has_io = _file_signal_count(f, "io", schema_index) > 0
    has_events_or_listeners = (
        _file_signal_count(f, "events", schema_index) > 0 or _file_signal_count(f, "listeners", schema_index) > 0
    )

    # --- 1. Preemptive ---
    # Priority/interrupt arbitration, defined yield points, AGC executive, or host loop + lock/surrender.
    if (
        "defined_yield_point" in host_kinds
        or lang == "agc_assembly"
        or bool(host_kinds & {"tick_step_loop", "custom_queue_drain"})
    ):
        votes["preemptive"] = 1.0
    elif host_kinds and (path in yield_lock_files or path in yield_surrender_files):
        votes["preemptive"] = 0.75

    # --- 2. Clockwork ---
    # Explicit intervals/delays, ticker loops, cron/schedule/WAITLIST temporal verbs.
    has_clockwork_verb = any(
        _CLOCKWORK_VERB_HINTS.search(f"{v.get('source_verb') or ''} {v.get('timing') or ''} {v.get('detail') or ''}")
        for v in verbs
    )
    if (
        "interval" in bound_kinds
        or "delay" in bound_kinds
        or "ticker_loop" in guest_kinds
        or "tick_step_loop" in host_kinds
        or has_clockwork_verb
    ):
        votes["clockwork"] = 1.0

    # --- 3. Queued ---
    # Pools, queues, retries, worker loops, MQ calls, queue-backed dispatch.
    has_queue_bound = bool(bound_kinds & {"queue", "pool", "retry"})
    has_queue_verb = bool(verb_names & {"spawn_detached", "collect"}) and bool(
        _QUEUE_CONSTRUCT_HINTS.search(bound_constructs)
        or mq_calls
        or "worker_loop" in guest_kinds
        or "custom_queue_drain" in host_kinds
    )
    if has_queue_bound or "worker_loop" in guest_kinds or bool(mq_calls) or has_queue_verb:
        votes["queued"] = 1.0
    elif "custom_queue_drain" in host_kinds:
        votes["queued"] = 0.5

    # --- 4. Reactive ---
    # Delegated HTTP/RPC/CICS/ASGI/WSGI/OTP runtime, handler registrations, async request surface.
    if (
        del_sites
        or "handler_registration" in guest_kinds
        or bool(cics_cmds)
        or ("event_demux_loop" in host_kinds and votes["preemptive"] < 1.0)
    ):
        votes["reactive"] = 1.0
    elif "runtime_async" in guest_kinds and not has_queue_bound and votes["clockwork"] == 0.0:
        votes["reactive"] = 0.5
    elif has_events_or_listeners and not has_queue_bound and votes["clockwork"] == 0.0 and votes["preemptive"] == 0.0:
        votes["reactive"] = 0.25

    # --- 5. Linear ---
    # JCL step guards, batch COBOL/PL/I without CICS, or run-to-completion CLI/pipeline entry points.
    has_any_non_linear = any(votes[s] > 0.0 for s in ("reactive", "queued", "clockwork", "preemptive"))
    if (
        "step_guard" in verb_names
        or lang == "jcl"
        or (lang in {"cobol", "pli"} and not cics_cmds and not has_any_non_linear)
        or (_has_main_entry(f) and has_io and not has_any_non_linear)
    ):
        votes["linear"] = 1.0

    return votes


def _build_budget(scope_files: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the ratio-based scarcity budget table from #11519 bounds."""
    n_files = len(scope_files)
    by_kind_files: dict[str, set[str]] = {}
    by_kind_total: dict[str, int] = {}
    by_kind_symbolic: dict[str, int] = {}
    by_kind_literals: dict[str, list[dict[str, Any]]] = {}
    by_kind_seen: dict[str, set[tuple[str, str, str]]] = {}
    files_with_bounds: set[str] = set()

    for f in scope_files:
        path = str(f.get("path") or "")
        for b in f.get("scarcity_bounds") or ():
            kind = str(b.get("bound_kind") or "").strip()
            if not kind:
                continue
            files_with_bounds.add(path)
            by_kind_files.setdefault(kind, set()).add(path)
            by_kind_total[kind] = by_kind_total.get(kind, 0) + 1
            if b.get("symbolic"):
                by_kind_symbolic[kind] = by_kind_symbolic.get(kind, 0) + 1

            construct = str(b.get("construct") or "")
            literal = str(b.get("literal") or "")
            unit = str(b.get("unit") or "")
            dedup_key = (construct, literal, unit)
            seen = by_kind_seen.setdefault(kind, set())
            if dedup_key not in seen:
                seen.add(dedup_key)
                by_kind_literals.setdefault(kind, []).append(
                    {
                        "construct": construct,
                        "literal": literal,
                        "unit": unit or None,
                        "symbolic": bool(b.get("symbolic")),
                        "file": path,
                        "line": int(b.get("line", 0) or 0),
                    }
                )

    kinds_table: dict[str, dict[str, Any]] = {}
    for kind in sorted(by_kind_files):
        total_k = by_kind_total[kind]
        sym_k = by_kind_symbolic.get(kind, 0)
        examples = sorted(
            by_kind_literals.get(kind, []),
            key=lambda r: (r["symbolic"], r["file"], r["line"], r["construct"], r["literal"]),
        )[:_TOP_BUDGET_LITERALS]
        kinds_table[kind] = {
            "file_share": round(len(by_kind_files[kind]) / n_files, 4) if n_files else 0.0,
            "symbolic_share": round(sym_k / total_k, 4) if total_k else 0.0,
            "examples": examples,
        }

    return {
        "bounded_file_share": round(len(files_with_bounds) / n_files, 4) if n_files else 0.0,
        "by_kind": kinds_table,
    }


def _build_preference_ordering(
    scope_files: list[dict[str, Any]],
    yield_topology: dict[str, Any] | None,
    deadline_propagation: dict[str, Any] | None,
) -> dict[str, list[dict[str, Any]]]:
    """Three unscored lists: inside_locks, carries_retries, no_timeout."""
    # 1. Inside locks (treated as precious) — from #11522 yield_topology.
    inside_locks: list[dict[str, Any]] = []
    seen_locks: set[tuple[str, str]] = set()
    if isinstance(yield_topology, dict):
        for key in ("critical_section_hazards", "widest_critical_section_reaches"):
            for item in yield_topology.get(key) or ():
                fp = str(item.get("file") or item.get("path") or "")
                fn = str(item.get("function") or item.get("name") or item.get("caller") or "")
                if not fp and not fn:
                    continue
                k = (fp, fn)
                if k in seen_locks:
                    continue
                seen_locks.add(k)
                entry: dict[str, Any] = {"file": fp, "function": fn}
                if item.get("line"):
                    entry["line"] = int(item["line"])
                if item.get("lock_kind"):
                    entry["lock_kind"] = str(item["lock_kind"])
                if item.get("reach_size") is not None:
                    entry["reach_size"] = int(item["reach_size"])
                inside_locks.append(entry)
    inside_locks.sort(key=lambda r: (r["file"], r["function"]))

    # 2. Carries retries (expected to fail) — from #11519 scarcity_bounds.
    carries_retries: list[dict[str, Any]] = []
    seen_retries: set[tuple[str, int, str]] = set()
    for f in scope_files:
        path = str(f.get("path") or "")
        for b in f.get("scarcity_bounds") or ():
            if str(b.get("bound_kind") or "") != "retry":
                continue
            line = int(b.get("line", 0) or 0)
            construct = str(b.get("construct") or "")
            retry_key = (path, line, construct)
            if retry_key in seen_retries:
                continue
            seen_retries.add(retry_key)
            carries_retries.append(
                {
                    "file": path,
                    "line": line,
                    "construct": construct,
                    "literal": str(b.get("literal") or ""),
                    "unit": b.get("unit") or None,
                }
            )
    carries_retries.sort(key=lambda r: (r["file"], r["line"], r["construct"]))

    # 3. No timeout (never imagined hanging) — from #11523 deadline_propagation.
    no_timeout: list[dict[str, Any]] = []
    seen_nt: set[tuple[str, str]] = set()
    if isinstance(deadline_propagation, dict):
        for ep in deadline_propagation.get("entry_points") or ():
            if str(ep.get("status") or "") == "absent" and ep.get("io_exposed"):
                fp = str(ep.get("file") or ep.get("path") or "")
                fn = str(ep.get("name") or ep.get("function") or "")
                k = (fp, fn)
                if k not in seen_nt:
                    seen_nt.add(k)
                    no_timeout.append(
                        {
                            "file": fp,
                            "function": fn,
                            "line": int(ep.get("start_line", 0) or 0),
                            "source": "deadline_propagation",
                        }
                    )
    no_timeout.sort(key=lambda r: (r["file"], r["function"]))

    return {
        "inside_locks": inside_locks[:_TOP_PREF_ITEMS],
        "carries_retries": carries_retries[:_TOP_PREF_ITEMS],
        "no_timeout": no_timeout[:_TOP_PREF_ITEMS],
    }


def compute_clock_card(
    parsed_files: list[dict[str, Any]],
    *,
    dispatch_role: dict[str, Any] | None = None,
    yield_topology: dict[str, Any] | None = None,
    deadline_propagation: dict[str, Any] | None = None,
    time_blindness_grade: str | None = None,
) -> dict[str, Any]:
    """Compute the per-repository Clock Card (#11525) from all #11518 channels."""
    scope_files, used_test_fallback = _select_scope_files(parsed_files)
    n_files = len(scope_files)
    dr = dispatch_role if isinstance(dispatch_role, dict) else {}
    stance = _classify_stance(dr)

    # Index files with yield-topology lock/surrender evidence.
    yield_lock_files: set[str] = set()
    yield_surrender_files: set[str] = set()
    if isinstance(yield_topology, dict):
        for item in yield_topology.get("widest_critical_section_reaches") or ():
            fp = str(item.get("file") or item.get("path") or "")
            if fp:
                yield_lock_files.add(fp)
        for item in yield_topology.get("deepest_interruptible_subtrees") or ():
            fp = str(item.get("file") or item.get("path") or "")
            if fp:
                yield_surrender_files.add(fp)

    # Aggregate ratio-based shape shares across production files (no raw LOC counts).
    schema_index = _build_schema_index()
    raw_sums: dict[str, float] = dict.fromkeys(SHAPE_NAMES, 0.0)
    verb_files = 0
    for f in scope_files:
        if f.get("temporal_verbs"):
            verb_files += 1
        votes = _file_shape_votes(f, yield_lock_files, yield_surrender_files, schema_index)
        for shape in SHAPE_NAMES:
            raw_sums[shape] += votes[shape]

    shape_file_shares = {shape: (round(raw_sums[shape] / n_files, 4) if n_files else 0.0) for shape in SHAPE_NAMES}
    total_share = sum(raw_sums.values())
    if total_share > 0.0:
        shape_mixture = {shape: round(raw_sums[shape] / total_share, 4) for shape in SHAPE_NAMES}
        # Deterministic tie-breaking by SHAPE_NAMES order (reversed so higher-specificity wins ties).
        dominant_shape = max(SHAPE_NAMES, key=lambda s: (shape_mixture[s], SHAPE_NAMES.index(s)))
    else:
        shape_mixture = dict.fromkeys(SHAPE_NAMES, 0.0)
        dominant_shape = "none"

    budget = _build_budget(scope_files)
    preference_ordering = _build_preference_ordering(scope_files, yield_topology, deadline_propagation)

    # --- Rung classification (0 = time-blind, 1 = time-aware, 2 = time-arbitrating) ---
    host_site_count = int(dr.get("host_site_count", 0) or 0)
    classification = stance["dispatch_classification"]
    runtime_stance = stance["runtime_stance"]
    bounded_file_share = budget["bounded_file_share"]
    verb_file_share = round(verb_files / n_files, 4) if n_files else 0.0

    dp_counts = deadline_propagation.get("counts", {}) if isinstance(deadline_propagation, dict) else {}
    dp_carried = int(dp_counts.get("carried", 0) or 0)
    dp_recreated = int(dp_counts.get("re-created", 0) or 0)
    tb_grade = str(time_blindness_grade or "")

    rung_evidence: list[str] = []
    if classification in {"host", "mixed"} and host_site_count > 0:
        rung = RUNG_TIME_ARBITRATING
        rung_evidence.append(f"dispatch_role={classification} ({runtime_stance})")
        if stance["host_components"]:
            rung_evidence.append(f"host_components={', '.join(stance['host_components'][:5])}")
        if bounded_file_share > 0.0:
            rung_evidence.append(f"bounded_file_share={bounded_file_share:.1%}")
    else:
        aware_reasons: list[str] = []
        if bounded_file_share > 0.0:
            aware_reasons.append(f"scarcity_bounds in {bounded_file_share:.1%} of production files")
        if verb_file_share > 0.0:
            aware_reasons.append(f"temporal_verbs in {verb_file_share:.1%} of production files")
        if dp_carried > 0 or dp_recreated > 0:
            aware_reasons.append("deadline propagation active on entry points")
        if stance["delegated_runtimes"]:
            aware_reasons.append(f"delegates to {', '.join(stance['delegated_runtimes'][:5])}")
        elif runtime_stance in {"delegated", "reactive", "mixed_delegated", "mixed_reactive"}:
            aware_reasons.append(f"runtime_stance={runtime_stance}")
        if tb_grade in {"bounded", "partial", "edge-aware", "blind (runtime defaults unread)"}:
            aware_reasons.append(f"time_blindness_grade={tb_grade}")

        if aware_reasons:
            rung = RUNG_TIME_AWARE
            rung_evidence.extend(aware_reasons)
        else:
            rung = RUNG_TIME_BLIND
            rung_evidence.append(
                "no executive, scarcity bounds, temporal verbs, deadline propagation, or runtime delegation detected"
            )

    card: dict[str, Any] = {
        "rung": rung,
        "rung_number": RUNG_NUMBERS[rung],
        "rung_evidence": rung_evidence,
        "stance": stance,
        "dominant_shape": dominant_shape,
        "shape_mixture": shape_mixture,
        "shape_file_shares": shape_file_shares,
        "budget": budget,
        "preference_ordering": preference_ordering,
        "temporal_verb_file_share": verb_file_share,
        "used_test_fallback": used_test_fallback,
        "caveats": [stance["delegation_caveat"], STATIC_CLOCK_CARD_CAVEAT],
    }
    if tb_grade:
        card["time_blindness_grade"] = tb_grade
    return card


def render_clock_card_markdown(card: dict[str, Any]) -> list[str]:
    """Render the Clock Card as a deterministic markdown section for the architecture brief."""
    if not isinstance(card, dict) or not card.get("rung"):
        return []

    stance = card.get("stance") or {}
    mixture = card.get("shape_mixture") or {}
    budget = card.get("budget") or {}
    prefs = card.get("preference_ordering") or {}

    lines: list[str] = []
    lines.append("## 4.7 TIME ARCHITECTURE (THE CLOCK CARD)")
    lines.append(
        "> Per-repo temporal profile (#11525, epic #11518). Every metric below is a ratio or a "
        "syntactic bound, never a raw site count. Architectural description only — not a risk score."
    )
    lines.append("")
    lines.append("| Dimension | Reading |")
    lines.append("|---|---|")
    evidence_str = "; ".join(card.get("rung_evidence") or [])
    lines.append(f"| **Rung** | `{card['rung']}` (rung {card.get('rung_number', 0)}) — {evidence_str} |")

    stance_label = stance.get("label", "neither")
    runtimes = stance.get("delegated_runtimes") or []
    hosts = stance.get("host_components") or []
    stance_detail_parts: list[str] = [f"`{stance_label}`"]
    if hosts:
        stance_detail_parts.append(f"host components: {', '.join(f'`{h}`' for h in hosts[:5])}")
    if runtimes:
        stance_detail_parts.append(f"delegates to: {', '.join(f'`{r}`' for r in runtimes[:5])}")
    lines.append(f"| **Stance** | {' · '.join(stance_detail_parts)} |")

    if card.get("dominant_shape") == "none":
        lines.append("| **Shape Mixture** | `none` (no temporal shape signals detected) |")
    else:
        non_zero = [
            f"{shape} {round(100.0 * float(mixture.get(shape, 0.0)), 1)}%"
            for shape in SHAPE_NAMES
            if float(mixture.get(shape, 0.0)) > 0.0
        ]
        lines.append(f"| **Shape Mixture** | **{card.get('dominant_shape')}** ({', '.join(non_zero)}) |")

    if card.get("time_blindness_grade"):
        lines.append(f"| **Time-Blindness Grade** | `{card['time_blindness_grade']}` |")
    lines.append(
        f"| **Bounded File Share** | {round(100.0 * float(budget.get('bounded_file_share', 0.0)), 1)}% of production files |"
    )
    lines.append("")

    by_kind = budget.get("by_kind") or {}
    if by_kind:
        lines.append("### The Budget (What This System Rations)")
        lines.append("| Kind | File Share | Symbolic Share | Sample Bounds |")
        lines.append("|---|---|---|---|")
        for kind, info in sorted(by_kind.items()):
            fshare = f"{round(100.0 * float(info.get('file_share', 0.0)), 1)}%"
            sshare = f"{round(100.0 * float(info.get('symbolic_share', 0.0)), 1)}%"
            ex_parts = []
            for ex in (info.get("examples") or [])[:4]:
                unit = f" {ex['unit']}" if ex.get("unit") else ""
                ex_parts.append(f"`{ex['construct']}={ex['literal']}{unit}`")
            lines.append(f"| `{kind}` | {fshare} | {sshare} | {', '.join(ex_parts) or '—'} |")
        lines.append("")

    lines.append("### Preference Ordering (Unscored)")
    inside_locks = prefs.get("inside_locks") or []
    carries_retries = prefs.get("carries_retries") or []
    no_timeout = prefs.get("no_timeout") or []

    lock_items = [f"`{i['file']}`:{i['function']}" if i.get("function") else f"`{i['file']}`" for i in inside_locks[:6]]
    retry_items = [f"`{i['file']}:{i['line']}` ({i['construct']}={i['literal']})" for i in carries_retries[:6]]
    nt_items = [f"`{i['file']}`:{i['function']}" if i.get("function") else f"`{i['file']}`" for i in no_timeout[:6]]
    lines.append(
        f"- **Inside locks (treated as precious):** {', '.join(lock_items) if lock_items else 'none detected'}"
    )
    lines.append(
        f"- **Carries retries (expected to fail):** {', '.join(retry_items) if retry_items else 'none detected'}"
    )
    lines.append(f"- **No timeout (never imagined hanging):** {', '.join(nt_items) if nt_items else 'none detected'}")
    lines.append("")

    lines.extend(f"> **Note:** {caveat}" for caveat in (card.get("caveats") or []))
    lines.append("")
    return lines
