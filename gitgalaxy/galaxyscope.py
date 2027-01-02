# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, sec_hardcoded_secrets, sec_io, safety_bypasses

import bisect
import builtins
import concurrent.futures
import functools
import importlib.util
import json
import logging
import multiprocessing
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from gitgalaxy.core.aperture import DENIED_EXTENSION, ApertureFilter, InaccessibleArtifactError
from gitgalaxy.core.call_resolver import class_alias_tables_full, confident_file_pairs, resolve_calls
from gitgalaxy.core.clock_card import compute_clock_card
from gitgalaxy.core.copy_libraries import load_copy_libraries
from gitgalaxy.core.csharp_namespaces import blank_csharp_for_imports
from gitgalaxy.core.dead_code import attach_dead_code_metrics
from gitgalaxy.core.deadline_propagation import annotate_function_deadlines, attach_deadline_propagation
from gitgalaxy.core.dense_source import is_dense_source
from gitgalaxy.core.detector import HAS_TIKTOKEN, _compiled_rules
from gitgalaxy.core.dispatch_role import classify_repo_dispatch_role, extract_dispatch_role_sites
from gitgalaxy.core.function_graph import attach_function_metrics, function_metrics
from gitgalaxy.core.generated_fastlane import clean_directive_table_scan
from gitgalaxy.core.git_limits import GIT_CALL_TIMEOUT_S
from gitgalaxy.core.guidestar_lens import GuideStarLens
from gitgalaxy.core.invocation_resolver import (
    program_index,
    resolve_invocations,
    resolve_transactions,
    unit_call_sites,
)
from gitgalaxy.core.mainframe_boundary import extract_boundary
from gitgalaxy.core.matlab_packages import blank_matlab_for_imports
from gitgalaxy.core.network_risk_sensor import (
    CASE_INSENSITIVE_IMPORT_LANGS,
    GO_DOT_IMPORT_PREFIX,
    INTRINSIC_PREFIX,
    JS_EXPORT_FROM_PREFIX,
    JS_EXPORT_LOCAL_PREFIX,
    JS_IMPORT_NAME_PREFIX,
    JS_IMPORT_OBJECT_PREFIX,
    MACRO_DEFINE_PREFIX,
    MACRO_INCLUDE_PREFIX,
    PACKAGE_HEADER_PREFIX,
    PERL_DEFAULT_IMPORT_PREFIX,
    PERL_EXPORT_PREFIX,
    PERL_IMPORT_PREFIX,
    PY_FROM_PREFIX,
    PY_IMPORT_LANGS,
    RUST_IMPL_PREFIX,
    STAR_EXPORT_PREFIX,
    SWIFT_CONFORMANCE_PREFIX,
    SWIFT_TYPE_PREFIX,
    NetworkRiskSensor,
)
from gitgalaxy.core.perl_calls import import_bindings as perl_import_bindings
from gitgalaxy.core.possible_links import possible_links
from gitgalaxy.core.prefetch import start_prefetch
from gitgalaxy.core.prism import Prism, extract_mitigations
from gitgalaxy.core.reachability_facts import ENTRY_UNIT
from gitgalaxy.core.ruby_autoload import ruby_autoload_tokens
from gitgalaxy.core.rust_modules import enclosing_modules, inline_module_spans, rescope_to_file
from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.core.scheme_imports import scheme_declared_libraries, scheme_import_tokens
from gitgalaxy.core.source_text import parse_source_encoding, read_source, resolve_declared_encoding
from gitgalaxy.core.spatial_correlation import correlate_against_ledger
from gitgalaxy.core.spatial_mapper import SpatialMapper
from gitgalaxy.core.template_holes import blank_import_text, import_view
from gitgalaxy.core.temporal_verbs import (
    extract_temporal_verbs,
    map_cics_tasks_to_temporal_verbs,
    map_job_flow_to_temporal_verbs,
)
from gitgalaxy.core.time_blindness import attach_time_blindness
from gitgalaxy.core.unicode_paths import nfc, on_disk
from gitgalaxy.core.wait_sites import extract_wait_sites
from gitgalaxy.core.wrapper_extractor import extract_wrapper_facts
from gitgalaxy.core.wrapper_resolver import attach_wrappers, resolve_wrappers
from gitgalaxy.core.yield_topology import annotate_function_lock_scopes, attach_yield_topology
from gitgalaxy.metrics.chronometer import Chronometer
from gitgalaxy.metrics.signal_processor import SignalProcessor
from gitgalaxy.metrics.statistical_auditor import StatisticalAuditor
from gitgalaxy.recorders.audit_recorder import AuditRecorder
from gitgalaxy.recorders.gpu_recorder import GPURecorder
from gitgalaxy.recorders.llm_recorder import LLMRecorder
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.recorders.sarif_recorder import SarifRecorder
from gitgalaxy.recorders.sbom_recorder import SbomRecorder
from gitgalaxy.security.ai_appsec_sensor import AIAppSecSensor
from gitgalaxy.security.dev_agent_firewall import DevAgentFirewall
from gitgalaxy.security.password_files import READ_ENV_FILES, is_password_file
from gitgalaxy.security.pipeline_pins import KEY as UNPINNED_INSTALL
from gitgalaxy.security.pipeline_pins import scan_pipeline
from gitgalaxy.security.redaction import (
    KEEP_SOURCE_LITERALS,
    Found,
    Redactor,
    find_secrets,
    guard_logs,
    quoted_passwords,
    redact_loose,
    values_regex,
)
from gitgalaxy.security.secret_text import has_url_password
from gitgalaxy.security.security_auditor import SecurityAuditor
from gitgalaxy.security.security_lens import SecurityLens, detect_disguised_executable
from gitgalaxy.security.written_secrets import in_secret_file
from gitgalaxy.standards.analysis_lens import (
    ASSET_MASKS,
    PATH_MODIFIERS,
)
from gitgalaxy.standards.config_resolver import path_allowlisted, resolve_config, vendor_included
from gitgalaxy.standards.gitgalaxy_config import (
    LEXICAL_FAMILY_HEURISTICS,
)
from gitgalaxy.standards.language_lens import LanguageDetector
from gitgalaxy.standards.language_standards import (
    LANGUAGE_DEFINITIONS,
    PROJECT_OVERRIDES,
)
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START, NATIONAL
from gitgalaxy.standards.stdlib_modules import is_no_registry_language, is_stdlib_module, same_jvm_package
from gitgalaxy.standards.system_headers import HEADER_EXTENSIONS, is_system_header
from gitgalaxy.tools.network_auditing.full_api_network_map import run_api_audit
from gitgalaxy.tools.supply_chain_security.binary_anomaly_detector import run_xray_audit
from gitgalaxy.tools.supply_chain_security.import_policy_gate import (
    GATE_MANIFEST_NAMES,
    build_scan_alias_map,
    run_import_gate_audit,
)

HAS_PYYAML = importlib.util.find_spec("yaml") is not None


def missing_dependencies() -> dict[str, bool]:
    """#3028: each optional engine and whether this scan lacked it (pip names).

    The single source for the banner, `session_meta["missing_dependencies"]`
    and zero-dependency mode, which is simply "any of these is missing".
    """
    return {
        "tiktoken": not HAS_TIKTOKEN,
        "pyyaml": not HAS_PYYAML,
    }


# S607 hardening: resolve once to an absolute path rather than relying on
# PATH lookup at every subprocess.check_output(["git", ...]) call below.
# Falls back to the bare name if git genuinely isn't installed -- the
# existing FileNotFoundError/CalledProcessError handling at each call site
# already covers that case unchanged.
_GIT_BIN = shutil.which("git") or "git"
# #3506: a scan holding any of these gets the mainframe skeleton-completeness report.
_COMPLETENESS_LANGUAGES = frozenset({"cobol", "jcl", "bms", "csd"})

logger = logging.getLogger("GalaxyScope")


