# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

# galaxyscope:ignore sec_hardcoded_secrets, secrets_risk

import json
import re
from pathlib import Path
from typing import Any, ClassVar, TypedDict

# Frozen file/repo archetype brains (see gitgalaxy-population-analyses
# freeze_archetype_brains.py). Each carries centroids + names, feature order/weights,
# and rank-transform reference quantiles so a single scan can reproduce the corpus
# percentile-ranks deterministically. signal_processor.py (file) and the report/
# aggregation layer (repo) consume these.
_BRAIN_DIR = Path(__file__).parent / "archetype_brains"


def _load_brain(name: str) -> dict:
    try:
        return json.loads((_BRAIN_DIR / name).read_text(encoding="utf-8"))
    except Exception:
        return {}


FILE_ARCHETYPE_BRAIN = _load_brain("file_archetype_brain.json")
REPO_ARCHETYPE_BRAIN = _load_brain("repo_archetype_brain.json")
# #4100: which brains were validated, against which engine/corpus, with what drift
# tolerance -- see archetype_parity.validation_status / tests/tools/archetype_drift.py.
ARCHETYPE_VALIDATION = _load_brain("archetype_validation.json")

"""
analysis_lens.py
Phase 4+: Structural Policies, Threat Policies, and Mathematical Constants.

This file contains the immutable mathematical constants, security thresholds,
and spatial modifiers used by the Signal Processor to calculate risk exposures
and structural magnitude.
"""

# ------------------------------------------------------------------------------
# 1. SECURITY & THREAT POLICIES
# Consumed by: galaxyscope.py, security_lens.py, security_auditor.py
# ------------------------------------------------------------------------------


class ThreatPolicy:
    """Defines the threshold at which a structural anomaly becomes a critical threat."""

    PROFILES: ClassVar[dict[str, dict[str, float]]] = {
        # The Baseline: For standard, internal development where some low-level logic is expected.
        "baseline": {
            "secrets_risk_threshold": 0.001,  # 0.1% density
            "hidden_malware_threshold": 0.60,  # 60% density
        },
    }

    @staticmethod
    def get_policy(mode="baseline"):
        """Returns the specific threat thresholds based on the deployment mode."""
        return ThreatPolicy.PROFILES.get(mode, ThreatPolicy.PROFILES["baseline"])


# ------------------------------------------------------------------------------
# 2. CORE STRUCTURAL CONSTANTS
# # Consumed by: signal_processor.py
# ------------------------------------------------------------------------------
ENGINE_CONSTANTS = {
    # #4106: a file is "mixed-responsibility" when its second-nearest file
    # archetype centroid is within this FRACTION of its nearest one (relative, so
    # it does not depend on the brain's distance scale). The old absolute 0.9 was
    # tuned for a feature space retired in #3061 and would flag 33% of crucible
    # code files; 0.02 flags ~5% (149/3,003).
    "MIXED_RESPONSIBILITY_GAP": 0.02,
    "WEIGHT_RISK": 2.5,
    "WEIGHT_DEFENSE": 1.0,
    # The per-language scoring constants (Irc / Ot / Fc) no longer live here: see
    # LANGUAGE_STRICTNESS + strictness_constants() below for Irc/Ot, and the generated
    # gitgalaxy/standards/fidelity_table.py for the per-signal Fc (#2716 / #2718).
    # Math constraints
    "TESTING_RISK_FLOOR": 15.0,
    "MASSIVE_FILE_THRESHOLD": 300,  # Lines of code where tests lose efficacy
    # Evidence-mass floor (#2655): every per-file density equation divides by
    # max(coding_loc, EVIDENCE_MASS_FLOOR). Below the floor a file is scored on its
    # COUNTS (a 2-hit file is a 2-hit file whether it is 5 or 49 lines long); at or
    # above it the density regime is untouched. This is the single small-file
    # mechanism -- it replaced the <15-LOC cognitive-load cliff, the loc/15
    # bureaucracy dampener and the unbounded irc/loc floor, which used to fight
    # each other. 50 is the engine's existing unit of mass (file_impact = loc/50,
    # graveyard's safe_mass_floor) and the golden-master corpus median.
    "EVIDENCE_MASS_FLOOR": 50,
    # Per-function analog (#2705): func_internal_density = avg_func_complexity /
    # max(avg_func_loc, FUNC_EVIDENCE_MASS_FLOOR). Same derivation as the file
    # floor -- 50 sits at the golden-master median coding_loc (51); 12 sits at the
    # golden-master median avg_func_loc (12.0) and floors the same 49% of the
    # population. Below it the column is an exact rescale of avg_func_complexity
    # (branch structure), so functions that say the same thing in fewer lines stop
    # reading as denser logic; at or above it the column is byte-identical to
    # before. Only consumers: the file_data column and the reports -- the metric is
    # in neither pre-trained vector (#2714 is why security_auditor never saw it).
    "FUNC_EVIDENCE_MASS_FLOOR": 12,
}

# ------------------------------------------------------------------------------
# 2b. LANGUAGE STRICTNESS (#2716 / #2718 -- replaces the three-bucket language tiers)
# Consumed by: signal_processor.py via strictness_constants()
#
# The old `_get_tier` picked fc/irc/ot per language from two inline hand lists, with 45
# of 59 languages falling through to the harshest setting. That one lookup was doing
# three separable jobs: how much of a language our RULES can see (now measured per
# signal in fidelity_table.py), how much runtime-dynamic behaviour a FILE contains
# (a per-file count, #2719), and what a LANGUAGE lets you leave unsaid. Only the last
# is a property of the language, and this table is it: four yes/no columns, each
# checkable against the language's own documentation.
#
#   static_types        the implementation rejects type-mismatched programs before they
#                       run (gradual/optional typing that is off by default counts as no)
#   enforced_errors     the caller is FORCED to acknowledge a failure path -- checked
#                       exceptions, Result/Option that must be matched, Zig error unions,
#                       Swift `try`. Merely having exceptions is not enforcement.
#   memory_safe         no raw pointer arithmetic / manual free in the default dialect
#   no_implicit_globals an undeclared name is an error, not a new global (shell, lua,
#                       sloppy-mode JS, perl without `use strict`, COBOL WORKING-STORAGE
#                       and Fortran implicit typing all say no)
#
# `None` = no runtime: data, markup and configuration formats carry no language-level
# risk term at all. Dialects resolve through LANGUAGE_FAMILY (embedded_python -> python)
# so a family member can never fall through to a default again.
#
# Irc = gaps * STRICTNESS_IRC_PER_GAP; Ot = 1 + gaps * STRICTNESS_OT_PER_GAP. Both weights
# are ZERO (owner, 2026-10-23): the #2720 outcome-label pilot found no consistent predictive
# value at equal measured evidence (pooled rate ratio 0.67, opposite to the table, per-repo
# signs disagreeing; memo on #2716). The table stays as documentation and as the hook a
# future measured weight would use. #2655's invariant stays in force in every equation that
# reads them: Irc corrects measured risk, it never creates it.
# ------------------------------------------------------------------------------

STRICTNESS_COLUMNS = ("static_types", "enforced_errors", "memory_safe", "no_implicit_globals")

LANGUAGE_STRICTNESS: dict[str, tuple[bool, bool, bool, bool] | None] = {
    #                    static  enforced  memory  no-implicit
    #                    types   errors    safe    globals
    "abap": (True, False, True, True),  # class-based exceptions unenforced at call sites
    "ada": (True, False, True, True),  # runtime checks on by default; exceptions unchecked
    "agc_assembly": (False, False, False, False),
    "apex": (True, False, True, True),
    "assembly": (False, False, False, False),
    "batch": (False, False, True, False),  # every variable is the environment
    "blp": None,  # Blueprint UI markup
    "bms": None,  # CICS 3270 screen markup (HLASM macro form, #2505) -- declarative, no risk axes
    "c": (True, False, False, True),
    "cobol": (True, False, True, False),  # PIC-typed; WORKING-STORAGE is program-global by design
    "cpp": (True, False, False, True),
    "csharp": (True, False, True, True),  # `unsafe` is opt-in
    "csd": None,  # CICS resource-definition deck (DFHCSDUP/CEDA, #3211-followup) -- declarative, no risk axes
    "css": None,
    "csv": None,
    # #2511: DDL columns and SQL PL variables are strongly typed (no sqlite type
    # affinity); SQLCODE/SQLSTATE can be silently ignored unless a handler is
    # DECLAREd; variables must be DECLAREd before SET.
    "db2_sql": (True, False, True, True),
    # #5622: same typing/handler/DECLARE discipline as db2_sql (strong column types;
    # PL/pgSQL errors propagate unless an EXCEPTION block catches them; variables are
    # DECLAREd).
    "postgresql": (True, False, True, True),
    "dart": (True, False, True, True),
    "dockerfile": (False, False, True, False),  # RUN lines are shell; ARG/ENV are global
    "easytrieve": (True, False, True, False),  # files and reports are global
    "fortran": (True, False, False, False),  # IMPLICIT NONE is not the default; bounds unchecked
    "glsl": (True, False, True, True),
    "go": (True, False, True, True),  # errors are values; ignoring one is legal
    "groovy": (False, False, True, False),  # dynamic by default; script bindings are implicit globals
    "haskell": (True, True, True, True),
    # #2503: raw z/Architecture assembler -- untyped storage, no enforced error
    # channel (an ignored SQLCODE/abend code is legal), raw addresses
    # everywhere, and every symbol is section/program scope.
    "hlasm": (False, False, False, False),
    "hlo": None,
    "html": None,
    "java": (True, True, True, True),  # checked exceptions
    "javascript": (False, False, True, False),  # sloppy mode is the default
    "jcl": (False, False, True, False),  # DD names are job-global
    "json": None,
    "kotlin": (True, False, True, True),  # no checked exceptions
    "livecode": (False, False, True, False),
    "lua": (False, False, True, False),  # assignment without `local` is a global
    "m4": (False, False, True, False),  # macro expansion is the definition of implicit
    "makefile": (False, False, True, False),
    "markdown": None,
    "matlab": (False, False, True, True),  # `global` must be declared
    "mlir": None,
    "nix": (False, False, True, True),
    "objective-c": (True, False, False, True),  # C memory model under dynamic dispatch
    "pbtxt": None,
    "perl": (False, False, True, False),  # `use strict` is not the default
    "php": (False, False, True, True),  # function scope needs `global`
    "plaintext": None,
    "pli": (True, False, False, False),  # POINTER/BASED/ALLOCATE/FREE; undeclared names get implicit attributes
    "powershell": (False, False, True, True),  # non-terminating errors continue by default
    "proto": None,
    "python": (False, False, True, True),
    # #2504: dynamically typed (everything is a string); conditions (SYNTAX/
    # ERROR/NOVALUE) are ignored unless SIGNAL ON installs a handler; no raw
    # memory model of its own; a routine without PROCEDURE shares the caller's
    # whole variable pool -- implicit globals by default.
    "rexx": (False, False, True, False),
    # #8625: CLIST -- untyped (every value is a string), no memory model, errors are ignored
    # unless `ERROR DO` installs a handler, variables are global to the nested CLISTs.
    "clist": (False, False, True, False),
    "ruby": (False, False, True, True),
    "crystal": (True, True, True, True),  # #5623: compiler-checked types and nil; GC; no implicit globals
    # #6572: dynamically typed (Dialyzer is opt-in); GC per process; immutable data, no implicit globals
    "elixir": (False, False, True, True),
    # #6572: dynamically typed (Dialyzer is opt-in); GC per process; single assignment, no implicit globals
    "erlang": (False, False, True, True),
    # #6572: dynamically typed, GC, no implicit globals (a module-level `global` must be declared)
    "julia": (False, False, True, True),
    # #6572: statically typed, no null (option types), GC, no implicit globals
    "ocaml": (True, True, True, True),
    # #6572: statically typed, GC (ARC / ORC); `nil` exists for ref / ptr, no implicit globals
    "nim": (True, False, True, True),
    # #6572: declarative configuration; no static types, no GC or nil, and no implicit globals (every `var.` is declared)
    "hcl": (False, False, True, True),
    # #6572: dynamically typed, GC; no declarations, and `<<-` creates a global when no enclosing binding exists
    "r": (False, False, True, False),
    "rust": (True, True, True, True),
    "scala": (True, False, True, True),
    "fsharp": (True, False, True, True),
    "scheme": (False, False, True, True),  # `set!` on an unbound name is an error
    "shell": (False, False, True, False),
    "solidity": (True, False, True, True),  # low-level `call` returns a bool that can be ignored
    "sqlite": (False, False, True, True),  # type affinity, not types
    "swift": (True, True, True, True),  # `throws` must be `try`-ed
    "tcl": (False, False, True, True),  # procs need `global`
    "td": None,  # TableGen
    "typescript": (True, False, True, True),
    "xml": None,
    "yacc": (False, False, False, False),  # untyped $$/$N; actions are C; yylval/yytext are global
    "yaml": None,
    "zig": (True, True, False, True),  # error unions must be handled; manual memory
    "acs": (False, False, True, True),  # implicit int/fixed/str; no exceptions or pointers
    "zscript": (True, False, True, True),  # typed, garbage-collected; no exceptions
}

# Dialects: resolved before the strictness and fidelity lookups so a family member
# takes its parent's row rather than a default (#2653 opened on embedded_python
# landing tier 3 because it was not the literal string "python").
LANGUAGE_FAMILY: dict[str, str] = {
    "embedded_python": "python",
    "micropython": "python",
}

STRICTNESS_IRC_PER_GAP = 0  # Irc = gaps * this; zero since the #2720 pilot (was 1)
STRICTNESS_OT_PER_GAP = 0.0  # Ot = 1 + gaps * this; zero since the #2720 pilot (was 0.10)


def resolve_language_family(lang_id: str) -> str:
    """The row a language reads strictness and fidelity from (itself unless a dialect)."""
    return LANGUAGE_FAMILY.get(lang_id, lang_id)


def strictness_constants(lang_id: str) -> tuple[int, float]:
    """(Irc, Ot) for a language: one Irc per `False` strictness column, Ot scaled with it.

    No row, or an explicit `None` row (data / markup / config), yields (0, 1.0): an
    unknown language gets NO language-level risk term, the opposite of the old
    fall-through-to-tier-3 default.
    """
    row = LANGUAGE_STRICTNESS.get(resolve_language_family(lang_id))
    if not row:
        return 0, 1.0
    gaps = sum(1 for flag in row if not flag)
    return gaps * STRICTNESS_IRC_PER_GAP, 1.0 + gaps * STRICTNESS_OT_PER_GAP


