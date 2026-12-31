# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution

import json
import logging
import re
from typing import Any

from gitgalaxy.security.redaction import redact_loose
from gitgalaxy.security.secret_text import REDACTED


class SarifRecorder:
    """
    Translates GitGalaxy's global RAM state into the Static Analysis Results
    Interchange Format (SARIF) 2.1.0 for native enterprise CI/CD integration.
    """

    def __init__(self, version: str = "2.4.0", parent_logger: logging.Logger | None = None):
        self.logger = parent_logger.getChild("sarif_recorder") if parent_logger else logging.getLogger("sarif_recorder")
        self.version = version

    def generate_report(
        self,
        parsed_files: list[dict[str, Any]],
        summary: dict[str, Any],  # noqa: ARG002 -- shared generate_report() call shape across recorders (galaxyscope.py Phase 12); SARIF derives everything from session_meta
        session_meta: dict[str, Any],
        output_path: str,
    ) -> None:
        self.logger.info("SARIF: Translating RAM state to industry-standard SARIF 2.1.0 payload...")

        # 1. Dependency Mode Sensitivity
        is_zero_dep = session_meta.get("zero_dependency_mode", False)
        missing_deps = session_meta.get("missing_dependencies", {})

        # 2. Build the foundational SARIF Schema
        sarif_payload: dict[str, Any] = {
            "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "GitGalaxy Scanner",
                            "version": session_meta.get("engine", f"v{self.version}"),
                            "informationUri": "https://gitgalaxy.io",
                            "rules": self._build_rules_taxonomy(),
                        }
                    },
                    "invocations": [
                        {
                            "executionSuccessful": True,
                            "toolExecutionNotifications": self._build_dependency_notifications(
                                is_zero_dep, missing_deps
                            ),
                        }
                    ],
                    "results": [],
                }
            ],
        }

        results_list = sarif_payload["runs"][0]["results"]

        # 3. Iterate the File Nodes and translate physical detections
        for node in parsed_files or []:
            rel_path = node.get("path", "unknown")
            telemetry = node.get("telemetry", {})
            start_line = node.get("start_line", 1)

            # B. Extract Passive Security Lens Snippets (SAST)
            threat_snippets = telemetry.get("threat_snippets", {})
            threat_locations = telemetry.get("threat_locations", {})
            # #4548: (line, column) of each snippet, aligned with it. The old `locs[idx]` fallback
            # paired the idx-th SNIPPET with the idx-th HIT, which are different lists whenever a
            # duplicate snippet was skipped.
            threat_sites = telemetry.get("threat_sites", {})

            threat_counts = telemetry.get("threat_counts", {})

            for threat_type, snippets in threat_snippets.items():
                total = threat_counts.get(threat_type, 0)
                # Attempt to retrieve exact line locations, matching by raw or sec_ prefixed key
                locs = threat_locations.get(threat_type) or threat_locations.get(f"sec_{threat_type}", [])

                for idx, snippet in enumerate(snippets):
                    # The report gets uploaded and shared: it says where the secret is, not what it is (#12620).
                    shown = redact_loose(snippet)
                    if threat_type == "reflection_metaprogramming":  # it matches any long encoded run, a key included
                        shown = re.sub(r"[A-Za-z0-9+/=_-]{40,}", REDACTED, shown)
                    if threat_type == "entropy":  # dense text of no known kind, so quite possibly a key
                        shown = f"{shown[:4]}...{REDACTED}"
                    # Safely determine severity
                    severity = (
                        "error"
                        if any(x in threat_type for x in ["secret", "injection", "execution", "corruption"])
                        else "warning"
                    )

                    if idx == len(snippets) - 1 and total > len(snippets):  # say what is left out (#12623)
                        shown += f" (listed: {len(snippets)} of {total} matches of this rule in this file)"

                    # Exact site of this snippet; else the legacy hit-line list; else the file's start_line
                    site_list = threat_sites.get(threat_type) or threat_sites.get(f"sec_{threat_type}") or []
                    site = site_list[idx] if idx < len(site_list) else None
                    if site:
                        exact_line, exact_col = site
                    else:
                        exact_line = locs[idx] if idx < len(locs) else start_line
                        exact_col = None

                    results_list.append(
                        {
                            "ruleId": f"GG-SAST-{threat_type.upper()}",
                            "level": severity,
                            "message": {"text": f"Vulnerability signature triggered: {shown}"},
                            "locations": [self._build_location(rel_path, exact_line, exact_col)],
                            "properties": {"category": "Structural SAST"},
                        }
                    )

            # C. Extract AI AppSec Sensor Warnings
            ai_appsec = telemetry.get("ai_appsec", {})
            for warning in ai_appsec.get("critical_warnings", []):
                results_list.append(
                    {
                        "ruleId": "GG-AGENT-VULNERABILITY",
                        "level": "error",
                        "message": {"text": warning},
                        "locations": [self._build_location(rel_path, start_line)],
                        "properties": {"category": "AI Application Security"},
                    }
                )

            # D. Extract Autonomous Guardrails (Dev Agent Firewall)
            guardrails = telemetry.get("ai_guardrails", {})
            for warning in guardrails.get("warnings", []):
                results_list.append(
                    {
                        "ruleId": "GG-AGENT-GUARDRAIL",
                        "level": "warning",
                        "message": {"text": warning},
                        "locations": [self._build_location(rel_path, start_line)],
                        "properties": {"category": "Autonomous Agent Guardrails"},
                    }
                )

        # 4. Write the sealed standardized file to disk
        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(sarif_payload, f, indent=2)
            self.logger.info(f"SARIF: Successfully exported {len(results_list)} findings to {output_path}")
        except Exception as e:
            self.logger.error(f"SARIF: Export failed - {e!s}", exc_info=True)

    def _build_location(self, uri: str, line: int, column: int | None = None) -> dict[str, Any]:
        """Constructs the standard SARIF physical location object.

        `column` is the 1-indexed column of the match. When a finding has no recorded column (a
        file-level finding), the region carries only `startLine`: SARIF consumers then highlight
        the whole line, which is honest, where a hardcoded `startColumn: 1` claimed a column nobody
        measured (#4548).
        """
        region: dict[str, Any] = {"startLine": line}
        if column is not None:
            region["startColumn"] = column
        return {"physicalLocation": {"artifactLocation": {"uri": uri}, "region": region}}

    def _build_dependency_notifications(self, is_zero_dep: bool, missing_deps: dict[str, bool]) -> list[dict[str, Any]]:
        """Injects explicit telemetry into the SARIF runner so auditors know if engines degraded."""
        notifications = []
        if is_zero_dep:
            missing_list = [pkg for pkg, is_missing in missing_deps.items() if is_missing]
            notifications.append(
                {
                    "level": "note",
                    "message": {
                        "text": (
                            f"GitGalaxy executed in Zero-Dependency Mode (missing: {', '.join(missing_list)}). "
                            "Metrics that need those engines were not computed (reported as null / n/a); do not "
                            "read any value shown for them as a measurement. Structural signals, degree counts and "
                            "PageRank are unaffected. Per-field detail: "
                            "https://github.com/squid-protocol/gitgalaxy/blob/main/docs/zero_dependency_mode.md"
                        )
                    },
                    "descriptor": {"id": "GG-SYS-ZERO-DEP"},
                }
            )
        return notifications

    def _build_rules_taxonomy(self) -> list[dict[str, Any]]:
        """
        Maps GitGalaxy's internal rule IDs to standardized descriptions.
        This provides enterprise dashboards with the context needed to display the alerts.
        """
        return [
            {
                "id": "GG-SAST-HARDCODED_SECRETS",
                "shortDescription": {"text": "Hardcoded Cryptographic Secret or Token"},
                "fullDescription": {
                    "text": "A hardcoded credential, API key, or cryptographic secret was detected in the source code."
                },
                "properties": {"tags": ["CWE-798", "security"]},
            },
            {
                "id": "GG-SAST-HIGH_RISK_EXECUTION",
                "shortDescription": {"text": "Dynamic Code Execution (RCE Vector)"},
                "fullDescription": {
                    "text": "Detected usage of dynamic execution (eval, exec, subprocess) which can lead to Remote Code Execution if tainted by user input."
                },
                "properties": {"tags": ["CWE-94", "security"]},
            },
            {
                "id": "GG-SAST-UNPINNED_INSTALL",
                "shortDescription": {"text": "Unpinned Dependency Install in a Pipeline"},
                "fullDescription": {
                    "text": "A CI/pipeline step installs code without a pinned version or hash (pip/npm/gem/go/cargo install with no version, curl | bash, or a uses: that is not a commit SHA). Whatever the registry serves at run time executes in the job that holds the source and secrets."
                },
                "properties": {"tags": ["CWE-829", "CWE-494", "security", "supply-chain"]},
            },
            {
                "id": "GG-SAST-IO",
                "shortDescription": {"text": "Unfiltered Network or Disk I/O"},
                "properties": {"tags": ["CWE-400", "security"]},
            },
            {
                "id": "GG-AGENT-VULNERABILITY",
                "shortDescription": {"text": "Over-Permissioned Autonomous Agent Binding"},
                "fullDescription": {
                    "text": "An AI agent-orchestration framework is bound to raw network/disk I/O write access in a file with low defensive programming density, risking unreviewed autonomous data corruption."
                },
                "properties": {"tags": ["security", "ai-appsec"]},
            },
            {
                "id": "GG-AGENT-GUARDRAIL",
                "shortDescription": {"text": "Guardrail: High-Complexity File (No Autonomous AI Edits)"},
                "fullDescription": {
                    "text": "This file's structural complexity, downstream exposure, or state flux makes it unsafe for autonomous AI agents to edit. Human-in-the-Loop (HITL) supervision is strictly required to prevent architectural degradation or hallucinated logic."
                },
                "properties": {"tags": ["architecture", "ai-guardrail", "hitl-required"]},
            },
            # Additional mappings will automatically fall back to the ruleId string in the UI if not explicitly defined here
        ]
