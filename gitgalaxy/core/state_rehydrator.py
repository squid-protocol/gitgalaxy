# ==============================================================================

# galaxyscope:ignore sec_db_hooks, sec_high_risk_execution
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

# galaxyscope:ignore sec_db_hooks, sec_high_risk_execution

# galaxyscope:ignore sec_db_hooks, sec_high_risk_execution

import contextlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from gitgalaxy.core.call_resolver import decode_qualifiers
from gitgalaxy.core.fact_channels import CHANNELS
from gitgalaxy.core.unicode_paths import nfc

# #10125: the version of the per-file facts a save holds, by language (`repo_data.fact_versions`). A delta scan reads an
# unchanged file's facts from the baseline instead of its text, so a file saved at an older version is scanned again.
# Bump a language's number when extraction of a persisted per-file fact changes (import aliases and names, call or
# receiver facts); add a language the first time that happens to it. Nothing detects a missed bump.
FACT_VERSIONS: dict[str, int] = {
    "agc_assembly": 1,
    "c": 3,
    "cobol": 2,
    "cpp": 3,
    "csharp": 4,
    "embedded_python": 5,
    "go": 5,
    "groovy": 1,
    "hlasm": 2,
    "java": 4,
    "javascript": 7,
    "kotlin": 4,
    "objective-c": 1,
    "pli": 2,
    "python": 5,
    "rust": 4,
    "scala": 1,
    "typescript": 7,
}


def _stale_paths(cursor, repo_name: str, baseline_hash: str, ram_state: dict[str, dict]) -> list[str]:
    """The saved files whose facts predate `FACT_VERSIONS` (#10125). No record (an older save) is version 0."""
    saved: dict = {}
    if _has_column(cursor, "repo_data", "fact_versions"):
        row = cursor.execute(
            "SELECT fact_versions FROM repo_data WHERE repo_name = ? AND commit_hash = ?", (repo_name, baseline_hash)
        ).fetchone()
        saved = _json_dict(row[0]) if row else {}
    stale = {lang for lang, version in FACT_VERSIONS.items() if saved.get(lang) != version}
    return sorted(path for path, node in ram_state.items() if node["lang_id"] in stale)


def _json_dict(value: Any) -> dict:
    """Decode a persisted JSON-object column; NULL or malformed text -> {}."""
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        out = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return out if isinstance(out, dict) else {}


def _json_list(value: Any) -> list:
    """Decode a persisted JSON-list column (e.g. calls_out_to) back to a list.
    Tolerates already-decoded lists, NULLs and malformed text (-> [])."""
    if isinstance(value, list):
        return value
    if not value:
        return []
    try:
        out = json.loads(value)
        return out if isinstance(out, list) else []
    except (ValueError, TypeError):
        return []


def _has_table(cursor: sqlite3.Cursor, name: str) -> bool:
    """Whether the baseline DB carries `name` (#3200).

    A baseline written before a table existed is a normal state to rehydrate
    from, not a failure: the scan simply has no prior value for that channel.
    """
    return cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _has_column(cursor, table: str, column: str) -> bool:
    """Whether `table` carries `column` -- a baseline written before a column was
    added (#3250: record_data.attributes) is restored with that column as NULL."""
    return any(row[1] == column for row in cursor.execute(f"PRAGMA table_info({table})"))


def _unit_references(row) -> dict[str, Any]:
    """A synthetic unit's initializer-table uses (#9042); empty when it has none or the baseline predates them."""
    columns = row.keys()  # a sqlite3.Row: `in row` would test its values
    if "references_to" not in columns or not row["references_to"]:
        return {}
    names = _json_list(row["references_to"])
    return {
        "references_to": names,
        "references_qualifiers": decode_qualifiers(names, _json_list(row["references_qualifiers"])),
    }


def _attach_fptr_bindings(units: list, rows: list) -> None:
    """Hand each restored `fptr_binding_data` row (#9042) back to the unit that wrote it."""
    by_unit: dict[tuple[str, int], list] = {}
    for unit_name, unit_start_line, binding in rows:
        by_unit.setdefault((unit_name, unit_start_line), []).append(binding)
    for unit in units:
        key = (str(unit.get("name") or ""), int(unit.get("start_line", 0) or 0))
        if key in by_unit:
            unit["fptr_bindings"] = by_unit.pop(key)