# ------------------------------------------------------------------------------
# 3. STRUCTURAL ASSET MASKS
# Consumed by: signal_processor.py
# ------------------------------------------------------------------------------
ASSET_MASKS = {
    # Files strictly treated as literature (Bypasses active logic math)
    "DOCUMENTATION_LANGUAGES": {
        "plaintext",
        "markdown",
        "restructuredtext",
        "asciidoc",
        "org-mode",
        "tex",
        "latex",
    },
    # ==============================================================================
    # DEFENSIVE DESIGN: RECURSIVE TESTING TRAP PREVENTION
    # SAST tools frequently generate false-positive "Lack of Coverage" alerts on
    # configuration files or the test artifacts themselves. This explicit exclusion
    # mask ensures the engine never demands unit tests for inert data, generated
    # scaffolding, or test snapshots, drastically reducing alert fatigue.
    # ==============================================================================
    "UNTESTABLE_EXTENSIONS": {
        # 1. UI, Styling & Markup (Declarative layout, no active logic)
        "css",
        "scss",
        "sass",
        "less",
        "html",
        "htm",
        "svg",
        # 2. Data & Configuration (Inert structures and environment settings)
        "json",
        "yaml",
        "yml",
        "toml",
        "ini",
        "cfg",
        "conf",
        "rc",
        "xml",
        "plist",
        "pbtxt",
        # 3. Documentation & Plaintext (Human-readable prose, tables, and logs)
        "md",
        "mdx",
        "txt",
        "text",
        "rst",
        "csv",
        "tsv",
        "log",
        "out",
        "err",
        # 4. Build, Infra & Schemas (Scaffolding and type definitions)
        "cmake",
        "mk",
        "make",
        "in",
        "ac",
        "m4",
        "patch",
        "diff",
        "sql",
        "proto",
        "graphql",
        "gql",
        # 5. Mainframe Inert Matter (Copybooks, Job Control and screen definitions)
        "cpy",
        "jcl",
        "bms",
        # 6. TEST ARTIFACTS (The "Tester" Exclusions)
        # Prevents the engine from demanding test coverage on test outputs/snapshots.
        "snap",
        "tst",
        "cut",
    },
    "UNTESTABLE_NAMES": {
        "readme",
        "license",
        "manifest",
        "version",
        "manifest.uuid",
        "authors",
        "notice",
        "copying",
        "changelog",
        "contributing",
        "configure",
        "cmake-configure",
        "makefile",
        "gnumakefile",
        "cmakelists.txt",
        "kbuild",
        "makeconf",
        "makevars",
        "gradlew",
        "build",
        "install",
        "setup",
        "bootstrap",
        "__init__.py",
    },
    # Files invisible to the active logic rankings (e.g. JSON dumps)
    "STRUCTURAL_ASSETS": {
        "markdown",
        "plaintext",
        "rst",
        "text",
        "html",
        "css",
        "scss",
        "sass",
        "less",
        "xml",
        "svg",
        "csv",
        "yaml",
        "yml",
        "json",
        "toml",
        "proto",
        "pbtxt",
        "mlir",
        "hlo",
        "td",
    },
}
# ------------------------------------------------------------------------------
# 4. ENVIRONMENTAL MODIFIERS (Path Modifiers)
# # Consumed by: signal_processor.py
# ------------------------------------------------------------------------------
PATH_MODIFIERS = {
    "Cognitive Load Exposure": [
        # 1. The Dictionary (Static Mapping)
        # Translation files, constants, and enums have massive line counts but almost
        # zero logical complexity. Dampen them heavily so they don't look like giant risks.
        (
            re.compile(r"(?:^|/)(?:i18n|locales?|translations?|constants?|enums?)/", re.I),
            0.80,
        ),
        # 2. The Abstraction (Declarations & Headers)
        # Expanded to catch C++ headers (.hpp, .hxx). These files outline structure
        # without containing execution mass.
        (re.compile(r"\.(?:d\.ts|h|hpp|hxx|cpy)$", re.I), 0.85),
        # 3. The Config (Application Setup)
        # Expanded to catch environments and setup scripts. Usually highly declarative.
        (
            re.compile(
                r"(?:^|/)(?:configs?|settings|environments?|setup|makefile|\.env|cntl|jcl)\b",
                re.I,
            ),
            0.70,
        ),
        # 4. The Junk Drawer (Low-Context Logic)
        # Utilities and helpers lack specific domain context. Developers have to guess
        # what parts of the app use them, slightly increasing the cognitive tax.
        (re.compile(r"(?:^|/)(?:utils?|helpers?|common|shared)/", re.I), 1.05),
        # 5. The Deep Nest (Structural Complexity)
        # Files buried 5+ directories deep (e.g., src/app/modules/user/views/components/btn.js).
        # High cognitive load just to mentally map where the file lives in the galaxy.
        (re.compile(r"(?:[^/]+/){5,}"), 1.10),
        # 6. The Brain (Global State Management)
        # Reducers, stores (Redux/Vuex/MobX), and global contexts. These files manipulate
        # data that affects the entire application, requiring massive mental overhead to edit safely.
        (re.compile(r"(?:^|/)(?:stores?|states?|reducers?|contexts?)/", re.I), 1.15),
        # 7. The Verification Sieve
        # Test files are naturally dense with assertions and mocked data.
        # Dampen their cognitive load so they don't outweigh actual application logic.
        (
            re.compile(
                r"(?:^|/)(?:tests?|specs?|testing)/|_spec\.[a-zA-Z]+$|\.test\.[a-zA-Z]+$",
                re.I,
            ),
            0.50,
        ),
    ],
    "Error & Exception Exposure": [
        # 1. Security & Auth Boundaries (Core Security & Auth)
        # Highly secure zones dedicated to authentication, authorization, and cryptography.
        # Massive reduction in risk exposure because this is explicit defensive mass.
        (
            re.compile(r"(?:^|/)(?:auth|security|policies|permissions|roles|crypto)/", re.I),
            0.80,
        ),
        # 2. The Contract (Strong Typing, Models & Schemas)
        # Expanded to catch DTOs, Schemas, Contracts, TypeScript declaration files,
        # and standard POJO/Entity bags (e.g., /data/, /models/).
        # Shields simple data buckets from being penalized for lacking defensive logic.
        (
            re.compile(
                r"(?:^|/)(?:types|interfaces|schemas|dtos|contracts|data|models|entities|pojos|copybooks?|cpy|copy)/|\.cpy$",
                re.I,
            ),
            0.85,
        ),
        (re.compile(r"\.d\.ts$", re.I), 0.05),  # Heavy dampen for pure type definitions
        # 3. The Validator (Input & Boundary Defense)
        # Expanded to catch modern request pipelines like middleware and interceptors.
        (
            re.compile(
                r"(?:^|/)(?:validators?|sanitizers?|guards?|middlewares?|interceptors?)/",
                re.I,
            ),
            0.90,
        ),
        # 4. Unchecked Execution Zones (Raw & Unchecked Data)
        # Areas where memory management or input sanitization is deliberately turned off.
        # Added 'high_risk_execution' (e.g., dangerouslySetInnerHTML) and 'unverified'.
        (re.compile(r"(?:^|/)(?:unsafe|raw|danger|escape|unverified)/", re.I), 1.25),
        # 5. The Override (Explicit Safety Bypasses)
        # Distinct from Tech Debt. These are files specifically named to bypass
        # security, typing, or linting rules (e.g., /force/, /ignore/).
        (re.compile(r"(?:^|/)(?:bypasses?|overrides?|ignores?|force)/", re.I), 1.20),
    ],
    "Tech Debt Exposure": [
        # 1. Retired / Legacy Assets (Safely Retired / Ignored)
        # Amplifies slightly, but dampens overall execution risk because it's not active.
        # Added 'obsolete' and 'old'
        (
            re.compile(r"(?:^|/)(?:archive|legacy|deprecated|obsolete|old)s?/", re.I),
            0.50,
        ),
        # 2. Volatile Workspaces (Unfinished / Volatile)
        # High volatility. Added 'temp' and 'draft'.
        (re.compile(r"(?:^|/)(?:tmp|temp|scratch|wip|draft)s?/", re.I), 1.05),
        # 3. The Laboratory (Experimental Code)
        # Features that were tested but never fully merged or cleaned up.
        # Extremely high risk if accidentally imported into core logic.
        (
            re.compile(r"(?:^|/)(?:experimental|experiments|sandbox|spikes?)/", re.I),
            1.10,
        ),
        # 4. Acknowledged Tech Debt (Hacks & Workarounds)
        # Code explicitly named as a patch, shim, or hack. This is the definition
        # of structural tech debt and deserves a high exposure penalty.
        (
            re.compile(r"(?:^|/)(?:hacks?|patches|shims|polyfills|workarounds)/", re.I),
            1.15,
        ),
        # 5. The Graveyard (Dead / Backup Files)
        # If files with these extensions bypassed the Aperture filter and made it
        # to the pipeline, they are pure cognitive load and high debt.
        (re.compile(r"\.(?:bak|old|orig|conflict)$", re.I), 1.20),
        # The Build Config Exemption
        # Gradle files often contain tooling TODOs that do not reflect architectural logic debt.
        (re.compile(r"\.gradle$", re.I), 0.0),
        # The Verification Exemption
        # Tests often contain mocked "TODO" strings to test parsers, or deliberate hacks
        # for negative testing. They do not represent architectural debt.
        (
            re.compile(
                r"(?:^|/)(?:tests?|specs?|testing)/|_spec\.[a-zA-Z]+$|\.test\.[a-zA-Z]+$|.*IT\.java$",
                re.I,
            ),
            0.0,
        ),
        # ---> NEW: The Documentation/Examples Exemption <---
        # Forgive example code for lacking production-grade tests/safety
        (re.compile(r"(?:^|/)examples?/", re.I), 0.0),
    ],
    "Documentation Exposure": [
        # 1. The Blueprint (Standard Directories)
        # Expanded to catch singular /doc/, /tutorials/, /guides/, and /wiki/
        (
            re.compile(r"(?:^|/)(?:docs?|examples?|tutorials?|guides?|wiki|man)/", re.I),
            0.0,
        ),
        # 2. The Glossary (Core Repository Literature)
        # Catches standard root or nested community files (README, CHANGELOG, CONTRIBUTING, etc.)
        (
            re.compile(
                r"(?:^|/)(?:README|CHANGELOG|CONTRIBUTING|LICENSE|INSTALL|AUTHORS|SECURITY)\b",
                re.I,
            ),
            0.0,
        ),
        # 3. The Atlas (Standard Documentation Formats)
        # Captures Markdown, MDX (React Markdown), and reStructuredText (Python) anywhere in the repo
        (re.compile(r"\.(?:md|mdx|rst)$", re.I), 0.00),
        # 4. The Interactive Spec (API Docs & Notebooks)
        # Catches Swagger/OpenAPI schemas and Jupyter Notebooks (executable examples)
        (
            re.compile(r"(?:^|/)(?:swagger|openapi)\.(?:json|yaml|yml)$|\.ipynb$", re.I),
            0.90,
        ),
        # 5. The Story (UI Component Documentation)
        # Expanded slightly to catch singular `.story.` formats just in case
        (re.compile(r"\.(?:stories|story|visual)\.", re.I), 0.90),
        # 6. The Verification Exemption
        # Unit tests rarely require formal JSDoc/RDoc blocks. Drop doc risk to 0.
        (
            re.compile(
                r"(?:^|/)(?:tests?|specs?|testing)/|_spec\.[a-zA-Z]+$|\.test\.[a-zA-Z]+$",
                re.I,
            ),
            0.0,
        ),
    ],
    "Testing Exposure": [
        # 1. The Universal Standard: 'test' is safe across all languages
        (re.compile(r"(?:^|/)tests?/|(?:^|/)testing/|\.test\b|_test\b", re.I), 0.0),
        # 2. The Spec Sieve (Ruby, JS/TS, Dart)
        # Only drops to 0 if the file inside /spec/ belongs to a spec-heavy language,
        # OR if it explicitly has '.spec' or '_spec' in the filename.
        (
            re.compile(r"(?:^|/)specs?/.*\.(?:rb|js|jsx|ts|tsx|dart)$|\.spec\b|_spec\b", re.I),
            0.0,
        ),
        # 3. The Perl Sieve
        # Strictly requires the file to be a .t file if it lives in a t/ folder
        (re.compile(r"(?:^|/)t/.*\.t$", re.I), 0.0),
        # 4. Standard E2E and Mock Blankets
        (re.compile(r"^e2e/|^cypress/|^playwright/", re.I), 0.00),
        (re.compile(r"/mocks/|/__mocks__/", re.I), 0.00),
        # 5. Build Orchestration Exemption (Do not punish build scripts for lacking unit tests)
        (re.compile(r"(?:^|/)tools?/|(?:^|/)build/|(?:^|/)scripts?/", re.I), 0.0),
        # 6. Specific Directory & File Exemptions
        # Forgive the autosetup directory for not having tests
        (re.compile(r"(?:^|/)autosetup/", re.I), 0.0),
        # Dampen the testing expectation for the WASM build tools
        (re.compile(r"(?:^|/)ext/wasm/mkdist\.sh$", re.I), 0.0),
        # Forgive global configure scripts
        (re.compile(r"(?:^|/)configure\.sh$", re.I), 0.0),
        # Forgive WordPress UI Pattern arrays for lacking PHPUnit tests
        (re.compile(r"(?:^|/)inc/patterns/", re.I), 0.0),
        # 7. The Legacy CGI Exemption
        # Root-level CGI scripts (common in 90s/00s Perl) are tested via E2E browser automation.
        (re.compile(r"^[^/]+\.cgi$", re.I), 0.0),
        # ---> NEW: The Documentation/Examples Exemption <---
        # Forgive example code for lacking production-grade tests/safety
        (re.compile(r"(?:^|/)examples?/", re.I), 0.0),
        # Catch mainframe 8-char test prefixes (e.g., lgtestp1.cbl)
        (re.compile(r"(?:^|/)[a-zA-Z]{0,2}test[a-z0-9]*\.(?:cbl|cob)$", re.I), 0.0),
    ],
    "Dead Code Exposure": [
        # 1. The Template (Expected Dead Code)
        # Boilerplates, stubs, and generators intentionally contain commented-out
        # "example" code. Dampen this heavily so the engine doesn't penalize it.
        (
            re.compile(r"(?:^|/)(?:templates?|stubs?|scaffolds?|fixtures?|examples?)/", re.I),
            0.75,
        ),
        # 2. The Lab (Experimental Safe Zones)
        # Expanded to include sandboxes and drafts. Dead/commented code here is
        # just part of the scientific process.
        (
            re.compile(
                r"(?:^|/)(?:experiments?|poc|spikes?|sandbox|playgrounds?|drafts?)/",
                re.I,
            ),
            0.85,
        ),
        # 3. The Critical Path (Core Application Logic)
        # Expanded to include /src/, /lib/, and /services/. Leaving dead code in
        # the main execution arteries creates structural friction and doubt.
        (
            re.compile(r"(?:^|/)(?:core|kernel|main|src|lib|services|providers)/", re.I),
            1.15,
        ),
        # 4. Application Entrypoints (Application Entrypoints)
        # The absolute worst place for dead code. Files like index.js, main.go, or App.tsx
        # are the first things a new developer reads. Commented-out garbage here
        # sets a terrible precedent and deserves maximum penalty.
        (
            re.compile(
                r"(?:^|/)(?:index|main|app|server|bootstrap|init)\.(?:js|ts|jsx|tsx|go|py|c|cpp|rs|java)$",
                re.I,
            ),
            1.25,
        ),
    ],
    "API Exposure": [
        # 1. The Event Hook (Inbound Triggers)
        # Webhooks and event subscribers that listen to third-party systems
        # (like Stripe or GitHub). High exposure to external payload formats.
        (
            re.compile(r"(?:^|/)(?:webhooks?|listeners?|subscribers?|events?)/", re.I),
            1.10,
        ),
        # 2. Public Routing Interfaces (Standard HTTP/REST)
        # Expanded to catch routes, routers, handlers, and endpoints.
        # This is the standard "front door" for client-to-server traffic.
        (
            re.compile(
                r"(?:^|/)(?:api|controllers?|routes?|routers?|handlers?|endpoints?)/",
                re.I,
            ),
            1.15,
        ),
        # 3. The Graph (Complex Data Queries)
        # GraphQL and RPC (gRPC, tRPC) layers. These files expose massive,
        # interconnected data graphs to the client. A mistake here can cause
        # catastrophic N+1 database queries or data leaks.
        (
            re.compile(r"(?:^|/)(?:graphql|resolvers?|mutations?|queries|rpc|grpc|trpc)/", re.I),
            1.20,
        ),
        # 4. The Distribution Contract (SDKs & Public Exports)
        # Expanded to catch packages and public-facing barrels. If a file lives in an
        # SDK or /pkg/ directory, modifying it forces every consumer to update.
        # This carries the absolute highest architectural risk penalty.
        (re.compile(r"(?:^|/)(?:sdk|public|pkg|packages?|exports?)/", re.I), 1.25),
    ],
    "Concurrency Exposure": [
        # 1. The Isolated Worker (Expected Async)
        # Dedicated background processors, thread pools, and task queues.
        # Concurrency here is expected and architecturally isolated, so we dampen the risk.
        (
            re.compile(
                r"(?:^|/)(?:workers?|jobs?|queues?|tasks?|threads?|pools?|background)/",
                re.I,
            ),
            0.85,
        ),
        # 2. The Stream (Continuous Temporal Flux)
        # Real-time data pipes like WebSockets or RxJS observables. Higher baseline
        # risk because data is constantly in motion and state is volatile.
        (
            re.compile(
                r"(?:^|/)(?:streams?|sockets?|websockets?|pubsub|observables?|rx)/",
                re.I,
            ),
            1.05,
        ),
        # 3. View-Layer Synchronization (Client-Side Race Conditions)
        # Expanded to catch pages and screens. UI components that execute heavy asynchronous
        # logic are the classic source of "unmounted-component" memory leaks and visual race conditions.
        (re.compile(r"(?:^|/)(?:ui|views?|components?|pages?|screens?)/", re.I), 1.15),
        # 4. The Global Mutator (State-Level Race Conditions)
        # Global state stores (Redux, Zustand, Vuex) managing concurrent operations.
        # A race condition here doesn't just glitch a button; it corrupts the entire application state.
        (re.compile(r"(?:^|/)(?:stores?|states?|reducers?|contexts?)/", re.I), 1.20),
        # 5. The Declarative Baseline (Material Science)
        # HTML/CSS/XML use declarative tags for resource fetching (lazy loading, async scripts).
        # This is handled by the browser engine, not the developer, carrying near-zero execution risk.
        (re.compile(r"\.(html|htm|css|scss|svg|xml)$", re.I), 00.0),
    ],
    "State Flux Exposure": [
        # 1. Dedicated State Managers (Expected State Mutations)
        # Dedicated state managers, databases, and caches. Flux here is the
        # primary purpose of the file, so we dampen the risk exposure.
        # Expanded to catch modern stores like Pinia, Zustand, and Vuex.
        (
            re.compile(
                r"(?:^|/)(?:stores?|states?|redux|vuex|pinia|zustand|mobx|contexts?|databases?|caches?)\b",
                re.I,
            ),
            0.85,
        ),
        # 2. The Transaction (Local Volatility)
        # Dedicated mutation handlers, form controllers, and actions.
        # Expected to have high variable turnover, but safely scoped.
        (re.compile(r"(?:^|/)(?:mutations?|actions?|forms?|inputs?)/", re.I), 0.95),
        # 3. The View Tangle (Component-Level Side Effects)
        # UI components should ideally consume state, not mutate it wildly.
        # High state flux in a /components/ or /views/ directory indicates massive
        # prop-drilling, "spaghetti" hooks, and a high risk of render loop bugs.
        (re.compile(r"(?:^|/)(?:components?|views?|pages?|screens?)/", re.I), 1.10),
        # 4. Impure Utility Functions (Junk Drawer Mutations)
        # Utility and helper functions should strictly be "pure functions" (input -> output).
        # If a file in /utils/ is heavily mutating variables or triggering state
        # changes, it is a hidden side-effect and highly dangerous.
        (re.compile(r"(?:^|/)(?:utils?|helpers?|shared|common)/", re.I), 1.15),
        # 5. Global Configuration State (Runtime Configuration Changes)
        # The absolute highest state flux risk. Files designated for environments,
        # constants, or configs should be completely static after boot. If the
        # engine detects state mutations here, the application is poisoning its own roots.
        (
            re.compile(r"(?:^|/)(?:configs?|envs?|globals?|constants?|settings?)/", re.I),
            1.25,
        ),
        # The Migration Exemption (Database State Changes)
        # SQL and migration scripts are designed to mutate state. Dampen to 0.
        (re.compile(r"(?:^|/)migrations?/|\.sql$", re.I), 0.0),
        # The Migration Exemption (Database State Changes)
        # SQL, migration scripts, and Gradle configs are designed to mutate state. Dampen to 0.
        (re.compile(r"(?:^|/)migrations?/|\.sql$|\.gradle$", re.I), 0.0),
        # ---> NEW: The Verification Exemption (Integration Tests & Mocks) <---
        # Integration tests (*IT.java) are highly volatile by design to mock state changes.
        (re.compile(r"(?:^|/)(?:tests?|specs?|testing)/|.*IT\.java$", re.I), 0.0),
        # ---> NEW: The Documentation/Examples Exemption <---
        # Forgive example code for lacking production-grade tests/safety
        (re.compile(r"(?:^|/)examples?/", re.I), 0.0),
    ],
    "Structural Mass": [
        # ==============================================================================
        # DEFENSIVE DESIGN: PARSER SATURATION & AST BLOAT PREVENTION
        # Massive auto-generated files (e.g., Protobufs, Swagger, Webpack chunks)
        # will mathematically crush standard AST parsers and inflate a repository's
        # structural mass. These targeted dampeners artificially reduce the gravitational
        # weight of generated code, ensuring human-written architecture remains the
        # focal point of the analysis without risking OOM (Out of Memory) crashes.
        # ==============================================================================
        # The Cryptographic & Test Vector Dampener
        # Auto-generated data arrays explode parser argument math. Extreme reduction
        # prevents these static payloads from registering as massive logic hubs.
        (
            re.compile(r"(?:^|/)(?:wycheproof_tests|test_vectors|testdata|tests/data)/", re.I),
            0.001,
        ),
        # The Code-Generation Dampener
        # Deeply dampens auto-generated files (e.g., Protobufs, boilerplate)
        # so machine-written code doesn't mathematically outweigh human architecture.
        (
            re.compile(r"(?:^|/)(?:zz_generated.*|.*\.pb\.go|.*\.generated\.go)", re.I),
            0.05,
        ),
        # ---> NEW: The DB Migration & Schema Dampener <---
        # Dampens auto-generated database migrations and schema snapshots. These are
        # declarative mappings of state, not complex, human-maintained execution paths.
        (
            re.compile(r"(?:^|/)(?:migrations?|schema)/.*\.(?:sql|ts|js|rb|py)$", re.I),
            0.05,
        ),
        (
            re.compile(r"(?:\d{10,}_[a-z0-9_]+)\.(?:sql|ts|js|rb|py)$", re.I),
            0.05,
        ),
        # The Vendored Directory Dampener
        # Neutralizes standard third-party ecosystem folders (vendor, node_modules)
        # to prevent external dependencies from eclipsing the core repository.
        (
            re.compile(r"(?:^|/)(?:resources/lib|vendor|node_modules|third_party)/", re.I),
            0.02,
        ),
        # The Global Frontend Vendor Dampener
        # Neutralizes massive JS bundles (jQuery, React, minified files) that hide
        # outside standard vendor folders, preventing them from crushing the physics engine.
        (
            re.compile(
                r"(?:^|/)(?:jquery[^/]*\.js|bootstrap[^/]*\.js|typeahead[^/]*\.js|.*\.min\.js)$",
                re.I,
            ),
            0.01,
        ),
        # ---> NEW: The Compiled Chunk & Bundle Dampener <---
        # Neutralizes Webpack/Vite production build outputs (e.g., main.a8b9.js, chunk-123.js)
        # that leak into public/ or static/ directories, mimicking massive logic hubs.
        (
            re.compile(
                r"(?:^|/)(?:chunk-[a-z0-9_.-]+|main\.[a-f0-9]{8,}\.(?:js|css)|[a-z0-9_.-]+\.bundle\.js)$",
                re.I,
            ),
            0.01,
        ),
        # ---> NEW: The React SVG / Vector Graphics Dampener <---
        # Dampens UI components that are purely exported SVG path data (e.g., Icon.jsx).
        # Prevents raw vector math from artificially inflating UI framework density.
        (
            # BUG FIX #2769: the extension alternation was missing its group, so
            # `|` bound at the TOP level and the second alternative was a bare
            # `tsx?$` -- unanchored to any directory, it matched every path
            # ending in `ts`/`tsx` (and `.mts`, `.cts`, `foo.d.ts`, and
            # extensionless names like `scripts/run_tests`). Every TypeScript
            # file in every scan took this 0.1 dampener, so `structural_mass`
            # read 10x light for one of the most commonly scanned language
            # families. The intent is legible from the token list and is
            # directory-scoped: an icon/logo/asset that happens to be code.
            re.compile(r"(?:^|/)(?:icons?|illustrations?|logos?|assets?)/.*\.(?:jsx?|tsx?)$", re.I),
            0.10,
        ),
        # ---> NEW: The Test Snapshot & Fixture Dampener <---
        # Neutralizes auto-generated UI snapshots and massive mock data payloads (like cryptographic keys)
        # so they do not artificially inflate the mass of the verification suite.
        (
            re.compile(r"(?:^|/)(?:__snapshots__|__mocks__|fixtures?)/|.*\.snap$", re.I),
            0.001,
        ),
        # ---> NEW: The Academic Test Script Dampener <---
        # Heavily reduces the mass of massive procedural test/bug scripts in academic MATLAB/Python repos.
        (re.compile(r"(?:^|/)test/test_.*\.m$", re.I), 0.05),
        # The DevOps & Automation Dampener
        # Reduces the structural weight of CI/CD shell scripts and automation tooling
        # so deployment pipelines don't mimic core application complexity.
        (
            re.compile(r"(?:^|/)(?:scripts?|ci|cd|docker|e2e)/.*\.(?:sh|bash|zsh)$", re.I),
            0.10,
        ),
        # The Declarative & Type Definition Dampener
        # Dampens TS types and CSS files, as union types and variables artificially
        # inflate branch/argument math without containing active execution logic.
        (
            re.compile(
                r"\.css$|\.scss$|\.d\.ts$|\.types\.ts$|/types\.ts$|params?\.ts$|schema\.ts$|\.cpy$|\.bms$",
                re.I,
            ),
            0.05,
        ),
        # The Parser & Lexer Tooling Dampener
        # C-based lexers and code generators explode mass calculations due to giant
        # auto-generated switch statements. Neutralizes their structural gravity.
        (
            re.compile(r"(?:^|/)(?:tools|chem/KPP/kpp|var/da/makedepf90[^/]*)/", re.I),
            0.001,
        ),
        # The External Modules Dampener
        # Heavily reduces the weight of external I/O or bundled communication libraries
        # so they do not distort the physical footprint of the primary application.
        (re.compile(r"(?:^|/)external/", re.I), 0.001),
        # The Upstream Ports Dampener
        # Reduces the mass of vendored upstream ecosystem ports (like contrib/crypto)
        # ensuring the map focuses on the native system architecture.
        (re.compile(r"(?:^|/)(?:contrib|crypto)/", re.I), 0.01),
        # The Translation & Localization Dampener
        # Crushes massive i18n YAML/JSON dictionaries so they don't outweigh application logic.
        (re.compile(r"(?:^|/)locales?/", re.I), 0.001),
        # ---> NEW: The Generated HTML Docs Dampener <---
        # Prevents auto-generated HTML reference tables from mimicking web-app architecture mass.
        (re.compile(r"(?:^|/)html/.*\.html$", re.I), 0.001),
        # ---> NEW: The Dart Code-Generation Dampener <---
        # Dampens auto-generated Dart files (.g.dart, .freezed.dart) so their massive
        # static data arrays don't masquerade as thousands of logic functions.
        (re.compile(r"\.(?:g|freezed)\.dart$", re.I), 0.05),
        # ---> NEW: The Go Compiler & CGO Auto-Gen Dampener <---
        # Crushes massive compiler-generated SSA rules and CGO-generated system
        # bindings so they don't masquerade as dense human logic.
        (
            re.compile(
                r"(?:^|/)(?:rewrite[A-Za-z0-9_]+\.go|z[a-z0-9_]+\.go|opGen\.go|malloc_generated\.go)$",
                re.I,
            ),
            0.001,
        ),
    ],
}