def _untracked_files(root: "Path | str") -> list[str]:
    """Untracked, non-ignored files under `root` (empty when not a git repo or git is missing).

    A git census (`git ls-files`) never lists these, so a scan silently skips them (#138).
    Modified-but-unstaged tracked files are listed by ls-files and read from disk, so they are scanned.
    """
    try:
        out = subprocess.check_output(  # noqa: S603 -- _GIT_BIN absolute, fixed args
            [_GIT_BIN, "ls-files", "-z", "--others", "--exclude-standard"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=GIT_CALL_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as e:
        logger.warning(f"GIT_TIMEOUT: git did not answer within {e.timeout:.0f}s; untracked files are not reported.")
        return []
    except (subprocess.CalledProcessError, OSError):
        return []
    # .gitgalaxy/ is the engine's own cache dir, created by every run: never the user's uncommitted work.
    return [u for u in out.split("\0") if u and not u.startswith(".gitgalaxy/")]


# Files that often hold a password and that a scan leaves out: by extension, or because git ignores them.
_HOLDS_SETTINGS = re.compile(
    r"(?:\A|/)(?:\.env[\w.-]*|\.netrc|_netrc|\.pgpass|\.npmrc|\.pypirc|\.my\.cnf|\.htpasswd|credentials|inventory|hosts|secrets?[\w.-]*)\Z"
    r"|(?:\A|/)\.?secrets?/[^/]+\Z|(?:password|passwd|token|secret|api_?key)\Z"
    r"|\.(?:env|ini|toml|conf|cfg|cnf|config|properties|ya?ml|json|xml|plist|tfstate|tfvars|ipynb|txt|md|csv|sql|sh|ps1|bat|cmd|service)\Z",
    re.I,
)
_UNSCANNED_FILE_BYTES = 256 * 1024
_UNSCANNED_TOTAL_BYTES = 16 * 1024 * 1024


def _ignored_files(root: "Path | str") -> list[str]:
    """Files git ignores, such as `.env`, without the contents of ignored folders (empty when not a git repo)."""
    try:
        out = subprocess.check_output(  # noqa: S603 -- _GIT_BIN absolute, fixed args
            [_GIT_BIN, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=GIT_CALL_TIMEOUT_S,
        )
    except (subprocess.SubprocessError, OSError, UnicodeDecodeError):
        return []
    return [name for name in out.split("\0") if name and not name.endswith("/")]


def _untracked_warning(untracked: list[str]) -> str:
    shown = ", ".join(untracked[:5]) + (" ..." if len(untracked) > 5 else "")
    return (
        f"{len(untracked)} untracked file(s) are NOT scanned (the census is `git ls-files`); "
        f"`git add` them to include: {shown}"
    )


# ==============================================================================
# WORKER PROCESS: ISOLATED MEMORY SPACE FOR PASS 1 (CPU BOUND)
# ==============================================================================
# Top-level functions to bypass Python's Multi-Processing pickling limitations

_worker_state: dict[str, Any] = {}


# ==============================================================================
# #2684: EXTENSION AGREEMENT FOR THE POPULARITY TALLY'S STEM FALLBACK
# ==============================================================================
# The stem fallback below credits a bare filename token to every file sharing
# its stem, which let a C `#include <assert.h>` credit livecode's assert.lcb
# and a doom `tables.h` credit a Postgres tables.sql. If the token names an
# extension, that extension says which languages the target can possibly be
# written in -- so a candidate whose own extension shares no language with it
# is not the file being imported, whatever its stem says.
#
# Deliberately permissive at both edges: a token with no extension is left
# alone (COBOL's `COPY SQLCA` names no file type), and so is any extension the
# registry does not know, so the guard only ever fires on a positive
# contradiction. `.h` maps to c/cpp/objective-c and `.y` to c/yacc, so a
# header still credits its own language's sources -- including the real
# generated-parser case (`#include "parser.h"` -> that repo's parser.y).
def _build_extension_languages() -> dict[str, frozenset[str]]:
    """Inverts the registry: file extension -> every language claiming it."""
    table: dict[str, set[str]] = {}
    for lang_id, lang_cfg in LANGUAGE_DEFINITIONS.items():
        for ext in lang_cfg.get("extensions", []) or []:
            table.setdefault(ext.lower(), set()).add(lang_id)
    return {ext: frozenset(langs) for ext, langs in table.items()}


_EXTENSION_LANGUAGES: dict[str, frozenset[str]] = _build_extension_languages()

# TypeScript's ESM imports name the *emitted* file, so `import "./x.js"` is how
# a .ts file is imported -- the one ecosystem where a cross-language extension
# pair is the documented norm rather than a stem collision.
_INTERCHANGEABLE_LANGUAGES: frozenset[frozenset[str]] = frozenset({frozenset({"javascript", "typescript"})})


# #4982: Ada source extensions, the roots the language itself supplies, and the stage declaration shape
# the radar falls back on when a config carries no dockerfile `class_start`.
ADA_EXTENSIONS = (".ads", ".adb", ".ada")
ADA_STANDARD_ROOTS = frozenset({"ada", "system", "interfaces", "gnat"})
_DOCKERFILE_STAGE_RE = re.compile(r"^[ \t]*FROM\b[^\n]*?\bAS[ \t]+([\w.-]+)", re.I | re.M)


def _extensions_can_name_the_same_file(token_ext: str, candidate_ext: str) -> bool:
    """
    #2684: may an import token ending in `token_ext` refer to a file whose own
    extension is `candidate_ext`? True unless the two name provably different
    languages.
    """
    token_langs = _EXTENSION_LANGUAGES.get(token_ext.lower())
    candidate_langs = _EXTENSION_LANGUAGES.get(candidate_ext.lower())
    if not token_langs or not candidate_langs:
        return True  # unknown to the registry -- no contradiction to act on
    if token_langs & candidate_langs:
        return True
    return any(token_langs & pair and candidate_langs & pair for pair in _INTERCHANGEABLE_LANGUAGES)


def resolve_max_workers(environ: "os._Environ[str] | dict[str, str] | None" = None) -> int:
    """Extraction pool size: GALAXYSCOPE_MAX_WORKERS, else GG_JOB_CORES, else cpu_count - 1 (min 1).

    #2988: GALAXYSCOPE_MAX_WORKERS=1 forces a single-worker, fully serial extraction (reproduces the
    whole-repo symbol-resolution non-determinism; deterministic when sharing the box). #4902: when it
    is unset, size from GG_JOB_CORES (exported by tests/tools/box/heavy-run.sh: this job's share of the
    box), so a scan inside a heavy slot does not take every core. An explicit value always wins.
    """
    env = os.environ if environ is None else environ
    for key in ("GALAXYSCOPE_MAX_WORKERS", "GG_JOB_CORES"):
        val = env.get(key)
        if val and val.isdigit() and int(val) > 0:
            return int(val)
    cpu_count = os.cpu_count()
    if cpu_count is None:
        cpu_count = 4
    return max(1, cpu_count - 1)


class RegexFuseTimeout(BaseException):
    """Raised by the ReDoS fuse's SIGALRM handler (#4555).

    Deliberately a BaseException, not a TimeoutError: the detector and lenses isolate a failing
    rule with `except Exception`, which swallowed the fuse's TimeoutError, dropped that one rule's
    count and let the file finish as a normal, parsed, quietly wrong record. Under load that was
    `css::safety` on bootstrap.rtl.css (176 -> 0), a false golden drift with no excluded-queue
    entry for the #4247 guard to see. As a BaseException the fuse can only be caught by the
    worker's own handler, which relegates the file to the excluded queue (which that guard refuses).
    """


# #12020: the per-file limit stops a runaway regex, whose time has no bound; honest work grows with the file. Measured on
# the language-crucible (4,257 files): large files cost 5-15 s per MB on a fast core, about 2.5x that on a slow CI runner,
# so a flat 60 s dropped TypeScript's 3.15 MB checker.ts at random. A file up to 1 MB keeps the 60 s.
FILE_FUSE_S = 60
FILE_FUSE_S_PER_MB = 60
FILE_FUSE_MAX_S = 300  # what one runaway file can cost, however large it is


def file_fuse_seconds(size_bytes: int = 0) -> int:
    """Seconds one file of `size_bytes` may take before the failsafe drops it. A positive whole GITGALAXY_FILE_FUSE_S
    replaces the size-based limit (#12359)."""
    raw = os.environ.get("GITGALAXY_FILE_FUSE_S", "")
    if raw.isascii() and raw.isdigit() and int(raw) > 0:
        return int(raw)
    return min(FILE_FUSE_MAX_S, max(FILE_FUSE_S, round(size_bytes / 1_000_000 * FILE_FUSE_S_PER_MB)))


def execution_timeout_failsafe(_signum, _frame):
    """
    Hardware-level OS interrupt for Catastrophic Backtracking (ReDoS) protection.

    Registered via the Unix 'signal' library, this failsafe forcibly halts the worker
    process if a malformed file traps the regex engine in an exponential evaluation loop
    for more than file_fuse_seconds(), preventing pipeline starvation.
    """
    raise RegexFuseTimeout("Structural Saturation (ReDoS Timeout)")


def _init_worker(
    root_str: str,
    config: dict[str, Any],
    ext_tally: dict[str, int],
    log_level: int,
    git_tracked: set[str],
    census: set[str],
    offline: bool = False,
    c_macro_args: dict[str, Any] | None = None,
    c_unset_toggles: frozenset[str] | None = None,
    c_macro_calls: dict[str, frozenset[str]] | None = None,
    c_macro_body_funcs: tuple[dict[str, Any], dict[str, Any]] | None = None,
    c_defines: tuple[frozenset[str], frozenset[str], dict[str, tuple[frozenset[str], frozenset[str]]]] | None = None,
    agc_entries: dict[str, frozenset[str]] | None = None,
    agc_constants: dict[str, dict[str, str]] | None = None,
):
    """
    Initializes the CPU-bound optical modules within the worker process's isolated memory.

    ARCHITECTURAL DECISION (ISOLATED WORKER MEMORY):
    Python's Global Interpreter Lock (GIL) prevents true multi-threading for CPU-bound tasks.
    To map a massive repository at extreme velocity, GitGalaxy spawns entirely separate OS
    processes. This boot-loader instantiates the heavy regex matrices entirely within the
    child's isolated RAM. This prevents the OS from attempting to pickle/serialize massive
    compiled regex objects across the IPC (Inter-Process Communication) boundary.
    """
    from gitgalaxy.core.detector import StructuralExtractor as OpticalDetector
    from gitgalaxy.core.detector import (
        set_agc_program_entries,
        set_c_repo_defines,
        set_c_repo_macro_args,
        set_c_repo_macro_body_funcs,
        set_c_repo_macro_calls,
        set_c_repo_unset_toggles,
    )

    set_agc_program_entries(agc_entries or {})  # #9971: reset like the C tables, so no scan inherits the last one
    from gitgalaxy.standards.language_standards.agc_syntax import set_program_constants

    set_program_constants(agc_constants or {})  # `DCA X` / `DXCH Z` calls resolve through the program's constants

    set_c_repo_unset_toggles(c_unset_toggles or frozenset())  # #6770: reset like the macro table below
    set_c_repo_macro_calls(c_macro_calls or {})  # #6770: the macro-body call table, reset the same way
    set_c_repo_macro_args(c_macro_args or {})  # #5563: always reset, so an in-process scan never inherits the last one
    set_c_repo_macro_body_funcs(*(c_macro_body_funcs or ({}, {})))
    set_c_repo_defines(*(c_defines or (frozenset(), frozenset(), {})))  # #11876: include-scoped `#define` tables

    if offline:  # #5235: a spawn-start worker is a fresh interpreter; the assess guard does not reach it by inheritance
        from gitgalaxy.tools.readiness.offline import install as install_offline_guard

        install_offline_guard()
    logging.getLogger().setLevel(log_level)
    guard_logs()
    worker_logger = logging.getLogger("GalaxyScope.Worker")

    root = Path(root_str)
    lang_defs = config.get("LANGUAGE_DEFINITIONS", {})
    lexical_heuristics = config.get("LEXICAL_FAMILY_HEURISTICS", {})
    aperture_cfg = config.get("APERTURE_CONFIG", {})
    priority_whitelist = config.get("PRIORITY_WHITELIST", [])

    # --- PERFORMANCE ANCHOR: DETECTOR CACHE WARM-UP ---
    detector_cache = {}

    # 1. Force-warm the fallbacks immediately.
    # This silences the [AUTO-HEAL] warnings and compiles the regex engine for these IDs.
    for fallback_id in ["plaintext", "markdown"]:
        detector_cache[fallback_id] = OpticalDetector(fallback_id, lang_defs, parent_logger=worker_logger)

    # 2. Warm up active project languages based on extensions found in Pass 0.
    active_langs = _active_languages(lang_defs, ext_tally)

    for lang_id in active_langs:
        if lang_id not in detector_cache:
            detector_cache[lang_id] = OpticalDetector(lang_id, lang_defs, parent_logger=worker_logger)

    _worker_state.update(
        {
            "root": root,
            "config": config,
            "ext_tally": ext_tally,
            "lang_defs": lang_defs,
            "worker_logger": worker_logger,
            "git_tracked": git_tracked,
            "census": census,
            "filter": ApertureFilter(root, lang_defs, aperture_cfg, parent_logger=worker_logger),
            "guidestar": GuideStarLens(
                root, priority_whitelist, parent_logger=worker_logger, guidestar_config=config.get("GUIDESTAR_CONFIG")
            ),
            "detector": LanguageDetector(
                lang_defs, lexical_heuristics, exact_file_match=config.get("EXACT_FILE_MATCH")
            ),
            "prism": Prism(lexical_heuristics, lang_defs, parent_logger=worker_logger),
            "detector_cache": detector_cache,
            "word_tokenizer": re.compile(r"\b\w+\b"),
            # --- NEW: Boot the Analysis Engines into worker memory ---
            # No Chronometer here: history metrics come from the parent's one (GalaxyScope.chronometer). A worker copy
            # was never read, yet its constructor walks the git history -- once per worker, so since the activity pass
            # (#8585) every scan repeated a full-history walk ~12 times and ran ~2.5x slower.
            "signal": SignalProcessor(aperture_config=config, parent_logger=worker_logger),
            "security": SecurityLens(),
            # --------------------------------------------------------
        }
    )

    _worker_state["guidestar"].scan_project_config()


# A scan this small is extracted in-process: starting a worker costs more than its files do. Under
# the `spawn` start method (Windows, macOS) every worker re-imports GitGalaxy and re-compiles the
# language registry -- seconds each -- to extract files that take milliseconds (#3913).
_INLINE_MAX_FILES = 16


class _InlineExecutor:
    """The worker pool's interface, run in this process: `_init_worker` once, then each
    `_process_file_worker` call at `submit`, its result or exception held in a done Future -- the
    same code on the same inputs, without a process boundary.

    What the boundary gave the pool, kept here: the worker's arguments are copies (the pool pickled
    them), and the root log level and SIGALRM handler `_init_worker` / the ReDoS fuse set are put
    back when the pass ends. The fuse needs the main thread (`signal.signal`); from any other thread
    the pool is used instead (see `_can_run_inline`)."""

    def __init__(self, initializer, initargs):
        import copy

        self._initializer = initializer
        self._initargs = copy.deepcopy(initargs)

    def __enter__(self):
        import signal

        self._log_level = logging.getLogger().level
        self._alarm = signal.getsignal(signal.SIGALRM) if hasattr(signal, "SIGALRM") else None
        self._initializer(*self._initargs)
        return self

    def submit(self, fn, *args):
        future: concurrent.futures.Future = concurrent.futures.Future()
        try:
            future.set_result(fn(*args))
        except Exception as e:  # delivered through the Future, as the pool does
            future.set_exception(e)
        return future

    def shutdown(self, wait=True, cancel_futures=False):  # noqa: ARG002 -- the executor interface
        return None

    def __exit__(self, *exc):
        import signal

        logging.getLogger().setLevel(self._log_level)
        if self._alarm is not None:
            signal.signal(signal.SIGALRM, self._alarm)
        return False


def _can_run_inline() -> bool:
    import threading

    return threading.current_thread() is threading.main_thread()


def _active_languages(lang_defs: dict[str, Any], ext_tally: dict[str, int], every_claimant: bool = False) -> set[str]:
    """The languages a scan's extensions name, the fallbacks included: the first to claim each
    extension (what `_init_worker` warms an extractor for), or with `every_claimant` all of them --
    the language lens's lexical scan runs every claimant's rules on an ambiguous file (`.h`: c and
    objective-c)."""
    active = {"plaintext", "markdown"}
    for ext in ext_tally:
        for l_id, l_cfg in lang_defs.items():
            if ext in l_cfg.get("extensions", []):
                active.add(l_id)
                if not every_claimant:
                    break
    return active


# #3929: a scan this large pre-compiles its languages' rules before a forked pool starts. Every
# worker of a large scan keeps its core busy to the end, so a rule set each compiles for itself is
# wall time (curl, 4,250 files on 12 workers: -0.47 s; the 3,280-file crucible corpus: back to
# pre-#3914). A small scan's workers start on idle cores, where compiling lazily, in parallel and
# only what each meets, beats one serial compile of every claimant (40 C files: -0.35 s).
_PRECOMPILE_MIN_FILES = 500


def _precompile_for_fork(lang_defs: dict[str, Any], ext_tally: dict[str, int]) -> None:
    """#3914: rules compile on first use. A forked pool's workers inherit this process's memory, so
    compiling the scan's languages here once, before the fork, spares every worker compiling them
    again -- as the eager registry did. A spawned pool re-creates its workers' state from pickles
    (a pattern travels as its source), so there it would only cost this process time.

    Every claimant of each extension, not the first: the lens scores an ambiguous file with all of
    theirs (#3929: every worker on curl compiled objective-c's rules for its `.h` files)."""
    if multiprocessing.get_start_method(allow_none=False) != "fork":
        return
    for lang_id in _active_languages(lang_defs, ext_tally, every_claimant=True):
        _compiled_rules(lang_defs.get(lang_id, {}))


def _blank_with_heredocs(blank: str, heredoc_opener: str, content: str, heredoc_tag_group: str = "tag") -> str:
    """Blank `blank`'s spans plus each heredoc (opener line to terminator line), newlines kept (#6572).

    The opener pattern has a `tag` group; the terminator is the first later line holding only the tag. An
    opener with no terminator blanks nothing. One scan, and a tag found to have no terminator after a position
    is not searched again from any later position, so unterminated openers are not quadratic (#7792)."""
    rx = re.compile(blank + "|" + heredoc_opener if blank else heredoc_opener)
    terminators: dict[str, re.Pattern[str]] = {}
    missing_from: dict[str, int] = {}
    out: list[str] = []
    copied = pos = 0
    while (m := rx.search(content, pos)) is not None:
        tag = m.groupdict().get(heredoc_tag_group)
        end = m.end()
        if tag is not None:
            if end >= missing_from.get(tag, len(content) + 1):
                pos = m.start() + 1
                continue
            term = terminators.get(tag)
            if term is None:
                term = terminators[tag] = re.compile(r"(?m)^[ \t]*" + tag + r"[ \t]*\r?$")
            t = term.search(content, end)
            if t is None:
                missing_from[tag] = min(end, missing_from.get(tag, end))
                pos = m.start() + 1
                continue
            end = t.end()
        out.append(content[copied : m.start()])
        out.append(re.sub(r"[^\n]", " ", content[m.start() : end]))
        copied = pos = end
    out.append(content[copied:])
    return "".join(out)


def _literal_text_test(literals: "re.Pattern[str] | str", content: str) -> "Callable[[re.Match[str]], bool]":
    """A test for an import match: True when it starts inside a literal span `literals` finds in `content` (#10717).
    A match of its `open` group (an unclosed quote, consumed to stay linear, #10715) is no literal."""
    spans = [m.span() for m in re.finditer(literals, content) if m.lastgroup != "open"]
    starts = [start for start, _ in spans]

    def is_text(match: "re.Match[str]") -> bool:
        i = bisect.bisect_right(starts, match.start()) - 1
        return i >= 0 and starts[i] < match.start() < spans[i][1]

    return is_text


def _preceded_text_test(preceding: str, content: str) -> "Callable[[re.Match[str]], bool]":
    """A test for an import match: True when the line text before it ends as `preceding` says (#10717)."""
    rx = re.compile(preceding)

    def is_text(match: "re.Match[str]") -> bool:
        start = match.start()
        return rx.search(content, max(content.rfind("\n", 0, start) + 1, start - 300), start) is not None

    return is_text


def _code_matches(rx: "re.Pattern[str]", content: str, is_literal: Callable[[int], bool]) -> Iterator[re.Match[str]]:
    """The matches of `rx` whose keyword is code. The search restarts just past a rejected keyword, not at the match's
    end: `"require "` must not consume the `require "a"` on the next line."""
    pos = 0
    while match := rx.search(content, pos):
        keyword = match.start()
        while keyword < len(content) and content[keyword] in " \t;\n":
            keyword += 1
        if is_literal(keyword):
            pos = keyword + 1
            continue
        yield match
        pos = match.end() if match.end() > match.start() else match.end() + 1


# #10126: CSS / Less / SCSS load rules. Comments, strings and `url(...)` are consumed whole, so an
# `@import` inside one is text. Every alternative may run unterminated to its line's end: linear.
_CSS_SCAN = re.compile(
    r"/\*[\s\S]*?(?:\*/|\Z)|(?<![^\s;{}])//[^\n]*"
    r"|\"(?:[^\"\\\n]|\\[\s\S])*\"?|'(?:[^'\\\n]|\\[\s\S])*'?"
    r"|url\([^)'\"\n]*\)?|@(import|use|forward)(?![\w-])",
    re.I,
)
_CSS_GAP = re.compile(r"(?:\s|/\*[\s\S]*?\*/|//[^\n]*)*")
_CSS_LESS_OPTIONS = re.compile(r"\([^()\n]{0,200}\)")
_CSS_STRING_TARGET = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'")
_CSS_URL_TARGET = re.compile(r"url\((?:[ \t]*(?:\"([^\"\n]*)\"|'([^'\n]*)')[ \t]*\)|([^)'\"\n]*)\))", re.I)


def css_import_tokens(code: str) -> set[str]:
    """The targets of a stylesheet's `@import` / `@use` / `@forward` rules (#10126).

    `@import` takes a string or `url()`, after optional Less `(options)`, and further targets only while a
    comma directly follows (what follows a target otherwise is a media query). `@use` / `@forward` take
    one string. A target is never split: a web-font URL holds commas.
    """

    def skip(at: int) -> int:
        gap = _CSS_GAP.match(code, at)
        return gap.end() if gap else at

    tokens: set[str] = set()
    pos = 0
    while found := _CSS_SCAN.search(code, pos):
        pos = found.end()
        rule = (found.group(1) or "").lower()
        if not rule:
            continue
        at = skip(pos)
        if rule == "import" and (options := _CSS_LESS_OPTIONS.match(code, at)):
            at = skip(options.end())
        forms = (_CSS_STRING_TARGET, _CSS_URL_TARGET) if rule == "import" else (_CSS_STRING_TARGET,)
        while target := next((m for form in forms if (m := form.match(code, at))), None):
            spec = next((g for g in target.groups() if g is not None), "").strip()
            if spec:
                tokens.add(spec)
            pos = target.end()
            at = skip(pos)
            if rule != "import" or not code.startswith(",", at):
                break
            at = skip(at + 1)
    return tokens


# #10124: TypeScript `/// <reference path="x.d.ts" />` names a file. The compiler reads it only in the file's leading
# comment block (before any code), so the scan walks that block of the RAW source and stops at the first code line.
_REFERENCE_PATH = re.compile(r"""///[ \t]*<reference[ \t]+path[ \t]*=[ \t]*(?:"([^"\n]{1,500})"|'([^'\n]{1,500})')""")


def reference_directive_tokens(content: str) -> set[str]:
    """Relative import tokens of the leading `/// <reference path="...">` directives of `content`."""
    tokens: set[str] = set()
    in_block = False
    for line in content.lstrip("\ufeff").splitlines():
        text = line.strip()
        if in_block:
            in_block = "*/" not in text
            continue
        if not text:
            continue
        if text.startswith("///"):
            found = _REFERENCE_PATH.match(text)
            if found:
                path = (found.group(1) or found.group(2)).strip().replace("\\", "/")
                if path and not path.startswith("/") and "://" not in path:
                    tokens.add(path if path.startswith(("./", "../")) else "./" + path)
        elif text.startswith("/*"):
            in_block = "*/" not in text
        elif not text.startswith("//"):
            break
    return tokens


_LEADING_BLANK = re.compile(r"\s*")
_ELIXIR_DEFMODULE = re.compile(r"^([ \t]*)defmodule[ \t]+([A-Z][\w.]*)[ \t]+do\b", re.M)


def _enclosing_elixir_module(content: str, pos: int) -> str:
    """#10700: the module a `__MODULE__` at `pos` names: the `defmodule`s above it that are indented less than its
    line, joined (a nested `defmodule Inner` inside `Outer` is `Outer.Inner`). "" when none opens above it."""
    blank = _LEADING_BLANK.match(content, pos)
    pos = blank.end() if blank else pos  # a match may open on the blank before its keyword
    line = content.rfind("\n", 0, pos) + 1
    here = len(content[line:pos].expandtabs())
    stack: list[tuple[int, str]] = []
    for m in _ELIXIR_DEFMODULE.finditer(content, 0, line):
        indent = len(m.group(1).expandtabs())
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, m.group(2)))
    return ".".join(name for indent, name in stack if indent < here)


_SCRIPT_DIR_PIECE = re.compile(r"""'([^'\n]*)'|"([^"\n]*)"|(DIRECTORY_SEPARATOR)""", re.I)


def _script_dir_token(expression: "re.Pattern[str]", captured: str) -> str | None:
    """#10716: `__DIR__/<path>` for a captured path expression built on the script's own directory, else None.

    `expression` is the language's `import_script_dir_expression`. Each `dirname(` climbs one level (or its
    `levels` argument); `__FILE__` needs one to reach the directory. The text after the constant must start
    with a separator: `__DIR__ . 'x'` names a sibling of the directory, not a file in it.
    """
    match = expression.fullmatch(captured.strip())
    if not match:
        return None
    openers, constant, closers, pieces = match.groups()
    closed = closers.split(")")[:-1]
    if len(closed) != openers.count("("):
        return None
    up = sum(int(level.strip(" \t,") or 1) for level in closed)
    if constant.upper() == "__FILE__":
        up -= 1
    path = "".join("/" if sep else single or double for single, double, sep in _SCRIPT_DIR_PIECE.findall(pieces))
    if up < 0 or not path.startswith("/") or not path.strip("/"):
        return None
    return "__DIR__" + "/.." * up + path


# #10716: `#include HDR` / `#import HDR`, and the `#define HDR "x.h"` (or `<x.h>`) naming its file.
_MACRO_INCLUDE = re.compile(r"^[ \t]*#[ \t]*(?:include_next|include|import|embed)[ \t]+([A-Za-z_]\w*)[ \t\r]*$", re.M)
_HEADER_DEFINE = re.compile(
    r"""^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+(?:"([^"\n]+)"|<([^<>\n]+)>)[ \t\r]*$""", re.M
)


def _macro_include_tokens(content: str) -> set[str]:
    """#10716: the files a macro-named include names, through the `#define`s of the same file.

    Every definition counts, as every `#if` branch's literal include does. A macro this file does not define
    as a literal (a build flag, a header's macro, another macro, a function-like one) names nothing.
    """
    used = {match.group(1) for match in _MACRO_INCLUDE.finditer(content)}
    if not used:
        return set()
    return {m.group(2) or m.group(3) for m in _HEADER_DEFINE.finditer(content) if m.group(1) in used}


def _is_header_path(value: str) -> bool:
    """A quoted `#define` value that reads as a file: one word ending in a short extension (not "1.2")."""
    _, dot, ext = value.rpartition(".")
    return bool(dot) and not set(value) & set(" \t%") and 0 < len(ext) <= 5 and ext[0].isalpha() and ext.isalnum()


def macro_include_facts(content: str) -> set[str]:
    """#10716: what the graph needs to read `#include HDR` through another file's `#define`.

    A `declared_names` entry per macro-named include of this file, and one per `#define` whose value looks like
    a header: `<...>`, or a quoted path (not every quoted constant, such as a version string).
    """
    facts = {MACRO_INCLUDE_PREFIX + match.group(1) for match in _MACRO_INCLUDE.finditer(content)}
    for match in _HEADER_DEFINE.finditer(content):
        quoted = match.group(2)
        if quoted is None or _is_header_path(quoted):
            facts.add(f"{MACRO_DEFINE_PREFIX}{match.group(1)}:{quoted or match.group(3)}")
    return facts


def _listed_module_names(listed: str) -> list[str]:
    """#10715: the module names of a Perl `qw(A B)` or `'A', 'B'` argument list; none under `-norequire`."""
    if listed.startswith("qw"):
        names = listed[2:].strip()[1:-1].split()
    else:
        names = [a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", listed)]
    if "-norequire" in names:
        return []
    return [name for name in names if re.fullmatch(r"[^\W\d]\w*(?:::\w+)*", name)]


# #10715: Fortran `submodule (ancestor[:parent]) name`. A submodule's name is unique only under its ancestor
# module (Fortran 2008), so it is declared and imported as `ancestor:name`.
_SUBMODULE_STATEMENT = re.compile(
    r"^[ \t]*SUBMODULE[ \t]*\([ \t]*(\w+)[ \t]*(?::[ \t]*(\w+)[ \t]*)?\)[ \t]*(\w+)", re.I | re.M
)


def _submodule_parent_tokens(content: str) -> set[str]:
    """#10715: the parent submodules the file's `submodule (ancestor:parent)` statements name."""
    return {f"{m.group(1)}:{m.group(2)}" for m in _SUBMODULE_STATEMENT.finditer(content) if m.group(2)}


def submodule_declarations(content: str) -> set[str]:
    """#10715: the `ancestor:name` of every submodule the file declares."""
    return {f"{m.group(1)}:{m.group(3)}" for m in _SUBMODULE_STATEMENT.finditer(content)}


def unlit_haskell(content: str) -> str:
    """#10715: a literate Haskell file's code -- `>` bird-track lines and `\\begin{code}` blocks -- with the
    prose blanked and every line kept. A file with neither is returned as it is."""
    lines: list[str] = []
    in_block = marked = False
    for line in content.split("\n"):
        if line.startswith(("\\begin{code}", "\\end{code}")):
            in_block, marked = line.startswith("\\begin"), True
            lines.append("")
        elif in_block:
            lines.append(line)
        elif line.startswith(">"):
            marked = True
            lines.append(" " + line[1:])
        else:
            lines.append("")
    return "\n".join(lines) if marked else content


# #10715: PowerShell `#Requires -Modules`. The other alternatives consume the text a `#requires` may sit in
# without being a directive: a block comment, a here-string, a string, a trailing comment, an escaped character.
_PS_REQUIRES_SCAN = re.compile(
    r"<#(?s:.*?)(?:#>|\Z)"
    r"""|@(?P<here>["'])[ \t\r]*\n(?s:.*?)(?:^(?P=here)@|\Z)"""
    r"""|"(?:[^"`]|`(?s:.))*+"?|'[^']*+'?|`(?s:.)"""
    r"|^[ \t]*#requires[ \t]+(?P<directive>[^\n]*)"
    r"|#[^\n]*",
    re.I | re.M,
)
_PS_REQUIRED_LIST = re.compile(r"(?:^|[ \t])-modules?[ \t]+", re.I)
# one list entry (a `@{...}` specification, a quoted name or a bare one) and the comma before the next one
_PS_REQUIRED_MODULE = re.compile(
    r"""(?:@\{([^{}]*)\}|'([^'\n]+)'|"([^"\n]+)"|([^\s,'"@{}-][^\s,'"{}]*))(?:[ \t]*(,)[ \t]*)?"""
)
_PS_SPECIFICATION_NAME = re.compile(r"""\bModuleName[ \t]*=[ \t]*(?:'([^'\n]+)'|"([^"\n]+)")""", re.I)


def requires_directive_tokens(content: str) -> set[str]:
    """#10715: the modules the `#Requires -Modules` directives of a PowerShell file name."""
    tokens: set[str] = set()
    for found in _PS_REQUIRES_SCAN.finditer(content):
        directive = found.group("directive")
        listed = _PS_REQUIRED_LIST.search(directive) if directive else None
        if not directive or not listed:
            continue
        position = listed.end()
        while entry := _PS_REQUIRED_MODULE.match(directive, position):
            table, single, double, bare, comma = entry.groups()
            if table is not None:
                named = _PS_SPECIFICATION_NAME.search(table)
                name = (named.group(1) or named.group(2)) if named else None
            else:
                name = single or double or bare
            if name and "$" not in name:
                tokens.add(name.replace("\\", "/"))
            if not comma:
                break
            position = entry.end()
    return tokens


def extract_raw_imports(import_regex: "re.Pattern[str]", content: str, lang_def: dict[str, Any]) -> set[str]:
    """The import tokens a language's `_dependency_capture` finds in `content`.

    Each match contributes its first non-empty group, comma-split (Rust/Scala
    `{A, B}` blocks, Python `import a, b as c`) with `as` aliases dropped. A
    language may declare `relative_import_groups` = (dots group, names groups...)
    for Python's `from . import a, b`: each imported name is then recorded as
    `.a` -- the submodule it names when one exists (network_risk_sensor.py falls
    back to the package when it does not). A language's
    `local_module_capture_group` (1-based; Rust `mod name;`, #3554) declares a
    LOCAL module, recorded as `./name`: never an external package. With
    `imports_skip_string_literals` (Python) a match that starts inside a string
    literal is text, not an import (IMP-PY-025). `imports_skip_literal_text` (Ruby, Crystal; the value is the
    language) does the same for a keyword in a string, heredoc, `%` literal or regex, on the RAW source (#10123).
    `module_path_segments_group` (Ruby `File.join`) holds a list of quoted segments of one local path.
    `import_script_dir_expression` (PHP `__DIR__ . '/x.php'`, #10716) reads a concatenation as one token.
    `import_script_dir_groups` (PowerShell `Join-Path $PSScriptRoot 'x.ps1'`, #10716) names the groups holding a
    literal path under the script's own directory; with `import_script_dir_words` (Tcl `file join`) the group
    holds space-separated path parts.
    `imports_follow_macro_includes` (C family) reads `#include HDR` through this file's `#define HDR "x.h"`.
    """
    # #3641: a Scheme load form holds several targets, wrapped and spelled as lists,
    # so its forms are read whole instead of one capture per form.
    if lang_def.get("imports_follow_scheme_forms"):
        return scheme_import_tokens(content)
    # #10126: a stylesheet's load rule holds a list of targets and may sit anywhere on a line.
    if lang_def.get("imports_follow_css_rules"):
        return css_import_tokens(content)
    tokens: set[str] = set()
    if lang_def.get("imports_follow_matlab_packages"):
        content = blank_matlab_for_imports(content)
    if lang_def.get("imports_follow_csharp_namespaces"):
        content = blank_csharp_for_imports(content)
    # #3600: a language whose import path is never a string literal blanks the
    # literals it names here (Kotlin/Scala/Java `"""` blocks: test fixtures full
    # of example source), newlines kept.
    blank = lang_def.get("import_capture_blank")
    heredoc = lang_def.get("import_capture_heredoc")
    if blank or heredoc:
        # #6572: `import_capture_multiline_only` -- the pattern also walks the single-line literals
        # (to keep quote parity) and only a literal spanning lines is blanked.
        only_multiline = lang_def.get("import_capture_multiline_only")
        # #10703: with `import_capture_multiline_only`, a match starting with this prefix (Julia `#` comment) is still blanked.
        comment_prefix = lang_def.get("import_capture_blank_comment_prefix") or "\0"
        if heredoc:
            content = _blank_with_heredocs(blank or "", heredoc, content)
        elif blank:
            content = re.sub(
                blank,
                lambda m: (
                    m.group()
                    # #10715: the `open` group is an escaped quote outside a literal, kept as written.
                    if m.lastgroup == "open"
                    or (only_multiline and "\n" not in m.group() and not m.group().startswith(comment_prefix))
                    else re.sub(r"[^\n]", " ", m.group())
                ),
                content,
            )
    relative_groups = lang_def.get("relative_import_groups")
    local_group = lang_def.get("local_module_capture_group")
    path_group = lang_def.get("module_path_capture_group")  # one group, or a tuple of them (#10126)
    path_groups = path_group if isinstance(path_group, tuple) else (path_group,) if path_group else ()
    script_dir = lang_def.get("import_script_dir_expression")
    script_dir_groups = lang_def.get("import_script_dir_groups", ())
    list_group = lang_def.get("import_list_group")
    segments_group = lang_def.get("module_path_segments_group")
    # #4544: Rust `mod tests { use super::*; }` -- a `self::`/`super::` path inside an
    # inline module is rewritten relative to the file (core/rust_modules.py).
    inline_spans = inline_module_spans(content) if lang_def.get("inline_module_scopes") else []
    # IMP-PY-025: single-quoted literals stay in the code stream (a loader call's argument is one), so the
    # match's position is tested instead of blanking them.
    is_text = _python_text_test(content) if lang_def.get("imports_skip_string_literals") else None
    # #10717: a keyword inside a literal span the language declares is text (Lua `"require('x')"`, Rust `"use a::b;"`).
    if lang_def.get("import_skip_literal_spans"):
        is_text = _literal_text_test(lang_def["import_skip_literal_spans"], content)
    if lang_def.get("import_skip_after"):
        is_text = _preceded_text_test(lang_def["import_skip_after"], content)
    literal_lang = lang_def.get("imports_skip_literal_text")
    matches: Iterable[re.Match[str]]
    if literal_lang:
        content, in_literal = import_view(content, literal_lang)
        matches = _code_matches(import_regex, content, in_literal)
        if literal_lang == "ruby":  # #10123: `autoload :C` names no path; ActiveSupport derives it
            tokens.update(ruby_autoload_tokens(content, in_literal))
    else:
        matches = import_regex.finditer(content)
    for match in matches:
        if is_text and is_text(match):
            continue
        # #4544: a module whose FILE the source names (Rust `#[path = "x.rs"] mod m;`),
        # relative to the declaring file's directory: `./x.rs`, or `../x.rs` as written.
        named = next((match.group(g) for g in path_groups if match.group(g)), None)
        if named:
            module_path = named.strip().replace("\\", "/")
            if module_path and not module_path.startswith("/"):
                tokens.add(module_path if module_path.startswith(("./", "../")) else "./" + module_path)
            continue
        if segments_group and match.group(segments_group):
            # Not `posixpath.join` on the raw parts: Ruby's `File.join` does not restart at a leading `/`.
            parts = (p.strip("/") for p in re.findall(r"""['"]([^'"]*)['"]""", match.group(segments_group)))
            joined = posixpath.normpath("/".join(p for p in parts if p) or ".")
            if joined not in (".", "..") and not joined.endswith("/.."):  # a directory, not a file
                tokens.add(joined if joined.startswith("../") else "./" + joined)
            continue
        under = next((match.group(g) for g in script_dir_groups if match.group(g)), None)
        if under:
            if lang_def.get("import_script_dir_words"):  # Tcl `file join`: each word is one path part
                under = "/".join(w.strip('"') for w in under.split())
            tokens.add("__DIR__/" + under.replace("\\", "/").lstrip("/"))
            continue
        if local_group and match.group(local_group):
            tokens.add("./" + match.group(local_group).strip())
            continue
        if relative_groups and match.group(relative_groups[0]):
            dots = match.group(relative_groups[0])
            names = next((match.group(i) for i in relative_groups[1:] if match.group(i)), "")
            for item in names.split(","):
                name = re.split(r"(?<!\s)\s+as\s+", item.strip())[0].strip()
                if name.isidentifier():
                    tokens.add(dots + name)
            continue
        # #10715: `use parent qw(A B)` loads each listed module, beside the pragma itself.
        if list_group and match.group(list_group) and match.group(1) in ("parent", "base"):
            tokens.update(_listed_module_names(match.group(list_group)))
        extracted_path = next((g for g in match.groups() if g), None)
        if extracted_path:
            # #10716: read before the comma split, which would cut `dirname(__DIR__, 2)` in two.
            built = _script_dir_token(script_dir, extracted_path) if script_dir else None
            if built:
                tokens.add(built)
                continue
            # Comma-separated lists (Python `a, b as c`) and brace selectors (Scala
            # `a.b.{C, D => E}`, Rust `a::{b, c::{d}}`, PHP `A\\{B, C}`), each
            # item with its `as` / `=>` alias dropped.
            if lang_def.get("import_whitespace_separated"):
                cleaned = re.sub(r"\.\.\.[^\n]*\r?\n", " ", extracted_path)
                items = [tok for tok in cleaned.split() if tok != "..."]
            elif _SELECTOR_GROUP.search(extracted_path):
                items = _expand_import_selectors(extracted_path)
            else:
                items = [
                    re.split(r"(?<!\s)\s+as\s+", item)[0].strip()
                    for item in extracted_path.replace("{", "").replace("}", "").split(",")
                ]
            if lang_def.get("import_strip_quotes"):
                # #10124: a captured quoted argument list (`importScripts('a', "b")`) reads as its bare paths
                items = [item.strip().strip("'\"") for item in items]
            quote = lang_def.get("import_name_quote")
            inline_path = enclosing_modules(inline_spans, match.start()) if inline_spans else []
            for item in items:
                if quote:
                    item = item.replace(quote, "")
                if item.startswith("__MODULE__") and lang_def.get("import_module_names_snake_path"):
                    item = _enclosing_elixir_module(content, match.start()) + item[len("__MODULE__") :]
                if inline_path:
                    item = rescope_to_file(item, inline_path)
                if item:
                    tokens.add(item)
    if lang_def.get("imports_follow_macro_includes"):
        tokens.update(_macro_include_tokens(content))
    if lang_def.get("imports_follow_submodules"):
        tokens.update(_submodule_parent_tokens(content))
    return tokens


# #4265: `COPY member IN|OF library` -- the library-name after a COPY's text-name (Enterprise COBOL
# Language Reference, COPY statement). A language opts in with `import_library_qualifier`.
_IMPORT_LIBRARY = re.compile(
    r"['\"]?[ \t\n]+(?:IN|OF)[ \t\n]+['\"]?([A-Z"
    + NATIONAL
    + r"0-9@#$-]{1,30})['\"]?(?![A-Z"
    + NATIONAL
    + r"0-9@#$-])",
    re.I,
)


def extract_import_libraries(import_regex: "re.Pattern[str]", content: str) -> dict[str, list[str]]:
    """#4265: `{MEMBER: sorted library-names}` for the COPY statements of `content` -- "" stands for a
    COPY with no library-name -- or {} when no COPY names a library (the common case)."""
    found: dict[str, set[str]] = {}
    for match in import_regex.finditer(content):
        member = next((g for g in match.groups() if g), None)
        if not member:
            continue
        lib = _IMPORT_LIBRARY.match(content, match.end())
        found.setdefault(member.upper(), set()).add(lib.group(1).upper() if lib else "")
    if not any(lib for libs in found.values() for lib in libs):
        return {}
    return {m: sorted(libs) for m, libs in sorted(found.items())}


# #3788: a JS/TS namespace import binds an ALIAS to a whole module -- `import * as ns from "x"`,
# `import ns = require("x")`, `const ns = require("x")` -- and `ns.f()` then calls that module's
# `f`. The alias is rarely the file's name, so the call resolver needs alias -> specifier.
# #11127: so does a dynamic `const ns = await import("x")`, when nothing is read off the awaited module.
_NAMESPACE_IMPORT_LANGS = frozenset({"javascript", "typescript"})
_NAMESPACE_IMPORT = re.compile(
    r"""(?:\bimport\s+(?:type\s+)?\*\s*as\s+([A-Za-z_$][\w$]*)\s+from"""
    r"""|\bimport\s+(?:type\s+)?([A-Za-z_$][\w$]*)\s*=\s*require\s*\("""
    r"""|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:require|(await[ \t\n]{1,40}import))\s*\()"""
    r"""\s*(['"])([^'"\n]{1,300})\5"""
)
_AWAIT_IMPORT_READ_ON = re.compile(r"\s{0,40},?\s{0,40}\)\s{0,40}[.\[(?]")


# #10124: the other ways a JS/TS file binds a bare NAME to a module -- `import D, { a, b as c } from "x"` and
# `const { a, b: c } = require("x")`. A name from a package outside the repo is never a repo function.
_JS_NAMED_IMPORT = re.compile(r"""\bimport\b([^;'"()=]{1,2000}?)\bfrom\s*(['"])([^'"\n]{1,300})\2""")
_JS_NAMED_REQUIRE = re.compile(
    r"""\b(?:const|let|var)\s+(\{[^{}]{0,2000}\}|[A-Za-z_$][\w$]*)\s*=\s*require\s*\(\s*(['"])([^'"\n]{1,300})\2\s*\)(?:\.([A-Za-z_$][\w$]{0,200}))?"""
)
_JS_NAME = re.compile(r"[A-Za-z_$][\w$]*")
# #11127: `export default builder;` -- the local name a default import of this file stands for
_EXPORT_DEFAULT_NAME = re.compile(
    r"^[ \t]{0,40}export[ \t]{1,40}default[ \t]{1,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40};?[ \t]{0,40}\r?$", re.M
)


# #11127: `export { a, b as c } [from "x"]`, `export * as ns from "x"`, and a declaration exported in place
_JS_EXPORT_LIST = re.compile(
    r"""\bexport\b[ \t]{0,40}(?:type\b[ \t]{0,40})?\{([^{}]{0,2000})\}(?:\s{0,40}from\s{0,40}(['"])([^'"\n]{1,300})\2)?"""
)
_JS_EXPORT_NAMESPACE = re.compile(
    r"""\bexport\s{1,40}\*\s{0,40}as\s{1,40}([A-Za-z_$][\w$]{0,200})\s{1,40}from\s{0,40}(['"])([^'"\n]{1,300})\2"""
)
_JS_EXPORT_DECL = re.compile(
    r"^[ \t]{0,40}export[ \t]{1,40}(?:async[ \t]{1,40})?(?:const|let|var|function|class)[ \t*]{1,40}([A-Za-z_$][\w$]{0,200})",
    re.M,
)
_EXPORT_DEFAULT_DECL = re.compile(
    r"^[ \t]{0,40}export[ \t]{1,40}default[ \t]{1,40}(?:async[ \t]{1,40})?(?:function|class)\b[ \t*]{0,40}"
    r"(?!extends\b)([A-Za-z_$][\w$]{0,200})",
    re.M,
)
# #11127: CommonJS -- a statement assigning `module.exports` / `exports.a`, chained or not (`exports.a = exports.b = c`)
_CJS_ASSIGN = re.compile(
    r"^[ \t]{0,40}(?:(?:const|let|var)[ \t]{1,40}[A-Za-z_$][\w$]{0,200}[ \t]{0,40}=[ \t]{0,40})?"
    r"((?:(?:module\.)?exports(?:\.[A-Za-z_$][\w$]{0,200})?[ \t]{0,40}=(?![=>])\s{0,40}){1,8})",
    re.M,
)
_CJS_TARGET = re.compile(r"(module\.)?exports(?:\.([A-Za-z_$][\w$]{0,200}))?")
# an inline `require("x")` / `require("x").name` as the value
_CJS_REQUIRE = (
    r"""require\([ \t]{0,40}(?P<quote>['"])(?P<spec>[^'"\n]{1,300})(?P=quote)[ \t]{0,40}\)"""
    r"""(?:\.(?P<prop>[A-Za-z_$][\w$]{0,200}))?"""
)
_CJS_ITEM_REQUIRE = re.compile(_CJS_REQUIRE)
_CJS_VALUE = re.compile(  # the value ends its statement: nothing on the next line continues it
    rf"(?<![\w$])(?:{_CJS_REQUIRE}|(?P<name>[A-Za-z_$][\w$]{{0,200}}))"
    r"[ \t]{0,40}(?:;|(?=\r?$)(?!\s{0,40}[.(\[?|&+]))",
    re.M,
)
# #11127: `export default {` -- its members are what `m.f()` reaches through a default import `m`
_EXPORT_DEFAULT_LITERAL = re.compile(r"^[ \t]{0,40}export[ \t]{1,40}default\s{0,40}\{", re.M)
_TS_EXPORT_ASSIGN = re.compile(
    r"^[ \t]{0,40}export[ \t]{0,40}=[ \t]{0,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40};?[ \t]{0,40}\r?$", re.M
)
_EXPORT_DEFAULT_REQUIRE = re.compile(
    rf"^[ \t]{{0,40}}export[ \t]{{1,40}}default[ \t]{{1,40}}{_CJS_REQUIRE}[ \t]{{0,40}};?[ \t]{{0,40}}\r?$", re.M
)
_JS_OBJECT_LIMIT = 20000
# #11127: a call on an inline require's member, `require("./x").f(`: it binds no name, so the pair is recorded
_JS_INLINE_REQUIRE_MEMBER = re.compile(
    r"""(?<![\w$.])require[ \t]{0,40}\([ \t]{0,40}(['"])([^'"\n]{1,300})\1[ \t]{0,40}\)"""
    r"""\s{0,40}\??\.\s{0,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40}\("""
)


def _js_object_items(code: str, start: int) -> list[str]:
    """#11127: the top-level items of the object literal whose `{` ends just before `start`, nested objects,
    function bodies and strings skipped over. [] when it does not close within the limit."""
    items: list[str] = []
    depth, last, i = 0, start, start
    end = min(len(code), start + _JS_OBJECT_LIMIT)
    while i < end:
        ch = code[i]
        if ch in "'\"`":
            i += 1
            while i < end and code[i] != ch:
                i += 2 if code[i] == "\\" else 1
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if not depth:
                return [*items, code[last:i]] if ch == "}" else []
            depth -= 1
        elif ch == "," and not depth:
            items.append(code[last:i])
            last = i + 1
        i += 1
    return []


def _js_key_name(key: str) -> str:
    """#11127: an object key as a member access spells it: `'add'` is `add`."""
    return key[1:-1] if len(key) > 2 and key[0] in "'\"" and key[-1] == key[0] else key


# #11127: a module-level `const NAME[: T] =`, exported or not, and the start of a `new X(..)` value
_JS_MODULE_CONST = re.compile(
    r"^(export[ \t]{1,40})?const[ \t]{1,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40}(?::[^=\n]{0,200})?=(?![=>])[ \t]{0,40}",
    re.M,
)
_JS_NEW_VALUE = re.compile(r"new[ \t]{1,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40}(?:<[^()\n]{0,200}>[ \t]{0,40})?\(")
# #11127: `export default new X(..)` -- a default import is an instance of `X`
_EXPORT_DEFAULT_NEW = re.compile(
    r"^[ \t]{0,40}export[ \t]{1,40}default[ \t]{1,40}new[ \t]{1,40}([A-Za-z_$][\w$]{0,200})[ \t]{0,40}"
    r"(?:<[^()\n]{0,200}>[ \t]{0,40})?\(",
    re.M,
)
_JS_STATEMENT_END = re.compile(r"[ \t]{0,40}(?:;|(?=\r?$)(?!\s{0,40}[.(\[?|&+]))", re.M)
_JS_AS_CONST = re.compile(r"\s{0,40}(?:as[ \t]{1,40}const\b)?")


def _js_call_end(code: str, start: int) -> int | None:
    """#11127: the index after the `)` that closes the call opened just before `start`, strings skipped."""
    depth, i = 0, start
    end = min(len(code), start + _JS_OBJECT_LIMIT)
    while i < end:
        ch = code[i]
        if ch in "'\"`":
            i += 1
            while i < end and code[i] != ch:
                i += 2 if code[i] == "\\" else 1
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if not depth:
                return i + 1 if ch == ")" else None
            depth -= 1
        i += 1
    return None


def _js_member_instances(items: list[str], consts: dict[str, str]) -> dict[str, str]:
    """#11127: `{key: X}` for an object literal's members holding `new X(..)`, written there or through a module
    const (`consts`: name -> X); {} where a spread may replace one."""
    out: dict[str, str] = {}
    if any(i.strip().startswith("...") for i in items):
        return out
    for item in items:
        key, colon, held = (part.strip() for part in item.partition(":"))
        key = _js_key_name(key)
        found = _JS_NEW_VALUE.match(held)
        closed = _js_call_end(held, found.end()) if found else None
        # the value is exactly the instance: `new X().build()` is something else
        cls = consts.get(held if colon else key)
        if found and closed is not None and _JS_AS_CONST.fullmatch(held, closed):
            cls = found.group(1)
        if cls and _JS_NAME.fullmatch(key):
            out[key] = cls
    return out


def _js_exports(code: str, imported: dict[str, set[tuple[str, str]]]) -> dict[str, str]:
    """#11127: the export table entries of a JS/TS file: what an exported name stands for when it is not simply this
    file's declaration of that name. `imported` maps a local name to its `(exported name, specifier)` bindings."""
    out: dict[str, str] = {}
    # #11127: the module-level consts holding `new X()`: themselves (`""`) or through an object member (`.key`)
    held_by: dict[str, dict[str, str]] = {}
    exported_as: list[tuple[str, str]] = []

    def instance(path: str, cls: str) -> None:
        """Export `path` (`plant.pump`) is an instance of `cls`: the table entry `plant.pump()` names the class."""
        bindings = imported.get(cls, set())
        if len(bindings) == 1:
            origin, spec = next(iter(bindings))
            out[f"{JS_EXPORT_FROM_PREFIX}{path}() {origin or '*'}"] = spec
        elif re.search(r"(?<![\w$.])class[ \t]{1,40}" + re.escape(cls) + r"(?![\w$])", code):
            out[f"{JS_EXPORT_LOCAL_PREFIX}{path}()"] = cls

    def consts() -> dict[str, str]:
        return {name: held[""] for name, held in held_by.items() if "" in held}

    for m in _JS_MODULE_CONST.finditer(code):
        members: dict[str, str] = {}
        if code.startswith("{", m.end()):
            literal = _js_member_instances(_js_object_items(code, m.end() + 1), consts())
            members = {f".{key}": cls for key, cls in literal.items()}
        elif value := _JS_NEW_VALUE.match(code, m.end()):
            closed = _js_call_end(code, value.end())
            if closed is not None and _JS_STATEMENT_END.match(code, closed):
                members = {"": value.group(1)}
        if members:
            held_by[m.group(2)] = members
            if m.group(1):
                exported_as.append((m.group(2), m.group(2)))

    def add(exported: str, local: str) -> None:
        exported_as.append((exported, local))
        bindings = imported.get(local, set())
        if len(bindings) == 1:  # `import { a } from "x"; export { a }` re-exports x's
            origin, spec = next(iter(bindings))
            out[f"{JS_EXPORT_FROM_PREFIX}{exported} {origin or '*'}"] = spec
        elif exported != local or _STAR_EXPORT.search(code):
            out[JS_EXPORT_LOCAL_PREFIX + exported] = local

    for m in _JS_EXPORT_LIST.finditer(code):
        for words in (i.split() for i in m.group(1).split(",")):
            if words[:1] == ["type"] and len(words) > 1:
                words = words[1:]
            if not words or not _JS_NAME.fullmatch(words[0]) or not _JS_NAME.fullmatch(words[-1]):
                continue
            if m.group(3):
                out[f"{JS_EXPORT_FROM_PREFIX}{words[-1]} {words[0]}"] = m.group(3)
            else:
                add(words[-1], words[0])
    for m in _JS_EXPORT_NAMESPACE.finditer(code):
        out[f"{JS_EXPORT_FROM_PREFIX}{m.group(1)} *"] = m.group(3)
    if found_default := _EXPORT_DEFAULT_NAME.search(code):
        add("default", found_default.group(1))
    if found_default := _EXPORT_DEFAULT_DECL.search(code):
        add("default", found_default.group(1))
    if found_default := _EXPORT_DEFAULT_NEW.search(code):
        closed = _js_call_end(code, found_default.end())
        if closed is not None and _JS_STATEMENT_END.match(code, closed):
            instance("default", found_default.group(1))

    def require(exported: str, found: re.Match) -> None:
        """`exported` (`=`: the module itself) is the value of an inline `require`."""
        spec, prop = found.group("spec", "prop")
        if exported == "=" and not prop:  # `module.exports = require("x")` passes x's names on
            out[STAR_EXPORT_PREFIX + spec] = spec
        else:
            out[f"{JS_EXPORT_FROM_PREFIX}{exported} {prop or '*'}"] = spec

    if found_default := _EXPORT_DEFAULT_REQUIRE.search(code):
        require("default", found_default)
    for m in _CJS_ASSIGN.finditer(code):
        targets = _CJS_TARGET.findall(m.group(1))
        # `exports = x` alone rebinds a local; it exports only chained with `module.exports`
        names = [name or "=" for host, name in targets if name or host]
        if value := _CJS_VALUE.match(code, m.end()):
            for exported in names:
                if value.group("spec"):
                    require(exported, value)
                else:
                    add(exported, value.group("name"))
        elif created := _JS_NEW_VALUE.match(code, m.end()):
            closed = _js_call_end(code, created.end())
            if closed is not None and _JS_STATEMENT_END.match(code, closed):
                for exported in names:  # `module.exports = new X()` is the module itself
                    instance("default" if exported == "=" else exported, created.group(1))
        elif "=" in names and code.startswith("{", m.end()):
            items = _js_object_items(code, m.end() + 1)
            for key, cls in _js_member_instances(items, consts()).items():
                instance(key, cls)
            for item in items:
                key, colon, held = (part.strip() for part in item.partition(":"))
                held = held if colon else key
                key = _js_key_name(key) if colon else key
                if key.startswith("...") and (found := _CJS_ITEM_REQUIRE.fullmatch(item.strip()[3:])):
                    if not found.group("prop"):
                        require("=", found)
                elif not _JS_NAME.fullmatch(key):
                    continue
                elif found := _CJS_ITEM_REQUIRE.fullmatch(held):
                    require(key, found)
                elif _JS_NAME.fullmatch(held):
                    add(key, held)
    if found_default := _EXPORT_DEFAULT_LITERAL.search(code):
        items = [item.strip() for item in _js_object_items(code, found_default.end())]
        # `default.f` is no name an import can ask for, so a named import never reads it; a spread may replace any
        # member, so a literal with one says nothing
        for key, cls in _js_member_instances(items, consts()).items():
            instance(f"default.{key}", cls)
        for item in () if any(i.startswith("...") for i in items) else items:
            key, colon, held = (part.strip() for part in item.partition(":"))
            key, held = (_js_key_name(key), held) if colon else (key, key)
            if not _JS_NAME.fullmatch(key):
                continue
            if found := _CJS_ITEM_REQUIRE.fullmatch(held):
                require(f"default.{key}", found)
            elif _JS_NAME.fullmatch(held):
                add(f"default.{key}", held)
    for m in _TS_EXPORT_ASSIGN.finditer(code):
        add("=", m.group(1))  # the module itself is this value
    for exported, local in exported_as:
        for member, cls in held_by.get(local, {}).items():
            if exported != "=":
                instance(exported + member, cls)
    if _STAR_EXPORT.search(code):  # an own export shadows the star's same name
        for m in _JS_EXPORT_DECL.finditer(code):
            out[JS_EXPORT_LOCAL_PREFIX + m.group(1)] = m.group(1)
    return out


def _js_imported_names(code: str) -> list[tuple[str, str, str]]:
    """`(local name, exported name, specifier)` for each name a default or named import, or a `require`, binds.

    The exported name is `default` for a default import and "" where the name is the whole module (#11127)."""
    out: list[tuple[str, str, str]] = []
    for m in _JS_NAMED_IMPORT.finditer(code):
        default, _, braced = m.group(1).strip().removeprefix("type ").partition("{")
        if words := default.split(",")[0].split():
            out.append((words[-1], "" if words[0] == "*" else "default", m.group(3)))
        for words in (i.split() for i in braced.partition("}")[0].split(",")):
            if words:
                exported = words[1] if words[0] == "type" and len(words) > 1 else words[0]
                out.append((words[-1], exported, m.group(3)))
    for m in _JS_NAMED_REQUIRE.finditer(code):
        braced = m.group(1).startswith("{")
        for item in m.group(1).strip("{}").split(","):
            exported, _, local = item.partition("=")[0].rpartition(":")
            exported = (exported.strip() or local.strip()) if braced else m.group(4) or ""
            out.append((local.strip(), exported, m.group(3)))
    return [(name, exported, spec) for name, exported, spec in out if _JS_NAME.fullmatch(name)]


# #8161 (G3): a Go dot import `. "example.com/m/pkg"` (alone or in an import block) puts that package's names in scope
# for BARE calls; the call resolver reaches them after the caller's own package. #8161 (G1): every other import binds
# a NAME to its package (`aa "pkg"`, else the path's last element), and `name.F()` reaches only that package.
_GO_IMPORT_DECL = re.compile(r"^import[ \t]*(?:\(([^)]{0,20000})\)|([^\n]{1,400}))", re.MULTILINE)
_GO_IMPORT_SPEC = re.compile(r'^[ \t]*(?:([A-Za-z_]\w*|\.)[ \t]+)?"([^"\n]{1,300})"', re.MULTILINE)
_GO_MAJOR_VERSION = re.compile(r"v[0-9]+")


def _go_import_name(path: str) -> str:
    """The name an unaliased Go import binds: the path's last element, without a `/vN` major version or a
    gopkg.in `.vN` suffix (`example.com/m/v2` -> `m`, `gopkg.in/yaml.v3` -> `yaml`)."""
    parts = [p for p in path.split("/") if p]
    if len(parts) > 1 and _GO_MAJOR_VERSION.fullmatch(parts[-1]):
        parts.pop()
    last = parts[-1] if parts else path
    head, dot, tail = last.rpartition(".")
    return head if dot and _GO_MAJOR_VERSION.fullmatch(tail) else last


def _go_namespace_imports(code: str) -> dict[str, str]:
    """#8161 (G1/G3): a Go file's import names -> import paths (a dot import as `GO_DOT_IMPORT_PREFIX + path`),
    read from its `import` declarations only; a blank `_` import binds nothing. A name bound to two paths is
    dropped (the call site cannot say which one it means)."""
    found: dict[str, str] = {}
    clash: set[str] = set()
    for decl in _GO_IMPORT_DECL.finditer(code):
        for m in _GO_IMPORT_SPEC.finditer(decl.group(1) if decl.group(1) is not None else decl.group(2)):
            alias, path = m.group(1), m.group(2)
            if alias == "_":
                continue
            name = GO_DOT_IMPORT_PREFIX + path if alias == "." else alias or _go_import_name(path)
            if found.setdefault(name, path) != path:
                clash.add(name)
    return {n: p for n, p in found.items() if n not in clash}


# #4253: `export * from "./x"` re-exports every name of `./x`; `export * as ns from` binds one name, so it is not one.
_STAR_EXPORT = re.compile(r"""\bexport\s+(?:type\s+)?\*\s*from\s*(['"])([^'"\n]{1,300})\1""")


# #3641 (CALL-PY-004): a Python import can bind a local name to a MODULE the call site's qualifier does not spell --
# `import a.b.m as h`, `from pkg import m [as h]`, `from . import m` -- so `h.f()` needs name -> module specifier.
# `from a import x` is read as the specifier `a.x`: it reaches a file only when `x` is a submodule.
_PY_STRING_OR_COMMENT = re.compile(
    r'''"""[^"\\]*(?:(?:\\.|"(?!""))[^"\\]*)*(?:"""|\Z)'''
    r"""|'''[^'\\]*(?:(?:\\.|'(?!''))[^'\\]*)*(?:'''|\Z)"""
    r"""|"[^"\\\n]*(?:\\.[^"\\\n]*)*"?"""
    r"""|'[^'\\\n]*(?:\\.[^'\\\n]*)*'?"""
    r"|#[^\n]*",
    re.DOTALL,
)
# A statement starts a line, or follows `;` or a compound header's `:` (`try: from pkg import mod`). Strings and
# comments are blanked before this runs, so `: from` / `: import` can only be a statement.
_PY_IMPORT_STMT = re.compile(
    r"(?m)(?:^|[;:])[ \t]*(?:from[ \t]+(\.{1,20}(?:[A-Za-z_][\w.]{0,300})?|[A-Za-z_][\w.]{0,300})[ \t]*\bimport\b[ \t]*"
    r"(?:\(([^()]{0,5000})\)|([^\n;()]{1,1000}))"
    r"|import[ \t]+([^\n;()]{1,1000}))"
)
# the other way a file imports a package itself: the loader calls
_PY_LOADER_IMPORT = re.compile(
    r"""\b(?:__import__|importlib\.import_module)[ \t\n]{0,20}\([ \t\n]{0,20}['"]([\w.]{1,300})['"]"""
)
_PY_IMPORT_ITEM = re.compile(r"([A-Za-z_][\w.]{0,300})(?:\s+as\s+([A-Za-z_]\w{0,300}))?")
# the prefix, just before the opening quote, of a literal whose `{...}` holes are code (f / t strings)
_PY_HOLE_PREFIX = re.compile(r"(?<!\w)(?:[ft]r?|r[ft])\Z", re.IGNORECASE)


def _python_text_test(content: str) -> "Callable[[re.Match[str]], bool]":
    """A test for an import match over Python `content`: True when it starts inside a string literal or a comment,
    so it is text. A loader call (`__import__`, `import_module`) in an f-string's `{...}` hole runs, so it is kept."""
    spans = [m.span() for m in _PY_STRING_OR_COMMENT.finditer(content)]
    starts = [start for start, _ in spans]

    def is_text(match: "re.Match[str]") -> bool:
        i = bisect.bisect_right(starts, match.start()) - 1
        if i < 0 or match.start() >= spans[i][1]:
            return False
        quote = starts[i]
        if not match.group().startswith(("__import__", "importlib")):
            return True
        if not _PY_HOLE_PREFIX.search(content, max(0, quote - 3), quote):
            return True
        before = content[quote : match.start()].replace("{{", "")
        return before.count("{") <= before.count("}")

    return is_text


# #10125: a module bound by assignment (`h = importlib.import_module("m")`, `h = __import__("m")`, `h = m`). The map
# is file-wide, so such a name is read only when every bare use of it (and of `m`) is on an allow-list that cannot
# rebind it: `h.x`, `h = None`, `return h`, `global h`, `h is None`. A parameter, loop, `with`, lambda, comprehension,
# `match`, tuple or chained target, def, or the module passed as a value rejects it, with no list of binding forms.
_PY_IDENT = rf"[{ID_START}][{ID_CONTINUE}]{{0,63}}"
_PY_BARE_NAME = re.compile(rf"(?<![{ID_CONTINUE}.]){_PY_IDENT}(?![{ID_CONTINUE}])")
_PY_STMT_HEAD = r"(?m)(?:^|;|\b(?:try|else|finally)[ \t]{0,8}:)[ \t]*"
# the assigned name: never the keyword of a `try: h = ...` line, which reads like an annotated target
_PY_TARGET = rf"(?!(?:try|else|finally|except|class|def|if|elif|while|with|for)(?![{ID_CONTINUE}]))({_PY_IDENT})"
_PY_ANNOTATED_EQ = r"[ \t]*(?::[ \t]*[\w.]{1,100}[ \t]*)?=[ \t]*"
# a whole statement: nothing after the `)`, and an absolute literal name
_PY_LOADER_ASSIGN = re.compile(
    rf"{_PY_STMT_HEAD}{_PY_TARGET}{_PY_ANNOTATED_EQ}(importlib\.import_module|__import__)[ \t]*\([ \t\n]{{0,20}}"
    r"""['"]([A-Za-z_][\w.]{0,300})['"][ \t\n]{0,20},?[ \t\n]{0,20}\)(?=[ \t\r]*(?:$|;|#))"""
)
_PY_LOADED_MARK = "\x01"  # stands for the quoted module name once strings are blanked
_PY_MODULE_ASSIGN = re.compile(
    rf"{_PY_STMT_HEAD}{_PY_TARGET}{_PY_ANNOTATED_EQ}"
    rf"({_PY_LOADED_MARK}?)({_PY_IDENT}(?:\.{_PY_IDENT}){{0,20}})(?=[ \t\r]*(?:$|;))"
)
_PY_USE_ATTRIBUTE = re.compile(r"[ \t]*\.|[ \t]+is\b")
_PY_USE_NONE = re.compile(r"[ \t]*=[ \t]*None(?=[ \t\r]*(?:$|;))", re.MULTILINE)
_PY_STATEMENT_END = re.compile(r"[ \t\r]*(?:$|;)", re.MULTILINE)
_PY_BRACKET = re.compile(r"[()\[\]{}]")


def _python_assigned_modules(
    code: str, is_text: "Callable[[re.Match[str]], bool]", bound: dict[str, set[str]], modules: set[str]
) -> list[tuple[str, str]]:
    """`(name, module specifier)` for each assignment that safely binds a module (#10125). `bound` holds the names the
    import statements bind and `modules` every dotted module a plain `import` makes reachable."""

    def mark(m: "re.Match[str]") -> str:
        if is_text(m):
            return m.group()
        # `__import__("a.b")` returns the top package `a`
        spec = m.group(3) if m.group(2) != "__import__" else m.group(3).split(".")[0]
        return f"{m.group()[: m.start(1) - m.start()]}{m.group(1)} = {_PY_LOADED_MARK}{spec}"

    # a string leaves a mark, so `h = f"x"` is not read as `h = f`
    text = _PY_STRING_OR_COMMENT.sub(
        lambda m: " " if m.group().startswith("#") else "\x02", _PY_LOADER_ASSIGN.sub(mark, code)
    ).replace("\\\n", " ")
    at: list[int] = []
    depths: list[int] = []
    depth = 0
    for m in _PY_BRACKET.finditer(text):
        depth = depth + 1 if m.group() in "([{" else max(0, depth - 1)
        at.append(m.start())
        depths.append(depth)

    def top(pos: int) -> bool:
        i = bisect.bisect_left(at, pos)
        return i == 0 or depths[i - 1] == 0

    statements = [m for m in _PY_MODULE_ASSIGN.finditer(text) if top(m.start(1))]
    targets = {m.group(1) for m in statements}
    found: list[tuple[str, str, str]] = []  # (name, specifier, the source name of `h = m` or "")
    spans: list[tuple[int, int]] = []
    for m in statements:
        name, loaded, value = m.groups()
        head = value.split(".")[0]
        if loaded:
            found.append((name, value, ""))
        elif head in targets:
            continue  # the source is itself assigned: which module it holds depends on the order
        elif value in modules and bound.get(head) == {head}:
            found.append((name, value, head))
        elif value == head and value not in modules and len(bound.get(head, ())) == 1:
            found.append((name, next(iter(bound[head])), head))
        else:
            continue
        spans.append((m.start(1), m.end()))
    if not found:
        return []

    parts: list[str] = []
    pos = 0
    for a, b in spans:
        parts += (text[pos:a], " " * (b - a))
        pos = b
    parts.append(text[pos:])
    # the same length as `text`, so the bracket depths still hold
    rest = _PY_IMPORT_STMT.sub(lambda m: " " * len(m.group()), "".join(parts))
    watched = {n for name, _, source in found for n in (name, source) if n}
    rebound: set[str] = set()
    for m in _PY_BARE_NAME.finditer(rest):
        name = m.group()
        if name not in watched or _PY_USE_ATTRIBUTE.match(rest, m.end()):
            continue
        before = rest[max(0, m.start() - 12) : m.start()].rstrip(" \t")
        if before.endswith(("return", "global")) and _PY_STATEMENT_END.match(rest, m.end()):
            continue
        # `h = None` as a statement; `h=None` in a parameter list binds
        if (not before or before.endswith((";", ":", "\n"))) and top(m.start()) and _PY_USE_NONE.match(rest, m.end()):
            continue
        rebound.add(name)
    # a built-in's name keeps its meaning wherever the assignment's scope does not reach
    return [
        (name, spec)
        for name, spec, source in found
        if name not in rebound and source not in rebound and not hasattr(builtins, name)
    ]


def _python_namespace_imports(code: str) -> dict[str, str]:
    """`{local name: module specifier}` for a Python file's imports (relative ones keep their dots) and the names
    assigned a module (#10125). Strings and comments are blanked first; a name bound to two specifiers is dropped; a
    plain `import m` is not listed (the resolver already matches it by the file's name) but still counts as a binding.

    Each absolute `from M import a, b` is also recorded as `{PY_FROM_PREFIX + M: "a,b"}` (IMP-PY-006: the names that
    may be submodules of M), with `*` added when the file imports M itself too."""
    is_text = _python_text_test(code)
    whole = {m.group(1) for m in _PY_LOADER_IMPORT.finditer(code) if not is_text(m)}
    taken: dict[str, set[str]] = {}
    written = code
    code = _PY_STRING_OR_COMMENT.sub(" ", code).replace("\\\n", " ")
    bound: dict[str, set[str]] = {}
    plain: set[str] = set()
    modules: set[str] = set()  # what a plain `import a.b` makes reachable: `a`, `a.b`
    for stmt in _PY_IMPORT_STMT.finditer(code):
        module = stmt.group(1)
        items = stmt.group(4) if module is None else stmt.group(2) or stmt.group(3)
        for item in items.split(","):
            m = _PY_IMPORT_ITEM.fullmatch(item.strip())
            if module is None:
                if m:
                    whole.add(m.group(1))
            elif module and not module.startswith("."):
                if m and "." not in m.group(1):
                    taken.setdefault(module, set()).add(m.group(1))
                elif item.strip() == "*":
                    whole.add(module)
            if not m:
                continue
            name, alias = m.group(1), m.group(2)
            if module is None:
                if alias:
                    bound.setdefault(alias, set()).add(name)
                else:
                    top = name.split(".")[0]
                    bound.setdefault(top, set()).add(top)
                    plain.add(top)
                    parts = name.split(".")
                    modules.update(".".join(parts[:i]) for i in range(1, len(parts) + 1))
            elif module and "." not in name:
                spec = module + name if module.endswith(".") else f"{module}.{name}"
                bound.setdefault(alias or name, set()).add(spec)
    for name, spec in _python_assigned_modules(written, is_text, bound, modules):
        bound.setdefault(name, set()).add(spec)
    found = {n: next(iter(specs)) for n, specs in bound.items() if len(specs) == 1 and not (n in plain and n in specs)}
    for module, names in taken.items():
        found[PY_FROM_PREFIX + module] = ",".join(sorted(names) + (["*"] if module in whole else []))
    return found


# #10126: a Groovy variable holding a loaded script (`x = loadScript(..)`, Jenkins `x = load '..'`). The path grammar
# is groovy.py's `_dependency_capture`: a literal, relative to the script's own directory.
_GV_NAME = "[" + ID_CONTINUE + "]{1,128}"
_GV_BIND = "(?<![" + ID_CONTINUE + "$.])(" + _GV_NAME + r")[ \t]*=[ \t]*"
_GV_PATH = r"[\"'](?:\$\{scriptDir\}/|\$scriptDir/)?([^\"'$\n]{1,300}?\.groovy)[\"']"
_GV_NEW_FILE = r"new[ \t]+File[ \t]*\((?:[ \t]*(?:scriptDir[ \t]*,[ \t]*)?" + _GV_PATH + r"[ \t]*\))?"
_GV_FILE_BIND = re.compile(_GV_BIND + _GV_NEW_FILE)
_GV_LOADED = re.compile(_GV_BIND + r"(loadScript|load)\b(?:[ \t]*\([ \t]*|[ \t]+)")
_GV_FILE_ARG = re.compile(_GV_NEW_FILE)
_GV_STEP_ARG = re.compile(_GV_PATH + r"(?![ \t]*\+)")
_GV_VARIABLE_ARG = re.compile("(" + _GV_NAME + r")[ \t]*(?=[),;\r\n]|\Z)")


def _groovy_loaded_scripts(code: str) -> dict[str, str]:
    """`{variable: "./script.groovy"}`; a variable that may hold two scripts, or one not readable, is dropped."""
    files: dict[str, set[str]] = {}
    for m in _GV_FILE_BIND.finditer(code):
        files.setdefault(m.group(1), set()).add(m.group(2) or "")
    bound: dict[str, set[str]] = {}
    for m in _GV_LOADED.finditer(code):
        name, loader = m.groups()
        arg = (_GV_FILE_ARG if loader == "loadScript" else _GV_STEP_ARG).match(code, m.end())
        paths = {arg.group(1) or ""} if arg else {""}
        if not arg and loader == "loadScript":
            held = _GV_VARIABLE_ARG.match(code, m.end())
            paths = files.get(held.group(1), {""}) if held else {""}
        bound.setdefault(name, set()).update(paths)
    found: dict[str, str] = {}
    for name, paths in bound.items():
        path = next(iter(paths))
        if len(paths) == 1 and path and not path.startswith("/"):
            found[name] = path if path.startswith(("./", "../")) else "./" + path
    return found


# #10713: `import 'x.dart' [if (...) 'y.dart'] [deferred] as p`. Dart identifiers are ASCII.
_DART_IMPORT_PREFIX = re.compile(
    r"^[ \t]{0,40}import[ \t\n]{1,40}['\"]([^'\"\n]{1,300})['\"][^;]{0,300}?\bas[ \t\n]{1,40}([A-Za-z_$][A-Za-z0-9_$]{0,80})",
    re.M,
)


def _dart_namespace_imports(code: str) -> dict[str, str]:
    """#10713: `{prefix: import URI}` for a Dart file. A prefix shared by two libraries is dropped."""
    bound: dict[str, set[str]] = {}
    for m in _DART_IMPORT_PREFIX.finditer(code):
        bound.setdefault(m.group(2), set()).add(m.group(1))
    return {prefix: next(iter(specs)) for prefix, specs in bound.items() if len(specs) == 1}


# #10711: a top-level `const x = @import("file.zig");`. Zig forbids any other declaration from shadowing a top-level
# one, so every `x.f()` in the file names that module. A member import (`@import(..).T`) is not the module.
_ZIG_IMPORT_CONST = re.compile(
    r"^(?:pub[ \t]{1,40})?const[ \t]{1,40}([A-Za-z_][A-Za-z0-9_]{0,80})[ \t]{0,40}=[ \t]{0,40}"
    r'@import\([ \t]{0,40}"([^"\n]{1,300}\.zig)"[ \t]{0,40}\)[ \t]{0,40};',
    re.M,
)
_ZIG_INLINE_IMPORT_MEMBER = re.compile(r'@import\([ \t]{0,40}"([^"\n]{1,300}\.zig)"[ \t]{0,40}\)[ \t\r\n]{0,80}\.')


def _zig_namespace_imports(code: str) -> dict[str, str]:
    """#10711: `{const name: imported path}` for a Zig file's top-level `.zig` imports. A named package
    (`@import("std")`) is not a path and binds nothing."""
    from gitgalaxy.core.detector import zig_inline_import_alias

    found = {m.group(1): m.group(2) for m in _ZIG_IMPORT_CONST.finditer(code)}
    for m in _ZIG_INLINE_IMPORT_MEMBER.finditer(code):
        found[zig_inline_import_alias(m.group(1))] = m.group(1)
    return found


def _rust_impl_facts(code: str) -> dict[str, str]:
    """#11127: each `impl Tr for X` of a file (empty ones included), carried (and persisted) with the aliases."""
    from gitgalaxy.core.detector import rust_trait_impls

    return {f"{RUST_IMPL_PREFIX}{ty} {trait}": trait for ty, trait in rust_trait_impls(code)}


def _swift_type_facts(code: str) -> dict[str, str]:
    """#11127: each `extension X: P` of a file (empty ones included), `typealias` and type parameter, carried (and
    persisted) with the aliases."""
    from gitgalaxy.core.detector import swift_extensions
    from gitgalaxy.core.receiver_types import swift_type_names

    names = {f"{SWIFT_TYPE_PREFIX}{scope or '-'} {name}": to for (scope, name), to in swift_type_names(code).items()}
    return names | {
        f"{SWIFT_CONFORMANCE_PREFIX}{extended} {parent}": parent
        for *_, extended, conforms in swift_extensions(code)
        for parent in conforms
    }


_FORTRAN_USE = re.compile(r"^[ \t]*use\b([^:\r\n!'\"]{0,80}::)?[ \t]*([a-z]\w*)", re.I | re.M)


def _fortran_intrinsic_modules(code: str) -> dict[str, str]:
    """#10715: the modules a Fortran file takes only with `use, intrinsic ::`."""
    found: dict[str, str] = {}
    plain: set[str] = set()
    for m in _FORTRAN_USE.finditer(code):
        nature = (m.group(1) or "").replace(" ", "").replace("\t", "").casefold()
        if nature == ",intrinsic::":
            found[INTRINSIC_PREFIX + m.group(2).casefold()] = m.group(2)
        else:
            plain.add(INTRINSIC_PREFIX + m.group(2).casefold())
    return {k: v for k, v in found.items() if k not in plain}


def _perl_import_facts(code: str) -> dict[str, str]:
    """#11127: what a Perl file imports by name or by default, and what it exports by default."""
    named, defaults, exported = perl_import_bindings(code)
    return {
        **{PERL_IMPORT_PREFIX + name: module for name, module in named.items()},
        **{PERL_DEFAULT_IMPORT_PREFIX + module: module for module in defaults},
        **{PERL_EXPORT_PREFIX + name: name for name in exported},
    }


def extract_namespace_imports(code: str, lang_id: str) -> dict[str, str]:
    """#3788: `{alias: module specifier}` for a JS/TS file's namespace imports (#8161: and a Go file's import names; #3641: and
    a Python file's imported names; #10711: and a Zig
    file's top-level import consts; #10126: and the variables a Groovy script holds loaded scripts in).

    An alias bound twice to different modules is dropped (the call site cannot say which one
    it means); the same module twice is kept. #4253: each `export * from "spec"` is carried in
    the same map as `{STAR_EXPORT_PREFIX + spec: spec}` (persisted with the aliases).
    """
    if lang_id == "perl":
        return _perl_import_facts(code) if "use" in code or "import" in code or "EXPORT" in code else {}
    if lang_id == "fortran":
        return _fortran_intrinsic_modules(code)
    if lang_id == "go":
        return _go_namespace_imports(code) if "import" in code else {}
    if lang_id == "zig":
        return _zig_namespace_imports(code) if "@import" in code else {}
    if lang_id == "dart":
        return _dart_namespace_imports(code) if "import" in code else {}
    if lang_id == "groovy":
        return _groovy_loaded_scripts(code) if "load" in code else {}
    if lang_id in PY_IMPORT_LANGS:
        return _python_namespace_imports(code) if "import" in code else {}
    if lang_id == "rust":
        return _rust_impl_facts(code) if "impl" in code else {}
    if lang_id == "swift":
        return (
            _swift_type_facts(code) if any(w in code for w in ("extension", "typealias", "<", "associatedtype")) else {}
        )
    if lang_id not in _NAMESPACE_IMPORT_LANGS or not any(w in code for w in ("import", "as", "require", "export")):
        return {}
    code = blank_import_text(code)  # #10124: an alias spelled in a string binds nothing
    found: dict[str, str] = {}
    clash: set[str] = set()
    for m in _NAMESPACE_IMPORT.finditer(code):
        alias = m.group(1) or m.group(2) or m.group(3)
        spec = m.group(6)
        if m.group(4) and _AWAIT_IMPORT_READ_ON.match(code, m.end()):
            continue  # `await import("x").then(..)` binds what that returns, not the module
        if found.setdefault(alias, spec) != spec:
            clash.add(alias)
    out = {a: sp for a, sp in found.items() if a not in clash}
    # #10124: the names bound from a bare specifier; a name bound to two specifiers is dropped
    names: dict[str, set[tuple[str, str]]] = {}
    for name, exported, spec in _js_imported_names(code):
        names.setdefault(name, set()).add((exported, spec))
    for name, bindings in names.items():
        specs = {spec for _, spec in bindings}
        if len(specs) != 1:
            continue
        spec = next(iter(specs))
        if not spec.startswith((".", "/")):
            out[JS_IMPORT_NAME_PREFIX + name] = spec
        # #11127: which export of which module the name is, so `name()` / `name.f()` reaches what that module exports
        used = re.search(r"(?<![\w$.])" + re.escape(name) + r"(?:\??\.|[ \t]{0,20}[(<])", code)
        for exported, _ in bindings if used else ():
            if _JS_NAME.fullmatch(exported):
                out[f"{JS_IMPORT_OBJECT_PREFIX}{name} {exported}"] = spec
    inline: dict[str, set[str]] = {}
    for m in _JS_INLINE_REQUIRE_MEMBER.finditer(code):
        inline.setdefault(m.group(3), set()).add(m.group(2))
    for member, specs in inline.items():
        if len(specs) == 1:  # two modules called under one member name: the file cannot say which a caller means
            out[f"{JS_IMPORT_OBJECT_PREFIX}require() {member}"] = next(iter(specs))
    out.update(_js_exports(code, names))
    for m in _STAR_EXPORT.finditer(code):
        out[STAR_EXPORT_PREFIX + m.group(2)] = m.group(2)
    return out


# #3595: a brace selector group opens right after an import-path separator
# (`a.b.{`, `a::{`, `A\\{`), or a Nim bracket group after `/` (`chronos/[a, b]`).
# Only then is a brace/bracket a group; `${VAR}` and an HTML `{{ placeholder }}`
# are not, and keep the plain comma split.
_SELECTOR_GROUP = re.compile(r"(?:\.|::|\\)[ \t]*\{|/[ \t]*\[")


def _split_top_level(text: str) -> list[str]:
    """`text` split on the commas that are not inside braces or brackets."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


_PHP_GROUP_ITEM_KIND = re.compile(r"^(?:function|const)\s+", re.IGNORECASE)


def _expand_import_selectors(text: str, depth: int = 0) -> list[str]:
    """#3595: `io.circe.{ Decoder, Json }` is `io.circe.Decoder` and
    `io.circe.Json` -- the prefix before a brace applies to every selector in
    it (and Nim `chronos/[a, b]` expands to `chronos/a`, `chronos/b`).
    Deleting the braces and splitting on commas (the old reading) gave
    `io.circe. Decoder` and a bare `Json`, neither of which resolves. Nested
    groups recurse (bounded); a Rust `self` selector names the prefix itself."""
    out: list[str] = []
    for part in _split_top_level(text):
        part = re.split(r"\bexcept\b", part, maxsplit=1)[0].strip()
        if not part:
            continue
        brace = part.find("{")
        bracket = part.find("[")
        # A selector group follows a path separator (`a.b.{`, `a::{`, `A\\{`, `a/[`)
        # or opens the item; `${VAR}` (shell, PowerShell) is an expansion, not one.
        # A part that opens with `{` and closes with its `}` is an unprefixed group
        # (Rust `use { a::B, c::{D, E} };`, #3798): its items expand with no prefix.
        if (brace == 0 and not part.endswith("}")) or (
            brace > 0 and part[:brace].rstrip()[-1:] not in (".", ":", "\\")
        ):
            brace = -1
        if bracket <= 0 or part[:bracket].rstrip()[-1:] != "/":
            bracket = -1
        if brace != -1 and (bracket == -1 or brace < bracket):
            open_idx, close_ch = brace, "}"
        elif bracket != -1:
            open_idx, close_ch = bracket, "]"
        else:
            open_idx, close_ch = -1, ""
        if open_idx == -1 or depth > 8:
            leaf = (
                re.split(r"(?<!\s)(?:\s+as\s+|\s*=>\s*)|(?<=\s)=>\s*", part)[0]
                .replace("{", "")
                .replace("}", "")
                .strip()
            )
            if leaf:
                out.append(leaf)
            continue
        prefix = re.sub(r"\s+", "", part[:open_idx])
        close_idx = part.rfind(close_ch)
        inner = part[open_idx + 1 : close_idx if close_idx > open_idx else len(part)]
        for item in _expand_import_selectors(inner, depth + 1):
            # #11127: PHP's mixed group (`use A\\{function f, const C, D}`) writes the kind on the item, not the name.
            if prefix.endswith("\\"):
                item = _PHP_GROUP_ITEM_KIND.sub("", item)
            if item == "self":
                out.append(prefix.rstrip(":.\\/"))
            elif item:
                out.append(prefix + item)
    return out


def _process_file_worker(rel_path: str) -> dict[str, Any]:
    """Processes a single file path using the worker's cached hardware modules."""

    # ---> START THE CLOCK FOR THE MICRO-PROFILER <---
    t_start = time.time()
    # This worker thread's CPU, for the scan-cost gate (#11022): unlike the wall clock above it is not stretched by
    # the other workers sharing the machine, so a base/head comparison on one runner reads the code, not the load.
    c_start = time.thread_time()

    root = _worker_state["root"]
    full_path_str = str(root / rel_path)
    # #3815: `rel_path` arrives as the on-disk name (the one opened); every path this
    # worker reports is its NFC form, so an NFD checkout records what an NFC one does.
    rel_path = nfc(rel_path)

    # --- NEW: PARALLEL PHANTOM CHECK ---
    # Silently evaporates files missing on disk to prevent main-thread anomaly logging
    if not Path(full_path_str).is_file():
        return {
            "rel_path": rel_path,
            "status": "phantom",
            "reason": "Phantom file (missing on disk)",
            "data": {},
            "processing_time": time.time() - t_start,
        }

    logger = _worker_state["worker_logger"]
    aperture = _worker_state["filter"]
    guidestar = _worker_state["guidestar"]
    detector = _worker_state["detector"]
    prism = _worker_state["prism"]
    census = _worker_state["census"]
    lang_defs = _worker_state["lang_defs"]
    detector_cache = _worker_state["detector_cache"]
    tokenizer = _worker_state["word_tokenizer"]

    # --- NEW: Extract the Analysis Engines from worker memory ---
    security = _worker_state["security"]
    # -----------------------------------------------------------

    has_prior, intent_vector = guidestar.get_intent_status(full_path_str)
    # Annotated explicitly (matching this function's own Dict[str, Any] return
    # type) because the different early-return branches below assign a mix of
    # str/float/None/dict values into this same dict -- left un-annotated,
    # mypy infers the type from this literal's initial 4 keys and then flags
    # every later value of a different shape as an incompatible assignment.
    observation: dict[str, Any] = {
        "rel_path": rel_path,
        "status": "filtered",
        "reason": "Aperture block",
        "data": {},
    }

    # --- PHASE PROFILING STATE ---
    is_file_profiling = _worker_state["config"].get("FILE_SPEED", False)
    is_profiling = _worker_state["config"].get("SPLICING_SPEED", False)
    phase_times = {}

    try:
        # Phase 1: Aperture Filter
        t_aperture = time.perf_counter()
        is_valid, size_bytes, reason = aperture.evaluate_path_integrity(full_path_str, has_intent=has_prior)
        if is_file_profiling:
            phase_times["1_Aperture_Filter"] = time.perf_counter() - t_aperture

        if not is_valid:
            # ---> THE BINARY ANALYSIS SENSOR (#4126) <---
            # A file whose extension Gate 1.3 denies is checked for executable magic at offset 0
            # (ELF, PE/NE/LE, a self-consistent DOS MZ, Mach-O, Java class, wasm) -- and only when
            # the extension claims an inert format (an image, an archive, a document...). The gate
            # reads the reason's kind, not its wording: a reworded message once disconnected it.
            # scan_binary()'s entropy and anywhere-in-8KB checks flagged 10.5% of ordinary denied
            # files (compressed images, LFS pointers); it stays for binary_anomaly_detector.py.
            if getattr(reason, "kind", "") == DENIED_EXTENSION:
                try:
                    with open(full_path_str, "rb") as f:
                        head = f.read(8192)

                    ext = Path(rel_path).suffix.lower()
                    binary_threats = detect_disguised_executable(head, ext)

                    if binary_threats:
                        logger.critical(f"🚨 BINARY ANALYSIS TRIGGERED: Weaponized binary detected at '{rel_path}'!")

                        # Threat Escalation: Forge a synthetic artifact and force it into the repository graph
                        from gitgalaxy.metrics.signal_processor import SignalProcessor

                        hit_vector = [0] * len(SignalProcessor.SIGNAL_SCHEMA)
                        for t_key, t_val in binary_threats.items():
                            if t_key in SignalProcessor.SIGNAL_SCHEMA:
                                hit_vector[SignalProcessor.SIGNAL_SCHEMA.index(t_key)] = t_val

                        observation["status"] = "success"
                        observation["reason"] = None
                        observation["data"] = {
                            "path": rel_path,
                            "stem": Path(rel_path).stem.lower(),
                            "lang_id": "binary_threat",
                            "is_minified": False,
                            "lock_tier": 0,
                            "intensity": 1.0,
                            "source_proof": "Binary Analysis Sensor",
                            "size_bytes": size_bytes,
                            "total_loc": 1,
                            "coding_loc": 1,
                            "doc_loc": 0,
                            "raw_imports": [],
                            "popularity_hits": set(),
                            # the snippet is evidence text, not a signal count: it rides in
                            # threat_snippets below, never in the numeric equations
                            "equations": {k: v for k, v in binary_threats.items() if k != "threat_snippet"},
                            # #368: the hit_vector above was computed but never
                            # attached, so scan_binary()'s findings only ever
                            # rode out on the non-durable "equations" dict and
                            # never reached record_keeper.py's binary_anomaly
                            # column. Attach it (and a zeroed risk_vector) the
                            # same way the critical-leak / tensor-scan synthetic
                            # artifacts below do.
                            "hit_vector": hit_vector,
                            "risk_vector": [0.0] * len(SignalProcessor.RISK_SCHEMA),
                            "satellites": [],
                            "logic_density": 100.0,
                            "sum_fxn_impact": 5000.0,  # Massive structural impact!
                            "total_control_flow_ratio": 0.0,
                            "threat_snippets": {
                                "binary_xray": [binary_threats.get("threat_snippet", "Unknown Threat")]
                            },
                            "metadata": {
                                "alert": "WEAPONIZED BINARY DETECTED",
                                "purpose": reason,
                            },
                        }
                        observation["processing_time"] = time.time() - t_start
                        return observation
                except Exception as e:
                    logger.debug(f"Binary Analysis failed on '{rel_path}': {e}")

            # If no threats found, or it wasn't a binary, dump to Unparsable Artifacts as usual
            observation["status"] = "parser_bypass"
            observation["reason"] = reason
            observation["size_bytes"] = size_bytes
            observation["processing_time"] = time.time() - t_start
            return observation

        # Phase 2: Disk I/O
        t_io = time.perf_counter()
        try:
            # #3813: decoded without losing a byte -- `errors="ignore"` dropped every national
            # character of a cp1252 / Shift-JIS file, and a UTF-16 file came out full of NULs
            # (then dropped whole as binary). #2411: read_source still consumes a leading BOM
            # (UTF-8 EF BB BF, and now UTF-16/32 too); left as U+FEFF, every `^`-anchored
            # line-1 rule (class_start / func_start / the manifest capture) silently failed
            # -- 58 corpus files (38 livecode `script "Name"`, csharp / powershell / xml / ...).
            declared = resolve_declared_encoding(rel_path, _worker_state["config"].get("SOURCE_ENCODING"))
            source = read_source(full_path_str, declared=declared)
            content_buffer = source.text
            observation["source_encoding"] = source.encoding
            observation["source_decode"] = source.how
        except FileNotFoundError:
            # Fast, zero-overhead disk failure routing.
            observation["status"] = "phantom"
            observation["reason"] = "Phantom file (missing on disk)"
            observation["processing_time"] = time.time() - t_start
            return observation
        except Exception as e:
            observation["reason"] = f"I/O Error: {e!s}"
            observation["processing_time"] = time.time() - t_start
            return observation
        if is_file_profiling:
            phase_times["2_Disk_IO"] = time.perf_counter() - t_io

        filter_res = aperture.is_in_scope(full_path_str, content=content_buffer, has_intent=has_prior)
        if not filter_res["is_in_scope"]:
            observation["status"] = "parser_bypass"
            observation["reason"] = filter_res["reason"]
            observation["processing_time"] = time.time() - t_start
            return observation

        # =========================================================================
        # THE EXECUTION TIMEOUT FAILSAFE (GLOBAL ReDoS Protection)
        # =========================================================================
        import signal
        import sys

        # Check if the operating system is not Windows
        is_posix = sys.platform != "win32"
        fuse_s = file_fuse_seconds(filter_res.get("size_bytes", 0))

        if is_posix:
            signal.signal(signal.SIGALRM, execution_timeout_failsafe)
            signal.alarm(fuse_s)  # the fuse for POSIX systems

        try:
            # Phase 3: Linguistic Detector
            t_detector = time.perf_counter()
            detection_result = detector.inspect(
                full_path_str,
                content_sample=content_buffer,
                has_intent=has_prior,
                intent_vector=intent_vector,
                ext_tally=_worker_state.get("ext_tally", {}),
                census=_worker_state["census"],
            )
            if is_file_profiling:
                phase_times["3_Language_Detector"] = time.perf_counter() - t_detector

            lang_id = detection_result["lang_id"]

            # ---> NEW: STATIC ASSET IDENTIFICATION <---
            is_inert = lang_id in ("plaintext", "markdown", "json", "yaml", "csv")
            is_supported = lang_id in lang_defs or is_inert

            if lang_id in ("undeterminable", "unknown") or not is_supported:
                observation["status"] = "parser_bypass"
                observation["reason"] = f"Unsupported Format (.{lang_id})"
                observation["identity_confidence"] = detection_result.get("intensity", 0.0)
                observation["processing_time"] = time.time() - t_start
                return observation

            # ---> NEW: MINIFICATION / VENDOR DETECTION <---
            is_minified = False
            total_loc = filter_res.get("total_loc", 1)
            size_bytes = filter_res.get("size_bytes", 0)

            if total_loc > 0:
                avg_line_length = size_bytes / total_loc
                if avg_line_length > 800 or (size_bytes > 50000 and total_loc < 15):
                    # #7501: dense hand-written source in a compiled language is not minifier output.
                    is_minified = not is_dense_source(cast(str, content_buffer).splitlines(), rel_path.lower())

            vendor_paths = _worker_state["config"].get("APERTURE_CONFIG", {}).get("VENDOR_MINIFICATION_PATHS", [])
            # #4058: match the vendor markers against the path under the scan root (with a
            # leading "/" so a top-level `vendor/` still matches), not the absolute path:
            # a checkout under `.../vendor/...` would otherwise blank every file it holds.
            safe_path = "/" + rel_path.replace("\\", "/")

            # #4249: the `.min.` filename test reads rel_path too, never the absolute path.
            if re.search(r"\.min\.[a-z]+$", rel_path, re.I) or any(v in safe_path for v in vendor_paths):
                is_minified = True

            # #3188: a large, repetitive preprocessor table skips only the Security Lens (the gate runs that lens
            # over one line per distinct shape first); the detector still runs, so its signals are unchanged.
            fast_scan = (
                None
                if is_minified
                else clean_directive_table_scan(cast(str, content_buffer), lang_id, size_bytes, security)
            )
            fast_lane = fast_scan is not None

            # #3313 step 3: the file's idiom-wrapper facts; stays None for a
            # minified/vendor file, which skips the detector entirely.
            wrapper_facts = None
            if is_minified:
                logger.debug(f"[WORKER-TRACE] MINIFIED/VENDOR DETECTED: {rel_path}. Bypassing structural extraction.")
                logic_data = {"equations": {}, "coding_loc": total_loc, "doc_loc": 0}
                refraction = {
                    "coding_loc": total_loc,
                    "doc_loc": 0,
                    "code_stream": content_buffer,
                    "comment_stream": "",
                }
            else:
                # Phase 4: Lexical Scanning
                t_prism = time.perf_counter()
                refraction = prism.split_streams(content_buffer, lang_id)
                # #2908 Phase 2: a line-number-aligned comment surface for
                # detector.py's positional `is_documented` anchor (D3) --
                # see split_positional_comment_stream's own docstring for
                # why refraction["comment_stream"] can't be reused for this.
                positional_comment_stream = prism.split_positional_comment_stream(content_buffer, lang_id)
                if is_file_profiling:
                    phase_times["4_Lexical_Scan"] = time.perf_counter() - t_prism

                if lang_id not in detector_cache:
                    from gitgalaxy.core.detector import StructuralExtractor as OpticalDetector

                    detector_cache[lang_id] = OpticalDetector(lang_id, lang_defs, parent_logger=logger)

                opt_detector = detector_cache[lang_id]
                if lang_id == "agc_assembly":
                    # #9971: the program whose entry table decides which of this file's labels are routines
                    from gitgalaxy.standards.language_standards.agc_syntax import program_dir, select_program

                    opt_detector.agc_source_dir = program_dir(rel_path)
                    # names the synthetic unit of code no routine owns (`<INTERRUPT_LEAD_INS>`)
                    opt_detector.agc_file_stem = rel_path.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
                    select_program(opt_detector.agc_source_dir, content_buffer)

                if lang_id in ("c", "cpp"):
                    opt_detector._c_source_path = rel_path.replace("\\", "/")

                # --- INJECTED DEBUG TRACE ---
                logger.debug(f"[WORKER-TRACE] >>> ENTERING DETECTOR: {rel_path} (Lang: {lang_id})")

                # Phase 5: Optical Detector
                t_detector_phase = time.perf_counter()
                logic_data = opt_detector.splice(
                    code_stream=refraction["code_stream"],
                    comment_stream=refraction["comment_stream"],
                    confidence=detection_result.get("intensity", 1.0),
                    profile_regex=is_profiling,
                    raw_content=content_buffer,
                    positional_comment_stream=positional_comment_stream,
                )
                if lang_id == "rexx" and not logic_data.get("functions"):
                    # CALL-REXX-017..026: a label-less REXX exec is callable by its file stem.
                    stem = Path(rel_path).stem
                    if stem:
                        n_lines = max(1, content_buffer.count("\n") + 1)
                        logic_data["functions"] = [
                            {
                                "name": stem,
                                "start_line": 1,
                                "end_line": n_lines,
                                "loc": n_lines,
                                "magnitude": 0.0,
                                "mag": 0.0,
                                "impact": 0.0,
                                "is_synthetic_slice": False,
                                "calls_only": False,
                                "calls_out_to": [],
                                "calls_out_qualifiers": {},
                                "reached_by": ENTRY_UNIT,  # #12569: run by its file name
                            }
                        ]
                if is_file_profiling:
                    phase_times["5_Optical_Detector"] = time.perf_counter() - t_detector_phase

                # ---> INJECT THE KNOWLEDGE SHIELD <---
                dir_path = str(Path(rel_path).parent).replace("\\", "/")
                if dir_path == ".":
                    dir_path = "__root__"

                if "metadata" not in logic_data:
                    logic_data["metadata"] = {}
                logic_data["metadata"]["doc_umbrella"] = guidestar.documentation_coverage.get(dir_path, 0.0)

                # #1984: was a bare print() firing on every file of every real
                # scan (and into CI logs). Kept as a trace, gated behind --debug
                # like its neighbours.
                if logger.isEnabledFor(logging.DEBUG):
                    extracted_fn_names = [f["name"] for f in logic_data.get("functions", [])]
                    logger.debug(f"[WORKER-TRACE] extracted functions for {rel_path}: {extracted_fn_names}")

                logger.debug(f"[WORKER-TRACE] <<< EXITING EXTRACTOR: {rel_path}")

                # #3313 step 3: the per-file half of the idiom-wrapper fact channel
                # (short functions / `#define` aliases that could wrap a literal
                # rule, plus unqualified call sites). Additive and contained like
                # the boundary channel: losing it degrades to "no wrapper facts",
                # never fails the file. Nothing here feeds a signal or a score.
                try:
                    wrapper_facts = extract_wrapper_facts(
                        lang_id,
                        lang_defs.get(lang_id, {}),
                        refraction["code_stream"],
                        # Opened in text mode above; mypy reads `f` as the binary
                        # handle an earlier branch of this function bound it to.
                        cast(str, content_buffer),
                        logic_data.get("functions", []),
                        functools.partial(opt_detector._apply_literal_shield, lang_id=lang_id),
                    )
                except Exception:
                    logging.exception("Wrapper-fact extraction failed for language '%s'.", lang_id)

            # --- Phase 5.5: Security Lens (Passive Observers) ---
            t_security = time.perf_counter()
            if "equations" not in logic_data:
                logic_data["equations"] = {}

            # #2978: inert formats (markdown/yaml/json/csv/plaintext) carry no code for
            # detector.py to parse, but they're a common home for embedded credentials
            # (docker-compose, k8s manifests, CI config) that the filename/extension-based
            # CRITICAL-LEAK shunt in aperture.py doesn't catch -- so the lens still runs on
            # them by default. SECURITY_SCAN_INERT_FORMATS is the opt-out for repos where
            # that trades too much doc/config noise (README examples, CI `secrets:` blocks)
            # for the extra coverage.
            scan_inert_security = _worker_state["config"].get("SECURITY_SCAN_INERT_FORMATS", True)
            if not is_inert or scan_inert_security:
                # Handle the new nested dictionary
                # #4548: the behaviour signals read the comment-blanked code stream, and are
                # skipped on prose files (no executable surface); the raw text still feeds the
                # comment-aware ones (dead_code, secrets, hidden unicode, entropy).
                sec_results = (
                    fast_scan
                    if fast_scan is not None
                    else security.scan_content(
                        content_buffer,
                        code_stream=refraction.get("code_stream"),
                        prose=lang_id in ("plaintext", "markdown", "csv"),
                        language=lang_id,
                    )
                )

                # Additive, not an overwrite (#344): detector.py's own coding_analysis()
                # can independently corroborate some of these same "sec_" keys (e.g.
                # sec_tainted_injection, sec_hardcoded_secrets) via its in-segment
                # proximity correlation (two regex hit classes close together, not
                # value-level taint tracking). A plain assignment here would silently discard
                # that contribution the moment security_lens's own scan ran second.
                for sec_key, hit_count in sec_results["counts"].items():
                    mapped_key = f"sec_{sec_key}"
                    logic_data["equations"][mapped_key] = logic_data["equations"].get(mapped_key, 0) + hit_count

                # Pass the snippets into the payload
                logic_data["threat_snippets"] = sec_results["snippets"]
                # (line, column) of each snippet, aligned with it -- SARIF's region (#4548)
                logic_data["threat_sites"] = sec_results.get("sites", {})
                # How many matches there are; the snippets above are only some of them (#12623)
                logic_data["threat_counts"] = sec_results["counts"]

                # Fold security_lens.py's own line positions into the same shared,
                # persisted ledger detector.py's rules already populate (#348).
                # security_lens.py tracks a handful of signals (e.g. db_hooks) that
                # have no detector.py-side equivalent at all -- without this, that
                # position data was computed (security_lens's data-flow taint check
                # was removed, #3101; its positions still feed this ledger) and then
                # simply discarded, leaving post-hoc tools
                # outside detector.py (dev_agent_firewall.py, ai_appsec_sensor.py,
                # #105's future db_hooks correlation) with nothing to correlate
                # against for these signals.
                logic_data.setdefault("threat_locations", {})
                for pos_key, line_numbers in sec_results.get("positions", {}).items():
                    mapped_key = f"sec_{pos_key}"
                    logic_data["threat_locations"].setdefault(mapped_key, []).extend(line_numbers)

                # --- The Active Hemorrhage, reimplemented post-hoc (#348) ---
                # This correlation (secrets near a logging/print sink) used to live
                # in detector.py's coding_analysis(), but its target key,
                # "sec_hardcoded_secrets", is the Passive Security Lens Observer
                # name -- only ever populated by security_lens.py, right above, in
                # THIS phase. It could never run inside detector.py; it needed to
                # move here, where that data (and detector.py's own "telemetry"/
                # "debug_prints" threat_locations) finally coexist.
                threat_locs = logic_data["threat_locations"]
                sinks_present = "telemetry" in threat_locs or "debug_prints" in threat_locs
                if "sec_hardcoded_secrets" in threat_locs and sinks_present:
                    # correlate_against_ledger() takes one sink key; fold telemetry
                    # and debug_prints into one synthetic entry in a throwaway copy
                    # of the ledger, matching detector.py's original "telemetry OR
                    # debug_prints" sink definition.
                    ledger_for_query = dict(threat_locs)
                    ledger_for_query["_active_hemorrhage_sinks"] = sorted(
                        threat_locs.get("telemetry", []) + threat_locs.get("debug_prints", [])
                    )
                    # 5 lines, not detector.py's original 150 CHARS -- this ledger is
                    # line-indexed, not char-offset-indexed, so the radius has to be
                    # re-expressed in the new unit rather than reused as a raw number.
                    _, active_leaks = correlate_against_ledger(
                        ledger_for_query,
                        logic_data.get("functions", []),
                        "sec_hardcoded_secrets",
                        "_active_hemorrhage_sinks",
                        max_distance=5,
                    )
                    if active_leaks:
                        logic_data["equations"]["sec_hardcoded_secrets"] = (
                            logic_data["equations"].get("sec_hardcoded_secrets", 0) + active_leaks * 50
                        )
                        logic_data.setdefault("mitigation_telemetry", {})
                        logic_data["mitigation_telemetry"]["amplified_leaks"] = (
                            logic_data["mitigation_telemetry"].get("amplified_leaks", 0) + active_leaks
                        )

                # --- The DB Injection Funnel (#105) ---
                # A public API route ("api", detector.py-side) that directly
                # invokes a raw DB sink ("sec_db_hooks", security_lens.py-side,
                # folded into threat_locs above) within the SAME function is a
                # deterministically proven injection funnel -- reuses the exact
                # ledger/primitive #348 built for post-hoc correlation instead
                # of #105's original flat-radius proposal. correlate_against_
                # ledger()'s same-function scoping does the real precision
                # work here; max_distance=5 mirrors the Active Hemorrhage's own
                # char->line conversion just above (150 chars -> 5 lines,
                # applied here to #105's originally-proposed 100-char radius)
                # and exists only to guard against sprawling functions.
                if "api" in threat_locs and "sec_db_hooks" in threat_locs:
                    _, amplified_sql_injection = correlate_against_ledger(
                        threat_locs,
                        logic_data.get("functions", []),
                        "api",
                        "sec_db_hooks",
                        max_distance=5,
                    )
                    if amplified_sql_injection:
                        logic_data["equations"]["sec_amplified_sql_injection"] = (
                            logic_data["equations"].get("sec_amplified_sql_injection", 0) + amplified_sql_injection
                        )
                        logic_data.setdefault("mitigation_telemetry", {})
                        # gitgalaxy#3018: the audit report surfaces this key title-cased,
                        # so "amplified_sql_injection" printed "Amplified Sql Injection"
                        # per file -- the same overclaim the DB column was renamed for.
                        # This correlation proves CO-LOCATION (a public api within ~10
                        # lines of a DB sink, same function), never a data-flow path.
                        logic_data["mitigation_telemetry"]["api_near_db_sink"] = (
                            logic_data["mitigation_telemetry"].get("api_near_db_sink", 0) + amplified_sql_injection
                        )

            # #4918: unpinned dependency installs in pipeline files. Pipeline config is YAML, so this runs on
            # the yaml language, plus (#4944) Dockerfiles and shell scripts; it rides the same ledger
            # (equations / threat_snippets / threat_locations) and surfaces in SARIF as GG-SAST-UNPINNED_INSTALL. Skipped under the same
            # SECURITY_SCAN_INERT_FORMATS opt-out as the lens above.
            if lang_id in ("yaml", "dockerfile", "shell") and scan_inert_security:
                pin_results = scan_pipeline(content_buffer, lang_id, rel_path)
                if pin_results["counts"][UNPINNED_INSTALL]:
                    logic_data["equations"][f"sec_{UNPINNED_INSTALL}"] = pin_results["counts"][UNPINNED_INSTALL]
                    logic_data.setdefault("threat_snippets", {}).update(pin_results["snippets"])
                    logic_data.setdefault("threat_locations", {})[f"sec_{UNPINNED_INSTALL}"] = pin_results["positions"][
                        UNPINNED_INSTALL
                    ]

            if is_file_profiling:
                phase_times["5.5_Security_Lens"] = time.perf_counter() - t_security
            # ----------------------------------------------------

            # Phase 6: Raw Imports & Named Tokens
            t_imports = time.perf_counter()
            raw_imports = set()
            import_libraries: dict[str, list[str]] = {}  # #4265: COPY ... IN|OF library-names
            named_tokens = set()  # <--- NEW: Initialize token tracker
            # #3660: top-level names the file declares beyond its functions and
            # classes (Kotlin properties), for declaration-import resolution.
            declared_names: set[str] = set()
            # #3200/#3201/#3246/#3211-followup: named mainframe boundary facts,
            # empty for every language that does not declare `boundary_extraction`.
            call_sites: list = []
            dataset_bindings: list = []
            record_layouts: list = []
            section_copies: list = []  # #4457: section-level COPY ... REPLACING (cobol)
            transaction_defs: list = []
            sql_tables: list = []  # #3344: DB2 DECLARE TABLE / DCLGEN columns
            sql_statements: list = []  # #3446: embedded SQL statements -> table access
            screen_fields: list = []  # #3347: BMS map field layouts
            csd_resources: list = []  # #3356: every CSD DEFINE record (csd deck / DFHCSDUP JCL)
            cics_resources: list = []  # #3351-#3354: CICS FILE/MAP/QUEUE/CONTAINER/CHANNEL ops
            cics_tasks: list = []  # #3449: CICS task control (RUN/START/FETCH/RETRIEVE/DELAY/ENQ)
            job_submits: list = []  # #3448: embedded JCL cards (cobol) / INTRDR DDs (jcl)
            mq_calls: list = []  # #3447: IBM MQ calls (cobol)
            uow_handlers: list = []  # #3453: commit/rollback points, handlers, RESP checks (cobol)
            file_control: list = []  # #3455: FILE-CONTROL SELECT organisation / access / keys (cobol)
            vsam_defines: list = []  # #3455: IDCAMS DEFINE CLUSTER / AIX / PATH (jcl)
            job_flow: list = []  # #3451: JCL job / step / DD-disposition flow (jcl)
            entry_points: list = []  # #3454: PROCEDURE DIVISION / ENTRY USING params (cobol)
            dli_calls: list = []  # #3450: IMS DL/I calls (cobol)
            ims_gen: list = []  # #3477: IMS PSB / DBD macros (hlasm), IMS region steps (jcl)
            data_moves: list = []  # #3452: MOVE / COMPUTE / STRING ... source -> target pairs (cobol)
            web_services: list = []  # #3496: web-services assistant steps (jcl)
            special_names: list = []  # #3820: SPECIAL-NAMES CURRENCY / DECIMAL-POINT (cobol)
            compiler_options: list = []  # #3828: CBL / PROCESS card options (cobol)
            scarcity_bounds: list = []  # #11519: scarcity bounds (by `scarcity_bounds_dialect`)
            temporal_verbs: list = []  # #11521: language-neutral temporal verbs (cics, jcl, go)
            dispatch_role_sites: list = []  # #11520: guest/host/delegated evidence sites
            wait_sites: list = []  # #12650: calls that wait on a network, a process or a queue

            # 1. Extract raw file dependencies. An inert (static-asset) language
            # normally skips this whole phase, but one that explicitly DECLARES
            # `_dependency_capture` has opted its references into the DAG (#2638:
            # markdown's relative links are dependencies -- popularity and
            # orphaned-docs detection). The other inert skips (security lens,
            # named tokens, popularity census) stay skipped.
            #
            # #3600: a code file's imports are read from the CODE STREAM -- comments
            # and Python docstrings removed, string literals (most import paths)
            # kept -- so an example in a `///` doc comment, a commented-out import or
            # a docstring's usage block is never an edge. An inert format keeps its
            # raw text: its references ARE its content (markdown links).
            import_regex = lang_defs.get(lang_id, {}).get("rules", {}).get("_dependency_capture")
            if import_regex:
                try:
                    use_raw_imports = is_inert or bool(lang_defs.get(lang_id, {}).get("import_capture_raw"))
                    import_source = content_buffer if use_raw_imports else refraction.get("code_stream", content_buffer)
                    if lang_id in _NAMESPACE_IMPORT_LANGS:  # #10124: JS / TS import text in a literal is no import
                        import_source = blank_import_text(cast(str, import_source))
                    if rel_path.lower().endswith(lang_defs.get(lang_id, {}).get("import_literate_extensions", ())):
                        import_source = unlit_haskell(cast(str, import_source))
                    raw_imports.update(
                        extract_raw_imports(import_regex, cast(str, import_source), lang_defs.get(lang_id, {}))
                    )
                    if lang_defs.get(lang_id, {}).get("imports_follow_reference_directives"):
                        raw_imports.update(reference_directive_tokens(content_buffer))
                    if lang_defs.get(lang_id, {}).get("imports_follow_requires_directives"):
                        raw_imports.update(requires_directive_tokens(content_buffer))
                    if lang_defs.get(lang_id, {}).get("imports_follow_rexx_include"):
                        raw_imports.update(
                            m.group(1)
                            for m in re.finditer(
                                r"(?i)/\*[ \t]*%INCLUDE[ \t]+([A-Z@#$][\w@#$]{0,63})\b",
                                cast(str, refraction.get("comment_stream", "")),
                            )
                        )
                    if lang_defs.get(lang_id, {}).get("import_library_qualifier"):
                        import_libraries = extract_import_libraries(import_regex, cast(str, import_source))
                except Exception:
                    logging.exception("Import extraction failed for language '%s'.", lang_id)

            namespace_imports: dict[str, str] = {}
            if not is_inert:
                try:
                    namespace_imports = extract_namespace_imports(
                        refraction.get("code_stream", content_buffer), lang_id
                    )
                except Exception:
                    logging.exception("Namespace import extraction failed for language '%s'.", lang_id)
                # #3660: a language's `_declaration_capture` (group 1: the name) over
                # the code stream, so a commented-out declaration is never indexed.
                declaration_regex = lang_defs.get(lang_id, {}).get("rules", {}).get("_declaration_capture")
                if declaration_regex:
                    try:
                        declared_names.update(
                            m.group(1)
                            for m in declaration_regex.finditer(refraction.get("code_stream", content_buffer))
                            if m.group(1)
                        )
                    except Exception:
                        logging.exception("Declaration extraction failed for language '%s'.", lang_id)

                if lang_defs.get(lang_id, {}).get("imports_follow_macro_includes"):
                    declared_names.update(macro_include_facts(refraction.get("code_stream", content_buffer)))

                if lang_defs.get(lang_id, {}).get("imports_follow_submodules"):
                    declared_names.update(submodule_declarations(refraction.get("code_stream", content_buffer)))

                # #10715: the file's `package` / `namespace` header. A file with several (PHP namespace
                # blocks) records none: nothing says which block holds which declaration.
                header_regex = lang_defs.get(lang_id, {}).get("package_header_capture")
                if header_regex:
                    headers = header_regex.findall(refraction.get("code_stream", content_buffer))
                    if len(headers) == 1 and headers[0]:
                        quote = lang_defs.get(lang_id, {}).get("import_name_quote")
                        header = headers[0].replace(quote, "") if quote else headers[0]
                        declared_names.add(PACKAGE_HEADER_PREFIX + header)

                # #10126: a Scheme library is named by its declaration, whatever the file is called.
                if lang_defs.get(lang_id, {}).get("imports_follow_scheme_forms"):
                    try:
                        declared_names.update(scheme_declared_libraries(refraction.get("code_stream", content_buffer)))
                    except Exception:
                        logging.exception("Library declaration extraction failed for language '%s'.", lang_id)

                # 2. Extract Named Tokens dynamically via Language Standards
                named_token_regex = lang_defs.get(lang_id, {}).get("rules", {}).get("_named_token_capture")
                if named_token_regex:
                    try:
                        for match in named_token_regex.finditer(content_buffer):
                            extracted_group = next((g for g in match.groups() if g), None)
                            if extracted_group:
                                # Split by comma and strip 'as' aliases to isolate the pure token
                                for token in extracted_group.split(","):
                                    clean_token = re.split(r"(?<!\s)\s+as\s+", token)[0].strip()
                                    if clean_token:
                                        named_tokens.add(clean_token)
                    except Exception:
                        logging.exception("Named token extraction failed for language '%s'.", lang_id)

            # 3. #3200/#3201: the named mainframe boundary channel. A language
            # opts in with a top-level `boundary_extraction` declaration (cobol,
            # jcl). TOP LEVEL, not `rules`: language_lens.py re.compile()s every
            # string value inside `rules`, so a helper key put there arrives here
            # as a Pattern and silently extracts nothing (#2806).
            # Unlike raw_imports above this reads the CODE STREAM,
            # not `content_buffer`: a `CALL` in a comment or a `//* EXEC PGM=`
            # banner must not produce a call edge, and the code stream is the
            # only view with comments already removed. Failure is contained the
            # same way the two extractors above contain theirs -- boundary facts
            # are additive, so losing them degrades the DB to its pre-#3200
            # state rather than failing the file.
            boundary_dialect = lang_defs.get(lang_id, {}).get("boundary_extraction")
            if boundary_dialect:
                try:
                    boundary = extract_boundary(boundary_dialect, refraction["code_stream"])
                    call_sites = boundary["calls"]
                    dataset_bindings = boundary["datasets"]
                    # #3246: the DATA DIVISION item tree + FD record layouts, read
                    # with a default so a dialect that predates the channel (or
                    # carries no records, like JCL) is not a missing-key error.
                    record_layouts = boundary.get("records", [])
                    section_copies = boundary.get("section_copies", [])  # #4457
                    # #3211-followup: CSD transaction definitions (csd deck, or a
                    # DFHCSDUP deck inline in JCL), same default-read discipline.
                    transaction_defs = boundary.get("transactions", [])
                    # #3344: DB2 `EXEC SQL DECLARE ... TABLE` columns (cobol/pli
                    # only), same default-read discipline.
                    sql_tables = boundary.get("sql_tables", [])
                    # #3446: embedded SQL statements (cobol/pli only).
                    sql_statements = boundary.get("sql_statements", [])
                    # #3347: BMS mapset -> map -> field layouts (bms only).
                    screen_fields = boundary.get("screen_fields", [])
                    # #3356: CSD resource definitions (csd, or DFHCSDUP inline in jcl).
                    csd_resources = boundary.get("csd_resources", [])
                    # #3351-#3354: EXEC CICS resource operations (cobol/pli only).
                    cics_resources = boundary.get("cics_resources", [])
                    # #3449: CICS task control (cobol/pli only).
                    cics_tasks = boundary.get("cics_tasks", [])
                    # #3448: job submission evidence (cobol JCL-card literals, jcl INTRDR DDs).
                    job_submits = boundary.get("job_submits", [])
                    # #3447: IBM MQ calls (cobol only).
                    mq_calls = boundary.get("mq_calls", [])
                    # #3453: units of work and error handling (cobol only).
                    uow_handlers = boundary.get("uow_handlers", [])
                    # #3455: file definitions (cobol SELECTs, jcl IDCAMS defines).
                    file_control = boundary.get("file_control", [])
                    vsam_defines = boundary.get("vsam_defines", [])
                    # #3451: JCL job flow (jcl only).
                    job_flow = boundary.get("job_flow", [])
                    # #3454: program entry points (cobol; pli external procedures, #3720).
                    entry_points = boundary.get("entry_points", [])
                    # #3450: IMS DL/I calls (cobol only).
                    dli_calls = boundary.get("dli_calls", [])
                    # #3477: IMS PSB / DBD macros and region steps.
                    ims_gen = boundary.get("ims_gen", [])
                    # #3452: field-level data movement (cobol only).
                    data_moves = boundary.get("data_moves", [])
                    # #3820: SPECIAL-NAMES currency strings / decimal point (cobol only).
                    special_names = boundary.get("special_names", [])
                    # #3828: CBL / PROCESS compiler options (cobol only).
                    compiler_options = boundary.get("compiler_options", [])
                    # #3496: web-services assistant steps (jcl only).
                    web_services = boundary.get("web_services", [])
                except Exception:
                    logging.exception("Boundary extraction failed for language '%s'.", lang_id)

            # #11519: scarcity bounds channel (pools, queues, timeouts, retries, iterations, intervals).
            # Opt-in via top-level `scarcity_bounds_dialect` (never in `rules`, #2806).
            scarcity_dialect = lang_defs.get(lang_id, {}).get("scarcity_bounds_dialect")
            if scarcity_dialect:
                try:
                    scarcity_bounds = extract_scarcity_bounds(scarcity_dialect, refraction["code_stream"])
                except Exception:
                    logging.exception("Scarcity bounds extraction failed for language '%s'.", lang_id)

            # #11521: language-neutral temporal verbs (defer, await_event, serialise, spawn_detached,
            # collect, cancel, step_guard). Mapped losslessly from CICS/JCL rows; non-mainframe
            # languages opt in via top-level `temporal_verbs_dialect` (never in `rules`, #2806).
            if cics_tasks:
                temporal_verbs.extend(map_cics_tasks_to_temporal_verbs(cics_tasks))
            if job_flow:
                temporal_verbs.extend(map_job_flow_to_temporal_verbs(job_flow))
            temporal_dialect = lang_defs.get(lang_id, {}).get("temporal_verbs_dialect")
            if temporal_dialect:
                try:
                    temporal_verbs.extend(extract_temporal_verbs(temporal_dialect, refraction["code_stream"]))
                except Exception:
                    logging.exception("Temporal verbs extraction failed for language '%s'.", lang_id)
            if len(temporal_verbs) > 1:
                temporal_verbs.sort(key=lambda r: int(r.get("line", 0) or 0))

            # #11522: intra-function lock-scope extraction (only runs on functions with sync_locks > 0).
            if not is_inert and logic_data.get("functions"):
                try:
                    annotate_function_lock_scopes(
                        lang_id,
                        refraction["code_stream"],
                        logic_data["functions"],
                        rules=lang_defs.get(lang_id, {}).get("rules"),
                    )
                except Exception:
                    logging.exception("Lock scope annotation failed for language '%s'.", lang_id)

            # #11523: per-function deadline parameter & forwarding extraction (Go, Python).
            if not is_inert and logic_data.get("functions"):
                try:
                    annotate_function_deadlines(
                        lang_id,
                        refraction["code_stream"],
                        logic_data["functions"],
                        rules=lang_defs.get(lang_id, {}).get("rules"),
                    )
                except Exception:
                    logging.exception("Deadline propagation annotation failed for language '%s'.", lang_id)

            # #12650: which Python and Go calls wait, on what, and what limits the wait.
            if not is_inert:
                try:
                    wait_sites = extract_wait_sites(lang_id, refraction["code_stream"])
                except Exception:
                    logging.exception("Wait site extraction failed for language '%s'.", lang_id)

            # #11520: guest-or-host dispatch role evidence sites across code languages.
            if not is_inert:
                try:
                    dispatch_role_sites = extract_dispatch_role_sites(lang_id, refraction["code_stream"])
                except Exception:
                    logging.exception("Dispatch role extraction failed for language '%s'.", lang_id)

            if is_file_profiling:
                phase_times["6_Import_Regex"] = time.perf_counter() - t_imports

            # Phase 7: Tokenization & Census
            t_token = time.perf_counter()
            popularity_hits = set()
            if not is_inert:
                popularity_hits = set(tokenizer.findall(refraction["code_stream"])) & census
            t_end = time.perf_counter()
            if is_file_profiling:
                phase_times["7_Token_Intersection"] = t_end - t_token

            # Append the new blind-spot telemetry to the regex output
            if is_profiling and not is_inert:
                logic_data["regex_telemetry"] = logic_data.get("regex_telemetry", {})
                logic_data["regex_telemetry"][f"{lang_id}::Worker_Imports"] = t_token - t_imports
                logic_data["regex_telemetry"][f"{lang_id}::Worker_Popularity_Tokens"] = t_end - t_token

        except (TimeoutError, RegexFuseTimeout):
            logger.warning(f"TIMEOUT FAILSAFE: '{rel_path}' exceeded {fuse_s}s. Relegating to Unparsable Artifacts.")
            observation["status"] = "parser_bypass"
            observation["reason"] = "Unparsable (Structural Saturation / Global Regex Timeout)"
            observation["size_bytes"] = filter_res.get("size_bytes", 0)
            observation["identity_confidence"] = detection_result.get("intensity", 0.0)
            observation["processing_time"] = time.time() - t_start
            observation["cpu_time"] = time.thread_time() - c_start
            return observation
        finally:
            # IMPORTANT: Clear the timeout failsafe immediately upon success!
            if is_posix:
                signal.alarm(0)
        # =========================================================================

        data_payload = {
            "path": rel_path,
            "stem": Path(rel_path).stem.lower(),
            "lang_id": lang_id,
            "is_minified": is_minified,
            **({"fast_lane": "directive_table"} if fast_lane else {}),
            "lock_tier": detection_result.get("lock_tier", 4),
            "intensity": detection_result.get("intensity", 0.0),
            "source_proof": detection_result.get("source_proof", "Discovery"),
            "size_bytes": filter_res.get("size_bytes", 0),
            "total_loc": filter_res.get("total_loc", 0),
            "prior_lock": has_prior,
            "coding_loc": refraction["coding_loc"],
            "doc_loc": refraction["doc_loc"],
            "mitigations": refraction.get("mitigations", []),  # <--- THE FIX: Route the suppressions
            "raw_imports": sorted(raw_imports),
            "named_tokens": sorted(named_tokens),
            "declared_names": sorted(declared_names),
            "namespace_imports": namespace_imports,
            "import_libraries": import_libraries,  # #4265
            # #3813: how the file's bytes became text -- the codec, and whether it was certain
            # (bom / utf-8 / utf-16-heuristic / declared) or a legacy guess (cp1252 / latin-1).
            "source_encoding": source.encoding,
            "source_decode": source.how,
            # #3878: a guessed file that decodes strictly as a CJK code page (the report says so).
            **({"cjk_candidates": list(source.cjk_candidates)} if source.cjk_candidates else {}),
            # #8412: a guessed file whose bytes read as raw EBCDIC and no code page was declared.
            **({"ebcdic_undeclared": True} if source.ebcdic_undeclared else {}),
            # #3200/#3201/#3246/#3211-followup: already deterministically ordered by the extractor.
            "call_sites": call_sites,
            "dataset_bindings": dataset_bindings,
            "record_layouts": record_layouts,
            "section_copies": section_copies,  # #4457 -> copy_statement_data
            # #3211-followup: CSD transaction definitions, resolved to programs
            # cross-file at aggregation (resolve_transactions).
            "transaction_defs": transaction_defs,
            # #3313 step 3: raw wrapper facts, resolved repo-wide at aggregation
            # (resolve_wrappers). Persisted on file_data so a delta scan's
            # unchanged files still take part in the resolution.
            "wrapper_facts": wrapper_facts,
            # #3344: DB2 DECLARE TABLE / DCLGEN columns -> sql_table_data.
            "sql_tables": sql_tables,
            # #3446: embedded SQL statements -> sql_statement_data.
            "sql_statements": sql_statements,
            # #3347: BMS screen-field layouts, a per-file fact (screen_field_data).
            "screen_fields": screen_fields,
            # #3356: CSD resource definitions -> csd_resource_data.
            "csd_resources": csd_resources,
            # #3351-#3354: CICS resource operations -> cics_resource_data.
            "cics_resources": cics_resources,
            # #3449: CICS task control -> cics_task_data.
            "cics_tasks": cics_tasks,
            # #3448: job submission evidence -> job_submit_data.
            "job_submits": job_submits,
            # #3447: IBM MQ calls -> mq_call_data.
            "mq_calls": mq_calls,
            # #3453: units of work and error handling -> uow_handler_data.
            "uow_handlers": uow_handlers,
            # #3455: file definitions -> file_control_data / vsam_define_data.
            "file_control": file_control,
            "vsam_defines": vsam_defines,
            # #3451: JCL job flow -> job_flow_data.
            "job_flow": job_flow,
            # #3454: program entry points -> entry_point_data.
            "entry_points": entry_points,
            # #3450: IMS DL/I calls -> dli_call_data.
            "dli_calls": dli_calls,
            # #3477: IMS PSB / DBD macros and region steps -> ims_gen_data.
            "ims_gen": ims_gen,
            # #3452: field-level data movement -> data_move_data.
            "data_moves": data_moves,
            # #3496: web / API services -> web_service_data.
            "web_services": web_services,
            # #3820: SPECIAL-NAMES currency / decimal point -> special_names_data.
            "special_names": special_names,
            # #3828: CBL / PROCESS compiler options -> compiler_options_data.
            "compiler_options": compiler_options,
            # #11519: scarcity bounds -> scarcity_bound_data.
            "scarcity_bounds": scarcity_bounds,
            # #11521: language-neutral temporal verbs -> temporal_verb_data.
            "temporal_verbs": temporal_verbs,
            # #11520: guest/host/delegated evidence sites -> dispatch_role_data.
            "dispatch_role_sites": dispatch_role_sites,
            # #12650: wait sites -> wait_site_data.
            "wait_sites": wait_sites,
            "popularity_hits": popularity_hits,
            # in memory only: `_redact_outputs` takes it out before anything is written
            "secret_values": find_secrets(cast(str, content_buffer), lang_id),
            "regex_telemetry": (logic_data.pop("regex_telemetry", {}) if is_profiling else {}),
        }

        data_payload.update(logic_data)
        data_payload["control_flow_ratio"] = logic_data.get("total_control_flow_ratio", 0.0)
        data_payload["file_impact"] = logic_data.get("sum_fxn_impact", 0.0)

        observation.update(
            {
                "status": "success",
                "reason": None,
                "data": data_payload,
                "phase_times": phase_times if is_file_profiling else {},
            }
        )

    except Exception as e:
        observation["status"] = "anomaly"
        observation["reason"] = f"Hardware failure: {e!s}"

    # ---> RECORD THE FINAL TIME <---
    total_time = time.time() - t_start
    observation["processing_time"] = total_time
    observation["cpu_time"] = time.thread_time() - c_start

    # ---> NEW: REAL-TIME SLOW FILE ALERT <---
    if total_time > 10.0:
        logger.warning(f"🐌 SLOW PARSE DETECTED: '{rel_path}' took {total_time:.2f} seconds.")

    return observation


# ==============================================================================
# GitGalaxy Phase 3: Pipeline Orchestrator
# Bayesian Optics & Parser Bypasses
# ==============================================================================


class Orchestrator:
    """
    Orchestrator Core: The GitGalaxy Central Processing Core.
    This class operates as the Hub in GitGalaxy's Hub-and-Spoke architecture. It is strictly
    a traffic cop—it delegates all heavy lifting to specialized computational engines.

    Information Flow:
    1. Pre-Flight (Phase 0): The root path is scanned to build a 'Census' of tracked files,
       consulting Git/OS boundaries, .gitattributes, and dynamic micro-mass limits.
    2. Parallel Extraction (Phase 1): Bypasses the GIL by spawning isolated worker processes.
       Workers perform the heavy Structural Signature and token extraction and filter out Static Assets.
    3. Structural Impact Analysis (Phases 2-4): Returns extracted features to the main thread. Maps out
       DAGs (Directed Acyclic Graphs) and converts token frequencies into actionable metrics. Note:
       risk exposures are calculated metrics from the raw Structural Signatures, not the hits themselves.
    4. Threat Inference (Phases 5-10): Resolves transitive dependency counts and applies the import policy gate
       (AppSec/Import Policy Gate) to hunt behavioral anomalies.
    5. Output Routing (Phases 11-12): Transforms the global RAM state into columnar
       JSON payloads, native SQLite bases, and LLM-ready markdown artifacts.
    """

    def __init__(
        self,
        target_input: str | Path,
        config: dict[str, Any],
        version: str = "latest",
    ):
        self.config = config
        self.version = version
        self.temp_dir: str | None = None
        self.root = self._prepare_target(target_input)
        self.single_file_target = None
        if self.root.is_file():
            self.single_file_target = self.root.name
            self.root = self.root.parent

        lang_defs = config.get("LANGUAGE_DEFINITIONS", {})
        aperture_cfg = config.get("APERTURE_CONFIG", {})
        priority_whitelist = config.get("PRIORITY_WHITELIST", [])

        # ==============================================================================
        # CORE SENSOR SUBMODULES (The Spokes)
        # ==============================================================================
        # Perimeter shield rejecting unreadable/binary matter before deep scanning
        self.filter = ApertureFilter(self.root, lang_defs, aperture_cfg, parent_logger=logger)

        # Bayesian prior injector (evaluates intent via Manifests, Readmes, .gitattributes)
        self.guidestar = GuideStarLens(
            self.root, priority_whitelist, parent_logger=logger, guidestar_config=config.get("GUIDESTAR_CONFIG")
        )

        # Temporal engine extracting Git volatility, churn velocity, and ownership entropy
        self.chronometer = Chronometer(self.root, parent_logger=logger, resolved_config=config)
        self.spatial_mapper = SpatialMapper(parent_logger=logger)

        # The primary heuristic math engine converting raw Structural Signatures to risk exposure vectors
        self.processor = SignalProcessor(aperture_config=config, parent_logger=logger)

        # Third-Gate gatekeeper identifying and dropping un-parseable data dumps.
        # lang_defs MUST be passed: without it the auditor's per-language loop treats
        # every language as inert (see StatisticalAuditor.audit's Dynamic Auditability
        # Check) and its data-dump / packed-payload / MAD floors never run (#2325).
        self.auditor = StatisticalAuditor(parent_logger=logger, lang_defs=lang_defs)

        # Constructs the physical import DAG and calculates PageRank/Downstream Exposure
        self.network_sensor = NetworkRiskSensor(parent_logger=logger)
        # #3665: lets the resolver see that two candidate paths are one file (a symlink).
        self.network_sensor.root = str(self.root if self.root.is_dir() else self.root.parent)
        # #4265: the estate's declared COPY libraries (--copy-libraries), None for the default resolver.
        self.network_sensor.copy_libraries = config.get("COPY_LIBRARIES")

        # ==============================================================================
        # THE EXIT STRATEGY (Recorders & Payload Generation)
        # ==============================================================================
        # GPU Recorder: Performs destructive columnar pivot for WebGL consumption
        self.gpu_recorder = GPURecorder(version=self.version, parent_logger=logger)
        # Audit Recorder: Emits human-readable forensic traceability reports
        self.audit_recorder = AuditRecorder(parent_logger=logger)
        # LLM Recorder: Generates token-compressed RAG context text for AI Agents
        # #3111: the recorder needs the scan config to know which optional
        # vectors were measured, so it can omit the rest rather than print 0.0.
        self.llm_recorder = LLMRecorder(parent_logger=logger, scan_config=config)
        # DB Recorder: Archives relational tables natively to SQLite3
        self.db_recorder = RecordKeeper(parent_logger=logger)
        # SARIF Recorder: Exports industry-standard JSON for enterprise security dashboards
        self.sarif_recorder = SarifRecorder(version=self.version, parent_logger=logger)
        # SBOM Recorder: Produces mathematically verified CycloneDX manifests
        # --- DEPENDENCY AUDIT CACHE WIRING (PR C of the overhaul) ---
        # The cache only matters on runs where the SBOM audit actually
        # executes (default runs and --sbom-only). Under other exclusive
        # modes SbomRecorder is never invoked, so an idle cache handle is
        # harmless — but we skip even opening it there to avoid touching
        # the file on runs that will never use it.
        self.dependency_cache = None
        _exclusive_no_sbom = (
            config.get("LLM_ONLY")
            or config.get("GPU_ONLY")
            or config.get("AUDIT_ONLY")
            or config.get("DB_ONLY")
            or config.get("SARIF_ONLY")
        ) and not config.get("SBOM_ONLY")

        if not config.get("NO_DEPENDENCY_CACHE") and not _exclusive_no_sbom:
            from gitgalaxy.security.dependency_audit_cache import DependencyAuditCache

            cache_path = config.get("DEPENDENCY_CACHE_PATH")
            if not cache_path:
                cache_path = str(self.root / ".gitgalaxy" / "dependency_cache.db")

            try:
                _cache_existed = Path(cache_path).exists()
                self.dependency_cache = DependencyAuditCache(cache_path, parent_logger=logger)
                if _cache_existed:
                    logger.info(f"🗂️ Dependency audit cache loaded: {cache_path}")
                else:
                    logger.warning(
                        f"🗂️ No dependency audit baseline found — created new cache at {cache_path}. "
                        "This run verifies dependencies incrementally; coverage accumulates across runs. "
                        "Use --full-dependency-scan to build a complete baseline in one pass. "
                        "(Recommend adding .gitgalaxy/ to your .gitignore.)"
                    )
            except OSError as e:
                logger.warning(
                    f"🗂️ Could not open dependency audit cache at {cache_path} ({e}). "
                    "Falling back to legacy capped-sampling SBOM audit for this run."
                )
                self.dependency_cache = None

        _budget = None if config.get("FULL_DEPENDENCY_SCAN") else config.get("DEPENDENCY_SCAN_BUDGET", 25)

        self.sbom_recorder = SbomRecorder(
            version=self.version,
            parent_logger=logger,
            dependency_cache=self.dependency_cache,
            fresh_scan_budget=_budget,
        )

        # Pattern-based security lens (regex signatures; no sandboxed execution)
        self.security_analyzer = SecurityLens()

        # Transitive dependency counts and the manual shadow-patch hint (#8430: no model)
        self.model_auditor = SecurityAuditor(parent_logger=logger)
        # --------------------------------------------------

        # ==============================================================================
        # GLOBAL STATE ARRAYS
        # Shared memory constructs used to aggregate worker output and manage state
        # ==============================================================================
        self.census: set[str] = set()
        self.stem_map: dict[str, str] = {}
        # #3815: stored path (NFC) -> the on-disk relative path, for the files whose
        # on-disk name is NOT already NFC (an NFD checkout). Every other file opens
        # by its stored path; see gitgalaxy/core/unicode_paths.py.
        self.disk_paths: dict[str, str] = {}
        # #3175: physical byte size per valid file, captured for free during the
        # Phase 0 walk and used only to dispatch the worker pool largest-first (LPT
        # scheduling) so one mega-file cannot land in the tail and stall the pool.
        # Purely a scheduling hint -- output order is re-anchored to path order after
        # the pool drains (see the ram_cache re-sort in _extract_features_parallel).
        self.file_size_map: dict[str, int] = {}
        self.ram_cache: dict[str, dict[str, Any]] = {}
        self.parsed_files: list[dict[str, Any]] = []
        # #3200/#3201: the resolved mainframe call sites and the 'call'/'exec'
        # edges aggregated from them. Empty for a repository with no mainframe
        # source, and on any path that never reaches the resolver.
        self.call_sites: list[dict[str, Any]] = []
        self.invocation_edges: list[dict[str, Any]] = []
        self.invocation_ambiguities: list[dict[str, Any]] = []  # #4419
        # #3313 step 3: resolved idiom wrappers (wrapper_resolver.resolve_wrappers).
        self.wrappers: list[dict[str, Any]] = []
        self.transactions: list[dict[str, Any]] = []  # #3211-followup: CICS transaction map
        # #3328: every calls_out_to name linked to its definition (call_resolver)
        # and the per-step counts.
        self.fcall_sites: list[dict[str, Any]] = []
        self.fcall_stats: dict[str, Any] = {}
        self.unparsable_files: list[dict[str, Any]] = []
        self.skipped_folders: list[str] = []  # not read at all, so none of their files is in the list above (#12622)
        self.gate_manifests: set[str] = set()  # manifests the Import Policy Gate reads, scanned or not
        self.anomalies: list[dict[str, str]] = []
        self.popularity_scores: dict[str, int] = {}
        self.ext_tally: dict[str, int] = {}
        self.git_tracked_files: set[str] = set()

        # ---> NEW: NEIGHBORHOOD MICRO-MASS QUOTA STATE <---
        # Prevents high-density utility directories (like icons/ or config blocks)
        # from overloading localized physical mass calculations.
        self.MICRO_MASS_BYTES = 50
        self.MICRO_MASS_GRACE_LIMIT = 15
        self.neighborhood_tracker: defaultdict[str, int] = defaultdict(int)
        # Extensions exempt from the quota: real files that are legitimately tiny AND
        # legitimately come in directories with many of them -- COBOL copybooks/JCL job
        # files, and (2026-08-30, sqlite tri-comparison validation) SQL DDL/DML. Confirmed
        # case: Prisma's typed-SQL convention (one bare query per file, language-crucible's
        # prisma_typed_sql/) puts 16 real, distinct queries at 42-49 bytes each in one
        # directory -- the 16th (past MICRO_MASS_GRACE_LIMIT) was silently dropped from
        # file_data with no trace but an Excluded Artifacts line, never reaching prism/
        # detector at all (#2512).
        # PL/I %INCLUDE members (#2502) are the copybook shape: navikt/DSF keeps 1,473
        # of them in one src/ directory, many a single short DECLARE.
        # DB2 DCLGEN members (`.dcl`, #3365) are copybook-shaped too.
        self.MICRO_MASS_EXEMPT_EXTENSIONS = frozenset(
            {".cpy", ".cbl", ".cob", ".jcl", ".sql", ".ddl", ".dml", ".pli", ".pl1", ".plinc", ".dcl"}
        )

        self.splicing_telemetry = {
            "top_slowest": [],
            "regex_totals": defaultdict(float),
            "files_sampled": 0,
            "regex_limit_reached": False,
        }

        self.file_speed_telemetry = {
            "phase_totals": defaultdict(float),
            "file_count": 0,
        }

    def _run_ecosystem_audits(self, repository_graph: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
        """Phase 10, shared by the full and the delta scan: X-Ray, API Mapper and the Import Policy Gate.
        A delta that skipped it recorded 0 for audit_binary_anomalies / audit_unknown_packages / audit_shadow_apis.
        Returns the audits and the manifest paths they were built from (the SBOM recorder reads the same list)."""
        # NEW:
        # 1. Gather all manifests instantly using the Phase 0 stem_map (Zero Disk Walk)
        # Union of GuideStar's language-intent signals (Makefile, pyproject.toml,
        # etc. -- files with no parseable dependency list, used only for its own
        # Bayesian intent inference) with SUPPORTED_MANIFEST_FILENAMES, the
        # canonical set UniversalManifestSlicer can actually parse. Without this
        # union, ecosystems MANIFEST_MAP doesn't track (composer.json,
        # requirements.txt) silently never reach the SBOM whenever any other
        # manifest is also present in the repo.
        from gitgalaxy.security.manifest_parser import (
            SUPPORTED_MANIFEST_FILENAMES,
            SUPPORTED_MANIFEST_SUFFIXES,
            ManifestParser,
        )

        guidestar_config = self.config.get("GUIDESTAR_CONFIG", {})
        target_manifests = set(guidestar_config.get("MANIFEST_MAP", {}).keys()) | set(SUPPORTED_MANIFEST_FILENAMES)
        manifest_paths = [
            str(self.root / self.disk_paths.get(rel_path, rel_path))  # #3815: the on-disk name
            for rel_path in self.stem_map.values()
            # Suffix check covers per-project-named manifests (e.g. *.csproj)
            # that can't live in the exact-filename SUPPORTED_MANIFEST_FILENAMES set.
            if Path(rel_path).name in target_manifests or Path(rel_path).suffix in SUPPORTED_MANIFEST_SUFFIXES
        ]

        # 2. Build the global translation map. Its own list: the census noted every manifest the gate
        # can read, including those the scan excludes from parsing (the SBOM keeps `manifest_paths`).
        alias_map = build_scan_alias_map(
            [(rel, str(self.root / self.disk_paths.get(rel, rel))) for rel in self.gate_manifests],
            ManifestParser(parent_logger=logger),
        )
        # Paths of the manifests that hold an address with a written-out password, for --fail-on-secrets (#12621). Read as text, as
        # `check secrets` does: the parser keeps only some of the places an address can stand.
        self.leaky_manifests = []
        for rel in sorted(self.gate_manifests):
            try:
                text = read_source(self.root / self.disk_paths.get(rel, rel)).text
            except OSError as e:
                logger.warning(f"Could not read {rel} to look for a password in an address: {e}")
                continue
            if has_url_password([text]):
                self.leaky_manifests.append(rel)

        audits = {
            "api_mapper": run_api_audit(self.root),
            "xray": run_xray_audit(self.root, config=self.config),
            # 3. Pass the RAM graph and the alias map to the Import Policy Gate
            "import_policy_gate": run_import_gate_audit(repository_graph, alias_map=alias_map, config=self.config),
        }
        return audits, manifest_paths

    def _restore_inline_mitigations(self) -> None:
        """Delta scan: an unchanged file's `galaxyscope:ignore` directives, read back from disk. A baseline stores none,
        and without them the risk recomputed for a rehydrated file, and the gates, would ignore the suppression."""
        for rel_path, meta in self.ram_cache.items():
            if not meta.get("rehydrated"):
                continue
            try:
                raw = (self.root / self.disk_paths.get(rel_path, rel_path)).read_bytes()
            except OSError:
                continue
            if b"galaxyscope:ignore" in raw.lower():
                meta["mitigations"] = extract_mitigations(raw.decode("utf-8", "replace"))

    def _apply_threat_suppression(self, repository_graph: list[dict[str, Any]] | None) -> None:
        """Phase 10.5, shared by the full and the delta scan: config exclusions and mitigations, ahead of the gates."""
        # ==========================================================
        # PHASE 10.5: THREAT SUPPRESSION (Apply Config Exclusions & Mitigations)
        # ==========================================================
        # Runs BEFORE the policy gate (Phase 10.6) on purpose: SARIF_IGNORED_PATHS /
        # SARIF_IGNORED_RULES / per-file mitigations are supposed to shield known-noisy
        # paths (e.g. gitgalaxy/standards/'s regex-dense rule files) from build-breaking
        # false positives, not just from the exported SARIF JSON. Zeroing risk_vector
        # here, ahead of the gate, is what makes that exclusion
        # list actually protect --fail-on-secrets and --max-systemic-threat
        # -- it used to only sanitize post-gate SARIF output, so an
        # excluded path could still fail the build with no way to suppress it.
        logger.info("🧹 Sanitizing telemetry to prevent export of mitigated and ignored threats...")

        ignored_rules = self.config.get("SARIF_IGNORED_RULES", [])
        ignored_paths = self.config.get("SARIF_IGNORED_PATHS", [])

        for file_data in repository_graph or []:
            # Ensure cross-platform slash normalization
            file_path = file_data.get("path", "").replace("\\", "/")
            path_excluded = any(p in file_path for p in ignored_paths)

            if path_excluded:
                file_data["equations"] = {}

                if "hit_vector" in file_data and isinstance(file_data["hit_vector"], list):
                    file_data["hit_vector"] = [0] * len(file_data["hit_vector"])

                if "risk_vector" in file_data and isinstance(file_data["risk_vector"], list):
                    file_data["risk_vector"] = [0.0] * len(file_data["risk_vector"])

                if "telemetry" in file_data:
                    file_data["telemetry"] = {
                        "popularity": file_data["telemetry"].get("popularity", 0),
                        "ownership": file_data["telemetry"].get("ownership", "Unknown"),
                    }

                if "metadata" in file_data:
                    file_data["metadata"] = {}

                continue

            mitigs = file_data.get("mitigations", [])
            if isinstance(mitigs, dict):
                mitigs = list(mitigs.keys())
            elif not isinstance(mitigs, list):
                mitigs = []

            ts = file_data.get("telemetry", {}).get("threat_snippets", {})
            eqs = file_data.get("equations", {})

            if isinstance(ts, dict) and isinstance(eqs, dict):
                keys_to_delete_ts = [
                    k
                    for k in ts.keys()  # noqa: SIM118
                    if k in mitigs
                    or f"sec_{k}" in mitigs
                    or k.replace("sec_", "") in mitigs
                    or k in ignored_rules
                    or f"sec_{k}" in ignored_rules
                    or f"GG-SAST-{k.upper()}" in ignored_rules
                    or f"GG-SAST-{k.replace('sec_', '').upper()}" in ignored_rules
                ]
                keys_to_delete_eqs = [
                    k
                    for k in eqs.keys()  # noqa: SIM118
                    if k in mitigs
                    or k.replace("sec_", "") in mitigs
                    or k in ignored_rules
                    or k.replace("sec_", "") in ignored_rules
                    or f"GG-SAST-{k.upper()}" in ignored_rules
                    or f"GG-SAST-{k.replace('sec_', '').upper()}" in ignored_rules
                ]

                for k in keys_to_delete_ts:
                    if k in ts:
                        del ts[k]

                for k in keys_to_delete_eqs:
                    if k in eqs:
                        del eqs[k]

            if "GG-AGENT-VULNERABILITY" in ignored_rules or "ai_appsec" in mitigs:  # noqa: SIM102
                if "ai_appsec" in file_data.get("telemetry", {}):
                    del file_data["telemetry"]["ai_appsec"]

            if "GG-AGENT-GUARDRAIL" in ignored_rules or "ai_guardrails" in mitigs:  # noqa: SIM102
                if "ai_guardrails" in file_data.get("telemetry", {}):
                    del file_data["telemetry"]["ai_guardrails"]

    def _holds_quoted_password(self, rel_path: str) -> bool:
        """Whether the file writes out a password too short for the scored secrets rule. Read from disk, so an unchanged
        file of a delta scan is judged like any other, and only for --fail-on-secrets: no score or report depends on it."""
        if not rel_path or path_allowlisted(rel_path, self.config.get("ALLOWLIST_PATHS", [])):
            return False
        if is_password_file(rel_path) and not self.config.get("APERTURE_CONFIG", {}).get(READ_ENV_FILES):
            return False  # not opened without permission; the scan says so
        try:
            declared = resolve_declared_encoding(rel_path, self.config.get("SOURCE_ENCODING"))
            return quoted_passwords(read_source(str(on_disk(self.root, rel_path)), declared=declared).text) > 0
        except (OSError, ValueError) as e:
            logger.warning(f"Could not read {rel_path} to look for a password: {e}")
            return False

    def _enforce_policy_gates(self, repository_graph: list[dict[str, Any]] | None) -> None:
        """Phase 10.6, shared by the full and the delta scan: sets `policy_failed`, which main() turns into exit 1.

        A delta scan judges every file, rehydrated ones included, so it fails on what a full scan fails on."""
        # ==========================================================
        # PHASE 10.6: CI/CD POLICY ENFORCEMENT GATE
        # ==========================================================
        self.policy_failed = False
        max_systemic_threat = self.config.get("MAX_SYSTEMIC_THREAT", 0.0)

        if self.config.get("FAIL_ON_SECRETS") or max_systemic_threat > 0.0:
            logger.info("🛡️ Evaluating CI/CD Threat Thresholds...")

            from gitgalaxy.metrics.signal_processor import SignalProcessor

            if self.config.get("FAIL_ON_SECRETS"):
                for rel in getattr(self, "leaky_manifests", ()):
                    if path_allowlisted(rel, self.config.get("ALLOWLIST_PATHS", [])):
                        continue
                    logger.critical(f"BUILD FAILED: Password in a dependency address in {rel}")
                    self.policy_failed = True

            for file_data in repository_graph or []:
                # 1. Absolute Security Floor (Secrets)
                if self.config.get("FAIL_ON_SECRETS"):
                    has_secrets = False

                    # Extract mitigations safely
                    mitigs = file_data.get("mitigations", [])
                    if isinstance(mitigs, dict):
                        mitigs = list(mitigs.keys())
                    elif not isinstance(mitigs, list):
                        mitigs = []

                    if "sec_hardcoded_secrets" not in mitigs and "secrets_risk" not in mitigs:
                        # Check Risk Vector
                        if "secrets_risk" in SignalProcessor.RISK_SCHEMA:
                            idx = SignalProcessor.RISK_SCHEMA.index("secrets_risk")
                            rv = file_data.get("risk_vector", [])
                            if isinstance(rv, list) and len(rv) > idx and rv[idx] > 0.0:
                                has_secrets = True

                        # THE FIX: Bulletproof Truthiness Check
                        ts = file_data.get("telemetry", {}).get("threat_snippets", {})
                        if isinstance(ts, dict):  # noqa: SIM102
                            if ts.get("hardcoded_secrets") or ts.get("sec_hardcoded_secrets"):
                                has_secrets = True

                        # Check Domain Context
                        ctx = file_data.get("telemetry", {}).get("domain_context", {})
                        if isinstance(ctx, dict):
                            warning_msg = ctx.get("warning", "")
                            if warning_msg and "CRITICAL CREDENTIAL LEAK DETECTED" in str(warning_msg):
                                has_secrets = True

                        has_secrets = has_secrets or self._holds_quoted_password(file_data.get("path", ""))

                    if has_secrets:
                        logger.critical(
                            f"BUILD FAILED: Hardcoded secret detected in {file_data.get('path', 'unknown')}"
                        )
                        self.policy_failed = True

                # 3. Systemic Threat Ceiling (Structural Magnitude * Blast Radius)
                #
                # #3112 BREAKING CHANGE: this gate used to multiply blast
                # radius by the Cumulative Risk composite -- a unitless
                # sum over all 13 risk vectors, ~31% of which was constant
                # or dead. That composite is gone, so the ceiling is now
                # structural magnitude * blast radius.
                #
                # The flag's INTENT is unchanged and is arguably better
                # served: "fail when something structurally heavy is also
                # widely depended upon". Both factors are now unit-honest
                # -- magnitude is explicitly "NOT a risk score" in the
                # brief, and blast radius is a normalized PageRank.
                #
                # THRESHOLD VALUES DO NOT CARRY OVER. The old basis summed
                # up to 13 sigmoid percentages (observed ~556 on a real
                # scan); magnitude is a different scale entirely, so any
                # existing --max-systemic-threat number must be re-tuned.
                # Deliberately NOT silently rescaled: a fabricated
                # conversion factor would be a worse failure than an
                # obvious one. See CHANGELOG.
                if max_systemic_threat > 0.0:
                    structural_magnitude = file_data.get("file_impact", 0.0) or 0.0

                    net_metrics = file_data.get("telemetry", {}).get("network_metrics", {})
                    # #3027: blast radius is computed in every mode (native
                    # PageRank, no optional package); None only when that
                    # computation failed, in which case this file's ceiling
                    # cannot be evaluated -- say so, don't multiply a placeholder.
                    blast_radius = net_metrics.get("normalized_blast_radius")
                    if blast_radius is None:
                        logger.warning(
                            f"--max-systemic-threat not evaluated for {file_data.get('path', 'unknown')}: "
                            "no blast radius was computed."
                        )

                    systemic_threat = structural_magnitude * (blast_radius or 0.0)

                    if systemic_threat >= max_systemic_threat:
                        logger.critical(
                            f"BUILD FAILED: {file_data.get('path', 'unknown')} exceeded Systemic Threat limit "
                            f"({systemic_threat:.1f} >= {max_systemic_threat}). "
                            f"Structural Magnitude: {structural_magnitude:.1f} | Blast Radius: {blast_radius:.3f}"
                        )
                        self.policy_failed = True

    def execute_pipeline(self, output_file: str = "galaxy.json"):
        """
        Executes the synthesis protocol with a multi-recorder exit strategy.

        PIPELINE ONBOARDING (Execution Flow):
        The method enforces a strict chronological dependency chain. For example,
        Workers (Phase 1) must run before Relational Analysis (Phase 3) so that
        we have exact code tokens in RAM before mapping the API Downstream Exposure.
        Likewise, Network Topology (Phase 4) is required before Dependency Resolution
        (Phase 9), which reads the imports it resolved.
        """
        start_time = time.time()
        logger.info(f"--- PIPELINE_START: {self.root.name} (v{self.version}) ---")

        missing = missing_dependencies()
        if any(missing.values()):
            missing_libs = [pkg for pkg, gone in missing.items() if gone]

            pip_cmd = f"pip install {' '.join(missing_libs)}"

            # What each missing engine actually costs, so a user knows which
            # values were not measured. The full per-field inventory is
            # docs/zero_dependency_mode.md.
            def _box(text: str = "") -> None:
                logger.warning(f" ┃ {text}".ljust(75) + "┃")

            logger.warning("")
            logger.warning(" ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓")
            _box("⚠️  ZERO-DEPENDENCY MODE ACTIVE")
            logger.warning(" ┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫")
            _box("Every structural signal is still measured. Missing engines cost:")
            if missing["tiktoken"]:
                _box(" - tiktoken: token mass & financial read cost are NULL.")
            if missing["pyyaml"]:
                _box(" - pyyaml: --config/.galaxyscope.yaml ignored; YAML OpenAPI")
                _box("   specs are not parsed.")
            _box()
            _box("Field-by-field: docs/zero_dependency_mode.md. Full precision:")
            _box('   pip install "gitgalaxy[full]"')
            _box(f"   (or just the missing ones: {pip_cmd})")
            logger.warning(" ┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛")
            logger.warning("")

        try:
            # PHASE 0: Radar & Pre-Flight
            # OS-level walk determining physical existence, OS permissions, and intent.
            t_phase = time.time()
            self.guidestar.scan_project_config()
            self._build_file_census()
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 0 - Radar]: {time.time() - t_phase:.2f}s")

            # PHASE 1: Workers & IPC Extraction
            # Bypasses the GIL, deploying CPU-heavy regex scanning into isolated Memory spaces.
            t_phase = time.time()
            self._extract_features_parallel()
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 1 - Workers & IPC]: {time.time() - t_phase:.2f}s")

            # PHASE 2: Dependency Resolution (Import Graph)
            # Reconstructs inter-file linkages. Executes *before* Relational Analysis so we
            # can mathematically define a file's public exposure index.
            t_phase = time.time()
            self._resolve_dependency_graph()
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 2 - Dependency Resolution]: {time.time() - t_phase:.2f}s")

            # PHASE 3: Structural Impact Analysis
            # Fuses chronological Git telemetry with raw token counts to calculate multi-dimensional
            # risks (e.g., Tech Debt, Cognitive Load, State Flux).
            t_phase = time.time()
            self._calculate_risk_exposures()
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 3 - Structural Impact Analysis]: {time.time() - t_phase:.2f}s")

            # PHASE 4: Network Topology & Downstream Exposure
            # Computes PageRank and Betweenness Centrality on the assembled Dependency Graph.
            t_phase = time.time()
            # #3333: imports first, then the call resolver (which scopes calls
            # through them), then every graph metric over imports + confident
            # cross-file calls.
            import_edges = self.network_sensor.resolve_import_edges(
                self.parsed_files, unscanned=[u["path"] for u in self.unparsable_files]
            )
            self._resolve_function_calls(import_edges)
            self.parsed_files, network_macro = self.network_sensor.build_dependency_graph(
                self.parsed_files, confident_file_pairs(self.fcall_sites), import_edges, self.invocation_edges
            )
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 4 - Network Topology]: {time.time() - t_phase:.2f}s")

            # #3211-followup: the CICS transaction map, resolved the same way.
            self.transactions = resolve_transactions(self.parsed_files)
            # #3313 step 3: idiom wrappers, resolved repo-wide the same way and
            # hung back on each defining file for the per-file report surfaces.
            self.wrappers = resolve_wrappers(self.parsed_files)
            attach_wrappers(self.parsed_files, self.wrappers)

            # PHASE 5: AI Guardrails (AI & AppSec heuristics)
            # Enforces explicit system rules identifying Prompt Injections or Context Window Exhaustion.
            # Opt-in (#1178): most scan targets have no AI/agentic surface, so the phase is off by
            # default and only runs when explicitly requested -- never auto-detected, so enabling it
            # is always a deliberate choice visible in the config/CLI.
            if self.config.get("AI_GUARDRAILS"):
                t_phase = time.time()
                dev_firewall = DevAgentFirewall(parent_logger=logger)
                self.parsed_files = dev_firewall.evaluate_ecosystem(self.parsed_files)

                appsec_sensor = AIAppSecSensor(parent_logger=logger)
                self.parsed_files = appsec_sensor.hunt_threats(self.parsed_files)
                logger.debug(f"⏱️ EXECUTION_TIME [Phase 5 - AI Guardrails]: {time.time() - t_phase:.2f}s")
            else:
                logger.debug("⏭️ Phase 5 (AI Guardrails) off by default -- enable with --ai-guardrails")

            # PHASE 6: Spectral Audit & Verification
            # Uses standard deviations to identify and drop un-parseable data dumps or log files.
            t_phase = time.time()
            repository_graph, unparsable_audits = self.auditor.audit(self.parsed_files)
            total_unparsable = self.unparsable_files + unparsable_audits
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 6 - Spectral Audit]: {time.time() - t_phase:.2f}s")

            # PHASE 7: Dependency Graphing & Visualization
            # Assigns coordinates based on topological hierarchies for WebGL.
            t_phase = time.time()
            if repository_graph:
                repository_graph = self.spatial_mapper.map_repository(repository_graph)
            files_mapped_count = len(repository_graph) if repository_graph else 0
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 7 - Dependency Graphing]: {time.time() - t_phase:.2f}s")

            # PHASE 8: Metrics Synthesis & Forensics
            # Aggregates raw outputs for the LLM payload generation.
            t_phase = time.time()
            summary = self.processor.summarize_galaxy_metrics(repository_graph, total_unparsable)
            summary["network_macro"] = network_macro
            if self.network_sensor.copy_libraries is not None:  # #4265: only when libraries are declared
                summary["copy_member_collisions"] = self.network_sensor.copy_collisions
                summary["copy_member_gaps"] = self.network_sensor.copy_gaps  # #4420
            if self.invocation_ambiguities:  # #4419: a shared PROGRAM-ID no member is named for
                summary["program_id_ambiguities"] = self.invocation_ambiguities
            if getattr(self, "yield_topology_summary", None) is not None:  # #11522: call-graph yield topology
                summary["yield_topology"] = self.yield_topology_summary
            if getattr(self, "deadline_propagation_summary", None) is not None:  # #11523: deadline propagation
                summary["deadline_propagation"] = self.deadline_propagation_summary
            if getattr(self, "time_blindness_summary", None) is not None:  # #11524: time-blindness grade
                summary["time_blindness"] = self.time_blindness_summary
            # #11520: repo-level guest / host / mixed classification with evidence sites.
            summary["dispatch_role"] = classify_repo_dispatch_role(repository_graph or [])
            # #11525: the clock card — per-repo temporal profile (rung, stance, shape mixture, budget, preference ordering).
            summary["clock_card"] = compute_clock_card(
                repository_graph or [],
                dispatch_role=summary["dispatch_role"],
                yield_topology=summary.get("yield_topology"),
                deadline_propagation=summary.get("deadline_propagation"),
                time_blindness_grade=(summary.get("time_blindness") or {}).get("grade"),
            )

            # #371/#1159: the repo baseline is repo-wide (only knowable once summary
            # is computed), but record_keeper.py/llm_recorder.py read it per-file
            # off telemetry -- thread it down now that it exists, or every file's
            # column/report field stays permanently the fallback.
            repo_macro = summary.get("repo_macro_species", {})
            for file_data in repository_graph or []:
                tel = file_data.setdefault("telemetry", {})
                tel["repo_z_score"] = repo_macro.get("z_score")
                tel["repo_macro_species"] = repo_macro.get("name", "Unclassified")

            report = self.processor.generate_forensic_report(repository_graph)
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 8 - Metrics Synthesis]: {time.time() - t_phase:.2f}s")

            # PHASE 9: Transitive Dependency Resolution (#8430: the XGBoost classifier is removed)
            t_phase = time.time()
            if repository_graph:
                # Pass the Shadow Patch flag to the Security Auditor
                is_shadow_patch = self.config.get("SHADOW_PATCH_DETECTED", False)
                repository_graph = self.model_auditor.audit_repository(
                    repository_graph, is_shadow_patch=is_shadow_patch
                )
            logger.debug(f"⏱️ EXECUTION_TIME [Phase 9 - Dependency Resolution]: {time.time() - t_phase:.2f}s")
            # #8431: real shadow-patch detection, model-independent: content changed since the base ref while
            # the governing manifest's version did not. Its own per-file telemetry field; assigns no class.
            shadow_base = self.config.get("SHADOW_PATCH_BASE")
            if shadow_base and repository_graph:
                from gitgalaxy.security.shadow_patch import detect_against_ref

                hits = {h["path"]: h for h in detect_against_ref(str(self.root), shadow_base)}
                for file_data in repository_graph:
                    hit = hits.get(file_data.get("path", "").replace("\\", "/"))
                    if hit:
                        file_data.setdefault("telemetry", {})["shadow_patch"] = {
                            "base_ref": shadow_base,
                            "version": hit["version"],
                            "manifest_dir": hit["manifest_dir"],
                        }

            # ==========================================================
            # PHASE 10: ECOSYSTEM SECURITY AUDITS
            # Evaluates structural boundaries (Ghost APIs, Supply Chain spoofing).
            # ==========================================================
            logger.info("Phase 10: Executing Ecosystem Security Audits (X-Ray, Import Policy Gate, API Mapper)...")

            summary["ecosystem_audits"], manifest_paths = self._run_ecosystem_audits(repository_graph)

            # #376: computed back in Phase 2 (_resolve_dependency_graph), where
            # summary doesn't exist yet -- stashed on self and folded in here.
            # record_keeper.py's real read is summary["typosquat_hits"] directly
            # (top level, not nested under ecosystem_audits).
            summary["typosquat_hits"] = getattr(self, "typosquat_hits", 0)

            self._apply_threat_suppression(repository_graph)
            self._enforce_policy_gates(repository_graph)

            # ==========================================================
            # PHASE 11: GLOBAL TELEMETRY & METADATA LOCKING
            # ==========================================================
            # Calculate physical mass before the GPU Recorder destroys the repository_graph list
            total_loc = sum(s.get("total_loc", 0) for s in (repository_graph or []))

            # Calculate rate using exact precision BEFORE rounding for display
            raw_duration = time.time() - start_time
            loc_per_sec = int(total_loc / raw_duration) if raw_duration > 0 else 0
            duration = round(raw_duration, 2)

            session_meta: dict[str, Any] = {
                "engine": f"GitGalaxy Scope v{self.version} (Delta Mode)",
                "target": self.root.name,
                "timestamp": datetime.now(UTC).isoformat(),
                "duration_seconds": round(time.time() - start_time, 2),
                "target_directory": str(self.root.resolve()),
                "git_audit": self._get_git_audit(),
                "missing_dependencies": missing_dependencies(),
                "zero_dependency_mode": any(missing_dependencies().values()),
            }

            if "unparsable_files" not in summary:
                summary["unparsable_files"] = {}

            # Pass the array into the function, and merge the results directly
            summary["unparsable_files"].update(self._summarize_anomalies(total_unparsable))

            redactor = self._redact_outputs(repository_graph, total_unparsable, summary, session_meta, report)

            # --- PURE OUTPUT ROUTER ---
            # Respect the exact path provided, just ensure the parent folder exists
            out_path = Path(output_file).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            output_file = str(out_path)
            # --------------------------

            # --- CHECK EXCLUSIVE MODE FLAGS ---
            exclusive_mode = (
                self.config.get("LLM_ONLY")
                or self.config.get("GPU_ONLY")
                or self.config.get("AUDIT_ONLY")
                or self.config.get("DB_ONLY")
                or self.config.get("SARIF_ONLY")
                or self.config.get("SBOM_ONLY")
            )
            audit_output = "Skipped"
            mainframe_completeness = None

            # ==========================================================
            # PHASE 12: ARCHIVAL & EXPORT ROUTING
            # Delegates the sealed state objects to output-specific engines.
            # ==========================================================

            # --- Phase 12.0: SQLite Recorder (Native Database) ---
            # #ENGINE-PARITY: runs BEFORE the audit/LLM recorders so the file
            # archetype record_keeper classifies from the fully-assembled metrics is
            # written back into each file's telemetry dict; the reports then report
            # the same value the DB stores.
            scan_db_path: str | None = None  # the finished master database, for the brief's reach and library sections
            if not exclusive_mode or self.config.get("DB_ONLY"):
                try:
                    db_output = str(Path(output_file).with_name(f"{Path(output_file).stem}_master.db"))
                    logger.info(f"SQLITE: Generating repository-specific database -> {db_output}")

                    self.db_recorder.record_mission(
                        parsed_files=(list(repository_graph) if repository_graph else []),
                        unparsable_files=(list(total_unparsable) if total_unparsable else []),
                        summary=summary,
                        session_meta=session_meta,
                        output_path=db_output,
                        dependency_edges=self.network_sensor.dependency_edges,  # #2992
                        call_sites=self.call_sites,  # #3200/#3201
                        invocation_edges=self.invocation_edges,  # #3200
                        transactions=self.transactions,  # #3211-followup
                        wrappers=self.wrappers,  # #3313 step 3
                        fcall_sites=self.fcall_sites,  # #3328
                        call_resolution=self.fcall_stats,  # #3331
                    )
                    scan_db_path = db_output
                except Exception as e:
                    logger.error(
                        f"SQLITE_FAILURE: Could not generate native database. {e}",
                        exc_info=True,
                    )
                else:
                    # #3506: the mainframe skeleton's completeness, read back from the
                    # DB just written, for the audit report and the LLM brief.
                    try:
                        mainframe_completeness = self._mainframe_completeness(
                            repository_graph, db_output, session_meta.get("target")
                        )
                    except Exception as e:
                        logger.error(
                            f"COMPLETENESS_FAILURE: Could not score the mainframe skeleton. {e}", exc_info=True
                        )

            # --- Phase 12.1: Audit Recorder (Forensic Log) ---
            if not exclusive_mode or self.config.get("AUDIT_ONLY"):
                try:
                    out_path = Path(output_file)
                    safe_suffix = out_path.suffix if out_path.suffix else ".json"
                    audit_output = str(out_path.with_name(f"{out_path.stem}_audit{safe_suffix}"))
                    logger.debug(f"AUDIT: Generating comprehensive human-readable forensic log -> {audit_output}")

                    self.audit_recorder.generate_report(
                        parsed_files=repository_graph,
                        unparsable_files=[
                            *total_unparsable,
                            *(
                                {"path": f"{folder}/", "reason": "Folder not read (ignored directory)"}
                                for folder in self.skipped_folders
                            ),
                        ],
                        summary=summary,
                        forensic_report=report,
                        session_meta=session_meta,
                        output_path=audit_output,
                        mainframe_completeness=mainframe_completeness,  # #3506
                    )
                except Exception as e:
                    logger.error(
                        f"AUDIT_FAILURE: Could not generate forensic log. {e}",
                        exc_info=True,
                    )

            # --- Phase 12.2: LLM Recorder (AI Context) ---
            if not exclusive_mode or self.config.get("LLM_ONLY"):
                try:
                    output_dir = str(Path(output_file).parent)
                    logger.info(f"LLM: Generating AI translation artifacts -> {output_dir}")

                    self.llm_recorder.generate_artifacts(
                        parsed_files=repository_graph,
                        unparsable_files=total_unparsable,
                        summary=summary,
                        session_meta=session_meta,
                        output_dir=output_dir,
                        forensic_report=report,
                        call_resolution=self.fcall_stats,  # #3331
                        mainframe_completeness=mainframe_completeness,  # #3506
                        scan_db=scan_db_path,  # #8529: the reach and library sections read it
                    )
                except Exception as e:
                    logger.error(
                        f"LLM_FAILURE: Could not generate AI artifacts. {e}",
                        exc_info=True,
                    )

            # --- Phase 12.4: SARIF Recorder (Enterprise Security JSON) ---
            if not exclusive_mode or self.config.get("SARIF_ONLY"):
                try:
                    sarif_output = str(Path(output_file).with_name(f"{Path(output_file).stem}_sarif.json"))
                    logger.info(f"SARIF: Generating standardized security payload -> {sarif_output}")

                    self.sarif_recorder.generate_report(
                        parsed_files=repository_graph,
                        summary=summary,
                        session_meta=session_meta,
                        output_path=sarif_output,
                    )
                except Exception as e:
                    logger.error(
                        f"SARIF_FAILURE: Could not generate enterprise payload. {e}",
                        exc_info=True,
                    )

            # --- Phase 12.5: SBOM Recorder (CycloneDX Generation) ---
            if not exclusive_mode or self.config.get("SBOM_ONLY"):
                try:
                    sbom_output = str(Path(output_file).with_name(f"{Path(output_file).stem}_sbom.json"))
                    logger.info(f"SBOM: Generating standard manifest -> {sbom_output}")

                    self.sbom_recorder.generate_report(
                        parsed_files=repository_graph,
                        summary=summary,
                        session_meta=session_meta,
                        output_path=sbom_output,
                        manifest_paths=manifest_paths,
                        redactor=redactor,
                    )
                except Exception as e:
                    logger.error(
                        f"SBOM_FAILURE: Could not generate CycloneDX manifest. {e}",
                        exc_info=True,
                    )

            # --- Phase 12.6: GPU Recorder (Destructive Columnar Pivot) ---
            # #11655: Opt-in via --emit-gpu (or --gpu-only) so scans that only
            # consume SARIF / master.db / audit / LLM brief don't pay the
            # serialization cost for a visualization payload they never open.
            gpu_output = "Skipped"
            run_gpu = bool(self.config.get("GPU_ONLY") or (not exclusive_mode and self.config.get("EMIT_GPU")))

            if run_gpu:
                gpu_output = str(Path(output_file).with_name(f"{Path(output_file).stem}_gpu.json"))
                logger.info(f"GPU: Generating minified payload -> {gpu_output}")
                # record_mission destructively clears RAM as it pivots
                payload = self.gpu_recorder.record_mission(
                    parsed_files=repository_graph,
                    unparsable_files=total_unparsable,
                    summary=summary,
                    repo_name=self.root.name,
                    session_meta=session_meta,
                    resolved_config=self.config,
                )

                payload["meta"]["session"] = session_meta
                self.gpu_recorder.save_minified(payload, gpu_output)

            if self.dependency_cache is not None:
                self.dependency_cache.close()

            logger.info(f"--- PIPELINE_SUCCESS: {files_mapped_count} files mapped in {duration}s ---")
            logger.info(f"--- ENGINE_TELEMETRY: Processed {total_loc:,} lines of code at {loc_per_sec:,} LOC/s ---")
            logger.info(f"--- ARCHIVES_SEALED: {gpu_output} & {audit_output} ---")

            # Same trigger as the start-of-run banner (it used to check only
            # networkx/tiktoken, so a scan missing pyyaml ended silently).
            if any(missing_dependencies().values()):
                logger.warning(
                    ' ⚠️  NOTE: Pipeline completed in Zero-Dependency Mode. Run `pip install "gitgalaxy[full]"` for '
                    "full precision; docs/zero_dependency_mode.md lists what this scan could not measure."
                )

            if self.config.get("FILE_SPEED"):
                self._render_file_speed_chart()

            if self.config.get("SPLICING_SPEED"):
                self._render_splicing_chart()

            # --- THE FINAL CALL TO ACTION (CLI BILLBOARD) ---
            if run_gpu:
                print("\n" + "=" * 75)

                # Windows command prompts crash on emojis, so we strip it for them
                if sys.platform == "win32":
                    print(" READY FOR VISUALIZATION (100% LOCAL / ZERO UPLOAD)")
                else:
                    print(" 🌌 READY FOR VISUALIZATION (100% LOCAL / ZERO UPLOAD)")

                print("=" * 75)
                print(" 1. Open your browser to: \033[94m\033[4mhttps://gitgalaxy.io/\033[0m")
                print(f" 2. Drag and drop '{gpu_output}'")
                print("\n * PRIVACY SECURED: Your data never leaves your machine.")
                print("   All architectural rendering executes locally in your browser.")
                print("=" * 75 + "\n")

        except Exception as e:
            logger.critical(f"FATAL_SYSTEM_COLLAPSE: {e!s}", exc_info=True)
            raise
        finally:
            self.cleanup()

    def _stored_path(self, disk_rel: str, is_valid: bool, reason: Any) -> tuple[str, bool, Any]:
        """#3815: the path a file is stored under (NFC), recording its on-disk name when that
        differs (an excluded file keeps it too: the model-weights scan still opens it). Two
        on-disk names with ONE NFC form (`é` and `e`+U+0301 side by side, which Linux allows)
        cannot both be stored: the second is excluded with a reason, never silently merged."""
        rel_path = nfc(disk_rel)
        if is_valid and rel_path in self.stem_map:  # its Unicode-equivalent twin is already stored
            return rel_path, False, "Excluded: Unicode-equivalent duplicate of another path (NFC/NFD)"
        if rel_path != disk_rel:
            if rel_path not in self.stem_map and (is_valid or rel_path not in self.disk_paths):
                self.disk_paths[rel_path] = disk_rel
        elif is_valid:
            self.disk_paths.pop(rel_path, None)  # the stored file is this one, not an excluded twin
        return rel_path, is_valid, reason

    def _note_gate_manifest(self, rel_path: str) -> None:
        """Records a manifest for the Import Policy Gate, even one the census then excludes.

        The gate cannot judge a file it never reads: pyproject.toml, yarn.lock and pip.conf are not
        parsed as source, and .pypirc is routed to the secrets radar. A manifest in an ignored
        directory (node_modules, vendor, hidden) stays out, and so does a symlink or a non-file."""
        parent, _, name = rel_path.rpartition("/")
        if name.lower() not in GATE_MANIFEST_NAMES:
            return
        if parent and self.filter._ignore_verdict(parent, is_dir=True):
            return
        full = self.root / self.disk_paths.get(rel_path, rel_path)
        allowed = self.config.get("APERTURE_CONFIG", {}).get(READ_ENV_FILES) or not is_password_file(rel_path)
        if allowed and full.is_file() and not full.is_symlink():
            self.gate_manifests.add(rel_path)

    def _build_file_census(self):
        """Phase 0: Building the Census via Git Authority with Fallback."""
        try:
            if getattr(self, "single_file_target", None):
                git_paths = [self.single_file_target]
                self.git_tracked_files = set(git_paths)
            else:
                # #2555: `-z` (NUL-delimited) output disables git's default
                # core.quotepath octal-escaping/double-quote-wrapping of paths with
                # "unusual" bytes (non-ASCII, tab, backslash, literal `"`). Without it,
                # such a path arrives wrapped as `"src/na\303\257ve.txt"`, and the
                # surrounding `"` leaks all the way into the extracted extension
                # (`.txt"`) and the exclusion reason string.
                raw_output = subprocess.check_output(  # noqa: S603 -- _GIT_BIN resolved absolute, args are fixed strings
                    [_GIT_BIN, "ls-files", "-z"],
                    cwd=self.root,
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=GIT_CALL_TIMEOUT_S,
                )
                git_paths = [p for p in raw_output.split("\0") if p]
                self.git_tracked_files = set(git_paths)

            # --- FAST I/O: ThreadPool for os.stat operations ---
            def _inspect_path(rel_path):
                path_obj = Path(rel_path)
                full_path = self.root / path_obj
                has_intent, _ = self.guidestar.get_intent_status(path_obj)
                is_valid, size_bytes, reason = self.filter.evaluate_path_integrity(full_path, has_intent=has_intent)
                return rel_path, path_obj, is_valid, size_bytes, reason

            # Use 32 threads to saturate the disk I/O queue
            with concurrent.futures.ThreadPoolExecutor(max_workers=32) as executor:
                inspections = executor.map(_inspect_path, git_paths)

            # Process the results synchronously to prevent race conditions on state maps
            for disk_rel, path_obj, is_valid, size_bytes, reason in inspections:
                # ---> NEW: THE NEIGHBORHOOD MICRO-MASS QUOTA <---
                # Exempt legitimately-tiny-and-legitimately-numerous file kinds (see
                # MICRO_MASS_EXEMPT_EXTENSIONS above) from being flagged as micro-debris.
                safe_ext = path_obj.suffix.lower()
                if (
                    is_valid
                    and size_bytes < self.MICRO_MASS_BYTES
                    and safe_ext not in self.MICRO_MASS_EXEMPT_EXTENSIONS
                ):
                    dir_path = str(path_obj.parent)
                    self.neighborhood_tracker[dir_path] += 1

                    if self.neighborhood_tracker[dir_path] > self.MICRO_MASS_GRACE_LIMIT:
                        is_valid = False
                        reason = "Excluded: Neighborhood Micro-Mass Limit Exceeded"
                # ------------------------------------------------
                # #3815: the census, and everything after it, keys a file by its NFC path.
                rel_path, is_valid, reason = self._stored_path(disk_rel, is_valid, reason)
                self._note_gate_manifest(rel_path)

                if is_valid:
                    stem = Path(rel_path).stem.lower()
                    ext = path_obj.suffix.lower()
                    name = Path(rel_path).name.lower()

                    self.census.add(stem)
                    self.stem_map[rel_path] = rel_path
                    self.file_size_map[rel_path] = size_bytes  # #3175: largest-first dispatch key

                    # ---> Tally both the extension AND the full filename
                    self.ext_tally[ext] = self.ext_tally.get(ext, 0) + 1
                    self.ext_tally[name] = self.ext_tally.get(name, 0) + 1
                elif self._is_disguised_executable(self.root / path_obj, reason):
                    # #4126: denied by extension but executable inside -- dispatch it so the
                    # worker's Binary Analysis Sensor forges its threat artifact. It joins the
                    # dispatch maps only, not the language census or the extension tallies.
                    self.stem_map[rel_path] = rel_path
                    self.file_size_map[rel_path] = size_bytes
                else:
                    # Route directly to Unparsable Artifacts, bypassing the Multi-Processing pool
                    self.unparsable_files.append(
                        {
                            "path": rel_path,
                            "reason": reason,
                            "identity_confidence": 0.0,
                            "size_bytes": size_bytes,
                        }
                    )
                    self._record_anomaly(rel_path, reason)

            logger.info(f"CENSUS_COMPLETE: Found {len(git_paths)} tracked artifacts via Git.")
            if not getattr(self, "single_file_target", None):
                self.untracked_files = _untracked_files(self.root)
                if self.untracked_files:
                    logger.warning("UNTRACKED_FILES: " + _untracked_warning(self.untracked_files))

        except subprocess.TimeoutExpired as e:
            self.git_tracked_files = set()
            logger.warning(
                f"GIT_TIMEOUT: git ls-files gave no answer in {e.timeout:.0f}s. Reverting to filesystem walk."
            )
            self._fallback_filesystem_walk()
        except (subprocess.CalledProcessError, FileNotFoundError):
            self.git_tracked_files = set()
            logger.warning("GIT_NOT_FOUND: Reverting to standard filesystem walk.")
            self._fallback_filesystem_walk()

    def _fallback_filesystem_walk(self):
        """
        Standard OS-level filesystem walk for non-Git projects or ZIP archives.

        Acts as the fallback mechanism if `git ls-files` fails. Evaluates every file against
        the Aperture filter's Ignored Directories and dynamic micro-mass quotas, discarding ignored
        assets before they are added to the active Census.
        """
        for root, dirs, files in os.walk(self.root):
            # #8074: directories are pruned by path rules only; a dotted dataset-name directory
            # (`APP.PROD.COPYLIB`) is not a file with an extension.
            kept = [d for d in dirs if self.filter.evaluate_dir_integrity(Path(root) / d)]
            # Say what was left out, as the Git census does file by file (#12622). A hidden folder is not worth a line.
            for d in sorted(set(dirs) - set(kept)):
                if not d.startswith("."):
                    rel_dir = (Path(root) / d).relative_to(self.root).as_posix()
                    self.skipped_folders.append(rel_dir)
            dirs[:] = kept
            for file in files:
                full_p = Path(root) / file
                is_valid, size_bytes, reason = self.filter.evaluate_path_integrity(full_p)

                # ---> NEW: THE NEIGHBORHOOD MICRO-MASS QUOTA <---
                # Exempt legitimately-tiny-and-legitimately-numerous file kinds (see
                # MICRO_MASS_EXEMPT_EXTENSIONS above) from being flagged as micro-debris.
                safe_ext = full_p.suffix.lower()
                if (
                    is_valid
                    and size_bytes < self.MICRO_MASS_BYTES
                    and safe_ext not in self.MICRO_MASS_EXEMPT_EXTENSIONS
                ):
                    dir_path = str(full_p.parent.relative_to(self.root))
                    self.neighborhood_tracker[dir_path] += 1
                    if self.neighborhood_tracker[dir_path] > self.MICRO_MASS_GRACE_LIMIT:
                        is_valid = False
                        reason = "Excluded: Neighborhood Micro-Mass Limit Exceeded"
                # ------------------------------------------------

                rel_p = full_p.relative_to(self.root).as_posix()
                # #3815: the census, and everything after it, keys a file by its NFC path.
                rel_p, is_valid, reason = self._stored_path(rel_p, is_valid, reason)
                self._note_gate_manifest(rel_p)

                if is_valid:
                    stem = Path(rel_p).stem.lower()
                    ext = full_p.suffix.lower()
                    name = Path(rel_p).name.lower()  # <-- Extract lowercased filename

                    self.census.add(stem)
                    self.stem_map[rel_p] = rel_p
                    self.file_size_map[rel_p] = size_bytes  # #3175: largest-first dispatch key

                    # ---> Tally both the extension AND the full filename
                    self.ext_tally[ext] = self.ext_tally.get(ext, 0) + 1
                    self.ext_tally[name] = self.ext_tally.get(name, 0) + 1
                elif self._is_disguised_executable(full_p, reason):
                    # #4126: see the git census above
                    self.stem_map[rel_p] = rel_p
                    self.file_size_map[rel_p] = size_bytes
                else:
                    self.unparsable_files.append(
                        {
                            "path": rel_p,
                            "reason": reason,
                            "identity_confidence": 0.0,
                            "size_bytes": size_bytes,
                        }
                    )
                    self._record_anomaly(rel_p, reason)

    @staticmethod
    def _is_disguised_executable(full_path: Path, reason: Any) -> bool:
        """#4126: a file Gate 1.3 denied by extension whose first bytes are an executable.

        Census routes every denied file straight to the unparsable list, so without this
        the worker's Binary Analysis Sensor never sees one. Only an extension that claims
        an inert format (image, archive, document...) with executable magic at offset 0
        qualifies -- see security_lens.detect_disguised_executable()."""
        if getattr(reason, "kind", "") != DENIED_EXTENSION:
            return False
        try:
            with open(full_path, "rb") as fh:
                head = fh.read(8192)
        except OSError:
            return False
        return bool(detect_disguised_executable(head, Path(full_path).suffix.lower()))

    # #5563: C/C++ header extensions whose function-defining `#define`s name macro definitions in other files.
    _C_HEADER_EXTS = frozenset({".h", ".hh", ".hpp", ".hxx", ".h++", ".inl", ".ipp"})

    def _c_repo_macro_args(self) -> dict[str, Any]:
        """#5563: the repo-wide `#define` table (`detector.c_repo_macro_name_args`) over every C/C++ header of the
        scan, the delta scan's cached files included. A file's own defines still win inside that file."""
        from gitgalaxy.core.detector import c_repo_macro_name_args

        rels = {*self.stem_map.values(), *self.ram_cache.keys()}
        headers = sorted(r for r in rels if Path(r).suffix.lower() in self._C_HEADER_EXTS)

        def texts():
            for rel in headers:
                try:
                    yield read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        return c_repo_macro_name_args(texts())

    def _agc_program_tables(self) -> tuple[dict[str, frozenset[str]], dict[str, dict[str, str]]]:
        """#9971: per AGC program directory, the names its files call or name as an address (its routine entries),
        and its two-word address constants (`X 2CADR Y`, for `DCA X` / `DXCH Z` calls)."""
        from gitgalaxy.standards.language_standards.agc_syntax import program_constants, program_dir, program_entries

        rels = {*self.stem_map.values(), *self.ram_cache.keys()}
        by_dir: dict[str, list[str]] = {}
        for rel in sorted(r for r in rels if r.lower().endswith(".agc")):
            by_dir.setdefault(program_dir(rel), []).append(rel)

        def texts(members: list[str]):
            for rel in members:
                try:
                    yield read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        entries = {d: program_entries(texts(members)) for d, members in by_dir.items()}
        return entries, {d: program_constants(texts(members)) for d, members in by_dir.items()}

    def _c_repo_macro_body_funcs(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """Collect C header function-generator `#define` tables for worker processes."""
        from gitgalaxy.core.detector import c_repo_macro_body_functions

        rels = {*self.stem_map.values(), *self.ram_cache.keys()}
        headers = sorted(r for r in rels if Path(r).suffix.lower() in self._C_HEADER_EXTS)

        def texts():
            for rel in headers:
                try:
                    yield read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        return c_repo_macro_body_functions(texts())

    # #6770: C-family sources (headers included) and the build files that may define a toggle on a command line.
    _C_SOURCE_EXTS = _C_HEADER_EXTS | frozenset({".c", ".cc", ".cpp", ".cxx", ".c++", ".m", ".mm", ".def", ".inc"})
    _BUILD_FILE_NAMES = frozenset(
        {
            "cmakelists.txt",
            "makefile",
            "gnumakefile",
            "meson.build",
            "meson_options.txt",
            "configure.ac",
            "configure.in",
        }
        | {"sconstruct", "sconscript", "build", "build.bazel", "workspace", "package.json"}
    )
    _BUILD_FILE_EXTS = frozenset(
        {".cmake", ".mk", ".am", ".ac", ".in", ".gyp", ".gypi", ".bazel", ".bzl", ".pro", ".pri", ".vcxproj", ".props"}
        | {".build", ".make", ".mak", ".gradle", ".cbp", ".dsp", ".sh", ".yml", ".yaml"}
    )

    def _c_repo_unset_toggles(self) -> frozenset[str]:
        """#6770: the feature toggles tested in a C/C++ conditional that no file of the scan defines, names in a
        build file or reads in code (`preproc_toggles.unset_toggles`). Empty when the scan has no C/C++ source."""
        from gitgalaxy.core.preproc_toggles import unset_toggles

        rels = sorted({*self.stem_map.values(), *self.ram_cache.keys()})
        c_rels = [r for r in rels if Path(r).suffix.lower() in self._C_SOURCE_EXTS]
        if not any(Path(r).suffix.lower() in (".c", ".cc", ".cpp", ".cxx", ".c++", ".m", ".mm") for r in c_rels):
            return frozenset()
        build_rels = [
            r
            for r in rels
            if Path(r).name.lower() in self._BUILD_FILE_NAMES or Path(r).suffix.lower() in self._BUILD_FILE_EXTS
        ]
        # #6266: a build file the aperture blocks for its extension (a Visual Studio `.vcxproj`, doom3-bfg's
        # `ID_RETAIL` in its Retail configuration) still defines the toggles it names on the compiler's command line.
        have = set(rels)
        for u in self.unparsable_files:
            r = str(u.get("path", ""))
            blocked = bool(r) and r not in have and "Unsupported Extension" in str(u.get("reason", ""))
            if blocked and (
                Path(r).name.lower() in self._BUILD_FILE_NAMES or Path(r).suffix.lower() in self._BUILD_FILE_EXTS
            ):
                build_rels.append(r)

        def texts(group):
            for rel in group:
                try:
                    yield read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        return unset_toggles(texts(c_rels), texts(build_rels))

    def _c_repo_macro_calls(self) -> dict[str, frozenset[str]]:
        """#6770: the repo-wide table of function-like macros whose body calls functions
        (`detector.c_repo_macro_body_calls`) over every C-family source of the scan, the delta scan's cached files
        included. Empty when the scan has no C/C++ source."""
        from gitgalaxy.core.detector import c_repo_macro_body_calls

        rels = sorted({*self.stem_map.values(), *self.ram_cache.keys()})
        c_rels = [r for r in rels if Path(r).suffix.lower() in self._C_SOURCE_EXTS]

        def texts():
            for rel in c_rels:
                try:
                    yield read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        return c_repo_macro_body_calls(texts())

    def _c_repo_defines(
        self,
    ) -> tuple[frozenset[str], frozenset[str], dict[str, tuple[frozenset[str], frozenset[str]]]]:
        """#11876: include-scoped C/C++ `#define` tables per C-family source."""
        from gitgalaxy.core.c_macros import c_repo_macro_scopes

        rels = sorted({*self.stem_map.values(), *self.ram_cache.keys()})
        c_rels = [r for r in rels if Path(r).suffix.lower() in self._C_SOURCE_EXTS]
        if not c_rels:
            return frozenset(), frozenset(), {}

        partial: set[str] = set()  # read only up to the limit: names past it may still be used

        def items():
            for rel in c_rels:
                path = self.root / self.disk_paths.get(rel, rel)
                try:
                    if path.stat().st_size >= 2_000_000:
                        partial.add(rel)
                    yield rel, read_source(path, limit=2_000_000).text
                except OSError:
                    continue

        scopes = c_repo_macro_scopes(items(), used_only=True, partial=partial)
        return frozenset(), frozenset(), scopes

    def _extract_features_parallel(self):
        """
        Phase 1: Parallel Extraction & Asset Filtering via Multi-Core Map-Reduce.

        Dispatches the physical file paths to the isolated worker pool (bypassing the GIL).
        As the workers complete their high-speed regex extraction, this method consumes the
        futures dynamically to prevent O(N^2) polling wait states. It catches structural
        saturations (ReDoS), logs processing telemetry, and aggregates the extracted
        Structural Signatures into the global RAM cache.
        """
        total_files = len(self.stem_map)
        logger.info(f"PASS_1: Optical sequence initiated for {total_files} artifacts via ProcessPoolExecutor.")

        if total_files == 0:
            return

        max_workers = resolve_max_workers()

        current_log_level = logging.getLogger().getEffectiveLevel()
        # DEFENSIVE UI: Mute the initialization spam from the 16-32 worker cores unless in debug mode
        worker_log_level = logging.DEBUG if current_log_level == logging.DEBUG else logging.WARNING
        completed_count = 0

        initargs = (
            str(self.root),
            self.config,
            self.ext_tally,
            worker_log_level,
            self.git_tracked_files,
            self.census,
            os.environ.get("GITGALAXY_ASSESS_OFFLINE") == "1",
            self._c_repo_macro_args(),
            self._c_repo_unset_toggles(),
            self._c_repo_macro_calls(),
            self._c_repo_macro_body_funcs(),
            self._c_repo_defines(),
            *self._agc_program_tables(),
        )
        # #3913: never more workers than files, and none at all for a small scan (or a pinned
        # single worker) -- the files are extracted in this process, by the same worker code.
        max_workers = min(max_workers, total_files)
        inline = (max_workers == 1 or total_files <= _INLINE_MAX_FILES) and _can_run_inline()
        if not inline and total_files >= _PRECOMPILE_MIN_FILES:
            _precompile_for_fork(self.config.get("LANGUAGE_DEFINITIONS", {}), self.ext_tally)
        pool: Any = (
            _InlineExecutor(_init_worker, initargs)
            if inline
            else concurrent.futures.ProcessPoolExecutor(
                max_workers=max_workers, initializer=_init_worker, initargs=initargs
            )
        )
        # #3189: warm the page cache in path order ahead of the (largest-first) pool; cold HDD scans
        # otherwise pay one seek per file. Cache-only: no byte it reads reaches the scan.
        prefetcher = start_prefetch(
            str(self.root),
            (
                (str(self.root / self.disk_paths.get(rel, rel)), self.file_size_map.get(rel, 0))
                for rel in self.stem_map.values()
                if not inline
            ),
        )
        with pool as executor, prefetcher:
            # Map futures to their file paths in a tracking dictionary.
            # #3175: submit LARGEST-FIRST (LPT scheduling). A single mega-file can be
            # 10-40% of a mega-repo's extraction wall; if it is dequeued late the pool
            # stalls on one worker while the rest idle. Dispatching by descending byte
            # size lets the heaviest file overlap all other work, bounding the tail.
            # This reorders *dispatch only* -- results are re-keyed to path order after
            # the pool drains (self.ram_cache re-sort below), so no output byte moves.
            # Ties and any size-less incremental entries fall back to stem_map (path)
            # order via the stable sort + .get(..., 0) default.
            dispatch_order = sorted(
                self.stem_map.values(),
                key=lambda p: self.file_size_map.get(p, 0),
                reverse=True,
            )
            # #3815: the worker opens the on-disk name; its result is keyed by the stored (NFC) path.
            active_futures = {
                executor.submit(_process_file_worker, self.disk_paths.get(rel_path, rel_path)): rel_path
                for rel_path in dispatch_order
            }

            # #11022: GITGALAXY_FILE_COST_OUT=<path> records each file's worker CPU and outcome for the scan-cost gate
            # (tests/tools/scan_cost_gate.py). Off by default: one dict entry per file, written once after the loop.
            file_cost_out = os.environ.get("GITGALAXY_FILE_COST_OUT")
            file_costs: dict[str, list[Any]] | None = {} if file_cost_out else None
            # THE STARVATION MONITOR (Event-Driven Generator)
            # as_completed yields instantly upon future completion, averting O(N^2) polling wait states.
            try:
                # THE FIX: Removed `timeout=60.0`. Python's timeout is an absolute mission timer,
                # not an idle worker timer. Massive repositories (80k+ files) take more than
                # 60 seconds to scan end-to-end. Infinite loops are now prevented
                # natively by the 1500-char Line Limiter and strict Regex bounds.
                for future in concurrent.futures.as_completed(active_futures):
                    rel_path = active_futures.pop(future)
                    completed_count += 1
                    prefetcher.note_done(self.file_size_map.get(rel_path, 0))

                    if completed_count % 50 == 0:
                        logger.debug(f"PROGRESS: Surveyed {completed_count}/{total_files} coordinates.")

                    try:
                        res = future.result()
                        status = res["status"]
                        if file_costs is not None:
                            file_costs[rel_path] = [status, round(res.get("cpu_time", 0.0), 4), res.get("reason")]

                        if status == "success":
                            self.ram_cache[rel_path] = res["data"]

                            if self.config.get("FILE_SPEED"):
                                p_times = res.get("phase_times", {})
                                for phase, duration in p_times.items():
                                    self.file_speed_telemetry["phase_totals"][phase] += duration
                                self.file_speed_telemetry["file_count"] += 1

                            if self.config.get("SPLICING_SPEED"):
                                process_time = res.get("processing_time", 0)

                                # 1. Always track the globally slowest files (bounded to save RAM)
                                self.splicing_telemetry["top_slowest"].append({"path": rel_path, "time": process_time})

                                # Keep the array tiny: Sort and truncate every 50 files
                                if len(self.splicing_telemetry["top_slowest"]) > 50:
                                    self.splicing_telemetry["top_slowest"].sort(key=lambda x: x["time"], reverse=True)
                                    self.splicing_telemetry["top_slowest"] = self.splicing_telemetry["top_slowest"][:10]

                                # 2. Cap Regex Telemetry at 5,000 files to save RAM
                                if not self.splicing_telemetry["regex_limit_reached"]:
                                    regex_stats = res["data"].pop("regex_telemetry", {})

                                    for regex_name, duration in regex_stats.items():
                                        self.splicing_telemetry["regex_totals"][regex_name] += duration

                                    self.splicing_telemetry["files_sampled"] += 1
                                    if self.splicing_telemetry["files_sampled"] >= 5000:
                                        self.splicing_telemetry["regex_limit_reached"] = True
                                        logger.warning(
                                            "SPLICING SPEED: 5,000 file sample reached. Halting regex telemetry (Global file speeds still tracking)."
                                        )

                        elif status == "parser_bypass":
                            logger.debug(
                                f"UNPARSABLE_BYPASS: '{rel_path}' lacks structural integrity. Relegating to Excluded Artifacts."
                            )
                            self.unparsable_files.append(
                                {
                                    "path": rel_path,
                                    "reason": res["reason"],
                                    "identity_confidence": res.get("identity_confidence", 0.0),
                                    "size_bytes": res.get("size_bytes", 0),
                                }
                            )
                            self._record_anomaly(rel_path, res["reason"])

                        elif status in ("filtered", "anomaly"):
                            self._record_anomaly(rel_path, res["reason"])

                    except Exception as e:
                        logger.error(f"WORKER_CRASH on {rel_path}: {e}")
                        self._record_anomaly(rel_path, f"Fatal Worker Crash: {e!s}")

            except concurrent.futures.TimeoutError as e:
                logger.error("\n" + "=" * 75)
                logger.error(" SYSTEM HALT: Worker Thread Starvation")
                logger.error(" All CPU workers have exceeded the 60.0s execution limit.")
                logger.error(" This indicates Catastrophic Backtracking (ReDoS) in the regex engine.")
                logger.error(" The following artifacts paralyzed the thread pool:")

                for future in active_futures:
                    stuck_file = active_futures[future]
                    logger.error(f"  -> TIMEOUT: {stuck_file}")

                    self._record_anomaly(stuck_file, "Thread Timeout (Regex ReDoS)")
                    self.unparsable_files.append(
                        {
                            "path": stuck_file,
                            "reason": "Thread Timeout (Regex ReDoS)",
                            "identity_confidence": 0.0,
                            "size_bytes": 0,
                        }
                    )

                logger.error("=" * 75 + "\n")
                logger.warning("Aborting synthesis to unfreeze the terminal. Please check the Anti-ReDoS shields.")

                executor.shutdown(wait=False, cancel_futures=True)
                raise TimeoutError("Mission aborted due to worker starvation (ReDoS or IPC Deadlock).") from e

        # as_completed() yields in whatever order workers happen to finish,
        # so every downstream consumer that iterates ram_cache (folder
        # dominant-language tallies, parsed_files construction, spatial
        # positioning, etc.) inherited that nondeterministic order. Re-key
        # into a stable, path-sorted dict once here so the entire rest of
        # the pipeline sees a deterministic sequence regardless of thread
        # scheduling.
        if file_costs is not None and file_cost_out:
            Path(file_cost_out).write_text(json.dumps(dict(sorted(file_costs.items())), indent=0), encoding="utf-8")
        self.ram_cache = dict(sorted(self.ram_cache.items()))
        self.file_speed_telemetry["phase_totals"] = dict(sorted(self.file_speed_telemetry["phase_totals"].items()))
        self.splicing_telemetry["regex_totals"] = dict(sorted(self.splicing_telemetry["regex_totals"].items()))
        self.splicing_telemetry["top_slowest"].sort(key=lambda x: (x["time"], x["path"]), reverse=True)

        # unparsable_files is appended to from the same as_completed() loop
        # (the "parser_bypass" branch above) as well as from the earlier
        # sequential filesystem walk, so it's a mix of stable and
        # nondeterministic ordering. Sorting it here, once both sources have
        # finished contributing, makes the "Unparsable Artifacts" report
        # order deterministic the same way ram_cache now is. This was missed
        # in the original ordering fix -- two back-to-back runs on the same
        # machine happened to interleave identically and masked it, but a
        # genuinely different machine (e.g. a CI runner) did not.
        self.unparsable_files.sort(key=lambda entry: entry["path"])
        # #4917: exclusions are never silent; the aperture names static-asset blobs as WARNINGs, the rest at DEBUG.
        if self.unparsable_files:
            logger.info(
                f"Excluded Artifacts: {len(self.unparsable_files)} files left out of the scan "
                "(listed with reasons in the audit report's 'Unparsable Artifacts'; --debug names each one)."
            )

        # Same nondeterminism, same fix: _record_anomaly() is called both from
        # the sequential Phase 0 walk and from this parallel loop, and
        # _summarize_anomalies() later turns iteration order directly into
        # the "unparsable_artifacts" list order.
        self.anomalies.sort(key=lambda entry: (entry["star"], entry["diagnostic"]))

    def _cpp_alias_tables(self) -> tuple[frozenset[str], dict[str, frozenset[str]], dict[str, str]]:
        """#6266: the class-typedef names, each header's foreign-type aliases, and unambiguous
        alias->target map (`call_resolver.class_alias_tables_full`) over the C++ headers of the scan."""
        if not any(f.get("lang_id") == "cpp" for f in self.parsed_files):
            return frozenset(), {}, {}
        rels = sorted({*self.stem_map.values(), *self.ram_cache.keys()})
        headers = [r for r in rels if Path(r).suffix.lower() in self._C_HEADER_EXTS]

        def texts():
            for rel in headers:
                try:
                    yield rel, read_source(self.root / self.disk_paths.get(rel, rel), limit=2_000_000).text
                except OSError:
                    continue

        return class_alias_tables_full(texts())

    def _resolve_function_calls(self, import_edges: dict[tuple[str, str], dict[str, Any]]) -> None:
        """#3328: resolve every function's calls_out_to against the whole repository.

        Runs after the import graph (step 3 of the ladder reads its edges). The
        per-step counts are logged here and kept on `fcall_stats` for #3331.
        """
        class_aliases, foreign_aliases, class_alias_targets = self._cpp_alias_tables()
        self.fcall_sites, self.fcall_stats = resolve_calls(
            self.parsed_files,
            self.network_sensor.dependency_edges,
            self.network_sensor.namespace_aliases,
            self.network_sensor.star_exports,
            class_aliases,
            foreign_aliases,
            class_alias_targets,
        )
        by_step = self.fcall_stats.get("by_step", {})
        logger.info(
            "Call Resolver: %d call pairs -> %s",
            len(self.fcall_sites),
            ", ".join(f"{k}={by_step[k]}" for k in sorted(by_step)) or "none",
        )
        # #3330: function-level PageRank / fan-in / fan-out / upstream from the
        # confident links, hung on each function for the recorders. New columns
        # only -- no file-level metric or risk score reads them.
        # #3200/#3201: the mainframe call graph (COBOL CALL, CICS LINK/XCTL, JCL
        # EXEC PGM=). Since #3237 its resolved edges enter the dependency graph
        # like #3333's function calls -- see invocation_resolver.py's header.
        # #10724: after `resolve_calls`, so a LINK/XCTL row never moves its rates.
        self.invocation_ambiguities = []
        self.call_sites, self.invocation_edges = resolve_invocations(self.parsed_files, self.invocation_ambiguities)
        self.invocation_edges += possible_links(
            self.parsed_files,
            program_index(self.parsed_files),
            import_edges,
            {(e["src"], e["dst"]) for e in self.invocation_edges},
        )
        self.fcall_sites += unit_call_sites(self.parsed_files, self.call_sites, self.fcall_sites)
        t_graph = time.time()
        attach_function_metrics(self.parsed_files, function_metrics(self.parsed_files, self.fcall_sites))
        logger.debug(f"⏱️ EXECUTION_TIME [Function Graph Metrics]: {time.time() - t_graph:.2f}s")
        # #3266: repo-wide unreferenced function detection + risk_dead_code scoring.
        dead_stats = attach_dead_code_metrics(
            self.parsed_files,
            self.fcall_sites,
            self.config.get("LANGUAGE_DEFINITIONS", {}),
        )
        self.processor.update_dead_code_risk(self.parsed_files)
        logger.info(
            "Dead Code Detector: %d/%d population functions unreferenced",
            dead_stats["unreferenced_functions_count"],
            dead_stats["population_functions_count"],
        )
        # #11522: call-graph yield topology (surrender sites, interruptible reach,
        # critical-section reach, yield-free regions).
        t_yield = time.time()
        self.yield_topology_summary = attach_yield_topology(self.parsed_files, self.fcall_sites)
        logger.debug(f"⏱️ EXECUTION_TIME [Yield Topology]: {time.time() - t_yield:.2f}s")
        # #11523: call-graph deadline propagation (carried / dropped / absent / re-created + frontier depth).
        t_deadline = time.time()
        self.deadline_propagation_summary = attach_deadline_propagation(self.parsed_files, self.fcall_sites)
        logger.debug(f"⏱️ EXECUTION_TIME [Deadline Propagation]: {time.time() - t_deadline:.2f}s")
        # #11524: per-file and per-repo time-blindness grade (exposure without temporal control).
        t_blind = time.time()
        self.time_blindness_summary = attach_time_blindness(self.parsed_files, self.deadline_propagation_summary)
        logger.debug(f"⏱️ EXECUTION_TIME [Time-Blindness Grade]: {time.time() - t_blind:.2f}s")

    def _dockerfile_stage_names(self) -> set[str]:
        """Lowercased `FROM <image> AS <stage>` names across every Dockerfile in the scan (#4982).

        Read from disk on demand (only when a Dockerfile token reaches the radar), so the answer is the same
        for a fresh and an incrementally rehydrated scan and no per-file field has to be persisted.
        """
        stage_re = self.config.get("LANGUAGE_DEFINITIONS", {}).get("dockerfile", {}).get("rules", {}).get("class_start")
        if not hasattr(stage_re, "finditer"):
            stage_re = _DOCKERFILE_STAGE_RE
        names: set[str] = set()
        for path, meta in self.ram_cache.items():
            if str(meta.get("lang_id", "")).lower() != "dockerfile":
                continue
            try:
                text = read_source(self.root / path).text
            except OSError:
                continue
            for m in stage_re.finditer(text):
                if m.lastindex and m.group(1):
                    names.add(m.group(1).lower())
        return names

    def _declared_dependency_names(self) -> set[str]:
        """Lower-cased dependency names declared by the scan's manifests (#4547).

        The typosquat radar's CRITICAL level requires the suspect to be one of these.
        A manifest that cannot be read contributes nothing (the radar degrades to
        WARNING, never to a false CRITICAL).
        """
        from gitgalaxy.security.manifest_parser import (
            SUPPORTED_MANIFEST_FILENAMES,
            SUPPORTED_MANIFEST_SUFFIXES,
            UniversalManifestSlicer,
        )

        names: set[str] = set()
        disk_paths = getattr(self, "disk_paths", {}) or {}
        for rel_path in getattr(self, "stem_map", {}).values():
            path = Path(rel_path)
            if path.name not in SUPPORTED_MANIFEST_FILENAMES and path.suffix not in SUPPORTED_MANIFEST_SUFFIXES:
                continue
            try:
                _, deps = UniversalManifestSlicer.slice_manifest(self.root / disk_paths.get(rel_path, rel_path))
            except Exception as exc:
                # An unreadable manifest only lowers the alert level.
                logger.debug(f"typosquat radar: could not read manifest {rel_path}: {exc}")
                continue
            for dep in deps:
                low = str(dep).lower()
                names.update({low, low.replace("_", "-"), low.replace("-", "_")})
        return names

    def _resolve_dependency_graph(self):
        """
        Pass 1.5: Optimized relational token aggregation & Fuzzy Suffix Matching.
        Defused O(N^2) Bomb using O(1) Pre-Sliced Suffix Hash Maps.
        """
        logger.info("PASS_1.5: Resolving import graphs via O(1) Pre-computed Suffix Hash Maps...")

        self.popularity_scores = dict.fromkeys(sorted(self.stem_map.values()), 0)
        repo_file_paths = sorted(set(self.stem_map.values()))

        # --- O(1) SUFFIX MAP ---
        suffix_map = {}
        stem_to_paths = {}

        # #2871 (#2540's residue): a case-folded view of the same suffix keys,
        # held per case-insensitive-resolution language and holding only that
        # language's own files -- the orchestrator's twin of
        # network_risk_sensor's `_build_folded_resolution_map`. #2540 taught
        # the sensor's graph (the one pagerank and the recorded `popularity`
        # column read) that haskell's necessarily-capitalised `import B` binds
        # b.hs, but THIS resolver -- the one the Contextual Baseline Fix reads
        # to decide whether an imported file's orphans are wiped -- kept its
        # exact-case fast path and a stem fallback whose `len(stem) >= 3`
        # guard rejects `b`. So every column a reviewer could see said the
        # chain resolved while the debt wipe never ran (keyword-rosetta
        # haskell a/b/c: unreferenced_by_name 3 where every other language
        # reads 0, risk_tech_debt 97 against a stratum median of 30).
        folded_suffix_map: dict[str, dict[str, list[str]]] = {}

        for repo_file in repo_file_paths:
            s = Path(repo_file).stem.lower()
            if s not in stem_to_paths:
                stem_to_paths[s] = []
            stem_to_paths[s].append(repo_file)

            fold_lang = str(self.ram_cache.get(repo_file, {}).get("lang_id", "")).lower()
            folded = folded_suffix_map.setdefault(fold_lang, {}) if fold_lang in CASE_INSENSITIVE_IMPORT_LANGS else None

            norm_repo = repo_file.replace("\\", "/")
            repo_no_ext = norm_repo.rsplit(".", 1)[0] if "." in Path(norm_repo).name else norm_repo

            parts_ext = norm_repo.split("/")
            for i in range(len(parts_ext)):
                suffix = "/".join(parts_ext[i:])
                if suffix not in suffix_map:
                    suffix_map[suffix] = []
                suffix_map[suffix].append(repo_file)
                if folded is not None:
                    folded.setdefault(suffix.lower(), []).append(repo_file)

            parts_no_ext = repo_no_ext.split("/")
            for i in range(len(parts_no_ext)):
                suffix = "/".join(parts_no_ext[i:])
                if suffix not in suffix_map:
                    suffix_map[suffix] = []
                if repo_file not in suffix_map[suffix]:
                    suffix_map[suffix].append(repo_file)
                if folded is not None and repo_file not in folded.setdefault(suffix.lower(), []):
                    folded[suffix.lower()].append(repo_file)

        stop_stems = {
            "text",
            "type",
            "types",
            "param",
            "params",
            "index",
            "main",
            "data",
            "util",
            "utils",
            "config",
            "common",
            "core",
            "base",
            "app",
            "model",
            "models",
            "schema",
            "style",
            "styles",
            "global",
            "env",
            "helper",
            "helpers",
            "constants",
            "init",
            "setup",
            "view",
            "testing",
            "compat",
            "api",
            "tools",
            "format",
            "os",
            "sys",
            "math",
            "time",
            "datetime",
            "json",
            "csv",
            "pickle",
            "copy",
            "warnings",
            "collections",
            "itertools",
            "functools",
            "numpy",
            "pytest",
            "cython",
            "typing",
            "io",
        }

        # --- THE REGEX OPTIMIZATION ---
        import_cleaner = re.compile(
            r"^(?:#\s*include|%\s*include|import|export import|from|require|use|source)\s*",
            re.IGNORECASE,
        )

        external_imports_tally = {}  # <--- NEW: Track external dependencies
        # Languages whose `.`-led tokens are local by construction: Rust's
        # `./name` module declarations (#3554) and Python's relative imports,
        # including the `.name` form `relative_import_groups` records.
        # A path that names the current crate/module (Rust `crate::`, `self::`,
        # `super::`) is local by the language's own keyword -- never a package a
        # typosquat could mimic (#3595 made `crate::a::{B, C}` full paths).
        local_path_prefixes = {
            lid: tuple(ldef.get("local_import_prefixes") or ())
            for lid, ldef in self.config.get("LANGUAGE_DEFINITIONS", {}).items()
            if isinstance(ldef, dict) and ldef.get("local_import_prefixes")
        }
        local_module_langs = {
            lid
            for lid, ldef in self.config.get("LANGUAGE_DEFINITIONS", {}).items()
            if isinstance(ldef, dict) and (ldef.get("local_module_capture_group") or ldef.get("relative_import_groups"))
        }

        declared_deps = self._declared_dependency_names()

        # #4982: the project's own namespaces, built lazily. Ada child units hang off a root unit the
        # project's own files define (`alire-roots.ads` -> `alire`); a Dockerfile `--from=` token naming
        # an `AS` stage of any Dockerfile in the project is a stage, not an image.
        project_units: dict[str, Any] = {}

        def _names_project_unit(token: str, ext: str, path: str) -> bool:
            ext = ext.lower()
            if ext in ADA_EXTENSIONS:
                if "ada_roots" not in project_units:
                    project_units["ada_roots"] = ADA_STANDARD_ROOTS | {
                        Path(p).stem.lower().split("-", 1)[0]
                        for p in self.ram_cache
                        if Path(p).suffix.lower() in ADA_EXTENSIONS
                    }
                return token.replace(".", "/").split("/", 1)[0].lower() in project_units["ada_roots"]
            if str(self.ram_cache[path].get("lang_id", "")).lower() == "dockerfile":
                if "stages" not in project_units:
                    project_units["stages"] = self._dockerfile_stage_names()
                return token.lower() in project_units["stages"] or token.isdigit()
            return False

        for rel_path, meta in self.ram_cache.items():
            raw_imports = sorted(meta.get("raw_imports", set()))
            # #2988: the importing file's own extension, used to reject
            # cross-language matches when the import token carries no extension
            # of its own (bare module imports: Python/JS `import base64`).
            importer_ext = Path(rel_path).suffix
            importer_def = self.config.get("LANGUAGE_DEFINITIONS", {}).get(str(meta.get("lang_id", "")).lower(), {})
            own_file = rel_path if importer_def.get("import_never_names_itself") else None
            for raw_import in raw_imports:
                clean_path = import_cleaner.sub("", raw_import.strip())
                if "from" in clean_path:
                    clean_path = clean_path.split("from")[-1]

                # #3815: the stored paths are NFC, so the name the source spells is compared in NFC too.
                clean_path = nfc(clean_path.strip("<>\"'; ()").replace("\\", "/"))
                if not clean_path:
                    continue

                if "." in clean_path and "/" not in clean_path:
                    ext_guess = "." + clean_path.rsplit(".", 1)[-1].lower()
                    if ext_guess not in self.ext_tally:
                        clean_path = clean_path.replace(".", "/")

                # #4982: a `./x` / `../x` token is a filesystem path inside the project, whatever
                # the prefix-stripped remainder looks like (`math/Vector2.js`): never a package.
                is_relative_path = clean_path.startswith(("./", "../"))
                clean_path = clean_path.lstrip("./")
                if not clean_path:
                    continue

                matched_internal = False  # <--- NEW: Flag to verify if import is local

                # --- FAST PATH 1: O(1) Suffix & Exact Match ---
                # `own_file` is never credited (#11127, `import_never_names_itself`): Bugzilla's CGI.pm doing
                # `use base qw(CGI)` names the CPAN module. Its stem still keeps the token off the external list.
                # #2988: guard by the IMPORTING file's language, the same way the
                # stem fallback below guards by token extension (#2684). Without it
                # an extensionless bare import (`import base64` in a .py) matches the
                # extensionless suffix key "base64", which lumps every same-stemmed
                # file across languages -- so Python's stdlib base64 credited curl's
                # C `lib/curlx/base64.c`, spuriously firing the Contextual Baseline
                # Fix and the api_exposure network multiplier. The token itself is
                # often extensionless (Python/JS module imports), so the token-ext
                # guard can't catch this; the importer's own extension can.
                if clean_path in suffix_map:
                    for target_path in suffix_map[clean_path]:
                        if not _extensions_can_name_the_same_file(importer_ext, Path(target_path).suffix):
                            continue
                        self.popularity_scores[target_path] += target_path != own_file
                        matched_internal = True

                # --- FAST PATH 2: O(1) Python Package Resolution ---
                if not matched_internal:
                    init_path = clean_path + "/__init__"
                    if init_path in suffix_map:
                        matched_internal = True
                        for target_path in suffix_map[init_path]:
                            self.popularity_scores[target_path] += target_path != own_file

                # --- FAST PATH 1c (#2871 / #2540): case-folded retry ---
                # Only after every exact-case form missed, only for a file
                # whose language resolves imports case-insensitively, and
                # only against that language's own files -- the same three
                # conditions as the sensor's Stage 1c, so the two resolvers
                # agree on the edge the Contextual Baseline Fix is gated on.
                if not matched_internal:
                    fold_lang = str(meta.get("lang_id", "")).lower()
                    lang_map = folded_suffix_map.get(fold_lang) if fold_lang in CASE_INSENSITIVE_IMPORT_LANGS else None
                    if lang_map:
                        for target_path in lang_map.get(clean_path.lower(), ()):
                            self.popularity_scores[target_path] += target_path != own_file
                            matched_internal = True

                # --- THE FALLBACK: Stem Matching ---
                if not matched_internal:
                    guess_stem = Path(clean_path).stem.lower()
                    token_ext = Path(clean_path).suffix
                    if guess_stem in stem_to_paths and guess_stem not in stop_stems and len(guess_stem) >= 3:
                        for target_path in stem_to_paths[guess_stem]:
                            if clean_path in target_path or guess_stem == clean_path or "/" not in clean_path:
                                # #2684: the third clause is true of EVERY bare
                                # filename, so without this guard one token
                                # credits every same-stemmed file in the whole
                                # scan, across languages and repositories.
                                # #2988: fall back to the IMPORTER's extension when
                                # the token itself is extensionless (bare module
                                # imports), so a Python `import base64` cannot credit
                                # curl's C `base64.c` via the shared "base64" stem.
                                guard_ext = token_ext or importer_ext
                                if guard_ext and not _extensions_can_name_the_same_file(
                                    guard_ext, Path(target_path).suffix
                                ):
                                    continue
                                self.popularity_scores[target_path] += target_path != own_file
                                matched_internal = True

                # ---> NEW: LOG EXTERNAL IMPORTS <---
                # #3554: a declared local module (`./name` from a language's
                # `local_module_capture_group`) or a Python relative import
                # (`.name`, `..pkg.mod`) is never an external package -- the
                # typosquat radar read cython's `from . import Options` as a
                # package mimicking `Option`.
                if (
                    not matched_internal
                    and not (raw_import.startswith(".") and str(meta.get("lang_id", "")).lower() in local_module_langs)
                    and not raw_import.startswith(local_path_prefixes.get(str(meta.get("lang_id", "")).lower(), ()))
                ):
                    # #4547: the radar tests PACKAGE names. A system / standard header
                    # (`strings.h`~`string.h`, `<cstring>`~`<string>`) is a file path the
                    # toolchain supplies, and a Rust `a::b::item` path names an item inside
                    # a crate -- only its leading segment is the crate. A `name@version` ref
                    # (`actions/checkout@v3`) is the one package at two pins, so the pin is
                    # dropped before comparing.
                    radar_name = clean_path
                    if "::" in radar_name:
                        radar_name = radar_name.split("::", 1)[0]
                        if radar_name in ("std", "core", "alloc"):
                            continue
                        # A Rust path's first segment is a crate only if one is declared:
                        # otherwise it is an in-crate module (`use error::*;`, 2015-style
                        # paths), which would otherwise read as a crate mimicking `errors`.
                        # (A bare `extern crate name;` token has no `::` and stays eligible.)
                        if importer_ext == ".rs" and radar_name.lower() not in declared_deps:
                            continue
                    # A token that ends in `:` or holds whitespace is a parse artifact
                    # (an object-literal key read as an import), never a package name.
                    if radar_name.endswith(":") or any(c.isspace() for c in radar_name):
                        continue
                    if "@" in radar_name[1:]:
                        radar_name = radar_name[0] + radar_name[1:].split("@", 1)[0]
                    if radar_name.lower().endswith(HEADER_EXTENSIONS) or is_system_header(radar_name, importer_ext):
                        continue
                    # #4982: tokens that resolve to the project itself, not to a registry package.
                    if is_relative_path or _names_project_unit(radar_name, importer_ext, rel_path):
                        continue
                    # #4982: a dataset / include / copybook member of a platform with no package registry.
                    if is_no_registry_language(meta.get("lang_id", "")):
                        continue
                    if radar_name not in external_imports_tally:
                        external_imports_tally[radar_name] = []
                    external_imports_tally[radar_name].append(rel_path)

        # =========================================================================
        # ---> NEW: THE AIR-GAPPED TYPOSQUATTING RADAR <---
        # =========================================================================
        logger.info("PASS_1.5: Running Air-Gapped Typosquatting & Dependency Confusion Radar...")

        anchors = []
        orphans = []

        # 1. Separate Anchors (Used heavily) and Orphans (Used once)
        for ext_imp, paths in external_imports_tally.items():
            if len(paths) >= 3:
                anchors.append(ext_imp)
            elif len(paths) == 1:
                orphans.append((ext_imp, paths[0]))

        # 2. Fast Levenshtein Distance (Inline to avoid external dependencies)
        def _levenshtein(s1, s2):
            if len(s1) < len(s2):
                return _levenshtein(s2, s1)
            if len(s2) == 0:
                return len(s1)
            prev = range(len(s2) + 1)
            for i, c1 in enumerate(s1):
                curr = [i + 1]
                for j, c2 in enumerate(s2):
                    curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
                prev = curr
            return prev[-1]

        # ---> NEW: SymSpell O(1) Pre-Filter (Eliminates O(N^2) loops) <---
        def _get_deletes(word):
            deletes = {word}
            for i in range(len(word)):
                deletes.add(word[:i] + word[i + 1 :])
            return deletes

        anchor_index = {}
        for anchor_imp in anchors:
            if len(anchor_imp) < 5:
                continue
            for variant in _get_deletes(anchor_imp):
                if variant not in anchor_index:
                    anchor_index[variant] = set()
                anchor_index[variant].add(anchor_imp)

        from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG

        whitelist = APERTURE_CONFIG.get("TYPOSQUAT_WHITELIST", set())

        typosquat_hits = 0
        for orphan_imp, rel_path in orphans:
            # 1. The Project Override Shield & Length Shield
            if orphan_imp in whitelist or len(orphan_imp) < 5:
                continue

            # #4982: a stdlib module is supplied by the interpreter, so as the SUSPECT it is no squat
            # (`builtins`~`builtin`, MicroPython `ubinascii`~`binascii`). As an anchor it still counts.
            if is_stdlib_module(orphan_imp, Path(rel_path).suffix):
                continue

            # 2. O(1) Candidate Lookup (Only test strings in the exact same neighborhood)
            candidates = set()
            for variant in _get_deletes(orphan_imp):
                if variant in anchor_index:
                    candidates.update(anchor_index[variant])

            # #2988: iterate a SORTED candidate list, not the set. The loop breaks
            # on the first anchor within the distance threshold, so an unordered set
            # made the recorded "mimics <anchor>" nondeterministic when a token was
            # equidistant from two anchors (e.g. 'string:' -> 'string' vs 'strings').
            for anchor_imp in sorted(candidates):
                # 3. The Casing Shield (Developer typos, not malware)
                if orphan_imp.lower() == anchor_imp.lower():
                    continue

                # #4982: two classes of one package (`...tasks/InputFiles` / `.../InputFile`) are not two packages.
                if same_jvm_package(orphan_imp, anchor_imp, Path(rel_path).suffix):
                    continue

                # #4547: `build-options` and `build_options` are one package under -/_
                # folding (the registries treat the separators as equivalent), not a mimic.
                if orphan_imp.lower().replace("-", "_") == anchor_imp.lower().replace("-", "_"):
                    continue

                # 4. The OOP Interface Shield (Prevents 'IEmailer' vs 'Emailer')
                orphan_base = orphan_imp.split("/")[-1]
                anchor_base = anchor_imp.split("/")[-1]
                if orphan_base == f"I{anchor_base}" or anchor_base == f"I{orphan_base}":
                    continue

                # Ignore massive length differences to save CPU cycles
                if abs(len(orphan_imp) - len(anchor_imp)) > 2:
                    continue

                dist = _levenshtein(orphan_imp, anchor_imp)

                # 5. Dynamic Distance Threshold
                max_dist = 1 if min(len(orphan_imp), len(anchor_imp)) < 10 else 2

                if 0 < dist <= max_dist:
                    # #4547: CRITICAL needs a manifest-level match -- the suspect name is a
                    # declared dependency. An import-only near-match is a lead, not a verdict.
                    if orphan_imp.lower() in declared_deps:
                        logger.critical(
                            f"🚨 TYPOSQUATTING DETECTED: '{orphan_imp}' in {rel_path} closely matches anchor "
                            f"'{anchor_imp}' and is a declared dependency!"
                        )
                    else:
                        logger.warning(
                            f"Possible typosquat (import only, not in any manifest): '{orphan_imp}' in {rel_path} "
                            f"closely matches anchor '{anchor_imp}'."
                        )

                    # Inject the threat directly into the file's equations before Phase 2
                    if "equations" not in self.ram_cache[rel_path]:
                        self.ram_cache[rel_path]["equations"] = {}

                    self.ram_cache[rel_path]["equations"]["sec_homoglyphs"] = (
                        self.ram_cache[rel_path]["equations"].get("sec_homoglyphs", 0) + 1
                    )

                    if "metadata" not in self.ram_cache[rel_path]:
                        self.ram_cache[rel_path]["metadata"] = {}
                    self.ram_cache[rel_path]["metadata"]["alert"] = (
                        f"TYPOSQUATTING THREAT: '{orphan_imp}' mimics '{anchor_imp}'"
                    )

                    typosquat_hits += 1
                    break  # Move to next orphan

        if typosquat_hits > 0:
            logger.warning(f"Intercepted {typosquat_hits} typosquatting attempts via repository baseline analysis.")

        # #376: this count was previously only ever logged, never attached to
        # summary/ecosystem_audits -- record_keeper.py's typosquat_hits column
        # was always the fallback 0. summary doesn't exist yet at this point in
        # the pipeline (this runs in Phase 2, summary isn't built until Phase 8),
        # so stash it on self and fold it in once summary is assembled.
        self.typosquat_hits = typosquat_hits

        # Evict memory before Pass 2
        for meta in self.ram_cache.values():
            if "popularity_hits" in meta:
                del meta["popularity_hits"]

    def _calculate_risk_exposures(self):
        """
        Phase 3: Universal Exposure Framework & Signal Processing.

        Translates raw Structural Signatures into 18-point physical risk vectors (e.g., Tech Debt,
        Cognitive Load, State Flux). This pass applies architectural dampeners (like testing
        umbrellas and documentation shields), resolves test coverage graphs, and routes
        extracted metadata to the SignalProcessor for final heuristic scoring.
        """
        logger.info("PASS_2: Calculating structural impact and Tiered Normalization.")

        # ==============================================================
        # NEW: CALCULATE FOLDER CONTEXTS (For Domain Ontologies)
        # Tally the languages in every folder to find the dominant ecosystem
        # ==============================================================
        folder_tallies = {}
        for rel_path, meta in self.ram_cache.items():
            folder = str(Path(rel_path).parent)
            lang = meta.get("lang_id", "unknown")

            if folder not in folder_tallies:
                folder_tallies[folder] = {}
            folder_tallies[folder][lang] = folder_tallies[folder].get(lang, 0) + 1

        folder_dominant_langs = {}
        for folder, tallies in folder_tallies.items():
            if tallies:
                # The language with the most files wins the neighborhood. Ties
                # (equal file counts) break alphabetically by language name --
                # explicit and deterministic, rather than relying on whichever
                # key plain max() happens to see first.
                folder_dominant_langs[folder] = max(tallies.items(), key=lambda kv: (kv[1], kv[0]))[0]

        # --- NEW: CALCULATE THE GLOBAL TEST UMBRELLA ---
        total_loc = 0
        test_loc = 0

        # ==============================================================
        # ---> NEW: BUILD GLOBAL TOKEN TRACKER <---
        # ==============================================================
        self.used_tokens = set()
        for meta in self.ram_cache.values():
            self.used_tokens.update(meta.get("named_tokens", []))
        # ==============================================================

        # ==============================================================
        # ---> TEST COVERAGE MAPPING <---
        # Sweep the galaxy for test files and map their outbound calls
        # directly to the production functions they verify.
        # ==============================================================
        logger.info("PASS_2: Extracting Test Coverage Mapping...")
        test_coverage_map = self.network_sensor.extract_test_coverage_mapping(list(self.ram_cache.values()))
        # ==============================================================

        # ==============================================================
        # ---> NEW: CALCULATE INSTRUCTIONAL DENSITY MULTIPLIERS <---
        # Aggregate markdown heuristics to upgrade the doc_umbrella shields
        # ==============================================================
        instructional_multipliers = {}
        for rel_path, meta in self.ram_cache.items():
            if meta.get("lang_id") == "markdown":
                folder = str(Path(rel_path).parent).replace("\\", "/")
                if folder == ".":
                    folder = "__root__"

                eq = meta.get("equations", {})

                # Instructional Mass = Diagrams (10x) + Code Blocks (5x) + Headers (1x) + Links (0.5x)
                instructional_mass = (
                    (eq.get("lit_diagrams", 0) * 10.0)
                    + (eq.get("lit_code_blocks", 0) * 5.0)
                    + (eq.get("lit_headers", 0) * 1.0)
                    + (eq.get("lit_links", 0) * 0.5)
                )

                # Base Multiplier is 1.0. High-quality docs can double the shield (2.0)
                multiplier = 1.0 + min(instructional_mass / 50.0, 1.0)

                if folder not in instructional_multipliers or multiplier > instructional_multipliers.get(folder, 0.0):
                    instructional_multipliers[folder] = multiplier

        # Apply the multiplier to the existing doc_umbrellas
        for rel_path, meta in self.ram_cache.items():
            folder = str(Path(rel_path).parent).replace("\\", "/")
            if folder == ".":
                folder = "__root__"

            if "metadata" in meta and "doc_umbrella" in meta["metadata"]:
                base_shield = meta["metadata"]["doc_umbrella"]
                mult = instructional_multipliers.get(folder, 1.0)
                meta["metadata"]["doc_umbrella"] = min(base_shield * mult, 1.0)
        # ==============================================================

        for rel_path, meta in self.ram_cache.items():
            loc = meta.get("coding_loc", 0)
            total_loc += loc
            # Identify if the file lives in a test folder or is a test file
            if re.search(r"/tests?/|/testing/|\.test$", rel_path.lower()) or "test" in Path(rel_path).stem.lower():
                test_loc += loc

        # Calculate percentage of repo dedicated to testing
        umbrella_coverage = (test_loc / max(total_loc, 1)) * 100.0

        # Scale the bonus. Max out at 50.0 to clear the Sigmoid threshold for the whole project
        umbrella_bonus = min(umbrella_coverage * 2.0, 50.0)
        logger.info(
            f"UMBRELLA SHIELD: Repo test coverage is {umbrella_coverage:.1f}%. Applying +{umbrella_bonus:.1f} density bonus."
        )
        # -----------------------------------------------

        for rel_path, meta in self.ram_cache.items():
            # ---> NEW: INJECT THE FOLDER CONTEXT FOR THE SIGNAL PROCESSOR <---
            folder = str(Path(rel_path).parent)
            if "metadata" not in meta:
                meta["metadata"] = {}

            # Grab the winning language for this folder (defaulting to the file's own language)
            meta["metadata"]["folder_dominant_lang"] = folder_dominant_langs.get(folder, meta.get("lang_id", "unknown"))
            # -----------------------------------------------------------------

            # =================================================================
            # ---> #2536: RAW PRE-ADJUSTMENT SNAPSHOT <---
            # The Contextual Baseline Fix below rewrites api/unreferenced_by_name
            # IN PLACE for any imported file, which made the raw extraction
            # counts unrecoverable from the recorder DB (the #1096
            # cross-language control corpus needs them). Snapshot the affected
            # keys unconditionally BEFORE the adjustment runs so files the
            # adjustment never touches record raw == adjusted. Purely
            # additive: scoring still consumes the adjusted equations.
            # =================================================================
            pre_adjust_eq = meta.get("equations", {})
            # A rehydrated (delta) file arrives with its persisted raw snapshot, and its equations are
            # already adjusted: keep the snapshot rather than re-reading the adjusted counts as raw.
            if not meta.get("raw_pre_adjustment"):
                meta["raw_pre_adjustment"] = {
                    "api": pre_adjust_eq.get("api", 0),
                    "unreferenced_by_name": pre_adjust_eq.get("unreferenced_by_name", 0),
                }
            # =================================================================

            # =================================================================
            # ---> THE CONTEXTUAL BASELINE FIX <---
            # If the file is imported by the ecosystem, its "orphans" are actually its API.
            # =================================================================
            popularity = self.popularity_scores.get(rel_path, 0)
            if popularity > 0 and "equations" in meta:
                orphans = meta["equations"].get("unreferenced_by_name", 0)
                if orphans > 0:
                    # #2731: credit only the orphans the language's own `api`
                    # rule did NOT already count. A function that is both
                    # declared public and uncalled used to contribute twice --
                    # keyword-rosetta's `data/go/a.go` has three exported,
                    # uncalled functions and recorded raw_arch_api 3 + orphans 3
                    # = api 6, three functions for six units of public surface.
                    # The overlap is the common case, not the exception: a
                    # library's public functions are exactly the ones with no
                    # in-repo caller, so `risk_api_exposure` and
                    # `risk_documentation` (both read the adjusted `api`) were
                    # inflated most for the most library-shaped code.
                    #
                    # detector.py owns the overlap count -- it is a per-function
                    # name test against the api rule's own match lines, and the
                    # code text it needs is gone by the time we get here. A
                    # file-level `orphans - raw_api` subtraction would be wrong:
                    # a file's api hits also land on public classes, fields and
                    # grouped constants that are not functions at all, and would
                    # erase orphans the rule never saw.
                    already_public = min(meta.get("api_declared_orphans", 0), orphans)

                    # 1. Convert the dead weight into API Exposure
                    meta["equations"]["api"] = meta["equations"].get("api", 0) + (orphans - already_public)
                    # 2. Wipe the Technical Debt
                    #    Unconditional, and independent of the credit above: the
                    #    file is imported, so none of its orphans are dead weight
                    #    -- the already-public ones are simply surface the api
                    #    rule had counted already.
                    meta["equations"]["unreferenced_by_name"] = 0

                    # 3. Heal the function metadata
                    for func in meta.get("functions", []):
                        if func.get("usage_status") == 1:
                            # #2908 Phase 2, is_public source C: this credit
                            # firing (imported file, real orphan) is exactly
                            # the Contextual Baseline Fix's own definition of
                            # "actually public" -- set BEFORE the usage_status
                            # flip below, which stays untouched. OR'd with any
                            # existing True from detector.py's A/B sources
                            # (a name can be healed here AND api/export-list
                            # public at once; is_public is a union, never a
                            # double count).
                            func["is_public"] = True
                            func["usage_status"] = 0
            # =================================================================
            # ---> #2904: TIER-3 EXTERNAL-ENTRY-POINT RESCUE <---
            # A makefile is never imported (nothing `import`s a makefile; its
            # caller is a human typing `make all`, CI, or a Dockerfile), so its
            # popularity is STRUCTURALLY 0 and the tier-2 fix above can never
            # reach it -- every `.PHONY:` entry point falls through to
            # `risk_tech_debt`. But a `.PHONY:` target is a curated declaration
            # of the file's EXTERNAL interface, not dead weight. For a language
            # that opts in via `export_visibility: external_entry_points`, credit
            # its DECLARED entry-point orphans (`api_declared_orphans` -- the
            # orphans whose name sits on an api-rule line) the same way an
            # imported file's orphans are credited: clear them from the tech-debt
            # census. Only the declared portion moves -- a genuinely internal,
            # UNdeclared orphan target (never .PHONY, no in-repo caller) stays
            # real dead weight, so this cannot blind #2774. Gated on the tier-2
            # branch NOT firing (elif), so popularity>0 never double-runs it.
            # The honest census survives in `raw_pre_adjustment` above; only the
            # debt/surface classification moves, never the raw count.
            elif meta.get("exports_are_external_entry_points") and "equations" in meta:
                orphans = meta["equations"].get("unreferenced_by_name", 0)
                declared = min(meta.get("api_declared_orphans", 0), orphans)
                if declared > 0:
                    # No api credit: a declared entry point's own declaration
                    # line is already an api-rule hit, so `api` already carries
                    # it -- re-crediting would double-count. Just stop reading it
                    # as tech debt.
                    meta["equations"]["unreferenced_by_name"] = orphans - declared
                    for func in meta.get("functions", []):
                        # A unit that is already public (api/export source B) AND
                        # uncalled is exactly a declared external entry point --
                        # clear its unused flag (is_public source C analogue). An
                        # undeclared internal orphan (is_public False) is left
                        # flagged, so it keeps contributing to the census.
                        if func.get("usage_status") == 1 and func.get("is_public"):
                            func["usage_status"] = 0
            # =================================================================

            meta["temporal_telemetry"] = self.chronometer.get_file_history_metrics(rel_path)
            meta["authors"] = meta["temporal_telemetry"].get("authors", {})
            stem = Path(rel_path).stem.lower()

            # The Enterprise Bridge: Expanding sibling detection to catch Java/C# standards.
            # Because 'self.census' is global, this naturally bridges 'src/main' and 'src/test'
            # without writing brittle directory-parsing logic.
            test_patterns = self.config.get("TEST_NAMING_CONVENTIONS", [])
            sibling_candidates = [pattern.format(stem=stem) for pattern in test_patterns]
            meta["is_protected"] = any(cand in self.census for cand in sibling_candidates)

            # Pass the mapped test coverage data to the risk engine
            meta["test_coverage_map"] = test_coverage_map.get(rel_path, {})

            # #2909: hand the import fan-in to the risk engine. It was computed
            # above (the Contextual Baseline Fix) and written into the telemetry
            # payload thirty lines AFTER calculate_risk_vector ran, so
            # meta.get("popularity", 0) read 0 on every file, every scan -- the
            # popularity terms in api_exposure, verification and the threat
            # vector were dead. (documentation's multiplier was removed by
            # #2908 D4 in the same change, so it does NOT re-liven here.)
            meta["popularity"] = popularity

            # The Analysis Engine natively handles the Exposed Secret and Documentation bypass protocols.
            # We unconditionally route to the Signal Processor so it can execute the 18-point math.
            forensic_result = self.processor.calculate_risk_vector(
                meta, meta.get("equations", {}), umbrella_bonus=umbrella_bonus
            )

            # =========================================================
            # THE BASELINE SHIELD: APPLY STRUCTURAL IMPACT DAMPENERS
            # SignalProcessor handles % Risks, but Orchestrator handles raw Mass.
            # =========================================================
            mass_modifiers = self.config.get("PATH_MODIFIERS", {}).get("Structural Mass", [])
            mass_multiplier = 1.0

            # Normalize path for safe cross-platform regex matching
            search_path = rel_path.replace("\\", "/")
            for mod_regex, mod_val in mass_modifiers:
                if mod_regex.search(search_path):
                    mass_multiplier = mod_val
                    break  # First match wins

            # Apply the dampener to the physical mass
            forensic_result["file_impact"] = round(forensic_result.get("file_impact", 0.0) * mass_multiplier, 2)
            # =========================================================

            # =========================================================
            # REPLACE YOUR EXISTING TELEMETRY BLOCK WITH THIS
            # =========================================================
            telemetry_payload = forensic_result.get("telemetry", {})
            ghost_meta = meta.get("metadata", {})

            # Legacy Telemetry
            telemetry_payload["control_flow_ratio"] = meta.get("control_flow_ratio", 0.0)
            telemetry_payload["popularity"] = self.popularity_scores.get(rel_path, 0)

            # THE FIX: Replace the brittle regex ownership with the dominant Git author
            if meta.get("authors"):
                # Get the name of the author with the most commits
                dominant_author = max(meta["authors"], key=meta["authors"].get)
                telemetry_payload["ownership"] = dominant_author
            else:
                # Fallback to the comment regex if Git is dormant or unavailable
                telemetry_payload["ownership"] = ghost_meta.get("ownership", "Unknown Architect")

            # THE FIX: Conditionally inject historical metadata into the domain_context
            # ONLY if the PROJECT_OVERRIDES regex successfully extracted it.
            if "purpose" in ghost_meta:
                if "domain_context" not in telemetry_payload:
                    telemetry_payload["domain_context"] = {}
                telemetry_payload["domain_context"]["purpose"] = ghost_meta["purpose"]

            # Phase 1 Bayesian Optics Traceability (SBOM compliance)
            telemetry_payload["roadmap_locked"] = meta.get("prior_lock", False)
            telemetry_payload["identity_lock_tier"] = meta.get("lock_tier", 4)
            telemetry_payload["identity_confidence"] = meta.get("intensity", 0.0)
            telemetry_payload["identity_source_proof"] = meta.get("source_proof", "Discovery")
            telemetry_payload["threat_snippets"] = meta.get("threat_snippets", {})
            telemetry_payload["threat_sites"] = meta.get("threat_sites", {})
            telemetry_payload["threat_counts"] = meta.get("threat_counts", {})

            self.parsed_files.append(
                {
                    **meta,
                    "name": Path(rel_path).name,
                    "risk_vector": forensic_result["risk_vector"],
                    "hit_vector": forensic_result["hit_vector"],
                    "file_impact": forensic_result["file_impact"],
                    "telemetry": telemetry_payload,
                }
            )

        # ==================================================================
        # CRITICAL LEAKS: Synthetic Node Generation
        # Extract files flagged as secret leaks from the unparsable queue
        # and forcefully inject them into the parsed map for visualization.
        # ==================================================================
        leaks = []
        for cand in self.unparsable_files:
            if "CRITICAL LEAK" in cand.get("reason", ""):
                safe_path = cand.get("path", "").lower()
                # DEFENSIVE GUARD: Do not escalate mock cryptographic keys used in unit tests
                if "/test/" in safe_path or "/tests/" in safe_path or "mock" in safe_path or "dummy" in safe_path:
                    continue
                leaks.append(cand)

        # Remove them from Excluded Artifacts so they aren't double-counted in the summary
        self.unparsable_files = [
            cand for cand in self.unparsable_files if "CRITICAL LEAK" not in cand.get("reason", "")
        ]

        from gitgalaxy.metrics.signal_processor import SignalProcessor

        if leaks:
            logger.info(f"🚨 Escalated {len(leaks)} critical credential exposures onto the 3D map.")

        for leak in leaks:
            rel_path = leak["path"]
            logger.debug(f"Threat Escalation: Forcing {rel_path} onto the 3D Map!")

            synthetic_artifact = {
                "name": Path(rel_path).name,
                "path": rel_path,
                "lang_id": "plaintext",  # <-- Bypasses the Spectral Auditor as Static Assets
                "coding_loc": 1,
                "total_loc": 1,
                "classification": "critical_secret_leak",
                # Peg secrets_risk to 100% below, once the vector is sized to the live schema.
                "risk_vector": [0.0] * len(SignalProcessor.RISK_SCHEMA),
                "hit_vector": [0] * len(SignalProcessor.SIGNAL_SCHEMA),
                # ---> TOPOLOGY BASELINE <---
                # This makes the structural impact score massive and pushes all other files away
                "file_impact": 5000.0,
                "telemetry": {
                    "ownership": "Secrets Radar",
                    "domain_context": {"warning": "CRITICAL CREDENTIAL LEAK DETECTED"},
                    "identity_source_proof": "Aperture Security Override",
                    "identity_lock_tier": 0,
                },
            }

            if "secrets_risk" in SignalProcessor.RISK_SCHEMA:
                risk_idx = SignalProcessor.RISK_SCHEMA.index("secrets_risk")
                synthetic_artifact["risk_vector"][risk_idx] = 100.0

            if "sec_hardcoded_secrets" in SignalProcessor.SIGNAL_SCHEMA:
                idx = SignalProcessor.SIGNAL_SCHEMA.index("sec_hardcoded_secrets")
                synthetic_artifact["hit_vector"][idx] = 1

            self.parsed_files.append(synthetic_artifact)

        # ==================================================================
        # AI MODEL WEIGHTS: Binary Header Extraction
        # Extract large model binaries (.gguf, .safetensors) from the unparsable queue,
        # parse their metadata headers without loading them into RAM, and map them.
        # ==================================================================
        models = [cand for cand in self.unparsable_files if "AI MODEL WEIGHTS" in cand.get("reason", "")]

        self.unparsable_files = [
            cand for cand in self.unparsable_files if "AI MODEL WEIGHTS" not in cand.get("reason", "")
        ]

        if models:
            from gitgalaxy.metrics.tensor_scanner import TensorScanner

            tensor_scanner = TensorScanner(parent_logger=logger)

            for model in models:
                rel_path = model["path"]
                size_bytes = model.get("size_bytes", 0)
                full_path_str = str(self.root / self.disk_paths.get(rel_path, rel_path))  # #3815: on-disk name

                logger.info(f"🧠 TENSOR SCAN: Auditing local model weights for {rel_path}...")

                # Perform the zero-RAM binary header audit
                audit_results = tensor_scanner.audit_model(full_path_str)

                # Model weights are incredibly dense. We give them a massive file_impact.
                # 1 GB = ~100.0 impact points, capped at 10,000 to prevent breaking the 3D renderer.
                structural_impact_score = min((size_bytes / (1024 * 1024 * 1024)) * 100.0, 10000.0)

                synthetic_artifact = {
                    "name": Path(rel_path).name,
                    "path": rel_path,
                    "lang_id": "binary_threat",  # Forces it to render uniquely in the UI
                    "coding_loc": 1,
                    "total_loc": 1,
                    "classification": "ai_model_weights",
                    "risk_vector": [0.0] * len(SignalProcessor.RISK_SCHEMA),
                    "hit_vector": [0] * len(SignalProcessor.SIGNAL_SCHEMA),
                    "file_impact": max(structural_impact_score, 500.0),  # Minimum massive structural impact
                    "telemetry": {
                        "ownership": "Tensor Scanner",
                        "domain_context": {
                            "alert": "LOCAL MODEL WEIGHTS DETECTED",
                            "architecture": audit_results["architecture"],
                            "parameters": audit_results["parameters"],
                            "quantization": audit_results["quantization"],
                            "size_gb": f"{size_bytes / (1024**3):.2f} GB",
                        },
                        "identity_source_proof": "Tensor Scanner Header Extraction",
                        "identity_lock_tier": 0,
                    },
                }

                # Force the hit_vector to register as local compute so the AI Topology catches it
                if "llm_local_compute" in SignalProcessor.SIGNAL_SCHEMA:
                    idx = SignalProcessor.SIGNAL_SCHEMA.index("llm_local_compute")
                    synthetic_artifact["hit_vector"][idx] = 100  # Massive hit spike

                self.parsed_files.append(synthetic_artifact)

    def _prepare_target(self, target_input: str | Path) -> Path:
        """
        Validates the user's target input and constructs an ephemeral extraction environment if necessary.

        If the target is a compressed archive (.zip), this method generates a secure, isolated temporary
        directory in the host OS to unpack the contents. This ensures the engine can analyze
        cloud-downloaded repositories without permanently polluting the user's local file system.
        """
        input_path = Path(target_input)
        if not input_path.exists():
            raise InaccessibleArtifactError(f"Target missing: {target_input}")

        if input_path.suffix.lower() == ".zip":
            logger.info(f"ARCHIVE_DETECTED: Unpacking {input_path.name} to temporary lead shielding.")
            try:
                self.temp_dir = tempfile.mkdtemp(prefix="refraction_")
                self._clean_up_when_stopped()
                with zipfile.ZipFile(input_path, "r") as zip_ref:
                    # DEVIOUS SHIELD: Zip Bomb Protection (Max 5GB expansion)
                    MAX_SAFE_BYTES = 5 * 1024 * 1024 * 1024
                    total_uncompressed_size = sum(file_info.file_size for file_info in zip_ref.infolist())

                    if total_uncompressed_size > MAX_SAFE_BYTES:
                        raise ValueError(
                            f"Decompression bomb detected! Archive expands to {total_uncompressed_size} bytes."
                        )

                    zip_ref.extractall(self.temp_dir)
                return Path(self.temp_dir).resolve()
            except Exception as e:
                self.cleanup()
                raise InaccessibleArtifactError(f"Extraction failure: {e}") from e

        return input_path.resolve(strict=True)

    def _clean_up_when_stopped(self) -> None:
        """Remove the unpacked archive when the scan is told to stop (SIGTERM), which skips every `finally`."""
        import signal
        import threading

        if threading.current_thread() is not threading.main_thread():
            return  # only the main thread may set a handler
        owner, previous = os.getpid(), signal.getsignal(signal.SIGTERM)

        def stop(signum, _frame):
            if os.getpid() == owner:  # a forked worker inherits the handler, and must not delete what others read
                for worker in multiprocessing.active_children():  # they would wait for ever for a parent that is gone
                    worker.terminate()
                self.cleanup()
            signal.signal(signum, previous if callable(previous) else signal.SIG_DFL)
            os.kill(os.getpid(), signum)

        signal.signal(signal.SIGTERM, stop)

    def cleanup(self):
        """
        Executes a mandatory garbage collection routine to securely purge any ephemeral environments.

        Called within the `finally` block of the main orchestration loop. This guarantees that even
        if the pipeline experiences a catastrophic Out-Of-Memory (OOM) crash or a Regex Timeout,
        the system will recursively delete the temporary extraction directories, preventing disk bloat.
        """
        if self.temp_dir and Path(self.temp_dir).exists():
            try:
                shutil.rmtree(self.temp_dir)
            except Exception as e:
                logger.warning(f"CLEANUP_FAILED: Could not remove {self.temp_dir} ({e})")

    def _record_anomaly(self, path: str | Path, message: str):
        """Records failure telemetry."""
        name = Path(path).name
        logger.debug(f"ANOMALY: {name} | {message}")
        self.anomalies.append({"star": name, "diagnostic": message})

    def _summarize_anomalies(self, total_unparsable: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Bridges isolated worker failures back to the main thread's forensic ledger.

        Instead of halting the entire pipeline when a single file triggers an OS permission error,
        a binary saturation threshold, or a regex timeout, this method captures the diagnostic
        string and appends it to the global anomalies array for the final Audit Recorder payload.
        """
        summary: dict[str, Any] = {"size_limit": 0, "binary": 0, "unparsable": 0, "os_permissions": 0}
        unparsable_artifacts: list[str] = []

        # 1. Maintain the physical error tallies (I/O, Binary, OS)
        for a in self.anomalies:
            diag = a["diagnostic"].lower()

            if "massive" in diag or "size" in diag:
                summary["size_limit"] += 1
            elif "binary" in diag:
                summary["binary"] += 1
            elif "saturated" in diag or "syntax" in diag or "unparsable" in diag:
                summary["unparsable"] += 1
                # Grab the full file path and save it to our array
                unparsable_artifacts.append(a["star"])
            elif "permission" in diag or "os " in diag or "read error" in diag:
                summary["os_permissions"] += 1

        if unparsable_artifacts:
            summary["unparsable_artifacts"] = unparsable_artifacts

        # 2. Build the hierarchical composition_by_extension_and_reason
        composition: dict[str, dict[str, int]] = {}
        for unparsable in total_unparsable:
            path = unparsable.get("path", "")
            reason = unparsable.get("reason", "Unknown Reason")

            # Extract and normalize the extension using the engine's REGEX SHIELD
            ext = Path(path).suffix.lower()
            if not ext or len(ext) > 12 or not re.match(r"^\.[a-z0-9_\-+]+$", ext):
                ext = "no_extension"

            if ext not in composition:
                composition[ext] = {}
            if reason not in composition[ext]:
                composition[ext][reason] = 0

            composition[ext][reason] += 1

        # Sort extensions by total count, and reasons within them by count
        summary["composition_by_extension_and_reason"] = {
            ext: dict(sorted(reasons.items(), key=lambda x: x[1], reverse=True))
            for ext, reasons in sorted(composition.items(), key=lambda x: sum(x[1].values()), reverse=True)
        }

        return summary

    def _render_file_speed_chart(self):
        """Generates a terminal ASCII chart for macro file phases."""
        count = self.file_speed_telemetry["file_count"]
        if count == 0:
            return

        print("\n" + "=" * 75)
        print(" ⏱️  FILE SPEED (MACRO PHASE) TELEMETRY REPORT")
        print("=" * 75)
        print(f"\n [ CUMULATIVE TIME SPENT ACROSS {count} FILES ]")

        sorted_phases = sorted(
            self.file_speed_telemetry["phase_totals"].items(),
            key=lambda x: x[1],
            reverse=True,
        )
        max_time = sorted_phases[0][1] if sorted_phases else 1

        for phase, duration in sorted_phases:
            bar_len = int((duration / max_time) * 30)
            bar = "█" * bar_len
            avg_ms = (duration / max(count, 1)) * 1000
            print(f" {duration:.2f}s | {bar:<30} | {phase} (Avg: {avg_ms:.2f}ms/file)")

        print("=" * 75 + "\n")

    def _render_splicing_chart(self):
        """Generates a terminal ASCII chart for regex and file performance."""
        if not self.splicing_telemetry["top_slowest"]:
            return

        print("\n" + "=" * 75)
        print(" ⏱️  SPLICING SPEED TELEMETRY REPORT")
        print("=" * 75)

        print("\n [ TOP 10 SLOWEST FILES (Global Search) ]")

        # Ensure it's fully sorted before displaying
        sorted_files = sorted(
            self.splicing_telemetry["top_slowest"],
            key=lambda x: x["time"],
            reverse=True,
        )[:10]
        max_file_time = sorted_files[0]["time"] if sorted_files else 1

        for f in sorted_files:
            bar_len = int((f["time"] / max_file_time) * 30)
            bar = "█" * bar_len
            print(f" {f['time']:.3f}s | {bar:<30} | {f['path']}")

        sample_size = min(self.splicing_telemetry["files_sampled"], 5000)
        print(f"\n [ CUMULATIVE REGEX EXECUTION TIME (Sampled {sample_size} Files) ]")
        sorted_regex = sorted(
            self.splicing_telemetry["regex_totals"].items(),
            key=lambda x: x[1],
            reverse=True,
        )[:15]

        if sorted_regex:
            max_rx_time = sorted_regex[0][1]
            for name, duration in sorted_regex:
                bar_len = int((duration / max_rx_time) * 30)
                bar = "█" * bar_len
                print(f" {duration:.3f}s | {bar:<30} | {name}")
        else:
            print(" No regex telemetry collected.")

        print("=" * 75 + "\n")

    @staticmethod
    def _mainframe_completeness(repository_graph, db_path: str, repo_name: str | None) -> dict | None:
        """GalaxyIR.completeness() of the scan just recorded (#3506), or None.

        Only a scan holding COBOL, JCL, BMS or CSD has a mainframe skeleton to
        score; every other scan returns before the IR is imported or loaded.
        """
        if not any(f.get("lang_id") in _COMPLETENESS_LANGUAGES for f in repository_graph or ()):
            return None
        from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

        return load_galaxy_ir(Path(db_path), repo_name).completeness()

    def _get_git_audit(self) -> dict[str, str]:
        """
        Extracts forensic Git metadata (Commit SHA, Branch, Remote URL, Date) via subprocess.

        This metadata acts as the immutable anchor for the generated SHBOM (Structural Health
        Bill of Materials). It ensures that the resulting JSON/SQLite databases are cryptographically
        tied to a specific point in the repository's history for strict audit compliance.
        """
        audit = {
            "branch": "Unknown",
            "commit_hash": "Unknown",
            "remote_url": "Unknown",
            "latest_commit_date": "Unknown",
        }
        try:
            # 1. Commit Hash
            audit["commit_hash"] = subprocess.check_output(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                [_GIT_BIN, "rev-parse", "HEAD"],
                cwd=self.root,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=GIT_CALL_TIMEOUT_S,
            ).strip()

            # 2. Branch Name
            audit["branch"] = subprocess.check_output(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                [_GIT_BIN, "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=self.root,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=GIT_CALL_TIMEOUT_S,
            ).strip()

            # 3. Remote URL (The true identity of the repo)
            try:
                audit["remote_url"] = subprocess.check_output(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                    [_GIT_BIN, "config", "--get", "remote.origin.url"],
                    cwd=self.root,
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=GIT_CALL_TIMEOUT_S,
                ).strip()
            except subprocess.CalledProcessError:
                audit["remote_url"] = "Local Only (No Remote)"

            # 4. Last Commit Date (When the repo was last updated/pulled)
            audit["latest_commit_date"] = subprocess.check_output(  # noqa: S603 -- _GIT_BIN resolved, fixed args
                [_GIT_BIN, "log", "-1", "--format=%cd", "--date=iso-strict"],
                cwd=self.root,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=GIT_CALL_TIMEOUT_S,
            ).strip()

        except subprocess.TimeoutExpired as e:
            # Keep what git did say; the rest stays "Unknown".
            logger.warning(f"GIT_TIMEOUT: git did not answer within {e.timeout:.0f}s; the git audit is incomplete.")
        except (subprocess.CalledProcessError, FileNotFoundError):
            return {"status": "Not a Git repository (or Git not installed)"}

        audit["remote_url"] = redact_loose(audit["remote_url"])  # a CI clone keeps its token in the address
        return audit

    def _learn_from_unscanned(self, redactor: Redactor, records: tuple[Any, ...]) -> None:
        """Learn the secrets of settings files that the scan leaves out, such as an unsupported `.ini`: a scanned script's
        comment often repeats them. Nothing else of these files is kept, and none becomes a row. Password files such as `.env`,
        and files git ignores, are opened only with `--read-env-files`."""
        allowed = bool(self.config.get("APERTURE_CONFIG", {}).get(READ_ENV_FILES))
        excluded = (r for record in records if isinstance(record, list) for r in record if isinstance(r, dict))
        names = {str(r.get("path", "")) for r in excluded}
        names.update(getattr(self, "untracked_files", None) or ())
        closed = sorted(n for n in names if is_password_file(n))
        if allowed:
            names.update(_ignored_files(self.root))
        else:
            names.difference_update(closed)
            if closed:
                shown = ", ".join(redact_loose(n) for n in closed[:5]) + (" ..." if len(closed) > 5 else "")
                logger.warning(
                    f"PASSWORD FILES: {len(closed)} not opened ({shown}). A password that is also in your code may not be "
                    "recognized, and --fail-on-secrets did not check these files. --read-env-files reads them."
                )
        root = Path(self.root).resolve()
        left = _UNSCANNED_TOTAL_BYTES
        for name in sorted(n for n in names if _HOLDS_SETTINGS.search(n)):
            try:
                path = Path(on_disk(self.root, name))
                size = path.stat().st_size
                if not path.is_file() or size > _UNSCANNED_FILE_BYTES or not path.resolve().is_relative_to(root):
                    continue
                if size > left:
                    logger.warning(
                        "REDACTION: too many unscanned settings files; the secrets of some were not learned."
                    )
                    return
                left -= size
                declared = resolve_declared_encoding(name, self.config.get("SOURCE_ENCODING"))
                text = read_source(str(path), declared=declared).text
                settings = re.search(r"\.(?:ini|toml|conf|cfg|cnf|env|properties)\Z|(?:\A|/)\.env", name, re.I)
                redactor.learn(find_secrets(text, "ini" if settings else ""))
                redactor.learn(Found(frozenset(), frozenset(), frozenset(in_secret_file(name, text))))
            except (OSError, ValueError):
                continue

    def _redact_outputs(self, repository_graph: list[dict[str, Any]] | None, *records: Any) -> Redactor:
        """Take every recognized secret out of what the recorders are about to write.

        It runs once, after every import, call and program name is resolved on the true text, and before the first
        recorder. `KEEP_SOURCE_LITERALS` is the COBOL translator's own private scan, which needs the program's text.
        """
        redactor = Redactor()
        files = repository_graph or []
        keep = os.environ.get(KEEP_SOURCE_LITERALS) == "1"
        allowed = bool(self.config.get("APERTURE_CONFIG", {}).get(READ_ENV_FILES))
        for file_data in files:
            found = file_data.get("secret_values")
            closed = not allowed and is_password_file(file_data.get("path", ""))  # a row by its name only
            if (
                found is None and not keep and not closed
            ):  # an unchanged file of a delta scan: its rows may predate redaction
                try:
                    path = on_disk(self.root, file_data.get("path", ""))
                    declared = resolve_declared_encoding(file_data["path"], self.config.get("SOURCE_ENCODING"))
                    text = read_source(str(path), declared=declared).text
                    found = file_data["secret_values"] = find_secrets(text, file_data.get("lang_id"))
                except (OSError, KeyError, ValueError):
                    found = None
            redactor.learn(found)
            redactor.learn(find_secrets(file_data.get("path", ""), ""))
        for excluded in (r for record in records if isinstance(record, list) for r in record if isinstance(r, dict)):
            redactor.learn(find_secrets(str(excluded.get("path", "")), ""))  # a name can hold a token too
        if keep:
            for file_data in files:
                file_data.pop("secret_values", None)
            return redactor
        self._learn_from_unscanned(redactor, records)
        redactor.keep_names(
            [
                *(Path(f.get("path") or "").stem for f in files),
                *(t.get("program") or "" for t in self.transactions or ()),
            ]
        )
        redactor.settle(files)
        own = (self.network_sensor.dependency_edges, self.call_sites, self.invocation_edges, self.transactions)
        weak = {
            f.get("path"): values_regex(f["secret_values"].weak, bounded=True) for f in files if f.get("secret_values")
        }
        for site in (
            *self.call_sites,
            *(self.fcall_sites or ()),
        ):  # copies of a file's own rows, with its short secrets
            if isinstance(site, dict) and weak.get(site.get("src_path")):
                redactor.walk(site, weak[site["src_path"]])
        for record in (files, *records, *own, self.wrappers, self.fcall_sites, self.fcall_stats, self.skipped_folders):
            redactor.walk(record)
        return redactor

    def execute_incremental_scan(
        self,
        ram_cache: dict[str, Any],
        added: list[str],
        modified: list[str],
        deleted: list[str],
        db_output_path: str,
        baseline_excluded: list[dict[str, Any]] | None = None,
    ):
        """
        Executes a high-efficiency 'Continuous Delta' scan for CI/CD environments.

        Instead of re-scanning a 10,000-file repository for a 2-file PR, this method ingests
        the previous structural state from RAM/SQLite, evicts the deleted/modified files,
        and only runs the heavy regex optics on the newly added or changed files. It then
        triggers the 'Ripple Effect' to recalculate global Downstream Exposures and PageRank
        scores for the entire ecosystem before sealing the updated database.
        """
        start_time = time.time()
        logger.info(f"--- DELTA_IGNITION: {self.root.name} (v{self.version}) ---")

        try:
            # 1. Inject the surviving state
            self.ram_cache = ram_cache

            # 2. Rebuild the census from the tree exactly as a full scan does (Phase 0). The
            # census is stat-only (no file is read), so it is cheap, and it is the ONE place that
            # decides what is scanned, what is excluded and why: the intent lock (a manifest such
            # as pyproject.toml passes the extension gate only through it), the micro-mass quota,
            # NFC twins, disguised executables, and the excluded-artifacts list. A delta that
            # re-derived any of that by hand drifted from the full scan (#8774).
            self.guidestar.scan_project_config()
            self._build_file_census()

            # #3815: git names a changed file by its on-disk (maybe NFD) path; the baseline
            # stores it in NFC. Compare in NFC, or an NFD checkout's edit reads as a new file
            # beside the stale old one -- a rename that never happened.
            changed = {nfc(p) for p in (*added, *modified)}
            deleted_nfc = {nfc(d) for d in deleted}

            # Survivors: baseline entries the full census still dispatches. A deleted file, a file
            # that is now excluded, and a synthetic node a full scan regenerates (a credential
            # leak, a model-weights artifact) are all dropped here and re-derived below.
            self.ram_cache = {p: n for p, n in self.ram_cache.items() if p in self.stem_map and p not in deleted_nfc}
            for p in changed:
                if p not in self.stem_map:
                    logger.info(f"DELTA_EXCLUDED: {p} (a full scan's census leaves it out)")

            # Files the baseline scan dispatched but a worker or the statistical auditor excluded
            # carry their excluded row forward: they are not in the cache, and not re-scanned.
            carried: list[dict[str, Any]] = []
            seen_excluded = {u["path"] for u in self.unparsable_files}
            for row in baseline_excluded or []:
                path = row["path"]
                if path in self.stem_map and path not in changed and path not in seen_excluded:
                    carried.append(row)
            carried_paths = {r["path"] for r in carried}

            # 3. Target the New/Modified files (and any dispatched file the cache lacks) for Pass 1
            to_scan = {p for p in self.stem_map if p in changed or (p not in self.ram_cache and p not in carried_paths)}
            self.stem_map = {p: p for p in sorted(to_scan)}  # Instruct Pass 1 to ONLY process these

            # 4. Execute the Surgical Scan (Only parses new files)
            self._extract_features_parallel()

            # 5. The Ripple Effect (Recalculate Downstream Exposure for ALL files)
            self._restore_inline_mitigations()
            self.stem_map = {f: f for f in self.ram_cache.keys()}  # noqa: SIM118
            self._resolve_dependency_graph()
            self._calculate_risk_exposures()

            # Re-map the directed graph because nodes/edges have mutated (#3333:
            # imports, then calls, then metrics over both -- as a full scan does).
            import_edges = self.network_sensor.resolve_import_edges(
                self.parsed_files, unscanned=[u["path"] for u in self.unparsable_files]
            )
            self._resolve_function_calls(import_edges)
            self.parsed_files, network_macro = self.network_sensor.build_dependency_graph(
                self.parsed_files, confident_file_pairs(self.fcall_sites), import_edges, self.invocation_edges
            )

            # #3211-followup: the CICS transaction map, same resolution in delta mode.
            self.transactions = resolve_transactions(self.parsed_files)
            # #3313 step 3: idiom wrappers, resolved repo-wide the same way and
            # hung back on each defining file for the per-file report surfaces.
            self.wrappers = resolve_wrappers(self.parsed_files)
            attach_wrappers(self.parsed_files, self.wrappers)

            # 6. Audit Verification & Dependency Resolution
            repository_graph, unparsable_audits = self.auditor.audit(self.parsed_files)
            if repository_graph:
                repository_graph = self.model_auditor.audit_repository(
                    repository_graph, is_shadow_patch=self.config.get("SHADOW_PATCH_DETECTED", False)
                )
            # What a full scan reports as excluded: the census's, the workers', the baseline's
            # carried-forward rows, and the auditor's verdicts on this run.
            total_unparsable = sorted([*self.unparsable_files, *carried], key=lambda e: e["path"]) + unparsable_audits

            # The directory grouping (and the 3D layout) a full scan assigns after its audit.
            if repository_graph:
                repository_graph = self.spatial_mapper.map_repository(repository_graph)

            # 7. Synthesis and Database Forging
            summary = self.processor.summarize_galaxy_metrics(repository_graph, total_unparsable)
            summary["network_macro"] = network_macro
            if self.network_sensor.copy_libraries is not None:  # #4265: only when libraries are declared
                summary["copy_member_collisions"] = self.network_sensor.copy_collisions
                summary["copy_member_gaps"] = self.network_sensor.copy_gaps  # #4420
            if self.invocation_ambiguities:  # #4419: a shared PROGRAM-ID no member is named for
                summary["program_id_ambiguities"] = self.invocation_ambiguities
            if getattr(self, "yield_topology_summary", None) is not None:  # #11522: call-graph yield topology
                summary["yield_topology"] = self.yield_topology_summary
            if getattr(self, "deadline_propagation_summary", None) is not None:  # #11523: deadline propagation
                summary["deadline_propagation"] = self.deadline_propagation_summary
            if getattr(self, "time_blindness_summary", None) is not None:  # #11524: time-blindness grade
                summary["time_blindness"] = self.time_blindness_summary
            # #11520: repo-level guest / host / mixed classification with evidence sites.
            summary["dispatch_role"] = classify_repo_dispatch_role(repository_graph or [])
            # #11525: the clock card — per-repo temporal profile (rung, stance, shape mixture, budget, preference ordering).
            summary["clock_card"] = compute_clock_card(
                repository_graph or [],
                dispatch_role=summary["dispatch_role"],
                yield_topology=summary.get("yield_topology"),
                deadline_propagation=summary.get("deadline_propagation"),
                time_blindness_grade=(summary.get("time_blindness") or {}).get("grade"),
            )

            # #371/#1159: see the identical backfill in the main pipeline above.
            repo_macro = summary.get("repo_macro_species", {})
            for file_data in repository_graph or []:
                tel = file_data.setdefault("telemetry", {})
                tel["repo_z_score"] = repo_macro.get("z_score")
                tel["repo_macro_species"] = repo_macro.get("name", "Unclassified")

            # #376: see the identical backfill in the main pipeline above.
            summary["typosquat_hits"] = getattr(self, "typosquat_hits", 0)

            summary["ecosystem_audits"], _ = self._run_ecosystem_audits(repository_graph)

            # the anomaly roll-up a full scan merges into the summary (audit_binary_anomalies etc.)
            summary.setdefault("unparsable_files", {}).update(self._summarize_anomalies(total_unparsable))

            # the same suppression and gates as a full scan: a delta scan used to have no gate phase and exited 0
            self._apply_threat_suppression(repository_graph)
            self._enforce_policy_gates(repository_graph)

            session_meta: dict[str, Any] = {
                "engine": f"GitGalaxy Scope v{self.version} (Delta Mode)",
                "target": self.root.name,
                "timestamp": datetime.now(UTC).isoformat(),
                "duration_seconds": round(time.time() - start_time, 2),
                "target_directory": str(self.root.resolve()),
                "git_audit": self._get_git_audit(),  # Gets the NEW commit hash
                "missing_dependencies": missing_dependencies(),
                "zero_dependency_mode": any(missing_dependencies().values()),
            }

            self._redact_outputs(repository_graph, total_unparsable, summary, session_meta)
            self.db_recorder.record_mission(
                parsed_files=repository_graph,
                unparsable_files=total_unparsable,
                summary=summary,
                session_meta=session_meta,
                output_path=db_output_path,
                dependency_edges=self.network_sensor.dependency_edges,  # #2992
                call_sites=self.call_sites,  # #3200/#3201
                invocation_edges=self.invocation_edges,  # #3200
                transactions=self.transactions,  # #3211-followup
                wrappers=self.wrappers,  # #3313 step 3
                fcall_sites=self.fcall_sites,  # #3328
                call_resolution=self.fcall_stats,  # #3331
            )

            logger.info(
                f"--- DELTA_SUCCESS: {len(repository_graph)} files mapped in {session_meta['duration_seconds']}s ---"
            )

        except Exception as e:
            logger.critical(f"FATAL_DELTA_COLLAPSE: {e!s}", exc_info=True)
            raise
        finally:
            self.cleanup()


# ==============================================================================
# ORCHESTRATOR CORE: THE ENTRY POINT
# ==============================================================================


def main():
    from gitgalaxy.licensing import enforce_licensing_guard

    enforce_licensing_guard("GalaxyScope v2")

    import argparse
    import copy
    from pathlib import Path

    # Required for safe execution limits with the multiprocessing pool on Windows
    multiprocessing.freeze_support()

    # #247: every flag below that can ALSO be set via .galaxyscope.yaml's
    # `galaxyscope:` section defaults to None here, not a real "off" value
    # (False / 0.0 / a real int). argparse can't tell "flag not passed"
    # apart from "flag explicitly passed with a value that happens to look
    # like a default" -- an explicit `--max-systemic-threat 0.0` and simply
    # never passing the flag both used to produce args.max_systemic_threat ==
    # 0.0, so a YAML file setting the same key would silently clobber an
    # explicit CLI opt-out. None is a value none of these flags can ever
    # legitimately have from real parsing, so it's a safe "unset" sentinel.
    # _ARG_REAL_DEFAULTS (below, applied right after the YAML merge) is
    # where the actual default value gets substituted back in -- once, in
    # one place -- so every downstream reader of args.*/full_config still
    # sees a concrete value exactly as before.
    parser = argparse.ArgumentParser(description="GitGalaxy GalaxyScope v2")
    parser.add_argument("target", help="Path to repo or ZIP")
    parser.add_argument("--output", default=None, help="Optional output filename override")
    parser.add_argument("--debug", action="store_true", default=None, help="Turn on verbose Analytical logging")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Refuse every network call (also GITGALAXY_OFFLINE=1); the tiktoken download is refused by name.",
    )
    parser.add_argument(
        "--paranoid",
        action="store_true",
        default=None,
        help="Use the stricter credential-exposure thresholds (paranoid_threshold, paranoid_slope); other Security Lens thresholds are unchanged.",
    )

    # ---> NEW: THE SHADOW PATCH OVERRIDE <---
    parser.add_argument(
        "--shadow-patch-detected",
        action="store_true",
        default=None,
        help="Manual assertion that a shadow patch happened (no hash or version is compared). Adds an alert to files with file_impact > 0.5; assigns no threat class.",
    )

    parser.add_argument(
        "--shadow-patch-base",
        metavar="REF",
        default=None,
        help="Git ref to compare against: flags a file whose content changed since REF while its nearest "
        "package.json / pyproject.toml / Cargo.toml version did not (telemetry field `shadow_patch`; no threat class).",
    )

    # --- EXCLUSIVE RECORDER FLAGS ---
    parser.add_argument("--llm-only", action="store_true", default=None, help="Run ONLY the LLM recorder")
    parser.add_argument("--gpu-only", action="store_true", default=None, help="Run ONLY the GPU recorder")
    parser.add_argument(
        "--emit-gpu",
        action="store_true",
        default=None,
        help="Emit the <stem>_gpu.json visualization payload for GitGalaxy.io (off by default; #11655)",
    )
    parser.add_argument("--audit-only", action="store_true", default=None, help="Run ONLY the Audit recorder")
    parser.add_argument("--db-only", action="store_true", default=None, help="Run ONLY the native SQLite recorder")
    parser.add_argument("--sarif-only", action="store_true", default=None, help="Run ONLY the SARIF exporter")
    parser.add_argument("--sbom-only", action="store_true", default=None, help="Run ONLY the CycloneDX SBOM generator")
    parser.add_argument(
        "--ai-guardrails",
        action="store_true",
        default=None,
        help="Enable Phase 5 (AI Guardrails) for targets with an AI/agentic surface. "
        "Off by default; when off, the guardrail columns record NULL (not evaluated)",
    )
    parser.add_argument(
        "--fail-on-secrets",
        action="store_true",
        default=None,
        help="CI/CD Gate: Fail build if hardcoded secrets are detected",
    )
    parser.add_argument(
        "--max-systemic-threat",
        type=float,
        default=None,
        help=(
            "CI/CD Gate: fail the build if any file's structural magnitude x normalized blast radius exceeds "
            "this limit (0.0 to disable). NOTE (#3112): the basis changed from the removed Cumulative Risk "
            "composite to structural magnitude, so thresholds set before that change must be re-tuned."
        ),
    )
    parser.add_argument(
        "--incremental", type=str, metavar="DB_PATH", help="Path to baseline SQLite database for Delta Scanning"
    )
    parser.add_argument(
        "--baseline",
        type=str,
        metavar="COMMIT_SHA",
        default=None,
        help="Explicit baseline commit to rehydrate/diff against for --incremental. "
        "Default (unset) keeps the latest commit by date. Required for longitudinal "
        "history walks, where the DB holds many commits in arbitrary order (#2983).",
    )

    # --- DEPENDENCY AUDIT CACHE (incremental SBOM verification) ---
    parser.add_argument(
        "--dependency-cache",
        type=str,
        metavar="DB_PATH",
        default=None,
        help="Path to the persistent dependency-audit hash cache. Defaults to <target>/.gitgalaxy/dependency_cache.db",
    )
    parser.add_argument(
        "--no-dependency-cache",
        action="store_true",
        default=None,
        help="Disable the dependency-audit cache entirely (legacy capped-sampling SBOM audit)",
    )
    parser.add_argument(
        "--full-dependency-scan",
        action="store_true",
        default=None,
        help="Ignore the per-package fresh-scan budget and verify every dependency file this run",
    )
    parser.add_argument(
        "--dependency-scan-budget",
        type=int,
        metavar="N",
        default=None,
        help="Max cache-miss files freshly scanned per package per run (default 25; deferred files are disclosed and picked up next run)",
    )
    parser.add_argument(
        "--spec-alignment",
        action="store_true",
        default=None,
        help=(
            "Measure and report the Spec Alignment vector (#3111). OFF by default: it scores the fraction of "
            "functions NOT carrying a spec-tag traceability marker, so without that convention every file reads "
            "at ceiling and the vector is a constant. Enable it only if your codebase uses spec tags."
        ),
    )
    parser.add_argument(
        "--source-encoding",
        default=None,
        metavar="CODEC|GLOB=CODEC,...",
        help=(
            "The estate's declared code page (#3813), tried after a BOM, UTF-16 and strict UTF-8 and "
            "before the cp1252 / Latin-1 guesses: one codec for every file (e.g. shift_jis), or "
            "comma-separated GLOB=CODEC pairs, first match wins (e.g. 'legacy/**=cp1252,*.sjis=shift_jis'). "
            "In .galaxyscope.yaml, `source_encoding:` also takes a {glob: codec} map."
        ),
    )
    parser.add_argument(
        "--copy-libraries",
        default=None,
        metavar="FILE",
        help=(
            "The estate's COPY library concatenation (#4265): a JSON / YAML file mapping each library-name "
            "to its directories and each program glob to its SYSLIB search order (gitgalaxy/core/copy_libraries.py). "
            "A COPY then resolves to the first library in the program's order holding the member, "
            "`COPY X IN LIB` to that library only, and members found in several libraries are reported. "
            "Without it, same-named members are narrowed by language, program-ness and proximity."
        ),
    )
    parser.add_argument("--config", type=str, help="Path to project-level configuration file (e.g., .galaxyscope.yaml)")
    parser.add_argument(
        "--splicing-speed",
        action="store_true",
        default=None,
        help="Profile regex and file processing speeds (capped at 5000 files)",
    )
    parser.add_argument(
        "--file-speed",
        action="store_true",
        default=None,
        help="Profile the macro lifecycle phases of file processing",
    )
    parser.add_argument(
        "--include-vendor",
        action="store_true",
        default=None,
        help=(
            "Include vendored/third-party source directories (vendor/, third_party/, thirdparty/, "
            "and VendorDirectoryDetector matches) in the scan while still ignoring build, VCS, "
            "virtualenv, and package-manager trees (node_modules, .git, venv, dist, build)."
        ),
    )
    parser.add_argument(
        "--read-env-files",
        action="store_true",
        default=None,
        help="Let the scan open password files (.env, .netrc, .tfvars, .aws/credentials and the like) and settings files git ignores, to learn "
        "which values to hide in the reports. Off by default: without it the scan does not open them",
    )

    # The real default for each flag above once the YAML merge runs and it's
    # still unset -- kept as one table so adding a new overridable flag means
    # adding one line here, not re-deriving the sentinel-collision fix.
    _ARG_REAL_DEFAULTS = {
        "debug": False,
        "paranoid": False,
        "shadow_patch_detected": False,
        "shadow_patch_base": None,
        "llm_only": False,
        "gpu_only": False,
        "emit_gpu": False,
        "audit_only": False,
        "db_only": False,
        "sarif_only": False,
        "sbom_only": False,
        "ai_guardrails": False,
        "fail_on_secrets": False,
        "max_systemic_threat": 0.0,
        "spec_alignment": False,
        "no_dependency_cache": False,
        "full_dependency_scan": False,
        "dependency_scan_budget": 25,
        "splicing_speed": False,
        "file_speed": False,
        "include_vendor": False,
        "read_env_files": False,
    }

    args = parser.parse_args()

    # ---------------------------------------------------------
    # YAML Configuration File Interceptor
    # ---------------------------------------------------------
    # A named config that cannot be applied stops the run: it may hold the gates, and a scan without them must not pass.
    config_file_data = {}
    if args.config and HAS_PYYAML:
        import yaml

        try:
            with open(args.config) as f:
                config_file_data = yaml.safe_load(f) or {}
            section = config_file_data.get("galaxyscope", {}) if isinstance(config_file_data, dict) else None
            if not isinstance(section, dict):
                raise ValueError("expected a mapping, with a `galaxyscope:` mapping if that section is present")
            logging.info(f"⚙️ Loaded repository configuration from {args.config}")
        except Exception as e:
            logging.error(f"Failed to load config file {args.config}: {e}")
            sys.exit(1)
    elif args.config and not HAS_PYYAML:
        logging.error(
            f"Cannot read --config {args.config}: PyYAML is not installed. "
            "Install it with `pip install gitgalaxy[yaml]`, or drop --config."
        )
        sys.exit(1)

    # Map YAML configurations directly to argparse attributes if not overridden via CLI.
    # #247: `is None` -- not a truthy/falsy check -- because None is the only
    # value that means "the CLI didn't set this" now that every affected flag
    # above defaults to None instead of a real off-value.
    if "galaxyscope" in config_file_data:
        for key, val in config_file_data["galaxyscope"].items():
            arg_key = key.replace("-", "_")
            if hasattr(args, arg_key) and getattr(args, arg_key) is None:
                setattr(args, arg_key, val)

    # Neither the CLI nor the YAML file set these -- fall back to each
    # flag's real default now, in one place, so every downstream reader of
    # args.*/full_config sees a concrete value exactly as before #247.
    for arg_key, real_default in _ARG_REAL_DEFAULTS.items():
        if getattr(args, arg_key, None) is None:
            setattr(args, arg_key, real_default)

    # Computed after the YAML merge + real-default resolution above (not
    # before, as previously) so a .galaxyscope.yaml `debug: true` with no
    # --debug on the CLI actually takes effect instead of being silently
    # ignored because log_level had already been fixed before the YAML
    # value was ever applied to args.debug.
    log_level = logging.DEBUG if args.debug else logging.INFO

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        stream=sys.stderr,  # <--- THE FIX: Route logs to stderr so CI/CD catches them
        force=True,
    )

    logging.getLogger().setLevel(log_level)
    guard_logs()

    try:
        # ---------------------------------------------------------
        # 1. Target Identification
        # ---------------------------------------------------------
        # THE FIX: Resolve the path immediately so '.' becomes the actual folder name
        target_path = Path(args.target).resolve()
        project_name = target_path.name

        # ---> DEFAULT PROTOTYPING PATH <---
        # Hardcode your preferred testing directory here.
        # Leave as "" to default to your current terminal directory.
        DEFAULT_OUT_DIR = ""

        if args.output:
            out_arg = Path(args.output)
            # If it's an existing directory OR has no file extension, treat it as a target folder
            if out_arg.is_dir() or not out_arg.suffix:
                final_output = str(out_arg / f"{project_name}_galaxy.json")
            else:
                final_output = args.output
        else:
            if DEFAULT_OUT_DIR:
                final_output = str(Path(DEFAULT_OUT_DIR) / f"{project_name}_galaxy.json")
            else:
                final_output = f"{project_name}_galaxy.json"

        # ---------------------------------------------------------
        # 2. Config Resolution (#332/#333: gitgalaxy_config.py defaults ->
        #    .galaxyscope.yaml -> CLI, replacing the old 4-key-only
        #    APERTURE_CONFIG hand-merge) + the Domain Dialect Pre-Flight
        #    Patch (PROJECT_OVERRIDES, deliberately kept separate from the
        #    resolver per #332 -- it also patches LANGUAGE_DEFINITIONS,
        #    which is outside gitgalaxy_config.py's domain).
        # ---------------------------------------------------------
        base_langs = LANGUAGE_DEFINITIONS
        project_overrides = PROJECT_OVERRIDES

        # The pipeline-flag interceptor above already claims any YAML key
        # that matches an argparse dest (paranoid, fail-on-secrets, ...).
        # Strip those out before handing the rest to resolve_config(), so a
        # genuine gitgalaxy_config.py key typo still hard-errors (#332)
        # instead of colliding with pipeline flags living in the same
        # `galaxyscope:` YAML section.
        yaml_section = config_file_data.get("galaxyscope", {}) if isinstance(config_file_data, dict) else {}
        resolver_yaml_data = {key: val for key, val in yaml_section.items() if not hasattr(args, key.replace("-", "_"))}

        resolved = resolve_config(yaml_data=resolver_yaml_data)

        merged_langs = copy.deepcopy(base_langs)
        merged_aperture = resolved.APERTURE_CONFIG

        if project_name in project_overrides:
            logging.info(f"🌌 DIALECT DETECTED: Injecting Project Overrides for '{project_name}'")
            dialect_dict = project_overrides[project_name]

            for lang, overrides in dialect_dict.items():
                if lang == "_shield_":
                    if "exclude_dirs" in overrides:
                        if "IGNORED_DIRECTORIES" not in merged_aperture:
                            merged_aperture["IGNORED_DIRECTORIES"] = set()
                        merged_aperture["IGNORED_DIRECTORIES"].update(overrides["exclude_dirs"])
                        logging.debug(
                            f"   -> Patched Aperture Shield (Added {len(overrides['exclude_dirs'])} Ignored Directories)."
                        )

                    if "exclude_paths" in overrides:
                        if "CONTRABAND_PATTERNS" not in merged_aperture:
                            merged_aperture["CONTRABAND_PATTERNS"] = []
                        merged_aperture["CONTRABAND_PATTERNS"].extend(overrides["exclude_paths"])
                        logging.debug(
                            f"   -> Patched Contraband Shield (Added {len(overrides['exclude_paths'])} exact paths)."
                        )
                    continue

                if lang in merged_langs:
                    if "extensions" in overrides:
                        merged_langs[lang]["extensions"] = overrides["extensions"]
                        logging.debug(f"   -> Patched '{lang}' extensions.")

                    rules_patch = {k: v for k, v in overrides.items() if k != "extensions"}
                    if rules_patch and "rules" in merged_langs[lang]:
                        merged_langs[lang]["rules"].update(rules_patch)
                        logging.debug(f"   -> Patched '{lang}' geometry rules.")

        # --- THE SMART THREAT SWITCH ---
        if args.paranoid:
            logging.getLogger("GalaxyScope").info(
                "🔒 PARANOID MODE: stricter credential-exposure thresholds only; other Security Lens thresholds unchanged."
            )
        # -------------------------------

        if args.include_vendor:
            merged_aperture.update(vendor_included(merged_aperture))
            merged_aperture["VENDOR_MINIFICATION_PATHS"] = [
                p for p in merged_aperture.get("VENDOR_MINIFICATION_PATHS", []) if p != "/vendor/"
            ]
            if isinstance(resolved.GUIDESTAR_CONFIG, dict):
                resolved.GUIDESTAR_CONFIG["INCLUDE_VENDOR"] = True
                resolved.GUIDESTAR_CONFIG["IGNORED_DIRECTORIES"] = merged_aperture["IGNORED_DIRECTORIES"]
            logging.getLogger("GalaxyScope").info(
                "📦 INCLUDE-VENDOR MODE: scanning vendored/third-party source directories."
            )

        merged_aperture[READ_ENV_FILES] = bool(args.read_env_files)

        # ---------------------------------------------------------
        # 3. Assemble the Final Configuration
        # ---------------------------------------------------------
        full_config = {
            # Every gitgalaxy_config.py-backed key resolve_config() knows
            # about (APERTURE_CONFIG, GUIDESTAR_CONFIG, PRIORITY_WHITELIST,
            # STRICT_IMPORT_MODE, SARIF_IGNORED_RULES/PATHS, ...) -- see
            # config_resolver.TOP_LEVEL_SPEC for the full list. This is
            # what makes those keys reachable by Orchestrator/its workers
            # at all; the per-file migration to actually *read* them from
            # here instead of a direct gitgalaxy_config.py import is #335.
            **resolved.to_dict(),
            "LANGUAGE_DEFINITIONS": merged_langs,
            "LEXICAL_FAMILY_HEURISTICS": LEXICAL_FAMILY_HEURISTICS,
            # Overrides the resolved.to_dict() copy above with the version
            # that also has the PROJECT_OVERRIDES dialect shield applied.
            "APERTURE_CONFIG": merged_aperture,
            "PATH_MODIFIERS": PATH_MODIFIERS,
            "DOCUMENTATION_LANGUAGES": ASSET_MASKS.get("DOCUMENTATION_LANGUAGES", set()),
            "PARANOID_MODE": args.paranoid,
            "SHADOW_PATCH_DETECTED": args.shadow_patch_detected,
            "SHADOW_PATCH_BASE": args.shadow_patch_base,
            "LLM_ONLY": args.llm_only,
            "GPU_ONLY": args.gpu_only,
            "EMIT_GPU": args.emit_gpu,
            "AUDIT_ONLY": args.audit_only,
            "DB_ONLY": args.db_only,
            "SARIF_ONLY": args.sarif_only,
            "SBOM_ONLY": args.sbom_only,
            "AI_GUARDRAILS": args.ai_guardrails,
            "FAIL_ON_SECRETS": args.fail_on_secrets,
            "MAX_SYSTEMIC_THREAT": args.max_systemic_threat,
            "SPEC_ALIGNMENT": args.spec_alignment,
            "SPLICING_SPEED": args.splicing_speed,
            "FILE_SPEED": args.file_speed,
            "DEPENDENCY_CACHE_PATH": args.dependency_cache,
            "NO_DEPENDENCY_CACHE": args.no_dependency_cache,
            "FULL_DEPENDENCY_SCAN": args.full_dependency_scan,
            "DEPENDENCY_SCAN_BUDGET": args.dependency_scan_budget,
            # #3813: validated here, so an unknown codec fails the scan before any file is read.
            "SOURCE_ENCODING": parse_source_encoding(args.source_encoding),
            # #4265: validated here too, so a bad declaration fails before any file is read.
            "COPY_LIBRARIES": load_copy_libraries(args.copy_libraries),
        }

        # ---------------------------------------------------------
        # 4. Ignite the Engine
        # ---------------------------------------------------------

        # GUARD: --full-dependency-scan is meaningless when the SBOM audit
        # won't run at all. Warn loudly instead of silently no-opping.
        _sbomless_exclusive = (
            args.llm_only or args.gpu_only or args.audit_only or args.db_only or args.sarif_only
        ) and not args.sbom_only
        if args.full_dependency_scan and _sbomless_exclusive:
            logging.warning(
                "⚠️ --full-dependency-scan has NO EFFECT: the current exclusive mode skips "
                "SBOM generation entirely. Use --sbom-only or a default full run to audit dependencies."
            )

        scope = Orchestrator(args.target, full_config)

        if args.baseline and not args.incremental:
            logging.warning(
                "⚠️ --baseline has no effect without --incremental; it selects the delta-scan baseline commit. Ignoring."
            )

        if args.incremental:
            from gitgalaxy.core.state_rehydrator import StateRehydrator

            baseline_msg = f" (baseline {args.baseline})" if args.baseline else " (baseline: latest by date)"
            logging.info(f"🔄 Delta Scan Requested: Attempting to rehydrate from {args.incremental}{baseline_msg}")

            db_out_path = str(Path(final_output).with_name(f"{Path(final_output).stem}_master.db"))
            rehydrator = StateRehydrator(args.incremental)
            # #2983: pass the explicit baseline when given; None keeps latest-by-date.
            baseline_state = rehydrator.load_state(project_name, args.baseline)

            if baseline_state:
                baseline_commit = baseline_state["commit_hash"]
                ram_cache = baseline_state["ram_cache"]

                try:
                    import subprocess

                    # Safe: _GIT_BIN resolved absolute; baseline_commit is our own
                    # previously-saved commit hash (StateRehydrator), passed as a single argv
                    # element (no shell=True), not interpolated into a shell string.
                    # #3815: `core.quotepath=off` -- by default git octal-escapes a non-ASCII
                    # path (`"caf\303\251.cbl"`), which then matched no stored path at all.
                    diff_output = subprocess.check_output(  # noqa: S603
                        [_GIT_BIN, "-c", "core.quotepath=off", "diff", "--name-status", baseline_commit],
                        cwd=target_path,
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=GIT_CALL_TIMEOUT_S,
                    )

                    added, modified, deleted = [], [], []
                    for line in diff_output.splitlines():
                        if not line.strip():
                            continue

                        # DEVIOUS SHIELD: Split strictly by tabs, as filenames may contain spaces.
                        parts = line.split("\t")
                        status = parts[0]

                        # Safely strip Git's quotation marks from spaced filenames
                        def _clean(p):
                            return p.strip('"\n\r')

                        if status.startswith("A"):
                            added.append(_clean(parts[1]))
                        elif status.startswith(("M", "T")):  # T: type change (symlink <-> file)
                            modified.append(_clean(parts[1]))
                        elif status.startswith("D"):
                            deleted.append(_clean(parts[1]))
                        elif status.startswith("R") or status.startswith("C"):
                            # Git Outputs: R100 \t "old file.py" \t "new file.py"
                            deleted.append(_clean(parts[1]))
                            if len(parts) > 2:
                                added.append(_clean(parts[2]))

                    logging.info(
                        f"📊 Delta extraction: {len(added)} Added, {len(modified)} Modified, {len(deleted)} Deleted"
                    )
                    # #10125: a baseline saved by an older engine lacks facts this one reads, so those files are
                    # scanned again, as if modified
                    stale = baseline_state.get("stale_paths")
                    if stale:
                        logging.info(f"♻️ {len(stale)} saved file(s) predate the current facts: scanning them again")
                        modified.extend(stale)
                    # #4483: `git diff <commit>` compares the WORKING TREE to the baseline, so staged
                    # and unstaged edits to tracked files (and `git add`ed new files) are re-scanned.
                    # An untracked file is not: a full scan's census is `git ls-files` and never sees
                    # it either, so scanning it here would break delta == full. Say so loudly.
                    untracked = _untracked_files(target_path)
                    if untracked:
                        logging.warning("⚠️ " + _untracked_warning(untracked))
                    scope.execute_incremental_scan(
                        ram_cache,
                        added,
                        modified,
                        deleted,
                        db_out_path,
                        baseline_excluded=baseline_state.get("excluded_artifacts"),
                    )

                except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                    logging.warning(f"⚠️ Git diff failed against {baseline_commit}. Falling back to full scan.")
                    scope.execute_pipeline(final_output)
            else:
                logging.warning("⚠️ Rehydration failed. Falling back to full baseline scan.")
                scope.execute_pipeline(final_output)
        else:
            scope.execute_pipeline(final_output)

        # --- THE FIX: NATURAL RETURN FOR WRAPPERS ---
        if getattr(scope, "policy_failed", False):
            sys.exit(1)

    except Exception as e:
        logging.error(f"Critical failure during execution: {e}", exc_info=True)
        sys.exit(1)


# This tells Python to run main() if you call the file directly,
# but allows PyPI to map to main() dynamically.
if __name__ == "__main__":
    main()