def _raw_pre_adjustment(row, row_keys) -> dict[str, Any]:
    """The persisted raw (pre-adjustment) api / unreferenced counts as the `raw_pre_adjustment` payload
    galaxyscope snapshots on a fresh file; empty when the baseline predates the columns."""
    if "raw_arch_api" not in row_keys or "raw_state_unreferenced" not in row_keys:
        return {}
    if row["raw_arch_api"] is None or row["raw_state_unreferenced"] is None:
        return {}
    return {
        "raw_pre_adjustment": {
            "api": int(row["raw_arch_api"]),
            "unreferenced_by_name": int(row["raw_state_unreferenced"]),
        }
    }


def _restore_child_table(cursor, repo_name, baseline_hash, table, select_sql, to_payload) -> dict:
    """Restore one per-file fact channel's payload for unchanged files (#3200/#3201/#3246).

    Returns `{file_path: [payload_dict, ...]}`; a baseline predating `table` yields
    `{}`. `select_sql` aliases the file path AS `_fp`, aliases every other column to
    the extractor's own payload key names, and takes `(repo_name, baseline_hash)`.
    See `gitgalaxy/core/how_to_add_a_fact_channel.md`.
    """
    by_file: dict[str, list] = {}
    if _has_table(cursor, table):
        for r in cursor.execute(select_sql, (repo_name, baseline_hash)):
            by_file.setdefault(r["_fp"], []).append(to_payload(r))
    return by_file


def _json_import_set(value: Any) -> set:
    """Decode a persisted raw_imports column back to a set. Entries can be import
    strings or (module, alias) tuples that JSON stored as lists; restore the tuples
    (a set needs hashable members, and the resolver distinguishes the two)."""
    return {tuple(x) if isinstance(x, list) else x for x in _json_list(value)}


