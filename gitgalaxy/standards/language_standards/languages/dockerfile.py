# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use

from .. import _embedded_shell as sh
from .._shared_patterns import CALLS_OUT_UNSUPPORTED, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #12170: where a shell command starts -- after `RUN [--flag]`, `CMD`, `ENTRYPOINT`, `HEALTHCHECK [--flag] CMD`, or at a
# line start that continues no line (a `RUN <<EOF` body). A continuation line is an argument list unless `&& \` precedes it.
_GAP = r"(?:[ \t]|\\[ \t]*\r?\n)"
_LINE = (
    r"^[ \t]*(?:(?i:ONBUILD)[ \t]+)?(?:(?i:RUN|CMD|ENTRYPOINT)|(?i:HEALTHCHECK)(?:"
    + _GAP
    + r"{1,40}--[^\s]{1,60}){0,5}"
    + _GAP
    + r"{1,40}(?i:CMD))(?:"
    + _GAP
    + r"{1,40}--[^\s]{1,200}){0,5}"
    + _GAP
    + r"{1,40}|(?<!\\\n)^[ \t]*"
)
# The exec form `CMD ["prog", ...]`: the match opens at the instruction, so the string mask keeps it.
_EXEC = r"^[ \t]*(?i:RUN|CMD|ENTRYPOINT)[ \t]*\[[ \t]*\"(?:/?[\w.-]{1,40}/){0,6}"
_EXEC_TRAP = _EXEC + r"(?:ba|da)?sh\"[ \t]*,[ \t]*\"-[a-z]{0,5}c\"[ \t]*,[ \t]*\"[^\"\n]{0,300}?\b"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Dockerfile (BuildKit)",
        "last_updated": "2026-02-27",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard extensions for container definitions across Docker and Podman ecosystems.
    "extensions": [".dockerfile", ".containerfile"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: The universally recognized, extensionless architectural anchors of containerized environments.
    "exact_matches": [
        "Dockerfile",
        "Containerfile",
        "Dockerfile.prod",
        "Dockerfile.dev",
        "Dockerfile.build",
        "Dockerfile.test",
        "Dockerfile.local",
    ],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Compose files and ignore manifests acting as contextual baselines.
    "discriminators": [
        "docker-compose.yml",
        "docker-compose.yaml",
        ".dockerignore",
        "compose.yaml",
    ],
    # EXECUTION SIGNATURES: Docker natively uses BuildKit syntax directives instead of traditional shebangs.
    "shebangs": [],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Docker natively uses '#' exclusively for line-level comments and parser directives.
    # #2866 contract (corollary 4): the units `func_start` extracts are build
    # INSTRUCTIONS (RUN/CMD/ENTRYPOINT/HEALTHCHECK, Mode A labels), and no
    # Dockerfile syntax reaches an instruction by naming it -- a build executes
    # its instructions in the order they are written, every time. The construct
    # that IS reached by name -- `FROM base AS builder` / `COPY --from=builder`
    # -- is the named build stage, which is `class_start`'s unit (#2856), not a
    # member of the function population this census walks. TOP-LEVEL property,
    # not a rule: language_lens.py's pre-compiler would turn a string inside
    # `rules` into re.compile("positional") (the #2806 trap).
    "invocation_model": "positional",
    "lexical_family": "line_exclusive",
    # #9556: `# syntax=` / `# escape=` is a comment line, blanked before the code-stream rules run, so `macros`
    # also counts it on the raw text. Docker honors a parser directive only in the header block (before any
    # blank line, other comment or instruction), so the second arm swallows the rest of the file from the first
    # line that is not a directive: a later `# syntax=` (or one inside a heredoc) stays at 0 hits.
    "raw_directive_rules": {
        # #12170: a lint or policy-scanner suppression is a comment too (contract: "a lint or type-checker suppression").
        "safety_bypasses": re.compile(
            r"(?m)^[ \t]*(?P<hit>#[ \t]*(?:hadolint[ \t]+(?:global[ \t]+)?ignore=|check[ \t]*=[ \t]*skip=|"
            + sh.SUPPRESSIONS
            + r"))"
        ),
        "macros": re.compile(
            r"(?P<hit>(?:\A|(?<=\n))[ \t]*#[ \t]*(?:syntax|escape)[ \t]*=)"
            r"|(?:\A|\n)(?![ \t]*#[ \t]*(?:syntax|escape)[ \t]*=)(?s:.*)\Z",
            re.I,
        ),
    },
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_UNSUPPORTED,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Control flow executing inside RUN shell blocks. High density indicates complex embedded shell scripts.
        "branch": re.compile(
            r"\b(?:if|elif|else|case|for|while|until)\b",
            re.I,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Build arguments (`ARG`) passed into the container acting as input parameters to the satellite.
        "args": re.compile(r"^[ \t]*ARG(?:[ \t]|\\[ \t]*\r?\n)+[a-zA-Z0-9_-]+", re.M | re.I),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries defining straight-line execution and environment contexts.
        # CRITICAL GUARDRAIL: EXCLUDES `FROM` and `RUN`/`CMD` to maintain geometric stability.
        "structural_boundaries": re.compile(
            r"^[ \t]*(?:WORKDIR|USER|VOLUME|STOPSIGNAL|SHELL|LABEL)\b|\b(?:fi|esac|done|do)\b", re.M | re.I
        ),
        # 4. func_start (Executable Logic Anchors)
        # CRITICAL GUARDRAIL: Anchors logic blocks. ONLY executable logic blocks.
        # In Docker, `RUN`, `CMD`, and `ENTRYPOINT` execute logic, generating discrete intermediate image layers.
        "func_start": re.compile(
            r"^[ \t]*(RUN|CMD|ENTRYPOINT|HEALTHCHECK)(?=[ \t\[]|\\[ \t]*(?:\r?\n|$))", re.M | re.I
        ),
        # 5. class_start (Object / Entity Declarations)
        # Defines object-oriented and structural boundaries. Drives API Surface Area math.
        # `FROM` instantiates a discrete build stage/image boundary, acting as a class wrapper.
        # Real Dockerfile syntax: `FROM <image>[:<tag>|@<digest>] [AS <stage-name>]`
        # Extending the regex to capture the stage alias (group 1) if `AS` is present, or fallback
        # to the base image reference (group 2) for bare forms (`FROM x`).
        # Flags like `--platform=$VAR` are skipped over (between FROM and image reference).
        # CRITICAL GUARDRAIL: Restricts character lengths for tokens using char-count bounds
        # like `[^\s\\]{1,300}` (Rule 5) to prevent catastrophic backtracking on long inputs without delimiters.
        "class_start": re.compile(
            r"^[ \t]*FROM(?:(?:[ \t]|\\[ \t]*(?:\r?\n))+--[^\s\\]{1,100}){0,5}(?:(?:[ \t]|\\[ \t]*(?:\r?\n))+)(?:[^\s\\]{1,300}(?:(?:[ \t]|\\[ \t]*(?:\r?\n))+)AS(?:(?:[ \t]|\\[ \t]*(?:\r?\n))+)([a-zA-Z0-9_-]{1,100})|([^\s\\]{1,300}))(?=[ \t]*(?:#|\\[ \t]*(?:\r?\n|$)|\r?\n|$))",
            re.M | re.I,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Hardening the container. Dropping root privileges (`USER nonroot`), explicit `HEALTHCHECK`,
        # setting explicit shell crash flags (`set -e`), and safe file ownership (`--chown`).
        # #12170: strict-mode flags in any cluster (`set -eux`; a lone `set -x` only traces), a `SHELL [.. pipefail ..]`, the
        # `${X:-default}` fallback (C5), a checksum or signature check and an installed trap. `HEALTHCHECK NONE` installs none.
        "safety": re.compile(
            r"^[ \t]*HEALTHCHECK\b(?![ \t]+NONE\b)|--chown=|^[ \t]*USER[ \t]+(?!root\b|0\b)[a-zA-Z0-9_-]+"
            r"|^[ \t]*SHELL[ \t]*\[[^\]\n]{0,200}\"(?:pipefail|errexit|nounset|-(?-i:[a-z]{0,5}[eu][a-z]{0,5}))\""
            r"|^[ \t]*ADD[ \t]+(?:--\S{1,100}[ \t]+){0,4}--checksum=|(?-i:"
            + r"|".join((sh.STRICT_MODE, sh.CHECKS, sh.FALLBACK, sh.at_command(_LINE, sh.TRAP_SAFETY)))
            + r")",
            re.M | re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: :latest, root user, chmod 777, curl piped to a shell)
        # Actively bypassing isolation or safety logic.
        # Using `:latest`, running as root, setting permissions to 777, or blindly curling directly into bash.
        # CRITICAL GUARDRAIL: Safely bounds the curl/wget pipe `[^|\n]{1,200}` to prevent ReDoS on massive RUN chains.
        # #12170: BuildKit's `--security=insecure` is `--privileged` for one step; certificate and signature checks turned off.
        "safety_bypasses": re.compile(
            r":latest\b|^[ \t]*USER[ \t]+(?:root|0)\b|chmod[ \t]+(?:-R[ \t]+)?0?777|--privileged|--security=insecure\b|(?-i:"
            + sh.UNCHECKED
            + r")",
            re.M | re.I,
        ),
        # 8. danger (High-Risk Execution)
        # Extreme space debris. Destructive recursive removes targeting root, and dangerous dynamic eval.
        # CRITICAL GUARDRAIL: Raw terminal prints (`echo`) strictly routed to print_hits.
        # CRITICAL GUARDRAIL (Rule 9): the `rm -rf /` alternative ends on the symbolic
        # `/` character. A shared trailing `\b` wrapped around the whole group can only
        # fire when a word char follows -- but the realistic real-world form is `rm -rf /`
        # followed by nothing (end of instruction), whitespace, or `&&`, none of which are
        # word chars, so the old pattern could never match the single most catastrophic
        # command a Dockerfile could contain. Pulled out of the shared group, same as the
        # Rule 9 playbook's canonical fix.
        # Owner ruling 2026-12-29 (#12170), over #2878 C4: a recursive delete of any target, the same form in shell/makefile/yaml.
        # #12170: C1's other named families, as shell.py: text handed to an interpreter (`sh -c`, `python3 -c`), `sudo`,
        # `chown root`, `mkfs`, `dd`. A download piped to a shell stays safety_bypasses'.
        "high_risk_execution": re.compile(
            r"\beval\b|\bexec\b|(?-i:"
            + sh.at_command(_LINE, r"|".join((sh.SUDO, sh.RUNS_TEXT, sh.PRIVILEGED)))
            + r"|"
            + _EXEC
            + r"(?:(?:ba|da|z|k)?sh\"[ \t]*,[ \t]*\"-[a-z]{0,5}c|python[0-9.]{0,5}\"[ \t]*,[ \t]*\"-c)\")"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|"
            + sh.TREE_DELETE
            + r"|"
            + sh.SETID
            + r"|^[ \t]*(?:COPY|ADD)[ \t][^\n]{0,120}?--chmod=0?[2-7][0-7]{3}\b",
            re.M | re.I,
        ),
        # 9. io (I/O & Network Boundaries)
        # Interaction with external networks, copying files from host, or executing package managers.
        # BUG FIX (#2675): the bare package-manager names matched their own
        # cleanup subcommands too (`apt-get clean`, `yum clean all`), which
        # touch no network and no external file -- `cleanup` already owns
        # those exact phrases. Now requires a non-clean subcommand. The
        # corpus's probe_cleanup in c.dockerfile (`apt-get clean` + `yum
        # clean all`) contributed the entire +2 over the planted value.
        # #12170: file commands and redirects as shell.py; `apk del` and `apt-get purge` join the cleanup subcommands #2675 left to `cleanup`.
        "io": re.compile(
            r"^[ \t]*(?:COPY|ADD)[ \t]+|\b(?:wget|curl)\b"
            r"|\b(?:apt-get|apt|apk|yum|dnf|microdnf)[ \t]+(?:-\S{1,40}[ \t]+){0,4}"
            r"(?!(?:clean|cache|autoclean|autoremove|purge|remove|del|erase)\b)[a-z][a-z-]*|(?-i:"
            + r"|".join((sh.FETCHES, sh.at_command(_LINE, sh.FILE_IO), sh.REDIRECT))
            + r")",
            re.M | re.I,
        ),
        # 10. api (Public / Exported Surface)
        # Code exposed to the outside world. Ports explicitly exposed to the host network (`EXPOSE`).
        "api": re.compile(r"^[ \t]*EXPOSE[ \t]+[0-9]+", re.M | re.I),
        # 11. flux (State Mutation)
        # Mutation of state. Setting Environment variables that permanently alter the image layer state.
        "state_mutation": re.compile(
            # #2765 contract: `ENV NAME value` declares a build-time global and is the
            # `globals` rule's token (count contract corollary 4) -- it is not also a
            # write. What a Dockerfile writes is the shell payload of a RUN step:
            # `export X=` / `X=` assignments (the fallback family).
            r"\bexport[ \t]+[a-zA-Z0-9_]+[ \t]*=",
            re.M | re.I,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Commented-out logic, commented-out structural Dockerfile commands.
        # #8862: the instruction is written uppercase and carries an operand (prose such as `# from the repo`,
        # `# Copy the sources`, `#  run one of ...` is not code); FROM must end after `image [AS name]`.
        "dead_code": re.compile(
            r"^[ \t]*#[ \t]*(?:(?:RUN|COPY|ADD|ENV|EXPOSE|CMD|ENTRYPOINT|WORKDIR)[ \t]+\S"
            r"|FROM[ \t]+(?:--\S+[ \t]+)?\S+(?:[ \t]+(?i:as)[ \t]+\S+)?[ \t]*$)",
            re.M,
        ),
        # 13. doc (Structured Documentation)
        # Intent documentation meant for developers or image registries.
        # #2882 contract C4: doc counts the block, not the author tag -- `LABEL maintainer=`, `org.opencontainers.image.authors=`, `# Author:`/`# Maintainer:` is ownership's alone.
        "doc": re.compile(
            r"^[ \t]*LABEL[ \t]+(?:org\.opencontainers\.image\.(?!authors=)|version|description)[\w.]*=|^[ \t]*#[ \t]*(?:Description|Usage):",
            re.M | re.I,
        ),
        # 14. test (Testing & Assertions)
        # Explicit test runner executions inside the build layer (often used in CI multi-stage pipelines).
        # #12170: the other runners named as the command (`npx jest`, `vendor/bin/phpunit`), in the exec form too.
        "test": re.compile(
            sh.TEST_SCRIPTS
            + r"|"
            + sh.at_command(_LINE, sh.TEST_RUNNERS)
            + r"|"
            + _EXEC
            + r"(?:(?:npx|yarn|pnpm|bundle)\"[ \t]*,[ \t]*(?:\"exec\"[ \t]*,[ \t]*)?\")?(?:jest|vitest|mocha|rspec|phpunit|pytest|tox)\"",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        # Parallelism executed inside the build shell (e.g. compiling with all cores).
        # CRITICAL GUARDRAIL (Rule 9/10 variant): `make -j`/`xargs -P` end on a word char
        # (`j`/`P`) that is very commonly followed directly by a digit in real usage
        # (`make -j4`, `xargs -P4`) -- a shared trailing `\b` around the whole group can't
        # fire between two adjacent word chars, so the old pattern missed the compact
        # numeric-suffix form entirely (only the spaced-out `make -j 4` form worked).
        # Pulled these two out of the shared trailing-`\b` group; `nohup`/`parallel` keep
        # it since they legitimately end on whitespace/EOL in real usage.
        # #12170: `a & b` mid-line, and the flag after other options (`xargs -0 -P 4`, `make -C src -j4`).
        "concurrency": re.compile(
            r"|".join((sh.BACKGROUND, sh.PARALLEL, r"\b(?:nohup|parallel)\b", sh.at_command(_LINE, r"wait" + sh.END))),
            re.M,
        ),
        # 16. ui_framework (UI / View Components)
        # Containerizing GUI applications (X11, Wayland, GTK).
        # CRITICAL GUARDRAIL: real Debian/Ubuntu package names for these libraries are
        # almost always `lib`-prefixed (`libgtk-3-dev`, `libx11-6`, `libwayland-client0`)
        # -- both "lib" and the tag itself are word characters, so the old pattern's
        # leading `\b` could never fire inside the "lib...gtk"/"lib...x11" substring,
        # meaning it silently missed the dominant real-world package-name form entirely.
        "ui_framework": re.compile(r"\b(?:lib)?(?:xvfb|x11|wayland|gtk2?|qt5?)\b|libgl1-mesa", re.I),
        # 17. closures (Closures / Anonymous Functions)
        # Dockerfiles are purely declarative structurally; closures do not exist.
        "closures": None,
        # 18. globals (Global / Shared State)
        # Global environment variables mapping structurally.
        "globals": re.compile(r"^[ \t]*ENV[ \t]+[a-zA-Z0-9_]+", re.M | re.I),
        # 19. decorators (Decorators / Annotations)
        # Not natively applicable to Dockerfile architecture.
        "decorators": None,
        # 20. generics (Generics / Type Parameters)
        "generics": None,
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": None,
        # 22. scientific (Numerical / Compute Libraries)
        # Installing data science, ML base dependencies, or GPU drivers natively into the image.
        "scientific": re.compile(
            r"\b(?:nvidia/cuda|pytorch/pytorch|tensorflow/tensorflow|jupyter/)\b",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # #8862: only `ONBUILD` (defers instructions into a downstream image: a code-generation form). BuildKit
        # `--mount`, `--platform` and `<<EOF` heredocs are build options, not self-inspection.
        "reflection_metaprogramming": re.compile(
            r"^[ \t]*ONBUILD\b",
            re.M | re.I,
        ),
        # 24. import (Dependency Inclusions)
        # Base images or dependencies pulled from other build stages (`COPY --from=`).
        "import": re.compile(
            # #2875 contract C4: `FROM scratch` names the reserved empty base -- no image
            # is pulled, nothing is bound (class_start still opens the stage, #2856).
            r"^[ \t]*(?:FROM(?:\s+(?:\\\s+)*)(?:--[\w-]+=[^\s]+(?:\s+(?:\\\s+)*))*(?!scratch(?![a-zA-Z0-9_./:-]))[a-zA-Z0-9_./:-]+|COPY(?:\s+(?:\\\s+)*)(?:--[\w-]+(?:=[^\s]+)?(?:\s+(?:\\\s+)*))*--from=[a-zA-Z0-9_./:-]+)",
            re.M | re.I,
        ),
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:FROM(?:\s+(?:\\\s+)*)(?:--[\w-]+=[^\s]+(?:\s+(?:\\\s+)*))*(?!scratch(?![a-zA-Z0-9_./:-]))([a-zA-Z0-9_./:-]+)|COPY(?:\s+(?:\\\s+)*)(?:--[\w-]+(?:=[^\s]+)?(?:\s+(?:\\\s+)*))*--from=([a-zA-Z0-9_./:-]+))",  # #2875 C4
            re.M | re.I,
        ),
        # 25. ownership (Authorship Metadata)
        # Standard metadata tracing image ownership (legacy MAINTAINER or modern LABEL).
        # #2882 contract: C1 `# Author:`/`# Maintainer:` comment lines join (doc released them, C4)
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:MAINTAINER|LABEL[ \t]+maintainer=|LABEL[ \t]+org\.opencontainers\.image\.authors=)[ \t]*(.*)|^[ \t]*(?:#+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.M | re.I,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(
            r"\[(?:[ \t]*SPEC[ \t]*-[ \t]*\d{1,10}|spec|audit|CVE-\d{4}-\d+)[^\]]{0,300}\]",
            re.I,
        ),
        # 31. ssr_boundaries (Server-Side Rendering)
        "ssr_boundaries": None,
        # 32. events (Event Emitters / Pub-Sub)
        # Container lifecycle events explicitly bound to the host OS.
        "events": re.compile(r"^[ \t]*STOPSIGNAL[ \t]+", re.M | re.I),
        # 33. dependency_injection (Dependency Injection / IoC)
        # BuildKit secret and SSH mounts injecting external state at compile time securely.
        "dependency_injection": re.compile(r"--mount=type=(?:secret|ssh)", re.I),
        # 34. macros (Preprocessor Directives / Macros)
        # Docker BuildKit `# syntax=` directives which change the parser dynamically at compile-time (just like C-macros).
        "macros": re.compile(r"^[ \t]*#[ \t]*(?:syntax|escape)[ \t]*=", re.M | re.I),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": None,
        # 36. memory_alloc (Manual Memory Management)
        # Explicit memory limits defined in ENV vars that configure Java/Node runtime heaps natively.
        "memory_alloc": re.compile(
            r"\b(?:JAVA_OPTS|JAVA_TOOL_OPTIONS|NODE_OPTIONS)\b|(?<![\w-])(?:--memory=|--max-old-space-size|-Xmx|-Xms)",
            re.I,
        ),
        # 37. inline_asm (The Bare Metal)
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # Forcing specific logging outputs at the container level or symlinking to stdout for daemon parsing.
        "telemetry": re.compile(
            r"\b(?:LOG_LEVEL|ln[ \t]+-sf[ \t]+/dev/stdout)\b|(?<![\w-])--log-level[ \t]+(?:debug|info|warn|error)\b",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # Shell echos used for ad-hoc debugging in the build output log.
        # #12170: at a command position; an `echo` piped on or written to a file is no print (#9338, contract); `printenv` dumps.
        "debug_prints": re.compile(
            sh.at_command(_LINE, sh.PRINTS, capture=False) + r"|" + _EXEC + r"(?:echo|printf|printenv)\"", re.M
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": None,
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # Hard execution aborts forcing the build to fail dynamically.
        "panics_and_aborts": re.compile(r"\b(?:exit[ \t]+[1-9]|kill[ \t]+-[0-9]+)\b", re.I),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # Forcing the build thread to sleep (often a hack to wait for a daemon/network).
        "thread_sleeps": re.compile(r"\bsleep[ \t]+[0-9]+\b", re.I),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": None,
        # 44. sync_locks (Resource Management & Stability)
        # Utilizing file locking to prevent parallel build collisions.
        "sync_locks": re.compile(r"\bflock\b", re.I),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # Pinning dependencies to immutable SHAs rather than mutable tags. .
        # CRITICAL GUARDRAIL: real Docker/OCI digest references are ALWAYS written as
        # `@sha256:<64 hex chars>` -- the algorithm prefix is mandatory syntax, never a
        # bare `@<64 hex chars>`. The old pattern required the bare (invalid) form and
        # so could never match a real pinned image reference at all.
        "immutability_locks": re.compile(r"@sha256:[a-f0-9]{64}\b|--read-only|:ro\b", re.I),
        # 46. cleanup (Resource Cleanup / Teardown)
        # Explicitly purging apt/apk caches to reduce final container bloat. .
        # #12170: any forced `rm` below the root (#2843), as shell.py; `rmdir`, `unlink`, `find -delete`, removed packages.
        "cleanup": re.compile(
            r"|".join(
                (
                    sh.PACKAGE_CLEANUPS,
                    sh.RM_FORCED,
                    sh.DOCKER_TEARDOWNS,
                    sh.at_command(_LINE, sh.REMOVES + r"|" + sh.TRAP_EXIT),
                    _EXEC_TRAP + sh.TRAP_EXIT,
                )
            ),
            re.M,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Explicitly encapsulating logic in multi-stage builds (`AS builder`). Hides intermediate build layers.
        # #2766: contract-level absence. `FROM ... AS name` declares a build-stage
        # alias (structure/reuse), not a marker excluding a name from a public
        # surface; dockerfile has no name-visibility construct.
        "encapsulation": None,
        # 48. listeners (Event Listeners / Observers)
        # Exposing ports for network consumption. .
        # #12170: an installed signal handler is a site (ruling 2026-12-26).
        "listeners": re.compile(
            r"^[ \t]*EXPOSE[ \t]+[0-9]+|(?-i:"
            + sh.at_command(_LINE, sh.TRAP_LISTENER)
            + r"|"
            + _EXEC_TRAP
            + sh.TRAP_LISTENER
            + r")",
            re.M | re.I,
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # Bypassing package manager tests/audits or using logical OR to ignore failures (`|| true`).
        "test_skip": re.compile(
            r"\|\|[ \t]*true\b|(?:(?<!\w)-D|\b)skipTests\b|\bDmaven\.test\.skip=true\b|(?<![\w-])(?:--passWithNoTests|--no-audit)\b",
            re.I,
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Dockerfile Specifics) ---
        # auth_middleware (#3004): contract-level absence. The identity/privilege
        # construct here is the USER instruction, and it is already owned:
        # `USER nonroot` is safety's hardening token and `USER root|0` is
        # safety_bypasses' -- one construct, one owner. No auth surface remains.
        "auth_middleware": None,
        # CRITICAL GUARDRAIL: all four sensors below MUST carry re.M -- `(?i)` alone
        # anchors `^` to the true start of the whole code_stream string (Python re
        # default), not the start of each line, which silently broke every one of
        # these on any real Dockerfile (FROM is always the literal first line, so
        # e.g. ipc_rpc_bridges could never fire at all). The body-scanning sensors
        # (serialization_parsing/regex_execution/time_date_logic) also now step over
        # a bounded `\`-line-continuation run ({0,50} continued lines, each itself
        # unboundedly-but-safely scanned via `[^\n]*`) so a classic multi-line
        # `RUN a && \` / `    b && \` / `    grep ...` chain is still seen -- the
        # plain `.*` version only ever looked at the first physical line.
        "serialization_parsing": re.compile(
            r"(?im)^(?:ADD|COPY)\s+(?!\s)[^\n]*(?:\\\r?\n[^\n]*){0,50}\.(?:tar\.gz|zip|tgz|tar)\b"
        ),  # ADD auto-extracts archives
        "regex_execution": re.compile(
            r"(?im)^RUN\s+(?!\s)[^\n]*(?:\\\r?\n[^\n]*){0,50}(?:grep|sed|awk)\b"
        ),  # Catches shell-delegated regex
        "time_date_logic": re.compile(
            r"(?im)^(?:HEALTHCHECK[^\n]*(?:\\\r?\n[^\n]*){0,50}(?:--interval|--timeout)"
            r"|RUN\s+(?!\s)[^\n]*(?:\\\r?\n[^\n]*){0,50}sleep)\b"
        ),
        # #12170: an RPC or socket client run by RUN or HEALTHCHECK (`CMD` / `ENTRYPOINT` lines already count).
        "ipc_rpc_bridges": re.compile(
            r"^(?i:EXPOSE|VOLUME|ENTRYPOINT|CMD|STOPSIGNAL)\b|" + sh.at_command(_LINE, sh.IPC_CLIENTS), re.M
        ),
        # system_config_mutation (#3084): contract-level absence. every
        # instruction mutates the image being built -- the build's own artifact,
        # not shared infrastructure; a RUN's command text is shell's morphology.
        "system_config_mutation": None,
    },
}
