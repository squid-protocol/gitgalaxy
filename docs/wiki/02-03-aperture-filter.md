---
description: "This subsystem acts as the primary perimeter security gate and ingestion filter prior to heavy analysis."
---
# File Filtering and Ingestion Shield

> **File Reference:** [`gitgalaxy/core/aperture.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/core/aperture.py)

## Engineering Summary
This subsystem acts as the primary perimeter security gate and ingestion filter prior to heavy analysis. It solves the problem of wasted computational resources on non-code noise such as compiled binaries, minified bundles, vendor packages, and excluded directories. It exists to strip out irrelevant assets and classify them into operational ingestion buckets, ensuring subsequent processing focuses strictly on actionable source code logic. Within the ecosystem, it functions as the foundational ingestion shield for GitGalaxy.

## Purpose
To enforce strict ingestion boundaries, file size limits, directory blacklists, and basic security checks before passing files to the lexical parsers.

## Problem Being Solved
Static analysis pipelines can easily crash or waste CPU time analyzing massive binary blobs, minified JS files, or generated `node_modules` folders. A robust filter is needed to safely exclude this noise without missing important configuration logic.

## Design
Enforces a multi-tiered hierarchy:
- Existence verification and file size guarding.
- Secrets detection by filename and extension (public certificate and key material is excepted by content).
- Directory blacklisting (`.gitignore` integration and the `IGNORED_DIRECTORIES` registry), hidden paths, denied and unsupported extensions.
- Stateful caching to preserve whitelist locks for explicitly referenced configurations.

Content gates follow: NUL-byte density (binary content), line and size limits for data-like files, hex/data matrices,
line saturation, generator banners and lexical monotony. Extensionless files pass on to the shebang check.

Two related checks live in the orchestrator (`galaxyscope.py`), not here: a folder micro-file quota (past 15 files
under 50 bytes in one directory, further ones are excluded; some extensions are exempt), and a read of the first 8 KB
of a file denied by extension, which flags executable magic behind an inert extension.

## What exclusion means
An excluded file is not parsed, so no lens, including the security lens and `--fail-on-secrets`, reads its content.
The one that surprises: **line saturation (4.1)**. A line over 500 characters (`MAX_LINE_LENGTH`) among a file's first
100 lines excludes the **whole file**. Exempt: `.md`, `.markdown`, `.txt`, `.json`, `.csv`, `.rst`, `.sql` and `.svg`;
prose comment lines up to 5,000 characters; a file with recognised definitions or recognised dense source; and a declared
port (below). A secrets-named file is different: it is not parsed, but the scan still records it as a leak (unless its
path contains `/test/`, `/tests/`, `mock` or `dummy`). See [known blind spots](../known_blind_spots.md).

## Vendored code
Vendored copies of other projects are **excluded** from the scan, not flagged, so every first-party metric (size,
complexity tails, risk, SARIF) reads first-party code only. This is how `vendor/`, `node_modules/` and `third_party/`
were always treated; #4545 extends it to the other common spellings.

- **By name** (`IGNORED_DIRECTORIES`): `third_party`, `third-party`, `thirdparty`, `3rdparty`, `3rd_party`,
  `3rd-party`, `vendor`, `vendored`. **By suffix:** an Apple `*.framework` bundle.
- **On evidence** (`VendorDirectoryDetector`): names that are also ordinary first-party names count only when the
  directory holds a separate project, meaning a license file of its own whose text differs from the scan root's
  license. A repo with no root license gives no evidence.
  - A container (`libraries/`, `libs/`, `deps/`, `extern/`, `external/`, `externals/`) is excluded whole when at
    least half of its non-empty subdirectories carry such a license (gzdoom's `libraries/`: bzip2, cppdap, webp,
    ZMusic, ZVulkan, ...). A `libs/` of the repo's own packages carries no license, or the root's, and stays.
  - A versioned directory (`SDL2-2.32.10/`, `SDL2_mixer-2.8.2/`) is excluded when it carries such a license.
    id Software's `linuxdoom-1.10/` is versioned too, but its license sits at the root, so it stays.
  - A directory named after a well-known library (`zlib/`, `jpeg-6/`, `nlohmann/`; `KNOWN_LIBRARY_NAMES`) is excluded
    even without a license file, unless it carries the root's license or the repository is that library itself: its
    root build file names the project after it (`include/nlohmann/` in nlohmann/json), or no program source lies
    outside the directory (`expat/` in libexpat).
- The scan root itself is never a candidate. Only the directories under it are tested.

Not covered: a single vendored file inside first-party code, a library whose name is not on the list and that carries
no license, and a vendored library whose license text matches the root's (both GPL)
in a container that is otherwise unlicensed. Add these with `exclude_dirs` in a project config.

## Declared ports
A deterministic COBOL-to-Java port (`gitgalaxy/tools/cobol_to_java/det`) is machine-translated by design. Its
indentation is uniform and its compound conditions are spelled out in full, so three generated-noise gates would
otherwise drop it: line saturation (4.1), the generator-signature header check (4.3) and lexical monotony (5.1).
Before this exemption, a default scan excluded 45 of 49 det ports.

Each det port's first line declares it:

```java
// gitgalaxy-det-port: COBOL COACTUPC (COACTUPC.cbl), translated by rule, statement for statement
```

`declared_port()` reads that line, only in a `.java` file and only on the first line. A declared port passes 4.3 and
5.1, and 4.1 up to `DECLARED_PORT_MAX_LINE_LENGTH` (5000 characters) instead of `MAX_LINE_LENGTH`. The emitter keeps
its own long literals (storage images) to one 400-character piece per line, so only conditions run long. A
condition-name test over a long VALUE list can reach tens of thousands of characters (CardDemo's COACTUPC tests 400+
phone area codes on one line), but such tests sit far below line 100, past what Gate 4.1 reads.

**Why a comment is trusted.** Anyone can write the line, so it only lifts noise filters. The binary, embedded-payload,
amalgamation, size and secrets gates all still apply. A forged header can only admit a file to the scan, where every
sensor reads it; it cannot hide anything. The remaining cost is performance, bounded by the 5000-character cap and
the per-file execution timeout.

## Pipeline Integration
Inputs: Unfiltered filesystem or Git index file paths.
Outputs: Filtered list of analyzable source files, flagged security risks, and excluded path lists.
Dependencies: Relies on project manifests and `.gitignore` from upstream; feeds into `language_lens.py` and lexical parsers.

```mermaid
flowchart LR
    A[Raw Filesystem Paths] --> B[Aperture Filter]
    B --> C[Analyzable Files]
    B --> D[Excluded/Flagged Files]
```

## Tradeoffs
- **Heuristic Minification Detection**: Line length (over 500 characters in the first 100 lines) excludes the whole file. This avoids ReDoS and memory bloat at the price of never reading that file.
- **8KB Binary Peek**: For a file denied by extension, only the first 8 KB are read, to check for executable magic at offset 0. The X-Ray tool does the wider binary analysis.

## Limitations
- Hardcoded blacklists may inadvertently block unconventional project structures.
- The secrets gate here reads names and extensions only. Secrets in file content are found later by the security lens, and only in files this filter admits.
- Files over the size limits are not scanned (50 MB unless a manifest references the file; 250 MB always).

## Performance Notes
Path, extension and size checks run before content is examined. Excluding a saturated file keeps it out of every later regex pass.

## Future Work
Enhancing secrets detection patterns and allowing user-defined dynamic quota adjustments.

## Related Components
- [Orchestration Framework](02-02-optical-orchestration.md)

