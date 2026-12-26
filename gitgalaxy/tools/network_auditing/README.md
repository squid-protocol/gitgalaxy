# API network map

[GitGalaxy](../../../README.md) / [gitgalaxy](../../README.md) / [tools](../README.md) / **network_auditing**

This folder holds `gitgalaxy check apis`, which compares the HTTP routes declared in source code with the routes an OpenAPI or Swagger file documents.

## What it reports

`full_api_network_map.py` reads route declarations from source files with regex signatures and reads the
documented routes from the spec. It reports the difference in both directions.

* **Shadow APIs** are routes found in the code that the spec does not list.
* **Ghost APIs** are routes the spec lists that the tool did not find in the code.

The tool reads source text. It does not compile, run, or parse the code into a syntax tree.

## Design notes

* **Regex signatures.** `FRAMEWORK_SIGNATURES` holds nine framework profiles across eight languages (Python, Node.js, Java, Go, C#, PHP, Rust, Ruby; as of 2026-11-04). Each profile matches route declarations such as `@GetMapping` or `app.post`. No build environment is needed.
* **Bounded spec discovery.** A file named `swagger` or `openapi` (`.json`, `.yaml`, `.yml`) is a candidate by name. For any other JSON or YAML file the tool checks only the first 1,000 characters for a Swagger 2 or OpenAPI 3 version line.
* **Test specs set aside.** A spec under a directory named `test`, `tests`, `__tests__` or `testing` counts as a test fixture. When exactly one spec lies outside those directories, the tool audits against it and lists the test specs it skipped.

## How it works

1. **Discovery.** The tool searches the target directory for specs. With one primary spec it uses that spec. With several it lists them by route count and exits 1, asking for `--swagger` or `--merge-all`.
2. **Route extraction.** It scans each source file whose extension belongs to a framework profile (Spring Boot, Express, FastAPI, Gorilla Mux, .NET, Laravel, Actix and others) and normalizes each hit to a method and a path.
3. **Matching.** A code route matches a spec route with the same method when the spec path equals the code path or ends with it. The suffix match covers routes whose router-level prefix is declared elsewhere (#163).
4. **Report.** It prints each shadow route with the files it was found in, and each ghost route.

## Usage

Run it against a source directory. The tool finds the spec and prints the report.

```bash
gitgalaxy check apis /path/to/source/code
```

In a repository with several services, each with its own spec, `--merge-all` audits against the union of every spec found, test specs included.

```bash
gitgalaxy check apis /path/to/source/code --merge-all
```

`--swagger` skips discovery and audits against one named spec.

```bash
gitgalaxy check apis /path/to/source/code --swagger /path/to/official_swagger.json
```

A YAML spec needs PyYAML (`pip install "gitgalaxy[yaml]"`).

### Example output

```text
🗺️  GitGalaxy API Network Mapper analyzing physical endpoints in: backend-monorepo...

 [DISCOVERY] Auto-discovered Swagger specification: docs/openapi.json

==========================================================
 📡 SHADOW API SECURITY AUDIT
==========================================================
 Physical Frameworks Tracked    : Python (FastAPI/Flask/Django), Node.js (Express/Fastify/Koa)
 Documented Endpoints (Swagger) : 24
 Physical Endpoints (Source)    : 26
----------------------------------------------------------
 🚨 SHADOW APIs DETECTED: 2 (Critical Risk)
    ↳ POST /api/v1/debug_admin    [Found in: server.js]
    ↳ GET /api/v1/legacy_export   [Found in: routes.py]

----------------------------------------------------------
 👻 GHOST APIs DETECTED: 1 (Documentation Bloat)
    ↳ DELETE /api/v1/users        [Missing from executable source code]
==========================================================
```

## GitHub Actions

This workflow prints the report on every pull request. The command exits 1 when it cannot settle on a
spec; a shadow or ghost route in the report does not change the exit code.

Create `.github/workflows/api-audit.yml`:

```yaml
name: Shadow API Audit

on:
  pull_request:
    branches: [ "main" ]

jobs:
  gitgalaxy-api-scan:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout Repository
        uses: actions/checkout@v4

      - name: Run Shadow API Hunter
        run: |
          pip install "gitgalaxy[yaml]"
          gitgalaxy check apis .
```

## Further reading

* [Full API network map architecture](https://squid-protocol.github.io/gitgalaxy/04-01-full-api-network-map/)
* [The network risk sensor](https://squid-protocol.github.io/gitgalaxy/02-16-network-risk-sensor/)
