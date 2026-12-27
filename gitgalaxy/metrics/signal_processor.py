# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, llm_hooks


import logging
import math
import re
import statistics
from collections.abc import Mapping
from typing import Any, TypedDict

from gitgalaxy.core.function_population import is_population_function
from gitgalaxy.core.spatial_correlation import WEIGHTED_SIGNALS, weighted_view
from gitgalaxy.metrics import archetype_classifier
from gitgalaxy.standards import analysis_lens
from gitgalaxy.standards import analysis_lens as config
from gitgalaxy.standards.fidelity_table import FIDELITY_TABLE
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# #3078: languages whose `globals` rule is None. Their encapsulation ratio was never measured: it is
# None (NULL in the database), not the 1.0 that `1 - 0 / total` would report.
_NO_GLOBALS_RULE = frozenset(
    lang for lang, spec in LANGUAGE_DEFINITIONS.items() if spec.get("rules", {}).get("globals") is None
)

# #12095: languages where leaving the public mark off is what hides a function (zig `pub`, nim `*`). They have
# no hiding marker, so their `encapsulation` rule is None; `_calc_api_exposure` counts the unmarked functions.
_HIDDEN_BY_DEFAULT = frozenset(lang for lang, spec in LANGUAGE_DEFINITIONS.items() if spec.get("hidden_by_default"))


class DirectoryGroupData(TypedDict):
    # Without this, the int/float/List[float] mix in the literal below
    # widens to "object" under mypy, breaking the += and indexed-assignment
    # operations that follow.
    count: int
    mass: float
    risks: list[float]


# ==============================================================================
# ARCHETYPE FEATURE FILTER (#1158 dimensional guard, hoisted in #2985)
# ==============================================================================
# The K-Means archetype classifier's live feature vector is NOT one slot per
# SIGNAL_SCHEMA name: these four are dropped outright (formatting noise and two
# domain sensors that swamped the distance metric), and so is every "sec_"
# security-lens observer -- the lens re-counts signals the structural rules
# already contribute, so including them double-weights those axes.
#
# This filter is what makes appending a "sec_" name to SIGNAL_SCHEMA free: the
# vector's width is unchanged, so it still matches the pre-trained
# SCALER_MEDIANS/SCALER_IQRS/centroids and _classify_archetype's strict
# length check (which refuses to classify at all on a mismatch) keeps passing.
# Appending a NON-sec_ name widens the vector and invalidates those models.
# Hoisted out of _calculate_exposures' inline literal so the dimension test in
# tests/core_engine/test_signal_processor.py derives the width from the same
# rule the engine applies, instead of hard-coding a count that silently rots.
ARCHETYPE_EXCLUDED_SIGNALS = frozenset(
    {
        "indent_tabs",
        "indent_spaces",
        "hardware_bridge",
        "cryptography",
    }
)

# The 7 engineered features appended to the per-signal densities below.
ARCHETYPE_ENGINEERED_FEATURES = 7


def is_archetype_feature(signal_key: str) -> bool:
    """Does this SIGNAL_SCHEMA name occupy a slot in the archetype feature vector?"""
    return signal_key not in ARCHETYPE_EXCLUDED_SIGNALS and not signal_key.startswith("sec_")


# ==============================================================================
# GitGalaxy Phase 4: Signal Processor (The Structural Signature Analysis Engine)
# Strategy Protocol: Temporal Normalization & Universal Exposure
# ==============================================================================


