# GitGalaxy: DevSecOps Action

[![Marketplace](https://img.shields.io/badge/GitHub-Marketplace-blue.svg)](#)
[![Architecture](https://img.shields.io/badge/Architecture-AST--Free_Physics-00BFFF.svg)](#)

Gitgalaxy is a static analysis tool that can assess full repos, comprised of mixes of [66 languages](README.md#languages) and map out the architecture, measure each file's structural surface. The result is a deterministic knowledge graph of the repository, built without ever requiring the code to compile. 

This GitHub Action drops our security sentinels, AI-agent guardrails, and architectural cartography tools directly into your CI/CD pipeline, and can automatically generate living architectural documentation.

For a deep dive into the methodology, see [The blAST Paradigm](docs/wiki/01-03-the-blast-paradigm.md) and our [Security Landscape Overview](docs/wiki/04-00-security_landscape.md).

---

## The "Golden Path" (Recommended Pipeline)

For standard PR gating, use the **3-job sentinel pipeline**: `check secrets`, `check binaries` and `check imports` run in parallel and can fail the build.

> **The import gate blocks no import until you list some.** Add `BLACKLISTED_IMPORTS` under `galaxyscope:` in `.galaxyscope.yaml`, and pass `args: '--config .galaxyscope.yaml'`. It also fails on a file whose `secrets_risk` is 50 or more.

> **Moving from an older pin?** The Action installs v2.14.4. Pins that install v2.14.2 or earlier can write secrets from your code into their reports, and v2.14.3 hides some mainframe program names. With v2.11.0 the import gate never failed a build ([#8428](https://github.com/squid-protocol/gitgalaxy/issues/8428)). A build that passed may now fail. The older command names, such as `vault-sentinel`, still work.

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
        uses: squid-protocol/gitgalaxy@a2992d707f1a4430a510bdd80d1baea780c75153 # as the template
        with:
          tool: 'scan'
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
* **[`scan`](docs/wiki/01-02-galaxyscope-cli-reference.md)**: The core mapping engine. It calculates the 13 per-file structural vectors ([reference](docs/vectors.md)) and generates outputs (LLM Markdown Briefs, GPU Payloads, SQLite DBs, SARIF, and CycloneDX SBOM via `--sarif-only`/`--sbom-only`). *Reports only by default: it fails the pipeline only when you pass a gate (`--fail-on-secrets`, `--max-systemic-threat`), on full and `--incremental` scans alike.* `--fail-on-secrets` fails on a detected secret, not on every secret: files the scan excludes and unsupported file types are never read ([known blind spots](docs/known_blind_spots.md)). There is no ML threat classification: the classifier and `--fail-on-malware` were removed.

### 2. The Sentinels (Build-Breaking Gates)
*These tools are designed to `sys.exit(1)` and break the build instantly if a threat is detected.*
* **[`check secrets`](docs/wiki/04-04-vault-sentinel.md)**: High-speed secrets scanner. Drops the hammer on hardcoded API keys, exposed `.env` variables, and cryptographic vault leaks.
* **[`check binaries`](docs/wiki/04-05-binary-anomaly-detector.md)**: Binary and Obfuscation scanner. Hunts for high-entropy encrypted payloads, sub-atomic XOR loops, and hidden executables disguised via magic byte mismatches (e.g., malware hidden in a `.png`).
* **[`check imports`](docs/wiki/04-03-import-policy-gate.md)**: Import and secrets gate. It checks imports against a blacklist (audit mode; `BLACKLISTED_IMPORTS` ships empty) or an allowlist (strict mode), and flags files whose `secrets_risk` is 50 or more. It does not look for steganography or tainted I/O. It exits 1 on a counted threat; inside a plain `scan` the result is recorded but does not fail the scan. Its [remaining gaps](gitgalaxy/tools/supply_chain_security/README.md) are listed with the tool.

### 3. AI Agent Guardrails
These are not separate `tool` values. They run inside `scan` as its Phase 5, off by default: pass `args: '--ai-guardrails'` ([AI AppSec sensor](docs/wiki/02-17-ai-appsec-sensor.md), [dev-agent firewall](docs/wiki/02-18-dev-agent-firewall.md)). The prompt-injection and agentic-RCE detectors these once described were removed (#1020, #1102).

### 4. Specialized Hunters & Artifacts (Targeted Audits)
* **[`check apis`](docs/wiki/04-01-full-api-network-map.md)**: Compares physical source-code routing against official OpenAPI/Swagger specs to hunt down undocumented **Shadow APIs** (Security Risks) and **Ghost APIs** (Audit Bloat).
* **[`logs pii`](docs/wiki/04-06-pii-leak-hunter.md)**: A high-velocity streaming binary scanner for massive, single files. Scrubs database dumps or raw production logs for exposed VISA, Mastercard, SSN, and AWS keys, generating a safely masked evidence log.
* **[`logs search`](docs/wiki/04-07-log-scanner.md)**: Streams large server or mainframe logs in bounded memory and matches them against a list of program names from a static scan, to confirm whether code flagged as dead actually runs.

---

## Inputs & Configuration

Configure the GitGalaxy action via the `with` block in your workflow step.

| Input | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `tool` | Yes | `scan` | The `gitgalaxy` command to run (see Tool Directory above). |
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

The snippets below pin the action to the same commit as [`templates/github/gitgalaxy-pipeline.yml`](templates/github/gitgalaxy-pipeline.yml); when that template's pin moves, use its new SHA here too.

### CycloneDX SBOM Generation
Generate a physical-verified CycloneDX SBOM to attach to a release. SBOM generation is native to `scan` — see the [SBOM generator reference](docs/wiki/04-02-sbom-generator.md).

```yaml
      - name: Generate Physical SBOM
        uses: squid-protocol/gitgalaxy@a2992d707f1a4430a510bdd80d1baea780c75153 # as the template
        with:
          tool: 'scan'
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
        uses: squid-protocol/gitgalaxy@a2992d707f1a4430a510bdd80d1baea780c75153 # as the template
        with:
          tool: 'scan'
          target: '.'
          args: '--ai-guardrails'
```

### Shadow API Hunter
Automatically audit Pull Requests to ensure developers aren't silently exposing new endpoints without updating the Swagger documentation.

```yaml
      - name: Shadow API Audit
        uses: squid-protocol/gitgalaxy@a2992d707f1a4430a510bdd80d1baea780c75153 # as the template
        with:
          tool: 'check apis'
          target: '.'
          # Optional: Point directly to a swagger file, or use --merge-all for monorepos
          args: '--swagger ./docs/openapi.yaml'
```