# ------------------------------------------------------------------------------
# 5. RISK EQUATION TUNING (Sigmoid Curves & Scaling)
# Consumed by: signal_processor.py
# ------------------------------------------------------------------------------
# These constants control the sigmoid curves, thresholds, and hit-weights
# used to calculate 0-100% risk exposures.
RISK_EQUATION_TUNING = {
    "cognitive_load": {
        "branch_clamp": 0.5,
        "flux_clamp": 0.75,
        "flux_mult": 2.0,
        "async_mult": 3.0,
        "heat_mult": 5.0,
        "sigmoid_slope": 4.0,
        "sigmoid_offset": 0.75,
        "doc_mult": 10.0,
    },
    "safety": {
        "danger_weight": 4.0,
        "safety_neg_weight": 1.5,
        "flux_weight": 0.5,
        "test_weight": 0.5,
        "doc_weight": 0.1,
        "laplace_smoothing": 20.0,
        # #4548 item 6: slope 12 reached 99 at a net density of 0.38 weighted hits per line, so 3.8-23% of
        # files pinned at 99-100 and the ranking among them was lost. Slope 4 (the cognitive_load slope)
        # reaches 99 only past ~1.15, keeping dense files ordered by density.
        "sigmoid_slope": 4.0,
        "breach_density_min": 0.03,
        "breach_floor_mult": 500.0,
        "breach_floor_max": 80.0,
    },
    "tech_debt": {
        "good_debt_weight": 1.0,
        "bad_debt_weight": 3.0,
        "irc_weight": 0.5,
        "threshold": 5.0,
        "sigmoid_slope": 0.5,
    },
    # #2908 Phase 3: the per-unit coverage ratio has exactly two knobs
    # (docs/risk_documentation_contract.md §1). The six density-era keys
    # (doc_weight, ownership_weight, doc_loc_weight, loc_smoothing,
    # threshold_base, sigmoid_slope) left with the sigmoid they tuned.
    "documentation": {
        "public_weight": 2.0,
        "umbrella_shield": 0.5,
    },
    "verification": {
        "sibling_bonus": 30.0,
        "internal_test_mult": 5.0,
        "threshold_base": 15.0,
        "dynamism_weight": 1.0,  # per-file eval/reflection hits added to the risk side (#2719)
        "sigmoid_slope": 0.25,
        "mass_penalty_div": 20.0,
        "mass_penalty_max": 40.0,
        "risk_floor": 15.0,
    },
    "dead_code": {
        "hit_mult": 3.0,
        "safe_mass_floor": 50.0,
        "threshold_base": 10.0,
        "sigmoid_slope": 0.3,
    },
    "api_exposure": {"log_divisor": 1.5, "ratio_weight": 0.4, "volume_weight": 0.6},
    "concurrency": {
        "loc_padding": 25,  # Override the massive 150 padding in the processor
        "threshold_base": 2.5,  # Lowered from 4.0
        "sigmoid_slope": 0.8,  # Steeper slope to accelerate the score once crossed
    },
    "state_flux": {
        "threshold_base": 6.0,  # Lowered from 15.0 (6% mutation density is much more realistic)
        "sigmoid_slope": 0.40,  # Increased from 0.20 to stretch the curve
    },
    "secrets_risk": {
        "loc_padding": 50,
        # Left extremely sensitive. Hardcoded secrets are never "noise."
        "std_threshold": 3.0,
        "std_slope": 1.0,
        "paranoid_threshold": 0.5,
        "paranoid_slope": 2.0,
    },
}

# ------------------------------------------------------------------------------
# 6. DOMAIN ONTOLOGIES (Security Profiles & Architectural Anomaly Rules)
# Consumed by: signal_processor.py
# ------------------------------------------------------------------------------
LANGUAGE_SECURITY_PROFILES = {
    "ECOSYSTEMS": {
        # Bare metal, embedded, and legacy mainframe. Pointer math and direct OS hooks are native.
        "systems": {
            "c",
            "cpp",
            "rust",
            "assembly",
            "agc_assembly",
            "zig",
            "cobol",
            "pli",
            "db2_sql",
            "hlasm",
            "fortran",
            "easytrieve",
            "micropython",
            "objective-c",
        },
        # High DOM flux, UI components, and massive string manipulation. Highly vulnerable to XSS.
        "web": {
            "javascript",
            "typescript",
            "html",
            "css",
            "php",
            "ruby",
            "dart",
            "livecode",
        },
        # Deployment, orchestration, and scripting. OS execution is the literal purpose.
        "infra": {
            "shell",
            "powershell",
            # #2504: z/OS automation scripting -- ADDRESS TSO/ISPEXEC host
            # commands are the language's purpose, shell's own profile.
            "rexx",
            "clist",
            "dockerfile",
            "yaml",
            "makefile",
            "m4",
            "xml",
            "json",
            "toml",
            "sqlite",
            "csv",
            "plaintext",
        },
        # Data processing, APIs, and strict-typed object orientation.
        "backend": {
            "python",
            "postgresql",
            "java",
            "go",
            "csharp",
            "kotlin",
            "scala",
            "fsharp",
            "crystal",
            "elixir",
            "scheme",
            "tcl",
            "matlab",
            "perl",
            "haskell",
            "lua",
            "apex",
            "swift",
            "zscript",
            "acs",
        },
    },
    # Baseline multipliers applied when the file MATCHES its neighborhood's dominant ecosystem
    "NATIVE_WEIGHTS": {
        "systems": {
            "memory": 0.1,
            "state_mutation": 1.0,
            "injection": 1.0,
        },  # Pointer math is normal
        "web": {
            "memory": 1.0,
            "state_mutation": 0.3,
            "injection": 2.0,
        },  # DOM flux is normal, XSS is deadly
        "infra": {
            "memory": 1.0,
            "state_mutation": 1.0,
            "injection": 1.0,
        },  # OS commands are literally the point
        "backend": {
            "memory": 1.5,
            "state_mutation": 1.5,
            "injection": 1.5,
        },  # Standard aggressive baseline
    },
    # ==============================================================================
    # DEFENSIVE DESIGN: POLYGLOT CONTEXTUAL ANOMALY DETECTION
    # A vulnerability's severity is dictated by its environment. Standard OS execution
    # is expected in a shell script, but highly anomalous in a frontend UI component.
    # This matrix multiplies threat scores when an asset exhibits behaviors hostile
    # to its native ecosystem (e.g., detecting C-style memory pointers inside a Node.js
    # web layer), flagging potential Trojans or backdoors.
    # ==============================================================================
    "ECOSYSTEM_MISMATCH_WEIGHTS": {
        "systems_in_web": {
            "memory": 5.0,
        },  # C code hiding in a JS app = Trojan
        "web_in_systems": {"state_mutation": 3.0},  # JS embedded in C firmware = Bizarre architecture
    },
    # ---> THE BASELINE SPATIAL DISPERSIONS (Z-Score baselines) <---
    "ARCHETYPE_DISPERSIONS": {
        "Cluster 0: Native Core & Memory Management": 4.58,
        "Cluster 1: Object-Oriented Services & Typed Abstractions": 4.92,
        "Cluster 2: Declarative Definitions & Data Models": 2.87,
        "Cluster 3: C-Headers & Preprocessor Macros": 5.38,
        "Cluster 4: High-Complexity Closures & Orchestration": 4.86,
        "Cluster 5: Universal Dependencies (The God Nodes)": 4.99,
        "Cluster 6: UI Frameworks & View Layers": 4.61,
        "Cluster 7: Async Logic & Concurrency Orchestration": 6.25,
        "Cluster 8: Test Suites & Mock Environments": 6.53,
        "Cluster 9: I/O Boundaries & Scripting Automation": 4.50,
    },
}


# ------------------------------------------------------------------------------
# 7. RECORDING SCHEMAS & UI MAPPINGS
# Consumed by: gpu_recorder.py, audit_recorder.py, llm_recorder.py, detector.py
# ------------------------------------------------------------------------------
class RecordingSchemas(TypedDict):
    # RISK_SCHEMA/SIGNAL_SCHEMA/etc. are read with .index() throughout the
    # codebase (galaxyscope.py, signal_processor.py, record_keeper.py, ...).
    # Without this TypedDict, the dict's mixed list/dict values widen to
    # Collection[str], which has no .index() -- the single largest source
    # of mypy fan-out errors repo-wide (#431).
    RISK_SCHEMA: list[str]
    # VECTOR_NAMES (gitgalaxy#2991, Option A): the canonical new-name ->
    # legacy risk_* name mapping for the 13 per-file vectors in RISK_SCHEMA.
    # The temporal-crucible validation record (epic #2982) established that
    # these vectors measure per-file activity/content surface, not defect
    # probability -- the risk_ prefix overclaimed. The risk_* names remain
    # the ACTUAL emitted DB columns / JSON keys everywhere (schema/back-compat:
    # temporal-crucible's queries, crucible bless baselines, and SARIF
    # consumers all still read risk_*); this mapping is the single source of
    # truth for translating to the new descriptive vocabulary on
    # report/brief DISPLAY surfaces only. See docs/vectors.md.
    VECTOR_NAMES: dict[str, str]
    SIGNAL_SCHEMA: list[str]
    SAT_SCHEMA: list[str]
    GPU_TEXTURE_LOOKUPS: list[str]
    FRIENDLY_MAP: dict[str, str]
    EXPOSURE_LABELS: dict[str, str]