class SignalProcessor:
    """
    The GitGalaxy Signal Processor.

    PURPOSE: Converts raw logic counts and temporal telemetry into "Exposure Vectors"
    and generates high-fidelity forensic reports identifying structural risks.

    ARCHITECTURE:
    1. Temporal Consolidation: Math formulas for Churn and Stability now live here.
    2. Two-Pass Normalization: Auto-scales Churn based on the galaxy's global maximum.
    3. Sigmoid Armor: `try/except OverflowError` guarantees survival on extreme file densities.
    4. Flexible Risk Schema: Vector indexing is dynamic, preventing offset bugs.
    """

    # ==========================================================================
    # SCHEMA BINDING (Single Source of Truth)
    # Dynamically inherited from gitgalaxy_standards_v011.py
    # ==========================================================================

    # The 60-Point Spectral Sync (Standard + Security Lens)
    SIGNAL_SCHEMA = config.RECORDING_SCHEMAS.get("SIGNAL_SCHEMA", [])

    # The 18-Point Risk Exposure Schema
    RISK_SCHEMA = config.RECORDING_SCHEMAS.get("RISK_SCHEMA", [])

    # gitgalaxy#2991: canonical new-name -> legacy risk_* mapping (display-layer
    # only; RISK_SCHEMA and every DB column/JSON key above are unchanged). Not
    # consumed by this module's own output today -- signal_processor computes
    # the risk_vector, it doesn't render it -- but bound here alongside
    # RISK_SCHEMA so it travels with the schema wherever this class is
    # imported from, rather than each renderer re-deriving it independently.
    VECTOR_NAMES = config.RECORDING_SCHEMAS.get("VECTOR_NAMES", {})

    # gitgalaxy#2994: Tier-1 declarative family map (analysis_lens.py section
    # 7b), bound here alongside RISK_SCHEMA/SIGNAL_SCHEMA so it travels with
    # the schema wherever this class is imported from. Not part of
    # RECORDING_SCHEMAS -- it's a standalone top-level constant, same pattern
    # as ENGINE_CONSTANTS/APERTURE_CONFIG below.
    SURFACE_FAMILIES = getattr(config, "SURFACE_FAMILIES", {})

    # gitgalaxy#3111/#3114: display-layer presentation roles, bound here for
    # the same travel-with-the-schema reason as SURFACE_FAMILIES above.
    OPTIONAL_VECTORS = getattr(config, "OPTIONAL_VECTORS", {})
    CONTEXT_VECTORS = getattr(config, "CONTEXT_VECTORS", {})

    def __init__(
        self,
        aperture_config: dict[str, Any] | None = None,
        parent_logger: logging.Logger | None = None,
    ):
        """Initializes the signal processing engine with forensic constants and telemetry."""
        if parent_logger:
            self.logger = parent_logger.getChild("processing")
            self.logger.setLevel(parent_logger.level)
        else:
            self.logger = logging.getLogger("processing")
            self.logger.setLevel(logging.INFO)

        self.logger.debug("Initializing Universal Exposure Framework...")
        self.config = aperture_config or {}

        # #3111: resolved once here rather than per file -- calculate_risk_vector
        # runs on every artifact in the scan.
        self.spec_alignment_enabled = bool(self.config.get(self.OPTIONAL_VECTORS.get("spec_match", ""), False))

        # ======================================================================
        # 🧠 FETCH PRE-TRAINED INFERENCE MODELS (Global & Local)
        # ======================================================================
        # ---> NEW (DYNAMIC) <---
        inference_model = getattr(config, "GENERAL_FILE_INFERENCE_MODEL", {})
        self.SCALER_MEDIANS = inference_model.get("SCALER_MEDIANS", [0.0] * 100)  # Safe fallback size
        self.SCALER_IQRS = inference_model.get("SCALER_IQRS", [1.0] * 100)

        # Dynamically grab whichever ARCHETYPES_K key exists (e.g. ARCHETYPES_K9)
        arch_key = next((k for k in inference_model if k.startswith("ARCHETYPES_K")), None)
        self.GLOBAL_ARCHETYPES = inference_model.get(arch_key, {}) if arch_key else {}

        # #1157 width guard: how many classifications were refused because the live
        # vector's width did not match the trained centroids, and whether that has
        # already been reported once (one WARNING per instance, not one per file).
        self.archetype_width_mismatches = 0
        self._width_mismatch_reported = False

        # Fetch Structural Constants
        physics = getattr(config, "ENGINE_CONSTANTS", {})
        self.WEIGHT_RISK = physics.get("WEIGHT_RISK", 2.5)
        self.WEIGHT_DEFENSE = physics.get("WEIGHT_DEFENSE", 1.0)
        # Per-language scoring constants (#2716 / #2718): Irc/Ot come from the
        # language-strictness table, the per-signal Fidelity Coefficient from the
        # corpus-generated fidelity table. See _language_constants().
        self.FIDELITY_SIGNALS = ("safety", "test", "doc", "ownership")
        self.MASSIVE_FILE_THRESHOLD = physics.get("MASSIVE_FILE_THRESHOLD", 300)
        self.TESTING_RISK_FLOOR = physics.get("TESTING_RISK_FLOOR", 15.0)
        # Evidence-mass floor (#2655) -- see _mass_loc().
        self.EVIDENCE_MASS_FLOOR = float(physics.get("EVIDENCE_MASS_FLOOR", 50))

        # Fetch Path Modifiers & Asset Masks
        self.path_modifiers = getattr(config, "PATH_MODIFIERS", {})
        self.asset_masks = getattr(config, "ASSET_MASKS", {})
        self.risk_tuning = getattr(config, "RISK_EQUATION_TUNING", {})
        self.is_paranoid = self.config.get("PARANOID_MODE", False)

        # ======================================================================
        # THE CONTEXT VS. ENTITY MATRIX (Domain Ontologies)
        # ======================================================================
        # We now fetch this dynamically from gitgalaxy_standards_v1.py instead of hardcoding it!
        security_profiles = getattr(config, "LANGUAGE_SECURITY_PROFILES", {})
        self.ECOSYSTEMS = security_profiles.get("ECOSYSTEMS", {})

        # Fetch ECOSYSTEM_MISMATCH_WEIGHTS dynamically, with a fallback to the hardcoded dictionary
        self.ECOSYSTEM_MISMATCH_WEIGHTS = security_profiles.get(
            "ECOSYSTEM_MISMATCH_WEIGHTS",
            {
                "systems_in_web": {
                    "memory": 5.0,
                },  # C code hiding in a JS app = Trojan
                "web_in_systems": {"state_mutation": 3.0},  # JS embedded in C firmware = Bizarre architecture
            },
        )

        self.logger.info("Signal Processor Online | Context-Aware Risk Schema & ML Archetypes loaded.")

    def _classify_archetype(
        self, scaled_vector: list[float], archetypes_dict: dict[str, list[float]]
    ) -> tuple[str, float, dict[str, float]]:
        """
        Dynamically calculates the Euclidean Distance for any provided K-Means dictionary.
        Returns: Best Match Name, Minimum Distance (Drift), Full Feature Fingerprint.
        """
        fingerprint: dict[str, float] = {}
        best_match = "Unknown Archetype"
        min_dist = float("inf")

        if not archetypes_dict:
            return best_match, 0.0, fingerprint

        # #1157: a vector of a different width than the model was trained on cannot be
        # compared meaningfully (a truncated comparison yields a confidently wrong label).
        # Check every centroid once, before any distance is computed, and refuse to classify.
        live_width = len(scaled_vector)
        trained_widths = {len(centroid) for centroid in archetypes_dict.values()}
        if trained_widths != {live_width}:
            self.archetype_width_mismatches += 1
            if not self._width_mismatch_reported:
                self._width_mismatch_reported = True
                self.logger.warning(
                    "Archetype width mismatch (#1157): live feature vector has %d values but the "
                    "trained centroids have width(s) %s; the vector was not classified (labelled "
                    "Unclassified). Further refusals are counted silently in "
                    "SignalProcessor.archetype_width_mismatches.",
                    live_width,
                    ", ".join(str(w) for w in sorted(trained_widths)),
                )
            return "Unclassified", 0.0, {}

        for arch_name, centroid_vector in archetypes_dict.items():
            dist_sq = 0.0
            for live_value, centroid_value in zip(scaled_vector, centroid_vector, strict=True):
                dist_sq += (live_value - centroid_value) ** 2

            distance = math.sqrt(dist_sq)
            fingerprint[arch_name] = round(distance, 3)

            if distance < min_dist:
                min_dist = distance
                best_match = arch_name

        return best_match, round(min_dist, 3), fingerprint

    def _get_context_multipliers(self, file_lang: str, folder_lang: str) -> dict[str, float]:
        """
        Calculates risk multipliers by comparing an asset's language to its directory environment.
        Detects architectural boundary violations and embedded payloads (e.g., C code in a JS directory).

        Native-context files (file ecosystem matches the folder's dominant ecosystem) get neutral
        (1.0) multipliers -- NATIVE_WEIGHTS baselines are intentionally not applied here (#1053):
        they'd re-score every file in the corpus rather than just flagging real anomalies. Only a
        genuine ecosystem mismatch (e.g. C hiding in a JS directory) returns a penalty.
        """
        # Default multipliers if no specific context rules apply. Only keys with a
        # downstream consumer are returned: `memory` (-> _calc_safety attack_hits) and
        # `state_mutation` (-> _calc_state_flux via mp_map). An `injection` key was
        # dropped in #3099 -- ECOSYSTEM_MISMATCH_WEIGHTS never set it and there is no
        # injection consumer here; per #3022/#1020 injection is a structural signal, not
        # a scorable risk we amplify.
        multipliers = {"memory": 1.0, "state_mutation": 1.0}

        file_lang = file_lang.lower()
        folder_lang = folder_lang.lower() if folder_lang else file_lang

        # Determine the ecosystem of the specific File
        file_eco = "backend"  # Default fallback
        for eco, langs in self.ECOSYSTEMS.items():
            if file_lang in langs:
                file_eco = eco
                break

        # Determine the ecosystem of the surrounding Folder
        folder_eco = "backend"
        for eco, langs in self.ECOSYSTEMS.items():
            if folder_lang in langs:
                folder_eco = eco
                break

        # SCENARIO 1: The Entity matches the Context (Native) -- no penalty
        if file_eco == folder_eco:
            return multipliers

        # SCENARIO 2: The Entity is an Alien (Context Mismatch)
        alien_key = f"{file_eco}_in_{folder_eco}"
        alien_penalties = self.ECOSYSTEM_MISMATCH_WEIGHTS.get(alien_key, {})

        if alien_penalties:
            self.logger.debug(
                f"🚨 CONTEXTUAL MISMATCH DETECTED: {file_lang} asset embedded in a {folder_eco} domain. Applying out-of-bounds security penalties: {alien_penalties}"
            )
            multipliers.update(alien_penalties)

        return multipliers

    def _calculate_silo_risk(self, authors: dict) -> float:
        """
        Calculates the Authorship Centralization risk of a file.
        100% = A single developer wrote the entire file (High Centralization).
        0% = Perfectly distributed across multiple developers (Low Centralization).
        """
        if not authors:
            return 0.0

        total_commits = sum(authors.values())
        if total_commits == 0:
            return 0.0

        dominant_commits = max(authors.values())
        ownership_ratio = dominant_commits / total_commits

        return round(ownership_ratio * 100.0, 1)

    def calculate_risk_vector(
        self,
        meta: dict[str, Any],
        raw_signals: dict[str, int],
        umbrella_bonus: float = 0.0,
    ) -> dict[str, Any]:
        """Calculates risk exposure, temporal analysis, and per-file structural impact."""
        rel_path = meta.get("path", "unknown")
        loc = 1  # Safe fallback for the except block

        try:
            try:
                loc = max(int(meta.get("coding_loc", 1)), 1)
            except (ValueError, TypeError):
                loc = 1

            try:
                total_loc = max(int(meta.get("total_loc", loc)), 1)
            except (ValueError, TypeError):
                total_loc = loc

            lang_id = meta.get("lang_id", "undeterminable")

            import os

            filename = os.path.basename(rel_path).lower()
            ext = f".{filename.split('.')[-1]}" if "." in filename else ""
            ghost_meta = meta.get("metadata", {})

            # #4126: the text-spoof check that stood here (an inert extension whose content was
            # detected as an executable language) could not fire -- language detection never yields
            # that pair (a script named .txt/.log/.md comes out `.undeterminable`). Disguised
            # executables are now caught on the denied-extension path in galaxyscope's worker, by
            # security_lens.detect_disguised_executable(). sec_extension_mismatch keeps its slot.

            # ==================================================================
            # CRITICAL SECRETS EXPOSURE OVERRIDE
            # Treat exposed keyfiles as structural vulnerabilities, skipping math
            # ==================================================================
            aperture_cfg = getattr(config, "APERTURE_CONFIG", {})
            secrets_exts = aperture_cfg.get("SECRETS_EXTENSIONS", set())
            secrets_exact = aperture_cfg.get("SECRETS_EXACT", set())
            # #374: aperture.py always writes the key "reason" (e.g. "CRITICAL
            # LEAK (Exposed Secret: '...')" for the exact case this override
            # exists for), never "aperture_reason" -- confirmed via aperture.py:151.
            aperture_reason = ghost_meta.get("reason", "") or ""

            is_critical_leak = "CRITICAL LEAK" in aperture_reason or ext in secrets_exts or filename in secrets_exact

            if is_critical_leak:
                temporal_data = meta.get("temporal_telemetry", {})
                _, raw_churn_freq = self._calc_raw_temporal_signals(temporal_data)
                authors_map = meta.get("authors", {})

                dominant_author = (
                    max(authors_map, key=authors_map.get)
                    if authors_map
                    else ghost_meta.get("ownership", "Unknown Architect")
                )

                # 1. Base array of zeroes
                blanket_risk_vector = [0.0] * len(self.RISK_SCHEMA)

                # 2. Spike Hardcoded Secrets Exposure to Maximum
                if "secrets_risk" in self.RISK_SCHEMA:
                    secrets_idx = self.RISK_SCHEMA.index("secrets_risk")
                    blanket_risk_vector[secrets_idx] = 100.0

                # 3. Retain Churn so we know if the secret is actively being modified
                if "churn" in self.RISK_SCHEMA:
                    churn_idx = self.RISK_SCHEMA.index("churn")
                    blanket_risk_vector[churn_idx] = min(raw_churn_freq * 10, 100.0)

                return {
                    "risk_vector": blanket_risk_vector,
                    "hit_vector": [0] * len(self.SIGNAL_SCHEMA),
                    "file_impact": 150.0,  # <-- FIX: Restored the 150.0 mass spike for critical leaks
                    "telemetry": {
                        "archetype": getattr(config, "STATIC_ARCHETYPES", {}).get(
                            "quarantine", "Static: Critical Contraband Leak"
                        ),
                        "control_flow_ratio": 0.0,
                        "ownership_entropy": 0.0,
                        # temporal-crucible#29: Hassan change entropy (HCM1_LD_30), from the chronometer.
                        "change_entropy": float(meta.get("temporal_telemetry", {}).get("change_entropy", 0.0)),
                        **self._history_columns(meta),
                        **self._unmeasured_encapsulation(lang_id),
                        "author_distribution": 0.0,
                        "ownership": dominant_author,
                        "domain_context": {
                            "alert": "CRITICAL LEAK BYPASS",
                            **ghost_meta,
                        },
                        "threat_locations": meta.get("threat_locations", {}),
                        "raw_churn_freq": raw_churn_freq,
                    },
                }

            # ==================================================================
            # OBFUSCATED / VENDOR ASSET OVERRIDE
            # ==================================================================
            is_minified = meta.get("is_minified", False)
            if is_minified:
                # 1. Zero out all standard architectural risks
                blanket_risk_vector = [0.0] * len(self.RISK_SCHEMA)

                # 2. Check for ANY malicious intent (dynamic code execution, network fetching, etc.)
                intent_mass = (
                    raw_signals.get("sec_high_risk_execution", 0)
                    + raw_signals.get("sec_io", 0)
                    + raw_signals.get("sec_safety_bypasses", 0)
                )

                if intent_mass > 0:
                    self.logger.critical(f"🚨 OBFUSCATION DETECTED: {rel_path} contains obscured execution/IO!")

                return {
                    "risk_vector": blanket_risk_vector,
                    "hit_vector": [raw_signals.get(k, 0) for k in self.SIGNAL_SCHEMA],
                    "file_impact": 1.0,  # Minified files don't carry architectural weight
                    "telemetry": {
                        "archetype": getattr(config, "STATIC_ARCHETYPES", {}).get(
                            "minified", "Static: Minified & Vendor Opaque Mass"
                        ),
                        "control_flow_ratio": 0.0,
                        "ownership_entropy": 0.0,
                        # temporal-crucible#29: Hassan change entropy (HCM1_LD_30), from the chronometer.
                        "change_entropy": float(meta.get("temporal_telemetry", {}).get("change_entropy", 0.0)),
                        **self._history_columns(meta),
                        **self._unmeasured_encapsulation(lang_id),
                        "author_distribution": 0.0,
                        "ownership": ghost_meta.get("ownership", "Unknown Architect"),
                        "domain_context": {
                            "alert": "MINIFIED VENDOR BYPASS",
                            **ghost_meta,
                        },
                        "threat_locations": meta.get("threat_locations", {}),
                    },
                }

            # ==================================================================
            # STATIC LITERATURE OVERRIDE
            # Treat pure literature as static structural assets, skipping logic math
            # ==================================================================
            doc_languages = self.asset_masks.get("DOCUMENTATION_LANGUAGES", {"markdown", "plaintext", "rst", "text"})

            if lang_id.lower() in doc_languages:
                temporal_data = meta.get("temporal_telemetry", {})
                _, raw_churn_freq = self._calc_raw_temporal_signals(temporal_data)
                authors_map = meta.get("authors", {})

                dominant_author = (
                    max(authors_map, key=authors_map.get)
                    if authors_map
                    else ghost_meta.get("ownership", "Unknown Architect")
                )

                blanket_risk_vector = [0.0] * len(self.RISK_SCHEMA)

                if "churn" in self.RISK_SCHEMA:
                    blanket_risk_vector[self.RISK_SCHEMA.index("churn")] = min(raw_churn_freq * 10, 100.0)
                if "documentation" in self.RISK_SCHEMA:
                    blanket_risk_vector[self.RISK_SCHEMA.index("documentation")] = 0.0  # <-- The Fix! 0% Risk.
                # #2978: a hardcoded credential in a markdown/plaintext file is a real
                # leak even though the surrounding prose carries none of this override's
                # other risk dimensions (no logic entropy, no authorship centralization).
                # Mirrors the CRITICAL SECRETS EXPOSURE OVERRIDE above by carving
                # secrets_risk out of the blanket zero, but reuses the normal graduated
                # _calc_secrets_risk formula (same one json/yaml/csv now get via the
                # standard path below) instead of a flat spike -- mp_map isn't computed
                # yet at this point in the function, so this passes the same 1.0 default
                # mp_map.get("secrets", 1.0) itself falls back to.
                if "secrets_risk" in self.RISK_SCHEMA:
                    secrets_score = self._calc_secrets_risk(loc, raw_signals, 1.0)
                    if secrets_score:
                        blanket_risk_vector[self.RISK_SCHEMA.index("secrets_risk")] = secrets_score

                return {
                    "risk_vector": blanket_risk_vector,
                    # #691: was unconditionally [0] * len(SIGNAL_SCHEMA) -- correct
                    # for plaintext/rst/text (no rules defined, so raw_signals is
                    # always empty for them regardless), but this also zeroed
                    # markdown's real lit_* structural signatures even after
                    # detector.py started populating them. Deriving from
                    # raw_signals (same shape as the non-doc path below) lets
                    # markdown's signatures surface while staying a no-op for
                    # the other doc_languages.
                    "hit_vector": [raw_signals.get(key, 0) for key in self.SIGNAL_SCHEMA],
                    "file_impact": round(max(total_loc / 50.0, 1.0), 2),
                    "telemetry": {
                        "archetype": getattr(config, "STATIC_ARCHETYPES", {}).get(
                            "literature", "Static: Literature & Documentation"
                        ),
                        "control_flow_ratio": 0.0,
                        "ownership_entropy": 0.0,  # <-- FIX: Documentation has no logic entropy
                        # temporal-crucible#29: Hassan change entropy (HCM1_LD_30), from the chronometer.
                        "change_entropy": float(meta.get("temporal_telemetry", {}).get("change_entropy", 0.0)),
                        **self._history_columns(meta),
                        **self._unmeasured_encapsulation(lang_id),
                        "author_distribution": 0.0,  # <-- FIX: Plaintext changelogs don't have Authorship Centralization risk
                        "ownership": dominant_author,
                        "indentation_style": self._calc_indentation_style(raw_signals),
                        "domain_context": ghost_meta,
                        "threat_locations": meta.get("threat_locations", {}),
                        "raw_churn_freq": raw_churn_freq,
                    },
                }

            # ==================================================================
            # 1. ACTIVE SIGNAL PROCESSING ENGINE (For normal executable code)
            # ==================================================================
            irc, ot, fid = self._language_constants(lang_id)

            # Environmental Context (Path-based overrides)
            mp_map = self._get_locational_multipliers(rel_path)

            # Ecosystem Context (Architectural boundary violations, e.g. C hiding in a JS
            # directory). Explicit path-modifier overrides above win on key collision --
            # this only fills in gaps mp_map didn't already cover (#1053).
            folder_lang = ghost_meta.get("folder_dominant_lang", lang_id)
            context_mp = self._get_context_multipliers(lang_id, folder_lang)
            for mp_key, mp_value in context_mp.items():
                mp_map.setdefault(mp_key, mp_value)

            self.logger.debug(
                f"[{rel_path}] Structural Calc | Lang: {lang_id} (Irc: {irc}, Ot: {ot:.2f}, "
                f"Fc: {', '.join(f'{k}={v:.2f}' for k, v in fid.items())})"
            )

            hit_vector = [raw_signals.get(key, 0) for key in self.SIGNAL_SCHEMA]

            # ---> THE WEIGHTED VIEW (#2813, contract roadmap Phase 2 / D1) <---
            # `raw_signals` is what the rules counted, and that is what hit_vector,
            # every recorder and the corpus record. The proximity weights the
            # correlation pass used to add into those counts in place (x3
            # cascading flux, the silencer dampener, the race / exfiltration / RCE
            # amplifiers) are applied HERE, once, from the per-file tally, so every
            # formula below reads exactly the figure it always read while the
            # recorded count is a count.
            proximity_tally = self._proximity_tally(meta)
            signals = self._weighted(raw_signals, proximity_tally)

            # ------------------------------------------------------------------
            # 1. TEMPORAL PRE-PROCESSING (Raw Extraction)
            # ------------------------------------------------------------------
            temporal_data = meta.get("temporal_telemetry", {})
            stability_score, raw_churn_freq = self._calc_raw_temporal_signals(temporal_data)

            # ------------------------------------------------------------------
            # 1.5 FUNCTION-LEVEL ARCHETYPE CLASSIFICATION
            # (file/local archetypes are classified in record_keeper post-assembly)
            # ------------------------------------------------------------------

            # ---> NEW: THE ENCAPSULATION RATIO <---
            # How much of the file's data is safely locked inside functions?
            total_vars = signals.get("core_var_decl", 0)
            global_vars = signals.get("globals", 0)

            encapsulation_ratio: float | None
            if global_vars == 0 and lang_id.lower() in _NO_GLOBALS_RULE:
                # #3078: nothing could have counted a global. An embedded-language block that did
                # count one keeps a number.
                encapsulation_ratio = None
            elif total_vars == 0 and global_vars == 0:
                encapsulation_ratio = 1.0  # Safe by default if no state exists
            else:
                # 1.0 = Perfect (0 globals). 0.0 = Terrible (All globals).
                encapsulation_ratio = max(0.0, 1.0 - (global_vars / max(total_vars + global_vars, 1)))

            # ---> START FUNCTION-LEVEL ML CLASSIFICATION <---
            functions = meta.get("functions", [])
            func_gini = 0.0

            # Rosetta-governed function-archetype model (k=14). The classifier below
            # builds the 38-D vector (5 geometry + 33 per-LOC DNA densities) in
            # FEATURE_NAMES order from each function's hit_vector (via DNA_SOURCES),
            # caps + log1p the densities, RobustScales, applies FEATURE_WEIGHTS, and
            # takes the nearest centroid -> cluster_names[idx]. Kept in lockstep with
            # gitgalaxy-population-analyses/kmeans_clustering (FUNCTION_ARCHETYPES.md);
            # changing the feature contract requires a golden-master regeneration.
            func_ml_brain = getattr(analysis_lens, "GENERAL_FUNCTION_INFERENCE_MODEL", {})
            f_medians = func_ml_brain.get("SCALER_MEDIANS", [])
            f_iqrs = func_ml_brain.get("SCALER_IQRS", [])
            f_feature_names = func_ml_brain.get("FEATURE_NAMES", [])
            f_weights = func_ml_brain.get("FEATURE_WEIGHTS", [1.0] * len(f_feature_names))
            f_caps = func_ml_brain.get("CAP_VALUES", {})
            enc_lang_weight = analysis_lens.FUNCTION_ENCAPSULATION_LANG_WEIGHT.get(lang_id.lower(), 1.0)
            f_dna_sources = func_ml_brain.get("DNA_SOURCES", {})
            f_names = func_ml_brain.get("cluster_names", [])
            f_arch_key = next((k for k in func_ml_brain if k.startswith("ARCHETYPES_K")), None)
            # Centroids as an ordered list aligned with cluster_names.
            f_centroid_list = list(func_ml_brain.get(f_arch_key, {}).values()) if f_arch_key else []

            # ---> NEW: DIAGNOSTIC ML LOGGING <---
            if functions and not (f_centroid_list and f_feature_names):
                self.logger.warning(
                    f"⚠️ FUNCTION ML SILENT BYPASS: Brain loaded? {bool(func_ml_brain)} | Centroids: {len(f_centroid_list)} | Features: {len(f_feature_names)}"
                )

            # #2691: the slicer emits a synthetic bucket ("__global_context__" and
            # friends) to hold a file's top-level statements, and it was counted as
            # a function here -- so every per-function AVERAGE was taken over a
            # population containing things that are not functions. Measured on the
            # keyword-rosetta control corpus, five languages reported 16 functions
            # against 13 planted, diluting each descriptor by ~3/16. The buckets
            # keep their signals at file level (see file_mass below, which still
            # sums every slice's impact); they are excluded only from the
            # population that per-function statistics describe.
            real_functions = [f for f in functions if not f.get("is_synthetic_slice")]
            if real_functions:
                complexities = [f.get("branch", 0) for f in real_functions]

                # 1. Z-Scores Mathematics
                func_count = len(real_functions)
                mean_comp = statistics.mean(complexities) if func_count > 0 else 0.0
                std_comp = statistics.pstdev(complexities) if func_count > 1 else 0.0

                for s in functions:
                    # Apply Z-Score directly to RAM dictionary
                    c = s.get("branch", 0)
                    z_val = (c - mean_comp) / std_comp if std_comp > 0 else 0.0
                    s["z_score"] = round(z_val, 3)

                    # 2. Archetype classification (rosetta-governed 38-D vector).
                    # Build geometry + per-LOC DNA densities in FEATURE_NAMES order
                    # from this function's hit_vector, cap + log1p densities,
                    # RobustScale, apply FEATURE_WEIGHTS, then nearest centroid.
                    s["archetype"] = "Unclassified"
                    if f_centroid_list and f_feature_names:
                        hv = s.get("hit_vector", {})
                        loc_f = float(s.get("loc", 0))
                        denom = loc_f if loc_f > 0 else 1.0
                        comp_f = float(s.get("branch", 0))  # engine stores branch as complexity

                        scaled_vec = []
                        for i, fname in enumerate(f_feature_names):
                            if fname == "log_loc":
                                v = math.log1p(loc_f)
                            elif fname == "log_complexity":
                                v = math.log1p(comp_f)
                            elif fname == "log_args":
                                v = math.log1p(float(s.get("args", 0)))
                            elif fname == "keyword_density":
                                v = float(s.get("keyword_density", 0.0))
                            elif fname == "func_internal_density":
                                v = comp_f / denom
                            elif fname.startswith("log_density_"):
                                col = fname[len("log_density_") :]
                                hk = f_dna_sources.get(col, col)
                                raw = (float(hv.get(hk, 0)) / denom) * 100.0
                                cap = f_caps.get(col)
                                if cap is not None and raw > cap:
                                    raw = cap
                                v = math.log1p(raw)
                            else:
                                v = 0.0
                            med = f_medians[i] if i < len(f_medians) else 0.0
                            iqr = f_iqrs[i] if i < len(f_iqrs) and f_iqrs[i] > 0 else 1.0
                            w = f_weights[i] if i < len(f_weights) else 1.0
                            if fname == "log_density_def_encapsulation":
                                w *= enc_lang_weight
                            scaled_vec.append(((v - med) / iqr) * w)

                        best_idx, best_dist = -1, None
                        for ci, centroid in enumerate(f_centroid_list):
                            if len(centroid) != len(scaled_vec):
                                continue  # length guard (stale model) -> leaves Unclassified
                            d = 0.0
                            for a, b in zip(scaled_vec, centroid, strict=True):
                                diff = a - b
                                d += diff * diff
                            if best_dist is None or d < best_dist:
                                best_dist, best_idx = d, ci
                        if best_idx >= 0:
                            s["archetype"] = f_names[best_idx] if best_idx < len(f_names) else f"Cluster {best_idx}"

                # 3. Calculate Structural Inequality (Gini)
                if len(complexities) > 1 and sum(complexities) > 0:
                    sorted_comps = sorted(float(c) for c in complexities)
                    n = len(sorted_comps)
                    index = range(1, n + 1)
                    func_gini = (sum((2 * i - n - 1) * c for i, c in zip(index, sorted_comps, strict=True))) / (
                        n * sum(sorted_comps)
                    )
            # ---> END FUNCTION-LEVEL ML CLASSIFICATION <---

            # Per-file function-archetype mix (count per archetype), surfaced in the
            # audit + LLM reports so the deterministic output carries the function
            # taxonomy, not just the scan DB. Sorted by count for stable report output.
            _mix: dict[str, int] = {}
            for _s in real_functions:
                _a = _s.get("archetype", "Unclassified")
                _mix[_a] = _mix.get(_a, 0) + 1
            function_archetype_mix = dict(sorted(_mix.items(), key=lambda kv: (-kv[1], kv[0])))

            popularity = meta.get("popularity", 0)

            # #ENGINE-PARITY: the file archetype is classified from the FULLY-
            # assembled metrics in record_keeper (mirroring offline
            # apply_file_clusters), which overwrites these placeholders -- label,
            # centroid distance and per-centroid fingerprint (#4106) -- before the
            # recorders read them. The old raw_vector built here used a hardcoded
            # feature set that silently drifted from the trainer -- the v2.8.0
            # file_cluster "Unclassified"/mismatch bug.
            #
            # #4106: the per-language "local micro-species" model
            # (SPECIFIC_FILE_INFERENCE_MODEL) is retired. Nothing had applied it
            # since #3061, and it cannot be: its 74 features have no recorded order
            # and match no feature space the engine computes. Revive it only as a
            # retrained, self-describing brain (FEATURE_NAMES included).
            global_archetype = "Unclassified"
            global_drift = 0.0
            arch_fingerprint: dict[str, float] = {}

            # ------------------------------------------------------------------
            # 2. CORE RISK EXPOSURE CALCULATIONS
            # ------------------------------------------------------------------
            # The OOM Bomb heuristic has been phased out of the probabilistic model.
            # Spatial correlation is now handled natively upstream in detector.py.

            cog_score, cog_raw = self._calc_cog_load(loc, signals, fid, mp_map.get("cog", 1.0), func_gini)
            saf_score = self._calc_safety(loc, signals, irc, fid, mp_map.get("safety", 1.0), mp_map.get("memory", 1.0))
            debt_score = self._calc_tech_debt(loc, signals, irc, mp_map.get("debt", 1.0))

            test_score = self._calc_verification(
                loc,
                meta.get("is_protected", False),
                signals,
                ot,
                fid,
                mp_map.get("test", 1.0),
                functions,
                meta.get("test_coverage_map", {}),
                umbrella_bonus=umbrella_bonus,
                popularity=popularity,
            )

            # #2908 Phase 3: the per-unit coverage ratio reads the units and the
            # umbrella, nothing else -- loc/doc_loc/fid/mp/popularity/silo left
            # the equation (D4; docs/risk_documentation_contract.md §3).
            doc_score = self._calc_documentation(
                functions,
                doc_umbrella=ghost_meta.get("doc_umbrella", 0.0),
            )
            # #3111: spec alignment is opt-in (default OFF -- see
            # analysis_lens.OPTIONAL_VECTORS for why). Not computed when
            # disabled; the slot stays 0.0 so the vector keeps its dense
            # numeric contract for the ~25 positional consumers (DB columns,
            # gpu_recorder's int(v * 10), network_risk_sensor's multiply), the
            # same representation the engine already uses for the history
            # vectors it ablates. Nothing renders it -- every display surface
            # consults inactive_vectors() -- so the 0.0 is never shown as a
            # measurement.
            spec_score = (
                self._calc_spec_alignment(signals, mp_map.get("spec", 1.0)) if self.spec_alignment_enabled else 0.0
            )

            # The old `bureaucracy_dampener = min(loc / 15, 1)` that scaled the
            # doc/test/spec scores of sub-15-LOC files is gone (#2655): it stacked a
            # second, linear length dependence on top of the per-LOC density one.
            # The evidence-mass floor inside each equation is now the only
            # small-file mechanism.

            exposure_vector = {
                "cognitive_load": cog_score,
                "safety_score": saf_score,
                "tech_debt": debt_score,
                "verification": test_score,
                "api_exposure": self._calc_api_exposure(
                    signals, total_loc, popularity, self._unmarked_hidden(lang_id, real_functions)
                ),
                "concurrency": self._calc_concurrency(loc, signals, mp_map.get("async", 1.0)),
                "state_flux": self._calc_state_flux(loc, signals, mp_map.get("state_mutation", 1.0)),
                "dead_code": self._calc_graveyard(
                    total_loc,
                    signals,
                    mp_map.get("dead", 1.0),
                    unreferenced_count=int(meta.get("unreferenced_functions_count", 0) or 0),
                    unreferenced_loc=float(meta.get("unreferenced_functions_loc", 0.0) or 0.0),
                ),
                "spec_match": spec_score,
                "stability": stability_score,
                "churn": 0.0,
                "documentation": doc_score,
                "secrets_risk": self._calc_secrets_risk(loc, signals, mp_map.get("secrets", 1.0)),
            }

            # ==================================================================
            # INLINE SUPPRESSION OVERRIDE (galaxyscope:ignore)
            # ==================================================================
            mitigations = meta.get("mitigations", [])
            for suppressed_risk in mitigations:
                if suppressed_risk in exposure_vector:
                    self.logger.debug(f"[{rel_path}] Suppressing {suppressed_risk} due to inline galaxyscope:ignore")
                    exposure_vector[suppressed_risk] = 0.0

            # ------------------------------------------------------------------
            # 3. VECTOR ASSEMBLY (Locked to RISK_SCHEMA order)
            # ------------------------------------------------------------------
            risk_vector_ordered = [round(exposure_vector[key], 4) for key in self.RISK_SCHEMA]

            # ------------------------------------------------------------------
            # 4. CALCULATE FILE IMPACT (Structural Magnitude)
            # ------------------------------------------------------------------
            # A calls-only bucket (Python's module-level unit) carries no weight.
            functions = [f for f in meta.get("functions", []) if not f.get("calls_only")]
            func_start = signals.get("func_start", 0)

            if functions:
                sum_function_impacts = sum(f.get("impact", 0) for f in functions)
            else:
                if func_start == 0:
                    temp_branches = 0
                    temp_args = 0
                else:
                    temp_branches = signals.get("branch", 0) + signals.get("short_circuit", 0)
                    temp_args = signals.get("args", 0)

                temp_signals = temp_branches + temp_args
                temp_effective_loc = min(loc, (temp_signals + 1) * 10)
                temp_arg_multiplier = math.sqrt(temp_args + 1)

                sum_function_impacts = ((temp_branches + 1) * temp_arg_multiplier + (0.05 * temp_effective_loc)) * 10

            api_exposure = signals.get("api", 0)
            concurrency = signals.get("concurrency", 0)
            flux = signals.get("state_mutation", 0)

            file_mass = sum_function_impacts + api_exposure + concurrency + flux + (loc / 50.0)

            # ------------------------------------------------------------------
            # 5. EXECUTE OWNERSHIP ENTROPY MATH & AUTHORSHIP CENTRALIZATION
            # ------------------------------------------------------------------
            authors_map = meta.get("authors", {})
            ownership_score = self._calc_ownership_entropy(authors_map)
            silo_exposure = self._calculate_silo_risk(authors_map)

            if authors_map:
                dominant_author = max(authors_map, key=authors_map.get)
            else:
                dominant_author = ghost_meta.get("ownership", "Unknown Architect")

            telemetry_payload = {
                "archetype": global_archetype,
                "encapsulation_ratio": None if encapsulation_ratio is None else round(encapsulation_ratio, 3),
                "global_drift": global_drift,
                "archetype_fingerprint": arch_fingerprint,
                "function_archetype_mix": function_archetype_mix,
                "densities": {"cog_raw": round(cog_raw, 3)},
                # Evidence-mass flag (#2655): consumers can tell a count-regime score
                # (file below the floor, scored as if it were `evidence_mass` lines
                # long) from a density-regime one.
                "evidence_mass": self._mass_loc(loc),
                "mass_floored": loc < self.EVIDENCE_MASS_FLOOR,
                "raw_churn_freq": raw_churn_freq,
                "func_complexity_gini": func_gini,
                "ownership_entropy": ownership_score,
                # temporal-crucible#29: Hassan change entropy (HCM1_LD_30), from the chronometer.
                "change_entropy": float(meta.get("temporal_telemetry", {}).get("change_entropy", 0.0)),
                **self._history_columns(meta),
                "author_distribution": silo_exposure,
                "ownership": dominant_author,
                "indentation_style": self._calc_indentation_style(signals),
                "domain_context": ghost_meta,
                # The proximity tally (#2813): the detector's per-file dict, which the
                # audit / LLM recorders render as "Contextual Mitigations &
                # Amplifications". It used to carry the galaxyscope:ignore list here
                # instead, so the tally never reached the report; the suppressions
                # are folded in as 1-tallies, the shape the recorders already accept.
                "mitigation_telemetry": {
                    **dict.fromkeys(mitigations, 1),
                    **proximity_tally,
                },
                # The weighted figures the recorded counts used to carry, under their
                # own key (#2813 item 3) so user-facing numbers change name, not meaning.
                "weighted_signals": {
                    key: signals[key] for key in WEIGHTED_SIGNALS if signals.get(key, 0) != raw_signals.get(key, 0)
                },
                "threat_locations": meta.get("threat_locations", {}),
            }

            if mp_map:
                telemetry_payload["multipliers"] = mp_map

            # ==================================================================
            # TIER 1/3 -- SURFACE FAMILIES & RELATIONS (gitgalaxy#2994)
            # ==================================================================
            # Summed from raw_signals, NOT the mitigation-suppressed
            # exposure_vector assembled above (:784-788 in this method) -- these
            # are "raw truth by construction": a file whose legacy
            # risk_safety_score got zeroed by an inline `galaxyscope:ignore`
            # can still show a nonzero `guards` family total. See
            # analysis_lens.SURFACE_FAMILIES / SURFACE_FAMILY_EXEMPT and the
            # suppression-interplay test in test_signal_processor.py.
            #
            # Additive only: risk_vector/hit_vector/file_impact above are
            # unchanged, and this key is new -- it does not touch the
            # golden-mastered audit_recorder output (that reads risk_vector/
            # hit_vector/file_impact, not telemetry["surface_families"]).
            surface_families = {
                family: sum(raw_signals.get(member, 0) for member in members)
                for family, members in self.SURFACE_FAMILIES.items()
            }
            guards_total = surface_families.get("guards", 0)
            danger_total = surface_families.get("danger", 0)
            memory_total = surface_families.get("memory", 0)
            cleanup_total = surface_families.get("cleanup", 0)
            surface_relations = {
                # Mechanism story: defensive constructs per unit of danger
                # surface, +1 in the denominator so a danger-free file (the
                # common case) doesn't divide by zero or spike to infinity.
                "guard_balance_ratio": round(guards_total / (danger_total + 1), 4),
                # Mechanism story: cleanup (free/close/dispose) per unit of
                # manual allocation surface -- the X-H1 feature from the
                # temporal-crucible validation record.
                "alloc_cleanup_pairing": round(cleanup_total / (memory_total + 1), 4),
            }
            telemetry_payload["surface_families"] = surface_families
            telemetry_payload["surface_relations"] = surface_relations

            return {
                "risk_vector": risk_vector_ordered,
                "hit_vector": hit_vector,
                "file_impact": round(file_mass, 2),
                "telemetry": telemetry_payload,
            }

        except Exception as e:
            self.logger.error(
                f"Catastrophic structural failure on artifact '{rel_path}': {e}",
                exc_info=True,
            )
            return {
                "risk_vector": [0.0] * len(self.RISK_SCHEMA),
                "hit_vector": [raw_signals.get(k, 0) for k in self.SIGNAL_SCHEMA],
                "file_impact": max(loc / 50.0, 1.0),
                "telemetry": {"error": str(e)},
            }

    # ==========================================================================
    # GLOBAL SYNTHESIS & 2-PASS NORMALIZATION
    # ==========================================================================

    def summarize_galaxy_metrics(
        self, parsed_files: list[dict[str, Any]], unparsable_files: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """[GLOBAL SYNTHESIS] Executes Pass 2 Normalization and aggregates health metrics."""

        # Execute Pass 2: Temporal Normalization across the Universe
        self._normalize_temporal_metrics(parsed_files)

        # gitgalaxy#2994 Tier 2: snapshot percentiles MUST run AFTER temporal
        # normalization above -- `_normalize_temporal_metrics` rewrites
        # `risk_vector[churn_idx]` in place (:1275 in that method), and the
        # percentile pass ranks the legacy-vector series off `risk_vector`
        # directly. Reordering this ahead of normalization would rank every
        # file's churn against its pre-normalization (raw, unnormalized)
        # value instead -- see the churn-ordering regression test in
        # test_signal_processor.py.
        self._compute_snapshot_percentiles(parsed_files)

        total_files = len(parsed_files) + len(unparsable_files)
        if total_files == 0:
            return {}

        self.logger.info(
            f"Synthesizing repository metrics across {total_files} artifacts ({len(parsed_files)} verified, {len(unparsable_files)} unparsable)..."
        )

        # Safely extract score averages from the risk_vector list via mapping
        def get_avg(metric_name):
            if metric_name not in self.RISK_SCHEMA:
                return 0.0
            idx = self.RISK_SCHEMA.index(metric_name)
            scores = [f["risk_vector"][idx] for f in parsed_files if "risk_vector" in f and len(f["risk_vector"]) > idx]
            return round(statistics.mean(scores), 3) if scores else 0.0

        lang_comp = {}
        total_loc = 0
        for f in parsed_files:
            lang = f.get("lang_id", "unknown")
            loc = f.get("coding_loc", 0)
            impact = f.get("file_impact", 0.0)
            total_loc += loc
            if lang not in lang_comp:
                lang_comp[lang] = {"files": 0, "loc": 0, "impact": 0.0}
            lang_comp[lang]["files"] += 1
            lang_comp[lang]["loc"] += loc
            lang_comp[lang]["impact"] += impact

        churn_idx = self.RISK_SCHEMA.index("churn")
        high_volatility = len(
            [
                f
                for f in parsed_files
                if "risk_vector" in f and len(f["risk_vector"]) > churn_idx and f["risk_vector"][churn_idx] > 80.0
            ]
        )
        volatility_idx = round(high_volatility / max(len(parsed_files), 1), 3)
        darkness_ratio = round(len(unparsable_files) / max(total_files, 1), 3)

        self.logger.info(
            f"Synthesis Complete | Volatility Index: {volatility_idx:.2f} | Darkness Ratio: {darkness_ratio * 100:.1f}%"
        )

        # --- NEW: Directory Group Aggregation Logic ---
        directory_group_data: dict[str, DirectoryGroupData] = {}
        for f in parsed_files:
            d_name = f.get("directory_group", "__monolith__")
            if d_name not in directory_group_data:
                directory_group_data[d_name] = {
                    "count": 0,
                    "mass": 0.0,
                    "risks": [0.0] * len(self.RISK_SCHEMA),
                }

            directory_group_data[d_name]["count"] += 1
            directory_group_data[d_name]["mass"] += f.get("file_impact", 0.0)

            for i, val in enumerate(f.get("risk_vector", [])):
                if i < len(self.RISK_SCHEMA):
                    directory_group_data[d_name]["risks"][i] += val

        d_metrics = {
            name: {
                "file_count": data["count"],
                "total_mass": round(data["mass"], 2),
                "avg_exposures": {
                    self.RISK_SCHEMA[i]: round(data["risks"][i] / data["count"], 2)
                    for i in range(len(self.RISK_SCHEMA))
                },
            }
            for name, data in directory_group_data.items()
        }

        # --- NEW: Ecosystem Fingerprint (Archetype Ratios) ---
        # --- NEW: Ecosystem Fingerprint (Archetype Ratios & Counts) ---
        archetype_counts: dict[str, int] = {}
        static_counts: dict[str, int] = {}

        for f in parsed_files:
            arch = f.get("telemetry", {}).get("archetype", "Unknown")
            if arch.startswith("Static:"):
                static_counts[arch] = static_counts.get(arch, 0) + 1
            else:
                archetype_counts[arch] = archetype_counts.get(arch, 0) + 1

        ecosystem_fingerprint: dict[str, dict[str, Any]] = {"ml_clusters": {}, "static_mass": {}}
        if len(parsed_files) > 0:
            ecosystem_fingerprint["ml_clusters"] = {
                name: {
                    "count": count,
                    "pct": round((count / len(parsed_files)) * 100.0, 1),
                }
                for name, count in sorted(archetype_counts.items(), key=lambda x: x[1], reverse=True)
            }
            ecosystem_fingerprint["static_mass"] = {
                name: {
                    "count": count,
                    "pct": round((count / len(parsed_files)) * 100.0, 1),
                }
                for name, count in sorted(static_counts.items(), key=lambda x: x[1], reverse=True)
            }

        # --- NEW: AI TOPOLOGY & LLM INTELLIGENCE ---
        # ai_tools/ai_memory/ai_logic_loop removed from this list (#323):
        # they were removed from SIGNAL_SCHEMA entirely -- see
        # analysis_lens.py for why (behavioral patterns a lexical regex
        # engine can't detect, unlike the import-identity categories below).
        ai_sensor_keys = [
            "llm_api",
            "llm_orchestrator",
            "llm_vector_store",
            "llm_local_compute",
            "ml_traditional",
            "dl_frameworks",
        ]
        ai_indices = {k: self.SIGNAL_SCHEMA.index(k) for k in ai_sensor_keys if k in self.SIGNAL_SCHEMA}

        # Isolate the physical files harboring AI logic
        ai_files = []
        for f in parsed_files:
            hv = f.get("hit_vector", [])
            file_ai_mass = sum(hv[idx] for k, idx in ai_indices.items() if idx < len(hv))
            if file_ai_mass > 0:
                ai_files.append(f)

        llm_api_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("llm_api")]
                if "llm_api" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("llm_api")
                else 0
            )
            for f in parsed_files
        )
        llm_orch_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("llm_orchestrator")]
                if "llm_orchestrator" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("llm_orchestrator")
                else 0
            )
            for f in parsed_files
        )
        llm_vector_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("llm_vector_store")]
                if "llm_vector_store" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("llm_vector_store")
                else 0
            )
            for f in parsed_files
        )
        llm_local_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("llm_local_compute")]
                if "llm_local_compute" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("llm_local_compute")
                else 0
            )
            for f in parsed_files
        )

        # ML/DL Sensors
        ml_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("ml_traditional")]
                if "ml_traditional" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("ml_traditional")
                else 0
            )
            for f in parsed_files
        )
        dl_total = sum(
            (
                f.get("hit_vector", [])[self.SIGNAL_SCHEMA.index("dl_frameworks")]
                if "dl_frameworks" in self.SIGNAL_SCHEMA
                and len(f.get("hit_vector", [])) > self.SIGNAL_SCHEMA.index("dl_frameworks")
                else 0
            )
            for f in parsed_files
        )
        # Dict[str, Any]: mixing a str ("classification"), a List[str]
        # ("insights"), and later a Dict[str, float] ("signal_mass") in one
        # literal otherwise widens to Sequence[str] under mypy -- the common
        # structural ancestor of str and List[str] -- which has no .append().
        ai_topology: dict[str, Any] = {"classification": "Non-AI / Traditional", "insights": []}

        total_ai_mass = llm_api_total + llm_orch_total + llm_vector_total + llm_local_total + ml_total + dl_total

        if total_ai_mass > 0:
            # #323: the "Autonomous Agentic Fleet (Level 4)" / "Tool-Augmented
            # LLM (Level 3)" branches that used to sit here (keyed off
            # ai_loop_total/ai_tools_total/ai_memory_total) were removed
            # along with those signals -- they were never reachable against
            # real source code (zero producers in language_standards.py),
            # only against synthetic hand-built hit_vector fixtures.
            if llm_local_total > 0:
                ai_topology["classification"] = "Local Sovereignty (Heavy Compute)"
                ai_topology["insights"].append(
                    "Repository contains local model execution or tensor math. Expect heavy GPU memory allocation."
                )
            elif llm_vector_total > 0 and llm_api_total > 0:
                ai_topology["classification"] = "RAG Pipeline (Retrieval-Augmented Generation)"
                ai_topology["insights"].append(
                    "Active vector database integration detected. Architecture centers around data chunking and context retrieval."
                )
            elif llm_orch_total > (llm_api_total * 2):
                ai_topology["classification"] = "Framework-Heavy Orchestration"
                ai_topology["insights"].append(
                    "Heavy reliance on agentic frameworks (e.g., LangChain). High cognitive load and abstraction risk."
                )
            elif dl_total > 0:
                ai_topology["classification"] = "Deep Learning Architecture"
                ai_topology["insights"].append(
                    "Heavy neural network footprint detected (PyTorch/TensorFlow/JAX). Optimized for tensor math and gradient descent."
                )
            elif ml_total > 0:
                ai_topology["classification"] = "Statistical Machine Learning"
                ai_topology["insights"].append(
                    "Traditional ML architecture detected (XGBoost/Scikit-Learn). Focus on decision trees, regressions, and structured data."
                )
            else:
                ai_topology["classification"] = "Cloud API Wrapper"
                ai_topology["insights"].append(
                    "Thin wrapper around external LLM APIs. Low local compute mass, but high vendor lock-in risk."
                )

            # ---> N-DIMENSIONAL AI NETWORK POSTURE <---
            if ai_files:
                # Find the most heavily relied-upon AI node in the graph
                ai_files.sort(
                    key=lambda x: x.get("telemetry", {}).get("network_metrics", {}).get("pagerank_score") or 0.0,
                    reverse=True,
                )
                primary_ai_node = ai_files[0]
                net_mets = primary_ai_node.get("telemetry", {}).get("network_metrics", {})

                role = net_mets.get("ecosystem_role", "Unknown")
                # #3027: None = not computed (betweenness past its #3038 work
                # budget, or a failed computation). An insight that needs the metric is
                # skipped, never inferred from a placeholder -- a 0.0 blast
                # radius used to yield a false "Containment (Low Risk)" verdict.
                pr = net_mets.get("normalized_blast_radius")
                btw = net_mets.get("betweenness_score")

                ai_topology["insights"].append(
                    f"Structural Posture: The primary AI integration acts as a '{role}' within the repository."
                )

                if pr is not None and pr > 1.0:
                    ai_topology["insights"].append(
                        f"Systemic Risk (High): The AI components are deeply embedded with a massive Dependency Blast Radius (PageRank: {pr}). Hallucinations or prompt injections here will cascade catastrophically across the system."
                    )
                elif pr is not None and pr < 0.2:
                    ai_topology["insights"].append(
                        "Containment (Low Risk): The AI components are safely isolated at the edge of the network with a minimal dependency blast radius."
                    )

                if btw is not None and btw > 0.05:
                    ai_topology["insights"].append(
                        "Cognitive Choke Point: The AI sits on the shortest path between major system domains (High Betweenness, a structural measure, not a validated fix-risk predictor)."
                    )

            ai_topology["signal_mass"] = {
                "Cloud APIs": llm_api_total,
                "Orchestrators": llm_orch_total,
                "Vector Stores": llm_vector_total,
                "Local Compute": llm_local_total,
                "Traditional ML": ml_total,
                "Deep Learning": dl_total,
            }

        # ---> FILE + REPO COMPOSITION ARCHETYPES <---
        # Runs here (global synthesis, post-network) so pagerank/blast_radius are
        # available. Assign each file its composition archetype (function stoichiometry
        # + structure + graph role), then aggregate into a repo archetype.
        _arch_drift: dict = {}
        for _f in parsed_files:
            _fa, _fz = archetype_classifier.classify_file(_f, drift=_arch_drift)
            if _fa is not None:
                _tel = _f.setdefault("telemetry", {})
                _tel["composition_file_archetype"] = _fa
                _tel["composition_file_z"] = _fz
        # Quantile-range parity canary (#3125): warn if scanned feature values fell
        # systematically outside the brain's trained range (scale/semantic drift).
        for _msg in archetype_classifier.quantile_drift_diagnostics(_arch_drift):
            self.logger.warning("Archetype parity: %s", _msg)
        repo_composition_archetype, repo_composition_z = archetype_classifier.classify_repo(parsed_files)
        file_composition_distribution: dict[str, int] = {}
        for _f in parsed_files:
            _fa = (_f.get("telemetry", {}) or {}).get("composition_file_archetype")
            if _fa:
                file_composition_distribution[_fa] = file_composition_distribution.get(_fa, 0) + 1
        file_composition_distribution = dict(
            sorted(file_composition_distribution.items(), key=lambda kv: (-kv[1], kv[0]))
        )

        # #1159: the ecosystem baseline is the composition repo archetype. The old
        # K-Means repo model ran before file archetypes were assigned, so every repo
        # scored an all-zero vector and landed in "Cluster 3".
        repo_macro_data = {
            "name": repo_composition_archetype or "Unclassified",
            "z_score": repo_composition_z,
        }

        total_unreferenced_functions = sum(int(f.get("unreferenced_functions_count", 0) or 0) for f in parsed_files)
        total_population_functions = sum(
            sum(1 for fn in (f.get("functions") or []) if is_population_function(fn)) for f in parsed_files
        )
        unreferenced_functions_ratio = (
            round(total_unreferenced_functions / total_population_functions, 4)
            if total_population_functions > 0
            else 0.0
        )

        return {
            "summary": {
                "total_files": total_files,
                "verified_files": len(parsed_files),
                "total_loc": total_loc,
                "dominant_language": self._get_dominant_lang(lang_comp),
                "volatility_index": volatility_idx,
                "Percent_Visible": round((1 - darkness_ratio) * 100, 1),
                "repo_composition_archetype": repo_composition_archetype,
                "repo_composition_z": repo_composition_z,
                "file_composition_distribution": file_composition_distribution,
                "unreferenced_functions_count": total_unreferenced_functions,
                "unreferenced_functions_ratio": unreferenced_functions_ratio,
            },
            "repo_macro_species": repo_macro_data,
            "unparsable_files": {
                "ambig_file_count": len(unparsable_files),
            },
            "health": {
                "avg_cognitive_load": get_avg("cognitive_load"),
                "avg_safety_score": get_avg("safety_score"),
                "avg_tech_debt": get_avg("tech_debt"),
                "avg_documentation": get_avg("documentation"),
            },
            "composition": lang_comp,
            "ecosystem_fingerprint": ecosystem_fingerprint,
            "ai_topology": ai_topology,
            "directory_groups": d_metrics,
        }

    def _normalize_temporal_metrics(self, parsed_files: list[dict[str, Any]]):
        """[PASS 2] Normalizes churn using a Logarithmic Curve for better UI gradients."""
        if not parsed_files:
            return
        max_freq = 0.0

        # Pass 2.A: Find the volcano (Global Max)
        for file_data in parsed_files:
            freq = file_data.get("telemetry", {}).get("raw_churn_freq", 0.0)
            if freq > max_freq:
                max_freq = freq

        # THE FIX: Apply a logarithmic curve to the maximum ceiling
        # math.log1p safely handles 0 values (log(1 + x))
        safe_max_f = math.log1p(max(max_freq, 1.0))
        idx = self.RISK_SCHEMA.index("churn")

        # Pass 2.B: Normalize every file against the logarithmic curve
        for file_data in parsed_files:
            freq = file_data.get("telemetry", {}).get("raw_churn_freq", 0.0)

            # THE FIX: Apply the same logarithmic curve to the individual file
            base_score = (math.log1p(freq) / safe_max_f) * 100.0

            mp = file_data.get("telemetry", {}).get("multipliers", {}).get("churn", 1.0)
            final_churn = min(base_score * mp, 100.0)

            # Inject Churn directly into the correct Risk Vector index
            if "risk_vector" in file_data and len(file_data["risk_vector"]) > idx:
                file_data["risk_vector"][idx] = round(final_churn, 2)

    def _compute_snapshot_percentiles(self, parsed_files: list[dict[str, Any]]) -> None:
        """[TIER 2, gitgalaxy#2994] Snapshot percentiles -- the honest 0-100.

        Ranks each file's 22 Tier-1 surface-family sums (telemetry
        ["surface_families"], written by calculate_risk_vector) and its 13
        RISK_SCHEMA legacy-vector values (risk_vector, POST-churn-
        normalization -- see the call site in summarize_galaxy_metrics, which
        invokes this method IMMEDIATELY AFTER _normalize_temporal_metrics so
        churn is already rewritten before ranking) against every other file
        in THIS scan/snapshot. "Percentile 87" means literally "87th
        percentile of this surface in this repo" -- true by construction,
        unlike the legacy sigmoid scores this tier supersedes for display.
        Legacy risk_vector values themselves are read-only here, never
        modified.

        Hazen plotting-position formula: pct = (avg_rank - 0.5) / N * 100,
        rounded to 2dp. Ties share the MEAN of the ranks they would occupy
        (standard "average rank" tie-breaking), so two files with identical
        values get identical percentiles.

        An all-zero series (every file measures 0 on that surface) reads as
        0.0 for EVERY file -- not the 50.0 an average-rank computation would
        otherwise give a tied field of zeroes. Naively ranking would
        misrepresent "nobody has this signal in this repo" as "the median
        file has it," which is exactly backwards for an absent surface.

        A single-file snapshot (N=1) reads 50.0 for a series it actually
        has (nothing to rank against => true middle), but 0.0 for a series
        it measures zero on -- the all-zero rule takes precedence at every N.

        Writes `telemetry["surface_percentiles"] = {"fam": {...}, "vec":
        {...}}` on every parsed file, in place -- mirroring
        `_normalize_temporal_metrics`'s own in-place style. The return value
        of `summarize_galaxy_metrics` (the golden-mastered audit JSON) is
        untouched; this only ever writes per-file telemetry.
        """
        n = len(parsed_files)
        if n == 0:
            return

        fam_names = list(self.SURFACE_FAMILIES.keys())
        vec_names = list(self.RISK_SCHEMA)

        def _percentiles_for(values: list[float]) -> list[float]:
            count = len(values)
            if count == 0:
                return []
            if all(v == 0 for v in values):
                # Absent signal must not read as median 50 (see docstring).
                # This check deliberately PRECEDES the N=1 case: a
                # single-file snapshot with zero of a surface still has
                # NONE of it -- 0.0, never 50.0.
                return [0.0] * count
            if count == 1:
                # One file, nonzero value: nothing to rank against --
                # "true middle" is the only honest value.
                return [50.0]

            # Average-rank (Hazen) ranking: sort ascending, then give every
            # value in a tied run the MEAN of the 1-based ranks it spans.
            order = sorted(range(count), key=lambda i: values[i])
            ranks = [0.0] * count
            i = 0
            while i < count:
                j = i
                while j + 1 < count and values[order[j + 1]] == values[order[i]]:
                    j += 1
                avg_rank = (i + 1 + j + 1) / 2.0  # 1-based rank span [i+1, j+1]
                for k in range(i, j + 1):
                    ranks[order[k]] = avg_rank
                i = j + 1

            return [round((r - 0.5) / count * 100.0, 2) for r in ranks]

        fam_percentiles: dict[str, list[float]] = {}
        for fam in fam_names:
            values = [float(f.get("telemetry", {}).get("surface_families", {}).get(fam, 0)) for f in parsed_files]
            fam_percentiles[fam] = _percentiles_for(values)

        vec_percentiles: dict[str, list[float]] = {}
        for slug in vec_names:
            idx = self.RISK_SCHEMA.index(slug)
            values = [
                float(f["risk_vector"][idx]) if "risk_vector" in f and len(f["risk_vector"]) > idx else 0.0
                for f in parsed_files
            ]
            vec_percentiles[slug] = _percentiles_for(values)

        for i, file_data in enumerate(parsed_files):
            telemetry = file_data.setdefault("telemetry", {})
            telemetry["surface_percentiles"] = {
                "fam": {fam: fam_percentiles[fam][i] for fam in fam_names},
                "vec": {slug: vec_percentiles[slug][i] for slug in vec_names},
            }

    # ==========================================================================
    # FORENSIC EQUATIONS (The Structural Models)
    # ==========================================================================

    @staticmethod
    def _unmeasured_encapsulation(lang_id: str) -> dict[str, None]:
        """#3078: a bypassed file of a language with no `globals` rule reports no ratio. Without the key the
        recorder defaults to 1.0."""
        return {"encapsulation_ratio": None} if lang_id.lower() in _NO_GLOBALS_RULE else {}

    @staticmethod
    def _history_columns(meta: dict[str, Any]) -> dict[str, Any]:
        """The chronometer's activity readings in plain units, for the file_data columns; absent keys stay absent (NULL = not measured)."""
        tel = meta.get("temporal_telemetry", {})
        keys = ("commits_365d", "commits_90d", "days_since_last_change", "authors_365d", "top_author_share_365d")
        return {k: tel[k] for k in keys if k in tel}

    def _calc_raw_temporal_signals(self, temp: dict[str, Any]) -> tuple[float, float]:
        """Calculates Stability (Age) and Raw Churn (Seismic Frequency)."""
        if not temp or not temp.get("is_git_tracked", False) or temp.get("history_unreliable", False):
            return 50.0, 0.0  # #4548: no usable history (non-git, shallow clone): neutral, not a score

        mtime = temp.get("mtime", 0.0)
        repo_min = temp.get("repo_min_time", mtime)
        repo_max = temp.get("repo_max_time", mtime)
        commits = temp.get("commit_count", 0)

        # ---> THE FIX: Clamp the time difference so it never goes negative <---
        seconds_from_max = max(repo_max - mtime, 0.0)
        time_range = max(repo_max - repo_min, 1.0)

        # 1. Stability (0 = Newest/Surface, 100 = Oldest/Bedrock)
        stability_ratio = seconds_from_max / time_range
        stability_score = min(stability_ratio * 100.0, 100.0)

        # 2. Raw Churn Frequency
        age_weeks = max(seconds_from_max / 604800.0, 1.0)
        raw_churn_freq = commits / math.sqrt(age_weeks)

        return stability_score, raw_churn_freq

    def _calc_ownership_entropy(self, authors: dict[str, int]) -> float:
        """
        Calculates Ownership Entropy (Shannon Entropy) for the file.
        0 = Single Author (Pure Ownership/Stable), 100 = Highly Distributed (Vibrating/White).
        """
        if not authors:
            return 0.0

        total_commits = sum(authors.values())
        if total_commits == 0:
            return 0.0

        entropy = 0.0
        for count in authors.values():
            if count > 0:
                p_i = count / total_commits
                entropy -= p_i * math.log2(p_i)

        # Scale to 0-100 score as defined in spec: OwnershipScore = min(H * 32, 100)
        ownership_score = min(entropy * 32.0, 100.0)

        return round(ownership_score, 2)

    def _calc_indentation_style(self, raw_signals: dict[str, int]) -> str:
        """
        Which indentation "camp" a file falls into, from its indent_tabs/
        indent_spaces raw signature counts. Descriptive telemetry only --
        deliberately NOT part of RISK_SCHEMA (see #1147): mixed indentation
        isn't a risk exposure, just a fact worth surfacing.
        """
        tab_lines = raw_signals.get("indent_tabs", 0)
        space_lines = raw_signals.get("indent_spaces", 0)

        total = tab_lines + space_lines
        if total == 0:
            return "Neutral / No Indentation"

        space_ratio = (space_lines / total) * 100.0
        if space_ratio == 0.0:
            return "Tabs"
        if space_ratio == 100.0:
            return "Spaces"
        return f"Mixed ({space_ratio:.1f}% Spaces / {100 - space_ratio:.1f}% Tabs)"

    def _mass_loc(self, loc: int) -> float:
        """
        Evidence-mass floor (#2655): the denominator every per-file density equation
        divides by. Below EVIDENCE_MASS_FLOOR coding lines a file is scored on its
        COUNTS -- a 2-hit file is a 2-hit file whether it is 5 or 49 lines long -- so
        identical intent scores identically regardless of file length. At or above
        the floor this is the identity, so the density regime is untouched.

        This is the per-file analog of the mass-weighted averaging the directory scope
        already applies, and it replaced six independent small-file guards (the <15
        cognitive-load cliff, the loc/15 bureaucracy dampener, the unbounded irc/loc
        floor, ...) that each fired on a different LOC range and fought each other.
        """
        return max(float(loc), 1.0, self.EVIDENCE_MASS_FLOOR)

    @staticmethod
    def _proximity_tally(meta: Mapping[str, Any]) -> dict[str, int]:
        """The detector's per-file proximity tally (`mitigation_telemetry`: mitigated_danger,
        amplified_cascading_flux, ...) as a dict of ints, or empty when the file never went
        through the correlation pass (minified / inert / synthetic stars)."""
        tally = meta.get("mitigation_telemetry")
        if not isinstance(tally, Mapping):
            return {}
        return {k: int(v) for k, v in tally.items() if isinstance(v, (int, float))}

    @staticmethod
    def _weighted(raw_signals: Mapping[str, int], mitigations: Mapping[str, int]) -> dict[str, int]:
        """The score layer's view of the recorded counts (#2813, D1): `raw_signals` with each
        signal in core.spatial_correlation.PROXIMITY_WEIGHTS replaced by its weighted_count()
        -- exactly what the recorded count carried before the proximity weights moved out of
        it. Every `_calc_*` formula reads this; nothing here is ever recorded as a count."""
        return weighted_view(raw_signals, mitigations)

    @staticmethod
    def _dynamism(raw_signals: Mapping[str, int]) -> int:
        """Runtime-decided behaviour a regex cannot follow, counted in THIS file (#2719):
        reflection, metaprogramming and dynamic dispatch (`reflection_metaprogramming` --
        getattr, Reflect/Proxy, method_missing, AUTOLOAD, Class.forName, transmute,
        macro_rules!). One definition, read by every equation that used to read the
        per-language `irc` as a stand-in for it.

        `high_risk_execution` is deliberately NOT part of it: across the registry that
        signal is the safety attack vocabulary -- panic!/todo!, os.Exit/log.Fatal,
        System.exit, STOP RUN, rm -rf/sudo -- and carries eval/exec only in the
        dynamic languages. It is already read at 4x by _calc_safety, where it belongs.
        Pointer arithmetic, macros and type bypasses are visible constructs with their
        own meaning and stay in their own equations."""
        return int(raw_signals.get("reflection_metaprogramming", 0))

    def _calc_cog_load(
        self,
        loc: int,
        raw_signals: dict[str, int],
        fid: Mapping[str, float],
        mp: float,
        func_gini: float = 0.0,
    ) -> tuple[float, float]:
        t = self.risk_tuning.get("cognitive_load", {})
        mass_loc = self._mass_loc(loc)

        # No decision density means no cognitive load, at ANY length. This used to
        # apply only above 50 LOC (files of 15-50 lines computed a flux-only density
        # and files under 15 were forced to a flat 5.0), which put a cliff at 15 and
        # a discontinuity at 50/51 for the same branchless file (#2655). The old
        # "provably empty tiny file scores a true zero" carve-out is a special case.
        branches = raw_signals.get("branch", 0) + raw_signals.get("short_circuit", 0)
        if branches == 0:
            return 0.0, 0.0

        branch_density = branches / mass_loc
        flux_density = raw_signals.get("state_mutation", 0) / mass_loc
        concurrency_density = raw_signals.get("concurrency", 0) / mass_loc
        # Runtime-decided behaviour a reader cannot follow, per file -- one definition
        # shared with _calc_documentation (#2719).
        heat_density = self._dynamism(raw_signals) / mass_loc

        clamped_branch = min(branch_density * 1.0, t.get("branch_clamp", 0.5))
        clamped_flux = min(flux_density * t.get("flux_mult", 2.0), t.get("flux_clamp", 0.75))
        heavy_logic = (concurrency_density * t.get("async_mult", 3.0)) + (heat_density * t.get("heat_mult", 5.0))

        # ---> GOD OBJECT ANTI-PATTERN PENALTY <---
        # If complexity is heavily skewed into a single massive function (High Gini),
        # reading the file requires jarring mental context switches. Spike the load.
        gini_multiplier = 1.0
        if func_gini > 0.7:
            gini_multiplier = 1.0 + (func_gini * 0.5)

        # The flat per-language `irc / mass_loc` pseudo-hit is gone (#2719): what it
        # stood in for -- code a reader cannot follow -- is now measured per file in
        # heat_density above.
        total_density = (clamped_branch + clamped_flux + heavy_logic) * gini_multiplier

        try:
            raw_score = 100.0 / (
                1.0 + math.exp(-t.get("sigmoid_slope", 4.0) * (total_density - t.get("sigmoid_offset", 0.75)))
            )
        except OverflowError:
            raw_score = 100.0 if total_density > t.get("sigmoid_offset", 0.75) else 0.0

        doc_coverage = (raw_signals.get("doc", 0) * t.get("doc_mult", 10.0)) / mass_loc
        cooling = max(0.5, 1.0 - (doc_coverage * fid.get("doc", 1.0)))

        return min(raw_score * cooling * mp, 100.0), total_density

    def _calc_safety(
        self,
        loc: int,
        raw_signals: dict[str, int],
        irc: int,
        fid: Mapping[str, float],
        mp: float,
        mem_mp: float = 1.0,
    ) -> float:
        mass_loc = self._mass_loc(loc)
        t = self.risk_tuning.get("safety", {})

        attack_hits = (
            (raw_signals.get("high_risk_execution", 0) * t.get("danger_weight", 4.0))
            + (raw_signals.get("safety_bypasses", 0) * t.get("safety_neg_weight", 1.5))
            + (raw_signals.get("state_mutation", 0) * t.get("flux_weight", 0.5))
        )
        # Each defence signal is credited at its own measured fidelity (#2718): a rule
        # that fires 3 times on 2 planted constructs credits each hit at 2/3.
        defense_hits = (
            (raw_signals.get("safety", 0) * self.WEIGHT_DEFENSE * fid.get("safety", 1.0))
            + (raw_signals.get("test", 0) * t.get("test_weight", 0.5) * fid.get("test", 1.0))
            + (raw_signals.get("doc", 0) * t.get("doc_weight", 0.1) * fid.get("doc", 1.0))
        )

        if attack_hits == 0:
            return 0.0

        # Laplace padding is kept ON TOP of the evidence-mass floor so that files at
        # or above the floor score exactly as before (#2655).
        smoothed_loc = mass_loc + t.get("laplace_smoothing", 20.0)
        # The #1055 `systems_buffer_ratio` (a 0.75 attack discount for every non-tier-1
        # language) is gone (#2717): keyed on `fc < 1.0` it made tier-2/3 files score
        # SAFER than tier 1 above 6/15 attack-weighted hits. The over-firing it was
        # compensating for is now scaled at the source by the per-signal fidelity.
        attack = ((attack_hits + irc) / smoothed_loc) * mp * mem_mp
        defense = defense_hits / smoothed_loc

        net_exposure = attack - defense

        try:
            score = 100.0 / (1.0 + math.exp(-t.get("sigmoid_slope", 4.0) * net_exposure))
        except OverflowError:
            score = 100.0 if net_exposure > 0 else 0.0

        danger_density = (raw_signals.get("high_risk_execution", 0) + raw_signals.get("safety_bypasses", 0)) / mass_loc
        if danger_density > t.get("vulnerability_density_min", 0.03) and attack > defense:
            floor = min(
                t.get("breach_floor_max", 80.0),
                30.0 + (danger_density * t.get("breach_floor_mult", 500.0)),
            )
            score = max(score, floor)

        return max(score, 0.0)

    def _calc_tech_debt(self, loc: int, raw_signals: dict[str, int], irc: int, mp: float) -> float:
        t = self.risk_tuning.get("tech_debt", {})
        good_debt = raw_signals.get("planned_debt", 0)
        bad_debt = raw_signals.get("fragile_debt", 0)

        # --- NEW: UNTRACKED COMPLEXITY (SLOP) ---
        orphans = raw_signals.get("unreferenced_by_name", 0)
        duplicates = raw_signals.get("duplicate_logic", 0)

        if good_debt == 0 and bad_debt == 0 and orphans == 0 and duplicates == 0:
            return 0.0

        # Implicit debt carries a heavier baseline penalty because it is invisible to standard linters
        slop_stress = (orphans * 2.0) + (duplicates * 5.0)

        stress = (
            (good_debt * t.get("good_debt_weight", 1.0))
            + (bad_debt * t.get("bad_debt_weight", 3.0))
            + (irc * t.get("irc_weight", 0.5))
            + slop_stress
        )

        # If there is implicit debt AND acknowledged debt, they multiply each other's severity
        if slop_stress > 0 and (good_debt > 0 or bad_debt > 0):
            stress *= 1.5

        density = (stress / self._mass_loc(loc)) * 100.0
        threshold = t.get("threshold", 5.0)

        try:
            raw_score = 100.0 / (1.0 + math.exp(-t.get("sigmoid_slope", 0.5) * (density - threshold)))
        except OverflowError:
            raw_score = 100.0 if density > threshold else 0.0

        return min(raw_score * mp, 100.0)

    def _calc_documentation(
        self,
        functions: list[dict[str, Any]] | None = None,
        doc_umbrella: float = 0.0,
    ) -> float:
        """The #2908 score contract (docs/risk_documentation_contract.md §1): of the
        units extracted from a file, the weight-share a reader cannot recover from
        documentation. A ratio over units, never a density over lines -- no LOC
        term, no sigmoid, no fidelity/strictness/popularity/silo/path multiplier.

            weight(u)  = (public_weight if public(u) else 1) + reflection_hits(u)
            exposed(u) = weight(u) if not documented(u) else 0
            score      = 100 x sum(exposed) / sum(weight) x (1 - umbrella_shield x doc_umbrella)

        `is_public` / `is_documented` are the Phase-2 per-unit attributes
        (detector.py: the union of api-header match, export list and healed
        orphans; the header-anchored `doc` match). Reflection is the unit's own
        `reflection_metaprogramming` count (#2719, kept where it belongs).
        A file with no extracted units emits 0.0; the reporting layer infers
        `n/a` from the unit count (D6), the convention the corpus tooling
        already uses for rule absence.
        """
        t = self.risk_tuning.get("documentation", {})
        public_weight = t.get("public_weight", 2.0)
        umbrella_shield = t.get("umbrella_shield", 0.5)

        # "Extracted units" is the FUNCTION POPULATION (#2691/#2792), not the
        # slicer's synthetic buckets (`__global_context__`, sqlite's
        # `CREATE_Statement`): a bucket's count scales with statement volume,
        # not with the program, and it is excluded from `function_data` -- so
        # reading it here would both re-import a slicer artifact as a unit
        # (sqlite a/b/c read 100 instead of the declared n/a) and make the
        # score irreproducible from its recorded inputs.
        units = [f for f in functions or [] if not f.get("is_synthetic_slice")]

        total_weight = 0.0
        exposed_weight = 0.0
        for func in units:
            reflection = int(func.get("hit_vector", {}).get("reflection_metaprogramming", 0))
            weight = (public_weight if func.get("is_public") else 1.0) + reflection
            total_weight += weight
            if not func.get("is_documented"):
                exposed_weight += weight

        if total_weight == 0:
            return 0.0

        # The one file-level defence that survives: a folder README/GuideStar
        # umbrella genuinely documents every unit in the folder a little.
        shield = max(0.0, 1.0 - umbrella_shield * doc_umbrella)
        return min(100.0 * (exposed_weight / total_weight) * shield, 100.0)

    def _calc_verification(
        self,
        loc: int,
        is_protected: bool,
        raw_signals: dict[str, int],
        ot: float,
        fid: Mapping[str, float],
        mp: float,
        functions: list[dict[str, Any]],
        test_coverage_map: dict[str, list[dict[str, Any]]],
        umbrella_bonus: float = 0.0,
        popularity: int = 0,
    ) -> float:
        """
        Calculates Verification Risk Exposure by comparing structural function complexity
        against the scope of tests validating it via asymptotic dampening.
        """
        t = self.risk_tuning.get("verification", {})
        ct = t.get("asymptotic_dampener", 1.5)

        total_untested_impact = 0.0
        total_function_impact = 0.0

        if functions:
            for func in functions:
                name = func.get("name", "")
                func_impact = func.get("impact", 0.0)
                total_function_impact += func_impact

                if func_impact == 0:
                    continue

                # Step A: The Base Impact
                hit_vector = func.get("hit_vector", {})
                verification = float(hit_vector.get("test", 0))
                safety = float(hit_vector.get("safety", 0))
                bypassed = float(hit_vector.get("test_skip", 0))

                internal_defenses = (
                    verification * fid.get("test", 1.0) + safety * fid.get("safety", 1.0) - (bypassed * 2.0)
                )
                base_impact = max(func_impact - internal_defenses, 0.0)

                # Step B: The Defensive Ratio (Effective Mass)
                targeting_tests = test_coverage_map.get(name, [])
                effective_test_impact_sum = 0.0

                for test in targeting_tests:
                    # Assertion Density: Ignore empty test shells
                    if test.get("test_hits", 0) == 0:
                        continue

                    # Validation Bypass: Ignore skipped tests
                    if test.get("test_skip_hits", 0) > 0:
                        continue

                    raw_impact = test.get("impact", 0.0)
                    target_count = max(test.get("target_count", 1), 1)

                    # Parameterization Multiplier
                    param_multiplier = 2.0 if test.get("decorators", 0) > 0 else 1.0

                    effective_test_impact_sum += (raw_impact * param_multiplier) / target_count

                defensive_ratio = effective_test_impact_sum / func_impact

                # Step C: The Asymptotic Dampener
                untested_impact = base_impact * (1.0 / (1.0 + (ct * defensive_ratio)))
                total_untested_impact += untested_impact

        # Add file-level danger as raw unverified mass
        file_level_danger = float(raw_signals.get("high_risk_execution", 0))
        total_untested_impact += file_level_danger

        # Step D: Executable Density Normalization & Ecosystem Modifiers
        # Apply the Opacity Tax (ot) directly to the density
        raw_density = (total_untested_impact / self._mass_loc(loc)) * ot

        # The GuideStar Umbrella (Dampener)
        # umbrella_bonus is max 50.0. If bonus is 50, dampener is 0.5.
        guidestar_dampener = max(1.0 - (umbrella_bonus / 100.0), 0.1)

        # Dependency Blast Radius (Amplifier)
        blast_radius = mp + min(popularity * 0.2, 3.0)

        adjusted_density = (raw_density * guidestar_dampener) * blast_radius

        # Step E: Sigmoidal Normalization
        threshold = t.get("threshold_base", 15.0)
        slope = t.get("sigmoid_slope", 0.25)

        try:
            base_score = 100.0 / (1.0 + math.exp(-slope * (adjusted_density - threshold)))
        except OverflowError:
            base_score = 100.0 if adjusted_density > threshold else 0.0

        # Step F: The Path Modifier & Breach Cap
        if mp == 0.0 or is_protected:
            return 0.0

        # Breach Cap: If untested mass is overwhelmingly larger than verified, cap to Fragile (80+)
        if total_untested_impact > (total_function_impact * 0.8) and total_function_impact > 50.0:
            return max(base_score, 80.0)

        return min(base_score, 100.0)

    def update_dead_code_risk(self, parsed_files: list[dict[str, Any]]) -> None:
        """Recompute ``risk_vector[dead_code]`` from repo-wide unreferenced functions (#3266)."""
        if "dead_code" not in self.RISK_SCHEMA:
            return
        dead_idx = self.RISK_SCHEMA.index("dead_code")
        for file_data in parsed_files:
            rv = file_data.get("risk_vector")
            if not isinstance(rv, list) or len(rv) <= dead_idx:
                continue
            if "dead_code" in (file_data.get("mitigations") or ()):
                rv[dead_idx] = 0.0
                continue
            total_loc = float(file_data.get("total_loc") or file_data.get("coding_loc") or 0.0)
            mp_map = (file_data.get("telemetry") or {}).get("multipliers") or {}
            mp = float(mp_map.get("dead", 1.0))
            unref_count = int(file_data.get("unreferenced_functions_count", 0) or 0)
            unref_loc = float(file_data.get("unreferenced_functions_loc", 0.0) or 0.0)
            rv[dead_idx] = round(
                self._calc_graveyard(total_loc, {}, mp, unreferenced_count=unref_count, unreferenced_loc=unref_loc),
                4,
            )

    def _calc_graveyard(
        self,
        total_loc: float,
        _raw_signals: dict[str, int],
        mp: float,
        unreferenced_count: int = 0,
        unreferenced_loc: float = 0.0,
    ) -> float:
        if unreferenced_count <= 0:
            return 0.0

        t = self.risk_tuning.get("dead_code", {})
        dead_lines = max(float(unreferenced_loc), unreferenced_count * t.get("hit_mult", 3.0))
        # Graveyard had its own mass floor before #2655 generalised the idea; the
        # tuning key still wins if set, otherwise the shared floor applies.
        density = (dead_lines / max(total_loc, t.get("safe_mass_floor", self.EVIDENCE_MASS_FLOOR))) * 100.0

        threshold = t.get("threshold_base", 10.0) / max(mp, 0.1)
        try:
            score = 100.0 / (1.0 + math.exp(-t.get("sigmoid_slope", 0.3) * (density - threshold)))
        except OverflowError:
            score = 100.0 if density > threshold else 0.0

        return min(score, 100.0)

    @staticmethod
    def _unmarked_hidden(lang_id: str, functions: list) -> int:
        """#12095: the functions a hidden-by-default language keeps private by leaving the public mark off.

        `is_public` already includes an imported file's uncalled functions, which are credited to `api`, so no
        function counts on both sides of the ratio.
        """
        if lang_id.lower() not in _HIDDEN_BY_DEFAULT:
            return 0
        return sum(1 for f in functions if not f.get("is_public"))

    def _calc_api_exposure(
        self, raw_signals: dict, total_loc: int, popularity: int = 0, unmarked_hidden: int = 0
    ) -> float:
        """
        RISK: Publicly exposed surfaces (api).
        MITIGATION: Internal/Private boundaries (encapsulation markers, or functions hidden by default).
        """
        api_hits = float(raw_signals.get("api", 0))
        encapsulation = float(raw_signals.get("encapsulation", 0)) + unmarked_hidden

        if api_hits == 0:
            return 0.0

        # NET RISK RATIO: Public / (Public + Private)
        exposure_ratio = api_hits / max(api_hits + encapsulation, 1.0)

        # ---> ISOLATED NODE ADJUSTMENT <---
        # If a file exposes 50 APIs but has 0 inbound network edges, it is an isolated node.
        # We dampen the risk. If it has massive popularity, we amplify it.
        if popularity == 0:  # noqa: SIM108 -- block form keeps the inline 80%-reduction rationale readable
            network_multiplier = 0.2  # 80% reduction for orphaned APIs
        else:
            network_multiplier = min(1.0 + (math.log1p(popularity) / 5.0), 2.0)

        # LOGARITHMIC MASS CORRECTION -- floored at the evidence mass (#2655) so six
        # public functions score the same whether they sit in 13 or 49 lines.
        volume_weight = math.log1p(api_hits) / math.log1p(max(float(total_loc), self.EVIDENCE_MASS_FLOOR))

        return min(exposure_ratio * volume_weight * network_multiplier * 100.0, 100.0)

    def _calc_concurrency(
        self,
        loc: int,
        raw_signals: dict[str, int],
        mp: float,
    ) -> float:
        """
        RISK: Threads/Async execution.
        MITIGATION: Mutex/Locks/Semaphores (sync_locks).
        """
        tuning = self.risk_tuning.get("concurrency", {})
        loc_padding = tuning.get("loc_padding", 150)

        raw_concurrency = float(raw_signals.get("concurrency", 0))
        sync_locks = float(raw_signals.get("sync_locks", 0))

        # MITIGATION BALANCE: 1 lock mitigates 1.5 thread spawns.
        net_concurrency = max(0.0, raw_concurrency - (sync_locks * 1.5))

        if net_concurrency == 0:
            return 0.0

        # No language term (#2719): neither a strictness column nor per-file dynamism
        # describes concurrency; the inputs are the file's own spawns and locks.
        density = (net_concurrency / (self._mass_loc(loc) + loc_padding)) * 100.0

        threshold = tuning.get("threshold_base", 4.0)  # Matches your config!
        slope = tuning.get("sigmoid_slope", 0.4)

        return min(self._sigmoid(density, threshold, slope) * 100.0 * mp, 100.0)

    def _calc_state_flux(self, loc: int, raw_signals: dict[str, int], mp: float) -> float:
        """
        RISK: State mutation (flux).
        MITIGATION: Immutability enforcements (freeze_hits).
        """
        tuning = self.risk_tuning.get("state_flux", {})

        # THE FIX: Dropped padding to 0 so mutations immediately impact density
        loc_padding = tuning.get("loc_padding", 0)

        raw_flux = float(raw_signals.get("state_mutation", 0))
        freeze_hits = float(raw_signals.get("immutability_locks", 0))

        # MITIGATION BALANCE: Subtract immutability from raw mutation.
        net_volatility = max(0.0, raw_flux - (freeze_hits * 0.5))

        if net_volatility == 0:
            return 0.0

        # No language term (#2719): mutability-by-default is not a strictness column
        # and dynamism is not mutation; the inputs are the file's own writes and locks.
        density = (net_volatility / (self._mass_loc(loc) + loc_padding)) * 100.0

        threshold = tuning.get("threshold_base", 15.0)
        slope = tuning.get("sigmoid_slope", 0.2)

        return min(self._sigmoid(density, threshold, slope) * 100.0 * mp, 100.0)

    def _calc_spec_alignment(self, raw_signals: dict[str, int], mp: float) -> float:
        entities = raw_signals.get("func_start", 0) + raw_signals.get("class_start", 0)
        # Nothing to specify, nothing misaligned (#2655): a file with no functions or
        # classes (css, yaml, a constants module) used to score a flat 100 because the
        # denominator was floored to 1 and then hidden by the loc/15 dampener.
        if entities == 0:
            return 0.0
        ratio = min(raw_signals.get("spec_exposure", 0) / entities, 1.0)
        return min((1.0 - ratio) * 100.0 * mp, 100.0)

    def _sigmoid(self, density: float, threshold: float, slope: float) -> float:
        """Safely calculates the sigmoid curve with overflow protection for extreme densities."""
        try:
            return 1.0 / (1.0 + math.exp(-slope * (density - threshold)))
        except OverflowError:
            return 1.0 if density > threshold else 0.0

    def _calc_secrets_risk(self, loc: int, raw_signals: dict[str, int], mp: float) -> float:
        """
        Calculates Secrets Risk Exposure (Credential Exposure).
        Looks for hardcoded credentials. Trusts the SecurityLens RHS-string sensor.
        """
        base_leak = raw_signals.get("sec_hardcoded_secrets", 0) * 10.0

        if base_leak == 0:
            return 0.0

        careless_amplifiers = (
            1.0 + raw_signals.get("debug_prints", 0) + raw_signals.get("dead_code", 0) + raw_signals.get("globals", 0)
        )

        # LLM API keys are massive targets. If they are calling APIs without globals, spike the risk.
        if raw_signals.get("llm_api", 0) > 0 and raw_signals.get("globals", 0) == 0:
            careless_amplifiers *= 3.0

        if not getattr(self, "is_paranoid", False) and raw_signals.get("sec_reflection_metaprogramming", 0) == 0:
            careless_amplifiers = min(careless_amplifiers, 2.0)

        leak_mass = base_leak * careless_amplifiers

        # 1. Fetch the decoupled tuning parameters
        t = self.risk_tuning.get("secrets_risk", {})

        # 2. Use the dynamically fetched LOC padding (defaults to 50 because secrets are highly sensitive regardless of file size)
        density = (leak_mass / max(loc + t.get("loc_padding", 50), 1)) * 100.0

        # 3. Use the dynamically fetched thresholds based on the active mode
        if getattr(self, "is_paranoid", False):
            threshold = t.get("paranoid_threshold", 0.5)
            slope = t.get("paranoid_slope", 2.0)
        else:
            threshold = t.get("std_threshold", 3.0)
            slope = t.get("std_slope", 1.0)

        try:
            score = 100.0 / (1.0 + math.exp(-slope * (density - threshold)))
        except OverflowError:
            score = 100.0 if density > threshold else 0.0

        if score < 5.0:
            score = 0.0

        return min(score * mp, 100.0)

    # --------------------------------------------------------------------------
    # REPORTING UTILITIES
    # --------------------------------------------------------------------------

    def generate_forensic_report(self, parsed_files: list[dict[str, Any]]) -> dict[str, Any]:
        """[FORENSIC RANKING] Generates Top/Bottom 3 for dynamically indexed exposures."""
        if not parsed_files:
            return {}
        self.logger.info("Generating forensic exposure rankings...")

        # ====================================================================
        # THE ACTIVE LOGIC FILTER
        # 1. Define the structural assets that should be invisible to risk rankings
        # ====================================================================
        STRUCTURAL_ASSETS = self.asset_masks.get("STRUCTURAL_ASSETS", set())

        # 2. Filter the files to ONLY include active executable logic
        active_files = [
            file_data
            for file_data in parsed_files
            if file_data.get("lang_id", "unknown").lower() not in STRUCTURAL_ASSETS
        ]

        # 3. Fallback: If a repo is *only* markdown/data files, don't crash
        if not active_files:
            active_files = parsed_files

        # ====================================================================
        # (#3112) THE CUMULATIVE RISK COMPOSITE WAS REMOVED HERE
        # ====================================================================
        # It was `sum()` over the whole 13-entry risk_vector -- independently
        # scaled sigmoid percentages added with no weighting and no unit,
        # yielding figures like "Cumulative Risk: 556.29" that mean nothing
        # and cannot be compared between repos.
        #
        # It was not repairable in place. Four of the 13 summands are
        # structurally degenerate on a real scan: spec_match and documentation
        # are ceiling-defaulted where the convention is simply absent (#3111,
        # #3114), and stability/churn are ablated to zero in every scan today
        # (GITGALAXY_DISABLE_GIT_HISTORY; temporal-crucible#29, promotion
        # pending #2987) -- so ~31% of the sum was constant or dead. It also
        # contradicted the post-#2991/#2982 framing: the vectors were renamed
        # to activity/content SURFACE METERS precisely because the per-file
        # standing-risk claim did not survive temporal-crucible validation,
        # and summing them re-created the composite "risk score" that record
        # retired.
        #
        # The question it answered -- "which files deserve attention first" --
        # is legitimate and survives in the LLM brief's ranked-file section,
        # now ordered by structural magnitude and blast radius, which are
        # unit-honest (#3113).
        #
        # --- NEW: CALCULATE SYSTEMIC ARCHITECTURAL BOTTLENECKS ---
        flux_idx = self.RISK_SCHEMA.index("state_flux") if "state_flux" in self.RISK_SCHEMA else -1
        err_idx = self.RISK_SCHEMA.index("safety_score") if "safety_score" in self.RISK_SCHEMA else -1
        doc_idx = self.RISK_SCHEMA.index("documentation") if "documentation" in self.RISK_SCHEMA else -1

        bottlenecks: dict[str, list[dict[str, Any]]] = {
            "cascading_state_mutation": [],
            "fragile_dependency_chain": [],
            "undocumented_critical_path": [],
        }

        for file_data in active_files:
            net = file_data.get("telemetry", {}).get("network_metrics", {})
            raw_rv = file_data.get("risk_vector", [])
            rv = raw_rv if isinstance(raw_rv, list) else []
            p = file_data.get("path", "")

            # #3027: a file enters a ranking only if the metric that ranking
            # multiplies was computed. None (betweenness or closeness past its
            # #3037/#3038 work budget) used to be read as
            # 0.0, filling each list with five zero-score files picked by path
            # order -- a ranking of nothing. A ranking nobody could compute is empty.
            btw = net.get("betweenness_score")
            close = net.get("closeness_score")
            pr = net.get("normalized_blast_radius")

            flux_risk = (
                float(rv[flux_idx])
                if flux_idx >= 0 and len(rv) > flux_idx and isinstance(rv[flux_idx], (int, float))
                else 0.0
            )
            err_risk = (
                float(rv[err_idx])
                if err_idx >= 0 and len(rv) > err_idx and isinstance(rv[err_idx], (int, float))
                else 0.0
            )
            doc_risk = (
                float(rv[doc_idx])
                if doc_idx >= 0 and len(rv) > doc_idx and isinstance(rv[doc_idx], (int, float))
                else 0.0
            )

            if btw is not None:
                bottlenecks["cascading_state_mutation"].append(
                    {
                        "path": p,
                        "score": round(btw * flux_risk, 3),
                        "btw": round(btw, 4),
                        "state_mutation": flux_risk,
                    }
                )
            if close is not None:
                bottlenecks["fragile_dependency_chain"].append(
                    {
                        "path": p,
                        "score": round(close * err_risk, 3),
                        "close": round(close, 4),
                        "err": err_risk,
                    }
                )
            if pr is not None:
                bottlenecks["undocumented_critical_path"].append(
                    {
                        "path": p,
                        "score": round(pr * doc_risk, 3),
                        "pr": round(pr, 4),
                        "doc": doc_risk,
                    }
                )

        bottlenecks["cascading_state_mutation"].sort(key=lambda x: x["score"], reverse=True)
        bottlenecks["fragile_dependency_chain"].sort(key=lambda x: x["score"], reverse=True)
        bottlenecks["undocumented_critical_path"].sort(key=lambda x: x["score"], reverse=True)

        # 4. Generate rankings using ONLY the masked `active_files` list. Dict[str,
        # Any]: this literal's sibling values (file_impact, function_impact,
        # systemic_bottlenecks, ...) are different nested shapes, and mypy's
        # per-key inference on a plain dict literal doesn't keep them distinct
        # the way a TypedDict would -- not worth one for a report this wide.
        report: dict[str, Any] = {
            "exposures": {},
            "file_impact": self._rank_list(active_files, key_path=["file_impact"]),
            "function_impact": self._generate_function_rankings(active_files),
            "systemic_bottlenecks": {k: v[:5] for k, v in bottlenecks.items()},
            # #3112: the "cumulative_risk" key (highest/lowest by summed
            # risk_vector) was removed from this report. `file_impact` above
            # is the unit-honest ranking that replaced it.
        }

        for idx, rk in enumerate(self.RISK_SCHEMA):
            report["exposures"][rk] = self._rank_list(active_files, key_path=["risk_vector", idx])

        return report

    def _get_locational_multipliers(self, path: str) -> dict[str, float]:
        """Matches path against regex configurations and extracts applicable Modifiers."""
        active_multipliers = {}
        bridge = {
            "Cognitive Load Exposure": "cog",
            "Error & Exception Exposure": "safety",
            "Tech Debt Exposure": "debt",
            "Documentation Exposure": "doc",
            "Testing Exposure": "test",
            "Dead Code Exposure": "dead",
            "API Exposure": "api",
            "Concurrency Exposure": "async",
            "State Flux Exposure": "state_mutation",
            "Specification Exposure": "spec",
            "Churn Exposure": "churn",
            # --- SECURITY LENSES ---
            "Obscured Payload Exposure": "obscured",
            "Injection Vector Exposure": "injection",
            "Memory Corruption Exposure": "memory",
            "Hardcoded Secrets Exposure": "secrets",
        }

        for category, modifiers in self.path_modifiers.items():
            signal_key = bridge.get(category)
            if not signal_key:
                continue

            for pattern, multiplier in modifiers:
                if (hasattr(pattern, "search") and pattern.search(path)) or (
                    isinstance(pattern, str) and re.search(pattern, path)
                ):
                    active_multipliers[signal_key] = multiplier
                    break

        return active_multipliers

    def _rank_list(self, parsed_files: list[dict[str, Any]], key_path: list[Any]) -> dict[str, list[dict[str, Any]]]:
        """Extracts top and bottom ranks safely navigating dictionaries and lists."""

        def get_val(f):
            curr = f
            for k in key_path:
                if isinstance(curr, dict):
                    curr = curr.get(k, 0.0)
                elif isinstance(curr, list) and isinstance(k, int) and k < len(curr):
                    curr = curr[k]
                else:
                    return 0.0
            return float(curr) if isinstance(curr, (int, float)) else 0.0

        sorted_files = sorted(parsed_files, key=get_val, reverse=True)
        return {
            "highest": [
                {
                    "name": f.get("name", "unknown"),
                    "path": f.get("path", ""),
                    "value": get_val(f),
                }
                for f in sorted_files[:3]
            ],
            "lowest": [
                {
                    "name": f.get("name", "unknown"),
                    "path": f.get("path", ""),
                    "value": get_val(f),
                }
                for f in reversed(sorted_files[-3:])
            ],
        }

    def _generate_function_rankings(self, parsed_files: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        all_funcs = []
        for f in parsed_files:
            for func in f.get("functions", []):
                if is_population_function(func):  # #4110
                    all_funcs.append(
                        {
                            "name": func.get("name", "anon"),
                            "file": f.get("name", "unknown"),
                            "impact": func.get("impact", 0),
                            "loc": func.get("loc", 0),
                        }
                    )
        all_funcs.sort(key=lambda x: x["impact"], reverse=True)
        return {
            "highest": all_funcs[:3],
            "lowest": all_funcs[-3:] if len(all_funcs) >= 3 else all_funcs,
        }

    def _language_constants(self, lang_id: str) -> tuple[int, float, dict[str, float]]:
        """(Irc, Ot, per-signal Fc) for a language (#2716 / #2718).

        Irc and Ot come from `analysis_lens.LANGUAGE_STRICTNESS` (one Irc per strictness
        gap, `None` rows and unknown languages get none); the Fidelity Coefficients from
        the keyword-rosetta-generated `fidelity_table` (1.0 wherever the corpus has no
        measurement). Dialects resolve through LANGUAGE_FAMILY first, so
        `embedded_python` reads python's rows -- the fall-through to a harsh default
        that opened #2653 no longer exists.
        """
        family = analysis_lens.resolve_language_family(lang_id)
        irc, ot = analysis_lens.strictness_constants(family)
        # Strictness is a property of the language family; fidelity is a property of
        # the RULE SET, and a dialect with its own registry entry (embedded_python has
        # 51 rules to python's 61) was measured on its own -- read its own row first.
        row = FIDELITY_TABLE.get(lang_id) or FIDELITY_TABLE.get(family, {})
        fid = {sig: float(row.get(sig, 1.0)) for sig in self.FIDELITY_SIGNALS}
        return irc, ot, fid

    def _get_dominant_lang(self, composition: dict[str, dict[str, Any]]) -> str:
        if not composition:
            return "mixed"
        # Sort by active structural impact instead of raw lines of code.
        #
        # #2555: documentation languages get their `file_impact` from a *full*
        # line-count basis (`max(total_loc/50, 1.0)`, the STATIC LITERATURE OVERRIDE),
        # so a handful of large plaintext/markdown files can out-rank real source on
        # summed impact even while the COMPOSITION table (which ranks by file count /
        # coding_loc) shows a code language as the clear majority -- producing a report
        # that names PLAINTEXT dominant over JAVASCRIPT 53.8%. A documentation language
        # is never the "dominant language" of a codebase that also contains code, so we
        # take the impact-argmax over code languages first and only fall back to the
        # full set (docs included) when there is no code language present at all.
        doc_languages = {
            lang.lower()
            for lang in self.asset_masks.get("DOCUMENTATION_LANGUAGES", {"markdown", "plaintext", "rst", "text"})
        }
        code_langs = {lang: stats for lang, stats in composition.items() if lang.lower() not in doc_languages}
        ranked = code_langs or composition
        return max(ranked.items(), key=lambda x: x[1].get("impact", 0.0))[0]
