---
description: "> **Status:** This metric no longer exists. `obscured_payload` and its"
---
# Obscured Payload Exposure — REMOVED (#1020)

> **Status:** This metric no longer exists. `obscured_payload` and its
> `_calc_obscured_payload()` implementation were deleted by
> [#1020](https://github.com/squid-protocol/gitgalaxy/issues/1020). There is no
> obscured-payload column, no entry in `RISK_SCHEMA`, and nothing in the engine computes
> this score. `grep -rn "_calc_obscured_payload" --include=*.py gitgalaxy/` returns nothing.
>
> This page is kept as a historical record rather than deleted, so the reasoning survives.
> **Do not implement against anything below the line — it documents removed code.**

## Why it was removed

#1020 removed five metrics — `prompt_injection`, `agentic_rce`, `injection_surface`,
`obscured_payload` and `memory_corruption` — because each combined unrelated regex hits in
the same file into a claim the engine cannot prove. GitGalaxy has no data-flow tracking, so
"obfuscation plus intent in one file" is co-location, not a hidden payload.

## What exists instead

The `sec_*` observers this metric weighted are still counted by
`gitgalaxy/security/security_lens.py` and persisted as `file_data` columns: counts of
observed shapes, not verdicts. See [the security lens page](02-06-security-lens.md). Lines of
250+ characters are read by a second pass, in pieces; `dead_code` and `homoglyphs` are not checked
on them.
The archetype multiplier the pseudo-code below appeared to read (`CONTEXT_VIOLATION_MATRIX`)
was dead config and was removed (#1090); the contextual-drift check was retired in #4106.

---

# Historical record: the removed design

*Everything below describes code deleted in #1020. Retained for provenance only.*

### Engineering Summary
Evaluates source code for obfuscation techniques, evasion patterns, and high-risk execution capabilities. The metric identifies modules that combine code hiding mechanisms (metaprogramming, reflection, bitwise operations, shadow imports, file extension mismatches) with high-risk capabilities (dynamic code execution, data exfiltration, safety bypasses). This subsystem evaluates the input signals to calculate a formalized risk score. In GitGalaxy, this subsystem is known as the Obscured Payload Exposure metric.

### Purpose
The metric calculates a density-based risk score (0-100) to flag files containing high-risk logic patterns and architectural deviations.

### Problem Being Solved
Unmitigated anti-patterns and vulnerabilities often lead to hard-to-debug bugs and security flaws. By statically analyzing the codebase, this subsystem proactively identifies hazardous logic.

### Design
Signals are grouped into two primary categories—Obfuscation and Intent:

| Threat Vector | Signal Key | Weight | Category | Description |
| :--- | :--- | :--- | :--- | :--- |
| **Metaprogramming** | `sec_reflection_metaprogramming` | **5.0x** | Obfuscation | Dynamic evaluation, reflection, or proxy manipulation. |
| **Bitwise Ops** | `sec_bitwise_ops` | **2.0x** | Obfuscation | Complex bitwise masking or encoding structures. |
| **Dead Code** | `sec_dead_code` | **2.0x** | Obfuscation | Graveyard code or unused blocks used to hide payloads. |
| **Shadow Imports** | `sec_shadow_imports` | **10.0x** | Evasion | Dynamic or hidden module loading mechanisms. |
| **Extension Mismatch** | `sec_extension_mismatch` | **20.0x** | Evasion | Mismatch between file extension and actual format (strong evasion indicator). |
| **Homoglyphs** | `sec_homoglyphs` | **1.0x** | Obfuscation | Lookalike Unicode characters (forgiven in scientific libraries). |
| **Safety Bypasses** | `sec_safety_bypasses` | **3.0x** | Intent | Explicit suppression of runtime security or type checks. |
| **Exfiltration** | `sec_io` | **4.0x** | Intent | Unbounded network or filesystem output operations. |
| **High-Risk Exec** | `sec_high_risk_execution` | **5.0x** | Intent | Direct invocation of dynamic evaluation sinks (`eval`, `exec`, shell command execution). |
| **State Mutation** | `sec_state_mutation` | **3.0x** | Intent | Dynamic modification of core execution state. |
| **Hardcoded Secrets** | `sec_hardcoded_secrets` | **1.5x** | Intent | Embedded API keys, tokens, or credentials. |

& Safeguards

##### 1. Biaxial Mass Grouping
Threat signals are grouped into Obfuscation Mass and Intent Mass:

$$\text{ObfuscationMass} = (\text{reflection} \times 5.0) + (\text{bitwise} \times 2.0) + (\text{dead\_code} \times 2.0) + (\text{shadow\_imports} \times 10.0) + (\text{extension\_mismatch} \times 20.0) + (\text{homoglyphs} \times 1.0)$$

$$\text{IntentMass} = (\text{safety\_bypasses} \times 3.0) + (\text{io} \times 4.0) + (\text{high\_risk\_exec} \times 5.0) + (\text{state\_mutation} \times 3.0) + (\text{secrets} \times 1.5)$$

##### 2. Scientific & Cryptography Shields
* **Scientific Code Shield:** Scientific/math libraries naturally use complex symbols and high entropy. The obfuscation mass is divided by `1.0 + (scientific * 2.0)`.
* **Cryptography Shield:** Cryptographic implementations naturally exhibit high entropy. Mass is divided by `1.0 + (cryptography * 5.0)`.
* **Professionalism Quotient:** Well-documented code containing safety blocks (`doc * 0.5 + safety`) reduces threat mass: $\text{prof\_dampener} = 1.0 + (\text{docs\_and\_safety} \times 0.05)$.

##### 3. Non-Paranoid Mode Filter & Contextual Drift
* If non-paranoid mode is active:
  * If obfuscation is present without intent, threat mass is scaled down to $5\%$ ($\times 0.05$).
  * If intent is present without obfuscation, threat mass is scaled down to $10\%$ ($\times 0.10$).
* **Contextual Drift Anomaly (retired, #4106):** this multiplied threat mass by $\text{local\_drift} / \text{global\_drift}$ when that ratio exceeded 1.5. The per-language model behind `local_drift` was never applied after #3061 and has been removed, so the check could not fire and is gone.

##### 4. Sigmoid Mapping
Density is computed against padded lines of code ($\text{LOC} + 150$) and mapped through a sigmoid curve:

$$\text{Density} = \left( \frac{\text{TotalThreatMass}}{\max(\text{LOC} + 150, 1)} \right) \times 100.0$$

Standard mode uses a threshold of $15.0$ and slope of $1.0$; paranoid mode uses a threshold of $2.0$ and slope of $1.5$.

```python
def _calc_obscured_payload(
    self,
    loc: int,
    raw_signals: dict[str, int],
    mp: float,
) -> float:
    """
    Calculates Obscured Payload Exposure (Malicious Intent Density).
    """
    obfuscation_indicators = (raw_signals.get("sec_reflection_metaprogramming", 0) * 5.0) + (
        raw_signals.get("sec_bitwise_ops", 0) * 2.0
    )
    malicious_payload = raw_signals.get("sec_safety_bypasses", 0) * 3.0
    exfiltration = raw_signals.get("sec_io", 0) * 4.0
    rce_indicators = raw_signals.get("sec_high_risk_execution", 0) * 5.0
    state_corruption = raw_signals.get("sec_state_mutation", 0) * 3.0
    dead_code_threat = raw_signals.get("sec_dead_code", 0) * 2.0
    secrets = raw_signals.get("sec_hardcoded_secrets", 0) * 1.5

    evasion_indicators = (raw_signals.get("sec_shadow_imports", 0) * 10.0) + (
        raw_signals.get("sec_extension_mismatch", 0) * 20.0
    )
    homoglyph_threat = raw_signals.get("sec_homoglyphs", 0) * 1.0

    obfuscation_mass = obfuscation_indicators + dead_code_threat + evasion_indicators + homoglyph_threat
    intent_mass = malicious_payload + exfiltration + rce_indicators + state_corruption + secrets

    # Scientific shield dampener
    science_dampener = 1.0 + (raw_signals.get("scientific", 0) * 2.0)
    obfuscation_mass = obfuscation_mass / science_dampener

    total_threat_mass = obfuscation_mass + intent_mass

    if total_threat_mass == 0:
        return 0.0

    if not getattr(self, "is_paranoid", False):
        if obfuscation_mass > 0 and intent_mass == 0:
            total_threat_mass *= 0.05
        elif intent_mass > 0 and obfuscation_mass == 0:
            total_threat_mass *= 0.10

    # Documentation and safety dampener
    docs_and_safety = (raw_signals.get("doc", 0) * 0.5) + raw_signals.get("safety", 0)
    prof_dampener = 1.0 + (docs_and_safety * 0.05)
    crypto_dampener = 1.0 + (raw_signals.get("cryptography", 0) * 5.0)

    total_threat_mass = (total_threat_mass / prof_dampener) / crypto_dampener

    t = self.risk_tuning.get("obscured_payload", {})
    density = (total_threat_mass / max(loc + t.get("loc_padding", 150), 1)) * 100.0

    if getattr(self, "is_paranoid", False):
        threshold = t.get("paranoid_threshold", 2.0)
        slope = t.get("paranoid_slope", 1.5)
    else:
        threshold = t.get("std_threshold", 15.0)
        slope = t.get("std_slope", 1.0)

    try:
        score = 100.0 / (1.0 + math.exp(-slope * (density - threshold)))
    except OverflowError:
        score = 100.0 if density > threshold else 0.0

    return min(score * mp, 100.0)
```

**Risk Classification:**
* 🟦 **LOW (Score 0–19):** Explicit, standard code flow using standard imports, explicit typing, and transparent control paths.
* 🟨 **MODERATE (Score 40–59):** Standard reflection or metaprogramming in framework code, mitigated by documentation and safety checks.
* 🟥 **VERY HIGH (Score 80–100):** High obfuscation paired with execution/exfiltration intent, or active evasion indicators (e.g., extension mismatch).

### Pipeline Integration
Inputs received include raw static analysis signals from the AST parser and contextual multipliers. Outputs produced are a normalized risk score (0-100). The subsystem depends on upstream token parsers that feed AST information into the signal processor.
```mermaid
flowchart LR
    A[AST Parser] --> B[Signal Processor]
    B --> C[Obscured Payload Exposure Metric]
    C --> D[Risk Score Output]
```

### Tradeoffs
* Chose static keyword counting and heuristic multipliers over dynamic symbolic execution to prioritize speed across large codebases.
* Specific weights are fixed heuristics that balance safety against over-penalization, sacrificing precise dynamic validation for constant-time calculation.

### Limitations
* Detection is strictly reliant on recognized keywords and standard patterns.
* Cannot dynamically confirm actual vulnerabilities or trace deep runtime dataflows.
* May produce false positives in non-standard or heavily abstracted codebases.

### Performance Notes
The calculation operates in $O(1)$ time leveraging pre-computed token counts, making it suitable for real-time risk profiling on massive codebases.

### Future Work
* Planned improvements include integrating static dataflow tracing to verify execution paths and reduce false positives.
* Expand language support and framework-specific annotations.

### Related Components
* **[Signal Processor Module](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/metrics/signal_processor.py)**
* **[GitGalaxy Platform](https://gitgalaxy.io/)**
* **[⬅️ Back to Master Index](index.md)**