RECORDING_SCHEMAS: RecordingSchemas = {
    "RISK_SCHEMA": [
        "cognitive_load",
        "safety_score",
        "tech_debt",
        "verification",
        "api_exposure",
        "concurrency",
        "state_flux",
        "dead_code",
        "spec_match",
        "stability",
        "churn",
        "documentation",
        # --- THE SECURITY & VULNERABILITY LENSES ---
        "secrets_risk",
    ],
    # gitgalaxy#2991 (Option A, disposition table in the issue comments):
    # descriptive-layer renames for 11 of the 13 RISK_SCHEMA vectors, plus
    # the 2 PROMOTE-flagged history vectors (hist_stability/hist_churn) that
    # mark the family the validation record actually supports as predictive
    # -- currently inert (ablated to zero by GITGALAXY_DISABLE_GIT_HISTORY in
    # every scan) pending temporal-crucible#29's history-enabled mode and
    # gitgalaxy#2987's defect-lift promotion gate. `tech_debt`/`secrets_risk`
    # additionally carry a REWORK flag (gitgalaxy#2984, #2979) unrelated to
    # naming -- the rename does not imply the formula artifact is fixed.
    #
    # Values are the legacy risk_* names as still emitted in the DB
    # columns/JSON keys today -- do not change these values; they are the
    # dual-emission anchor. Renaming a vector here does NOT change what
    # RISK_SCHEMA, the DB schema, or any recorded output emits.
    "VECTOR_NAMES": {
        "complexity_load": "risk_cognitive_load",
        "guard_balance": "risk_safety_score",
        "debt_markers": "risk_tech_debt",
        "test_surface": "risk_verification",
        "connectivity": "risk_api_exposure",
        "concurrency_surface": "risk_concurrency",
        "mutation_surface": "risk_state_flux",
        "dead_code_surface": "risk_dead_code",
        "spec_alignment": "risk_spec_match",
        "hist_stability": "risk_stability",
        "hist_churn": "risk_churn",
        "doc_surface": "risk_documentation",
        "credential_material": "risk_secrets_risk",
    },
    "SIGNAL_SCHEMA": [
        "branch",
        "short_circuit",
        "structural_boundaries",
        "args",
        "func_start",
        "class_start",
        "safety",
        "safety_bypasses",
        "high_risk_execution",
        "io",
        "api",
        "state_mutation",
        "dead_code",
        "doc",
        "test",
        "concurrency",
        "ui_framework",
        "closures",
        "globals",
        "decorators",
        "generics",
        "comprehensions",
        "scientific",
        "reflection_metaprogramming",
        "import",
        "ownership",
        "planned_debt",
        "fragile_debt",
        "spec_exposure",
        "ssr_boundaries",
        "events",
        "dependency_injection",
        "macros",
        "pointers",
        "memory_alloc",
        "inline_asm",
        "telemetry",
        "debug_prints",
        "explicit_casts",
        "panics_and_aborts",
        "thread_sleeps",
        "bitwise_ops",
        "sync_locks",
        "immutability_locks",
        "cleanup",
        "encapsulation",
        "listeners",
        "test_skip",
        "indent_tabs",
        "indent_spaces",
        "hardware_bridge",
        "cryptography",
        # --- NEW: DOMAIN INTENT SENSORS ---
        "auth_middleware",
        "ipc_rpc_bridges",
        "serialization_parsing",
        "regex_execution",
        "time_date_logic",
        # --- NEW: AI & LLM SENSORS ---
        # ai_tools/ai_memory/ai_logic_loop removed (#323): unlike the other
        # 6 categories here, which just need "does this file import X" (a
        # lexical pattern regex can do that), these 3 were trying to detect
        # BEHAVIOR -- agent tool-calling, agent memory/state management,
        # autonomous ReAct-style execution loops. No regex-based Structural
        # Signature engine can reliably tell "this file imports langchain"
        # apart from "this file implements an autonomous execution loop";
        # the latter is a semantic/structural pattern, not a lexical one.
        # They had zero producers anywhere in language_standards.py --
        # always-zero dead weight, not a functioning (if imperfect)
        # detector, and permanently unfixable via this engine's approach.
        "llm_api",
        "llm_orchestrator",
        "llm_vector_store",
        "llm_local_compute",
        "ml_traditional",
        "dl_frameworks",
        # --- NEW: ADVANCED ALGORITHMIC SENSORS ---
        "lazy_evaluation",
        "vectorized_math",
        # --- NEW: LINGUISTIC & SLOP SENSORS ---
        "core_var_decl",
        "design_camel_case",
        "design_snake_case",
        "design_pascal_case",
        "design_upper_case",
        "design_short_vars",
        "design_long_vars",
        "duplicate_logic",
        "unreferenced_by_name",
        # --- NEW: INSTRUCTIONAL PROOF SENSORS (LITERATURE) ---
        "lit_code_blocks",
        "lit_diagrams",
        "lit_headers",
        "lit_links",
        # --- NEW: PASSIVE SECURITY LENS OBSERVERS ---
        "sec_reflection_metaprogramming",
        "sec_safety_bypasses",
        "sec_io",
        "sec_high_risk_execution",
        "sec_state_mutation",
        "sec_dead_code",
        "sec_bitwise_ops",
        "sec_shadow_imports",
        "sec_homoglyphs",
        "sec_hardcoded_secrets",
        "sec_extension_mismatch",
        "sec_entropy",
        # sec_tainted_injection: the taint compute was removed in #3101 (score-dead
        # since #1020, measured ~0% precision/recall). The NAME is FROZEN here as a
        # permanent always-zero placeholder -- same reason as prompt_injection/
        # agentic_rce below: deleting it shifts every later feature's K-Means index.
        # It will be fully deleted together with the corpus rescan + archetype
        # retrain tracked as the #3101 follow-up, not in the standalone landing.
        "sec_tainted_injection",
        # prompt_injection/agentic_rce (#1020): the detection logic behind
        # these is gone (security_lens.py no longer computes them), but the
        # names MUST stay here as permanent always-zero placeholders rather
        # than being deleted outright. SIGNAL_SCHEMA's positional order feeds
        # signal_processor.py's K-Means archetype-classification feature
        # vector (_classify_archetype's raw_vector) -- unlike RISK_SCHEMA,
        # which only holds output scores. Deleting entries here shifts every
        # later feature's index against the pre-trained SCALER_MEDIANS/
        # SCALER_IQRS/centroid models, silently reclassifying nearly every
        # file's archetype (confirmed via a full golden-master corpus
        # regeneration during #1020: massive file_cluster_N/Repository
        # Archetype drift, not just the intended risk-key removal). Leaving
        # them in place costs nothing: a pre-existing, unrelated bug already
        # meant these were permanently 0 for every file even before this
        # removal (galaxyscope.py always prefixes security_lens.py's counts
        # with "sec_", but these two names were never sec_-prefixed here, so
        # raw_signals.get("prompt_injection"/"agentic_rce") never matched).
        "prompt_injection",
        "agentic_rce",
        # --- NEW: GLASSWORM-STYLE SELF-PROPAGATION DETECTOR (#1150) ---
        # Appended at the end, not grouped with the other "sec_" entries above,
        # per the same positional constraint documented on prompt_injection/
        # agentic_rce just above: SIGNAL_SCHEMA order feeds signal_processor.py's
        # K-Means archetype classifier positionally, so inserting mid-list would
        # silently reclassify every file's archetype against the pre-trained
        # SCALER_MEDIANS/centroid models.
        "sec_unicode_steganography",
        "sec_self_propagation",
        # --- NEW: RAW DATABASE SINK / SQLi CONFIRMATION (#2985) ---
        # Appended at the end for the same positional reason as the two
        # entries above. Both were already computed per file and folded into
        # `equations` -- "sec_db_hooks" by security_lens.py's THREAT_SIGNATURES
        # and "sec_amplified_sql_injection" by galaxyscope.py's spatial
        # correlation of a public `api` against that sink (a CO-LOCATION, not a
        # proven data-flow path -- see #3018) -- but neither name
        # was in this list, so hit_vector dropped them and they reached no
        # recorder: no audit-JSON signature row, no file_data column. Every
        # other security-lens count was already persisted (13 under their
        # threat_* SHORT_KEY_MAP name, 2 under their raw sec_ name); these two
        # were the whole of the gap #2985 asked about.
        #
        # Dimension-safety note for the next append: a "sec_"-prefixed name
        # costs the archetype classifier nothing. raw_vector skips every
        # ARCHETYPE_EXCLUDED_SIGNALS member AND every "sec_" name
        # (signal_processor.py), so this list grew 95 -> 97 while the live
        # feature vector stayed at 83 dims and the pre-trained
        # SCALER_MEDIANS/centroids still match. A NON-sec_ append would not
        # be free.
        "sec_db_hooks",
        "sec_amplified_sql_injection",
        # --- NEW: DURABLE SHARED-CONFIG MUTATION (#3084) ---
        # Appended at the end for the same positional reason as the entries
        # above. This is the NON-sec_ append the #2985 dimension-safety note
        # warned about, but the cost moved since that note was written: the
        # v2.8.1 self-describing brains classify from their own recorded
        # FEATURE_NAMES (see signal_processor.py's #ENGINE-PARITY block), so
        # shipped brains simply never read the new name -- archetypes are
        # unchanged at scan time, no dimension mismatch. The candidate
        # feature vector widens 83 -> 84 only at the retrain owed at merge
        # (batched with the retrain #3157's dormant-slot activation already
        # owes); that retrain PR adds the file-model dimension and re-pins
        # EXPECTED_CONTRACT_SHA. This landing must not touch either.
        "system_config_mutation",
    ],
    "SAT_SCHEMA": [
        "name",
        "loc",
        "branch",
        "angle_x10",
        "args",
        "type_id",
        "control_flow_x1000",
        "mag_x10",
        "start_line",
        "end_line",
        "docstring",
    ],
    "GPU_TEXTURE_LOOKUPS": [
        "standard",
        "crystalline",
        "plates",
        "digital",
        "metallic",
        "necrosis",
        "io",
        "check",
        "verification",
        "mutation",
        "event",
        "logic",
        "high_risk_execution",
    ],
    "FRIENDLY_MAP": {
        "m_locs": "Coding Lines of Code (LOC)",
        "locs": "Total Lines of Code (LOC)",
        "lang_ids": "Detected Languages",
        "lang_id": "Primary Language",
        "mass": "Structural Mass",
        "author_distribution": "Author Distribution",
        "control_flow_ratio": "Control Flow Ratio",
        "verification": "Testing & Verification Exposure",
        "cognitive_load": "Cognitive Load Exposure",
        "safety_score": "Error & Exception Exposure",
        "tech_debt": "Technical Debt Exposure",
        "spec_match": "Specification Audit Alignment",
        "churn": "Code Volatility (Churn)",
        "documentation": "Documentation Risk Exposure",
        "api_exposure": "Public API Surface Area",
        "state_flux": "State Mutation Exposure",
        "branch": "Control Flow Branches",
        "short_circuit": "Short-Circuit Operators",
        "structural_boundaries": "Structural Keywords (return/def/void/export)",
        "args": "Calls & Signatures With Arguments",
        "func_start": "Function/Method Declarations",
        "class_start": "Class/Entity Declarations",
        "safety": "Defensive Checks (assert/try/guards)",
        "safety_bypasses": "Unsafe Constructs (sprintf/strcpy/void*/any)",
        "high_risk_execution": "High-Risk Execution Commands",
        "io": "I/O and Network Boundaries",
        "api": "Public / Exported Surface",
        "state_mutation": "State Mutation",
        "dead_code": "Commented-out Code (Dead Logic)",
        "doc": "Structured Documentation Blocks",
        "test": "Unit Test Assertions",
        "concurrency": "Asynchronous/Concurrent Execution",
        "ui_framework": "UI / View Layer Components",
        "closures": "Closures and Anonymous Functions",
        "globals": "Global State Dependencies",
        "decorators": "Decorators and Annotations",
        "generics": "Generic Type Abstractions",
        "comprehensions": "Collection Iterators / Comprehensions",
        "scientific": "Scientific & Mathematical Operations",
        "reflection_metaprogramming": "Metaprogramming (Macros, Reflection, goto)",
        "import": "Module Dependencies (Imports)",
        "ownership": "Authorship Metadata",
        "planned_debt": "Planned Work (TODOs)",
        "fragile_debt": "Acknowledged Tech Debt (FIXMEs)",
        "spec_exposure": "Specification Traceability Tags",
        "ssr_boundaries": "Server-Side Rendering Contexts",
        "events": "Event Publishers / Emitters",
        "dependency_injection": "Dependency Injection Constructs",
        "macros": "Preprocessor Macros",
        "pointers": "Pointer Arithmetic & Addressing",
        "memory_alloc": "Manual Memory Allocation",
        "inline_asm": "Inline Assembly Blocks",
        "telemetry": "Structured Telemetry & Logging",
        "debug_prints": "Ad-hoc Print / Debug Statements",
        "explicit_casts": "Explicit Type Casts",
        "panics_and_aborts": "Error Exits (raise/throw/abort)",
        "thread_sleeps": "Sleeps & Timed Waits",
        "bitwise_ops": "Bitwise Operations",
        "sync_locks": "Thread Synchronization Locks",
        "immutability_locks": "Immutability (const/readonly/final)",
        "cleanup": "Resource Deallocation & Cleanup",
        "encapsulation": "Private Scope (private/static/_name)",
        "listeners": "Event Listeners & Subscribers",
        "test_skip": "Bypassed / Skipped Tests",
        "indent_tabs": "Structural Tab Indentations",
        "indent_spaces": "Structural Space Indentations",
        # --- AI & LLM UI MAPPINGS ---
        "llm_api": "Cloud LLM API Integrations",
        "llm_orchestrator": "AI Orchestration Frameworks",
        "llm_vector_store": "Vector Databases (RAG)",
        "llm_local_compute": "Local Inference & Tensor Math",
        "ml_traditional": "Traditional Machine Learning (Stats/Trees)",
        "dl_frameworks": "Deep Learning & Neural Networks",
        "lazy_evaluation": "Lazy Evaluation & Generators (O(1) Memory)",
        "vectorized_math": "Vectorized Math & Tensor Operations",
        # --- INSTRUCTIONAL PROOF SENSORS (LITERATURE) ---
        "lit_code_blocks": "Instructional Code Examples",
        "lit_diagrams": "Architectural Diagrams (Mermaid/PlantUML)",
        "lit_headers": "Structured Literature Headers",
        "lit_links": "Hyperlinked Literature References",
        # --- SECURITY LENS UI MAPPINGS (Plain English) ---
        "sec_reflection_metaprogramming": "High-Entropy / Obfuscated Logic",
        "sec_safety_bypasses": "Safety & Constraint Bypasses",
        "sec_io": "External Network & I/O Hooks",
        "sec_high_risk_execution": "Dynamic Code Execution (Eval/Exec)",
        "sec_state_mutation": "Global Environment Mutation",
        "sec_dead_code": "Commented-Out Executable Logic",
        "sec_bitwise_ops": "Low-Level Bitwise / Cryptographic Math",
        "sec_shadow_imports": "Non-Standard / Steganographic Imports",
        "sec_homoglyphs": "Non-Standard Unicode / Homoglyphs",
        "sec_hardcoded_secrets": "Embedded Credentials & Keys",
        "sec_unicode_steganography": "Invisible Unicode Payload Smuggling",
        "sec_self_propagation": "Self-Referential File Copy/Overwrite (Worm Pattern)",
        "sec_db_hooks": "Raw Database Sinks (Query/Cursor Execution)",
        "sec_amplified_sql_injection": "Public API Declared Near Raw DB Sink",
        # --- VULNERABILITY EXPOSURE MAPPINGS (Plain English) ---
        "secrets_risk": "Hardcoded Credential Exposure",
    },
    "EXPOSURE_LABELS": {
        "cognitive_load": "Cognitive Load Exposure",
        "safety_score": "Error & Exception Exposure",
        "tech_debt": "Tech Debt Exposure",
        "verification": "Testing Exposure",
        "api_exposure": "API Exposure",
        "concurrency": "Concurrency Exposure",
        "state_flux": "State Flux Exposure",
        "dead_code": "Commented Logic Exposure",
        "spec_match": "Specification Exposure",
        "stability": "Instability Exposure",
        "churn": "Volatility Exposure",
        "documentation": "Documentation Exposure",
        # --- SECURITY LENS UI LABELS (Plain English) ---
        "secrets_risk": "Hardcoded Payload Artifacts",
    },
}