# galaxyscope:ignore sec_high_risk_execution
class StateRehydrator:
    """
    Restores the GitGalaxy engine's memory state from a previous SQLite audit.

    DEFENSIVE DESIGN: During a 'Delta Scan' (incremental update), it is incredibly
    inefficient to re-parse 10,000 unchanged files just to figure out how 2 modified
    files impact them. This class rehydrates the previous architectural state directly
    into RAM, allowing the engine to instantly execute dependency resolution without
    triggering the CPU-bound structural signature extractors.
    """

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)

    def load_state(self, repo_name: str, commit_hash: str | None = None) -> dict[str, Any] | None:
        """
        Rebuild the RAM dictionary from a baseline commit's state in SQLite.

        `commit_hash` selects the baseline explicitly. When it is None the method
        falls back to the most recent commit by `commit_date` (the legacy
        behavior). #2983: a single master DB can hold MANY commits of one repo in
        arbitrary historical order (the exposure-history program keys file/function
        state by `(repo_name, commit_hash)`). "Latest by commit_date" is only the
        right baseline for a DB that holds one lineage scanned forward — and even
        then commit dates are non-monotonic (rebases, clock skew, imported
        history). A longitudinal walk must therefore pass the explicit parent
        commit; if that commit isn't present we refuse rather than silently
        substituting whichever row has the newest date and producing a nonsense
        `git diff`.
        """
        # PERFORMANCE OPTIMIZATION: Fast disk-check before attempting DB connections
        if not self.db_path.exists():
            print(f"⚠️ No master DB found at {self.db_path}. Cold start required.")
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # 1. Resolve the baseline commit hash for this specific repository.
            if commit_hash is None:
                # Legacy default: newest by author date (see the non-monotonicity
                # caveat in the docstring — safe only for a single forward lineage).
                cursor.execute(
                    """
                    SELECT commit_hash FROM repo_data
                    WHERE repo_name = ?
                    ORDER BY commit_date DESC LIMIT 1
                """,
                    (repo_name,),
                )
                row = cursor.fetchone()
                if not row:
                    print(f"⚠️ No scan history found for '{repo_name}'. Full baseline required.")
                    conn.close()
                    return None
                baseline_hash = row["commit_hash"]
            else:
                # Explicit baseline: it must actually be recorded for this repo.
                # Never guess a different commit — that is exactly the silent
                # nonsense-delta #2983 exists to prevent.
                cursor.execute(
                    """
                    SELECT commit_hash FROM repo_data
                    WHERE repo_name = ? AND commit_hash = ? LIMIT 1
                """,
                    (repo_name, commit_hash),
                )
                if not cursor.fetchone():
                    print(
                        f"⚠️ Requested baseline commit '{commit_hash}' not found for "
                        f"'{repo_name}' in {self.db_path}. Refusing to substitute a "
                        "different commit — cold start / full baseline required."
                    )
                    conn.close()
                    return None
                baseline_hash = commit_hash

            print(f"🔄 Rehydrating RAM from commit: {baseline_hash}")

            # 2. Extract the structural metrics for the baseline commit
            cursor.execute(
                """
                SELECT * FROM file_data
                WHERE repo_name = ? AND commit_hash = ?
            """,
                (repo_name, baseline_hash),
            )

            file_rows = cursor.fetchall()

            # #3220: Reconstruct the FULL risk_vector / hit_vector from the persisted
            # columns by INVERTING the recorder's own write. RecordKeeper writes
            # risk_vector -> risk_<name> columns (RISK_SCHEMA order) and hit_vector ->
            # SHORT_KEY_MAP-renamed columns (SIGNAL_SCHEMA order); we read those same
            # maps from the recorder so the inversion can never drift from the write.
            # Without this, rehydrated (unchanged) files came back with hit_vector=[]
            # and no risk_vector, so they could not be re-persisted or re-audited like
            # a full scan -- the root of the incremental/full divergence.
            risk_cols: list[str] = []
            hit_cols: list[str] = []
            signal_names: list[str] = []
            try:
                from gitgalaxy.recorders.record_keeper import RecordKeeper

                _rk = RecordKeeper()
                signal_names = list(_rk.SIGNAL_SCHEMA)
                risk_cols = [f"risk_{r.replace('-', '_')}" for r in _rk.RISK_SCHEMA]
                hit_cols = [_rk.SHORT_KEY_MAP.get(h, h) for h in _rk.SIGNAL_SCHEMA]
            except Exception as schema_err:
                # Never let vector reconstruction take down rehydration: fall back to
                # the pre-#3220 lossy behaviour (empty vectors) rather than a cold start.
                print(f"⚠️ Vector schema unavailable, rehydrating without risk/hit vectors: {schema_err}")

            # 3. Rebuild the orchestrator's `ram_cache` dictionary format
            ram_state = {}
            for f in file_rows:
                rel_path = f["file_path"]
                row_keys = f.keys()

                # #3220: full-fidelity vectors (see the schema inversion above).
                risk_vector = [float(f[c]) if c in row_keys and f[c] is not None else 0.0 for c in risk_cols]
                hit_vector = [int(f[c]) if c in row_keys and f[c] is not None else 0 for c in hit_cols]
                # #3220: `equations` is the raw signal-count dict the SignalProcessor
                # consumes (galaxyscope passes meta["equations"] as calculate_risk_vector's
                # raw_signals). It is the exact inverse of hit_vector, so reconstruct it
                # here -- without it, _calculate_risk_exposures recomputes every unchanged
                # file's risk vector from an empty signal dict (all-zero drift).
                equations = dict(zip(signal_names, hit_vector, strict=True))
                # #3220: the proximity-mitigation tally re-weights cognitive_load /
                # safety_score / state_flux in the score layer (_proximity_tally ->
                # _weighted). Restore it from the persisted JSON so the rehydrated file's
                # recomputed risk vector matches a full scan exactly.
                mitigation_telemetry: dict[str, Any] = {}
                if "mitigation_telemetry" in row_keys and f["mitigation_telemetry"]:
                    try:
                        mitigation_telemetry = json.loads(f["mitigation_telemetry"])
                    except (ValueError, TypeError):
                        mitigation_telemetry = {}

                # DEFENSIVE DESIGN: Schema Drift Protection.
                # If an older database lacks the 'silo_risk' column, safely default to 0.0
                safe_silo_risk = f["silo_risk"] if "silo_risk" in row_keys else 0.0

                # DEFENSIVE DESIGN: We must perfectly reconstruct the dictionary schema
                # expected by `galaxyscope.py` so the Orchestrator can execute its
                # downstream graph recalculation without throwing KeyError exceptions.
                ram_state[rel_path] = {
                    "path": rel_path,
                    "lang_id": f["language"],
                    "total_loc": f["total_loc"],
                    "coding_loc": f["coding_loc"],
                    # #2625: same Schema Drift Protection as silo_risk above. Before
                    # doc_loc was persisted, rehydrated (unchanged) files silently
                    # reported "Documentation LOC: 0" on every incremental scan
                    # because this reconstruction had no column to read it from.
                    "doc_loc": f["doc_loc"] if "doc_loc" in row_keys else 0,
                    "file_impact": float(f["structural_mass"]),
                    "control_flow_ratio": float(f["control_flow_ratio"]),
                    # #3220: restore the file's raw import strings so the delta graph
                    # resolver rebuilds every edge FROM this file (popularity/pagerank/
                    # api_exposure of imported files depend on it). Persisted as JSON.
                    "raw_imports": _json_import_set(f["raw_imports"]) if "raw_imports" in row_keys else set(),
                    # #3313 step 3: the file's raw idiom-wrapper facts, so an unchanged
                    # file's wrappers and call sites still take part in the repo-wide
                    # resolution (wrapper_resolver) on a delta scan. NULL/absent: none.
                    "wrapper_facts": (
                        json.loads(f["wrapper_facts"]) if "wrapper_facts" in row_keys and f["wrapper_facts"] else None
                    ),
                    # #3660: the file's declared top-level names, so an unchanged
                    # file's properties still resolve declaration imports on a delta.
                    "declared_names": (
                        json.loads(f["declared_names"]) if "declared_names" in row_keys and f["declared_names"] else []
                    ),
                    # #3813: how the file's bytes were decoded, so an unchanged file keeps
                    # its source_encoding / source_decode across a delta. NULL on a DB that
                    # predates the columns: unknown, not a guess.
                    "source_encoding": f["source_encoding"] if "source_encoding" in row_keys else None,
                    "source_decode": f["source_decode"] if "source_decode" in row_keys else None,
                    # #3788: the file's namespace-import aliases, so an unchanged file's `ns.f()`
                    # calls still resolve on a delta scan. NULL/absent: none.
                    "namespace_imports": (
                        json.loads(f["namespace_imports"])
                        if "namespace_imports" in row_keys and f["namespace_imports"]
                        else {}
                    ),
                    # #4265: library-qualified COPY members, so a delta scan resolves them the same way.
                    "import_libraries": (
                        json.loads(f["import_libraries"])
                        if "import_libraries" in row_keys and f["import_libraries"]
                        else {}
                    ),
                    "risk_vector": risk_vector,
                    "hit_vector": hit_vector,
                    "equations": equations,
                    # #2536: the raw extraction counts BEFORE the Contextual Baseline Fix. The delta's
                    # _calculate_risk_exposures snapshots equations itself, but a rehydrated file's
                    # equations are already the adjusted values, so without this the raw_arch_api /
                    # raw_state_unreferenced columns of every unchanged file read the adjusted counts.
                    **_raw_pre_adjustment(f, row_keys),
                    "mitigation_telemetry": mitigation_telemetry,
                    # #3220: seed metadata with the persisted documentation shield.
                    # _calculate_risk_exposures keeps an existing "metadata" dict (only
                    # adds folder_dominant_lang), so doc_umbrella survives to
                    # _calc_documentation. ghost_meta.get("doc_umbrella", 0.0) otherwise
                    # defaulted to 0.0 on every rehydrated file.
                    "metadata": {
                        "doc_umbrella": (
                            float(f["doc_umbrella"])
                            if "doc_umbrella" in row_keys and f["doc_umbrella"] is not None
                            else 0.0
                        ),
                        # the detector-time parent classes (persisted as a comma-joined string); the
                        # recorder reads them back out of the metadata the score layer reuses
                        **(
                            {"parent_entity": f["parent_entity"]}
                            if "parent_entity" in row_keys and f["parent_entity"]
                            else {}
                        ),
                    },
                    # #3220: a rehydrated file's language identity was already
                    # confidently locked in the baseline scan. _calculate_risk_exposures
                    # rebuilds telemetry from meta["lock_tier"]/["source_proof"], and the
                    # statistical auditor drops a file whose tier defaults to 4 UNLESS it
                    # has named structure -- so zero-structure config/data files (.yaml,
                    # .txt, extensionless scripts) were banished. Restore a confident lock
                    # (these are NOT persisted columns, so row parity is unaffected).
                    "lock_tier": 1,
                    "source_proof": "Rehydrated Baseline Lock",
                    # #4483: this file SURVIVED the baseline scan's audit (it has a file_data
                    # row). The persisted hit/risk vectors are the post-sanitisation values
                    # (SARIF_IGNORED_PATHS zeroes them after the audit), so re-judging the file
                    # here reads a zero-signal row as a data dump and drops it. The statistical
                    # auditor passes a rehydrated file through instead of re-auditing it.
                    "rehydrated": True,
                    "intensity": 1.0,
                    "telemetry": {
                        "popularity": f["popularity"],
                        "ownership": f["author"],
                        "author_distribution": safe_silo_risk,
                    },
                    # Schema Drift Protection (same pattern as silo_risk/doc_loc above).
                    # total_upstream/total_downstream are TRANSITIVE reach counts computed
                    # at scan time (security_auditor.reach_counts) and written only to the
                    # JSON audit -- they were never persisted as file_data columns. An
                    # unguarded f["total_downstream"] therefore raises IndexError on every
                    # real DB, which the broad except below swallowed, silently dropping
                    # EVERY delta scan back to a full scan. Recomputed by the ripple.
                    "dependency_network": {
                        "total_downstream": f["total_downstream"] if "total_downstream" in row_keys else 0,
                        "total_upstream": f["total_upstream"] if "total_upstream" in row_keys else 0,
                    },
                }

            # #3220: rehydrate per-file FUNCTIONS and CLASSES from function_data /
            # class_data. named_structure = len(functions)+len(classes) is what the
            # statistical auditor uses to keep an ambiguous file (extensionless helper
            # scripts especially) instead of banishing it to the exclusion queue, and
            # function_count/class_count + the func-derived risk aggregation read these
            # lists directly. Without them, ~254 unchanged files were dropped and every
            # file's function/class counts read 0. function_data uses the same hit-column
            # names as file_data, so per-function hit_vector inverts identically.
            try:
                class_name_by_id: dict[int, str] = {}
                for c in cursor.execute(
                    "SELECT cd.id AS _cid, cd.class_name FROM class_data cd "
                    "JOIN file_data fd ON cd.file_id = fd.id "
                    "WHERE fd.repo_name = ? AND fd.commit_hash = ?",
                    (repo_name, baseline_hash),
                ):
                    class_name_by_id[c["_cid"]] = c["class_name"]

                funcs_by_file: dict[str, list] = {}
                for r in cursor.execute(
                    "SELECT fd.file_path AS _fp, fn.* FROM function_data fn "
                    "JOIN file_data fd ON fn.file_id = fd.id "
                    "WHERE fd.repo_name = ? AND fd.commit_hash = ?",
                    (repo_name, baseline_hash),
                ):
                    rk = r.keys()
                    fn = {
                        "name": r["func_name"],
                        "archetype": r["func_archetype"] if "func_archetype" in rk else None,
                        "parent_class_name": (
                            class_name_by_id.get(r["parent_class_id"])
                            if "parent_class_id" in rk and r["parent_class_id"] is not None
                            else None
                        ),
                        "is_public": bool(r["is_public"]) if "is_public" in rk else True,
                        "is_documented": bool(r["is_documented"]) if "is_documented" in rk else False,
                        "has_header_comment": bool(r["has_header_comment"]) if "has_header_comment" in rk else False,
                        "is_unreferenced": bool(r["is_unreferenced"]) if "is_unreferenced" in rk else False,
                        "reached_by": r["reached_by"] if "reached_by" in rk else None,
                        "is_interruptible": bool(r["is_interruptible"]) if "is_interruptible" in rk else False,
                        "in_critical_section": bool(r["in_critical_section"]) if "in_critical_section" in rk else False,
                        "lock_scope_info": (
                            _json_dict(r["lock_scope_info"])
                            if "lock_scope_info" in rk and r["lock_scope_info"] is not None
                            else None
                        ),
                        "has_blocking_sleep": (
                            bool(r["has_blocking_sleep"])
                            if "has_blocking_sleep" in rk and r["has_blocking_sleep"] is not None
                            else None
                        ),
                        "deadline_status": r["deadline_status"] if "deadline_status" in rk else None,
                        "deadline_frontier_depth": (
                            int(r["deadline_frontier_depth"])
                            if "deadline_frontier_depth" in rk and r["deadline_frontier_depth"] is not None
                            else None
                        ),
                        "deadline_info": (
                            _json_dict(r["deadline_info"])
                            if "deadline_info" in rk and r["deadline_info"] is not None
                            else None
                        ),
                        # calls_out_to is persisted as a JSON string but consumed as a
                        # list (network_risk_sensor's test-coverage mapping iterates it);
                        # decode it so risk_verification's coverage graph resolves.
                        "calls_out_to": _json_list(r["calls_out_to"]) if "calls_out_to" in rk else [],
                        # #3328/#3329: the call resolver keys functions by start line
                        # and reads the per-callee receiver chains.
                        "calls_out_qualifiers": decode_qualifiers(
                            _json_list(r["calls_out_to"]) if "calls_out_to" in rk else [],
                            _json_list(r["calls_out_qualifiers"]) if "calls_out_qualifiers" in rk else None,
                        ),
                        # the decorators applied to it (the resolver's kind='decorator' edges)
                        "decorated_by": _json_list(r["decorated_by"]) if "decorated_by" in rk else [],
                        "decorated_by_qualifiers": decode_qualifiers(
                            _json_list(r["decorated_by"]) if "decorated_by" in rk else [],
                            _json_list(r["decorated_by_qualifiers"]) if "decorated_by_qualifiers" in rk else None,
                        ),
                        # function names used as values (the resolver's kind='reference' edges)
                        "references_to": _json_list(r["references_to"]) if "references_to" in rk else [],
                        "references_qualifiers": decode_qualifiers(
                            _json_list(r["references_to"]) if "references_to" in rk else [],
                            _json_list(r["references_qualifiers"]) if "references_qualifiers" in rk else None,
                        ),
                        # the receiver -> class map the resolver's `typed` step reads
                        "calls_out_receiver_types": _json_dict(r["calls_out_receiver_types"])
                        if "calls_out_receiver_types" in rk
                        else {},
                        # #3835: callee -> call-site argument counts (java overload choice)
                        "calls_out_arities": _json_dict(r["calls_out_arities"]) if "calls_out_arities" in rk else {},
                        # #8161 (J1): call-site argument types and declared parameter types (java overloads)
                        "calls_out_arg_types": _json_dict(r["calls_out_arg_types"])
                        if "calls_out_arg_types" in rk
                        else {},
                        "param_types": _json_list(r["param_types"])
                        if "param_types" in rk and r["param_types"] is not None
                        else None,
                        # #8161 (P5): [fewest, most] arguments (C++ defaults / variadics), None where it is the count
                        "arity_range": _json_list(r["arity_range"])
                        if "arity_range" in rk and r["arity_range"]
                        else None,
                        # #8161 (P3): constructions the text does not write as a call (kind='ctor')
                        "ctor_forms": _json_dict(r["ctor_forms"]) if "ctor_forms" in rk else {},
                        # #8161 (Y2): attribute names read off self / cls (property getters among them)
                        "property_reads": _json_list(r["property_reads"]) if "property_reads" in rk else [],
                        # #8161 (X5): renamed imports a bare call uses
                        "calls_out_renames": _json_dict(r["calls_out_renames"]) if "calls_out_renames" in rk else {},
                        # Cross-function return type & chained call-expression receivers
                        "return_type": r["return_type"] if "return_type" in rk else None,
                        "calls_out_expr_chains": _json_dict(r["calls_out_expr_chains"])
                        if "calls_out_expr_chains" in rk
                        else {},
                        "calls_out_call_assigns": _json_dict(r["calls_out_call_assigns"])
                        if "calls_out_call_assigns" in rk
                        else {},
                        "start_line": int(r["start_line"] or 0) if "start_line" in rk else 0,
                        # with start_line, the caller's span the resolver uses to prefer
                        # a function nested inside it over a same-named one elsewhere
                        "loc": int(r["loc"] or 0) if "loc" in rk else 0,
                        # #3362: COBOL GO TO targets, re-resolved on a delta scan.
                        "transfers_to": _json_list(r["transfers_to"]) if "transfers_to" in rk else [],
                        # #11876: C/C++ per-function macro uses and conditional guards
                        "macros_used": _json_list(r["macros_used"]) if "macros_used" in rk else [],
                        "macro_guards": _json_list(r["macro_guards"]) if "macro_guards" in rk else [],
                        # engine stores the complexity/branch metric under "branch"
                        # (signal_processor reads func["branch"] for z-scores + archetype).
                        "branch": r["complexity"] if "complexity" in rk and r["complexity"] is not None else 0,
                        # PER-FUNCTION hit_vector is a DICT keyed by SIGNAL_SCHEMA NAME
                        # (network_risk_sensor / signal_processor do hv.get("test"),
                        # hv.get("decorators"), hv.get("branch") ...), NOT by the persisted
                        # column name and NOT a list like the file-level hit_vector. The
                        # value comes from the SHORT_KEY_MAP-renamed column function_data
                        # stores. Keying by column name (struct_branch/def_test) made every
                        # hv.get(<signal>) miss -> zeroed density features -> wrong function
                        # archetype -> cognitive_load/safety_score/state_flux drift.
                        "hit_vector": {
                            signal_names[i]: int(r[hit_cols[i]])
                            for i in range(len(signal_names))
                            if hit_cols[i] in rk and r[hit_cols[i]] is not None
                        },
                    }
                    # Carry every persisted per-function column through unchanged too, so
                    # any consumer key we did not alias above still resolves (loc, args,
                    # complexity, usage_status, keyword_density, docstring, calls_out_to,
                    # func_z_score, token_mass, branch/struct_* ...).
                    for k in rk:
                        if k not in ("_fp", "id", "file_id", "parent_class_id") and k not in fn:
                            fn[k] = r[k]
                    funcs_by_file.setdefault(r["_fp"], []).append(fn)

                classes_by_file: dict[str, list] = {}
                for r in cursor.execute(
                    "SELECT fd.file_path AS _fp, cd.* FROM class_data cd "
                    "JOIN file_data fd ON cd.file_id = fd.id "
                    "WHERE fd.repo_name = ? AND fd.commit_hash = ?",
                    (repo_name, baseline_hash),
                ):
                    rk = r.keys()
                    cl = {"name": r["class_name"]}
                    for k in rk:
                        if k not in ("_fp", "id", "file_id") and k not in cl:
                            cl[k] = r[k]
                    # #3786: the resolver (and a fresh scan) carry a class's parents as
                    # `inheritance`, a list; the DB column `inheritance_parents` is its JSON.
                    try:
                        parents = json.loads(cl.pop("inheritance_parents", None) or "[]")
                    except (TypeError, ValueError):
                        parents = []
                    cl["inheritance"] = parents if isinstance(parents, list) else []
                    # #8161 (P5): member declarations' arity ranges (JSON in the DB)
                    arities = cl.pop("method_arities", None)
                    if arities:
                        with contextlib.suppress(TypeError, ValueError):
                            cl["method_arities"] = json.loads(arities)
                    classes_by_file.setdefault(r["_fp"], []).append(cl)

                # #3200/#3201/#3246: the mainframe boundary channel, restored for
                # the same reason #3220 restores raw_imports. An unchanged file is
                # never re-parsed, so without this an incremental scan drops
                # every call site, dataset binding, record layout and transaction
                # it already knew about -- the DB would end up describing only the
                # files that happened to change in the last commit. Every table is
                # optional: a baseline written before #3200/#3246/#3211-followup
                # simply has fewer of them. `resolved_path`/`dst_file_id` are
                # deliberately NOT restored for calls or transactions: resolution
                # is repo-wide and redone every scan, because a file added or
                # deleted this commit can change what an unchanged file resolves to.
                # #3383: the registered fact channels -- declared in gitgalaxy/core/fact_channels/.
                channel_rows = {
                    channel.name: _restore_child_table(
                        cursor,
                        repo_name,
                        baseline_hash,
                        channel.table,
                        channel.select_sql(cursor, _has_table, _has_column),
                        channel.to_payload,
                    )
                    for channel in CHANNELS
                }

                # The slicer's synthetic top-level buckets: callers without a
                # function_data row, restored so their calls re-resolve.
                synthetic_by_file = _restore_child_table(
                    cursor,
                    repo_name,
                    baseline_hash,
                    "synthetic_unit_data",
                    # su.*: a baseline written before a column was added still restores its other columns
                    "SELECT fd.file_path AS _fp, su.unit_name AS name, su.* "
                    "FROM synthetic_unit_data su JOIN file_data fd ON su.file_id = fd.id "
                    "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY su.id",
                    lambda r: {
                        "name": r["name"],
                        "start_line": int(r["start_line"] or 0),
                        "is_synthetic_slice": True,
                        "calls_only": bool(r["calls_only"]),
                        "calls_out_to": _json_list(r["calls_out_to"]),
                        "calls_out_qualifiers": decode_qualifiers(
                            _json_list(r["calls_out_to"]), _json_list(r["calls_out_qualifiers"])
                        ),
                        "calls_out_receiver_types": _json_dict(r["calls_out_receiver_types"]),
                        "calls_out_arities": _json_dict(r["calls_out_arities"]),
                        "transfers_to": _json_list(r["transfers_to"]),
                        **_unit_references(r),
                    },
                )

                # #9042: the field bindings, back on their units (a baseline without the table has none)
                bindings_by_file = _restore_child_table(
                    cursor,
                    repo_name,
                    baseline_hash,
                    "fptr_binding_data",
                    "SELECT fd.file_path AS _fp, b.* FROM fptr_binding_data b JOIN file_data fd ON b.file_id = fd.id "
                    "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY b.id",
                    lambda r: (
                        r["unit_name"],
                        int(r["unit_start_line"] or 0),
                        {k: r[k] for k in ("struct_type", "field", "implementation", "line")},
                    ),
                )

                for rel_path, node in ram_state.items():
                    node["functions"] = funcs_by_file.get(rel_path, []) + synthetic_by_file.get(rel_path, [])
                    _attach_fptr_bindings(node["functions"], bindings_by_file.get(rel_path, []))
                    node["classes"] = classes_by_file.get(rel_path, [])
                    for channel in CHANNELS:
                        node[channel.payload_key] = channel_rows[channel.name].get(rel_path, [])
            except sqlite3.Error as fc_err:
                print(f"⚠️ Could not rehydrate functions/classes (structure counts may drift): {fc_err}")

            # #4421: the --copy-libraries reports of the baseline (None: none were declared)
            copy_reports: dict[str, Any] = {}
            for key in ("copy_member_collisions", "copy_member_gaps"):
                raw = None
                if _has_column(cursor, "repo_data", key):
                    raw = cursor.execute(
                        f"SELECT {key} FROM repo_data WHERE repo_name = ? AND commit_hash = ?",  # noqa: S608 -- literal key
                        (repo_name, baseline_hash),
                    ).fetchone()[0]
                copy_reports[key] = _json_list(raw) if raw else None
            # The baseline's excluded artifacts (files the scan saw and left out, with the reason). A
            # delta scan re-derives the census exclusions from the tree, but a file excluded AFTER
            # dispatch (a worker bypass, the statistical auditor) is in no census: only this table
            # remembers it, and without it the delta's excluded count and totals drift from a full scan.
            excluded_artifacts: list[dict[str, Any]] = []
            if _has_table(cursor, "excluded_artifacts"):
                excluded_artifacts.extend(
                    {
                        "path": nfc(r["file_path"]),
                        "reason": r["exclusion_reason"] or "Unknown",
                        "identity_confidence": 0.0,
                        "size_bytes": int(r["size_bytes"] or 0),
                    }
                    for r in cursor.execute(
                        "SELECT file_path, exclusion_reason, size_bytes FROM excluded_artifacts "
                        "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_path, id",
                        (repo_name, baseline_hash),
                    )
                )
            stale_paths = _stale_paths(cursor, repo_name, baseline_hash, ram_state)
            conn.close()

            # #3815: a baseline written before stored paths were NFC can hold an NFD path. Key
            # it as today's scan stores it, or the delta scan reads the file as renamed.
            if not all(p.isascii() for p in ram_state):
                ram_state = {nfc(p): {**node, "path": nfc(p)} for p, node in ram_state.items()}
                stale_paths = sorted(nfc(p) for p in stale_paths)

            # Return the standardized payload
            return {
                "commit_hash": baseline_hash,
                "ram_cache": ram_state,
                "excluded_artifacts": excluded_artifacts,
                "stale_paths": stale_paths,
                **copy_reports,
            }

        except (sqlite3.Error, ValueError, TypeError, KeyError, IndexError) as e:
            # Broadened beyond sqlite3.Error: a structurally valid DB can still
            # carry row-level type confusion -- e.g. a non-numeric string in a
            # REAL column -- which raises ValueError/TypeError from the float()
            # coercions above, not sqlite3.Error. Any of these means the historical
            # state can't be trusted; fall back to a cold start the same way a
            # corrupted DB does, rather than crashing the delta-scan path.
            print(f"⚠️ Database corruption or read error at {self.db_path}: {e}")
            return None

    def load_latest_state(self, repo_name: str) -> dict[str, Any] | None:
        """Back-compat alias for `load_state(repo_name)` — the latest-by-date
        baseline. Prefer `load_state(repo_name, commit_hash=...)` with an explicit
        parent for longitudinal history walks (#2983)."""
        return self.load_state(repo_name)
