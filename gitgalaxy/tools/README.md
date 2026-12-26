# GitGalaxy tools

[GitGalaxy](../../README.md) / [gitgalaxy](../README.md) / **tools**

This folder holds the command-line tools built on the GitGalaxy engine: the CICS and COBOL to Java translator, the offline readiness scanner, and the security, API, and log audit tools.

## In this folder

| Tool folder | What it does | Commands |
|---|---|---|
| [`cobol_to_java/`](cobol_to_java/README.md) | Generates a Spring Boot project from verified facts and translates COBOL and CICS with fixed rules and no model (`det`). A model or human porter is opt-in. Checks each ported program against the original COBOL under GnuCOBOL and reports an evidence level (`L0` to `L5`). | `gitgalaxy cobol to-java`, `python -m gitgalaxy.tools.cobol_to_java.port_runner` (not a console script) |
| [`readiness/`](readiness/README.md) | Assesses a COBOL and CICS estate offline and read-only. Tags programs across 5 CICS eras (`era_tags.py`), counts whole translations and holes, and validates that the report holds no source text. | `gitgalaxy assess` |
| [`cobol_to_cobol/`](cobol_to_cobol/README.md) | Expands copybooks, extracts `GalaxyIR` record layouts, parses CSD and twelve CICS macro table families (`DFHSIT`, `PCT`, `PPT`, `FCT`, `DCT` and more), finds dead code, and generates PostgreSQL DDL and least-privilege JCL. | `gitgalaxy cobol refractor` |
| [`supply_chain_security/`](supply_chain_security/README.md) | Gates the repo's own imports against block and allow lists plus one secrets-risk score, scans for exposed keys, and flags magic-byte mismatches, embedded executable headers and high-entropy data. | `gitgalaxy check imports`, `gitgalaxy check secrets`, `gitgalaxy check binaries` |
| [`network_auditing/`](network_auditing/README.md) | Extracts HTTP routes from web framework code and compares them with OpenAPI or Swagger specs to list undocumented endpoints. | `gitgalaxy check apis` |
| [`log_scanning/`](log_scanning/README.md) | Streams large log files in bounded memory to mask PII patterns and to search for keywords such as program names. | `gitgalaxy logs pii`, `gitgalaxy logs search` |

## Mainframe tools, in order

The mainframe toolchain spans three folders that run in sequence.

1. **Assess ([`readiness/`](readiness/README.md)).** `gitgalaxy assess /path/to/estate` runs locally under a socket guard. It classifies every program from Era 0 (CICS macro level) through Era 4 (Enterprise COBOL channels, containers, web, and async APIs). It writes a schema-validated JSON report, with keyed-hash name redaction under `--redact`.
2. **Extract ([`cobol_to_cobol/`](cobol_to_cobol/README.md)).** `gitgalaxy cobol refractor /path/to/estate --scan` joins the engine's structural database with copybook-expanded record layouts, BMS screen maps, JCL dataset bindings, and CICS CSD and macro tables. The result is a staging directory with a verified `skeleton.json`.
3. **Translate and check ([`cobol_to_java/`](cobol_to_java/README.md)).** `gitgalaxy cobol to-java <staging-dir>` generates the Spring Boot skeleton and a `migration_worklist.md` for any unverified fact. `port_runner run --backend det` translates the business logic with no model. `port_runner prove` runs the COBOL (under GnuCOBOL plus CICS, Db2 and LE models) and the Java side by side and writes `evidence.json`. The oracle is GnuCOBOL, not z/OS.

## Security, API, and log tools

- **[`supply_chain_security/`](supply_chain_security/README.md)**
  - `gitgalaxy check imports` gates the repository's own imports (audit-mode blocklist, strict-mode allowlist) and one behavioral score, `secrets_risk` >= 50. It does not read `node_modules` or `venv`, and it does not check network calls or typosquatting. Run standalone it reads no manifests, so it does not check install hooks. It exits 1 when it counts a threat (#8595; before that fix it never blocked, #8428).
  - `gitgalaxy check secrets` is a two-stage secrets scanner. It blocks files by name, then applies the `hardcoded_secrets` regexes plus its own `EXTRA_SECRETS` patterns. It runs no entropy check.
  - `gitgalaxy check binaries` runs magic-byte and embedded-header checks, entropy thresholds (string literals 4.8, raw bytes 7.95, dense text runs 5.0) and an indexed-XOR trap.
- **[`network_auditing/`](network_auditing/README.md)**: `gitgalaxy check apis` compares extracted controller routes (Spring, Express, FastAPI, Flask, Go and others) with committed OpenAPI or Swagger specs.
- **[`log_scanning/`](log_scanning/README.md)**: `gitgalaxy logs pii` and `gitgalaxy logs search` are line-by-line streaming scanners for masking sensitive tokens and searching logs for keywords.

The checks that run inside a `gitgalaxy scan` run live in [`gitgalaxy/security/`](../security/README.md).

## Running from the CLI or CI

Installing `gitgalaxy` registers the console scripts.

```sh
pip install gitgalaxy                     # zero-dependency core + CLI controllers
pip install "gitgalaxy[translator]"       # + tree-sitter-language-pack for CICS-to-Java & gitgalaxy assess

gitgalaxy assess ./estate --out readiness.json
gitgalaxy cobol refractor ./estate --scan
gitgalaxy cobol to-java ./estate_gitgalaxy_clean
gitgalaxy check secrets .
gitgalaxy check apis ./src
gitgalaxy logs pii ./logs/app.log
```

The GitHub Action runs one tool per step.

```yaml
      - name: Run GitGalaxy Tool
        uses: squid-protocol/gitgalaxy@main
        with:
          tool: 'vault-sentinel'  # or: galaxyscope, xray-inspector, pii-leak-hunter, terabyte-log-scanner, api-network-map
          target: '.'
```

Those are the names in the Action's pinned release (v2.11.0 as of 2026-12-06), which it installs by default. That release also names the import gate `supply-chain-firewall`. With `version: local` the Action takes the subcommands instead, such as `tool: check secrets`. The [supply chain README](supply_chain_security/README.md) shows how to run `gitgalaxy check imports` in the Action.

## Explore further

| Resource | What it contains |
|---|---|
| [CICS command spec (`../standards/cics/README.md`)](../standards/cics/README.md) | The CICS command specification and the generated Java and C runtime tables |
| [GitGalaxy standards (`../standards/README.md`)](../standards/README.md) | Language definitions, regex bounds, and calibration constants |