# ------------------------------------------------------------------------------
# 7a2. VECTOR PRESENTATION ROLES (gitgalaxy#3111 / #3114)
#
# RISK_SCHEMA says what is COMPUTED. These two maps say how a vector may be
# PRESENTED. Both are display-layer only: RISK_SCHEMA, the risk_* DB columns,
# the JSON keys and every sigmoid formula are untouched, same additive
# discipline as the #2994 tier model below.
#
# The problem both maps solve, measured on the zopeneditor-sample scan
# (COBOL/PL-I/JCL/HLASM/REXX, 51 files): `spec_match` and `documentation` both
# read mode=100 / median=50, because each is a "fraction NOT covered by a
# convention" meter and neither convention is present in most codebases. The
# brief's Primary Risk Drivers line takes the top 4 vectors by raw value, so
# those two constants occupied 2 of 4 slots on ALL TEN top-10 entries, crowding
# out the vectors that actually differentiate the files (State Flux, Safety
# Score). A line meant to discriminate was reprinting two constants.
#
# OPTIONAL_VECTORS -- not computed unless the operator asks for it. Maps the
# RISK_SCHEMA name to the config key that enables it. A spec-tag traceability
# convention ([SPEC-n] and similar) is used by few shops; for everyone else the
# vector is a constant at ceiling, so OFF is the honest default. When disabled
# the vector is absent from every display surface -- NOT rendered as 0.0, which
# would assert full spec alignment rather than "not measured".
OPTIONAL_VECTORS: dict[str, str] = {
    "spec_match": "SPEC_ALIGNMENT",
}

# CONTEXT_VECTORS -- computed and reported always, but never eligible for the
# risk-driver narrative. Maps the RISK_SCHEMA name to the reason, which is
# quoted in the brief so a reader sees why it sits where it does. Unlike
# OPTIONAL_VECTORS this is reframing, not disabling: documentation coverage is
# informative for nearly every shop (#3114 is explicit that the vector is fine
# and only its placement is wrong), it just is not a fragility signal, and its
# own contract (docs/risk_documentation_contract.md, #2908) defines it as a
# weight-share of units a reader cannot recover from docs -- coverage, by
# construction.
CONTEXT_VECTORS: dict[str, str] = {
    "documentation": "documentation coverage, not a fragility driver",
}


def inactive_vectors(scan_config: dict[str, Any] | None = None) -> set[str]:
    """RISK_SCHEMA names NOT measured on this scan (gitgalaxy#3111).

    The single source of truth for "absent, not zero". Every display surface
    -- the section 6 table, the ranked-file drivers line, the targeted vector
    sections -- asks this instead of testing config keys itself, so adding a
    second optional vector needs no renderer changes.

    Lives here, beside OPTIONAL_VECTORS, rather than on SignalProcessor: the
    recorders need it too and importing the processor into a recorder to reach
    it would be a cycle for a dict lookup.
    """
    cfg = scan_config or {}
    return {vector for vector, config_key in OPTIONAL_VECTORS.items() if not cfg.get(config_key)}


# ------------------------------------------------------------------------------
# 7b. MEASUREMENT TIERS (gitgalaxy#2994 -- successor to #2991/#2984/#2979)
# Consumed by: signal_processor.py (Tier 1/3 family sums + relations,
# calculate_risk_vector; Tier 2 snapshot percentiles, summarize_galaxy_metrics),
# record_keeper.py (dynamic fam_*/pct_fam_*/pct_vec_*/rel_* column generation),
# llm_recorder.py (Surface Family Profile, section 6b).
#
# The measurement-tier model is ADDITIVE: the frozen legacy risk_* columns
# (RISK_SCHEMA above), their sigmoid formulas, and every mp/multiplier stay
# byte-identical -- golden masters, bless baselines, and the
# import_policy_gate 50.0-cutoff are unaffected. Tiers surface only in
# new telemetry keys / DB columns / the LLM brief. See docs/vectors.md
# "The tier model" for the full design writeup.
#
# Tier 1 -- SURFACE_FAMILIES: a declarative {family: [signal, ...]} map over
# SIGNAL_SCHEMA. A file's per-family value is the RAW SUM of its member
# signal counts, taken from raw_signals -- NOT the mitigation-suppressed
# exposure_vector. This is deliberate ("raw truth by construction"): a file
# whose legacy risk_safety_score is zeroed by an inline `galaxyscope:ignore`
# can still show a nonzero `guards` family total. See the suppression-
# interplay test in test_signal_processor.py.
#
# SURFACE_FAMILY_EXEMPT documents every SIGNAL_SCHEMA name deliberately left
# out of every family, with a one-line reason. The contract -- enforced by
# tests/core_engine/test_surface_families_contract.py -- is: every
# SIGNAL_SCHEMA name appears in EXACTLY ONE family XOR EXEMPT (never both,
# never neither); every family/exempt member is a real SIGNAL_SCHEMA name;
# no fam_*/pct_fam_*/pct_vec_*/rel_* column name collides with an existing
# file_data column. That test is the arbiter of this map, not this comment.
# ------------------------------------------------------------------------------

SURFACE_FAMILIES: dict[str, list[str]] = {
    "memory": ["memory_alloc", "explicit_casts"],
    "cleanup": ["cleanup"],
    "guards": ["safety", "immutability_locks", "encapsulation"],
    "danger": ["safety_bypasses", "high_risk_execution", "inline_asm", "panics_and_aborts"],
    "concurrency": ["concurrency", "thread_sleeps", "sync_locks", "lazy_evaluation"],
    "connectivity": ["api", "spec_exposure", "ssr_boundaries", "auth_middleware"],
    "io": ["io"],
    "crypto": ["cryptography"],
    "ipc": ["hardware_bridge", "ipc_rpc_bridges"],
    "time": ["time_date_logic"],
    "serialization": ["serialization_parsing"],
    "regex": ["regex_execution"],
    "events": ["events", "telemetry", "listeners"],
    "tests": ["test", "test_skip"],
    "docs": ["doc", "lit_code_blocks", "lit_diagrams", "lit_headers", "lit_links"],
    "debt": ["planned_debt", "fragile_debt", "debug_prints", "duplicate_logic"],
    "mutation": ["state_mutation", "core_var_decl", "system_config_mutation"],
    "dead_code": ["dead_code", "unreferenced_by_name"],
    "credential": ["sec_hardcoded_secrets", "sec_entropy"],
    "threat": [
        "sec_reflection_metaprogramming",
        "sec_shadow_imports",
        "sec_homoglyphs",
        "sec_extension_mismatch",
        "sec_tainted_injection",
        "sec_unicode_steganography",
        "sec_self_propagation",
    ],
    "ml_ai": [
        "scientific",
        "llm_api",
        "llm_orchestrator",
        "llm_vector_store",
        "llm_local_compute",
        "ml_traditional",
        "dl_frameworks",
        "vectorized_math",
    ],
    "ui": ["ui_framework"],
}

SURFACE_FAMILY_EXEMPT: dict[str, str] = {
    # --- structural-shape (11): substrate of code complexity/shape, not a
    # --- measurement surface in their own right ---
    "branch": "structural-shape: control-flow substrate, not a surface family",
    "short_circuit": "structural-shape: control-flow substrate (boolean operators), not a surface family",
    "structural_boundaries": "structural-shape: sequential-logic substrate, not a surface family",
    "args": "structural-shape: function-signature substrate, not a surface family",
    "func_start": "structural-shape: unit-of-code substrate, not a surface family",
    "class_start": "structural-shape: unit-of-code substrate, not a surface family",
    "globals": "structural-shape: variable-scope substrate, not a surface family",
    "decorators": "structural-shape: annotation substrate, not a surface family",
    "import": "structural-shape: dependency-wiring substrate, not a surface family",
    "dependency_injection": "structural-shape: wiring-pattern substrate, not a surface family",
    "macros": "structural-shape: code-generation substrate, not a surface family",
    "bitwise_ops": "structural-shape: low-level-operator substrate, not a surface family",
    # --- style/naming (8): cosmetic convention, not a risk/activity surface ---
    "design_camel_case": "style/naming: cosmetic naming convention",
    "design_snake_case": "style/naming: cosmetic naming convention",
    "design_pascal_case": "style/naming: cosmetic naming convention",
    "design_upper_case": "style/naming: cosmetic naming convention",
    "design_short_vars": "style/naming: cosmetic naming convention",
    "design_long_vars": "style/naming: cosmetic naming convention",
    "indent_tabs": "style/naming: cosmetic formatting convention",
    "indent_spaces": "style/naming: cosmetic formatting convention",
    # --- ownership (1): single-signal authorship metadata, its own concern ---
    "ownership": "ownership: authorship metadata, not a surface family",
    # --- paradigm (3): functional/generic-programming style markers ---
    "closures": "paradigm: functional-style marker, not a surface family",
    "generics": "paradigm: generic-programming style marker, not a surface family",
    "comprehensions": "paradigm: functional-style marker, not a surface family",
    # --- metaprogramming marker (1, #4548): the language-level construct count (C/C++: function-like
    # --- #define macros and goto), not a threat. The threat family carries the security lens's own
    # --- sec_reflection_metaprogramming (threat_obfuscated) instead, so macro-only headers
    # --- (glext.h, _sal.h) no longer drive fam_threat ---
    "reflection_metaprogramming": (
        "metaprogramming marker: language-level macro/reflection count, not a threat surface (#4548)"
    ),
    # --- pointer-use marker (1, #4548): a dereference/indirection count (92-98% of the old memory family
    # --- on C/C++), a language-idiom density, not a memory-corruption signal. Allocation and cast
    # --- surface stay in the memory family; the raw `pointers` count is still emitted per file ---
    "pointers": "pointer-use marker: dereference/indirection count, not a memory-corruption surface (#4548)",
    # --- sec_* lens duplicates (6): would double-count signals already
    # --- summed under their non-sec_ counterpart's family ---
    "sec_safety_bypasses": "sec_* duplicate of 'safety_bypasses' (danger family); would double-count",
    "sec_io": "sec_* duplicate of 'io' (io family); would double-count",
    "sec_high_risk_execution": "sec_* duplicate of 'high_risk_execution' (danger family); would double-count",
    "sec_state_mutation": "sec_* duplicate of 'state_mutation' (mutation family); would double-count",
    "sec_dead_code": "sec_* duplicate of 'dead_code' (dead_code family); would double-count",
    "sec_bitwise_ops": "sec_* duplicate of 'bitwise_ops' (structural-shape exempt); would double-count",
    # --- injection-surface sensors (2, #2985): a raw DB sink and the spatial
    # --- confirmation built on it. Neither is a standalone activity surface ---
    "sec_db_hooks": (
        "sec_* lens sink already covered by the 'io' family: every language's io rule "
        "matches the DB drivers this fires on (python's covers sqlalchemy/psycopg2/asyncpg); "
        "would double-count"
    ),
    "sec_amplified_sql_injection": (
        "derived correlation, not a raw sensor count: a spatial confirmation over 'api' "
        "(connectivity family) and 'sec_db_hooks'; summing it would double-count both"
    ),
    # --- always-zero (2): detector removed (#1020), kept only for
    # --- SIGNAL_SCHEMA positional stability (see the comment at their
    # --- definition site in SIGNAL_SCHEMA above) ---
    "prompt_injection": "always-zero: detector removed (#1020), positional placeholder only",
    "agentic_rce": "always-zero: detector removed (#1020), positional placeholder only",
}

# ------------------------------------------------------------------------------
# 7c. Signal display names (gitgalaxy#8009)
# ------------------------------------------------------------------------------
# What each SIGNAL_SCHEMA signal actually counts, in words a reader can use.
# Several persisted column names describe something else: `struct_linear` is
# the structural_boundaries rule (return/def/void/export keywords, present in
# 85% of functions), not "linear code"; `state_safety_neg` is safety_bypasses
# (sprintf/strcpy/void*/any), not "negative safety checks"; `state_heat_triggers`
# is reflection_metaprogramming (goto/#define/getattr). Audit:
# temporal-crucible docs/signal_name_audit.md.
#
# Display layer only, following the #2991 Option-A precedent: the DB columns,
# JSON keys and FRIENDLY_MAP labels (golden-mastered byte for byte) are
# unchanged. Each entry is rule key -> (persisted column, display name); the
# column is RecordKeeper.SHORT_KEY_MAP's mapping (identity where it has none),
# so one table answers either spelling. tests/core_engine/
# test_signal_display_names.py is the arbiter: every SIGNAL_SCHEMA key has
# exactly one entry, every column matches the recorder, names are unique.
# docs/signals.md is the reader-facing table.
# ------------------------------------------------------------------------------

SIGNAL_DISPLAY_NAMES: dict[str, tuple[str, str]] = {
    # --- structure ---
    "branch": ("struct_branch", "Branches & Conditionals"),
    "short_circuit": ("struct_short_circuit", "Short-Circuit Boolean Operators"),
    "structural_boundaries": ("struct_linear", "Structural Keywords (return/def/void/export)"),
    "args": ("struct_args", "Calls & Signatures With Arguments"),
    "func_start": ("struct_func_start", "Function Declarations"),
    "class_start": ("struct_class_start", "Class / Struct Declarations"),
    "closures": ("struct_closures", "Closures & Lambdas"),
    "decorators": ("struct_decorators", "Decorators, Annotations & Attributes"),
    "generics": ("struct_generics", "Generics & Type Parameters"),
    "comprehensions": ("struct_comprehensions", "Comprehensions & Collection Pipelines"),
    "macros": ("struct_macros", "Preprocessor Directives & Macros"),
    "core_var_decl": ("struct_var_decl", "Variable Declarations"),
    "indent_tabs": ("struct_tabs", "Tab Indentation"),
    "indent_spaces": ("struct_spaces", "Space Indentation"),
    "design_camel_case": ("struct_camel_case", "camelCase Names"),
    "design_snake_case": ("struct_snake_case", "snake_case Names"),
    "design_pascal_case": ("struct_pascal_case", "PascalCase Names"),
    "design_upper_case": ("struct_upper_case", "UPPER_CASE Names"),
    "design_short_vars": ("struct_short_vars", "Short Names"),
    "design_long_vars": ("struct_long_vars", "Long Names"),
    # --- state ---
    "safety_bypasses": ("state_safety_neg", "Unsafe Constructs (sprintf/strcpy/void*/any)"),
    "high_risk_execution": ("state_danger", "Process Exit, Eval & Shell Execution"),
    "state_mutation": ("state_flux", "State Mutation"),
    "dead_code": ("state_graveyard", "Commented-Out Code"),
    "unreferenced_by_name": ("state_unreferenced", "Unreferenced Definitions"),
    "duplicate_logic": ("state_slop_duplicates", "Duplicated Logic"),
    "planned_debt": ("state_planned_debt", "TODO / Stub Markers"),
    "fragile_debt": ("state_fragile_debt", "FIXME / HACK Markers"),
    "panics_and_aborts": ("state_bailout_hits", "Error Exits (raise/throw/abort)"),
    "thread_sleeps": ("state_halt_hits", "Sleeps & Timed Waits"),
    "reflection_metaprogramming": ("state_heat_triggers", "Metaprogramming (Macros, Reflection, goto)"),
    "pointers": ("state_pointers", "Pointers & Addressing"),
    "memory_alloc": ("state_memory_alloc", "Manual Memory Allocation"),
    "explicit_casts": ("state_cast_hits", "Explicit Casts & Conversions"),
    "debug_prints": ("state_print_hits", "Print / Console Output"),
    "bitwise_ops": ("bitwise_ops", "Bitwise Operations"),
    # --- architecture ---
    "io": ("arch_io", "File & Network I/O"),
    "api": ("arch_api", "Public / Exported Surface"),
    "concurrency": ("arch_concurrency", "Async & Concurrency"),
    "import": ("arch_import", "Imports & Includes"),
    "ui_framework": ("arch_ui_framework", "UI Components"),
    "globals": ("arch_globals", "Global State"),
    "ipc_rpc_bridges": ("arch_ipc", "Processes, IPC & RPC"),
    "ssr_boundaries": ("arch_ssr_boundaries", "Server Response Boundaries"),
    "events": ("arch_events", "Event Channels (emit/subscribe/poll)"),
    "scientific": ("arch_scientific", "Math & Scientific Calls"),
    "dependency_injection": ("arch_dependency_injection", "Dependency Injection"),
    "inline_asm": ("arch_inline_asm", "Inline Assembly"),
    "hardware_bridge": ("arch_hardware", "Hardware / Serial Access"),
    "cryptography": ("arch_crypto", "Cryptography Libraries"),
    "serialization_parsing": ("arch_serialization", "Serialization & Parsing (JSON etc.)"),
    "regex_execution": ("arch_regex", "Regex & String Matching"),
    "time_date_logic": ("arch_time", "Time & Date Logic"),
    "system_config_mutation": ("arch_sys_config", "System Configuration Changes"),
    # --- defense ---
    "safety": ("def_safety", "Defensive Checks (assert/try/guards)"),
    "doc": ("def_doc", "Documentation Blocks"),
    "test": ("def_test", "Test Assertions"),
    "ownership": ("def_ownership", "Authorship Tags"),
    "spec_exposure": ("def_spec_exposure", "Spec Reference Tags"),
    "telemetry": ("def_telemetry", "Structured Logging"),
    "sync_locks": ("def_sync_locks", "Locks & Synchronization"),
    "immutability_locks": ("def_freeze_hits", "Immutability (const/readonly/final)"),
    "cleanup": ("def_cleanup", "Resource Cleanup (close/free/dispose)"),
    "encapsulation": ("def_encapsulation", "Private Scope (private/static/_name)"),
    "listeners": ("def_listeners", "Event Listeners & Handlers"),
    "test_skip": ("def_test_skip", "Mocks, Stubs & Skipped Tests"),
    "auth_middleware": ("def_auth", "Authentication & Permission Checks"),
    # --- AI / ML ---
    "llm_api": ("llm_api", "Cloud LLM API Calls"),
    "llm_orchestrator": ("llm_orchestrator", "LLM Orchestration Frameworks"),
    "llm_vector_store": ("llm_vector_store", "Vector Database Use"),
    "llm_local_compute": ("llm_local_compute", "Local Inference & Tensor Libraries"),
    "ml_traditional": ("ml_traditional", "Classical Machine Learning"),
    "dl_frameworks": ("dl_frameworks", "Deep Learning Frameworks"),
    "lazy_evaluation": ("lazy_evaluation", "Lazy Evaluation & Generators"),
    "vectorized_math": ("vectorized_math", "Vectorized / Tensor Math"),
    # --- literature ---
    "lit_code_blocks": ("lit_code_blocks", "Docs: Code Examples"),
    "lit_diagrams": ("lit_diagrams", "Docs: Diagrams"),
    "lit_headers": ("lit_headers", "Docs: Section Headers"),
    "lit_links": ("lit_links", "Docs: Links"),
    # --- security lens ---
    "sec_reflection_metaprogramming": ("threat_obfuscated", "Security: Obfuscated / Dynamic Code"),
    "sec_safety_bypasses": ("threat_bypasses", "Security: Safety Bypasses"),
    "sec_io": ("threat_network_hooks", "Security: Network & I/O Hooks"),
    "sec_high_risk_execution": ("threat_eval_exec", "Security: Eval / Exec"),
    "sec_state_mutation": ("threat_env_mutation", "Security: Environment Mutation"),
    "sec_dead_code": ("sec_dead_code", "Security: Commented-Out Executable Code"),
    "sec_bitwise_ops": ("threat_crypto_math", "Security: Bitwise / Crypto-Style Math"),
    "sec_shadow_imports": ("threat_stego_imports", "Security: Unusual Imports"),
    "sec_homoglyphs": ("threat_homoglyphs", "Security: Homoglyph Identifiers"),
    "sec_hardcoded_secrets": ("threat_private_info", "Security: Hard-Coded Secrets"),
    "sec_extension_mismatch": ("threat_extension_mismatch", "Security: File Extension Mismatch"),
    "sec_entropy": ("threat_entropy", "Security: High-Entropy Strings"),
    "sec_tainted_injection": ("threat_tainted_injection", "Security: Tainted Input Reaching a Sink"),
    "prompt_injection": ("prompt_injection", "Security: Prompt Injection (detector removed)"),
    "agentic_rce": ("agentic_rce", "Security: Agentic RCE (detector removed)"),
    "sec_unicode_steganography": ("sec_unicode_steganography", "Security: Invisible Unicode"),
    "sec_self_propagation": ("sec_self_propagation", "Security: Self-Copying (Worm Pattern)"),
    "sec_db_hooks": ("threat_db_sinks", "Security: Raw Database Calls"),
    "sec_amplified_sql_injection": ("threat_api_near_db_sink", "Security: Public API Near Raw DB Call"),
}

