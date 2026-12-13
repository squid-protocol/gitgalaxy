# GitGalaxy: DevSecOps Action

[![Marketplace](https://img.shields.io/badge/GitHub-Marketplace-blue.svg)](#)
[![Architecture](https://img.shields.io/badge/Architecture-AST--Free_Physics-00BFFF.svg)](#)

Gitgalaxy is a static analysis tool that can assess full repos, comprised of mixes of [66 languages](README.md#languages) and map out the architecture, provide risk exposures and actionable fixes to lower those exposures. The result is a deterministic knowledge graph of the repository, built without ever requiring the code to compile. 

This GitHub Action drops our security sentinels, AI-agent guardrails, and architectural cartography tools directly into your CI/CD pipeline, and can automatically generate living architectural documentation.

For a deep dive into the methodology, see [The blAST Paradigm](docs/wiki/01-03-the-blast-paradigm.md) and our [Security Landscape Overview](docs/wiki/04-00-security_landscape.md).

---

## The "Golden Path" (Recommended Pipeline)

For standard PR gating, use the **3-job sentinel pipeline**: `vault-sentinel`, `xray-inspector`, and `import-policy-gate` run in parallel and are designed to fail the build (the gate cannot yet: see below).

> **The gate job checks nothing at the template's current pin.** The pinned action installs v2.11.0, where the command is named `supply-chain-firewall` (the templates pass that name; `import-policy-gate` is not in a release yet). That version's standalone CLI always passes, even on a blacklisted import ([#8428](https://github.com/squid-protocol/gitgalaxy/issues/8428), fixed after v2.11.0). A green `import-policy-gate` job is not a passed check.

Rather than pasting the workflow here (which is exactly how our version pins drifted out of sync last time), use the maintained template directly:

**➡️ [`templates/github/gitgalaxy-pipeline.yml`](templates/github/gitgalaxy-pipeline.yml)** — copy this file to `.github/workflows/gitgalaxy-pipeline.yml` in your repo.

> **Note on trigger:** the shipped template runs `on: push: branches: [main]` — it reports on code *after* it lands on `main`, not before. If you want these gates to actually block a merge rather than report after the fact, change the trigger to `on: pull_request` before adopting it. We kept `push` as the default because it's the lower-friction starting point, but it's worth a deliberate decision, not an assumption.

### Advanced: Autonomous Architecture Docs

If you also want GitGalaxy to keep an LLM-readable architecture brief up to date automatically, add a 4th job that runs *after* all three gates pass, and commits the brief back to `docs/` on `main`:

```yaml
  architectural-report:
    name: Autonomous LLM Brief
    needs: [vault-sentinel, xray-inspector, import-policy-gate]
    runs-on: ubuntu-latest
    permissions:
      contents: write # This job pushes to main — grant this scope deliberately
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0 # Required to calculate historical Volatility/Churn

      - name: Generate GalaxyScope LLM Brief
        uses: squid-protocol/gitgalaxy@f674bfffe73180187bc5a3f18b5fd3f2652b1557 # main 2026-10-24, as the template
        with:
          tool: 'galaxyscope'
          target: '.'
          args: '--llm-only'
          full_precision: 'true'

      - name: Commit and Push LLM Brief to Main
        run: |
          mkdir -p docs
          mv *_galaxy_llm.md docs/gitgalaxy_architecture_brief.md || true

          git config --global user.name "github-actions[bot]"
          git config --global user.email "github-actions[bot]@users.noreply.github.com"
          git add docs/gitgalaxy_architecture_brief.md

          # Only commit and push if the architecture actually changed
          git diff --quiet && git diff --staged --quiet || (git commit -m "docs: auto-update LLM architectural brief" && git push)
```

This is genuinely optional, and separate for a reason: it's the only job in this file with write access to your repo, running unattended. Add it once you're comfortable with the base 3-job pipeline, not as your first step.

---

## The Arsenal: Tool Directory

The `tool` input determines which GitGalaxy program executes. Choose the right tool for your specific pipeline stage:

### 1. The Orchestrator (Reporting & Observability)
* **[`galaxyscope`](docs/wiki/01-02-galaxyscope-cli-reference.md)** (alias: `blast`): The core mapping engine. It calculates the 13 per-file structural vectors ([reference](docs/vectors.md)) and generates outputs (LLM Markdown Briefs, GPU Payloads, SQLite DBs, SARIF, and CycloneDX SBOM via `--sarif-only`/`--sbom-only`). *Reports only by default: it fails the pipeline only when you pass a gate (`--fail-on-secrets`, `--max-risk-exposure`, `--max-systemic-threat`), on full and `--incremental` scans alike.* `--fail-on-secrets` fails on a detected secret, not on every secret: files the scan excludes and unsupported file types are never read ([known blind spots](docs/known_blind_spots.md)). There is no ML threat classification: the classifier and `--fail-on-malware` were removed.

### 2. The Sentinels (Build-Breaking Gates)
*These tools are designed to `sys.exit(1)` and break the build instantly if a threat is detected.*
* **[`vault-sentinel`](docs/wiki/04-04-vault-sentinel.md)**: High-speed secrets scanner. Drops the hammer on hardcoded API keys, exposed `.env` variables, and cryptographic vault leaks.
* **[`xray-inspector`](docs/wiki/04-05-binary-anomaly-detector.md)**: Binary and Obfuscation scanner. Hunts for high-entropy encrypted payloads, sub-atomic XOR loops, and hidden executables disguised via magic byte mismatches (e.g., malware hidden in a `.png`).
* **[`import-policy-gate`](docs/wiki/04-03-import-policy-gate.md)**: Import and secrets gate. It checks imports against a blacklist (audit mode; `BLACKLISTED_IMPORTS` ships empty) or an allowlist (strict mode), and flags files whose `secrets_risk` is 50 or more. It does not look for steganography or tainted I/O. The CLI built from current source, which `tool: import-policy-gate` runs with `version: local`, exits 1 on a counted threat (no release does yet, see the note above); inside a plain `galaxyscope` scan the result is recorded but does not fail the scan. Its [remaining gaps](gitgalaxy/tools/supply_chain_security/README.md) are listed with the tool.

### 3. AI Agent Guardrails
These are not separate `tool` values. They run inside `galaxyscope` as its Phase 5, off by default: pass `args: '--ai-guardrails'` ([AI AppSec sensor](docs/wiki/02-17-ai-appsec-sensor.md), [dev-agent firewall](docs/wiki/02-18-dev-agent-firewall.md)). The prompt-injection and agentic-RCE detectors these once described were removed (#1020, #1102).

### 4. Specialized Hunters & Artifacts (Targeted Audits)
* **[`api-network-map`](docs/wiki/04-01-full-api-network-map.md)**: Compares physical source-code routing against official OpenAPI/Swagger specs to hunt down undocumented **Shadow APIs** (Security Risks) and **Ghost APIs** (Audit Bloat).
* **[`pii-leak-hunter`](docs/wiki/04-06-pii-leak-hunter.md)**: A high-velocity streaming binary scanner for massive, single files. Scrubs database dumps or raw production logs for exposed VISA, Mastercard, SSN, and AWS keys, generating a safely masked evidence log.
* **[`log-scanner`](docs/wiki/04-07-log-scanner.md)** *(in the pinned v2.11.0 release, use `terabyte-log-scanner`, which stays as a deprecated alias for one release)*: Streams large server or mainframe logs in bounded memory and matches them against a list of program names from a static scan, to confirm whether code flagged as dead actually runs.

---

## Inputs & Configuration

Configure the GitGalaxy action via the `with` block in your workflow step.

| Input | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `tool` | Yes | `galaxyscope` | The specific executable to run (see Tool Directory above). |
| `target` | Yes | `.` | The directory or specific file path to scan. |
| `args` | No | `""` | Additional CLI arguments passed directly to the tool. |
| `version` | No | `latest` | `latest` installs the hash-pinned release the action ships with (`templates/requirements/`, `--require-hashes`). An explicit version (see [GitHub Releases](https://github.com/squid-protocol/gitgalaxy/releases)) is exact-pinned but not hash-verified, and a release older than the `full` extra silently runs in Zero-Dependency Mode even with `full_precision: 'true'`. |
| `full_precision` | No | `false` | Set to `'true'` to install the optional engines (`tiktoken`, `pyyaml`) for token counts. There is no ML threat inference: the XGBoost classifier was removed on 2026-11-19, research pending (#8430). Graph metrics such as Blast Radius need none of them. |

### Understanding the `--paranoid` Flag

When passing arguments via `args`, the `--paranoid` flag raises the sensitivity of hardcoded-secret scoring. See the [CLI contract](docs/wiki/01-02-galaxyscope-cli-reference.md).

* **Standard Mode (Omitted):** The default `secrets_risk` threshold of 3.0 and slope of 1.0. This is the recommended setting for standard blocking pipelines.
* **Paranoid Mode (`--paranoid`):** Lowers the `secrets_risk` threshold to 0.5, raises its slope to 2.0, and lifts the 2.0 cap on its amplifiers, so secrets score higher and more false positives appear. No other vector or threshold changes. Use it for security audits and sandbox evaluations of third-party code. `--paranoid` changes scores only; it fails a build only alongside a gate such as `--fail-on-secrets`.

---

## Advanced Integration Examples

The snippets below pin the action to the same commit as [`templates/github/gitgalaxy-pipeline.yml`](templates/github/gitgalaxy-pipeline.yml); when that template's pin moves, use its new SHA here too. No release tag ships the hash-pinned lockfiles yet (see the template's header note).

### CycloneDX SBOM Generation
Generate a physical-verified CycloneDX SBOM to attach to a release. SBOM generation is native to `galaxyscope` — see the [SBOM generator reference](docs/wiki/04-02-sbom-generator.md).

```yaml
      - name: Generate Physical SBOM
        uses: squid-protocol/gitgalaxy@f674bfffe73180187bc5a3f18b5fd3f2652b1557 # main 2026-10-24, as the template
        with:
          tool: 'galaxyscope'
          target: '.'
          args: '--sbom-only'

      - name: Upload SBOM Artifact
        uses: actions/upload-artifact@v4
        with:
          name: project-sbom
          path: '*_sbom.json'
```

### AI Guardrail Audit
Run the AI guardrails (Phase 5) as part of the scan, for a repository with an AI or agentic surface.

```yaml
      - name: AI Guardrail Audit
        uses: squid-protocol/gitgalaxy@f674bfffe73180187bc5a3f18b5fd3f2652b1557 # main 2026-10-24, as the template
        with:
          tool: 'galaxyscope'
          target: '.'
          args: '--ai-guardrails'
```

### Shadow API Hunter
Automatically audit Pull Requests to ensure developers aren't silently exposing new endpoints without updating the Swagger documentation.

```yaml
      - name: Shadow API Audit
        uses: squid-protocol/gitgalaxy@f674bfffe73180187bc5a3f18b5fd3f2652b1557 # main 2026-10-24, as the template
        with:
          tool: 'api-network-map'
          target: '.'
          # Optional: Point directly to a swagger file, or use --merge-all for monorepos
          args: '--swagger ./docs/openapi.yaml'
```