_SIGNAL_DISPLAY_BY_COLUMN: dict[str, str] = dict(SIGNAL_DISPLAY_NAMES.values())


def signal_display_name(name: str) -> str:
    """Display name for a signal given its rule key (`structural_boundaries`) or
    its persisted column (`struct_linear`); unknown names come back unchanged
    (gitgalaxy#8009)."""
    entry = SIGNAL_DISPLAY_NAMES.get(name)
    if entry:
        return entry[1]
    return _SIGNAL_DISPLAY_BY_COLUMN.get(name, name)


# gitgalaxy#8012: signals whose function_data column is zero for EVERY function
# (8,173,786 in the v2.12.0 population DB, engine b64f42bf). function_data gets
# a column per SIGNAL_SCHEMA entry, but these are never in the per-function hit
# vector, so a 0 there is "not measured at this level", not a measurement. Read
# the file_data column instead. Dropping them from function_data changes the
# archetype feature dimension, so that waits for the next retrain (#4114
# precedent). Pinned by tests/core_engine/test_function_level_scope_8012.py.
FUNCTION_LEVEL_ABSENT_SIGNALS: dict[str, str] = {
    "indent_tabs": "file-level only: naming/indentation style is tallied per file",
    "indent_spaces": "file-level only: naming/indentation style is tallied per file",
    "design_camel_case": "file-level only: naming/indentation style is tallied per file",
    "design_snake_case": "file-level only: naming/indentation style is tallied per file",
    "design_pascal_case": "file-level only: naming/indentation style is tallied per file",
    "design_upper_case": "file-level only: naming/indentation style is tallied per file",
    "design_short_vars": "file-level only: naming/indentation style is tallied per file",
    "design_long_vars": "file-level only: naming/indentation style is tallied per file",
    "core_var_decl": "file-level only: the declaration census feeds the file encapsulation ratio",
    "duplicate_logic": "file-level only: duplicate detection compares whole files",
    "unreferenced_by_name": "file-level only: a cross-file name census (docs/unreferenced_by_name_contract.md)",
    "llm_vector_store": "file-level only: an import-based sensor, and imports sit outside function bodies",
    "llm_local_compute": "file-level only: an import-based sensor, and imports sit outside function bodies",
    "lit_code_blocks": "file-level only: literature sensors run on documentation files",
    "lit_diagrams": "file-level only: literature sensors run on documentation files",
    "lit_headers": "file-level only: literature sensors run on documentation files",
    "lit_links": "file-level only: literature sensors run on documentation files",
    "sec_reflection_metaprogramming": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_safety_bypasses": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_io": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_high_risk_execution": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_state_mutation": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_dead_code": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_bitwise_ops": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_shadow_imports": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_homoglyphs": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_hardcoded_secrets": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_entropy": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_unicode_steganography": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_self_propagation": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_db_hooks": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_amplified_sql_injection": "file-level only: the security lens runs file-wide, never in the per-function hit vector",
    "sec_extension_mismatch": "file-level only: set by the disguised-executable check (#4126) in galaxyscope.py",
    "sec_tainted_injection": "never set: the data-flow taint tracker was removed (#3101), positional placeholder only",
    "prompt_injection": "never set: detector removed (#1020), positional placeholder only",
    "agentic_rce": "never set: detector removed (#1020), positional placeholder only",
}


# ------------------------------------------------------------------------------
# 8. Machine Learning Inference Models
# Consumed by: detector.py, signal_processor.py, security_auditor.py
# ------------------------------------------------------------------------------

# Function Archetypes (K-means Clusters)
# Plain-language definitions of the k=14 function archetypes (keys match the model's
# cluster_names). Surfaced in the LLM report so a reader/agent knows what each inline
# label (e.g. "foo (Compute Cores)") means.
FUNCTION_ARCHETYPE_DEFINITIONS = {
    "C Struct Operations": "high class start, encapsulation, pointers",
    "Many-Argument Workhorses": "high loc, complexity, func internal density",
    "Callbacks & Closures": "high closures, comprehensions, generics",
    "Type Conversions": "high cast, safety neg, func internal density",
    "Parameter Forwarders": "high func start, args, api",
    "Generic / Templated Code": "high generics, decorators, encapsulation",
    "Annotated / Decorated Methods": "high decorators, api, encapsulation",
    "Encapsulated Accessors": "high encapsulation, pointers, flux",
    "Compute Cores": "high func internal density, branch, complexity",
    "Interface Declarations": "high freeze, func start, flux",
    "State Mutators": "high flux, pointers, api",
    "Defensive Guards": "high safety, func internal density, branch",
    "Test Methods": "Test-case functions: dense in test markers with decorators (attributes/annotations such as [Fact], "
    "#[test], @Test); C#, Rust, Java heavy.",
    "Branch-Dense Kernels": "Small, logic-dense functions: very high internal density with heavy branching and "
    "complexity; a sharper cousin of Compute Cores.",
    "Unclassified": "no dominant structural signature (too small or ambiguous)",
}

# Rosetta-governed function-archetype model (k=14, encapsulation 0.3x lens).
# Trained in gitgalaxy-population-analyses/kmeans_clustering (see FUNCTION_ARCHETYPES.md).
# 38-D vector = 5 geometry + 33 per-LOC DNA densities (FEATURE_NAMES order);
# clip raw densities by CAP_VALUES, log1p, RobustScale by MEDIANS/IQRS, multiply by
# FEATURE_WEIGHTS, then nearest centroid -> cluster_names[idx]. signal_processor.py
# builds this vector from each function's hit_vector via DNA_SOURCES.
# #5897: languages whose encapsulation rule counts spelling (lowercase = unexported), so the
# signal is hot on every function and decides the archetype instead of describing it. The
# function classifier multiplies the encapsulation feature of these languages' functions by
# the factor, after scaling (a feature weight, applied on top of FEATURE_WEIGHTS).
FUNCTION_ENCAPSULATION_LANG_WEIGHT = {"go": 0.3}

GENERAL_FUNCTION_INFERENCE_MODEL = {
    "SCALER_MEDIANS": [
        2.303,
        0.0,
        0.693,
        1.0,
        0.0,
        0.0,
        3.045,
        2.494,
        2.494,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
    ],
    "SCALER_IQRS": [
        1.299,
        1.386,
        1.099,
        0.619,
        0.167,
        2.727,
        1.303,
        1.507,
        1.293,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.713,
        2.727,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        2.954,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
    ],
    "FEATURE_NAMES": [
        "log_loc",
        "log_complexity",
        "log_args",
        "keyword_density",
        "func_internal_density",
        "log_density_struct_branch",
        "log_density_struct_linear",
        "log_density_struct_args",
        "log_density_struct_func_start",
        "log_density_struct_class_start",
        "log_density_def_safety",
        "log_density_state_safety_neg",
        "log_density_state_danger",
        "log_density_arch_io",
        "log_density_arch_api",
        "log_density_state_flux",
        "log_density_def_test",
        "log_density_arch_concurrency",
        "log_density_arch_ui_framework",
        "log_density_struct_closures",
        "log_density_arch_globals",
        "log_density_struct_decorators",
        "log_density_struct_generics",
        "log_density_struct_comprehensions",
        "log_density_arch_scientific",
        "log_density_state_heat_triggers",
        "log_density_state_planned_debt",
        "log_density_state_fragile_debt",
        "log_density_struct_macros",
        "log_density_state_pointers",
        "log_density_state_memory_alloc",
        "log_density_state_print_hits",
        "log_density_state_cast_hits",
        "log_density_state_bailout_hits",
        "log_density_def_sync_locks",
        "log_density_def_freeze_hits",
        "log_density_def_cleanup",
        "log_density_def_encapsulation",
    ],
    "FEATURE_WEIGHTS": [
        1.0,
        0.75,
        1.0,
        0.5,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        0.5,
        1.0,
        1.0,
        0.5,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        0.5,
        0.5,
        1.0,
        1.0,
        0.5,
        0.5,
        1.0,
        1.0,
        0.5,
        0.5,
        1.0,
        1.0,
    ],
    "CAP_VALUES": {"def_encapsulation": 33.33333333333333},
    "DNA_SOURCES": {
        "struct_branch": "branch",
        "struct_linear": "structural_boundaries",
        "struct_args": "args",
        "struct_func_start": "func_start",
        "struct_class_start": "class_start",
        "def_safety": "safety",
        "state_safety_neg": "safety_bypasses",
        "state_danger": "high_risk_execution",
        "arch_io": "io",
        "arch_api": "api",
        "state_flux": "state_mutation",
        "def_test": "test",
        "arch_concurrency": "concurrency",
        "arch_ui_framework": "ui_framework",
        "struct_closures": "closures",
        "arch_globals": "globals",
        "struct_decorators": "decorators",
        "struct_generics": "generics",
        "struct_comprehensions": "comprehensions",
        "arch_scientific": "scientific",
        "state_heat_triggers": "reflection_metaprogramming",
        "state_planned_debt": "planned_debt",
        "state_fragile_debt": "fragile_debt",
        "struct_macros": "macros",
        "state_pointers": "pointers",
        "state_memory_alloc": "memory_alloc",
        "state_print_hits": "debug_prints",
        "state_cast_hits": "explicit_casts",
        "state_bailout_hits": "panics_and_aborts",
        "def_sync_locks": "sync_locks",
        "def_freeze_hits": "immutability_locks",
        "def_cleanup": "cleanup",
        "def_encapsulation": "encapsulation",
    },
    "cluster_names": [
        "C Struct Operations",
        "Many-Argument Workhorses",
        "Callbacks & Closures",
        "Type Conversions",
        "Parameter Forwarders",
        "Generic / Templated Code",
        "Annotated / Decorated Methods",
        "Encapsulated Accessors",
        "Compute Cores",
        "Interface Declarations",
        "State Mutators",
        "Defensive Guards",
        "Test Methods",
        "Branch-Dense Kernels",
    ],
    "ARCHETYPES_K14": {
        "0: C Struct Operations": [
            0.492,
            0.525,
            0.321,
            0.297,
            0.584,
            0.644,
            0.207,
            -0.337,
            -0.422,
            2.322,
            0.021,
            0.057,
            0.004,
            0.071,
            0.125,
            0.691,
            0.006,
            0.048,
            0.003,
            0.003,
            0.032,
            0.006,
            0.006,
            0.0,
            0.011,
            0.108,
            0.005,
            0.009,
            0.041,
            1.189,
            0.021,
            0.008,
            0.076,
            0.005,
            0.097,
            0.155,
            0.099,
            1.358,
        ],
        "1: Many-Argument Workhorses": [
            1.333,
            1.175,
            0.4,
            -0.191,
            1.028,
            0.934,
            -0.694,
            -0.758,
            -1.089,
            0.177,
            0.231,
            0.216,
            0.028,
            0.079,
            0.105,
            0.874,
            0.024,
            0.034,
            0.029,
            0.113,
            0.065,
            0.047,
            0.14,
            0.064,
            0.032,
            0.181,
            0.019,
            0.021,
            0.126,
            0.621,
            0.039,
            0.044,
            0.309,
            0.105,
            0.025,
            0.169,
            0.099,
            0.413,
        ],
        "2: Callbacks & Closures": [
            0.182,
            0.362,
            -0.026,
            0.159,
            0.53,
            0.466,
            -0.038,
            0.221,
            -0.158,
            0.013,
            0.362,
            0.202,
            0.023,
            0.071,
            0.087,
            0.368,
            0.085,
            0.22,
            0.264,
            2.703,
            0.067,
            0.118,
            0.594,
            0.774,
            0.026,
            0.122,
            0.011,
            0.004,
            0.012,
            0.096,
            0.012,
            0.033,
            0.097,
            0.099,
            0.01,
            0.058,
            0.066,
            0.215,
        ],
        "3: Type Conversions": [
            0.128,
            0.386,
            0.193,
            0.293,
            0.619,
            0.536,
            -0.049,
            -0.049,
            -0.091,
            0.05,
            0.249,
            0.63,
            0.032,
            0.049,
            0.229,
            0.472,
            0.065,
            0.029,
            0.006,
            0.069,
            0.044,
            0.116,
            0.218,
            0.037,
            0.051,
            0.117,
            0.01,
            0.009,
            0.08,
            0.597,
            0.039,
            0.037,
            2.794,
            0.08,
            0.014,
            0.347,
            0.061,
            0.542,
        ],
        "4: Parameter Forwarders": [
            -0.426,
            0.006,
            -0.029,
            0.157,
            0.022,
            0.001,
            0.258,
            0.467,
            0.464,
            0.021,
            -0.0,
            0.096,
            0.011,
            0.031,
            0.41,
            0.266,
            0.0,
            0.099,
            0.031,
            0.0,
            0.034,
            0.0,
            0.0,
            0.008,
            0.023,
            0.04,
            0.011,
            0.006,
            0.017,
            0.284,
            0.017,
            0.018,
            0.0,
            0.034,
            0.01,
            0.171,
            0.039,
            0.0,
        ],
        "5: Generic / Templated Code": [
            -0.15,
            0.172,
            0.185,
            0.3,
            0.331,
            0.302,
            -0.205,
            0.167,
            0.196,
            0.043,
            0.169,
            0.289,
            0.026,
            0.02,
            0.321,
            0.226,
            0.062,
            0.129,
            0.115,
            0.191,
            0.018,
            0.709,
            3.19,
            0.092,
            0.025,
            0.091,
            0.016,
            0.004,
            0.021,
            0.276,
            0.019,
            0.009,
            0.107,
            0.101,
            0.011,
            0.138,
            0.027,
            0.362,
        ],
        "6: Annotated / Decorated Methods": [
            -0.316,
            0.071,
            -0.025,
            0.193,
            0.176,
            0.147,
            -0.405,
            0.287,
            0.369,
            0.033,
            0.187,
            0.172,
            0.016,
            0.022,
            0.553,
            0.213,
            0.001,
            0.049,
            0.024,
            0.072,
            0.009,
            3.171,
            0.094,
            0.027,
            0.049,
            0.103,
            0.007,
            0.002,
            0.027,
            0.144,
            0.003,
            0.017,
            0.067,
            0.129,
            0.009,
            0.063,
            0.065,
            0.396,
        ],
        "7: Encapsulated Accessors": [
            -0.138,
            0.215,
            0.152,
            0.205,
            0.426,
            0.38,
            -0.006,
            0.178,
            0.166,
            0.001,
            0.021,
            0.115,
            0.014,
            0.076,
            0.063,
            0.434,
            0.024,
            0.025,
            0.003,
            0.026,
            0.028,
            0.018,
            0.017,
            0.016,
            0.02,
            0.037,
            0.005,
            0.017,
            0.035,
            0.602,
            0.021,
            0.015,
            0.004,
            0.059,
            0.02,
            0.15,
            0.057,
            2.738,
        ],
        "8: Compute Cores": [
            0.121,
            0.583,
            0.138,
            0.03,
            1.186,
            1.002,
            0.002,
            -0.028,
            -0.127,
            0.002,
            0.001,
            0.154,
            0.024,
            0.053,
            0.303,
            0.553,
            0.008,
            0.049,
            0.026,
            0.012,
            0.051,
            0.02,
            0.027,
            0.033,
            0.018,
            0.066,
            0.008,
            0.008,
            0.038,
            0.4,
            0.03,
            0.031,
            0.004,
            0.146,
            0.015,
            0.2,
            0.067,
            0.021,
        ],
        "9: Interface Declarations": [
            -0.312,
            0.091,
            -0.417,
            -0.154,
            0.227,
            0.172,
            0.141,
            -1.624,
            0.31,
            0.032,
            0.003,
            0.13,
            0.042,
            0.056,
            0.041,
            0.257,
            0.006,
            0.067,
            0.023,
            0.009,
            0.174,
            0.01,
            0.007,
            0.005,
            0.036,
            0.038,
            0.006,
            0.004,
            0.041,
            0.226,
            0.021,
            0.039,
            0.003,
            0.079,
            0.011,
            0.365,
            0.04,
            0.001,
        ],
        "10: State Mutators": [
            -0.162,
            0.087,
            -0.107,
            -0.252,
            0.198,
            0.165,
            -2.215,
            -0.093,
            0.16,
            0.065,
            0.014,
            0.092,
            0.028,
            0.058,
            0.218,
            0.341,
            0.028,
            0.034,
            0.044,
            0.016,
            0.061,
            0.067,
            0.028,
            0.01,
            0.02,
            0.035,
            0.007,
            0.003,
            0.019,
            0.236,
            0.016,
            0.049,
            0.009,
            0.092,
            0.006,
            0.076,
            0.063,
            0.044,
        ],
        "11: Defensive Guards": [
            0.295,
            0.597,
            0.178,
            0.07,
            1.004,
            0.784,
            -0.283,
            -0.229,
            -0.246,
            0.011,
            2.708,
            0.301,
            0.037,
            0.101,
            0.217,
            0.485,
            0.041,
            0.111,
            0.039,
            0.193,
            0.047,
            0.2,
            0.297,
            0.079,
            0.025,
            0.091,
            0.017,
            0.007,
            0.027,
            0.191,
            0.038,
            0.034,
            0.231,
            0.343,
            0.018,
            0.145,
            0.149,
            0.436,
        ],
        "12: Test Methods": [
            0.336,
            0.09,
            -0.376,
            -0.062,
            0.099,
            0.125,
            -0.812,
            -0.132,
            -0.185,
            0.216,
            0.226,
            0.26,
            0.017,
            0.103,
            0.258,
            0.22,
            2.886,
            0.138,
            0.013,
            0.521,
            0.022,
            1.517,
            0.436,
            0.094,
            0.024,
            0.039,
            0.007,
            0.002,
            0.012,
            0.081,
            0.015,
            0.008,
            0.202,
            0.039,
            0.009,
            0.09,
            0.084,
            0.061,
        ],
        "13: Branch-Dense Kernels": [
            0.182,
            1.138,
            0.081,
            0.462,
            3.878,
            1.217,
            -0.069,
            -0.187,
            -0.144,
            0.014,
            0.27,
            0.195,
            0.013,
            0.029,
            0.124,
            0.433,
            0.018,
            0.027,
            0.02,
            0.151,
            0.052,
            0.106,
            0.125,
            0.107,
            0.016,
            0.131,
            0.005,
            0.007,
            0.019,
            0.197,
            0.006,
            0.024,
            0.118,
            0.156,
            0.002,
            0.151,
            0.03,
            0.448,
        ],
    },
}

# General File Archetypes (K-means Clusters)
GENERAL_FILE_INFERENCE_MODEL = {
    "FEATURE_NAMES": [
        "log_coding_loc",
        "func_z_max",
        "func_z_mean",
        "pct_z_above_5",
        "pct_z_above_15",
        "log_control_flow_ratio",
        "log_avg_func_loc",
        "log_avg_func_complexity",
        "log_max_func_complexity",
        "log_avg_func_args",
        "log_func_complexity_gini",
        "log_func_internal_density",
        "log_dependency_density",
        "log_encapsulation_ratio",
        "log_micro_0_pct",
        "log_micro_1_pct",
        "log_micro_2_pct",
        "log_micro_3_pct",
        "log_micro_4_pct",
        "log_micro_5_pct",
        "log_micro_6_pct",
        "log_micro_7_pct",
        "log_micro_8_pct",
        "log_micro_9_pct",
        "log_micro_10_pct",
        "log_micro_11_pct",
        "log_micro_12_pct",
        "log_micro_13_pct",
        "log_density_struct_branch",
        "log_density_struct_linear",
        "log_density_struct_args",
        "log_density_struct_func_start",
        "log_density_struct_class_start",
        "log_density_def_safety",
        "log_density_state_safety_neg",
        "log_density_state_danger",
        "log_density_arch_io",
        "log_density_arch_api",
        "log_density_state_flux",
        "log_density_state_graveyard",
        "log_density_def_test",
        "log_density_arch_concurrency",
        "log_density_arch_ui_framework",
        "log_density_struct_closures",
        "log_density_arch_globals",
        "log_density_struct_decorators",
        "log_density_struct_generics",
        "log_density_struct_comprehensions",
        "log_density_arch_scientific",
        "log_density_state_heat_triggers",
        "log_density_arch_import",
        "log_density_state_planned_debt",
        "log_density_state_fragile_debt",
        "log_density_def_spec_exposure",
        "log_density_arch_ssr_boundaries",
        "log_density_arch_events",
        "log_density_arch_dependency_injection",
        "log_density_struct_macros",
        "log_density_state_pointers",
        "log_density_state_memory_alloc",
        "log_density_arch_inline_asm",
        "log_density_def_telemetry",
        "log_density_state_print_hits",
        "log_density_state_cast_hits",
        "log_density_state_bailout_hits",
        "log_density_state_halt_hits",
        "log_density_def_sync_locks",
        "log_density_def_freeze_hits",
        "log_density_def_cleanup",
        "log_density_def_encapsulation",
        "log_density_def_listeners",
        "log_density_def_test_skip",
        "log_density_arch_hardware",
        "log_density_arch_crypto",
        "log_density_def_auth",
        "log_density_arch_ipc",
        "log_density_arch_serialization",
        "log_density_arch_regex",
        "log_density_arch_time",
        "log_density_struct_var_decl",
        "log_density_state_slop_duplicates",
        "log_density_state_unreferenced",
    ],
    "FEATURE_WEIGHTS": [
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
    ],
    "CAP_VALUES": {},
    "DNA_SOURCES": {
        "log_density_struct_branch": "branch",
        "log_density_struct_linear": "structural_boundaries",
        "log_density_struct_args": "args",
        "log_density_struct_func_start": "func_start",
        "log_density_struct_class_start": "class_start",
        "log_density_def_safety": "safety",
        "log_density_state_safety_neg": "safety_bypasses",
        "log_density_state_danger": "high_risk_execution",
        "log_density_arch_io": "io",
        "log_density_arch_api": "api",
        "log_density_state_flux": "state_mutation",
        "log_density_state_graveyard": "dead_code",
        "log_density_def_test": "test",
        "log_density_arch_concurrency": "concurrency",
        "log_density_arch_ui_framework": "ui_framework",
        "log_density_struct_closures": "closures",
        "log_density_arch_globals": "globals",
        "log_density_struct_decorators": "decorators",
        "log_density_struct_generics": "generics",
        "log_density_struct_comprehensions": "comprehensions",
        "log_density_arch_scientific": "scientific",
        "log_density_state_heat_triggers": "reflection_metaprogramming",
        "log_density_arch_import": "import",
        "log_density_state_planned_debt": "planned_debt",
        "log_density_state_fragile_debt": "fragile_debt",
        "log_density_def_spec_exposure": "spec_exposure",
        "log_density_arch_ssr_boundaries": "ssr_boundaries",
        "log_density_arch_events": "events",
        "log_density_arch_dependency_injection": "dependency_injection",
        "log_density_struct_macros": "macros",
        "log_density_state_pointers": "pointers",
        "log_density_state_memory_alloc": "memory_alloc",
        "log_density_arch_inline_asm": "inline_asm",
        "log_density_def_telemetry": "telemetry",
        "log_density_state_print_hits": "debug_prints",
        "log_density_state_cast_hits": "explicit_casts",
        "log_density_state_bailout_hits": "panics_and_aborts",
        "log_density_state_halt_hits": "thread_sleeps",
        "log_density_def_sync_locks": "sync_locks",
        "log_density_def_freeze_hits": "immutability_locks",
        "log_density_def_cleanup": "cleanup",
        "log_density_def_encapsulation": "encapsulation",
        "log_density_def_listeners": "listeners",
        "log_density_def_test_skip": "test_skip",
        "log_density_arch_hardware": "hardware_bridge",
        "log_density_arch_crypto": "cryptography",
        "log_density_def_auth": "auth_middleware",
        "log_density_arch_ipc": "ipc_rpc_bridges",
        "log_density_arch_serialization": "serialization_parsing",
        "log_density_arch_regex": "regex_execution",
        "log_density_arch_time": "time_date_logic",
        "log_density_struct_var_decl": "core_var_decl",
        "log_density_state_slop_duplicates": "duplicate_logic",
        "log_density_state_unreferenced": "unreferenced_by_name",
    },
    "SCALER_MEDIANS": [
        4.025,
        0.0,
        0.0,
        0.0,
        0.0,
        0.031,
        2.079,
        0.0,
        0.0,
        0.511,
        0.0,
        0.0,
        0.02,
        0.693,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.283,
        3.167,
        2.088,
        1.726,
        0.408,
        0.0,
        0.0,
        0.0,
        0.0,
        1.227,
        1.441,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.487,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        2.23,
        0.0,
        0.0,
    ],
    "SCALER_IQRS": [
        1.878,
        1.732,
        1.0,
        4.348,
        1.0,
        0.115,
        2.934,
        1.022,
        1.792,
        0.916,
        0.447,
        0.094,
        0.047,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        2.233,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        2.445,
        1.112,
        1.372,
        1.976,
        1.548,
        0.714,
        1.0,
        1.0,
        1.0,
        2.234,
        2.58,
        1.0,
        1.0,
        1.0,
        1.0,
        0.603,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        2.159,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.172,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        0.409,
        1.0,
        0.959,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
        2.882,
        1.0,
        1.372,
    ],
    "cluster_names": [
        "Mixed Snippets",
        "Uniform Guard/Const-Heavy Files",
        "Branchy Pointer/Const-Heavy Files",
        "Unreferenced-Heavy Files",
        "Pointer/Const-Heavy Modules",
        "Guard/Const-Heavy Files",
        "Spiky Guard/Const-Heavy Files",
        "Const/Pointer-Heavy Modules",
        "Guard/Test-Heavy Files",
        "Const/Pointer-Heavy Files",
        "Closure/Test-Heavy Files",
        "Const/Guard-Heavy Files",
        "Generic/Annotation-Heavy Files",
        "State Mutators-Led Files",
        "Annotation/Test-Heavy Files",
        "Closure-Heavy Files",
        "Pointer/Const-Heavy Files",
        "Macro-Heavy Files",
    ],
    "ARCHETYPES_K18": {
        "Mixed Snippets": [
            -0.318,
            0.096,
            0.0,
            0.005,
            0.001,
            0.02,
            -0.277,
            0.12,
            0.098,
            -0.239,
            0.099,
            0.115,
            0.23,
            -0.044,
            0.102,
            0.287,
            0.012,
            0.215,
            0.483,
            0.003,
            0.262,
            0.487,
            0.0,
            0.607,
            0.004,
            0.002,
            0.002,
            0.031,
            -0.26,
            0.276,
            -0.372,
            -0.217,
            0.457,
            0.27,
            0.428,
            0.051,
            0.168,
            0.191,
            -0.101,
            0.017,
            0.362,
            0.13,
            0.229,
            0.091,
            0.209,
            0.55,
            0.197,
            0.031,
            0.072,
            0.402,
            0.099,
            0.037,
            0.025,
            0.001,
            0.037,
            0.016,
            0.063,
            0.397,
            0.392,
            0.095,
            0.011,
            0.008,
            0.168,
            0.177,
            0.12,
            0.014,
            0.023,
            0.083,
            0.091,
            0.436,
            0.013,
            0.015,
            0.0,
            0.001,
            0.001,
            0.021,
            0.019,
            0.061,
            0.032,
            -0.205,
            0.041,
            0.489,
        ],
        "Uniform Guard/Const-Heavy Files": [
            0.434,
            0.057,
            -0.0,
            22.974,
            99.782,
            1.909,
            0.947,
            3.314,
            1.904,
            0.64,
            0.027,
            2.405,
            0.582,
            -0.023,
            0.008,
            3.79,
            0.07,
            0.033,
            0.001,
            0.006,
            0.001,
            0.002,
            0.051,
            0.001,
            0.005,
            0.303,
            0.003,
            0.32,
            0.743,
            -0.522,
            -0.711,
            -0.522,
            -0.128,
            1.127,
            0.299,
            0.076,
            0.253,
            -0.248,
            0.439,
            0.094,
            0.08,
            0.097,
            0.155,
            0.364,
            0.209,
            0.054,
            0.183,
            0.139,
            0.201,
            0.227,
            -0.221,
            0.04,
            0.046,
            0.001,
            0.004,
            0.023,
            0.011,
            0.332,
            0.807,
            0.227,
            0.002,
            0.029,
            0.313,
            0.407,
            0.224,
            0.018,
            0.017,
            0.799,
            0.169,
            0.139,
            0.018,
            0.007,
            -0.0,
            0.0,
            0.001,
            0.04,
            0.034,
            0.091,
            0.037,
            0.127,
            0.0,
            0.329,
        ],
        "Branchy Pointer/Const-Heavy Files": [
            0.712,
            0.734,
            -0.0,
            15.707,
            52.223,
            1.719,
            0.761,
            2.802,
            1.963,
            0.656,
            0.757,
            2.331,
            0.512,
            -0.039,
            0.198,
            3.496,
            0.296,
            0.363,
            0.184,
            0.142,
            0.019,
            0.423,
            0.691,
            0.14,
            0.245,
            0.592,
            0.014,
            0.506,
            0.72,
            -0.506,
            -0.463,
            -0.395,
            -0.052,
            0.964,
            0.297,
            0.101,
            0.156,
            -0.23,
            0.405,
            0.063,
            0.074,
            0.115,
            0.176,
            0.502,
            0.333,
            0.075,
            0.28,
            0.157,
            0.104,
            0.327,
            -0.129,
            0.057,
            0.066,
            0.0,
            0.003,
            0.023,
            0.021,
            0.425,
            1.351,
            0.14,
            0.003,
            0.049,
            0.281,
            0.559,
            0.218,
            0.021,
            0.018,
            1.219,
            0.174,
            0.406,
            0.035,
            0.003,
            -0.0,
            0.001,
            0.004,
            0.045,
            0.024,
            0.101,
            0.032,
            0.079,
            0.0,
            0.262,
        ],
        "Unreferenced-Heavy Files": [
            0.832,
            1.59,
            0.0,
            3.817,
            0.705,
            0.702,
            0.305,
            1.124,
            1.294,
            0.533,
            1.046,
            1.166,
            0.834,
            -0.071,
            2.172,
            2.28,
            0.026,
            0.796,
            0.534,
            0.043,
            0.022,
            2.287,
            1.185,
            0.411,
            0.39,
            0.125,
            0.026,
            0.189,
            0.437,
            -0.156,
            0.032,
            0.046,
            0.492,
            0.161,
            0.232,
            0.027,
            0.165,
            -0.134,
            0.402,
            0.032,
            0.039,
            0.027,
            0.001,
            0.044,
            0.607,
            0.023,
            0.04,
            0.004,
            0.033,
            0.458,
            -0.04,
            0.056,
            0.071,
            0.001,
            0.001,
            0.017,
            0.081,
            0.886,
            2.776,
            0.163,
            0.02,
            0.008,
            0.09,
            0.459,
            0.042,
            0.008,
            0.221,
            2.569,
            0.189,
            1.457,
            0.014,
            0.001,
            0.0,
            0.0,
            0.0,
            0.043,
            0.002,
            0.004,
            0.013,
            -0.025,
            0.004,
            0.513,
        ],
        "Pointer/Const-Heavy Modules": [
            1.019,
            1.476,
            0.0,
            9.841,
            19.589,
            1.491,
            0.556,
            2.133,
            1.967,
            0.59,
            1.062,
            2.005,
            0.388,
            -0.038,
            0.69,
            3.222,
            0.562,
            0.789,
            0.474,
            0.32,
            0.088,
            1.154,
            1.372,
            0.341,
            0.626,
            0.976,
            0.04,
            0.579,
            0.677,
            -0.368,
            -0.217,
            -0.191,
            0.068,
            0.952,
            0.355,
            0.081,
            0.15,
            -0.191,
            0.416,
            0.057,
            0.075,
            0.138,
            0.13,
            0.615,
            0.368,
            0.113,
            0.33,
            0.19,
            0.072,
            0.338,
            -0.156,
            0.079,
            0.082,
            0.001,
            0.005,
            0.03,
            0.031,
            0.435,
            1.587,
            0.14,
            0.003,
            0.047,
            0.205,
            0.601,
            0.217,
            0.015,
            0.057,
            1.474,
            0.193,
            0.746,
            0.038,
            0.003,
            0.0,
            0.001,
            0.002,
            0.04,
            0.023,
            0.096,
            0.045,
            0.076,
            0.006,
            0.316,
        ],
        "Guard/Const-Heavy Files": [
            -0.004,
            0.115,
            -0.0,
            22.69,
            0.044,
            1.377,
            0.563,
            2.1,
            1.223,
            0.453,
            0.053,
            2.045,
            0.738,
            -0.033,
            0.116,
            2.412,
            0.336,
            0.198,
            0.01,
            0.107,
            0.004,
            0.041,
            0.486,
            0.007,
            0.021,
            0.802,
            0.03,
            0.338,
            0.614,
            -0.254,
            -0.366,
            -0.244,
            -0.011,
            1.039,
            0.296,
            0.085,
            0.198,
            -0.06,
            0.234,
            0.041,
            0.158,
            0.156,
            0.215,
            0.672,
            0.265,
            0.122,
            0.34,
            0.178,
            0.112,
            0.203,
            0.024,
            0.046,
            0.033,
            0.0,
            0.006,
            0.013,
            0.033,
            0.296,
            0.769,
            0.131,
            0.003,
            0.031,
            0.226,
            0.376,
            0.25,
            0.02,
            0.017,
            0.958,
            0.153,
            0.265,
            0.03,
            0.009,
            0.0,
            0.001,
            0.001,
            0.037,
            0.032,
            0.097,
            0.036,
            0.043,
            0.001,
            0.497,
        ],
        "Spiky Guard/Const-Heavy Files": [
            0.711,
            1.678,
            0.0,
            4.161,
            0.652,
            0.946,
            0.241,
            1.119,
            1.347,
            0.397,
            1.104,
            1.353,
            0.326,
            -0.028,
            0.021,
            1.722,
            1.261,
            0.663,
            0.774,
            0.964,
            0.579,
            1.184,
            1.528,
            0.452,
            1.158,
            2.095,
            0.13,
            0.496,
            0.51,
            -0.04,
            0.06,
            0.157,
            0.129,
            1.716,
            0.567,
            0.065,
            0.188,
            0.112,
            0.257,
            0.035,
            0.226,
            0.416,
            0.153,
            1.288,
            0.275,
            0.512,
            0.814,
            0.388,
            0.078,
            0.217,
            -0.032,
            0.101,
            0.037,
            0.001,
            0.018,
            0.066,
            0.071,
            0.085,
            0.314,
            0.108,
            0.002,
            0.086,
            0.12,
            0.487,
            0.428,
            0.031,
            0.064,
            0.935,
            0.227,
            0.992,
            0.056,
            0.014,
            0.0,
            0.005,
            0.001,
            0.033,
            0.055,
            0.123,
            0.09,
            0.066,
            0.043,
            0.375,
        ],
        "Const/Pointer-Heavy Modules": [
            1.179,
            2.03,
            0.0,
            6.767,
            9.418,
            1.294,
            0.432,
            1.717,
            1.918,
            0.545,
            1.141,
            1.773,
            0.275,
            -0.035,
            0.86,
            2.929,
            0.615,
            0.927,
            0.681,
            0.421,
            0.187,
            1.454,
            1.677,
            0.521,
            0.887,
            1.113,
            0.073,
            0.603,
            0.632,
            -0.294,
            -0.09,
            -0.05,
            0.139,
            0.952,
            0.384,
            0.055,
            0.146,
            -0.151,
            0.413,
            0.055,
            0.093,
            0.167,
            0.082,
            0.617,
            0.373,
            0.174,
            0.343,
            0.192,
            0.062,
            0.356,
            -0.196,
            0.091,
            0.076,
            0.001,
            0.005,
            0.039,
            0.042,
            0.423,
            1.654,
            0.144,
            0.003,
            0.046,
            0.138,
            0.596,
            0.216,
            0.016,
            0.111,
            1.673,
            0.207,
            0.9,
            0.039,
            0.004,
            0.0,
            0.002,
            0.001,
            0.037,
            0.025,
            0.083,
            0.049,
            0.077,
            0.016,
            0.386,
        ],
        "Guard/Test-Heavy Files": [
            0.308,
            0.792,
            0.0,
            0.182,
            0.038,
            -0.079,
            0.194,
            0.22,
            0.354,
            -0.142,
            0.578,
            0.192,
            0.434,
            -0.016,
            0.04,
            0.209,
            0.386,
            0.283,
            0.276,
            0.398,
            0.379,
            0.46,
            0.158,
            0.398,
            0.647,
            0.215,
            4.063,
            0.035,
            -0.235,
            -0.138,
            0.1,
            0.192,
            0.253,
            0.519,
            0.437,
            0.036,
            0.237,
            -0.079,
            -0.143,
            0.023,
            2.777,
            0.391,
            0.032,
            1.368,
            0.153,
            1.352,
            0.64,
            0.179,
            0.062,
            0.157,
            0.103,
            0.047,
            0.013,
            0.001,
            0.009,
            0.032,
            0.082,
            0.067,
            0.273,
            0.069,
            0.001,
            0.009,
            0.044,
            0.387,
            0.105,
            0.02,
            0.036,
            0.845,
            0.161,
            0.514,
            0.035,
            0.073,
            0.0,
            0.001,
            0.001,
            0.016,
            0.027,
            0.04,
            0.081,
            0.015,
            0.072,
            1.094,
        ],
        "Const/Pointer-Heavy Files": [
            -0.063,
            0.443,
            0.0,
            0.116,
            0.016,
            -0.007,
            -0.251,
            0.202,
            0.255,
            -0.047,
            0.361,
            0.231,
            0.437,
            -0.112,
            0.101,
            0.199,
            0.152,
            0.449,
            0.516,
            0.354,
            0.367,
            0.468,
            0.426,
            0.793,
            0.873,
            0.434,
            0.077,
            0.061,
            -0.231,
            0.033,
            0.241,
            -0.054,
            0.569,
            0.686,
            0.262,
            0.012,
            0.028,
            0.31,
            -0.208,
            0.02,
            0.109,
            0.072,
            0.048,
            0.205,
            0.624,
            0.502,
            0.45,
            0.032,
            0.04,
            0.472,
            0.166,
            0.122,
            0.035,
            0.0,
            0.003,
            0.02,
            0.104,
            1.078,
            1.297,
            0.058,
            0.007,
            0.062,
            0.041,
            0.306,
            0.066,
            0.004,
            0.034,
            6.304,
            0.052,
            0.954,
            0.012,
            0.003,
            -0.0,
            0.0,
            0.001,
            0.01,
            0.008,
            0.008,
            0.025,
            -0.252,
            0.046,
            0.455,
        ],
        "Closure/Test-Heavy Files": [
            -0.049,
            0.236,
            0.0,
            0.046,
            0.004,
            0.095,
            -0.228,
            0.199,
            0.189,
            -0.22,
            0.227,
            0.212,
            0.182,
            -0.022,
            0.025,
            0.083,
            2.145,
            0.072,
            0.348,
            0.124,
            0.075,
            0.105,
            0.152,
            0.377,
            0.301,
            0.096,
            0.056,
            0.037,
            -0.168,
            -0.086,
            0.171,
            -0.161,
            0.036,
            0.369,
            0.242,
            0.046,
            0.153,
            -0.238,
            -0.141,
            0.012,
            1.384,
            0.791,
            0.376,
            4.014,
            0.181,
            0.233,
            0.41,
            0.288,
            0.023,
            0.238,
            0.001,
            0.047,
            0.012,
            0.0,
            0.023,
            0.046,
            0.134,
            0.029,
            0.053,
            0.04,
            0.0,
            0.007,
            0.117,
            0.125,
            0.097,
            0.05,
            0.014,
            0.117,
            0.109,
            0.146,
            0.127,
            0.076,
            0.0,
            0.007,
            0.001,
            0.024,
            0.045,
            0.138,
            0.052,
            -0.013,
            0.069,
            0.345,
        ],
        "Const/Guard-Heavy Files": [
            0.355,
            0.796,
            0.0,
            10.663,
            0.114,
            1.119,
            0.403,
            1.59,
            1.258,
            0.463,
            0.789,
            1.704,
            0.711,
            -0.039,
            0.329,
            2.367,
            0.631,
            0.507,
            0.38,
            0.333,
            0.118,
            0.65,
            1.187,
            0.24,
            0.483,
            0.961,
            0.073,
            0.422,
            0.561,
            -0.19,
            -0.16,
            -0.067,
            0.104,
            0.962,
            0.357,
            0.078,
            0.169,
            -0.044,
            0.26,
            0.035,
            0.191,
            0.203,
            0.158,
            0.768,
            0.327,
            0.197,
            0.427,
            0.212,
            0.074,
            0.238,
            0.033,
            0.065,
            0.039,
            0.001,
            0.009,
            0.027,
            0.046,
            0.3,
            0.986,
            0.13,
            0.004,
            0.048,
            0.186,
            0.454,
            0.263,
            0.021,
            0.044,
            1.154,
            0.169,
            0.672,
            0.036,
            0.009,
            0.0,
            0.003,
            0.001,
            0.043,
            0.033,
            0.1,
            0.051,
            0.018,
            0.004,
            0.442,
        ],
        "Generic/Annotation-Heavy Files": [
            -0.066,
            0.647,
            0.0,
            0.145,
            0.011,
            0.152,
            -0.024,
            0.275,
            0.364,
            0.196,
            0.546,
            0.305,
            0.427,
            -0.021,
            0.037,
            0.178,
            0.58,
            0.248,
            0.475,
            3.888,
            0.668,
            0.366,
            0.255,
            0.306,
            0.985,
            0.318,
            0.104,
            0.054,
            -0.029,
            0.37,
            0.366,
            0.388,
            0.593,
            0.51,
            0.528,
            0.056,
            0.042,
            0.257,
            -0.224,
            0.015,
            0.263,
            0.419,
            0.316,
            0.952,
            0.171,
            1.025,
            2.695,
            0.185,
            0.06,
            0.214,
            0.143,
            0.105,
            0.026,
            0.001,
            0.012,
            0.03,
            0.107,
            0.087,
            0.389,
            0.053,
            0.001,
            0.029,
            0.079,
            0.271,
            0.208,
            0.014,
            0.044,
            0.783,
            0.068,
            0.663,
            0.015,
            0.01,
            0.0,
            0.002,
            0.001,
            0.006,
            0.018,
            0.015,
            0.031,
            -0.105,
            0.1,
            0.729,
        ],
        "State Mutators-Led Files": [
            -0.117,
            0.344,
            0.0,
            0.059,
            0.006,
            0.012,
            -0.038,
            0.166,
            0.199,
            -0.113,
            0.302,
            0.18,
            0.041,
            -0.041,
            0.043,
            0.262,
            0.142,
            0.134,
            0.371,
            0.057,
            0.237,
            0.212,
            0.132,
            0.47,
            4.206,
            0.064,
            0.037,
            0.046,
            -0.224,
            -0.395,
            -0.01,
            0.31,
            0.38,
            0.301,
            0.322,
            0.048,
            0.201,
            0.134,
            -0.159,
            0.033,
            0.219,
            0.147,
            0.135,
            0.487,
            0.258,
            0.572,
            0.271,
            0.041,
            0.085,
            0.231,
            -0.124,
            0.041,
            0.03,
            0.001,
            0.009,
            0.027,
            0.053,
            0.14,
            0.299,
            0.04,
            0.007,
            0.019,
            0.196,
            0.111,
            0.13,
            0.016,
            0.02,
            0.217,
            0.085,
            0.287,
            0.037,
            0.008,
            -0.0,
            0.001,
            0.001,
            0.023,
            0.016,
            0.037,
            0.022,
            -0.176,
            0.16,
            0.631,
        ],
        "Annotation/Test-Heavy Files": [
            0.127,
            0.829,
            0.0,
            0.139,
            0.016,
            0.288,
            0.134,
            0.49,
            0.542,
            0.272,
            0.688,
            0.556,
            0.47,
            -0.025,
            0.028,
            0.343,
            0.292,
            0.398,
            0.598,
            0.288,
            0.372,
            0.565,
            0.473,
            0.414,
            0.478,
            3.823,
            0.1,
            0.059,
            0.089,
            0.233,
            0.074,
            0.229,
            0.288,
            3.165,
            0.44,
            0.061,
            0.167,
            0.273,
            0.186,
            0.014,
            0.866,
            0.522,
            0.074,
            0.509,
            0.214,
            0.603,
            0.403,
            0.133,
            0.063,
            0.18,
            0.126,
            0.062,
            0.019,
            0.002,
            0.019,
            0.041,
            0.05,
            0.076,
            0.178,
            0.104,
            0.002,
            0.039,
            0.135,
            0.363,
            0.354,
            0.025,
            0.039,
            0.47,
            0.37,
            0.664,
            0.021,
            0.094,
            0.001,
            0.005,
            0.002,
            0.034,
            0.051,
            0.04,
            0.094,
            -0.003,
            0.052,
            0.818,
        ],
        "Closure-Heavy Files": [
            0.035,
            0.871,
            0.0,
            0.242,
            0.022,
            0.604,
            0.098,
            0.719,
            0.697,
            0.256,
            0.753,
            0.89,
            0.369,
            -0.041,
            0.073,
            0.467,
            0.194,
            0.405,
            0.853,
            0.087,
            0.195,
            0.461,
            3.706,
            0.535,
            0.584,
            0.22,
            0.033,
            0.128,
            0.353,
            0.097,
            0.162,
            0.241,
            0.222,
            0.277,
            0.356,
            0.075,
            0.15,
            0.168,
            0.191,
            0.032,
            0.257,
            0.213,
            0.074,
            0.333,
            0.237,
            0.272,
            0.143,
            0.098,
            0.069,
            0.217,
            -0.021,
            0.057,
            0.034,
            0.001,
            0.015,
            0.029,
            0.038,
            0.2,
            0.558,
            0.132,
            0.006,
            0.019,
            0.194,
            0.24,
            0.241,
            0.019,
            0.043,
            0.427,
            0.157,
            0.469,
            0.024,
            0.012,
            0.0,
            0.004,
            0.001,
            0.03,
            0.031,
            0.087,
            0.047,
            -0.111,
            0.042,
            0.749,
        ],
        "Pointer/Const-Heavy Files": [
            0.916,
            1.118,
            0.0,
            13.066,
            32.655,
            1.648,
            0.666,
            2.495,
            2.003,
            0.638,
            0.949,
            2.175,
            0.438,
            -0.034,
            0.44,
            3.479,
            0.396,
            0.674,
            0.332,
            0.207,
            0.047,
            0.829,
            1.088,
            0.219,
            0.416,
            0.801,
            0.026,
            0.548,
            0.711,
            -0.443,
            -0.337,
            -0.3,
            0.001,
            0.918,
            0.353,
            0.091,
            0.152,
            -0.218,
            0.434,
            0.056,
            0.069,
            0.11,
            0.135,
            0.515,
            0.346,
            0.086,
            0.277,
            0.173,
            0.085,
            0.346,
            -0.151,
            0.059,
            0.078,
            0.001,
            0.003,
            0.022,
            0.02,
            0.457,
            1.565,
            0.151,
            0.003,
            0.051,
            0.253,
            0.647,
            0.218,
            0.016,
            0.032,
            1.299,
            0.196,
            0.595,
            0.033,
            0.004,
            -0.0,
            0.001,
            0.002,
            0.041,
            0.024,
            0.089,
            0.041,
            0.078,
            0.002,
            0.281,
        ],
        "Macro-Heavy Files": [
            0.014,
            0.002,
            0.0,
            0.001,
            0.0,
            -0.144,
            -0.668,
            0.012,
            0.008,
            -0.542,
            0.002,
            0.007,
            -0.268,
            -0.034,
            0.012,
            0.047,
            0.003,
            0.006,
            0.01,
            0.001,
            0.003,
            0.009,
            0.0,
            0.011,
            0.0,
            0.002,
            0.0,
            0.002,
            -0.385,
            -2.299,
            -1.248,
            -0.842,
            -0.035,
            0.095,
            0.05,
            0.013,
            0.043,
            -0.422,
            -0.312,
            0.009,
            0.058,
            0.009,
            0.086,
            0.105,
            0.096,
            0.039,
            0.014,
            0.011,
            0.018,
            0.326,
            -0.475,
            0.022,
            0.023,
            0.0,
            0.016,
            0.008,
            0.036,
            0.89,
            0.316,
            0.008,
            0.008,
            0.002,
            0.06,
            0.049,
            0.024,
            0.004,
            0.003,
            0.11,
            0.014,
            0.024,
            0.003,
            0.002,
            0.0,
            0.001,
            0.0,
            0.008,
            0.006,
            0.019,
            0.006,
            -0.42,
            0.0,
            0.011,
        ],
    },
}

# #4106: SPECIFIC_FILE_INFERENCE_MODEL (per-language "local micro-species" k-means
# models for python/javascript/typescript/c/cpp, 74-dim) was removed: nothing had
# applied it since #3061, and its feature order was never recorded, so it could not
# be applied. Retrain it as a self-describing brain (with FEATURE_NAMES) to revive it.
