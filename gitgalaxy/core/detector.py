# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution

# galaxyscope:ignore sec_high_risk_execution

import bisect
import functools
import logging
import math
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from keyword import kwlist
from typing import Any, ClassVar, NamedTuple, TypedDict, cast

from gitgalaxy.core import (
    csharp_interpolation,
    go_bound_calls,
    literal_shields,
    overload_types,
    python_import_aliases,
    ruby_endless,
    template_holes,
)
from gitgalaxy.core.c_pointer_calls import VARIABLE_QUALIFIER
from gitgalaxy.core.call_resolver import (
    BARE_CALL_SKIPS_METHODS,
    C_MACRO_NAMED_SHAPE,
    C_STATIC_SHAPE,
    CONVERSION_CALL_QUALIFIER,
    EXTENSION_SHAPE,
    INIT_LIST_QUALIFIER,
    SINGLETON_NEW_SHAPE,
)
from gitgalaxy.core.cobol_perform_ranges import apply_perform_ranges
from gitgalaxy.core.cobol_source_format import FIXED, line_formats
from gitgalaxy.core.cpp_ctor_forms import ctor_sites
from gitgalaxy.core.decl_module_text import DECL_MODULE_LANGS
from gitgalaxy.core.decl_module_text import module_text as decl_module_text
from gitgalaxy.core.dense_source import DENSE_LANGS, defines_inline, split_inline_definitions
from gitgalaxy.core.det_dispatch_calls import dispatch_table as det_dispatch_table
from gitgalaxy.core.det_dispatch_calls import expand_perform as det_expand_perform
from gitgalaxy.core.fortran_calls import fortran_call_names
from gitgalaxy.core.import_renames import RENAME_LANGS, import_renames
from gitgalaxy.core.java_arg_types import declared_value_types as java_value_types
from gitgalaxy.core.java_arg_types import mask_literals as java_mask_literals
from gitgalaxy.core.java_arg_types import name_sites as java_name_sites
from gitgalaxy.core.java_arg_types import param_types as java_param_types
from gitgalaxy.core.java_arg_types import site_arg_types as java_site_arg_types
from gitgalaxy.core.java_module_text import JAVA_MODULE_LANGS
from gitgalaxy.core.java_module_text import module_text as java_module_text
from gitgalaxy.core.network_risk_sensor import CASE_INSENSITIVE_IMPORT_LANGS
from gitgalaxy.core.perl_module_text import PERL_MODULE_LANGS
from gitgalaxy.core.perl_module_text import module_text as perl_module_text
from gitgalaxy.core.php_module_text import PHP_MODULE_LANGS
from gitgalaxy.core.php_module_text import module_text as php_module_text
from gitgalaxy.core.pli_calls import blank_sequence_fields
from gitgalaxy.core.preproc_toggles import toggle_condition_value
from gitgalaxy.core.prism import CPP_CHAR_LITERAL_PATTERN, CPP_DIGIT_SEPARATED_NUMBER_PATTERN, CPP_LANG_IDS
from gitgalaxy.core.python_outside_receivers import (
    CLASS_PREFIX,
    NONE_PREFIX,
    ORIGIN_PREFIX,
    chain_targets,
    class_bodies,
    default_factory,
    is_constructor_chain,
    multi_target_names,
    tuple_bindings,
)
from gitgalaxy.core.receiver_types import (
    TYPED_LANGS,
    cpp_const_receivers,
    file_field_types,
    js_call_result_heads,
    js_callback_receivers,
    js_factory_lookup,
    js_factory_of,
    js_field_call_heads,
    js_field_namespaces,
    js_local_value_scopes,
    js_module_values,
    js_param_scopes,
    js_parameter_calls,
    js_returned_names,
    js_shadowed_heads,
    js_type_namespaces,
    objc_receiver_types,
)
from gitgalaxy.core.receiver_types import receiver_types as receiver_types_of
from gitgalaxy.core.return_types import (
    extract_call_assigns,
    extract_expr_chain,
    extract_return_type,
    extract_whole_call_chain,
)
from gitgalaxy.core.rule_prefilter import (
    Gate as RulePrefilterGate,
)
from gitgalaxy.core.rule_prefilter import (
    build_line_gate,
    derive_literal_gate,
    fold_haystack,
    line_gated_finditer,
)
from gitgalaxy.core.spatial_correlation import (
    apply_amplifier_correlations,
    apply_dampener_correlations,
)
from gitgalaxy.core.spatial_correlation import (
    correlate_signals as _correlate_signals_impl,
)
from gitgalaxy.core.ts_call_spellings import read_typed_calls
from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS
from gitgalaxy.standards.language_standards import (
    COMPILED_HANDSHAKE_REGISTRY,
    HTML_NONEXECUTABLE_SCRIPT_TAG,
    _lazy_re,
)
from gitgalaxy.standards.language_standards._shared_patterns import (
    C_MACRO_FUNC_START_GUARD,
    QUALIFIED_CALLS_OUT_PATTERNS,
    RUST_RAW_STRING_PATTERN,
)
from gitgalaxy.standards.language_standards.agc_syntax import unit_end as agc_unit_end
from gitgalaxy.standards.language_standards.agc_syntax import unowned_code as agc_unowned_code
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START, WIDE_HYPHENS
from gitgalaxy.standards.string_evidence import LITERAL_SHIELD_LANGS, default_scope_filter

# #8624: `--offline` / GITGALAXY_OFFLINE=1 installs the network guard here, before tiktoken may download an encoding.
from gitgalaxy.tools.readiness.offline import enable_if_requested, requested

enable_if_requested()

HAS_TIKTOKEN = False
try:
    import tiktoken

    # cl100k_base is the standard for GPT-4, o1, and a highly accurate proxy for Claude
    ENCODER = tiktoken.get_encoding("cl100k_base")
    HAS_TIKTOKEN = True
except ImportError:
    pass
except Exception as _encoding_error:  # #3791: installed, but its encoding cannot be loaded
    # get_encoding downloads cl100k_base on first use: offline (an air-gapped site, a proxy, a sandbox) it
    # raises a network error, not an ImportError. That must not take the engine down: token mass is NULL and
    # the run is labelled Zero-Dependency Mode, as when tiktoken is not installed (docs/zero_dependency_mode.md).
    if requested():
        _encoding_error = RuntimeError(  # #8624: named, not an obscure socket refusal
            "offline mode refuses the tiktoken cl100k_base download"
        )
    logging.getLogger(__name__).warning(
        "tiktoken is installed but its cl100k_base encoding could not be loaded (%s: %s); token mass is not "
        "computed (set TIKTOKEN_CACHE_DIR to a cache holding it to enable)",
        type(_encoding_error).__name__,
        _encoding_error,
    )


def get_token_mass(text: str) -> int | None:
    """Calculates context window footprint. Returns None if tiktoken is missing to prevent dataset poisoning."""
    if not text:
        return 0
    if HAS_TIKTOKEN:
        return len(ENCODER.encode(text, disallowed_special=()))
    return None


# The language-agnostic indentation signatures coding_analysis tallies per
# segment (#3069: compiled once instead of a re-cache lookup per segment).
# #5640: a shell function defined and closed on one line (`name() { cmd; }`, `function name { cmd; }`).
_SHELL_ONELINE_FUNCTION = re.compile(
    r"[ \t]*+(?:function[ \t]+[A-Za-z_][\w.:-]*[ \t]*(?:\(\)[ \t]*)?"
    r"|(?!(?:if|then|elif|else|fi|case|esac|while|until|for|in|do|done|function|select|time|coproc)\b)"
    r"[A-Za-z_][\w.:-]*[ \t]*\(\)[ \t]*)"
    r"\{[^\n]*\}[ \t]*(?:;[ \t]*)?\r?\n?$"
)
# #9585: a python bitwise operator after the first on its line (augmented forms once; a `| None` union is not one). A `|`
# followed only by type terms up to a `,` or `=` default closes a type-union chain, and is skipped, when the line has an
# annotation colon before it or the chain holds `None`; the terms are the ones python.py's `bitwise_ops` line test uses.
_PY_FURTHER_BITWISE_OP = re.compile(r"<<|(?<!>)>>(?!>)|\^|~|&|(?<!None)(?<!None )\|(?!\s*None\b)")
_PY_ANNOTATION_COLON = re.compile(r":(?!=)")
_PY_NONE_TERM = re.compile(r"\bNone\b")
_PY_UNION_TAIL = re.compile(r"(?:(?!(?<=[\w\]])[ \t]+[\w\[]|(?<![\w.\[])\d)[\w.\[\], \t|])*(?:,|=(?!=))")

_INDENT_TABS_PATTERN = re.compile(r"^\t+(?=\S)", flags=re.MULTILINE)
_INDENT_SPACES_PATTERN = re.compile(r"^[ ]{2,}(?=\S)", flags=re.MULTILINE)


# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution
# GitGalaxy Phase 2.5 & 7.5: Logic Splicer & Topological Mapper
# Strategy Protocol: Fluid-State Counters, Language Sliding & Semantic Modes
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution


class ClassInfo(TypedDict):
    """A regex-extracted class/struct/interface/trait/enum, with its linked methods' physics."""

    name: str
    inheritance: list[str]
    method_count: int
    state_entanglement: float


class _ClassInfoWithBounds(ClassInfo, total=False):
    # _start_line/_end_line are spatial scratch state, deleted once function
    # linkage is done (see "Erase the temporary spatial boundaries" below) --
    # split into a total=False subclass so those two `del`s stay valid: mypy
    # rejects deleting a key from a `total=True` TypedDict.
    _start_line: int
    _end_line: int
    # #8161 (P5): C++ member declarations with defaults / variadics -> [fewest, most or None, parameter count]
    method_arities: dict[str, list[list[int | None]]]
    # C++ per-class member field types (propagated from headers to out-of-line `.cc` methods and `a.b.m()` chains)
    field_types: dict[str, str]
    # #10123: Ruby / Crystal full module path of a nested class (`Alpha::Widget`)
    qualified_name: str
    # #10123: Ruby modules the class `prepend`s, nearest first
    prepends: list[str]
    # #10123: Ruby modules a concern's `included do` includes / prepends into the including class
    concern_includes: list[str]
    concern_prepends: list[str]
    # #10123: Ruby / Crystal `module` (or Crystal `lib`): a namespace, never constructed with `.new`
    is_module: bool


# #2908 Phase 2, D3: the header-anchor window for `is_documented`. A
# doc-rule match's END line must land within [start_line - ABOVE, start_line]
# to count -- widened to [start_line - ABOVE, start_line + BODY] (capped at
# end_line) for the docstring-position family (see
# _DOCSTRING_POSITION_LANGS), whose real doc text sits just inside the body
# rather than immediately above the header. ABOVE=5 tolerates a decorator/
# annotation stack between a preceding doc comment and the header it
# documents; BODY=2 tolerates a `def foo(\n    args,\n):` multi-line
# signature before a below-header docstring opens.
_DOC_ANCHOR_LINES_ABOVE = 5
_DOC_ANCHOR_BODY_LINES = 2

# #9330: languages whose doc comment documents the declaration directly below it: between the comment's last line and the
# unit's header only blank lines, annotations and line comments may sit. The 5-line window above otherwise credits a class's
# or a property's KDoc to the first function after it.
_DOC_ADJACENT_LANGS = ("kotlin", "ruby")

# The below-header docstring-position family: exactly the languages
# `_extract_documentation_tether`'s "Harvest Below" branch scans (detector.py,
# near its `lang_id in (...)` check). Duplicated as a module constant here
# (rather than imported from that method) because the tether's own tuple is
# inline and untouched by #2908 D3 -- the slicer's `docstring` field stays
# exactly as it was.
_DOCSTRING_POSITION_LANGS = ("python", "embedded_python", "matlab", "ruby", "elixir")

# `has_header_comment` (docs/risk_documentation_contract.md §8): any explanatory
# comment block directly above a unit, Doxygen or not -- the plain
# `/* Curl_foo() does X */` style traditional C uses. Deliberately NOT an
# input to risk_documentation (that stays `is_documented`); it exists so the
# two can be compared on real code before anything is scored on it.
# Between the comment's last line and the unit's start line the walk allows
# at most this many header-prefix code lines (a `static CURLcode` return type,
# a `template<...>`, a decorator) and at most one blank line.
_HEADER_COMMENT_MAX_PREFIX_LINES = 2
_HEADER_COMMENT_MAX_BLANK_LINES = 1
# The unit's own forward declaration may sit between its comment and its
# definition (curl's `UNITTEST` idiom); it may span this many lines.
_HEADER_COMMENT_MAX_PROTOTYPE_LINES = 3
# A block is "explanatory" only with at least this many 2+-letter words (2: `/* Compress
# 512 bits */` explains; a one-word `/* ARGSUSED */` or `// P_SpawnMobj` banner does not)...
_HEADER_COMMENT_MIN_WORDS = 2
# ...and when letters/digits are at least this share of its non-space,
# non-marker characters (rejects `/* ------ helpers ------ */` dividers).
_HEADER_COMMENT_MIN_ALNUM_SHARE = 0.6
# License-header shapes, not the bare word: "Prints a copyright notice" is prose.
_HEADER_COMMENT_LICENSE = re.compile(
    r"copyright\s*(?:\(c\)|\u00a9|\d{4})|spdx-license-identifier|licensed under"
    r"|all rights reserved|permission is hereby granted|general public license",
    re.I,
)
_HEADER_COMMENT_MARKERS = re.compile(r"/\*+!?|(?<!\*)\*++/|^[ \t]*\*+|//+!?|^[ \t]*(?:#+|--+|;+|%+|')", re.M)


class FunctionNode(TypedDict, total=False):
    """Metadata for a surgically extracted functional logic block."""

    name: str
    parent_class_name: str
    # typescript/javascript (#3757): 'binding' | 'member' | 'signature';
    # java (#3836): 'signature' for a bodyless method, else unset
    def_shape: str
    usage_status: int

    # #2908 Phase 2: per-unit public/documented flags feeding the
    # risk_documentation score contract (docs/risk_documentation_contract.md).
    # is_public is the union of the api-header match (A), the export-list
    # name set (B), and the Contextual Baseline Fix's healed-orphan credit
    # (C, applied in galaxyscope.py). is_documented is a header-anchored
    # `doc`-rule match -- NOT the `docstring` field (D3).
    is_public: bool
    is_documented: bool
    # Any explanatory comment block directly above the unit (Doxygen or plain);
    # not a score input -- see _has_header_comment.
    has_header_comment: bool

    # #2691: True for the slicer's synthetic buckets ("__global_context__" and
    # friends), which hold a file's top-level statements. Their signals are real
    # and still count at file level; the flag exists so per-function POPULATION
    # statistics (functions_found, and every average taken over it) can leave out
    # the entries that are not functions.
    is_synthetic_slice: bool
    is_const_method: bool
    const_receivers: list[str]
    cpp_char_width: str
    calls_out_char_widths: dict[str, list[str]]
    cpp_arg0_kind: str
    calls_out_arg0_kinds: dict[str, list[str]]
    # A synthetic bucket that exists only to carry calls (Python's module-level
    # `__global_context__`): no weight, never part of a file's structural mass.
    calls_only: bool

    # Dual-Key mapping to ensure compatibility with all pipeline versions
    semantic_type: str
    texture: str
    type_id: str

    loc: int
    coding_loc: int
    keyword_density: float

    branch_count: int
    branch: int

    args: int
    args_count: int

    control_flow_angle: float
    logic_angle: float
    angle: float

    control_flow_ratio: float
    cf_ratio: float

    structural_weight: float
    magnitude: float
    mag: float
    impact: float

    start_line: int
    end_line: int
    start_idx: int
    end_idx: int

    docstring: str
    calls_out_to: list[str]
    # #3329: callee name -> the distinct receiver chains it was called through,
    # in first-seen order; '' is a bare call. Empty for non-C-style languages.
    calls_out_qualifiers: dict[str, list[str]]
    # Receiver name -> the class it was constructed from or annotated with, in this
    # function (`app = FastAPI()`, `def f(ch: Channel)`), for the receivers the
    # function calls methods on. Only unconflicted evidence; empty where the
    # language does not opt in (`calls_out_receiver_types`).
    calls_out_receiver_types: dict[str, str]
    # Declared return class name on the unit's header (for cross-function receiver typing)
    return_type: str | None
    # Chained call-expression receivers (`get_store().save` -> `"get_store()"`), when `<expr>`
    calls_out_expr_chains: dict[str, list[str]]
    # Factory-call variable assignments (`const s = getStore()`, `s := NewStore()`)
    calls_out_call_assigns: dict[str, str]
    # #3835: callee name -> the distinct argument counts it was called with, in
    # first-seen order (`calls_out_arities` languages only: overload choice).
    calls_out_arities: dict[str, list[int]]
    # #8161 (Y2): attribute names read off `self` / `cls` (Python): a `@property` among them is a call to its getter
    property_reads: list[str]
    # #8161 (X5): a bare callee that is a renamed import (`import { add as plus2 }`) -> the imported name
    calls_out_renames: dict[str, str]
    # #8161 (P5): [fewest, most, parameter count] arguments the unit takes when that is not just `args` (a C++
    # default argument or a variadic: most is None; or a header the `args` metric miscounts); absent otherwise
    arity_range: list[int | None]
    # #8161 (P3): class name -> each [scope qualifier, argument count] of a construction the text does not write
    # as a call (`T x;`, `T x{a}`, `make_unique<T>(a)`): resolved as `ctor` edges; `calls_out_ctor_forms` only
    ctor_forms: dict[str, list[list[str | int]]]
    # #8161 (J1): callee name -> each distinct call site's argument types ("" for one the scan cannot type),
    # and the unit's own declared parameter types (None when unread); `calls_out_arg_types` languages only
    calls_out_arg_types: dict[str, list[list[str]]]
    param_types: list[str] | None
    param_names: list[str] | None
    # The decorators applied to this unit, as callee names with their receiver
    # chains (`@app.post(...)` -> "post" via "app"), outermost first. Resolved
    # like calls, recorded as fcall_data kind 'decorator'. Python only.
    decorated_by: list[str]
    decorated_by_qualifiers: dict[str, list[str]]
    # Function names used as values (`Depends(get_db)`, `key=f`, `return wrapper`),
    # with receiver chains (`self.on_done` -> "on_done" via "self"). Resolved to
    # fcall_data kind 'reference' only when they reach a function confidently.
    references_to: list[str]
    references_qualifiers: dict[str, list[str]]
    # #3362: unconditional-transfer targets (COBOL GO TO), beside calls_out_to.
    transfers_to: list[str]
    hit_vector: dict[str, int]
    token_mass: int | None


class LogicData(TypedDict, total=False):
    """The standardized output schema for Strategy compliance."""

    equations: dict[str, int]
    functions: list[FunctionNode]
    logic_density: float
    total_functional_impact: float
    total_control_flow_ratio: float
    raw_imports: list
    metadata: dict[str, str]
    token_mass: int
    financial_read_cost: float


# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution
# THE STRUCTURAL SIGNATURE CONFIGURATION MATRIX
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution


class ScopeParsingRegistry:
    """
    The Structural Signature Calibration Matrix for GalaxyScope's Primary Detector.
    Defines the structural heuristics required to slice non-brace languages.

    DEFENSIVE ARCHITECTURE:
    By categorizing languages into integration modes, the engine avoids building
    heavy Abstract Syntax Trees (ASTs). It visualizes functional intent across
    50+ languages natively without requiring the codebase to compile.

    - MODE D: Keyword Scope Tracking (Depth tracking via language-specific keywords)
    - MODE E: Terminator Delimiting (Hard slicing via line-ending tokens)
    """

    # Internal aliases to route variations to their base optical physics
    _ALIASES: ClassVar[dict[str, str]] = {
        "bash": "shell",
        "sh": "shell",
        "zsh": "shell",
        "t-sql": "sql",
        "plpgsql": "sql",
        "mysql": "sql",
        "psql": "sql",
        "sqlite": "sql",
        "db2_sql": "sql",
        "postgresql": "sql",
        "visualbasic": "vb",
        "vba": "vb",
    }

    DEFINITIONS: ClassVar[dict[str, dict[str, Any]]] = {
        # ==========================================
        # 🔴 INTEGRATION MODE D: The Handshake Stack
        # ==========================================
        "shell": {
            "mode": "mode_d",
            "openers": [
                r"(?<![\w=\-])if(?![\w=\-])",
                r"(?<![\w=\-])while(?![\w=\-])",
                r"(?<![\w=\-])until(?![\w=\-])",
                r"(?<![\w=\-])for(?![\w=\-])",
                r"(?<![\w=\-])case(?![\w=\-])",
                r"\{",  # Shell functions use braces for scope
            ],
            "closers": [
                r"(?<![\w=\-])fi(?![\w=\-])",
                r"(?<![\w=\-])done(?![\w=\-])",
                r"(?<![\w=\-])esac(?![\w=\-])",
                r"\}",
            ],
        },
        "ruby": {
            "mode": "mode_d",
            # #3646: `@module`/`@class`/`@end` (instance) and `$end` (global) variables
            # are names, never keywords: `@module = T.let(` opened a scope no `end` closed.
            "openers": [
                r"(?<![:.@$])\bdef\b(?!:)",
                r"(?<![:.@$])\bclass\b(?!:)",
                r"(?<![:.@$])\bmodule\b(?!:)",
                r"(?<![:.@$])\bif\b(?!:)",
                r"(?<![:.@$])\bunless\b(?!:)",
                r"(?<![:.@$])\bwhile\b(?!:)",
                r"(?<![:.@$])\buntil\b(?!:)",
                r"(?<![:.@$])\bfor\b(?!:)",
                r"(?<![:.@$])\bcase\b(?!:)",
                r"(?<![:.@$])\bdo\b(?!:)",
                r"(?<![:.@$])\bbegin\b(?!:)",
            ],
            "closers": [r"(?<![:.@$])\bend\b(?!:)"],
            # #1262: which of the openers above actually declares a
            # method (as opposed to generic control-flow/module scope) --
            # drives _slice_by_keywords' nested-satellite scan so a `def`
            # inside a `class`/`module` body (virtually all real Ruby
            # methods) gets its own FunctionNode instead of being folded
            # into the enclosing class's single satellite. Same string as
            # the "openers" entry above, kept as its own key rather than
            # reused by index since the two lists could diverge later.
            "function_opener": r"(?<![:.])\bdef\b(?!:)",
            "class_opener": r"(?<![:.])\b(?:class|module)\b(?!:)",
        },
        # #5623: Crystal is ruby's `end`-delimited shape plus `struct` / `enum` / `lib` / `annotation` / `macro`
        # scopes and `{% for %}` / `{% if %}` macro blocks (closed by `{% end %}`). An `abstract def` has no body
        # and no `end`, so it opens nothing.
        "crystal": {
            "mode": "mode_d",
            "openers": [
                r"(?<![:.@$])(?<!abstract )\bdef\b(?!:)",
                r"(?<![:.@$])\bmacro\b(?!:)",
                r"(?<![:.@$])\bclass\b(?!:)",
                r"(?<![:.@$])\bmodule\b(?!:)",
                r"(?<![:.@$])\bstruct\b(?!:)",
                r"(?<![:.@$])\benum\b(?!:)",
                r"(?<![:.@$])\blib\b(?!:)",
                r"(?<![:.@$])\bannotation\b(?!:)",
                r"(?<![:.@$])\bif\b(?!:)",
                r"(?<![:.@$])\bunless\b(?!:)",
                r"(?<![:.@$])\bwhile\b(?!:)",
                r"(?<![:.@$])\buntil\b(?!:)",
                r"(?<![:.@$])\bfor\b(?!:)",
                r"(?<![:.@$])\bcase\b(?!:)",
                r"(?<![:.@$])\bdo\b(?!:)",
                r"(?<![:.@$])\bbegin\b(?!:)",
                r"(?<![:.@$])\bselect\b(?=[ \t]*$)",
                r"(?m:^fun\b(?!:))",  # column-0 only: an indented `fun` in a `lib` has no body or `end`
            ],
            "closers": [r"(?<![:.@$])\bend\b(?!:)"],
            "function_opener": r"(?<![:.])(?<!abstract )\b(?:def|macro)\b(?!:)|(?m:^fun\b(?!:))",
            "class_opener": r"(?<![:.])\b(?:class|module|struct|enum|lib|annotation)\b(?!:)",
        },
        "lua": {
            "mode": "mode_d",
            "openers": [
                r"\bfunction\b",
                r"\bif\b",
                r"\bwhile\b",
                r"\bfor\b",
                r"\brepeat\b",
            ],
            "closers": [r"\bend\b", r"\buntil\b"],
            # tri-comparison-ledger-sweep (lua, 2026-08-29): same #1262 gap ruby had.
            # The stack-depth scan only ever emits the OUTERMOST open scope's
            # satellite, so a `function`/`local function` declared inside a `do`
            # block, after an earlier control-flow desync, or nested in another
            # function's body got folded into the enclosing satellite instead of
            # its own FunctionNode. Recovers ~50 real named lua functions in the
            # language-crucible corpus (shape `lua/function/existence/
            # agree[ctags,tree_sitter]_vs[gitgalaxy]`, ~82 -> ~33 with the
            # companion `_apply_literal_shield` lua fix below; overall lua named
            # extraction 517 -> 564). Mirrors ruby's own `function_opener`: a
            # second, nesting-independent pass over every real declaration line,
            # gated on this key so shell/vb/elixir (no corpus audit yet) keep
            # their exact existing behavior.
            "function_opener": r"(?:^[ \t]*|;[ \t]*)(?:local[ \t]+)?(?:export[ \t]+)?function\b",
        },
        # #6572: every Elixir block (`def`, `if`, `case`, `defmodule` ...) opens with `do` or `fn` and closes with
        # `end`; counting the `def`/`if` keyword too opened two scopes for one `end`. A `do:` keyword
        # (`def f(x), do: x`) is a one-line body and opens nothing.
        "elixir": {
            "mode": "mode_d",
            "openers": [
                r"(?<![:.@$])\bdo\b(?![:?!])",
                r"(?<![:.@$])\bfn\b(?![:?!])",
            ],
            "closers": [r"(?<![:.@$])\bend\b(?![:?!])"],
            "function_opener": r"(?<![:.@$])\bdef(?:p|macrop?|guardp?|delegate)?\b(?![:?!])",
            # #8922: a head split before `when` / inside its parameter list / before `do:` is one head.
            "head_continuation": True,
            "class_opener": r"(?<![:.@$])\bdef(?:module|protocol|impl)\b(?![:?!])",
        },
        # #6572: Julia blocks (`function`, `if`, `for`, `while`, `let`, `try`, `struct`, `module`, `macro`, `quote`)
        # open at the start of a line (a mid-line `for` / `if` is a comprehension or ternary-free guard and opens
        # nothing); `begin` and `do` open anywhere (`@testset "x" begin`, `open(f) do io`). A closing `end` is not
        # an index (`x[end]`, `x[end-1]`, `x[1:end]`, `x[end, 1]`).
        "julia": {
            "mode": "mode_d",
            "openers": [
                (
                    r"(?m:^)[ \t]*(?:(?:[A-Za-z_]\w*\.)?@[A-Za-z_]\w*(?:\([^)\n]*\))?[ \t]+)*"
                    r"(?:(?:mutable[ \t]+)?struct|function|macro|if|for|while|let|try|quote|(?:bare)?module"
                    r"|abstract[ \t]+type|primitive[ \t]+type)\b"
                ),
                r"(?<![\[(,:.@$\w])\bbegin\b(?![ \t]*[\]):,])",
                r"(?<![:.@$\w])\bdo\b(?![:?!])",
            ],
            "closers": [r"(?<![\[(,:.@$\w])\bend\b(?![ \t]*[-+*/\u00f7%^\]:,\[])"],
            "function_opener": r"(?m:^)[ \t]*(?:(?:[A-Za-z_]\w*\.)?@[A-Za-z_]\w*[ \t]+)*function\b",
            # #9200: a short-form `f(x) = expr` opens and closes nothing, so no node was made for it. Group 1 is the name.
            "oneline_opener": (
                r"(?m:^)[ \t]*(?:(?:[A-Za-z_]\w*\.)?@[A-Za-z_]\w*[ \t]+)*"
                r"(?!(?:if|elseif|for|while|let|return|function|macro|struct|module|using|import|export|catch)\b)"
                r"((?:[A-Za-z_]\w*\.)*[^\W\d]\w*!?)(?:\{[^}\n]*\})?\((?:[^()]|\([^()]*\)){0,2000}\)[ \t]*(?:::[^=\n]+?)?[ \t]*"
                r"(?:where[ \t]+[^=\n]+?[ \t]*)?=(?![=>])"
            ),
            "class_opener": r"(?m:^)[ \t]*(?:(?:mutable[ \t]+)?struct|(?:bare)?module)\b",
        },
        "vb": {
            "mode": "mode_d",
            "openers": [
                r"\bsub\b",
                r"\bfunction\b",
                r"\bif\b",
                r"\bwhile\b",
                r"\bselect\b",
                r"\bfor\b",
                r"\bwith\b",
                r"\bproperty\b",
                r"\bclass\b",
            ],
            "closers": [r"\bend\b", r"\bnext\b", r"\bloop\b", r"\bwend\b"],
            "ignore_case": True,
        },
        # #1266: MATLAB uses `end`-keyword-delimited scopes (`function...end`,
        # `if...end`, `classdef...end`), not braces -- previously unregistered
        # here, so it silently fell through to the default Mode B (brace-based)
        # dispatch, which is structurally wrong for MATLAB (its ONLY brace usage
        # is `{}` cell-array literals, unrelated to scope). Confirmed root cause
        # of MATLAB's reported func_start recall gap: `func_start`'s own regex
        # already matched every real function signature correctly -- the bug was
        # entirely in routing, not the regex. `properties`/`methods`/`events`/
        # `enumeration` are classdef sub-block openers (methods-block-nested
        # functions were explicitly the gap #1266 called out); GNU Octave's
        # explicit `endfunction`/`endif`/etc. dialect closers are included
        # alongside bare `end` since this language config is shared with Octave
        # (see "shebangs" above) and both forms are valid there.
        "matlab": {
            "mode": "mode_d",
            "openers": [
                r"\bfunction\b",
                r"\bif\b",
                r"\bfor\b",
                r"\bparfor\b",
                r"\bwhile\b",
                r"\bswitch\b",
                r"\btry\b",
                r"\bclassdef\b",
                r"\bproperties\b",
                r"\bmethods\b",
                r"\benumeration\b",
                r"\bevents\b",
            ],
            "closers": [
                r"\bend\b",
                r"\bendfunction\b",
                r"\bendif\b",
                r"\bendfor\b",
                r"\bendparfor\b",
                r"\bendwhile\b",
                r"\bendswitch\b",
                r"\bendtry\b",
                r"\bendclassdef\b",
                r"\bendproperties\b",
                r"\bendmethods\b",
                r"\bendenumeration\b",
                r"\bendevents\b",
            ],
            "function_opener": r"^[ \t]*function\b",
            "class_opener": r"^[ \t]*classdef\b",
            "comment_marker": "%",
        },
        # #2410: LiveCode (Script + Builder) has no braces for scope -- handler
        # bodies run from `on|command|function|getprop|setprop <name>` /
        # `handler <name>(...)` to `end <name>` / `end handler`, and control
        # blocks are `if...end if` / `repeat...end repeat` / `try...end try` /
        # `switch...end switch` / `unsafe...end unsafe`. Previously unregistered
        # here, so it silently fell through to Mode B brace-slicing, which finds
        # no `{`/`}` and produced ONE FunctionNode for the entire 98-file
        # language-crucible corpus despite 781 correct raw `func_start` signals.
        # Same routing-only failure class as MATLAB #1266 / yacc #2351.
        #
        # Every opener/closer is start-of-statement anchored (`^[ \t]*...`), for
        # two reasons the generic non-anchored mode_d configs don't need: (1) the
        # bare closer `end` also spells `end repeat` / `end if` / `end handler` /
        # `end <handlername>` etc., so a non-anchored `\bif\b` opener would
        # double-count `end if` as +1/-1 instead of a clean -1; (2) `function` is
        # also a LiveCode *operator* (`the ... function of ...`) and `if`/`repeat`
        # appear inside expressions. Anchoring also makes `next repeat` /
        # `exit repeat` / `else if` / `else` fall out for free (they don't start
        # with an opener keyword). The remaining ambiguity -- `if COND then
        # STATEMENT` one-liners (no `end if`) vs. `if COND then` block headers --
        # is handled by a dedicated guard in `_slice_by_keywords`' net-change
        # pass, analogous to the Ruby/Elixir inline-modifier guard.
        "livecode": {
            "mode": "mode_d",
            "openers": [
                r"^[ \t]*(?:private[ \t]+|public[ \t]+)?(?:on|command|function|getprop|setprop)\b",
                # `handler <name>(...)` opens a body; `handler type <Name>(...)` is a
                # one-line handler-type (function-pointer) declaration, not a body.
                r"^[ \t]*(?:private[ \t]+|public[ \t]+)?handler[ \t]+(?!type\b)",
                r"^[ \t]*repeat\b",
                r"^[ \t]*if\b",
                r"^[ \t]*switch\b",
                r"^[ \t]*try\b",
                r"^[ \t]*unsafe\b",
            ],
            "closers": [r"^[ \t]*end\b"],
            "function_opener": (
                r"^[ \t]*(?:private[ \t]+|public[ \t]+)?(?:on|command|function|getprop|setprop)\b"
                r"|^[ \t]*(?:private[ \t]+|public[ \t]+)?handler[ \t]+(?!type\b)"
            ),
            "ignore_case": True,
        },
        # ==========================================
        # 🪓 INTEGRATION MODE E: Terminator Cleaving
        # ==========================================
        "sql": {
            "mode": "mode_e",
            "terminator": r";",
            "igniter": r"\b(SELECT|CREATE|UPDATE|DELETE|INSERT|ALTER|DROP|GRANT|REVOKE|WITH|DECLARE|TRUNCATE)\b",
        },
        "erlang": {
            "mode": "mode_e",
            # #6572: a clause-ending `.` is followed by whitespace or a comment, never a word character: a float
            # (`3.14`), a record field (`#r.f`) and `..` / `...` are not terminators.
            "terminator": r"\.(?![\w.])",
            "igniter": r"^[a-z_][a-zA-Z0-9_]*\s*(?:\(|->)",
        },
        "prolog": {
            "mode": "mode_e",
            "terminator": r"\.",
            "igniter": r"^[a-z_][a-zA-Z0-9_]*\s*(?:\(|:-)",
        },
    }

    @classmethod
    def get_config(cls, lang_id: str) -> dict | None:
        """Resolves aliases and returns the structural signature config for the language."""
        if not lang_id:
            return None
        normalized_id = lang_id.lower()
        base_id = cls._ALIASES.get(normalized_id, normalized_id)
        return cls.DEFINITIONS.get(base_id)

    @classmethod
    def get_mode(cls, lang_id: str) -> str | None:
        """Returns the specific integration mode required for the language."""
        config = cls.get_config(lang_id)
        return config["mode"] if config else None


# ------------------------------------------------------------------------------
# THE DETECTOR (Structural Detector)
# ------------------------------------------------------------------------------

# #1264: languages whose own `class_start` rule has been verified (via
# `python tests/tools/tree_sitter_accuracy_audit.py --lang <x>` against the
# language-crucible corpus) to produce correct, precise named-entity
# extraction when reused as the class-list source in `splice()`, in place of
# the old generic `class|struct|interface|trait|enum` fallback regex. Every
# other language's `class_start` was written purely for numeric signal-
# counting (a structural risk-boundary count feeding `equations`/`counts`,
# same as `branch` or `io`) and is looser than a real declaration anchor --
# e.g. C's intentionally also matches bare struct-TYPE-usage sites like
# `struct foo_ops ops;` (see its own inline comment, epic #813/#822) for
# risk-signal purposes, which floods the named-entity class list with
# phantom/misattributed entries if reused here unmodified (confirmed: C's
# found_classes 45->0 and extra_classes 7->23 on the crucible corpus when
# tried without this gate). Extending this set to the remaining languages
# needs the same kind of per-language hardening pass
# epic #813 already did for func_start/args/class_start's OWN extraction
# gauntlets -- tracked as a follow-up (#1295), not attempted wholesale here.
# #1295: languages permanently OUT OF SCOPE for named class extraction, whatever
# their own `class_start` rule matches. Their rule targets something that is not an
# OOP-shaped entity at all, so the `class_data` schema it would populate
# (`class_name`, `inheritance_parents`, `method_count`, `state_entanglement` --
# record_keeper.py) has nowhere to put a real answer: every row would carry
# `method_count=0`/`inheritance_parents=[]` forever. css's rule matches *selectors*
# (`.foo`, `#bar`); html's matches a curated risk-relevant TAG list (`form`, `table`,
# `svg`, custom elements) chosen for attack surface, not for class-likeness. The full
# reasoning, and the instruction to re-derive from it rather than re-open the question
# cold, is tests/extraction/how_to_extend_class_start_named_extraction.md's "Decided:
# not extending css or html" section.
#
# This gate exists because the decision was documented but never *enforced*, and so was
# silently reversed: #1824 (a css `class_start` REGEX improvement) added "css" to the
# allowlist below five days after the decision was written, with no mention of it, and
# css's crucible `found_classes` went 0 -> 90 in the same commit. Nothing caught it --
# the two tools that reconcile class extraction (tree_sitter_accuracy_audit.py,
# tri_comparison_chart.py) each force css/html's class panels to N/A *for this very
# decision*, so the one place the reversal would have shown up was already blind to it.
# Both now import this set instead of keeping their own copy, and
# `test_class_extraction_scope_decision_is_enforced` fails if a language is ever added
# to the allowlist without removing it here.
#
# The numeric `class_start` SIGNAL is deliberately NOT affected: the decision says so in
# as many words ("unaffected by this decision and stays exactly as-is for both
# languages"). css still counts 1 class_start for `.rosetta-risk {`, and that count still
# feeds the risk equations -- what it must not do is claim a selector is a named class.
_CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS = frozenset({"css", "html"})

_CLASS_START_NAMED_EXTRACTION_LANGS = frozenset(
    {
        # #1904: ABAP can't go through this epic's own documented
        # verification method (tree_sitter_accuracy_audit.py against
        # tree-sitter ground truth) -- it has no tree-sitter grammar at
        # all, one of only 5 gg_only languages with neither tree-sitter
        # nor ctags. Verified instead via direct source cross-check
        # (docs/language_status/abap.md §9): 100% precision on all 12 real
        # DEFINITION/IMPLEMENTATION matches across abapGit's 6 real
        # classes, zero false positives. Without this entry the generic
        # fallback regex (lowercase-only `class|struct|interface|trait|
        # enum`, no re.I) can never match ABAP's always-uppercase `CLASS
        # <name> DEFINITION` syntax, so the named classes list stays
        # permanently empty regardless of #1898's prism.py fix.
        "abap",
        "apex",
        "c",
        # #1974: Dockerfile has no `class` keyword and thus fails the generic
        # fallback regex. Its own class_start safely extracts build stage
        # boundaries (either the explicit `AS <alias>` name or the base image).
        "dockerfile",
        # tri-comparison-ledger-sweep (embedded_python, 2026-08-31): embedded_python's
        # own class_start regex already matches real Python `class Name:` syntax
        # correctly -- it was simply never added to this allowlist (same "never in
        # scope, not decided out" gap as cobol's own entry above), so the named class
        # list stayed empty regardless of struct_class_start's own accurate count.
        "embedded_python",
        "jcl",
        # gitgalaxy#3077: bms's class_start regex extracts the DFHMSD mapset
        # name (`CUSTSET DFHMSD TYPE=...` -> "CUSTSET", TYPE=FINAL excluded) --
        # the generic fallback regex (class|struct|interface|trait|enum) can
        # never match HLASM macro syntax, the jcl/dockerfile shape above.
        "bms",
        # #1858: cobol's own class_start regex already matches PROGRAM-ID/CLASS-ID/
        # INTERFACE-ID/FACTORY/OBJECT correctly and identically to universal-ctags'
        # independent reading (verified directly, e.g. cics-banking-sample-application-
        # cbsa/BANKDATA.cbl:35's `PROGRAM-ID. BANKDATA.` -> "BANKDATA", matching ctags'
        # own tag) -- cobol was simply never added to this allowlist (not decided out
        # like css/html, just never in scope for epic #1295 since that epic's own
        # verification method requires a tree-sitter grammar cobol doesn't have; this
        # one is verified via docs/self_scan/tri_comparison_ledger.json's
        # cobol/class/existence/agree[ctags]_vs[gitgalaxy] entry against ctags instead).
        # Without this entry the generic fallback regex (class|struct|interface|trait|
        # enum) can never match COBOL's PROGRAM-ID syntax, so the named classes list
        # stayed permanently empty (0/19 real classes) despite cobol's own regex working.
        "cobol",
        "cpp",
        # #9200: crystal's class_start captures the whole namespaced name (`HTTP::Client`).
        "crystal",
        "csharp",
        # #2511: db2_sql's class_start extracts CREATE TABLE / VIEW / TABLESPACE
        # names (schema-qualified, optionally double-quoted -- the quote pair is
        # stripped below, sqlite's shape). Like sqlite/cobol/jcl it is a
        # tree-sitter-blind language, verified against planted corpus programs
        # rather than tree_sitter_accuracy_audit.py. Without this entry the
        # generic fallback regex (class|struct|interface|trait|enum) can never
        # match CREATE TABLE, so the named class list would stay permanently
        # empty despite db2_sql's own regex working.
        "db2_sql",
        # #5622: postgresql's class_start extracts CREATE TABLE / VIEW / TYPE / DOMAIN
        # names, same shape and same tree-sitter-blind verification as db2_sql.
        "postgresql",
        # #3211-followup: csd's class_start extracts the CICS PROGRAM a transaction
        # routes to (`DEFINE PROGRAM(BNK1CRA)` -> "BNK1CRA") and its func_start the
        # transaction (`DEFINE TRANSACTION(OCRA)` -> "OCRA") -- the deployable-module
        # / entry-point pair of a CSD deck. Tree-sitter-blind and ctags-blind like
        # the rest of the mainframe family; verified against the pinned corpus. csd
        # was overlooked here when it landed (#3251), so its DEFINE records counted
        # as signals (struct_func_start/struct_class_start) but the generic fallback
        # regex (class|struct|interface|trait|enum) never matched DEFINE, leaving
        # csd the one language on the tri-comparison chart with no named units.
        "csd",
        "dart",
        "fortran",
        "go",
        "groovy",
        "haskell",
        # #2503: hlasm's class_start extracts the DSECT name (`WSAREA DSECT`
        # -> "WSAREA") -- the generic fallback regex (class|struct|interface|
        # trait|enum) can never match HLASM syntax, the bms/jcl shape above.
        # Tree-sitter-blind; verified against planted corpus programs.
        "hlasm",
        "java",
        "javascript",
        "kotlin",
        # livecode tri-comparison manual verification (2026-08-28): gg_only
        # language (no tree-sitter, no ctags), verified via direct source
        # cross-check instead -- see docs/language_status/livecode.md. Its own
        # class_start regex cleanly extracts both real declaration forms in the
        # corpus: `.livecodescript` `script "Name"` (quoted) and `.lcb`
        # `module com.x.y` (bareword reverse-DNS). Without this entry the generic
        # fallback regex (lowercase `class|struct|interface|trait|enum`) can never
        # match `script`/`behavior`/`module`/`widget`/`library`, so the named
        # class list stayed permanently empty (0 of ~96 real objects) regardless
        # of struct_class_start's own accurate count.
        "livecode",
        "lua",
        "makefile",
        "matlab",
        "objective-c",
        "perl",
        "php",
        # #2502: pli's class_start is DEFINE STRUCTURE / DEFINE ORDINAL with the name
        # in group 1; the generic fallback (`class|struct|...`) can never match it.
        "pli",
        "powershell",
        "python",
        # #2504: rexx's class_start is ooRexx's `::CLASS name` with the name in
        # group 1; the generic fallback (`class|struct|...`, lowercase-only, no
        # `::` anchor) can never match the directive form. Tree-sitter-blind;
        # verified against planted corpus programs.
        "rexx",
        "ruby",
        "rust",
        "scala",
        "shell",
        "solidity",
        # sqlite tri-comparison verification (2026-08-30): ctags-only language
        # (no tree-sitter grammar), verified against universal-ctags' `t` (table)
        # kind via docs/self_scan/tri_comparison_ledger.json's
        # sqlite/class/existence shape rather than tree_sitter_accuracy_audit.py.
        # The epic #813/#836 `class_start` regex already handles every real form
        # in the corpus -- schema-qualified (`main.users`), all three quoted-
        # identifier styles, `IF NOT EXISTS`, `VIRTUAL TABLE ... USING fts5`, the
        # vertical `CREATE TABLE IF NOT EXISTS\n  users` gap, and (via prism's
        # `/* */` stripping) MediaWiki's `CREATE TABLE /*_*/actor` prefix-comment
        # convention -- and lands on 73/73 real tables across the pinned crucible
        # corpus (40 scanned files) vs. ctags' 66, the 7-table gap being ctags'
        # own `t`-kind misses (virtual tables, tables after a leading `BEGIN;`,
        # backtick-quoted identifiers -- see the validated
        # sqlite/class/existence/agree[gitgalaxy]_vs[ctags] ledger entry), not a
        # gitgalaxy defect. Without this entry the generic fallback regex
        # (lowercase `class|struct|interface|trait|enum`) can never match
        # `CREATE TABLE`, so the named class list stayed permanently empty
        # (0 of ~183 real tables) despite sqlite's own regex working.
        "sqlite",
        "swift",
        "tcl",
        "typescript",
        # #2644: yacc gets its own `class_start` (`%union`, a grammar's one real
        # compound-type declaration) in the SAME change that adds this entry, and
        # the entry is the load-bearing half. A grammar file's embedded C action
        # code is full of ordinary `struct foo` declarations, so the legacy
        # generic fallback (`class|struct|interface|trait|enum`) reads them all as
        # classes: 17 on config.y and 9 on jailparse.y where the honest answer is
        # 1 each, and 109 across all four real grammar files in the crucible
        # corpus (gnucobol's 18k-line parser.y alone contributes 56, with no
        # `%union` and therefore no real class at all). Wiring the rule without
        # this entry would make yacc WORSE than the `None` it replaced.
        #
        # Verified by direct source cross-check rather than
        # tree_sitter_accuracy_audit.py: yacc is one of the tree-sitter-blind
        # languages (no grammar available to this repo's tooling), the same
        # position abap/cobol/jcl/sqlite are in above. Measured: `%union` fires
        # exactly once in each grammar that has one (config.y:1, jailparse.y:45),
        # zero times in the two that don't (gnucobol's parser.y/scanner.l use
        # `%define api.value.type` instead) -- 100% precision, no false positives,
        # documented in docs/language_status/yacc.md §8.
        "yacc",
        "zig",
        # #9200: each names declarations its own way (`-record(state, ...)`, `mutable struct X`,
        # `Foo* = ref object`, `X <- R6Class(...)`), none of which the generic fallback reads. Their
        # spans are not brace spans either: see `_resolve_class_scope_end` and the indentation tuple.
        "erlang",
        "julia",
        "nim",
        "r",
    }
)

# #10705: R binary operators that continue an expression onto the next line.
_R_CONTINUES = re.compile(r"(?:[-+*/^,|&=<>~!:$@]|%[^%\n]*%)[ \t]*$")


def _r_function_span(code: str, paren_idx: int, detector: Any, header_start: int) -> tuple[int, int] | None:
    """End of an R function whose header's `(` sits at `paren_idx`, and where its parameter list ends.

    A `{` after the parameters opens the body; otherwise the body is a single expression: it runs to the end of
    its line, past any open bracket and any trailing binary operator. A brace-less `name = function(x) x` is
    None: `=` also names a call argument (`list(col = function() 1)`), which is not a definition.
    """
    params_end = detector._find_balanced_end(code, paren_idx, "(", ")")
    n = len(code)
    pos = params_end
    while pos < n and code[pos] in " \t\r\n":
        pos += 1
    if pos < n and code[pos] == "{":
        return detector._find_balanced_end(code, pos, "{", "}"), params_end
    if "<-" not in code[header_start:paren_idx]:
        return None
    depth = 0
    limit = min(n, params_end + 4000)
    while pos < limit:
        ch = code[pos]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch == "\n" and depth == 0:
            line_start = code.rfind("\n", 0, pos) + 1
            if not _R_CONTINUES.search(code[max(line_start, params_end) : pos]):
                break
        pos += 1
    return pos, params_end


_CLASS_START_REQUIRES_BODY_ANCHOR = frozenset({"c", "cpp"})

# #2440: Lua long-bracket literals -- `[[ ... ]]` / `[=[ ... ]=]` strings and
# `--[[ ... ]]` long comments. Blanked to same-length filler (newlines kept, so
# offsets and line numbers are preserved) when building the embedded-language
# TRIGGER scan view in `_partition_segments`: a `<script>` / `<style>` sitting
# inside a `Write([[<!doctype html> ... ]])` heredoc is string data, not a real
# embedded segment, and must not carve the enclosing Lua function in half.
_LUA_LONG_BRACKET_RE = re.compile(r"(?:--)?\[(=*)\[.*?\]\1\]", re.DOTALL)


def _lua_lb_opener_in_string(text: str, opener_start: int) -> bool:
    """#2437: a `[[` / `[=[` that sits inside a single-line `"..."` / `'...'`
    string literal is string DATA, not a real long-bracket opener --
    `lexerror("[=[alo]]", ...)` and bracket-shaped escape-test data in the Lua
    test suite (`literals.lua`). Blanking it corrupts the surrounding real
    string (a quoted `[[...]]` collapses to four bare quotes, which then read
    as a Python triple quote and swallow dozens of following lines, including
    real `local function` declarations). Detected by scanning the line prefix
    for an unclosed quote."""
    line_start = text.rfind("\n", 0, opener_start) + 1
    seg = text[line_start:opener_start]
    in_q: str | None = None
    i = 0
    while i < len(seg):
        c = seg[i]
        if c == "\\":
            i += 2
            continue
        if in_q is not None:
            if c == in_q:
                in_q = None
        elif c in ('"', "'"):
            in_q = c
        i += 1
    return in_q is not None


def _lua_long_bracket_blank(m: "re.Match[str]") -> str:
    if _lua_lb_opener_in_string(m.string, m.start()):
        return m.group(0)
    return "".join("\n" if ch == "\n" else " " for ch in m.group(0))


def _mask_lua_long_brackets(text: str) -> str:
    return _LUA_LONG_BRACKET_RE.sub(_lua_long_bracket_blank, text)


# #2011: cpp needs its own body-anchor check, not C's flat "stop at the first {/;/,/)/="
# lookahead -- C++'s inheritance-list syntax (`class Foo : public A, public B { ... }`,
# `class Foo : public Base<X, Y> { ... }`) legitimately contains top-level commas and
# angle-bracket template args between the class name and its real body, which the C-only
# regex would misread as an early terminator, falsely excluding a real multi-inheritance
# or templated-base class definition (confirmed via direct regex testing before this
# function was written specifically to avoid that regression). Depth-aware scan, the same
# style as `_dart_scan_terminator`/`_count_top_level_args` elsewhere in this file:
_CPP_BODY_ANCHOR_SEARCH_WINDOW = 500


# #9328: a directive line and its `\`-continued lines (the alternatives never overlap: linear)
_C_DIRECTIVE_SPAN = re.compile(r"^[ \t]*#(?:[^\n\\]|\\[^\n]|\\\n)*", re.M)


def _c_directive_spans(code_stream: str) -> list[tuple[int, int]]:
    """#9328: the `[start, end)` of every multi-line (`\\`-continued) C-family preprocessor directive. A `struct X {`
    inside a macro body (fmt `FMT_STRING_IMPL`) is text for the expansion, not a class of this file: read as one it
    owned every function after it."""
    return [m.span() for m in _C_DIRECTIVE_SPAN.finditer(code_stream) if "\n" in m.group(0).rstrip("\n")]


def _cpp_class_has_body(code_stream: str, scan_start: int) -> bool:
    """True if a real `{` body opens before any of `;`, a top-level `=`, or (before an
    inheritance-list `:` has been seen) a top-level `,` -- the same three non-definition
    signals C's own lookahead already guards against (a bare forward declaration, a
    default-template-arg/other declarator context, and a type-USE inside a larger
    declarator list, e.g. `struct Foo *a, *b;` or a function parameter default
    `void f(struct Foo* p = nullptr)`), but with real paren/bracket/angle depth tracking
    so a real inheritance list's own top-level commas and template args don't trigger a
    false negative. A `)` closing a paren this scan never opened means the scan has
    walked out of an enclosing, already-open context (e.g. a parameter list the class
    match started inside) without finding a real body -- treated the same as any other
    non-definition signal, matching C's own inclusion of `)` in its stop-char set."""
    depth_paren = depth_bracket = depth_angle = 0
    seen_colon = False
    limit = min(scan_start + _CPP_BODY_ANCHOR_SEARCH_WINDOW, len(code_stream))
    pos = scan_start
    while pos < limit:
        ch = code_stream[pos]
        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            if depth_paren == 0:
                return False
            depth_paren -= 1
        elif ch == "[":
            depth_bracket += 1
        elif ch == "]":
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == "<":
            depth_angle += 1
        elif ch == ">":
            depth_angle = max(0, depth_angle - 1)
        elif depth_paren == 0 and depth_bracket == 0 and depth_angle == 0:
            if ch == "{":
                return True
            if ch == ":":
                seen_colon = True
            elif ch in ";=" or (ch == "," and not seen_colon):
                return False
        pos += 1
    return False


# #1918: ABAP's real parameter declarations live in the DEFINITION section
# (`METHODS name IMPORTING ... .` / `CLASS-METHODS name IMPORTING ... .`), never inside the
# IMPLEMENTATION section's `METHOD name. ... ENDMETHOD.` body that _slice_by_labels (Mode A)
# slices per function -- so a per-function args count needs its own DEFINITION-section lookup,
# built once per file (not re-scanned per function) and indexed by method name.
_ABAP_METHOD_DECL_RE = re.compile(r"^[ \t]*(?:METHODS|CLASS-METHODS)[ \t]+([a-zA-Z_][a-zA-Z0-9_~]*)", re.I | re.M)

# Within one method's DEFINITION-section signature span, real parameter-binding clauses
# (IMPORTING/EXPORTING/CHANGING/RETURNING/RECEIVING/EXCEPTIONS) are found the same way the
# `args` structural signature finds them elsewhere -- this constant intentionally mirrors that
# regex's own keyword list (not the compiled `args` rule itself, which is a per-clause
# EXISTENCE detector -- see its own comment in language_standards.py -- not usable here, where
# the whole point is counting every declared parameter NAME within a clause, not just detecting
# that the clause exists).
_ABAP_PARAM_CLAUSE_KEYWORDS = ("IMPORTING", "EXPORTING", "CHANGING", "RETURNING", "RECEIVING", "EXCEPTIONS")
_ABAP_PARAM_CLAUSE_RE = re.compile(r"\b(" + "|".join(_ABAP_PARAM_CLAUSE_KEYWORDS) + r")\b", re.I)
# A parameter declaration line always starts with its (optionally `!`-escaped) name -- real
# ABAP formatting in this corpus keeps each parameter's full declaration (name, TYPE clause,
# DEFAULT/OPTIONAL modifiers) on one line, so a per-line anchor is sufficient without needing
# to also parse the TYPE clause itself.
_ABAP_PARAM_LINE_RE = re.compile(r"^[ \t]*!?[a-zA-Z_][a-zA-Z0-9_]*", re.M)
# RETURNING's parameter is always exactly one `VALUE(name)` -- never a bare name line the way
# IMPORTING/EXPORTING/CHANGING/RECEIVING/EXCEPTIONS parameters are.
_ABAP_RETURNING_VALUE_RE = re.compile(r"VALUE[ \t]*\([ \t]*[a-zA-Z_][a-zA-Z0-9_]*[ \t]*\)", re.I)

# Canonicalizes one assembly `args` register match to the physical register it names, so
# different-width references to the SAME argument-passing slot (edi/rdi, w3/x3, al/ah/ax)
# collapse to one distinct count instead of being counted as separate arguments. Order matters
# -- earlier alternatives must be tried first since some patterns are prefixes of others (e.g.
# an [er]-prefixed di/si/dx/cx must be checked before the bare si/di fallback).
_ASSEMBLY_ARG_REG_CANON_RE = re.compile(r"^(?:[er](di|si|dx|cx)|(r[89])[dwb]?|w([0-7])|([abcd])[xhl])$", re.IGNORECASE)

# #1853: languages whose signatures genuinely use `<...>` for generics/templates,
# so `_count_top_level_args` should track `<`/`>` as bracket depth for them. Every
# other language reaching that counter (Python's `def foo(a = (x < y))` default-
# value repro, plain C, etc.) has no such syntax, so treating `<`/`>` there as
# anything but ordinary comparison/shift operators only ever corrupts the depth
# counter -- gating removes that false-positive class without touching the
# generic-tracking these languages actually need.
_ANGLE_BRACKET_GENERIC_LANGUAGES = frozenset(
    {"cpp", "rust", "csharp", "java", "kotlin", "scala", "typescript", "swift", "go", "dart"}
)

# #1949: `_slice_by_labels`' shared `assembly_returns` terminator vocabulary is
# ambiguous in these specific languages -- the same keyword is real, legitimate
# MID-body control flow there, not a statement that ends the enclosing
# function/paragraph/method, confirmed against real corpus source: Fortran's
# `EXIT` is a DO-loop break (`language-crucible/data/fortran/wrf/module_sf_noahdrv.F:1999`,
# inside `SUBROUTINE SFLX`), ABAP's `RETURN`/`EXIT` are an early-exit guard
# clause and a DO-loop break respectively (both inside method `delete`,
# `language-crucible/data/abap/abapGit/zcl_abapgit_ajson.clas.abap:192,307`).
# Excluded per-language rather than dropped from the shared pattern outright,
# since the same keyword IS a valid terminator in other Mode A languages (e.g.
# REXX's own `RETURN`/`EXIT`; COBOL and PL/I opt out of the cut wholesale, #4301).
# #3338: a batch `call :label` site, anywhere on its line (`if ... call :x`,
# `... && call :x` are common). The `:` is required -- `call other.bat` runs
# another script, not a label. Same name class as batch's func_start, bounded.
_BATCH_CALL_TARGET_RE = re.compile(r"\bcall[ \t]+:([A-Za-z_][\w.-]{0,63})", re.I)

# The brace-sliced languages whose `outside_literals` scope filter shields with
# `_build_brace_safe_stream` (their own string/char literal syntax) rather than
# the indentation slicer's python-shaped shield.
_BRACE_LITERAL_SHIELD_LANGS = frozenset(
    {
        "apex", "c", "cpp", "csharp", "dart", "go", "groovy", "java", "javascript", "kotlin",
        "objective-c", "php", "rust", "scala", "solidity", "swift", "typescript", "zig",
    }
)  # fmt: skip


def _blank_keeping_holes(text: str, hole_open: str) -> str:
    """Index-aligned blank of a string literal that KEEPS its interpolation holes' text: `${...}` in a JS/TS
    template literal (`hole_open="${"`) or `{...}` in a python f-string (`hole_open="{"`, `{{` is a literal
    brace). A hole is code, so a rule keyword inside it still counts; the literal text around it does not."""
    out: list[str] = []
    i = 0
    n = len(text)
    width = len(hole_open)
    while i < n:
        if text.startswith(hole_open, i) and not (hole_open == "{" and text.startswith("{{", i)):
            depth = 1
            j = i + width
            while j < n and depth:
                depth += (text[j] == "{") - (text[j] == "}")
                j += 1
            end = j if depth == 0 else n
            out.append(" " * width)
            out.append(text[i + width : end - 1 if depth == 0 else end])
            if depth == 0:
                out.append(" ")
            i = end
            continue
        if hole_open == "{" and text.startswith("{{", i):
            out.append("  ")
            i += 2
            continue
        out.append("\n" if text[i] == "\n" else " ")
        i += 1
    return "".join(out)


# #9834: javascript's class-member scope filter (`_js_class_member_spans`): a class body opens where
# `_ts_js_body_opens` says; a member head is `name(params) {` (the keyword is already consumed by the match).
_JS_BRACE_RE = re.compile(r"[{}]")
_JS_METHOD_HEAD_RE = re.compile(r"[ \t]*+\([^()\n]*+\)[ \t]*+\{")

# #8908: Perl's `perl_literals` scope filter. Strings and quote-like regex literals
# (`m//`, `s///`, `qr//`, `tr`, `y`, `q`/`qq`/`qw`/`qx`, a bare `/.../` after an operator)
# are blanked index-aligned, so a `?:`, `:` or `|` inside one is not read as code.
_PERL_QOP = r"(?<![\w$@%&:>-])"
_PERL_SLASH_BODY = r"(?:\\.|[^/\\\n])*"
_PERL_BRACE_BODY = r"\{(?:\\.|[^{}\\\n]|\{[^{}\n]*\})*\}"
_PERL_LITERAL_RE = re.compile(
    r'"(?:\\.|[^"\\])*"'
    r"|'(?:\\.|[^'\\]){0,200}'"
    r"|" + _PERL_QOP + r"(?:s|tr|y)[ \t]*/" + _PERL_SLASH_BODY + "/" + _PERL_SLASH_BODY + "/[a-z]*"
    r"|" + _PERL_QOP + r"(?:qr|qq|qw|qx|q|m)[ \t]*/" + _PERL_SLASH_BODY + "/[a-z]*"
    r"|" + _PERL_QOP + r"(?:s|tr|y)[ \t]*" + _PERL_BRACE_BODY + r"[ \t]*" + _PERL_BRACE_BODY + "[a-z]*"
    r"|" + _PERL_QOP + r"(?:qr|qq|qw|qx|q|m)[ \t]*" + _PERL_BRACE_BODY + "[a-z]*"
    r"|/" + _PERL_SLASH_BODY + "/[a-z]*"
)
_PERL_BARE_SLASH_AFTER = re.compile(
    r"(?:(?:=~|!~|\(|,|;|\{|&&|\|\||[=?:!])[ \t]*$)|(?:\b(?:if|unless|while|split|grep|map|return|and|or|not)[ \t]+$)"
)


def _build_perl_safe_stream(code: str) -> str:
    """Index-aligned copy of `code` with Perl string and regex literals blanked (#8908)."""
    out: list[str] = []
    pos = 0
    last = 0
    while True:
        m = _PERL_LITERAL_RE.search(code, pos)
        if not m:
            break
        text = m.group(0)
        if text[0] == "/" and not _PERL_BARE_SLASH_AFTER.search(code[max(0, m.start() - 40) : m.start()]):
            pos = m.start() + 1  # division or defined-or, not a regex
            continue
        out.append(code[last : m.start()])
        out.append("".join("\n" if c == "\n" else " " for c in text))
        last = pos = m.end()
    out.append(code[last:])
    return "".join(out)


# #10123: `define_method(:name) do ... end` / `{ ... }` declares a method whose body is the block. Only a literal
# name with a block on the head line: an interpolated or variable name, or `define_method(:a, instance_method(:b))`,
# declares no unit, so its calls stay with the enclosing scope.
_RUBY_DEFINE_METHOD_NAME = r"[^\W\d][" + ID_CONTINUE + r"]*[?!=]?"
_RUBY_DEFINE_METHOD_HEAD = re.compile(
    r"\A[ \t]*(?:self\.)?define(?:_singleton)?_method(?![" + ID_CONTINUE + r"?!])[ \t]*(?:\([ \t]*)?"
    r"(?::(?P<symbol>" + _RUBY_DEFINE_METHOD_NAME + r")"
    r"|:?(?P<quote>['\"])(?P<string>" + _RUBY_DEFINE_METHOD_NAME + r")(?P=quote))"
    r"[ \t]*(?:\)[ \t]*)?(?P<block>\{|do(?![" + ID_CONTINUE + r"?!:]))"
)


def _ruby_define_method_head(line: str, safe_line: str) -> tuple[str, bool] | None:
    """(method name, brace block?) when `line` opens a `define_method` body. The shielded line must be code that
    starts with the call, so the same text inside a heredoc declares nothing."""
    if not safe_line.lstrip().startswith(("define_", "self.define_")):
        return None
    m = _RUBY_DEFINE_METHOD_HEAD.match(line)
    if m is None:
        return None
    return m.group("symbol") or m.group("string"), m.group("block") == "{"


_NON_TERMINATING_KEYWORDS_BY_LANG: dict[str, frozenset[str]] = {
    # #5638: a Fortran `RETURN` is an early exit (inside `IF ... ENDIF`), the unit runs to its `END`
    "fortran": frozenset({"EXIT", "RETURN"}),
    "abap": frozenset({"RETURN", "EXIT"}),
}

# #4301: COBOL and PL/I take no `assembly_returns` cut at all. Their GOBACK / EXIT /
# RETURN are statements, not the end of the paragraph or procedure: they sit inside
# an `IF ... END-IF` or after `ELSE` (cics-banking-sample-application-cbsa
# UPDCUST.cbl:194, pli/dsf_cics_admin/R0010422.pli:315), `EXIT PERFORM` /
# `EXIT PARAGRAPH` leave a loop or paragraph from mid-body
# (gnucobol/CBL_OC_DUMP.cob:239), and `\bRETURN\b` even matches the paragraph's own
# header `RETURN-TO-PREV-SCREEN.` (carddemo COBIL00C.cbl:273). Cutting at the last
# such line threw everything after it -- PERFORM/CALL edges, LOC, complexity -- out of
# every unit. A unit in these languages runs to the next unit header, or to the
# structural end found by `_STRUCTURAL_UNIT_END_LANGS`' own marker, whichever is first.
#
# COBOL: a paragraph or section never runs past its program's end -- `END PROGRAM`
# (and the OO/function siblings), `END DECLARATIVES`, or the header of a nested or
# sibling program (a DIVISION header or a `*-ID` paragraph). Line-leading only,
# modulo the columns 1-6 sequence area the code stream keeps, and whole words
# (`(?![\w-])`, as `\b` passes a hyphen), so a literal or a hyphenated name
# (`PERFORM END-PROGRAM-RTN`, `PROGRAM-ID-CHECK.`) can't end a unit. The
# marker's line is not part of the unit.
_COBOL_UNIT_END_RE = re.compile(
    r"^(?:[^\n]{6})?[ \t]*(?:"
    r"END[ \t]+(?:PROGRAM|FUNCTION|METHOD|CLASS|FACTORY|OBJECT|DECLARATIVES)"
    r"|(?:IDENTIFICATION|ID|ENVIRONMENT|DATA|PROCEDURE)[ \t]+DIVISION"
    r"|(?:PROGRAM|FUNCTION|CLASS|METHOD)-ID"
    r")(?![\w-])",
    re.I | re.M,
)
_STRUCTURAL_UNIT_END_LANGS = frozenset({"cobol", "pli"})


# #10128: what an expression-function scan reads: a string or character literal (skipped whole, so its
# brackets don't count), a bracket, a `;`, or the word `is`.
_ADA_EXPRESSION_TOKEN_RE = re.compile(r"\"[^\"\n]*\"|(?<![\w)])'[^\n]'|[();]|(?<![\w'.])is(?![\w])", re.I)
_ADA_OPENS_EXPRESSION_RE = re.compile(r"[ \t\r\n]*+\(")


def _ada_expression_function_end(code: str, start: int) -> int | None:
    """#10128: absolute index just past the `;` closing `function F ... is (expression);`.

    `start` is just past the subprogram's name. None when the declaration is anything else."""
    depth = 0
    expression = False
    for token in _ADA_EXPRESSION_TOKEN_RE.finditer(code, start):
        text = token.group()
        if text == "(":
            depth += 1
        elif text == ")":
            depth -= 1
        elif depth == 0 and text == ";":
            return token.end() if expression else None
        elif depth == 0 and not expression and text.lower() == "is":
            if not _ADA_OPENS_EXPRESSION_RE.match(code, token.end()):
                return None
            expression = True
    return None


# #10128: every labelled end of a unit; a qualified `end Pkg.Name;` closes `Name`.
# An operator function's `end "<";` names it with the quotes, as its `func_start` capture does.
_ADA_NAMED_END_RE = re.compile(
    rf'(?<![\w.])end[ \t\r\n]+(?:[\w]+\.)*([{ID_START}][{ID_CONTINUE}]*|"[^"\w\n ]{{1,2}}"|"(?:and|or|xor|mod|rem|abs|not)")[ \t\r\n]*;',
    re.I,
)
# #10128: a body stub and a generic formal subprogram (`with procedure P is <>;`) have no `end` of their own:
# each ends at its `;`.
_ADA_STUB_RE = re.compile(r"[ \t\r\n]*+separate\b", re.I)
_ADA_FORMAL_RE = re.compile(r"(?<![\w.])with\Z", re.I)


def _ada_unit_ends(code: str, matches: list[re.Match[str]]) -> list[int | None]:
    """#8913: per subprogram in `matches`, the absolute index just past the `end Name;` closing it.

    Searched in the whole file, not the greedy sandbox: a parent's own `end Parent;` lies past the
    nested subprograms' headers that cut its sandbox. Units are served innermost first (last header
    first) and each takes one end, so a nested unit with its parent's name keeps the parent's end to
    the parent (#10128). A unit left with none shares the first one after its header (an inner body
    closed by a bare `end;`). None when there is no labelled end (the unit keeps its greedy sandbox)."""
    starts: dict[str, list[int]] = {}
    stops: dict[str, list[int]] = {}
    for end in _ADA_NAMED_END_RE.finditer(code):
        starts.setdefault(end.group(1).casefold(), []).append(end.start())
        stops.setdefault(end.group(1).casefold(), []).append(end.end())
    # "next unclaimed end" is a union-find over each name's ends (a claimed index points at its successor), not a
    # list.pop(at): popping the front of a long nested chain is quadratic (the linear-scale test, #10251)
    skip: dict[str, list[int]] = {name: list(range(len(starts[name]) + 1)) for name in starts}

    def next_free(link: list[int], at: int) -> int:
        root = at
        while link[root] != root:
            root = link[root]
        while link[at] != root:
            link[at], at = root, link[at]
        return root

    ends: list[int | None] = [None] * len(matches)
    for i in range(len(matches) - 1, -1, -1):
        match = matches[i]
        raw_name = match.group(match.lastindex) if match.lastindex else None
        if not raw_name:
            continue
        # just past the name (an operator's captured with both quotes)
        name_end = match.end(match.lastindex or 0)
        ends[i] = _ada_expression_function_end(code, name_end)
        if ends[i] is not None:
            continue
        before = code[max(0, match.start() - 64) : match.start()].rstrip()
        if _ADA_STUB_RE.match(code, match.end()) or _ADA_FORMAL_RE.search(before):
            ends[i] = code.find(";", match.end()) + 1 or None
            continue
        name = raw_name.casefold()
        name_starts = starts.get(name, [])
        link = skip.get(name, [0])
        at = next_free(link, bisect.bisect_left(name_starts, match.end()))
        if at < len(name_starts):
            ends[i] = stops[name][at]
            link[at] = at + 1
        else:
            first = bisect.bisect_left(starts.get(name, []), match.end())
            ends[i] = stops[name][first] if first < len(starts.get(name, [])) else None
    return ends


# #4302: a COBOL program may run statements straight after `PROCEDURE DIVISION.`,
# before any paragraph or section header (batch mains open, loop, close and GOBACK
# there: carddemo CBACT01C.cbl:70-91). Mode A only makes units at headers, so that
# code -- the top of the program's call tree -- belonged to no unit. Each PROCEDURE
# DIVISION's entry code becomes a calls-only `__global_context__` bucket, Python's
# module-level shape: recorded in synthetic_unit_data, never in the function
# population. Line-leading after the sequence area, whole words, like
# `_COBOL_UNIT_END_RE`. The header ends at its separator period (`USING ...` /
# `RETURNING ...` may run over several lines).
_COBOL_PROCEDURE_DIVISION_RE = re.compile(r"^(?:[^\n]{6})?[ \t]*PROCEDURE[ \t]+DIVISION(?![\w-])", re.I | re.M)
_COBOL_SEPARATOR_PERIOD_RE = re.compile(r"\.(?=\s|$)")
# #7170: the main line is a real unit, named after its program. The nearest PROGRAM-ID
# before a PROCEDURE DIVISION names it (a nested program's own ID division precedes its
# own procedure division); the name may be quoted (`PROGRAM-ID. 'MAINLN'.`).
_COBOL_PROGRAM_ID_RE = re.compile(
    r"^(?:[^\n]{6})?[ \t]*+PROGRAM-ID[ \t]*+(?:\.[ \t]*+)?['\"]?([A-Z0-9][A-Z0-9-]*)", re.I | re.M
)
_COBOL_DECLARATIVES_RE = re.compile(r"DECLARATIVES[ \t]*\.", re.I)
# The def_shape of a COBOL main-line unit: a unit the program enters at its start, never
# PERFORMed by name -- so no orphan/duplicate verdict, and never a call-resolution target.
COBOL_MAIN_LINE_SHAPE = "main_line"

# #1949 follow-up: a Mode A "function" can be a bare data/constant definition
# rather than real code -- confirmed against real corpus source. NASM's `equ`
# directive assigns a constant to a label
# (`max_entries:    equ sector_size/entry_size` in
# `language-crucible/data/assembly/bootos/os.asm:166`), and GAS's dot-directives
# define static data the same way (`ape.ident:` immediately followed by
# `.long 2f-1f` -- an ELF note record, not a subroutine -- in
# `language-crucible/data/assembly/cosmopolitan/ape.S:781`; `str.error:` followed
# by `.asciz "error: "` at `ape.S:1226`). Checked against just the FIRST physical
# line of the already-sliced block (not requiring the whole block collapse to one
# line the way the original #1949 single-line-rescue check did) -- a data label's
# swallowed span can run many lines past the directive itself (trailing comments,
# blank lines, or a multi-field record like `ape.ident`'s), so gating on total
# block length under-caught this same shape. Deliberately excludes alignment/
# metadata directives (`.balign`, `.align`, `.p2align`, `.section`, `.size`,
# `.type`) that a REAL function can legitimately open with (entry-point alignment
# is a common, real optimization) -- only directives that unambiguously define a
# VALUE are treated as proof this is data, not code. The gap between the label's
# colon and the directive is `[ \t\n]{0,80}`, not same-line-only whitespace,
# since GAS style commonly puts the label alone on its own line with the
# directive on the next (`ape.ident:` / `\t.long\t2f-1f` on separate lines) --
# bounded to 80 chars, same conservative cap this module's other single-char-class
# gap regexes use, so it stays a fixed-cost lookahead, not an unbounded scan.
# `assembly`'s own `func_start` regex has no visibility into what follows the
# label's colon (it only anchors on the label itself), so this can't be excluded
# there the way COBOL's reserved-word shield excludes SOURCE-COMPUTER/
# OBJECT-COMPUTER -- checked here instead, against the sliced block. Scoped to
# `assembly` only: agc_assembly's own data pseudo-ops are different (`EQUALS`,
# `EBANK=`, ...) and its single-line rescues were confirmed all real via #1949's
# own repro.
# Epic #3264 Phase 3: callee names never emitted as calls_out_to edges --
# control-flow, declaration and operator keywords the invocation regexes
# cannot distinguish from user calls, plus the load forms the `import`
# contract owns (`require`, `include`). Keywords only (#3327 C2, #3361):
# built-ins and stdlib (`print`, `len`, `printf`, `console.log`) ARE calls,
# and the call resolver (#3328) labels them `external`. Case-sensitive on purpose: languages
# whose keywords are case-insensitive (fortran, abap, pli, rexx, db2_sql, ada)
# declare their own lowercase words via the per-language `_calls_out_ignore`
# rule, which is compared casefolded at the filter site for a language declared
# `identifier_case: insensitive`, and exactly for every other language (#3359).
# #3329: member-access separators a call's qualifier is joined by -- `a.b()`,
# `p->f()`, `Ns::f()`, `a?.b()`. Longest first, so `->`/`::`/`?.` win over `.`.
_QUALIFIER_SEPARATORS = ("->", "::", "?.", ".")
# #3772: the template argument list (nested three levels, as cpp.py `_TPL_QUAL`) of a class-template qualifier.
# Only one directly followed by `::` matches, so `operator<`, `operator<<` and a return type's `<...>` stay.
_CPP_TEMPLATE_ARGS = r"<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>"
_CPP_TEMPLATE_QUALIFIER = re.compile(_CPP_TEMPLATE_ARGS + r"(?=[ \t]*::)")
# #3837: in java `->` only ever ends a lambda's parameters (`() -> toJson(gson, x)`),
# so a call right after it is bare, not one on an `<expr>` receiver. Kotlin, Groovy
# and Scala read `->` the same way, but no compiler reference measures them yet.
_LAMBDA_ARROW_LANGS = frozenset({"java"})
_QUALIFIER_SEPARATORS_NO_ARROW = tuple(s for s in _QUALIFIER_SEPARATORS if s != "->")
# #10702: OCaml reads `->` as a match-arm / lambda arrow and `::` as list cons: only `Mod.f` is a qualifier.
_DOT_ONLY_QUALIFIER_LANGS = frozenset({"ocaml"})
_QUALIFIER_SEPARATORS_DOT_ONLY = (".",)
_QUALIFIER_MAX_SEGMENTS = 4
_RUBYISH = frozenset({"ruby", "crystal"})
# #10123: the head of a singleton method (`def self.build`, `def Maker.build`): `self` there is the class, so a
# `new` the unit calls bare (or as `self.new`) constructs the owner, as `self.class.new` does in an instance method.
# The head may follow modifier words (`private def self.x`), or be a `define_singleton_method` block. Group 1 is the
# receiver of a `def`.
_RUBY_SINGLETON_HEAD = re.compile(
    r"\s*+(?:[a-z_]++[ \t]++){0,2}def[ \t]++(self|[A-Z]\w*+)[ \t]*+\." + r"|\s*+(?:self\.)?define_singleton_method\b"
)
_RUBY_SINGLETON_CLASS = re.compile(r"<<\s*self")
_QUALIFIER_MAX_IDENT = 64


# #3913: the family is recognised by the pattern's TEXT, not by object identity. A rule reaches a
# scan worker pickled whenever the pool spawns (Windows, macOS): the string or compiled pattern it
# holds is then a new object, `is` never matched, and qualifier capture was silently off there.
# #5633: `//`-comment languages with a `--` operator. The literal shield must not read `--` as a comment.
_DECREMENT_OPERATOR_LANGS = frozenset(
    {
        "c",
        "cpp",
        "objective-c",
        "glsl",
        "java",
        "groovy",
        "kotlin",
        "csharp",
        "javascript",
        "typescript",
        "php",
        "go",
        "swift",
        "dart",
        "apex",
        "solidity",
        "zscript",
    }
)

_QUALIFIED_CALLS_OUT_SOURCES = frozenset(getattr(p, "pattern", p) for p in QUALIFIED_CALLS_OUT_PATTERNS)

# #10128: `(*fp)(x)` and `(*tp->getattro)(v)` call through a dereferenced pointer. The `(` follows a statement or
# expression opener; after a name, `*`, `&`, `>` or `,` it declares a function pointer (`void (*fp)(int)`), and so
# does a parameter list that opens on a type.
_DEREF_CALL_RE = re.compile(
    r"(?:[;{}=(!?:|)+\-/%^\[]|&&|(?<![\w$])(?:co_return|return|else))[ \t\r\n]{0,200}"
    r"(?P<open>\()[ \t\r\n]{0,8}\*{1,3}[ \t]{0,8}"
    # the receivers of a member, each plain, called (`Py_TYPE(v)->`) or subscripted
    r"(?:[A-Za-z_]\w{0,127}(?:\([^()\n]{0,100}\)|\[[^\[\]\n]{0,100}\])?[ \t]{0,8}(?:->|\.)[ \t]{0,8}){0,6}"
    r"(?!this\b)(?P<name>[A-Za-z_]\w{0,127})[ \t\r\n]{0,8}(?P<close>\))"
    r"(?=[ \t\r\n]{0,200}\((?![ \t\r\n]{0,8}(?:void[ \t]{0,8}\)|(?:const|struct|union|enum|unsigned|int|char|void)\b)))"
)


def _open_deref_calls(text: str) -> tuple[str, set[int]]:
    """`text` with the parentheses of each `(*name)(` blanked, so it reads as `name (`, and the names' offsets."""
    chars = list(text)
    names: set[int] = set()
    for m in _DEREF_CALL_RE.finditer(text):
        chars[m.start("open")] = chars[m.start("close")] = " "
        names.add(m.start("name"))
    return ("".join(chars), names) if names else (text, names)


def _rewrite_for_calls(rules: dict[str, Any], text: str) -> str:
    """`text` through the language's `_calls_out_rewrite`, when it declares one (#5909)."""
    rewrite = rules.get("_calls_out_rewrite")
    return rewrite(text) if callable(rewrite) else text


def _is_qualified_calls_out(pattern: Any) -> bool:
    return getattr(pattern, "pattern", pattern) in _QUALIFIED_CALLS_OUT_SOURCES


def _is_super_call(text: str, end: int) -> bool:
    """Whether `text[:end]` ends in a call `super(...)` (bounded: 120 characters of arguments)."""
    if end < 2 or text[end - 1] != ")":
        return False
    depth = 0
    i = end - 1
    while i >= 0 and end - i < 120:
        ch = text[i]
        if ch == ")":
            depth += 1
        elif ch == "(":
            depth -= 1
            if depth == 0:
                j = i
                while j > 0 and text[j - 1] in " \t":
                    j -= 1
                return text.endswith("super", 0, j) and (j == 5 or not (text[j - 6].isalnum() or text[j - 6] in "_$."))
        i -= 1
    return False


def _call_qualifier(
    text: str,
    pos: int,
    separators: tuple[str, ...] = _QUALIFIER_SEPARATORS,
    root_scope: bool = False,
) -> str:
    """The receiver chain written before the callee name that starts at `pos`.

    `utils.parse(` -> `utils`, `self.store.save(` -> `self.store`, `$this->save(`
    -> `this`, `Store::save(` -> `Store`, a bare `save(` -> `''`. A receiver that
    is itself an expression (`f().save(`, `xs[0].save(`, a shielded string's
    `"...".join(`) is `'<expr>'`: there is a receiver, but no name for it.
    Separators normalise to `.`; PHP/Perl sigils drop. Walks backwards over at
    most `_QUALIFIER_MAX_SEGMENTS` identifiers of at most `_QUALIFIER_MAX_IDENT`
    characters each, so the cost per call site is bounded and no regex runs.

    `root_scope` (Ruby, Crystal; #10123): a `::` with no name touching it on the left is the root scope
    (`::Foo.new`, `x = ::Api::Client.new`), not a join to whatever token precedes it: the walk ends there.
    It is kept (`::Foo`): the caller's own scope must not rebind a rooted name (the resolver drops it after).
    """
    segments: list[str] = []
    root = ""
    i = pos
    for _ in range(_QUALIFIER_MAX_SEGMENTS):
        j = i
        while j > 0 and text[j - 1] in " \t\r\n" and i - j < 80:
            j -= 1
        sep = next((s for s in separators if text.startswith(s, j - len(s)) and j >= len(s)), None)
        if sep is None:
            break
        k = j - len(sep)
        if root_scope and sep == "::" and not (k > 0 and (text[k - 1].isalnum() or text[k - 1] in "_$")):
            root = "::" if segments else ""
            break
        if sep == "." and text.startswith("...", k - 2):
            # #3787: `...f()` / `...ns.f()` is a spread (rest of a call or an object), not a
            # member access: there is no receiver before it, so the walk ends here.
            break
        while k > 0 and text[k - 1] in " \t\r\n" and j - k < 80:
            k -= 1
        start = k
        while start > 0 and k - start < _QUALIFIER_MAX_IDENT and (text[start - 1].isalnum() or text[start - 1] in "_$"):
            start -= 1
        ident = text[start:k].lstrip("$")
        if not ident and _is_super_call(text, k):
            # #8161 (X1): Python's `super().m(` / `super(C, self).m(`: the parent class, not an expression
            segments.append("super")
            break
        if not ident or ident[0].isdigit():
            segments.append("<expr>")
            break
        segments.append(ident)
        i = start
    return root + ".".join(reversed(segments))


def _on_string_literal(text: str, pos: int) -> bool:
    """Whether the call name at `pos` is written on a string literal (`"abc".length(`)."""
    head = text[max(0, pos - 80) : pos].rstrip()
    return head.endswith(".") and head[:-1].rstrip().endswith('"')


def _message_receiver(chain: str | None) -> str:
    """#5639: an Objective-C send's receiver as a qualifier: `self`, `super`, `Foo`, `obj.view` (`->`
    reads as `.`). A receiver that is itself a send or a call (no name chain) is `<expr>`."""
    # #3641: a blank inside a blank run never starts a match (its run start already failed): linear
    return re.sub(r"(?:(?<!\s)|(?!\s))\s*+(?:\.|->)\s*+", ".", chain) if chain else "<expr>"


_ERLANG_SEPARATORS = (":",)  # #10701: `lib:help(`


def _qualifier_separators(lang_id: str) -> tuple[str, ...]:
    if lang_id == "erlang":
        return _ERLANG_SEPARATORS
    if lang_id in _DOT_ONLY_QUALIFIER_LANGS:
        return _QUALIFIER_SEPARATORS_DOT_ONLY
    return _QUALIFIER_SEPARATORS_NO_ARROW if lang_id in _LAMBDA_ARROW_LANGS else _QUALIFIER_SEPARATORS


# #3835: how far `_call_arity` scans for a call's argument list, and how long a
# `<...>` type-argument list (`new HashMap<String, List<T>>(`) it skips before one.
_ARITY_MAX_SCAN = 4000
_ARITY_MAX_TYPE_ARGS = 200
_ARITY_OPEN = {"(": ")", "[": "]", "{": "}"}
# #10124: kotlin's `f!!(a)` calls `f` (#3641). The argument readers start at the name, so they step over the `!!`;
# a `!!` after a name only, so `!!(x)` (double negation) and `g()!!(a)` (no name) are left alone.
_KOTLIN_NOT_NULL_CALL = re.compile(rf"(?<=[{ID_CONTINUE}])!!(?=\s*\()")


_ZIG_TYPE_BRACE_KEYWORDS = frozenset({"struct", "union", "enum", "opaque", "error"})


def _zig_opens_type_brace(text: str, pos: int, floor: int) -> bool:
    """#6432: True when the `{` at `pos` opens a zig type (`error{..}`, `struct{..}`, `union(enum){..}`), not a body."""
    end = pos
    while end > floor and text[end - 1] in " \t\r\n":
        end -= 1
    if end > floor and text[end - 1] == ")":
        depth = 0
        end -= 1
        while end > floor and pos - end < 256:
            if text[end] == ")":
                depth += 1
            elif text[end] == "(":
                depth -= 1
                if depth == 0:
                    break
            end -= 1
        else:
            return False
        while end > floor and text[end - 1] in " \t\r\n":
            end -= 1
    start = end
    while start > floor and end - start < 16 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    return text[start:end] in _ZIG_TYPE_BRACE_KEYWORDS


# #8161 (P5): a C++ parameter list's (fewest, most) arguments: a parameter with a default (`int b = 0`) may be
# left out, and `...` or a pack (`Ts... xs`) takes any number (most = None). Depth counts `()[]{}<>`.
_CPP_PARAM_OPEN = {"(": ")", "[": "]", "{": "}", "<": ">"}


def _cpp_split_params(params: str) -> list[str]:
    items: list[str] = []
    stack: list[str] = []
    cur: list[str] = []
    for ch in params:
        if ch in _CPP_PARAM_OPEN:
            stack.append(_CPP_PARAM_OPEN[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
        if ch == "," and not stack:
            items.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    items.append("".join(cur).strip())
    return [] if items == [""] or items == ["void"] else items


def _cpp_top_level_has(param: str, mark: str) -> bool:
    """Whether `mark` (`=` or `...`) stands at depth zero of `param`: `format_string<T...> fmt` is no pack."""
    depth = 0
    for k, c in enumerate(param):
        if c in "([{<":
            depth += 1
        elif c in ")]}>":
            depth -= 1
        elif depth == 0 and param.startswith(mark, k) and not (mark == "=" and param[k + 1 : k + 2] == "="):
            return True
    return False


def _cpp_arity_range(params: str) -> tuple[int, int | None, int]:
    """(fewest arguments, most or None for a variadic, the parameter count) of a parameter list's text."""
    items = _cpp_split_params(params)
    variadic = bool(items) and _cpp_top_level_has(items[-1], "...")
    fewest = 0
    for item in items:
        if _cpp_top_level_has(item, "=") or _cpp_top_level_has(item, "..."):
            break
        fewest += 1
    return fewest, (None if variadic else len(items)), len(items)


def _cpp_header_arity_range(text: str, leaf: str) -> tuple[int, int | None, int] | None:
    """The arity range of the unit whose header (`R Cls::leaf(..)`) opens `text` (shielded); None if unread."""
    m = re.search(r"(?<![\w~])" + re.escape(leaf) + r"[ \t\r\n]*+\(", text[:4000])
    if m is None:
        return None
    end = _match_paren_end(text, m.end() - 1)
    return None if end < 0 else _cpp_arity_range(text[m.end() : end])


def _match_paren_end(text: str, open_at: int, limit: int = 4000) -> int:
    """Index of the `)` matching the `(` at `open_at`, or -1."""
    depth = 0
    for k in range(open_at, min(len(text), open_at + limit)):
        if text[k] == "(":
            depth += 1
        elif text[k] == ")":
            depth -= 1
            if depth == 0:
                return k
    return -1


_ZIG_BARE_NAME = re.compile(r"[A-Za-z_]\w*")


def _zig_at_call_target(text: str, pos: int) -> tuple[str, str] | None:
    """`(qualifier, name)` of the function in `@call(.mod, f, .{..})` (`pos` is just past `call`), or None.

    Only a bare identifier counts: `@call(.auto, obj.f, ..)` names a member or a pointer, not the repo function `f`.
    """
    k = pos
    while k < len(text) and text[k] in " \t\r\n":
        k += 1
    if k >= len(text) or text[k] != "(":
        return None
    end = _match_paren_end(text, k)
    if end < 0:
        return None
    depth = 0
    commas: list[int] = []
    for j in range(k + 1, end):
        ch = text[j]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            commas.append(j)
            if len(commas) == 2:
                break
    if not commas:
        return None
    stop = commas[1] if len(commas) > 1 else end
    arg = text[commas[0] + 1 : stop].strip()
    return ("", arg) if _ZIG_BARE_NAME.fullmatch(arg) else None


_CPP_MEMBER_DECL = re.compile(r"(?<![\w~:.>])(?P<n>~?[A-Za-z_]\w{0,127})[ \t\r\n]*+\(")
_CPP_DECL_TAIL = re.compile(
    r"[ \t\r\n]*+(?:(?:const|volatile|noexcept|override|final|&&?|->[^;{()]{0,200}|=[ \t]*+(?:0|default|delete))"
    r"[ \t\r\n]*+)*+;"
)


_CPP_WCHAR_PARAM = re.compile(r"\b(?:wchar_t|wformat_string|wstring|wstring_view)\b")
_CPP_UTF_WIDE_PARAM = re.compile(r"\b(?:char16_t|char32_t|u16string|u32string)\b")
_CPP_NON_WCHAR_ENABLE = re.compile(r"!\s*std::is_same\s*<\s*\w+\s*,\s*wchar_t\s*>")
_CPP_NARROW_PARAM = re.compile(r"\b(?:char|string_view|format_string|string|cstring_view)\b")
_CPP_WCHAR_LIT = re.compile(r'(?<![\w])L["\']')
_CPP_UTF_WIDE_LIT = re.compile(r'(?<![\w])(?:u|U|u8)["\']')
_CPP_ARG0_NON_STR = re.compile(r"\b(?:locale_ref|locale|FILE|ostream|basic_ostream|text_style|OutputIt|buffer)\b")
_CPP_ARG0_STR = re.compile(
    r"\b(?:format_string|wformat_string|basic_format_string|string_view|wstring_view|basic_string_view|cstring_view|char|wchar_t|string|wstring)\b"
)
_CPP_ARG0_COMPILED_STR = re.compile(r"\bis_compiled_string\b")
_CPP_ARG0_COMPILED_FMT = re.compile(r"\b(?:is_compiled_format|CompiledFormat)\b")
_CPP_STR_LIT_START = re.compile(r'^(?:L|u8|u|U)?(?:R"[^(\s]{0,16}\([^)]*\)"|"(?:[^"\\\n]|\\.)*")(?!_[A-Za-z_])')


def _cpp_declared_arities(body: str) -> dict[str, list[list[int | None]]]:
    """#8161 (P5): a class body's member declarations (`void emit(int a, int b = 0);`) that take a default or a
    variadic -> [fewest, most (None: any), parameter count] per declaration. An out-of-line definition repeats no
    default, so the resolver reads the range off its class (call_resolver._apply_declared_arities)."""
    flat = list(body)
    depth = 0
    for k, ch in enumerate(body):  # keep the class's own level only: blank nested bodies
        if ch == "}":
            depth -= 1
        if depth > 1 and ch != "\n":
            flat[k] = " "
        if ch == "{":
            depth += 1
    text = "".join(flat)
    out: dict[str, list[list[int | None]]] = {}
    for m in _CPP_MEMBER_DECL.finditer(text):
        end = _match_paren_end(text, m.end() - 1)
        if end < 0 or not _CPP_DECL_TAIL.match(text, end + 1):
            continue
        params = text[m.end() : end]
        if "=" not in params and "..." not in params:
            continue
        fewest, most, count = _cpp_arity_range(params)
        if most is None or fewest < most:
            ranges = out.setdefault(m.group("n"), [])
            if [fewest, most, count] not in ranges:
                ranges.append([fewest, most, count])
    return out


def _split_params(text: str, angle: bool = False) -> int:
    """#9890: how many parameters a parameter-list body declares: its top-level comma segments (nesting `()[]{}`, and `<>` when `angle`)."""
    if not text.strip():
        return 0
    depth = count = 0
    prev = ""
    for ch in text:
        if ch in "([{" or (angle and ch == "<"):
            depth += 1
        elif ch in ")]}" or (angle and ch == ">" and prev not in "-="):
            depth -= 1
        elif ch == "," and depth == 0:
            count += 1
        prev = ch
    last = text.rstrip()
    return count + (0 if last.endswith(",") and depth == 0 else 1)


def _anonymous_literals(stream: str, spec: dict[str, Any], units: Sequence[Mapping[str, Any]]) -> list[dict[str, int]]:
    """#9890: the unnamed callables (`_anonymous_literals` registry key) in a literal-shielded `stream`, as
    `{start_idx, args}`. A callable no unit owns has no `functions[]` entry, so its declared parameters sit in no unit's
    `args`; this is the extra surface that carries them. The parameter list is the match's last group. The first match
    after a unit's start with no `(){}[],;` between them (a `[key] =` aside) is that unit's own header (`name = (v) =>`):
    its `args` already counts it. A `calls_only` bucket is no unit and has no header."""
    pattern = spec["pattern"]
    reject = spec.get("reject_before")
    angle = bool(spec.get("angle"))
    starts = sorted(
        int(u["start_idx"]) for u in units if isinstance(u.get("start_idx"), int) and not u.get("calls_only")
    )
    claimed: set[int] = set()
    out: list[dict[str, int]] = []
    for m in pattern.finditer(stream):
        pos = m.start()
        if reject is not None and reject.search(stream, max(0, pos - 200), pos):
            continue
        i = bisect.bisect_right(starts, pos) - 1
        if i >= 0 and i not in claimed:
            header = re.sub(r"\[[^\[\]\n]*\](?=[ \t]*=)", "", stream[starts[i] : pos])
            if not re.search(r"[(){}\[\],;]", header):
                claimed.add(i)
                continue
        params = m.group(m.lastindex) if m.lastindex else ""
        out.append({"start_idx": pos, "args": _split_params(params, angle)})
    return out


def _cpp_free_declared_arities(
    stream: str,
    exclude_spans: list[tuple[int, int]],
) -> dict[str, list[list[int | None]]]:
    """Extract C++ free-function header declarations with default arguments or variadics
    (e.g. `auto open_buffered_file(FILE** fp = nullptr) -> buffered_file;`) outside class and function bodies."""
    if "=" not in stream and "..." not in stream:
        return {}
    flat = list(stream)
    n = len(flat)
    for start, end in exclude_spans:
        lo = max(0, start)
        hi = min(n, end)
        for k in range(lo, hi):
            if flat[k] != "\n":
                flat[k] = " "
    text = "".join(flat)
    out: dict[str, list[list[int | None]]] = {}
    for m in _CPP_MEMBER_DECL.finditer(text):
        name = m.group("n")
        if name.startswith("~") or name in _C_STATEMENT_WORDS:
            continue
        end = _match_paren_end(text, m.end() - 1)
        if end < 0 or not _CPP_DECL_TAIL.match(text, end + 1):
            continue
        params = text[m.end() : end]
        if "=" not in params and "..." not in params:
            continue
        fewest, most, count = _cpp_arity_range(params)
        if most is None or fewest < most:
            ranges = out.setdefault(name, [])
            if [fewest, most, count] not in ranges:
                ranges.append([fewest, most, count])
    return out


_PHP_EXTENDS = re.compile(
    r"[^{;]{0,400}?\bextends[ \t\r\n]++\\?(?P<p>[A-Za-z_\x80-\U0010ffff][\w\\\x80-\U0010ffff]{0,255})", re.I
)
_PHP_TRAIT_USE = re.compile(
    r"(?m)^[ \t]*use[ \t]++(?P<t>\\?[A-Za-z_][\w\\]{0,255}(?:[ \t]*,[ \t]*\\?[A-Za-z_][\w\\]{0,255}){0,15})[ \t]*[;{]"
)


def _php_class_parents(stream: str, name_end: int, body_end: int) -> list[str]:
    """#8161 (PR 5): a PHP class's parent (`extends B`, leaf name) and the traits used at the top of its body
    (`use A, B;`: their methods are the class's own). `stream` is the brace-safe text; [] when there are none."""
    parents: list[str] = []
    open_at = stream.find("{", name_end, min(len(stream), name_end + 2000))
    if open_at < 0:
        return parents
    m = _PHP_EXTENDS.match(stream, name_end)
    if m is not None and m.start("p") < open_at:
        parents.append(m.group("p").rsplit("\\", 1)[-1])
    body = stream[open_at + 1 : body_end]
    depth = 0
    pos = 0
    for t in _PHP_TRAIT_USE.finditer(body):
        depth += body.count("{", pos, t.start()) - body.count("}", pos, t.start())
        pos = t.start()
        if depth == 0:
            parents += [x.strip().rsplit("\\", 1)[-1] for x in t.group("t").split(",") if x.strip()]
    return list(dict.fromkeys(parents))


_RUBY_CONSTANT = r"(?:::)?[A-Z][" + ID_CONTINUE + r"]{0,255}+(?:::[A-Z][" + ID_CONTINUE + r"]{0,255}+){0,15}+"
# `include A`, `include(A, B)`, `prepend A::B`, `send(:include, A)`; a list may continue on the next line after its
# comma. The lookahead refuses an expression that only starts with a constant (`include Foo.build`, `include Foo[1]`).
_RUBY_MIXIN_CALL = (
    r"(?:(?:send|public_send|__send__)(?:[ \t]*+\([ \t]*+|[ \t]++):(?P<sent>include|prepend)[ \t]*+,\s{0,200}+"
    r"|(?P<verb>include|prepend)(?:[ \t]*+\([ \t]*+|[ \t]++))"
    r"(?P<mods>" + _RUBY_CONSTANT + r"(?:[ \t]*+,\s{0,200}+" + _RUBY_CONSTANT + r"){0,31}+)"
    r"(?![.\[:" + ID_CONTINUE + r"])"
)
_RUBY_MIXIN = re.compile(r"(?:self\.)?" + _RUBY_MIXIN_CALL)
# #10123: `App.include(M)`, `App.send(:include, M)`: a mixin written outside the class it changes
_RUBY_OUTSIDE_MIXIN = re.compile(r"(?P<target>" + _RUBY_CONSTANT + r")\." + _RUBY_MIXIN_CALL)
# A statement after which the rest of its line belongs to a nested body, not to the one being read
_RUBY_OPENS_BODY = re.compile(
    r"\A(?:def|class|module|if|unless|case|while|until|for|begin)(?![?!:" + ID_CONTINUE + r"])"
    r"|(?<![.:" + ID_CONTINUE + r"])do(?![?!:" + ID_CONTINUE + r"])"
)
_RUBY_END = re.compile(r"end(?![?!:" + ID_CONTINUE + r"])")
_RUBY_FIRST_WORD = re.compile(r"\A[a-z_]+(?![?!:" + ID_CONTINUE + r"])")
_RUBY_ENDS_LINE = re.compile(r"(?<![.:" + ID_CONTINUE + r"])end[ \t]*+(?:#.*)?$")
_RUBY_CONDITIONAL_OPENERS = frozenset({"if", "unless", "case", "begin"})
# a keyword that continues the block opened above it, at that block's own indent
_RUBY_BRANCH_CONTINUES = frozenset({"else", "elsif", "when", "in", "rescue", "ensure"})


def _ruby_statements(stream: str, start: int, line_end: int) -> Iterator[tuple[int, str]]:
    """#10123: (offset, text) of each `;`-separated statement of `stream[start:line_end]`, a stretch of one line, up
    to and including the first that opens a nested body."""
    pos = start
    while pos < line_end:
        semi = stream.find(";", pos, line_end)
        stop = line_end if semi < 0 else semi
        segment = stream[pos:stop]
        code = segment.lstrip()
        if code:
            yield stop - len(code), code
            if _RUBY_OPENS_BODY.search(code) or code.count("{") > code.count("}"):
                return
        pos = stop + 1


def _ruby_mixin_statement(m: re.Match[str]) -> tuple[str, list[str]]:
    """(verb, modules) of a mixin match."""
    return m.group("verb") or m.group("sent"), [x.strip().removeprefix("::") for x in m.group("mods").split(",")]


def _ruby_mixin_order(statements: list[tuple[int, str, list[str]]], verbs: tuple[str, ...]) -> list[str]:
    """Ruby's lookup order of (offset, verb, modules) statements: by verb, a later statement before an earlier one, a
    statement's modules left to right."""
    in_source = sorted(statements, key=lambda s: s[0])
    return list(dict.fromkeys(mod for verb in verbs for s in reversed(in_source) if s[1] == verb for mod in s[2]))


def _ruby_class_mixins(
    stream: str,
    name_start: int,
    body_end: int,
    verbs: tuple[str, ...] = ("prepend", "include"),
    outside: Iterable[tuple[int, str, list[str]]] = (),
) -> list[str]:
    """#3641 (CALL-RB-021): the modules a Ruby class or module body `include`s or `prepend`s, whose methods are its
    own, in Ruby's lookup order: prepended before included, a later statement before an earlier one, a statement's
    modules left to right. Only statements at the body's own indent count (not one inside a method, a nested class or
    `class << self`), and (#10123) those after a `;` on them or on the header's line. `outside` holds the statements
    written outside the body that name this class. `stream` is the string- and comment-shielded text. #10123: Crystal
    shares it with `verbs=("include",)`, as it has no `prepend`."""
    found = list(outside)

    def read(at: int) -> None:
        m = _RUBY_MIXIN.match(stream, at, body_end)
        if m is not None:
            found.append((at, *_ruby_mixin_statement(m)))

    head_end = stream.find("\n", name_start, body_end)
    if head_end < 0:
        head_end = body_end
    semi = stream.find(";", name_start, head_end)
    if semi >= 0:
        for at, code in _ruby_statements(stream, semi + 1, head_end):
            if _RUBY_END.match(code):
                return _ruby_mixin_order(found, verbs)  # a one-line body
            read(at)
    body_indent = -1
    frames: list[tuple[int, bool]] = []  # open blocks below the body's indent: (indent, a conditional)
    pos = head_end + 1
    while pos < body_end:
        nl = stream.find("\n", pos, body_end)
        line_end = body_end if nl < 0 else nl
        line = stream[pos:line_end]
        code = line.lstrip()
        if code:
            indent = len(line) - len(code)
            if body_indent < 0:
                body_indent = indent
            first = _RUBY_FIRST_WORD.match(code)
            word = first.group(0) if first else ""
            # #10123: a mixin inside a body-level `if` / `unless` / `case` / `begin` is the class's own (it may run);
            # one inside any other block (`def`, `do`, a loop, a brace block) is not
            drop_from = indent + 1 if word in _RUBY_BRANCH_CONTINUES else indent
            while frames and frames[-1][0] >= drop_from:
                frames.pop()
            if (indent == body_indent and not frames) or (
                frames and indent > body_indent and all(c for _, c in frames)
            ):
                for at, _ in _ruby_statements(stream, pos + indent, line_end):
                    read(at)
            if (
                _RUBY_OPENS_BODY.search(code)
                and not _RUBY_ENDS_LINE.search(code)
                and word not in _RUBY_BRANCH_CONTINUES
            ):
                frames.append((indent, word in _RUBY_CONDITIONAL_OPENERS))
            elif code.count("{") > code.count("}"):
                frames.append((indent, False))
        pos = line_end + 1
    return _ruby_mixin_order(found, verbs)


# #10123: the `ActiveSupport::Concern` blocks, whose statements act on the including class
_RUBY_CONCERN_BLOCK = re.compile(r"^([ \t]*)(included|class_methods)[ \t]+do[ \t]*$", re.MULTILINE)


def _ruby_concern_blocks(stream: str, name_start: int, body_end: int) -> list[tuple[str, int, int]]:
    """#10123: (`included` | `class_methods`, header start, start of the closing `end` line) of each such block at a
    module body's own indent. A block closes at the first `end` on its header's indent."""
    head_end = stream.find("\n", name_start, body_end)
    first = re.compile(r"[ \t\n]*").match(stream, head_end, body_end) if head_end >= 0 else None
    if first is None:
        return []
    body_indent = first.end() - stream.rfind("\n", 0, first.end()) - 1
    blocks: list[tuple[str, int, int]] = []
    for m in _RUBY_CONCERN_BLOCK.finditer(stream, head_end, body_end):
        if len(m.group(1)) != body_indent:
            continue
        pos = m.end() + 1
        while pos < body_end:
            nl = stream.find("\n", pos, body_end)
            line_end = body_end if nl < 0 else nl
            line = stream[pos:line_end]
            code = line.lstrip()
            if code and len(line) - len(code) <= body_indent:
                if _RUBY_END.match(code):
                    blocks.append((m.group(2), m.start(), pos))
                break
            pos = line_end + 1
    return blocks


def _ruby_column0_mixins(stream: str) -> list[tuple[int, str, str, list[str]]]:
    """#10123: (offset, target class or "", verb, modules) of each mixin statement on an unindented line."""
    found: list[tuple[int, str, str, list[str]]] = []
    pos = 0
    for line in stream.split("\n"):
        if line[:1].strip() and ("include" in line or "prepend" in line):
            for at, _ in _ruby_statements(stream, pos, pos + len(line)):
                outer = _RUBY_OUTSIDE_MIXIN.match(stream, at)
                m = outer or _RUBY_MIXIN.match(stream, at)
                if m is not None:
                    found.append((at, outer.group("target") if outer else "", *_ruby_mixin_statement(m)))
        pos += len(line) + 1
    return found


# #10123: the keyword in front of a class name that makes it a namespace (the name may be rooted `::`)
_RUBY_MODULE_KEYWORD = re.compile(r"(?:^|\n)[ \t]*(?:(?:abstract|private)[ \t]+)*(?:module|lib)[ \t]+(?:::)?$")


def _ruby_qualified_names(classes: list[_ClassInfoWithBounds], spans: dict[int, tuple[int, int]], stream: str) -> None:
    """#10123: give each Ruby / Crystal class nested in a module or class its full path (`qualified_name`)."""
    open_scopes: list[tuple[int, str]] = []  # (body end, full path)
    for cls in sorted(classes, key=lambda c: spans[id(c)][0]):
        start, end = spans[id(cls)]
        while open_scopes and open_scopes[-1][0] <= start:
            open_scopes.pop()
        name = cls["name"]
        if name.startswith("<<"):
            continue
        if _RUBY_MODULE_KEYWORD.search(stream[max(0, start - 64) : start]):
            cls["is_module"] = True
        if open_scopes and stream[start - 2 : start] != "::":  # `class ::Foo` is top level wherever it is written
            name = cls["qualified_name"] = f"{open_scopes[-1][1]}::{name}"
        open_scopes.append((end, name))


def _ruby_singleton_scopes(classes: list[_ClassInfoWithBounds], methods: dict[int, list[Any]]) -> None:
    """#10123: tell the resolver which class a `class << self` unit is written in (`@scope`, its full path): the
    unit's own owner is the `<< self` record, which names no module."""
    for cls in classes:
        if not _RUBY_SINGLETON_CLASS.fullmatch(cls["name"]):
            continue
        outer = [
            c
            for c in classes
            if not _RUBY_SINGLETON_CLASS.fullmatch(c["name"])
            and c["_start_line"] <= cls["_start_line"] <= c["_end_line"]
        ]
        if outer:
            host = max(outer, key=lambda c: c["_start_line"])
            for func in methods[id(cls)]:
                if func.get("calls_out_to"):
                    full = host.get("qualified_name") or host["name"]
                    func.setdefault("calls_out_receiver_types", {})["@scope"] = full


def _ruby_target_is(target: str, name: str, stream: str) -> bool:
    """#10123: True when `App.include`'s `target` names the class recorded as `name` in this file: the same leaf, and
    each enclosing name of a scoped target declared here."""
    *outers, leaf = target.removeprefix("::").split("::")
    return leaf == name.rsplit("::", 1)[-1] and all(
        re.search(r"(?:class|module)[ \t]+(?:\w+::){0,15}" + re.escape(o) + r"(?!\w)", stream) for o in outers
    )


# #10123: `< Parent` after a Crystal class or struct name, past the name's own type parameters. The parent's type
# arguments are not read.
_CRYSTAL_SUPERCLASS = re.compile(r"(?:\([^()\n]{0,200}+\))?+[ \t]*+<[ \t]*+(?P<name>" + _RUBY_CONSTANT + r")")


def _crystal_class_ancestors(stream: str, name_start: int, name_end: int, body_end: int) -> list[str]:
    """#10123: what a Crystal type body inherits methods from, in lookup order: its `include`d modules, then its
    superclass. `extend` adds class methods only, so it is not one."""
    ancestors = _ruby_class_mixins(stream, name_start, body_end, verbs=("include",))
    m = _CRYSTAL_SUPERCLASS.match(stream, name_end, body_end)
    if m is not None:
        ancestors.append(m.group("name").removeprefix("::"))
    return ancestors


_KT_IDENT = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")


def _cpp_class_parents(stream: str, header_start: int, body_end: int) -> list[str]:
    """Extract C++ base class leaf names from `class/struct Name [final] : [public|private|protected] [virtual] ns::Base<T>, ... {`.

    Skips `std::` bases (e.g. `std::true_type`, `std::runtime_error`) so stdlib inheritance does not pollute
    repository class lineages.
    """
    limit = min(len(stream), body_end, header_start + 3000)
    # Find the single `:` introducing the base-clause (ignoring `::` scope operators and `<...>` args)
    i = header_start
    angle = paren = 0
    colon = -1
    open_at = -1
    while i < limit:
        ch = stream[i]
        if ch == "<":
            angle += 1
        elif ch == ">" and angle > 0:
            angle -= 1
        elif ch == "(":
            paren += 1
        elif ch == ")" and paren > 0:
            paren -= 1
        elif angle == 0 and paren == 0:
            if ch == ":":
                if i + 1 < limit and stream[i + 1] == ":":
                    i += 2
                    continue
                if colon < 0:
                    colon = i
            elif ch == "{":
                open_at = i
                break
            elif ch == ";":
                return []
        i += 1
    if colon < 0 or open_at < 0 or open_at <= colon + 1:
        return []
    clause = stream[colon + 1 : open_at]
    # Split top-level commas outside `<...>` and `(...)`
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in clause:
        if ch in "<(":
            depth += 1
        elif ch in ">)" and depth > 0:
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    parents: list[str] = []
    for raw in parts:
        # Strip template arguments and access/virtual specifiers
        s = raw.strip()
        if not s:
            continue
        # Remove balanced `<...>` suffix
        lt = s.find("<")
        if lt > 0:
            s = s[:lt].strip()
        tokens = [t for t in s.split() if t not in ("public", "private", "protected", "virtual")]
        if not tokens:
            continue
        base_expr = tokens[-1]
        if base_expr.startswith(("std::", "::std::")):
            continue
        leaf = base_expr.rsplit("::", 1)[-1].strip()
        if leaf and (leaf[0].isalpha() or leaf[0] == "_") and leaf not in parents:
            parents.append(leaf)
    return parents


_KT_APPLY_OPEN = re.compile(r"\??\.[ \t\r\n]{0,40}apply[ \t]*\{|\bwith[ \t]*\((?P<w>[^()\n]{1,120})\)[ \t]*\{")


def _kotlin_apply_spans(text: str) -> list[tuple[int, int, str, str | None]]:
    """Find Kotlin `.apply { ... }` and `with(x) { ... }` receiver blocks in `text`.

    Returns `[(brace_open, brace_close, qualifier, expr_chain), ...]` so bare calls inside a builder DSL
    (`FileSpec.builder(p, n).apply { addFunction(...) }`) can resolve against the `.apply` receiver.
    """
    if "apply" not in text and "with" not in text:
        return []
    closes: dict[int, int] = {}
    stack: list[int] = []
    for k, ch in enumerate(text):
        if ch == "{":
            stack.append(k)
        elif ch == "}" and stack:
            closes[stack.pop()] = k + 1
    spans: list[tuple[int, int, str, str | None]] = []
    for m in _KT_APPLY_OPEN.finditer(text):
        brace = m.end() - 1
        end = closes.get(brace, -1)
        if end <= brace:
            continue
        w = m.group("w")
        if w is not None:
            ws = w.strip()
            if re.fullmatch(r"[A-Za-z_]\w{0,127}", ws):
                spans.append((brace, end, ws, None))
            else:
                chain = extract_whole_call_chain(ws)
                if chain:
                    spans.append((brace, end, "<expr>", chain))
        else:
            # `.apply {` or `?.apply {`
            dot_after = m.start() + (2 if text[m.start()] == "?" else 1)
            chain = extract_expr_chain(text, dot_after, (".",))
            if chain:
                spans.append((brace, end, "<expr>", chain))
            else:
                q = _call_qualifier(text, dot_after, (".",))
                if q and q != "<expr>" and "." not in q:
                    spans.append((brace, end, q, None))
    return spans


def _dart_class_parents(stream: str, name_end: int, body_end: int, is_mixin: bool) -> list[str]:
    """#10707: a Dart header's parents in member lookup order: the `with` mixins (last first), then the
    superclass; a `mixin M on A` looks in its `on` types. `implements` hands down no body, so it is no parent.
    A prefixed supertype (`p.Base`) is left out: by its last name it could match an unrelated class of the repo.
    """
    limit = min(len(stream), body_end, name_end + 2000)
    head: list[str] = []
    angle = 0
    for ch in stream[name_end:limit]:
        if ch == "<":
            angle += 1
        elif ch == ">":
            angle = max(0, angle - 1)
        elif not angle:
            if ch in "{;":
                break
            head.append(ch)
    clauses: dict[str, list[str]] = {"extends": [], "with": [], "implements": [], "on": []}
    keyword = ""
    for word in "".join(head).replace(",", " ").replace("=", " extends ").split():
        if word in clauses:
            keyword = word
        elif keyword and "." not in word:
            clauses[keyword].append(word)
    mixins = list(reversed(clauses["with"]))
    constraints = list(reversed(clauses["on"])) if is_mixin else []
    return mixins + constraints + clauses["extends"][:1]


def _solidity_class_parents(stream: str, name_end: int, body_end: int) -> list[str]:
    """#10707: the base contracts of a Solidity header (`contract C is A, B(1, x), ns.D {`), names only, leaf form.

    The base list runs from `is` to the body's `{`; a base's constructor arguments are dropped by balancing parens.
    Scanned character by character (no backtracking regex), so the cost is linear in the header.
    """
    limit = min(len(stream), body_end, name_end + 3000)
    i = name_end
    while i < limit and stream[i].isspace():
        i += 1
    if stream[i : i + 2] != "is" or (i + 2 < limit and (stream[i + 2].isalnum() or stream[i + 2] in "_$")):
        return []
    i += 2
    depth = 0
    parents: list[str] = []
    name = ""  # the dotted name being read at paren depth 0
    done = False  # the name ended (whitespace or a paren): the rest of the entry is arguments
    while i < limit:
        ch = stream[i]
        if ch in ",{;" and depth == 0:
            if name:
                parents.append(name.rsplit(".", 1)[-1])
            name, done = "", False
            if ch != ",":
                break
        elif ch == "(":
            depth += 1
            done = True
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif depth == 0 and not done:
            if ch.isalnum() or ch in "_$.":
                name += ch
            elif ch.isspace():
                done = bool(name) and not name.endswith(".") and stream[i + 1 : i + 2] != "."
        i += 1
    return list(dict.fromkeys(p for p in parents if p and p[0] not in "0123456789"))


def _kotlin_class_parents(stream: str, name_end: int, body_end: int) -> list[str]:
    """Extract Kotlin supertype names from a class/interface/object header after the name,
    stepping over `<...>` type parameters and `(...)` primary constructors (`class ClassName(...) : TypeName(...), Comparable<ClassName> {`)."""
    limit = min(len(stream), body_end, name_end + 3000)
    i = name_end
    paren = angle = 0
    colon = -1
    open_at = -1
    while i < limit:
        ch = stream[i]
        if ch == "(":
            paren += 1
        elif ch == ")":
            if paren > 0:
                paren -= 1
        elif ch == "<":
            angle += 1
        elif ch == ">":
            if angle > 0:
                angle -= 1
        elif paren == 0 and angle == 0:
            if ch == ":" and colon < 0:
                colon = i
            elif ch == "{":
                open_at = i
                break
            elif ch == ";" or (
                ch == "\n"
                and colon < 0
                and stream[i + 1 : i + 20].lstrip().startswith(("class ", "interface ", "object ", "fun "))
            ):
                break
        i += 1
    if colon < 0:
        return []
    end = open_at if open_at > colon else limit
    # Split top-level comma-separated supertypes between `:` and `{` (stopping at `where`)
    raw = stream[colon + 1 : end]
    parents: list[str] = []
    start = 0
    paren = angle = 0
    for idx, ch in enumerate(raw):
        if ch == "(":
            paren += 1
        elif ch == ")":
            if paren > 0:
                paren -= 1
        elif ch == "<":
            angle += 1
        elif ch == ">":
            if angle > 0:
                angle -= 1
        elif ch == "," and paren == 0 and angle == 0:
            part = raw[start:idx].strip()
            m = _KT_IDENT.match(part)
            if m and m.group(0) != "where":
                parents.append(m.group(0))
            start = idx + 1
    part = raw[start:].strip()
    m = _KT_IDENT.match(part)
    if m and m.group(0) != "where":
        parents.append(m.group(0))
    return list(dict.fromkeys(parents))


def _php_new_self(func: "FunctionNode", cls: str) -> None:
    """#8161 (PR 5): PHP `new self(..)` / `new static(..)` construct the method's own class (`static` may be a
    subclass at run time; the class itself is what the text names): the call is to that class, as `new C(..)`."""
    calls = func.get("calls_out_to") or []
    if not any(c in ("self", "static") for c in calls):
        return
    quals: dict[str, list[str]] = func.get("calls_out_qualifiers") or {}
    arities: dict[str, list[int]] = func.get("calls_out_arities") or {}
    out: list[str] = []
    for c in calls:
        target = cls if c in ("self", "static") else c
        if c != target:
            merged = quals.setdefault(target, [])
            for q in quals.pop(c, None) or [""]:
                if q not in merged:
                    merged.append(q)
            if c in arities:
                arities.setdefault(target, []).extend(n for n in arities.pop(c) if n not in arities.get(target, []))
        if target not in out:
            out.append(target)
    func["calls_out_to"] = out


def _kotlin_trailing_lambda_arity(text: str, pos: int, arity: int | None) -> int | None:
    """#8161 (PR 5): Kotlin passes a lambda after the argument list (`f(a) { .. }`: 2 arguments) or as the
    only argument without one (`f { .. }`: 1). `arity` is the count inside the parentheses (None: none)."""
    n = len(text)
    i = pos
    while i < n and text[i] in " \t":
        i += 1
    if arity is None:
        return 1 if i < n and text[i] == "{" else None
    if i >= n or text[i] != "(":
        return arity
    depth, end = 0, min(n, i + _ARITY_MAX_SCAN)
    for k in range(i, end):
        ch = text[k]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                j = k + 1
                while j < n and text[j] in " \t":
                    j += 1
                return arity + 1 if j < n and text[j] == "{" else arity
    return arity


def _call_arity(text: str, pos: int) -> int | None:
    """#3835: the number of arguments of the call whose callee name ends at `pos`,
    or None when no argument list follows (a method reference, a declaration).

    `text` is literal-shielded, so a comma inside a string is already gone. Commas
    count at depth zero of `()`, `[]` and `{}` (a lambda body, an array
    initializer), and outside a `<...>` generic argument list -- a `<` right
    after an identifier opens one only when its `>` closes before the call's own
    `)`, so `f(i < n, x)` stays two arguments. `f()` is 0. One linear pass of at
    most `_ARITY_MAX_SCAN` characters; no regex runs.
    """
    n = len(text)
    i = pos
    while i < n and text[i] in " \t\r\n":
        i += 1
    if i < n and text[i] == "<":  # `new Box<>(`, `foo<T>(`: skip the type arguments
        depth, j = 0, i
        while j < n and j - i < _ARITY_MAX_TYPE_ARGS:
            depth += {"<": 1, ">": -1}.get(text[j], 0)
            j += 1
            if depth == 0:
                break
        if depth:
            return None
        i = j
        while i < n and text[i] in " \t\r\n":
            i += 1
    if i >= n or text[i] != "(":
        return None
    stack: list[str] = []
    commas, empty, angle = 0, True, 0
    end = min(n, i + _ARITY_MAX_SCAN)
    j = i + 1
    while j < end:
        ch = text[j]
        if ch in _ARITY_OPEN:
            stack.append(_ARITY_OPEN[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
        elif ch == ")" and not stack:
            return 0 if empty else commas + 1
        elif ch == "<" and not stack and j > 0 and (text[j - 1].isalnum() or text[j - 1] in "_$."):
            close = text.find(">", j, end)
            paren = text.find(")", j, end)
            if close != -1 and (paren == -1 or close < paren):
                angle += 1
        elif ch == ">" and angle and not stack:
            angle -= 1
        elif ch == "," and not stack and not angle:
            commas += 1
        if not ch.isspace():
            empty = False
        j += 1
    return None


_C_DEFINE_WITH_PARAMS: Any = None  # compiled on first use (#5461)
_C_MACRO_BRANCH: Any = None
_C_STATEMENT_WORDS = frozenset(
    [
        "do",
        "if",
        "for",
        "while",
        "switch",
        "else",
        "case",
        "default",
        "return",
        "goto",
        "break",
        "continue",
        "sizeof",
        "typeof",
    ]
)


def _c_function_like_defines(code: str) -> dict[str, list[bool]]:
    """#5461: each `#define NAME(params) body` in `code` -> whether the body expands to a function signature.

    A signature body reads `<type words> <name-ish>(`: the text before its first `(` holds two or more words,
    does not open with a statement word (`do`, `while`, `case`, `return`...), and names a macro parameter or
    pastes one (`##`). `do { } while (0)`, `case m:`, `while (x)` and `((a) > (b))` are statements/expressions.
    A name defined more than once (an `#if` ladder) lists every variant.
    """
    global _C_DEFINE_WITH_PARAMS
    if _C_DEFINE_WITH_PARAMS is None:
        ident = "[" + ID_START + "][" + ID_CONTINUE + "]*"
        _C_DEFINE_WITH_PARAMS = re.compile(
            r"^[ \t]*#[ \t]*define[ \t]+(" + ident + r")\(([^()\n]*)\)((?:[^\n\\]|\\\r?\n|\\(?!\r?\n)){0,2000})",
            re.M,
        )
    out: dict[str, list[bool]] = {}
    for m in _C_DEFINE_WITH_PARAMS.finditer(code):
        params = {p.strip() for p in m.group(2).split(",") if p.strip() and p.strip() != "..."}
        body = re.sub(r"\\\r?\n", " ", m.group(3)).strip()
        head = body.split("(", 1)[0] if "(" in body else ""
        words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", head)
        is_signature = (
            len(words) >= 2
            and words[0] not in _C_STATEMENT_WORDS
            and not any(c in head for c in "{};")
            and ("##" in head or any(w in params for w in words))
        )
        out.setdefault(m.group(1), []).append(is_signature)
    return out


# #3641: a start inside a name, or just past `name##`, ends where the earlier start does: skipped, linear
_C_PASTE_CHAIN = re.compile(
    r"(?<![A-Za-z_])(?<![A-Za-z_]##)((?:[A-Za-z_][A-Za-z0-9_]*+[ \t]*+##[ \t]*+)*[A-Za-z_][A-Za-z0-9_]*+)[ \t]*+$"
)
# #5563: the repo-wide table (`c_macro_name_args` over the scan's C/C++ headers), set per scan by the worker init.
_C_REPO_MACRO_ARGS: dict[str, tuple[int, tuple[int, ...]] | None] = {}


def c_macro_name_args(code: str) -> dict[str, tuple[int, tuple[int, ...]] | None]:
    """#5563: each signature-expanding `#define` in `code` -> (index of the argument naming the function, indices of
    its qualifier arguments).

    The expansion's LAST statement (after its final `;`) is the definition head the invocation's `{` completes
    (`static void Handler_ ## name(void)`, `static int AF_##cls##_##name(VM_ARGS)`); its declarator is the
    identifier or `##` chain before the first `(`. The last parameter in that chain names the function and the
    earlier ones qualify it (`AF_##cls##_##name` -> `name`, qualifier `cls`). A head that is not a signature, or a
    chain that pastes no parameter, records nothing. Variants that disagree (an `#if` ladder) record None.
    """
    global _C_DEFINE_WITH_PARAMS
    if _C_DEFINE_WITH_PARAMS is None:
        _c_function_like_defines("")
    out: dict[str, tuple[int, tuple[int, ...]] | None] = {}
    for m in _C_DEFINE_WITH_PARAMS.finditer(code):
        params = [p.strip() for p in m.group(2).split(",")]
        tail = re.sub(r"\\\r?\n", " ", m.group(3)).rsplit(";", 1)[-1].strip()
        head = tail.split("(", 1)[0] if "(" in tail else ""
        words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", head)
        chain = _C_PASTE_CHAIN.search(head)
        if len(words) < 2 or words[0] in _C_STATEMENT_WORDS or any(c in head for c in "{}") or chain is None:
            continue
        pasted = [
            params.index(p)
            for p in re.split(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", chain.group(1))
            if p in params
        ]
        if not pasted:
            continue
        entry = (pasted[-1], tuple(pasted[:-1]))
        name = m.group(1)
        out[name] = entry if out.get(name, entry) == entry else None
    return out


_C_WRAPPER_QUALIFIERS = frozenset({"static", "inline", "extern", "__inline", "__inline__", "__forceinline"})
_C_ATTRIBUTE_SPEC = re.compile(r"__attribute__[ \t]*\(\([^;{}]{0,200}?\)\)|__declspec[ \t]*\([^()]{0,100}\)")


def c_declaration_wrapper_macros(code: str) -> frozenset[str]:
    """#9327: the `#define M(d) [attrs] [static] d` macros in `code`: a wrapper whose one parameter is a whole declaration.

    `M(void f(int x)) {` is the function `f`; the macro only adds storage class or attributes. Every variant of the
    define (an `#if __GNUC__` ladder) must have that shape, else the macro is not listed.
    """
    if "#" not in code or "define" not in code:
        return frozenset()
    global _C_DEFINE_WITH_PARAMS
    if _C_DEFINE_WITH_PARAMS is None:
        _c_function_like_defines("")
    verdicts: dict[str, bool] = {}
    for m in _C_DEFINE_WITH_PARAMS.finditer(code):
        params = [p.strip() for p in m.group(2).split(",")]
        body = _C_ATTRIBUTE_SPEC.sub(" ", re.sub(r"\\\r?\n", " ", m.group(3)))
        words = body.split()
        ok = (
            len(params) == 1
            and bool(params[0])
            and bool(words)
            and words[-1] == params[0]
            and all(w in _C_WRAPPER_QUALIFIERS for w in words[:-1])
        )
        verdicts[m.group(1)] = verdicts.get(m.group(1), True) and ok
    return frozenset(n for n, ok in verdicts.items() if ok)


def c_unwrap_declaration_macros(safe_code: str, names: frozenset[str]) -> str:
    """#9327: blank `M(` and its closing `)` where `M` is a declaration wrapper and `{` follows, same length.

    The inner `ret name(args)` then reads as an ordinary definition head to `func_start`.
    """
    if not names:
        return safe_code
    pattern = re.compile(r"^[ \t]*(" + "|".join(re.escape(n) for n in sorted(names)) + r")[ \t]*\(", re.M)
    chars: list[str] | None = None
    for m in pattern.finditer(safe_code):
        depth, i, limit = 1, m.end(), min(len(safe_code), m.end() + 600)
        while i < limit and depth:
            c = safe_code[i]
            depth += (c == "(") - (c == ")")
            i += 1
        if depth or not re.match(r"\s*+\{", safe_code[i:]):
            continue
        if chars is None:
            chars = list(safe_code)
        for k in range(m.start(1), m.end()):
            chars[k] = " "
        chars[i - 1] = " "
    return "".join(chars) if chars is not None else safe_code


def c_repo_macro_name_args(texts: Any) -> dict[str, tuple[int, tuple[int, ...]] | None]:
    """#5563: `c_macro_name_args` over many header texts; a macro two headers define differently records None."""
    table: dict[str, tuple[int, tuple[int, ...]] | None] = {}
    for text in texts:
        if "#" not in text or "define" not in text:
            continue
        for name, entry in c_macro_name_args(text).items():
            table[name] = entry if table.get(name, entry) == entry else None
    return table


def set_c_repo_macro_args(table: dict[str, tuple[int, tuple[int, ...]] | None]) -> None:
    """#5563: install the scan's repo-wide macro table in this (worker) process."""
    global _C_REPO_MACRO_ARGS
    _C_REPO_MACRO_ARGS = dict(table)


# #6770: the repo-wide table of function-like macros whose body calls functions, set per scan like the table above.
# A unit that invokes the macro gets those callees as its own, as the compiler's expansion gives them.
_C_REPO_MACRO_CALLS: dict[str, frozenset[str]] = {}
_C_MACRO_BODY_CALL = re.compile(r"(?<![#\w.])(?<!->)([" + ID_START + "][" + ID_CONTINUE + r"]*)[ \t]*\(")
_C_MACRO_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
# #6266: a comment in a macro body is no part of its expansion (the preprocessor drops comments before it expands):
# fluidsynth's `#define fluid_sample_refcount(_s) ((_s)->refcount) /**< ... synthesis context (noteon ...) */` calls
# nothing. A `//` comment runs to the end of the joined body; a block comment the line ends inside runs to it too.
# One left-to-right pass with the literals, so a quote inside a comment (`/* don't */`) opens no literal, nor the reverse.
_C_MACRO_COMMENT = re.compile(r"(" + _C_MACRO_STRING.pattern + r")|/\*.*?(?:\*/|\Z)|//.*", re.S)
# #10128: Microsoft SAL annotations (`__control_entrypoint(DllExport)`) describe a declaration; they run nothing.
# `__analysis_assume` / `_Analysis_assume_` are left out: both are written as statements that carry an expression.
_C_SAL_NAMES = (
    "__control_entrypoint __success __drv_requiresIRQL __drv_maxIRQL _Success_ _When_ _At_ _At_buffer_ "
    "_Group_ _Pre_satisfies_ _Post_satisfies_ _Return_type_success_ _In_reads_ _In_reads_bytes_ "
    "_In_reads_opt_ _Inout_updates_ _Inout_updates_bytes_ _Out_writes_ _Out_writes_bytes_ "
    "_Out_writes_opt_ _Out_writes_to_ _Outptr_result_buffer_ _Outptr_result_bytebuffer_ _Ret_writes_ "
    "_Ret_range_ _In_range_ _Out_range_ _Field_size_ _Field_size_bytes_ _Field_range_ _Struct_size_bytes_ "
    "_IRQL_requires_ _IRQL_requires_max_ _Requires_lock_held_ _Requires_lock_not_held_ _Acquires_lock_ "
    "_Releases_lock_ __in_bcount __out_ecount "
)
_C_SAL_ANNOTATIONS = frozenset(_C_SAL_NAMES.split())
# `void` is a keyword, never a function (`void()`). `size_t` and the stdint names are identifiers and stay (#6454).
_C_NON_CALLEES = frozenset(["void"]) | _C_SAL_ANNOTATIONS
_C_MACRO_NOT_CALLS = (
    frozenset(["sizeof", "defined", "alignof", "_Alignof", "typeof", "__typeof__", "offsetof"]) | _C_NON_CALLEES
)
_C_MACRO_EXPANSION_DEPTH = 4


_C_MACRO_INIT_ENTRY = re.compile(r"\A([" + ID_START + "][" + ID_CONTINUE + r"]*+)[ \t]*+\(.*\)", re.S)


def _c_macro_init_entries(body: str) -> frozenset[str]:
    """#6266: the member names of a macro body that is a constructor init list (doomsday's `prev(*this, ..) , next(*this,
    ..)`): every comma-separated part of the body at nesting depth 0 is one `name(args)`, and there are two or more, or a
    leading comma. A single `name(args)` body is a call. Empty when the body is anything else."""
    parts: list[str] = []
    depth, start = 0, 0
    for i, ch in enumerate(body):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(body[start:i].strip())
            start = i + 1
    parts.append(body[start:].strip())
    leading = parts[0] == "" and len(parts) > 1
    parts = [p for p in parts if p] if leading else parts
    if len(parts) < 2 and not leading:
        return frozenset()
    names: set[str] = set()
    for part in parts:
        m = _C_MACRO_INIT_ENTRY.fullmatch(part)
        if m is None:
            return frozenset()
        names.add(m.group(1))
    return frozenset(names)


def c_macro_body_calls(code: str) -> dict[str, frozenset[str] | None]:
    """#6770: each function-like `#define NAME(params) body` in `code` -> the functions its body calls.

    The body is read as the preprocessor leaves it: strings blanked, `\\` continuations joined. A callee is an
    identifier before `(` that is no parameter, statement word, `sizeof`-like operator or `##`-pasted name. A macro
    that expands to a function signature (#5461) calls nothing of its own. Variants that disagree (an `#if` ladder)
    record None. A macro whose body is a constructor init list also lists its member names under
    `INIT_LIST_QUALIFIER + name`: the unit that invokes it in an init-list head gets them as init entries, no calls.
    """
    signature = _c_function_like_defines(code)
    out: dict[str, frozenset[str] | None] = {}
    for m in _C_DEFINE_WITH_PARAMS.finditer(code):
        name = m.group(1)
        if any(signature.get(name, ())):
            out[name] = None
            continue
        params = {p.strip() for p in m.group(2).split(",")}
        body = _C_MACRO_COMMENT.sub(lambda c: '""' if c.group(1) else " ", re.sub(r"\\\r?\n", " ", m.group(3)))
        body = re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "##", body)
        calls = frozenset(
            c
            for c in _C_MACRO_BODY_CALL.findall(body)
            if c not in params and c not in _C_STATEMENT_WORDS and c not in _C_MACRO_NOT_CALLS and c != name
        )
        # #7828: variants one file defines under `#if` / `#else` that all call something (openssl's `ERR_raise_data`)
        # call the union: the engine does not evaluate `#if`, and whichever is built calls one of them. A variant that
        # calls nothing (linuxdoom's `#define SHORT(x) (x)` beside the big-endian `SwapSHORT` one) means the call exists
        # only under a configuration the compiler may not build: the macro stays ambiguous (None), as before.
        prior = out.get(name, calls)
        out[name] = prior if prior == calls else (prior | calls if prior and calls else None)
        entries = _c_macro_init_entries(body) - params
        if entries:
            key = INIT_LIST_QUALIFIER + name
            out[key] = entries if out.get(key, entries) == entries else None
    return out


# #6266: a line declaring or defining a C function: type words, then `name(` or `(name)(` (prboom-plus
# `void (Z_Free)(void *p, ...)`, which a same-named macro cannot expand). The first word is no statement word.
_C_FUNCTION_DECLARATOR = re.compile(
    r"^[ \t]*((?:[" + ID_START + "][" + ID_CONTINUE + r"]*[ \t*&]+){1,8})\(?[ \t]*([" + ID_START + "][" + ID_CONTINUE
    + r"]*)[ \t]*\)?[ \t]*\(",
    re.M,
)  # fmt: skip


# what may follow a declarator's parameter list on its line: nothing (the body opens below), `;`, `{`, a comment, an
# attribute macro (`PRINTF_ARG_ATTR(1);`), a qualifier or a trailing return type; never a second `(` (`HWRAPI(f)(..)`)
_C_DECLARATOR_TAIL = re.compile(r"[ \t]*+(?:$|;|\{|//|/\*|[A-Z_][A-Z0-9_]*\b|const\b|noexcept\b|override\b|->)", re.M)
_C_DECLARATOR_NOT_FIRST = frozenset(["new", "delete", "throw", "typedef", "using"])


def _c_declared_function_names(text: str) -> set[str]:
    """#6266: the names `text` declares or defines as functions: a `_C_FUNCTION_DECLARATOR` line that opens with no
    statement word, whose parameter list holds no string and closes before `_C_DECLARATOR_TAIL`. A name spelled
    `__x` (`__attribute__`, `__P`) is the compiler's or a portability macro's, never listed."""
    out: set[str] = set()
    if "(" not in text:
        return out
    for m in _C_FUNCTION_DECLARATOR.finditer(text):
        name = m.group(2)
        first = m.group(1).split(None, 1)[0].strip("*&")
        if name.startswith("__") or first in _C_STATEMENT_WORDS or first in _C_DECLARATOR_NOT_FIRST:
            continue
        depth, i, end = 1, m.end(), min(len(text), m.end() + 4000)
        while i < end and depth:
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        if depth or '"' in text[m.end() : i] or not _C_DECLARATOR_TAIL.match(text, i):
            continue
        out.add(name)
    return out


# #3641: possessive blank runs, each optional piece owning the blanks after it: linear (the plain runs were 4th degree)
_C_DEFINE_ALIAS = re.compile(
    r"^[ \t]*#[ \t]*define[ \t]+([" + ID_START + "][" + ID_CONTINUE + r"]*)[ \t]++(?:\([ \t]*+)?([" + ID_START + "][" + ID_CONTINUE
    + r"]*+)[ \t]*+(?:\)[ \t]*+)?(?:(?:/\*.*?\*/|//.*)[ \t]*+)?$",
    re.M,
)  # fmt: skip


_C_DEFINE_OBJ_BODY = re.compile(
    r"^[ \t]*#[ \t]*define[ \t]+([A-Z][A-Z0-9_]{1,63})[ \t]+((?:[^\n\\]|\\[^\n]|\\\r?\n){1,4000})",
    re.M,
)
_C_UNDEF_OBJ = re.compile(r"^[ \t]*#[ \t]*undef[ \t]+([A-Z][A-Z0-9_]{1,63})\b", re.M)
_C_OBJ_STMT_USE = re.compile(r"^[ \t]*([A-Z][A-Z0-9_]{1,63})[ \t]*;", re.M)


def c_obj_macro_body_calls(code: str) -> dict[str, tuple[frozenset[str], int, int]]:
    """Object-like ALL-CAPS statement `#define NAME body` macros in one file whose body calls functions
    (e.g. libuv `POST;` / `PATH;`).

    Returns `{name: (callees, def_offset, undef_offset)}`. Only statement-shaped bodies (containing `;`)
    are indexed; variants under `#if`/`#else` that disagree with an empty-call branch are dropped.
    """
    out: dict[str, frozenset[str] | None] = {}
    def_pos: dict[str, int] = {}
    for m in _C_DEFINE_OBJ_BODY.finditer(code):
        name = m.group(1)
        if name in _C_STATEMENT_WORDS:
            continue
        body = _C_MACRO_COMMENT.sub(lambda c: '""' if c.group(1) else " ", re.sub(r"\\\r?\n", " ", m.group(2)))
        if ";" not in body or not re.match(r"do[ \t]*\{", body.lstrip()):
            continue
        body = re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "##", body)
        calls = frozenset(
            c
            for c in _C_MACRO_BODY_CALL.findall(body)
            if c not in _C_STATEMENT_WORDS and c not in _C_MACRO_NOT_CALLS and c != name
        )
        prior = out.get(name, calls)
        out[name] = prior if prior == calls else (prior | calls if prior and calls else None)
        def_pos.setdefault(name, m.start())
    undef_pos: dict[str, int] = {}
    if any(out.values()):
        for m in _C_UNDEF_OBJ.finditer(code):
            uname = m.group(1)
            if uname in def_pos and m.start() > def_pos[uname]:
                undef_pos.setdefault(uname, m.start())
    n = len(code)
    return {k: (v, def_pos[k], undef_pos.get(k, n)) for k, v in out.items() if v}


def c_macro_alias_targets(code: str) -> dict[str, set[str]]:
    """#7828: each object-like `#define NAME TARGET` in `code` (the whole body one identifier, parentheses and a
    trailing comment allowed) -> every TARGET its variants name (curl's `#define failf Curl_failf`). Whether TARGET
    is a function is the repo's to say (`c_repo_macro_body_calls`)."""
    out: dict[str, set[str]] = {}
    for m in _C_DEFINE_ALIAS.finditer(code):
        if m.group(1) != m.group(2) and m.group(2) not in _C_STATEMENT_WORDS:
            out.setdefault(m.group(1), set()).add(m.group(2))
    return out


def c_repo_macro_body_calls(texts: Any) -> dict[str, frozenset[str]]:
    """#6770: `c_macro_body_calls` over many C/C++ texts. Every function-like macro is listed, so an expansion can tell
    a macro its body invokes from a function: one that calls nothing, or that two files define differently, maps to
    the empty set. Empty when no macro calls anything.

    #6266: a macro named like a function the scan declares (prboom-plus `#define free(p) Z_Free(p)` over
    `#define Z_Free(a) (Z_Free)(a, __FILE__, __LINE__)` and `void (Z_Free)(...)`; fastdoom `LL_AddNode`, a macro in
    `ns_ll.h` and a function in `ns_llm.h`; chocolate-doom `DEH_String`, a function or `(x)` by configuration) lists
    its own name among its calls: a macro body that invokes it reaches the function, as a direct call of the name does.
    """
    table: dict[str, frozenset[str] | None] = {}
    declared: set[str] = set()
    aliases: dict[str, set[str]] = {}
    for text in texts:
        declared |= _c_declared_function_names(text)
        if "#" not in text or "define" not in text:
            continue
        for name, targets in c_macro_alias_targets(text).items():
            aliases.setdefault(name, set()).update(targets)
        for name, calls in c_macro_body_calls(text).items():
            table[name] = calls if table.get(name, calls) == calls else None
    # #7828: an object-like alias of a function the scan declares (or of a macro the table knows) calls it. A name a
    # function-like macro also defines (curl's `infof(...)  Curl_nop_stmt` beside `infof Curl_infof`) adds its targets
    # to that entry's calls; a target that is no function (`Curl_nop_stmt`) is dropped and the variants that name a
    # function still link, as the engine does not evaluate `#if`.
    for name, targets in aliases.items():
        linked = frozenset(t for t in targets if t in declared or t in table)
        if linked:
            table[name] = (table.get(name) or frozenset()) | linked
    out = {
        name: (calls or frozenset())
        | ({name} if name in declared and not name.startswith(INIT_LIST_QUALIFIER) else set())
        for name, calls in table.items()
    }
    return out if any(out.values()) else {}


# #9971: each AGC program directory's routine entries (agc_syntax.program_entries), built by galaxyscope's pre-pass.
_AGC_PROGRAM_ENTRIES: dict[str, frozenset[str]] = {}


def set_agc_program_entries(table: dict[str, frozenset[str]]) -> None:
    """#9971: install the scan's AGC entry table in this (worker) process; reset on every scan."""
    global _AGC_PROGRAM_ENTRIES
    _AGC_PROGRAM_ENTRIES = dict(table)


def set_c_repo_macro_calls(table: dict[str, frozenset[str]]) -> None:
    """#6770: install the scan's macro-body call table in this (worker) process."""
    global _C_REPO_MACRO_CALLS
    _C_REPO_MACRO_CALLS = dict(table)


# C function-generator macros whose `#define` body contains complete `{ ... }` function definitions with `##` token
# pasting (e.g. `UV_LOOP_WATCHER_DEFINE(name, type)` generating `uv_##name##_init`, or `TEST_FS_IMPL(name)` generating
# `run_test_##name##_iouring` before the trailing open signature).
# Each entry is `(params, ((name_tmpl, body_tmpl), ...), has_trailing_sig)`.
_CMacroBodyFuncSpec = tuple[tuple[str, ...], tuple[tuple[str, str], ...], bool]
_C_REPO_MACRO_BODY_FUNCS: dict[str, _CMacroBodyFuncSpec | None] = {}
_C_REPO_MACRO_SIG_TEMPLATES: dict[str, tuple[tuple[str, ...], str] | None] = {}
_C_DEFINE_BODY_FUNC = re.compile(
    r"^[ \t]*#[ \t]*define[ \t]+(["
    + ID_START
    + "]["
    + ID_CONTINUE
    + r"]*)\(([^()\n]*)\)((?:[^\n\\]|\\\r?\n|\\(?!\r?\n)){0,8000})",
    re.M,
)
_C_TOP_MACRO_CALL = re.compile(
    r"^[ \t]*+([A-Za-z_][A-Za-z0-9_]*+)[ \t]*+\(([^()\n]*+)\)[ \t]*+(?:;[ \t]*+)?$",
    re.M,
)
_C_IDENT_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_C_BODY_FUNC_SKIP_FIRST = _C_STATEMENT_WORDS | frozenset({"struct", "union", "enum", "typedef", "class", "namespace"})


def _c_macro_substitute(tmpl: str, params: tuple[str, ...], args: list[str]) -> str:
    """Substitute macro `params` -> `args` in `tmpl` and collapse `##` token pastes."""
    arg_map = dict(zip(params, args, strict=False))
    subbed = _C_IDENT_TOKEN.sub(lambda m: arg_map.get(m.group(0), m.group(0)), tmpl)
    return re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "", subbed)


def c_macro_sig_templates(code: str) -> dict[str, tuple[tuple[str, ...], str] | None]:
    """Extract `#define MACRO(params) ... ret prefix_##param##_suffix(...)` paste templates for nested macros."""
    if "#" not in code or "define" not in code or "##" not in code:
        return {}
    out: dict[str, tuple[tuple[str, ...], str] | None] = {}
    for m in _C_DEFINE_BODY_FUNC.finditer(code):
        params = tuple(p.strip() for p in m.group(2).split(",") if p.strip() and p.strip() != "...")
        if not params:
            continue
        tail = re.sub(r"\\\r?\n", " ", m.group(3)).rsplit(";", 1)[-1].strip()
        head = tail.split("(", 1)[0] if "(" in tail else ""
        words = _C_IDENT_TOKEN.findall(head)
        chain = _C_PASTE_CHAIN.search(head)
        if len(words) < 2 or words[0] in _C_BODY_FUNC_SKIP_FIRST or any(c in head for c in "{}") or chain is None:
            continue
        tmpl = re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "##", chain.group(1))
        if "##" not in tmpl or not any(p in tmpl.split("##") for p in params):
            continue
        entry = (params, tmpl)
        name = m.group(1)
        out[name] = entry if out.get(name, entry) == entry else None
    return out


def c_local_stmt_macro_body_calls(code: str) -> dict[str, tuple[frozenset[str], int, int]]:
    """Same-file function-like statement `#define NAME(params) do/if { ... }` macros in C.

    Returns `{name: (callees, def_offset, undef_offset)}` used ONLY to recover cross-file macro
    collisions that `c_repo_macro_body_calls` cleared to empty (e.g. `src/unix/fs.c` vs `src/win/fs.c`
    `INIT(subtype)` or `adapters/libevent.h` vs `adapters/libsdevent.h` `CHECK_DELETED()`).
    """
    global _C_DEFINE_WITH_PARAMS
    if _C_DEFINE_WITH_PARAMS is None:
        _c_function_like_defines("")
    out: dict[str, frozenset[str] | None] = {}
    def_pos: dict[str, int] = {}
    for m in _C_DEFINE_WITH_PARAMS.finditer(code):
        name = m.group(1)
        params = {p.strip() for p in m.group(2).split(",")}
        body = _C_MACRO_COMMENT.sub(lambda c: '""' if c.group(1) else " ", re.sub(r"\\\r?\n", " ", m.group(3)))
        stripped = body.lstrip()
        if ";" not in body or not (re.match(r"do[ \t]*\{", stripped) or re.match(r"if[ \t]*\(", stripped)):
            # A second `#define` of the same name that is not a statement macro (`#if X ... #else #define NAME(a)`
            # with an empty body) is a conditional-compilation variant: which one compiles is unknown, so the
            # file-local override must not pick the statement variant (dsda-doom CHECK_WEAPON_CODEPOINTER).
            out[name] = None
            def_pos.setdefault(name, m.start())
            continue
        body = re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "##", body)
        calls = frozenset(
            c
            for c in _C_MACRO_BODY_CALL.findall(body)
            if c not in params and c not in _C_STATEMENT_WORDS and c not in _C_MACRO_NOT_CALLS and c != name
        )
        prior = out.get(name, calls)
        out[name] = prior if prior == calls else (prior | calls if prior and calls else None)
        def_pos.setdefault(name, m.start())
    undef_pos: dict[str, int] = {}
    if any(out.values()):
        for m in _C_UNDEF_OBJ.finditer(code):
            uname = m.group(1)
            if uname in def_pos and m.start() > def_pos[uname]:
                undef_pos.setdefault(uname, m.start())
    n = len(code)
    return {k: (v, def_pos[k], undef_pos.get(k, n)) for k, v in out.items() if v}


def c_macro_body_functions(code: str) -> dict[str, _CMacroBodyFuncSpec | None]:
    """Extract C wrapper `#define MACRO(params) ...` specs that define complete `{ ... }` helper functions
    before a trailing open function signature (e.g. `TEST_FS_IMPL(name)`)."""
    if "#" not in code or "define" not in code or "##" not in code or "{" not in code:
        return {}
    out: dict[str, _CMacroBodyFuncSpec | None] = {}
    for m in _C_DEFINE_BODY_FUNC.finditer(code):
        name = m.group(1)
        params = tuple(p.strip() for p in m.group(2).split(",") if p.strip() and p.strip() != "...")
        if not params:
            continue
        body = _C_MACRO_COMMENT.sub(lambda c: '""' if c.group(1) else " ", re.sub(r"\\\r?\n", " ", m.group(3)))
        if "##" not in body or "{" not in body or "}" not in body:
            continue
        funcs: list[tuple[str, str]] = []
        depth = 0
        seg_start = 0
        open_idx = -1
        for i, ch in enumerate(body):
            if ch == "{":
                if depth == 0:
                    open_idx = i
                depth += 1
            elif ch == "}":
                if depth > 0:
                    depth -= 1
                    if depth == 0 and open_idx >= 0:
                        header = body[seg_start:open_idx].strip()
                        seg_start = i + 1
                        if "=" in header or "(" not in header or ")" not in header:
                            open_idx = -1
                            continue
                        paren_pos = header.find("(")
                        head_before = header[:paren_pos].strip()
                        words = _C_IDENT_TOKEN.findall(head_before)
                        if not words or words[0] in _C_BODY_FUNC_SKIP_FIRST:
                            open_idx = -1
                            continue
                        chain = _C_PASTE_CHAIN.search(head_before)
                        name_tmpl = ""
                        if len(words) >= 2 and chain is not None and "##" in chain.group(1):
                            cand = re.sub(r"(?:(?<![ \t])|(?![ \t]))[ \t]*+##[ \t]*+", "##", chain.group(1))
                            if any(p in cand.split("##") for p in params):
                                name_tmpl = cand
                        if name_tmpl:
                            funcs.append((name_tmpl, body[open_idx : i + 1]))
                        open_idx = -1
            elif ch == ";" and depth == 0:
                seg_start = i + 1
        if not funcs:
            continue
        tail = body[seg_start:].rsplit(";", 1)[-1].strip()
        tail_head = tail.split("(", 1)[0] if "(" in tail else ""
        tail_words = _C_IDENT_TOKEN.findall(tail_head)
        has_trailing_sig = (
            len(tail_words) >= 2
            and tail_words[0] not in _C_BODY_FUNC_SKIP_FIRST
            and not any(c in tail_head for c in "{};=")
            and ("##" in tail_head or any(w in params for w in tail_words))
        )
        if not has_trailing_sig:
            continue
        entry: _CMacroBodyFuncSpec = (params, tuple(funcs), True)
        out[name] = entry if out.get(name, entry) == entry else None
    return out


def c_repo_macro_body_functions(
    texts: Any,
) -> tuple[dict[str, _CMacroBodyFuncSpec | None], dict[str, tuple[tuple[str, ...], str] | None]]:
    """Collect repo-wide C header function-generator macro specs and signature paste templates."""
    funcs_table: dict[str, _CMacroBodyFuncSpec | None] = {}
    sig_table: dict[str, tuple[tuple[str, ...], str] | None] = {}
    for text in texts:
        if "#" not in text or "define" not in text or "##" not in text:
            continue
        for name, entry in c_macro_body_functions(text).items():
            funcs_table[name] = entry if funcs_table.get(name, entry) == entry else None
        for name, sentry in c_macro_sig_templates(text).items():
            sig_table[name] = sentry if sig_table.get(name, sentry) == sentry else None
    return funcs_table, sig_table


def set_c_repo_macro_body_funcs(
    funcs_table: dict[str, _CMacroBodyFuncSpec | None],
    sig_table: dict[str, tuple[tuple[str, ...], str] | None],
) -> None:
    """Install the scan's repo-wide C function-generator macro tables in this (worker) process."""
    global _C_REPO_MACRO_BODY_FUNCS, _C_REPO_MACRO_SIG_TEMPLATES
    _C_REPO_MACRO_BODY_FUNCS = dict(funcs_table)
    _C_REPO_MACRO_SIG_TEMPLATES = dict(sig_table)


def _macro_expansion_callees(callees: Any, table: dict[str, frozenset[str]]) -> list[str]:
    """#6770: the functions the macros among `callees` call, through macros that call macros (bounded, cycle-safe).
    A macro a body invokes is expanded in turn, never listed: the compiler calls no macro. #6266: a macro listing its
    own name (`c_repo_macro_body_calls`: the scan declares a function of that name) lists it, as a direct call does."""
    out: dict[str, None] = {}
    seen: set[str] = set()
    level = [c for c in callees if c in table]
    for _ in range(_C_MACRO_EXPANSION_DEPTH):
        nxt: list[str] = []
        for macro in level:
            if macro in seen:
                continue
            seen.add(macro)
            for callee in sorted(table[macro]):
                if callee in table and callee != macro:
                    nxt.append(callee)
                else:
                    out[callee] = None
        level = nxt
    return list(out)


def _c_macro_definition_name(invocation: str, entry: tuple[int, tuple[int, ...]]) -> str | None:
    """#5563: the name `entry` reads from `MACRO(a, b, ...) {`: the naming argument, prefixed `Q::` by each
    qualifier argument. None when an argument it needs is missing or not a plain identifier."""
    open_i = invocation.find("(")
    close_i = invocation.rfind(")")
    if open_i < 0 or close_i < open_i:
        return None
    args = [a.strip() for a in invocation[open_i + 1 : close_i].split(",")]
    parts = []
    for i in (*entry[1], entry[0]):
        if i >= len(args) or not re.fullmatch(r"[" + ID_START + r"][" + ID_CONTINUE + r"]*", args[i]):
            return None
        parts.append(args[i])
    return "::".join(parts)


_TEST_MACRO_OPEN = re.compile(r"\s*+\w*(?:BOOST_|TEST)")


def _named_by_test_macro(invocation: str, name: str) -> bool:
    """#9328: True for `TEST(suite, name) {` and its family. The unit is `name`, but nothing calls a test by it."""
    head, paren, args = invocation.partition("(")
    if not paren or not head.strip().isidentifier() or not _TEST_MACRO_OPEN.match(head):
        return False
    return re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", args.partition("{")[0]) is not None


def _c_macro_branch_match(safe_code: str, match: Any) -> str | None:
    """#5461: the macro's name when `match` came from the C/C++ function-macro branch of `func_start`, else None."""
    global _C_MACRO_BRANCH
    if _C_MACRO_BRANCH is None:
        _C_MACRO_BRANCH = re.compile(C_MACRO_FUNC_START_GUARD, re.M)
    guard = _C_MACRO_BRANCH.match(safe_code, match.start())
    if guard is None or guard.end() != match.end():
        return None
    name = re.match(r"[A-Z][A-Z0-9_]*", match.group(0))
    return name.group(0) if name else None


def _declaration_headers(func_start: Any, text: str) -> tuple[dict[int, str], dict[int, int]]:
    """#3360 (contract C5): where the `func_start` rule names a unit nested in `text`.

    `text` is one sliced unit. Its first `func_start` match is the unit's own
    header and is skipped, so self-removal and every own-header capture behave as
    before; each later match is a unit declared inside the body. Returns
    `(group_starts, match_ends)`: each start offset of a later match's capture
    group mapped to that group's text, and each later match's end offset mapped
    to its start. `_is_declaration_header` reads both. Reusing the slicer's own
    `func_start` rule means no per-language declaration pattern is needed.
    """
    group_starts: dict[int, str] = {}
    match_ends: dict[int, int] = {}
    if not hasattr(func_start, "finditer"):
        return group_starts, match_ends
    try:
        for i, fm in enumerate(func_start.finditer(text)):
            if i == 0:
                continue
            match_ends.setdefault(fm.end(), fm.start())
            for g in range(1, fm.re.groups + 1):
                s = fm.start(g)
                if s >= 0:
                    group_starts.setdefault(s, fm.group(g))
    except Exception:
        return {}, {}
    return group_starts, match_ends


def _is_declaration_header(headers: tuple[dict[int, str], dict[int, int]], m: "re.Match[str]") -> bool:
    """Is this `CALLS_OUT_C_STYLE` match (`name\\s*(`) the name of a `func_start` header?

    Either a capture group of a header match starts at the name and spells it
    (`local function f (`, rust/zig `fn`), or a group-less header match ends
    between the name and its `(` (python `def inner(`, javascript `function
    inner`). The second test takes the name only when it is the header's last
    token, so a decorator factory inside the match (`@retry(3) def f(`) is
    still a call (C1).
    """
    group_starts, match_ends = headers
    callee = m.group(1)
    pos = m.start(1)
    group_text = group_starts.get(pos)
    if group_text is not None and group_text.startswith(callee):
        nxt = group_text[len(callee) : len(callee) + 1]
        if not (nxt.isalnum() or nxt == "_"):
            return True
    for end in range(m.end(1), m.end() + 1):
        start = match_ends.get(end)
        if start is not None and start <= pos:
            return True
    return False


def _drop_nested_declaration_calls(sats: list[Any], candidates: list[tuple[Any, set[str]]]) -> None:
    """#3360 (C5): remove callees captured only on the header of a nested unit.

    A candidate name is dropped from a unit's calls_out_to only when the slicer
    really emitted a unit of that name starting inside the enclosing unit's
    lines. A func_start match the slicer itself rejected (a call statement the
    raw rule happens to fit) is still a call, so it stays.
    """
    starts: dict[str, list[int]] = {}
    for s in sats:
        leaf = _UNIT_NAME_SEPARATORS.split(str(s.get("name") or ""))[-1]
        starts.setdefault(leaf, []).append(int(s.get("start_line") or 0))
    for sat, names in candidates:
        lo, hi = int(sat.get("start_line") or 0), int(sat.get("end_line") or 0)
        drop = {n for n in names if any(lo <= line <= hi for line in starts.get(n, ()))}
        if drop:
            sat["calls_out_to"] = [c for c in sat["calls_out_to"] if c not in drop]
            sat["calls_out_qualifiers"] = {c: q for c, q in sat["calls_out_qualifiers"].items() if c not in drop}


# #8161 (X4): the `static` storage class in a C/C++ definition's header, before the function's name
_C_STATIC_WORD = re.compile(r"\bstatic\b")


# #8161 (PR 5): a C# method header's parameter list opening with `this` (an extension method)
_CS_EXTENSION_HEADER = re.compile(r"(?:[^(;{}]{0,200}\()?[ \t\r\n]*+(?:\[[^\]]{0,200}\][ \t\r\n]*+){0,4}this[ \t\r\n]")


def _header_before_name(header: str, name: str) -> str:
    """The text of a definition's header before its name (`static inline void *\n` of `.. hi_malloc(`)."""
    at = header.rfind(name + "(") if name else -1
    if at < 0:
        at = header.find("(")
    return header[: max(at, 0)]


# #11839: words that open a C/C++ header without naming a type
_C_HEADER_QUALIFIERS = frozenset(
    ["static", "inline", "extern", "const", "volatile", "register", "constexpr", "virtual"]
)


def _c_written_as_definition(code: str, start: int, name: str) -> bool:
    """#11839: True when the header at `start` of (shielded) `code` spells out a function: a type before `name`, and
    parameters that are empty, `void` or typed (`static int f(int *d)`). A macro use shaped like a definition
    (`OPCODE(OPCODE_OPERATOR) {`, `static SLOT(nb_add) {`) has no type of its own or passes bare arguments."""
    paren = re.compile(r"\b" + re.escape(name) + r"\s*+(?:\)\s*+)?\(").search(code, start, start + 4000)
    if paren is None:
        return False
    words = _C_IDENT_TOKEN.findall(code, start, paren.start())
    if not any(w not in _C_HEADER_QUALIFIERS for w in words) or any(w in _C_STATEMENT_WORDS for w in words):
        return False
    first = re.compile(r"[^,()]*").match(code, paren.end())
    param = first.group(0).strip() if first else ""
    return param in ("", "void") or len(_C_IDENT_TOKEN.findall(param)) > 1


# #5699: a Go unit whose header names a receiver is a method (`func (s *S) f(`); a generic function is `func f[T]`
_GO_RECEIVER_HEADER = re.compile(r"\s*+func\s*+\(")
# #8161 (X1): the receiver variable a Go method names in its header (`w` in `func (w *W) Close(`)
_GO_RECEIVER_VAR = re.compile(r"\s*+func\s*+\(\s*+([A-Za-z_]\w*+)\s+[*\w\[]")
# #8161 (G1): the receiver TYPE (`W` in `func (w *W) Close(`, `func (W) Close(`, `func (t *T[K]) Get(`)
_GO_RECEIVER_TYPE = re.compile(
    r"\s*+func\s*+\(\s*+(?:[A-Za-z_]\w*+\s++)?\*?\s*+([A-Za-z_]\w*)"
)  # #3641: possessive, linear
# #8161 (X1): a same-name call written on one of these receivers (or bare) is the unit itself, i.e.
# recursion; any other receiver or scope (`super().m()` in `m`, `w.next.Close()` in `Close`,
# `self.repo.save()` in `save`, `Base::Put(k)` in `Put`) names another unit and stays a call. The
# resolver prunes one that still lands on the unit itself.
_OWN_RECEIVER_QUALIFIERS = frozenset({"", "this", "self", "Self", "cls", "static", "Me", "me"})
_UNIT_NAME_SEPARATORS = re.compile(r"::|\.|->")


def _own_receiver_is_self(qualifiers_seen: dict[str, list[str]], var: str) -> None:
    """#8161 (G1): rewrite a Go method's receiver variable `var` to `self` in its call qualifiers (`s` ->
    `self`, `s.store` -> `self.store`), so the resolver walks the receiver's type as it does a class's."""
    if var in ("_", "self"):
        return
    head = var + "."
    for callee, quals in qualifiers_seen.items():
        if any(q == var or q.startswith(head) for q in quals):
            qualifiers_seen[callee] = list(
                dict.fromkeys("self" + q[len(var) :] if q == var or q.startswith(head) else q for q in quals)
            )


# #5630: `p->~T()` / `x.~T()` / `T::~T()` calls the destructor unit `~T`; a bare `~f(x)` is a bitwise not
_EXPLICIT_DTOR_RE = re.compile(r"(?:->|\.|::)\s*~\s*$")

# References (Python): a function name used as a value -- `Depends(get_db)`,
# `key=sort_key`, `callback=self.on_done`, `return wrapper`, `h = on_event`.
# #3814: a Python name is UAX #31 (`def नाम(`, `def café(`, decomposed accents): `[A-Za-z_]\w`
# dropped non-Latin names, and `\w` alone cuts Indic names at their vowel signs (Mn/Mc) -- a cut
# `def` header then left its parameters looking like references. The lookbehind uses the same
# class, so a match cannot start mid-name after a combining mark.
_PY_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}"
_PY_NAME_RE = re.compile(_PY_NAME)
_PY_NOT_AFTER = r"(?<![" + ID_CONTINUE + r".])"
_REF_CANDIDATE = re.compile(_PY_NOT_AFTER + r"((?:self|cls)\.)?(" + _PY_NAME + r")(?=[ \t]*(?:[,)\]}]|\n|$))")
_REF_KEYWORD_BEFORE = re.compile(r"\b(?:return|yield|lambda[^:\n]{0,80}:|else)[ \t]*$")
_REF_PARAM_NAME = re.compile(r"^[ \t\n]*\*{0,2}(" + _PY_NAME + r")")
_REF_IMPORT_AS = re.compile(r"\bimport[ \t]+([^\n]{1,300})")
_REF_EXCEPT_AS = re.compile(r"\bexcept\b[^\n]{0,200}?\bas[ \t]+(" + _PY_NAME + r")")
_REF_WALRUS = re.compile(_PY_NOT_AFTER + r"(" + _PY_NAME + r")[ \t]*:=")
# tuple / starred targets: `a, b = ...`, `(a, *rest) = ...`
_REF_TUPLE_TARGET = re.compile(r"(?m)^[ \t]*\(?([A-Za-z_*][\w \t,*]{0,200},[\w \t,*]{0,200})\)?[ \t]*=(?!=)")
_REF_DEF_OPEN = re.compile(r"\bdef[ \t]+[" + ID_CONTINUE + r"]+[ \t]*\(")
_REF_HEADER_MAX = 20000


def _python_bindings(text: str) -> set[str]:
    """Names `text` binds as variables: assignment (plain, annotated, tuple and
    starred) and loop targets, `with`/`except ... as`, walrus. Imports and defs
    are not variables and are left out."""
    names: set[str] = set()
    for m in _RECV_ASSIGN.finditer(text):
        names.add(m.group(1))
    for m in _REF_TUPLE_TARGET.finditer(text):
        names.update(_PY_NAME_RE.findall(m.group(1)))
    for m in _RECV_FOR.finditer(text):
        names.update(_PY_NAME_RE.findall(m.group(1)))
    for m in _RECV_WITH.finditer(text):
        names.add(m.group(2))
    names.update(_REF_EXCEPT_AS.findall(text))
    names.update(_REF_WALRUS.findall(text))
    return names


_REF_MAX_DEFS = 500


def _python_signatures(text: str) -> list[tuple[int, int]]:
    """(start, end) of every def's parameter list in `text`, bracket-balanced (bounded)."""
    out: list[tuple[int, int]] = []
    for m in _REF_DEF_OPEN.finditer(text):
        depth, i = 1, m.end()
        end = min(len(text), i + _REF_HEADER_MAX)
        while i < end and depth:
            ch = text[i]
            depth += ch in "([{"
            depth -= ch in ")]}"
            i += 1
        out.append((m.end(), i - 1))
        if len(out) >= _REF_MAX_DEFS:
            break
    return out


def _python_locals(text: str) -> set[str]:
    """Every name `text` binds as a variable, in any def it contains: assignment,
    loop and `with`/`except`/walrus targets, `import ... as` names, and the
    parameters of every def (a nested function's too)."""
    local = _python_bindings(text)
    for a, b in _python_signatures(text):
        for part in _python_param_parts(text[a:b]):
            pm = _REF_PARAM_NAME.match(part)
            if pm:
                local.add(pm.group(1))
    for m in _REF_IMPORT_AS.finditer(text):
        local.update(_PY_NAME_RE.findall(m.group(1)))
    return local


def _python_param_parts(signature: str) -> list[str]:
    """A parameter list's text split on its top-level commas."""
    parts: list[str] = []
    depth = start = 0
    for i, ch in enumerate(signature):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(signature[start:i])
            start = i + 1
    parts.append(signature[start:])
    return parts


# #3641 (CALL-PY-048): what makes a name a function's own, so `name.f()` is not the module of that name
_SHADOW_BRACKET = re.compile(r"[()\[\]{}]")
_SHADOW_FOR = re.compile(r"(?m)^[ \t]*(?:async[ \t]+)?for\b([^\n]{1,200}?)\bin\b")
_SHADOW_WITH = re.compile(r"(?m)^[ \t]*(?:async[ \t]+)?with\b([^\n]{1,500})")
_SHADOW_AS = re.compile(r"\bas[ \t]+(" + _PY_NAME + r")")
_SHADOW_TARGET = re.compile(_PY_NOT_AFTER + r"(" + _PY_NAME + r")(?![ \t]*[.\[(])")
# a name that is still the module: imported in the function, loaded by name, or declared `global`
_SHADOW_IMPORT = re.compile(r"\bimport\b[ \t]*(\([^()]{0,5000}\)|[^\n]{0,1000})")
_SHADOW_LOADED = re.compile(r"(?m)^[ \t]*(" + _PY_NAME + r")[ \t]*=[^\n]{0,200}?\b(?:import_module|__import__)[ \t]*\(")
_SHADOW_GLOBAL = re.compile(r"\bglobal[ \t]+([^\n;]{1,500})")


def _python_scope_names(text: str) -> tuple[set[str], set[str]]:
    """(names one function's own scope binds as variables, names that stay modules there). `text` is the unit's
    shielded block with nested units blanked. A keyword argument, a comprehension target and anything else inside
    brackets binds nothing in this scope (a walrus does)."""
    at: list[int] = []
    depths: list[int] = []
    depth = 0
    for m in _SHADOW_BRACKET.finditer(text):
        depth = depth + 1 if m.group() in "([{" else max(0, depth - 1)
        at.append(m.start())
        depths.append(depth)

    def top(pos: int) -> bool:
        i = bisect.bisect_left(at, pos)
        return i == 0 or depths[i - 1] == 0

    bound = set(_REF_WALRUS.findall(text))
    bound.update(_REF_EXCEPT_AS.findall(text))
    for m in _RECV_ASSIGN.finditer(text):
        if top(m.start()):
            bound.add(m.group(1))
    for pattern in (_REF_TUPLE_TARGET, _SHADOW_FOR):
        for m in pattern.finditer(text):
            if top(m.start()):
                bound.update(_SHADOW_TARGET.findall(m.group(1)))
    for m in _SHADOW_WITH.finditer(text):
        if top(m.start()):
            bound.update(_SHADOW_AS.findall(m.group(1)))
    module = set(_SHADOW_LOADED.findall(text))
    for m in _SHADOW_IMPORT.finditer(text):
        module.update(_PY_NAME_RE.findall(m.group(1)))
    for m in _SHADOW_GLOBAL.finditer(text):
        module.update(_PY_NAME_RE.findall(m.group(1)))
    # the unit's own parameters; `h=h` hands the module itself on
    for a, b in _python_signatures(text)[:1]:
        for part in _python_param_parts(text[a:b]):
            pm = _REF_PARAM_NAME.match(part)
            if not pm:
                continue
            name = pm.group(1)
            if part.rpartition("=")[1] and part.rpartition("=")[2].strip() == name:
                module.add(name)
            else:
                bound.add(name)
    return bound, module


# #11125: `state_mutation` in python is a write into state that already exists. A plain `x = v` that is the first binding
# of `x` in its function / class / module scope is a declaration (contract corollary 1). One linear token pass.
_PY_BIND_TOKEN = re.compile(
    r"""\"\"\"|'''|#[^\n]*+|\\\n|\*\*=|//=|<<=|>>=|==|!=|<=|>=|:=|->|[-+*/%@&|^]=|[=()\[\]{};:\n]"""
)
_PY_BIND_HEAD = re.compile(
    r"[ \t]*+(?:async[ \t]++)?(def|class|for|with|import|from|global|nonlocal|except|if|elif|else|while|try|finally)\b"
)
_PY_BIND_NAMES = re.compile(_PY_NAME)
_PY_BIND_TAIL = re.compile(_PY_NOT_AFTER + r"(" + _PY_NAME + r")[ \t]*+\Z")


def _python_target_names(lhs: str) -> list[str] | None:
    """The names an assignment target list binds, or None when a part writes into an object (`a.b`, `d[k]`)."""
    names: list[str] = []
    for part in _python_param_parts(lhs):
        part = part.strip().lstrip("*").strip()
        if len(part) > 1 and part[0] + part[-1] in ("()", "[]"):
            inner = _python_target_names(part[1:-1]) if part.count(part[0]) < 8 else None
            if inner is None:
                return None
            names.extend(inner)
        elif part:
            if not _PY_BIND_NAMES.fullmatch(part):
                return None
            names.append(part)
    return names


def _python_declaration_offsets(code: str) -> set[int]:
    """Offsets of the `=` characters in `code` (literals blanked) that write no existing state: the `=` of a first
    binding (`x = v`, `a, b = v`, `x := v`) and a keyword argument's on its own line inside a call."""
    out: set[int] = set()
    scopes: list[tuple[int, set[str], set[str]]] = [(-1, set(), set())]  # header indent, bound, global / nonlocal
    start = depth = 0
    quote = ""
    equals: list[int] = []
    walrus: list[int] = []
    colon = -1

    def statement(end: int) -> None:
        text = code[start:end]
        body = text.lstrip(" \t")
        if not body.strip():
            return
        indent = len(text) - len(body)
        # a statement after a header or `;` on the same line belongs to that line's scope
        line = code.rfind("\n", 0, start) + 1
        if line == start:
            while len(scopes) > 1 and indent <= scopes[-1][0]:
                scopes.pop()
        _, bound, outer = scopes[-1]
        for at in walrus:
            m = _PY_BIND_TAIL.search(code, max(start, at - 130), at)
            if m:
                if m.group(1) not in bound and m.group(1) not in outer:
                    out.add(at + 1)
                bound.add(m.group(1))
        head = _PY_BIND_HEAD.match(text)
        word = head.group(1) if head else ""
        rest = text[head.end() :] if head else text
        if word in ("def", "class"):
            name = _PY_BIND_NAMES.search(rest)
            if name:
                bound.add(name.group(0))
            params: set[str] = set()
            open_at, close_at = rest.find("("), rest.rfind(")")
            if word == "def" and 0 <= open_at < close_at:
                for part in _python_param_parts(rest[open_at + 1 : close_at]):
                    pm = _REF_PARAM_NAME.match(part)
                    if pm:
                        params.add(pm.group(1))
            scopes.append((indent, params, set()))
        elif word == "for":
            bound.update(_PY_BIND_NAMES.findall(rest.partition(" in ")[0]))
        elif word in ("with", "except"):
            bound.update(_SHADOW_AS.findall(rest))
        elif word in ("import", "from"):
            names = rest if word == "import" else rest.partition("import")[2]
            for part in names.strip().strip("()").split(","):
                words = part.split()
                if words:
                    bound.add(words[-1] if "as" in words else words[0].partition(".")[0])
        elif word in ("global", "nonlocal"):
            outer.update(_PY_BIND_NAMES.findall(rest))
        elif equals:
            if 0 <= colon < equals[0]:  # annotated: a declaration the rule never matches, but it binds
                bound.update(_python_target_names(code[start:colon].strip()) or ())
                return
            left = start
            targets: list[str] = []
            writes = False
            for at in equals:
                found = _python_target_names(code[left:at].strip())
                writes = writes or found is None or any(n in bound or n in outer for n in found)
                targets.extend(found or ())
                left = at + 1
            if not writes:
                out.add(equals[0])
            bound.update(targets)

    for m in _PY_BIND_TOKEN.finditer(code):
        mark = m.group(0)
        if mark in ('"""', "'''"):
            quote = "" if quote == mark else quote or mark
        elif quote or mark[0] in "#\\":
            continue
        elif mark in "([{":
            depth += 1
        elif mark in ")]}":
            depth = max(0, depth - 1)
        elif mark == ":=":
            walrus.append(m.start())
        elif mark == "=":
            if depth:
                out.add(m.start())  # a keyword argument or a default, never an assignment statement
            else:
                equals.append(m.start())
        elif mark == ":" and not depth and not _PY_BIND_HEAD.match(code, start, m.start()):
            colon = m.start()
        elif mark in (";", "\n", ":") and not depth:
            statement(m.start())
            start, colon = m.end(), -1
            equals.clear()
            walrus.clear()
        elif mark == "\n":
            word = _PY_BIND_HEAD.match(code, m.end())
            if word and word.group(1) in ("def", "class"):  # an unbalanced bracket: resynchronize
                statement(m.start())
                start, colon, depth = m.end(), -1, 0
                equals.clear()
                walrus.clear()
    statement(len(code))
    return out


def _mark_python_shadowed_receivers(
    code: str, satellites: list[FunctionNode], shield: Callable[[str], str] = str
) -> None:
    """#3641 (CALL-PY-048): a call receiver whose head the unit, or a function around it, binds as a variable
    (`def main(h): h.f()`) is that variable, not the module of the same name. Recorded on the unit as
    `calls_out_receiver_types["@local:<head>"]` (an `@` key is a fact, not a receiver's type), so it persists and a
    delta scan resolves like a fresh one. `shield` blanks literals; it moves offsets, so a scope is cut from `code` first.

    Only a name the file imports outside every function can be shadowed. A file that imports it only inside a
    function (`def load(): import m as d; return d`, then `d = load()` or a `d` parameter) has no module-level `d`,
    and those variables usually carry the module."""
    units = sorted(
        (s for s in satellites if isinstance(s.get("start_idx"), int) and isinstance(s.get("end_idx"), int)),
        key=lambda s: (s["start_idx"], -s["end_idx"]),
    )
    parent: list[int | None] = []
    children: list[list[int]] = [[] for _ in units]
    stack: list[int] = []
    for i, s in enumerate(units):
        while stack and units[stack[-1]]["end_idx"] < s["end_idx"]:
            stack.pop()
        parent.append(stack[-1] if stack else None)
        if stack:
            children[stack[-1]].append(i)
        stack.append(i)

    def without(a: int, b: int, inner: list[int]) -> str:
        parts: list[str] = []
        pos = a
        for c in inner:
            parts += (code[pos : units[c]["start_idx"]], "\n")
            pos = max(pos, units[c]["end_idx"])
        parts.append(code[pos:b])
        return shield("".join(parts))

    heads_of = [
        {
            q.partition(".")[0]
            for quals in (s.get("calls_out_qualifiers") or {}).values()
            for q in quals
            if q and q != "<expr>"
        }
        - {"self", "cls", "super"}
        for s in units
    ]
    if not any(heads_of):
        return
    outside = without(0, len(code), [i for i, p in enumerate(parent) if p is None])
    imported = {n for m in _SHADOW_IMPORT.finditer(outside) for n in _PY_NAME_RE.findall(m.group(1))}
    scopes: dict[int, tuple[set[str], set[str]]] = {}

    def scope(i: int) -> tuple[set[str], set[str]]:
        if i not in scopes:
            scopes[i] = _python_scope_names(without(units[i]["start_idx"], units[i]["end_idx"], children[i]))
        return scopes[i]

    for i, s in enumerate(units):
        for head in sorted(heads_of[i] & imported):
            at: int | None = i
            while at is not None:
                bound, module = scope(at)
                if head in module:
                    break
                if head in bound:
                    s.setdefault("calls_out_receiver_types", {})[f"@local:{head}"] = ""
                    break
                at = parent[at]


_PY_NON_REFERENCES = frozenset(
    {"None", "True", "False", "self", "cls", "and", "or", "not", "in", "is", "if", "else", "for", "while",
     "return", "yield", "lambda", "await", "async", "pass", "break", "continue", "super", "print", "len"}
)  # fmt: skip


# #8161 (Y2): `self.x` / `cls.x` read anywhere (a chain `self.conn.batches`, a condition, a subscript), not
# called (`(`) and not assigned (`self.x = v`; `==` is a read)
_PY_ATTR_READ = re.compile(
    _PY_NOT_AFTER + r"(?:self|cls)\.(" + _PY_NAME + r")(?![" + ID_CONTINUE + r"])(?![ \t]*+(?:\(|=(?!=)))"
)


def _python_property_reads(text: str, called: set[str], own_name: str) -> list[str]:
    """#8161 (Y2): the attribute names `text` reads off `self` / `cls`, first-seen order. A read of a `@property`
    runs its getter; the resolver keeps a name only when it reaches one (most are data attributes)."""
    out: dict[str, None] = {}
    for m in _PY_ATTR_READ.finditer(text):
        name = m.group(1)
        if name != own_name and name not in called:
            out.setdefault(name, None)
    return list(out)


def _python_references(
    text: str,
    called: set[str],
    own_name: str,
    *,
    qualified_called: set[str] | None = None,
) -> list[tuple[str, str]]:
    """(name, qualifier) for each function name `text` uses as a value, first-seen order.

    A candidate is a bare name or `self.x`/`cls.x`, not followed by `(`, `.` or
    `[`, standing in an argument, keyword, assignment right-hand side, return,
    yield, lambda body or collection position. The function's own parameters and
    local bindings (assignment and loop targets, `with`/`except`/`import ... as`,
    walrus) are variables, not references, and a name the function also calls
    is already an edge. The resolver keeps only those that resolve confidently
    to a function; everything else here is expected to be a variable.
    """
    local = _python_locals(text)
    signatures = _python_signatures(text)
    qual_called = called if qualified_called is None else qualified_called
    out: dict[tuple[str, str], None] = {}
    for m in _REF_CANDIDATE.finditer(text):
        prefix, name = m.group(1), m.group(2)
        if name in _PY_NON_REFERENCES or name == own_name:
            continue
        if (not prefix and name in called) or (prefix and name in qual_called):
            continue
        if not prefix and name in local:
            continue
        before = text[max(0, m.start() - 120) : m.start()].rstrip(" \t")
        if before.endswith("\n") and before.rstrip().endswith(("(", ",")):
            # #8161 (Y5): a reference opening a continuation line (Black's `register(\n    handler,\n)`)
            before = before.rstrip()
        if any(a <= m.start() < b for a, b in signatures) and not (
            before.endswith("=") or (before.endswith("(") and before[-2:-1].isidentifier())
        ):
            continue  # in a signature only a default or a call argument (`Depends(get_db)`) counts
        tail = before[-2:]
        if tail in ("==", "!=", "<=", ">="):
            continue
        if not (before.endswith(("(", ",", "[", "{", "=", ":")) or _REF_KEYWORD_BEFORE.search(before)):
            continue
        # a colon outside a dict/lambda is an annotation (`x: int`) or a slice
        if (
            before.endswith(":")
            and "{" not in before[-120:]
            and not before.endswith("lambda:")
            and not _REF_KEYWORD_BEFORE.search(before)
        ):
            continue
        out[(name, prefix[:-1] if prefix else "")] = None
    return list(out)


# Decorators (Python): `@name` / `@a.b.name(...)` lines directly above a def.
_DECORATOR_NAME = re.compile(r"(?m)^[ \t]*@[ \t]*([A-Za-z_][\w.]{0,200})")
_DECORATOR_LOOKBACK_LINES = 60
_BRACKET_DEPTH = str.maketrans({"(": "(", "[": "(", "{": "(", ")": ")", "]": ")", "}": ")"})


def _erlang_leading_attributes(code: str, def_idx: int, rule: "re.Pattern[str] | None") -> int:
    """#8923: count `-spec` / `-type`-style attribute lines in the unbroken block directly above a clause head.

    A `-spec` may continue on indented lines; the walk stops at a blank line or a column-0 line that is not an
    attribute (the previous function's head), so a clause after `;` finds none.
    """
    if rule is None:
        return 0
    pos = code.rfind("\n", 0, def_idx) + 1
    count = 0
    seen = 0
    while pos > 0 and seen < _DECORATOR_LOOKBACK_LINES:
        prev = code.rfind("\n", 0, pos - 1) + 1
        line = code[prev : pos - 1]
        seen += 1
        pos = prev
        if not line.strip():
            break
        if rule.match(line):
            count += 1
        elif line[0] not in " \t%":
            break
    return count


def _haskell_leading_pragmas(code: str, def_idx: int, rule: "re.Pattern[str] | None") -> int:
    """Count of `{-# ... #-}` pragmas in the contiguous run of pragma/blank lines directly above `def_idx`."""
    if rule is None:
        return 0
    lines: list[str] = []
    pos = code.rfind("\n", 0, def_idx) + 1
    while pos > 0 and len(lines) < _DECORATOR_LOOKBACK_LINES:
        prev = code.rfind("\n", 0, pos - 1) + 1
        lines.append(code[prev : pos - 1])
        pos = prev
    count = 0
    for line in lines:
        if not line.strip():
            continue
        if not rule.fullmatch(line.strip()):
            break
        count += 1
    return count


_GO_PRAGMA_LINE = re.compile(r"//go:[a-z]\w*|//[ \t]*\+build\b|//export[ \t]+[A-Za-z_]\w*|//line[ \t]+\S+:\d+")
_GO_DOC_PROSE_LINE = re.compile(r"^//[ \t]+\S", re.M)


def _go_leading_pragmas(raw_lines: list[str], func_line: int) -> int:
    """Count of `//go:` pragma lines directly above the func on 1-based `func_line` (#9343).

    Go's attribute syntax on a declaration is the pragma line above it (`//go:noinline`). The unit starts at `func`,
    and the shielded payload blanks comments, so a unit-scoped rule never sees it: read the raw lines. Reads up through
    plain `//` comment lines (a doc comment may sit between) and stops at a blank line (which detaches the lines
    above: a file-level `//go:build` is not the function's).
    """
    count = 0
    for j in range(func_line - 2, max(-1, func_line - 2 - _DECORATOR_LOOKBACK_LINES), -1):
        if j >= len(raw_lines):
            continue
        line = raw_lines[j].strip()
        if not line.startswith("//"):
            break
        if _GO_PRAGMA_LINE.match(line):
            count += 1
    return count


_TS_DECORATOR = r"@[A-Za-z_$][\w$.]*(?:\([^)]*\))?"
_TS_DECORATOR_LINE = re.compile(rf"(?:{_TS_DECORATOR}[ \t]*)+")
_TS_DECORATOR_ONE = re.compile(_TS_DECORATOR)


def _ts_leading_decorators(raw_lines: list[str], func_line: int) -> int:
    """Count of decorators on the lines directly above the unit on 1-based `func_line` (#9344).

    A class-member decorator (`@memoize` over `get x()`) is the declaration's attribute, but the unit starts at the
    member name, so a unit-scoped rule never sees it. Reads the raw lines up through comment lines (a doc may sit
    between) and counts only lines that are nothing but decorators (`@Input() x: string;` on the line above is the
    previous member's), stopping at a blank line or any other line.
    """
    count = 0
    for j in range(func_line - 2, max(-1, func_line - 2 - _DECORATOR_LOOKBACK_LINES), -1):
        if j >= len(raw_lines):
            continue
        line = raw_lines[j].strip()
        if not line:
            break
        if line.startswith(("//", "/*", "*")):
            continue
        if not _TS_DECORATOR_LINE.fullmatch(line):
            break
        count += len(_TS_DECORATOR_ONE.findall(line))
    return count


def _python_decorator_block(safe_code: str, def_idx: int) -> tuple[list[tuple[str, str]], str]:
    """(decorators, dec_args_text) for the contiguous decorator block above `def_idx`.

    `decorators` is [(leaf, qualifier), ...], outermost first.
    `dec_args_text` is the block with `@name` prefixes blanked (newlines kept) when
    any decorator has arguments `(`, else "".
    """
    line_start = safe_code.rfind("\n", 0, def_idx) + 1
    line_end = safe_code.find("\n", def_idx)
    def_line = safe_code[line_start : line_end if line_end != -1 else len(safe_code)]
    indent = def_line[: len(def_line) - len(def_line.lstrip(" \t"))]
    lines: list[str] = []
    pos = line_start
    while pos > 0 and len(lines) < _DECORATOR_LOOKBACK_LINES:
        prev = safe_code.rfind("\n", 0, pos - 1) + 1
        lines.insert(0, safe_code[prev : pos - 1])
        pos = prev

    def reaches_def(block: list[str]) -> bool:
        depth = 0
        for line in block:
            if depth == 0 and line.strip() and not (line.startswith(indent + "@") and line[len(indent)] == "@"):
                return False
            t = line.translate(_BRACKET_DEPTH)
            depth += t.count("(") - t.count(")")
            if depth < 0:
                return False
        return depth == 0

    for i, line in enumerate(lines):
        if line.startswith(indent) and line[len(indent) : len(indent) + 1] == "@" and reaches_def(lines[i:]):
            block_text = "\n".join(lines[i:])
            out = []
            for m in _DECORATOR_NAME.finditer(block_text):
                parts = m.group(1).rstrip(".").split(".")
                out.append((parts[-1], ".".join(parts[:-1])))
            args_text = _DECORATOR_NAME.sub(lambda m: " " * len(m.group(0)), block_text) if "(" in block_text else ""
            return out, args_text
    return [], ""


def _python_decorators(safe_code: str, def_idx: int) -> list[tuple[str, str]]:
    """(leaf, qualifier) for each decorator applied to the def at `def_idx`, outermost first.

    Reads the contiguous block of decorator lines directly above the def, at the
    def's own indentation, argument lines included (`@app.get(\n  "/x",\n)`), in
    the index-aligned shielded text so a bracket inside a string cannot unbalance
    it. `@app.post(...)` -> ("post", "app"); `@provide_bucket_name` ->
    ("provide_bucket_name", ""). Bounded to `_DECORATOR_LOOKBACK_LINES` lines.
    """
    return _python_decorator_block(safe_code, def_idx)[0]


# Module-level Python text: blanked `class Name` headers (a class statement is
# not a call to the class); unit spans are blanked with _NON_NEWLINE.
_MODULE_CLASS_HEADER = re.compile(r"(?m)^([ \t]*class[ \t]+)([" + ID_START + r"][" + ID_CONTINUE + r"]{0,127})")

# Receiver types (Python): the local evidence that says which class a receiver
# is, so `app.post()` after `app = FastAPI()` resolves to FastAPI.post. Every
# quantifier is bounded; the text is the literal-shielded block.
_RECV_NAME = r"(?:self\.)?" + _PY_NAME
_RECV_DOTTED = r"[" + ID_START + r"][" + ID_CONTINUE + r".]{0,120}"
# `name = Rhs`, `name: Ann = Rhs` (never `==`, `+=`, `name[...] =`)
_RECV_ASSIGN = re.compile(
    r"(?m)^[ \t]*("
    + _RECV_NAME
    + r")[ \t]*(?::[ \t]*[\"']?("
    + _RECV_DOTTED
    + r")[^=\n]{0,120})?=(?!=)[ \t]*([^\n]{0,300})"
)
# #8161 (Y1): a module-level (column 0) binding `name = ...` / `name: T = ...`
_PY_MODULE_ASSIGN = re.compile(r"(?m)^(" + _PY_NAME + r")[ \t]*(?::[^=\n]{1,200})?=(?!=)")
_RECV_SELF_ASSIGN = re.compile(r"(?m)^[ \t]*(self\." + _PY_NAME + r")[ \t]*(?::[^=\n]{1,120})?=(?!=)")
_RECV_CTOR = re.compile(r"(?:await[ \t]+)?(" + _RECV_DOTTED + r")[ \t]*\(")
_RECV_WITH = re.compile(
    r"\bwith[ \t]+(?:await[ \t]+)?(" + _RECV_DOTTED + r")[ \t]*\([^\n]{0,300}?\bas[ \t]+(" + _PY_NAME + r")"
)
# #3641: the blanks after `for` are possessive (linear); the second branch is the one match a shorter run could add
# (`for` + 3 or more blanks + `in`: the target is the single blank before the last one)
_RECV_FOR = re.compile(r"\bfor(?:[ \t]++|[ \t]+(?=[ \t]{2}in\b))([^\n]{1,200}?)[ \t]++in\b")
_RECV_HEADER = re.compile(r"\bdef[ \t]+[" + ID_CONTINUE + r"]+[ \t]*\(([^)]{0,2000})\)", re.S)
_RECV_PARAM = re.compile(r"(?:^|,)[ \t\n]*\*{0,2}(" + _PY_NAME + r")[ \t]*:[ \t]*[\"']?(" + _RECV_DOTTED + r")")
_PY_RETURN_TYPE = re.compile(
    r"\A(?:async[ \t]+)?def[ \t]+["
    + ID_CONTINUE
    + r"]+[ \t]*\([^)]{0,2000}\)[ \t]*->[ \t]*[\"']?("
    + _RECV_DOTTED
    + r")[\"']?[ \t]*:",
    re.S,
)


def _python_receiver_types(text: str, receivers: set[str]) -> dict[str, str]:
    """Receiver name -> class leaf name, for the receivers in `receivers`.

    Evidence, all from this one function: a parameter annotation (`ch: Channel`),
    an assignment from a call (`app = FastAPI()`, `self.x = mod.Parser(...)`) or
    an annotated one (`x: Foo = make()`), and `with Foo(...) as f`. A name with
    two different answers, or also assigned from a non-call (`x = y`) or bound
    by a `for` loop, maps to "" rather than a guess (so the resolver does not
    fall back to a module-level type for it either). The resolver checks that
    the answer is a class it knows; a factory function's name is ignored there.

    `@from:<name>` keeps the head of the constructor chain (`threading` of `threading.Event()`), so the resolver
    can tell a library's object from a repo class's (#10711). `x = None` is a placeholder and does not hide it
    (#11127), annotated or not; a `self.x` bound to nothing else is marked `@none:self.x`. A tuple or chained
    assignment pairs each target with its value.
    """
    found: dict[str, str | None] = {}
    heads: dict[str, set[str]] = {}

    def note(name: str, cls: str | None, ctor: bool = False, placeholder: bool = False) -> None:
        if name not in receivers:
            return
        if not placeholder:
            head = cls.split(".", 1)[0] if ctor and cls and is_constructor_chain(cls) else ""
            heads.setdefault(name, set()).add(head)
        leaf = cls.rsplit(".", 1)[-1] if cls else None
        if name in found and found[name] != leaf:
            found[name] = None
        else:
            found.setdefault(name, leaf)

    header = _RECV_HEADER.search(text)
    if header:
        for m in _RECV_PARAM.finditer(header.group(1)):
            note(m.group(1), m.group(2))

    def bound(name: str, rhs: str) -> None:
        if factory := default_factory(rhs):
            note(name, factory, ctor=True)
            return
        call = _RECV_CTOR.match(rhs)
        note(name, call.group(1) if call else None, ctor=True, placeholder=rhs.partition("#")[0].strip() == "None")

    for m in _RECV_ASSIGN.finditer(text):
        name, annotation, rhs = m.group(1), m.group(2), m.group(3)
        if annotation:
            factory = default_factory(rhs)
            empty = rhs.partition("#")[0].strip() == "None"
            note(name, factory or annotation, ctor=bool(factory), placeholder=empty)
            continue
        more, value = chain_targets(rhs)
        for target in (name, *more):
            bound(target, value)
    for target, value in tuple_bindings(text):
        bound(target, value)
    for m in _RECV_WITH.finditer(text):
        note(m.group(2), m.group(1), ctor=True)
    for m in _RECV_FOR.finditer(text):
        for target in _PY_NAME_RE.findall(m.group(1)):
            note(target, None)
    # "" = bound here with no single known class: it hides a module-level type
    types = {k: v or "" for k, v in found.items()}
    for name, seen in heads.items():
        if len(seen) == 1 and (head := next(iter(seen))):
            types[ORIGIN_PREFIX + name] = head
    for name in found:
        if name.startswith("self.") and name not in heads:
            types[NONE_PREFIX + name] = "1"
    return types


# Receiver types (Ruby, Crystal; #10123): `g = Foo.new` makes `g.hello` a message to Foo. Every quantifier is
# bounded; the text is the literal-shielded unit. A name bound anywhere else in the unit (a parameter, a block
# parameter, a destructuring, `for`, `rescue => g`, `g ||= x`, `g = other`) or to two classes has no single class.
_RB_CONST_PATH = r"[A-Z]\w{0,63}(?:::[A-Z]\w{0,63}){0,6}"
# A Crystal annotation (`g : Foo = Foo.new`) takes only a plain `=`, so it is its own branch: the two never
# compete for the same whitespace.
_RB_ASSIGN = re.compile(
    r"(?<![\w@$.:&])([a-z_]\w{0,63})"
    r"(?:[ \t]{0,40}:[ \t]{0,40}[A-Z({:][^=\n]{0,80}=|[ \t]{0,40}(\|\||&&|<<|>>|[-+*/%|&^])?=)"
    r"(?![=~>])[ \t]{0,40}"
)
_RB_NEW = re.compile(r"((?:::)?" + _RB_CONST_PATH + r")\.new\b")
_RB_MULTI_ASSIGN = re.compile(
    r"(?m)^[ \t]{0,200}\*?([a-z_]\w{0,63}(?:[ \t]{0,40},[ \t]{0,40}\*?[a-z_]\w{0,63}){1,20})[ \t]{0,40}=(?![=~>])"
)
_RB_BLOCK_PARAMS = re.compile(r"\|([^|\n]{1,100})\|")
_RB_FOR = re.compile(r"\bfor[ \t]{1,8}([a-z_][^\n]{0,80}?)[ \t]{1,8}in\b")
_RB_RESCUE_AS = re.compile(r"=>[ \t]{0,40}([a-z_]\w{0,63})")
_RB_NAME = re.compile(r"[a-z_]\w{0,63}")
_RB_DEF_HEADER = re.compile(r"[ \t]{0,200}def\b[^\n]{0,2000}")


def _ruby_ctor_ends_expression(text: str, pos: int) -> bool:
    """Whether the `Const.new` that ends at `pos` is the whole value: no chained message, index or `||` default."""
    if pos < len(text) and text[pos] == "(":
        depth = 0
        for i in range(pos, min(len(text), pos + 600)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    pos = i + 1
                    break
        else:
            return False
    tail = text[pos : pos + 40].lstrip(" \t")
    return not (tail[:1] in (".", "[") or tail[:2] in ("&.", "||", "&&", "::") or re.match(r"(?:or|and)\b", tail))


def _ruby_receiver_types(text: str, receivers: set[str]) -> dict[str, str]:
    """Receiver name -> the constructor chain (`Foo`, `Api.Client`) of the one `name = Const.new` that binds it.

    A name with two different answers, or also bound any other way, maps to "" rather than a guess (so the
    resolver does not fall back to a module-level type for it). The resolver checks the chain names a repository
    class (`call_resolver._constructed_class`)."""
    found: dict[str, str | None] = {}

    def note(name: str, chain: str | None) -> None:
        if name not in receivers:
            return
        if name in found and found[name] != chain:
            found[name] = None
        else:
            found.setdefault(name, chain)

    header = _RB_DEF_HEADER.match(text)
    if header:
        for n in _RB_NAME.findall(header.group(0)[3:]):
            note(n, None)
    for m in _RB_BLOCK_PARAMS.finditer(text):
        for n in _RB_NAME.findall(m.group(1)):
            note(n, None)
    for pat in (_RB_MULTI_ASSIGN, _RB_FOR):
        for m in pat.finditer(text):
            for n in _RB_NAME.findall(m.group(1)):
                note(n, None)
    for m in _RB_RESCUE_AS.finditer(text):
        note(m.group(1), None)
    for m in _RB_ASSIGN.finditer(text):
        name = m.group(1)
        ctor = None if m.group(2) else _RB_NEW.match(text, m.end())
        if ctor and _ruby_ctor_ends_expression(text, ctor.end()):
            chain = ctor.group(1)
            root = "::" if chain.startswith("::") else ""  # #10123: kept, as on a call's own receiver
            note(name, root + chain.removeprefix("::").replace("::", "."))
        else:
            note(name, None)
    return {k: v or "" for k, v in found.items()}


# Receiver types (Java): a declaration names its variable's class, so after
# `Gson gson = ...` or in `void f(JsonReader in)`, `gson.toJson()` and `in.peek()`
# resolve on that class. Covers parameters, locals, fields, `for (T x :`,
# `catch (T e)`, `instanceof T x` and `var x = new T(`. The type is an upper-case
# identifier (`Map.Entry`, `java.util.Map` allowed), optionally generic; the
# name is followed by `=`, `;`, `,`, `:` or `)`. An array or varargs type maps to
# None: `xs.clone()` is not a method of the element class. Every quantifier is
# bounded; the text is literal-shielded.
_JAVA_DECL = re.compile(
    r"(?<![\w$.])(?:[a-z][\w$]{0,63}\.){0,8}([A-Z][\w$]{0,127}(?:\.[A-Z][\w$]{0,127}){0,4})"
    r"(?:<[^;=(){}]{0,200}?>)?((?:[ \t]*\[[ \t]*\])*|[ \t]*\.\.\.)[ \t\r\n]+"
    r"([A-Za-z_$][\w$]{0,127})[ \t\r\n]*(?=[=;,:)])"
)
_JAVA_VAR_NEW = re.compile(
    r"\bvar[ \t]+([A-Za-z_$][\w$]{0,127})[ \t]*=[ \t]*new[ \t]+(?:[a-z][\w$]{0,63}\.){0,8}"
    r"([A-Z][\w$]{0,127}(?:\.[A-Z][\w$]{0,127}){0,4})[ \t]*[<(]"
)
# Words an upper-case "type" position can hold that are not a declaration's type.
_JAVA_DECL_NAME_STOP = frozenset({"extends", "implements", "super", "instanceof", "throws", "default"})


def _java_declared_types(text: str) -> dict[str, str | None]:
    """Every variable `text` declares -> its class leaf name; None when the name is
    declared with two different classes, or as an array."""
    found: dict[str, str | None] = {}

    def note(name: str, cls: str | None) -> None:
        if cls and "." in cls:
            parts = cls.split(".")
            leaf: str | None = (
                f"{parts[-2]}.{parts[-1]}"
                if len(parts) >= 2 and parts[-2][:1].isupper() and parts[-1][:1].isupper()
                else parts[-1]
            )
        else:
            leaf = cls or None
        if name in found and found[name] != leaf:
            found[name] = None
        else:
            found.setdefault(name, leaf)

    for m in _JAVA_DECL.finditer(text):
        if m.group(3) in _JAVA_DECL_NAME_STOP:
            continue
        note(m.group(3), None if m.group(2).strip() else m.group(1))
    for m in _JAVA_VAR_NEW.finditer(text):
        note(m.group(1), m.group(2))
    return found


# #10128: a balanced-looking type-argument list: names, `.`, `,`, `[]`, `|`, `&`, `?`, one nesting level of `<..>`, then a
# `(` (a generic call) or `=`/`)`/`;`/`,`/`.`. Anything else (a comparison `a < b, c > d`) is left to the comma rule.
def _ts_type_args_pattern(levels: int = 4) -> str:
    """Type-argument list nested up to `levels` deep; the leaf class excludes `<` `>`, so the nesting stays linear."""
    leaf = r"[\w$.,\s\[\]|&?]"
    inner = leaf + "*"
    for _ in range(levels - 1):
        inner = f"(?:{leaf}|<{inner}>)*"
    return "<" + inner + r">(?=\s*[(=);,.\[])"


_TS_TYPE_ARGS_RE = re.compile(_ts_type_args_pattern())

# #10128: a newline ends a depth-0 arrow body (no-semicolon style) unless the line before ends in one of these words
# or the next line begins with a continuation word
_TS_ASI_NO_END_WORDS = frozenset(
    {
        "new",
        "await",
        "return",
        "typeof",
        "void",
        "delete",
        "in",
        "of",
        "as",
        "instanceof",
        "satisfies",
        "yield",
        "async",
        "extends",
        "throw",
        "case",
        "else",
        "do",
    }
)
_TS_ASI_CONT_WORDS = frozenset({"in", "of", "as", "instanceof", "satisfies"})

# #8161: where a Java body opens: after a parameter list (`) {`, `) throws X {`), a lambda arrow, or `static {`
_JAVA_BODY_OPEN = re.compile(r"(?:\)|->)\s*(?:throws\s+[\w.,\s<>]{1,300}?)?\{|\bstatic\s*\{")


def _java_field_text(text: str) -> str:
    """#8161: `text` (shielded) with every method, constructor, lambda and initializer body and every
    parenthesised list blanked, newlines kept: what is left declares fields. The file-wide field types read only
    this, so a lambda parameter `c` never takes the type of another method's local `Tool c`."""
    out = list(text)

    def blank(lo: int, hi: int) -> None:
        for k in range(lo, hi):
            if out[k] != "\n":
                out[k] = " "

    pos = 0
    while True:
        m = _JAVA_BODY_OPEN.search(text, pos)
        if m is None:
            break
        depth, k = 0, m.end() - 1
        while k < len(text):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        blank(m.end(), k)
        pos = k + 1
    depth = 0
    for k, ch in enumerate(out):
        if ch == ")":
            depth = max(0, depth - 1)
        elif depth and ch != "\n":
            out[k] = " "
        if ch == "(":
            depth += 1
    return "".join(out)


def _receiver_declared_as(code: str, recv: str, types: tuple[str, ...], cache: dict[str, Any]) -> bool:
    """Whether `code` declares `recv` as one of `types` (#9941): a parameter, field or local of that type (package-qualified,
    generic, array or `final` included), a local bound to `new T(..)` / `T.factory(..)` through `var` or an assignment, or a
    type that extends / implements one of `types` in this file (one level). The scan is lexical and per segment, cached by
    (identifier, types)."""
    key = f"typed_receiver:{recv}:{'|'.join(types)}"
    hit = cache.get(key)
    if hit is not None:
        return bool(hit)
    names = list(types)
    for t in types:
        names.extend(
            sub.group(1)
            for sub in re.finditer(
                rf"\b(?:class|interface|record|enum)[ \t\n]+(\w+)[^{{;]{{0,200}}?\b(?:extends|implements)\b[^{{;]{{0,200}}?\b{re.escape(t)}\b",
                code,
            )
        )
    alt = "|".join(re.escape(n) for n in dict.fromkeys(names))
    r = re.escape(recv)
    pat = re.compile(
        rf"(?<![\w$])(?:[a-z]\w*\.)*(?:{alt})(?:[ \t]*<[^;(){{}}]{{0,200}}>)?(?:[ \t]*\[[ \t]*\])*[ \t\n]+(?:final[ \t]+)?{r}\b(?![ \t]*\()"
        rf"|\b{r}[ \t]*=[ \t\n]*new[ \t]+(?:[a-z]\w*\.)*(?:{alt})\b"
        rf"|\bvar[ \t]+{r}[ \t]*=[ \t\n]*(?:[a-z]\w*\.)*(?:{alt})\.\w+[ \t]*\("
    )
    out = pat.search(code) is not None
    cache[key] = out
    return out


def _java_receiver_types(
    text: str, receivers: set[str], file_types: dict[str, str | None] | None = None
) -> dict[str, str]:
    """Receiver name -> class leaf name, for the receivers in `receivers` (Java).

    The function's own declarations (parameters, locals) win; a name it does not
    declare is a field, typed by the file's declarations (`file_types`, from
    `_java_declared_types` over the file's field text, `_java_field_text`) when they agree on one class.
    `this.x` is always the field. A name with no single known class maps to "".
    The resolver checks that the answer is a class it knows.
    """
    local = _java_declared_types(text)
    out: dict[str, str] = {}
    scopes: tuple[dict[str, str | None], ...]
    for r in receivers:
        if r.startswith("this."):
            name, scopes = r[5:], (file_types or {},)
        else:
            name, scopes = r, (local, file_types or {})
        if not name or "." in name:
            continue
        for scope in scopes:
            if name in scope:
                out[r] = scope[name] or ""
                break
    return out


# #3644 (C3): words that can stand before `name(` at the start of a C++ statement
# without being the type of a declared variable (`return f(x)`, `new Foo(x)`).
_DECLARATOR_NON_TYPES = frozenset(
    {
        "return", "else", "new", "delete", "throw", "case", "goto", "co_return", "co_await", "co_yield",
        "sizeof", "alignof", "typedef", "using", "operator", "do", "not", "and", "or", "xor", "template",
        "namespace", "public", "private", "protected", "friend", "virtual", "explicit", "default", "emit",
    }
)  # fmt: skip
# Decl-specifiers that may precede the type (`static Foo foo(1)`).
_DECLARATOR_SPECIFIERS = frozenset(
    {"const", "static", "constexpr", "constinit", "thread_local", "volatile", "mutable", "inline", "register",
     "typename", "struct", "class", "enum", "union", "extern"}
)  # fmt: skip
# A variable of a built-in type is initialised, not constructed: `int n(5)` calls nothing.
_DECLARATOR_BUILTIN_TYPES = frozenset(
    {"int", "char", "bool", "float", "double", "long", "short", "unsigned", "signed", "void", "auto",
     "wchar_t", "char8_t", "char16_t", "char32_t", "size_t"}
)  # fmt: skip
# #6454: a functional cast to a built-in type (`bool(x)`, `unsigned(n)`) constructs nothing and calls
# nothing; only the type KEYWORDS (`size_t` and the stdint names are ordinary identifiers).
_FUNCTIONAL_CAST_KEYWORDS = _DECLARATOR_BUILTIN_TYPES - {"auto", "void", "size_t"}
_DECLARATOR_MAX_SCAN = 200
# #10128: reserved words that are no variable name, so the line above `if (` is no declared type: an
# annotation macro on its own line (`LOCK` / `if (x)`) was read as `LOCK if(x)` and became the callee.
_DECLARATOR_NEVER_NAMES = frozenset(
    {"if", "for", "while", "switch", "return", "sizeof", "alignof", "catch", "else", "do", "delete", "new",
     "throw", "co_return", "co_await", "co_yield", "decltype", "typeid", "noexcept", "static_assert", "asm",
     "static_cast", "dynamic_cast", "const_cast", "reinterpret_cast"}
)  # fmt: skip
# #10128: after a built-in type, `(*name)(` or `(&name)[..](` declares a function pointer, it casts nothing
_FNPTR_DECLARATOR_RE = re.compile(
    r"\s{0,8}\(\s{0,8}[*&^]\s{0,8}(?:const\s{1,8})?[A-Za-z_]\w{0,200}\s{0,8}(?:\[[^][]{0,80}\]\s{0,8})?\)\s{0,8}\("
)


def _ident_before(text: str, end: int) -> tuple[str, int]:
    """The identifier ending at `end` (at most `_QUALIFIER_MAX_IDENT` chars) and its start."""
    start = end
    while start > 0 and end - start < _QUALIFIER_MAX_IDENT and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    word = text[start:end]
    return (word, start) if word and not word[0].isdigit() else ("", end)


def _skip_blanks_back(text: str, i: int) -> int:
    lo = max(0, i - _DECLARATOR_MAX_SCAN)
    while i > lo and text[i - 1] in " \t\r\n":
        i -= 1
    return i


# #10128: `ERR_THREAD_GUARD`, a macro used as a statement of its own.
_STATEMENT_MACRO_NAME = re.compile(r"\A[A-Z][A-Z0-9]*+_[A-Z0-9_]*+\Z")
_HEADER_MACRO_NAME = re.compile(r"\A[A-Z][A-Z0-9_]*+\Z")
_HEADER_SCAN_MAX = 4000


def _header_macro_span(text: str) -> int:
    """#5629: end of a C/C++ unit's header text where an ALL-CAPS `NAME(` is a macro use, never a call.

    The header is everything before the body's first `{`: the defining macro of a macro-defined
    unit (`CCMD(map) {`) and macros in the parameter list (`int n TXT_UNCAST_ARG(n)`). A C++
    constructor's initializer list (a lone `:` after the parameter list's `)`) is real code and
    stays out of the span. Returns 0 (nothing dropped) when no `{` opens within the bound.
    """
    depth, closed = 0, False
    for i, ch in enumerate(text[:_HEADER_SCAN_MAX]):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
            closed = closed or depth == 0
        elif depth == 0 and (
            ch == "{" or (ch == ":" and closed and text[i - 1 : i] != ":" and text[i + 1 : i + 2] != ":")
        ):
            return i
    return 0


# #9328: a user-defined literal calls its literal operator (`"x"_a`, `42_km`), a name written at the site. Read on
# the shielded call text, where a literal is `""` / `''` and comments and directives are gone. Only a `_` suffix is the
# repo's own (the others are the standard library's).
_UDL_USE_RE = re.compile(r"""(?:""|'')(_\w*)|(?<![\w$.'])\.?[0-9](?:[0-9A-Za-z.']|(?<=[eEpP])[+-])*(_\w*)""")
# The definition's name as written: the shield blanks `""`, which left the unit named `operator _a`.
_UDL_DEFINITION_RE = re.compile(r'\boperator\s*""\s*(_\w*)')


def _is_udl_suffix(safe: str, pos: int, callee: str) -> bool:
    """#9328: the `_a` of `"x"_a(` or of the header `operator"" _a(` is a literal's suffix, no callee of its own."""
    if not callee.startswith("_"):
        return False
    before = safe[max(0, pos - 32) : pos]
    return before.endswith(('""', "''")) or before.rstrip().endswith(('operator""', 'operator ""'))


def _cpp_udl_callees(safe: str) -> list[str]:
    """The literal operators `safe` (shielded C++ unit text) calls, in order of first use (#9328)."""
    found: dict[str, None] = {}
    for m in _UDL_USE_RE.finditer(safe):
        # `operator""_a(` is the definition's own header, not a use
        if safe[max(0, m.start() - 32) : m.start()].rstrip().endswith("operator"):
            continue
        found['operator""' + (m.group(1) or m.group(2))] = None
    return list(found)


_FUNCTION_TYPE_OPEN_RE = re.compile(r"<[ \t]*(?:const[ \t]+)?(?:\w+[ \t]*::[ \t]*)*$")
# #6266: `operator String () const` names the target type, it does not call it; the walk back from the callee crosses
# only a qualifier (`operator Value::Number ()`). An explicit `x.operator bool()` is a real call (#6454).
_CONVERSION_OPERATOR_RE = re.compile(
    r"(?<![.>])\boperator[ \t\r\n]+(?:const[ \t\r\n]+)?(?:\w+[ \t\r\n]*::[ \t\r\n]*)*$"
)
# #10128: `return String(operator Vector2());` calls the conversion operator. A header never follows these openers
# (`;{}:>`, a name or a macro precede one), and a conversion takes no arguments. The resolver binds the mark only to
# an `operator T` unit (`CONVERSION_CALL_QUALIFIER`), never to the class `T` or its constructor.
_CONVERSION_CALL_OPENER_RE = re.compile(
    r"(?:(?<![\w$])(?:co_)?return|<<|[(,=?!+\-/|%^])[ \t\r\n]*(?:\w+[ \t]*::[ \t]*)*$"
)
# The blank run after `>` sits inside the optional group: two adjacent runs backtrack polynomially (#3641).
_CONVERSION_TEMPLATE_ARGS = r"(?:<[^()<>;{}]{0,80}(?:<[^()<>;{}]{0,80}>[^()<>;{}]{0,80})?>[ \t\r\n]*)?"
_CONVERSION_CALL_ARGS_RE = re.compile(r"[ \t\r\n]*+" + _CONVERSION_TEMPLATE_ARGS + r"\([ \t\r\n]*+\)")


def _is_conversion_call(safe: str, operator_pos: int, callee_end: int) -> bool:
    """#10128: whether the `operator T` at `operator_pos` is called (`operator T()` in an expression), not declared."""
    return bool(
        _CONVERSION_CALL_OPENER_RE.search(safe, max(0, operator_pos - 128), operator_pos)
        and _CONVERSION_CALL_ARGS_RE.match(safe, callee_end)
    )


_FUNCTION_TYPE_CLOSE_RE = re.compile(r"[ \t]*+(?:(?:const|noexcept|&&?)[ \t]*+)?>")  # #3641: possessive, linear
_FUNCTION_TYPE_MAX_SCAN = 400


def _is_function_type_arg(text: str, pos: int, end: int) -> bool:
    """#6266: is the `Name (args)` spanning `pos`..`end` a function type in a template argument?

    `std::function<LoopResult (Item &)>` names the return type before the parameter list; no call to `LoopResult`
    happens. The name must follow `<` directly and its parenthesis must close straight into `>`, so a call written
    in a comparison or a default argument stays a call.
    """
    if not _FUNCTION_TYPE_OPEN_RE.search(text[max(pos - 48, 0) : pos]):
        return False
    depth = 0
    for i in range(end, min(len(text), end + _FUNCTION_TYPE_MAX_SCAN)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return _FUNCTION_TYPE_CLOSE_RE.match(text, i + 1) is not None
        elif ch in ";{}" and depth <= 1:
            return False
    return False


_PARAM_TWO_WORDS_RE = re.compile(r"\A[\w:]++(?:<[^()]*>)?[ \t\r\n]+\w+")
_PARAM_TRAILING_MARK_RE = re.compile(r"\A[\w:]++(?:<[^()]*>)?(?:[ \t\r\n]+const)?[ \t\r\n]*(?:&&?|\*+)")
_PARAM_LEAD_WORD_RE = re.compile(r"([A-Za-z_]\w*)[ \t\r\n]*(\(?)")
_PARAM_LEAD_TYPES = (_DECLARATOR_BUILTIN_TYPES - {"auto", "size_t"}) | _DECLARATOR_SPECIFIERS


def _declarator_is_function_declaration(text: str, name_end: int) -> bool:
    """#9328: is `Type name(...)` (the `(` after `name_end`) a function declaration, the most vexing parse?

    A parameter list, not an argument list: empty `()`, a leading built-in type or decl-specifier
    (`(int)`, `(const U&)`), a type with a trailing `*`/`&` (`(U*)`), or a type then a name (`(U u)`).
    A lone identifier (`T x(u)`) is read as an argument: only a type table could tell, so it stays a call.
    """
    i = name_end
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    if i >= len(text) or text[i] != "(":
        return False
    depth, j, first_end = 0, i, -1
    for j in range(i, min(len(text), i + _DECLARATOR_MAX_SCAN)):
        ch = text[j]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                break
        elif ch == "," and depth == 1 and first_end < 0:
            first_end = j
    else:
        return False
    first = text[i + 1 : first_end if first_end > 0 else j].strip()
    if not first:
        return first_end < 0
    lead = _PARAM_LEAD_WORD_RE.match(first)
    if lead and not lead.group(2) and lead.group(1) in _PARAM_LEAD_TYPES:
        return True
    if lead and lead.group(1) in _DECLARATOR_NON_TYPES:
        return False
    return bool(_PARAM_TWO_WORDS_RE.fullmatch(first) or _PARAM_TRAILING_MARK_RE.fullmatch(first))


def _template_args_open(text: str, end: int, stop: str) -> int | None:
    """Index of the `<` closing back to the `>` that ends at `end`, or None (bounded, aborts on a `stop` char)."""
    depth, j = 0, end
    while j > 0 and end - j < _DECLARATOR_MAX_SCAN:
        ch = text[j - 1]
        if ch in stop:
            return None
        depth += ch == ">"
        depth -= ch == "<"
        j -= 1
        if depth == 0:
            return j
    return None


def _declarator_type_callee(text: str, pos: int) -> tuple[str, int] | None:
    """#3644 (contract C3): is the `name(` at `pos` a C++ `Type var(args)` declaration?

    Returns None when it is not (a call stays a call), `(type_leaf, its start)`
    when it declares a variable of a class type -- the constructor called is the
    type, `EditorProgress progress(...)` -> `EditorProgress`, `std::vector<int>
    v(10)` -> `vector` -- and `("", -1)` when nothing is called: a built-in type
    (`int n(5)`) or a pointer/reference declarator (`Foo* p(q)`). The type must
    open a statement (after `;`, `{` or `}`, decl-specifiers allowed), so
    `return f(x)` and `a = b(c)` are untouched. #10128: the qualifier may be
    templated or wrapped (`A<B>::C v(`), and a `SCREAMING_CASE` word alone on its
    line is a statement macro, not a type. Every backward walk is bounded.
    """
    i = _skip_blanks_back(text, pos)
    if i == 0:
        return None
    declarator_mark = False
    while i > 0 and text[i - 1] in "*&" and pos - i < _DECLARATOR_MAX_SCAN:
        declarator_mark = True
        i = _skip_blanks_back(text, i - 1)
    # A declarator is separated from its type (`Foo v(`, `Foo* p(`); `a->b(` and
    # `a.b(` are member calls, and the `>` of `->` never closes a template.
    if i == pos or text[max(i - 2, 0) : i] == "->":
        return None
    if i > 0 and text[i - 1] == ">":
        j = _template_args_open(text, i, "();{}=\n")
        if j is None:
            return None
        i = _skip_blanks_back(text, j)
    type_leaf, type_start = _ident_before(text, i)
    if not type_leaf or type_leaf in _DECLARATOR_NON_TYPES or type_leaf in _DECLARATOR_SPECIFIERS:
        return None
    gap = text[type_start + len(type_leaf) : pos]
    if "\n" in gap and not gap.strip() and _STATEMENT_MACRO_NAME.match(type_leaf):
        return None
    k = type_start
    for _ in range(_QUALIFIER_MAX_SEGMENTS):
        j = _skip_blanks_back(text, k)
        if j < 2 or text[j - 2 : j] != "::":
            break
        j -= 2  # no blank before `::`: `return ::g && f()` has no qualifier
        if j > 0 and text[j - 1] == ">":
            opened = _template_args_open(text, j, "();{}=")  # template arguments may wrap
            if opened is None:
                break
            j = _skip_blanks_back(text, opened)
        word, start = _ident_before(text, j)
        k = start if word else j
    k = _skip_blanks_back(text, k)
    for _ in range(4):
        word, start = _ident_before(text, k)
        if word not in _DECLARATOR_SPECIFIERS:
            break
        k = _skip_blanks_back(text, start)
    if k > 0 and text[k - 1] not in ";{}":
        return None
    if declarator_mark or type_leaf in _DECLARATOR_BUILTIN_TYPES:
        return "", -1
    return type_leaf, type_start


def _nested_unit_spans(sats: list[Any]) -> list[tuple[int, int]]:
    """#3642 (C8): the `[start_idx, end_idx)` span of every named unit in `sats`, sorted.

    Synthetic buckets (`Anonymous_Block`, `__global_context__`, ...) are not
    named units, so an anonymous body stays part of the unit around it.
    """
    return sorted(
        (int(s["start_idx"]), int(s["end_idx"]))
        for s in sats
        if isinstance(s.get("start_idx"), int)
        and isinstance(s.get("end_idx"), int)
        and s["end_idx"] > s["start_idx"]
        and not _is_synthetic_satellite_name(str(s.get("name") or ""))
    )


def _blank_nested_units(
    units: list[tuple[int, int]], unit_starts: list[int], code: str, sat: Any, block: str
) -> str | None:
    """#3642 (C8): `block` with every unit nested inside `sat` blanked out.

    Each nested span becomes spaces (newlines kept, so lines still count). When
    `sat`'s body was cut at the size cap (#10128), a unit that starts inside it
    and ends past it is nested too, and is blanked to the end of `block`. Under
    the cap such an overlap is the inner unit's end running long, so `sat` keeps
    its text.
    Returns None when nothing is nested, or when `block` cannot be anchored
    exactly in `code` at `sat`'s span (a slicer that rebuilt its block).
    """
    lo, hi = sat.get("start_idx"), sat.get("end_idx")
    if not isinstance(lo, int) or not isinstance(hi, int) or hi <= lo:
        return None
    raw = code[lo:hi]
    base = lo + len(raw) - len(raw.lstrip())
    if not code.startswith(block, base):
        return None
    cut = hi - lo >= _BODY_CUT_SPAN
    spans: list[tuple[int, int]] = []
    for ns, ne in units[bisect.bisect_left(unit_starts, lo) :]:
        if ns >= hi:
            break
        if (ne <= hi or (cut and ns > lo)) and (ns, ne) != (lo, hi):
            a, b = max(ns - base, 0), min(ne - base, len(block))
            if spans and a <= spans[-1][1]:
                spans[-1] = (spans[-1][0], max(spans[-1][1], b))
            elif a < b:
                spans.append((a, b))
    if not spans:
        return None
    parts: list[str] = []
    prev = 0
    for a, b in spans:
        parts.append(block[prev:a])
        parts.append(_NON_NEWLINE.sub(" ", block[a:b]))
        prev = b
    parts.append(block[prev:])
    return "".join(parts)


_NON_NEWLINE = re.compile(r"[^\n]")
# `HANDSHAKE_LOOKAHEAD_LIMIT`: a scope with no close in reach is cut here.
_BODY_CUT_SPAN = 50000

# #10124: the JS/TS module unit (`StructuralExtractor._js_module_text`).
_JS_MODULE_LANGS = ("javascript", "typescript")
_JS_WORD = r"[$" + ID_START + r"][$" + ID_CONTINUE + r"]{0,127}"
_JS_DECORATOR = re.compile(r"@" + _JS_WORD + r"(?:\." + _JS_WORD + r"){0,8}")
_JS_NAME_END = re.compile(r"[$)\]" + ID_CONTINUE + r"]")
_JS_CONSTRUCTOR = re.compile(r"(?<![.$" + ID_CONTINUE + r"])constructor[ \t]{0,8}\(")
_JS_DECLARE_BLOCK = re.compile(
    r"(?<![.$"
    + ID_CONTINUE
    + r"])declare[ \t]{1,8}(?:abstract[ \t]{1,8})?(?:class|namespace|module|global)\b[^{;]{0,200}\{"
)
_JS_SIGNATURE_MODIFIERS = frozenset(
    {"public", "private", "protected", "static", "abstract", "readonly", "override", "async", "get", "set"}
)
_JS_LAST_WORD = re.compile(r"[#$" + ID_CONTINUE + r"]{1,128}$")
# A `word (...) {` that is a statement or an expression, not a definition. An anonymous `function () {}` runs where
# it is written (an IIFE, a callback), so it stays module code.
_JS_NOT_A_DEFINITION = frozenset(
    {
        "if",
        "for",
        "while",
        "switch",
        "with",
        "catch",
        "function",
        "return",
        "typeof",
        "await",
        "async",
        "yield",
        "else",
        "do",
        "try",
        "void",
        "delete",
        "in",
        "of",
        "case",
        "throw",
        "new",
        "super",
    }
)
_JS_TYPE_SCAN = 300


def _js_decorator_ends(safe: str) -> dict[int, tuple[int, str, str]]:
    """#10124: end offset -> (start, leaf, qualifier) for each `@a.b` / `@a.b(...)` in the shielded JS/TS text."""
    pairs = template_holes._js_bracket_pairs(safe)
    ends: dict[int, tuple[int, str, str]] = {}
    for m in _JS_DECORATOR.finditer(safe):
        if m.start() and _JS_NAME_END.match(safe[m.start() - 1]):
            continue
        end = m.end()
        if safe[end : end + 1] == "(":
            end = pairs.get(end, end - 1) + 1
        qualifier, _, leaf = m.group(0)[1:].rpartition(".")
        ends[end] = (m.start(), leaf, qualifier)
    return ends


def _js_member_decorators(safe: str, ends: dict[int, tuple[int, str, str]], pos: int) -> list[tuple[str, str]]:
    """(leaf, qualifier), outermost first, of the decorators with only blank space between them and `pos`."""
    found: list[tuple[str, str]] = []
    while True:
        while pos > 0 and safe[pos - 1].isspace():
            pos -= 1
        if pos not in ends:
            return found[::-1]
        pos, leaf, qualifier = ends[pos]
        found.append((leaf, qualifier))


def _js_back(text: str, i: int) -> int:
    """The index of the last non-space character before `i` (bounded), else -1."""
    low = max(0, i - 200)
    i -= 1
    while i >= low and text[i].isspace():
        i -= 1
    return i if i >= low else -1


def _js_body_brace(safe: str, i: int, pairs: dict[int, int]) -> int | None:
    """The `{` opening the body after a parameter list closing before `i`, across a TS return type; else None."""
    end = min(len(safe), i + _JS_TYPE_SCAN)
    typed, last = False, ")"
    while i < end:
        ch = safe[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "{" and (not typed or last not in ":|&=<,"):
            return i if i in pairs else None
        if not typed:
            if ch != ":":
                return None
            typed = True
        elif ch in ";,)]}" or (ch == "=" and safe[i + 1 : i + 2] != ">"):
            return None
        if ch in "([{":
            if i not in pairs:
                return None
            i, last = pairs[i] + 1, "]"
            continue
        i, last = i + 1, ch
    return None


def _js_is_signature(safe: str, opener: int, closer: int) -> bool:
    """Is the bodiless `name(...)` at `opener` a signature: `abstract f()`, or a `f(): T` that starts a member?"""
    j = _js_back(safe, opener)
    word = _JS_LAST_WORD.search(safe[max(0, j - 128) : j + 1]) if j >= 0 else None
    if word is None or word.group(0) in _JS_NOT_A_DEFINITION:
        return False
    start = j + 1 - len(word.group(0))
    before = _js_back(safe, start)
    previous = _JS_LAST_WORD.search(safe[max(0, before - 32) : before + 1]) if before >= 0 else None
    if previous is not None and previous.group(0) == "abstract":
        return True
    if safe[closer + 1 : closer + 9].lstrip()[:1] != ":":
        return False
    # statement position: `c ? f() : g` and `case f():` are not
    if before < 0 or safe[before] in "{};,":
        return True
    if previous is not None and previous.group(0) in _JS_SIGNATURE_MODIFIERS:
        return True
    return (
        "\n" in safe[before:start]
        and safe[before] not in "?:=&|+-*/(<>!."
        and not (previous is not None and previous.group(0) == "case")
    )


def _js_definition_start(text: str, safe: str, opener: int) -> int | None:
    """Where the method or named function whose parameter list opens at `opener` starts; None for anything else."""
    j = _js_back(text, opener)
    if j < 0:
        return None
    if text[j] == ">":  # type parameters: `name<T>(`
        depth, low = 0, max(0, j - 200)
        while j >= low:
            depth += (text[j] == ">") - (text[j] == "<")
            if not depth:
                break
            j -= 1
        j = _js_back(text, j)
        if j < 0:
            return None
    if text[j] in "'\"" and safe[j] == " ":  # a quoted method name, blank in the shielded copy
        start = text.rfind(text[j], max(0, j - 200), j)
        return start if start >= 0 else None
    if safe[j] == "]":  # a computed method name
        start = safe.rfind("[", max(0, j - 200), j)
        return start if start >= 0 else None
    word = _JS_LAST_WORD.search(safe[max(0, j - 128) : j + 1])
    if word is None or word.group(0) in _JS_NOT_A_DEFINITION:
        return None
    start = j + 1 - len(word.group(0))
    before = _js_back(safe, start)
    if before >= 0 and (safe[before] == "." or safe[max(0, before - 6) : before + 1].endswith(("new", "extends"))):
        return None
    return start


# #5634: words in the global set above that are keywords in SOME languages but ordinary names in
# others -- a rust `fn def(..)` or go `func Class(..)` called by its name was dropped. Per language,
# the words that are NOT keywords there.
_C_FAMILY_NOT_KEYWORDS = frozenset(
    {"def", "function", "include", "require", "require_once", "include_once", "except", "finally", "import"}
)
_CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS: dict[str, frozenset[str]] = {
    "rust": frozenset(
        {"def", "function", "class", "using", "catch", "sizeof", "alignof", "decltype", "include", "require"}
        | {"require_once", "include_once", "except", "finally", "switch"}
    ),
    "go": frozenset(
        {"def", "function", "class", "using", "catch", "sizeof", "alignof", "decltype", "include", "require"}
        | {"require_once", "include_once", "except", "finally", "typeof"}
    ),
    # #6266: java has no `sizeof`; `filelump_t.sizeof()` is a static method call (mochadoom)
    "java": frozenset({"def", "function", "using", "sizeof", "alignof", "decltype", "include", "require", "typeof"}),
    # #6266: kotlin has no `sizeof` either; `filelump_t.sizeof()` is a companion-object call (kocoa). Only
    # `sizeof`: `require(..)` stays dropped, which keyword-rosetta's kotlin a.kt is locked against.
    "kotlin": frozenset({"sizeof"}),
    # #6454: `return` (Monad), `try`, `catch` and `finally` (Control.Exception) are ordinary functions in haskell
    # #10128: so is every other word of the global set that haskell does not reserve (`for`, `while`, `require`)
    "haskell": frozenset(
        {"return", "try", "catch", "finally", "except", "__except", "RpcExcept", "RpcFinally"}
        | {"for", "while", "switch", "sizeof", "typeof", "alignof", "decltype", "using", "await"}
        | {"require", "include", "def", "function", "require_once", "include_once"}
    ),
    # #6266: `def`, `function`, `include`, `require` ... are keywords of python / js / php / ruby, not of C or C++:
    # `Definition::def()` (doomsday), `gloom::include()` and a `function(..)` helper are ordinary callees; `d->import(f)`
    # (doomsday's `Impl::import`) too: a C++20 `import` declaration is never followed by `(`.
    "c": _C_FAMILY_NOT_KEYWORDS,
    "cpp": _C_FAMILY_NOT_KEYWORDS,
    # #10128: `[self class]`, `[x import]` are message sends; `class` is no Objective-C keyword in a selector.
    # The C++ keywords (`try`, `catch`, `using`, `decltype`) stay ignored: a `.mm` file is C++.
    "objective-c": frozenset({"class", "import", "include", "require", "function", "def", "await"}),
    # Zig `@import("std")` is a builtin invocation (C3); `import` is not a Zig keyword
    "zig": frozenset({"import"}),
    # Ruby `obj.class` (Object#class) and `require "x"` (Kernel#require) are method calls (C3)
    "ruby": frozenset({"class", "require"}),
    # MATLAB `class(x)` (built-in type query / legacy `@Class` constructor) and the non-MATLAB words in
    # `_CALLS_OUT_GLOBAL_IGNORE` (`classdef` is MATLAB's keyword, not `class`).
    "matlab": _C_FAMILY_NOT_KEYWORDS
    | frozenset({"class", "using", "sizeof", "typeof", "alignof", "decltype", "await"}),
}

# #5634: a rust macro invocation `name!(..)` is not a call of a function `name`. Its qualifier carries
# this prefix (`!`, or `!std` for `std::println!`) so the resolver never links it to a fn of that name.
_MACRO_QUALIFIER_PREFIX = "!"


_BLOCK_OPENER_WORD = re.compile(r"\b(?:namespace|extern)\b")


def _own_body_brace(block: str, brace: int) -> int:
    """#10128: the first `{` from `brace` on that is not a same-line `namespace` / `extern` opener's (#3772)."""
    start = 0
    while brace >= 0 and "(" not in block[start:brace] and _BLOCK_OPENER_WORD.search(block, start, brace):
        start = brace + 1
        brace = block.find("{", start)
    return brace


def _mark_macro_qualifier(lang_id: str, text: str, callee_end: int, qualifier: str) -> str:
    if lang_id == "rust" and text.startswith("!", callee_end):
        return _MACRO_QUALIFIER_PREFIX + qualifier
    return qualifier


# #3784: a C++ call written `ns::f()` has its `::` read as `.`, so it looks like a member call `x.f()`. The
# qualifier carries this prefix (`::fmt`, `::a.b`, `::` for a global `::f()`) so the resolver reaches free
# functions first. `x.f()` and `p->f()` stay unmarked. #8161 (R1): Rust too -- `Type::f()` / `m::f()` is a
# path, `x.f()` a method call on a value, and only the separator tells them apart.
_SCOPE_QUALIFIER_PREFIX = "::"
_SCOPE_QUALIFIER_LANGS = frozenset({"cpp", "rust"})


def _mark_scope_qualifier(lang_id: str, text: str, callee_pos: int, qualifier: str) -> str:
    if lang_id not in _SCOPE_QUALIFIER_LANGS or qualifier.startswith(_MACRO_QUALIFIER_PREFIX):
        return qualifier
    j = callee_pos
    while j > 0 and text[j - 1] in " \t\r\n":
        j -= 1
    if j < 2 or text[j - 2 : j] != _SCOPE_QUALIFIER_PREFIX:
        return qualifier
    if qualifier == "<expr>":
        if lang_id == "rust":
            return qualifier  # `Vec::<u8>::new`, `<T as Tr>::f`: a type the walk could not name
        k = j - 2
        while k > 0 and text[k - 1] in " \t\r\n":
            k -= 1
        # nothing before the `::`: the global scope; a template or call result stays unmarked
        return _SCOPE_QUALIFIER_PREFIX if k == 0 or not (text[k - 1].isalnum() or text[k - 1] in "_>)]") else qualifier
    return _SCOPE_QUALIFIER_PREFIX + qualifier


# #6266: a C++ constructor's initializer list names a base class (`: Base(a)`) or a data member (`: type(t)`).
# The detector cannot tell which, so a bare entry at the list's top level carries this qualifier; the resolver keeps
# the edge only when the name resolves to a class and drops it otherwise (a member is no call, even when a free
# function of the same name exists).


def _ctor_init_span(text: str) -> tuple[int, int] | None:
    """The `(start, end)` of a constructor's colon-initializer list in a unit's text, else None.

    The list is the text after a lone `:` that follows the parameter list's `)` and precedes the body's first `{`
    outside parentheses (a brace-initialised member ends the span early, so entries after it keep today's behaviour).
    """
    head = text
    depth = 0
    closed = False
    i = 0
    while i < len(head):
        ch = head[i]
        if ch == "{" and depth == 0:
            head = head[:i]  # the body; a `{` inside the parameter list (`= {}` default) is not it
            break
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            closed = closed or depth == 0
        elif ch == ":" and depth == 0 and closed:
            if head.startswith("::", i):
                i += 2
                continue
            end, parens = i + 1, 0
            # #10128: a `{` inside parentheses (`Base({..}),`, a lambda) is part of an entry, not the body.
            while end < len(head) and (parens > 0 or head[end] != "{"):
                parens += (head[end] == "(") - (head[end] == ")")
                end += 1
            return i + 1, end
        elif ch == ";" and depth == 0:
            return None
        i += 1
    return None


_NOT_A_MEMBER_DECL = re.compile(
    r"^(?:(?:using|typedef|friend|template|static_assert|namespace)\b|(?:class|struct|union|enum(?:[ \t]+class)?)[ \t]+\w+$)"
)
_ACCESS_LABEL = re.compile(r"\b(?:public|private|protected|signals|slots)[ \t\n]*:(?!:)")
_MEMBER_NAME = re.compile(r"(?<![A-Za-z_])([A-Za-z_]\w*+)[ \t\n]*+$")  # #3641: start at the name's first letter


def _cpp_data_member_names(body: str) -> frozenset[str]:
    """#6266: the names of the data members a C++ class body declares at its own brace depth (`T *Node = nullptr;`,
    `int a, b;`). A constructor's initializer entry with such a name initialises that member, not a base: no call.
    A member the scan cannot read (nested class definition, function-pointer declarator) is simply absent."""
    names: set[str] = set()
    buf: list[str] = []
    depth = 0
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth <= 0:
                break
            if depth == 1 and "(" in "".join(buf):
                buf = []  # a method body ended: its header is not a member declaration
        elif depth == 1:
            if ch != ";":
                buf.append(ch)
                continue
            stmt = _ACCESS_LABEL.sub(" ", "".join(buf)).strip()
            buf = []
            if not stmt or "(" in stmt or _NOT_A_MEMBER_DECL.match(stmt):
                continue
            while True:
                stmt, hits = re.subn(r"<[^<>]*>", "", stmt)
                if not hits:
                    break
            for n, piece in enumerate(stmt.split(",")):
                decl = re.split(r"=|\[|(?<!:):(?!:)", piece, maxsplit=1)[0]
                found = _MEMBER_NAME.search(decl)
                # the first declarator carries the type; later ones (`int a, b`) are the bare name
                if found and (n or len(decl.split()) > 1 or "*" in decl or "&" in decl):
                    names.add(found.group(1))
    return frozenset(names)


def _solidity_ctor_header_span(text: str) -> tuple[int, int] | None:
    """#10707: the `(start, end)` of a Solidity constructor's header after its parameter list: modifier and base-constructor
    entries (`constructor(uint a) public Base(a) Mod {`), up to the body's `{`. Scanned by hand, linear."""
    i = text.find("constructor")
    if i < 0:
        return None
    i = text.find("(", i)
    depth = 0
    while 0 <= i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    else:
        return None
    start = i + 1
    end = start
    parens = 0
    while end < len(text) and (parens > 0 or text[end] not in "{;"):
        parens += (text[end] == "(") - (text[end] == ")")
        end += 1
    return start, end


_SOLIDITY_BASE_LIST = re.compile(r"(?:^|\n)[ \t]*+(?:abstract[ \t]++)?contract[ \t]++\w++[ \t\n]++is\b")


def _solidity_base_list_spans(text: str) -> list[tuple[int, int]]:
    """#10707: the `(start, end)` of each `contract C is A, B(1) {` base list, from after `is` to the body's `{`."""
    spans: list[tuple[int, int]] = []
    for m in _SOLIDITY_BASE_LIST.finditer(text):
        end, parens = m.end(), 0
        while end < len(text) and (parens > 0 or text[end] not in "{;"):
            parens += (text[end] == "(") - (text[end] == ")")
            end += 1
        spans.append((m.end(), end))
    return spans


def _in_init_list_head(text: str, span: tuple[int, int] | None, pos: int) -> bool:
    """True when `pos` is an initializer-list entry's own name: inside the span and outside any parenthesis."""
    if span is None or not span[0] <= pos < span[1]:
        return False
    chunk = text[span[0] : pos]
    return chunk.count("(") == chunk.count(")")


def _default_arg_spans(text: str) -> list[tuple[int, int]]:
    """#6266: the `(start, end)` of each default-argument expression in a C++ unit's parameter list.

    `ActionItem(const String &label = "", RefArg<Action> action = RefArg<Action>())` evaluates `RefArg<Action>()` at
    the caller, not in the unit, so the unit makes no such call. The list is the first `(...)` that does not follow
    `operator`; a default runs from its top-level `=` to the next top-level `,` or the closing `)`.
    """
    open_at = text.find("(")
    while open_at > 0 and text[:open_at].rstrip().endswith("operator"):
        open_at = text.find("(", text.find(")", open_at) + 1)
    if open_at < 0:
        return []
    spans: list[tuple[int, int]] = []
    depth = 0
    angle = 0
    start = -1
    for i in range(open_at, min(len(text), open_at + _HEADER_SCAN_MAX)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                if start >= 0:
                    spans.append((start, i))
                return spans
        elif depth == 1 and start < 0:
            if ch == "<":
                angle += 1
            elif ch == ">" and text[i - 1] != "-":
                angle = max(angle - 1, 0)
            elif ch == "=" and not angle and text[i - 1] not in "=!<>" and text[i + 1 : i + 2] != "=":
                start = i
        elif depth == 1 and ch == "," and start >= 0 and not angle:
            spans.append((start, i))
            start = -1
        elif depth == 1 and start >= 0 and ch == "<":
            angle += 1
        elif depth == 1 and start >= 0 and ch == ">" and angle:
            angle -= 1
        elif ch == ";" and depth == 0:
            return spans
    return spans


# #3641: languages whose keywords are legal member names (`p.catch(f)`, `$q->unless(...)`), with the
# separators that write one. An ignored name right after a separator is a call (contract C2). Never
# `.` for PHP/Perl: there it joins strings.
_KEYWORD_MEMBER_SEPARATORS: dict[str, tuple[str, ...]] = {
    "javascript": (".",),
    "typescript": (".",),
    "python": (".",),
    "zig": (".",),
    "php": ("->", "::"),
    "perl": ("->", "::"),
    # #10126: `.` also ends `?.`, `!.` and groovy's spread-dot `*.`
    "swift": (".",),
    "scala": (".",),
    "groovy": (".",),
    "dart": (".",),
    "lua": (".", ":"),
    # #10123: `.` also ends ruby's and crystal's `&.`
    "ruby": (".", "::"),
    "crystal": (".", "::"),
    "powershell": (".", "::"),
}
# #10123: the separator must touch the name. In powershell `-Path .` can end the line before an `if`.
_ADJACENT_MEMBER_LANGS = frozenset({"powershell"})
# #10126: the reserved words a language never allows as a member name. A language not listed allows
# every word (swift's after-a-dot rule, SE-0071).
_NEVER_MEMBER_WORDS: dict[str, frozenset[str]] = {
    # Python's hard keywords, so `from . import (a)` stays an import
    "python": frozenset(kwlist),
    # Dart's reserved words; built-in and contextual ones (`when`, `import`, `await`) are member names
    "dart": frozenset(
        "assert break case catch class const continue default do else enum extends false final finally for if "  # noqa: SIM905
        "in is new null rethrow return super switch this throw true try var void while with".split()
    ),
    # Scala 2's reserved words plus Scala 3's `enum`, `export`, `given` and `then`
    "scala": frozenset(
        "abstract case catch class def do else enum export extends false final finally for forSome given if "  # noqa: SIM905
        "implicit import lazy macro match new null object override package private protected return sealed "
        "super then this throw trait try true type val var while with yield".split()
    ),
    "lua": frozenset(
        "and break do else elseif end false for function goto if in local nil not or repeat return then true "  # noqa: SIM905
        "until while".split()
    ),
    # Groovy allows keywords after a dot; `outer.super(..)` / `x.this(..)` are constructor forms, not members
    "groovy": frozenset({"super", "this"}),
    # crystal's cast `x.as(T)` is a compiler pseudo-method that cannot be defined
    "crystal": frozenset({"as"}),
}


def _is_member_name(text: str, pos: int, lang: str) -> bool:
    """Whether the ignored name starting at `pos` is written as a member of something.

    A reserved word in `_NEVER_MEMBER_WORDS` never is one. A second dot before the separator is a
    spread, a range or lua's concatenation (`...await (x)`), not a member access; in dart two dots
    are a cascade and only three are the spread. Lua's `::label::` is not its method `:`.
    """
    never = _NEVER_MEMBER_WORDS.get(lang)
    if never:
        word_end = pos
        while word_end < len(text) and word_end - pos < 16 and (text[word_end].isalnum() or text[word_end] == "_"):
            word_end += 1
        if text[pos:word_end] in never:
            return False
    j = pos
    while lang not in _ADJACENT_MEMBER_LANGS and j > 0 and text[j - 1] in " \t\r\n" and pos - j < 80:
        j -= 1
    for sep in _KEYWORD_MEMBER_SEPARATORS[lang]:
        if j >= len(sep) and text.startswith(sep, j - len(sep)):
            if sep == ".":
                if lang == "crystal" and _is_metaclass_type(text, j - 1, pos):
                    return False
                dots = 3 if lang == "dart" else 2
                return j < dots or text[j - dots : j] != "." * dots
            return sep != ":" or not text.startswith("::", j - 2)
    return False


def _is_metaclass_type(text: str, dot: int, pos: int) -> bool:
    """Whether crystal's `.class` at `pos` hangs off a constant, as in the type `Exception.class` (#10123)."""
    if not text.startswith("class", pos) or text[pos + 5 : pos + 6].isalnum() or text[pos + 5 : pos + 6] == "_":
        return False
    start = dot
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    return text[start : start + 1].isupper()


def _is_member_only_name(callee: str, own_ignore: frozenset[str], lang: str, fold: bool) -> bool:
    """Whether `callee` is an ignored name that is still a call when written as a member (#3641).

    `fold` is for a case-insensitive language (#10123), whose own ignore set is authored lowercase.
    The global set stays exact, as the final filter reads it.
    """
    if lang not in _KEYWORD_MEMBER_SEPARATORS:
        return False
    if callee in _CALLS_OUT_GLOBAL_IGNORE and callee not in _CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS.get(lang, ()):
        return True
    return (callee.casefold() if fold else callee) in own_ignore


# #3641: JS/TS words that are an operator between two operands, so the `(` after them calls nothing,
# and the `#` of a private name, which sits between the member separator and the name.
_OPERATOR_WORD_LANGS = frozenset({"javascript", "typescript"})
_JS_WORD_CHARS = ID_CONTINUE + "$"
_JS_NAME = f"#?[{ID_START}$][{_JS_WORD_CHARS}]*"
_FOR_HEAD_OPEN_RE = re.compile(rf"(?<![{_JS_WORD_CHARS}.])for(?:\s+await)?\s*\Z")
# Exactly one binding or assignment target before `of`; `\0` stands for a bracketed group.
_FOR_OF_LEFT_RE = re.compile(
    rf"\s*(?:(?:await\s+)?using\s+|(?:var|let|const)(?![{_JS_WORD_CHARS}])\s*)?"
    rf"(?:(?!(?:new|void|typeof|delete|await|yield)(?![{_JS_WORD_CHARS}])){_JS_NAME}|\0)"
    rf"(?:\s*(?:\.\s*{_JS_NAME}|\0))*\s*(?:!\s*)?"
)


def _is_for_of_operator(text: str, pos: int) -> bool:
    """Whether the `of` at `pos` is the operator of a `for (x of ...)` head. Looks back 500 characters."""
    depth = 0
    left: list[str] = []
    for i in range(pos - 1, max(-1, pos - 501), -1):
        char = text[i]
        if char in ")]}":
            if not depth:
                left.append("\0")
            depth += 1
        elif char in "([{":
            if depth:
                depth -= 1
                continue
            if char != "(" or not _FOR_HEAD_OPEN_RE.search(text, max(0, i - 40), i):
                return False
            return bool(_FOR_OF_LEFT_RE.fullmatch("".join(reversed(left))))
        elif not depth:
            left.append(char)
    return False


# #10710: Java, Apex and Groovy write a method's type arguments before its name (`Util.<String>id(x)`)
_TYPE_ARG_PUNCTUATION = frozenset(" \t\r\n,.?[]&_$")


def _leading_type_args_start(text: str, pos: int) -> int:
    """Index of the `<` of a `.<..>` / `::<..>` type-argument list ending just before `pos`, else `pos`."""
    j = pos
    while j > 0 and text[j - 1] in " \t\r\n" and pos - j < 80:
        j -= 1
    if not j or text[j - 1] != ">":
        return pos
    depth = 0
    for i in range(j - 1, max(-1, j - 201), -1):
        ch = text[i]
        if ch == ">":
            depth += 1
        elif ch == "<":
            depth -= 1
            if not depth:
                return i if text[max(0, i - 80) : i].rstrip().endswith((".", "::")) else pos
        elif not (ch.isalnum() or ch in _TYPE_ARG_PUNCTUATION):
            break
    return pos


def _member_start(text: str, pos: int, lang: str) -> int:
    """Where the member access to the name at `pos` starts: before the `#` of a private name, or before the type
    arguments written between the receiver's dot and a Java method name."""
    if lang in JAVA_MODULE_LANGS:
        return _leading_type_args_start(text, pos)
    if lang in _OPERATOR_WORD_LANGS and pos > 0 and text[pos - 1] == "#" and _is_member_name(text, pos - 1, lang):
        return pos - 1
    return pos


def _is_operator_word(text: str, pos: int, callee: str, lang: str) -> bool:
    """Whether a JS/TS `in`, `instanceof` or for-head `of` at `pos` was read as a callee.

    `of` is also an ordinary function name, so only the for-head operator is one.
    """
    if lang not in _OPERATOR_WORD_LANGS or callee not in ("in", "instanceof", "of"):
        return False
    if _is_member_name(text, _member_start(text, pos, lang), lang):
        return False
    return callee != "of" or _is_for_of_operator(text, pos)


_CALLS_OUT_GLOBAL_IGNORE = frozenset(
    {
        "if",
        "for",
        "while",
        "switch",
        "catch",
        "return",
        "sizeof",
        "typeof",
        "alignof",
        "decltype",
        "using",
        # #3645: no `throw` -- a keyword in C++/Java/JS, but go's runtime `throw("...")`,
        # matlab and haskell call a real function. It lives in each keyword language's own set.
        "await",
        "import",
        "require",
        "include",
        "def",
        "function",
        "class",
        "require_once",
        "include_once",
        "try",
        "except",
        "finally",
        # #6266: the MSVC structured-exception clause `__except (filter) {`, a keyword of C and C++.
        "__except",
        # #6266: the Windows RPC macros that expand to it, `RpcExcept(1) {` / `RpcFinally {` (eternity i_midirpc.cpp).
        "RpcExcept",
        "RpcFinally",
    }
)

_ASSEMBLY_DATA_DIRECTIVE_RE = re.compile(
    r"^[A-Za-z_?@.][A-Za-z0-9_.$?@]*[ \t]*:[ \t\n]{0,80}"
    r"(?:equ|db|dw|dd|dq|dt|do|resb|resw|resd|resq|rest|reso|times"
    r"|\.byte|\.asciz|\.ascii|\.string|\.word|\.short|\.long|\.quad|\.octa"
    r"|\.double|\.float|\.space|\.skip|\.zero|\.fill|\.set|\.equ)\b",
    re.IGNORECASE,
)

# #1973: matches a Dockerfile heredoc opener (`RUN <<EOF`, `RUN --mount=... <<-EOT`)
# at the end of a line, capturing the terminator word so
# _mode_a_args_window_end can recognize the matching closing line and skip
# the whole heredoc body as part of one instruction's own statement span
# (never counted as unrelated later content). The terminator capture is
# bounded to 61 chars and the whole match is applied to one already-sliced
# physical line (never unbounded input), so this stays a fixed-cost check.
# #3520: languages whose identifiers may carry the national characters `@` and `#`
# (and `$`, which every language's name charset already keeps).
_NATIONAL_CHARACTER_LANGUAGES = frozenset({"pli", "hlasm", "jcl", "csd", "rexx", "bms"})

_DOCKERFILE_HEREDOC_OPENER_RE = re.compile(r"<<-?[ \t]*(?:['\"]?)([A-Za-z_][A-Za-z0-9_]{0,60})(?:['\"]?)[ \t]*$")

# #2863: matches a COBOL `ENTRY` statement at the start of a physical line,
# tolerating the fixed-format sequence area (cols 1-6) and indicator column
# (col 7) the same way cobol's own `func_start`/`class_start` patterns do.
# A paragraph's alternate entry point is declared by an `ENTRY 'NAME' USING
# ...` statement on the line(s) AFTER the paragraph label -- the label is
# terminated by its own period, so the declaration is a separate statement --
# and this is what lets _mode_a_args_window_end reach it without reaching
# anything else. Deliberately anchored to the line's first token: a `CALL
# ... USING` (an invocation, which passes arguments rather than declaring
# them) can never match, which is the distinction the window exists to keep.
_COBOL_ENTRY_STATEMENT_RE = re.compile(r"^(?:[0-9a-zA-Z \t]{6}[ \-]?)?[ \t]*ENTRY\b", re.IGNORECASE)


# #9200: the `).` that ends an Erlang module attribute (`1.0).` inside a default does not match early)
_ERLANG_ATTRIBUTE_END = re.compile(r"\)[ \t\r\n]*\.(?=\s|$)")


def _resolve_class_start_match(match: re.Match, groups_count: int) -> tuple[int | None, str, list[str]]:
    """Given a `class_start` regex match and its pattern's total capture-group
    count, return `(name_group_idx, name, inheritance)`.

    `class_start` regexes vary in capture-group shape across the languages in
    `_CLASS_START_NAMED_EXTRACTION_LANGS` -- most have a mandatory group 1
    (the name) and an optional group 2 (a single inheritance parent), but
    Fortran/Lua/ABAP-shaped patterns use alternation where the name lands in
    EITHER group 1 or group 2 depending on which branch fired, and some
    languages capture no name at all (pure occurrence-counting rules, e.g.
    C -- see the frozenset's own comment). `name_group_idx` is `None`
    in that last case; callers should fall back to `match.start(0)` for the
    anchor position and `"Anonymous_Class"` for the name.

    Factored out (rather than left inline in `splice()`) so
    `tests/tools/class_start_diff.py` -- the offline triage tool for
    extending the allowlist to more languages (#1295) -- can preview exactly
    what a language's own `class_start` rule would name, using the identical
    algorithm the live pipeline uses, with no risk of the two drifting apart.
    """
    if groups_count >= 1 and match.group(1):
        name_group_idx: int | None = 1
    elif groups_count >= 2 and match.group(2):
        name_group_idx = 2
    else:
        name_group_idx = None

    name = match.group(name_group_idx) if name_group_idx else "Anonymous_Class"
    inheritance = [match.group(2)] if name_group_idx == 1 and groups_count >= 2 and match.group(2) else []
    return name_group_idx, name, inheritance


# #8161 (R1): a Rust `impl` block's header at a line start (`impl X {`, `impl<T> Tr for X<T> where .. {`,
# `unsafe impl Send for X {}`). The block is no type declaration (no class row), but it OWNS the methods inside.
_RUST_IMPL_HEADER = re.compile(r"(?m)^[ \t]*(?:unsafe[ \t]+)?(?:default[ \t]+)?impl\b")
# #11125: an Objective-C `@implementation Name` (or a category's `@implementation Name (Cat)`) body is no class row
# (class_start counts the `@interface` declaration only), but its methods are still owned by Name, up to its `@end`
_OBJC_IMPL_HEADER = re.compile(r"(?m)^[ \t]*@[ \t]*implementation[ \t\r\n]+([" + ID_START + "][" + ID_CONTINUE + "]*)")
_OBJC_END = re.compile(r"(?m)^[ \t]*@end\b")
_RUST_PATH_LEAF = re.compile(r"(?:[A-Za-z_]\w*[ \t]*::[ \t]*)*([A-Za-z_]\w*)")
_RUST_TYPE_PREFIX = re.compile(r"^(?:[ \t\n]*(?:&|\*|'[A-Za-z_]\w*|\bmut\b|\bconst\b|\bdyn\b|!))*[ \t\n]*")


def _rust_header_end(text: str, pos: int, limit: int) -> tuple[int, str] | None:
    """#8161 (R1/R2): the first `{` or `;` at bracket depth 0 from `pos` (`(`, `[` and `<`, an arrow's `>`
    excepted), with which one it is; None when neither comes before `limit`. `struct X([u8; 4]);` ends at
    its last `;`, `impl<F: Fn() -> u8> T for F {` opens at its `{`."""
    depth = 0
    i = pos
    while i < limit:
        ch = text[i]
        if ch in "([<":
            depth += 1
        elif ch in ")]" or (ch == ">" and text[i - 1 : i] != "-"):
            depth = max(depth - 1, 0)
        elif depth == 0 and ch in "{;":
            return i, ch
        i += 1
    return None


def _split_rust_generics(head: str) -> tuple[list[str], str]:
    """`<T: A, 'a, const N: usize> rest` -> (['T', 'N'], 'rest'); a head without `<` -> ([], head)."""
    head = head.lstrip()
    if not head.startswith("<"):
        return [], head
    depth, params, cur = 0, [], ""
    for i, ch in enumerate(head):
        if ch == "<":
            depth += 1
            if depth == 1:
                continue
        elif ch == ">" and head[i - 1 : i] != "-":
            depth -= 1
            if depth == 0:
                params.append(cur)
                names = [re.sub(r"^\s*const\s+", "", p).strip().split(":")[0].strip() for p in params]
                return [n for n in names if n and not n.startswith("'")], head[i + 1 :]
        if depth == 1 and ch == ",":
            params.append(cur)
            cur = ""
        elif depth >= 1:
            cur += ch
    return [], head


def _rust_top_level_word(text: str, word: str) -> int:
    """The offset of `word` (a whole word) at `<>`/`()` depth 0 in `text`, else -1. A higher-ranked
    `for<'a>` is no `impl .. for` separator."""
    depth = 0
    for m in re.finditer(r"[<>()\[\]]|\b" + word + r"\b", text):
        tok = m.group(0)
        if tok in "<([":
            depth += 1
        elif tok in ">)]":
            if not (tok == ">" and text[m.start() - 1 : m.start()] == "-"):
                depth = max(depth - 1, 0)
        elif depth == 0 and not (word == "for" and text[m.end() :].lstrip().startswith("<")):
            return m.start()
    return -1


def _rust_type_leaf(text: str) -> str | None:
    """The type a Rust type expression names, leaf form: `&'a mut a::Foo<T>` -> `Foo`; `[T]` / `(A, B)` -> None."""
    rest = _RUST_TYPE_PREFIX.sub("", text, count=1)
    m = _RUST_PATH_LEAF.match(rest)
    return m.group(1) if m else None


def _rust_impl_owner(header: str) -> tuple[str, str | None] | None:
    """#8161 (R1): (owner, trait) of an `impl` header's text after the keyword, up to its `{`.

    `impl X` -> (X, None); `impl Tr for X` -> (X, Tr). A blanket impl (`impl<T: B> Tr for T`, the type one of
    the impl's own generic parameters) or a type with no name (`[T]`, a tuple) is owned by the trait."""
    params, rest = _split_rust_generics(header)
    where = _rust_top_level_word(rest, "where")
    if where >= 0:
        rest = rest[:where]
    sep = _rust_top_level_word(rest, "for")
    trait = _rust_type_leaf(rest[:sep]) if sep >= 0 else None
    ty = _rust_type_leaf(rest[sep + 3 :] if sep >= 0 else rest)
    if ty is None or ty in params:
        ty = trait
    return (ty, trait) if ty else None


# TS/JS's own real modifier keywords -- when func_start's modifier-prefixed branch
# captures one of these BARE (as if it were the method's own name, immediately
# followed by a real parameter list) it means the branch mistook the modifier for
# the name because nothing else followed it (an anonymous returned closure like
# `async () => { ... }`), not that a method is genuinely named e.g. "async". See
# the #2278 fallback guard in _slice_by_braces for the confirmed real case.
_TS_JS_RESERVED_MODIFIER_KEYWORDS = frozenset(
    {"async", "static", "public", "private", "protected", "abstract", "readonly", "override", "get", "set"}
)

# #3760: a quoted method key after a modifier (`async "array-objects"() {}`, a
# benchmark/test-table idiom). The brace-safe stream blanks the whole literal,
# quotes included, so func_start sees `async                 () {` and captures
# the MODIFIER as the name. Read the literal back from the raw code: it sits
# between the captured keyword and the parameter list (an optional generic list
# in between). Bounded throughout; a key is one line.
_TS_JS_QUOTED_METHOD_KEY = re.compile(r"""[ \t]*+(["'])([^"'\\\r\n]{1,200})\1[ \t]*(?:<[^<>\r\n]{0,200}>[ \t]*)?\(""")


def _ts_js_quoted_method_name(code: str, match: "re.Match[str]") -> str | None:
    """The quoted key (quotes kept, as groovy's quoted names are) when func_start
    captured a modifier keyword standing in front of one; None otherwise. A
    method genuinely named `get`/`async` (`get() {}`) has no literal there and
    keeps its name."""
    # typescript's func_start captures the name in a group; javascript's match
    # has none and simply ends at the name
    group = match.lastindex or 0
    words = match.group(group).split()
    if not words or words[-1] not in _TS_JS_RESERVED_MODIFIER_KEYWORDS:
        return None
    key = _TS_JS_QUOTED_METHOD_KEY.match(code, match.end(group))
    return f"{key.group(1)}{key.group(2)}{key.group(1)}" if key else None


# #3757/#3758/#3759: what a TS/JS definition IS, which decides what can call it.
# Only a declaration binds a name a bare call can reach (`function f`, `const f =`,
# `let`/`var`, `class`); a method shorthand (`f() {}` in an object literal), an
# object property (`f: () => ...`) or a member assignment (`x.f = () => ...`) is
# reached only through its object, and a bodyless signature (an interface member,
# an `abstract` method, an overload) is never code that runs. Recorded as
# `def_shape` so the call resolver can tell them apart; every other language
# leaves it unset (unknown, treated as before).
_TS_JS_BINDING_KEYWORD = re.compile(r"\b(?:function|const|let|var|class)\b")


def _ts_js_def_shape(code: str, match: "re.Match[str]", bodyless: bool) -> str:
    """`signature`, `binding` or `member` for a typescript/javascript func_start match."""
    if bodyless:
        return "signature"
    name_end = match.end(match.lastindex or 0)
    decl = code[code.rfind("\n", 0, name_end) + 1 : name_end]
    # only the statement the name belongs to: `const o = { f() {` is a member
    segment = decl[max(decl.rfind(c) for c in "{;,(") + 1 :]
    return "binding" if _TS_JS_BINDING_KEYWORD.search(segment) else "member"


# #10124 (CALL-JS-028): a member of a locally bound object (`const api = { run() {} }`, `api.run = () => 1`) also
# records the object: `member:api`, or `member=>api` for an arrow, whose `this` is not the object. The resolver then
# links `api.run()` in that file. Any doubt about what the name is bound to records no object (plain `member`).
_TS_JS_IDENT = re.compile(r"(?<![\w$])[A-Za-z_$][\w$]*")
_TS_JS_LITERAL_DECL = re.compile(r"(?<![.\w$])(?:const|let|var)[ \t]+([A-Za-z_$][\w$]*)\s*(?::[^=;(){}]{0,200})?=\s*\{")
_TS_JS_DEFAULT_LITERAL = re.compile(r"(?<![.\w$])export[ \t]{1,40}default\s{0,40}\{")
_TS_JS_DECL_BEFORE = re.compile(r"(?<![.\w$])(?:const|let|var|function|class)\s+(?:\*\s*)?$")
_TS_JS_PATTERN_BEFORE = re.compile(r"(?<![.\w$])(?:import|const|let|var)(?![\w$])[^;=]*$")
_TS_JS_REBINDS = re.compile(r"\s*+(?:(?:[-+*/%&|^]|\*\*|\|\||&&|\?\?|<<|>>>?)?=(?!=)|=>|\+\+|--)")
_TS_JS_MEMBER_KEY_BEFORE = re.compile(r"[{,]\s*(?:async\s+)?(?:\*\s*)?$")
_TS_JS_ASSIGNED_TO = re.compile(r"(?<![.\w$])([A-Za-z_$][\w$]*)\s*\.\s*$")
_TS_JS_PARAMS_FOLLOW = re.compile(r"\s{0,100}(?::[^{};=()]{0,200})?(?:=>|\{)")
_TS_JS_CONTROL_BEFORE = re.compile(r"(?<![.\w$])(?:if|while|for|switch)\s*$")
_TS_JS_ARROW_VALUE = re.compile(r"\s*+[:=](?!\s*(?:async\s+)?function(?![\w$]))")


_FORTRAN_INTERFACE_OPEN_RE = re.compile(r"^[ \t]*(?:ABSTRACT[ \t]+)?INTERFACE\b(?![ \t]*=)", re.I | re.M)
_FORTRAN_INTERFACE_CLOSE_RE = re.compile(r"^[ \t]*END[ \t]*INTERFACE\b", re.I | re.M)


def _fortran_interface_spans(safe: str) -> list[tuple[int, int]]:
    """#11125: (start, end) offsets of every top-level `interface ... end interface` block of a Fortran stream.

    Linear: one pass over the opener/closer line matches in file order, with a depth counter (an interface body
    may hold its own interface block). An unclosed block runs to the end of the segment."""
    events = [(m.start(), 1) for m in _FORTRAN_INTERFACE_OPEN_RE.finditer(safe)]
    events += [(m.start(), -1) for m in _FORTRAN_INTERFACE_CLOSE_RE.finditer(safe)]
    events.sort()
    spans: list[tuple[int, int]] = []
    depth = 0
    open_at = 0
    for at, step in events:
        if step == 1:
            if depth == 0:
                open_at = at
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                spans.append((open_at, at))
    if depth:
        spans.append((open_at, len(safe)))
    return spans


class _TsJsObjectOwners:
    """The object each member of one file belongs to. Built once per file, in linear passes."""

    def __init__(self, safe: str) -> None:
        self.safe = safe
        self.literals = {m.end() - 1: m.group(1) for m in _TS_JS_LITERAL_DECL.finditer(safe)}
        # #11127: `export default { make() {} }` is the object a default import stands for, named `default`
        self.default_literals = {m.end() - 1 for m in _TS_JS_DEFAULT_LITERAL.finditer(safe)}
        self.literals.update(dict.fromkeys(self.default_literals, "default"))
        self.braces: list[int] = []  # every brace position, and the innermost `{` open after it
        self.open_after: list[int] = []
        self.closes: dict[int, int] = {}
        params: list[tuple[int, int]] = []
        stack: list[int] = []
        parens: list[int] = []
        for m in re.finditer(r"[{}()]", safe):
            ch, at = m.group(), m.start()
            if ch == "(":
                parens.append(at)
            elif ch == ")":
                if parens:
                    start = parens.pop()
                    if _TS_JS_PARAMS_FOLLOW.match(safe, at + 1) and not _TS_JS_CONTROL_BEFORE.search(
                        safe, max(0, start - 16), start
                    ):
                        params.append((start, at))
            else:
                if ch == "{":
                    stack.append(at)
                elif stack:
                    self.closes[stack.pop()] = at
                self.braces.append(at)
                self.open_after.append(stack[-1] if stack else -1)
        self.params: list[tuple[int, int]] = []  # outermost parameter lists, in order, disjoint
        for start, end in sorted(params):
            if not self.params or start > self.params[-1][1]:
                self.params.append((start, end))
        self.words: dict[str, list[int]] = {}
        for m in _TS_JS_IDENT.finditer(safe):
            self.words.setdefault(m.group(), []).append(m.start())
        self.sound: dict[str, bool] = {}
        self.spread: dict[int, bool] = {}  # per literal: read once, however many members it has

    def _enclosing(self, at: int) -> int:
        i = bisect.bisect_left(self.braces, at) - 1
        return self.open_after[i] if i >= 0 else -1

    def _bound_once(self, name: str) -> bool:
        """One declaration, never rebound, shadowed or used outside the block that declares it."""
        if name not in self.sound:
            self.sound[name] = self._check(name)
        return self.sound[name]

    def _check(self, name: str) -> bool:
        safe = self.safe
        declared: list[int] = []
        uses: list[int] = []
        for at in self.words.get(name, ()):
            end = at + len(name)
            head = safe[max(0, at - 200) : at]
            if head.rstrip().endswith(".") and not head.rstrip().endswith("..."):
                continue  # a property of something else
            uses.append(at)
            if _TS_JS_DECL_BEFORE.search(head):
                declared.append(at)
                continue
            after = safe[end : end + 8].lstrip()[:1]
            if _TS_JS_REBINDS.match(safe, end):
                return False
            if after not in (".", "(") and _TS_JS_PATTERN_BEFORE.search(head):
                return False  # destructured or imported under this name
            i = bisect.bisect_right(self.params, (at, len(safe))) - 1
            listed = i >= 0 and at < self.params[i][1] and after in (",", ")", "]", "}", ":", "=", "?")
            if listed and head.rstrip()[-1:] in ("(", ",", "{", "[", ":", "."):
                return False  # a parameter of the same name
        if len(declared) != 1:
            return False
        block = self._enclosing(declared[0])
        if block < 0:
            return True
        close = self.closes.get(block, len(safe))
        return all(block < at < close for at in uses)

    def shape(self, name_start: int, name_end: int) -> str:
        """`member:obj`, `member=>obj` (an arrow), or plain `member` when the object is unknown."""
        safe = self.safe
        head_start = max(0, name_start - 200)
        owner = None
        brace = -1
        assigned = _TS_JS_ASSIGNED_TO.search(safe, head_start, name_start)
        if assigned:
            if safe[name_end : name_end + 8].lstrip().startswith("="):
                owner = assigned.group(1)
        elif _TS_JS_MEMBER_KEY_BEFORE.search(safe, head_start, name_start):
            brace = self._enclosing(name_start)
            owner = self.literals.get(brace)
            if owner and brace not in self.spread:
                self.spread[brace] = "..." in _depth_zero(safe[brace + 1 : self.closes.get(brace, brace + 1)])
            if owner and self.spread[brace]:
                owner = None  # a spread may replace the member
        # `default` is a keyword no file can rebind, so the export's own literal needs no binding check
        if not owner or (brace not in self.default_literals and not self._bound_once(owner)):
            return "member"
        return f"member=>{owner}" if _TS_JS_ARROW_VALUE.match(safe, name_end) else f"member:{owner}"


def _depth_zero(body: str) -> str:
    """`body` without anything nested in brackets."""
    depth = 0
    kept: list[str] = []
    for ch in body:
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
        elif not depth:
            kept.append(ch)
    return "".join(kept)


# #3641: a class method named like a statement keyword (`if(a) {}`, `switch(a) {}`).
# The javascript/typescript func_start rules exclude these names because a
# statement has the same text; only the enclosing brace tells them apart, and no
# statement sits directly in a class body. Anything unclear is not a method.
# #10124: typescript also writes them as bodyless signatures (`if(a): void;`) in a
# class, interface or type literal; the slicer shapes those `signature`.
_TS_JS_KEYWORD_METHOD = re.compile(
    r"(?:^|(?<=[{};,]))[ \t]*"
    r"(?:@[A-Za-z_$][\w$.]*(?:\([^()\n]{0,200}\))?[ \t]+){0,5}"
    r"(?:(?:static|async|get|set|public|private|protected|override|abstract)[ \t]+){0,5}(?:\*[ \t]*)?"
    r"(if|for|while|switch|catch|return|throw|new|typeof|function|with|await|yield|void|class|interface|enum|type)"
    r"(?=[ \t]*(?:\?[ \t]*)?[(<])",
    re.MULTILINE,
)
_TS_JS_CLASS_WORD = re.compile(r"(?<![.\w$])class(?=[ \t\r\n]*[{<]|[ \t\r\n]+[A-Za-z_$])")
_TS_JS_HEADER_BOUND = 2000  # characters of a class or interface header read for its body `{`
_TS_JS_PARAMS_BOUND = 4000  # characters of a parameter list
_TS_JS_GENERICS = re.compile(r"[ \t]*+<(?:[^<>(){};]|<[^<>(){};]{0,100}>){0,200}>")
_TS_JS_RETURN_TYPE = re.compile(r"\s{0,100}(?::(?:[^{};=]|=>){0,200})?\{")
# #10124: what precedes a `{` that opens an object literal (an expression), not a block
_TS_JS_LITERAL_OPENER = re.compile(r"(?:[=(,\[?]|\b(?:return|default|yield|await))[ \t\r\n]*$")
_TS_JS_CASE_LABEL = re.compile(r"[ \t\r\n]*+(?:case\b|default[ \t]*+:)")
_JS_METHOD_BODY = re.compile(r"\s{0,100}\{")
_TS_INTERFACE_WORD = re.compile(r"(?<![.\w$])interface(?=[ \t\r\n]+[A-Za-z_$])")
_TS_RETURN_COLON = re.compile(r"\s{0,100}:")
_TS_CLOSED_THEN_SEMI = re.compile(r"\}\s{0,100};")
_TS_SIGNATURE_BOUND = 1000  # characters of a signature's return type
_TS_TYPE_OPENERS = tuple(":|&<")  # before a `{`: a type literal, beside the expression openers
# before a candidate signature: it continues an expression (`c ?\n void(0) : y;`), so it is not a member
_TS_EXPRESSION_BEFORE = frozenset("?:=&|+-*/%^!~<([.")


def _ts_js_params_span(safe: str, pos: int, typed: bool) -> tuple[int, int] | None:
    """Where the `(` and `)` of `[?]<generics>(params)` at `safe[pos:]` are, else None."""
    if typed:
        while pos < len(safe) and safe[pos] in " \t?":
            pos += 1
        if generics := _TS_JS_GENERICS.match(safe, pos):
            pos = generics.end()
    while pos < len(safe) and safe[pos] in " \t":
        pos += 1
    if not safe.startswith("(", pos):
        return None
    depth = 0
    for i in range(pos, min(len(safe), pos + _TS_JS_PARAMS_BOUND)):
        if safe[i] == "(":
            depth += 1
        elif safe[i] == ")":
            depth -= 1
            if not depth:
                return pos, i
    return None


def _ts_is_signature(safe: str, closer: int) -> bool:
    """Whether the `)` at `closer` is followed by `: type;` with no body (#10124)."""
    colon = _TS_RETURN_COLON.match(safe, closer + 1)
    if not colon:
        return False
    depth = 0
    last = ":"  # the last character that is not a space
    for i in range(colon.end(), min(len(safe), colon.end() + _TS_SIGNATURE_BOUND)):
        ch = safe[i]
        if ch == "{" and not depth and last not in "&|:?=":
            return False  # a body
        if ch == ">" and safe[i - 1] == "=":
            last = "="  # a function type: a `{` after its arrow is a type literal, not the body
            continue
        if ch in "{([<":
            depth += 1
        elif ch in "})]>":
            if not depth:  # the enclosing literal closes: `{ if(a): void };`
                return _TS_CLOSED_THEN_SEMI.match(safe, i) is not None
            depth -= 1
        elif ch == ";" and not depth:
            return True
        if ch not in " \t\r\n":
            last = ch
    return False


def _ts_js_block_walker(safe: str, typed: bool) -> Callable[[int], list | None]:
    """A function giving the innermost block open at a position of the brace-safe stream `safe`, None at top level.

    Positions are asked in ascending order: one pass over the braces, shared by all of them, so the cost stays linear.
    A block is [is a class body, is an object literal, paren cursor, paren depth, may hold signatures, may hold members].
    """
    braces = re.finditer(r"[{};]", safe)
    brace = next(braces, None)
    class_opens = _ts_js_body_opens(safe, _TS_JS_CLASS_WORD)
    interface_opens = _ts_js_body_opens(safe, _TS_INTERFACE_WORD) if typed else set()
    open_blocks: list[list] = []
    statement_start = 0

    def enclosing(pos: int) -> list | None:
        nonlocal brace, statement_start
        while brace is not None and brace.start() < pos:
            if brace.group() == "{":
                is_class = brace.start() in class_opens
                is_literal = holds_signatures = holds_members = False
                if not is_class:
                    head = safe[max(statement_start, brace.start() - 200) : brace.start()]
                    case_label = head.rstrip().endswith(":") and _TS_JS_CASE_LABEL.match(head)
                    if _TS_JS_LITERAL_OPENER.search(head) and not case_label:
                        is_literal = True
                    elif head.rstrip().endswith(":") and open_blocks and open_blocks[-1][1]:
                        is_literal = True  # a property value inside a literal, not a label
                    type_opener = head.rstrip().endswith(_TS_TYPE_OPENERS) and not case_label
                    holds_signatures = typed and (is_literal or type_opener or brace.start() in interface_opens)
                    # #10124: `a || {`, `a && {` and `c ? a : {` open literals too (javascript included)
                    holds_members = is_literal or holds_signatures or type_opener
                open_blocks.append([is_class, is_literal, brace.end(), 0, holds_signatures, is_class or holds_members])
            elif brace.group() == "}" and open_blocks:
                open_blocks.pop()
            statement_start = brace.end()
            brace = next(braces, None)
        return open_blocks[-1] if open_blocks else None

    return enclosing


# #10124: statement words that are also legal member names, so the func_start and args rules match them
# (`catch(e)` with its `{` on the next line, `with(o) {`, `case (A): {`). `if`, `for`, `while` and `switch` are
# excluded by the rules themselves.
_TS_JS_STATEMENT_HEAD = re.compile(r"\s*+(?:catch|return|throw|with|case|do|else|await|void|yield)(?![\w$])\s*+[(<]")


def _ts_js_drop_statements(matches: list[re.Match[str]], safe: str, lang_id: str) -> list[re.Match[str]]:
    """`matches` (in file order) without the control statements read as declarations (#10124).

    A match that starts with a statement word, with no modifier before it, declares a member only when its block can
    hold members: a class body, object literal, interface or type literal. `safe` is the brace-safe stream.
    """
    enclosing: Callable[[int], list | None] | None = None
    kept: list[re.Match[str]] = []
    for match in matches:
        head = _TS_JS_STATEMENT_HEAD.match(safe, match.start())
        if head:
            enclosing = enclosing or _ts_js_block_walker(safe, lang_id == "typescript")
            block = enclosing(head.end() - 1)
            if block is None or not block[5]:
                continue
        kept.append(match)
    return kept


def _ts_js_keyword_methods(safe: str, lang_id: str) -> list[tuple[re.Match[str], str]]:
    """(match, parameter text) for each keyword-named method directly in a class body or an object literal,
    and for each typescript signature of one in a class, interface or type literal.

    `safe` is the brace-safe stream. One pass over its braces, shared by all
    candidates, so the cost stays linear.
    """
    typed = lang_id == "typescript"
    found: list[tuple[re.Match[str], str]] = []
    enclosing = _ts_js_block_walker(safe, typed)
    for match in _TS_JS_KEYWORD_METHOD.finditer(safe):
        top = enclosing(match.start(1))
        if top is None:
            continue
        is_class, is_literal, holds_signatures = top[0], top[1], top[4]
        if not (is_class or is_literal or holds_signatures):
            continue
        span = _ts_js_params_span(safe, match.end(1), typed)
        if span is None:
            continue
        opener, closer = span
        at = match.start()
        while at and safe[at - 1] in " \t\r\n":
            at -= 1
        before = safe[at - 1] if at else ""
        if typed and (is_class or holds_signatures) and _ts_is_signature(safe, closer):
            # `new(...)` in an interface or type literal is a construct signature: it names no method
            if before in _TS_EXPRESSION_BEFORE or (match.group(1) == "new" and not is_class):
                continue
        elif not (is_class or is_literal) or not (_TS_JS_RETURN_TYPE if typed else _JS_METHOD_BODY).match(
            safe, closer + 1
        ):
            continue
        elif is_literal:
            # an object literal's own member: only at parenthesis depth zero, straight after `{` or `,`
            text = safe[top[2] : match.start()]
            top[3] += text.count("(") + text.count("[") - text.count(")") - text.count("]")
            top[2] = match.start()
            if top[3] or not before or before not in "{,":
                continue
        found.append((match, safe[opener + 1 : closer]))
    return found


def _ts_js_class_body_open(safe: str, start: int, limit: int) -> int | None:
    """Index of the `{` that opens a class or interface body, skipping braces inside the header (#10124).

    `class A extends mix({ a: 1 }) {` and `class A<T extends { x: T }> {` carry `{` inside `(...)`, `[...]` or
    `<...>`; the body brace is the first one outside all three. A `)` or `]` also closes a `<` left open inside
    it, which was a comparison (`extends (a < b ? X : Y) {`). None when the header never reaches one: a `;`, or a
    `)`, `]` or `}` it did not open, ends it (the word `class` in JSX text must not reach a later block).
    """
    openers: list[str] = []
    i = start
    while i < limit:
        ch = safe[i]
        if ch in "([<":
            openers.append(ch)
        elif ch in ")]":
            while openers and openers[-1] == "<":
                openers.pop()
            if not openers:
                return None
            openers.pop()
        elif ch == ">" and safe[i - 1] != "=":
            if openers and openers[-1] == "<":
                openers.pop()
        elif ch == "{" and not openers:
            return i
        elif ch in ";}" and not openers:
            return None
        i += 1
    return None


def _ts_js_body_opens(safe: str, word: re.Pattern[str]) -> set[int]:
    """Where each `word` (`class`, `interface`) header in `safe` opens its body; a bounded read per header."""
    opens = (
        _ts_js_class_body_open(safe, m.end(), min(len(safe), m.start() + _TS_JS_HEADER_BOUND))
        for m in word.finditer(safe)
    )
    return {i for i in opens if i is not None}


def _ts_js_merge_matches(matches: list[re.Match[str]], extra: list[tuple[re.Match[str], str]]) -> list[re.Match[str]]:
    """func_start's matches plus the keyword methods it did not already name, in file order."""
    named = {m.end(m.lastindex or 0) for m in matches}
    return sorted(matches + [m for m, _ in extra if m.end(1) not in named], key=lambda m: m.start())


def _ts_js_merge_args_matches(
    matches: list[re.Match[str]], extra: list[tuple[re.Match[str], str]]
) -> list[re.Match[str]]:
    """`args` matches plus the keyword-method headers (#10124); the rule excludes these names, so only a span overlap repeats one."""
    spans = sorted((m.start(), m.end()) for m in matches)
    starts = [a for a, _ in spans]
    fresh = []
    for m, _ in extra:
        i = bisect.bisect_right(starts, m.end(1)) - 1
        # a span can only hold the name if it starts before it; spans do not nest in practice, so check the nearest few
        if not any(spans[j][0] <= m.end(1) <= spans[j][1] for j in range(max(0, i - 3), i + 1)):
            fresh.append(m)
    return sorted(matches + fresh, key=lambda m: m.start())


# #10124: what a TS header may carry between the start of its statement and the method or function name
_TS_JS_HEADER_PREFIX = re.compile(
    r"(?:(?<![.\w$])(?:public|private|protected|static|override|abstract|readonly|async|get|set|declare|export|default|function)"
    r"[ \t\r\n]+|\*[ \t\r\n]*){0,8}$"
)


def _ts_return_type_start(safe: str, name_end: int) -> int | None:
    """Where the return type of the typescript `name(...): type` header starts; None for anything else (#10124).

    A `=>` from here to the body belongs to the type (`f(a): () => void {`). A name that continues an expression
    (`c ? f(a) : (x) => x`) is not a header.
    """
    span = _ts_js_params_span(safe, name_end, True)
    colon = _TS_RETURN_COLON.match(safe, span[1] + 1) if span else None
    word = _JS_LAST_WORD.search(safe, max(0, name_end - 128), name_end) if colon else None
    if colon is None or word is None or safe[word.start() : name_end] == "async":  # `async (x): T => y` is an arrow
        return None
    prefix = _TS_JS_HEADER_PREFIX.search(safe, max(0, word.start() - 200), word.start())
    before = _js_back(safe, prefix.start() if prefix else word.start())
    return None if before >= 0 and safe[before] in _TS_EXPRESSION_BEFORE else colon.end()


# #10124: `@Get() findAll() {`. func_start anchors a method at the start of its line, so the decorators are blanked
# in a copy of the same length and the member is matched there, as if they sat on the line above.
_JS_LINE_DECORATOR = re.compile(r"^[ \t]*@", re.MULTILINE)  # the cheap gate: the chain may close lines below
# between the end of the decorators and the end of the member's name: modifiers and the name itself
_JS_DECORATED_NAME = re.compile(
    r"(?:(?:public|private|protected|static|override|abstract|readonly|async|get|set|accessor|declare)[ \t]+|\*[ \t]*)"
    r"{0,8}(?:#?" + _JS_WORD + r"|\[[^\]\n]{1,100}\])"
)


def _js_blank_same_line_decorators(safe: str) -> tuple[str, list[int]]:
    """`safe` with each class-body decorator chain that shares a line with its member blanked, offsets and newlines
    kept; and where each such member starts. A parameter decorator sits in `(...)`, so it is left alone."""
    ends = {start: end for end, (start, _, _) in _js_decorator_ends(safe).items()}
    brackets = re.finditer(r"[(){}\[\]]", safe)
    bracket = next(brackets, None)
    stack: list[str] = []
    chains: list[tuple[int, int]] = []
    members: list[int] = []
    done = 0
    for start in sorted(ends):
        if start < done:
            continue
        while bracket is not None and bracket.start() < start:
            if bracket.group() in "([{":
                stack.append(bracket.group())
            elif stack:
                stack.pop()
            bracket = next(brackets, None)
        end = following = ends[start]
        while following < len(safe):
            if safe[following].isspace():
                following += 1
            elif following in ends:
                end = following = ends[following]
            else:
                break
        done = end
        if not stack or stack[-1] != "{" or safe[safe.rfind("\n", 0, start) + 1 : start].strip():
            continue
        member = end
        while member < len(safe) and safe[member] in " \t":
            member += 1
        if member >= len(safe) or safe[member] in "\r\n":
            continue
        chains.append((start, end))
        members.append(member)
    parts: list[str] = []
    prev = 0
    for start, end in chains:
        parts.append(safe[prev:start])
        parts.append(_NON_NEWLINE.sub(" ", safe[start:end]))
        prev = end
    parts.append(safe[prev:])
    return "".join(parts), members


class _JsDecorated(NamedTuple):
    matches: list[re.Match[str]]  # in file order
    starts: dict[int, int]  # by where the name ends: where the member starts
    params: dict[int, str]  # the keyword-named ones' parameter lists
    safe: str  # the copy they matched in


def _js_decorated_members(
    matches: list[re.Match[str]], safe: str, func_start: re.Pattern[str], lang_id: str
) -> _JsDecorated:
    """`matches` plus the members that share a line with their decorators (#10124)."""
    blanked, members = _js_blank_same_line_decorators(safe)
    if not members:
        return _JsDecorated(matches, {}, {}, safe)
    keyword = _ts_js_keyword_methods(blanked, lang_id)
    found: dict[int, re.Match[str]] = {}
    starts: dict[int, int] = {}
    for match in [*func_start.finditer(blanked), *(m for m, _ in keyword)]:
        name_end = match.end(match.lastindex or 0)
        i = bisect.bisect_left(members, name_end) - 1
        if i >= 0 and name_end not in found and _JS_DECORATED_NAME.fullmatch(blanked, members[i], name_end):
            found[name_end] = match
            starts[name_end] = members[i]
    params = {m.end(1): text for m, text in keyword if m.end(1) in found}
    merged = [m for m in matches if m.end(m.lastindex or 0) not in found] + list(found.values())
    merged.sort(key=lambda m: _js_match_start(m, starts))
    return _JsDecorated(merged, starts, params, blanked)


def _js_match_start(match: re.Match[str], starts: dict[int, int]) -> int:
    """`match.start()`, or the member's own start when a blanked decorator let the match begin earlier."""
    return max(match.start(), starts.get(match.end(match.lastindex or 0), 0)) if starts else match.start()


# #3836: a java method ending in `;` with no body is an interface or `abstract`
# declaration -- a `signature`, never a call target -- unless it is `native`.
_JAVA_NATIVE_MODIFIER = re.compile(r"\bnative\b")
_KOTLIN_EXTERNAL_MODIFIER = re.compile(r"\bexternal\b")
# #3641: (?<![A-Za-z_]) starts at the run's first letter (a later start ends the same way); possessive tail: linear
_KOTLIN_EXT_RECV = re.compile(r"(?<![A-Za-z_])([A-Za-z_]\w*+)\s*+(?:<[^<>]*+>\s*+)?(?:\?\s*+)?\.\s*+$")


# #2547: satellite names the structural slicer synthesizes for languages/modes with
# no real same-file call graph -- Mode D's (_slice_by_keywords) top-level loose-code
# bucket ("__global_context__", see ~5063) and Mode E's (_slice_by_terminator)
# per-statement-type bucket ("Declarative_Block", see ~5176/5265, or a
# "<KEYWORD>_Statement" name derived from the igniter match, see ~5235). None of
# these are ever real, callable identifiers, so they must never be eligible for
# orphan/duplicate classification below -- their name can never legitimately appear
# a second time in the file, and treating that as "orphaned" or "duplicated" just
# measures the slicer's own bucketing instead of real dead/copy-pasted code. Both
# `Main` and `Anonymous_Block` (Mode D's own top-of-scope/fallback names) plus
# `Unknown_Sat` (legacy) round out the same family. The slicer also appends
# `_[Truncated]`/`_[Unterminated]` to several of these when a scope runs off the end
# of a block (~5039, ~5043, ~5277), so those suffixes are stripped before matching.
_SYNTHETIC_SATELLITE_NAMES = frozenset(
    {"Unknown_Sat", "Anonymous_Block", "Main", "Declarative_Block", "__global_context__"}
)
_SYNTHETIC_SATELLITE_SUFFIXES = ("_[Truncated]", "_[Unterminated]")

# #2691: the subset of the above that may be excluded from the FUNCTION
# POPULATION -- the placeholder names no real source language can produce, so a
# row carrying one is never a function anyone wrote. Deliberately NARROWER than
# `_is_synthetic_satellite_name`, which is right for the orphan/duplicate checks
# it was written for (#2547) but too broad to count with:
#   * "Main" collides with an extremely common REAL function name (C's
#     `int main()`, Go's `func main()`), so excluding it would hide genuine
#     over/under-detection of literal main functions -- go's found_functions
#     dropped 897 -> 896 in tree-sitter accuracy when this fix first used the
#     broad helper, which is exactly that failure;
#   * a `_[Truncated]`/`_[Unterminated]` suffix marks a real block that hit EOF
#     unclosed -- a diagnostic signal about real code, not a placeholder.
# `tests/tools/tree_sitter_accuracy_audit.py`'s `_SYNTHETIC_GG_FUNC_NAMES` made
# the identical call for the identical reason; this is that list, in the engine.
_UNCOUNTABLE_SLICE_NAMES = frozenset({"Anonymous_Block", "__global_context__"})

# #2792: the names Mode E (`_slice_by_terminator`) synthesizes for a statement
# bucket -- "Declarative_Block" (~5176/5265) and "<IGNITER-KEYWORD>_Statement"
# (~5235). Applied ONLY to a language that actually slices in mode_e, unlike
# `_is_synthetic_satellite_name`'s use of the same shape: that helper answers
# "can this be orphaned or duplicated", where a false positive costs nothing,
# while this one answers "is this one of the file's functions", where a false
# positive erases a real declaration from the population. `SELECT_Statement` is
# a perfectly legal identifier in a language that does not slice this way.
_MODE_E_SYNTHETIC_NAME = re.compile(r"\A(?:Declarative_Block|[A-Z0-9]++_Statement)")

# #3293: Mode E languages whose routine DDL (`CREATE PROCEDURE/FUNCTION/TRIGGER`)
# names a real callable unit -- `CALL name` reaches it by that name. For these,
# `_slice_by_terminator` names a bucket that opens on the language's own
# `func_start` after the captured routine instead of `CREATE_Statement`, and keeps
# it open across the routine's compound `BEGIN ... END` body (whose inner `;`
# statement terminators would otherwise cut it after its first statement). Every
# other statement stays a synthetic bucket. sqlite is deliberately absent: its
# only routine form is CREATE TRIGGER, which nothing invokes by name.
_MODE_E_NAMED_ROUTINE_LANGS = frozenset({"db2_sql", "postgresql"})
# SQL PL block depth inside a named routine. BEGIN and CASE open (a CASE
# statement closes with `END CASE`, a CASE expression with a bare `END`); a bare
# `END` / `END label` or `END CASE` closes; `END IF/WHILE/LOOP/REPEAT/FOR` close
# statements that only ever appear inside a BEGIN block, so they don't move depth.
_SQL_ROUTINE_DEPTH_TOKEN = re.compile(
    r"\bEND[ \t]+(IF|WHILE|LOOP|REPEAT|FOR|CASE)\b|\b(END|BEGIN|CASE)\b|(\$(?:[^\W\d]\w{0,30})?\$)",
    re.IGNORECASE,
)

# #2806: the two invocation models a registry may declare through the
# top-level `invocation_model` key. `by_name` is the default and needs no declaration: the
# language reaches a callable unit by writing its name, so "no other text names
# this function" is a question about the code. `positional` says the language
# has no invoke-by-name form for the units its `func_start` extracts -- JCL's
# job steps execute in the order they are written and nothing in the language
# can reference one -- so the `unreferenced_by_name` census is not computed
# there at all. The set is closed and asserted by
# `tests/extraction/test_unreferenced_by_name_contract_2806.py`, so a typo in a
# registry cannot silently mean "by name".
INVOCATION_BY_NAME = "by_name"
INVOCATION_POSITIONAL = "positional"
INVOCATION_MODELS = frozenset({INVOCATION_BY_NAME, INVOCATION_POSITIONAL})

# #3198: a registry may declare the lexical rules its own identifiers follow,
# through two top-level keys (beside `lexical_family`, never inside `rules` --
# `language_lens.py` compiles every string value in `rules` into a regex).
# The `unreferenced_by_name` census asks whether a name occurs outside its own
# unit, and "occurs" has to mean what the LANGUAGE means by it:
#   `identifier_case: "insensitive"` -- `perform a-para` names `A-PARA`. COBOL,
#       and every other case-insensitive language, writes call sites in whatever
#       case it likes; a case-sensitive test reads them as no reference at all.
#   `identifier_extra_chars` -- characters that are part of a name beyond `\w`.
#       COBOL's `-` is the common case: without it the boundary `(?!\w)` lets
#       `B-PARA-EXIT` count as a mention of `B-PARA`, and a paragraph reads as
#       referenced because a DIFFERENT paragraph's name starts with its name.
# Both default to the case-sensitive, `\w`-only reading, so a language that
# declares neither is unchanged by construction. See
# `docs/unreferenced_by_name_contract.md`, corollary 7.
IDENTIFIER_CASE_SENSITIVE = "sensitive"
IDENTIFIER_CASE_INSENSITIVE = "insensitive"


def _blank_masked_match(m: "re.Match[str]") -> str:
    """Blank a `_calls_out_masked_blocks` match, or only its `mask` group, keeping line breaks (#6454)."""
    text = m.group(0)
    if "mask" not in m.re.groupindex or m.start("mask") < 0:
        return re.sub(r"[^\n]", " ", text)
    lo, hi = m.start("mask") - m.start(), m.end("mask") - m.start()
    return text[:lo] + re.sub(r"[^\n]", " ", text[lo:hi]) + text[hi:]


# #9972: an AGC comment runs from `#` to the end of the line; the language has no string literals.
_AGC_COMMENT = re.compile(r"#[^\n]*")


def _blank_literals_except_callee(text: str, verb: re.Pattern) -> str:
    """`text` with every quoted literal's contents blanked (offsets preserved),
    except a literal whose opening quote directly follows `verb` -- the callee a
    `CALL 'SUBPROG'` names (#3393). Quote state resets at each newline, as a
    fixed-format literal only continues through a column-7 continuation. Used
    on a code stream prism has already stripped of comments."""
    out: list[str] = []
    quote: str | None = None
    keep = False
    for i, ch in enumerate(text):
        if ch == "\n":
            quote = None
            out.append(ch)
        elif quote:
            if ch == quote:
                quote = None
                out.append(ch)
            else:
                out.append(ch if keep else " ")
        elif ch in ("'", '"'):
            quote = ch
            keep = verb.search(text, max(0, i - 40), i) is not None
            out.append(ch)
        else:
            out.append(ch)
    return "".join(out)


def _glued_to_hyphen_word(code: str, start: int, end: int) -> bool:
    """Is code[start:end] part of a longer hyphenated word?

    True when an identifier continues through a hyphen on either side of the
    match: `-` preceded by a letter/digit right before a match that starts with
    one (`END-` + `IF`, `SQLCODE-` + `DISPLAY`), or `-` followed by one right
    after a match that ends with one (`WRITE` + `-LINE`, `ENTRY` + `-1`). It is
    the same shape as _shared_patterns' _HYPHEN_IDENT_PRE/_POST guard for debt
    markers, applied to every rule of a language that declares
    `_hyphenated_words`. A hyphen whose far neighbour is not alphanumeric
    (`--`, `- x`) is not glued.
    """
    if (
        start >= 2
        and code[start - 1] == "-"
        and code[start - 2].isalnum()
        and start < len(code)
        and code[start].isalnum()
    ):
        return True
    return end >= 1 and end + 1 < len(code) and code[end] == "-" and code[end + 1].isalnum() and code[end - 1].isalnum()


IDENTIFIER_CASES = frozenset({IDENTIFIER_CASE_SENSITIVE, IDENTIFIER_CASE_INSENSITIVE})


@functools.lru_cache(maxsize=8)
def _name_token_re(extra_chars: str) -> "re.Pattern[str]":
    """Compiled whole-identifier-token matcher for a language's declared alphabet."""
    return re.compile(_name_token_pattern(extra_chars))


def _name_token_pattern(extra_chars: str) -> str:
    r"""The character class of a whole identifier token, `\w` plus any declared extras."""
    return r"[\w" + "".join(re.escape(c) for c in sorted(set(extra_chars))) + r"]+"


# #2904: the export-visibility models a registry may declare through the
# top-level `export_visibility` key. `standard` is the default and needs no
# declaration: a symbol an `export`/visibility construct marks is an ordinary
# public symbol, and an exported-but-uncalled unit is still measured as
# `unreferenced_by_name` (the #2774 dead-code population). `external_entry_points`
# says the language's export construct is narrow and curated -- it names the
# units an EXTERNAL invoker runs (a makefile `.PHONY:` target is invoked by a
# human typing `make all`, by CI, by a Dockerfile -- never by an in-repo
# caller or import), so those declared orphans are public surface, not dead
# weight. galaxyscope.py's Contextual Baseline Fix reads this to give such a
# unit the same api-surface credit an imported file's orphans get (tier 3),
# WITHOUT the language ever being imported. Opt-in per language and asserted
# closed by `tests/core_engine/test_export_visibility_contract_2904.py`, so a
# typo cannot silently exempt a language from the dead-code census -- and it is
# deliberately NOT set on languages whose `export` decorates every symbol
# (JS/TS), where a blanket exemption would blind #2774.
EXPORT_VISIBILITY_STANDARD = "standard"
EXPORT_VISIBILITY_EXTERNAL_ENTRY_POINTS = "external_entry_points"
EXPORT_VISIBILITY_MODELS = frozenset({EXPORT_VISIBILITY_STANDARD, EXPORT_VISIBILITY_EXTERNAL_ENTRY_POINTS})

# #2728: a THIRD family of slicer-synthesized names, distinct from both sets
# above. Where a language's `func_start` capture group is a closed set of
# literal keywords -- css `@(media|supports|container|layer|keyframes|
# -webkit-keyframes)`, dockerfile `(RUN|CMD|ENTRYPOINT|HEALTHCHECK)`, html
# `(script|style)` -- the "name" the slicer stores is the language's own
# keyword, not an identifier anyone wrote. Two consequences were measured on the
# corpus before this existed: dockerfile's four same-bodied `RUN` slices scored
# `state_slop_duplicates` 1 -- the ONLY nonzero duplicate cell in 46 languages,
# and a phantom -- and css's three `keyframes` slices cleared each other's
# orphan flag purely by repeating the keyword.
#
# DERIVED from each rule, never hand-listed, so the two cannot drift: a
# hand-written list would silently rot the moment a language's `func_start`
# alternation gained a keyword. `_closed_literal_capture` returns the empty set
# for any rule whose capture can produce an author-written identifier (a
# character class, a quantifier, anything but a fixed alternation), so a
# language only opts in by having a rule that provably cannot.
#
# Deliberately NOT added to `_UNCOUNTABLE_SLICE_NAMES`: that set governs the
# FUNCTION POPULATION (#2691), and removing css's ~150 at-rule slices from it
# would take `functions_found` to 0 and make every per-function descriptor
# undefined for the language -- the markdown/html shape from #2689's bucket A.
#
# #2792 RE-TESTED that call rather than inheriting it, and MEASURED the reason to
# keep it. Excluding a name from the population also drops its row from
# `function_data`, which is the record `tests/tools/tree_sitter_accuracy_audit.py`
# compares against the grammar's own nodes -- and on the pinned crucible that
# takes css from `found_functions: 25 -> 0` and `args_exact_match: 19 -> 0`. No
# phantom is being retired there: `docs/language_status/css.md` publishes 25/25
# function precision, "GitGalaxy and tree-sitter agree exactly on every file",
# because tree-sitter-css has dedicated nodes for exactly these constructs
# (`media_statement`/`supports_statement`/`keyframes_statement`/`at_rule`). A
# `@media` block is a real construct GitGalaxy correctly located; only calling it
# a *function* is arguable, and that argument is about the corpus's
# cross-language comparison, which keyword-rosetta answers by reporting the cell
# as incomparable rather than by deleting a true recall claim.
#
# Mode E is the opposite case and IS excluded from the population (#2792): no
# grammar anywhere has a node for "whatever fell between two semicolons".
_ALTERNATION_ONLY = re.compile(r"[\w@.\-]+(?:\|[\w@.\-]+)*")


def _first_capture_source(pattern: str) -> str | None:
    """Raw source text of `pattern`'s first *capturing* group, or None."""
    i = 0
    while i < len(pattern):
        if pattern[i] == "\\":
            i += 2
            continue
        if pattern[i] == "(" and not pattern.startswith("(?", i):
            depth, j = 1, i + 1
            while j < len(pattern) and depth:
                if pattern[j] == "\\":
                    j += 2
                    continue
                if pattern[j] == "(":
                    depth += 1
                elif pattern[j] == ")":
                    depth -= 1
                j += 1
            return pattern[i + 1 : j - 1]
        i += 1
    return None


def _closed_literal_capture(pattern: str) -> frozenset[str]:
    """Every name a `func_start` capture can yield, when that set is finite.

    Empty (the safe default) unless the capture is a bare alternation of
    literals -- one leading `@` and a trailing `\\b` tolerated, since that is
    how css spells its at-rules. `_extract_name` strips the `@` before storing,
    so both spellings are returned.
    """
    group = _first_capture_source(pattern)
    if group is None:
        return frozenset()
    body = group[1:] if group.startswith("@") else group
    body = body.replace("(?:", "").replace(")", "").replace("\\b", "")
    if not _ALTERNATION_ONLY.fullmatch(body):
        return frozenset()
    names = set(body.split("|"))
    return frozenset(names | {"@" + n for n in names})


def synthesizes_all_function_names(lang_id: str, rules: dict[str, Any]) -> bool:
    """True when NO function name this language records can be an identifier.

    Public because keyword-rosetta's bias report reads it (gitgalaxy#2792): a
    language whose every "function" is a slicer label has no function POPULATION
    to compare, so `functions_found` is n/a (incomparable) there rather than an
    honest 0 scored as a -100% outlier against languages that do have functions.
    Deriving it from the engine rather than hand-listing it on the corpus side is
    the same doctrine `_registry.risk_dependencies` already follows: an engine
    refactor then fails loudly instead of leaving a stale map quietly excusing
    comparable cells.

    Two ways a language qualifies, matching `_is_uncountable_slice`'s families:
    no `func_start` rule at all (nothing to anchor on -- markdown), or `mode_e`
    slicing, which never consults `func_start` for a name and labels every bucket
    after the igniter keyword it matched (sqlite).

    A closed-literal `func_start` (dockerfile `RUN`, css `@media`) is
    deliberately NOT here. Those names are grammar-recognised constructs
    GitGalaxy correctly locates -- css scores 25/25 function precision against
    tree-sitter on exactly them -- so the language does have a population; it is
    just not a population of *functions* in the sense the other 40 languages
    mean. That is a comparison question the corpus's own ledger answers, and the
    cell stays scored here rather than being marked incomparable by an engine
    fact that does not hold.
    """
    if rules.get("func_start") is None:
        return True
    # #3293: a Mode E language that names its routines has a real population.
    return ScopeParsingRegistry.get_mode(lang_id) == "mode_e" and lang_id not in _MODE_E_NAMED_ROUTINE_LANGS


def _name_boundary_pattern(func_name: str) -> str:
    r"""`func_name` with no adjacent word character on either side.

    BUG FIX #2777: this was `r"\b" + re.escape(name) + r"\b"`, and `\b`
    asserts a `\w`<->`\W` TRANSITION, not "no adjacent word character". When
    the name itself ends in a non-word character -- ruby `empty?`/`save!`/
    `name=`, C++ `operator==`, scheme `set!` -- the trailing `\b` demanded that
    the NEXT character be a word character, which it never is (the name is
    followed by `(`, `;`, whitespace or EOL). The pattern therefore matched
    NOTHING, not even the declaration, so `_is_orphan` saw `inside == 0` and
    `outside == 0`, applied the declaration discount, and returned True
    unconditionally: 32 of 32 such ruby functions and 12 of 12 such C++ ones
    were reported dead code in the crucible regardless of use.

    Lookarounds assert the intended thing directly and are exactly equivalent
    to `\b` for an all-`\w` name, so no currently-correct language moves.
    """
    return r"(?<!\w)" + re.escape(func_name) + r"(?!\w)"


def _name_boundary_pattern_for(func_name: str, extra_chars: str) -> str:
    """`_name_boundary_pattern` with a language's declared extra name characters
    treated as part of a name (#3198): with `-` declared, `B-PARA-EXIT` no longer
    contains an occurrence of `B-PARA`."""
    if not extra_chars:
        return _name_boundary_pattern(func_name)
    cls = r"\w" + "".join(re.escape(c) for c in sorted(set(extra_chars)))
    return r"(?<![" + cls + r"])" + re.escape(func_name) + r"(?![" + cls + r"])"


# A name that is a single maximal word token. For such names the boundary
# pattern `(?<!\w)name(?!\w)` matches exactly the `\w+` tokens equal to `name`,
# so occurrences can be read from a precomputed word-token index instead of
# rescanning the whole stream. Names with non-word characters (ruby `empty?`,
# scheme `set!`, C++ `operator==`) do NOT qualify and take the exact fallback.
_WORD_NAME_RE = re.compile(r"\w+")

# #3814: a character that continues a Haskell name (UAX #31, or a prime), compiled once -- a
# per-name `name(?![...])` pattern would recompile the wide class for every function.
_HASKELL_NAME_CHAR = re.compile(r"['" + ID_CONTINUE + r"]")

# #6454: a column-0 C-preprocessor line (`#ifdef`, `#else`, `#endif`) between a Haskell function's
# statements is not a new top-level definition; it must not end the body (calls past it were lost).
_HASKELL_CPP_LINE = re.compile(r"#[ \t]*(?:if|ifdef|ifndef|elif|else|endif|define|undef|include)\b")

# #3182: a name that is a single maximal word-or-hyphen run. The bisect fast
# path in `_is_orphan` accepts these too, because coding_analysis indexes the
# segment-aligned hyphenated sub-runs of every `[\w-]+` token (see the
# `orphan_occ_index` build). A hyphenated func_name reaching `_is_orphan` was,
# by construction, in that build's `_wanted_hyphen` set -- so either it is a key
# with exactly its `(?<!\w)name(?!\w)` starts, or it has zero occurrences and
# `.get()` returns None (the same orphan verdict the boundary-regex fallback
# reaches). Names with other non-word chars (ruby `empty?`, scheme `set!`,
# C++ `operator==`) still fail this and take the exact fallback.
_INDEXABLE_NAME_RE = re.compile(r"[\w-]+")


# #2823: one name inside a `_visibility_export_list` region. The region is the
# text between the export construct's own delimiters, so what separates two
# names in it is whitespace, a comma, or a nested bracket -- a Haskell list
# writes `convertWithOpts, handleOptInfo, Opt(..)` and a Scheme one writes
# `probe-globals probe-test`. Everything else is name, deliberately: only the
# token's START offset is used, and `_is_orphan` matches the function's real
# name at that offset itself, so an over-wide token (`Opt(..)`'s `..`, a
# Haskell `pattern` keyword) costs nothing while an under-wide one would move
# the offset and stop discounting the export.
_EXPORT_LIST_NAME = re.compile(r"[^\s,()\[\]{}]+")


# #2692: a colon with whitespace on either side marks a type annotation
# (`Env : Integer`, `x: int`), i.e. ONE parameter -- as opposed to a bare colon
# inside a Lisp identifier (`foo:bar`), which is just part of the name.
_ANNOTATED_PARAMETER = re.compile(r"\s:|:\s")


def _is_synthetic_satellite_name(name: str) -> bool:
    base = name
    for suffix in _SYNTHETIC_SATELLITE_SUFFIXES:
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    if base in _SYNTHETIC_SATELLITE_NAMES:
        return True
    # Mode E never captures a real identifier for SQL's igniter-based naming --
    # it always synthesizes "<IGNITER-KEYWORD>_Statement" (~5235).
    return bool(re.fullmatch(r"\A[A-Z0-9]++_Statement", base))


def _compiled_rules(lang_config: dict[str, Any]) -> dict[str, Any]:
    """#3914: a language's `rules`, its lazily compiled patterns (`_lazy_re`) compiled in place the
    first time the language is read -- so the per-file hot path, and every `isinstance(p,
    re.Pattern)` check, sees real patterns, for an embedded language as for the primary one."""
    rules: dict[str, Any] = lang_config.get("rules", {})
    for key, value in list(rules.items()):
        compiled = _lazy_re.materialize(value)
        if compiled is not value:  # only once per rule: a compiled pattern materialises to itself
            rules[key] = compiled
    return rules


# #5897: a Go `package main` clause (column 0, the only place a package clause can sit).
_GO_PACKAGE_MAIN_RE = re.compile(r"^package[ \t]+main\b", re.M)


# #1720 / #2814: C-family preprocessor directive line, applied to ONE line at a
# time with `.match`. `#`, optional blanks, then the directive keyword as a whole
# word (`\w*` is greedy and never backtracks into the keyword, so `#ifdef` can't
# read as `#if` and `#if(0)` still reads as `#if`), then the rest of the line.
# Every quantifier sits on a disjoint character class -- linear, ReDoS-safe.
_PREPROC_DIRECTIVE_RE = re.compile(r"[ \t\f\v]*+#[ \t\f\v]*+(\w*)(.*)")
# A statically-decidable `#if` condition: an integer literal (dec/hex/bin with an
# optional u/l suffix) or `true`/`false`. Anything else is unknown.
_PREPROC_INT_LITERAL_RE = re.compile(r"(0[xX][0-9a-fA-F]+|0[bB][01]+|[0-9]+)[uUlL]{0,3}")
_PREPROC_IF_OPENERS = frozenset({"if", "ifdef", "ifndef"})
# `#elseif` is Swift's spelling; `#elifdef` / `#elifndef` are C23/C++23.
_PREPROC_ELIF_KEYWORDS = frozenset({"elif", "elseif", "elifdef", "elifndef"})


# #6770: the repo's feature toggles that no file defines (`preproc_toggles.unset_toggles`), installed per worker like
# `_C_REPO_MACRO_ARGS`. Empty means "decide nothing" (an unscanned file, a repo with none, an oversized one).
_C_REPO_UNSET_TOGGLES: frozenset[str] = frozenset()
# Only the C and C++ lanes read it: a C# `#if DEBUG` is set by the project file, which this scan does not model.
_UNSET_TOGGLE_LANGS = ("c", "cpp", "objective-c")


def set_c_repo_unset_toggles(names: frozenset[str] | set[str]) -> None:
    """#6770: install the scan's never-defined toggle names in this (worker) process."""
    global _C_REPO_UNSET_TOGGLES
    _C_REPO_UNSET_TOGGLES = frozenset(names)


def _preproc_condition_value(condition: str, unset: frozenset[str] = frozenset()) -> bool | None:
    """Static value of a `#if` / `#elif` condition: True, False, or None (unknown).

    Only literal conditions are decided (`0`, `1`, `(0)`, `0x0`, `true`,
    `false`); macro names, `defined(X)` and any expression are unknown (#1720).
    Trailing `//` and `/* */` comments are ignored. Plain string scans rather
    than a lazy comment regex, so a line of repeated `/*` stays linear.
    """
    text = condition
    cut = text.find("//")
    if cut != -1:
        text = text[:cut]
    parts = []
    pos = 0
    while True:
        open_idx = text.find("/*", pos)
        if open_idx == -1:
            parts.append(text[pos:])
            break
        parts.append(text[pos:open_idx])
        close_idx = text.find("*/", open_idx + 2)
        if close_idx == -1:
            break  # comment runs past the line; the condition is what came before it
        parts.append(" ")
        pos = close_idx + 2
    text = "".join(parts).strip()
    whole = text
    # Peel wrapping parens. Only a paren-free literal is decided below, so a
    # non-wrapping pair such as `(0) || (1)` can only peel into an unknown.
    while len(text) >= 2 and text[0] == "(" and text[-1] == ")":
        text = text[1:-1].strip()
    if text == "true":
        return True
    if text == "false":
        return False
    m = _PREPROC_INT_LITERAL_RE.fullmatch(text)
    if not m:
        return toggle_condition_value(whole, unset) if unset else None
    digits = m.group(1)
    if digits[:2] in ("0x", "0X", "0b", "0B"):
        digits = digits[2:]
    return digits.strip("0") != ""


def _directive_value(keyword: str, rest: str, unset: frozenset[str]) -> bool | None:
    """Static value of an `#if`-family directive's condition, None when it is not decidable (#6770)."""
    if keyword in ("if", "elif", "elseif"):
        return _preproc_condition_value(rest, unset)
    if unset and keyword in ("ifdef", "ifndef", "elifdef", "elifndef"):
        name = rest.split("//", 1)[0].split("/*", 1)[0].strip()
        if name in unset:
            return keyword.endswith("ndef")
    return None


def _preproc_line_liveness(lines: list[str], unset: frozenset[str] = frozenset()) -> list[tuple[bool, bool]]:
    """Per-line `(is_directive, is_live)` for C-family source split into lines.

    The single home of the #if/#elif/#else policy (#1720), shared by
    `_build_brace_safe_stream` (function-boundary path) and
    `_blank_dead_preproc_branches` (count path, #2814) so the two can't drift.

    - `#if` with a statically true condition: its first branch is live and every
      later branch is dead; statically false: the first branch is dead and the
      rest of the chain is still open; unknown (macro names, `defined(X)`,
      expressions, every `#ifdef`/`#ifndef`): the branch is live.
    - `#elif` starts a new condition for the rest of its chain; `#else` is live
      unless an earlier branch of the chain was statically true.
    - Nesting: inside a dead region everything stays dead until the enclosing
      block's `#endif`, whatever its own condition says.

    `is_directive` is True for a directive line and for the `\\`-continuation
    lines that belong to it (e.g. a multi-line `#define`). A branch marker's own
    `is_live` is its enclosing region's liveness (a `#else` inside dead code is
    dead; the `#else` of a live `#if 0` is live); any other directive, and
    every non-directive line, takes the liveness of the region it sits in.
    Unbalanced `#else`/`#elif`/`#endif` (no open `#if`) change nothing.

    `unset` (#6770) names toggles no file defines: `#ifdef X` / `defined(X)` of one is statically false, `#ifndef X`
    true. Empty (the default) leaves every such condition unknown, as before.
    """
    states: list[tuple[bool, bool]] = []
    # One frame per open #if: [enclosing region live?, a branch of this chain was statically true?]
    stack: list[list[bool]] = []
    live = True
    continuation_live: bool | None = None  # set while inside a `\`-continued directive

    for line in lines:
        content = line.rstrip("\r\n")
        continued = content.rstrip(" \t").endswith("\\")

        if continuation_live is not None:
            states.append((True, continuation_live))
            if not continued:
                continuation_live = None
            continue

        m = _PREPROC_DIRECTIVE_RE.match(content) if "#" in content else None
        if not m:
            states.append((False, live))
            continue

        keyword, rest = m.group(1), m.group(2)
        line_live = live
        if keyword in _PREPROC_IF_OPENERS:
            # A condition continued onto the next line is not decided here: unknown.
            value = _directive_value(keyword, rest, unset) if not continued else None
            stack.append([live, value is True])
            live = live and value is not False
        elif keyword in _PREPROC_ELIF_KEYWORDS and stack:
            frame = stack[-1]
            line_live = frame[0]
            value = _directive_value(keyword, rest, unset) if not continued else None
            live = frame[0] and not frame[1] and value is not False
            frame[1] = frame[1] or value is True
        elif keyword == "else" and stack:
            frame = stack[-1]
            line_live = frame[0]
            live = frame[0] and not frame[1]
            frame[1] = True
        elif keyword == "endif" and stack:
            line_live = live = stack.pop()[0]

        states.append((True, line_live))
        if continued:
            continuation_live = line_live
    return states


def _mask_block_comment_lines(lines: list[str]) -> list[str]:
    """`lines` with every line that begins inside a `/* */` comment emptied (#6770), so no directive is read there."""
    out: list[str] = []
    in_comment = False
    for line in lines:
        out.append("" if in_comment else line)
        pos = 0
        while True:
            if in_comment:
                close = line.find("*/", pos)
                if close == -1:
                    break
                in_comment, pos = False, close + 2
            else:
                open_ = line.find("/*", pos)
                if open_ == -1:
                    break
                in_comment, pos = True, open_ + 2
    return out


def _blank_line(line: str) -> str:
    """`line` with every character but its line terminator turned into a space."""
    body = line.rstrip("\r\n")
    return " " * len(body) + line[len(body) :]


# Languages whose indentation scan treats an open bracket as a continuation (#6266).
_BRACKET_CONTINUATION_LANGS = frozenset({"python", "micropython", "embedded_python"})

# GCC `__asm__(...)` is a statement of the C family's own grammar, not a foreign block (#6266): handing it to the
# assembly segment cut the enclosing function there (srb2 win_dbg.c RecordExceptionInfo lost 380 lines of calls).
_NATIVE_INLINE_ASM_HOSTS = frozenset({"c", "cpp", "objective-c"})


# #7206: a unit header that is a SECTION (`NAME SECTION [segment].`), not a paragraph.
_COBOL_SECTION_HEADER_RE = re.compile(r"(?:[^\n]{6})?[ \t]*+[\w-]++[ \t]++SECTION(?![\w-])", re.I)


_MATLAB_HEADER_RESET_RE = re.compile(r"^[ \t]*(?:function|classdef)\b")
_MATLAB_SCOPE_TOKEN_RE = re.compile(
    r"(?P<head>^[ \t]*(?:classdef|function|properties|methods|events|enumeration|arguments)\b)"
    r"|(?<!\.)\b(?P<ctrl>if|for|parfor|while|switch|try|spmd)\b"
    r"|(?<!\.)\b(?P<close>end|endfunction|endif|endfor|endparfor|endwhile|endswitch|endtry"
    r"|endclassdef|endproperties|endmethods|endenumeration|endevents)\b"
)


def _shield_matlab_literals_and_comments(text: str) -> str:
    """Shield MATLAB `%{ ... %}` block comments, `%` line comments, and `'...'` / `\"...\"` strings.

    MATLAB's `'` is the postfix transpose operator after an identifier, number, closing delimiter
    `)`/`]`/`}`, `.` (`.'`), or transpose (`A''`), never a string opener; inside `'...'` / `\"...\"`,
    quotes are escaped by doubling (`''` / `\"\"`), never by `\\` (`'\\'` is a 1-char backslash
    string); and `%` begins a comment anywhere outside a string literal even with no space before it.
    """
    out: list[str] = []
    block_depth = 0
    for line in text.splitlines(keepends=True):
        if line.endswith("\r\n"):
            body, eol = line[:-2], "\r\n"
        elif line.endswith("\n"):
            body, eol = line[:-1], "\n"
        else:
            body, eol = line, ""

        stripped = body.strip(" \t\r")
        if block_depth > 0:
            if stripped == "%{":
                block_depth += 1
            elif stripped == "%}":
                block_depth -= 1
            out.append(eol)
            continue
        if stripped == "%{":
            block_depth = 1
            out.append(eol)
            continue
        if "%" not in body and "'" not in body and '"' not in body:
            out.append(line)
            continue

        chars: list[str] = []
        i = 0
        n = len(body)
        while i < n:
            ch = body[i]
            if ch == "%":
                break
            if ch == '"':
                i += 1
                while i < n:
                    if body[i] == '"':
                        if i + 1 < n and body[i + 1] == '"':
                            i += 2
                            continue
                        i += 1
                        break
                    i += 1
                chars.append('""')
                continue
            if ch == "'":
                prev = chars[-1][-1] if chars else ""
                if prev and (prev.isalnum() or prev in "_)]}.'"):
                    chars.append("'")
                    i += 1
                    continue
                i += 1
                while i < n:
                    if body[i] == "'":
                        if i + 1 < n and body[i + 1] == "'":
                            i += 2
                            continue
                        i += 1
                        break
                    i += 1
                chars.append('""')
                continue
            chars.append(ch)
            i += 1
        out.append("".join(chars) + eol)
    return "".join(out)


def _matlab_scope_net_changes(safe_lines: list[str]) -> tuple[list[int], list[str]]:
    """Compute per-line Mode-D net scope changes and bracket-masked lines for MATLAB / Octave.

    1. Masks the interiors of `(...)`, `{...}`, and `[...]` so array/cell last-index `end`
       (`vers(indp(1)+1:end)`, `c{end}`) never counts as a block closer.
    2. Gates `properties` / `methods` / `events` / `enumeration` openers on being directly inside
       a `classdef` body (so `methods(obj)` / `properties(obj)` calls in functions never open scopes)
       and `arguments` blocks on being directly inside a `function` body.
    3. Supports classic `end`-less MATLAB function files: any `function` frame still unclosed at EOF
       that was followed by a sibling `function` header at `next_func_idx` implicitly closes on
       `next_func_idx - 1`, while `end`-terminated functions (including nested functions) pop their
       own frames and need no synthetic close.
    """
    scope_lines: list[str] = []
    net_changes: list[int] = []
    paren_depth = 0
    brace_depth = 0
    bracket_depth = 0
    stack: list[list[Any]] = []

    for i, safe_line in enumerate(safe_lines):
        if safe_line.endswith("\r\n"):
            body, eol = safe_line[:-2], "\r\n"
        elif safe_line.endswith("\n"):
            body, eol = safe_line[:-1], "\n"
        else:
            body, eol = safe_line, ""

        if _MATLAB_HEADER_RESET_RE.match(body):
            paren_depth = 0
            brace_depth = 0
            bracket_depth = 0

        if (
            paren_depth == 0
            and brace_depth == 0
            and bracket_depth == 0
            and "(" not in body
            and ")" not in body
            and "{" not in body
            and "}" not in body
            and "[" not in body
            and "]" not in body
        ):
            masked = body
        else:
            buf: list[str] = []
            for ch in body:
                at_zero = paren_depth == 0 and brace_depth == 0 and bracket_depth == 0
                if ch == "(":
                    buf.append("(" if at_zero else " ")
                    paren_depth += 1
                elif ch == ")":
                    paren_depth = max(0, paren_depth - 1)
                    buf.append(")" if (paren_depth == 0 and brace_depth == 0 and bracket_depth == 0) else " ")
                elif ch == "{":
                    buf.append("{" if at_zero else " ")
                    brace_depth += 1
                elif ch == "}":
                    brace_depth = max(0, brace_depth - 1)
                    buf.append("}" if (paren_depth == 0 and brace_depth == 0 and bracket_depth == 0) else " ")
                elif ch == "[":
                    buf.append("[" if at_zero else " ")
                    bracket_depth += 1
                elif ch == "]":
                    bracket_depth = max(0, bracket_depth - 1)
                    buf.append("]" if (paren_depth == 0 and brace_depth == 0 and bracket_depth == 0) else " ")
                else:
                    buf.append(ch if at_zero else " ")
            masked = "".join(buf)

        if not body.rstrip(" \t").endswith("..."):
            paren_depth = 0

        scope_lines.append(masked + eol)
        opens = 0
        closes = 0
        for m in _MATLAB_SCOPE_TOKEN_RE.finditer(masked):
            head = m.group("head")
            if head is not None:
                kw = head.lstrip(" \t")
                if kw == "classdef":
                    stack.append(["classdef", i, None])
                    opens += 1
                elif kw == "function":
                    if stack and stack[-1][0] == "func" and stack[-1][2] is None:
                        stack[-1][2] = i
                    stack.append(["func", i, None])
                    opens += 1
                elif kw in ("properties", "methods", "events", "enumeration"):
                    if stack and stack[-1][0] == "classdef" and not re.match(r"[ \t]*+[=.]", masked[m.end() :]):
                        stack.append(["subblock", i, None])
                        opens += 1
                elif (
                    kw == "arguments"
                    and stack
                    and stack[-1][0] == "func"
                    and re.match(r"[ \t]*+(?:\([^)]*+\)[ \t]*+)?(?:;|$)", masked[m.end() :])
                ):
                    stack.append(["ctrl", i, None])
                    opens += 1
            elif m.group("ctrl") is not None:
                stack.append(["ctrl", i, None])
                opens += 1
            else:
                if stack:
                    stack.pop()
                closes += 1
        net_changes.append(opens - closes)

    for kind, _open_idx, next_func_idx in stack:
        if kind == "func" and next_func_idx is not None and next_func_idx > 0:
            net_changes[next_func_idx - 1] -= 1

    return net_changes, scope_lines


_SHELL_HEREDOC_OPENER = re.compile(r"<<-?[ \t]*['\"]?\\?([A-Za-z_]\w*)['\"]?")


def _blank_shell_heredoc_bodies(text: str) -> str:
    """Blank each shell heredoc body (opener and terminator lines stay, line count is kept).

    An opener counts only where `literal_shields` classes the `<<` as code, so `echo "<<EOF"` and a comment
    open nothing; a heredoc whose terminator never appears is left alone. #9640.
    """
    if "<<" not in text:
        return text
    mask = literal_shields.literal_mask(text, "shell")
    if mask is None or len(mask) != len(text):
        return text
    lines = text.split("\n")
    out: list[str] = []
    off = 0
    i = 0
    changed = False
    while i < len(lines):
        line = lines[i]
        out.append(line)
        start = off
        off += len(line) + 1
        i += 1
        m = _SHELL_HEREDOC_OPENER.search(line)
        if not m or "<<<" in line or mask[start + m.start()] != literal_shields.MASK_CODE:
            continue
        delim = m.group(1)
        end = next((k for k in range(i, len(lines)) if lines[k].strip() == delim), None)
        if end is None:
            continue
        for k in range(i, end):
            out.append(" " * len(lines[k]))
            off += len(lines[k]) + 1
        i = end
        changed = True
    return "\n".join(out) if changed else text


# #11121: which shell `test` words mean a framework depends on the file (docs/test_rule_contract.md, "Shell framework forms")
# Each finds only the command word; its argument is read by `_shell_argument_line`, so nothing backtracks across it
_SHELL_SOURCE_COMMAND = re.compile(r"(?<![^\n;&|{])[ \t]{0,200}(?:\.|source)(?=[ \t])", re.M)
_SHELL_BATS_LOAD = re.compile(r"^[ \t]{0,200}load(?=[ \t])", re.M)
_SHELL_IS_BATS = re.compile(
    r"\A#![^\n]{0,200}\bbats\b|^[ \t]{0,200}(?:@test[ \t]|bats_load_library\b|bats_require_minimum_version\b)", re.M
)
_SHELL_DEFINED_NAME = re.compile(
    r"^[ \t]*(?:function[ \t]+([^\s(){};]{1,200})|([^\s(){};=#'\"]{1,200})[ \t]{0,20}\([ \t]{0,20}\))", re.M
)
_SHELL_SHUNIT_ONLY = frozenset({"fail", "startSkipping", "endSkipping", "suite_addTest"})
_SHELL_SHUNIT_FIXTURES = frozenset({"setUp", "tearDown", "oneTimeSetUp", "oneTimeTearDown"})


def _shell_argument_line(text: str, start: int, end: int) -> str:
    """The rest of the command at `start`, up to a separator, 200 characters at most."""
    rest = text[start : min(end, start + 200)]
    for separator in "\n;&|":
        rest = rest.partition(separator)[0]
    return rest


def _shell_names_shunit(text: str, command: re.Match[str] | None, end: int) -> bool:
    """This `.` / `source` command names shunit2 before `end` (a `*helper*` file is not the framework)."""
    if command is None:
        return False
    argument = _shell_argument_line(text, command.end(), end)
    return "helper" not in argument and any(name in argument for name in ("shunit", "SHUNIT", "shUnit"))


def _shell_sources_shunit(text: str, start: int, end: int) -> bool:
    """Any source command in `text[start:end]` brings shunit2 in."""
    return any(_shell_names_shunit(text, c, end) for c in _SHELL_SOURCE_COMMAND.finditer(text, start, end))


def _shell_is_bats(text: str) -> bool:
    """A bats shebang, `@test` or bats builtin, or a `load` of a bats / test-helper file."""
    if _SHELL_IS_BATS.search(text):
        return True
    for m in _SHELL_BATS_LOAD.finditer(text):
        argument = text[m.end() : m.end() + 200].partition("\n")[0]
        if "bats" in argument or "test_helper" in argument:
            return True
    return False


def _shell_test_matches(code: str, matches: list[re.Match[str]]) -> list[re.Match[str]]:
    """Drop the shell `test` matches the file gives no framework evidence for.

    shunit2's `test*` / `setUp` declarations and `fail` / `startSkipping` need a file that sources shunit2; `run`,
    `load`, `skip`, `bats_*`, `assert_*` and `setup` need a bats file. A call of a name the file defines itself is
    the file's own, and a heredoc body is data.
    """
    body = _blank_shell_heredoc_bodies(code)
    shunit = _shell_sources_shunit(body, 0, len(body))
    bats = _shell_is_bats(body)
    defined = {m.group(1) or m.group(2) for m in _SHELL_DEFINED_NAME.finditer(body)}

    def _counts(m: re.Match[str]) -> bool:
        if body[m.start() : m.end()] != m.group(0):
            return False
        kind = m.lastgroup
        if kind is None:  # `@test`
            return True
        word = m.group(kind)
        if kind in ("decl", "fdecl"):
            if word.startswith("test") or word in _SHELL_SHUNIT_FIXTURES:
                return shunit
            return bats
        if kind == "source":
            return _shell_names_shunit(body, _SHELL_SOURCE_COMMAND.match(body, m.start()), len(body))
        if word in defined:
            return False
        if word == "shunit2" and _shell_sources_shunit(body, body.rfind("\n", 0, m.start()) + 1, m.end()):
            return False  # the source command already counted this line
        if kind == "word" or word in ("assert_eq", "assert_match"):
            return True
        if word in _SHELL_SHUNIT_ONLY and shunit:
            return True
        return bats and word not in _SHELL_SHUNIT_ONLY - {"fail"}

    return [m for m in matches if _counts(m)]


# #11121: a Java `test` call word (`assertEagerContext(`, `verify(`) the file declares as a method is the file's own helper, not a framework's
_JAVA_NOT_A_TYPE = frozenset({"return", "new", "throw", "else", "case", "yield", "assert", "do", "await", "in"})


def _java_test_matches(code: str, matches: list[re.Match[str]]) -> list[re.Match[str]]:
    """Drop the Java `test` calls of a name the file declares itself (the oracle's reading: `assertEagerContext(msg)` defined in the class).

    A name is declared when its bare occurrence (no `.` receiver) follows a type: `void assertX(`, `List<T> verify(`, `int[] expect(`.
    Every bare call of that name in the file is then the file's own, as is the declaration; a qualified call (`Assert.assertX(`) is not touched.
    """
    candidates: list[tuple[re.Match[str], str]] = []
    declared: set[str] = set()
    for m in matches:
        text = m.group(0)
        if not text.endswith("("):
            continue
        name = text[:-1].rstrip()
        if not name.isidentifier() and not name.replace("$", "_").isidentifier():
            continue
        before = code[max(0, m.start() - 120) : m.start()].rstrip()
        if before.endswith("."):
            continue
        candidates.append((m, name))
        i = len(before)
        while i > 0 and (before[i - 1].isalnum() or before[i - 1] in "_$"):
            i -= 1
        tail = before[i:]
        if before.endswith((">", "]")) or (tail and tail not in _JAVA_NOT_A_TYPE):
            declared.add(name)
    if not declared:
        return matches
    drop = {id(m) for m, name in candidates if name in declared}
    return [m for m in matches if id(m) not in drop]


_KOTLIN_IMPORT_LINE = re.compile(r"(?m)^[ \t]*import\b")

# #11121: a Kotlin declaration `fun [<T>] [Receiver.]name(`; Kotlin has no `;`, so only the `fun` keyword proves a declaration
_KOTLIN_FUN_DECL = re.compile(r"\bfun\s+(?:<[^>\n]{0,100}>\s*)?(?:[\w.<>?, ]{0,100}\.)?([A-Za-z_]\w{0,100})\s*\(")


def _kotlin_test_matches(code: str, matches: list[re.Match[str]]) -> list[re.Match[str]]:
    """Drop the Kotlin `test` calls of a name the file declares with `fun` (the file's own helper).

    The declaration, extension forms (`fun Foo.assertX(`) and generic forms (`fun <T> verify(`) included, and every
    bare call of the name are dropped; a qualified call (`mock.verify(`), a brace form and `@Test` are untouched.
    """
    decls = list(_KOTLIN_FUN_DECL.finditer(code))
    if not decls:
        return matches
    declared = {m.group(1) for m in decls}
    decl_starts = {
        m.start(1) for m in decls
    }  # an extension declaration's name follows a `.` but is still a declaration
    kept: list[re.Match[str]] = []
    for m in matches:
        text = m.group(0)
        if text.endswith("("):
            name = text[:-1].rstrip()
            if name in declared and (m.start() in decl_starts or code[max(0, m.start() - 1) : m.start()] != "."):
                continue
        kept.append(m)
    return kept


class StructuralExtractor:
    """
    GitGalaxy Structural Extractor (Primary Heuristic Logic & Function Mapper).

    PURPOSE: Performs AST-less analysis of executable logic streams to extract
    functional nodes, calculate complexity, and detect structural security signatures.

    DEFENSIVE ARCHITECTURE (Lexical Heuristics vs. AST Parsing):
    AST parsers often fail when encountering non-standard syntax, legacy dialects,
    or partially-broken codebases. This extractor utilizes Fluid State Counters
    and O(1) lexical masking to achieve high-fidelity node extraction at
    ~100,000 LOC/sec, maintaining high performance without requiring
    fully-compilable source code.

    ARCHITECTURE:
    1. Fluid State Counter: Dynamically swaps regex registries mid-file for embedded languages.
    2. Bucket Continuation: Accumulates secondary language hits into the primary vector.
    3. Integration Modes: Labels (A), Braces (B), Indentation (C), Keywords (D), Terminators (E).
    """

    # --- DYNAMIC SCHEMA FETCH ---
    # Directly mirrors the central registry to prevent schema drift
    UNIVERSAL_METRICS_SCHEMA = RECORDING_SCHEMAS.get("SIGNAL_SCHEMA", [])

    # Languages whose #if/#else preprocessor policy stack is honoured (#1720):
    # `_build_brace_safe_stream`'s macro shield (function-boundary path) and
    # `_blank_dead_preproc_branches` (count path, #2814) share this gate so the
    # two paths can never disagree about which family carries dead branches.
    _C_FAMILY_MACRO_LANGS = ("c", "cpp", "objective-c", "cs", "swift")

    # #1183: this used to be a hand-maintained duplicate of LENS_CONFIG's
    # HANDSHAKE_REGISTRY (gitgalaxy/standards/language_standards.py) that had
    # drifted out of sync -- it dropped the "^[ \t]*...\b" line-anchoring the
    # canonical config uses, so an unanchored "<script"/"<style" substring
    # matched even inside a string/regex literal (e.g. Python test fixture
    # data describing an embedded-JS trigger), permanently misrouting every
    # function for the rest of the file to the wrong language's rules.
    # Deriving directly from LENS_CONFIG keeps the two in permanent sync.
    # re.M is required for the "^" anchor to match at the start of any line
    # rather than only the start of the whole file -- without it, a genuine
    # mid-file "<script>" (the normal case) would never match either.
    # #2848: the compilation itself moved next to the patterns
    # (_lens_config.COMPILED_HANDSHAKE_REGISTRY) after the flags drifted a
    # second time -- prism.py and language_lens.py were still compiling their
    # own copies without re.M, so their partitioners only ever fired on a file
    # whose first byte opened the block. Entries carry #2549's `open_delimiter`.
    HANDSHAKE_REGISTRY: ClassVar[list[dict[str, Any]]] = COMPILED_HANDSHAKE_REGISTRY

    def _rules_of(self, lang_config: dict[str, Any]) -> dict[str, Any]:
        """`lang_config`'s rules, compiled (`_compiled_rules`) the first time this extractor reads them."""
        rules: dict[str, Any] = lang_config.get("rules", {})
        if id(rules) not in self._compiled_rule_ids:
            _compiled_rules(lang_config)
            if rules:  # an empty default `{}` is a temporary: its id may be reused by a real rules dict
                self._compiled_rule_ids.add(id(rules))
        return rules

    def __init__(
        self,
        lang_id: str,
        language_definitions: dict[str, Any],
        parent_logger: logging.Logger | None = None,
    ):
        if parent_logger:
            self.logger = parent_logger.getChild("splicer")
            self.logger.setLevel(parent_logger.level)
        else:
            self.logger = logging.getLogger("splicer")
            self.logger.setLevel(logging.INFO)

        self.primary_lang_id = lang_id.lower() if lang_id else "unknown"
        # The scanned file's raw lines; empty until an analysis sets them (comment_analysis is also called alone)
        self.raw_content_lines: list[str] = []
        # Java receiver typing (#3772): the current file's declared variable types
        self._file_declared_types: dict[str, str | None] | None = None
        self._js_field_namespaces: dict[str, str] = {}
        self._js_factories: Callable[[str], frozenset[str]] | None = None
        self._js_field_heads: dict[str, str] = {}
        self._js_module_values: dict[str, str] = {}
        # `literal_shields` copies of the current file's segments, shared by the class pass and the scope filters
        self._shielded_segments: dict[tuple[str, str], str] = {}
        # Pinned explicitly: LANGUAGE_DEFINITIONS (assigned to this same
        # attribute below, in the AUTO-HEAL branch) has no module-level
        # annotation, so mypy infers its instance-attribute type from that
        # massive nested literal instead of this constructor's declared
        # Dict[str, Any] param -- which doesn't support the plain .get()
        # calls this class relies on throughout.
        self.languages: dict[str, Any] = language_definitions

        lang_config: dict[str, Any] = self.languages.get(self.primary_lang_id, {})
        # #3914: the rule dicts this extractor has already compiled (by identity; self.languages keeps
        # them alive) -- the per-segment lookups below then cost a set probe, not a rules scan.
        self._compiled_rule_ids: set[int] = set()
        self.primary_rules: dict[str, Any] = self._rules_of(lang_config)
        self.primary_family = lang_config.get("lexical_family", "c_style_comment")
        # #3360: (unit, callees seen only on a nested header) pairs one segment's
        # slicing collects; _function_slice resolves them. None outside a slice.
        self._nested_decl_candidates: list[tuple[FunctionNode, set[str]]] | None = None
        # #3642 (C8): (unit, its block, its rules) for each unit one segment's
        # slicing scanned for calls; _function_slice resolves them.
        self._call_scans: list[tuple[FunctionNode, str, dict[str, Any]]] | None = None
        # The file's literal shields and keyword-method scans, by their arguments: each is a pure function of them, and
        # the file-level passes (coding_analysis per rule, the slicer, splice) ask for the same text several times.
        # Reset per file in `splice`.
        self._shield_memo: dict[tuple[Any, ...], Any] = {}
        # #5699: units (name, start line) that call their own bare name; a method of one keeps the call
        self._bare_self_units: set[tuple[str, int]] = set()
        # #5699: the subset of those whose header names a receiver (Go `func (s *S) f(`): a method with no enclosing class
        self._receiver_units: set[tuple[str, int]] = set()
        # #3772: overload languages: unit (name, start line) -> the argument counts of its bare calls to its own
        # name (a sibling overload, or `this(...)` in a constructor); the resolver keeps an edge only if a count
        # picks another overload, and prunes the call as recursion when it picks the unit itself
        self._overload_self_calls: dict[tuple[str, int], list[int]] = {}
        # #8161 (J1): the same calls' argument types (`calls_out_arg_types`)
        self._overload_self_arg_types: dict[tuple[str, int], list[list[str]]] = {}
        # #8161 (J1): the file's field types, primitives and arrays included (java_arg_types)
        self._java_field_values: dict[str, str | None] | None = None
        self._kt_file_index: overload_types.KotlinFileIndex | None = None
        self._c_obj_macro_calls: dict[str, tuple[frozenset[str], int, int]] = {}
        self._c_local_macro_calls: dict[str, tuple[frozenset[str], int, int]] = {}
        self._jsx_components: frozenset[str] = frozenset()  # #10124: names a JSX tag may call, per JS/TS file
        # #10124: the language of the segment being sliced; a JS/TS segment in a host file (`<script>` in html)
        # reads JS call forms although the host is the primary language
        self._scan_lang: str = self.primary_lang_id
        self._det_dispatch: dict[int, str] = {}  # #8151: det-port paragraph number -> method
        # #8161 (X5): the file's renamed imports, local name -> imported name (core/import_renames.py)
        self._name_renames: dict[str, str] = {}

        # #2728: the names this language's own `func_start` can synthesize from a
        # closed keyword alternation rather than capture from source. Empty for
        # every language whose rule can produce a real identifier -- see
        # `_closed_literal_capture`. Computed once here rather than per function.
        _fs = self.primary_rules.get("func_start")
        self._keyword_bucket_names: frozenset[str] = (
            _closed_literal_capture(_fs.pattern) if _fs is not None else frozenset()
        )

        # #2792: whether this language's scopes are cut by `_slice_by_terminator`,
        # which never captures a name from source at all -- it names each bucket
        # after the igniter keyword it matched. Read off the same registry the
        # slicer dispatches on (~2642), not hand-listed, so the two cannot drift.
        self._slices_by_terminator: bool = ScopeParsingRegistry.get_mode(self.primary_lang_id) == "mode_e"

        # #1949: `END-PERFORM`/`END-IF` were removed entirely -- both are block
        # *closers*, never a real function/paragraph-terminating statement in
        # any Mode A language, so no per-language exclusion can save them; a
        # COBOL paragraph's real trailing instructions were being dropped
        # whenever a nested `IF ... END-IF` happened to appear before them
        # (`language-crucible/data/cobol/cics-banking-sample-application-cbsa/BNKMENU.cbl:242`,
        # paragraph `PMM010.`). `RELINT` was also removed outright (not just
        # per-language-excluded) since AGC's own idiom commonly uses it to
        # *open* a long interrupt handler rather than close one
        # (`language-crucible/data/agc_assembly/apollo-11/AGC_BLOCK_TWO_SELF-CHECK.agc:303`,
        # routine `ELOOPFIN`) -- unlike `EXIT`/`RETURN` below, no Mode A
        # language in this corpus was observed using `RELINT` as a genuine
        # terminator, so there was no case worth preserving via the
        # per-language exclusion map instead.
        self.assembly_returns = re.compile(
            r"\b(?:TC\s+Q|TCF\s+Q|RETURN|RESUME|RET|RTS|JMP\s+LR|BLR|GOBACK|EXIT)\b",
            re.IGNORECASE,
        )

        # #1145: universal (not per-language) variable-declaration-shaped assignment
        # matcher -- same "one regex for every language" precedent as indent_tabs/
        # indent_spaces in coding_analysis(), since identifier casing is a lexical/
        # formatting property, not a language-semantic one that needs 59 hand-tuned
        # per-language regexes. Captures the identifier immediately before an
        # unguarded `=` (`(?!=)` excludes `==`), tolerating an optional bounded,
        # whitespace-terminated prefix -- this reaches the declared name whether
        # it's bare (`x = 5`), keyword-led (`let x = 5`), or C-style typed
        # (`Map<String,Integer> counterMap = ...`) without needing a type-keyword
        # enumeration. `[^=\n]{0,80}` is capped so its overlap with the adjacent
        # `[ \t]+` run (Rule 14) stays a small bounded constant, not unbounded --
        # confirmed linear (not quadratic) via a manual ReDoS scaling sweep.
        self._var_decl_pattern = re.compile(
            r"^[ \t]*+(?:[^=\n]{0,80}[ \t]++)?([A-Za-z_]\w{0,63})[ \t]*+=(?!=)",
            re.M,
        )

        self.CORE_MAPPING = {
            "branching": "branch",
            "io_ops": "io",
            "safety": "safety",
            "high_risk_execution": "high_risk_execution",
            "concurrency": "concurrency",
            "logic_flux": "state_mutation",
        }

        self.MAX_DEPTH = 50
        self.HANDSHAKE_LOOKAHEAD_LIMIT = _BODY_CUT_SPAN
        # #6266: a unit's brace scan is not an embedded-block scan. A 1,600-line C function is ~50 KB, so the
        # handshake limit cut it mid-body and every call past the cut was lost (doomretro M_Responder).
        self.BODY_LOOKAHEAD_LIMIT = 500000

        if self.primary_lang_id not in self.languages or "rules" not in self.languages.get(self.primary_lang_id, {}):
            try:
                from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

                # Apply the healed definitions to the instance state. cast():
                # despite self.languages being pinned to Dict[str, Any] above,
                # reassigning it from LANGUAGE_DEFINITIONS here re-narrows it
                # to LANGUAGE_DEFINITIONS' own (unannotated, wide) inferred
                # type for the rest of this branch -- confirmed via
                # reveal_type that .get() on it then returns `object`, not
                # Any. The cast forces it back to the declared type instead
                # of fighting that narrowing.
                self.languages = cast(dict[str, Any], LANGUAGE_DEFINITIONS)
                # renamed (not reusing lang_config): mypy rejects
                # re-annotating the same name twice in one scope.
                healed_lang_config: dict[str, Any] = self.languages.get(self.primary_lang_id, {})
                self.primary_rules = self._rules_of(healed_lang_config)
                self.primary_family = healed_lang_config.get("lexical_family", "c_style_comment")

                self.logger.warning(f"[AUTO-HEAL] Re-injected LANGUAGE_DEFINITIONS for '{self.primary_lang_id}'")
            except ImportError:
                pass

    def _effective_scope_filters(self, seg_lang: str, rules: dict[str, Any]) -> dict[str, str]:
        """A language's `_scope_filters` plus the stream default (2026-11-29): `outside_literals`
        for every code-stream family rule that does not read strings (`standards/string_evidence.py`).
        A rule the language already declares a filter for keeps it. Cached per language."""
        cache = self.__dict__.setdefault("_effective_filters_cache", {})
        cached = cache.get(seg_lang)
        if cached is not None:
            return cast(dict[str, str], cached)
        filters: dict[str, str] = dict(rules.get("_scope_filters") or {})
        for rule_name, _pattern, mapped_key, _gate, _line_gate in self._active_coding_rules(seg_lang):
            if rule_name not in filters:
                default = default_scope_filter(seg_lang, rule_name, mapped_key)
                if default:
                    filters[rule_name] = default
        if seg_lang in ("python", "embedded_python") and "state_mutation" in filters:
            # #11125: python's first binding is a declaration, not a write; both dialects share the syntax
            filters["state_mutation"] += "+python_first_binding"
        elif seg_lang in ("python", "embedded_python"):
            filters["state_mutation"] = "python_first_binding"
        cache[seg_lang] = filters
        return filters

    def _is_uncountable_slice(self, name: str) -> bool:
        """True when `name` is a slicer bucket label, never an author's identifier.

        The FUNCTION POPULATION test -- "how many functions does this file have,
        and what is the average one like". Two families qualify, and both are
        names the slicer synthesized rather than captured from source:

          * the placeholder names no source language can produce
            (`_UNCOUNTABLE_SLICE_NAMES`, #2691);
          * Mode E's per-statement buckets, for a language that actually slices
            that way -- sqlite `CREATE_Statement`/`Declarative_Block` (#2792).
            `_slice_by_terminator` never captures a name from source at all: it
            cleaves on the terminator and labels each bucket after the igniter
            keyword it matched, so the count scales with statement volume rather
            than with the program, and six per-function descriptors divided by
            it (`avg_func_loc`, `avg_func_complexity`, `func_complexity_gini`,
            `func_internal_density`, `avg_func_args`, `max_func_complexity`).
            sqlite recorded 31 functions against a 13-function planted program.

        #2728's third family -- the closed-literal keyword buckets, dockerfile
        `RUN`, css `@media`, html `script` -- is deliberately NOT here, and
        #2792 re-tested that rather than inheriting it. See `_ALTERNATION_ONLY`'s
        comment for the measurement: those names are grammar-recognised
        constructs, so dropping them from the population drops them from
        `function_data` and takes css from 25/25 function precision to 0.

        Both families were already excluded from the orphan and duplicate checks
        on this exact reasoning (#2547); only the first was excluded from the
        population before #2792.

        The slice keeps existing and its signals are still counted at file level:
        only its membership in the population was ever wrong. Deliberately
        narrower than `_is_synthetic_satellite_name` -- see
        `_UNCOUNTABLE_SLICE_NAMES` and `_MODE_E_SYNTHETIC_NAME` for why "Main"
        and a bare `<KEYWORD>_Statement` shape are not enough on their own.
        """
        if name in _UNCOUNTABLE_SLICE_NAMES:
            return True
        if not self._slices_by_terminator:
            return False
        # The truncation suffixes ARE stripped for the Mode E family and
        # deliberately NOT for `_UNCOUNTABLE_SLICE_NAMES` above. #2691 kept them
        # because "Main_[Truncated]" is a real function that ran off the end of
        # the file -- a diagnostic about real code. A synthesized LABEL has no
        # such reading: "Declarative_Block_[Unterminated]" is the same bucket
        # name as "Declarative_Block", and whether the statement was terminated
        # says nothing about whether anyone wrote an identifier. Left
        # unstripped, sqlite's `main.sql` kept exactly one phantom function out
        # of 31, and the count could never reach the honest 0 that lets the cell
        # be reported as n/a at all (keyword-rosetta#2795 condition 4).
        base = name
        for suffix in _SYNTHETIC_SATELLITE_SUFFIXES:
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
        return bool(_MODE_E_SYNTHETIC_NAME.fullmatch(base))

    def splice(
        self,
        code_stream: str,
        comment_stream: str,
        confidence: float = 1.0,
        profile_regex: bool = False,
        raw_content: str = "",
        positional_comment_stream: str = "",
    ) -> dict[str, Any]:
        """Executes the structural regex pass over refracted code streams.

        #2908 Phase 2: `positional_comment_stream`, when given, is prism.py's
        `split_positional_comment_stream` output -- a line-number-aligned
        counterpart of `comment_stream` (which loses line correspondence by
        joining every segment's stripped comments into one blob). Used only
        to anchor `is_documented`'s positional `doc`-rule pass; every
        existing stream/count above is unchanged. Defaults to "" so callers
        that don't pass it (tests, manual invocations) behave exactly as
        before -- the positional pass then just finds no matches.
        """
        self.raw_content_lines = raw_content.splitlines() if raw_content else []
        self._shielded_segments = {}
        self._shield_memo = {}
        # The positional comment passes call re/str methods on this stream directly
        # (outside the doc pass's try). A caller with a stubbed Prism hands in a
        # non-str; read that as "no positional surface", as "" already is.
        if not isinstance(positional_comment_stream, str):
            positional_comment_stream = ""
        regex_telemetry: dict[str, float] = {}
        # #8161 (X5): the file's renamed imports, for every slicer (brace and indentation languages alike)
        self._name_renames = (
            import_renames(self.primary_lang_id, self._apply_literal_shield(code_stream, self.primary_lang_id))
            if self.primary_lang_id in RENAME_LANGS
            else {}
        )

        # We always extract the metadata first, even for Unparsable Artifacts
        ghost_meta = self._decode_comment_stream(comment_stream)

        # ---> THE ECOSYSTEM GRAVITY OVERRIDE <---
        # If the broader ecosystem safely locked a contested file (like a .h header)
        # into a C-family language, we trust the gravity and artificially boost the confidence.
        # This prevents pure-macro headers from falling below the 0.42 floor and vanishing into Unparsable Artifacts.
        if self.primary_lang_id in ["c", "cpp", "objective-c"]:
            confidence = 1.0

        # 1. The Custom Unparsable Artifact Bypass & Prose Deflection
        # Rejects unverified artifacts AND Static Assets before wasting compute
        # #694: yaml/json/csv used to sit here too, treated like pure prose --
        # but unlike plaintext (empty rules dict, genuinely nothing to gain),
        # they have real non-empty rules dicts AND prism.py already populates
        # their code_stream correctly (none of the three go through prism.py's
        # Prose Bypass, unlike markdown -- see #691). signal_processor.py's own
        # doc_languages set already excludes all three, correctly treating them
        # as real structured content that can carry genuine risk signal (a
        # malicious package.json postinstall script, a `rm -rf /` in a CI
        # yaml). This gate was the one place still treating them as prose;
        # removing them lets them fall through to the normal code_stream path
        # below, same as every real code language.
        if confidence < 0.42 or self.primary_lang_id in ("plaintext",):
            self.logger.debug(
                f"[DIAGNOSTIC] Bypass triggered (Conf: {confidence:.2f} | Lang: {self.primary_lang_id}). Relegating to Unparsable Artifacts."
            )
            return {
                "equations": {},
                "functions": [],
                "logic_density": 0.0,
                "sum_fxn_impact": 0.0,
                "total_control_flow_ratio": 0.0,
                "metadata": ghost_meta,
            }

        # 1b. Markdown Prose Deflection (Issue #691)
        # Markdown has no functions/control-flow to run coding_analysis against
        # (prism.py's Prose Bypass always routes its entire content into
        # comment_stream, leaving code_stream empty), but it DOES have real
        # structural signatures (lit_code_blocks/lit_diagrams/lit_headers/
        # lit_links) that live in comment_stream. Route it through
        # comment_analysis instead of the blanket empty-return the other
        # prose/structured-data languages above still get -- this leaves
        # coding_loc/doc_loc semantics (and everything downstream of them)
        # completely untouched, since we never touch code_stream here.
        if self.primary_lang_id == "markdown":
            counts = dict.fromkeys(self.UNIVERSAL_METRICS_SCHEMA, 0)
            counts = self.comment_analysis(comment_stream, self.primary_lang_id, counts)
            return {
                "equations": counts,
                "functions": [],
                "logic_density": 0.0,
                "sum_fxn_impact": 0.0,
                "total_control_flow_ratio": 0.0,
                "metadata": ghost_meta,
            }

        if not code_stream:
            return {
                "equations": {},
                "functions": [],
                "logic_density": 0.0,
                "sum_fxn_impact": 0.0,
                "total_control_flow_ratio": 0.0,
                "metadata": ghost_meta,
            }

        # --- THE ANTI-REDOS SHIELD (Line Length Limiter) ---
        # Identifies absurdly long continuous lines (Make .depend files, C hex arrays)
        # and blanks them out before they reach the regex engine. Neutralizes Catastrophic
        # Backtracking while perfectly preserving the file's geometry (mass and LOC).
        # #7501: ... except a line of dense hand-written source in a compiled language (functions
        # defined inline, up to DENSE_LINE_MAX chars), which carries the file's definitions.
        dense_lang = self.primary_lang_id in DENSE_LANGS
        safe_lines = []
        for line in code_stream.split("\n"):
            if len(line) > 1500 and not (dense_lang and defines_inline(line)):
                # Preserve indentation and inject a single safe char so it isn't counted as a blank line
                indent = len(line) - len(line.lstrip())
                safe_lines.append(" " * indent + "x" + " " * (len(line) - indent - 1))
            else:
                safe_lines.append(line)
        code_stream = "\n".join(safe_lines)

        try:
            line_count = sum(1 for l in code_stream.splitlines() if l.strip())

            # #2774: offsets of every function name a `_visibility_export` rule
            # captures, computed once per file. `_is_orphan` discounts these so
            # an export statement stops reading as a call. Languages that do not
            # declare either rule get an empty set and behave exactly as before.
            #
            # #2823: `_visibility_export` captures ONE name per match, which is
            # the whole export statement for `export -f foo` and its four
            # siblings but cannot express a Haskell module header, where a
            # single pair of parens holds an arbitrary number of exported names.
            # `_visibility_export_list` is the plural form: every capture group
            # is a REGION holding exported names, and the engine records the
            # start offset of each name token inside it. Splitting the two keys
            # rather than generalising the first keeps the exact-capture
            # languages byte-identical -- assembly's `.global .foo` and ruby's
            # `module_function :save!` name functions whose first character a
            # generic tokenizer would not treat as a name start.
            export_name_starts = frozenset(self._export_declaration_offsets(code_stream))

            # #2908 Phase 2: is_public source B -- the export-list NAME set
            # (not just offsets). #2915's case-insensitive-import languages
            # resolve identifiers case-foldedly elsewhere in the pipeline
            # (network_risk_sensor.py's Contextual Baseline Fix Stage 1c);
            # the same fold applies here so e.g. cobol's `COPY A.`-style
            # case-insensitive naming doesn't miss an export declared in a
            # different case than the function's own header.
            _fold_names = self.primary_lang_id in CASE_INSENSITIVE_IMPORT_LANGS
            export_declared_names = {
                (n.casefold() if _fold_names else n) for n in self._export_declared_names(code_stream)
            }

            # #2908 Phase 2, D3: the positional `doc`-rule pass. Built from
            # `positional_comment_stream` (prism.py's line-number-aligned
            # counterpart of `comment_stream`) rather than `comment_stream`
            # itself, which loses line correspondence by joining every
            # segment's stripped comments into one blob (see
            # docs/risk_documentation_contract.md D3). Records each match's
            # END line, 1-indexed, corresponding to the original file --
            # `is_documented` below tests each unit's header window against
            # this same list. Uses the primary language's own `doc` rule,
            # matching how `comment_analysis` already reads `self.primary_lang_id`
            # rather than per-segment rules.
            #
            # #2908 Phase 2 follow-up: ALSO scans `code_stream`, not just the
            # comment surface. `equations["doc"]` (the FILE-LEVEL count
            # `comment_analysis` feeds) was already the sum of a comment_
            # stream pass (comment_analysis) AND a code_stream pass --
            # `coding_analysis`'s own generic per-rule loop runs every rule
            # in the language's `rules` dict, "doc" included, against each
            # segment of `code_stream` too, with no comment-vs-code
            # distinction at all. Confirmed on keyword-rosetta's powershell
            # main.ps1 (expected_signals.json: `"doc": 1`): its `.SYNOPSIS`
            # plant line carries no `#`/`<#`/`#>` delimiter at all -- a
            # genuinely bare, un-commented line -- yet the file's own `doc`
            # equation already reads 1, entirely from the code_stream pass
            # (comment_stream never contains it). A positional pass that
            # only ever looked at the comment surface would then structurally
            # disagree with the file-level count it is the per-unit form of.
            # `code_stream` is already line-number-aligned with the original
            # file for the same reason `positional_comment_stream` is (prism.py
            # blanks a stripped comment to an equal run of newlines, never
            # deleting the line break) -- no new stream is needed, just a
            # second pattern pass over a stream `splice()` already has.
            doc_positional_end_lines: list[int] = []
            _primary_rules = self._rules_of(self.languages.get(self.primary_lang_id, {}))
            _doc_pattern = _primary_rules.get("doc")
            # #9807: a language that reads a doc comment as a BLOCK directly above a declaration (Go) counts it from the raw text
            _doc_block_lines = self._doc_block_end_lines(self.primary_lang_id)
            if _doc_block_lines is not None:
                doc_positional_end_lines = _doc_block_lines
            elif _doc_pattern is not None:
                _doc_end_lines: set[int] = set()
                for _doc_stream in (positional_comment_stream, code_stream):
                    if not _doc_stream:
                        continue
                    _doc_matches = (
                        _doc_pattern.finditer(_doc_stream)
                        if hasattr(_doc_pattern, "finditer")
                        else re.finditer(str(_doc_pattern), _doc_stream)
                    )
                    _doc_end_lines.update(_doc_stream.count("\n", 0, m.end()) + 1 for m in _doc_matches)
                doc_positional_end_lines = sorted(_doc_end_lines)

            # Positional comment-rule pass for function-grain hit_vector attribution:
            # `comment_analysis` counts `dead_code`, `doc`, `ownership`, `planned_debt`,
            # `fragile_debt`, and `spec_exposure` over `comment_stream` at file grain only,
            # while `coding_analysis` builds `segment_spatial_maps` over `code_stream` (where
            # comments were blanked to newlines). Record the 1-indexed start line of each
            # comment-surface match in `positional_comment_stream` so each function's
            # `hit_vector` receives the comment-stream hits that fall inside its `[start_line,
            # end_line]` span (plus header-anchored `doc` matches in `[start_line - k, start_line]`),
            # without altering `keyword_density` (which `_calculate_block_metrics` computes
            # from code-stream hits before this pass runs).
            comment_positional_lines: dict[str, list[int]] = {}
            # has_header_comment's inputs (contract §8): the line-aligned comment
            # surface and the language's own commented-out-code rule.
            _header_pos_lines = positional_comment_stream.split("\n") if positional_comment_stream else []
            _dead_code_pattern = _primary_rules.get("dead_code")
            if positional_comment_stream:
                _pos_newlines = [m.start() for m in re.finditer(r"\n", positional_comment_stream)]
                for _c_rule in ("dead_code", "doc", "ownership", "planned_debt", "fragile_debt", "spec_exposure"):
                    _c_pat = _primary_rules.get(_c_rule)
                    if _c_pat is None:
                        continue
                    if _c_rule == "doc" and _doc_block_lines is not None:
                        continue  # the block scan's end lines are attached below
                    _c_key = self.CORE_MAPPING.get(_c_rule, _c_rule)
                    try:
                        _c_matches = (
                            _c_pat.finditer(positional_comment_stream)
                            if hasattr(_c_pat, "finditer")
                            else re.finditer(str(_c_pat), positional_comment_stream)
                        )
                        _c_lines = [
                            (
                                bisect.bisect_left(_pos_newlines, m.end()) + 1
                                if _c_rule == "doc"
                                else bisect.bisect_left(_pos_newlines, m.start()) + 1
                            )
                            for m in _c_matches
                        ]
                        if _c_lines:
                            comment_positional_lines[_c_key] = sorted(_c_lines)
                    except Exception as e:
                        self.logger.error(f"[DIAGNOSTIC] Positional comment regex failure in '{_c_rule}': {e}")

            # Marker positions (the debt ledger, #8534): where each planned (TODO) and fragile (HACK, FIXME, XXX) marker
            # sits and what its comment line says. The counts above already reach function_data; the lines and text did
            # not, so a marker could not be followed from one scan to the next. DB-only: see record_keeper debt_marker.
            debt_markers: list[dict] = []
            for _d_key, _d_class in (("planned_debt", "planned"), ("fragile_debt", "fragile")):
                for _d_line in sorted(set(comment_positional_lines.get(_d_key, ()))):
                    _d_text = _header_pos_lines[_d_line - 1].strip() if 0 < _d_line <= len(_header_pos_lines) else ""
                    debt_markers.append({"line": _d_line, "class": _d_class, "text": _d_text[:200]})
            debt_markers.sort(key=lambda m: (m["line"], m["class"]))

            # #2806: does this language reach its callable units BY NAME? The
            # census below is a name-reference test and nothing else can be
            # built from a single file's text -- so where the language has no
            # invoke-by-name form at all, the question it answers is not the
            # question it is read as answering, and the honest count is no
            # count. A registry declares that with
            # `invocation_model: "positional"`; every other language keeps the
            # default and is unchanged by construction. See
            # `docs/unreferenced_by_name_contract.md`, corollary 4.
            names_its_callees = (
                self.languages.get(self.primary_lang_id, {}).get("invocation_model", INVOCATION_BY_NAME)
                != INVOCATION_POSITIONAL
            )

            # --- EXISTING STRUCTURAL PIPELINE ---
            segments = self._partition_segments(code_stream, self.primary_lang_id)

            equations, mitigation_telemetry, segment_spatial_maps, extracted_parents, threat_locations = (
                self.coding_analysis(segments, regex_telemetry if profile_regex else None)
            )

            if extracted_parents:
                # Store the top 3 parent entities to prevent massive string bloat on huge files
                ghost_meta["parent_entity"] = ", ".join(list(dict.fromkeys(extracted_parents))[:3])

            # #11125: dropped first bindings are not writes, but they still show the file is code (see below)
            first_bindings = mitigation_telemetry.pop("first_bindings", 0)

            equations = self.comment_analysis(comment_stream, self.primary_lang_id, equations)
            if _doc_block_lines is not None:
                # #9807: the file-level doc count is the block scan's, not the comment stream's line count
                equations[self.CORE_MAPPING.get("doc", "doc")] = len(_doc_block_lines)
                if _doc_block_lines:
                    comment_positional_lines[self.CORE_MAPPING.get("doc", "doc")] = list(_doc_block_lines)

            functions, sum_fxn_impact = self._function_slice(
                segments,
                segment_spatial_maps,
                mitigation_telemetry,
                regex_telemetry if profile_regex else None,
            )

            # ---> NEW: FAST CLASS EXTRACTOR & FUNCTION LINKAGE <---
            classes: list[_ClassInfoWithBounds] = []
            # #1264: for the verified-clean languages in
            # _CLASS_START_NAMED_EXTRACTION_LANGS, use each language's own
            # `class_start` rule -- the same rule func_start already consults
            # correctly a few lines up -- instead of one hardcoded, language-
            # agnostic regex (`class|struct|interface|trait|enum` behind a
            # single-slot `export|public|abstract` modifier). That fallback
            # silently produced 0% class recall for any language whose OOP
            # keyword isn't in that fixed set (Fortran's MODULE/TYPE,
            # Solidity's contract/library) or whose modifier grammar allows
            # more than one word/isn't in that 3-word list (Apex's "public
            # with sharing", C#'s "internal sealed partial"). Everyone else
            # stays on the legacy fallback until their own class_start is
            # hardened for this use (see the frozenset's comment).
            rules = self._rules_of(self.languages.get(self.primary_lang_id, {}))
            if (
                "class_start" in rules and rules["class_start"] is None
            ) or self.primary_lang_id in _CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS:
                # No rule at all, or a rule whose matches are not named entities
                # (#1295: css selectors, html tags -- see
                # _CLASS_EXTRACTION_OUT_OF_SCOPE_LANGS). Both mean "nothing to put in
                # class_data", and the second must skip the legacy fallback too rather
                # than rely on it happening to miss.
                class_matches = []
                class_start_groups = 0
            else:
                class_start_pattern = (
                    rules.get("class_start") if self.primary_lang_id in _CLASS_START_NAMED_EXTRACTION_LANGS else None
                )
                if class_start_pattern is not None:
                    class_matches = list(class_start_pattern.finditer(code_stream))
                    # class_start regexes vary in capture-group shape across
                    # these languages -- most have a mandatory group 1 (the
                    # name) and an optional group 2 (a single inheritance
                    # parent), but Fortran uses alternation where the name lands
                    # in EITHER group 1 or group 2 depending on which branch
                    # fired. Resolved per-match below rather than assumed here.
                    class_start_groups = class_start_pattern.groups
                else:
                    # Legacy fallback: one hardcoded regex catching the common
                    # `[modifier] (class|struct|interface|trait|enum) Name`
                    # shape, for every language not yet verified safe to extract
                    # named classes from its own class_start rule.
                    class_start_pattern = re.compile(
                        r"^\s*(?:export\s+|public\s+|abstract\s+)?(?:class|struct|interface|trait|enum)\s+([a-zA-Z0-9_]+)"
                        r"(?:\s*(?:\(|extends\s+|implements\s+|:\s*)([a-zA-Z0-9_]+))?",
                        re.MULTILINE,
                    )
                    class_matches = list(class_start_pattern.finditer(code_stream))
                    class_start_groups = 2

            # #1040: a flat "ends at the next class match" boundary truncates
            # an outer class's scope the instant it contains a nested class,
            # since the nested class's own `class` keyword becomes that "next
            # match". Resolve each class's real end via brace-depth (or, for
            # indentation-scoped languages, dedent-depth) tracking instead --
            # same dispatch this engine already uses for Mode B vs Mode C
            # function slicing -- so a nested class's body is correctly
            # consumed as part of its enclosing class rather than cutting it
            # off early. Computed unconditionally (not just when class_matches
            # is non-empty) so class_safe_stream/use_indentation_scoping are
            # never referenced uninitialized below.
            lang_family = self.languages.get(self.primary_lang_id, {}).get("lexical_family", "c_style_comment")
            # #3377: a Ruby class body closes with an `end` at the class's own
            # indentation, so dedent finds it; the brace search stopped at the
            # first `{` (a hash or a block) and left every method classless.
            use_indentation_scoping = self.primary_lang_id in (
                "python",
                "embedded_python",
                "yaml",
                "ruby",
                "crystal",
                # #9200: a struct / object body is the lines indented under its header (a Julia
                # `module` whose body is not indented therefore owns nothing).
                "julia",
                "nim",
            ) or lang_family in (
                "single_line_only",
                "multi_style_dash",
                "recursive_block_sql",
            )
            # #9200: only julia / nim need their own quote rule here (`a'`, `5'i32`)
            quote_lang = self.primary_lang_id if self.primary_lang_id in ("julia", "nim") else None
            if self.primary_lang_id in ("ruby", "crystal"):
                # #10123: heredoc, multi-line string, `%` and regex text declares no class, mixin or method, and
                # a line of it at column 0 closes no body
                class_safe_stream = self._shielded_segment(code_stream, self.primary_lang_id)
                class_matches = [m for m in class_matches if self._starts_in_code(m, class_safe_stream, code_stream)]
            else:
                class_safe_stream = (
                    self._build_indentation_safe_stream(code_stream, quote_lang)
                    if use_indentation_scoping
                    else self._build_brace_safe_stream(code_stream, self.primary_lang_id)
                )

            # #PERF: the class loop below converts raw string indices to line
            # numbers. `code_stream.count("\n", 0, idx)` is O(len(code_stream))
            # per call, so doing it per class was O(classes x filesize) -- part
            # of the same O(N^2) family as the orphan scan. Precompute the
            # newline offsets once; each lookup is then an O(log n) bisect.
            # bisect_left(offsets, idx) == count of "\n" strictly before idx ==
            # code_stream.count("\n", 0, idx), so `+ 1` still yields the line.
            _nl_offsets: list[int] = []
            _p = code_stream.find("\n")
            while _p != -1:
                _nl_offsets.append(_p)
                _p = code_stream.find("\n", _p + 1)

            def _line_at(idx: int) -> int:
                return bisect.bisect_left(_nl_offsets, idx) + 1

            column0 = (
                _ruby_column0_mixins(class_safe_stream) if self.primary_lang_id in ("ruby", "crystal") else []
            )  # #10123

            class_body_spans: dict[int, tuple[int, int]] = {}
            # #10123: (module, first line, end line) of each `class_methods do` block, whose defs are class-level
            class_level: list[tuple[str, int, int]] = []
            define_spans = _c_directive_spans(code_stream) if self.primary_lang_id in ("c", "cpp") else []
            for i, match in enumerate(class_matches):
                if define_spans and any(lo <= match.start() < hi for lo, hi in define_spans):
                    continue
                if self.primary_lang_id == "cpp":
                    if not _cpp_class_has_body(code_stream, match.end()):
                        continue
                elif self.primary_lang_id in _CLASS_START_REQUIRES_BODY_ANCHOR:
                    lookahead = code_stream[match.end() : match.end() + 200]
                    anchor_match = re.search(r"^[^\{;,)=]{0,200}?([\{;,)=])", lookahead)
                    if not anchor_match or anchor_match.group(1) != "{":
                        continue

                name_group_idx, name, inheritance = _resolve_class_start_match(match, class_start_groups)

                # sqlite's class_start captures all three SQLite quoted-identifier
                # styles ("name", `name`, [name]) with the quote characters left
                # INSIDE the capture group on purpose -- epic #813/#836 kept them
                # in a single group rather than adding numbered sub-groups, to
                # preserve the "group 2 == inheritance parent" convention every
                # other allowlisted language relies on. Strip a matched
                # surrounding pair here so the stored name is the bare identifier,
                # matching how ctags, SQLite itself, and the tri-comparison ledger
                # refer to the table (`CREATE TABLE "User"` -> `User`).
                # db2_sql (#2511) reuses the same convention with its one
                # delimited-identifier style (double quotes only).
                if (
                    self.primary_lang_id in ("sqlite", "db2_sql", "postgresql")
                    and name
                    and len(name) >= 2
                    and (name[0], name[-1]) in (('"', '"'), ("`", "`"), ("[", "]"))
                ):
                    name = name[1:-1]

                # #2439: Lua has no `class` keyword. The `---@class Name` (LuaLS
                # annotation) alternative of lua's class_start is an explicit
                # declaration -- always real. The `Name = {` alternative is a
                # heuristic for the proto-table OOP idiom and also fires on plain
                # Capitalised DATA tables (`local FISH = { ... }` Game-of-Life
                # patterns, `local Arr = {}`, one-letter test fixtures). Keep a
                # `Name = {` match only when a proto-table "tell" -- a method
                # definition on it, an `__index` wire-up, a `setmetatable(...,
                # Name)`, or a `Name.new` / `Name:new` -- appears within a bounded
                # window after it. tree-sitter-lua and ctags both structurally
                # report 0 lua classes, so there is no ground-truth tool to catch
                # this; the tri-comparison `agree[gitgalaxy]_vs[ctags,tree_sitter]`
                # shape is the only signal.
                if self.primary_lang_id == "lua" and name and name_group_idx != 1:
                    _n = re.escape(name)
                    _window = code_stream[match.end() : match.end() + 2500]
                    _tell = re.compile(
                        r"\bfunction[ \t]+" + _n + r"[ \t]*[.:]"
                        r"|\b" + _n + r"[ \t]*\.[ \t]*__index\b"
                        r"|\bsetmetatable[ \t]*\([^()]*,[ \t]*" + _n + r"\b"
                        r"|\b" + _n + r"[ \t]*[.:][ \t]*new\b"
                    )
                    if not _tell.search(_window):
                        continue

                # Anchored on the class NAME's own position, not
                # match.start(0): a pattern's leading optional whitespace/
                # annotation/modifier span can itself swallow a blank line
                # sitting before the keyword, landing match.start(0) on that
                # blank line instead of the declaration's real line -- which
                # would corrupt the brace/indent-depth math below. The name
                # always sits on the class's own line, so it's a reliable
                # anchor whenever one was captured; falls back to
                # match.start(0) for the handful of languages whose
                # class_start captures no name (anonymous structs, etc.).
                start_idx = match.start(name_group_idx) if name_group_idx else match.start(0)
                # Old flat boundary, now used only as a fallback for brace-less
                # forward declarations where no real body can be located.
                fallback_end_idx = class_matches[i + 1].start() if i + 1 < len(class_matches) else len(code_stream)
                if self.primary_lang_id in ("abap", "dockerfile"):
                    # #1907: ABAP has no brace-delimited class bodies at all
                    # (IMPLEMENTATION. ... ENDCLASS.), but DOES have string-
                    # template interpolation syntax (`|Object { name }|`)
                    # containing real `{`/`}` that _build_brace_safe_stream
                    # doesn't know to shield (it only understands `"`/`'`/
                    # backtick-style quoting). The brace search below would
                    # mistake that interpolation brace for the class's real
                    # body opener and truncate the scope after the first
                    # couple of methods. ABAP classes are never nested, so
                    # the flat "next class match, or EOF" fallback is always
                    # correct here -- skip the brace search entirely.
                    # #1974: Dockerfile shares this exact problem with its own
                    # `${VAR}` template-substitution braces. Build stages are
                    # never nested, so skip the brace search entirely here too.
                    end_idx = fallback_end_idx
                else:
                    end_idx = self._resolve_class_scope_end(
                        class_safe_stream, start_idx, fallback_end_idx, use_indentation_scoping
                    )

                # Convert raw string indices to line numbers for spatial bounding
                # (O(log n) bisect over precomputed newline offsets; see _line_at)
                start_line = _line_at(start_idx)
                end_line = _line_at(end_idx)
                # If end_idx sits exactly at the start of a new line (the
                # indentation resolver's dedent point, or the flat fallback,
                # both land there by construction) that line belongs to
                # whatever comes *next* -- a sibling method after a nested
                # class dedents, or the next class's own header -- not to
                # this class, so don't count it as part of this class's range.
                if 0 < end_idx <= len(code_stream) and code_stream[end_idx - 1] == "\n":
                    end_line -= 1

                classes.append(
                    {
                        "name": name,
                        "inheritance": inheritance,
                        "_start_line": start_line,
                        "_end_line": end_line,
                        "method_count": 0,
                        "state_entanglement": 0.0,
                    }
                )
                class_body_spans[id(classes[-1])] = (start_idx, end_idx)
                if self.primary_lang_id == "php" and not inheritance:
                    # #8161 (PR 5): `class C extends B` and the traits its body `use`s, so `$this->m()` walks to
                    # an inherited (or trait) method
                    classes[-1]["inheritance"] = _php_class_parents(class_safe_stream, match.end(), end_idx)
                elif self.primary_lang_id == "ruby" and not name.startswith("<<"):
                    # #3641: mixed-in modules come before the superclass, as Ruby looks them up
                    outside = [
                        (at, v, mods) for at, t, v, mods in column0 if t and _ruby_target_is(t, name, class_safe_stream)
                    ]
                    classes[-1]["inheritance"] = (
                        _ruby_class_mixins(class_safe_stream, start_idx, end_idx, outside=outside) + inheritance
                    )
                    # #10123: a prepended module answers before the class's own methods; `inheritance` keeps it as an ancestor
                    prepends = _ruby_class_mixins(
                        class_safe_stream, start_idx, end_idx, ("prepend",), [o for o in outside if o[1] == "prepend"]
                    )
                    if prepends:
                        classes[-1]["prepends"] = prepends
                    for kind, lo, hi in _ruby_concern_blocks(class_safe_stream, start_idx, end_idx):
                        if kind == "class_methods":
                            class_level.append((name, _line_at(lo), _line_at(hi)))
                            continue
                        held = _ruby_class_mixins(class_safe_stream, lo, hi, ("include",))
                        if held:
                            classes[-1]["concern_includes"] = held + classes[-1].get("concern_includes", [])
                        held = _ruby_class_mixins(class_safe_stream, lo, hi, ("prepend",))
                        if held:
                            classes[-1]["concern_prepends"] = held + classes[-1].get("concern_prepends", [])
                elif self.primary_lang_id == "crystal":
                    classes[-1]["inheritance"] = _crystal_class_ancestors(
                        class_safe_stream, start_idx, match.end(), end_idx
                    )
                elif self.primary_lang_id == "dart":
                    classes[-1]["inheritance"] = _dart_class_parents(
                        class_safe_stream, match.end(1), end_idx, "mixin " in match.group(0)
                    )
                elif self.primary_lang_id == "solidity" and not inheritance:
                    classes[-1]["inheritance"] = _solidity_class_parents(class_safe_stream, match.end(), end_idx)
                elif self.primary_lang_id == "kotlin" and not inheritance and name != "Anonymous_Class":
                    classes[-1]["inheritance"] = _kotlin_class_parents(class_safe_stream, match.end(), end_idx)
                elif self.primary_lang_id == "cpp" and name != "Anonymous_Class":
                    cpp_parents = _cpp_class_parents(class_safe_stream, match.start(), end_idx)
                    if cpp_parents:
                        classes[-1]["inheritance"] = cpp_parents

            # #8161 (R1): Rust methods live in `impl` blocks, which are no class rows: (start line, end line,
            # owner) of each, so a method there is owned by its type (`impl Tr for X` -> X) like a class's
            impl_spans: list[tuple[int, int, str]] = []
            if self.primary_lang_id == "rust":
                for m in _RUST_IMPL_HEADER.finditer(class_safe_stream):
                    limit = min(m.end() + 2000, len(class_safe_stream))
                    found = _rust_header_end(class_safe_stream, m.end(), limit)
                    if found is None or found[1] != "{":
                        continue
                    impl_head = _rust_impl_owner(class_safe_stream[m.end() : found[0]])
                    if impl_head is None:
                        continue
                    end_idx = self._find_balanced_end(class_safe_stream, found[0], "{", "}")
                    end_line = _line_at(end_idx)
                    if 0 < end_idx <= len(code_stream) and code_stream[end_idx - 1] == "\n":
                        end_line -= 1
                    impl_spans.append((_line_at(m.end()), end_line, impl_head[0]))
            elif self.primary_lang_id == "objective-c":
                for m in _OBJC_IMPL_HEADER.finditer(class_safe_stream):
                    end_m = _OBJC_END.search(class_safe_stream, m.end())
                    end_idx = end_m.end() if end_m else len(class_safe_stream)
                    impl_spans.append((_line_at(m.start(1)), _line_at(end_idx), m.group(1)))

            # ---> LINK FUNCTIONS TO CLASSES & CALCULATE CLASS PHYSICS <---
            # Assign each function to its innermost (most specific) enclosing
            # class first. Nesting-aware scopes mean an outer class's span now
            # correctly contains everything a nested class's span also contains
            # -- so without this step, a nested class's methods would double-
            # count toward every enclosing outer class too, not just the nested
            # class itself.
            class_methods_by_id: dict[int, list[FunctionNode]] = {id(cls): [] for cls in classes}
            # #10123: a top-level `include M` mixes M into `main`: the file's unowned code reaches M's methods
            main_mixins = _ruby_mixin_order(
                [
                    (at, verb, mods)
                    for at, target, verb, mods in column0
                    if not target and not any(c["_start_line"] <= _line_at(at) <= c["_end_line"] for c in classes)
                ],
                ("include",),
            )
            if self.primary_lang_id in ("javascript", "typescript"):
                self._js_enclosing_parameter_calls(functions, code_stream)
            member_names: dict[tuple[int, int], frozenset[str]] = {}
            for func in functions:
                func_line = func.get("start_line", 0)
                innermost_cls: _ClassInfoWithBounds | None = None
                for cls in classes:
                    # Kotlin `companion object { ... }` is sliced as `Anonymous_Class`; its methods
                    # belong to the enclosing class (`CodeBlock.of(...)`, `FunSpec.builder(...)`).
                    if self.primary_lang_id == "kotlin" and cls.get("name") == "Anonymous_Class":
                        continue
                    if cls["_start_line"] <= func_line <= cls["_end_line"] and (
                        innermost_cls is None or cls["_start_line"] > innermost_cls["_start_line"]
                    ):
                        innermost_cls = cls
                impl_owner: str | None = None
                impl_line = innermost_cls["_start_line"] if innermost_cls is not None else 0
                for start, end, impl_type in impl_spans:
                    if start <= func_line <= end and start > impl_line:
                        impl_owner, impl_line = impl_type, start
                if impl_owner is not None:
                    innermost_cls = None  # an `impl` inside the class span (a trait's default body's helper)
                unit_key = (func["name"], func_line)
                # #8161 (X1): an object-literal / prototype / `inst.f =` member is a method too (TS/JS)
                is_method = (
                    innermost_cls is not None
                    or impl_owner is not None
                    or unit_key in self._receiver_units
                    or str(func.get("def_shape")).startswith("member")
                )
                # #10709: a function written inside a method (`const visit = ...` in `sort`) is no member: its
                # bare `visit()` is recursion, never another file's `visit`
                local_function = (
                    self.primary_lang_id in ("javascript", "typescript", "python")
                    and innermost_cls is not None
                    and not str(func.get("def_shape")).startswith("member")
                    and any(
                        other is not func
                        and not other.get("is_synthetic_slice")
                        and innermost_cls["_start_line"] < other.get("start_line", 0) < func_line
                        and other.get("end_line", 0) >= func.get("end_line", 0)
                        for other in functions
                    )
                )
                if is_method and not local_function and unit_key in self._bare_self_units:
                    # #5699: a bare `f(` in a method `f` is not the method here (it needs `self.f`):
                    # kept for the resolver, which reaches a free `f` or prunes it as recursion
                    if func["name"] not in func["calls_out_to"]:
                        func["calls_out_to"].append(func["name"])
                    quals = func["calls_out_qualifiers"].setdefault(func["name"], [])
                    if "" not in quals:
                        quals.append("")
                self_arities = self._overload_self_calls.get(unit_key)
                if self_arities is not None and func["name"] not in func["calls_out_to"]:
                    func["calls_out_to"].append(func["name"])
                    func["calls_out_qualifiers"][func["name"]] = [""]
                    func.setdefault("calls_out_arities", {})[func["name"]] = self_arities
                    self_types = self._overload_self_arg_types.get(unit_key)
                    if self_types:
                        func.setdefault("calls_out_arg_types", {})[func["name"]] = self_types
                if impl_owner is not None:
                    func["parent_class_name"] = impl_owner
                if main_mixins and func.get("calls_out_to") and (innermost_cls is None or func.get("calls_only")):
                    func.setdefault("calls_out_receiver_types", {})["@mixins"] = " ".join(main_mixins)
                if self.primary_lang_id in _RUBYISH:
                    # #10123: in a singleton method `self` is the class, so a bare `new` builds the owner and an
                    # explicit `self.class.new` builds `Class`. A `class << self` body is the same: its owner is
                    # the nearest enclosing class that is not itself a `<< self`.
                    host: str | None = None
                    if innermost_cls is not None and _RUBY_SINGLETON_CLASS.fullmatch(innermost_cls["name"]):
                        outer = [
                            c
                            for c in classes
                            if c is not innermost_cls
                            and not _RUBY_SINGLETON_CLASS.fullmatch(c["name"])
                            and c["_start_line"] <= func_line <= c["_end_line"]
                        ]
                        if outer:
                            host = max(outer, key=lambda c: c["_start_line"])["name"].rsplit("::", 1)[-1]
                    head = _RUBY_SINGLETON_HEAD.match(code_stream, int(func.get("start_idx", 0) or 0))
                    if head and head.group(1) not in (None, "self"):
                        host = head.group(1)  # `def Maker.x`: `self` is Maker, wherever it is written
                    if host is None and innermost_cls is not None:
                        host = next(
                            (
                                m.rsplit("::", 1)[-1]
                                for m, lo, hi in class_level
                                if m == innermost_cls["name"] and lo < func_line < hi
                            ),
                            None,
                        )
                    if host is not None or head:
                        # a class-level method is marked with its class: only a `new` stands in for `Class.new`, and
                        # no bare call from an instance method reaches one
                        of = host or (innermost_cls["name"].rsplit("::", 1)[-1] if innermost_cls else None)
                        if of:
                            func["def_shape"] = SINGLETON_NEW_SHAPE + of
                        nq = func.get("calls_out_qualifiers", {}).get("new")
                        if nq:
                            own = host or "self.class"
                            func["calls_out_qualifiers"]["new"] = list(
                                dict.fromkeys(
                                    own if q in ("", "self") else "Class" if q == "self.class" else q for q in nq
                                )
                            )
                if innermost_cls is not None:
                    func["parent_class_name"] = innermost_cls["name"]
                    if self.primary_lang_id == "php":
                        _php_new_self(func, innermost_cls["name"])
                    class_methods_by_id[id(innermost_cls)].append(func)
                    if self.primary_lang_id == "cpp" and INIT_LIST_QUALIFIER in str(func["calls_out_qualifiers"]):
                        span = class_body_spans[id(innermost_cls)]
                        members = member_names.get(span)
                        if members is None:
                            members = member_names[span] = _cpp_data_member_names(class_safe_stream[span[0] : span[1]])
                        # #6266: `: Base(a), Node(n)` where the class declares a data member `Node` is no call to `Node`
                        for callee in members.intersection(func["calls_out_to"]):
                            if all(q == INIT_LIST_QUALIFIER for q in func["calls_out_qualifiers"].get(callee) or ()):
                                func["calls_out_to"] = [c for c in func["calls_out_to"] if c != callee]
                                func["calls_out_qualifiers"].pop(callee, None)
                                func.get("calls_out_arities", {}).pop(callee, None)

            if self.primary_lang_id in ("ruby", "crystal"):
                _ruby_qualified_names(classes, class_body_spans, class_safe_stream)
                _ruby_singleton_scopes(classes, class_methods_by_id)

            for cls in classes:
                class_methods = class_methods_by_id[id(cls)]
                cls["method_count"] = len(class_methods)
                if self.primary_lang_id == "cpp" and id(cls) in class_body_spans:
                    # #8161 (P5): member declarations with defaults / variadics, for out-of-line definitions
                    span = class_body_spans[id(cls)]
                    cls_body = class_safe_stream[span[0] : span[1]]
                    declared = _cpp_declared_arities(cls_body)
                    if declared:
                        cls["method_arities"] = declared
                    cls_fields = file_field_types("cpp", cls_body)
                    if cls_fields:
                        known_fields = {k: v for k, v in cls_fields.items() if v}
                        if known_fields:
                            cls["field_types"] = known_fields

                # State Entanglement: Density of state mutations (flux) inside the class methods
                total_flux = sum(m.get("hit_vector", {}).get("state_mutation", 0) for m in class_methods)
                cls["state_entanglement"] = round((total_flux / max(cls["method_count"], 1)) * 5.0, 2)

                # Erase the temporary spatial boundaries
                del cls["_start_line"]
                del cls["_end_line"]

            # decision_points = branch + short_circuit (docs/family_levels.md): the composite the
            # decision-density metrics were always meant to read; the stored struct_branch column is the leaf.
            branch_hits = equations.get("branch", 0) + equations.get("short_circuit", 0)
            # #2770: the denominator is coding lines (line_count = non-blank lines of
            # the comment-stripped code stream), NOT branch + structural_boundaries.
            # structural_boundaries is an ungoverned per-language vocabulary tally
            # (45 words in solidity, 16 in shell, 0 in markdown), which made the same
            # decision density read wildly differently per language -- the corpus's
            # worst metric at 33% consistency. Lines are the one denominator that
            # means the same thing in all 46 languages, and the per-FUNCTION Control
            # Flow Ratio already divides by LOC -- this brings the file-level ratio
            # into agreement with its own function-level sibling (and with
            # logic_density just below, which uses the same line_count).
            total_control_flow_ratio = round(branch_hits / max(line_count, 1), 3)

            # Use the newly standardized keys from the updated coding_analysis
            total_signals = sum(equations.values())
            logic_density = round(total_signals / line_count, 3) if line_count > 0 else 0.0

            # --- NEW: INTRA-FILE ORPHAN & DUPLICATE DETECTOR ---
            import collections
            import hashlib

            # #2727 retired the file-wide token counter that used to live here:
            # the orphan test is now scoped to each function's own span (see
            # `_is_orphan`), so a single whole-file frequency table can no longer
            # answer it.
            orphan_count = 0
            duplicate_count = 0
            orphan_names: list[str] = []
            func_names = [f.get("name", "") for f in functions]
            func_name_counts = collections.Counter(func_names)

            # Name collisions alone don't prove duplication: languages like Haskell
            # idiomatically reuse a generic local-helper name (e.g. `go`) across many
            # unrelated `where`/`let` scopes in the same file, which are legitimately
            # distinct functions, not copy-pasted logic (#1498). Require the body's
            # normalized content to also match before treating same-named functions
            # as duplicates -- only computed for names that actually collide, since
            # hashing every function body would be wasted work in the common case.
            body_hash_counts: collections.Counter[tuple[str, str]] = collections.Counter()
            func_body_hashes: dict[int, str] = {}

            # #PERF: `_is_orphan` asks "does this name occur outside its own
            # span?", previously by re-scanning the WHOLE code_stream once per
            # function -- O(functions x filesize), ~10s on a 1MB generated
            # header with ~900 functions. Precompute a single whole-file index
            # of maximal word-token start offsets (ascending, so already sorted)
            # so each per-function test is an O(log n) bisect. Only names that
            # are a single \w+ token use it; names with non-word characters
            # (ruby `empty?`, scheme `set!`, C++ `operator==`) keep the exact
            # boundary-regex fallback inside `_is_orphan`.
            # #3198: the language's own identifier lexicon (see
            # IDENTIFIER_CASE_INSENSITIVE). A language that declares either key
            # indexes WHOLE tokens of its own alphabet -- so `B-PARA-EXIT` is one
            # token and contains no occurrence of `B-PARA` -- case-folded when its
            # names are case-insensitive, so `perform a-para` names `A-PARA`.
            _lang_def = self.languages.get(self.primary_lang_id, {})
            _name_extra_chars: str = _lang_def.get("identifier_extra_chars", "") or ""
            _name_fold_case: bool = _lang_def.get("identifier_case") == IDENTIFIER_CASE_INSENSITIVE
            _declared_lexicon = bool(_name_extra_chars or _name_fold_case)

            orphan_occ_index: dict[str, list[int]] | None = None
            if names_its_callees and functions and _declared_lexicon:
                orphan_occ_index = collections.defaultdict(list)
                for _m in _name_token_re(_name_extra_chars).finditer(code_stream):
                    _tok = _m.group()
                    orphan_occ_index[_tok.casefold() if _name_fold_case else _tok].append(_m.start())
            elif names_its_callees and functions:
                orphan_occ_index = collections.defaultdict(list)
                for _m in re.finditer(r"\w+", code_stream):
                    orphan_occ_index[_m.group()].append(_m.start())
                # #3182: hyphenated identifier names (COBOL paragraphs, Lisp/Scheme,
                # the column_sensitive family) are not single `\w+` tokens, so they
                # miss the bisect fast path above and fell to `_is_orphan`'s
                # O(filesize) per-function boundary-regex rescan -- profiled at ~20%
                # of a COBOL scan. Index the segment-aligned hyphenated sub-runs of
                # every `[\w-]+` token so those names bisect too. Only the names
                # actually queried (this file's hyphenated func_names) are stored,
                # and segment alignment makes `occ_index[name]` exactly the set of
                # `(?<!\w)name(?!\w)` match starts -- byte-identical to the fallback.
                _wanted_hyphen = {n for n in func_names if "-" in n}
                if _wanted_hyphen and not _declared_lexicon:
                    for _m in re.finditer(r"[\w-]+", code_stream):
                        _tok = _m.group()
                        if "-" not in _tok:
                            continue
                        _base = _m.start()
                        _starts = [0]
                        for _k, _ch in enumerate(_tok):
                            if _ch == "-":
                                _starts.append(_k + 1)
                        _ns = len(_starts)
                        for _i in range(_ns):
                            for _j in range(_i + 1, _ns):
                                _end = _starts[_j + 1] - 1 if _j + 1 < _ns else len(_tok)
                                _sub = _tok[_starts[_i] : _end]
                                if _sub in _wanted_hyphen:
                                    orphan_occ_index[_sub].append(_base + _starts[_i])

            for func in functions:
                func_name = func.get("name", "")
                if func_name and func_name_counts[func_name] > 1:
                    start_idx = func.get("start_idx", 0)
                    end_idx = func.get("end_idx", start_idx)
                    normalized_body = re.sub(r"\s+", " ", code_stream[start_idx:end_idx]).strip()
                    body_hash = hashlib.md5(
                        normalized_body.encode("utf-8", "ignore"), usedforsecurity=False
                    ).hexdigest()
                    func_body_hashes[id(func)] = body_hash
                    body_hash_counts[(func_name, body_hash)] += 1

            # #perf: is_public-A tests whether an `api` rule fired inside each
            # unit's <=3-line header window. This scanned the WHOLE api hit list
            # per function -- O(functions x api_hits) -- e.g. a big C header like
            # sokol_gfx.h does 928 functions x ~2,700 api lines = 2.5M line
            # comparisons. Hoist the hits into a set once and probe only the
            # window's own line numbers (<=3 lookups per function); the
            # membership result (window intersects api_hits) is identical. The
            # comparisons were individually cheap, so this is a small win on
            # today's corpus, but it removes a latent quadratic that scales badly
            # on files with many functions AND many api hits.
            _api_line_set = set(threat_locations.get("api") or ())

            # #7206: the unit(s) a COBOL PROCEDURE DIVISION falls into are reached
            # with no PERFORM naming them: never an orphan or a duplicate.
            cobol_entry_starts: frozenset[int] = (
                self._cobol_entry_unit_starts(code_stream, functions)
                if self.primary_lang_id == "cobol" and functions
                else frozenset()
            )
            # #10725: `PERFORM A THRU B` also runs what lies between: edges to the whole range, none of it unused.
            cobol_range_starts: set[int] = (
                apply_perform_ranges(
                    code_stream,
                    functions,
                    _COBOL_PROCEDURE_DIVISION_RE,
                    self.languages["cobol"]["rules"].get("_calls_out_masked_blocks"),
                    COBOL_MAIN_LINE_SHAPE,
                )
                if self.primary_lang_id == "cobol" and functions
                else set()
            )

            for func in functions:
                func_name = func.get("name", "")
                usage_status = 0  # 0 = Normal

                # #2691: stamp the uncountable-slice verdict onto the record. This
                # is the one place every function passes through, so downstream
                # consumers can exclude these from the FUNCTION POPULATION -- "how
                # many functions does this file have, and what is the average one
                # like" -- without re-deriving the rule in three files. The slice
                # keeps existing and its signals are still counted at file level:
                # only its membership in the population was ever wrong. #2792
                # added Mode E's statement buckets to the same verdict; see
                # `_is_uncountable_slice` for which families qualify, and why
                # this stays narrower than the orphan check's own name test.
                func["is_synthetic_slice"] = self._is_uncountable_slice(func_name)

                # #2547: synthetic slicer bucket names (Mode D's "__global_context__",
                # Mode E's "<KEYWORD>_Statement"/"Declarative_Block", etc.) are never
                # real callable identifiers -- skip them for BOTH the duplicate and
                # orphan checks below, not just the orphan one.
                # #2728 extends that to the igniter-keyword buckets the slicer names
                # after the matched keyword itself (dockerfile `RUN`, css
                # `keyframes`, html `script`). Same argument, different family: a
                # keyword cannot be orphaned or duplicated, and counting it as
                # either measures the slicer's bucketing, not the code. The set is
                # derived from this language's own `func_start`, so it cannot drift
                # away from what the slicer actually emits.
                if (
                    func_name
                    and not _is_synthetic_satellite_name(func_name)
                    and func_name not in self._keyword_bucket_names
                    # #7206: the unit a PROCEDURE DIVISION falls into is reached with no PERFORM.
                    and func.get("start_idx") not in cobol_entry_starts
                    and func.get("start_idx") not in cobol_range_starts
                    # #7170: a COBOL main line is entered at the program's start, never by
                    # name, so "nothing names it" is not dead code and its name is the program's.
                    and func.get("def_shape") != COBOL_MAIN_LINE_SHAPE
                ):
                    # Check for Duplicates: same name AND materially the same body,
                    # defined multiple times in the same file.
                    if (
                        func_name_counts[func_name] > 1
                        and body_hash_counts[(func_name, func_body_hashes[id(func)])] > 1
                    ):
                        usage_status = 2  # 2 = Duplicate
                        duplicate_count += 1
                    # #10128: an Ada operator (`"<"`) is applied infix, never by its quoted name, so
                    # "nothing names it" is not dead code. (Only an Ada operator's name opens with a quote.)
                    elif (
                        names_its_callees
                        and not (self.primary_lang_id == "ada" and func_name.startswith('"'))
                        and self._is_orphan(
                            code_stream,
                            func,
                            func_name,
                            export_name_starts,
                            orphan_occ_index,
                            fold_case=_name_fold_case,
                            extra_name_chars=_name_extra_chars,
                        )
                    ):
                        # Nothing outside the function's own definition names it.
                        #
                        # BUG FIX #2768: a `len(func_name) > 3` conjunct used to
                        # stand in front of this test. It was a proxy from the
                        # pre-#2727 implementation, when the test was a
                        # whole-file token-frequency count and a short name
                        # (`get`, `run`, `id`) was likely to collide with
                        # unrelated text. #2754's test is span-scoped and
                        # boundary-anchored, so a three-character name is
                        # answered as reliably as a thirty-character one --
                        # while the guard, being unconditional, meant a function
                        # named in three characters or fewer could never be
                        # reported unused in any language: 3.6% of all extracted
                        # functions corpus-wide, and 29.4% of lua's.
                        orphan_count += 1
                        orphan_names.append(func_name)
                        usage_status = 1  # 1 = Orphan / Unused

                func["usage_status"] = usage_status

                # --- #2908 Phase 2: is_public (A union B) ---
                # A. api header match: the language's `api` rule fired on a
                # line inside this unit's own header window (start_line to
                # min(start_line+2, end_line), tolerating a multi-line
                # signature), AND the unit's own name is what that window's
                # text actually names -- guards against a neighbouring
                # construct's api hit landing in the window. A unit with no
                # usable name (synthetic slices) is never public via A.
                is_public_a = False
                start_line = func.get("start_line", 0)
                end_line = func.get("end_line", start_line)
                if func_name and start_line > 0:
                    api_window_end = min(start_line + 2, end_line)
                    if _api_line_set and any(ln in _api_line_set for ln in range(start_line, api_window_end + 1)):
                        header_lines = self.raw_content_lines[start_line - 1 : api_window_end]
                        if header_lines and re.search(_name_boundary_pattern(func_name), "\n".join(header_lines)):
                            is_public_a = True

                # B. export-list name: is_public via B iff unit.name is in
                # the file's export-declared name set (case-folded for the
                # #2915 case-insensitive-import languages).
                is_public_b = bool(func_name) and (
                    (func_name.casefold() if _fold_names else func_name) in export_declared_names
                )

                func["is_public"] = is_public_a or is_public_b

                # --- #2908 Phase 2, D3: is_documented ---
                # A `doc`-rule match whose END line lands in the unit's
                # header window: [start_line - k, start_line], widened to
                # [start_line - k, min(start_line + 2, end_line)] for the
                # docstring-position family. OR (that family only) a
                # non-empty below-header docstring the positional pass
                # can't see because it lives in code_stream as a string
                # literal, not a comment -- see _has_below_position_doc_text.
                is_documented = False
                if start_line > 0 and doc_positional_end_lines:
                    anchor_hi = start_line
                    if self.primary_lang_id in _DOCSTRING_POSITION_LANGS:
                        anchor_hi = min(start_line + _DOC_ANCHOR_BODY_LINES, end_line)
                    anchor_lo = start_line - _DOC_ANCHOR_LINES_ABOVE
                    lo = bisect.bisect_left(doc_positional_end_lines, anchor_lo)
                    hi = bisect.bisect_right(doc_positional_end_lines, anchor_hi)
                    is_documented = hi > lo
                    if is_documented and self.primary_lang_id in _DOC_ADJACENT_LANGS:
                        # #9330: the doc must sit directly on the unit, not on a class or property above it.
                        is_documented = any(
                            self._only_header_trivia_between(doc_positional_end_lines[i], start_line)
                            for i in range(hi - 1, lo - 1, -1)
                        )
                if not is_documented and start_line > 0 and self.primary_lang_id == "ruby":
                    is_documented = self._ruby_rdoc_block_above(start_line)
                if not is_documented and start_line > 0:
                    is_documented = self._has_below_position_doc_text(start_line, self.primary_lang_id)

                func["is_documented"] = is_documented
                # Not a risk_documentation input: a measured companion to
                # is_documented (contract §8). A Doxygen header is a header too.
                func["has_header_comment"] = start_line > 0 and self._has_header_comment(
                    start_line, _header_pos_lines, _dead_code_pattern, str(func.get("name") or "")
                )

                # Attribute comment-stream signals (`dead_code`, `doc`, `ownership`,
                # `planned_debt`, `fragile_debt`, `spec_exposure`) to the function's
                # `hit_vector` by line range. `keyword_density` was already computed
                # in `_calculate_block_metrics` from code-stream hits alone, so adding
                # comment-surface hits here populates function_data's signal columns
                # without perturbing the function archetype brain.
                if start_line > 0 and comment_positional_lines:
                    _hv = func.setdefault("hit_vector", {})
                    for _c_key, _c_lines in comment_positional_lines.items():
                        _lo_line = start_line - _DOC_ANCHOR_LINES_ABOVE if _c_key == "doc" else start_line
                        _c_lo = bisect.bisect_left(_c_lines, _lo_line)
                        _c_hi = bisect.bisect_right(_c_lines, end_line)
                        _c_cnt = _c_hi - _c_lo
                        if _c_cnt > 0:
                            _hv[_c_key] = _hv.get(_c_key, 0) + _c_cnt

            # --- #2731: WHICH ORPHANS DID THE api RULE ALREADY COUNT? ---
            # galaxyscope.py's Contextual Baseline Fix converts an imported
            # file's orphans into API exposure. A function that is BOTH declared
            # public AND uncalled was counted twice by that conversion -- once by
            # the language's own `api` rule at its declaration, once as a
            # converted orphan -- which is the common shape in library code,
            # where the exported functions are exactly the ones with no in-repo
            # caller. Count the overlap here (the orchestrator has no code text)
            # and let the conversion credit only the remainder.
            #
            # The test is by NAME, not by span: an orphan's name occurs exactly
            # once in the whole file (that is what the census above just proved),
            # so a name appearing on a line the api rule matched can only be its
            # own declaration -- no false positives are possible. Span
            # containment would be both looser and tighter than that: looser
            # because a long body can hold an unrelated api hit (C matches every
            # non-static local declaration), tighter because the marker can sit
            # outside the slicer's own span (JS/TS `export` precedes start_idx,
            # php's span starts a line early, a java `@Test` line pulls start_line
            # a line back off the `public` one).
            #
            # BUG FIX #2827: "by name" used to mean tokenizing each api line
            # with `\b\w+\b` and testing set membership. That tokenizer
            # cannot produce a token containing `-`, `:`, `.`, `!` or `?`, so
            # every function whose name holds one (cobol `PROBE-GLOBALS`,
            # scheme `(export probe-globals)`, powershell `Verb-Noun`, tcl
            # `::ns::proc`, ruby `save!`) was invisible to the test, the overlap
            # read 0, and the conversion credited the orphan a second time --
            # the exact double count #2731 was built to remove, back for every
            # language whose names are not plain `\w`. Same tokenizer family
            # as #2754, which fixed the census and left this consumer behind.
            # The test now searches the orphan's real name, with the same
            # `_name_boundary_pattern` lookarounds `_is_orphan` uses, over the
            # api-matched lines -- so both halves of the census agree about
            # what an occurrence of a name is.
            api_declared_orphans = 0
            if orphan_names and threat_locations.get("api"):
                code_lines = code_stream.splitlines()
                api_blob = "\n".join(
                    code_lines[line_no - 1]
                    for line_no in set(threat_locations["api"])
                    if 0 < line_no <= len(code_lines)
                )
                api_declared_orphans = sum(
                    1 for name in orphan_names if re.search(_name_boundary_pattern(name), api_blob)
                )

            if orphan_count > 0:
                equations["unreferenced_by_name"] = orphan_count
            if duplicate_count > 0:
                equations["duplicate_logic"] = duplicate_count

            # --- NEW: NAMING-CONVENTION CLASSIFIER (#1145) ---
            # core_var_decl feeds signal_processor.py's encapsulation_ratio (total_vars)
            # -- until now it was permanently 0, which silently floored that ratio to
            # 0.0 for any file with a single global-state hit. The design_* buckets
            # classify each declared identifier's casing/length for style-consistency
            # and outlier signal.
            # #perf: _var_decl_pattern requires a bare `=` and never spans a
            # newline, so a line with no `=` can never match -- yet the greedy
            # `[^=\n]{0,80}` prefix backtracked across every such line before
            # failing, which profiling put at ~a quarter of splice() on large
            # TypeScript files. Skip `=`-less lines with a cheap membership test.
            # `.match` per line is identical to the original re.M `^`-anchored
            # finditer (the pattern anchors at line start and yields at most one
            # match per line, in line order), so every equations count is
            # byte-for-byte unchanged.
            for _line in code_stream.split("\n"):
                if "=" not in _line:
                    continue
                decl_match = self._var_decl_pattern.match(_line)
                if decl_match is None:
                    continue
                equations["core_var_decl"] += 1
                identifier = decl_match.group(1)

                casing_bucket = self._classify_identifier_casing(identifier)
                if casing_bucket:
                    equations[casing_bucket] += 1

                name_len = len(identifier)
                if name_len <= 2:
                    equations["design_short_vars"] += 1
                elif name_len >= 25:
                    equations["design_long_vars"] += 1

            # Calculate total file footprint, preferring the unshielded raw text if available
            file_token_mass = get_token_mass(raw_content if raw_content else code_stream)

            cpp_free_arities: dict[str, list[list[int | None]]] = {}
            if self.primary_lang_id == "cpp" and class_safe_stream:
                exclude_spans: list[tuple[int, int]] = list(class_body_spans.values())
                for fn in functions:
                    s_i, e_i = fn.get("start_idx"), fn.get("end_idx")
                    if isinstance(s_i, int) and isinstance(e_i, int) and e_i > s_i:
                        exclude_spans.append((s_i, e_i))
                cpp_free_arities = _cpp_free_declared_arities(class_safe_stream, exclude_spans)

            anon_spec = self._rules_of(self.languages.get(self.primary_lang_id, {})).get("_anonymous_literals")
            anonymous_literals = (
                _anonymous_literals(
                    self._build_brace_safe_stream(code_stream, self.primary_lang_id), anon_spec, functions
                )
                if anon_spec
                else []
            )

            result_payload = {
                "equations": equations,
                "classes": classes,
                "functions": functions,
                **({"anonymous_literals": anonymous_literals} if anonymous_literals else {}),
                **({"free_func_arities": cpp_free_arities} if cpp_free_arities else {}),
                "logic_density": logic_density,
                "sum_fxn_impact": sum_fxn_impact,
                "total_control_flow_ratio": total_control_flow_ratio,
                "metadata": ghost_meta,
                "mitigation_telemetry": mitigation_telemetry,
                # #11125: read only by the statistical auditor's density gates, never a signal or a report line
                **({"first_bindings": first_bindings} if first_bindings else {}),
                "token_mass": file_token_mass,
                "financial_read_cost": (
                    round((file_token_mass / 1000000) * 3.00, 5) if file_token_mass is not None else None
                ),
                "threat_locations": threat_locations,
                # #2731: how many of `unreferenced_by_name`'s functions the `api` rule
                # already counted as public surface. Consumed by galaxyscope.py's
                # Contextual Baseline Fix; never a signal in its own right.
                "api_declared_orphans": api_declared_orphans,
                # #2904: does this file's language declare its export construct to
                # name EXTERNAL entry points (a `.PHONY:` target), not ordinary
                # public symbols? Read from the closed `export_visibility` registry
                # key, mirroring how `invocation_model` is consumed above. Consumed
                # by the Contextual Baseline Fix's tier-3 branch; never a signal.
                "exports_are_external_entry_points": (
                    self.languages.get(self.primary_lang_id, {}).get("export_visibility", EXPORT_VISIBILITY_STANDARD)
                    == EXPORT_VISIBILITY_EXTERNAL_ENTRY_POINTS
                ),
            }
            if debt_markers:
                result_payload["debt_markers"] = debt_markers
            if profile_regex:
                result_payload["regex_telemetry"] = regex_telemetry
            return result_payload

        except TimeoutError:
            # Let the Hardware Guillotine drop cleanly to the Worker thread!
            raise
        except Exception as e:
            self.logger.error(f"Catastrophic failure during structural splicing: {e}", exc_info=True)
            return {
                "equations": {},
                "functions": [],
                "logic_density": 0.0,
                "sum_fxn_impact": 0.0,
                "total_control_flow_ratio": 0.0,
                "metadata": ghost_meta,
            }

    @staticmethod
    def _classify_identifier_casing(name: str) -> str | None:
        """Buckets a declared identifier into one mutually-exclusive casing style (#1145)."""
        if re.fullmatch(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*", name):
            return "design_upper_case"
        if "_" in name and name.islower():
            return "design_snake_case"
        if re.fullmatch(r"[a-z][a-z0-9]*", name):
            # Bare lowercase, no underscore or uppercase (e.g. "count") -- still a
            # valid single-word instance of snake_case, not a distinct style.
            return "design_snake_case"
        if re.fullmatch(r"[A-Z][a-zA-Z0-9]*", name) and not name.isupper():
            return "design_pascal_case"
        if re.fullmatch(r"[a-z][a-zA-Z0-9]*", name):
            return "design_camel_case"
        return None

    def _decode_comment_stream(self, comment_stream: str) -> dict[str, str]:
        meta = {"ownership": "Unknown Architect"}
        if not comment_stream:
            return meta

        re_ownership = self.primary_rules.get("ownership")
        ownership_val = None
        if re_ownership:
            try:
                m_owner = re_ownership.search(comment_stream)
                if m_owner:
                    ownership_val = (
                        m_owner.group(m_owner.lastindex).strip() if m_owner.lastindex else m_owner.group(0).strip()
                    )
            except Exception as e:
                self.logger.debug(f"Ownership regex extraction failed, leaving 'Unknown Architect': {e}")

        if ownership_val:
            raw_ownership = re.sub(r"<[^>]+>", "", ownership_val).strip()
            raw_ownership = raw_ownership.rstrip(".,;-")
            if raw_ownership:
                meta["ownership"] = raw_ownership

        # Look for the underscore-prefixed metadata rules
        re_purpose_line = self.primary_rules.get("_meta_purpose_line")
        re_purpose_block = self.primary_rules.get("_meta_purpose_block")
        re_boundary = self.primary_rules.get("_meta_boundary")

        if not (re_purpose_line or re_purpose_block):
            return meta

        # ---> MEMORY CAP <---
        # We only scan the top 500 lines anyway, so hard-cap the string at ~15,000 characters
        # to prevent massive license blocks or generated data from thrashing the regex engine.
        capped_stream = comment_stream[:15000]

        clean_text = re.sub(
            r"^[ \t]*([#/*!\-]+|[Cc][ \t]+)[ \t]*",
            "",
            capped_stream,
            flags=re.MULTILINE,
        )
        lines = clean_text.splitlines()

        active_capture = None
        purpose_buffer = []
        fallback_buffer = []
        has_block_text = False

        for line in lines[:500]:
            line_str = line.strip()

            if active_capture == "block":
                if not line_str:
                    if has_block_text:
                        break
                    else:
                        continue
                if re_boundary and hasattr(re_boundary, "match") and re_boundary.match(line_str):
                    break
                purpose_buffer.append(line_str)
                has_block_text = True
                continue

            if active_capture == "line":
                if (
                    not line_str
                    or (re_boundary and hasattr(re_boundary, "match") and re_boundary.match(line_str))
                    or (re_purpose_block and hasattr(re_purpose_block, "match") and re_purpose_block.match(line_str))
                ):
                    active_capture = None
                else:
                    fallback_buffer.append(line_str)
                    continue

            if re_purpose_block and hasattr(re_purpose_block, "match") and re_purpose_block.match(line_str):
                active_capture = "block"
                purpose_buffer = []
                has_block_text = False
                continue

            if re_purpose_line and hasattr(re_purpose_line, "match") and not purpose_buffer:
                try:
                    m_purpose = re_purpose_line.match(line_str)
                    if m_purpose:
                        active_capture = "line"
                        purpose_text = (
                            m_purpose.group(m_purpose.lastindex).strip()
                            if m_purpose.lastindex
                            else m_purpose.group(0).strip()
                        )
                        if purpose_text:
                            fallback_buffer.append(purpose_text)
                except Exception as e:
                    self.logger.debug(f"Purpose-line regex extraction failed, skipping this line: {e}")
                continue

        final_purpose = purpose_buffer if purpose_buffer else fallback_buffer
        if final_purpose:
            p_text = " ".join(final_purpose)
            p_text = re.sub(r"\s+", " ", p_text).strip()
            if p_text:
                meta["purpose"] = p_text[:800] + ("..." if len(p_text) > 800 else "")

        return meta

    def _extract_documentation_tether(self, start_line: int, lang_id: str) -> str:
        """Surgically extracts the human intent (docstring/comments) using exact spatial coordinates."""
        if not hasattr(self, "raw_content_lines") or not self.raw_content_lines:
            return ""

        # Convert the 1-indexed start_line to a 0-indexed array position
        i = start_line - 1
        if i < 0 or i >= len(self.raw_content_lines):
            return ""

        doc_buffer: list[str] = []

        from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

        lang_def = self.languages.get(lang_id) or LANGUAGE_DEFINITIONS.get(lang_id, {})
        family = lang_def.get("lexical_family", "")
        if family in ("standard_block", "recursive_block"):
            # C-style // and /* ... */ only (except PHP, where # is also a valid line comment).
            # Never treat #, --, ;, or % as comment prefixes here: in C/C++/Objective-C/C#/GLSL
            # `#` is a preprocessor directive (#include, #ifdef, #endif, #define, #pragma),
            # not human documentation.
            above_prefixes: tuple[str, ...] = (
                ("#", "//", "/*", "*", "///") if lang_id == "php" else ("//", "/*", "*", "///")
            )
            above_suffixes: tuple[str, ...] = ("*/",)
            # `#endif /* FEATURE */` ends in `*/` but is still a directive: stop there.
            directive_stop = lang_id != "php"
        else:
            above_prefixes = ("#", "//", "/*", "*", "///", "--", "<!--", "dnl", ";", "%")
            above_suffixes = ("*/", "#>")
            directive_stop = False

        # 1. Harvest Above (C, Java, JS, Rust, Go, PHP, C#)
        for j in range(i - 1, max(-1, i - 15), -1):
            prev = self.raw_content_lines[j].strip()
            if not prev:
                continue

            # Step over decorators/pragmas safely before they are accidentally matched as comments
            is_decorator = False
            if prev.startswith("@") or prev.startswith("["):
                is_decorator = True
            elif lang_id in LANGUAGE_DEFINITIONS:
                dec_regex = LANGUAGE_DEFINITIONS[lang_id].get("rules", {}).get("decorators")
                if dec_regex and dec_regex.search(prev):
                    is_decorator = True

            if is_decorator:
                continue

            if directive_stop and prev.startswith("#"):
                break
            if prev.startswith(above_prefixes) or prev.endswith(above_suffixes):
                doc_buffer.insert(0, prev)
            else:
                break

        # 2. Harvest Below (Python docstrings, MATLAB help, Ruby =begin)
        if lang_id in ("python", "embedded_python", "matlab", "ruby", "elixir"):
            in_below_doc = False
            for j in range(i + 1, min(len(self.raw_content_lines), i + 10)):
                nxt = self.raw_content_lines[j].strip()
                if not nxt:
                    continue
                if not in_below_doc:
                    # Only the FIRST non-blank line below the signature is
                    # checked for whether it opens a docstring/comment block.
                    # A subsequent line (e.g. a stand-alone closing '"""')
                    # must never be re-tested against this branch (#246) —
                    # once we're inside the block, only the elif below
                    # applies, regardless of what the line itself starts with.
                    if nxt.startswith(('"""', "'''", "%", "#", "=begin")):
                        doc_buffer.append(nxt)
                        in_below_doc = True
                        # Single-line docstring: opens AND closes on the same
                        # line (e.g. """Summary."""). len(nxt) > 3 excludes a
                        # bare 3-char opening marker with nothing else on it.
                        if len(nxt) > 3 and (nxt.endswith('"""') or nxt.endswith("'''")):
                            break
                    else:
                        break
                else:
                    doc_buffer.append(nxt)
                    if nxt.endswith('"""') or nxt.endswith("'''") or nxt == "=end":
                        break

        return "\n".join(doc_buffer)[:2000]  # Cap at 2000 chars to prevent DB bloat

    # Markers a below-header line can open that are genuinely invisible to
    # the positional `doc`-rule pass: a string-literal docstring
    # (`"""`/`'''`, live in code_stream, never in a comment stream at all)
    # or ruby's `=begin` block (not a single-line comment, so
    # `_strip_single_line_comments_positional`'s line_exclusive handling
    # never sees it either). Deliberately narrower than
    # `_extract_documentation_tether`'s own "Harvest Below" marker set,
    # which also opens on `#`/`%` -- both real single-line comments every
    # docstring-position language (python/embedded_python/matlab/ruby are
    # all `line_exclusive`) already exposes to the positional pass, so a
    # `#`/`%` line is measured by the actual `doc` rule there, not
    # rubber-stamped true just for existing. Confirmed via the corpus probe:
    # without this narrowing, python's planted `# HACK: ...` comment (the
    # exact false-positive docs/risk_documentation_contract.md S1 names as
    # why `is_documented` must not read `docstring` directly) counted as
    # documented.
    _BELOW_POSITION_DOC_MARKERS = ('"""', "'''", "=begin")

    def _has_header_comment(
        self, start_line: int, pos_lines: list[str], dead_code_pattern: Any, unit_name: str = ""
    ) -> bool:
        """Does an explanatory comment block sit directly above this unit?

        Walks up from `start_line` over the raw file, using the line-aligned
        positional comment stream to tell comment-only lines (raw text ==
        positional text) from code. It may step over up to
        `_HEADER_COMMENT_MAX_PREFIX_LINES` header-prefix code lines (return
        type, template, decorator) and `_HEADER_COMMENT_MAX_BLANK_LINES` blank
        line; a code line ending a statement or block (`;`, `{`, `}`) or a
        preprocessor line stops the walk -- except the unit's own forward
        declaration (`UNITTEST void f(int);` right above `UNITTEST void f(int) {`,
        curl's idiom), which is stepped over once. The comment block found is
        then rejected when it is the tail of a trailing comment on a code line
        above it (`#define X 1  /* room for ...` + `   names. */`), a license
        header, a punctuation divider, too short to explain anything, or
        commented-out code (the language's own `dead_code` rule).
        """
        raw = self.raw_content_lines
        if start_line <= 1 or not raw or not pos_lines:
            return False

        def comment_only(n: int) -> bool:  # 1-indexed
            p = pos_lines[n - 1].strip() if n - 1 < len(pos_lines) else ""
            return bool(p) and p == raw[n - 1].strip()

        def own_prototype_start(end: int) -> int:
            """1-indexed first line of this unit's forward declaration ending at
            `end`, or 0 when the `;` there ends anything else."""
            if not unit_name:
                return 0
            call = re.compile(r"(?<![\w$])" + re.escape(unit_name) + r"[ \t]*\(")
            for n in range(end, max(0, end - _HEADER_COMMENT_MAX_PROTOTYPE_LINES), -1):
                line = raw[n - 1].strip()
                if not line or comment_only(n) or (n != end and line.endswith((";", "{", "}"))):
                    return 0
                if call.search(line):
                    return n
            return 0

        j = min(start_line - 1, len(raw))
        prefix = blanks = 0
        stepped_prototype = False
        while j >= 1:
            text = raw[j - 1].strip()
            if comment_only(j):
                break
            if not text:
                blanks += 1
                if blanks > _HEADER_COMMENT_MAX_BLANK_LINES:
                    return False
            else:
                if text.endswith(";") and not blanks and not stepped_prototype:
                    proto = own_prototype_start(j)
                    if proto:
                        stepped_prototype = True
                        j = proto - 1
                        continue
                if blanks or prefix >= _HEADER_COMMENT_MAX_PREFIX_LINES:
                    return False
                if text.endswith((";", "{", "}")) or text.startswith("#"):
                    return False
                prefix += 1
            j -= 1
        if j < 1:
            return False

        k = j
        closes, opens = raw[j - 1].count("*/"), raw[j - 1].count("/*")
        while k > 1:
            prev = raw[k - 2]
            # A blank line inside a still-open `/* ... */` (a `*/` seen below, its
            # `/*` not yet) is part of the same comment: keep walking.
            if comment_only(k - 1) or (not prev.strip() and closes > opens):
                k -= 1
                closes += prev.count("*/")
                opens += prev.count("/*")
                continue
            break
        # A code line right above the block whose trailing `/*` comment is still
        # open: the block is that comment's continuation, not a header.
        above = pos_lines[k - 2] if k > 1 and k - 2 < len(pos_lines) else ""
        if above.rfind("/*") > above.rfind("*/"):
            return False
        block = "\n".join(raw[n - 1] for n in range(k, j + 1))

        if _HEADER_COMMENT_LICENSE.search(block):
            return False
        if hasattr(dead_code_pattern, "search") and dead_code_pattern.search(block):
            return False
        prose = _HEADER_COMMENT_MARKERS.sub(" ", block)
        if len(re.findall(r"[A-Za-z]{2,}", prose)) < _HEADER_COMMENT_MIN_WORDS:
            return False
        dense = re.sub(r"\s", "", prose)
        return bool(dense) and sum(c.isalnum() for c in dense) / len(dense) >= _HEADER_COMMENT_MIN_ALNUM_SHARE

    def _only_header_trivia_between(self, doc_end_line: int, start_line: int) -> bool:
        """#9330: True when every line strictly between a doc comment's last line and a unit's first line is blank, an
        annotation (`@Foo`, `@Foo(`, a `)` closing one), a `//` comment or an import / package line (a file-header
        doc), so the comment documents that unit."""
        if self.primary_lang_id == "ruby":
            return self._ruby_only_sig_between(doc_end_line, start_line)
        for text in self.raw_content_lines[doc_end_line : max(start_line - 1, doc_end_line)]:
            s = text.strip()
            if s and not s.startswith(("@", "//", ")", "import ", "package ")):
                return False
        return True

    _RUBY_MAGIC_COMMENT = re.compile(r"#\s*(?:rubocop:|typed:|frozen_string_literal|encoding:|sorbet:|:nodoc:)")

    def _ruby_rdoc_block_above(self, start_line: int) -> bool:
        """#9331: RDoc (and YARD) document a `def` with the plain `#` comment block directly above it, past a Sorbet `sig`. A
        block of only magic or linter comments (`# typed:`, `# rubocop:`, `# :nodoc:`) is not documentation, and a blank
        line detaches it."""
        raw = self.raw_content_lines
        j = start_line - 2  # 0-based index of the line above the def
        if 0 <= j < len(raw) and raw[j].strip() in ("end", "}"):
            for k in range(j - 1, max(-1, j - 12), -1):  # a `sig do ... end` / multi-line `sig { ... }` block
                t = raw[k].strip()
                if t.startswith("sig") and t[3:4] in (" ", "{", "("):
                    j = k - 1
                    break
        elif 0 <= j < len(raw) and raw[j].strip().startswith("sig") and raw[j].strip()[3:4] in (" ", "{", "("):
            j -= 1
        while 0 <= j < len(raw):
            t = raw[j].strip()
            if not t.startswith("#"):
                return False
            if not self._RUBY_MAGIC_COMMENT.match(t):
                return True
            j -= 1
        return False

    def _ruby_only_sig_between(self, doc_end_line: int, start_line: int) -> bool:
        """#9331: True when the lines between a Ruby doc comment and the `def` are only comments and a Sorbet `sig`
        (one line, `sig { ... }`, or a `sig do ... end` block): YARD and Sorbet attach the comment above a `sig` to the method. A blank
        line detaches the comment (the oracle's reading too)."""
        in_sig = False
        for text in self.raw_content_lines[doc_end_line : max(start_line - 1, doc_end_line)]:
            s = text.strip()
            if in_sig:
                if s in ("end", "}") or s.startswith(("end ", "} ")):
                    in_sig = False
                continue
            if s.startswith("#"):
                continue
            if s.startswith("sig") and (s[3:4] in ("", " ", "{", "(")):
                rest = s[3:].strip()
                in_sig = (rest.startswith("do") and not rest.endswith("end")) or (
                    rest.startswith("{") and rest.count("{") > rest.count("}")
                )
                continue
            return False
        return True

    def _has_below_position_doc_text(self, start_line: int, lang_id: str) -> bool:
        """Did the docstring-position family's own below-header STRING/BLOCK
        doc text exist -- as opposed to an ordinary comment?

        #2908 Phase 2, D3 fallback: python's real triple-quoted docstring
        lives in `code_stream` as a string literal, not a comment, so the
        positional `doc`-rule pass (built from a comment-preserving stream)
        cannot see it there -- confirmed in `splice()`. The decided fallback
        is narrow: for the docstring-position family ONLY, a below-header
        line opening one of `_BELOW_POSITION_DOC_MARKERS` also sets
        `is_documented`. This does NOT replicate
        `_extract_documentation_tether`'s "Harvest Below" branch verbatim --
        that branch also opens on `#`/`%`, which is a real, positionally-
        visible comment already covered by path A whenever it actually
        matches the language's `doc` rule; treating "any comment exists
        here" as sufficient would re-import exactly the per-language bias
        docs/risk_documentation_contract.md D3 exists to keep out. Also
        excludes "Harvest Above" entirely, for the same reason.
        """
        if lang_id not in _DOCSTRING_POSITION_LANGS:
            return False
        if not hasattr(self, "raw_content_lines") or not self.raw_content_lines:
            return False

        i = start_line - 1
        if i < 0 or i >= len(self.raw_content_lines):
            return False

        for j in range(i + 1, min(len(self.raw_content_lines), i + 10)):
            nxt = self.raw_content_lines[j].strip()
            if not nxt:
                continue
            return nxt.startswith(self._BELOW_POSITION_DOC_MARKERS)

        return False

    def _embedded_payload_start(self, content: str, trigger: dict[str, Any], end_idx: int) -> int:
        """#2549: where the embedded language's own text begins.

        The handshake's opening delimiter belongs to whichever language wrote
        it. For the markup handshakes that is the host document (`<script
        defer>` is html; only what follows the `>` is JavaScript), so the
        segment boundary moves to the end of the open tag -- otherwise html's
        `func_start`, whose only anchor is that tag, can never fire once the
        splitter has run. Everything else -- and any tag this cannot resolve
        (unterminated, or longer than the lookahead limit) -- keeps the
        pre-#2549 boundary at the trigger's own start.

        Mirrors `Prism._embedded_payload_start`; the two partitioners are
        deliberate parallel implementations (same reason `_mask_lua_long_
        brackets` exists in both), and `tests/core_engine/test_language_lens.py`
        asserts they stay in step.
        """
        open_delimiter = trigger.get("open_delimiter")
        if open_delimiter is None:
            return trigger["start"]
        limit = min(trigger["trigger_end"] + self.HANDSHAKE_LOOKAHEAD_LIMIT, len(content))
        m = open_delimiter.match(content, trigger["trigger_end"], limit)
        if m is None or m.end() > end_idx:
            return trigger["start"]
        return m.end()

    def _partition_segments(self, content: str, primary_id: str) -> list[tuple[str, str, int]]:
        """Splits content into language segments based on handshake triggers."""
        segments = []
        last_idx = 0
        current_line_offset = 0

        # #2440: detect triggers against a view where Lua long-bracket string
        # bodies are blanked (offsets preserved); every slice below still uses
        # the untouched `content`.
        scan_view = _mask_lua_long_brackets(content) if primary_id == "lua" else content

        triggers = []
        for h in self.HANDSHAKE_REGISTRY:
            for m in h["trigger"].finditer(scan_view):
                triggers.append(
                    {
                        "start": m.start(),
                        "end_pattern": h["end"],
                        "target": h["target"],
                        "pair": h["pair"],
                        "open_delimiter": h.get("open_delimiter"),
                        "trigger_end": m.end(),
                    }
                )

        triggers.sort(key=lambda x: x["start"])

        for t in triggers:
            if t["start"] < last_idx:
                continue
            if t["target"] == "assembly" and primary_id in _NATIVE_INLINE_ASM_HOSTS:
                continue

            if t["pair"]:
                open_char, close_char = t["pair"]
                end_idx = self._find_balanced_end(
                    content, t["start"], open_char, close_char, self.HANDSHAKE_LOOKAHEAD_LIMIT
                )
            else:
                search_limit = min(t["trigger_end"] + self.HANDSHAKE_LOOKAHEAD_LIMIT, len(content))
                end_match = t["end_pattern"].search(scan_view, pos=t["trigger_end"], endpos=search_limit)
                end_idx = end_match.end() if end_match else len(content)

            # #2549: the opening `<script ...>` / `<style ...>` tag is host
            # markup and stays in the primary segment, so the host language's
            # own rules still see it; the embedded segment starts at the `>`.
            payload_start = self._embedded_payload_start(content, t, end_idx)

            if payload_start > last_idx:
                chunk = content[last_idx:payload_start]
                segments.append((primary_id, chunk, current_line_offset))
                current_line_offset += chunk.count("\n")

            chunk = content[payload_start:end_idx]
            segments.append((t["target"], chunk, current_line_offset))
            current_line_offset += chunk.count("\n")
            last_idx = end_idx

        if last_idx < len(content):
            chunk = content[last_idx:]
            segments.append((primary_id, chunk, current_line_offset))

        return segments if segments else [(primary_id, content, 0)]

    def _find_balanced_end(
        self, safe_text: str, start_pos: int, opener: str, closer: str, max_span: int | None = None
    ) -> int:
        """
        C-Optimized jump-tracking algorithm.
        Expects 'safe_text' where string literals and comments have already been shielded.
        `max_span` pins the scan to that lookahead (an embedded-block handshake passes its own). Otherwise
        a scope still open at HANDSHAKE_LOOKAHEAD_LIMIT is rescanned out to BODY_LOOKAHEAD_LIMIT, and the
        longer answer is kept only when it closes: a malformed scope stays cut where it always was.
        """
        end, closed = self._scan_balanced(
            safe_text, start_pos, opener, closer, max_span or self.HANDSHAKE_LOOKAHEAD_LIMIT
        )
        if closed or max_span is not None or start_pos + self.HANDSHAKE_LOOKAHEAD_LIMIT >= len(safe_text):
            return end
        longer, longer_closed = self._scan_balanced(safe_text, start_pos, opener, closer, self.BODY_LOOKAHEAD_LIMIT)
        return longer if longer_closed else end

    def _scan_balanced(self, safe_text: str, start_pos: int, opener: str, closer: str, span: int) -> tuple[int, bool]:
        """One bounded scan: (end, closed). `closed` is False when the limit or the text ended first."""
        depth = 0
        limit = min(start_pos + span, len(safe_text))
        pos = start_pos

        while pos < limit:
            # Ask the C-engine to instantly find the next brace, bypassing Python loops
            next_open = safe_text.find(opener, pos, limit)
            next_close = safe_text.find(closer, pos, limit)

            # If there are no more closing braces, the scope is truncated/malformed. Bail out.
            if next_close == -1:
                break

            # If the opener comes next, dive one level deeper
            if next_open != -1 and next_open < next_close:
                depth += 1
                pos = next_open + 1

                if depth > self.MAX_DEPTH:
                    depth = self.MAX_DEPTH

            # If the closer comes next, surface one level
            else:
                depth -= 1
                pos = next_close + 1

                # We have cleanly exited the original scope
                if depth <= 0:
                    return pos, True

        return limit, False

    def _resolve_class_scope_end(
        self,
        safe_stream: str,
        header_start: int,
        fallback_end_idx: int,
        use_indentation: bool,
    ) -> int:
        """
        Resolves a class declaration's true end boundary via brace-depth (or,
        for indentation-scoped languages, dedent-depth) tracking, instead of a
        flat "ends at the next class match" boundary -- which truncates an
        outer class's scope the instant it contains a nested class, since the
        nested class's own `class` keyword becomes that "next match" (#1040).
        `fallback_end_idx` -- the old flat boundary -- is used only when no
        real body can be located (e.g. a brace-less forward declaration).
        `safe_stream` must be the same length as the original code_stream
        (shielding preserves newlines), so indices computed here stay valid
        against it.

        Deliberately anchored on `header_start` (`match.start()`) only, never
        `match.end()`: class_pattern's optional inheritance capture
        (`:\\s*([a-zA-Z0-9_]+)`) lets `\\s*` cross a newline, so for a
        brace-less header like `class Inner:` it can walk onto the *next*
        line and capture its first identifier (e.g. the `def` of a nested
        method) as a bogus "inheritance" token -- pushing `match.end()` well
        past the header's own line. Recomputing the header line directly
        from `header_start` sidesteps that pre-existing regex quirk instead
        of relying on a `match.end()` that isn't trustworthy here.
        """
        line_start_idx = safe_stream.rfind("\n", 0, header_start) + 1
        header_line_end = safe_stream.find("\n", header_start)
        header_line_end = len(safe_stream) if header_line_end == -1 else header_line_end

        if use_indentation:
            header_line = safe_stream[line_start_idx:header_line_end]
            base_indent = len(header_line) - len(header_line.lstrip())

            scan_pos = header_line_end + 1 if header_line_end < len(safe_stream) else len(safe_stream)

            while scan_pos < len(safe_stream):
                next_nl = safe_stream.find("\n", scan_pos)
                line_end = len(safe_stream) if next_nl == -1 else next_nl + 1
                line = safe_stream[scan_pos:line_end]
                stripped = line.lstrip()
                if stripped:
                    indent = len(line) - len(stripped)
                    if indent <= base_indent:
                        return scan_pos
                scan_pos = line_end
            return len(safe_stream)

        search_limit = min(header_start + 2000, len(safe_stream))
        if self.primary_lang_id == "erlang":
            # #9200: `-module(x).` / `-record(x, {...}).` is one form that holds no function; it ends at
            # its own `).`, not at the first `{` of a later clause.
            closing = _ERLANG_ATTRIBUTE_END.search(safe_stream, line_start_idx, search_limit)
            return closing.end() if closing else header_line_end
        if self.primary_lang_id == "r":
            # #9200: a class is the `setClass(...)` / `R6Class(...)` call, not the first method's `{`
            paren_idx = safe_stream.find("(", line_start_idx, search_limit)
            if paren_idx == -1:
                return header_line_end
            return self._find_balanced_end(safe_stream, paren_idx, "(", ")")
        if self.primary_lang_id == "rust":
            # #8161 (R2): a tuple or unit struct (`struct X;`, `struct X(T);`, `struct X<T>(T) where ..;`) has
            # no body: its span ends at that `;`, not at the next block's `{` (an `impl`, whose methods it stole)
            found = _rust_header_end(safe_stream, header_start, search_limit)
            if found is not None and found[1] == ";":
                return found[0] + 1
        brace_idx = safe_stream.find("{", header_start, search_limit)
        if self.primary_lang_id in ("javascript", "typescript") and brace_idx != -1:
            brace_idx = _ts_js_class_body_open(safe_stream, header_start, search_limit) or brace_idx
        if brace_idx == -1:
            return fallback_end_idx
        return self._find_balanced_end(safe_stream, brace_idx, "{", "}")

    def _correlate_signals(self, targets: list[int], dampeners: list[int], max_distance: int = 500) -> tuple[int, int]:
        """
        Sweeps two sorted lists of indices to find how many targets are within
        'max_distance' of a dampener. Runs in O(N) linear time.

        Extracted to gitgalaxy.core.spatial_correlation (#346) so the same
        primitive is reusable outside this class; kept here as a thin
        delegating wrapper for backward compatibility with existing callers.
        """
        return _correlate_signals_impl(targets, dampeners, max_distance)

    # The three AppSec sensor keys coding_analysis injects into every counts dict
    # (see below); factored out so `_active_coding_rules` and coding_analysis agree
    # on exactly which mapped keys are valid.
    _APPSEC_KEYS = ("memory_scraping", "exfiltration_camouflage", "rce_funnel")

    def _active_coding_rules(
        self, seg_lang: str
    ) -> list[tuple[str, Any, str, RulePrefilterGate | None, re.Pattern[str] | None]]:
        """#PERF: the eligible `(rule_name, pattern, mapped_key, gate, line_gate)`
        rules for a language, computed once and cached. The eligibility tests --
        skip `_`-prefixed meta keys and falsy/trivial patterns, resolve the
        CORE_MAPPING key, and drop rules whose mapped key isn't in the counts
        schema -- depend only on the static ruleset, so caching them removes tens
        of thousands of redundant `pattern.pattern.replace(...)*3.strip()` calls
        per scan. An unregistered rule is warned about once here rather than once
        per file.

        `gate` (#3069) is the rule's required-literal prefilter -- see
        rule_prefilter.derive_literal_gate for the one-sided contract -- or
        None for rules with no safe gate. Derived here, at cache fill, because
        the AST walk costs ~100x a finditer over a small file; per-language
        once-per-process is the right amortization.

        `line_gate` (#3072) is the candidate-line scanner for rules the
        registry opts in via `_line_gates` -- see
        rule_prefilter.build_line_gate -- or None. build_line_gate refusing an
        opted-in rule (a rule edit broke line-locality) is a lost optimization,
        never an error: the rule simply runs whole-segment. It is logged at
        debug because the registry property test in test_line_gates.py is the
        loud guard for that regression."""
        cache = self.__dict__.setdefault("_active_rules_cache", {})
        cached = cache.get(seg_lang)
        if cached is not None:
            return cached
        rules_dict = self._rules_of(self.languages.get(seg_lang, {}))
        line_gate_names = rules_dict.get("_line_gates") or ()
        valid_keys = set(self.UNIVERSAL_METRICS_SCHEMA).union(self._APPSEC_KEYS)
        active: list[tuple[str, Any, str, RulePrefilterGate | None, re.Pattern[str] | None]] = []
        seen_rule_names: set[str] = set()
        for rule_name, pattern in rules_dict.items():
            if rule_name.startswith("_") or rule_name == "calls_out" or not pattern:
                continue
            mapped_key = self.CORE_MAPPING.get(rule_name, rule_name)
            if mapped_key == "hardcoded_secrets":
                # #5467: not a base-schema signal; the security lens owns it (sec_hardcoded_secrets).
                continue
            if mapped_key not in valid_keys:
                self.logger.warning(
                    f"[DIAGNOSTIC] Unregistered rule '{mapped_key}' found in '{seg_lang}'. Ignoring to preserve schema."
                )
                continue
            raw_pat = getattr(pattern, "pattern", str(pattern))
            clean_pat = raw_pat.replace("(?i)", "").replace("(?m)", "").replace("(?s)", "").strip()
            if clean_pat in ("", "()", "(?:)", "^", "$"):
                continue
            seen_rule_names.add(rule_name)
            line_gate = None
            if hasattr(pattern, "finditer"):
                gate = derive_literal_gate(pattern)
                if rule_name in line_gate_names:
                    line_gate = build_line_gate(pattern)
                    if line_gate is None:
                        self.logger.debug(
                            f"[DIAGNOSTIC] '{seg_lang}' declares a _line_gates entry for "
                            f"'{rule_name}' but the pattern is not line-gateable; running whole-segment."
                        )
            else:
                gate = None
            active.append((rule_name, pattern, mapped_key, gate, line_gate))
        for name in line_gate_names:
            if name not in seen_rule_names:
                self.logger.warning(
                    f"[DIAGNOSTIC] '_line_gates' entry '{name}' in '{seg_lang}' names no active rule. Ignoring."
                )
        cache[seg_lang] = active
        return active

    def coding_analysis(
        self, segments: list[tuple[str, str, int]], regex_telemetry: dict | None = None
    ) -> tuple[dict[str, int], dict[str, int], list[dict[str, list[int]]], list[str], dict[str, list[int]]]:
        counts: dict[str, int] = dict.fromkeys(self.UNIVERSAL_METRICS_SCHEMA, 0)

        # --- THE FIX: INJECT APPSEC SENSORS ---
        # Force the new Phase 4 sensors into the schema so the LogicSplicer doesn't ignore them
        for appsec_key in self._APPSEC_KEYS:
            if appsec_key not in counts:
                counts[appsec_key] = 0

        # The proximity tally (#2813): the five spatial_correlation.py pairs write
        # ONLY here; the recorded counts stay raw and the score layer applies
        # these through PROXIMITY_WEIGHTS / weighted_count().
        mitigations: dict[str, int] = {
            "mitigated_danger": 0,
            "mitigated_memory_allocs": 0,
            "amplified_race_conditions": 0,
            "amplified_exfiltration": 0,
            "amplified_cascading_flux": 0,
        }
        segment_spatial_maps = []
        extracted_parents: list[str]
        extracted_parents = []
        threat_locations: dict[str, list[int]] = {}

        for seg_lang, seg_code, current_line_offset in segments:
            # 1. Grab the language-specific rules
            rules = self._rules_of(self.languages.get(seg_lang, {})).copy()

            # #2814: blank statically-dead C-family preprocessor branches before
            # any rule runs, so a hit inside `#if 0` is not counted at file or
            # function level. Length-preserving, so threat_locations line
            # numbers and the spatial_map offsets below stay valid. No-op for
            # non-C-family segments and for unknown/live conditions.
            seg_code = self._blank_dead_preproc_branches(seg_code, seg_lang)

            seg_len = len(seg_code)

            # #PERF: converting each match offset to a line number below used
            # `seg_code.count("\n", 0, m.start())` -- O(seg_len) per match, so
            # O(matches x seg_len) per segment (the same O(N^2) family as the
            # class-loop and orphan scans; ~3.9s on a 1MB single-segment header).
            # Precompute this segment's newline offsets once; each conversion is
            # then an O(log n) bisect. bisect_left(offsets, pos) == count of "\n"
            # strictly before pos == seg_code.count("\n", 0, pos).
            _seg_nl: list[int] = []
            _sp = seg_code.find("\n")
            while _sp != -1:
                _seg_nl.append(_sp)
                _sp = seg_code.find("\n", _sp + 1)

            def _seg_line(pos: int, _nl: list[int] = _seg_nl, _offset: int = current_line_offset) -> int:
                return _offset + bisect.bisect_left(_nl, pos) + 1

            # #2674: a registry may declare `_scope_filters: {rule_name: filter_name}`
            # for rules whose regex can match a construct that only *sometimes*
            # means what the rule counts, and where the deciding context is the
            # ENCLOSING FORM rather than anything a flat pattern can see (scheme's
            # `(define x v)` is a global at module level and a local binding
            # inside any lambda/let/procedure body, at identical indentation).
            # The filter runs over the same segment the regex ran over and only
            # ever REMOVES matches, so counts, spatial_map and threat_locations
            # stay mutually consistent. Scans are cached per segment because a
            # filter's structural pass is independent of which rule asks for it.
            scope_filters: dict[str, str] = self._effective_scope_filters(seg_lang, rules)
            scope_cache: dict[str, Any] = {}
            # A language whose words run through hyphens (COBOL: `WRITE-LINE`,
            # `END-IF`, `SQLCODE-DISPLAY`) opts in with `_hyphenated_words`: a
            # rule match glued to such a word on either side is part of a NAME,
            # not the keyword the rule counts. `\b` fires at every hyphen, so the
            # rules' own boundaries cannot say this; see _glued_to_hyphen_word.
            hyphen_words: bool = bool(rules.get("_hyphenated_words"))

            # ---> NEW: Spatial Map for this segment <---
            spatial_map: dict[str, list[int]] = {}
            first_bindings = 0

            # #3069: the fold_haystack view backing case-insensitive prefilter
            # gates. Computed lazily -- only languages with IGNORECASE rules
            # (cobol/powershell/sql-family, not the c/ts hot path) ever pay
            # the folding pass, and then only once per segment.
            seg_fold: str | None = None

            # #PERF: rule eligibility (skip `_`-meta keys, empty/trivial
            # patterns, and rules whose mapped key isn't in the counts schema)
            # depends only on the language's static ruleset, not the file. It used
            # to re-run for every rule of every file -- recomputing
            # `pattern.pattern.replace(...)*3.strip()` and the membership tests
            # tens of thousands of times per scan. Compute it once per language
            # and cache it (see `_active_coding_rules`).
            for rule_name, pattern, mapped_key, gate, line_gate in self._active_coding_rules(seg_lang):
                try:
                    t_rule_start = time.perf_counter()

                    # #3069: the required-literal gate. If none of the rule's
                    # required literals occur in the segment, the regex cannot
                    # match (rule_prefilter's one-sided contract), so the
                    # whole finditer sweep -- the dominant CPU cost on large
                    # files -- is skipped. The skip must still mirror the
                    # zero-match bookkeeping below: spatial_map gets its
                    # empty-list key (spatial_correlation and the rce_funnel
                    # amplifier do `in spatial_map` presence tests) and the
                    # telemetry key absorbs the gate-check time so profiling
                    # attributes the gate's own overhead.
                    if gate is not None:
                        gate_literals, gate_needs_fold = gate
                        if gate_needs_fold:
                            if seg_fold is None:
                                seg_fold = fold_haystack(seg_code)
                            gate_hay = seg_fold
                        else:
                            gate_hay = seg_code
                        if not any(lit in gate_hay for lit in gate_literals):
                            spatial_map.setdefault(mapped_key, [])
                            if regex_telemetry is not None:
                                key = f"{seg_lang}::{rule_name}"
                                regex_telemetry[key] = regex_telemetry.get(key, 0.0) + (
                                    time.perf_counter() - t_rule_start
                                )
                            continue

                    # ---> THE UPGRADE: Spatial Mapping instead of raw counting <---
                    if hasattr(pattern, "finditer"):
                        # #3072: rules whose pattern is provably line-local
                        # (see rule_prefilter.line_gated_finditer's
                        # equivalence argument) sweep only the runs of lines
                        # containing a required literal. Same Match objects,
                        # same order, same offsets -- everything below is
                        # oblivious to which path produced them. The segment
                        # gate has already passed by this point; both gates
                        # coexist (segment gate skips whole files, line gate
                        # thins the survivors).
                        if line_gate is not None:
                            matches = line_gated_finditer(pattern, line_gate, seg_code)
                        else:
                            matches = list(pattern.finditer(seg_code))
                        scope_filter_name = scope_filters.get(rule_name)
                        if scope_filter_name and matches:
                            unfiltered = len(matches)
                            matches = self._apply_scope_filter(
                                scope_filter_name, seg_lang, rule_name, seg_code, matches, scope_cache
                            )
                            if "python_first_binding" in scope_filter_name:
                                first_bindings += unfiltered - len(matches)
                        if hyphen_words and matches:
                            matches = [m for m in matches if not _glued_to_hyphen_word(seg_code, m.start(), m.end())]
                        # #3641: the same keyword-named methods the slicer adds, so
                        # the count and the function list agree (#2753).
                        class_methods = rule_name == "func_start" and seg_lang in ("javascript", "typescript")
                        if class_methods and _TS_JS_KEYWORD_METHOD.search(seg_code):
                            safe_seg = self._build_brace_safe_stream(seg_code, seg_lang)
                            matches = _ts_js_merge_matches(matches, self._ts_js_keyword_methods(safe_seg, seg_lang))
                        # #10124: the file-level `args` count includes the same keyword-named method headers.
                        if (
                            rule_name == "args"
                            and seg_lang in ("javascript", "typescript")
                            and _TS_JS_KEYWORD_METHOD.search(seg_code)
                        ):
                            safe_seg = self._build_brace_safe_stream(seg_code, seg_lang)
                            matches = _ts_js_merge_args_matches(
                                matches, self._ts_js_keyword_methods(safe_seg, seg_lang)
                            )
                        # #10124: drop control statements, as the slicer does; `args` counts them too.
                        if (
                            rule_name in ("func_start", "args")
                            and seg_lang in ("javascript", "typescript")
                            and any(_TS_JS_STATEMENT_HEAD.match(seg_code, m.start()) for m in matches)
                        ):
                            safe_seg = self._build_brace_safe_stream(seg_code, seg_lang)
                            matches = _ts_js_drop_statements(matches, safe_seg, seg_lang)
                        member_starts: dict[int, int] = {}
                        if class_methods and _JS_LINE_DECORATOR.search(seg_code):
                            safe_seg = self._build_brace_safe_stream(seg_code, seg_lang)
                            decorated = _js_decorated_members(matches, safe_seg, pattern, seg_lang)
                            matches, member_starts = decorated.matches, decorated.starts
                        hit_indices = [_js_match_start(m, member_starts) for m in matches]

                        # ---> Offset to LOC Conversion (#PERF: bind the
                        # threat_locations list once and extend, instead of a
                        # setdefault dict lookup per match) <---
                        if hit_indices:
                            threat_locations.setdefault(mapped_key, []).extend(_seg_line(idx) for idx in hit_indices)

                        # ---> THE LINEAGE EXTRACTOR <---
                        # In a `class Foo extends Bar` shape, group 1 is the name
                        # and group 2 is the inheritance parent. But #1983:
                        # alternation-shaped class_start rules (fortran
                        # `MODULE (g1) | TYPE (g2)`, dockerfile `FROM .. AS (g1) |
                        # FROM (g2)`, lua, abap) land the NAME in group 1 OR group
                        # 2, never both -- so a bare `TYPE foo` / `FROM debian`
                        # would otherwise sweep its own name into parent_entity.
                        # Group 2 is only a real parent when group 1 also fired --
                        # the same rule _resolve_class_start_match already applies
                        # on the named-class path.
                        if rule_name == "class_start" and pattern.groups >= 2:
                            extracted_parents.extend(m.group(2).strip() for m in matches if m.group(2) and m.group(1))
                    else:
                        matches = list(re.finditer(str(pattern), seg_code))
                        hit_indices = [m.start() for m in matches]

                        # ---> Offset to LOC Conversion (#PERF: bind the
                        # threat_locations list once and extend, instead of a
                        # setdefault dict lookup per match) <---
                        if hit_indices:
                            threat_locations.setdefault(mapped_key, []).extend(_seg_line(idx) for idx in hit_indices)

                    c = len(hit_indices)

                    # #2804: COBOL's `args` rule captures a whole USING/RETURNING
                    # operand list in one group, so a bare match count reads
                    # CLAUSES, not declared parameters -- `USING A, B, C` scored 1,
                    # the same as `USING A`. Count the operands the clauses actually
                    # declare instead (a real linkage section passes several). The
                    # per-clause `hit_indices`/`spatial_map` entries are left as-is
                    # (they mark WHERE the clauses are, for line locations); only the
                    # tallied magnitude switches from clause-count to operand-count.
                    if seg_lang == "cobol" and rule_name == "args" and matches:
                        c = sum(
                            self._count_cobol_using_operands(m.group(1) if m.lastindex else m.group(0)) for m in matches
                        )

                    t_elapsed = time.perf_counter() - t_rule_start

                    if regex_telemetry is not None:
                        key = f"{seg_lang}::{rule_name}"
                        regex_telemetry[key] = regex_telemetry.get(key, 0.0) + t_elapsed
                    if t_elapsed > 0.5:
                        self.logger.debug(f"[REGEX-TRACE] ^-- SLOW RULE: '{rule_name}' took {t_elapsed:.4f}s")

                    if c > seg_len and seg_len > 0:
                        c = 0
                        hit_indices = []

                    counts[mapped_key] += c
                    spatial_map.setdefault(mapped_key, []).extend(hit_indices)

                except Exception as e:  # per-rule isolation: one rule's regex failure shouldn't abort the remaining rules for this file
                    self.logger.error(
                        f"[DIAGNOSTIC] Regex failure in rule '{rule_name}' for language '{seg_lang}': {e}"
                    )

            # #9590: Python calls through a name an import bound (`from time import sleep as nap`)
            # #9810: Go's twin, plus method calls on typed values (`t.In(loc)`, `f.SetInt(7)`, `l.Info("up")`)
            extra_spans: dict[str, list[tuple[int, int]]] = {}
            if seg_lang == "python":
                extra_spans = python_import_aliases.alias_hits(seg_code)
            elif seg_lang == "go":
                extra_spans = go_bound_calls.extra_hits(
                    seg_code, self._outside_literals_stream(seg_lang, "debug_prints", seg_code, scope_cache), rules
                )
            if extra_spans:
                for fam, spans in extra_spans.items():
                    existing = sorted(spatial_map.get(fam, ()))
                    fresh = []
                    for a, b in spans:
                        i = bisect.bisect_left(existing, a)
                        if i < len(existing) and existing[i] < b:
                            continue  # the family's own rule already counted this call
                        fresh.append(a)
                    if fresh and fam in counts:
                        counts[fam] += len(fresh)
                        spatial_map.setdefault(fam, []).extend(fresh)
                        threat_locations.setdefault(fam, []).extend(_seg_line(i) for i in fresh)

            # ---> NEW: SPATIAL CORRELATION (Runs once per segment) <---

            # ==============================================================================

            # galaxyscope:ignore sec_high_risk_execution
            # PHASE 4: AI APPSEC SENSORS (The Checkmarx/Bitwarden Defense)
            # ==============================================================================

            # galaxyscope:ignore sec_high_risk_execution
            # 0a. The Exfiltration Distance Check has been RELOCATED (#102) to
            # apply_amplifier_correlations() in gitgalaxy.core.spatial_correlation,
            # called from _function_slice() -- it was the one correlate() pair
            # #346/#348 missed when they enumerated and migrated the other six,
            # so it kept running flat/unscoped after everything else had moved
            # to same-function scoping.

            # 0b. The RCE Funnel Amplifier
            if "rce_funnel" in spatial_map:
                # RCE funnels inside JS/TS/Python are fatal structural anomalies. Multiply the mass.
                counts["rce_funnel"] += len(spatial_map["rce_funnel"]) * 50
            # ==============================================================================

            # galaxyscope:ignore sec_high_risk_execution

            # 1. RCE Weaponization (proximity correlation of a source and a sink
            # signal, not value-level taint tracking; see spatial_correlation.py's
            # NAMING NOTE), 2. The Silencer Region,
            # 3. The Race Condition Radar, 5. The Memory Leak / UAF Tracker, and
            # 6. The OOM Bomb have all been RELOCATED (#346 phase 1, #348 phase 2)
            # to apply_dampener_correlations()/apply_amplifier_correlations() in
            # gitgalaxy.core.spatial_correlation, called from _function_slice()
            # once real satellite/function boundaries exist -- coding_analysis()
            # runs before those boundaries are computed, so none of these six
            # pairs ever had real scope available to them here.
            #
            # 4. The Active Hemorrhage is NOT relocated to that same in-detector
            # correlation step: its target key ("sec_hardcoded_secrets") is the
            # Passive Security Lens Observer name, only ever populated by
            # security_lens.py in galaxyscope.py's Phase 5.5 -- strictly after
            # this function (and _function_slice()) have both already returned.
            # It is instead reimplemented as a genuine post-hoc correlation in
            # galaxyscope.py, against the persisted threat_locations ledger, via
            # spatial_correlation.correlate_against_ledger() (#348).

            # Capture indentation signatures (#3069: precompiled -- these two
            # ran through the re-cache lookup once per segment)
            counts["indent_tabs"] += len(_INDENT_TABS_PATTERN.findall(seg_code))
            counts["indent_spaces"] += len(_INDENT_SPACES_PATTERN.findall(seg_code))
            # #11125: the per-function step and the correlations bisect these lists, and the alias / typed-value hits
            # above are appended after the rule's own. Sort every family, whichever step fed it.
            for hits in spatial_map.values():
                hits.sort()
            segment_spatial_maps.append(spatial_map)
            if first_bindings:
                mitigations["first_bindings"] = mitigations.get("first_bindings", 0) + first_bindings

        return counts, mitigations, segment_spatial_maps, extracted_parents, threat_locations

    def comment_analysis(self, comment_stream: str, lang_id: str, counts: dict[str, int]) -> dict[str, int]:
        """
        Analyzes the comment stream for developer intent, technical debt, and traceability.
        Kept strictly separated from active coding analysis to maintain Separation of Concerns.
        """
        if not comment_stream:
            return counts

        rules = self._rules_of(self.languages.get(lang_id, {}))

        # The specific rules designed to extract telemetry from human-readable text
        comment_rules = [
            "dead_code",
            "doc",
            "ownership",
            "planned_debt",
            "fragile_debt",
            "spec_exposure",
            # Literate-Programming Extension Pack (#691): these only exist on
            # markdown's rules dict today, so this is a no-op for every other
            # language -- same graceful-fallback shape as the six keys above.
            "lit_code_blocks",
            "lit_diagrams",
            "lit_headers",
            "lit_links",
        ]

        for rule_name in comment_rules:
            pattern = rules.get(rule_name)
            mapped_key = self.CORE_MAPPING.get(rule_name, rule_name)

            # Ensure the pattern exists and the key is safely in our 51-element schema
            if pattern and mapped_key in counts:
                try:
                    if hasattr(pattern, "findall"):
                        c = len(pattern.findall(comment_stream))
                    else:
                        c = len(re.findall(str(pattern), comment_stream))

                    counts[mapped_key] += c

                except Exception as e:
                    self.logger.error(f"[DIAGNOSTIC] Comment stream regex failure in '{rule_name}': {e}")

        # #9429: a directive whose home is a column-0 comment (Go `//go:`) is invisible to the code-stream rules
        raw_rules = self.languages.get(lang_id, {}).get("raw_directive_rules") or {}
        if raw_rules and self.raw_content_lines:
            raw_text = "\n".join(self.raw_content_lines)
            for rule_name, scan in raw_rules.items():
                mapped_key = self.CORE_MAPPING.get(rule_name, rule_name)
                if mapped_key in counts:
                    counts[mapped_key] += sum(1 for m in scan.finditer(raw_text) if m.group("hit"))

        return counts

    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution
    # PRE-PROCESSING HELPERS
    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution

    def _js_enclosing_parameter_calls(self, functions: list[FunctionNode], code_stream: str) -> None:
        """#10709: mark an inner unit's bare `done()` when an enclosing unit binds `done` as a parameter (or as a
        local holding a call's result) and no function of that name is written inside it."""
        units = sorted(
            (u for u in functions if not u.get("is_synthetic_slice")), key=lambda u: int(u.get("start_idx", 0) or 0)
        )
        starts = sorted((u["start_line"], u["name"]) for u in units)
        own_names = {name for _, name in starts}
        outermost: set[str] = set()
        reach = 0
        for u in units:
            if u["end_line"] > reach:
                outermost.add(u["name"])
                reach = u["end_line"]
        # a function the factory holds inside it is not visible at module level: it does not hide the destructured name
        module_values = {
            n: factory
            for n, factory in self._js_module_values.items()
            if n not in (outermost if factory else own_names)
        }
        # per enclosing unit: each bound name's spans, and the names of the functions written inside it
        inside: dict[int, tuple[dict[str, list[tuple[int, int, str]]], set[str]]] = {}
        around: list[FunctionNode] = []
        for func in units:
            at = int(func.get("start_idx", 0) or 0)
            # units nest by line, so the ones still open here are this unit's enclosers
            while around and around[-1]["end_line"] < func["end_line"]:
                around.pop()
            outers = [u for u in around if int(u.get("start_idx", 0) or 0) < at]
            around.append(func)
            bare = [c for c, quals in func.get("calls_out_qualifiers", {}).items() if "" in quals and c != func["name"]]
            if not bare:
                continue
            # name -> the factory of the innermost binding outside the unit (or "")
            bound_outside = {c: module_values[c] for c in bare if c in module_values}
            for outer in outers:
                start = int(outer.get("start_idx", 0) or 0)
                if start not in inside:
                    end = start
                    for _ in range(outer["end_line"] - outer["start_line"] + 1):
                        end = code_stream.find("\n", end) + 1 or len(code_stream)
                    text = self._apply_literal_shield(code_stream[start:end], self.primary_lang_id)
                    spans: dict[str, list[tuple[int, int, str]]] = {}
                    for names, lo, hi, head in js_param_scopes(text) + js_local_value_scopes(text, self._js_factories):
                        for name in names:
                            spans.setdefault(name, []).append((lo, hi, head))
                    first = bisect.bisect_right(starts, (outer["start_line"], chr(0x10FFFF)))
                    last = bisect.bisect_right(starts, (outer["end_line"], chr(0x10FFFF)))
                    inside[start] = spans, {name for _, name in starts[first:last]}
                spans, nested = inside[start]
                for c in bare:
                    covering = [(lo, head) for lo, hi, head in spans.get(c, ()) if lo <= at - start <= hi]
                    if c not in nested and covering:
                        head = max(covering)[1]
                        bound_outside[c] = head[1:] if head.startswith("=") else ""
            for c, factory in bound_outside.items():
                head = factory.partition("#")[0]
                if factory and not any(head in inside[int(u.get("start_idx", 0) or 0)][0] for u in outers):
                    factory = self._js_imported_factory(factory)
                types = func.setdefault("calls_out_receiver_types", {})
                # the unit's own binding, already recorded, hides the outer one
                if f"@param:{c}" not in types and factory:
                    types[f"@factory:{c}"] = factory
                types[f"@param:{c}"] = "1"

    def _js_imported_factory(self, expr: str) -> str:
        """`@factory:` value `expr` with a factory the file imports under another name (`make` of
        `import { createAdder as make }`) spelled as its definition is."""
        head, mark, member = expr.partition("#")
        return self._name_renames.get(head, head) + mark + member

    def _apply_literal_shield(self, text: str, lang_id: str | None = None) -> str:
        """`_shield_literals` once per (text, language) per file: it is pure, and the file's text is shielded by
        splice, the slicer and the call scan alike."""
        key = ("literal", text, lang_id)
        memo = self._shield_memo
        shielded = memo.get(key)
        if shielded is None:
            shielded = memo[key] = self._shield_literals(text, lang_id)
        return cast(str, shielded)

    def _shield_literals(self, text: str, lang_id: str | None = None) -> str:
        """
        The Smarter Atomic Literal Shield: Handles C++ Raw Strings, Python Triple Quotes,
        and safely isolates Heredocs to prevent Quote Desynchronization.
        """
        if len(text) > 500000:
            self.logger.warning(f"[DIAGNOSTIC-SHIELD] Extremely long block ({len(text)} chars). Shielding may be slow.")

        if lang_id == "matlab":
            return _shield_matlab_literals_and_comments(text)
        if lang_id == "agc_assembly":
            # #9972: yaYUL has no string literals. An apostrophe is a label character (Luminary `TCF COUNT'EM` /
            # `# COUNT 'EM, RESET RUPT`), so pairing quotes blanked the jump target; only `#` comments go.
            return _AGC_COMMENT.sub("", text)

        if lang_id in ("shell", "bash"):
            # #9640: the quote pass below pairs apostrophes across a heredoc body (`'am$` .. `'ad` in an `ed`
            # script), blanks the terminator, and the state machine then never closes the body.
            text = _blank_shell_heredoc_bodies(text)

        t_start = time.time()

        # #1184: comments are folded into the SAME alternation as the quote
        # patterns below (see atomic_string_pattern's trailing "comment"
        # branch) instead of being stripped in a separate later pass -- a
        # separate pass let an English contraction apostrophe inside a "#"/
        # "--"/"//" comment (don't, it's, wasn't) get treated as a real
        # string-open quote by the single-quote alternative, pairing with
        # whatever "'" came next anywhere later in the code and blanking out
        # every real line in between (silently dropping whole functions from
        # extraction downstream in `_slice_by_keywords`). One combined pass
        # lets whichever construct -- string or comment -- starts first at a
        # given position atomically claim its whole span, so an apostrophe
        # already inside a claimed comment is never independently
        # reconsidered as a string delimiter. Mirrors
        # `_build_brace_safe_stream`'s existing single-pass design, and the
        # identical fix in `_build_indentation_safe_stream`.
        def preserve_newlines(m):
            # groupdict().get(...) rather than m.group("comment") -- this
            # closure is also reused below for the Ruby %-literal shield
            # pass, whose pattern has no "comment" group at all, and
            # m.group() on a group name absent from the ORIGINATING pattern
            # raises IndexError rather than returning None.
            if m.groupdict().get("comment") is not None:
                return "\n" * m.group(0).count("\n")  # only a C-family `\`-continued directive spans lines
            if m.groupdict().get("heredoc") is not None:
                # A real heredoc opener (`cat << 'EOF'`, `sed ... <<-EOT`) --
                # return it verbatim so the quote pass does NOT rewrite the
                # (very often quoted) delimiter to `''`/`""` before step 2's
                # heredoc state-machine can register it. Only reached when the
                # `<<` is in command position, not inside an already-matched
                # string (regex alternation is left-to-right, the real string
                # wins first), so `echo "x <<EOF"` is still blanked whole.
                return m.group(0)
            if m.groupdict().get("rx") is not None:
                # #3646: a ruby regex literal -- keep the value-position context
                # it was matched with, blank the literal itself (single line).
                return m.group("rxpre") + '""'
            return '""' + "\n" * m.group(0).count("\n")

        # 1. Advanced Atomic Quotes
        # Order is critical: Check multi-char string markers before single quotes.
        # Handles Python ("""), C++ (R"(...)"), and standard strings.
        #
        # #1266: the comment-marker alternation was hardcoded to `#|--|//`, so
        # this shield never recognized MATLAB's `%` line comments at all --
        # unlike a "no comment support" gap in most other languages, this one
        # is actively dangerous for MATLAB specifically because its char-array
        # strings use the SAME unbounded single-quote branch above, so a
        # comment's stray apostrophe (the exact #1184/#1302 bug shape) could
        # false-open a "string" spanning to the next unrelated `'` and corrupt
        # the open/close keyword counting this shield exists to protect.
        # Gated to matlab only via `lang_id` (not added to the shared default
        # set) so ruby/lua/elixir/vb's existing marker set is untouched.
        comment_markers = r"#|--|//"
        if lang_id == "matlab":
            comment_markers = r"%|#|--|//"
        elif lang_id in _DECREMENT_OPERATOR_LANGS:
            # #5633: `--` is the decrement operator here, never a comment. A line starting
            # `--vars[ReadVar()];` (or `for (;; --i, x.f())`) was blanked to its end,
            # taking every call after the `--` with it.
            comment_markers = r"#|//"
        elif lang_id == "rust":
            # #6454: `//` is Rust's only line comment. `#` opens an attribute (`#[cfg(unix)] f();`, a `cfg_if!` arm)
            # and `--` is not a token, so the shared markers blanked the rest of the line and its calls.
            comment_markers = r"//"
        elif lang_id in ("shell", "bash", "tcl", "perl"):
            # #5909: tcl too: `switch -exact -- $v {` lost the rest of its line (the arm list's opening brace)
            # to a `--` "comment"; prism has already blanked tcl's real `#` comments.
            # #6433: perl's only line comment is `#`; `//` / `//=` is defined-or (`$x //= $self->foo`) and
            # `--` is decrement (`--$i`), so the shared markers blanked every call after `//` or `--`.
            # Shell's ONLY line-comment marker is `#`. `--` is the end-of-options
            # delimiter (`alert --stop ...`, `git checkout -- file`) and `//` has
            # no comment meaning at all -- both appear constantly in ordinary
            # command invocations. Leaving them in the shared set let ` --flag "…`
            # be eaten as a "comment", orphaning the opening quote of a real
            # (often multi-line) string and desynchronizing every subsequent
            # quote/keyword count in `_slice_by_keywords` -- confirmed to drop
            # ~10 top-level functions from a single crucible file
            # (haiku/HardwareChecker.sh) after one `alert --stop "…"` call.
            comment_markers = r"#"
        elif lang_id == "lua":
            # tri-comparison-ledger-sweep (lua, 2026-08-29): Lua's ONLY line
            # comment is `--`. `#` is the length operator (`#arg`, `#t`) and
            # `//` is floor division (Lua 5.3+) -- both appear constantly in
            # ordinary code. Leaving them in the shared set let
            # `for i = 1, #arg do ... end` be truncated at the `#` as a bogus
            # "comment", dropping the `do ... end`'s closing `end` from the
            # keyword count and desynchronizing the Mode-D depth stack by +1
            # per vararg loop -- which cascaded into an oversized
            # `_[Truncated]` remnant + a `_slice_by_labels` re-scan emitting
            # every real function a SECOND time at the wrong line
            # (`bitwise.lua`: `bit.band` reported at both 118 and 134).
            comment_markers = r"--"
        elif lang_id == "scheme":
            # #5640: Scheme's line comment is `;`. `#` opens `#f` / `#t` / `#\x` / `#(..)` / `#x1F`, and `--`
            # and `//` are ordinary identifier characters. `(m a #f (lambda () (f x)))` was blanked from `#f`
            # to the end of the line, taking the lambda's calls with it.
            comment_markers = r";"
        elif lang_id == "jcl":
            # #3292: JCL's ONLY comment is a `//*` card. `//` itself is the
            # prefix of EVERY statement (`//STEP EXEC PGM=X`, `//DD1 DD ...`),
            # so the shared `//` marker blanked each line of a sliced step
            # whole, and the calls_out scan over the shielded block could
            # never see the EXEC operand. `#` is an ordinary name character
            # (`//STEP#1`) and `--` has no meaning either.
            comment_markers = r"//\*"
        # #6266: a C directive or `//` comment ends at the first newline NOT escaped by `\`: a multi-line
        # `#define` body is the macro's, not the enclosing function's (its single-line twin was already blanked).
        comment_tail = r"[^\n]*"
        if lang_id in ("c", "cpp", "objective-c"):
            comment_tail = r"(?:[^\n\\]|\\\r?\n|\\(?!\r?\n))*"
        # Standard strings can span multiple lines natively in some languages.
        # In others (C/Java/JS), an unclosed quote on one line is an error, so we bound it
        # by newline to prevent an unclosed quote from swallowing the rest of the file.
        ml_aware = lang_id in ("shell", "ruby", "perl", "php", "sql")
        # Use negative lookbehind (?<!\\) to prevent \" or \' from falsely opening a string literal when outside one
        standard_double = r'(?<!\\)"(?:\\.|[^"\\])*"' if ml_aware else r'(?<!\\)"(?:\\.|[^"\\\n\r])*"'
        standard_single = r"(?<!\\)'(?:\\.|[^'\\])*'" if ml_aware else r"(?<!\\)'(?:\\.|[^'\\\n\r])*'"
        if lang_id == "livecode":
            # #2419: LiveCode string literals have NO `\` escapes -- `\` is an
            # ordinary character, so an escape-aware `\\.` branch misreads `"\"`
            # (a real one-char string) as an escaped quote. `"` is the only
            # string delimiter in both dialects; single-line, no-escape.
            standard_double = r'"[^"\r\n]*"'
            standard_single = r"'[^'\r\n]*'"
        elif lang_id == "lua":
            # #2437: Lua's `\z` escape skips the following run of whitespace,
            # INCLUDING line breaks -- so `'... skipping tests for \z\nuserdata
            # <<<\n'` (events.lua) is one string spanning two physical lines.
            # The default newline-bounded pattern can't match it, leaking the
            # word `for` as live code -> `\bfor\b` opens a Mode-D scope that
            # never closes (runaway `_[Truncated]` to EOF). Add `\z` + its
            # trailing whitespace as an explicit cross-newline alternative;
            # plain `\<newline>` continuation is already covered by `\\.` under
            # re.DOTALL. Kept newline-bounded otherwise (an unterminated single-
            # line quote must not still swallow the file).
            standard_double = r'(?<!\\)"(?:\\z[ \t\r\n]*|\\.|[^"\\\n\r])*"'
            standard_single = r"(?<!\\)'(?:\\z[ \t\r\n]*|\\.|[^'\\\n\r])*'"

        # For heredoc-capable scripting languages, match a real heredoc opener
        # BEFORE the quote alternatives so `<< 'EOF'` / `<<-"EOT"` keeps its
        # quoted delimiter intact for step 2's heredoc state-machine (the quote
        # pass would otherwise rewrite `'EOF'` -> `''` and the delimiter would
        # be lost, leaving the entire heredoc body live to corrupt the Mode-D
        # depth stack). `preserve_newlines` returns this match verbatim.
        # Scoped to the Bourne-family shell lang_id (checked both by its resolved
        # "shell" alias and the literal name below): ruby's `<<` is also the append
        # operator and elixir's is the bitstring builder, both of which this would
        # false-match.
        heredoc_opener_alt = (
            r"(?P<heredoc><<[-~]?[ \t]*(?:'[A-Za-z_]\w*'|\"[A-Za-z_]\w*\"|[A-Za-z_]\w*))|"
            if lang_id in ("shell", "bash")
            else ""
        )
        # C-family and many others use /* ... */ for multi-line comments.
        # HTML/XML use <!-- ... -->
        block_comment_alt = ""
        if lang_id in ("html", "xml", "markdown"):
            block_comment_alt = r"<!--[\s\S]*?-->|"
        elif lang_id == "haskell":
            block_comment_alt = r"\{-[\s\S]*?-\}|"
        elif lang_id not in (
            "python",
            "ruby",
            "crystal",
            "shell",
            "bash",
            "perl",
            "lua",
            "r",
            "yaml",
            "elixir",
            "cobol",
            "fortran",
            "abap",
            # #3292: `/*` in JCL is the instream-data delimiter statement (and
            # the `/*JOBPARM`/`/*ROUTE` JES2 control-card prefix), never a
            # comment opener -- it would swallow steps up to a stray `*/`.
            "jcl",
        ):
            # Default to C-style block comments for the vast majority of C-family / web languages
            block_comment_alt = r"/\*[\s\S]*?\*/|"

        # #3646: ruby `/.../` regex literals. Unshielded, a keyword inside one
        # (`/<p\s+class="footnote"/`, `x =~ /if|do/`) opened a Mode-D scope that no
        # `end` closed, so the method ran to EOF and swallowed the next one's calls.
        # A `/` opens a regex only where a value is expected -- line start, after
        # `( , = ~ ! & | { [ ; ? :`, or after a keyword that takes an expression --
        # so division (`a / b`, `x/2`) never does. One line, a `[...]` class may hold
        # `/`, escapes are atomic; flags follow. It sits in the one atomic pass, so a
        # string or comment that starts first still claims its span, and after the
        # raw-string branch so its `\1` keeps its group number.
        ruby_regex_alt = (
            r"(?P<rxpre>(?:^|[(,=~!&|{\[;?:]|\b(?:when|if|unless|elsif|while|until|and|or|not|return|then))[ \t]*)"
            r"(?P<rx>/(?![ \t/*=])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])*/[a-z]{0,8})|"
            if lang_id == "ruby"
            else ""
        )
        if lang_id in ("typescript", "javascript"):
            # #8161: a JS/TS `/.../` regex literal, by the same value-position rule. Unshielded, a quote or backtick
            # inside one (`/^[a-z`{|}~-]+$/`) paired with a later one and blanked every unit in between.
            ruby_regex_alt = (
                r"(?P<rxpre>(?:^|=>|[(,=~!&|{\[;?:]|\b(?:return|typeof|case|in|of|delete|void|throw|new|yield|await"
                r"|else|do))[ \t]*)"
                r"(?P<rx>/(?![ \t/*=])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])*/[a-z]{0,8})|"
            )
        # #6435: a zig `\\` line is one line of a multiline string literal, to the end of the line. Unshielded,
        # `\\ run(1)` read as a call and `\\ a // b` or a lone `"` as a comment or a quote opener.
        zig_ml_alt = r"(?:^|(?<=[ \t]))\\\\[^\n]*|" if lang_id == "zig" else ""
        rust_raw_alt = RUST_RAW_STRING_PATTERN + "|" if lang_id == "rust" else ""  # #10791
        atomic_string_pattern = (
            heredoc_opener_alt + r'""".*?"""|'  # Python Triple Double
            r"'''.*?'''|"  # Python Triple Single
            + block_comment_alt
            + r'R"([a-zA-Z0-9_]*)\(.*?\)\1"|'  # C++ Raw String Literal (e.g. R"EOF(...)EOF")
            + rust_raw_alt  # after the C++ branch, so its `\1` keeps its group number
            + r'@"[^"]*(?:""[^"]*)*"|'  # THE FIX: Unrolled C# Verbatim Shield (O(N) safe)
            f"{standard_double}|"  # Standard Double
            f"{standard_single}|"  # Standard Single
            r"`(?:\\.|[^`\\])*`|"  # Standard Backtick
            + ruby_regex_alt
            + zig_ml_alt
            # Comment marker must be at line-start or preceded by whitespace
            # (guards against e.g. shell's "$#" positional-arg-count being
            # mistaken for a comment). Same marker set previously stripped
            # by `_slice_by_keywords`'s own post-hoc pass.
            + rf"(?:^|(?<=[ \t]))(?P<comment>{comment_markers}){comment_tail}"
        )
        if lang_id == "ada":
            # #10128: Ada has two literal forms. A string doubles `"` to hold one and has no backslash escape; a
            # character literal is one character between ticks, and a tick after a name, `)` or a string is an
            # attribute. Both stay on their line. The shared pattern read `""""` as a triple quote and blanked
            # code up to the next one.
            atomic_string_pattern = (
                r'"(?:""|[^"\n])*"|'
                r"""(?<![\w)"'])'[^\n]'|"""
                rf"(?:^|(?<=[ \t]))(?P<comment>{comment_markers}){comment_tail}"
            )
        if lang_id == "lua":
            # tri-comparison-ledger-sweep (lua, 2026-08-29): Lua long-bracket
            # literals -- strings `[[ ... ]]` / `[=[ ... ]=]` and long comments
            # `--[[ ... ]]` / `--[=[ ... ]=]` -- span multiple lines and the
            # closing bracket's `=` count must match the opener's. The line
            # `comment_markers` pass below only reaches the first line of a
            # `--[[` comment, and nothing shields a bare `[[` string at all, so
            # `function` / `for` / `end` keywords in their bodies used to
            # corrupt the Mode-D depth stack and get mis-extracted as real
            # declarations (`gc.lua`'s `local prog = [[ ... function foo(x,y)
            # ... ]]`, `coroutine.lua`'s `T.testC(state, [[ ... # get function
            # for body ... ]])`). Run BEFORE the quote pass so the line-comment
            # alternative can't nibble the `--[[` opener first. `\1` (the `=*`
            # run) is the only backref and the sub is isolated, so it can't
            # perturb `atomic_string_pattern`'s own group numbering.
            text = re.sub(
                r"(?:--)?\[(=*)\[.*?\]\1\]",
                lambda m: (
                    m.group(0)
                    if _lua_lb_opener_in_string(m.string, m.start())
                    else '""' + "\n" * m.group(0).count("\n")
                ),
                text,
                flags=re.DOTALL,
            )

        text = re.sub(atomic_string_pattern, preserve_newlines, text, flags=re.DOTALL | re.MULTILINE)
        t_quotes = time.time()

        t_heredoc = t_quotes
        t_pct = t_quotes

        # 2. Isolate Heredoc Logic to supported scripting languages
        if lang_id in ["ruby", "crystal", "perl", "elixir", "shell", "bash"]:
            # State-Machine for Heredocs
            lines = text.split("\n")
            shielded_lines = []
            active_heredoc_delimiter = None

            # In detector.py -> _apply_literal_shield
            heredoc_opener_pattern = re.compile(r'<<[-~]?\s*[\'"]?\\?([a-zA-Z_][a-zA-Z0-9_]*)[\'"]?')
            if lang_id == "crystal":
                # #5623: Crystal heredocs are `<<-ID` / `<<-'ID'` only; `x << FRACBITS` is a shift/append.
                heredoc_opener_pattern = re.compile(r'<<-[\'"]?([a-zA-Z_][a-zA-Z0-9_]*)[\'"]?')

            for line in lines:
                if active_heredoc_delimiter:
                    if line.strip() == active_heredoc_delimiter:
                        shielded_lines.append(line)
                        active_heredoc_delimiter = None
                    else:
                        shielded_lines.append("")
                    continue

                match = heredoc_opener_pattern.search(line)
                if match:
                    delimiter = match.group(1)
                    is_standard_heredoc = (
                        "-" in match.group(0)
                        or "~" in match.group(0)
                        or "'" in match.group(0)
                        or '"' in match.group(0)
                        or delimiter.isupper()
                    )
                    if is_standard_heredoc:
                        active_heredoc_delimiter = delimiter

                shielded_lines.append(line)

            text = "\n".join(shielded_lines)
            t_heredoc = time.time()

            # 3. Shield Ruby % Literals (Strictly gated to Ruby)
            if lang_id == "ruby":
                text = re.sub(r"%[qQwWiIrxs]?\{.*?\}", preserve_newlines, text, flags=re.DOTALL)
                text = re.sub(r"%[qQwWiIrxs]?\[.*?\]", preserve_newlines, text, flags=re.DOTALL)
                text = re.sub(r"%[qQwWiIrxs]?\(.*?\)", preserve_newlines, text, flags=re.DOTALL)
                text = re.sub(r"%[qQwWiIrxs]?\|.*?\|", preserve_newlines, text, flags=re.DOTALL)
                t_pct = time.time()

        if (time.time() - t_start) > 0.5:
            self.logger.warning(
                f"[DIAGNOSTIC-SHIELD] Slow Shield Regex: {time.time() - t_start:.2f}s total "
                f"(Quotes: {t_quotes - t_start:.2f}s | Heredoc: {t_heredoc - t_quotes:.2f}s | "
                f"PCT: {t_pct - t_heredoc:.2f}s)"
            )

        return text

    def _extract_semantic_name(self, line: str, lang_id: str) -> str:
        """Safely extracts function/block names for Mode D logic."""
        lang_key = ScopeParsingRegistry._ALIASES.get(lang_id.lower(), lang_id.lower())
        if lang_key == "shell":
            m = re.search(r"\bfunction\s+([a-zA-Z0-9_.:-]+)", line)
            if m:
                return m.group(1)
            m = re.search(r"(?<![a-zA-Z0-9_.:-])([a-zA-Z0-9_.:-]++)\s*+\(\)", line)
            if m:
                return m.group(1)
        elif lang_key == "ruby":
            # #1262: strips an optional "self."/"Namespace."-style prefix
            # before capturing the name (mirrors func_start's own non-
            # capturing prefix group), so a singleton method (`def
            # self.foo`) reports the bare name "foo" -- matching both
            # tree-sitter's ground-truth naming convention and how a plain
            # instance method of the same name is reported. The capture
            # group also allows a trailing `=`/`?`/`!` so setter methods
            # (`def foo=(v)`) aren't silently collapsed onto their getter's
            # name (`foo`). `::`-segments stay part of the capture (not the
            # skippable prefix, which requires a trailing `.`) so namespaced
            # class/module names (`class ActiveStorage::Blob`) are unaffected.
            # #3814: a name continues through combining marks (UAX #31), so `def probe_नाम`
            # is not cut at its first vowel sign.
            m = re.search(
                r"\b(?:def|class|module|defmacro|defmodule|defp)\s+"
                r"(?:(?:[^\W\d][" + ID_CONTINUE + r"]*(?:::[^\W\d][" + ID_CONTINUE + r"]*)*\.|self\.)[ \t\n]*)?"
                r"([^\W\d][" + ID_CONTINUE + r"]*(?:::[^\W\d][" + ID_CONTINUE + r"]*)*[?!=]?)",
                line,
            )
            if m:
                return m.group(1)
        elif lang_key == "crystal":
            m = re.search(
                r"(?:\b(?:def|macro|class|struct|module|enum|lib|annotation)|^fun)[ \t]+"
                r"(?:(?:[^\W\d][" + ID_CONTINUE + r"]*(?:::[^\W\d][" + ID_CONTINUE + r"]*)*\.|self\.)[ \t]*)?"
                r"([^\W\d][" + ID_CONTINUE + r"]*(?:::[^\W\d][" + ID_CONTINUE + r"]*)*[?!=]?"
                r"|\[\]=?\??|<=>|===?|!=|=~|!~|<<|>>|<=?|>=?|\*\*|[+\-*/%&|^~!])",
                line,
            )
            if m:
                return m.group(1)
        elif lang_key == "elixir":
            m = re.search(
                r"\b(?:def|class|module|defmacrop?|defmodule|defp|defguardp?|defdelegate)\s+([a-zA-Z0-9_.:?!]+)",
                line,
            )
            if m:
                return m.group(1)
        elif lang_key == "julia":
            # #6572: `function Base.show(io, p)` is `show`; `function f{T}(x)` / `function f!(x)` keep the bare name.
            m = re.search(
                r"\b(?:function|macro|(?:mutable[ \t]+)?struct|(?:bare)?module|abstract[ \t]+type)[ \t]+(?:[\w.]*\.)?([^\W\d][\w]*!?)",
                line,
            )
            if m:
                return m.group(1)
        elif lang_key == "lua":
            m = re.search(r"\bfunction\s+([a-zA-Z0-9_.:]+)", line)
            if m:
                return m.group(1)
            # #10709: `name = function(` / `local name = function(` names its anonymous function
            m = re.search(r"(?<![\w.:])([a-zA-Z_][\w.:]*)[ \t]*=[ \t]*function[ \t]*\(", line)
            if m:
                return m.group(1)
        elif lang_key == "vb":
            m = re.search(
                r"\b(?:sub|function|class|property)\s+([a-zA-Z0-9_]+)",
                line,
                re.IGNORECASE,
            )
            if m:
                return m.group(1)
        elif lang_key == "matlab":
            # Mirrors func_start's own output-array step-over (`function [out1,
            # out2] = name(...)` / `function out = name(...)` / `function
            # name(...)`) -- the name is whatever identifier immediately
            # precedes the parameter list, after stepping over any output
            # assignment.
            m = re.search(
                r"\bfunction\s+(?:\[[^\]]*\]\s*=\s*|[a-zA-Z_]\w*\s*=\s*)?([a-zA-Z_]\w*)",
                line,
            )
            if m:
                return m.group(1)
        elif lang_key == "livecode":
            # #2410: statement-anchored so `function` as an expression operator
            # (`the ... function of ...`) can't be mistaken for a declaration --
            # matches func_start's own two dialects (Script `on|command|
            # function|getprop|setprop <name>`, Builder `handler <name>`).
            m = re.match(
                r"[ \t]*+(?:private[ \t]++|public[ \t]++)?(?:on|command|function|getprop|setprop)[ \t]+([a-zA-Z_][a-zA-Z0-9_-]*)"
                r"|[ \t]*+(?:private[ \t]++|public[ \t]++)?handler[ \t]+(?!type[ \t])([a-zA-Z_][a-zA-Z0-9_]*)",
                line,
                re.IGNORECASE,
            )
            if m:
                return m.group(1) or m.group(2)
        return "Anonymous_Block"

    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution
    # THE MASTER DISPATCHER
    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution

    def _function_slice(
        self,
        segments: list[tuple[str, str, int]],
        segment_spatial_maps: list[dict[str, list[int]]],
        mitigations: dict[str, int],
        regex_telemetry: dict | None = None,
    ) -> tuple[list[FunctionNode], float]:
        """The Master Routing Dispatcher: Directs the structural signal into the correct integration mode.

        Also runs the satellite-scoped proximity correlations once real function
        boundaries exist. Since #2813 they only tally into `mitigations`; the
        recorded counts are never edited here."""
        all_satellites: list[FunctionNode] = []
        global_impact = 0.0

        for (lang_id, code, offset), spatial_map in zip(segments, segment_spatial_maps, strict=True):
            lang_config = self.languages.get(lang_id, {})
            rules = self._rules_of(lang_config)
            family = lang_config.get("lexical_family", "c_style_comment")

            integration_mode = ScopeParsingRegistry.get_mode(lang_id)

            t_mode_start = time.perf_counter()
            # NOT dead despite CodeQL's py/multiple-definition flag: the "no
            # func_start rule for this language" fallthrough below leaves this
            # unassigned, and the `mode_name != "Unknown"` check further down
            # relies on that sentinel surviving. Removing this would crash
            # with UnboundLocalError on that path.
            mode_name = "Unknown"
            sats: list[FunctionNode] = []
            impact = 0.0
            self._nested_decl_candidates = []
            self._call_scans = []
            # #10124: read from the whole file, so a unit's tags see the module's and outer functions' bindings
            self._scan_lang = lang_id
            self._jsx_components = (
                template_holes.jsx_component_names(code) if self._call_lang() in _JS_MODULE_LANGS else frozenset()
            )

            if integration_mode == "mode_d":
                mode_name = "Mode_D_Keywords"
                sats, impact = self._slice_by_keywords(code, lang_id, rules, offset, spatial_map)
            elif integration_mode == "mode_e":
                mode_name = "Mode_E_Terminator"
                sats, impact = self._slice_by_terminator(code, lang_id, rules, offset, spatial_map)
            else:
                # Fallback to standard structural heuristics (Modes A, B, C)
                func_start = rules.get("func_start")
                if func_start:
                    # Routed via formal Lexical Family taxonomy
                    if lang_id in (
                        "assembly",
                        "agc_assembly",
                        "cobol",
                        "fortran",
                        # #1899: ABAP has no ScopeParsingRegistry entry and no
                        # braces at all (`METHOD name. ... ENDMETHOD.`, never
                        # `{`/`}`), so it was silently falling through to
                        # Mode_B_Braces below, which can only bound a body when
                        # a stray brace-like character happens to appear nearby
                        # by coincidence -- dropping ~87% of real methods.
                        # Mode A's "greedy to the next func_start match" body
                        # heuristic (already used for COBOL's own label-only
                        # paragraphs, no closing keyword at all) is a correct
                        # fit here too: ABAP methods are never nested inside
                        # each other, so each one's real body always ends
                        # before the next METHOD/FORM/FUNCTION/MODULE starts.
                        "abap",
                        # dockerfile/tri-comparison-ledger-sweep manual-verification
                        # pass: Dockerfile has no ScopeParsingRegistry entry and no
                        # brace-delimited bodies at all (`RUN`/`CMD`/`ENTRYPOINT`/
                        # `HEALTHCHECK` instructions end at the next instruction,
                        # never at a `{`/`}` pair), so it was silently falling
                        # through to Mode_B_Braces below -- which only "succeeds"
                        # when a `{` happens to appear by coincidence within the
                        # bounded search window (most often a LATER, unrelated
                        # instruction's `${VAR}` template-substitution syntax, or
                        # occasionally a `RUN`'s own shell `{ ...; }` brace-group
                        # command). Confirmed via docs/self_scan/moby's daemon.
                        # Dockerfile (58 raw RUN/ENTRYPOINT matches, only 15 ever
                        # reached the named function_data list, and even those had
                        # bogus body boundaries borrowed from an unrelated later
                        # FROM line's `${VAR}` brace -- e.g. the RUN at line 57 was
                        # "sliced" using the `{`/`}` from line 62's
                        # `${GOLANG_IMAGE}`, five lines and one FROM boundary
                        # later). Mode A's "greedy to the next func_start match"
                        # body heuristic is a correct, direct fit: each instruction
                        # (including a `RUN <<EOT ... EOT` heredoc body) really does
                        # span exactly from its own keyword to the next
                        # RUN/CMD/ENTRYPOINT/HEALTHCHECK match, or EOF.
                        "dockerfile",
                        # gitgalaxy#3077: bms (#2505) shipped without a routing
                        # entry, so it fell through to Mode_B_Braces below -- the
                        # exact abap/dockerfile/jcl/m4 shape yet again -- and 0 of
                        # its 13 raw DFHMDI matches on the keyword-rosetta shell
                        # ever reached function_data (functions_found 0, every
                        # per-function descriptor undefined). HLASM macro source
                        # has no braces (a `{` can only appear inside an
                        # INITIAL='...' literal), and Mode A's "greedy to the next
                        # func_start match" body heuristic is a correct, direct
                        # fit: maps never nest, so each named DFHMDI's real body
                        # always ends where the next DFHMDI/DFHMSD statement (or
                        # EOF) begins.
                        "bms",
                        # #2503: hlasm is bms's syntax generalised (bms IS
                        # HLASM macro source, #3077's entry above) -- no
                        # braces anywhere (a `{` can only appear inside a
                        # C'...' literal), and Mode A's "greedy to the next
                        # func_start match" body heuristic is a correct,
                        # direct fit: control sections never nest, so each
                        # named CSECT/RSECT/START's real body always ends
                        # where the next section statement (or EOF) begins.
                        "hlasm",
                        # #1975: jcl has no ScopeParsingRegistry entry and no
                        # brace-delimited bodies at all (JCL is fixed-column
                        # mainframe syntax), so it was silently falling through to
                        # Mode_B_Braces below -- which only "succeeds" when a `{`
                        # happens to appear by coincidence. This dropped 100% of
                        # real matches (0 of 3 raw matches reached the named list).
                        # Mode A's "greedy to the next func_start match" body
                        # heuristic is a correct, direct fit.
                        "jcl",
                        # #1975: m4 has no ScopeParsingRegistry entry and no
                        # brace-delimited bodies at all (macro definitions are
                        # parenthesis-delimited with backtick/bracket quoting), so
                        # it was silently falling through to Mode_B_Braces below --
                        # which only "succeeds" when a `{` happens to appear by
                        # coincidence. This dropped ~97.4% of real matches (1 of 39
                        # raw matches reached the named list). Mode A's "greedy to
                        #
                        # yacc/tri-comparison-ledger-sweep (2026-08-27,
                        # yacc/function/existence/agree[gitgalaxy]_vs[ctags], 18
                        # occurrences): yacc has no ScopeParsingRegistry entry and
                        # its `lexical_family` is `standard_block`, so it fell
                        # through to Mode_B_Braces -- but a yacc grammar rule
                        # (`Name: production | production ;`) only has a `{`/`}`
                        # pair when a production carries a C semantic action.
                        # Pure productions (no `{...}` anywhere) can't be
                        # brace-sliced and were silently dropped from the named
                        # list: freebsd/config.y raised 20 raw `struct_func_start`
                        # signals but only 11 reached `function_data` (the 9 lost
                        # were exactly the action-less rules -- Configuration,
                        # Many_specs, Opt_list, Dev_list, ...). Mode A's "greedy
                        # to the next func_start match" body is the correct
                        # boundary: grammar rules never nest, so each rule's body
                        # runs from its own `Name:` to the next rule's `Name:` (or
                        # the trailing `%%`), exactly like COBOL's label-only
                        # paragraphs. `.l`/`.ll` (lex/flex) share this rule set.
                        "yacc",
                        # #2648: makefile has no ScopeParsingRegistry entry and no
                        # brace-delimited bodies at all (target recipes are
                        # tab-indented, no braces at all), so it was silently
                        # falling through to Mode_B_Braces below -- which only
                        # "succeeds" when a `{` happens to appear by coincidence.
                        # This dropped 100% of real matches (0 of 14 raw matches
                        # reached the named list). Mode A's "greedy to the next
                        # func_start match" body heuristic is a correct, direct fit.
                        "makefile",
                        # #2648: ada has no ScopeParsingRegistry entry and no
                        # brace-delimited bodies at all (procedures use `is ...
                        # begin ... end;`, never `{`/`}`), so it was silently
                        # falling through to Mode_B_Braces below -- which only
                        # "succeeds" when a `{` happens to appear by coincidence.
                        # This dropped 100% of real matches (0 of 13 raw matches
                        # reached the named list). Mode A's "greedy to the next
                        # func_start match" body heuristic is a correct, direct fit.
                        "ada",
                        # #2502: pli is ada's shape -- `label: PROC; ... END label;`, no
                        # braces and no ScopeParsingRegistry entry, so without this it
                        # falls through to Mode_B_Braces like ada did before #2648.
                        # Internal procedures nest, so a nested PROC ends its parent's
                        # body early; that is the same approximation ada's nested
                        # subprograms already take.
                        "pli",
                        # #2504: rexx is COBOL's own shape -- a subroutine runs from
                        # its `label:` to its RETURN/EXIT (both already in the shared
                        # assembly_returns terminator vocabulary) or the next label,
                        # never a brace. Routines don't nest, so Mode A's greedy
                        # label-to-label body is the real boundary.
                        "rexx",
                        # #8625: clist is rexx's shape -- a `label:` runs to its RETURN/EXIT or the next
                        # label, no braces; without this the labels fell through to Mode_B_Braces and
                        # 0 of a member's raw func_start matches reached function_data.
                        "clist",
                        # #3211-followup: csd is bms's shape again -- a CSD deck has
                        # no braces (a `{` can only appear inside an INITIAL='...'/
                        # DESCRIPTION(...) literal) and no ScopeParsingRegistry entry,
                        # so without this it fell through to Mode_B_Braces like bms
                        # did before #3077 and 0 of its DEFINE TRANSACTION matches
                        # (func_start) reached function_data -- csd was the one
                        # language on the tri-comparison chart with no named units.
                        # Records never nest, so Mode A's "greedy to the next
                        # func_start match" body is the real boundary: each
                        # transaction runs from its own `DEFINE TRANSACTION(...)` to
                        # the next DEFINE (or EOF), exactly like jcl's steps.
                        "csd",
                        # #3338: a batch subroutine is a `:label` with no
                        # braces; its body runs to the next called label, cut
                        # back to its last line-start `exit /b` by the shared
                        # terminator vocabulary.
                        "batch",
                        "easytrieve",
                    ) or family in ("column_sensitive"):
                        mode_name = "Mode_A_Labels"
                        sats, impact = self._slice_by_labels(code, rules, offset, spatial_map)
                        if lang_id == "agc_assembly":
                            # owner ruling 2026-12-02: code no routine owns is a synthetic per-file unit
                            lead_ins, lead_impact = self._agc_unowned_units(code, sats, rules, offset, spatial_map)
                            sats.extend(lead_ins)
                            impact += lead_impact
                        if lang_id == "cobol":
                            # #4302/#7170: the main line is a unit and adds its own impact.
                            entry, entry_impact = self._cobol_procedure_entry_units(
                                code, sats, rules, offset, spatial_map
                            )
                            sats.extend(entry)
                            impact += entry_impact
                        if lang_id and self.languages.get(lang_id, {}).get("module_level_unit"):
                            module_sat = self._module_level_unit(code, sats, rules, offset)
                            if module_sat is not None and module_sat["calls_out_to"]:
                                sats.append(module_sat)
                    elif lang_id == "m4":
                        mode_name = "Mode_F_M4_Brackets"
                        sats, impact = self._slice_by_m4_brackets(code, rules, offset, spatial_map)
                    elif family in ("single_line_only", "multi_style_dash", "recursive_block_sql") or lang_id in (
                        "python",
                        # tri-comparison-ledger-sweep (embedded_python, 2026-08-31,
                        # embedded_python/function/existence/agree[ctags]_vs[gitgalaxy],
                        # 69 occurrences): embedded_python's syntax is real Python
                        # (indentation-scoped, no braces at all), but it had no
                        # ScopeParsingRegistry entry and wasn't in this tuple, so it
                        # silently fell through to Mode_B_Braces below -- which can only
                        # bound a body when a stray `{`/`}` happens to appear nearby (a
                        # dict/set literal), dropping the vast majority of real function
                        # bodies. Confirmed via language-crucible's embedded_python/
                        # meow_turtle corpus: raw func_start regex matched 82/82 real
                        # functions across the 7 files GitGalaxy actually classifies as
                        # embedded_python (matching ctags almost exactly), but the live
                        # pipeline's named function_data list only reached 13.
                        "embedded_python",
                        "yaml",
                        # #1266: Haskell's layout rule is indentation-based (the
                        # "off-side rule"), not brace-based -- it was falling
                        # through to Mode B, which can never find a `{` for a
                        # real function body, silently dropping almost every
                        # real function. `func_start` itself only ever matches a
                        # top-level (column-0) type-signature line
                        # (`foo :: Int -> Int`); Mode C's dedent-boundary scan
                        # then correctly extends that match's body through the
                        # actual equation(s) below it (`foo x = x + 1`) until
                        # the next column-0 definition, which is exactly the
                        # right heuristic for Haskell's layout rule even though
                        # it wasn't designed with Haskell in mind.
                        "haskell",
                        # #5623: F# is offside-rule too; a record `{ ... }` body would send Mode B
                        # slicing the wrong span.
                        "fsharp",
                        # #6572: OCaml is column-0 `let` / `and` definitions with an indented body (F#'s shape).
                        "ocaml",
                        # #6572: Nim is offside-rule: a routine body is the indented block under `proc f() =`.
                        "nim",
                    ):
                        mode_name = "Mode_C_Indentation"
                        sats, impact = self._slice_by_indentation(code, rules, offset, spatial_map, lang_id)
                    else:
                        mode_name = "Mode_B_Braces"
                        sats, impact = self._slice_by_braces(code, lang_id, rules, offset, spatial_map)
                        # #10124 (CALL-JS-008): the code outside every unit calls too. JS/TS only: the module
                        # text filter reads their syntax.
                        # #10707: Solidity too: `contract C is Base(1)` runs Base's constructor outside any function.
                        # #10708: Java / Apex field and static initialisers and Apex accessors; Perl file-level code; Go,
                        # Rust and Swift declaration initialisers (and Swift's file-level statements).
                        if (
                            lang_id in _JS_MODULE_LANGS
                            or lang_id == "solidity"
                            or lang_id in JAVA_MODULE_LANGS
                            or lang_id in PERL_MODULE_LANGS
                            or lang_id in PHP_MODULE_LANGS
                            or lang_id in DECL_MODULE_LANGS
                        ):
                            module_sat = self._module_level_unit(code, sats, rules, offset)
                            if module_sat is not None and module_sat["calls_out_to"]:  # only for its edges (#4302)
                                sats.append(module_sat)
                # else: no func_start rule for this language at all -- sats stays [],
                # and the dampener correlation below falls back to flat behavior for
                # this segment (see apply_dampener_correlations()).

            # Record the telemetry if profiling is active
            if regex_telemetry is not None and mode_name != "Unknown":
                key = f"{lang_id}::Cartography_{mode_name}"
                regex_telemetry[key] = regex_telemetry.get(key, 0.0) + (time.perf_counter() - t_mode_start)

            if self._call_scans:
                self._drop_nested_unit_calls(sats, code, self._call_scans)
            self._call_scans = None
            # #7063: a callee only the whole segment names (HLASM `LINK EPLOC=field` + an in-file `DC CL8'name'`),
            # which no per-unit regex or `_calls_out_rewrite` can see: the shield has blanked the literal.
            file_pass = rules.get("_calls_out_file_pass")
            if callable(file_pass):
                file_pass(code, sats)
            if self._nested_decl_candidates:
                _drop_nested_declaration_calls(sats, self._nested_decl_candidates)
            self._nested_decl_candidates = None

            # --- SATELLITE-SCOPED CORRELATION (#346 phase 1, #348 phase 2) ---
            # Runs for every segment unconditionally, using THIS segment's own
            # satellite ranges.
            sat_ranges = sorted(
                (sat["start_idx"], sat["end_idx"]) for sat in sats if "start_idx" in sat and "end_idx" in sat
            )
            apply_dampener_correlations(spatial_map, sat_ranges, mitigations)
            apply_amplifier_correlations(spatial_map, sat_ranges, mitigations)

            all_satellites.extend(sats)
            global_impact += impact

        all_satellites.sort(key=lambda x: x.get("mag", 0), reverse=True)
        return all_satellites, global_impact

    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution
    # INTEGRATION MODES (Slicers)
    # ==============================================================================

    def _index_abap_definition_signatures(self, code: str) -> dict[str, str]:
        """Maps each `METHODS`/`CLASS-METHODS` DEFINITION-section declaration's lowercased
        name to its own signature text (from right after the name to its terminating `.`,
        bounded to 2000 chars to stay ReDoS-safe against adversarial input) -- built once per
        file (#1918), not re-scanned per function, since a file can declare many methods.
        Chained `METHODS: foo ..., bar ... .` declarations aren't indexed (the regex requires
        whitespace, not a colon, right after the keyword) -- a real but narrow gap, not
        pretending to handle every ABAP declaration idiom in one pass. Interface-implemented
        methods (`METHOD zif_x~foo.` in the IMPLEMENTATION section) also never appear here by
        construction -- their real parameter list lives in the interface's own definition,
        typically a different file entirely, out of scope for a single-file index."""
        index: dict[str, str] = {}
        for m in _ABAP_METHOD_DECL_RE.finditer(code):
            name = m.group(1)
            sig_start = m.end()
            search_limit = min(sig_start + 2000, len(code))
            term = code.find(".", sig_start, search_limit)
            sig_end = term if term != -1 else search_limit
            index[name.lower()] = code[sig_start:sig_end]
        return index

    def _count_abap_declared_params(self, sig_text: str) -> int:
        """Counts real declared parameter names across every parameter-binding clause
        (IMPORTING/EXPORTING/CHANGING/RETURNING/RECEIVING/EXCEPTIONS) within one method's
        DEFINITION-section signature text (#1918). Splits the signature into clause spans
        first (from each keyword to the next keyword or end of signature), then counts
        parameter-shaped lines within each span -- RETURNING's own `VALUE(name)` shape
        needs its own pattern since it's never a bare name line the way the other five
        clauses' parameters are."""
        clause_matches = list(_ABAP_PARAM_CLAUSE_RE.finditer(sig_text))
        total = 0
        for i, clause_match in enumerate(clause_matches):
            keyword = clause_match.group(1).upper()
            span_start = clause_match.end()
            span_end = clause_matches[i + 1].start() if i + 1 < len(clause_matches) else len(sig_text)
            span_text = sig_text[span_start:span_end]
            if keyword == "RETURNING":
                total += len(_ABAP_RETURNING_VALUE_RE.findall(span_text))
            else:
                total += len(_ABAP_PARAM_LINE_RE.findall(span_text))
        return total

    def _count_agc_register_args(self, matches: list[str]) -> int:
        """AGC subroutines have no formal parameter list -- inputs arrive via a small, fixed
        set of accumulator-style registers (A, Q, L, Z) referenced anywhere in the body via a
        real math/memory opcode, the same "no formal signature, read the body idiom" shape as
        bash's $1/$2/... (why_gitgalaxy_beats_ast_here.md Claim 1). Counts the number of
        DISTINCT registers among A/Q/L/Z the body demonstrably reads, plus one more if an
        EBANK=/FBANK=/BBANK= bank-context assignment is present (a real, separate kind of input
        the subroutine depends on, not a register touch). Takes every match found in the body
        (the caller uses `.findall`, not `.search`) so a function that touches 3 different
        registers scores 3, not the single-match-derived 0/1/2 the generic whole-block
        `.search()`-then-split derivation this overrides produced before #1949's follow-up."""
        registers: set[str] = set()
        saw_bank = False
        for text in matches:
            if text.endswith("="):
                saw_bank = True
                continue
            parts = text.split()
            if parts:
                registers.add(parts[-1].upper())
        return len(registers) + (1 if saw_bank else 0)

    def _count_assembly_register_args(self, matches: list[str]) -> int:
        """Generic assembly (x86/ARM, unlike agc_assembly's own fixed A/Q/L/Z set) has no
        formal parameter list either -- args's regex matches calling-convention registers
        (SysV x86-64 rdi/rsi/rdx/rcx/r8/r9/xmm0-7, ARM AAPCS x0-7/w0-7/v0-7, legacy 16-bit
        ax/bx/cx/dx/si/di), the same body-idiom shape as `_count_agc_register_args`. Counts
        the number of DISTINCT argument-passing registers the body demonstrably touches
        (`.findall`, not the generic single-`.search()`-then-split derivation this overrides,
        which capped every function at a bare 0/1 regardless of how many registers it actually
        used -- the regex has exactly one capturing group, so a single match's text never has
        a comma or internal whitespace to split on). Different-width references to the SAME
        physical register (edi/rdi, w3/x3, al/ah/ax) canonicalize to one slot via
        `_ASSEMBLY_ARG_REG_CANON_RE` rather than counting as separate arguments."""
        registers: set[str] = set()
        for text in matches:
            m = _ASSEMBLY_ARG_REG_CANON_RE.match(text)
            if m is None:
                registers.add(text.lower())
            elif m.group(1):
                registers.add(m.group(1).lower())
            elif m.group(2):
                registers.add(m.group(2).lower())
            elif m.group(3):
                registers.add("x" + m.group(3))
            elif m.group(4):
                registers.add(m.group(4).lower() + "x")
        return len(registers)

    # #2804: the phrase words a COBOL `USING`/`RETURNING` operand list can carry
    # BETWEEN the clause keyword and each data-name -- `BY REFERENCE`/`BY CONTENT`/
    # `BY VALUE` passing-mode prefixes. They are not operands and must not be counted
    # as parameters. See `_count_cobol_using_operands`.
    _COBOL_ARG_PHRASE_WORDS: ClassVar[frozenset[str]] = frozenset({"BY", "REFERENCE", "CONTENT", "VALUE"})

    def _count_cobol_using_operands(self, captured: str) -> int:
        """Count the DECLARED PARAMETERS in one COBOL `USING`/`RETURNING` operand
        list, not the clause itself. COBOL's `args` rule captures the whole
        comma-or-space-separated operand list of a clause in a single group
        (`PROCEDURE DIVISION USING A, B, C` and `PROCEDURE DIVISION USING A` both
        yield exactly one `finditer` match), so the file-level signal -- a bare
        `len(finditer(...))` -- counted CLAUSES and read a 3-operand linkage the
        same as a 1-operand one (#2804 Ground 2). Splits the captured list on
        commas and whitespace and counts the data-name tokens, dropping the
        `BY REFERENCE`/`BY CONTENT`/`BY VALUE` passing-mode phrase words
        (`_COBOL_ARG_PHRASE_WORDS`) which sit between the clause keyword and each
        operand but are not themselves parameters. `USING A, B, C` -> 3,
        `USING BY REFERENCE A BY CONTENT B` -> 2, `USING ARGV-BLOCK` -> 1, an empty
        capture -> 0. This is the same "one match, real operand count" shape as
        `_count_agc_register_args`/`_count_assembly_register_args`, and generalises
        to real Enterprise COBOL, whose linkage sections routinely pass several
        operands and previously scored 1."""
        if not captured:
            return 0
        count = 0
        for token in re.split(r"[,\s]+", captured.strip()):
            if token and token.upper() not in self._COBOL_ARG_PHRASE_WORDS:
                count += 1
        return count

    # galaxyscope:ignore sec_high_risk_execution

    # #1973/#2483: per-language line-continuation marker used to extend a Mode A
    # label's args-search window past its own first physical line, keyed by
    # primary_lang_id. Deliberately NOT a generic "any trailing symbol"
    # rule -- cobol's fixed-format continuation is a column-7 indicator on
    # the CONTINUING line, not a trailing marker on the line before, so
    # cobol legitimately gets no entry here. #2863: that is still correct,
    # and it is also not the whole story -- a COBOL paragraph declares its
    # parameters in a separate `ENTRY` statement on the following line, not
    # in a continuation of the label line, so cobol is routed to
    # `_cobol_args_window_end` before this map is consulted.
    # jcl's marker is a bare trailing comma: any `//` statement line ending in
    # `,` continues onto the next `//` line by real JCL syntax (no separate
    # indicator column the way cobol/fixed-format languages use) -- this
    # window bound doesn't validate that the following line actually starts
    # with `//` (it just extends by one full line once the marker is seen),
    # but within an already-matched JCL step's own block that's always true
    # for well-formed input.
    _MODE_A_ARGS_CONTINUATION_MARKER: ClassVar[dict[str, str]] = {
        "dockerfile": "\\",
        "fortran": "&",
        "jcl": ",",
    }

    def _mode_a_args_window_end(self, code: str, start_idx: int, hard_limit_idx: int) -> int:
        """Bounds a Mode A label's args-search window to its own statement span
        instead of a blind character count, which a verbose real-world
        Dockerfile RUN's `--mount=` continuation lines can easily exceed
        (#1973). Walks forward line by line from `start_idx`, extending the
        window while the current line ends in this language's own
        continuation marker (see _MODE_A_ARGS_CONTINUATION_MARKER) or sits
        inside a still-open Dockerfile heredoc body (`<<EOF ... EOF`) --
        stopping at the first line that's neither, which is the real end of
        the label's own signature/statement. A language with no
        continuation marker never extends past its own first line -- which
        is why cobol no longer comes through here at all: its parameter
        declaration is a separate `ENTRY` statement rather than a
        continuation of the label line, so it needs a window rule of its own
        (`_cobol_args_window_end`, #2863) rather than a marker entry.
        For fortran specifically, a blank line, a full `!...` comment line,
        or a C-preprocessor line (`#ifdef`/`#endif`/etc. -- real-world `.F`
        files like WRF's are cpp-preprocessed) carries no continuation
        marker of its own but doesn't end an in-progress continuation
        either; these are treated as transparent and skipped rather than
        mistaken for the label's real terminator line.
        Capped at 300 physical lines -- confirmed necessary, not just
        theoretical caution: real-world WRF Fortran subroutines
        (module_sf_noahdrv.F's `lsm`) legitimately span 90+ continuation
        lines for a single formal-parameter list (200+ real dummy
        arguments) interleaved with exactly these transparent-line shapes,
        and an earlier, tighter 40-line cap (before the transparent-line
        handling existed) silently truncated that signature before its
        closing `)`, dropping a real args count from 247 to 0 -- a
        regression caught by this fix's own before/after corpus
        verification, not a hypothetical. This is a cheap line scan (no
        regex backtracking), so a generous cap costs nothing at the common
        (short) case and only matters for genuinely pathological input.
        """
        if self.primary_lang_id == "cobol":
            return self._cobol_args_window_end(code, start_idx, hard_limit_idx)
        marker = self._MODE_A_ARGS_CONTINUATION_MARKER.get(self.primary_lang_id)
        is_fortran = self.primary_lang_id == "fortran"
        pos = start_idx
        heredoc_terminator: str | None = None
        for _ in range(300):
            line_end = code.find("\n", pos)
            if line_end == -1 or line_end >= hard_limit_idx:
                return hard_limit_idx
            line = code[pos:line_end].rstrip()
            if heredoc_terminator is not None:
                if line.strip() == heredoc_terminator:
                    heredoc_terminator = None
                pos = line_end + 1
                continue
            if self.primary_lang_id == "dockerfile":
                heredoc_match = _DOCKERFILE_HEREDOC_OPENER_RE.search(line)
                if heredoc_match:
                    heredoc_terminator = heredoc_match.group(1)
                    pos = line_end + 1
                    continue
            if is_fortran:
                stripped_lead = line.lstrip()
                # Transparent lines: blank, a full-line `!` comment, or a
                # cpp directive -- none of these end (or need to extend)
                # a continuation; skip straight past them.
                if not stripped_lead or stripped_lead.startswith("!") or stripped_lead.startswith("#"):
                    pos = line_end + 1
                    continue
                # Fortran routinely tags a continued parameter with an
                # inline `!` comment AFTER the `&` (e.g. WRF's own
                # `CHS,CHS2,...,qz0,   & !H` grouping-by-category style) --
                # strip a trailing `!...` comment before checking for the
                # marker; real Fortran dummy-argument names can't
                # themselves contain `!`, so this can't misidentify a real
                # terminator line as a continuation.
                code_part = line.split("!", 1)[0].rstrip()
                if code_part.endswith(marker):  # type: ignore[arg-type]
                    pos = line_end + 1
                    continue
            elif marker is not None and line.endswith(marker):
                pos = line_end + 1
                continue
            return min(line_end + 1, hard_limit_idx)
        return min(pos, hard_limit_idx)

    # #2863: how many physical lines of leading `ENTRY` statements one COBOL
    # paragraph may declare before the scan gives up. A paragraph declares one
    # alternate entry point in practice and a handful at the very most; this is
    # only here so a pathological file cannot turn a per-label check into a
    # whole-file walk.
    _COBOL_ENTRY_SCAN_LINES: ClassVar[int] = 24

    def _cobol_args_window_end(self, code: str, start_idx: int, hard_limit_idx: int) -> int:
        """Bound a COBOL paragraph's args-search window to the label line PLUS
        any `ENTRY` statements that immediately follow it (#2863).

        COBOL is the one Mode A language whose parameter declaration cannot sit
        on the label's own line. A paragraph name is terminated by its own
        period, so the `ENTRY 'PARA-NAME' USING <linkage-item>` that declares
        the paragraph's alternate entry point is necessarily a SEPARATE
        statement on the next line. The generic
        `_mode_a_args_window_end` walk extends only across a language's
        line-continuation marker, and cobol correctly has none (its
        fixed-format continuation is a column-7 indicator on the CONTINUING
        line, not a trailing marker on the line before), so the window was
        exactly the label line and the declaration always fell one line
        outside it -- `hit_vector['args']` counted the clause while the
        function's own `args` read 0, in the same record.

        Only leading `ENTRY` lines extend the window, and that narrowness is
        the whole point rather than caution. Measured over the real-world
        crucible COBOL corpus (570 files, 10155 paragraphs), 158 paragraphs
        have a `USING`/`RETURNING` somewhere inside their greedy Mode A block
        and NONE of them is a parameter declaration: 123 are `CALL ... USING`
        (an invocation -- it passes arguments to a subprogram rather than
        declaring the paragraph's own), 26 are the program-level `PROCEDURE
        DIVISION USING` swallowed by a preceding label's greedy block, 3 are
        `XML PARSE ... RETURNING`, and the rest are `CALL` continuation lines
        and a `MOVE "USING OPERANDS"` string literal. Widening this window to
        the block -- the unbounded behaviour #1973/#2483 removed -- would
        therefore manufacture 158 wrong per-paragraph parameter counts to fix
        nothing, which is exactly why the bound exists and why `CALL` cannot
        match `_COBOL_ENTRY_STATEMENT_RE`.

        Blank lines are transparent, for a concrete reason rather than for
        symmetry with the fortran branch above: `prism` blanks comment lines
        in place to preserve line numbering, so a banner comment between a
        paragraph label and its `ENTRY` -- ordinary COBOL house style --
        reaches this scan as an empty line. Stopping on it would make the fix
        depend on whether the author commented the paragraph.
        """
        window_end = code.find("\n", start_idx)
        if window_end == -1 or window_end >= hard_limit_idx:
            return hard_limit_idx
        window_end += 1
        scan = window_end
        for _ in range(self._COBOL_ENTRY_SCAN_LINES):
            if scan >= hard_limit_idx:
                break
            line_end = code.find("\n", scan)
            if line_end == -1 or line_end >= hard_limit_idx:
                break
            line = code[scan:line_end]
            if not line.strip():
                scan = line_end + 1
                continue
            if _COBOL_ENTRY_STATEMENT_RE.match(line):
                scan = window_end = line_end + 1
                continue
            break
        return min(window_end, hard_limit_idx)

    def _structural_unit_end(self, sandbox: str, header_end: int, match: re.Match[str]) -> int:
        """#4301: where a COBOL / PL/I unit really ends inside its greedy sandbox.

        `sandbox` runs from the unit's header to the next header (or EOF). COBOL stops
        at the start of the first line-leading program-end / program-header marker
        (`_COBOL_UNIT_END_RE`). PL/I stops after the procedure's own `END name;` -- the
        labelled END closes exactly this procedure, while a bare `END;` may close a DO
        group or BEGIN block and so can't be used. Without a marker the unit keeps the
        whole sandbox.
        """
        if self.primary_lang_id == "cobol":
            m = _COBOL_UNIT_END_RE.search(sandbox, header_end)
            return m.start() if m else len(sandbox)
        raw_name = match.group(match.lastindex) if match.lastindex else None
        if raw_name:
            end_re = re.compile(r"(?<![\w@#$%])END[ \t\r\n]+" + re.escape(raw_name) + r"[ \t\r\n]*;", re.I)
            m = end_re.search(sandbox, header_end)
            if m:
                return m.end()
        # No labelled END (a procedure closed by a bare `END;`, or one run into the next header): the unit ends at its
        # last line that holds anything, not at the lines that carry only a columns 73-80 sequence number (DSF).
        kept = len(blank_sequence_fields(sandbox).rstrip())
        return max(kept, header_end)

    def _slice_by_labels(
        self,
        code: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE A] - Greedy Label-Based Scan (Assembly, COBOL, ABAP)."""
        satellites: list[FunctionNode] = []
        sum_fxn_impact = 0.0
        func_start = rules.get("func_start")

        try:
            # If func_start is None (key missing from rules), .finditer()
            # raises AttributeError, which the except below already handles --
            # mypy just can't see that the try/except is the actual guard here.
            matches = list(func_start.finditer(code))  # type: ignore[union-attr]
        except Exception:
            return [], 0.0

        # #3197: a `_scope_filters` entry for `func_start` has to reach THIS
        # consumer too. coding_analysis applies it to the COUNT; the unit list
        # is built here, and a filter only one of them honours would make
        # `func_start` and `function_data` disagree about the same file
        # (the #2753 unfiltered-consumer trap).
        _fs_filter = (rules.get("_scope_filters") or {}).get("func_start")
        if _fs_filter and matches:
            matches = self._apply_scope_filter(_fs_filter, self.primary_lang_id, "func_start", code, matches, {})
            if not matches:
                return [], 0.0

        # #1918: built once per file, not per function -- ABAP's real parameter
        # declarations live in the DEFINITION section, never in the IMPLEMENTATION body
        # this mode slices per function, so a per-function args count needs its own
        # name-indexed lookup into the DEFINITION section instead of searching `block`.
        abap_definition_index = self._index_abap_definition_signatures(code) if self.primary_lang_id == "abap" else None

        # --- FAST O(N) LINE TRACKER ---
        current_line_count = offset + 1
        last_counted_idx = 0

        # #8913: an Ada subprogram ends at its own `end Name;`, so a nested one no longer takes the
        # parent's tail and the parent keeps the lines after it (the nested body is blanked out of it).
        ada_ends = _ada_unit_ends(code, matches) if self.primary_lang_id == "ada" else []

        for i, match in enumerate(matches):
            start_idx = match.start()
            greedy_end_idx = matches[i + 1].start() if i + 1 < len(matches) else len(code)

            sandbox = code[start_idx:greedy_end_idx]
            end_offset = len(sandbox)

            ada_end = ada_ends[i] if ada_ends else None
            if ada_end is not None:
                end_offset = ada_end - start_idx
            elif self.primary_lang_id in _STRUCTURAL_UNIT_END_LANGS:
                end_offset = self._structural_unit_end(sandbox, match.end() - start_idx, match)
            elif self.primary_lang_id == "agc_assembly":
                # #9967: no return ends an AGC routine early (`TC Q` on one path, `EXIT` leaving interpretive
                # mode, a label named RESUME/GOBACK/EXIT); it runs to the next routine, minus trailing data.
                end_offset = agc_unit_end(sandbox)
            elif self.assembly_returns:
                excluded_keywords = _NON_TERMINATING_KEYWORDS_BY_LANG.get(self.primary_lang_id, frozenset())
                ret_matches = [
                    m
                    for m in self.assembly_returns.finditer(sandbox)
                    # #1949: only a standalone statement -- start of line, modulo
                    # leading whitespace -- counts as a real terminator. This
                    # rejects matches embedded inside a doc-comment
                    # (`// @return dl = pc_drive...` truncating label `pc:` in
                    # `language-crucible/data/assembly/cosmopolitan/ape.S:251`)
                    # and matches that are only a substring of a larger
                    # hyphenated identifier (`\bEXIT\b` firing inside
                    # `WS-EXIT-RETRY-LOOP`, since hyphens are non-word
                    # characters that satisfy `\b` without being a real token
                    # boundary -- `language-crucible/data/cobol/cics-banking-sample-application-cbsa/XFRFUN.cbl:105`).
                    if not sandbox[sandbox.rfind("\n", 0, m.start()) + 1 : m.start()].strip()
                    and m.group(0).upper().split()[0] not in excluded_keywords
                ]
                if ret_matches:
                    end_offset = ret_matches[-1].end()

            # #1949: Mode A's "greedy to the next label" body is already a
            # correct, real function boundary for this integration mode --
            # single-instruction "trampoline" labels are completely normal in
            # assembly-family code (seven consecutive one-instruction labels
            # `SOPTION1`-`SOPTON10` in
            # `language-crucible/data/agc_assembly/apollo-11/AGC_BLOCK_TWO_SELF-CHECK.agc:210-219`,
            # a zero-instruction label immediately followed by the next in
            # `language-crucible/data/assembly/bootos/os.asm:269-270`), so
            # unlike other integration modes a one-line body here is not a
            # mis-slice to discard -- only an actually-empty label has no
            # real content.
            block = code[start_idx : start_idx + end_offset]
            nested_spans: list[tuple[int, int]] = []
            if ada_end is not None:
                # Blank (newlines kept, so lines and LOC hold) every nested subprogram inside this one.
                for j in range(i + 1, len(matches)):
                    nested_end = ada_ends[j]
                    if matches[j].start() >= ada_end:
                        break
                    if nested_end is not None and nested_end <= ada_end:
                        a, b = matches[j].start() - start_idx, nested_end - start_idx
                        block = block[:a] + re.sub(r"[^\n]", " ", block[a:b]) + block[b:]
                        nested_spans.append((matches[j].start(), nested_end))
            block = block.strip()
            if not block:
                continue

            if self.primary_lang_id == "assembly" and _ASSEMBLY_DATA_DIRECTIVE_RE.match(block):
                continue

            raw_name = match.group(match.lastindex) if match.lastindex else match.group(0)
            if raw_name is None:
                raw_name = match.group(0)

            # NB: the C++ GoogleTest / Boost.Test `BOOST_`/`TEST`/`TEST_F`/`TEST_CASE`
            # "fall back to match.group(0)" heuristic lives in the brace-based
            # extractor, not here. In this label-based mode (assembly / COBOL / ABAP)
            # func_start always captures a real identifier in a group, and
            # match.group(0) is `<anchor> + <name>` -- so a *substring* hit on a real
            # paragraph name like COBOL's `DEBUG-LINE-TEST-03-A` would only re-mangle
            # it back to `064100DDEBUG-LINE-TEST-03-A` (language-crucible v1.2.0
            # che-che4z_nist_ccvs85/DB1024.2.cbl:640). None of the three Mode-A
            # languages have a C++ test macro to disambiguate.

            name = self._extract_name(raw_name)

            # --- FAST O(N) LINE TRACKER ---
            current_line_count += code.count("\n", last_counted_idx, start_idx)
            last_counted_idx = start_idx
            start_line = current_line_count

            loc = block.count("\n") + 1
            end_line = start_line + loc - 1

            args_count_override = None
            if abap_definition_index is not None:
                def_sig = abap_definition_index.get(name.lower())
                if def_sig is not None:
                    args_count_override = self._count_abap_declared_params(def_sig)
                # else: no DEFINITION-section declaration found under this name (e.g. an
                # interface-implemented method, whose real signature lives in the
                # interface's own definition, typically a different file) -- leave None
                # rather than guess, same as every other language's default behavior.
            elif self.primary_lang_id == "agc_assembly":
                agc_args_pattern = rules.get("args")
                if agc_args_pattern is not None:
                    agc_matches = agc_args_pattern.findall(block)
                    if agc_matches:
                        args_count_override = self._count_agc_register_args(agc_matches)
            elif self.primary_lang_id == "assembly":
                asm_args_pattern = rules.get("args")
                if asm_args_pattern is not None:
                    asm_matches = asm_args_pattern.findall(block)
                    if asm_matches:
                        args_count_override = self._count_assembly_register_args(asm_matches)

            # #1973/#2483: for the 4 Mode A languages that never get a dedicated
            # args_count_override at all (cobol, fortran, dockerfile, jcl), the
            # generic args-count derivation in _calculate_block_metrics
            # defaults to searching the WHOLE greedy `block` -- which can span
            # many unrelated statements past the matched label's own
            # signature (Mode A's body legitimately runs to the next
            # func_start match, not to a brace-bounded end). For a language
            # whose args pattern only ever appears ON the matched
            # declaration itself (fortran's `SUBROUTINE/FUNCTION name(...)`),
            # an unbounded whole-block search happens to land on the right
            # match only because it's textually first -- fragile, not a
            # guarantee. For a language whose args construct is a genuinely
            # separate, unrelated statement (dockerfile's `ARG`, cobol's
            # program-level `PROCEDURE DIVISION USING/RETURNING`), an
            # unbounded search can walk past the (correctly absent) match on
            # the label's own line and pick up an unrelated later
            # occurrence instead, misattributing it as this label's own
            # parameter count. Bound the search to just the label's own
            # statement span (via _mode_a_args_window_end -- follows real
            # line-continuation syntax rather than a blind character count,
            # since a Dockerfile RUN's own `--mount=` continuation lines
            # routinely run past any fixed char budget) instead of leaving
            # Mode A as the one integration mode with no bound at all.
            #
            # Deliberately gated to primary_lang_id, NOT "args_count_override
            # is None" -- abap/agc_assembly/assembly can ALSO legitimately
            # leave args_count_override as None on a specific match (e.g. an
            # ABAP interface-implemented method with no DEFINITION-section
            # entry, see abap_definition_index's own comment above) without
            # that meaning "fall through to this bound." Confirmed via this
            # fix's own crucible_check verification: gating on the override
            # alone silently applied an untuned single-line window (no
            # continuation marker configured for abap) to real ABAP methods,
            # dropping their correct args count (e.g.
            # zcl_abapgit_http_client.clas.abap's `check_http_200`,
            # `send_receive`: real args 1, regressed to 0). Those 3
            # languages' own body-idiom scans are intentionally left on the
            # original unbounded path -- this issue never covered them.
            #
            # #2483: jcl joined this bound for the same reason dockerfile did --
            # its `args` construct (`PARM=` on an EXEC step) is a genuinely
            # separate, unrelated-to-other-steps statement, and an unbounded
            # whole-`block` search could sweep a multi-line `PARM='...'` string
            # (or, worse, an unrelated later step's own PARM=) into this step's
            # count (confirmed real: ZOSCSEC.jcl's BPXIT step read `args=7` off
            # an unbounded sweep of its own multi-line `PARM='SH chmod ...'`
            # string, documented in docs/language_status/jcl.md). jcl's own
            # continuation marker is a trailing comma (`,`), unlike dockerfile's
            # backslash -- see _MODE_A_ARGS_CONTINUATION_MARKER.
            args_search_text = None
            if self.primary_lang_id in ("cobol", "fortran", "dockerfile", "jcl"):
                args_window_end = self._mode_a_args_window_end(code, start_idx, start_idx + end_offset)
                args_search_text = code[start_idx:args_window_end]
                if self.primary_lang_id == "fortran":
                    open_idx = args_search_text.find("(")
                    if open_idx == -1:
                        args_count_override = 0
                    else:
                        args_count_override = self._count_top_level_args(args_search_text, treat_as_body=False)

            sat, mag = self._calculate_block_metrics(
                name,
                block,
                loc,
                start_line,
                end_line,
                rules,
                start_idx,
                start_idx + end_offset,
                spatial_map,
                args_search_text=args_search_text,
                args_count_override=args_count_override,
                exclude_spans=nested_spans or None,
            )

            satellites.append(sat)
            sum_fxn_impact += mag

        return satellites, sum_fxn_impact

    def _build_brace_safe_stream(
        self, code: str, lang_id: str, keep_interpolations: bool = False, blank_directives: bool = True
    ) -> str:
        """`_brace_safe_stream` once per arguments per file: it is pure, and coding_analysis (per rule), the slicer,
        splice and the `outside_literals` filter each build the same file's stream."""
        key = ("brace", code, lang_id, keep_interpolations, blank_directives)
        memo = self._shield_memo
        safe = memo.get(key)
        if safe is None:
            safe = memo[key] = self._brace_safe_stream(code, lang_id, keep_interpolations, blank_directives)
        return cast(str, safe)

    def _ts_js_keyword_methods(self, safe: str, lang_id: str) -> list[tuple[re.Match[str], str]]:
        """`_ts_js_keyword_methods` once per (brace-safe stream, language) per file: coding_analysis's func_start and
        args counts and the slicer each scan the same stream. A fresh list each time; the matches are immutable."""
        key = ("keyword_methods", safe, lang_id)
        memo = self._shield_memo
        found = memo.get(key)
        if found is None:
            found = memo[key] = _ts_js_keyword_methods(safe, lang_id)
        return list(found)

    def _brace_safe_stream(
        self, code: str, lang_id: str, keep_interpolations: bool = False, blank_directives: bool = True
    ) -> str:
        """
        Shields string/char literals and (for C-family languages) dead
        #if/#else macro branches so a brace-balance scan isn't fooled by a
        literal `{`/`}` inside them. Shared by `_slice_by_braces` and the
        nesting-aware class-boundary scanner (#1040), both of which need a
        text stream whose only real braces are structural code -- same
        length as `code` (shielding preserves newlines) so every index
        computed against it stays valid against the original.
        """
        if lang_id == "scheme":
            # #10128: in a lisp `'` is quote, `` ` `` quasiquote, and `//` / `/*` are identifier characters. The
            # C-like default below paired them as strings and comments, hiding `define`s and unbalancing parens.
            return literal_shields.shield_literals(code, lang_id)
        # #10128: a language's own literal lexer runs first (perl regexes and strings of any length)
        pre = self.languages.get(lang_id, {}).get("rules", {}).get("_brace_pre_shield")
        if callable(pre):
            code = pre(code)

        def fast_shield(m):
            text = m.group(0)
            if m.lastgroup == "jsrx":
                # #8161: keep the value-position character before a JS/TS regex literal (it may be a `{`). The
                # literal is the pattern's last named group, so `lastgroup` says this alternative matched.
                pre = m.group("jspre")
                return pre + " " * (len(text) - len(pre))
            if lang_id == "zig" and text.startswith('@"'):
                return text
            # The `outside_literals` filter only: `${...}` in a JS/TS template literal, a kotlin/scala/dart/groovy
            # string is code (slicing keeps the whole literal blank, its default).
            if (
                keep_interpolations
                and "${" in text
                and (
                    (lang_id in ("javascript", "typescript") and text[0] == "`")
                    or (lang_id in ("kotlin", "scala", "dart", "groovy") and text[0] in "\"'")
                )
            ):
                return _blank_keeping_holes(text, "${")
            # Tri-comparison manual verification (2026-08-31): a Spock feature method's
            # own name is routinely a quoted description (`def "invalidates cache upon
            # change to X"() { ... }`) -- blanking it here (correct in general, since a
            # description COULD contain a stray `{`/`}` that would desync the brace
            # counter below) left func_start with nothing to capture a real name from,
            # regardless of which branch matched. Preserving it specifically when
            # immediately preceded by `def` closes that gap the same way zig's `@"..."`
            # exception just above does for its own quoted-identifier case -- a small,
            # low-probability risk (a description that happens to contain a literal
            # brace) traded for a confirmed, common recall+precision gap. Triple-quoted
            # spans are already blanked upstream by Prism's own groovy-specific
            # shielding, so `not text.startswith('"""')` is a defensive no-op here, not
            # the primary guard.
            if (
                lang_id == "groovy"
                and text
                and text[0] in "\"'"
                and not text.startswith('"""')
                and re.search(r"\bdef[ \t]+$", code[max(0, m.start() - 10) : m.start()])
            ):
                return text
            # #1718: a C++ digit-separated number (`1'000'000`) is claimed by the
            # shield only so its `'` can't open a bogus char literal; it holds no
            # braces, so keep it verbatim rather than blanking real code.
            if lang_id in CPP_LANG_IDS and text and (text[0].isdigit() or text[0] == "."):
                return text
            if "\n" not in text:
                return " " * len(text)
            return "\n".join(" " * len(line) for line in text.split("\n"))

        # Rust uses single quotes for lifetimes (e.g. 'a), so a greedy string match corrupts ASTs.
        single_quote = r"'(?:\\.|[^'\\])*'"
        if lang_id in ("rust", "zig"):
            # #1426: zig's char literals ('a', '\n', '\u{1F600}') are just as short-lived
            # as rust's, but zig ALSO has multi-line `\\`-prefixed string literals that are
            # never shielded at all here (a separate, pre-existing gap) -- so a real
            # contraction/possessive apostrophe inside one of those strings' prose content
            # (e.g. "Compare Zig's CPU feature detection", language-crucible's own
            # zig/main.zig:128) reaches this unbounded pattern as an unpaired `'`, which then
            # greedily searches forward for the NEXT unrelated `'` (found ~44 lines later, in
            # "won't", main.zig:172) and blanks everything in between -- including the `{` of
            # `pub fn log(...) {` at main.zig:142. That one swallowed `{` desyncs the brace-depth
            # counter for the rest of the scan: whichever function's body search was already in
            # flight when the desync hit (here, `wasi_cwd` at line 60) never finds its real
            # closing brace and instead swallows every subsequent line until some later,
            # unrelated `}` happens to rebalance the count -- confirmed on this exact corpus:
            # `wasi_cwd`'s reported body swallowed lines 60-7104 (nearly the whole 7529-line
            # file), stuck at 18 total functions found regardless of #1419's separate
            # extern-callconv/quoted-identifier fix. Same idiom as the rust bound above.
            single_quote = r"'(?![" + ID_START + r"][" + ID_CONTINUE + r"]*[=<>(),&|\]\s])(?:\\.|[^'\\\n\r]){0,10}'"
        elif lang_id in CPP_LANG_IDS:
            # #1718: C++14 digit separators (`512'000`, `0xDE'AD'BE'EF`) put a bare `'`
            # inside a number. The unbounded default above read it as a char-literal
            # opener that ran to the next unrelated `'` in the file, blanking every
            # real `{`/`}` in between and hiding those functions from the slicer.
            # Claim a separator-bearing number first (kept verbatim by fast_shield),
            # then a real, short, single-line char literal. Both shared with prism.py.
            single_quote = CPP_DIGIT_SEPARATED_NUMBER_PATTERN + r"|" + CPP_CHAR_LITERAL_PATTERN

        # #1266 follow-up: Scala's backtick is only ever a short quoted-identifier escape
        # (e.g. `` `type` ``), never a long delimiter -- unlike JS/TS template literals, which
        # legitimately span hundreds of characters/multiple lines and must stay unbounded here.
        # An unbounded backtick branch let a single stray, unpaired backtick (a real upstream
        # comment typo, confirmed on a live corpus file) pair with a much-later, unrelated
        # backtick and mask out several real functions in between. Gated to scala only, same
        # shape as the rust single-quote bound above.
        backtick = r"`(?:\\.|[^`\\])*`"
        if lang_id == "scala":
            backtick = r"`(?:\\.|[^`\\]){0,200}`"

        csharp_verbatim = r'@"[^"]*(?:""[^"]*)*"|'
        if lang_id == "zig":
            csharp_verbatim = r'@"(?:\\.|[^"\\])*"|'

        if lang_id == "powershell":
            combined_pattern = (
                r'@".*?\n"@|'
                r"@'.*?\n'@|"
                r'"(?:`"|""|[^"])*"|'
                r"'(?:''|[^'])*'|"
                r"<#.*?#>|#[^\n]*"
            )
        elif lang_id == "tcl":
            # Tcl has no single-quote string literal syntax (a bare `'` is an ordinary character).
            # Follows perl/powershell convention: redefine combined_pattern to omit single_quote entirely.
            #
            # #2763: `//[^\n]*|/\*.*?\*/` was also dropped here -- exactly perl's
            # #1437 bug, one language over. Tcl's only comment introducer is `#`
            # (already blanked upstream by prism, so nothing is lost by removing
            # these), but `//` appears constantly inside real tcl as the scheme
            # separator of a URL, and shielding from it blanked the REST OF THE
            # LINE -- including any `}` on it. That silently unbalanced the depth
            # counter `_find_balanced_end` runs on. Before #2763's slicer fix this
            # was invisible (a tcl body was never brace-walked at all); with it,
            # `macports_port_api/portfetch.tcl`'s `bzrfetch` measured loc 515 for a
            # real 37-line proc, because line 259's `{http://} $env($varname)] != 0`
            # lost its closing brace to the shield. 14 of 376 crucible procs
            # over-captured this way; all 14 resolve with the branch removed.
            combined_pattern = (
                r'""".*?"""|' + csharp_verbatim + r'R"([a-zA-Z0-9_]*)\(.*?\)\1"|'
                r'"(?:[^"\\\n]|\n(?![ \t]*proc\b)|\\.)*"|' + backtick
            )
        elif lang_id == "perl":
            # #1437: perl was falling through to the C-family default below, which shields
            # `//`-as-line-comment and `/* */` -- neither exists in perl (`//` is the
            # defined-or operator, e.g. `$x // $y`) -- so real code containing `//` had
            # everything after it on the line wrongly blanked, and any coincidental `/*...*/`
            # -shaped span (easy to hit inside a `/regex/` literal) got misparsed as a block
            # comment. Perl's own comments are `#`-to-end-of-line, with no block-comment form.
            #
            # Both quote patterns are also bounded (same idiom as the rust single-quote /
            # scala backtick bounds above): perl's `/regex/`, `m//`, `s///` etc. literals
            # (not shielded at all here -- out of scope for #1437, which only needed the
            # brace-delimited quote-op forms below) can contain a bare `\"`/`\'` as an
            # escaped-literal-quote INSIDE the regex body, not a real string delimiter. An
            # unbounded quote pattern lets that stray quote pair with the next unrelated
            # real quote anywhere later in the file, silently swallowing everything (including
            # any `{`/`}` characters) in between -- confirmed on this exact corpus: CGI.pm's
            # `s/^\"//g;` / `s/\"$//g;` pair (two escaped quotes inside unrelated substitution
            # regexes, ~15 lines apart) paired with each other as a bogus "string", desyncing
            # `_slice_by_braces` for the rest of the file. Real perl double/single-quoted
            # strings are essentially always short; 200 chars comfortably covers legitimate
            # long ones while still bounding the worst-case cross-regex mispairing.
            #
            # #1606: perl POD documentation blocks (`=head1`/`=item ... =cut`) are never
            # stripped from this stream at all (a separate, pre-existing gap -- perl's
            # `line_exclusive` lexical_family has no POD-marker support), so English prose
            # containing contractions/possessives ("doesn't", "don't", "it's", "users'")
            # reaches this shield as plain text. Without a lookbehind, the single-quote
            # alternative treats a contraction's apostrophe as an OPENING string delimiter
            # and searches up to 200 chars forward for the next real `'` to close it --
            # typically the opening quote of an unrelated real string much later -- blanking
            # everything in between, including any real `sub name { ... }` declaration that
            # falls inside that span. Confirmed on this exact corpus:
            # spamassassin/Message.pm's POD prose "doesn't have a root node ..." swallowed
            # `sub parse_body {` a few lines below entirely, and spamassassin/SpamAssassin.pm's
            # "don't" did the same to `sub init_learner {`. A real perl string-opening quote
            # is essentially never immediately preceded by a letter/digit/underscore (it's
            # preceded by whitespace, an operator, or a bracket/paren) -- confirmed via this
            # same corpus that no apostrophe-delimited quote-like operator (`q'...'`,
            # `m'...'`, etc., which WOULD be preceded by a word character) is actually used
            # anywhere in it, so this lookbehind has no observed false-negative cost here.
            # #6433: a string longer than 200 chars (a multi-line SQL/HTML/usage text) matched
            # neither bound, so its closing quote paired with the next unrelated quote and the
            # unit ended early. A second alternative takes it up to 4000 chars, but only when
            # it is written like a value (opened after `=`, `(`, `,` or `.`, closed before
            # `;`, `,`, `)` or `.`), runs across a line, and holds no `sub` or POD line: a
            # stray quote in a comment or POD prose (#1606) then cannot pair far ahead.
            long_body = r"(?:\\.|[^{q}\\]){{201,4000}}"
            long_guard = r"(?!(?:\\.|[^{q}\\]){{0,4000}}?\n(?:sub\b|=[a-z]))"
            long_open = r"(?:(?<=[=(,.])|(?<=[=(,.][ \t]))"
            long_close = r"(?=[ \t]*(?:\n[ \t]*)?[;,).])"
            combined_pattern = (
                r'"(?:\\.|[^"\\]){0,200}"|'
                r"(?<![A-Za-z0-9_])'(?:\\.|[^'\\]){0,200}'|"
                + long_open
                + '"'
                + long_guard.format(q='"')
                + long_body.format(q='"')
                + '"'
                + long_close
                + "|"
                + long_open
                + "'"
                + long_guard.format(q="'")
                + long_body.format(q="'")
                + "'"
                + long_close
            )
        else:
            # #10791: a Rust raw string (`r#"a\"b { }"#`) has no escapes; the plain-string branch paired its quotes
            # wrongly and counted the braces inside it, ending the enclosing function early.
            raw_string = RUST_RAW_STRING_PATTERN + "|" if lang_id == "rust" else ""
            combined_pattern = (
                raw_string + r'""".*?"""|' + csharp_verbatim + r'R"([a-zA-Z0-9_]*)\(.*?\)\1"|'
                r'"(?:\\.|[^"\\])*"|' + single_quote + r"|" + backtick + r"|//[^\n]*|/\*.*?\*/"
            )

        if lang_id in ("typescript", "javascript"):
            # #8161: a `/.../` regex literal in value position (the literal shield's rule). Unshielded, a quote or
            # backtick inside one (`/^[a-z`{|}~-]+$/`) paired with a later one and hid every unit in between.
            combined_pattern += (
                r"|(?P<jspre>(?:^|=>|[(,=~!&|{\[;?:]|\b(?:return|typeof|case|in|of|delete|void|throw|new|yield|await"
                r"|else|do))[ \t]*)(?P<jsrx>/(?![ \t/*=])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])*/[a-z]{0,8})"
            )
        if lang_id == "csharp":
            # #6266: `$"[{x.Select(c => $"\"{c}\"")}]"` -- the plain-string pattern pairs the hole's nested quotes
            # wrongly and absorbs the next method; blank interpolated strings whole first (same length).
            code = csharp_interpolation.blank_interpolated(code)
        safe_code = (
            re.sub(
                combined_pattern,
                fast_shield,
                code,
                flags=re.DOTALL | (re.MULTILINE if "jsrx" in combined_pattern else 0),
            )
            if lang_id != "perl"
            else code
        )

        # #1517: an escaped `\{`/`\}` inside a bare `/regex/` literal (never shielded at
        # all here -- a documented, separate gap, e.g. matching a literal brace in a real
        # file format: `$$valPt =~ /^[\n\r]*\{[\n\r]*\\rtf/`) reads as a real structural
        # brace to the naive depth counters below (both the quote-op shielding's own
        # `_find_balanced_end` calls just below and `_slice_by_braces`'s downstream
        # function-body search), throwing the depth count off by however many escaped
        # braces go unrecognized and silently extending a function's "body" hundreds of
        # lines past its real end. Confirmed on this exact corpus: exiftool/exiftool's
        # `SuggestedExtension`, a real 57-line function, measured as swallowing 1206 lines
        # because of exactly this one escaped `\{` in an RTF-detection regex. An escaped
        # brace is never a real structural code brace in perl regardless of context, so
        # this blanks every `\{`/`\}` globally before any brace-depth counting runs.
        if lang_id == "perl":

            def blank(span: str) -> str:
                if "\n" not in span:
                    return " " * len(span)
                return "\n".join(" " * len(line) for line in span.split("\n"))

            # #2239: perl POD documentation blocks (`=head1`/`=item ... =cut`) must be
            # stripped before structural scanning. Otherwise, literal code examples
            # written in English prose (e.g. `sub get_p { ... }`) are matched as real
            # functions.
            pod_start = re.compile(r"^=(?:pod|head[1-6]|item|over|back|cut|begin|end|encoding|for)\b", re.M)
            pod_end = re.compile(r"^=cut[ \t]*(?:\n|$)", re.M)
            pos = 0
            parts_pod: list[str] = []
            while True:
                m_start = pod_start.search(safe_code, pos)
                if not m_start:
                    parts_pod.append(safe_code[pos:])
                    break

                parts_pod.append(safe_code[pos : m_start.start()])

                m_end = pod_end.search(safe_code, m_start.start())
                end_idx = m_end.end() if m_end else len(safe_code)

                parts_pod.append(blank(safe_code[m_start.start() : end_idx]))
                pos = end_idx
            safe_code = "".join(parts_pod)

            safe_code = re.sub(r"\\[{}]", "  ", safe_code)

            # #1437: perl's brace-delimited quote-like operators (qr{...}, m{...}, s{...}{...},
            # tr{...}{...}, y{...}{...}, q{...}, qq{...}, qw{...}, qx{...}) are NOT ordinary
            # code blocks -- their contents are arbitrary regex/string text that can itself
            # contain unmatched `{`/`}` (quantifiers like `{2,4}`, literal braces in a character
            # class, etc.), which desyncs any brace-depth counter downstream. Shield each one's
            # full span (both brace groups, for the two-part s///tr///y/// forms) using the same
            # balanced-brace finder (`_find_balanced_end`) the rest of this class already trusts,
            # rather than a hand-rolled depth counter -- reuses proven logic instead of
            # duplicating it. Longest-operator-first alternation order so `qq`/`qw`/`qx`/`qr`
            # aren't shadowed by the single-character `q` alternative matching just its own
            # first letter.
            perl_quote_op = re.compile(r"\b(?:qw|qq|qx|qr|tr|q|m|s|y)[ \t]*\{")
            pos = 0
            parts: list[str] = []
            while True:
                qm = perl_quote_op.search(safe_code, pos)
                if not qm:
                    parts.append(safe_code[pos:])
                    break
                parts.append(safe_code[pos : qm.start()])
                op = qm.group(0)[:-1].strip()
                brace_start = qm.end() - 1
                end_idx = self._find_balanced_end(safe_code, brace_start, "{", "}")
                parts.append(blank(safe_code[qm.start() : end_idx]))
                pos = end_idx
                if op in ("s", "tr", "y"):
                    ws_match = re.match(r"[ \t]*", safe_code[pos:])
                    ws_len = len(ws_match.group(0)) if ws_match else 0
                    second_start = pos + ws_len
                    if second_start < len(safe_code) and safe_code[second_start] == "{":
                        end_idx2 = self._find_balanced_end(safe_code, second_start, "{", "}")
                        parts.append(safe_code[pos:second_start])
                        parts.append(blank(safe_code[second_start:end_idx2]))
                        pos = end_idx2
            safe_code = "".join(parts)

            # #1517: mirrors the brace-delimited shielding just above, but for the
            # SAME operators using `/` as their delimiter (`m/regex/`, `s/pat/repl/`,
            # `tr/a-z/A-Z/`, `y///`, `qr/.../`, `q/.../`, etc.) -- arguably the more
            # common style in real perl for these, not an edge case. `/` is also the
            # division operator (and `//` is defined-or), so unlike the brace form this
            # needs a real end-finder rather than reusing `_find_balanced_end` (`/`
            # doesn't nest) -- `_find_slash_terminator` below scans for the next
            # unescaped `/` and bails at end-of-line rather than guessing across a real
            # statement boundary. Gated with a negative lookbehind excluding a sigil
            # immediately before the keyword (`(?<![$@%&])`) so a bare single-letter
            # variable div/concat expression (`$s / $b`, `@y . $x`) can't false-positive
            # as the operator -- real perl virtually never omits the sigil on a variable
            # reference, so this costs no real coverage. Confirmed root cause for #1517:
            # mojo/Template.pm's `_line` (`$name =~ y/"//d;` immediately followed by
            # `return qq{#line @{[shift]} "$name"};`) had the bare `"` in `y/"//d`
            # false-paired by the double-quote shield above (which has no way to know
            # it's really quote-op content, not a string) with `"$name"`'s own opening
            # quote a line later, blanking the literal `qq{` keyword before the
            # brace-delimited pass above ever got a chance to shield it -- swallowing the
            # rest of the file behind an unclosed `_find_balanced_end` search. Shielding
            # the slash-delimited op FIRST (before the general quote shield ever sees the
            # `"` inside it) closes this at the source rather than chasing each downstream
            # symptom.
            def _find_slash_terminator(text: str, content_start: int) -> int:
                pos = content_start
                while pos < len(text):
                    ch = text[pos]
                    if ch == "\\":
                        pos += 2
                        continue
                    if ch == "/" or ch == "\n":
                        return pos
                    pos += 1
                return len(text)

            perl_quote_op_slash = re.compile(r"(?<![$@%&])\b(?:qw|qq|qx|qr|tr|q|m|s|y)[ \t]*/")
            pos = 0
            parts = []
            while True:
                qm = perl_quote_op_slash.search(safe_code, pos)
                if not qm:
                    parts.append(safe_code[pos:])
                    break
                parts.append(safe_code[pos : qm.start()])
                op = qm.group(0)[:-1].strip()
                slash_start = qm.end() - 1
                term1 = _find_slash_terminator(safe_code, slash_start + 1)
                if term1 >= len(safe_code) or safe_code[term1] != "/":
                    # Unterminated within this line -- not a real quote-op (most
                    # likely a bare division/defined-or expression). Leave it
                    # unshielded and resume scanning right after this match so the
                    # loop always makes forward progress.
                    parts.append(safe_code[qm.start() : qm.end()])
                    pos = qm.end()
                    continue
                end_idx = term1 + 1
                if op in ("s", "tr", "y"):
                    term2 = _find_slash_terminator(safe_code, end_idx)
                    if term2 < len(safe_code) and safe_code[term2] == "/":
                        end_idx = term2 + 1
                parts.append(blank(safe_code[qm.start() : end_idx]))
                pos = end_idx
            safe_code = "".join(parts)
            safe_code = re.sub(combined_pattern, fast_shield, safe_code, flags=re.DOTALL)

        # Macro Shields (Strictly Gated to C-Family). Each branch's liveness
        # follows the static value of its condition (#1720, rules in
        # `_preproc_line_liveness`): only statically-dead branches are blanked,
        # an unknown condition keeps both sides so an implementation in the
        # `#else` of an `#ifdef` is still found. Every directive line (and each
        # `\`-continuation line of one, e.g. a multi-line `#define`) is blanked
        # too. Length-preserving: each blanked line keeps its length and newline.
        if blank_directives:
            safe_code = self._blank_preproc_directive_lines(safe_code, lang_id)

        return safe_code

    def _blank_preproc_directive_lines(self, safe_code: str, lang_id: str) -> str:
        """The boundary shield's last step (#1720): blank every C-family directive line and every
        statically-dead branch line of an already literal-shielded stream. Split out so the
        `outside_literals` filter can take the literal-only stream and derive this one from it."""
        if lang_id in self._C_FAMILY_MACRO_LANGS and "#" in safe_code:
            lines = safe_code.split("\n")
            for i, (is_directive, is_live) in enumerate(_preproc_line_liveness(lines)):
                if is_directive or not is_live:
                    lines[i] = _blank_line(lines[i])
            safe_code = "\n".join(lines)
        return safe_code

    def _blank_dead_preproc_branches(
        self, code: str, lang_id: str, unset: frozenset[str] = frozenset(), mask_comments: bool = False
    ) -> str:
        """
        Blanks the bodies of statically-dead C-family preprocessor branches
        (`#if 0`, and the dead side of `#if 1`) so a rule regex in
        `coding_analysis` never counts a hit inside code the compiler never
        compiles (#2814). Same length as `code` (blanks -> spaces, newlines
        preserved) so every offset in `spatial_map` / `threat_locations` and the
        `_calculate_block_metrics` bisect stays valid.

        Unlike `_build_brace_safe_stream`'s boundary shield this does NOT blank
        the branch's own `#if/#elif/#else/#endif` markers or any *live*
        directive line: rules such as cpp `import` (`#include`), csharp
        `safety_bypasses` (`#pragma warning disable`) and objective-c `import`
        (`#import`) legitimately match directives, so only the DEAD side may
        disappear. A directive nested inside an enclosing dead branch (e.g. a
        dead `#define`) is blanked, because its enclosing frame is dead.

        Policy semantics mirror the boundary shield (#1720): `#if 1` -> `#else`
        dead, `#if 0` -> first branch dead, unknown (`#if FOO` / `#ifdef` /
        `#if defined(X)`) -> both branches kept alive and counted.
        """
        if lang_id not in self._C_FAMILY_MACRO_LANGS or "#" not in code:
            return code
        lines = code.split("\n")
        changed = False
        # `mask_comments`: the text is not comment-free (the call scan runs before its shield), so a `#if 0` line
        # inside a `/* */` span decides nothing.
        seen = _mask_block_comment_lines(lines) if mask_comments else lines
        for i, (_is_directive, is_live) in enumerate(_preproc_line_liveness(seen, unset)):
            if not is_live:
                lines[i] = _blank_line(lines[i])
                changed = True
        return "\n".join(lines) if changed else code

    @staticmethod
    def _ts_type_args_open(safe_code: str, pos: int, body_idx: int) -> bool:
        """True when the `<` at `pos` can open a type-argument list: glued to a name (`f<A>`), or the head of a
        generic arrow (`=> <A, B>(x) =>`, `async <A, B>(x) =>`), where only blanks separate it from the `=>`."""
        prev = safe_code[pos - 1]
        if prev.isalnum() or prev in "_$":
            return True
        if prev not in " \t\r\n":
            return False
        k = pos - 1
        while k > body_idx and safe_code[k] in " \t\r\n":
            k -= 1
        if k <= body_idx:
            return True  # first token of the body
        return safe_code.startswith("=>", k - 1) or safe_code[max(k - 4, body_idx) : k + 1] == "async"

    def _ts_js_arrow_body_end(self, safe_code: str, body_idx: int, limit: int, opener: str, closer: str) -> int:
        """End of a TS/JS arrow function's body, starting just past its `=>` (#3339).

        The arrow branch used to end every arrow at the next `func_start` match,
        so a unit nested in a larger one ran on into its parent's code. That
        happened in two cases. A block-bodied arrow (`const collect = (d) => {
        ... };` in playwright/dispatcher.ts) took in the enclosing method's
        remaining statements. An expression-bodied one (`dispose: () =>
        ref.dispose()` inside an object literal, vscode/lifecycle.ts) took in
        the enclosing `catch`. A `{` body now ends at its balanced close. An
        expression body ends at the first depth-0 `,` or `;`, or at a closer
        with no opener (the end of the object literal or call it sits in), and
        is never past `limit`, the old bound. #8161 (T1): a `{` body is not
        capped at `limit` any more: `const C = () => { function g() {} ... }`
        ended at `g`, losing every call after it (zod's locale arrows, React
        components). The nested unit's own calls leave the parent (C8).
        """
        pos = body_idx
        nl0 = safe_code.find("\n", body_idx, limit)
        if (
            nl0 >= 0
            and not safe_code[body_idx:nl0].strip()
            and self._ts_asi_newline_ends(safe_code, nl0, body_idx, limit)
        ):
            return nl0  # #10128: a shielded string / template literal body, then a new statement
        while pos < limit and safe_code[pos] in " \t\r\n":
            pos += 1
        if pos < limit and safe_code[pos] == opener:
            return self._find_balanced_end(safe_code, pos, opener, closer)
        depth = 0
        jsx_body = (
            pos < limit and safe_code[pos] == "<" and not _TS_TYPE_ARGS_RE.match(safe_code, pos, min(limit, pos + 300))
        )
        while pos < limit:
            ch = safe_code[pos]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth == 0:
                    return pos
                depth -= 1
            elif ch == "<" and pos > body_idx and self._ts_type_args_open(safe_code, pos, body_idx):
                # #10128: a type-argument list (`f<A, B>(x)`, or a nested generic arrow head `=> <A, B>(x) =>`) holds
                # commas that do not end the body
                m = _TS_TYPE_ARGS_RE.match(safe_code, pos, min(limit, pos + 300))
                if m:
                    pos = m.end()
                    continue
            elif depth == 0 and ch in ",;":
                return pos + 1 if ch == ";" else pos
            elif (
                depth == 0
                and ch == "\n"
                and not jsx_body
                and self._ts_asi_newline_ends(safe_code, pos, body_idx, limit)
            ):
                return pos
            pos += 1
        return limit

    @staticmethod
    def _ts_asi_newline_ends(safe_code: str, nl: int, body_idx: int, limit: int) -> bool:
        """#10128: does the newline at `nl` end a depth-0 expression body (automatic semicolon insertion)?"""
        k = nl - 1
        while k >= body_idx and safe_code[k] in " \t\r":
            k -= 1
        if k < body_idx or safe_code[k] in "\n":
            # the shield blanks a string or template literal (quotes included), so a body that is only
            # blanks on the `=>` line (two or more, the shortest literal) is a literal body
            if not (k < body_idx and nl - body_idx >= 2 and "\n" not in safe_code[body_idx:nl]):
                return False
            last = "'"
        else:
            last = safe_code[k]
        if last in "'":
            pass
        elif last.isalnum() or last in "_$":
            e = k
            while k > body_idx and (safe_code[k - 1].isalnum() or safe_code[k - 1] in "_$"):
                k -= 1
            if safe_code[k : e + 1] in _TS_ASI_NO_END_WORDS:
                return False
        elif last not in ")]}\"'`":
            return False
        n = nl + 1
        while n < limit and safe_code[n] in " \t\r\n":
            n += 1
        if n >= limit:
            return False
        first = safe_code[n]
        if not (first.isalpha() or first in "_$#@"):
            return False
        e = n
        while e < limit and (safe_code[e].isalnum() or safe_code[e] in "_$"):
            e += 1
        return safe_code[n:e] not in _TS_ASI_CONT_WORDS

    def _slice_by_braces(
        self,
        code: str,
        lang_id: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE B] - Global Recursive Scope Analysis (C-Family & Lisp)."""
        satellites: list[FunctionNode] = []
        sum_fxn_impact = 0.0
        func_start = rules.get("func_start")

        if not func_start:
            return [], 0.0

        # Dynamically set scope bounds based on lexical family
        # We now consistently use curly braces for standard block-style languages.
        # BUG FIX (2026-08-20, tri-comparison ledger sweep): this used to check
        # `lang_id == "lisp"` -- but "lisp" has never been a real key in
        # LANGUAGE_DEFINITIONS, only "scheme" is (dead code, unreachable true-
        # branch). Every real scheme file fell through to the curly-brace default,
        # which never finds a "{" in parenthesis-delimited scheme source, so
        # `_find_balanced_end`'s downstream brace search always failed and every
        # func_start match was silently discarded -- a 100% recall drop for the
        # whole language, confirmed via scheme/function/existence/
        # agree[ctags]_vs[gitgalaxy] (92 occurrences). Keyed off `lexical_family`
        # instead of a hardcoded lang_id string so any future lisp-family language
        # sharing this integration mode is covered automatically.
        opener, closer = "{", "}"
        is_lisp = self.languages.get(lang_id, {}).get("lexical_family") == "recursive_block_lisp"
        if is_lisp:
            opener, closer = "(", ")"

        safe_code = self._build_brace_safe_stream(code, lang_id)
        if lang_id in DENSE_LANGS:
            safe_code = split_inline_definitions(safe_code)  # #7504: same length, one definition per anchor
        # Java receiver typing: a field's declared class, for every unit in this file
        self._file_declared_types = (
            _java_declared_types(_java_field_text(self._apply_literal_shield(code, lang_id)))
            if lang_id == "java" and self.languages.get(lang_id, {}).get("calls_out_receiver_types")
            else None
        )
        self._java_field_values = (
            java_value_types(_java_field_text(java_mask_literals(code)))
            if self.languages.get(lang_id, {}).get("calls_out_arg_types") and lang_id not in overload_types.LANGS
            else None
        )
        self._c_obj_macro_calls = (
            c_obj_macro_body_calls(code) if lang_id in _UNSET_TOGGLE_LANGS and "#" in code and "define" in code else {}
        )
        self._c_local_macro_calls = (
            c_local_stmt_macro_body_calls(code) if lang_id == "c" and "#" in code and "define" in code else {}
        )
        self._det_dispatch = det_dispatch_table(code) if lang_id == "java" else {}
        js_decorators: dict[int, tuple[int, str, str]] | None = None  # #10124: built on the first JS/TS unit
        self._kt_file_index = None
        if self.languages.get(lang_id, {}).get("calls_out_arg_types") and lang_id in overload_types.LANGS:
            # #8161 (PR 5): C# / Kotlin field and property types (core/overload_types.py)
            masked_file = java_mask_literals(code)
            self._java_field_values = overload_types.field_value_types(
                _java_field_text(masked_file), masked_file, lang_id
            )
            if lang_id == "kotlin":
                self._kt_file_index = overload_types.index_kotlin_file(masked_file)
        if lang_id in TYPED_LANGS and self.languages.get(lang_id, {}).get("calls_out_receiver_types"):
            # #8161 (X3): the file's struct/class fields, for `self.x` / `this.x` receivers
            self._file_declared_types = file_field_types(lang_id, self._apply_literal_shield(code, lang_id))
        self._js_field_namespaces, self._js_factories = {}, None
        self._js_field_heads, self._js_module_values = {}, {}
        if lang_id in ("javascript", "typescript"):
            whole_file = self._apply_literal_shield(code, lang_id)
            self._js_field_namespaces = js_field_namespaces(whole_file)
            self._js_factories = js_factory_lookup(whole_file)
            self._js_field_heads = js_field_call_heads(whole_file)
            self._js_module_values = js_module_values(whole_file, self._js_factories)

        # KNOWN-MACRO SHIELD (tri-comparison sweep, cpp): a function-like macro's own
        # INVOCATION (`OPCODE(OPCODE_OPERATOR) { ... }`, godot/gdscript_vm.cpp's bytecode
        # dispatch loop -- `#define OPCODE(m_op) case m_op:`) is syntactically
        # indistinguishable from a real function definition using this regex's own
        # signature shape alone: after the invocation's balanced `(...)`, the very next
        # real token legitimately IS `{` either way (a real function body, or here, the
        # macro-expanded case's own body). No lexical difference exists at the regex
        # level -- but universal-ctags (also a lexical/regex-based tool, not a full
        # parser) never has this problem, and empirically it's NOT because ctags is
        # smarter about the invocation's shape: confirmed via a direct `ctags -f -` run
        # against this exact file that ctags tags `OPCODE` only ONCE, at its own
        # `#define` line (kind `d`, macro), and produces ZERO tags at any of the
        # invocation sites -- it simply already knows "OPCODE" is a previously-defined
        # macro name and never re-tags an invocation of a KNOWN macro as a function,
        # full stop. That's a copyable, file-scoped fact this regex can extract too: any
        # captured name matching a `#define NAME(...)` seen earlier in this same file is
        # excluded below, unless the match is written as a definition (#11839). A file does
        # reuse a macro's name for a real function: a feature switch defines an empty stub in
        # one `#if` branch and the function in another (curl `data_priority_cleanup`, sqlite
        # `pagerWalFrames`), or `#undef`s the macro first. Those spell a return type and typed
        # parameters, which an invocation does not (`_c_written_as_definition`). Gated to
        # c/cpp only (the only languages in this integration mode with a real C preprocessor).
        # Scanned against the RAW `code`, not `safe_code`: `_build_brace_safe_stream`
        # blanks out `#define` lines entirely (they're a common source of unbalanced/
        # stray braces inside a macro body that would otherwise corrupt the brace-depth
        # counter downstream), so `safe_code` has nothing left here to match against.
        known_macro_positions: dict[str, int] = {}
        macro_expansions: dict[str, list[bool]] = {}
        macro_name_args: dict[str, tuple[int, tuple[int, ...]] | None] = {}
        macro_body_funcs: dict[str, _CMacroBodyFuncSpec | None] = {}
        macro_sig_templates: dict[str, tuple[tuple[str, ...], str] | None] = {}
        if lang_id in ("c", "cpp"):
            macro_expansions = _c_function_like_defines(code)
            local_sig = c_macro_sig_templates(code) if "##" in code else {}
            macro_sig_templates = (
                {**_C_REPO_MACRO_SIG_TEMPLATES, **local_sig} if local_sig else _C_REPO_MACRO_SIG_TEMPLATES
            )
            # #5563: this file's defines win over the repo-wide (header) table.
            macro_name_args = {**_C_REPO_MACRO_ARGS, **c_macro_name_args(code)} if "#" in code else _C_REPO_MACRO_ARGS
            if lang_id == "c":
                local_bf = c_macro_body_functions(code) if "#" in code else {}
                macro_body_funcs = {**_C_REPO_MACRO_BODY_FUNCS, **local_bf} if local_bf else _C_REPO_MACRO_BODY_FUNCS
            for m in re.finditer(
                r"^[ \t]*#[ \t]*define[ \t]+([" + ID_START + r"][" + ID_CONTINUE + r"]*)\(", code, re.M
            ):
                macro_name = m.group(1)
                if macro_name not in known_macro_positions:
                    known_macro_positions[macro_name] = m.start(1)

        # BUG FIX (epic #813, extraction hardening, #814/#815): func_start
        # used to be matched against the raw, unshielded `code` -- computed
        # above, BEFORE `safe_code` existed. That let a single-line string
        # literal or comment containing function-shaped text (e.g. `let
        # query = "function Foo() {";`) false-positive-match, since
        # javascript's/typescript's func_start regex is `\b`-anchored (not
        # `^`-anchored) and has no way to know it's inside a string/comment
        # on its own. `safe_code` already exists at this point specifically
        # to solve this for the downstream brace search -- matching against
        # it here instead of `code` closes the same gap for the match
        # itself. `safe_code` is guaranteed the same length as `code`
        # (shielding replaces matched spans with same-length whitespace), so
        # every index computed from `matches` below remains valid against
        # the original `code` for slicing.
        #
        # Gated to javascript/typescript only, NOT applied to every Mode B
        # language: verifying this fix against the real crucible corpus
        # surfaced a pre-existing, separate bug in `prism.py`'s comment/
        # string stripping for PHP (#859, FIXED -- the broken
        # PHP_MULTILINE_STRING extraction step was removed entirely) --
        # `combined_pattern`'s shielding already relies on `code_stream`
        # being clean, and for at least two real PHP corpus files it wasn't,
        # causing a multi-thousand-character false shield match. That was
        # harmless before this fix because the brace search's blast radius
        # is naturally bounded (a bounded window, one brace lookup) -- but
        # matching *all* of func_start's positions against a corrupted
        # `safe_code` (this fix's approach) turned that latent corruption
        # into wholesale loss of real functions for those files (confirmed:
        # one file dropped from 1 real function detected to 0, with a 17x
        # structural-magnitude blowup). #859 is now fixed, so broadening
        # this gate to other Mode B languages is unblocked -- but still do
        # it as its own audited PR (confirm no other language has a similar
        # latent prism.py gap first), not as a drive-by expansion here.
        if lang_id == "c":
            safe_code = c_unwrap_declaration_macros(safe_code, c_declaration_wrapper_macros(code))
        try:
            matches = list(func_start.finditer(safe_code))
        except Exception:
            return [], 0.0

        # #3641: keyword-named class methods, with their own parameter lists (the
        # `args` rule excludes these names, so it cannot count them).
        keyword_params: dict[int, str] = {}  # by where the name ends
        object_owners: _TsJsObjectOwners | None = None  # #10124: built at the first object member
        if lang_id in ("javascript", "typescript"):
            keyword_methods = self._ts_js_keyword_methods(safe_code, lang_id)
            matches = _ts_js_drop_statements(_ts_js_merge_matches(matches, keyword_methods), safe_code, lang_id)
            keyword_params = {m.end(1): params for m, params in keyword_methods}
        member_starts: dict[int, int] = {}  # #10124: same-line decorated members, by where the name ends
        member_safe = safe_code
        if lang_id in ("javascript", "typescript") and _JS_LINE_DECORATOR.search(safe_code):
            matches, member_starts, decorated_params, member_safe = _js_decorated_members(
                matches, safe_code, func_start, lang_id
            )
            keyword_params.update(decorated_params)

        # #2492: html's `func_start` carries a negative lookahead that rejects a
        # `<script>` whose `type` is a non-executable value (a `text/template`
        # slide sample, `x-shader/*` GLSL, ...). That lookahead fires for the raw
        # structural-signal count but NOT here -- `safe_code` (built above) has
        # already blanked every quoted attribute value, so the `type` string the
        # lookahead needs is gone by the time it runs against `safe_code`.
        # Re-apply the check against the un-shielded `code` for the named list,
        # so `struct_func_start` and `function_count` stay consistent.
        if lang_id == "html":
            matches = [m for m in matches if HTML_NONEXECUTABLE_SCRIPT_TAG.match(code, m.start()) is None]

        # #1041: this used to skip any match whose start fell before the
        # previously accepted match's end ("if start_idx < last_end_idx:
        # continue"), on the theory that it must already be inside an
        # in-progress function. But a nested/inner function declaration
        # necessarily starts before its enclosing function's end -- so that
        # guard silently dropped every nested function instead of counting
        # it. It's unnecessary anyway: each match below resolves its own end
        # independently via `_find_balanced_end`'s brace-depth tracking from
        # its OWN opening brace, so a nested match already gets a correctly
        # bounded (and correctly nested) scope on its own, without needing
        # to inherit or compare against any prior match's boundary.
        current_line_count = offset + 1
        last_counted_idx = 0
        # #2462: end index of the most recently resolved dart multi-line arrow
        # expression body -- a func_start match starting before this is a phantom
        # from an expression on one of that body's continuation lines (a ternary
        # `cond ? _SomeType(x) : _Other(y)` reads as return-type-prefix + name +
        # `(`), never a real declaration (dart arrow bodies hold only anonymous
        # closures), so it's skipped.
        dart_arrow_body_end = 0

        for match_idx, match in enumerate(matches):
            start_idx = match.start()
            ts_bodyless = False  # #3757: set by the typescript/javascript terminator scan
            java_bodyless = False  # #3836: set by the java terminator scan
            kotlin_bodyless = False  # bodyless Kotlin interface / abstract / expect fun
            objc_bodyless = False  # #10706: an objc `@interface` / `@protocol` method declaration

            # #2933: scheme's func_start leads with `^[ \t\n]*` under re.M, whose
            # newline-inclusive class swallows the blank/blanked-comment lines
            # preceding `(define` -- so `match.start()` lands at the TOP of that
            # whitespace run (offset 0 for the first form, the inter-definition gap
            # for later ones), not at the form itself. `block` hides this (it's
            # `.strip()`ped), but start_line/end_line are counted from this anchor
            # and come out shifted early for every declaration past the first. The
            # true form start is the outer paren; advance to the first `(` at/after
            # the match (the skipped span is pure whitespace, so `block`, the
            # spatial-map hit-vector, and the args slice are all unaffected). Gated
            # to the lisp family; C-family declaration anchors must stay put.
            if is_lisp:
                lead = safe_code.find("(", start_idx)
                if lead != -1:
                    start_idx = lead

            # #3543: a func_start that opens with a newline-inclusive class (TS/JS
            # `[ \t\n]*`) or a consumed boundary character (PHP's `[^\w$]`, usually
            # the previous line's `\n`) starts its match on the line BEFORE the
            # declaration -- the class `{`, the previous member's `},`, a docblock's
            # `*/`, or (when PRISM blanked a doc comment) several lines above it.
            # Anchor the unit on the declaration's own line: skip to just past the
            # last newline of the leading whitespace run. Indentation stays in the
            # block; a match that does not open with a newline is untouched.
            _ws = start_idx
            while _ws < len(safe_code) and safe_code[_ws] in " \t\r\n":
                _ws += 1
            _nl = safe_code.rfind("\n", start_idx, _ws)
            if _nl != -1:
                start_idx = _nl + 1
            member_start = member_starts.get(match.end(match.lastindex or 0)) if member_starts else None
            if member_start is not None:
                start_idx = member_start  # #10124: the unit starts after its same-line decorators

            if lang_id == "dart" and start_idx < dart_arrow_body_end:
                continue

            # #2470-followup: reject a dart func_start match that is really an
            # expression, not a declaration. The return-type-prefix token loop is
            # permissive enough (`.`, `?`, balanced `(...)`) to swallow a whole
            # method-call chain on a continuation line -- `x?.foo(a) ??\n
            # Type.method(b)` reads as `<return type> <name>(`. A real dart return
            # type is a single type expression: it never contains `??` / `&&` /
            # `||` / `..` / a bare `!` / a spaced ternary `?`, nor a lowercase
            # `.method(` call; and a real declaration's name is never directly
            # preceded by one of those operators.
            if lang_id == "dart" and match.lastindex:
                _ns = match.start(match.lastindex)
                _rt = safe_code[start_idx:_ns]
                if re.search(r"\?\?|&&|\|\||\.\.|!(?!=)|\s\?[ \t\n]|\.[a-z]\w*[ \t\n]*\(", _rt):
                    continue
                _p = _ns - 1
                while _p >= 0 and safe_code[_p] in " \t\n\r":
                    _p -= 1
                if _p >= 1 and safe_code[_p - 1 : _p + 1] in ("&&", "||", "??"):
                    continue
                if _p >= 0 and safe_code[_p] == "?" and (_p == 0 or safe_code[_p - 1] in " \t\n\r"):
                    continue  # spaced ternary `cond ? name(...)`, not a nullable type `Foo?`

            # #2462: func_start's branch-D lookahead now accepts a bodyless
            # constructor with EMPTY parens (`ClassName();`), which is shape-
            # identical to a bare zero-arg call statement (`SomeService.start();`).
            # Keep it only when the name's leading segment is the nearest brace-
            # enclosing class/mixin/enum -- a real constructor always is, a call
            # statement never is.
            if lang_id == "dart" and match.lastindex:
                _nm = match.group(match.lastindex)
                _nstart = match.start(match.lastindex)
                _prefix = safe_code[safe_code.rfind("\n", 0, _nstart) + 1 : _nstart]
                _zero_prefix = re.fullmatch(r"[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]*|const[ \t]+)*", _prefix) is not None
                _after = safe_code[match.end() : match.end() + 96]
                if (
                    _zero_prefix
                    and _nm.lstrip("_")[:1].isupper()
                    and re.match(r"[ \t\n]*+(?:<(?:[^<>]|<[^<>]*+>)*+>[ \t\n]*+)?\([ \t\n]*+\)[ \t\n]*+;", _after)
                ):
                    _head = _nm.split(".")[0]
                    _depth = 0
                    _q = start_idx - 1
                    _enclosing = None
                    while _q >= 0 and start_idx - _q < 20000:
                        _ch = safe_code[_q]
                        if _ch == "}":
                            _depth += 1
                        elif _ch == "{":
                            if _depth == 0:
                                _cds = list(
                                    re.finditer(
                                        r"\b(?:class|mixin|enum)[ \t\n]+([" + ID_START + r"][" + ID_CONTINUE + r"]*)",
                                        safe_code[max(0, _q - 600) : _q],
                                    )
                                )
                                _enclosing = _cds[-1].group(1) if _cds else None
                                break
                            _depth -= 1
                        _q -= 1
                    if _enclosing != _head:
                        continue

            # #1631 / #1632: func_start's line-anchored colon branch (`name: (...) =>`,
            # `name: function`) reads any `IDENT:` followed by a function shape as an
            # object-literal method key. Two other shapes look the same. Both gates
            # apply only to that branch, recognised by the next non-blank character
            # after the match being `:` (every other TS/JS branch stops before `=`,
            # `(`, `<` or `?`), and both backward scans are bounded.
            if lang_id in ("typescript", "javascript"):
                _key_start = match.start(match.lastindex) if match.lastindex else match.start()
                while _key_start < match.end() and safe_code[_key_start] in " \t\r\n":
                    _key_start += 1
                _after = match.end()
                while _after < len(safe_code) and _after - match.end() < 256 and safe_code[_after] in " \t\r\n":
                    _after += 1
                if _after < len(safe_code) and safe_code[_after] == ":":
                    _floor = max(0, _key_start - 1000)
                    _prev = _key_start - 1
                    while _prev >= _floor and safe_code[_prev] in " \t\r\n":
                        _prev -= 1
                    _prev_ch = safe_code[_prev] if _prev >= _floor else ""
                    # #1632: `cond ? name :\n function() {...}` -- the identifier is a
                    # ternary's true branch, not a key. A real object key is never
                    # directly preceded by `?` (optional chaining puts a `.` last).
                    if _prev_ch == "?":
                        continue
                    # #1631: `f: (a: A) => B` right after `(` or `,` is a parameter's
                    # function-type annotation when the nearest unclosed bracket is a
                    # `(` (an open parameter list, e.g. inside an interface member's
                    # own signature). An object-literal arrow property also follows
                    # `,`, but its nearest unclosed bracket is `{`, so it is kept.
                    if _prev_ch in ("(", ","):
                        _container = "(" if _prev_ch == "(" else None
                        _q = _prev - 1
                        _depth = 0
                        _scan_floor = max(0, _prev - 4000)
                        while _container is None and _q >= _scan_floor:
                            _c = safe_code[_q]
                            if _c in ")]}":
                                _depth += 1
                            elif _c in "([{":
                                if _depth == 0:
                                    _container = _c
                                _depth -= 1
                            _q -= 1
                        if _container == "(":
                            continue

            next_match_start = (
                _js_match_start(matches[match_idx + 1], member_starts) if match_idx + 1 < len(matches) else len(code)
            )
            search_limit = min(next_match_start, start_idx + 2000)

            # #1335: set to the index right
            # after the signature's own terminator (`{`/`;`) -- bounds the
            # args-pattern search to the signature text, never the body. See
            # `_calculate_block_metrics`'s `args_search_text` docstring.
            args_sig_end: int | None = None
            # #2309: dart's bodyless `this.`/`super.`-forwarding constructor
            # branch sets this directly via `_count_top_level_args` instead --
            # see that branch below for why the `args` regex itself can't
            # safely be taught to accept this shape.
            args_count_override: int | None = None

            # #789: csharp's func_start regex (unlike every other C-family
            # language here) doesn't consume the parameter list or require
            # a terminator -- it stops matching right at the opening `(`,
            # deferring entirely to the generic brace search below. That
            # search alone has two gaps for csharp specifically: (1) a bare
            # top-level call statement with no enclosing brace at all (C#
            # 9+ top-level statements, e.g. `Environment.Exit(0);`) would
            # get whatever `{` the bounded window found downstream
            # (typically an unrelated later block) hallucinated as its
            # body, and (2) expression-bodied members
            # (`Square(int x) => x * x;`, idiomatic since C# 6) have no `{`
            # at all and were never counted as functions. Both are closed
            # here by finding the parameter list's own closing paren first,
            # then checking whether a `{`, an expression-bodied `=>`, or a
            # bare `;` comes first immediately after it -- a `;` before
            # either means this was never a real function signature.
            # Gated to csharp only; every other Mode-B language keeps the
            # exact original brace-only behavior.
            if lang_id == "csharp":
                params_end_idx = self._find_balanced_end(safe_code, match.end() - 1, "(", ")")
                search_limit = min(next_match_start, params_end_idx + 2000)
                depth_paren = 0
                depth_bracket = 0
                pos = params_end_idx
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "(":
                        depth_paren += 1
                    elif ch == ")":
                        depth_paren = max(0, depth_paren - 1)
                    elif ch == "[":
                        depth_bracket += 1
                    elif ch == "]":
                        depth_bracket = max(0, depth_bracket - 1)
                    elif depth_paren == 0 and depth_bracket == 0:
                        if ch == opener:
                            term_idx, term_kind = pos, "brace"
                            break
                        elif ch == ";":
                            term_idx, term_kind = pos, "semi"
                            break
                        elif ch == "=" and pos + 1 < search_limit and safe_code[pos + 1] == ">":
                            term_idx, term_kind = pos, "arrow"
                            break
                    pos += 1

                if term_kind == "semi":
                    if match.lastindex == 1:
                        end_idx = term_idx + 1
                    else:
                        continue  # a bare statement -- `;` arrived before any real terminator
                elif not term_kind:
                    continue  # neither a brace nor an arrow ever showed up in the window
                elif term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                else:
                    semi_after_arrow = safe_code.find(";", term_idx, search_limit)
                    if semi_after_arrow == -1:
                        continue
                    end_idx = semi_after_arrow + 1
            # #1266: Scala's idiomatic parenthesis-less/single-expression method
            # body (`def foo(x: Int): Int = x + 1`, no `{` at all -- extremely
            # common, not a rare style) was invisible here: the generic brace-only
            # path below drops any match whose window never finds a `{`, even
            # though `func_start` matched a completely real `def`. Mirrors #789's
            # csharp expression-bodied-member fix (same underlying shape, `=>`
            # there vs. bare `=` here), but Scala has no reliable terminator
            # (`;` is optional/rare) to bound the expression's end the way
            # csharp's trailing `;` does -- so a brace-less match's body is
            # bounded by the next `def`/`class`/etc. match instead. This
            # under-captures the odd case where a `{` inside the SAME
            # single-expression body belongs to a trailing block-argument lambda
            # (`xs.map { y => y + 1 }.sum`) rather than the def's own block --
            # that still gets recorded (just with a truncated body/line-range),
            # which is strictly better than the previous silent drop.
            elif lang_id == "scala":
                brace_idx = safe_code.find(opener, start_idx, search_limit)
                if brace_idx != -1:
                    end_idx = self._find_balanced_end(safe_code, brace_idx, opener, closer)
                else:
                    eq_match = re.search(r"(?<![=!<>])=(?!=|>)", safe_code[start_idx:search_limit])
                    if not eq_match:
                        continue
                    end_idx = next_match_start
            # #1319: rust's func_start regex (like csharp's above -- #789 --
            # also stops right at the parameter list's opening `(` via a
            # lookahead, without consuming it) never captured bodyless
            # trait-method signatures (`fn deserialize_any<V>(self, visitor:
            # V) -> Result<...>\nwhere\n    V: Visitor<'de>;` -- a trait
            # *requirement*, not a default impl, so it's legitimately
            # terminated by `;` instead of a `{...}` block). These are
            # common in trait definitions (serde's `Deserializer` trait
            # alone has dozens) and were silently dropped by the generic
            # brace-only path below, which treats "no `{` in the window" as
            # "not a real match". Mirrors csharp's arrow-vs-brace split, but
            # unlike csharp a bare `;` here is never a false match -- every
            # match `func_start` produces is a real `fn` declaration, never
            # a call or bare statement, since the regex requires the
            # literal `fn` keyword -- so both terminators are valid, not
            # just one.
            #
            # The naive "whichever of `{`/`;` comes first" scan (copied
            # verbatim from csharp) is wrong for rust specifically: array
            # types (`[u8; 32]`, `[T; N]`) put a `;` INSIDE `[...]`, often
            # in the very return type right before the real body's `{`
            # (`fn hash(&self) -> [u8; 32] { ... }`) -- a bracket-blind scan
            # would truncate a completely normal function at that `;`. Track
            # `[`/`]` depth and only treat `{`/`;` as the terminator at
            # depth 0.
            elif lang_id in ("rust", "zig", "solidity"):
                params_end_idx = self._find_balanced_end(safe_code, match.end(), "(", ")")
                search_limit = min(next_match_start, params_end_idx + 2000)
                depth = 0
                pos = params_end_idx
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "[":
                        depth += 1
                    elif ch == "]":
                        depth = max(0, depth - 1)
                    elif depth == 0 and (ch == opener or ch == ";"):
                        # #6432: a zig type brace in the result type is no body start; step over it
                        if ch == opener and lang_id == "zig" and _zig_opens_type_brace(safe_code, pos, params_end_idx):
                            pos = max(pos, self._find_balanced_end(safe_code, pos, opener, closer) - 1)
                        else:
                            term_idx, term_kind = pos, ("brace" if ch == opener else "semi")
                            break
                    pos += 1
                if term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                elif term_kind == "semi":
                    if lang_id == "solidity":
                        matched_text = match.group(0).strip()
                        if not matched_text.startswith("function"):
                            continue
                    end_idx = term_idx + 1
                else:
                    continue  # neither a body nor a bodyless `;` terminator ever showed up in the window
            elif lang_id == "kotlin":
                paren_idx = safe_code.find("(", match.end(), search_limit)
                brace_idx = safe_code.find(opener, match.end(), search_limit)
                if brace_idx != -1 and (paren_idx == -1 or brace_idx < paren_idx):
                    end_idx = self._find_balanced_end(safe_code, brace_idx, opener, closer)
                else:
                    if paren_idx == -1:
                        continue
                    params_end_idx = self._find_balanced_end(safe_code, paren_idx, "(", ")")
                    search_limit = min(next_match_start, params_end_idx + 2000)
                    depth_angle = 0
                    depth_paren = 0
                    pos = params_end_idx
                    term_idx, term_kind = -1, None
                    while pos < search_limit:
                        ch = safe_code[pos]
                        if ch == "<":
                            depth_angle += 1
                        elif ch == ">":
                            depth_angle = max(0, depth_angle - 1)
                        elif ch == "(":
                            depth_paren += 1
                        elif ch == ")":
                            depth_paren = max(0, depth_paren - 1)
                        elif depth_angle == 0 and depth_paren == 0:
                            if ch == opener:
                                term_idx, term_kind = pos, "brace"
                                break
                            elif (
                                ch == "="
                                and pos + 1 < search_limit
                                and safe_code[pos + 1] != "="
                                and safe_code[pos - 1] not in "=!<>"
                            ):
                                term_idx, term_kind = pos, "eq"
                                break
                            elif ch == closer:
                                term_idx, term_kind = pos, "none"  # #5632: enclosing body closes
                                break
                            elif ch == "\n":
                                # #5632: a bodyless declaration (`fun interface` member,
                                # interface / `abstract` / `expect` fun) ends with its
                                # signature; the walk used to run on to a LATER unit's `{`
                                # and borrow that body. A signature ends at a line end unless
                                # the next token continues it (`{`, `=`, `:` return type,
                                # `where`) or this line ended on `:` / `=` / `,`.
                                nxt = pos + 1
                                while nxt < search_limit and safe_code[nxt] in " \t\n":
                                    nxt += 1
                                prev = pos
                                while prev - 1 > params_end_idx and safe_code[prev - 1] in " \t":
                                    prev -= 1
                                if nxt >= search_limit or (
                                    safe_code[nxt] not in "{=:"
                                    and not safe_code.startswith("where", nxt)
                                    and safe_code[prev - 1] not in ":=,"
                                ):
                                    term_idx, term_kind = prev, "none"
                                    break
                        pos += 1
                    if term_kind == "brace":
                        end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                    elif term_kind == "eq":
                        end_idx = next_match_start
                    elif term_kind == "none":
                        end_idx = term_idx
                        decl = code[code.rfind("\n", 0, start_idx) + 1 : match.end()]
                        kotlin_bodyless = not _KOTLIN_EXTERNAL_MODIFIER.search(decl)
                    else:
                        end_idx = (
                            params_end_idx  # neither a body nor a bodyless `;` terminator ever showed up in the window
                        )
            # #1314 (follow-up): objc's func_start has two alternatives sharing one pattern --
            # group 1 is the `-`/`+`-prefixed method-selector form, group 2 is a plain C-style
            # prototype form. Group 1 is unambiguous: nothing but a real method signature can
            # ever start with a bare `-`/`+`, so a bodyless `@interface` declaration (`-
            # setupWindow;`, `+ newAnchor:(Anchor*)anAnchor;`) is exactly as safe to accept via a
            # bare `;` terminator as rust's bodyless trait methods were in #1319 -- and this shape
            # is the ENTIRE public surface of every objc header, not an edge case (confirmed via
            # language-crucible/data/objective-c/worldwideweb/HyperText.h: 38 of 38 real interface
            # methods were silently dropped here pre-fix, 0 recall on that file).
            elif lang_id == "objective-c" and match.group(1) is not None:
                pos = match.end()
                depth = 0
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth = max(0, depth - 1)
                    elif depth == 0 and ch in (opener, ";"):
                        term_idx, term_kind = pos, ("brace" if ch == opener else "semi")
                        break
                    pos += 1
                if term_kind == "semi":
                    # #5639: `- (void)m;` then a `{` body (a stray `;` after the header, doom-ios `setOn:`,
                    # prboom-plus `removeAllPathsFromQueue`) is a definition: a declaration is never followed by `{`.
                    nxt = term_idx + 1
                    while nxt < search_limit and safe_code[nxt].isspace():
                        nxt += 1
                    if nxt < search_limit and safe_code[nxt] == opener:
                        term_idx, term_kind = nxt, "brace"
                if term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                elif term_kind == "semi":
                    end_idx = term_idx + 1
                    # #10706: a declaration runs no code, so a send lands on the `@implementation`'s body in the
                    # .m, never on the header's line (#3757's `signature`, as java's `java_bodyless`)
                    objc_bodyless = True
                else:
                    continue  # neither a body nor a bodyless `;` terminator ever showed up in the window
                args_sig_end = term_idx + 1
            # #1336: group 2 (plain C-style prototypes, e.g. `extern void
            # write_rtf_header(NXStream* rtfStream);`) does NOT get group 1's bodyless-`;`
            # treatment -- unlike group 1's method form, a prototype has no function body to
            # score at all (no executable logic, nothing for `branch`/`io`/etc. to fire inside),
            # so it's out of scope for `func_start` entirely rather than a recall gap to close.
            # The generic brace-only fallback below (the final `else`) used to "accept" these
            # anyway whenever some unrelated `{` happened to appear later in its bounded search
            # window -- typically a nearby `@interface` block's own ivar-list braces -- and
            # silently attribute that block's whole span as the prototype's "body" (the actual
            # #1336 bug: a real prototype found *only* by accident, with a bogus body/LOC).
            # Fixed by explicitly detecting the bodyless-`;` case here and rejecting it outright,
            # rather than falling through to the blind forward `{` search. A real function
            # definition (`static inline void c_style_func(int a, float b) { ... }`) is
            # unaffected: its own `{` always arrives before any `;`, so it still reaches the
            # `brace` branch below unchanged. The regex itself (language_standards.py) now also
            # carries a "not a function" keyword shield mirroring `branch`'s own control-flow
            # keyword set, so a bare call/return statement (`return foo(x);`) -- which could
            # already match this alternative's lenient (type-token)+ loop -- can no longer reach
            # this branch at all; every match landing here is a real declaration or definition.
            elif lang_id == "objective-c" and match.group(2) is not None:
                pos = match.end()
                depth = 0
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth = max(0, depth - 1)
                    elif depth == 0 and ch in (opener, ";"):
                        term_idx, term_kind = pos, ("brace" if ch == opener else "semi")
                        break
                    pos += 1
                if term_kind != "brace":
                    continue  # a bodyless prototype (or neither terminator in the window) -- out of func_start's scope
                end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                args_sig_end = term_idx + 1
            elif lang_id == "dart":
                # #2341: func_start's match spans any leading `@annotation(...)` prefix
                # and the return-type prefix, so `start_idx` can sit on an annotation
                # whose own `(...)` (`@Deprecated('a' 'b',)` -- multi-line, with a
                # top-level comma) is then the FIRST paren the args counter finds,
                # poisoning the count. The real signature begins at the name capture;
                # every args-span computation below anchors there instead of start_idx.
                dart_name_start = match.start(match.lastindex) if match.lastindex else start_idx
                pos = match.end()
                has_parens = False
                while pos < next_match_start and pos < len(safe_code):
                    ch = safe_code[pos]
                    if ch == "(":
                        has_parens = True
                        break
                    elif ch in "{;=":
                        break
                    pos += 1

                if has_parens:
                    params_end_idx = self._find_balanced_end(safe_code, match.end(), "(", ")")
                    search_limit = min(next_match_start, params_end_idx + 2000)
                else:
                    params_end_idx = match.end()

                # #1624: Invocation Shield for closure arguments.
                # A regular parameter list tracks only parens `()` and ignores `{}`. However, a call whose
                # argument is a closure (e.g. `setState(() { ... });`) will have a `{` inside its parens.
                # Since the parameter list scan is brace-blind, it walks through the entire closure body
                # and stops at the final `)`, treating the trailing `;` as a bodyless function terminator.
                # We identify closure arguments by checking if any `{` at depth 1 (directly inside the
                # outer parens) is immediately preceded by a `)` (the closure's own parameter list closing).
                # A `{` preceded by `(` or `,` is a legitimate named-parameter block, not a closure.
                def _dart_is_closure_invocation(
                    scan_start: int,
                    scan_end: int,
                    *,
                    safe_code: str = safe_code,
                ) -> bool:
                    pos = scan_start
                    # Shield against getters without parens: if we hit a body/arrow before any paren,
                    # the first paren we eventually find isn't a parameter list.
                    while pos < scan_end:
                        ch = safe_code[pos]
                        if ch == "(":
                            break
                        if ch in "{;=":
                            return False
                        pos += 1

                    depth = 0
                    while pos < scan_end:
                        ch = safe_code[pos]
                        if ch == "(":
                            depth += 1
                        elif ch == ")":
                            depth = max(0, depth - 1)
                        elif ch == "{" and depth == 1:
                            back_pos = pos - 1
                            steps = 0
                            while back_pos >= scan_start and steps < 200:
                                b_ch = safe_code[back_pos]
                                if b_ch not in " \t\n\r":
                                    if b_ch == ")":
                                        return True
                                    break
                                back_pos -= 1
                                steps += 1
                        pos += 1
                    return False

                if _dart_is_closure_invocation(match.end(), params_end_idx):
                    continue
                # #1493: the generic `search_limit = start_idx + 2000` gives most real
                # functions (short/medium param lists) hundreds to ~2000 chars of
                # terminator-hunt room past `params_end_idx` -- flooring the terminator
                # scan's own budget at a small flat constant (tried +200 first) broke
                # real cases that relied on that existing slack and dropped
                # found_functions BELOW the pre-fix baseline. Only the pathological case
                # -- a param list itself long enough that `params_end_idx` overruns
                # `start_idx + 2000` -- needs extra room; `max(...)` keeps every other
                # match byte-for-byte at the original generic bound and only widens
                # for the specific case #1493 reported, instead of loosening the window
                # file-wide (which was independently found to add spurious "extra"
                # matches in unrelated files when tried as a flat `params_end_idx + 2000`).
                dart_search_limit = min(next_match_start, max(search_limit, params_end_idx + 200))

                def _dart_scan_terminator(
                    scan_start: int,
                    stop_chars: str,
                    *,
                    safe_code: str = safe_code,
                    search_limit: int = dart_search_limit,
                ) -> tuple[int, str | None]:
                    """Paren/bracket/angle-depth-aware scan for the next top-level char
                    in `stop_chars` starting at `scan_start`. `stop_chars` differs by
                    caller: the params-end scan stops at a top-level `,` too (Bug 4:
                    a bare list-element call has one right after its own `)`), but the
                    initializer-list scan below must NOT -- a colon-initializer list
                    (`Ctor(...) : a = b, assert(c);`) legitimately has multiple
                    comma-separated initializers at depth 0, which aren't list-element
                    commas at all; stopping on the first one there would wrongly reject
                    every constructor with more than one initializer. `safe_code`/
                    `search_limit` are bound as defaults (not closed over) since both
                    are per-iteration loop variables -- ruff's B023 flags a nested
                    function reading a loop variable by closure as a late-binding
                    footgun even though this one is only ever called synchronously
                    within the same iteration; binding at def-time is the standard fix
                    and is clearer regardless of whether the footgun could fire here."""
                    depth_paren = depth_bracket = depth_angle = 0
                    pos = scan_start
                    while pos < search_limit:
                        ch = safe_code[pos]
                        if ch == "(":
                            depth_paren += 1
                        elif ch == ")":
                            depth_paren = max(0, depth_paren - 1)
                        elif ch == "[":
                            depth_bracket += 1
                        elif ch == "]":
                            depth_bracket = max(0, depth_bracket - 1)
                        elif ch == "<":
                            # #2308 item 3: a bare `<` is ambiguous between a generic's
                            # open bracket (`SomeType<int>`, always attached directly to
                            # the preceding identifier with no space) and a numeric
                            # less-than comparison (`order < double.infinity`, always
                            # space-separated in idiomatic/dart-formatted code, and common
                            # inside a constructor's colon-initializer-list `assert(...)`
                            # clauses). Treating every `<` as a generic-open regardless of
                            # context poisons `depth_angle` on a bare comparison (its `>`,
                            # if any, is usually on a DIFFERENT operand and never closes
                            # it), permanently blocking the depth-0 check below from ever
                            # being true again -- silently dropping the real `;`/`{`
                            # terminator for the rest of the scan (confirmed via
                            # `OrdinalSortKey`'s `assert(order > ...), assert(order <
                            # double.infinity);` initializer list, language-crucible/data/
                            # dart/flutter/semantics.dart:7027). Only count it as a
                            # generic-open when directly attached to an identifier/`]`/`>`
                            # (no space), matching how Dart generics are actually written.
                            if pos > 0 and (safe_code[pos - 1].isalnum() or safe_code[pos - 1] in "_]>"):
                                depth_angle += 1
                        elif ch == ">":
                            depth_angle = max(0, depth_angle - 1)
                        elif depth_paren == 0 and depth_bracket == 0 and depth_angle == 0:
                            if ch == "=":
                                if "=" in stop_chars and pos + 1 < search_limit and safe_code[pos + 1] == ">":
                                    return pos, "arrow"
                                # a lone "=" (not "=>") is never itself a terminator --
                                # skip it rather than falling into the dict lookup below,
                                # which has no entry for it.
                            elif ch in stop_chars:
                                return pos, {opener: "brace", ";": "semi", ":": "colon", ",": "comma"}[ch]
                        pos += 1
                    return -1, None

                term_idx, term_kind = _dart_scan_terminator(params_end_idx, opener + ";=:,")

                # #2309: bounds the `args` regex's search to just the signature
                # (through the first real terminator char), the same
                # `args_sig_end`/`args_search_text` mechanism objc/c/cpp already use
                # (see `_calculate_block_metrics`'s own docstring). Dart never set
                # this before, so `args_search_text` stayed None and the `args`
                # pattern's `.search()` ran unbounded over the WHOLE block including
                # the body -- harmless while its terminator lookahead excluded `;`
                # (a body's own call-statement terminator), but once `;` was added
                # to support bodyless `this.`/`super.`-forwarding constructors
                # (`_DeleteTextAction(this.state, ...);`,
                # flutter/editable_text.dart:6353), an unbounded search on any
                # PAREN-LESS declaration (a getter like `Rect get bounds { ... }`,
                # flutter/editable_text.dart:6241, whose own signature has no `(...)`
                # to match at all) fell through into the body and wrongly borrowed
                # the first inner call statement's own args instead (`bounds`
                # measured 1, borrowed from `box.getTransformTo(null);` deep in its
                # body -- confirmed real via direct regex probe, not hypothetical).
                if term_kind == "comma":
                    continue  # Bug 4: list-element bare call
                if term_kind == "colon":
                    # Constructor initializer list (`Ctor(...) : a = b, assert(c);`).
                    # Commas here separate initializers, not list elements -- keep
                    # scanning past the whole list (excluding "," from stop_chars, so
                    # they're skipped rather than mistaken for Bug 4's terminator) for
                    # the real terminator: either a bodyless `;` or a body-bearing `{`.
                    # `:` was already one of `args`'s accepted terminators before
                    # #2309, so bounding right past it (not the whole initializer
                    # list) is enough either way.
                    args_sig_end = term_idx + 1
                    colon_term_idx, colon_term_kind = _dart_scan_terminator(
                        term_idx + 1, opener + ";", search_limit=len(safe_code)
                    )
                    if colon_term_kind == "brace":
                        end_idx = self._find_balanced_end(safe_code, colon_term_idx, opener, closer)
                    elif colon_term_kind == "semi":
                        end_idx = colon_term_idx + 1
                    else:
                        continue
                elif term_kind == "semi":
                    end_idx = term_idx + 1  # Bug 2: bodyless constructor
                    if not has_parens:
                        # A bodyless, paren-less `;`-terminated declaration -- an abstract
                        # getter (`Offset get pan;`), `external Type name;` -- has no
                        # parameter list. `_count_top_level_args` on the bare name text
                        # ("Offset get pan") finds no `(` to unwrap and returns 1 (the whole
                        # string as one segment), a phantom argument against tree-sitter's
                        # correct 0 (the bulk of the small `dart/function/args/agree[none]`
                        # mismatches -- Flutter's `PointerEvent` getters). #2309-followup.
                        args_count_override = 0
                    else:
                        # #2309: count the real parameter list directly instead of
                        # relying on the `args` regex here -- that regex must never
                        # accept a bare `;` terminator (it's `.search()`ed over the
                        # whole block for dart, so accepting `;` would just as
                        # readily match a real call statement inside some OTHER
                        # zero-paren declaration's body; see language_standards.py's
                        # own comment on this same issue for the confirmed false
                        # positive). `_count_top_level_args` on the signature text
                        # already known-good (func_start + `_find_balanced_end`
                        # already validated real, balanced parens to get here) has
                        # no such ambiguity.
                        args_count_override = self._count_top_level_args(
                            safe_code[dart_name_start:params_end_idx], treat_as_body=False
                        )
                elif term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                    args_sig_end = term_idx + 1
                elif term_kind == "arrow":
                    # #2462: `dart_search_limit` is capped at `next_match_start`,
                    # which for a MULTI-line arrow body can be a phantom
                    # func_start match on one of the body's own continuation
                    # lines -- landing before the real terminating `;` and
                    # dropping this whole real method. A dart arrow expression
                    # body cannot contain a named declaration, so scan past any
                    # such phantom to the first genuine top-level `;`, tracking
                    # (), [], {} and generic <> depth. Bounded to keep a
                    # pathological unterminated body from scanning the whole file.
                    semi_after_arrow = -1
                    _dp = _db = _dbr = _dang = 0
                    _cap = min(len(safe_code), term_idx + 8000)
                    _p = term_idx + 2
                    while _p < _cap:
                        _c = safe_code[_p]
                        if _c == "(":
                            _dp += 1
                        elif _c == ")":
                            _dp = max(0, _dp - 1)
                        elif _c == "[":
                            _dbr += 1
                        elif _c == "]":
                            _dbr = max(0, _dbr - 1)
                        elif _c == "{":
                            _db += 1
                        elif _c == "}":
                            _db = max(0, _db - 1)
                        elif _c == "<" and _p > 0 and (safe_code[_p - 1].isalnum() or safe_code[_p - 1] in "_]>"):
                            _dang += 1
                        elif _c == ">":
                            _dang = max(0, _dang - 1)
                        elif _c == ";" and _dp == 0 and _db == 0 and _dbr == 0 and _dang == 0:
                            semi_after_arrow = _p
                            break
                        _p += 1
                    if semi_after_arrow == -1:
                        continue
                    end_idx = semi_after_arrow + 1
                    dart_arrow_body_end = end_idx
                    args_sig_end = min(term_idx + 2, end_idx)  # +2: past the full "=>"
                else:
                    continue
            elif lang_id in ("typescript", "javascript"):
                # #1629: brace-less, expression-bodied arrows (`const swap = (x) =>
                # x + 1`, fp-ts's curried chains) have no `{` at all, so the generic
                # brace search below dropped them. Scan forward for whichever comes
                # first at bracket depth 0: a `{` body, an arrow `=>` body, or a `;`.
                #
                # A match sitting in expression
                # position (preceding non-whitespace char is `>`/`)`) is a
                # type or value that follows an `=>`, a closing `)` or a generic's
                # `>` -- a return type or an arrow body, never a declaration name.
                # fp-ts's curried signatures put a bare type parameter right after
                # an `=>` (`... => M`); without this check
                # foldMap reports a phantom `M`. We removed `,` from this check
                # because object literal properties are preceded by `,`.
                # Only spaces/tabs are skipped: the check never crosses a newline.
                name_start = match.start(match.lastindex) if match.lastindex else match.start()
                while name_start < match.end() and safe_code[name_start] in " \t\r\n":
                    name_start += 1
                if name_start > 0:
                    p = name_start - 1
                    while p >= 0 and safe_code[p] in " \t":
                        p -= 1
                    # #10124: a keyword method was placed by its class body; `@log() if(a) {` has `)` before it
                    name_end = match.end(match.lastindex or 0)
                    if p >= 0 and safe_code[p] in ">)" and name_end not in keyword_params and member_start is None:
                        continue
                depth_paren = depth_bracket = depth_angle = 0
                # Start right after the match: every TS/JS func_start branch ends at
                # the name (lookahead-only terminator) except the assignment branch,
                # which also consumes a `: Type` annotation, so a `=>` inside that
                # annotation is never mistaken for the body's arrow.
                pos = match.end()
                saw_assignment = False
                saw_colon = False
                term_idx = -1
                term_kind = None
                return_from = (
                    _ts_return_type_start(member_safe, match.end(match.lastindex or 0))
                    if lang_id == "typescript"
                    else None
                )
                while pos < search_limit:
                    ch = safe_code[pos]
                    if return_from is not None and pos >= return_from and safe_code.startswith("=>", pos):
                        pos += 2  # #10124: a function type in the return annotation, at any depth
                        continue
                    if ch == "(":
                        depth_paren += 1
                    elif ch == ")":
                        depth_paren = max(0, depth_paren - 1)
                    elif ch == "[":
                        depth_bracket += 1
                    elif ch == "]":
                        depth_bracket = max(0, depth_bracket - 1)
                    elif ch == "<":
                        depth_angle += 1
                    elif ch == ">":
                        depth_angle = max(0, depth_angle - 1)
                    elif depth_paren == 0 and depth_bracket == 0 and depth_angle == 0:
                        if ch == opener:
                            p_before = pos - 1
                            while p_before >= 0 and safe_code[p_before] in " \t\n\r":
                                p_before -= 1
                            if p_before >= 0 and (
                                safe_code[p_before] in "&|:?="
                                or (return_from is not None and safe_code.startswith("=>", p_before - 1))
                            ):
                                pos = self._find_balanced_end(safe_code, pos, opener, closer) - 1
                                continue
                            term_idx = pos
                            term_kind = "brace"
                            break
                        elif ch == "=" and safe_code[pos + 1 : pos + 2] != ">":
                            # a lone `=` is an assignment; `==`, `===`, `!=`, `<=`,
                            # `>=` are comparisons and leave the flag alone
                            prev_ch = safe_code[pos - 1] if pos > 0 else ""
                            if safe_code[pos + 1 : pos + 2] != "=" and prev_ch not in ("=", "!", "<", ">"):
                                saw_assignment = True
                        elif ch == "=":
                            # `=>` at depth 0
                            if saw_assignment or saw_colon:
                                if saw_colon and not saw_assignment:
                                    p_idx = start_idx - 1
                                    d_paren = d_bracket = d_angle = d_brace = 0
                                    outer_container = None
                                    # #2464: an opener only names the enclosing
                                    # container when EVERY other bracket depth is
                                    # also zero -- a bare `<` comparison inside a
                                    # preceding sibling's arrow body (`if (i <
                                    # n)`) was previously mistaken for an
                                    # enclosing generic (`d_angle`/`d_paren`
                                    # weren't cross-checked), wrongly classifying
                                    # a real object-literal method (`return:
                                    # async () => {`) as a parameter-list type
                                    # annotation and dropping it.
                                    while p_idx >= 0:
                                        c_ch = safe_code[p_idx]
                                        if c_ch == "}":
                                            d_brace += 1
                                        elif c_ch == ")":
                                            d_paren += 1
                                        elif c_ch == "]":
                                            d_bracket += 1
                                        elif c_ch == ">":
                                            if p_idx + 1 < len(safe_code) and safe_code[p_idx + 1] == "=":
                                                p_idx -= 1
                                                continue
                                            if p_idx > 0 and safe_code[p_idx - 1] in ("=", "-"):
                                                p_idx -= 1
                                                continue
                                            d_angle += 1
                                        elif c_ch in "{([<":
                                            if c_ch == "<":
                                                if p_idx + 1 < len(safe_code) and safe_code[p_idx + 1] == "=":
                                                    p_idx -= 1
                                                    continue
                                                if p_idx > 0 and safe_code[p_idx - 1] == "<":
                                                    p_idx -= 2
                                                    continue
                                            own = {"{": d_brace, "(": d_paren, "[": d_bracket, "<": d_angle}[c_ch]
                                            if own > 0:
                                                if c_ch == "{":
                                                    d_brace -= 1
                                                elif c_ch == "(":
                                                    d_paren -= 1
                                                elif c_ch == "[":
                                                    d_bracket -= 1
                                                else:
                                                    d_angle -= 1
                                            elif d_brace == d_paren == d_bracket == d_angle == 0:
                                                outer_container = c_ch
                                                break
                                            # else: a stray unmatched opener while
                                            # still nested elsewhere -- brace-blind
                                            # noise (a `<` comparison), skip it.
                                        p_idx -= 1
                                    if outer_container in ("(", "<", "["):
                                        break  # it's a type annotation inside a parameter list or generic
                                term_idx = pos
                                term_kind = "arrow"
                                break
                            else:
                                # A depth-0 `=>` with no `=` or `:` before it: the
                                # matched word opens an arrow expression rather than
                                # naming one. `async () => {` passed as a call
                                # argument or returned from a curried arrow has
                                # func_start capture the `async` modifier as a name,
                                # and there is no real name to report.
                                term_kind = "anonymous_arrow"
                                break
                        elif ch == ":":
                            saw_colon = True
                        elif ch == ";":
                            term_idx = pos
                            term_kind = "semi"
                            break  # bodyless prototype
                    pos += 1

                if term_kind == "anonymous_arrow":
                    continue

                # a `;` (or no terminator at all, #2278) before any body: a signature
                ts_bodyless = term_kind not in ("brace", "arrow")
                if term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                elif term_kind == "arrow":
                    # #10128: an anonymous `async () =>` match inside this body is not a declaration, so
                    # it must not end the body; the next real match bounds it
                    arrow_limit = next_match_start
                    nxt = match_idx + 1
                    while nxt < len(matches) and matches[nxt].group(matches[nxt].lastindex or 0).strip() == "async":
                        nxt += 1
                        arrow_limit = _js_match_start(matches[nxt], member_starts) if nxt < len(matches) else len(code)
                    end_idx = self._ts_js_arrow_body_end(safe_code, term_idx + 2, arrow_limit, opener, closer)
                elif term_kind == "semi":
                    end_idx = term_idx + 1
                else:
                    # BUG FIX (issue #2278): a real signature (a TS overload
                    # like `createInstance<T>(...): T;`, or `pipeable`'s
                    # bodyless intersection-type overloads) always has a
                    # genuine parameter list -- `(` -- immediately after the
                    # name (skipping an optional `<generic>` block), so give
                    # it a real function_data row bounded by the next match
                    # rather than silently dropping it. A colon/assignment-
                    # style phantom (a parameter's own function-type
                    # annotation, `Component: (p: Props) => any,`; a
                    # type-annotated variable declaration, `const task:
                    # Task = ...`) never has that immediate `(` -- it was
                    # already being correctly dropped before this fix, and
                    # must keep being dropped, or every such phantom in a
                    # Flow-typed file (which this branch's search window
                    # will happily scan straight past, since none of them
                    # were ever the real terminator this scan was looking
                    # for) gets misattributed a bogus, wrong-spanned
                    # function_data row instead of correctly finding
                    # nothing. Confirmed via the real-world javascript
                    # corpus: react/ReactFlightServer.js's `Component`/
                    # `Task`/`callback`/`getAsyncIterator` (all real Flow
                    # type-level fields, not functions) regressed into
                    # phantom matches without this guard.
                    p_sig = match.end()
                    while p_sig < search_limit and safe_code[p_sig] in " \t\n":
                        p_sig += 1
                    if p_sig < search_limit and safe_code[p_sig] == "<":
                        depth_generic = 0
                        while p_sig < search_limit:
                            if safe_code[p_sig] == "<":
                                depth_generic += 1
                            elif safe_code[p_sig] == ">":
                                depth_generic -= 1
                                if depth_generic == 0:
                                    p_sig += 1
                                    break
                            p_sig += 1
                        while p_sig < search_limit and safe_code[p_sig] in " \t\n":
                            p_sig += 1
                    # A second, independent phantom shape the immediate-parenlist
                    # guard above does NOT catch: `async () => { ... }` returned
                    # from a curried arrow function (fp-ts's `tryCatch =
                    # <E, A>(...) => async () => { ... }`) has func_start's
                    # modifier-prefixed branch mistake the bare `async` MODIFIER
                    # keyword for the method's own NAME, since nothing here
                    # (an anonymous returned closure, no real name at all)
                    # follows it -- and `async` genuinely IS followed
                    # immediately by a real `(...)`, so it passes the guard
                    # above too. This exact match already existed on main
                    # (regex unchanged by this fix) but was harmless there
                    # since it always hit this same "no terminator found"
                    # path and got silently dropped; now that this path gives
                    # matches a real home, it must not do so for a captured
                    # name that's actually one of TS/JS's own reserved
                    # modifier keywords -- none of which can ever legitimately
                    # be a real function/method's own bare name in this
                    # position. Confirmed real via fp-ts/TaskEither.ts:251.
                    captured_name = (match.group(match.lastindex) if match.lastindex else match.group(0)).strip()
                    if (
                        p_sig < search_limit
                        and safe_code[p_sig] == "("
                        and captured_name not in _TS_JS_RESERVED_MODIFIER_KEYWORDS
                    ):
                        end_idx = next_match_start
                    else:
                        continue
            # #1609: perl's bodyless forward declarations (e.g. `sub GetASCII($);`)
            # are not real function definitions and should not have a block/body
            # attributed to them. Because func_start correctly only matches line-anchored
            # sub/method declarations, any match that sees a `;` terminator before its
            # real `{` body is a forward declaration. This mirrors objc-group-2's (#1336)
            # bodyless-prototype rejection. Note that Perl prototypes can contain a semicolon
            # (e.g., `sub Options($$;@)`), so we MUST track paren depth to avoid
            # confusing a prototype's internal semicolon with a top-level statement terminator.
            elif lang_id == "perl":
                pos = match.end()
                depth_paren = 0
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "(":
                        depth_paren += 1
                    elif ch == ")":
                        depth_paren = max(0, depth_paren - 1)
                    elif depth_paren == 0 and ch in (opener, ";"):
                        term_idx, term_kind = pos, ("brace" if ch == opener else "semi")
                        break
                    pos += 1
                if term_kind != "brace":
                    continue  # bodyless forward declaration (or neither terminator in the window)
                end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
            # #2089: java's func_start regex (like csharp/rust above -- #789/#1319 --
            # also stops right at the parameter list's opening `(` via a lookahead,
            # without consuming it) matches a bodyless abstract/interface method
            # declaration fine (its own lookahead explicitly allows a `;` terminator,
            # `(?:throws...)?[{;]`), but the generic brace-only fallback below silently
            # discards every one of them: the search window is bounded by the *next*
            # func_start match, and since a bodyless declaration has no `{` anywhere in
            # its own window, `brace_idx` never gets set and the match is dropped.
            # Abstract methods and interface method signatures are one of the most
            # common shapes in idiomatic Java, not a rare edge case -- unlike perl's
            # #1609 bodyless *forward declarations* (deliberately discarded, since
            # those aren't real callable members), a java `;`-terminated method IS a
            # real, callable member (mirrors rust's #1319 trait-method fix). Track
            # `<...>` depth (a `throws` clause can carry a generic bound,
            # `throws Foo<Bar>`) and `[...]` depth (legacy `int foo()[]`-style
            # array-return-type suffixes) so neither position is mistaken for the
            # real top-level terminator.
            elif lang_id == "java":
                params_end_idx = self._find_balanced_end(safe_code, match.end() - 1, "(", ")")
                search_limit = min(next_match_start, params_end_idx + 2000)
                depth_angle = 0
                depth_bracket = 0
                pos = params_end_idx
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "<":
                        depth_angle += 1
                    elif ch == ">":
                        depth_angle = max(0, depth_angle - 1)
                    elif ch == "[":
                        depth_bracket += 1
                    elif ch == "]":
                        depth_bracket = max(0, depth_bracket - 1)
                    elif depth_angle == 0 and depth_bracket == 0:
                        if ch == opener:
                            term_idx, term_kind = pos, "brace"
                            break
                        elif ch == ";":
                            term_idx, term_kind = pos, "semi"
                            break
                    pos += 1
                if term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                elif term_kind == "semi":
                    end_idx = term_idx + 1
                    # #3836: an interface or `abstract` method runs no code, so no
                    # call lands on it (#3757's `signature`). A `native` method has
                    # no java body either, but it does run: it stays a target.
                    decl = code[code.rfind("\n", 0, start_idx) + 1 : match.end()]
                    java_bodyless = not _JAVA_NATIVE_MODIFIER.search(decl)
                else:
                    continue  # neither a body nor a bodyless `;` terminator ever showed up in the window
            # #1756: Go allows BODYLESS function declarations -- assembly-backed
            # functions and `//go:linkname` targets (`func memmove(to, from
            # unsafe.Pointer, n uintptr)`). func_start matches their signatures, but
            # the generic brace-only fallback below dropped every one whose window held
            # no `{`, and -- worse -- handed the rest the NEXT declaration's `{...}`
            # (a later func, a `type T struct {`, a composite literal) as a borrowed
            # body. func_start consumes the parameter list's own `(`, so the params are
            # closed first, then the result type is walked to the real terminator:
            #   - a `{` at depth 0 is the body -- unless it directly follows the
            #     `struct`/`interface` keyword, in which case it opens a type literal
            #     in the result type (`func f() struct{ a int } {`) and is tracked;
            #   - a `;` or a NEWLINE at depth 0 ends a bodyless declaration: Go's
            #     automatic semicolon insertion ends the signature at its line end,
            #     and a real body's `{` must sit on that same line for the same
            #     reason. Newlines inside `(...)`/`[...]`/type-literal braces are
            #     ignored (multi-line result lists, multi-line struct/interface types).
            # Channel types (`<-chan T`, `chan<- int`) contain no tracked character,
            # so they pass through as plain result-type text. The walk is bounded by
            # the same next-match/+2000 window as the sibling branches.
            elif lang_id == "go":
                params_end_idx = self._find_balanced_end(safe_code, match.end() - 1, "(", ")")
                search_limit = min(next_match_start, params_end_idx + 2000)
                depth_paren = depth_bracket = depth_type_brace = 0
                pos = params_end_idx
                term_idx, term_kind = -1, None
                while pos < search_limit:
                    ch = safe_code[pos]
                    if ch == "(":
                        depth_paren += 1
                    elif ch == ")":
                        depth_paren = max(0, depth_paren - 1)
                    elif ch == "[":
                        depth_bracket += 1
                    elif ch == "]":
                        depth_bracket = max(0, depth_bracket - 1)
                    elif ch == opener:
                        if depth_paren or depth_bracket or depth_type_brace:
                            depth_type_brace += 1
                        else:
                            # Bounded look-back for the keyword owning this `{`.
                            kw_end = pos
                            while kw_end > params_end_idx and pos - kw_end < 64 and safe_code[kw_end - 1] in " \t":
                                kw_end -= 1
                            kw_start = kw_end
                            while (
                                kw_start > params_end_idx
                                and kw_end - kw_start < 16
                                and (safe_code[kw_start - 1].isalnum() or safe_code[kw_start - 1] == "_")
                            ):
                                kw_start -= 1
                            if safe_code[kw_start:kw_end] in ("struct", "interface"):
                                depth_type_brace += 1
                            else:
                                term_idx, term_kind = pos, "brace"
                                break
                    elif ch == closer:
                        depth_type_brace = max(0, depth_type_brace - 1)
                    elif depth_paren == 0 and depth_bracket == 0 and depth_type_brace == 0 and ch in ";\n":
                        term_idx, term_kind = pos, "semi"
                        break
                    pos += 1
                if term_kind == "brace":
                    end_idx = self._find_balanced_end(safe_code, term_idx, opener, closer)
                elif term_kind == "semi":
                    # The span covers the declaration only: through an explicit `;`,
                    # or up to (not including) the newline that implies one.
                    end_idx = term_idx + 1 if safe_code[term_idx] == ";" else term_idx
                elif (
                    search_limit == len(safe_code) and depth_paren == 0 and depth_bracket == 0 and depth_type_brace == 0
                ):
                    end_idx = search_limit  # bodyless declaration on the file's last, unterminated line
                else:
                    continue  # unbalanced signature -- no terminator anywhere in the window
            # #2763: a tcl `proc` has TWO brace groups, not one -- the PARAMETER
            # LIST (`proc name {a b}`) and then the body (`{ ... }`). The generic
            # fallback below starts its brace search at `start_idx`, so for tcl it
            # always found the parameter list and `_find_balanced_end` closed one
            # character later: every tcl function in every scan recorded `loc` 1,
            # `complexity` 0 and `struct_branch` 0 (measured: 13/13 functions in
            # keyword-rosetta/data/tcl, 376/376 in language-crucible/data/tcl).
            # `func_start` has already consumed the parameter group via its
            # optional `(?:[ \t\n]+\{...\})?` arm, so `match.end()` is the correct
            # body anchor, and its trailing lookahead `(?=[ \t\n]*\{|[ \t\n]|$)`
            # guarantees the next non-space character is either the body brace or
            # nothing. If that optional arm did NOT match (a parameter list nested
            # deeper than the arm's four levels, or split by a `\`-continuation,
            # neither of which `[ \t\n]` spans), `match.end()` sits right after the
            # name and the search degrades to exactly the old behavior rather than
            # overshooting.
            #
            # DELIBERATELY GATED TO TCL, not applied to the generic `else`. The
            # blanket form of this change ("search from `match.end()` for every
            # Mode B language") was measured first and is catastrophic: every
            # other language reaching the generic fallback either consumes its own
            # body `{` inside `func_start` or stops before the parameter list, so
            # moving the anchor skips the real body and grabs the NEXT
            # declaration's brace. Divergent matches (first `{` from `start_idx`
            # != first `{` from `match.end()`) across both corpora: c 1756/1756,
            # cpp 1247/1247, scheme 96/96 (whose opener is `(`), powershell 10,
            # groovy 11 -- against apex/css/html/php/swift 0. tcl is the only
            # language in this fallback whose `func_start` consumes a
            # non-body brace group, so it is the only one the anchor may move for.
            # #6432: a swift parameter default can be a closure (`cb: () -> Void = {}`): the body
            # brace is the first one after the balanced parameter list. func_start stops before the `(`.
            elif lang_id == "swift":
                params_end_idx = self._find_balanced_end(safe_code, match.end(), "(", ")")
                brace_idx = safe_code.find(opener, params_end_idx, search_limit)
                if brace_idx == -1:
                    brace_idx = safe_code.find(opener, start_idx, search_limit)
                    if brace_idx == -1:
                        continue
                end_idx = self._find_balanced_end(safe_code, brace_idx, opener, closer)
            elif lang_id == "tcl":
                brace_idx = safe_code.find(opener, match.end(), search_limit)
                if brace_idx == -1:
                    # A tcl body does not have to be a brace group at all -- it is
                    # just another word, and `proc faultsim_test_proc {testrc
                    # testresult testnfail} $O(-test)` (sqlite/malloc_common.tcl:347)
                    # passes a VARIABLE as the body. There is no brace after the
                    # parameter list, so anchoring at `match.end()` finds nothing and
                    # a bare `continue` here would DROP a real declaration the old
                    # code kept (as a loc-1 row built from the parameter group).
                    # Falling back to the old anchor keeps that row byte-identical,
                    # which makes this fix a strict superset of the previous
                    # behaviour: every tcl proc either gets a correct body span or
                    # exactly what it had before, and the function COUNT never moves.
                    brace_idx = safe_code.find(opener, start_idx, search_limit)
                    if brace_idx == -1:
                        continue
                end_idx = self._find_balanced_end(safe_code, brace_idx, opener, closer)
            elif lang_id == "r":
                # #10705: `f <- function(x) x` has no brace: the body is one expression to the end of its line.
                r_span = _r_function_span(safe_code, match.end() - 1, self, match.start())
                if r_span is None:
                    continue
                end_idx, args_sig_end = r_span
            else:
                brace_idx = safe_code.find(opener, start_idx, search_limit)
                if brace_idx == -1:
                    continue
                # #5630: a cpp constructor whose initializer list holds a flat brace-init (`hiddenTags({"a"})`,
                # `ids{1, 2}`) is matched through to its body brace; the first `{` from the start is the
                # brace-init, which would end the unit three lines in.
                if lang_id == "cpp" and brace_idx < match.end() - 1 and safe_code[match.end() - 1] == opener:
                    brace_idx = match.end() - 1
                end_idx = self._find_balanced_end(safe_code, brace_idx, opener, closer)
                # #1836: cpp shares c's Mode-B fallback here but was left out of this
                # bound, so args_sig_end stayed None and args_search_text fell back to
                # the FULL block (signature + body) for cpp only. An empty-parameter-list
                # signature (`void foo()`) doesn't satisfy the strict `args` regex, so the
                # unbounded search kept scanning into the body and hallucinated an argument
                # count off the first internal call statement's own parens instead
                # (`godot/editor_node.cpp::EditorNode::save_before_run`: real 0 args,
                # measured 2, borrowed from an unrelated call inside the body).
                if lang_id in ("c", "cpp"):
                    args_sig_end = brace_idx

            block = code[start_idx:end_idx].strip()
            if not block:
                continue

            # #2341: for dart, anchor the args-signature slice at the name capture, not
            # `start_idx` -- the latter can sit on a leading `@annotation(...)` whose own
            # parens would otherwise be counted as the parameter list.
            _args_slice_start = match.start(match.lastindex) if (lang_id == "dart" and match.lastindex) else start_idx
            args_search_text = code[_args_slice_start:args_sig_end] if args_sig_end is not None else None

            # #2012: Pattern 2 - constructors with member-initializer-lists overcount.
            # Truncate at the first top-level `:` before the brace to exclude the list.
            # The `:` guard (#3174) skips the per-signature char walk for the common
            # case -- most C/C++ signatures carry no `:` at all, and with none present
            # the loop's only effect (truncating at a top-level `:`) can never fire.
            if lang_id in ("c", "cpp") and args_search_text is not None and ":" in args_search_text:
                depth_paren = depth_angle = 0
                for i_ch, ch in enumerate(args_search_text):
                    if ch == "(":
                        depth_paren += 1
                    elif ch == ")":
                        depth_paren = max(0, depth_paren - 1)
                    elif ch == "<":
                        depth_angle += 1
                    elif ch == ">":
                        depth_angle = max(0, depth_angle - 1)
                    elif ch == ":" and depth_paren == 0 and depth_angle == 0:
                        # Exclude `::`
                        if (i_ch + 1 < len(args_search_text) and args_search_text[i_ch + 1] == ":") or (
                            i_ch > 0 and args_search_text[i_ch - 1] == ":"
                        ):
                            continue
                        args_search_text = args_search_text[:i_ch]
                        break

            # #1837: a c/cpp signature is sometimes duplicated across an
            # #if/#else preprocessor conditional (e.g. micropython/gc.c's
            # gc_mark_subtree, gated on MICROPY_GC_SPLIT_HEAP), so
            # args_search_text ends up containing BOTH branches' signatures
            # concatenated with preprocessor tokens between them. `.search()`
            # downstream finds whichever branch comes first textually (the
            # `#if` branch), but tree-sitter's own ground truth resolves to
            # the branch immediately preceding the shared body (the
            # `#else`/`#elif` fallback -- the "guard is undefined" case,
            # which is also what actually compiles by default). Re-slicing
            # to start right after the LAST `#else`/`#elif` line isolates
            # that branch; a signature with no preprocessor split at all
            # (the overwhelming majority) has no such line and is untouched.
            # Gated to only fire when the text immediately preceding that
            # `#else`/`#elif` line (ignoring whitespace) is a `)` -- i.e. a
            # COMPLETE, already-closed signature sits right before the
            # branch fork, exactly the "two whole duplicate signatures"
            # shape this issue is about. Without this guard, the same regex
            # also (wrongly) fired on an `#ifdef`/`#else` splitting a single
            # signature's OWN parameter list mid-stream (chopping off the
            # real leading params) and on an unrelated `#ifdef`/`#elif`
            # block sitting between an already-complete signature and the
            # body's `{` (discarding the whole real signature) -- both real,
            # found during review, neither is the shape this fix targets, so
            # both now fall through unchanged to pre-#1837 behavior instead
            # of being newly broken by an overly broad re-slice.
            # The `#` guard (#3174) skips the preprocessor-branch finditer for the
            # common case -- a signature with no `#` can hold no `#else`/`#elif`
            # line, so the scan below can never match and the re-slice never fires.
            if lang_id in ("c", "cpp") and args_search_text is not None and "#" in args_search_text:
                last_branch_end = None
                for pp_match in re.finditer(r"^[ \t]*#\s*(?:else|elif)\b.*$", args_search_text, re.M):
                    if args_search_text[: pp_match.start()].rstrip().endswith(")"):
                        last_branch_end = pp_match.end()
                if last_branch_end is not None:
                    args_search_text = args_search_text[last_branch_end:]

            raw_name = match.group(match.lastindex) if match.lastindex else match.group(0)
            # #6266: only when the match opens on the test macro itself; `inline bool EE_PLATFORM_TEST(int flags)` is a
            # function whose name holds "TEST" (the whole match read as the name was then named `int`, eternity).
            if any(m in raw_name for m in ["BOOST_", "TEST", "TEST_F", "TEST_CASE"]) and _TEST_MACRO_OPEN.match(
                match.group(0)
            ):
                raw_name = match.group(0)
            if lang_id in ("typescript", "javascript"):
                raw_name = _ts_js_quoted_method_name(code, match) or raw_name  # #3760

            name = self._extract_name(raw_name)
            # #9328: `operator""_a` reads as `operator _a` on the shielded stream; the written `""` names it
            udl = lang_id == "cpp" and "operator _" in name and _UDL_DEFINITION_RE.search(code, *match.span())
            if udl:
                name = name[: name.index("operator _")] + 'operator""' + udl.group(1)
            current_line_count += code.count("\n", last_counted_idx, start_idx)
            last_counted_idx = start_idx

            if (
                name in known_macro_positions
                and known_macro_positions[name] < start_idx
                and not _c_written_as_definition(safe_code, start_idx, name)
            ):
                continue

            # #5461 (owner ruling 2026-10-18): `MACRO(args) {` whose `#define` is in this file is a function only
            # when some variant of the define expands to a signature (odamex FUNC); a statement/expression define
            # (`do { } while (0)`) is not. No define in the file: the invocation form alone decides.
            branch_macro_name: str | None = None
            macro_pasted = False
            if (macro_expansions or macro_name_args or macro_body_funcs) and match.group(0)[:1].isupper():
                branch_macro_name = _c_macro_branch_match(safe_code, match)
                if (
                    branch_macro_name is not None
                    and branch_macro_name in macro_expansions
                    and not any(macro_expansions[branch_macro_name])
                ):
                    continue
                # #5563: the `#define` (this file's, else a header's) says which argument names the function.
                entry = macro_name_args.get(branch_macro_name) if branch_macro_name is not None else None
                if entry is not None:
                    name = _c_macro_definition_name(match.group(0), entry) or name
                # #9327: a define that pastes the argument into the symbol (`run_test_##name`) makes a unit whose
                # compiler name is not `name`
                macro_pasted = branch_macro_name is not None and (
                    macro_sig_templates.get(branch_macro_name) is not None
                    or macro_body_funcs.get(branch_macro_name) is not None
                )

            test_named = lang_id in ("c", "cpp") and _named_by_test_macro(match.group(0), name)

            name_end = match.end(match.lastindex or 0) if keyword_params else -1
            if name_end in keyword_params:
                args_count_override = self._count_top_level_args(keyword_params[name_end], treat_as_body=True)

            block_nl = block.count("\n")  # #3174: scan the (often large) body once, not twice
            sat, mag = self._calculate_block_metrics(
                name,
                block,
                block_nl + 1,
                current_line_count,
                current_line_count + block_nl,
                rules,
                start_idx,
                end_idx,
                spatial_map,
                args_search_text,
                args_count_override,
                name_is_macro_argument=macro_pasted or test_named,
            )
            if lang_id == "c" and branch_macro_name is not None and macro_body_funcs:
                bf_spec = macro_body_funcs.get(branch_macro_name)
                if bf_spec is not None and bf_spec[2]:
                    bf_params, bf_funcs, _ = bf_spec
                    m_text = match.group(0)
                    lp, rp = m_text.find("("), m_text.rfind(")")
                    if lp >= 0 and rp > lp:
                        inv_args = [a.strip() for a in m_text[lp + 1 : rp].split(",")]
                        if len(inv_args) == len(bf_params):
                            for name_tmpl, body_tmpl in bf_funcs:
                                gen_name = _c_macro_substitute(name_tmpl, bf_params, inv_args)
                                if not gen_name or gen_name == name or not gen_name.isidentifier():
                                    continue
                                gen_body = (
                                    f"void {gen_name}(void) {_c_macro_substitute(body_tmpl, bf_params, inv_args)}"
                                )
                                g_sat, g_mag = self._calculate_block_metrics(
                                    gen_name,
                                    gen_body,
                                    1,
                                    current_line_count,
                                    current_line_count,
                                    rules,
                                    start_idx,
                                    start_idx,
                                    spatial_map,
                                    "",
                                    0,
                                )
                                satellites.append(g_sat)
                                sum_fxn_impact += g_mag
            if lang_id in ("typescript", "javascript"):
                # #10124: read a decorated member's line without the decorators
                shape_text = code if member_start is None else member_safe
                sat["def_shape"] = _ts_js_def_shape(shape_text, match, ts_bodyless)
                # javascript's pattern captures no group: the name is the last one written in the match
                named_at = match.group(match.lastindex or 0).rfind(name)
                is_named_member = sat["def_shape"] == "member" and named_at >= 0
                if is_named_member:
                    object_owners = object_owners or _TsJsObjectOwners(safe_code)
                    named_at += match.start(match.lastindex or 0)
                    sat["def_shape"] = object_owners.shape(named_at, named_at + len(name))
            elif macro_pasted or test_named:
                # #9327: `TEST_IMPL(kill) {` defines `run_test_kill`: the unit is named for the macro's argument, but
                # no call of `kill` reaches it, so the resolver keeps it as a caller and not a by-name target.
                # #9328: the same for a test macro (`TEST(chrono, weekday)`), which must not shadow `weekday`.
                sat["def_shape"] = C_MACRO_NAMED_SHAPE
            elif java_bodyless or objc_bodyless or (kotlin_bodyless and name != "constructor"):
                sat["def_shape"] = "signature"
            elif lang_id in ("c", "cpp") and _C_STATIC_WORD.search(_header_before_name(match.group(0), name)):
                # #8161 (X4): a C/C++ `static` function has internal linkage: only its own translation unit (its
                # file, or a file that #includes it) can call it. A class's `static` method is unaffected: the
                # resolver reads the mark on free functions only.
                sat["def_shape"] = C_STATIC_SHAPE
            elif lang_id == "kotlin" and match.group(0)[: match.group(0).rfind(name)].rstrip().endswith("."):
                # #8161 (PR 5): a Kotlin extension function (`fun KClass<*>.asClassName()`): a call through a receiver
                # (`x.asClassName()`, `a().b().c()`) reaches it, as it reaches a method
                sat["def_shape"] = EXTENSION_SHAPE
                ext_prefix = match.group(0)[: match.group(0).rfind(name)]
                ext_m = _KOTLIN_EXT_RECV.search(ext_prefix)
                if ext_m:
                    sat.setdefault("calls_out_receiver_types", {}).setdefault("this", ext_m.group(1))
            elif lang_id == "csharp" and _CS_EXTENSION_HEADER.match(code, match.end()):
                # #8161 (PR 5): a C# extension method (`static string FormatWith(this string s, ..)`): its receiver may
                # be a type the repo does not define, unlike any other method's
                sat["def_shape"] = EXTENSION_SHAPE
            elif lang_id == "go" and _GO_RECEIVER_HEADER.match(block):
                # #8161 (X2): a Go method (`func (s *S) f(`): a bare call never reaches it. #8161 (G1): its
                # receiver type is its owner, as a class is a method's elsewhere
                sat["def_shape"] = "member"
                recv_type = _GO_RECEIVER_TYPE.match(block)
                if recv_type:
                    sat["parent_class_name"] = recv_type.group(1)
            if lang_id == "go":
                # #9343: a `//go:` pragma sits on the line(s) above `func`, outside the unit span.
                go_pragmas = _go_leading_pragmas(self.raw_content_lines, current_line_count)
                if go_pragmas:
                    sat["hit_vector"]["decorators"] = sat["hit_vector"].get("decorators", 0) + go_pragmas
            elif lang_id in ("typescript", "javascript"):
                # #9344: a member decorator sits on the line(s) above the member name, outside the unit span.
                # #10124: which decorators those are, for the member's `decorator` edges.
                if js_decorators is None:
                    js_decorators = _js_decorator_ends(safe_code) if "@" in safe_code else {}
                decorators = _js_member_decorators(safe_code, js_decorators, start_idx) if js_decorators else []
                ts_decos = (
                    len(decorators)  # #10124: some sit on the member's own line
                    if member_start is not None
                    else _ts_leading_decorators(getattr(self, "raw_content_lines", []), current_line_count)
                )
                if ts_decos:
                    sat["hit_vector"]["decorators"] = sat["hit_vector"].get("decorators", 0) + ts_decos
                if decorators:
                    sat["decorated_by"] = list(dict.fromkeys(leaf for leaf, _ in decorators))
                    sat["decorated_by_qualifiers"] = {}
                    for leaf, qualifier in decorators:
                        seen = sat["decorated_by_qualifiers"].setdefault(leaf, [])
                        if qualifier not in seen:
                            seen.append(qualifier)

            satellites.append(sat)
            sum_fxn_impact += mag

        return satellites, sum_fxn_impact

    def _doc_block_end_lines(self, lang_id: str | None) -> list[int] | None:
        """End lines (1-based) of the doc blocks of a language that declares `doc_block_scan`, else None (#9807).

        The scan walks the raw text, skipping strings, rune literals and comments that are not doc, and yields one
        `hit` per comment block directly above a top-level declaration (no blank line between). A `//` block counts
        only when one of its lines carries prose (`// text`): a block of `//go:` / `// +build` directives is not
        documentation. The line is the block's last, which is where the declaration's header window starts."""
        scan = self.languages.get(lang_id or "", {}).get("doc_block_scan")
        if scan is None or not self.raw_content_lines:
            return None
        raw_text = "\n".join(self.raw_content_lines)
        nl = [i for i, ch in enumerate(raw_text) if ch == "\n"]
        lines: list[int] = []
        for m in scan.finditer(raw_text):
            hit = m.group("hit")
            if not hit:
                continue
            if hit.startswith("//") and not _GO_DOC_PROSE_LINE.search(hit):
                continue
            lines.append(bisect.bisect_left(nl, m.end("hit") - 1) + 1)
        return lines

    def _build_indentation_safe_stream(
        self, code: str, lang_id: str | None = None, keep_interpolations: bool = False
    ) -> str:
        """
        Index-aligned shield for indentation-depth scans: blanks out
        triple/single-quoted string and `#`-comment content so a dedented
        line inside a docstring can't be mistaken for the real end of a
        function/class body, while preserving newlines so every index
        still maps 1:1 to `code`. Shared by `_slice_by_indentation` and
        the nesting-aware class-boundary scanner (#1040).

        #1266: `lang_id` selects the comment marker (`#` for python/yaml,
        `--` for haskell -- the only two markers Mode C has ever needed to
        route since it's currently gated to those languages) and bounds the
        single-quote branch for haskell only, same reasoning as the rust/
        scala bounds elsewhere: Haskell's idiomatic trailing-apostrophe
        identifiers (`x'`, `map'`) are unpaired single quotes that could
        otherwise cascade-pair with a much-later, unrelated one (the exact
        #1302 bug shape) -- python/yaml have no such identifier convention,
        so their branch stays unbounded (real Python strings can be long).

        #1184: strings and comments MUST be shielded in one combined-
        alternation pass, not sequential independent re.sub calls. Stripping
        comments in a separate LAST pass (the old approach) let an English
        contraction apostrophe inside a "#" comment (don't, it's, wasn't)
        get treated as a real string-open quote by the single-quote pass
        that ran before it -- it would then pair with whatever "'" came
        next anywhere later in the file and blank out every real line
        (including "def" lines) in between, silently dropping entire
        contiguous ranges of functions from extraction. A single pass lets
        whichever construct -- string or comment -- starts first at a given
        position atomically claim its whole span, so an apostrophe already
        inside a claimed comment is never independently reconsidered as a
        string delimiter. Mirrors `_build_brace_safe_stream`'s existing
        single-pass design, which never had this bug for the same reason.
        """

        def index_aligned_shield(m):
            text = m.group(0)
            if (
                keep_interpolations
                and lang_id in ("python", "embedded_python")
                and text[0] in "\"'"
                and re.search(r"(?<![A-Za-z0-9_])[rR]?[fF][rR]?$", code[max(0, m.start() - 3) : m.start()])
            ):
                # The `outside_literals` filter only: `{...}` in an f-string is code (`{{` is a literal brace).
                return _blank_keeping_holes(text, "{")
            return "".join("\n" if c == "\n" else " " for c in text)

        single_quote = r"'(?:\\.|[^'\\])*'"
        comment_marker = r"#[^\n]*"  # Python and YAML both use "#" for comments
        if lang_id == "nim":
            # #6572: Nim's `5'i32` literal suffix is an unpaired `'` just as Haskell's `x'` is.
            single_quote = r"'(?:\\.|[^'\\]){0,10}'"
        if lang_id == "julia":
            # #9200: `A'` is the adjoint operator; only a `'` not ending an expression opens a Char literal
            single_quote = "(?<![" + ID_CONTINUE + r"'.)\]}])'(?:\\[^\n][^'\n]{0,8}|[^'\\\n])'"
        if lang_id == "haskell":
            # #10128: a prime ending a name opens no char literal (`f' c = c == ' '` blanked its own `=`)
            single_quote = "(?<![" + ID_CONTINUE + r"'])'(?:\\[^\n][^'\n]{0,7}|[^'\\\n])'"
            comment_marker = r"--[^\n]*"
        if lang_id in ("fsharp", "ocaml"):
            # #9200: `'T` / `'a` is a type variable, not a char literal. The unbounded default paired the
            # apostrophes of `member M<'T>(x: 'T) =` and blanked the definition header; a short literal
            # that is not an identifier followed by a delimiter stays a char (rust's lifetime idiom).
            single_quote = r"'(?![" + ID_START + r"][" + ID_CONTINUE + r"]*[=<>(),&|\]\s])(?:\\.|[^'\\\n\r]){0,10}'"

        # Order matters: triple-quote markers must precede the single-char
        # quote patterns, or e.g. the double-quote alternative would match
        # the first two characters of a `"""..."""` as an empty `""` string.
        # #3277: a YAML `|`/`>` block scalar's content is opaque literal text
        # (a `run:` shell script, a github-script `script:` JS block, ...), NOT
        # YAML. Blank it FIRST, index-aligned, so the combined string/comment
        # pass below cannot pair an apostrophe or quote embedded in that
        # literal text with a much-later one and blank the real `- name:`/
        # `run:` step keys in between (the #1302/#1184 quote-cascade shape,
        # here triggered by embedded JS/shell rather than a stray contraction).
        # Left unshielded, one such block silently erased four real steps in
        # vscode's api-proposal-version-check.yml and let a lone `script:` unit
        # run to EOF.
        if lang_id == "yaml":
            code = self._blank_yaml_block_scalars(code)

        combined_pattern = (
            r'"""(?:.*?)"""|'
            r"'''(?:.*?)'''|"
            r'"(?:\\.|[^"\\])*"|' + single_quote + r"|" + comment_marker
        )
        return re.sub(combined_pattern, index_aligned_shield, code, flags=re.DOTALL)

    # A YAML block-scalar opener: a mapping key (optionally a `- ` sequence
    # item) whose value is a `|` or `>` block indicator (with optional
    # chomping/indent indicators `+`/`-`/digits and a trailing `#` comment).
    _YAML_BLOCK_SCALAR_OPENER = re.compile(
        # #3641: the lookahead fails a line with no block-scalar colon in one pass (was quadratic on blank runs)
        r"^(?=[^:\n#]*+:[ \t]*+[|>][+\-0-9]*+[ \t]*+(?:#[^\n]*)?(?![^\n]))"
        r"(?P<indent>[ \t]*)(?:-[ \t]+)?[^:\n#]++:[ \t]*[|>][+\-0-9]*[ \t]*(?:#[^\n]*)?$"
    )

    def _blank_yaml_block_scalars(self, code: str) -> str:
        """Blank the CONTENT of every YAML `|`/`>` block scalar to spaces,
        index-aligned (same char count, newlines preserved). The opener line
        itself is kept -- so a real step key still matches -- but its literal
        body (every following line more indented than the opener, blank lines
        included) becomes inert whitespace, ending at the first non-blank line
        dedented back to <= the opener's indent. #3277."""
        lines = code.split("\n")
        out: list[str] = []
        block_indent: int | None = None
        for line in lines:
            if block_indent is not None:
                stripped = line.strip()
                indent = len(line) - len(line.lstrip())
                if stripped and indent <= block_indent:
                    block_indent = None  # dedented out of the block; fall through
                else:
                    out.append(" " * len(line))  # inside the block: blank it
                    continue
            m = self._YAML_BLOCK_SCALAR_OPENER.match(line)
            out.append(line)
            if m:
                block_indent = len(m.group("indent"))
        return "\n".join(out)

    def _slice_by_indentation(
        self,
        code: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
        lang_id: str | None = None,
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE C] - Density Stratification (Python, YAML, Haskell)."""
        satellites: list[FunctionNode] = []
        sum_fxn_impact = 0.0
        func_start = rules.get("func_start")

        if not func_start:
            return [], 0.0

        # 1. Apply the Index-Aligned Shield
        # Preserves exact character indices and newline counts so safe_code maps 1:1 with code.
        safe_code = self._build_indentation_safe_stream(code, lang_id)

        # Match against safe_code to prevent triggering on words inside docstrings!
        try:
            matches = list(func_start.finditer(safe_code))
        except Exception:
            return [], 0.0

        # #1041: no longer skips matches whose start falls before the
        # previously accepted match's end -- see the identical fix (and
        # rationale) in `_slice_by_braces` above. Here each match resolves
        # its own end independently via the dedent scan below, from its OWN
        # indent level, so a nested def already gets a correctly bounded
        # (and correctly nested) scope on its own.

        # --- FAST O(N) LINE TRACKER ---
        current_line_count = offset + 1
        last_counted_idx = 0

        # #1442: haskell's equation-form func_start alternative (no `::`
        # required -- see the rule's own comment) matches EVERY pattern-
        # matched clause of a multi-clause function independently (e.g. each
        # of `toJSON`'s 6 instance-method equations), not just the first.
        # The first clause's own dedent-scan below already absorbs every
        # sibling clause into ONE block via the pre-existing same-name
        # continuation walk, so clauses 2..N would otherwise each spawn their
        # own duplicate, overlapping FunctionNode. Track a STACK of
        # (name, end) frames for every haskell group currently still "open"
        # (its span hasn't ended yet) and skip any later match that's just a
        # clause already inside one of them. #1564 (follow-up): this used to
        # also require an exact indent match -- see the skip's own comment
        # below for why that broke on multi-clause `let` bindings.
        #
        # #1616 (follow-up): a single (name, end) slot (rather than a stack)
        # broke as soon as a DIFFERENTLY-named match started nested inside
        # the tracked span -- e.g. a `let`-bound local like `adjustNum`
        # inside an outer multi-clause `go`'s own `do`-block, only visible
        # after this issue's own guard-only fix. That inner match correctly
        # needs its own tracking slot (so ITS siblings can dedup against
        # it), but overwriting the single slot lost the outer group entirely
        # -- a later `go` clause, still within the outer group's real span,
        # then failed the name check against "adjustNum" and was wrongly
        # recorded as a second, separate "go". A stack keeps the outer
        # frame alive underneath the inner one; popping closed frames (whose
        # span has ended) before each check lets a later match "return" to
        # whichever enclosing frame is still actually open, at any depth.
        haskell_group_stack: list[tuple[str, int]] = []

        for match in matches:
            start_idx = match.start()

            raw_name = match.group(match.lastindex) if match.lastindex else match.group(0)
            if raw_name is None:
                raw_name = match.group(0)
            name = self._extract_name(raw_name)

            # Find base indent level using the safe_code
            line_start_idx = safe_code.rfind("\n", 0, start_idx) + 1
            first_line = safe_code[line_start_idx : match.end()]
            base_indent = len(first_line) - len(first_line.lstrip())
            # #10128: `where f x = ..` / `let f x = ..` opens a layout block at the NAME's column, so a sibling
            # binding there ends `f`. The line's own indent is the keyword's.
            if lang_id == "haskell" and match.group(3) is not None:
                base_indent = match.start(4) - line_start_idx
                # an inline `x = let f n = ..`: `f`'s unit starts at its name, the prefix stays the enclosing unit's
                if safe_code[line_start_idx : match.start(4)].strip() not in ("", "let", "where"):
                    start_idx = match.start(4)

            # #1564 (follow-up): dropped the `base_indent == last_hs_group_indent`
            # requirement this skip used to carry. It assumed every clause of a
            # multi-clause group shares its FIRST clause's exact indent -- true
            # for where/instance-block siblings (all flush at the same column),
            # but not for a multi-clause `let`, where Haskell's idiomatic style
            # aligns clause 2+ under the bound NAME rather than under `let`
            # itself (e.g. `let isPandocCiteproc (JSONFilter f) = ...\n      isPandocCiteproc _ = False`
            # -- clause 2 sits 4 columns deeper than clause 1's `let`). That
            # deeper indent is already correctly absorbed as body content by
            # clause 1's own dedent-scan below (it only stops at a line whose
            # indent dedents to <= base_indent), so `start_idx < last_hs_group_end`
            # alone already proves this match is a clause nested inside the
            # immediately-preceding same-named group, regardless of its own
            # indent column.
            if lang_id == "haskell":
                while haskell_group_stack and haskell_group_stack[-1][1] <= start_idx:
                    haskell_group_stack.pop()
                if any(fname == name and start_idx < fend for fname, fend in haskell_group_stack):
                    continue

            # #2082: the equation-form alternative has no notion of Haskell's
            # layout rule, so a multi-line guard whose boolean condition
            # continues onto a following line looks identical to a fresh
            # `name pattern... = expr` equation once that continuation line
            # happens to itself end (elsewhere on the same physical line) in
            # an unambiguous `=`. Confirmed on the real language-crucible
            # pandoc corpus (Shared.hs:472-476):
            #   unEmojify
            #     | extensionEnabled Ext_gfm_auto_identifiers exts ||
            #       extensionEnabled Ext_ascii_identifiers exts = walk unEmoji
            # The 2nd line's `extensionEnabled` is a CALL inside the ongoing
            # `||` expression, not a definition -- but the same-name dedup
            # above only catches a REPEATED clause of the group already open
            # (#1442/#1564/#1616), not an unrelated identifier that merely
            # looks like an equation inside another function's guard body.
            # Bounded, conservative fix: if the immediately preceding line
            # (trimmed of trailing whitespace) ends in `||` or `&&` -- the
            # two operators Haskell guards chain multi-line conditions with
            # -- this line is a continuation, not an equation head; skip it.
            # Doesn't walk further back for a 3rd+ chained continuation line,
            # and doesn't cover other mid-expression operators (`$`, `.`,
            # etc.) -- narrower shapes left for a follow-up if real-world
            # scans turn one up.
            if lang_id == "haskell" and match.group(3) is not None and line_start_idx > 0:
                prev_line_end = line_start_idx - 1
                prev_line_start = safe_code.rfind("\n", 0, prev_line_end) + 1
                prev_line = safe_code[prev_line_start:prev_line_end].rstrip()
                if prev_line.endswith("||") or prev_line.endswith("&&"):
                    continue

            end_idx = len(safe_code)

            # #1199: func_start's regex ends right at the signature's opening
            # "(" (it never consumes the parameter list), so a signature that
            # wraps onto multiple physical lines leaves that "(" unclosed at
            # match.end(). The old code started the dedent scan on the very
            # next line -- for a wrapped signature, its closing "):" line is
            # typically re-dedented back to the def's own indent level, which
            # looked identical to a sibling statement ending the function and
            # truncated the block before the real body (or even the closing
            # paren) was ever included. Walk the signature's own paren depth
            # back to 0 first so the dedent scan only ever begins on the first
            # line that's genuinely past the signature.
            sig_scan = match.end()
            paren_depth = safe_code.count("(", start_idx, match.end()) - safe_code.count(")", start_idx, match.end())
            while sig_scan < len(safe_code) and paren_depth > 0:
                ch = safe_code[sig_scan]
                if ch == "(":
                    paren_depth += 1
                elif ch == ")":
                    paren_depth -= 1
                sig_scan += 1

            scan_pos = safe_code.find("\n", sig_scan)
            if scan_pos == -1:
                scan_pos = len(safe_code)
            else:
                scan_pos += 1

            equation_start_idx = None

            # #6266: inside an open bracket Python ignores indentation, and PRISM
            # blanks a multi-line string argument down to bare newlines, so the
            # string's closing line tail (`, (id,))`) lands at column 0. Track the
            # bracket depth so such a line is a continuation, not a dedent.
            bracket_depth = 0
            track_brackets = lang_id in _BRACKET_CONTINUATION_LANGS
            if track_brackets:
                # Multi-line return annotations (`def f() -> AsyncIterator[\n  T\n]:`) leave an open
                # bracket after `)` on the signature line; carry it so the closing `]:` isn't a dedent.
                sig_tail = safe_code[sig_scan:scan_pos]
                bracket_depth = max(
                    0,
                    sig_tail.count("(")
                    + sig_tail.count("[")
                    + sig_tail.count("{")
                    - sig_tail.count(")")
                    - sig_tail.count("]")
                    - sig_tail.count("}"),
                )

            # --- FAST O(N) INDENT TRACKER ---
            # Replaced O(N^2) array allocations with zero-copy index jumping
            while scan_pos < len(safe_code):
                next_nl = safe_code.find("\n", scan_pos)
                line_end = len(safe_code) if next_nl == -1 else next_nl + 1

                f_line = safe_code[scan_pos:line_end]
                stripped = f_line.lstrip()

                if stripped:
                    current_indent = len(f_line) - len(stripped)
                    if track_brackets:
                        was_open = bracket_depth > 0
                        opened = f_line.count("(") + f_line.count("[") + f_line.count("{")
                        closed = f_line.count(")") + f_line.count("]") + f_line.count("}")
                        bracket_depth = max(0, bracket_depth + opened - closed)
                        if was_open:
                            scan_pos = line_end
                            continue
                    if current_indent <= base_indent:
                        # #1266: Haskell's convention puts a function's type
                        # signature and its defining equation(s) on SEPARATE
                        # top-level (column-0) lines (`foo :: Int -> Int` then
                        # `foo x = x + 1` right below it, both indent 0) --
                        # unlike Python, where the body is always MORE indented
                        # than its `def` line. A dedent-to-<=-base_indent line
                        # that's actually a continuation clause of THIS SAME
                        # function (the equation itself, or a further pattern-
                        # matched clause like `foo [] = ...`) must not end the
                        # block here, or the whole block is just the bare
                        # signature line -- caught and dropped by the `< 2`
                        # line-count floor below on every single-signature
                        # function, which is nearly all of them.
                        if (
                            lang_id == "haskell"
                            # #10128: an equation's later clause sits at its column; `f n` left of `let f` is a call
                            and (match.group(3) is None or current_indent == base_indent)
                            and stripped.startswith(name)
                            and not _HASKELL_NAME_CHAR.match(stripped, len(name))
                        ):
                            if equation_start_idx is None:
                                equation_start_idx = scan_pos
                            scan_pos = line_end
                            continue
                        if lang_id == "haskell" and _HASKELL_CPP_LINE.match(stripped):
                            scan_pos = line_end
                            continue
                        end_idx = scan_pos
                        break

                scan_pos = line_end

            # #1442: the eqn-form alternative (group 3) has no `::` signature
            # at all by construction -- it anchors purely on a pattern-
            # matched equation (`name pattern... = expr`). The point-free
            # arrow check below only makes sense for the `::`-signature
            # alternative (groups 1/2), where a missing arrow distinguishes
            # a point-free VALUE binding from a point-free FUNCTION; applying
            # it to an eqn-form match would reject nearly every real one
            # (e.g. `toJSON PlainMath = String "plain"` has no arrow at all).
            if lang_id == "haskell" and match.group(3) is None:
                # #1312: point-free value bindings (e.g. `defaultKaTeXURL :: Text`) look identical
                # to point-free functions at the `func_start` match level. The only difference is
                # that a true function's type signature contains an arrow (`->` or linear `⊸`).
                # We bound this check strictly to the signature span (from the match start up to
                # the first continuation clause, or the end of the block if no equations follow)
                # rather than using an unbounded regex lookahead in `func_start`.
                sig_end = equation_start_idx if equation_start_idx is not None else end_idx
                # `safe_code` has strings/comments masked, which is perfect since we don't
                # want to match an arrow inside a default-value string literal or comment
                signature_text = safe_code[start_idx:sig_end]
                # #2934 contract (docs/func_start_rule_contract.md, #2856): "no
                # arrow" is too broad a test for "point-free value binding". A
                # zero-arg IO action (`entry :: IO ()`, `main :: IO a`) is
                # arrowless yet opens an executable block under its own name --
                # the canonical Haskell entry point -- so it must NOT be dropped
                # like a pure CAF (`defaultKaTeXURL :: Text`). Skip only an
                # arrowless signature whose return-type head is NOT `IO`; every
                # true value binding still falls through, IO actions are kept.
                if (
                    "->" not in signature_text
                    and "⊸" not in signature_text
                    and not self._haskell_arrowless_signature_is_action(signature_text)
                ):
                    continue

            # Extract the raw payload using the ORIGINAL code to retain the exact executable payload
            block = code[start_idx:end_idx].strip()
            # #2649: YAML GitHub Actions steps (e.g., `- run: pytest`) are overwhelmingly single-line
            # entities; they must bypass the multi-line floor or they are completely dropped.
            if not block or (
                len(block.splitlines()) < 2
                and lang_id
                not in (
                    "haskell",
                    "python",
                    "embedded_python",
                    "typescript",
                    "javascript",
                    "yaml",
                    "nim",
                    "fsharp",
                    "ocaml",
                )
            ):
                continue

            # --- FAST O(N) LINE TRACKER ---
            current_line_count += code.count("\n", last_counted_idx, start_idx)
            last_counted_idx = start_idx
            start_line = current_line_count

            loc = block.count("\n") + 1
            end_line = start_line + loc - 1

            sat, mag = self._calculate_block_metrics(
                name,
                block,
                loc,
                start_line,
                end_line,
                rules,
                start_idx,
                end_idx,
                spatial_map,
            )

            if lang_id and self.languages.get(lang_id, {}).get("decorator_edges"):
                decorators, dec_args_text = _python_decorator_block(safe_code, start_idx)
                sat["decorated_by"] = list(dict.fromkeys(leaf for leaf, _ in decorators))
                sat["decorated_by_qualifiers"] = {}
                for leaf, qualifier in decorators:
                    seen = sat["decorated_by_qualifiers"].setdefault(leaf, [])
                    if qualifier not in seen:
                        seen.append(qualifier)
                if dec_args_text:
                    self._merge_python_decorator_args(sat, dec_args_text, rules, name)
                # #8857: the decorator lines sit above the def, outside the
                # [start_idx, end_idx) span the hit_vector is bisected from.
                if decorators:
                    sat["hit_vector"]["decorators"] = len(decorators)

            if lang_id == "haskell":
                # #8904: a GHC pragma (`{-# INLINE f #-}`) sits on the line(s) above the binding's
                # signature, outside the [start_idx, end_idx) span the hit_vector is bisected from.
                pragmas = _haskell_leading_pragmas(code, start_idx, rules.get("decorators"))
                if pragmas:
                    sat["hit_vector"]["decorators"] = sat["hit_vector"].get("decorators", 0) + pragmas

            satellites.append(sat)
            sum_fxn_impact += mag

            if lang_id == "haskell":
                haskell_group_stack.append((name, end_idx))

        if lang_id in ("python", "embedded_python") and satellites:
            _mark_python_shadowed_receivers(code, satellites, self._call_scan_shield)

        if lang_id and self.languages.get(lang_id, {}).get("reference_edges") and satellites:
            # A name the module binds as a variable (`app = FastAPI()`) is that
            # variable inside every function of the file, never a reference to a
            # same-named function elsewhere.
            module_vars = _python_bindings(self._module_text(code, satellites))
            spans = [
                (int(s["start_idx"]), int(s["end_idx"]))
                for s in satellites
                if isinstance(s.get("start_idx"), int) and isinstance(s.get("end_idx"), int)
            ]
            for s in satellites:
                refs = s.get("references_qualifiers") or {}
                if not refs:
                    continue
                # ... and a name an enclosing function binds is a closure variable
                bound = set(module_vars)
                lo, hi = s.get("start_idx"), s.get("end_idx")
                if isinstance(lo, int) and isinstance(hi, int):
                    for a, b in spans:
                        if a < lo and hi <= b:
                            bound |= _python_locals(code[a:b])
                drop = {r for r, quals in refs.items() if r in bound and "" in quals}
                if drop:
                    for r in drop:
                        refs[r] = [q for q in refs[r] if q]
                        if not refs[r]:
                            del refs[r]
                    s["references_to"] = [r for r in s.get("references_to", []) if r in refs]

        if lang_id and self.languages.get(lang_id, {}).get("module_level_unit"):
            module_sat = self._module_level_unit(code, satellites, rules, offset)
            if module_sat is not None:
                # Calls only: it is a synthetic bucket (#2691), so it adds no
                # impact and stays out of the function population.
                satellites.append(module_sat)

        return satellites, sum_fxn_impact

    def _merge_python_decorator_args(
        self, sat: FunctionNode, dec_args_text: str, rules: dict[str, Any], name: str
    ) -> None:
        """Extract function references from a Python decorator's argument list.

        The calls in it (`Depends(get_db)`) run once, when the enclosing scope defines the function, not when the
        function runs: the module- or class-level unit already carries them, so they are only read here to tell a
        called name from a referenced one, never added to this unit's `calls_out_to` (the tree-sitter oracle puts
        them outside the function, #11000).
        """
        own_leaf = _UNIT_NAME_SEPARATORS.split(name)[-1]
        invocation_pattern = rules.get("calls_out")
        calls_out: list[str] = list(sat.get("calls_out_to") or [])
        quals: dict[str, list[str]] = dict(sat.get("calls_out_qualifiers") or {})
        if isinstance(invocation_pattern, re.Pattern):
            lang_ignore = rules.get("_calls_out_ignore") or frozenset()
            global_exempt = _CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS.get(self.primary_lang_id, frozenset())
            seps = _qualifier_separators(self.primary_lang_id)
            group_idx = 1 if invocation_pattern.groups >= 1 else 0
            for m in invocation_pattern.finditer(dec_args_text):
                callee = m.group(group_idx)
                pos = m.start(group_idx)
                if (
                    not callee
                    or callee == own_leaf
                    or (callee in _CALLS_OUT_GLOBAL_IGNORE and callee not in global_exempt)
                    or callee in lang_ignore
                ):
                    continue
                qualifier = _call_qualifier(dec_args_text, pos, seps)
                if callee not in calls_out:
                    calls_out.append(callee)
                seen_q = quals.setdefault(callee, [])
                if qualifier not in seen_q:
                    seen_q.append(qualifier)

        if self.languages.get(self.primary_lang_id, {}).get("reference_edges"):
            bare_invoked = {c for c in calls_out if "" in quals.get(c, ())}
            self_invoked = {c for c in calls_out if "self" in quals.get(c, ()) or "cls" in quals.get(c, ())}
            refs_to: list[str] = list(sat.get("references_to") or [])
            ref_quals: dict[str, list[str]] = dict(sat.get("references_qualifiers") or {})
            for ref, qualifier in _python_references(
                dec_args_text, bare_invoked, own_leaf, qualified_called=self_invoked
            ):
                if ref not in refs_to:
                    refs_to.append(ref)
                seen_rq = ref_quals.setdefault(ref, [])
                if qualifier not in seen_rq:
                    seen_rq.append(qualifier)
            sat["references_to"] = refs_to
            sat["references_qualifiers"] = ref_quals

    def _module_level_unit(
        self, code: str, satellites: list[FunctionNode], rules: dict[str, Any], offset: int
    ) -> FunctionNode | None:
        """The code a module runs at import, as the `__global_context__` calls-only bucket.

        Every sliced unit's span is blanked out (newlines kept) and so is each
        `class Name` header's name, so what is left is the module- and
        class-level statements: `app = FastAPI()`, `@app.post("/items")`,
        `setup_logging()`, `if __name__ == "__main__": main()`. Without it a
        Python module's top-level calls are recorded nowhere, and a web app's
        route registration and wiring with them. None when nothing is left.
        """
        text = self._module_text(code, satellites)
        if self._call_lang() in _JS_MODULE_LANGS:
            text = self._js_module_text(text)
        elif self._call_lang() in JAVA_MODULE_LANGS:
            text = java_module_text(text, self._build_brace_safe_stream(text, self.primary_lang_id))
        elif self._call_lang() in PERL_MODULE_LANGS:
            text = perl_module_text(text)
        elif self._call_lang() in PHP_MODULE_LANGS:
            text = php_module_text(text)
        elif self._call_lang() in DECL_MODULE_LANGS:
            safe = self._build_brace_safe_stream(text, self.primary_lang_id)
            text = decl_module_text(text, safe, self._call_lang())
        if not text.strip():
            return None
        loc = sum(1 for line in text.splitlines() if line.strip())
        sat, _ = self._calculate_block_metrics(
            "__global_context__",
            text,
            loc,
            offset + 1,
            offset + code.count("\n") + 1,
            rules,
            # A module has no parameter list, and a calls-only unit is in no function count. The generic args search
            # ran the language's `args` rule over the blanked module text -- mostly runs of spaces, where JavaScript's
            # rule backtracks for seconds per file (react: 13 s on a 156-line file, 60 s timeouts dropping files).
            args_count_override=0,
            calls_only=True,
        )
        # Calls only: no weight of its own, so no file's magnitude or impact
        # moves, and mass/report consumers skip it (`calls_only`).
        for weight in ("magnitude", "mag", "impact"):
            sat[weight] = 0.0  # type: ignore[literal-required]
        sat["calls_only"] = True
        if self.languages.get(self.primary_lang_id, {}).get("calls_out_receiver_types") and (
            self.primary_lang_id in ("python", "embedded_python")
        ):
            # #8161 (Y1): every module-level binding is typed (`app = FastAPI()`), not only the receivers the
            # module code itself calls on: the resolver hands these types to every function of the file
            shielded = self._call_scan_shield(text)
            assigned = {m.group(1) for m in _PY_MODULE_ASSIGN.finditer(text)}
            assigned |= {n for n in multi_target_names(shielded) if "." not in n}
            if assigned - set(sat["calls_out_receiver_types"]):
                sat["calls_out_receiver_types"] = _python_receiver_types(
                    shielded, assigned | set(sat["calls_out_receiver_types"])
                )
            # #11127: a class-body attribute (`lock = threading.Lock()`, read as `self.lock`), by its class
            for cls, body in class_bodies(code, shielded):
                names = {m.group(1) for m in _RECV_SELF_ASSIGN.finditer(body)} | multi_target_names(body)
                for q, c in _python_receiver_types(body, names).items():
                    if "self." in q:
                        sat.setdefault("calls_out_receiver_types", {})[f"{CLASS_PREFIX}{cls}:{q}"] = c
        # References stay on real functions for now: synthetic_unit_data does not
        # persist them, and a delta scan must resolve exactly like a fresh one.
        sat["references_to"] = []
        sat["references_qualifiers"] = {}
        return sat

    def _agc_unowned_units(
        self,
        code: str,
        satellites: list[FunctionNode],
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]] | None = None,
    ) -> tuple[list[FunctionNode], float]:
        """AGC instructions inside no routine (owner ruling 2026-12-02), one synthetic unit per stretch.

        The interrupt vectors, the ignition tables run through `INDEX WHICH`, a table's word before its label: their
        jumps (`TCF T4RUPT`) would otherwise reach no unit. The unit is named `<FILE>` after the file's stem, or
        `<FILE>:LINE` when the file has more than one stretch; `<` and `>` are no label characters, so the name never
        meets a real label.
        """
        owned = [
            (int(s["start_idx"]), int(s["end_idx"]))
            for s in satellites
            if isinstance(s.get("start_idx"), int) and isinstance(s.get("end_idx"), int)
        ]
        stretches = agc_unowned_code(code, owned)
        stem = getattr(self, "agc_file_stem", None) or "file"
        units: list[FunctionNode] = []
        impact = 0.0
        for start, end in stretches:
            block = code[start:end]
            start_line = offset + code.count("\n", 0, start) + 1
            loc = block.count("\n") + 1
            name = f"<{stem}>" if len(stretches) == 1 else f"<{stem}>:{start_line}"
            sat, mag = self._calculate_block_metrics(
                name, block, loc, start_line, start_line + loc - 1, rules, start, end, spatial_map
            )
            units.append(sat)
            impact += mag
        return units, impact

    def _cobol_procedure_entry_units(
        self,
        code: str,
        satellites: list[FunctionNode],
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]] | None = None,
    ) -> tuple[list[FunctionNode], float]:
        """Each PROCEDURE DIVISION's main line (#4302, #7170), and the impact it adds.

        The main line runs from the PROCEDURE DIVISION header to the first unit
        header after it, or to the program's end / the next program's header
        (`_COBOL_UNIT_END_RE`), whichever is first -- so a nested or sibling
        program's main line is its own unit. A header followed directly by a
        paragraph has no main line.

        #7170: the main line is a real unit, measured like a paragraph (its span
        starts at its header, `loc` is the physical span, its args are the header's
        USING list) and named after the program's PROGRAM-ID, with
        `def_shape` = COBOL_MAIN_LINE_SHAPE. Before, it was a calls-only
        `__global_context__` bucket (#4302): kept only when it had edges, with no
        size or complexity, so a program that does its work before its first
        paragraph (or has none) was invisible to every per-function view. Without a
        PROGRAM-ID to name it, it stays that calls-only bucket.
        """
        unit_starts = sorted(int(s["start_idx"]) for s in satellites if isinstance(s.get("start_idx"), int))
        units: list[FunctionNode] = []
        impact = 0.0
        for header in _COBOL_PROCEDURE_DIVISION_RE.finditer(code):
            bound = next((u for u in unit_starts if u >= header.end()), len(code))
            program_end = _COBOL_UNIT_END_RE.search(code, header.end(), bound)
            if program_end:
                bound = program_end.start()
            period = _COBOL_SEPARATOR_PERIOD_RE.search(code, header.end(), bound)
            if period is None:
                continue
            body = code[period.end() : bound]
            if not body.strip():
                continue
            if _COBOL_DECLARATIVES_RE.match(body.lstrip()):
                # `DECLARATIVES.` opens the division: what follows is its sections, not a main line.
                continue
            start_line = offset + code.count("\n", 0, header.start()) + 1
            # the nearest PROGRAM-ID before this header names its program
            program = next(reversed(list(_COBOL_PROGRAM_ID_RE.finditer(code, 0, header.start()))), None)
            if program is None:
                loc = sum(1 for line in body.splitlines() if line.strip())
                end_line = offset + code.count("\n", 0, period.end() + len(body.rstrip())) + 1
                sat, _ = self._calculate_block_metrics(
                    "__global_context__", body, loc, start_line, end_line, rules, period.end(), bound
                )
                if not sat.get("calls_out_to") and not sat.get("transfers_to"):
                    continue
                for weight in ("magnitude", "mag", "impact"):
                    sat[weight] = 0.0  # type: ignore[literal-required]
                sat["calls_only"] = True
                sat["references_to"] = []
                sat["references_qualifiers"] = {}
                units.append(sat)
                continue
            block = code[header.start() : bound].rstrip()
            loc = block.count("\n") + 1
            sat, mag = self._calculate_block_metrics(
                program.group(1).upper(),
                block,
                loc,
                start_line,
                start_line + loc - 1,
                rules,
                header.start(),
                header.start() + len(block),
                spatial_map,
                args_search_text=code[header.start() : period.end()],
            )
            sat["def_shape"] = COBOL_MAIN_LINE_SHAPE
            units.append(sat)
            impact += mag
        return units, impact

    @staticmethod
    def _cobol_entry_unit_starts(code: str, functions: list[FunctionNode]) -> frozenset[int]:
        """#7206: `start_idx` of every unit a PROCEDURE DIVISION falls into.

        Control enters a program at the first unit after the header when no
        statement sits between the header's separator period and it (else the
        main line is the entry, #4302): that paragraph or section is reached
        with no PERFORM naming it. A first SECTION is entered together with its
        first paragraph, when the section header's own sentence is followed
        straight by it. Per program: a nested or sibling program ends at its
        `END PROGRAM` / next header (`_COBOL_UNIT_END_RE`) and has its own entry.
        Fall-through from a predecessor stays out of scope.
        """
        unit_starts = sorted({int(f["start_idx"]) for f in functions if isinstance(f.get("start_idx"), int)})
        entries: set[int] = set()
        for header in _COBOL_PROCEDURE_DIVISION_RE.finditer(code):
            first = next((u for u in unit_starts if u >= header.end()), None)
            if first is None:
                continue
            if _COBOL_UNIT_END_RE.search(code, header.end(), first):
                continue
            period = _COBOL_SEPARATOR_PERIOD_RE.search(code, header.end(), first)
            if period is None or code[period.end() : first].strip():
                continue
            entries.add(first)
            header_end = _COBOL_SEPARATOR_PERIOD_RE.search(code, first)
            if header_end is None or not _COBOL_SECTION_HEADER_RE.match(code, first, header_end.start()):
                continue
            after = next((u for u in unit_starts if u > first), None)
            if after is not None and not code[header_end.end() : after].strip():
                entries.add(after)
        return frozenset(entries)

    @staticmethod
    def _module_text(code: str, satellites: list[FunctionNode]) -> str:
        """`code` with every sliced unit's span and each `class Name` header's name blanked."""
        spans = sorted(
            (int(s["start_idx"]), int(s["end_idx"]))
            for s in satellites
            if isinstance(s.get("start_idx"), int)
            and isinstance(s.get("end_idx"), int)
            and s["end_idx"] > s["start_idx"]
        )
        parts: list[str] = []
        prev = 0
        for a, b in spans:
            if b <= prev:
                continue
            a = max(a, prev)
            parts.append(code[prev:a])
            parts.append(_NON_NEWLINE.sub(" ", code[a:b]))
            prev = b
        parts.append(code[prev:])
        return _MODULE_CLASS_HEADER.sub(lambda m: m.group(1) + " " * len(m.group(2)), "".join(parts))

    def _js_module_text(self, text: str) -> str:
        """JS/TS module text without what no slicer took as a unit but is not module code either (#10124).

        Blanked, so no call in them is credited to the module (C8: dropped, never given a wrong caller): an unsliced
        method or named function (`@Input() set v(x) {`, `'a b'() {`), header and body; a bare decorator; a `declare`
        block (ambient: no code runs); a bodiless signature (`constructor(x);`, `abstract f();`, `f(): T;`).
        One pass over an index-aligned literal-shielded copy, each look-around bounded.
        """
        safe = self._build_brace_safe_stream(text, self.primary_lang_id)
        pairs = template_holes._js_bracket_pairs(safe)
        spans: list[tuple[int, int]] = []
        # A bare decorator is a reference; `@x(...)` is a call the class definition makes, so it stays.
        spans.extend(m.span() for m in _JS_DECORATOR.finditer(safe) if safe[m.end() : m.end() + 1] != "(")
        spans.extend(
            (m.start(), pairs.get(m.end() - 1, m.end() - 1) + 1)
            for pattern in (_JS_CONSTRUCTOR, _JS_DECLARE_BLOCK)
            for m in pattern.finditer(safe)
        )
        for opener, closer in pairs.items():
            if safe[opener] != "(":
                continue
            body = _js_body_brace(safe, closer + 1, pairs)
            if body is None and not _js_is_signature(safe, opener, closer):
                continue
            start = _js_definition_start(text, safe, opener)
            if start is not None:
                spans.append((start, (closer if body is None else pairs[body]) + 1))
        parts: list[str] = []
        prev = 0
        for a, b in sorted(spans):
            if b <= prev:
                continue
            a = max(a, prev)
            parts.append(text[prev:a])
            parts.append(_NON_NEWLINE.sub(" ", text[a:b]))
            prev = b
        parts.append(text[prev:])
        return "".join(parts)

    def _slice_by_keywords(
        self,
        code: str,
        lang_id: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE D] - Semantic Handshake Stack (Shell, Ruby, Lua)."""
        self.logger.debug(f"[DIAGNOSTIC] Mode D: Initiating _slice_by_keywords for {lang_id}")
        config = ScopeParsingRegistry.get_config(lang_id)
        if not config:
            return self._slice_by_braces(code, lang_id, rules, offset, spatial_map)

        flags = re.IGNORECASE if config.get("ignore_case") else 0
        open_pattern = re.compile("|".join(config["openers"]), flags)
        close_pattern = re.compile("|".join(config["closers"]), flags)

        class_opener = config.get("class_opener")
        class_opener_pattern = re.compile(class_opener, flags) if class_opener else None

        # #2438: a complete one-liner `function foo (...) ... end` now gets its
        # own FunctionNode from the function_opener pass below. The
        # Anonymous_Block name-borrow fallback must therefore NOT reach back
        # past one and reuse its name for an unrelated anonymous closure on the
        # next line (`local function foo (i) ... end` \n `local f =
        # coroutine.wrap(function () ... end)` -> the wrap closure was being
        # mislabeled `foo`). lua-scoped, mirrors the function_opener gate.
        _fo = config.get("function_opener")
        # #10709: `name = function() end` names its own function too, never the block below it.
        oneliner_decl_pattern = (
            re.compile(rf"{_fo}|=[ \t]*function\b", flags)
            if _fo and ScopeParsingRegistry._ALIASES.get(lang_id.lower(), lang_id.lower()) == "lua"
            else None
        )

        satellites = []
        sum_fxn_impact = 0.0

        global_dust = []
        current_satellite = []

        stack_depth = 0
        satellite_name = "Main"
        is_current_satellite_class = False

        # 1. Apply the comprehensive Atomic Literal Shield
        # #1184: comment-stripping now happens INSIDE _apply_literal_shield,
        # in the same pass as string-shielding -- see that method's
        # docstring/comments for why a separate later pass was unsafe.
        # #1266: this call used to drop `lang_id` entirely (always passing
        # the implicit `None` default), which silently disabled BOTH the
        # heredoc-protection branch for ruby/perl/elixir/the Bourne-family shell
        # id (each explicitly gated on `lang_id in [...]`, never actually reachable)
        # and, now, MATLAB's `%`-comment-marker resolution. Passing it
        # through is a strict correctness fix -- verified via
        # `crucible_check.py` to change nothing for the languages other than
        # matlab (their gates were already vacuous, now genuinely active with
        # no observed corpus diff).
        # #10123: ruby / crystal literal text the legacy shield reads as code (a quoted `<<~'TAG'` body, a multi-line
        # string, crystal `%w[]` and regex text) is blanked first, as the call and import scans already do. Line count is kept.
        if lang_id in ("ruby", "crystal"):
            safe_code = self._apply_literal_shield(template_holes.blank_literal_text(code, lang_id), lang_id)
        else:
            safe_code = self._apply_literal_shield(code, lang_id)

        # 2. Split both into parallel arrays
        original_lines = code.splitlines(keepends=True)
        safe_lines = safe_code.splitlines(keepends=True)

        total_lines = len(original_lines)
        self.logger.debug(f"[DIAGNOSTIC] Mode D: Traversing {total_lines} lines...")

        current_line_offset = offset
        sat_start_line = offset + 1
        current_char_offset = 0
        sat_start_char = 0

        lang_key = ScopeParsingRegistry._ALIASES.get(lang_id.lower(), lang_id.lower())

        # #1262: precompute every line's net scope-depth change (and the char
        # offset it starts at) ONCE, up front -- the primary top-level scan
        # below and the nested-function-opener scan further down both need
        # identical per-line bookkeeping (including the Ruby/Elixir inline-
        # modifier guard), and computing it twice would risk the two scans
        # silently drifting out of sync.
        net_changes: list[int] = []
        # #3339: char offsets index `code`, not `safe_code` -- every consumer
        # slices `code_stream` and bisects `spatial_map` with them, and the
        # shield collapses each string literal to `""`, so a `safe_line` is
        # shorter than its original. Measuring safe lines slid each nested span
        # back by every string char above it (cosmopolitan/heavy.lua `aux`
        # started 468 chars early).
        line_char_starts: list[int] = []
        running_char_offset = 0
        matlab_scope_lines: list[str] | None = None
        if lang_key == "matlab":
            for line_idx, safe_line in enumerate(safe_lines):
                line_char_starts.append(running_char_offset)
                running_char_offset += len(original_lines[line_idx]) if line_idx < total_lines else len(safe_line)
            net_changes, matlab_scope_lines = _matlab_scope_net_changes(safe_lines)
        else:
            for line_idx, safe_line in enumerate(safe_lines):
                line_char_starts.append(running_char_offset)
                running_char_offset += len(original_lines[line_idx]) if line_idx < total_lines else len(safe_line)

                opens = len(open_pattern.findall(safe_line))
                closes = len(close_pattern.findall(safe_line))

                # #2410: The LiveCode `if ... then <statement>` One-Liner Guard.
                # `if COND then doThis` (a real statement after `then`, same line) is
                # a complete one-liner with no `end if` -- it must not open a scope.
                # `if COND then` (nothing but whitespace/comment after `then`) and
                # `if COND` (multi-line condition, `then` still to come) are block
                # headers and keep their open. Only the `if` opener is ambiguous this
                # way; `repeat`/`switch`/`try`/`unsafe`/handler headers are always
                # block form in LiveCode.
                if lang_key == "livecode" and opens > 0 and re.match(r"[ \t]*+if\b", safe_line, re.IGNORECASE):
                    after_then = re.search(r"\bthen\b(.*)$", safe_line, re.IGNORECASE)
                    if after_then:
                        tail = after_then.group(1).strip()
                        if tail and not tail.startswith(("--", "//", "#", "/*")):
                            opens -= 1

                # #2405: The Shell Brace-Block Guard (SerenityOS `/bin/Shell` and any
                # `{ }`-delimited shell dialect). POSIX `if`/`for`/`while`/`until`
                # scopes close with `fi`/`done`; SerenityOS Shell writes
                # `if cond { ... }` / `for x in ... { ... }` with NO `then`/`do`/
                # `fi`/`done`, so on such a header line BOTH the keyword (+1) and the
                # trailing `{` (+1) fire but only the later `}` (-1) ever closes -- a
                # permanent +1 desync per block that swallows the rest of the file.
                # When a loop/conditional keyword sits on a line that ENDS in a bare
                # `{` block opener, the brace pair owns that scope; drop the keyword's
                # contribution. Safe for POSIX: a POSIX `if`/`for` header never ends
                # in a bare `{` (a `{ ...; }` command group is its own balanced pair).
                if (
                    lang_key == "shell"
                    and opens > 0
                    and re.search(r"(?<![\w=\-])(?:if|while|until|for)(?![\w=\-]).*\{[ \t]*$", safe_line)
                ):
                    opens -= 1

                # #2459: The Shell Command-Position Guard. `if`/`while`/`until`/`for`/
                # `case` are shell reserved words ONLY as the first token of a simple
                # command. As a plain argument word -- quoted OR unquoted (`echo
                # "could not determine ULP limit for $routine"`) -- the keyword is
                # not a scope opener, but `open_pattern`'s `(?<![\w=\-])for(?![\w=\-])`
                # still counts it, permanently desyncing the Mode-D depth stack for
                # the rest of the enclosing function (`freebsd-src/runulp.sh::t` was
                # emitted as `t_[Truncated]`). Recount only the command-position
                # occurrences -- line start, or right after a command separator
                # (`;`/`|`/`&`/`(`/backtick/`&&`/`||`) or `then`/`do`/`else`/`elif`.
                if lang_key == "shell" and opens > 0:
                    kw = r"(?<![\w=\-])(?:if|while|until|for|case)(?![\w=\-])"
                    non_cmd = len(re.findall(kw, safe_line)) - len(
                        re.findall(
                            r"(?:^[ \t]*+|(?:(?<![ \t])|(?![ \t]))[ \t]*+(?:[;&|(`]|&&|\|\||\bthen\b|\bdo\b|\belse\b|\belif\b)[ \t]*+)"
                            + kw,
                            safe_line,
                        )
                    )
                    if non_cmd > 0:
                        opens -= non_cmd

                # The Ruby/Elixir Inline Modifier Guard
                if lang_key in ["ruby", "crystal", "elixir"] and opens > 0:
                    # Find all valid condition keywords on the line
                    inline_mods = len(re.findall(r"(?<![:.])\b(if|unless|while|until)\b(?!:)", safe_line))

                    if inline_mods > 0:
                        # Check if one of them is the actual start of the statement
                        # (#3814: `नाम = if cond` assigns to a UAX #31 name)
                        if re.search(
                            r"^\s*(?:[" + ID_CONTINUE + r"@.\[\]]+\s*=\s*)?(?:if|unless|while|until)\b",
                            safe_line,
                        ):
                            # Subtract all EXCEPT the one that started the line
                            opens -= inline_mods - 1
                        else:
                            # ALL of them are trailing modifiers (e.g., `return true if x unless y`)
                            opens -= inline_mods

                net_changes.append(opens - closes)

        def _extract_mode_d_name(line_idx: int, s_line: str) -> str:
            if lang_key == "matlab" and s_line.rstrip(" \t\r\n").endswith("..."):
                parts = [s_line.rstrip(" \t\r\n")[:-3]]
                k = line_idx + 1
                while k < len(safe_lines) and k <= line_idx + 5:
                    nxt = safe_lines[k].rstrip(" \t\r\n")
                    if nxt.endswith("..."):
                        parts.append(nxt[:-3])
                        k += 1
                    else:
                        parts.append(nxt)
                        break
                return self._extract_semantic_name(" ".join(parts), lang_key)
            return self._extract_semantic_name(s_line, lang_key)

        # #10128: a ruby endless `def x = expr` has no `end`: head line index -> last line of its body.
        endless = ruby_endless.endless_methods(original_lines, safe_lines, net_changes) if lang_key == "ruby" else {}

        # #10123: line index -> (name, brace block?) of each ruby `define_method` body.
        define_heads: dict[int, tuple[str, bool]] = {}
        if lang_key == "ruby":
            for k, (line, safe) in enumerate(zip(original_lines, safe_lines, strict=True)):
                head = _ruby_define_method_head(line, safe)
                if head is not None:
                    define_heads[k] = head

        # A top-level body closed on its line, or held in braces, opens no scope: its lines are the unit's, not
        # `__global_context__`'s.
        # Bounds each individual trace here and in the nested pass below, so a pathological file (thousands of
        # unclosed/unbalanced "def" lines) can't turn this into an O(n^2) scan, like Mode B's bounded search_limit.
        max_trace_lines = 2000
        define_lines: set[int] = set()
        for k, (_, brace) in define_heads.items():
            if net_changes[k] > 0:
                continue
            depth = 0
            for j in range(k, min(len(safe_lines), k + max_trace_lines)):
                define_lines.add(j)
                depth += safe_lines[j].count("{") - safe_lines[j].count("}") if brace else 0
                if depth <= 0:
                    break
        for k, last in endless.items():
            if net_changes[k] <= 0:
                define_lines.update(range(k, last + 1))

        # #10703: a one-line definition (`f(x) = g(x)`) is recovered as its own unit below: its lines are the unit's,
        # not `__global_context__`'s (the module would otherwise call what the definition calls).
        if config.get("oneline_opener"):
            oneline_head = re.compile(config["oneline_opener"], flags)
            skip_to = 0
            for k in range(len(safe_lines)):
                if net_changes[k] > 0 or k < skip_to:
                    continue
                head_text = safe_lines[k]
                if head_text.count("(") > head_text.count(")"):
                    head_text = "".join(safe_lines[k : k + 40])
                om = oneline_head.match(head_text)
                if om:
                    last = k + head_text.count("\n", 0, om.end())
                    define_lines.update(range(k, last + 1))
                    skip_to = last + 1

        block_join_sep = "" if lang_key == "matlab" else "\n"
        matlab_func_top = re.compile(r"^[ \t]*function\b") if lang_key == "matlab" else None

        # 3. Zip them together. We scan the safe_line for triggers, but save the orig_line into the satellite.
        depth_before_line: list[int] = []
        past_safe_lines: list[str] = []
        for idx, (orig_line, safe_line, net_change) in enumerate(
            zip(original_lines, safe_lines, net_changes, strict=True)
        ):
            depth_before_line.append(stack_depth)

            if stack_depth == 0:
                if net_change > 0:
                    satellite_name = (
                        define_heads[idx][0] if idx in define_heads else _extract_mode_d_name(idx, safe_line)
                    )
                    # #2758: index of the line the name was recovered FROM, when
                    # that is not the opener line itself.
                    decl_line_idx = None
                    if satellite_name == "Anonymous_Block" and lang_key != "matlab":
                        for past_idx in range(len(past_safe_lines) - 1, -1, -1):
                            past_safe = past_safe_lines[past_idx]
                            if past_safe.strip():
                                # #2438: skip a self-contained one-liner
                                # declaration -- its name belongs to its own node.
                                if (
                                    oneliner_decl_pattern is not None
                                    and oneliner_decl_pattern.search(past_safe)
                                    and re.search(r"\bend\b", past_safe)
                                ):
                                    break
                                # #6266: a shell `name() { cmd; }` closed on its own line (#5640) is not the declaration
                                # of the nameless block below it (`if ! up; then`), whatever the name it carries.
                                if lang_key == "shell" and _SHELL_ONELINE_FUNCTION.match(past_safe):
                                    break
                                fallback = self._extract_semantic_name(past_safe, lang_key)
                                if fallback != "Anonymous_Block":
                                    satellite_name = fallback
                                    decl_line_idx = past_idx
                                break
                    current_satellite = [orig_line]
                    is_current_satellite_class = (
                        bool(class_opener_pattern.search(safe_line)) if class_opener_pattern else False
                    )
                    stack_depth += net_change
                    # #2758: anchor the node where it is DECLARED, not where its
                    # body happens to open. Mode D's openers include the bare
                    # brace, so a K&R-style declaration (`f_create_role()` on one
                    # line, `{` on the next -- how curl's own initscript.sh is
                    # written throughout) reported start_line on the brace. The
                    # lookback above already had to walk back to find the name;
                    # it recovered the name and left the position behind.
                    #
                    # This moves only the ANCHOR, never the satellite's text:
                    # `current_satellite` still begins at the opener, so `loc`,
                    # `args` and the per-function hit_vector are untouched, and
                    # the declaration line's own keywords stay where they are.
                    # Safe here specifically because Mode D computes
                    # `sat_end_line` independently (see below) rather than as
                    # `start_line + loc - 1` the way the brace/label modes do --
                    # so the span EXTENDS backwards over the declaration instead
                    # of sliding one line earlier.
                    sat_start_line = (
                        offset + decl_line_idx + 1 if decl_line_idx is not None else current_line_offset + 1
                    )
                    # `sat_start_char` deliberately does NOT follow it. The char
                    # pair is not metadata: `_calculate_block_metrics` slices the
                    # file's `spatial_map` with `bisect(indices, start_char)`, so
                    # moving it re-attributes every signal between the
                    # declaration and the opener into this function. Measured
                    # when this fix first moved both: `versioned_copy` in
                    # curl/initscript.sh went from 0 to 36 control-flow branches.
                    # The line anchor is what the recorders and SARIF report and
                    # what `spatial_correlation` scopes on; the char pair stays
                    # the block's own coordinates.
                    sat_start_char = current_char_offset
                elif lang_key == "shell" and _SHELL_ONELINE_FUNCTION.match(safe_line):
                    # #5640: `name() { cmd; }` opens and closes on one line (net 0), so it never
                    # became a unit and its calls were read as top-level code.
                    block = orig_line.strip()
                    sat, mag = self._calculate_block_metrics(
                        self._extract_semantic_name(safe_line, lang_key),
                        block,
                        1,
                        current_line_offset + 1,
                        current_line_offset + 1,
                        rules,
                        current_char_offset,
                        current_char_offset + len(orig_line),
                        spatial_map,
                    )
                    satellites.append(sat)
                    sum_fxn_impact += mag
                elif (
                    matlab_func_top is not None
                    and net_change == 0
                    and matlab_func_top.search(matlab_scope_lines[idx] if matlab_scope_lines is not None else safe_line)
                ):
                    block = orig_line.strip()
                    sat, mag = self._calculate_block_metrics(
                        _extract_mode_d_name(idx, safe_line),
                        block,
                        1,
                        current_line_offset + 1,
                        current_line_offset + 1,
                        rules,
                        current_char_offset,
                        current_char_offset + len(orig_line),
                        spatial_map,
                    )
                    satellites.append(sat)
                    sum_fxn_impact += mag
                else:
                    if idx not in define_lines:
                        global_dust.append(orig_line)
                    stack_depth = max(0, stack_depth + net_change)
            else:
                current_satellite.append(orig_line)
                stack_depth += net_change

                # Check against MAX_DEPTH to prevent infinite saturation overflow
                if stack_depth > self.MAX_DEPTH:
                    self.logger.warning(
                        f"[DIAGNOSTIC] Mode D: Max depth ({self.MAX_DEPTH}) exceeded in {satellite_name}. Clamping."
                    )
                    stack_depth = self.MAX_DEPTH

                if stack_depth <= 0:
                    block = block_join_sep.join(current_satellite).strip()
                    if block and not is_current_satellite_class:
                        loc = max(len(current_satellite), 1)
                        sat_end_line = current_line_offset + 1
                        sat_end_char = current_char_offset + len(orig_line)
                        sat, mag = self._calculate_block_metrics(
                            satellite_name,
                            block,
                            loc,
                            sat_start_line,
                            sat_end_line,
                            rules,
                            sat_start_char,
                            sat_end_char,
                            spatial_map,
                        )
                        satellites.append(sat)
                        sum_fxn_impact += mag

                    current_satellite = []
                    satellite_name = "Main"
                    stack_depth = 0
                    is_current_satellite_class = False

            current_line_offset += 1
            current_char_offset += len(orig_line)
            past_safe_lines.append(safe_line)

        self.logger.debug("[DIAGNOSTIC] Mode D: Finished traversing. Processing remnants...")

        if stack_depth > 0 and current_satellite:
            block = block_join_sep.join(current_satellite).strip()
            if block and not is_current_satellite_class:
                loc = max(len(current_satellite), 1)
                # #1266: MATLAB's language rule permits the LAST (or every)
                # function in a file to omit its closing `end` entirely when
                # no local function in the same file uses one either -- a
                # common, legitimate idiom in real corpus code (confirmed:
                # eeglab's eeg_eval.m), not a malformed/pathological file the
                # way an unclosed `if`/`for`/`while` block would be. Only
                # suppress the "_[Truncated]" anomaly marker when the unclosed
                # scope was opened by a real `function` line (i.e. got a real
                # name from `_extract_semantic_name`, not the generic
                # "Anonymous_Block" fallback control-flow openers still get)
                # -- an unclosed non-function block is still worth flagging.
                is_matlab_eof_function = lang_id == "matlab" and satellite_name not in ("Anonymous_Block", "Main")

                # #2405: blast-radius containment. In the keyword-scoped shell /
                # ruby / lua / elixir dialects, a single opener/closer desync (a
                # SerenityOS `{`-block, a bare keyword used as a plain word in an
                # argument, ...) leaves one scope open all the way to EOF -- so
                # this remnant `block` can be almost the whole file, and emitting
                # it as ONE `<name>_[Truncated]` satellite silently hides every
                # real function defined after the desync point. Re-scan the
                # swallowed span for `func_start` matches (Mode-A greedy label
                # slice) and emit those individually; only the first recovered
                # function keeps the `_[Truncated]` marker (the unclosed scope is
                # at or before it). Scoped to these four dialects deliberately:
                # matlab's trailing-`function`-without-`end` is a legitimate
                # idiom (#1266), not a desync, and vb/livecode don't hit this.
                recovered: list[FunctionNode] = []
                rec_mag = 0.0
                if lang_key in ("shell", "ruby", "crystal", "lua", "elixir"):
                    recovered, rec_mag = self._slice_by_labels(block, rules, sat_start_line - 1, spatial_map)

                if len(recovered) > 1:
                    if not recovered[0].get("name", "").endswith("_[Truncated]"):
                        recovered[0]["name"] = recovered[0].get("name", satellite_name) + "_[Truncated]"
                    satellites.extend(recovered)
                    sum_fxn_impact += rec_mag
                else:
                    final_name = satellite_name if is_matlab_eof_function else satellite_name + "_[Truncated]"
                    sat, mag = self._calculate_block_metrics(
                        final_name,
                        block,
                        loc,
                        sat_start_line,
                        current_line_offset,
                        rules,
                        sat_start_char,
                        current_char_offset,
                        spatial_map,
                    )
                    satellites.append(sat)
                    sum_fxn_impact += mag

        if global_dust and "".join(global_dust).strip():
            block = "\n".join(global_dust).strip()
            if block:
                loc = max(len(global_dust), 1)
                sat, mag = self._calculate_block_metrics(
                    "__global_context__",
                    block,
                    loc,
                    offset + 1,
                    current_line_offset,
                    rules,
                )
                satellites.append(sat)
                sum_fxn_impact += mag

        # #1262: the stack-depth counter above only ever emits a satellite
        # for the OUTERMOST scope open at any given point -- once inside a
        # class/module body (stack_depth > 0), a further "def" just adjusts
        # the shared depth counter and gets folded into the enclosing
        # satellite's text instead of becoming its own FunctionNode. That's
        # correct for plain control-flow openers (if/while/... were never
        # meant to produce their own satellite either), but it silently
        # swallowed virtually every real Ruby method, since almost none are
        # defined outside a class/module body -- confirmed against the
        # language-crucible corpus: 0/117 real methods detected. Mirrors how
        # Mode B (_slice_by_braces) finds every func_start match independently
        # and resolves its own end via balanced-brace search regardless of
        # nesting (see the #1041 comment on that method) -- same idea here,
        # just keyword-balanced instead of brace-balanced, gated behind the
        # language config's "function_opener" so shell/lua/vb/elixir (not
        # audited against a corpus yet) keep their exact existing behavior.
        function_opener = config.get("function_opener")
        if function_opener:
            function_opener_pattern = re.compile(function_opener, flags)
            n = len(original_lines)
            head_continuation = bool(config.get("head_continuation"))

            # #2438: at top level the primary scan above already emits a satellite
            # for every opener whose net scope change is positive (a real
            # multi-line declaration). It does NOT emit a ONE-LINER `function f
            # (...) ... end` -- opener and closer cancel to net <= 0 on the same
            # line, so it lands in `global_dust` and never becomes its own
            # FunctionNode. Lua's corpus is full of these (`calls.lua`: `function
            # a:x (x) return x+self.i end`, `local function ret2 (a,b) return a,b
            # end`, redefinitions like `function deep (n) ... end`). Recover them
            # via the `lua and net_changes[i] <= 0` exception below. Scoped to
            # lua: ruby/matlab/livecode also carry a `function_opener` but their
            # one-liner forms aren't corpus-audited yet, so they keep the strict
            # depth>0 gate.
            oneline_src = config.get("oneline_opener")
            oneline_pattern = re.compile(oneline_src, flags) if oneline_src else None
            oneline_resume = 0
            for i in range(n):
                if oneline_pattern is not None and net_changes[i] <= 0 and i >= oneline_resume:
                    # #9200: a head whose parameter list spans lines (`Base.push!(df, row;` ... `) =`) is matched over
                    # the joined lines (capped); the one-liner pattern matches one line when its parens close.
                    head_text = safe_lines[i]
                    if head_text.count("(") > head_text.count(")"):
                        head_text = "".join(safe_lines[i : i + 40])  # keepends lines
                    om = oneline_pattern.match(head_text)
                    if om:
                        # #9200: the definition is its own node (its head lines), at any depth (a module wraps most files).
                        last = i + head_text.count("\n", 0, om.end())
                        oneline_resume = last + 1
                        line = block_join_sep.join(original_lines[i : last + 1]).strip()
                        sat, mag = self._calculate_block_metrics(
                            om.group(1).rsplit(".", 1)[-1],
                            line,
                            last - i + 1,
                            offset + i + 1,
                            offset + last + 1,
                            rules,
                            line_char_starts[i],
                            line_char_starts[last] + len(original_lines[last]),
                            spatial_map,
                        )
                        satellites.append(sat)
                        sum_fxn_impact += mag
                        continue
                define_head = define_heads.get(i)
                endless_end = endless.get(i)
                # A lua one-liner, a top-level `define_method` closed on its line and an endless method open no scope,
                # so the primary scan above gave them no node.
                if depth_before_line[i] <= 0 and not (
                    (lang_key == "lua" or define_head is not None or endless_end is not None) and net_changes[i] <= 0
                ):
                    continue
                opener_line = matlab_scope_lines[i] if matlab_scope_lines is not None else safe_lines[i]
                if define_head is None and not function_opener_pattern.search(opener_line):
                    continue
                brace_body = define_head is not None and define_head[1]

                local_depth = 0
                block_lines: list[str] = []
                j = i
                trace_limit = min(n, i + max_trace_lines)
                if endless_end is not None:  # the body is already bounded: nothing to trace
                    block_lines = original_lines[i : endless_end + 1]
                    j = trace_limit = endless_end + 1
                while j < trace_limit:
                    # #10123: a `define_method(:a) { ... }` body ends where its braces balance.
                    local_depth += safe_lines[j].count("{") - safe_lines[j].count("}") if brace_body else net_changes[j]
                    block_lines.append(original_lines[j])
                    if local_depth <= 0:
                        if head_continuation and j + 1 < trace_limit and self._head_continues(safe_lines, i, j, n):
                            j += 1
                            continue
                        break
                    j += 1
                else:
                    j -= 1  # trace_limit reached without closing -- treat as truncated at the last line scanned

                block = block_join_sep.join(block_lines).strip()
                if not block:
                    continue

                name = define_head[0] if define_head else _extract_mode_d_name(i, safe_lines[i]) or "Main"
                loc = max(len(block_lines), 1)
                nested_start_line = offset + i + 1
                nested_end_line = offset + j + 1
                nested_start_char = line_char_starts[i]
                nested_end_char = line_char_starts[j] + len(original_lines[j])

                sat, mag = self._calculate_block_metrics(
                    name,
                    block,
                    loc,
                    nested_start_line,
                    nested_end_line,
                    rules,
                    nested_start_char,
                    nested_end_char,
                    spatial_map,
                )
                satellites.append(sat)
                sum_fxn_impact += mag

        self.logger.debug(f"[DIAGNOSTIC] Mode D: Extracted {len(satellites)} satellites.")
        return satellites, sum_fxn_impact

    @staticmethod
    def _head_continues(safe_lines: list[str], i: int, j: int, n: int) -> bool:
        """#8922: True when the declaration head on lines i..j is unfinished (no `do` yet): an open
        parenthesis, a trailing comma, or a next line that starts with `when`."""
        head = "\n".join(safe_lines[i : j + 1])
        if re.search(r"\bdo\b", head):
            return False
        if head.count("(") > head.count(")") or head.rstrip().endswith(","):
            return True
        k = j + 1
        while k < n and not safe_lines[k].strip():
            k += 1
        return k < n and re.match(r"[ \t]*+when\b", safe_lines[k]) is not None

    def _slice_by_terminator(
        self,
        code: str,
        lang_id: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE E] - Terminator Cleaving (SQL, Erlang, Prolog)."""
        config = ScopeParsingRegistry.get_config(lang_id)
        if not config:
            return self._slice_by_braces(code, lang_id, rules, offset, spatial_map)

        terminator_pattern = re.compile(config["terminator"])
        igniter_pattern = re.compile(config["igniter"], re.IGNORECASE)

        satellites = []
        sum_fxn_impact = 0.0
        current_satellite = []
        satellite_name = "Declarative_Block"
        # #3293: see _MODE_E_NAMED_ROUTINE_LANGS.
        routine_start = rules.get("func_start") if lang_id in _MODE_E_NAMED_ROUTINE_LANGS else None
        in_routine = False
        routine_depth = 0
        dollar_tag: str | None = None

        is_orbiting = False
        sat_start_line = offset + 1
        current_line_offset = offset
        current_char_offset = 0
        sat_start_char = 0

        # 1. Apply the shield to the ENTIRE string, preserving newline counts.
        # This prevents multi-line strings from collapsing the parallel line iteration.
        # #1184: strings and comments are shielded in ONE combined-alternation
        # pass, not sequential independent re.sub calls -- a separate LATER
        # comment-strip pass (the old approach) let an English contraction
        # apostrophe inside a "--"/"%" comment (it's, doesn't) get treated as
        # a real string-open quote by the single-quote pass that ran before
        # it, pairing with whatever "'" came next anywhere later in the code
        # and blanking out entire real statements (including igniter
        # keywords like CREATE PROCEDURE) in between. One combined pass lets
        # whichever construct starts first at a given position atomically
        # claim its whole span, so a comment's apostrophe is never
        # independently reconsidered as a string delimiter. Same fix as
        # `_build_indentation_safe_stream` / `_apply_literal_shield`.
        def preserve_newlines(m):
            if m.lastgroup == "line_comment":
                return ""
            if m.lastgroup == "block_comment":
                return "\n" * m.group(0).count("\n")
            return '""' + "\n" * m.group(0).count("\n")

        # #5736: SQL's `/* ... */` is one comment, so a `;` or `CREATE` inside a license header
        # neither ends nor ignites a statement. Scoped to SQL: erlang's `/` and prolog's own
        # comment handling are unchanged. A comment is matched before a quote inside it.
        sql_block_comment = (
            r"(?P<block_comment>/\*.*?\*/)|"
            if "sql" in ScopeParsingRegistry._ALIASES.get(lang_id.lower(), lang_id.lower())
            else ""
        )
        safe_code = re.sub(
            sql_block_comment + r'"(?:\\.|[^"\\])*"|'
            r"'(?:\\.|[^'\\])*'|"
            r"`(?:\\.|[^`\\])*`|"
            r"(?P<line_comment>--|%)[^\n]*",
            preserve_newlines,
            code,
            flags=re.DOTALL,
        )

        # 2. Split both into parallel arrays
        original_lines = code.splitlines(keepends=True)
        safe_lines = safe_code.splitlines(keepends=True)

        # 3. Zip them together. We scan the safe_line for igniters/terminators,
        # but save the orig_line into the satellite block.
        for orig_line, safe_line in zip(original_lines, safe_lines, strict=True):
            current_line_offset += 1

            if not safe_line.strip() and not is_orbiting:
                sat_start_line = current_line_offset + 1
                current_char_offset += len(orig_line)
                continue

            # Check for block ignition
            if not is_orbiting:
                is_orbiting = True
                sat_start_char = current_char_offset
                match = igniter_pattern.search(safe_line)
                if match:
                    lang_key = ScopeParsingRegistry._ALIASES.get(lang_id.lower(), lang_id.lower())
                    satellite_name = (
                        f"{match.group(1).upper()}_Statement" if "sql" in lang_key else match.group(0).strip()
                    )
                    satellite_name = re.sub(r"[^a-zA-Z0-9_]", "", satellite_name)
                    # #3293: matched on the ORIGINAL text -- the shielded copy blanks
                    # a delimited identifier (`"MY PROC"`) to `""`.
                    routine = routine_start.match(code, sat_start_char) if routine_start else None
                    if routine and routine.group(1):
                        routine_name = routine.group(1)
                        if len(routine_name) >= 2 and routine_name[0] == routine_name[-1] == '"':
                            routine_name = routine_name[1:-1]
                        satellite_name = routine_name
                        in_routine = True
                        routine_depth = 0
                        dollar_tag = None

            # Build the block using the unaltered original line
            current_satellite.append(orig_line)

            # #3293: inside a named routine, only a terminator at block depth 0
            # ends it. Depth is tracked per line; a terminator on a line that
            # closes the outermost block (`END;`, `END P1;`) is at depth 0.
            terminates = bool(terminator_pattern.search(safe_line))
            if in_routine:
                # #5622: a PostgreSQL `$$` / `$tag$` body is one quoted string, so its
                # inner `;` and BEGIN/END never move the routine depth; the routine
                # can end only once the opening tag has been closed again.
                for tok in _SQL_ROUTINE_DEPTH_TOKEN.finditer(safe_line):
                    if tok.group(3):
                        dollar_tag = None if dollar_tag == tok.group(3) else (dollar_tag or tok.group(3))
                    elif dollar_tag:
                        continue
                    elif (tok.group(1) or "").upper() == "CASE" or (tok.group(2) or "").upper() == "END":
                        routine_depth = max(0, routine_depth - 1)
                    elif (tok.group(2) or "").upper() in ("BEGIN", "CASE"):
                        routine_depth += 1
                terminates = terminates and routine_depth == 0 and dollar_tag is None

            # The Guillotine Drop (Evaluate the safe_line for the terminator)
            if terminates:
                block = "\n".join(current_satellite).strip()
                if block:
                    loc = max(len(current_satellite), 1)
                    sat_end_line = current_line_offset
                    sat_end_char = current_char_offset + len(orig_line)
                    sat, mag = self._calculate_block_metrics(
                        satellite_name,
                        block,
                        loc,
                        sat_start_line,
                        sat_end_line,
                        rules,
                        sat_start_char,
                        sat_end_char,
                        spatial_map,
                    )
                    if lang_id == "erlang" and satellite_name != "Declarative_Block":
                        # #8923: the `-spec` above a function sits outside its unit.
                        attrs = _erlang_leading_attributes(code, sat_start_char, rules.get("decorators"))
                        if attrs:
                            sat["hit_vector"]["decorators"] = sat["hit_vector"].get("decorators", 0) + attrs
                    satellites.append(sat)
                    sum_fxn_impact += mag

                # Reset for the next orbit
                current_satellite = []
                satellite_name = "Declarative_Block"
                in_routine = False
                is_orbiting = False
                sat_start_line = current_line_offset + 1

            current_char_offset += len(orig_line)

        # Process Remnants (Unterminated blocks at the end of the file)
        if current_satellite and "".join(current_satellite).strip():
            block = "\n".join(current_satellite).strip()
            if block:
                loc = max(len(current_satellite), 1)
                sat, mag = self._calculate_block_metrics(
                    satellite_name + "_[Unterminated]",
                    block,
                    loc,
                    sat_start_line,
                    current_line_offset,
                    rules,
                    sat_start_char,
                    current_char_offset,
                    spatial_map,
                )
                satellites.append(sat)
                sum_fxn_impact += mag

        return satellites, sum_fxn_impact

    # ==============================================================================

    # galaxyscope:ignore sec_high_risk_execution
    # SHARED FUNCTIONAL METRICS ENGINE
    # ==============================================================================

    def _slice_by_m4_brackets(
        self,
        code: str,
        rules: dict[str, Any],
        offset: int,
        spatial_map: dict[str, list[int]],
    ) -> tuple[list[FunctionNode], float]:
        """[INTEGRATION MODE F] - M4 Bracket-Aware Slicing"""
        satellites: list[FunctionNode] = []
        sum_fxn_impact = 0.0
        func_start = rules.get("func_start")

        if not func_start:
            return [], 0.0

        matches = list(func_start.finditer(code))
        if not matches:
            return [], 0.0

        for match in matches:
            start_idx = match.start()

            # Find the opening parenthesis for this macro invocation
            paren_start = code.find("(", start_idx)
            if paren_start == -1:
                continue

            depth_paren = 0
            depth_bracket = 0
            pos = paren_start

            while pos < len(code):
                ch = code[pos]
                if ch == "[":
                    depth_bracket += 1
                elif ch == "]":
                    depth_bracket = max(0, depth_bracket - 1)
                elif ch == "(":
                    # In M4, brackets quote everything inside them, including parens
                    if depth_bracket == 0:
                        depth_paren += 1
                elif ch == ")" and depth_bracket == 0:
                    depth_paren -= 1
                    if depth_paren == 0:
                        break
                pos += 1

            end_idx = min(pos + 1, len(code))

            block = code[start_idx:end_idx].strip()
            if not block:
                continue

            name = "unknown"
            if match.group(1) is not None:
                name = match.group(1).strip()
            elif match.lastindex and match.group(match.lastindex) is not None:
                name = match.group(match.lastindex).strip()
            else:
                # Fallback extraction if regex group failed
                # The first argument in parentheses
                args_text = code[paren_start + 1 : end_idx - 1]
                # Regex will typically capture the name, but just in case:
                m_name = re.search(r"^\s*(?:`([^']+)'|\[{1,2}([^\]]+)\]{0,2}|([A-Za-z_][A-Za-z0-9_]*))", args_text)
                if m_name:
                    name = next(g for g in m_name.groups() if g is not None).strip()

            start_line = offset + code.count("\n", 0, start_idx) + 1
            loc = block.count("\n") + 1

            sat, mag = self._calculate_block_metrics(
                name,
                block,
                loc,
                start_line,
                start_line + loc - 1,
                rules,
                start_idx,
                end_idx,
                spatial_map,
            )

            satellites.append(sat)
            sum_fxn_impact += mag

        return satellites, sum_fxn_impact

    # galaxyscope:ignore sec_high_risk_execution

    def _matching_paren_end(self, text: str, open_idx: int) -> int:
        """
        String-aware scan for the index of the "(" at `open_idx`'s matching ")".
        Returns `len(text)` if it never closes within `text` (e.g. a signature
        capture that only includes an opening context paren, like Scheme's
        `(define (...)`). Shared by `_count_top_level_args` and
        `_calculate_block_metrics`'s args-count self-containment check (#1199).
        """
        depth = 0
        in_string = False
        quote_char = ""
        i = open_idx
        while i < len(text):
            ch = text[i]
            if in_string:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote_char:
                    in_string = False
            elif ch == "'":
                if self.primary_lang_id in ("rust", "scala") and re.match(
                    r"\A[" + ID_START + r"][" + ID_CONTINUE + r"]*(?![" + ID_CONTINUE + r"'])", text[i + 1 :]
                ):
                    pass
                else:
                    in_string = True
                    quote_char = ch
            elif ch in ('"', "`"):
                in_string = True
                quote_char = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return len(text)

    # ------------------------------------------------------------------
    # #2674: registry-declared scope filters (see `_scope_filters` in
    # coding_analysis). Six exist today -- `lisp_body_position` (scheme),
    # `go_declaration_group` (#2859), `matlab_return_channel`,
    # `yaml_parameter_block` (#2753), `abap_declaration_statement` (#2824)
    # and `jcl_instream_payload` (#3010), plus `cobol_sentence_start` (#3197)
    # and `batch_call_target` (#3338), and the language-agnostic
    # `outside_literals` (#4136); add new ones here, keyed by the
    # name a language definition uses, so the registry stays data.
    # ------------------------------------------------------------------

    # Forms whose body is a LOCAL scope: a `(define ...)` whose nearest
    # classifying ancestor is one of these is an internal definition (R7RS
    # 5.3.2 "Internal definitions"), not a global. `define` itself is here
    # because a define nested inside another define's body is internal by
    # construction, and every `define-*` form (`define-syntax` templates,
    # `define-record-type` / nanopass `define-pass` bodies) is treated the
    # same way in the walk. Unknown heads (`begin`, `if`, a `cond` clause's
    # own `[...]`, quoted data) are TRANSPARENT: the walk keeps climbing, so a
    # top-level `(begin (define x 1))` still counts (begin splices into the
    # enclosing context, R7RS 5.6.1). `let-syntax` / `letrec-syntax` are
    # transparent too: R6RS 11.18 splices their bodies into the surrounding
    # context, and Chez's io.ss wraps its whole file in one.
    _LISP_BODY_FORMS: ClassVar[frozenset[str]] = frozenset(
        {
            "lambda",
            "case-lambda",
            "let",
            "let*",
            "letrec",
            "letrec*",
            "let-values",
            "let*-values",
            "when",
            "unless",
            "cond",
            "case",
            "parameterize",
            "fluid-let",
            "dynamic-wind",
            "with-output-language",
            "meta-cond",
            "guard",
            "do",
            "define",
        }
    )
    # Forms whose body IS the module scope when nothing above them is a body
    # form: R6RS `library`, Racket `module`, R7RS `define-library`. Chez also
    # allows `(module ...)` wherever a definition may appear (a LOCAL module),
    # so one nested inside a lambda/let body is body scope, not module scope.
    _LISP_MODULE_FORMS: ClassVar[frozenset[str]] = frozenset(
        {"library", "module", "define-library", "top-level-program"}
    )
    # Every token that can open/close a form or hide a paren from the scan.
    # Comments are already stripped by Prism before coding_analysis, so the
    # `;` / `#|` branches are defensive only (the scanner is also usable
    # on raw source). Every alternative is anchored on a distinct first
    # character and bounded or single-pass, so the tokenizer is linear
    # (see test_scheme_strict.py's timing check). An unterminated `"` is
    # swallowed to end of line rather than to end of file so a typo can
    # only desync one line, not blind the whole scan.
    _LISP_SCOPE_TOKEN: ClassVar[re.Pattern[str]] = re.compile(
        r'"(?:\\.|[^"\\])*"'
        r'|"[^"\n]*'
        r"|;[^\n]*"
        r"|#\|"
        r"|\|#"
        r"|#\\(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,31}|[^\s])"
        r"|[()\[\]]",
        re.S,
    )
    _LISP_FORM_HEAD: ClassVar[re.Pattern[str]] = re.compile(r'[ \t\r\n]*+([^\s()\[\];"]{1,200})')
    _LISP_LET_FAMILY: ClassVar[frozenset[str]] = frozenset({"let", "let*", "letrec", "letrec*"})

    # #2654: every MATLAB function declaration, whether or not it declares
    # outputs. The output list is optional so a `function helper(x)` still
    # opens a span -- otherwise its body would be scanned as part of the
    # PRECEDING function's, and a same-named local there could be dropped as
    # if it were that function's return channel. Both name lists are bounded
    # (no adjacent unbounded quantifiers), so the scan stays linear.
    _MATLAB_FUNC_DECL: ClassVar[re.Pattern[str]] = re.compile(
        r"^[ \t]*function\b"
        r"(?:[ \t]*(?:\[(?P<outs>[^\]\n]{0,400})\]|(?P<out1>[a-zA-Z_]\w{0,127}))[ \t]*=(?![=]))?",
        re.M,
    )

    # #2753: YAML parameter surfaces. A YAML key line means "parameter" or
    # "ordinary config key" purely by what it is nested under -- `fetch-depth: 0`
    # is an argument beneath `with:` and a plain setting anywhere else -- so
    # yaml's `args` rule matches EVERY indented mapping key and this filter keeps
    # only the ones whose immediate parent is a parameter block:
    #   * `inputs:` -- DECLARED parameters (`on: workflow_dispatch:` /
    #     `workflow_call:` inputs, action.yml's top-level `inputs:`);
    #   * `with:`   -- arguments SUPPLIED to a `uses:` action;
    #   * `args:`   -- arguments supplied to a module / container entrypoint.
    # Ansible's own module-parameter surface (the mapping under a bare module
    # name, `fail:\n  msg: ...`) is deliberately NOT here: it has an unbounded
    # key vocabulary -- every module name in every collection -- so recognising
    # it would mean treating "any nested mapping" as a parameter block, which is
    # the over-claim this rule already had in the other direction. `vars:` is
    # likewise left out: it is Ansible's variable block (the analogue of yaml's
    # own `env:`, which `state_mutation` claims), and while `vars:` on
    # `include_role`/`include_tasks` does pass parameters, nothing on the block
    # itself distinguishes the two uses.
    _YAML_PARAMETER_BLOCKS: ClassVar[frozenset[str]] = frozenset({"with", "inputs", "args"})
    # One mapping-key line. `lead` absorbs any sequence indicators (`- - key:`),
    # so a key introduced by a dash is measured at its own column exactly as YAML
    # scopes it. Every quantifier is bounded and anchored on a distinct character
    # class, so the match is linear in the line length.
    _YAML_KEY_LINE: ClassVar[re.Pattern[str]] = re.compile(
        r"^(?P<lead>[ \t]*(?:-[ \t]+)*)(?P<key>[A-Za-z0-9_.-]{1,64}):(?P<value>[ \t].*|)$"
    )

    # #2824: ABAP statement tokenizer for the `abap_declaration_statement`
    # filter. Every alternative is anchored on a distinct first character and
    # bounded to one line (ABAP literals and comments cannot span lines), so
    # the scan is linear. Comments are already stripped by Prism before
    # coding_analysis; the comment branches are defensive only, same as the
    # lisp tokenizer's.
    _ABAP_STATEMENT_TOKEN: ClassVar[re.Pattern[str]] = re.compile(
        r"'(?:[^'\n]|'')*'"  # character literal, '' escapes a quote
        r"|`(?:[^`\n]|``)*`"  # untyped text literal
        r"|\|(?:\\[^\n]|[^\\|\n])*\|"  # string template; the two alternatives
        # are disjoint on their first character (backslash vs not), so a run
        # of backslashes has exactly one parse -- `\\[\\{|}]|[^|\n]` let a
        # backslash match EITHER arm and backtracked exponentially (CodeQL on
        # #2886). Consuming `\<any>` over-accepts invalid escapes by design:
        # the tokenizer only needs the template's span, not its validity.
        r'|"[^\n]*'  # inline comment to end of line
        r"|^\*[^\n]*"  # fixed-format full-line comment
        r"|\.",  # statement terminator
        re.M,
    )
    # The statements that DECLARE a parameter surface (#2824): a subroutine,
    # function-module, dialog-module or method declaration. The same six
    # binding keywords on any other statement are a call site passing actuals
    # (`CALL FUNCTION`/`CALL METHOD`/`CALL BADI`, `PERFORM`,
    # `RAISE EXCEPTION`, `RECEIVE RESULTS`) or a functional method call on an
    # assignment -- consumers of a parameter surface, not publishers of one.
    _ABAP_DECLARATION_OPENERS: ClassVar[frozenset[str]] = frozenset(
        {"METHODS", "CLASS-METHODS", "FORM", "FUNCTION", "MODULE"}
    )
    # First token of a statement; long enough for CLASS-METHODS, bounded so a
    # pathological run of letters cannot scan far. Whitespace and comment
    # lines before the opener are skipped in `_abap_statement_opener` -- in
    # CODE, not in this pattern, because a regex skip loop over them is a
    # nested quantifier (the #631 ReDoS shape; this file's own detonation
    # test caught the first draft).
    _ABAP_STATEMENT_OPENER: ClassVar[re.Pattern[str]] = re.compile(r"[A-Za-z][A-Za-z-]{0,31}")

    def _abap_statement_opener(self, code: str, start: int, end: int) -> str | None:
        """
        Upper-cased first token of the statement spanning `code[start:end]`,
        or None if the span holds no token. Skips whitespace, fixed-format
        comment lines (`*` in column 1 -- a `*` after leading blanks is a
        continuation line's multiplication, not a comment) and inline `"`
        comments; Prism strips comments before coding_analysis, so the skips
        are defensive, same as the lisp tokenizer's. One forward pass.
        """
        pos = start
        at_line_start = pos == 0 or code[pos - 1] == "\n"
        while pos < end:
            ch = code[pos]
            if ch == "\n":
                pos += 1
                at_line_start = True
                continue
            if ch in " \t\r":
                pos += 1
                at_line_start = False
                continue
            if (ch == "*" and at_line_start) or ch == '"':
                nl = code.find("\n", pos, end)
                if nl == -1:
                    return None
                pos = nl + 1
                at_line_start = True
                continue
            m = self._ABAP_STATEMENT_OPENER.match(code, pos, end)
            return m.group(0).upper() if m else None
        return None

    def _abap_declaration_statement_spans(self, code: str) -> list[tuple[int, int]]:
        """
        `(start, end)` spans of every ABAP statement whose first token is one
        of `_ABAP_DECLARATION_OPENERS`. One tokenizer pass, O(len(code)).

        A chained declaration (`METHODS: a IMPORTING ..., b IMPORTING ...`) is
        one statement with one period, so every clause in the chain lands in
        its opener's span. A trailing statement with no final period is closed
        at end-of-code rather than dropped, so a truncated segment can only
        read like the untruncated one, never lose its last declaration.
        """
        spans: list[tuple[int, int]] = []
        stmt_start = 0
        for tok in self._ABAP_STATEMENT_TOKEN.finditer(code):
            if tok.group(0) != ".":
                continue
            opener = self._abap_statement_opener(code, stmt_start, tok.start())
            if opener in self._ABAP_DECLARATION_OPENERS:
                spans.append((stmt_start, tok.start()))
            stmt_start = tok.end()
        if stmt_start < len(code):
            opener = self._abap_statement_opener(code, stmt_start, len(code))
            if opener in self._ABAP_DECLARATION_OPENERS:
                spans.append((stmt_start, len(code)))
        return spans

    def _yaml_parameter_child_offsets(self, code: str) -> set[int]:
        """
        Line-start offsets of the mapping keys whose immediate parent is a
        `with:` / `inputs:` / `args:` block header. One indentation walk, O(lines).

        Block-scalar bodies are skipped wholesale: a `run: |` step whose shell
        text happens to contain `with:` and `key: value` lines is text, not
        structure, and letting it push scopes would invent a parameter block
        (and then count its "children") out of a heredoc.
        """
        keep: set[int] = set()
        # (indent, opens_a_parameter_block)
        stack: list[tuple[int, bool]] = []
        scalar_indent: int | None = None
        offset = 0
        for line in code.splitlines(keepends=True):
            stripped = line.rstrip("\r\n")
            if not stripped.strip():
                offset += len(line)
                continue
            leading = stripped[: len(stripped) - len(stripped.lstrip(" \t"))]
            raw_indent = len(leading.expandtabs(8))
            if scalar_indent is not None:
                if raw_indent > scalar_indent:
                    offset += len(line)
                    continue
                scalar_indent = None
            match = self._YAML_KEY_LINE.match(stripped)
            if match:
                indent = len(match.group("lead").expandtabs(8))
                while stack and stack[-1][0] >= indent:
                    stack.pop()
                if stack and stack[-1][1]:
                    keep.add(offset)
                # A trailing comment is not a value: `with: # inputs for this
                # action` is still a block header (the authoring style epic
                # #813/#843 fixed for the old regex). Prism already strips
                # comments out of the code stream, so this only matters when the
                # walk is run over raw source.
                value = match.group("value")
                hash_idx = value.find("#")
                if hash_idx != -1:
                    value = value[:hash_idx]
                value = value.strip()
                stack.append((indent, not value and match.group("key").lower() in self._YAML_PARAMETER_BLOCKS))
                if value[:1] in ("|", ">"):
                    scalar_indent = indent
            offset += len(line)
        return keep

    # #3010: JCL `DD *` / `DD DATA` in-stream payload spans for the
    # `jcl_instream_payload` filter. The opener is the DD statement line
    # itself (ddname class includes `.` for the qualified proc-step override
    # form, `//BIND.SYSTSIN DD *,SYMBOLS=...`); the closer is a bare `/*`
    # delimiter or the next real `//` control statement (a `//*` comment
    # inside the span is payload data, not a closer). Both patterns are
    # single-line, every quantifier bounded to one character class with a
    # distinct landing site, so the scan is linear.
    _JCL_DD_INSTREAM_OPEN: ClassVar[re.Pattern[str]] = re.compile(
        r"^[ \t]*//[A-Za-z0-9_#$@.]*[ \t]+DD[ \t]+(?:\*|DATA\b)", re.I
    )
    _JCL_INSTREAM_CLOSE: ClassVar[re.Pattern[str]] = re.compile(r"^[ \t]*//(?!\*)")
    # A span this long is pathological; cap the scan, not the file (mirrors
    # the coverage tool's _MAX_PAYLOAD_SPAN_LINES and cobol's _MAX_BLOCK).
    _JCL_MAX_PAYLOAD_SPAN_LINES: ClassVar[int] = 500

    def _jcl_instream_payload_spans(self, code: str) -> list[tuple[int, int]]:
        """
        `(start, end)` offset spans of every JCL `DD *` / `DD DATA` in-stream
        payload body (#3010). The payload starts on the line AFTER the DD
        statement and ends at the closing line's start -- or end-of-code for
        the delimiter-less tail form (legal for `DD *`). Mirrors
        tests/tools/embedded_verb_coverage.py's `_jcl_instream_verb_hits`
        walk line for line (same opener, closers and pathology cap), so the
        engine and its coverage referee always read the same spans. A
        `DD DATA,DLM=` custom delimiter is not modelled: its payload may
        legally contain `//`/`/*` lines, which close the span early here --
        an undercount only, never a false positive. One pass, O(len(code)).
        """
        spans: list[tuple[int, int]] = []
        lines = code.splitlines(keepends=True)
        i, total = 0, len(lines)
        offset = 0
        while i < total:
            line = lines[i]
            offset += len(line)
            i += 1
            if not self._JCL_DD_INSTREAM_OPEN.match(line):
                continue
            start = offset
            span_lines = 0
            while i < total and span_lines < self._JCL_MAX_PAYLOAD_SPAN_LINES:
                line = lines[i]
                if line.strip() == "/*" or self._JCL_INSTREAM_CLOSE.match(line):
                    break
                offset += len(line)
                i += 1
                span_lines += 1
            spans.append((start, offset))
        return spans

    def _apply_scope_filter(
        self,
        filter_name: str,
        seg_lang: str,
        rule_name: str,
        code: str,
        matches: list[re.Match[str]],
        cache: dict[str, Any],
    ) -> list[re.Match[str]]:
        """
        Drop the matches of `rule_name` that the named structural filter
        rejects. Returns `matches` untouched (with a diagnostic) for a filter
        name the engine doesn't implement, so a registry typo can only ever
        restore the pre-filter count, never zero a metric.
        """
        if filter_name == "lisp_body_position":
            if filter_name not in cache:
                cache[filter_name] = self._lisp_module_level_define_offsets(code)
            keep = cache[filter_name]
            kept: list[re.Match[str]] = []
            for m in matches:
                # The rules that opt in all begin `^[ \t]*\(` so the first "("
                # inside the match is the define's own opening paren.
                paren = code.find("(", m.start(), m.end())
                if paren != -1 and paren in keep:
                    kept.append(m)
            return kept
        if filter_name == "go_declaration_group":
            if filter_name not in cache:
                cache[filter_name] = self._go_declaration_group_member_offsets(code)
            keep = cache[filter_name]
            kept = []
            for m in matches:
                # The over-matching arm is `^[ \t]+<ident>` -- an indented line
                # start. Only those need the structural test; the column-0
                # `var`/`const` arm (its first char is not whitespace) and the
                # mid-line `os.*` arm (does not start at a line boundary) are kept
                # unconditionally, so the filter can only ever drop group-member
                # candidates that are not in fact group members.
                start = m.start()
                is_line_start = start == 0 or code[start - 1] == "\n"
                indented_candidate = is_line_start and start < len(code) and code[start] in " \t"
                if not indented_candidate or start in keep:
                    kept.append(m)
            return kept
        if filter_name == "go_package_main":
            # #5897: in a `package main` file nothing can be imported, so a lowercase
            # name carries no visibility decision -- `encapsulation` counted 950 of
            # gore's 1,025 funcs. A library package keeps every match. The clause is
            # the file's first declaration, so a segment holding it decides for all.
            return [] if _GO_PACKAGE_MAIN_RE.search(code) else matches
        if filter_name == "yaml_parameter_block":
            if filter_name not in cache:
                cache[filter_name] = self._yaml_parameter_child_offsets(code)
            keep = cache[filter_name]
            kept = []
            for m in matches:
                # The rule that opts in is `^`-anchored, so a match starts at its
                # own line's first character -- the same offset the walk keys on.
                if m.start() in keep:
                    kept.append(m)
            return kept
        if filter_name == "abap_declaration_statement":
            # #2824 (args contract corollary 1): keep only the parameter-binding
            # clauses owned by a declaration statement. Not memoized through
            # `cache`: it holds offset SETS and this filter needs spans; `args`
            # is the only rule that opts in, so the scan runs once per segment
            # either way.
            spans = self._abap_declaration_statement_spans(code)
            starts = [s for s, _ in spans]
            kept = []
            for m in matches:
                i = bisect.bisect_right(starts, m.start()) - 1
                if i >= 0 and m.start() < spans[i][1]:
                    kept.append(m)
            return kept
        if filter_name == "matlab_return_channel":
            if filter_name not in cache:
                cache[filter_name] = self._matlab_return_channel_offsets(code)
            drop = cache[filter_name]
            kept = []
            for m in matches:
                # The assignment alternative is `^[ \t]*` anchored, so its
                # identifier is the line's first non-space character; the
                # `clear`/`clearvars` alternative is unanchored and can only
                # start further in, which is what keeps a `out = 1; clear y`
                # line from losing its cleanup hit along with its binding.
                idx = m.start()
                while idx < len(code) and code[idx] in " \t":
                    idx += 1
                if idx not in drop:
                    kept.append(m)
            return kept
        if filter_name == "cobol_sentence_start":
            # #3197: keep only the paragraph/section headers that begin a new
            # SENTENCE. A COBOL header can only appear where the previous
            # sentence has ended, so the last line of a multi-line statement
            # (`DISPLAY 'x: '` / `WS-COUNT.`) is not a paragraph, however it is
            # indented. Anchoring on Area A instead would be wrong: real
            # paragraphs sit in Area B in accepted source (a compiler warns and
            # carries on), measured on language-crucible v1.3.0.
            if filter_name not in cache:
                cache[filter_name] = self._cobol_sentence_start_offsets(code)
            keep = cache[filter_name]
            return [m for m in matches if m.start() in keep]
        if filter_name == "jcl_instream_payload":
            # #3010: keep high_risk_execution's BIND-branch hits only when
            # they fall inside a DD */DD DATA in-stream payload span. Only
            # BIND-shaped matches are candidates -- the PGM= branch's matches
            # are kept unconditionally, so this filter can never move the
            # #2751 executor counts. Not memoized through `cache` (it holds
            # offset SETS and this needs spans); high_risk_execution is the
            # only rule that opts in, so the walk runs once per segment
            # either way, same trade as the abap branch above.
            spans = self._jcl_instream_payload_spans(code)
            starts = [s for s, _ in spans]
            kept = []
            for m in matches:
                if not m.group(0).lstrip(" \t").upper().startswith("BIND"):
                    kept.append(m)
                    continue
                idx = bisect.bisect_right(starts, m.start()) - 1
                if idx >= 0 and m.start() < spans[idx][1]:
                    kept.append(m)
            return kept
        if filter_name == "batch_call_target":
            # #3338: keep a batch `:label` only when the same file reaches it
            # with `call :label` -- the only invoke-by-name form; a label that
            # is only a `goto` target is a jump target, not a subroutine.
            # Labels are case-insensitive. Group 1 of the opting-in rule is the
            # label name. Not memoized: `cache` holds offset sets, and
            # func_start is the only rule that opts in.
            called = {n.lower() for n in _BATCH_CALL_TARGET_RE.findall(code)}
            return [m for m in matches if m.group(1) and m.group(1).lower() in called]
        if filter_name == "agc_program_entry":
            # #9971 (owner ruling 2026-12-02, option B): an AGC label starts a routine only when something in its
            # program calls it or names it as an address; a jump-only or unreferenced label is a local label of the
            # routine above. The file's first label is kept: nothing above it in the file can own it. With no
            # table for the file's program (a lone file, a unit test) every label stays, as before.
            source_dir = getattr(self, "agc_source_dir", None)
            entries = _AGC_PROGRAM_ENTRIES.get(source_dir) if source_dir is not None else None
            if entries is None or not matches:
                return matches
            return [m for i, m in enumerate(matches) if i == 0 or m.group(1) in entries]
        if filter_name == "java_test_declared":
            return _java_test_matches(code, matches)
        if filter_name == "kotlin_import_alias":
            # #9425 / #11123: `import a.b.Bar as Baz` renames an import; it converts nothing
            return [m for m in matches if not _KOTLIN_IMPORT_LINE.match(code, code.rfind("\n", 0, m.start()) + 1)]
        if filter_name == "kotlin_test_declared":
            return _kotlin_test_matches(code, matches)
        if filter_name == "shell_test_framework":
            return _shell_test_matches(code, matches)
        if filter_name == "perl_literals":
            # #8908: drop a match inside a Perl string or regex literal.
            safe = _build_perl_safe_stream(code)
            return [m for m in matches if safe[m.start() : m.end()] == code[m.start() : m.end()]]
        if "+" in filter_name:
            # several filters in a row, each seeing what the one before kept (`outside_literals+typed_receiver`)
            for part in filter_name.split("+"):
                matches = self._apply_scope_filter(part, seg_lang, rule_name, code, matches, cache)
            return matches
        if filter_name == "python_first_binding":
            declarations = cache.get("python_first_binding")
            if declarations is None:
                safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
                declarations = cache["python_first_binding"] = _python_declaration_offsets(safe)
            # a `global` / `nonlocal` statement declares too; the write it allows is what counts
            return [
                m
                for m in matches
                if m.group() not in ("global", "nonlocal")
                and not (m.group().endswith("=") and m.end() - 1 in declarations)
            ]
        if filter_name == "python_bitwise_per_operator":
            # #9585: one hit per operator. The rule matches a line once, up to its first operator, and only on a line that
            # can hold a value expression; the further operators of that line are added here, from the shielded copy.
            safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
            expanded = []
            for m in matches:
                eol = safe.find("\n", m.end())
                eol = len(safe) if eol < 0 else eol
                expanded.append(m)
                colon = _PY_ANNOTATION_COLON.search(safe, m.start(), eol)  # once per line: `m` starts it
                for op in _PY_FURTHER_BITWISE_OP.finditer(safe, m.end(), eol):
                    tail = _PY_UNION_TAIL.match(safe, op.end(), eol) if op.group() == "|" else None
                    annotated = colon is not None and colon.start() < op.start()
                    if not (tail and (annotated or _PY_NONE_TERM.search(tail.group()))):
                        expanded.append(op)
            return expanded
        if filter_name == "typed_receiver":
            # #9941 / #9945 / #9947: a call on a receiver is the construct only when the receiver is DECLARED as the API's type
            # (`HttpClient c` ... `c.send(r, h)`; `Thread t` ... `t.start()`), which no name test can say (`socket.send`, `task.start`).
            # The language names the type per rule in `_typed_receivers: {rule: {group: (type, ...)}}`; a match whose regex
            # group `group` captured an identifier is kept only when the segment declares that identifier as one of the types
            # (or as a class that extends / implements one); a match with no such group is kept as it is.
            spec = (self._rules_of(self.languages.get(seg_lang, {})).get("_typed_receivers") or {}).get(rule_name) or {}

            def _typed(m: re.Match[str]) -> bool:
                gd = m.groupdict()
                for group, types in spec.items():
                    recv = gd.get(group)
                    if recv:
                        return _receiver_declared_as(code, recv, tuple(types), cache)
                return True

            return [m for m in matches if _typed(m)]
        if filter_name == "outside_literals":
            # #4136: drop a match that touches a string literal or a comment.
            # The code stream keeps string literals (the stream contract), so
            # python's matmul `@` arm counted `"gecko@003"` and every
            # `"johndoe@example.com"` fixture. Reuses the index-aligned
            # string/comment shield the indentation slicer already builds: a
            # match is code iff its span is identical in the shielded copy
            # (any literal or comment character in it was blanked). Not
            # memoized through `cache` (it holds offset sets); only rules that
            # opt in pay the shield, and only when they matched something.
            # A brace-family language takes the brace slicer's shield instead:
            # its literal syntax (char literals, rust lifetimes, raw/verbatim
            # strings) is what that shield knows, and the python-shaped one
            # would read a C `#if` or a rust `'a` as a literal. The C-family
            # `branch` rules opt in: their `?` counted every JDBC placeholder
            # in `"... values (?, ?, ?)"`.
            # The shielded copy is built ONCE per file segment and reused by every rule (the default
            # opts all of a language's code-stream rules in, so a per-rule build would be
            # O(rules x size)); it lives in the per-segment `cache` under its own key.
            safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
            # A match is code iff its FIRST NON-BLANK character is identical in the shielded copy (a
            # literal or comment character there was blanked). A match that merely STARTS in code and
            # runs on into a string -- `open("f")`, `d["k"] = v`, `@Deprecated("x")`, `#include "x.h"`,
            # `from 'openai'` -- is a code construct whose argument is a string, and is kept: requiring
            # the whole span to be identical would drop every one of them.
            if seg_lang in ("python", "embedded_python"):
                return self._code_matches_resuming(matches, safe, code)
            return [m for m in matches if self._starts_in_code(m, safe, code)]
        if filter_name == "fortran_interface_body":
            # #11125: a procedure written inside `interface ... end interface` is a bodiless interface body (a C
            # binding, an abstract signature): it declares a shape and defines no unit. Drop a match that starts
            # inside such a block; a procedure after `end interface` is kept.
            if filter_name not in cache:
                safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
                cache[filter_name] = _fortran_interface_spans(safe)
            iface_spans: list[tuple[int, int]] = cache[filter_name]
            if not iface_spans:
                return matches
            span_starts = [lo for lo, _ in iface_spans]
            kept = []
            for m in matches:
                i = bisect.bisect_right(span_starts, m.start()) - 1
                if i >= 0 and m.start() < iface_spans[i][1]:
                    continue
                kept.append(m)
            return kept
        if filter_name == "outside_literals_anchor":
            # #9857: `outside_literals` for a rule whose match opens with a lazy line prefix (javascript `doc`): the
            # test is on the named group `anchor` (where the construct itself starts), not on the prefix.
            safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
            kept = []
            for m in matches:
                at = m.start("anchor") if "anchor" in m.re.groupindex else -1
                if at < 0 or safe[at] == code[at]:
                    kept.append(m)
            return kept
        if filter_name == "outside_literals_js_class_member":
            # #9834: `outside_literals`, and a keyword that names a class METHOD (`if(cond) {` directly in a class body,
            # where no statement can stand) is a declaration, not a decision.
            safe = self._outside_literals_stream(seg_lang, rule_name, code, cache)
            kept = [m for m in matches if self._starts_in_code(m, safe, code)]
            if not kept:
                return kept
            if "js_class_member_spans" not in cache:
                cache["js_class_member_spans"] = self._js_class_member_spans(safe)
            member_spans: list[tuple[int, int]] = cache["js_class_member_spans"]
            starts = [a for a, _ in member_spans]
            out: list[re.Match[str]] = []
            for m in kept:
                i = bisect.bisect_right(starts, m.start()) - 1
                direct = i >= 0 and m.start() < member_spans[i][1]
                if direct and m.group(0)[:1].isalpha() and _JS_METHOD_HEAD_RE.match(code, m.end()):
                    continue
                out.append(m)
            return out
        self.logger.warning(
            f"[DIAGNOSTIC] Unknown scope filter '{filter_name}' declared for '{seg_lang}::{rule_name}'. Ignoring."
        )
        return matches

    @staticmethod
    def _js_class_member_spans(safe: str) -> list[tuple[int, int]]:
        """Spans of a javascript source where the innermost open brace is a class body (a member position).

        `safe` is the literal-shielded stream, so a brace in a string, comment or regex never counts. A class body is the
        first `{` after a `class` keyword that is outside the header's brackets (`extends mix({a: 1}) {`, #10124); a
        method body, object literal, block or static block opens its own frame."""
        opens = _ts_js_body_opens(safe, _TS_JS_CLASS_WORD)
        if not opens:
            return []
        spans: list[tuple[int, int]] = []
        stack: list[bool] = []
        cur = -1
        for m in _JS_BRACE_RE.finditer(safe):
            i = m.start()
            if m.group() == "{":
                if stack and stack[-1] and cur >= 0:
                    spans.append((cur, i))
                    cur = -1
                is_class = i in opens
                stack.append(is_class)
                if is_class:
                    cur = i + 1
            elif stack:
                if stack.pop() and cur >= 0:
                    spans.append((cur, i))
                cur = i + 1 if stack and stack[-1] else -1
        return spans

    @staticmethod
    def _starts_in_code(m: re.Match[str], safe: str, code: str) -> bool:
        """True when the match's first non-blank character is code (see the `outside_literals` filter)."""
        start, end = m.span()
        while start < end and code[start] in " \t\r\n":
            start += 1
        return start >= end or safe[start] == code[start]

    def _code_matches_resuming(self, matches: list[re.Match[str]], safe: str, code: str) -> list[re.Match[str]]:
        """`outside_literals` that looks inside the span of a match it drops (#9894). A match opening on an f-string
        hole's `{`, or on a literal `(` before the hole, consumes the real code match nested in it (`finditer` never
        overlaps), so `f"{[x for x in y]}"` counted nothing. The search resumes one character on, within the span."""
        kept: list[re.Match[str]] = []
        for m in matches:
            if self._starts_in_code(m, safe, code):
                kept.append(m)
                continue
            pos, end = m.start() + 1, m.end()
            while pos < end:
                inner = m.re.search(code, pos, end)
                if inner is None:
                    break
                # `end` also truncates what a lookahead sees: accept only what the rule matches on the whole text
                full = m.re.match(code, inner.start())
                if full and full.end() == inner.end() > inner.start() and self._starts_in_code(full, safe, code):
                    kept.append(full)
                    pos = full.end()
                else:
                    pos = inner.start() + 1
        return kept

    def _shielded_segment(self, code: str, lang_id: str) -> str:
        """`literal_shields.shield_literals`, run once per file segment (`splice` resets the memo)."""
        shielded = self._shielded_segments.get((lang_id, code))
        if shielded is None:
            shielded = self._shielded_segments[(lang_id, code)] = literal_shields.shield_literals(code, lang_id)
        return shielded

    def _outside_literals_stream(self, seg_lang: str, rule_name: str, code: str, cache: dict[str, Any]) -> str:
        """The shielded copy `outside_literals` compares against, built once per file segment per
        variant and kept in the per-segment `cache` (the default opts every code-stream rule of a
        language in, so a per-rule build would be O(rules x size)).

        Two variants. A rule the language declares in its own `_scope_filters` keeps the stream it
        always had: for the C family the boundary shield also blanks every `#` directive line, so
        the branch/short_circuit rules never counted a `#define` body. A rule that gets the filter
        by default sees the LITERAL-only stream (strings, chars, templates, regex literals, with
        interpolation holes kept as code), because a `#define` body is code and a
        `pointers`/`bitwise_ops` hit in it is a real hit. Other languages have one variant."""
        literal = cache.get("outside_literals:literal")
        if literal is None:
            if seg_lang in _BRACE_LITERAL_SHIELD_LANGS:
                literal = self._build_brace_safe_stream(
                    code, seg_lang, keep_interpolations=True, blank_directives=False
                )
            elif seg_lang in LITERAL_SHIELD_LANGS:
                # a language with its own verified literal spec (`core/literal_shields.py`, batch 1 2026-11-29)
                literal = self._shielded_segment(code, seg_lang)
            else:
                literal = self._build_indentation_safe_stream(code, seg_lang, keep_interpolations=True)
            cache["outside_literals:literal"] = literal
        explicit = rule_name in (self._rules_of(self.languages.get(seg_lang, {})).get("_scope_filters") or {})
        if not explicit or seg_lang not in self._C_FAMILY_MACRO_LANGS:
            return cast(str, literal)
        strict = cache.get("outside_literals:strict")
        if strict is None:
            strict = self._blank_preproc_directive_lines(literal, seg_lang)
            cache["outside_literals:strict"] = strict
        return cast(str, strict)

    def _go_declaration_group_member_offsets(self, code: str) -> set[int]:
        """
        Line-start offsets of the direct members of every top-level Go
        `var (` / `const (` declaration group (#2859).

        A group's members are indented, so the column-0 `var`/`const` anchor
        cannot see them, and an indented `x = 1` is indistinguishable from a
        struct-literal field or a function-body statement without knowing the
        enclosing form. This walks the bracket structure -- skipping strings,
        runes and comments so their brackets never count -- and records the
        start offset of every physical line whose immediately enclosing bracket
        is a top-level `var (` / `const (` paren (not a nested `{...}` struct or
        array literal, not a function body). The globals rule's over-matching
        `^[ \t]+<ident>` arm keeps only the matches whose line start is in this
        set; a struct-literal member (`x = Foo{ ... }`) keeps its own member
        line but its indented field lines fall under the `{` frame and drop.

        Group-open parens are found up front: a `(` that closes a column-0
        `var`/`const` line. Every other bracket pushes an opaque frame. Linear
        in len(code): one tokenizer pass, one bracket stack.
        """
        group_open = {m.end() - 1 for m in re.finditer(r"^(?:var|const)[ \t]*\(", code, re.M)}
        if not group_open:
            return set()
        members: set[int] = set()
        stack: list[bool] = []  # True == this open bracket is a var/const group paren
        n = len(code)
        i = 0
        at_new_line = True
        while i < n:
            c = code[i]
            if at_new_line:
                # Start of a physical line: a member iff the innermost open
                # bracket is a var/const group paren.
                if stack and stack[-1]:
                    members.add(i)
                at_new_line = False
            if c == "\n":
                at_new_line = True
                i += 1
                continue
            if c == '"':  # interpreted string
                i += 1
                while i < n and code[i] != '"':
                    i += 2 if code[i] == "\\" else 1
                i += 1
                continue
            if c == "`":  # raw string literal (may span lines)
                i += 1
                while i < n and code[i] != "`":
                    i += 1
                i += 1
                continue
            if c == "'":  # rune literal
                i += 1
                while i < n and code[i] != "'":
                    i += 2 if code[i] == "\\" else 1
                i += 1
                continue
            if c == "/" and i + 1 < n and code[i + 1] == "/":
                while i < n and code[i] != "\n":
                    i += 1
                continue
            if c == "/" and i + 1 < n and code[i + 1] == "*":
                i += 2
                while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                    i += 1
                i += 2
                continue
            if c in "({[":
                stack.append(c == "(" and i in group_open)
            elif c in ")}]" and stack:
                stack.pop()
            i += 1
        return members

    # #3197: a COBOL line whose content is only one of these keywords plus its
    # period is a header paragraph whose OPERAND is written on the next line
    # (`PROGRAM-ID.` / `COACTUPC.`, `DATE-COMPILED.` / `Today.`,
    # `OBJECT-COMPUTER.` / `XXXXX083.`). The period ends a sentence, so the
    # operand would otherwise read as a paragraph header. Confirmed on
    # aws-mainframe-modernization-carddemo and the crucible's NIST CCVS85 set.
    _COBOL_OPERAND_ON_NEXT_LINE: ClassVar[re.Pattern[str]] = re.compile(
        r"(?:PROGRAM-ID|CLASS-ID|FUNCTION-ID|METHOD-ID|AUTHOR|INSTALLATION|DATE-WRITTEN|DATE-COMPILED"
        r"|SECURITY|REMARKS|SOURCE-COMPUTER|OBJECT-COMPUTER)\.$",
        re.I,
    )
    # A fixed-format sequence area: six digits, or six blanks. Free-format
    # source has real content in those columns (`PROCEDURE DIVISION.` at
    # column 1), and its first six characters match neither.
    _COBOL_SEQUENCE_AREA: ClassVar[re.Pattern[str]] = re.compile(r"^(?:[0-9]{6}|[ ]{6})")
    # #4203: a free-format data description entry -- a level number or a file
    # description indicator opening the line. func_start's optional 6-char
    # sequence-area slot swallows a free-format indent plus the level number
    # (`    01` of CobolCraft's `    01 VALUE-BYTES.`), which steps past its
    # level-number shield and reads the data name as a paragraph.
    # #4306: a division header at the start of a line's content. Used to tell the PROCEDURE DIVISION (where
    # paragraphs and sections are units) from the IDENTIFICATION / ENVIRONMENT / DATA divisions.
    _COBOL_DIVISION_HEADER: ClassVar[re.Pattern[str]] = re.compile(
        r"(IDENTIFICATION|ID|ENVIRONMENT|DATA|PROCEDURE)[ \t]+DIVISION\b", re.I
    )
    _COBOL_DIVISION_WORD: ClassVar[re.Pattern[str]] = re.compile(r"DIVISION\b", re.I)
    _COBOL_DIVISION_NAMES: ClassVar[frozenset[str]] = frozenset(
        {"IDENTIFICATION", "ID", "ENVIRONMENT", "DATA", "PROCEDURE"}
    )
    _COBOL_FREE_DATA_ENTRY: ClassVar[re.Pattern[str]] = re.compile(r"[ \t]*+(?:[0-9]{1,2}|FD|SD|RD|CD)[ \t]", re.I)

    def _cobol_sentence_start_offsets(self, code: str) -> set[int]:
        """Line-start offsets in `code` where a new COBOL sentence may begin.

        A paragraph or section header is only a header where the previous
        sentence has ended, which is what separates a real one from the last
        line of a multi-line statement or data description (#3197). The scan is
        format-independent: it reads each line's content area (dropping a
        fixed-format sequence area and, on a fixed-format line, anything past
        column 72, the identification area -- #4264) and asks whether it ends
        in a period.

        `func_start` is `^`-anchored under re.M, so a match starts exactly at
        one of these line offsets.

        A line with no fixed-format sequence area that opens with a level
        number or FD / SD / RD / CD is a free-format data description entry,
        never a header, though it may begin a sentence (#4203).

        #4306: a header is only a unit in the PROCEDURE DIVISION. Once an IDENTIFICATION, ENVIRONMENT or
        DATA DIVISION header has been read, no line is a header until the next PROCEDURE DIVISION --
        IDMS's `IDMS-CONTROL SECTION.` / `PROTOCOL.` (ENVIRONMENT) and `SCHEMA SECTION.` / `MAP SECTION.`
        (DATA) are dictionary-driven entries no reserved-name list could finish. A stream with no
        division header yet (a fragment, a copybook) keeps every candidate, as before. A nested program
        starts over at its own IDENTIFICATION DIVISION.
        """
        starts: set[int] = set()
        outside_procedure = False  # #4306: inside an IDENTIFICATION / ENVIRONMENT / DATA division
        pending_division: str | None = None  # #4306: a division name alone on the previous content line
        opens_sentence = True  # the first line of the stream
        pos = 0
        # #4264: only a fixed-format line ends at column 72; a free-format one runs on, and its
        # sentence-ending period may sit past column 72.
        formats = line_formats(code)
        for idx, line in enumerate(code.splitlines(keepends=True)):
            stripped = line.rstrip("\r\n")
            fixed = idx >= len(formats) or formats[idx] == FIXED
            content = stripped[:72] if fixed and len(stripped) > 72 else stripped
            free_data_entry = not self._COBOL_SEQUENCE_AREA.match(content) and self._COBOL_FREE_DATA_ENTRY.match(
                content
            )
            if opens_sentence and not free_data_entry and not outside_procedure:
                starts.add(pos)
            if self._COBOL_SEQUENCE_AREA.match(content):
                indicator = content[6:7]
                content = content[7:] if indicator and indicator not in " -" else content[6:]
            text = content.strip()
            if text:
                division = self._COBOL_DIVISION_HEADER.match(text)
                if division:
                    outside_procedure = division.group(1).upper() != "PROCEDURE"
                    pending_division = None
                elif pending_division and self._COBOL_DIVISION_WORD.match(text):
                    # #4306: the header split over lines -- `PROCEDURE` / `DIVISION` / `.` (NIST NC1134.2.cbl
                    # lines 116-118): the division word on its own line, DIVISION on the next one.
                    outside_procedure = pending_division != "PROCEDURE"
                    pending_division = None
                else:
                    words = text.split()
                    lone = words[0].upper() if len(words) == 1 else ""
                    pending_division = lone if lone in self._COBOL_DIVISION_NAMES else None
                # A continuation line (`-` in column 7) belongs to the sentence
                # above it, and a blank line decides nothing -- only a line with
                # real content updates the verdict.
                opens_sentence = text.endswith(".") and not self._COBOL_OPERAND_ON_NEXT_LINE.search(text)
            pos += len(line)
        return starts

    def _matlab_return_channel_offsets(self, code: str) -> set[int]:
        """
        Offsets of every bare assignment to a MATLAB output variable that its
        function only ever WRITES -- the return-channel bindings (#2654).

        MATLAB has no `return <value>`: a result is an assignment to a name in
        the `function [out] = f(...)` signature, so `out = env;` is the exact
        statement c/go/java write as `return env;` for zero state_mutation.
        Dropping every write to an output variable would be wrong the other
        way -- runica.m uses `weights` as the working accumulator for a whole
        ICA loop and assigns it repeatedly -- so the discriminator is whether
        the body ever reads the name back. A name whose every occurrence in
        the body is a bare left-hand side (`name =`, no subscript, no field,
        no mention on the right) is pure return channel; one that appears
        anywhere else -- read in an expression, `out(i) = x`, `out = out + 1`,
        passed as an argument -- is working state and keeps all of its hits.

        A function's body runs to the next `function` declaration. For a
        nested function that truncates the parent's body early, which can only
        make the parent's name look MORE read (the nested span is scanned
        under the nested declaration) and so only ever KEEPS hits: the failure
        direction is the pre-filter count, never a zeroed metric.

        Measured over Prism code streams: the rosetta corpus drops 15 of 19
        hits (25 -> 4 once the per-function x3 flux weighting is applied,
        against a corpus median of 2); language-crucible's eeglab drops 15 of
        1321 (1.1%), each a terminal `com = ''` / `varargout = {...}` /
        `name = dirName;` binding, with `weights`, `y` and `EEG` untouched.
        """
        decls = list(self._MATLAB_FUNC_DECL.finditer(code))
        if not decls:
            return set()

        offsets: set[int] = set()
        for i, decl in enumerate(decls):
            raw_outs = decl.group("outs")
            if raw_outs is not None:
                names = {t.strip() for t in raw_outs.split(",") if t.strip()}
            elif decl.group("out1"):
                names = {decl.group("out1")}
            else:
                continue

            body_start = decl.end()
            body_end = decls[i + 1].start() if i + 1 < len(decls) else len(code)
            body = code[body_start:body_end]

            for name in names:
                if not name.isidentifier():
                    continue
                quoted = re.escape(name)
                write = re.compile(rf"^[ \t]*({quoted})[ \t]*=(?![=])", re.M)
                write_starts = {m.start(1) for m in write.finditer(body)}
                if not write_starts:
                    continue
                # Any occurrence that is not one of those bare left-hand sides
                # is a read (or a structured write), which disqualifies the
                # whole name -- MATLAB's output variable is then ordinary
                # working state, not just the return channel.
                if all(m.start() in write_starts for m in re.finditer(rf"\b{quoted}\b", body)):
                    offsets.update(body_start + start for start in write_starts)

        return offsets

    def _lisp_module_level_define_offsets(self, code: str) -> set[int]:
        """
        Offsets of the "(" of every `(define ...)` in `code` whose nearest
        classifying enclosing form makes it MODULE-LEVEL (#2674).

        In Scheme indentation says nothing about scope -- the enclosing form
        does. `(define y 5)` inside `(define (f x) ...)` is a local binding;
        `(define y 5)` inside a file-wrapping `(let () ...)` (the standard
        Chez/R6RS idiom: cpnanopass.ss has 682 indented defines and none at
        column 0) is a real global. So this walks the paren structure with a
        stack of form frames, skipping strings / char literals / comments,
        and classifies each define by climbing the stack to the nearest
        non-transparent frame:

          * MODULE frame -> module-level. A `_LISP_MODULE_FORMS` head, or the
            file wrapper: a bindings-less let-family form. Either is a module
            frame only if no BODY frame sits above it (a local module inside
            a lambda is local); the wrapper additionally needs no other
            wrapper above it (a nested `(let () (define who ...))` is a block).
          * BODY frame -> internal. A `_LISP_BODY_FORMS` head, any `define-*`
            form, a let-family form with bindings, or a module/let that failed
            the test above.
          * everything else is transparent; running out of stack -> module.

        Linear in `len(code)`: one tokenizer pass, and each define's climb is
        bounded by nesting depth.

        Measured on the language-crucible golden master (Prism code streams,
        which is what coding_analysis actually sees): the `globals` regex
        matches 45 defines across cpnanopass.ss / io.ss / schemify.rkt /
        thread.rkt; this pass keeps 8 (io.ss's six wrapper-level buffer
        constants and `open-files`, thread.rkt's one top-level callback,
        cpnanopass.ss's one wrapper-module binding) and drops 37, every one
        of them inside a procedure body, a nanopass `define-pass`, a `cond`
        clause, or a local `(module ...)` under a block-scope `(let () ...)`.
        Against #2674's raw-source oracle the three deliberate differences
        are: `(begin ...)` and `let-syntax` bodies inside the wrapper are
        spliced (kept), a `module` inside a `define-pass` is pass-local
        (dropped), and a `module` under a nested block let is block-local
        (dropped) -- the same rule the oracle applied to `(define who ...)`.
        """
        module_forms = self._LISP_MODULE_FORMS
        body_forms = self._LISP_BODY_FORMS
        let_family = self._LISP_LET_FAMILY
        head_re = self._LISP_FORM_HEAD
        # Frame kinds: "module" / "body" / "" (transparent).
        stack: list[str] = []
        keep: set[int] = set()
        comment_depth = 0
        for tok in self._LISP_SCOPE_TOKEN.finditer(code):
            text = tok.group(0)
            first = text[0]
            if comment_depth:
                if text == "#|":
                    comment_depth += 1
                elif text == "|#":
                    comment_depth -= 1
                continue
            if text == "#|":
                comment_depth = 1
                continue
            if first in ")]":
                if stack:
                    stack.pop()
                continue
            if first not in "([":
                continue  # string, char literal, line comment, stray |#
            head_m = head_re.match(code, tok.end())
            head = head_m.group(1) if head_m else ""
            if head == "define":
                kind = "module"
                for enclosing in reversed(stack):
                    if enclosing:
                        kind = enclosing
                        break
                if kind == "module":
                    keep.add(tok.start())
            frame = ""
            if head in module_forms:
                frame = "body" if "body" in stack else "module"
            elif head in let_family and head_m is not None:
                after = code[head_m.end() : head_m.end() + 64].lstrip(" \t\r\n")
                empty_bindings = after.startswith("()") or after.startswith("[]")
                frame = "module" if empty_bindings and not any(stack) else "body"
            elif head in body_forms or head.startswith("define-"):
                frame = "body"
            stack.append(frame)
        return keep

    @staticmethod
    def _count_space_separated_args(args_str: str) -> int:
        """
        #2692: count a comma-free parameter list.

        A plain whitespace split is right for the languages this fallback was
        written for -- Scheme's `(define (f arg1 arg2)` and shell positionals
        really do separate arguments with spaces. But it is reached by ANY
        comma-free capture, and a single TYPED parameter is exactly that shape:
        ada's `procedure P (Env : Integer)` was counted as three arguments, and
        `X : Integer; Y : Integer` as six, because Ada separates parameters with
        semicolons rather than commas.

        Two discriminators, in order:

        1. A semicolon is a parameter separator in the Ada/Pascal family and
           never appears in a Lisp/shell parameter list, so splitting on it is
           unambiguous here (commas never reach this branch -- the caller
           handles those).
        2. Within a segment, a colon ADJACENT TO WHITESPACE marks a type
           annotation (`Env : Integer`, `x: int`), so the segment declares one
           parameter. The whitespace requirement is what keeps Lisp identifiers
           containing a bare colon (`foo:bar`, a legal Scheme symbol) counting
           as the separate arguments they are.
        """
        stripped = args_str.strip()
        if not stripped:
            return 0
        segments = [seg.strip() for seg in stripped.split(";")]
        segments = [seg for seg in segments if seg]
        if len(segments) > 1:
            return sum(1 if _ANNOTATED_PARAMETER.search(seg) else len(seg.split()) for seg in segments)
        if _ANNOTATED_PARAMETER.search(stripped):
            return 1
        return len(stripped.split())

    def _count_top_level_args(self, args_str: str, treat_as_body: bool = False) -> int:
        """
        Depth- and string-aware argument counter for a captured function signature.

        `args` regexes capture the whole signature (e.g. "def foo(x, y)",
        "(x, y) =>"), so the real argument list sits one bracket level inside the
        first "(...)"; bracket-less forms (Python lambda, Lisp/space-separated)
        have no such wrapper, so top level IS depth 0 for them. Either way, only
        commas at that top level are real argument separators -- commas trapped
        inside nested (), [], {}, <> (generic type hints, default dict/list
        literals, nested callback signatures) or inside string literals must be
        ignored, or a single `data: Dict[str, int]` argument gets miscounted as
        two.

        Returns the actual argument count, not a raw comma tally: an empty
        parameter list is 0 (not 1), a trailing top-level comma -- the
        near-universal `ruff format` style for a multi-line signature with one
        parameter per line -- doesn't create a phantom extra segment, a lone
        `void` segment (C's explicit empty-parameter-list marker, `int f(void)`)
        is 0 arguments not 1, and a bare `*`/`/` segment (Python's keyword-only/
        positional-only markers, e.g. `def f(a, *, b):`) is real signature
        syntax but not itself an argument -- `ast.parse`'s own `FunctionDef.args`
        doesn't count it either, so counting every comma-separated segment as
        one argument overcounts any such signature by exactly one per marker
        (#1199, #1209).

        `treat_as_body=True` (#1645) skips the "find the first '(' and re-slice
        into it" wrapper-detection entirely, treating `args_str` as ALREADY the
        bare parameter-list body with no signature prefix or wrapper of its own.
        For a capture shape where that's genuinely true (zig's `args` regex --
        unlike python's, it captures only the inner text, never sharing group(0)
        with a "fn name(...)" prefix), the default `.find("(")` heuristic is
        actively wrong the moment any PARAMETER'S OWN TYPE contains literal
        parens (`ctx: @This()`, a function-pointer param typed `fn (...) void`):
        it mistakes that inner paren for the outer wrapper and re-slices to just
        its contents, silently truncating or zeroing the real body.
        """
        body = args_str
        if not treat_as_body:
            open_idx = args_str.find("(")
            if open_idx != -1:
                wrapper_end = self._matching_paren_end(args_str, open_idx)
                # #1854: a C/C++ function returning a function pointer wraps its
                # own name in parens (`void (*foo(int a, int b))(int c)`, or the
                # pointer-to-member form `void (Cls::*foo(int a, int b))(int c)`)
                # -- the FIRST "(" here is that wrapper's, not the parameter
                # list's, so blindly matching it truncates the body to
                # "*foo(int a, int b)" and hides every comma inside the real
                # params one depth level too deep. When the text between the
                # first "(" and the next one is just a pointer/name token
                # (optionally class-qualified), the wrapper is this shape and
                # the parameter list is the SECOND "(" instead -- gated on the
                # wrapper's own close being immediately followed by another "("
                # (the pointer's own return-type parameter list, always present
                # in this syntax) so a macro invocation shaped the same way at a
                # glance (`EXECUTE_TASK(*task_ptr(a, b))`, found during review --
                # nothing of that shape ever follows a macro call's closing
                # paren) doesn't false-positive into the same rewrite.
                inner_open = args_str.find("(", open_idx + 1)
                if inner_open != -1 and inner_open < wrapper_end:
                    between = args_str[open_idx + 1 : inner_open]
                    after_wrapper = args_str[wrapper_end + 1 :].lstrip(" \t\n")
                    if after_wrapper.startswith("(") and re.fullmatch(
                        r"\A[ \t\n]*(?:["
                        + ID_START
                        + r"]["
                        + ID_CONTINUE
                        + r"]*[ \t\n]*::[ \t\n]*)*\*[ \t\n]*["
                        + ID_START
                        + r"]["
                        + ID_CONTINUE
                        + r"]*[ \t\n]*",
                        between,
                    ):
                        open_idx = inner_open
                        wrapper_end = self._matching_paren_end(args_str, open_idx)
                # #2012: Pattern 1 - `operator()`'s first `()` is its name, not the parameter list.
                # If we matched `operator()` in C/C++, skip the first empty paren pair.
                elif self.primary_lang_id in ("c", "cpp") and args_str[max(0, open_idx - 8) : open_idx] == "operator":
                    inner_open = args_str.find("(", open_idx + 1)
                    if inner_open != -1:
                        open_idx = inner_open
                        wrapper_end = self._matching_paren_end(args_str, open_idx)
                body = args_str[open_idx + 1 : wrapper_end]

        if not body.strip():
            return 0

        # #2309: Dart's named (`{...}`) and optional-positional (`[...]`) parameter
        # groups are always the TERMINAL element of a parameter list -- `({a, b})`,
        # `([a, b])`, `(pos, {a, b})` -- and the commas inside them are real argument
        # separators. `{`/`[` otherwise read as nesting in the loop below, hiding
        # every one of those commas (`EditableText({super.key, required this.x, ...})`
        # measured 1 arg instead of ~40). Neutralise just that one terminal group's
        # own delimiters so its members land at the top level. A `{...}`/`[...]` that
        # is a default-value literal (`{int x = const [1, 2]}`) is never flush against
        # the body's end, so it stays nested and its commas stay (correctly) ignored.
        if self.primary_lang_id == "dart":
            stripped_end = len(body.rstrip())
            if stripped_end and body[stripped_end - 1] in "}]":
                gdepth = 0
                g_instr = False
                g_quote = ""
                last_group_open = -1
                gi = 0
                while gi < stripped_end:
                    gch = body[gi]
                    if g_instr:
                        if gch == "\\":
                            gi += 2
                            continue
                        if gch == g_quote:
                            g_instr = False
                    elif gch in ("'", '"', "`"):
                        g_instr = True
                        g_quote = gch
                    elif gch in "([{":
                        if gch in "[{" and gdepth == 0:
                            last_group_open = gi
                        gdepth += 1
                    elif gch in ")]}":
                        gdepth = max(0, gdepth - 1)
                    gi += 1
                if last_group_open != -1 and gdepth == 0:
                    # the terminal group closes at stripped_end-1; blank both delimiters
                    body = (
                        body[:last_group_open]
                        + " "
                        + body[last_group_open + 1 : stripped_end - 1]
                        + " "
                        + body[stripped_end:]
                    )

        depth = 0
        in_string = False
        quote_char = ""
        segments: list[str] = []
        seg_start = 0
        i = 0
        while i < len(body):
            ch = body[i]
            if in_string:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote_char:
                    in_string = False
            elif ch in ('"', "`"):
                in_string = True
                quote_char = ch
            elif ch == "'":
                if self.primary_lang_id in ("rust", "scala") and re.match(
                    r"\A[" + ID_START + r"][" + ID_CONTINUE + r"]*(?![" + ID_CONTINUE + r"'])", body[i + 1 :]
                ):
                    # It's a Rust lifetime or Scala symbol (e.g. `'a>`, `'_ `), not a string literal
                    pass
                else:
                    in_string = True
                    quote_char = ch
            elif ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth > 0:
                    depth -= 1
            # #1853: `<`/`>` double as math/comparison/shift operators, not just
            # generic-bracket delimiters -- a default value like `a = (x < y)`
            # permanently inflated depth (no matching `>` ever follows), silently
            # hiding every later top-level comma, while `a = (x > y, z)` did the
            # reverse: `>` prematurely closed a bracket that was never open,
            # exposing a nested comma as a false top-level separator. Neither
            # failure mode is possible in a language with no `<...>` generic/
            # template syntax at all (Python's own repro example), so bracket
            # treatment is scoped to languages that actually use angle brackets
            # this way in a signature. This doesn't fully solve the ambiguity
            # inside a generic-using language's OWN default-value expressions
            # (a genuinely hard case without a type-aware parser) -- it only
            # removes the false positives everywhere else, per the languages
            # this counter is reached from.
            elif ch == "<" and self.primary_lang_id in _ANGLE_BRACKET_GENERIC_LANGUAGES:
                depth += 1
            elif ch == ">" and self.primary_lang_id in _ANGLE_BRACKET_GENERIC_LANGUAGES:
                # #1645: a bare `>` is treated as a generic-closing bracket (Rust
                # `Vec<T>`, TS/C++ templates), but zig's `=>` switch/match-arm
                # arrow is a two-char token whose `>` isn't a bracket at all --
                # decrementing depth on it let a switch-expression's internal
                # commas leak out as false top-level argument separators (zig
                # `result_status: switch (operation) { .a, .b => X, ... }` as a
                # parameter's type measured got=10 against real=4). Scoped to
                # `treat_as_body` (zig's own call path) rather than fixed
                # unconditionally: other languages sharing this counter reach
                # `>` only via the wrapper-detected `body` slice, where a stray
                # `->`/`=>` inside already-truncated text is a different,
                # pre-existing bug this narrower guard deliberately leaves alone
                # rather than risk shifting their baselines in a zig-scoped fix.
                if i > 0 and body[i - 1] in "=-":
                    pass
                elif depth > 0:
                    depth -= 1
            # #9200: Julia's `;` opens the keyword parameters (`f(a, b; c=1)`), which are parameters like the rest.
            elif (ch == "," or (ch == ";" and self.primary_lang_id == "julia")) and depth == 0:
                segments.append(body[seg_start:i])
                seg_start = i + 1
            i += 1
        segments.append(body[seg_start:])

        real_segments = [s for s in (seg.strip() for seg in segments) if s and s not in ("*", "/")]
        if real_segments == ["void"]:
            return 0
        return len(real_segments)

    def _count_colon_selector_segments(self, args_str: str) -> int:
        """
        Counts parameters in an Objective-C keyword-message selector, e.g.
        `doThing:(int)x withOther:(int)y` -- unlike every other language's
        args shape, each parameter here is its own repeated `label:(Type)name`
        segment scattered across the signature, not one comma-separated list
        inside a single "(...)" (#1209). One argument per top-level `:`
        occurrence; colons inside nested brackets or string literals (a
        default value's own type, an embedded block signature) don't count.

        #1314 (follow-up): the `:` and `(` don't have to be adjacent -- real
        corpus code (language-crucible/data/objective-c/worldwideweb/HyperText.h)
        commonly writes `applyStyle: (HTStyle *)style` with a space after the
        colon.

        #1335: the `(Type)` cast is now optional in the source regex (older
        untyped keyword-message style, e.g. `back:sender`, defaults to
        `id`), so this no longer requires a `(` after the colon at all --
        every top-level colon in `args_str` is guaranteed by the calling
        regex's structure to be a real `label:` separator, never a stray
        `label:` cast sitting apart from its parameter.
        """
        depth = 0
        in_string = False
        quote_char = ""
        count = 0
        i = 0
        while i < len(args_str):
            ch = args_str[i]
            if in_string:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote_char:
                    in_string = False
            elif ch in ("'", '"', "`"):
                in_string = True
                quote_char = ch
            elif ch in "([{<":
                depth += 1
            elif ch in ")]}>":
                if depth > 0:
                    depth -= 1
            elif ch == ":" and depth == 0:
                count += 1
            i += 1
        return count

    def _count_shell_positional_max(self, matches: list[str]) -> int:
        """
        Bash has no formal parameter-list syntax at all (`foo() { ... }`'s
        parens are always empty, permanently, by grammar) -- args arrive via
        $1/$2/.../"$@" referenced anywhere in the function body, not one
        contiguous signature span. #1518: takes every positional-parameter
        reference found in the block (via `_args_findall_max_groups`, which
        makes the caller scan the WHOLE block instead of stopping at the
        first match) and returns the highest numbered $N seen -- that's the
        real minimum arg count the body demonstrably relies on. $0 (the
        script's own name, not a function argument) is naturally excluded
        since "0" never raises the max above a real reference. A bare
        "$@"/"$*" reference with no numbered $N anywhere implies "at least
        1" real argument is consumed, just not by explicit index.
        """
        max_index = 0
        saw_variadic = False
        for text in matches:
            digits = re.search(r"[0-9]+", text)
            if digits:
                max_index = max(max_index, int(digits.group(0)))
            elif "@" in text or "*" in text:
                saw_variadic = True
        return max_index if max_index else (1 if saw_variadic else 0)

    def _haskell_arrowless_signature_is_action(self, signature_text: str) -> bool:
        """
        #2934: an arrowless Haskell type signature is a point-free VALUE
        binding (a CAF like `defaultKaTeXURL :: Text`) in the common case,
        which #1312 correctly drops. It is NOT one when its type is a zero-
        arg IO action (`entry :: IO ()`, `main :: IO a`): that action opens
        an executable block under its own name (docs/func_start_rule_contract
        .md, #2856) exactly as a function does, and the rest of the engine
        already treats `IO ()` as a genuine zero-arrow callable (see
        `_count_haskell_type_arrows` and haskell.py's `args` rule). Return
        True only when the signature's OUTERMOST return-type head is `IO`, so
        pure value types (`Text`, `Int`, `IORef Int`) still read as values --
        `IORef` must never be mistaken for `IO` (whole-token match, never a
        prefix). Broader action monads (`ReaderT ... IO ()`, or `m ()` under
        a `MonadIO` constraint) are deliberately left to a follow-up per the
        issue; only a bare `IO` head is retained here.
        """
        parts = signature_text.split("::", 1)
        if len(parts) < 2:
            return False
        type_str = parts[1].strip()
        # A leading `forall a b.` quantifier's `.` terminates the binder list
        # (not a qualified-name dot); strip the whole clause before the head.
        type_str = re.sub(r"^forall\b[^.]*\.\s*", "", type_str)
        # Skip a leading typeclass-constraint clause, mirroring the LAST-top-
        # level-`=>` rule `_count_haskell_type_arrows` uses for the same job.
        last_constraint = type_str.rfind("=>")
        if last_constraint != -1:
            type_str = type_str[last_constraint + 2 :].strip()
        head_match = re.match(
            r"\(*+\s*+([" + ID_START + r"][" + ID_CONTINUE + r"']*(?:\.[" + ID_START + r"][" + ID_CONTINUE + r"']*)*)",
            type_str,
        )
        if not head_match:
            return False
        head = head_match.group(1)
        return head == "IO" or head.endswith(".IO")

    def _count_haskell_type_arrows(self, args_str: str) -> int:
        """
        Counts a Haskell function's curried arity from its flattened `::`
        type signature (e.g. "Int -> Int -> Int" is 2 arguments): each
        top-level "->" separates one more parameter from the rest, so N
        arrows = N parameters -- not "arrows - 1", since the trailing
        (return-type) segment never has an arrow of its own to begin with
        (#1209). A leading typeclass-constraint clause (`Show a => ...`) is
        skipped by only counting arrows after the LAST top-level "=>", since
        constraints on a type variable aren't a real parameter. An arrow
        nested inside a parameter's own parenthesized function type (a
        higher-order argument, e.g. `(Int -> Int) -> Int`) isn't top-level
        and doesn't count as a separate parameter of the OUTER function.
        """
        last_constraint = args_str.rfind("=>")
        scan_from = last_constraint + 2 if last_constraint != -1 else 0

        depth = 0
        count = 0
        i = scan_from
        while i < len(args_str):
            ch = args_str[i]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth > 0:
                    depth -= 1
            elif ch == "-" and depth == 0 and i + 1 < len(args_str) and args_str[i + 1] == ">":
                count += 1
                i += 1
            i += 1
        return count

    def _count_haskell_pattern_list(self, text: str) -> int:
        """
        Counts space-separated argument patterns in a signature-less Haskell
        function equation's own LHS (#1505 follow-up), e.g.
        `combine newval (MetaList xs)` is 2 arguments, not 3. The generic
        whitespace-split fallback every other language uses would wrongly
        split the single parenthesized compound pattern `(MetaList xs)` into
        two tokens -- this is depth- and string-aware instead: whitespace
        inside a (), [], or a double-quoted string doesn't separate two real
        top-level pattern arguments, only whitespace at depth 0 outside a
        string does. Mirrors the token shapes the `args` regex's own
        equation-pattern-list alternative captures (quoted string / one-level
        paren group / one-level bracket group / bare identifier-ish run), so
        this only ever needs to walk text that regex has already validated.
        """
        depth = 0
        in_string = False
        quote_char = ""
        count = 0
        at_boundary = True
        i = 0
        while i < len(text):
            ch = text[i]
            if in_string:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote_char:
                    in_string = False
                i += 1
                continue
            if ch == '"':
                in_string = True
                quote_char = ch
                if at_boundary:
                    count += 1
                    at_boundary = False
                i += 1
                continue
            if ch in "([":
                if depth == 0 and at_boundary:
                    count += 1
                    at_boundary = False
                depth += 1
                i += 1
                continue
            if ch in ")]":
                if depth > 0:
                    depth -= 1
                i += 1
                continue
            if ch in " \t":
                if depth == 0:
                    at_boundary = True
                i += 1
                continue
            if depth == 0 and at_boundary:
                count += 1
                at_boundary = False
            i += 1
        return count

    def _count_tcl_arg_list(self, text: str) -> int:
        """
        Counts Tcl argument list parameters, aware of brace nesting.
        Tcl uses {name default_value} for optional arguments. This entire
        nested brace structure counts as a single parameter.
        Whitespace separates parameters only at depth 0.
        """
        depth = 0
        count = 0
        at_boundary = True
        i = 0
        while i < len(text):
            ch = text[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "{":
                if depth == 0 and at_boundary:
                    count += 1
                    at_boundary = False
                depth += 1
                i += 1
                continue
            if ch == "}":
                if depth > 0:
                    depth -= 1
                i += 1
                continue
            if ch in " \t\r\n":
                if depth == 0:
                    at_boundary = True
                i += 1
                continue
            if depth == 0 and at_boundary:
                count += 1
                at_boundary = False
            i += 1
        return count

    def _call_lang(self) -> str:
        """#10124: the language the `calls_out` scan reads as: a JS/TS segment's own, else the file's primary."""
        return self._scan_lang if self._scan_lang in _JS_MODULE_LANGS else self.primary_lang_id

    def _call_scan_shield(self, text: str) -> str:
        """The literal shield for the `calls_out` scan. #6266: a C# interpolated string's holes are code, so they are
        exposed first (`csharp_interpolation`); every other language shields as before. #8161 (X6): so are a JS/TS
        template literal's `${...}` holes and a Python f-string's `{...}` holes (`template_holes`). #3641: and the holes
        of ruby, crystal, swift, kotlin, scala, dart and groovy strings."""
        if self.primary_lang_id == "csharp":
            text = csharp_interpolation.expose_holes(text)
        elif self._call_lang() in _JS_MODULE_LANGS:
            text = template_holes.expose_js_holes(text, self._jsx_components)  # #10124: and JSX component tags
        elif self.primary_lang_id == "python":
            text = template_holes.expose_python_holes(text)
        elif self.primary_lang_id in template_holes.STRING_HOLE_LANGS:
            # #10123: ruby / crystal literal text the shield would read as code is blanked first
            text = template_holes.blank_literal_text(text, self.primary_lang_id)
            text = template_holes.expose_string_holes(text, self.primary_lang_id)
        if self._call_lang() == "typescript":  # #10128: `f<A | B>(` and `(x as T)(` call `f` and `x`
            text = read_typed_calls(text)
        # #6770: dead branches (`#if 0`, `#if defined(X)` of a toggle nothing defines) are no calls. Blanked BEFORE the
        # shield, which reads every directive line as a comment and drops it.
        unset = _C_REPO_UNSET_TOGGLES if self.primary_lang_id in _UNSET_TOGGLE_LANGS else frozenset()
        text = self._blank_dead_preproc_branches(text, self.primary_lang_id, unset, mask_comments=True)
        # #6454: a rule's own rewrite that must see the literals (Haskell backtick operators) runs before the shield
        pre = self.languages.get(self.primary_lang_id, {}).get("rules", {}).get("_calls_out_pre_shield")
        if callable(pre):
            text = pre(text)
        return self._apply_literal_shield(text, self.primary_lang_id)

    def _drop_nested_unit_calls(
        self, sats: list[FunctionNode], code: str, scans: list[tuple[FunctionNode, str, dict[str, Any]]]
    ) -> None:
        """#3642 (contract C8): a call inside a nested named unit belongs to that unit only.

        Each unit's calls were scanned over its whole block, nested units
        included. A unit with named units nested inside its span is rescanned
        with them blanked out, through the same shield and `calls_out` pattern:
        a callee stays only if it is still found, and the qualifiers come from
        that rescan. The shield changes lengths, so the rescan is done on the
        blanked source rather than by mapping offsets through it.
        """
        units = _nested_unit_spans(sats)
        unit_starts = [u[0] for u in units]
        for sat, block, rules in scans:
            blanked = _blank_nested_units(units, unit_starts, code, sat, block)
            pattern = rules.get("calls_out")
            if blanked is None or not isinstance(pattern, re.Pattern):
                continue
            safe = self._call_scan_shield(blanked)
            masked = rules.get("_calls_out_masked_blocks")
            if isinstance(masked, re.Pattern):
                safe = masked.sub(_blank_masked_match, safe)
            safe = _rewrite_for_calls(rules, safe)
            has_qualifiers = bool(sat.get("calls_out_qualifiers"))
            own_ignore = rules.get("_calls_out_ignore") or frozenset()
            fold = self.languages.get(self._call_lang(), {}).get("identifier_case") == IDENTIFIER_CASE_INSENSITIVE
            kept: dict[str, list[str]] = {}
            for m in pattern.finditer(safe):
                callee = m.group(1) if pattern.groups == 1 else next((g for g in m.groups() if g), "")
                if not callee or _is_operator_word(safe, m.start(1), callee, self._call_lang()):
                    continue
                # #10123: a bare keyword left in the outer unit is not the member call of a nested one
                if (
                    callee != "super"
                    and _is_member_only_name(callee, own_ignore, self._call_lang(), fold)
                    and not _is_member_name(safe, _member_start(safe, m.start(1), self._call_lang()), self._call_lang())
                ):
                    continue
                seen = kept.setdefault(callee, [])
                if has_qualifiers:
                    name_start = _member_start(safe, m.start(1), self._call_lang())
                    rubyish = self._call_lang() in _RUBYISH
                    qualifier = _call_qualifier(safe, name_start, _qualifier_separators(self._call_lang()), rubyish)
                    qualifier = _mark_macro_qualifier(self.primary_lang_id, safe, m.end(1), qualifier)
                    # #8161: the rescan marks a scope path as the first scan does (`ns::f()`, Rust `Type::f()`)
                    qualifier = _mark_scope_qualifier(self.primary_lang_id, safe, m.start(1), qualifier)
                    if self.primary_lang_id == "cpp":
                        conversion = _CONVERSION_OPERATOR_RE.search(safe, max(0, m.start(1) - 64), m.start(1))
                        if conversion and _is_conversion_call(safe, conversion.start(), m.end(1)):
                            qualifier = CONVERSION_CALL_QUALIFIER
                    if qualifier not in seen:
                        seen.append(qualifier)
            if self.primary_lang_id == "cpp":
                for c in _cpp_udl_callees(safe):
                    kept.setdefault(c, [""])
            macro_calls = _C_REPO_MACRO_CALLS
            if _C_REPO_MACRO_CALLS and self._c_local_macro_calls and self.primary_lang_id == "c":
                s_idx = sat.get("start_idx", -1)
                e_idx = sat.get("end_idx", -1)
                overrides = {
                    k: v[0]
                    for k, v in self._c_local_macro_calls.items()
                    if k in _C_REPO_MACRO_CALLS and not _C_REPO_MACRO_CALLS[k] and v[1] < e_idx and s_idx < v[2]
                }
                if overrides:
                    macro_calls = {**_C_REPO_MACRO_CALLS, **overrides}
            if macro_calls and self.primary_lang_id in _UNSET_TOGGLE_LANGS:
                for c in _macro_expansion_callees(list(kept), macro_calls):
                    kept.setdefault(c, [""])
            sat["calls_out_to"] = [c for c in sat["calls_out_to"] if c in kept]
            if has_qualifiers:
                sat["calls_out_qualifiers"] = {c: kept[c] for c in sat["calls_out_to"]}

    def _calculate_block_metrics(
        self,
        name: str,
        block: str,
        loc: int,
        start_line: int,
        end_line: int,
        rules: dict[str, Any],
        start_idx: int = 0,
        end_idx: int = 0,
        spatial_map: dict[str, list[int]] | None = None,
        args_search_text: str | None = None,
        args_count_override: int | None = None,
        exclude_spans: list[tuple[int, int]] | None = None,
        name_is_macro_argument: bool = False,
        calls_only: bool = False,
    ) -> tuple[FunctionNode, float]:
        """
        Calculates the structural weight, algorithmic complexity, and hit vector
        for an extracted functional block.

        DEFENSIVE ARCHITECTURE (Big-O without ASTs):
        ASTs require intense compilation overhead to determine cyclomatic nesting depth.
        Because we prioritize functional intent, this engine uses standard indentation
        as a 95% accurate proxy for O(N) complexity at a fraction of the compute cost.

        #1335: `args_search_text`, when given, bounds the args-pattern search to just
        that text (a caller-computed signature-only slice) instead of the whole `block`.
        `block` for a Mode-B (`_slice_by_braces`) function always spans the signature
        AND its full body, so an unbounded `args_pattern.search(block)` can silently
        match call-statement or control-flow text deep in the body instead of the real
        signature once the signature itself doesn't match any args-pattern branch (e.g.
        objc's `- free { if (Address) free(Address); ... }`, a zero-arg method whose own
        signature has no parens/colons at all -- the body's own `free(Address);` call
        wrongly "borrowed" as the args). Only objc's `_slice_by_braces` branch passes
        this today; every other caller leaves it None and keeps the original
        whole-`block` search.

        #1918: `args_count_override`, when given (an int, not None), is used AS the final
        `args_count` directly, skipping the generic single-`.search()`-match derivation
        below entirely. That derivation assumes a matched arg-pattern's own captured text
        is either a self-contained parameter list or a splittable body -- true for most
        languages, structurally false for ABAP's `args` regex (an intentional per-clause
        existence detector, see language_standards.py's own comment), which can never
        represent "how many parameters" from one match. Only ABAP's `_slice_by_labels`
        caller passes this today, via its own dedicated counter.

        `calls_only`: the unit is a calls-only bucket (the module unit). No reader takes its `token_mass` (the
        function table and every per-function statistic skip `calls_only` units, and `synthetic_unit_data` keeps
        only its call fields), so the tokenizer pass over the whole module text is skipped and it is None.
        """
        args_pattern = rules.get("args")

        # --- THE FIX: O(log N) Binary Search for Structural Heuristics ---
        hit_vector = {}
        if spatial_map is not None:
            for key, indices in spatial_map.items():
                left = bisect.bisect_left(indices, start_idx)
                right = bisect.bisect_left(indices, end_idx)
                count = right - left
                # #8913: hits inside a nested unit's span belong to that unit, not this one.
                for ex_a, ex_b in exclude_spans or ():
                    count -= bisect.bisect_left(indices, ex_b) - bisect.bisect_left(indices, ex_a)
                # #9835: a rule may name the unit's OWN header as a hit that is not the unit's (a `name = function () {}` /
                # `name: function () {}` unit is that function itself, not a callable defined inside it). When the unit's
                # text opens with that header, its hit (the first in the unit's span) is dropped from THIS unit's count only:
                # the file-level count and an enclosing unit's count keep it.
                own_header = (rules.get("_unit_header_hits") or {}).get(key)
                if own_header is not None and count > 0 and block and own_header.match(block) is not None:
                    count -= 1
                if count > 0:
                    hit_vector[key] = count

            # decision_points = branch + short_circuit (docs/family_levels.md); hit_vector keeps the leaves.
            branch_hits = hit_vector.get("branch", 0) + hit_vector.get("short_circuit", 0)
            linear_hits = hit_vector.get("structural_boundaries", 0)
        else:
            # Fallback for untested manual calls
            branch_pattern = rules.get("branch")
            linear_pattern = rules.get("structural_boundaries")
            # Both .findall() calls below are guarded by hasattr(), which
            # mypy doesn't narrow None away for the way it would isinstance()
            # -- hence the type: ignore[union-attr] markers on each.
            branch_hits = (
                len(branch_pattern.findall(block))  # type: ignore[union-attr]
                if hasattr(branch_pattern, "findall")
                else (len(re.findall(str(branch_pattern), block)) if branch_pattern else 0)
            )
            sc_pattern = rules.get("short_circuit")
            if hasattr(sc_pattern, "findall"):
                branch_hits += len(sc_pattern.findall(block))  # type: ignore[union-attr]
            linear_hits = (
                len(linear_pattern.findall(block))  # type: ignore[union-attr]
                if hasattr(linear_pattern, "findall")
                else (len(re.findall(str(linear_pattern), block)) if linear_pattern else 0)
            )

        total_hits = branch_hits + linear_hits

        # --- FAST CODING LOC HEURISTIC (Syntax Fixed!) ---
        # Quickly strip out blank lines and standard single-line comments to find the true logic mass
        # THE FIX: Preserve leading whitespace to calculate Big-O nesting depth!
        raw_lines = [l for l in block.splitlines() if l.strip() and not l.lstrip().startswith(("#", "//", "/*", "*"))]
        coding_loc = len(raw_lines)

        # --- NEW: FUNCTION-LEVEL KEYWORD DENSITY (The Micro-Auditor) ---
        # Total structural signals divided by the physical lines of the function.
        total_keyword_hits = sum(hit_vector.values()) if hit_vector else total_hits
        keyword_density = total_keyword_hits / max(loc, 1)

        args_count = 0
        # #2753: a rule with a registry-declared scope filter matches a SUPERSET
        # of what it counts on purpose -- yaml's `args` matches every indented
        # mapping key and the `yaml_parameter_block` filter keeps only the ones
        # nested under a parameter block. The generic derivation below re-runs the
        # raw pattern against this block with no filter in sight, so for such a
        # rule it reads the superset: every `- run: ...` step would "declare" one
        # argument (its own `run:` key), which is a measurement artefact, not a
        # parameter. `hit_vector` is bisected out of the spatial map that
        # coding_analysis already filtered, so its `args` entry is exactly this
        # block's kept parameter keys -- take it directly. Without a spatial map
        # (the untested-manual-call fallback above) the filter's segment context
        # doesn't exist, and 0 is the honest answer rather than the superset.
        scoped_args_filter = (rules.get("_scope_filters") or {}).get("args")
        # #9830: `outside_literals` only drops a hit that sits inside a string; a block's own first match is its
        # header, so the arity derivation below stays valid (the filtered hit count is one per list, not an arity).
        if scoped_args_filter and scoped_args_filter != "outside_literals":
            args_count = hit_vector.get("args", 0)
        # The override (#1918, below) replaces whatever this derives, so with one the search is skipped outright: it
        # only computes args_count, and on the blanked module text it could run for seconds (JavaScript's `args`).
        elif args_count_override is None and args_pattern and hasattr(args_pattern, "search"):
            try:
                arg_match = args_pattern.search(args_search_text if args_search_text is not None else block)
                if arg_match:
                    args_str = arg_match.group(arg_match.lastindex) if arg_match.lastindex else arg_match.group(0)
                    stripped = args_str.strip() if args_str else ""
                    # #1199: a capture group whose ENTIRE span is a self-contained
                    # "(...)" pair (true of python's def/lambda-with-parens args
                    # group once it stops sharing group(0) with the "def name"
                    # prefix) is unambiguously the real parameter list -- a
                    # comma-free non-empty body there is exactly ONE argument, not
                    # zero. The old code could only decide via "does args_str
                    # contain a comma", which silently overcounted every
                    # zero/one-arg signature by +1 (the "def name(...)" prefix
                    # itself supplied a spurious extra whitespace-split token).
                    # Signatures that AREN'T self-contained (e.g. Scheme's
                    # `(define (func arg1 arg2)`, whose outer "(define" paren
                    # never closes within the capture) fall through unchanged to
                    # the original comma/whitespace-split heuristics below.
                    bare_body_groups = rules.get("_args_bare_body_groups")
                    arrow_count_groups = rules.get("_args_arrow_count_groups")
                    colon_selector_groups = rules.get("_args_colon_selector_groups")
                    pattern_list_groups = rules.get("_args_pattern_list_groups")
                    tcl_pattern_list_groups = rules.get("_args_tcl_pattern_list_groups")
                    findall_max_groups = rules.get("_args_findall_max_groups")
                    findall_sum_groups = rules.get("_args_findall_sum_groups")
                    # #1607: perl's group-2 "sub/method signature" capture matches a
                    # legacy PROTOTYPE (`sub Options($$;@)`, `sub Get8u($$)`) exactly
                    # the same as a real modern named signature (`sub foo($a, $b)`) --
                    # both are just "(...)" text sitting right after the sub/method
                    # keyword. But a prototype is a sequence of bare sigils (`$`
                    # scalar, `@` array, `%` hash, `;` optional-args marker, `\`
                    # by-ref) with NO commas between them, BY GRAMMAR, regardless of
                    # how many parameters it declares -- so the #1199 self-contained-
                    # "(...)" branch below (comma-free non-empty parens = exactly 1
                    # argument, correct for a real signature) silently locks every
                    # prototype's count at 1 no matter its real arity. Confirmed on
                    # the corpus: `sub Get8u($$) { return DoUnpackStd('C', @_); }`
                    # (real arity 0, no shift/my-unpacking at all) and `sub
                    # HDump($$$$;$$$)` (real arity 7, seven sequential shifts) both
                    # measured got=1. A prototype gives sigil TYPES, not a reliable
                    # argument COUNT (a real signature's own comma-count heuristic
                    # doesn't apply, and summing sigils isn't equivalent to arity
                    # once `;` marks an optional boundary either) -- so a prototype is
                    # treated exactly like perl's signature-LESS traditional subs
                    # already are (#1519): skip it and fall through to the same
                    # body-idiom scan (`_args_findall_sum_groups`, groups 3/4/5)
                    # rather than trusting the declaration at all.
                    prototype_groups = rules.get("_args_prototype_groups")
                    is_bare_prototype = False
                    if prototype_groups and arg_match.lastindex in prototype_groups:
                        proto_inner = (
                            stripped[1:-1] if stripped.startswith("(") and stripped.endswith(")") else stripped
                        )
                        is_bare_prototype = bool(re.fullmatch(r"[$@%\\;+*&]*", proto_inner))
                    if bare_body_groups and arg_match.lastindex in bare_body_groups:
                        # Zig (#1645): unlike python's args group (which still shares
                        # group(0) with "def name(...)" and so needs the #1199
                        # self-contained-"(...)" detection above to know it's already
                        # unwrapped), zig's "args" regex captures ONLY the inner
                        # parameter-list text -- there is no surrounding "(...)" in
                        # the captured group at all, by construction of the regex
                        # itself. That broke BOTH downstream heuristics:
                        #   - comma-free single param (`self: Default`) has an
                        #     internal space in its type annotation, so the
                        #     whitespace-split fallback below miscounted it as 2
                        #     tokens instead of 1 (measured got=2/3 against real=1,
                        #     the majority of zig's args mismatches).
                        #   - multi-param lists where a param's TYPE itself contains
                        #     literal parens (`ctx: @This()`, `fn (?*anyopaque) void`
                        #     function-pointer params -- both idiomatic, common Zig)
                        #     broke `_count_top_level_args`'s own wrapper-detection:
                        #     it assumes the first "(" it finds via `.find("(")` is
                        #     the outer wrapper of the whole signature (true for
                        #     python's "def foo(x, y)"-shaped capture) and re-slices
                        #     to "between that paren and its match" -- for zig's
                        #     already-bare capture that first "(" is instead some
                        #     inner type's own parens (e.g. `@This()`'s empty pair),
                        #     silently truncating or zeroing the counted body
                        #     (measured got=0/1 against real up to 12).
                        # `treat_as_body=True` skips that wrapper-detection entirely
                        # and depth-counts commas over the ENTIRE captured string as
                        # already being the parameter-list body, which is correct by
                        # construction for this regex shape.
                        args_count = self._count_top_level_args(args_str, treat_as_body=True)
                    elif findall_max_groups and arg_match.lastindex in findall_max_groups:
                        # Shell (#1518): a single match only ever sees the FIRST
                        # positional-parameter reference in the block, silently
                        # dropping every one after it (`readlink "$1"` ... `"$2"`
                        # measured got=1, not 2). Re-scans the whole block for
                        # every match this rule's pattern can find and takes the
                        # max positional index via `_count_shell_positional_max`,
                        # instead of trusting the single leftmost match found above.
                        search_text = args_search_text if args_search_text is not None else block
                        all_matches = [m.group(0) for m in args_pattern.finditer(search_text)]
                        args_count = self._count_shell_positional_max(all_matches)
                    elif findall_sum_groups and (arg_match.lastindex in findall_sum_groups or is_bare_prototype):
                        # Perl (#1519): traditional subs commonly unpack their
                        # args across MULTIPLE statements -- one `my $class =
                        # shift;` for the invocant plus a later `my ($a, $b) =
                        # @_;` for the rest, or several sequential `my $x =
                        # shift;` lines -- and a single match only ever sees
                        # the first one. Re-scans the whole block and sums each
                        # matched statement's own contribution: a self-contained
                        # "(...)" match (the `my (...) = @_` shape) contributes
                        # its comma-count; anything else matching one of these
                        # groups (the tightened `my $x = shift` shape, which
                        # deliberately excludes `shift @other`/`shift(@other)` --
                        # those shift a DIFFERENT array, not @_) contributes
                        # exactly 1. Reached either when the single leftmost match
                        # above ISN'T a real declared signature (group 2) at all, or
                        # (#1607) IS group 2 but is a bare-sigil legacy PROTOTYPE
                        # rather than a real named signature -- see `is_bare_prototype`
                        # above. A sub with an actual named signature (real commas,
                        # real identifiers) still takes the self-contained-"(...)"
                        # branch below unchanged.
                        search_text = args_search_text if args_search_text is not None else block
                        total = 0
                        for m in args_pattern.finditer(search_text):
                            if not m.lastindex or m.lastindex not in findall_sum_groups:
                                continue
                            sub_str = (m.group(m.lastindex) or "").strip()
                            if (
                                sub_str.startswith("(")
                                and sub_str.endswith(")")
                                and self._matching_paren_end(sub_str, 0) == len(sub_str) - 1
                            ):
                                total += self._count_top_level_args(sub_str)
                            else:
                                total += 1
                        args_count = total
                    elif tcl_pattern_list_groups and arg_match.lastindex in tcl_pattern_list_groups:
                        # Tcl default-value braces (#1512):
                        # Tcl allows nested braces like {db db} for default
                        # parameter values, which should count as a single argument.
                        args_count = self._count_tcl_arg_list(stripped)
                    elif pattern_list_groups and arg_match.lastindex in pattern_list_groups:
                        # Haskell signature-less equation LHS (#1505 follow-up):
                        # a naive whitespace split would wrongly split a single
                        # parenthesized compound pattern like `(MetaList xs)`
                        # into two tokens (and the self-contained-"(...)"
                        # branch below only handles the case where the ENTIRE
                        # capture is one paren group, not a mix of bare and
                        # parenthesized patterns like `newval (MetaList xs)`),
                        # so this needs its own dedicated depth-aware counter,
                        # same rationale as arrow_count_groups just above.
                        args_count = self._count_haskell_pattern_list(stripped)
                    elif arrow_count_groups and arg_match.lastindex in arrow_count_groups:
                        # Haskell `::` type signature (#1209): curried arity
                        # is the top-level arrow count, not a comma-separated
                        # list or a whitespace-token count -- neither maps
                        # onto Haskell's syntax at all (a signature has no
                        # commas, and naive whitespace-splitting would count
                        # every type constructor and "->" token as if it were
                        # its own argument). Gated on an explicit, opt-in
                        # rules-dict flag naming the SPECIFIC capture-group
                        # index this applies to (haskell's args rule has a
                        # separate, differently-shaped lambda-parameter
                        # group too) rather than sniffing "does stripped
                        # contain '->'" -- a real signature can have ZERO
                        # arrows (`noop :: IO ()`), so content-based
                        # detection can't distinguish "Haskell type sig,
                        # zero args" from "not a type sig at all" the way
                        # every other branch here safely can from shape alone.
                        args_count = self._count_haskell_type_arrows(stripped)
                    elif (
                        stripped.startswith("(")
                        and stripped.endswith(")")
                        and self._matching_paren_end(stripped, 0) == len(stripped) - 1
                    ):
                        # #1199: a capture group whose ENTIRE span is a self-contained
                        # "(...)" pair (true of python's def/lambda-with-parens args
                        # group once it stops sharing group(0) with the "def name"
                        # prefix) is unambiguously the real parameter list -- a
                        # comma-free non-empty body there is exactly ONE argument, not
                        # zero. The old code could only decide via "does args_str
                        # contain a comma", which silently overcounted every
                        # zero/one-arg signature by +1 (the "def name(...)" prefix
                        # itself supplied a spurious extra whitespace-split token).
                        # Signatures that AREN'T self-contained (e.g. Scheme's
                        # `(define (func arg1 arg2)`, whose outer "(define" paren
                        # never closes within the capture) fall through unchanged to
                        # the original comma/whitespace-split heuristics below.
                        args_count = self._count_top_level_args(stripped)
                    elif colon_selector_groups and arg_match.lastindex in colon_selector_groups:
                        # Objective-C keyword-message selector (#1209,
                        # #1335) -- the only shape here whose parameters
                        # aren't inside a single "(...)" span at all, so
                        # neither the self-contained branch above nor the
                        # comma-based one below apply. Gated on an explicit,
                        # opt-in rules-dict flag naming the SPECIFIC
                        # capture-group index this applies to (same
                        # convention as haskell's `_args_arrow_count_groups`)
                        # rather than sniffing "does stripped start with
                        # `label?:(`" -- #1335 made the `(Type)` cast
                        # optional, so shape-based detection can no longer
                        # tell a real untyped segment (`back:sender`) apart
                        # from unrelated `label: value` text by content alone.
                        args_count = self._count_colon_selector_segments(stripped)
                    elif stripped and stripped != "()":
                        if "," in args_str:
                            args_count = self._count_top_level_args(args_str)
                        else:
                            # Handle space-separated arguments (Lisp/Scheme/Shell)
                            args_count = self._count_space_separated_args(args_str)
                elif args_search_text is not None and self.primary_lang_id in ("c", "cpp"):
                    # #2012: Pattern 1 - The cpp args regex rejects `operator()` syntax and
                    # out-of-class methods with non-whitelisted types (e.g. `mlir::ModuleOp`).
                    # Since func_start already validated this is a function, we can reliably
                    # fallback to the structural counter.
                    args_count = self._count_top_level_args(args_search_text)
                elif args_search_text is not None and "(" in args_search_text and self.primary_lang_id == "dart":
                    # #2309-followup: dart's `args` regex can't match an operator overload
                    # (`bool operator ==(Object other)`, `Widget operator [](int i)`) -- the
                    # `==`/`[]` sits between the name token and the `(`, so `.search()`
                    # returns None and the count silently falls to 0 against tree-sitter's
                    # correct 1. func_start already validated this is a real function; count
                    # its balanced parameter span structurally. Guarded on a literal `(` so
                    # a paren-less getter body (`Rect get bounds {`, whose args_search_text
                    # has none) still correctly reads 0, not 1.
                    args_count = self._count_top_level_args(args_search_text)
            except Exception as e:
                self.logger.debug(f"Argument-count regex extraction failed, leaving args_count 0: {e}")

        # #1918: overrides whatever the generic single-match derivation above computed.
        # ABAP's `args` regex (see language_standards.py's own comment) is intentionally a
        # per-CLAUSE existence detector -- `.search()` finds one match, once, and that
        # match's captured text is just the bare keyword (IMPORTING/EXPORTING/...), which
        # none of the generic derivation strategies above can turn into a real parameter
        # COUNT (a 4-parameter IMPORTING clause and a 0-parameter one produce the identical
        # single match). Callers that already know the real count via a dedicated,
        # language-specific counter (currently only ABAP's caller in _slice_by_labels) pass
        # it here instead of trying to force this generic path to produce it.
        if args_count_override is not None:
            args_count = args_count_override

        texture_str = self._classify_function(name, block, rules)

        # ---> THE FIX 1: SIGNAL-ANCHORED LOC <---
        # Cap the 'weight-bearing' lines to 10x the number of actual logic signals.
        # A massive dictionary with 0 signals shrinks to an effective_loc of 10.
        total_signals = branch_hits + linear_hits + args_count
        effective_loc = min(loc, (total_signals + 1) * 10)

        # ---> THE FIX 2: SUB-LINEAR ARGUMENT DAMPENER & BIG-O SCALAR <---
        # Apply a square root to the arguments to prevent combinatorial magnitude explosions
        # on edge-case mega-functions, while preserving the core structural philosophy.
        arg_multiplier = math.sqrt(args_count + 1)

        # Calculate magnitude using the dampened arguments and logic-bounded length
        magnitude = float((branch_hits + 1) * arg_multiplier + (0.05 * effective_loc))

        # ---> THE FIX: LOGIC TOPOLOGY MATH <---
        # Calculate the Control Flow Ratio and the Fractal Fibonacci Angle (Theta)
        # #11125: decision points per coding line, the file level's definition (#2770): non-blank lines of the
        # comment-stripped block, never a share of the structural_boundaries tally. It can exceed 1 (a one-line
        # function with several decisions), so only the angle is clamped, to stay in 22.5..90.
        code_lines = sum(1 for line in block.splitlines() if line.strip())
        control_flow_ratio = branch_hits / max(code_lines, 1)
        angle = 22.5 + (1.0 - min(control_flow_ratio, 1.0)) * 67.5

        # ---> NEW: THE DOCUMENTATION TETHER <---
        # Re-attach the human intent using the exact starting line coordinate!
        docstring = self._extract_documentation_tether(start_line, self.primary_lang_id)

        # ---> NEW: LEVEL 3 WIRING (Function Call Chains) <---
        # We scan the block for explicit function invocation edges.
        # Epic #3264: Route via the language's specific paradigm.
        # Fallback is explicitly removed: if a language does not configure calls_out,
        # it is returned as empty (intentional blindness) rather than guessing.
        invocation_pattern = rules.get("calls_out")

        # #3329: for the C-style family, the receiver chain written before each
        # callee (`utils.parse` -> `utils`) rides beside calls_out_to, keyed by
        # callee name, so the list itself keeps its element type. Other
        # invocation families name their callee with a verb or by position and
        # carry no qualifier: their map stays empty, meaning "not captured".
        qualifiers_seen: dict[str, list[str]] = {}
        bare_invoked: set[str] = set()
        self_invoked: set[str] = set()
        expr_chains_seen: dict[str, list[str]] = {}
        # #3835: argument counts per callee, where overloads are chosen by them
        arities_seen: dict[str, list[int]] = {}
        track_arities = bool(self.languages.get(self._call_lang(), {}).get("calls_out_arities"))
        char_widths_seen: dict[str, list[str]] = {}
        arg0_kinds_seen: dict[str, list[str]] = {}
        receiver_text: str | None = None
        typing_text: str | None = None
        raw_calls: list[str] = []
        header_only: set[str] = set()
        invoked: set[str] = set()
        own_leaf: str | None = None
        own_qualifiers: set[str] = set()
        bare_self_hits = 0
        kept_super = False
        # #3641: the ignored names that are still calls when written as members (`p.catch(`)
        member_ignore = rules.get("_calls_out_ignore") or frozenset()
        member_fold = self.languages.get(self._call_lang(), {}).get("identifier_case") == IDENTIFIER_CASE_INSENSITIVE
        member_kept: set[str] = set()
        deref_names: set[int] = set()  # #10128: offsets of the names called as `(*name)(`
        # #5699: an Objective-C method header (`- (int)f:(int)a`) is no call match, so its first bare `f(` is a body call
        own_header_seen = self.primary_lang_id == "objective-c" and block.lstrip()[:1] in ("-", "+")
        arrow_header = self._call_lang() in _JS_MODULE_LANGS
        if invocation_pattern:
            # Apply literal shield to avoid capturing words inside strings
            safe_block = self._call_scan_shield(block)
            message_receivers = bool(self.languages.get(self.primary_lang_id, {}).get("calls_out_message_receivers"))
            if message_receivers or _is_qualified_calls_out(invocation_pattern):
                # #10128: before the mask, which blanks the type that tells a declarator from a call
                if self.languages.get(self.primary_lang_id, {}).get("calls_out_deref_callees"):
                    safe_block, deref_names = _open_deref_calls(safe_block)
                # #6454: the same mask as below; same length, so every position stays valid
                masked_q = rules.get("_calls_out_masked_blocks")
                if isinstance(masked_q, re.Pattern):
                    safe_block = masked_q.sub(_blank_masked_match, safe_block)
                # #8161 (X3): typing reads the declarations, which the rewrite below blanks for Rust
                typing_text = safe_block
                # #6454: a same-length rewrite (rust `let` / `for` binding patterns) applies here too
                safe_block = _rewrite_for_calls(rules, safe_block)
                receiver_text = safe_block
                # #3360 (C5): note which callees were captured only on a nested
                # func_start header (`def inner(`). _function_slice drops them
                # once it knows the slicer really emitted that nested unit.
                # #3359: the annotation-free variant (java/kotlin/swift/dart/
                # groovy/scala) gets the same check, #3377: so does ruby's.
                decl_headers = _declaration_headers(rules.get("func_start"), safe_block)
                # #3644 (C3): `Type var(args)` constructs a Type, not a call to
                # `var`. Only in the body, so the unit's own `Status run(` header
                # never becomes a call to its return type.
                body_start = (
                    safe_block.find("{")
                    if self.languages.get(self.primary_lang_id, {}).get("calls_out_declarator_constructs")
                    else -1
                )
                # #10128: the unit's own brace; `namespace n { T Box<T>::m(` opens before the header
                own_brace = _own_body_brace(safe_block, body_start)
                # #3644: a `Class::method` unit's own header and its recursion name
                # the bare leaf, which the self-name filter below (qualified) never
                # matches. Drop the leaf when it is unqualified or qualified by the
                # unit's own class or `this`; `child->method(` stays a call.
                unit_parts = _UNIT_NAME_SEPARATORS.split(name)
                own_leaf = unit_parts[-1] if len(unit_parts) > 1 else None
                # #6266: a destructor `~X` names its header `X(`, which is no call
                own_dtor = unit_parts[-1][1:] if unit_parts[-1].startswith("~") else None
                own_qualifiers = {"", "this", "self", ".".join(unit_parts[:-1]), unit_parts[-2]} if own_leaf else set()
                header_end = (
                    _header_macro_span(safe_block)
                    if self.languages.get(self.primary_lang_id, {}).get("calls_out_header_macros_are_not_calls")
                    else 0
                )
                init_span: tuple[int, int] | None = None
                base_spans: list[tuple[int, int]] | None = None
                kt_apply_spans = _kotlin_apply_spans(safe_block) if self.primary_lang_id == "kotlin" else []
                default_spans: list[tuple[int, int]] | None = None
                for m in invocation_pattern.finditer(safe_block):
                    # #5639: a message send's groups are (receiver, selector); a C call's is group 1
                    # group 4 is a keyword send to a call receiver (`[f(x) a:1]`)
                    send_group = next((g for g in (3, 4) if g <= m.re.groups and m.group(g) is not None), None)
                    is_send = message_receivers and send_group is not None
                    callee = m.group(send_group) if is_send else m.group(1)
                    callee_pos = m.start(send_group) if is_send else m.start(1)
                    # #5629: a macro in the unit's header (its defining macro, a parameter-list macro).
                    if callee_pos < header_end and _HEADER_MACRO_NAME.match(callee):
                        continue
                    if self.primary_lang_id == "cpp" and _is_udl_suffix(safe_block, callee_pos, callee):
                        continue
                    if self.primary_lang_id == "cpp" and _is_function_type_arg(safe_block, callee_pos, m.end(1)):
                        continue
                    conversion = (
                        _CONVERSION_OPERATOR_RE.search(safe_block, max(0, callee_pos - 64), callee_pos)
                        if self.primary_lang_id == "cpp"
                        else None
                    )
                    if conversion and not _is_conversion_call(safe_block, conversion.start(), m.end(1)):
                        continue
                    if self.primary_lang_id == "cpp":
                        if default_spans is None:
                            default_spans = _default_arg_spans(safe_block)
                        if any(lo <= callee_pos < hi for lo, hi in default_spans):
                            continue
                    if callee in _DECLARATOR_BUILTIN_TYPES and _FNPTR_DECLARATOR_RE.match(safe_block, m.end(1)):
                        continue
                    arity_at: int | None = None
                    if 0 <= body_start < callee_pos:
                        declared = (
                            None
                            if callee in _DECLARATOR_NEVER_NAMES
                            else _declarator_type_callee(safe_block, callee_pos)
                        )
                        if declared is not None:
                            if not declared[0]:
                                continue
                            # #9328: `Type name(int)` / `Type name()` declares a function, it calls nothing
                            if _declarator_is_function_declaration(safe_block, callee_pos + len(callee)):
                                continue
                            # #8161 (P3): `Type var(args)` passes its arguments at the declarator's `(`
                            arity_at = callee_pos + len(callee)
                            callee, callee_pos = declared
                        elif callee in _FUNCTIONAL_CAST_KEYWORDS and not safe_block[:callee_pos].rstrip().endswith(
                            "operator"
                        ):
                            continue
                    if (
                        not is_send
                        and self.primary_lang_id == "cpp"
                        and callee != own_dtor
                        and _EXPLICIT_DTOR_RE.search(safe_block, max(0, callee_pos - 16), callee_pos)
                    ):
                        tilde = safe_block.rindex("~", 0, callee_pos)
                        callee, callee_pos = "~" + callee, tilde
                    if _is_operator_word(safe_block, callee_pos, callee, self._call_lang()):
                        continue
                    name_start = _member_start(safe_block, callee_pos, self._call_lang())
                    if _is_member_only_name(callee, member_ignore, self._call_lang(), member_fold):
                        if _is_member_name(safe_block, name_start, self._call_lang()):
                            member_kept.add(callee)
                        elif callee != "super":  # a bare `super(` is kept below (#3772)
                            continue  # the bare keyword adds no qualifier or arity
                    if is_send:
                        qualifier = _message_receiver(m.group(2))
                    else:
                        qualifier = _call_qualifier(
                            safe_block,
                            name_start,
                            _qualifier_separators(self._call_lang()),
                            self._call_lang() in _RUBYISH,
                        )
                    qualifier = _mark_macro_qualifier(
                        self.primary_lang_id, safe_block, callee_pos + len(callee), qualifier
                    )
                    # #5628: a bare `leaf(` may reach a different unit of that name, in this file
                    # or another: kept, and the call resolver drops it when it only resolves to
                    # the unit itself. Anything written with a receiver or scope is the unit itself.
                    if (
                        callee == own_leaf
                        and qualifier
                        and (
                            qualifier in own_qualifiers
                            # #3772: the header `Foo<T>::m(` reads as `<expr>`; #10128: past the body's `{`,
                            # `<expr>` is a real receiver (`a[i]->m(`, `X::get().m(`), kept like an inline unit's
                            or (
                                self.primary_lang_id == "cpp"
                                and qualifier == "<expr>"
                                and not 0 <= own_brace < callee_pos
                            )
                        )
                    ):
                        continue
                    if callee == own_dtor and callee_pos > 0 and safe_block[callee_pos - 1] == "~":
                        continue
                    if (
                        self.primary_lang_id == "zig"
                        and callee != "import"
                        and callee_pos > 0
                        and safe_block[callee_pos - 1] == "@"
                    ):
                        # #10712: `@intCast(` is a compiler builtin, never the repo function `intCast`. It stays a
                        # call (calls_out counts it), marked like a Rust macro so the resolver draws no edge.
                        # `@import` keeps its plain qualifier: the import pass reads it.
                        qualifier = _MACRO_QUALIFIER_PREFIX + qualifier
                        if callee == "call":
                            # #10712: `@call(.auto, f, .{})` calls `f`: record it as a call of its own
                            target = _zig_at_call_target(safe_block, callee_pos + len(callee))
                            if target:
                                t_qual, t_name = target
                                invoked.add(t_name)
                                raw_calls.append(t_name)
                                t_seen = qualifiers_seen.setdefault(t_name, [])
                                if t_qual not in t_seen:
                                    t_seen.append(t_qual)
                    call_len = len(callee)
                    if track_arities and callee == "this" and not qualifier and name[:1].isupper():
                        # #3772: `this(...)` chains to a sibling constructor, which is named like the unit
                        callee = name
                    if track_arities and callee == "super" and not qualifier:
                        # #3772: `super(...)` chains to the superclass constructor; the resolver names the parent
                        kept_super = True
                    is_decl = callee_pos == m.start(1) and _is_declaration_header(decl_headers, m)
                    own_header_call = callee == name and not qualifier and not own_header_seen
                    if callee == name and not qualifier:
                        # the first bare match of the unit's own name is its own header; #8161 (X1): not
                        # past an arrow, as an `inst.f = () => f(inst)` header never spells `f(`
                        if (own_header_seen or (arrow_header and "=>" in safe_block[:callee_pos])) and not is_decl:
                            bare_self_hits += 1
                        own_header_seen = True
                    if is_decl:
                        header_only.add(callee)
                    else:
                        invoked.add(callee)
                    raw_calls.append(callee)
                    seen = qualifiers_seen.setdefault(callee, [])
                    marked = _mark_scope_qualifier(self.primary_lang_id, safe_block, callee_pos, qualifier)
                    if self.primary_lang_id == "cpp" and not qualifier and callee_pos == m.start(1):
                        if init_span is None:
                            init_span = _ctor_init_span(safe_block) or (0, 0)
                        if _in_init_list_head(safe_block, init_span, callee_pos):
                            marked = INIT_LIST_QUALIFIER
                    if self.primary_lang_id == "solidity" and name == "__global_context__" and not qualifier:
                        # #10707: `contract C is Base(1) {` runs Base's constructor; only a base-list entry is one
                        if base_spans is None:
                            base_spans = _solidity_base_list_spans(safe_block)
                        if any(_in_init_list_head(safe_block, sp, callee_pos) for sp in base_spans):
                            marked = INIT_LIST_QUALIFIER
                    if self.primary_lang_id == "solidity" and name == "constructor" and not qualifier:
                        # #10707: `constructor() Base(1) {}` runs the base constructor; only a header entry is one
                        if init_span is None:
                            init_span = _solidity_ctor_header_span(safe_block) or (0, 0)
                        if _in_init_list_head(safe_block, init_span, callee_pos):
                            marked = INIT_LIST_QUALIFIER
                    if conversion:
                        marked = CONVERSION_CALL_QUALIFIER
                    if callee_pos in deref_names and not qualifier:
                        marked = VARIABLE_QUALIFIER  # #10128: `(*fp)(` is whatever the pointer holds
                    if self.primary_lang_id == "objective-c" and not is_send and qualifier:
                        # #10712: `o.f(` / `o->f(` outside a message send is a call through a struct field (or a
                        # block property): whatever the field holds, never the C function named `f`
                        marked = VARIABLE_QUALIFIER
                    if (
                        marked == "<expr>"
                        and self.primary_lang_id == "java"
                        and _on_string_literal(safe_block, callee_pos)
                    ):
                        marked = "String"  # #11127: `"abc".length()` is java.lang.String's, never a repo method
                    if marked not in seen:
                        seen.append(marked)
                    if not is_decl:
                        if not marked:
                            bare_invoked.add(callee)
                        elif marked in ("self", "cls"):
                            self_invoked.add(callee)
                    if marked == "<expr>" and not is_send:
                        chain = extract_expr_chain(
                            safe_block,
                            name_start,
                            _qualifier_separators(self._call_lang()),
                            cpp=self.primary_lang_id == "cpp",
                            java=self.primary_lang_id == "java",
                        )
                        if chain:
                            seen_chains = expr_chains_seen.setdefault(callee, [])
                            if chain not in seen_chains:
                                seen_chains.append(chain)
                    elif kt_apply_spans and not qualifier and not own_header_call:
                        enclosing_apply = [s for s in kt_apply_spans if s[0] < callee_pos < s[1]]
                        if enclosing_apply:
                            _, _, a_qual, a_chain = max(enclosing_apply, key=lambda s: s[0])
                            if a_qual not in seen:
                                seen.append(a_qual)
                            if a_chain:
                                seen_chains = expr_chains_seen.setdefault(callee, [])
                                if a_chain not in seen_chains:
                                    seen_chains.append(a_chain)
                    if track_arities and not own_header_call:
                        arity_open = callee_pos + call_len if arity_at is None else arity_at
                        if self.primary_lang_id == "kotlin" and _KOTLIN_NOT_NULL_CALL.match(safe_block, arity_open):
                            arity_open += 2  # #10124: `f!!(a)` passes its arguments after the `!!`
                        arity = _call_arity(safe_block, arity_open)
                        if self.primary_lang_id == "kotlin":
                            # #8161 (PR 5): a trailing lambda is one more argument (`f(a) { .. }`, `f { .. }`)
                            arity = _kotlin_trailing_lambda_arity(safe_block, arity_open, arity)
                        if arity is not None and arity not in arities_seen.setdefault(callee, []):
                            arities_seen[callee].append(arity)
                        if (
                            self.primary_lang_id == "cpp"
                            and arity_open < len(safe_block)
                            and safe_block[arity_open] == "("
                        ):
                            arg_end = _match_paren_end(safe_block, arity_open)
                            if arg_end > arity_open:
                                raw_args = safe_block[arity_open + 1 : arg_end]
                                if _CPP_WCHAR_LIT.search(raw_args):
                                    cw = "wchar"
                                elif _CPP_UTF_WIDE_LIT.search(raw_args):
                                    cw = "utf_wide"
                                elif '"' in raw_args:
                                    cw = "narrow"
                                else:
                                    cw = ""
                                if cw and cw not in char_widths_seen.setdefault(callee, []):
                                    char_widths_seen[callee].append(cw)
                                a0 = raw_args.lstrip()
                                ak = (
                                    "compiled_str"
                                    if a0.startswith("FMT_COMPILE(")
                                    else ("str" if _CPP_STR_LIT_START.match(a0) else "other")
                                )
                                if ak not in arg0_kinds_seen.setdefault(callee, []):
                                    arg0_kinds_seen[callee].append(ak)
            else:
                # #3393: a language whose calls can name the callee as a quoted
                # literal (COBOL `CALL 'SUBPROG'`) declares the verb that
                # precedes it. The shield blanks every literal, so the callee
                # vanished; this view blanks every literal EXCEPT the one right
                # after that verb, so `DISPLAY 'CALL X'` still cannot match.
                literal_callee = rules.get("_calls_out_literal_callee")
                if isinstance(literal_callee, re.Pattern):
                    safe_block = _blank_literals_except_callee(block, literal_callee)
                # #4304: blocks of another language embedded in this one (COBOL EXEC ... END-EXEC)
                # hold no call of this language; blanked with their line breaks kept.
                masked = rules.get("_calls_out_masked_blocks")
                if isinstance(masked, re.Pattern):
                    # #6454: a named group `mask` blanks only that span (rust `matches!(x, PATTERN)`
                    # keeps the macro name a call); a pattern without one blanks the whole match.
                    safe_block = masked.sub(_blank_masked_match, safe_block)
                # #5909: a context a regex cannot carry (balanced braces / parens): the language's own
                # same-length rewrite blanks what is not a call and puts a hidden body in command position.
                safe_block = _rewrite_for_calls(rules, safe_block)
                if self.languages.get(self.primary_lang_id, {}).get("calls_out_namespace_qualifiers"):
                    own_ns_leaf = name.rpartition("::")[2] if "::" in name else None
                    own_ns = name.rpartition("::")[0].strip(":").rsplit("::", 1)[-1] if "::" in name else ""
                    for m in invocation_pattern.finditer(safe_block):
                        callee = m.group(1)
                        if not callee:
                            continue
                        callee_pos = m.start(1)
                        qual = ""
                        if callee_pos >= 2 and safe_block[callee_pos - 2 : callee_pos] == "::":
                            q_end = callee_pos - 2
                            q_start = q_end
                            while q_start > 0 and (
                                safe_block[q_start - 1].isalnum() or safe_block[q_start - 1] in "_-:"
                            ):
                                q_start -= 1
                            raw_qual = safe_block[q_start:q_end].strip(":")
                            qual = raw_qual.rsplit("::", 1)[-1] if raw_qual else ""
                        if own_ns_leaf and callee == own_ns_leaf and qual in ("", own_ns):
                            continue
                        marked = (_SCOPE_QUALIFIER_PREFIX + qual) if qual else ""
                        raw_calls.append(callee)
                        seen = qualifiers_seen.setdefault(callee, [])
                        if marked not in seen:
                            seen.append(marked)
                elif callable(rules.get("_calls_out_scan")):
                    # #9969: a language whose calls a regex cannot read (AGC interpretive code names its
                    # call target on a later operand line) scans the shielded block itself.
                    raw_calls = rules["_calls_out_scan"](safe_block)
                elif self._call_lang() in _KEYWORD_MEMBER_SEPARATORS:
                    # #10123: powershell records no qualifiers, so it reads its member calls here
                    for m in invocation_pattern.finditer(safe_block):
                        callee = m.group(1)
                        if _is_member_only_name(callee, member_ignore, self._call_lang(), member_fold):
                            if not _is_member_name(safe_block, m.start(1), self._call_lang()):
                                continue
                            member_kept.add(callee)
                        raw_calls.append(callee)
                else:
                    raw_calls = invocation_pattern.findall(safe_block)
                    if invocation_pattern.groups > 1:
                        # #5639: one group per alternative (Objective-C: C call, message selector)
                        raw_calls = [next((g for g in m if g), "") for m in raw_calls]
                # #5638: a Fortran function reference `x = F(a)` has no verb; the statement scan
                # also keeps `CALL F` in source order, and the verb regex's finds stay as a floor.
                if self.languages.get(self.primary_lang_id, {}).get("calls_out_function_refs"):
                    scanned = fortran_call_names(safe_block, rules.get("_calls_out_ignore") or frozenset())
                    raw_calls = scanned + [c for c in raw_calls if c not in scanned]
            if self._det_dispatch:  # #8151: `perform(a, b)` calls the paragraphs a..b
                raw_calls += [c for c in det_expand_perform(safe_block, self._det_dispatch) if c not in raw_calls]

        macro_calls = _C_REPO_MACRO_CALLS
        if _C_REPO_MACRO_CALLS and self._c_local_macro_calls and self.primary_lang_id == "c":
            overrides = {
                k: v[0]
                for k, v in self._c_local_macro_calls.items()
                if k in _C_REPO_MACRO_CALLS and not _C_REPO_MACRO_CALLS[k] and v[1] < end_idx and start_idx < v[2]
            }
            if overrides:
                macro_calls = {**_C_REPO_MACRO_CALLS, **overrides}
        # #6770: a macro invoked here calls what its body calls, as the compiler's expansion makes it this unit's call.
        if self._c_obj_macro_calls and self.primary_lang_id in _UNSET_TOGGLE_LANGS:
            obj_callees = [
                c
                for om in dict.fromkeys(_C_OBJ_STMT_USE.findall(safe_block))
                if (entry := self._c_obj_macro_calls.get(om)) is not None and entry[1] <= start_idx < entry[2]
                for c in sorted(entry[0])
                if c != name
            ]
            if obj_callees:
                for c in obj_callees:
                    raw_calls.append(c)
                    if qualifiers_seen:
                        qualifiers_seen.setdefault(c, [""])
                if macro_calls:
                    for c in _macro_expansion_callees(obj_callees, macro_calls):
                        raw_calls.append(c)
                        if qualifiers_seen:
                            qualifiers_seen.setdefault(c, [""])
        if macro_calls and self.primary_lang_id in _UNSET_TOGGLE_LANGS:
            # #6266: a function named like a macro (`M_Malloc` over `#define M_Malloc(s) M_Malloc_Dbg(...)`) names
            # its own header, which the macro never expands at; only a recursive use of the name does.
            seeds = raw_calls if bare_self_hits else [c for c in raw_calls if c != name]
            # #6266: a macro invoked in the init-list head that expands to member initializers (`: d(..),
            # STRUCT_MEMBER_ACCESSORS()`) names data members, not calls: the resolver drops one no class owns.
            entries = {
                c
                for macro in seeds
                if INIT_LIST_QUALIFIER in qualifiers_seen.get(macro, ())
                for c in macro_calls.get(INIT_LIST_QUALIFIER + macro, ())
            }
            for c in _macro_expansion_callees(seeds, macro_calls):
                raw_calls.append(c)
                if qualifiers_seen:
                    qualifiers_seen.setdefault(c, [INIT_LIST_QUALIFIER] if c in entries else [""])
            if self.primary_lang_id == "cpp" and (char_widths_seen or arg0_kinds_seen):
                for macro, cws in list(char_widths_seen.items()):
                    if macro in _C_REPO_MACRO_CALLS:
                        for c in _macro_expansion_callees([macro], _C_REPO_MACRO_CALLS):
                            for cw in cws:
                                if cw not in char_widths_seen.setdefault(c, []):
                                    char_widths_seen[c].append(cw)
                for macro, aks in list(arg0_kinds_seen.items()):
                    if macro in _C_REPO_MACRO_CALLS:
                        for c in _macro_expansion_callees([macro], _C_REPO_MACRO_CALLS):
                            for ak in aks:
                                if ak not in arg0_kinds_seen.setdefault(c, []):
                                    arg0_kinds_seen[c].append(ak)

        if invocation_pattern and self.primary_lang_id == "cpp":
            for c in _cpp_udl_callees(safe_block):
                raw_calls.append(c)
                if qualifiers_seen:
                    qualifiers_seen.setdefault(c, [""])

        # Per-language additions to the global ignore set (Epic #3264 Phase 3).
        # Authored lowercase in the profile. A case-insensitive language
        # (`identifier_case: insensitive`) compares casefolded, so it filters its
        # keywords in any spelling; #3359: a case-sensitive one compares exactly,
        # so a keyword never swallows a real callee spelled with capitals (go's
        # `func` keyword vs a `Func()` method, rust's `let` vs an `Expr::Let(`
        # variant, C#'s `this(` chaining vs a `factory.This()` call).
        lang_ignore = rules.get("_calls_out_ignore") or frozenset()
        if self._call_lang() in _UNSET_TOGGLE_LANGS:  # the C family (#10128)
            lang_ignore = lang_ignore | _C_NON_CALLEES
        global_exempt = _CALLS_OUT_GLOBAL_IGNORE_NOT_KEYWORDS.get(self.primary_lang_id, frozenset())
        _fold_ignore = (
            self.languages.get(self.primary_lang_id, {}).get("identifier_case") == IDENTIFIER_CASE_INSENSITIVE
        )
        # Deduplicate and filter (excluding the function calling itself recursively).
        # #3292: a `positional` language's units cannot be invoked by name, so a
        # callee spelled like the unit is never recursion -- `//IEFBR14 EXEC
        # PGM=IEFBR14` is a step running the program of the same name (step
        # names and program names are separate namespaces in JCL).
        self_name = (
            None
            if self.languages.get(self._call_lang(), {}).get("invocation_model") == INVOCATION_POSITIONAL
            or name_is_macro_argument  # #9327: `TEST_IMPL(f) { f(); }` calls a `f` that is not the unit
            else name
        )
        # #8161 (X1): a same-name call through another receiver or scope is not recursion: it is
        # kept with only those qualifiers (the unit's own `self.f()` / bare `f()` stay dropped).
        foreign_self: list[str] = []
        # Objective-C sends carry their receiver, but the resolver cannot narrow by it (no method owners).
        if self_name is not None and self.primary_lang_id != "objective-c" and qualifiers_seen.get(self_name):
            own = _OWN_RECEIVER_QUALIFIERS
            if self.primary_lang_id == "go":
                recv = _GO_RECEIVER_VAR.match(block)
                if recv:
                    own = own | {recv.group(1)}
            foreign_self = [q for q in qualifiers_seen[self_name] if q not in own]
            if foreign_self:
                qualifiers_seen[self_name] = foreign_self
        if self.primary_lang_id == "go" and qualifiers_seen:
            recv = _GO_RECEIVER_VAR.match(block)
            if recv:
                # #8161 (G1): the method's own receiver variable is `self` (`s.g()` in `func (s *S) f` is S's `g`)
                _own_receiver_is_self(qualifiers_seen, recv.group(1))
        calls_out = list(
            dict.fromkeys(
                c
                for c in raw_calls
                # #4305: a pattern alternative that only consumes text (COBOL `EXIT PERFORM`) captures ""
                if c
                and (
                    c in member_kept
                    or (
                        (c not in _CALLS_OUT_GLOBAL_IGNORE or c in global_exempt)
                        and ((c.casefold() if _fold_ignore else c) not in lang_ignore or (kept_super and c == "super"))
                    )
                )
                and (c != self_name or bool(foreign_self))
            )
        )

        # #3362: unconditional transfers (COBOL GO TO) -- not calls (contract C4),
        # but the paragraph they reach is still reached. Same shield, same
        # dedup, and a jump to its own unit (a loop) is dropped like recursion.
        transfer_pattern = rules.get("_transfers_out")
        transfers: list[str] = []
        if isinstance(transfer_pattern, re.Pattern):
            shielded = self._apply_literal_shield(block, self.primary_lang_id)
            transfers = list(dict.fromkeys(t for t in transfer_pattern.findall(shielded) if t != name))
        elif callable(transfer_pattern):
            # #9971: AGC's TCF/BZF and interpretive branches need its line scanner, not a regex.
            shielded = self._apply_literal_shield(block, self.primary_lang_id)
            transfers = list(dict.fromkeys(t for t in transfer_pattern(shielded) if t != name))

        js_code = ""
        js_scopes: list[Any] = []
        js_param_called: set[str] = set()
        js_factory_calls: dict[str, str] = {}
        js_shadowed: set[str] = set()
        if calls_out and qualifiers_seen and self.primary_lang_id in ("javascript", "typescript"):
            js_code = self._apply_literal_shield(block, self.primary_lang_id)
            js_scopes = js_param_scopes(js_code)
            # #10709: a bare call of a parameter (`new Promise(resolve => resolve(1))`) calls no repo function
            bare = [c for c in calls_out if "" in qualifiers_seen.get(c, ()) and c != name]
            bound = js_scopes + js_local_value_scopes(js_code, self._js_factories)
            js_param_called = js_parameter_calls(js_code, bare, bound)
            heads = {q.partition(".")[0] for quals in qualifiers_seen.values() for q in quals if q and q != "<expr>"}
            js_shadowed = js_shadowed_heads(js_code, heads - {"this", "super"}, bound)
            js_factory_calls = {
                # a factory the unit itself binds (a parameter `make`) is not the import of that name
                f"@factory:{c}": f if f.partition("#")[0] in js_param_called else self._js_imported_factory(f)
                for c in js_param_called
                if (f := js_factory_of(js_code, c, bound))
            }

        receiver_types: dict[str, str] = {}
        cpp_const_method = False
        cpp_const_recvs: list[str] = []
        cpp_char_width = ""
        cpp_arg0_kind = ""
        kt_scope_text: str | None = None
        if receiver_text is not None and self.languages.get(self.primary_lang_id, {}).get("calls_out_receiver_types"):
            receivers = {q for c in calls_out for q in qualifiers_seen.get(c, ()) if q and q != "<expr>"}
            if self.primary_lang_id in ("python", "embedded_python"):
                receivers |= {m.group(1) for m in _RECV_SELF_ASSIGN.finditer(receiver_text)}
                receivers |= multi_target_names(receiver_text)
            if self.primary_lang_id == "cpp":
                # Also type the base of 1-hop dotted C++ receivers (`pipe.read_end` -> `pipe`) and chains.
                receivers |= {q.partition(".")[0] for q in receivers if "." in q}
                for chs in expr_chains_seen.values():
                    for ch in chs:
                        base_seg = ch.split(".", 1)[0]
                        if base_seg and not base_seg.endswith("()"):
                            receivers.add(base_seg)
            if receivers and self.primary_lang_id == "java":
                receiver_types = _java_receiver_types(receiver_text, receivers, self._file_declared_types)
            elif receivers and self.primary_lang_id in TYPED_LANGS:
                # #8161 (X3): C++ / Go / Rust / TypeScript / JavaScript (core/receiver_types.py)
                receiver_types = receiver_types_of(
                    self.primary_lang_id, typing_text or receiver_text, receivers, self._file_declared_types
                )
            elif receivers and self.primary_lang_id in overload_types.LANGS:
                # #8161 (PR 5): C# / Kotlin parameters, locals, constructions and fields (core/overload_types.py)
                if self.primary_lang_id == "kotlin" and self._kt_file_index is not None:
                    kt_scope_text = overload_types.kotlin_enclosing_field_text(self._kt_file_index, start_idx)
                receiver_types = overload_types.receiver_types(
                    java_mask_literals(block),
                    receivers,
                    self._java_field_values,
                    self.primary_lang_id,
                    kt_field_text=kt_scope_text,
                )
            elif receivers and self.primary_lang_id in _RUBYISH:
                receiver_types = _ruby_receiver_types(receiver_text, receivers)
            elif receivers and self.primary_lang_id == "objective-c":
                receiver_types = objc_receiver_types(typing_text or receiver_text, receivers)  # #10706
            elif receivers:
                receiver_types = _python_receiver_types(receiver_text, receivers)
            if js_code:
                # #10711: the call a receiver arrives from (returned by it, or its callback's parameter) and the
                # namespace of its written type, for the resolver to judge (`@` = a fact)
                origins = js_call_result_heads(js_code, receivers) | js_callback_receivers(receivers, js_scopes)
                # #11127: a field the file only ever assigns a call (`this.s = net.connect(80)`)
                for r in receivers:
                    if r.startswith("this.") and not receiver_types.get(r) and r[5:] in self._js_field_heads:
                        origins[r] = self._js_field_heads[r[5:]]
                for r, head in origins.items():
                    receiver_types[f"@from:{r}"] = head
                fields = {
                    r: ns
                    for r, c in receiver_types.items()
                    if c and r.startswith("this.") and (ns := self._js_field_namespaces.get(r[5:]))
                }
                for r, ns in (js_type_namespaces(js_code, receiver_types) | fields).items():
                    receiver_types[f"@ns:{r}"] = ns
            # #10709: the call stays in `calls_out_to` (the unit does call it); the resolver draws no edge for it
            receiver_types.update({f"@param:{c}": "1" for c in js_param_called})
            receiver_types.update(js_factory_calls)
            receiver_types.update({f"@local:{head}": "" for head in js_shadowed})
            # what an array destructure of this unit's result takes, by position (`const [add] = make()`)
            if (
                self.primary_lang_id in ("javascript", "typescript")
                and "return [" in block
                and (returned := js_returned_names(self._apply_literal_shield(block, self.primary_lang_id)))
            ):
                receiver_types["@returns"] = returned
            if self.primary_lang_id == "cpp":
                hdr_end = receiver_text.find("{")
                if hdr_end > 0:
                    hdr = receiver_text[:hdr_end]
                    rp = hdr.rfind(")")
                    if rp > 0 and re.search(r"\bconst\b", hdr[rp + 1 :].split("->", 1)[0]):
                        cpp_const_method = True
                    # Match backwards from `rp` to the function's own `(`, skipping earlier
                    # `FMT_ENABLE_IF(...)` / macro parens in the template header.
                    lp = -1
                    if rp > 0:
                        pdepth = 0
                        for k in range(rp, -1, -1):
                            if hdr[k] == ")":
                                pdepth += 1
                            elif hdr[k] == "(":
                                pdepth -= 1
                                if pdepth == 0:
                                    lp = k
                                    break
                    if lp >= 0 and rp > lp:
                        param_slice = hdr[lp + 1 : rp]
                        if _CPP_NON_WCHAR_ENABLE.search(hdr) or _CPP_UTF_WIDE_PARAM.search(param_slice):
                            cpp_char_width = "utf_wide"
                        elif _CPP_WCHAR_PARAM.search(param_slice):
                            cpp_char_width = "wchar"
                        elif _CPP_NARROW_PARAM.search(param_slice):
                            cpp_char_width = "narrow"
                        if _CPP_ARG0_COMPILED_STR.search(hdr):
                            cpp_arg0_kind = "compiled_str"
                        elif _CPP_ARG0_COMPILED_FMT.search(hdr):
                            cpp_arg0_kind = "compiled_fmt"
                        else:
                            # First top-level parameter (before any comma at depth 0)
                            p0_end = len(param_slice)
                            pdepth = 0
                            for pi, pch in enumerate(param_slice):
                                if pch in "(<[":
                                    pdepth += 1
                                elif pch in ")>]":
                                    pdepth = max(0, pdepth - 1)
                                elif pch == "," and pdepth == 0:
                                    p0_end = pi
                                    break
                            p0 = param_slice[:p0_end]
                            if _CPP_ARG0_NON_STR.search(p0):
                                cpp_arg0_kind = "non_str"
                            elif _CPP_ARG0_STR.search(p0):
                                cpp_arg0_kind = "str"
                if receivers:
                    cpp_const_recvs = cpp_const_receivers(typing_text or receiver_text, receivers)
                if cpp_const_method and "this" not in cpp_const_recvs:
                    cpp_const_recvs.append("this")

        references: list[tuple[str, str]] = []
        property_reads: list[str] = []
        return_type: str | None = None
        if receiver_text is not None and self.languages.get(self.primary_lang_id, {}).get("reference_edges"):
            # `invoked`, not every capture: a nested `def f(` header is not a call,
            # and `return f` is then a reference to it. Separate bare vs self/cls
            # calls so `d.cancel()` does not hide a bare `canceller=cancel` reference.
            references = _python_references(
                receiver_text,
                bare_invoked,
                _UNIT_NAME_SEPARATORS.split(name)[-1],
                qualified_called=self_invoked,
            )
            property_reads = _python_property_reads(receiver_text, invoked, _UNIT_NAME_SEPARATORS.split(name)[-1])
            ret_m = _PY_RETURN_TYPE.match(receiver_text)
            if ret_m:
                return_type = ret_m.group(1).rsplit(".", 1)[-1]
        reference_quals: dict[str, list[str]] = {}
        for ref, qualifier in references:
            seen_q = reference_quals.setdefault(ref, [])
            if qualifier not in seen_q:
                seen_q.append(qualifier)

        arg_types: dict[str, list[list[str]]] = {}
        params: list[str] | None = None
        param_names_list: list[str] | None = None
        arity_range: tuple[int, int | None, int] | None = None
        if track_arities and self.languages.get(self.primary_lang_id, {}).get("calls_out_arg_types"):
            # the unit's own name too: a bare call to it is a sibling overload (`_overload_self_calls`)
            own_name = [name] if bare_self_hits and name not in calls_out else []
            arg_types, params, arity_range, param_names_list = self._java_call_arg_types(
                block, name, [*calls_out, *own_name], arities_seen
            )

        if track_arities and self.primary_lang_id == "cpp" and receiver_text is not None:
            # #8161 (P5): a default argument or a variadic widens the counts a call may pass
            arity_range = _cpp_header_arity_range(receiver_text, _UNIT_NAME_SEPARATORS.split(name)[-1])

        ctor_forms: dict[str, list[list[str | int]]] = {}
        if receiver_text is not None and self.languages.get(self.primary_lang_id, {}).get("calls_out_ctor_forms"):
            for typ, scope, n_args in ctor_sites(receiver_text):
                form: list[str | int] = [scope, n_args]
                if form not in ctor_forms.setdefault(typ, []):
                    ctor_forms[typ].append(form)

        sat: FunctionNode = {
            "name": name,
            "calls_out_to": calls_out,
            "references_to": list(reference_quals),
            "property_reads": property_reads,
            "calls_out_renames": {
                c: self._name_renames[c]
                for c in calls_out
                if c in self._name_renames and qualifiers_seen.get(c) == [""]
            },
            "references_qualifiers": reference_quals,
            "calls_out_receiver_types": receiver_types,
            "return_type": return_type,
            "transfers_to": transfers,
            "calls_out_qualifiers": {c: qualifiers_seen[c] for c in calls_out if c in qualifiers_seen},
            "calls_out_arities": {c: arities_seen[c] for c in calls_out if arities_seen.get(c)},
            "calls_out_arg_types": {c: t for c, t in arg_types.items() if c in calls_out},
            "param_types": params,
            "texture": texture_str,
            "type_id": texture_str,
            "loc": loc,
            "branch_count": branch_hits,
            "branch": branch_hits,
            "args": args_count,
            "args_count": args_count,
            "docstring": docstring,
            "logic_angle": round(angle, 2),
            "angle": round(angle, 2),
            "control_flow_ratio": round(control_flow_ratio, 3),
            "cf_ratio": round(control_flow_ratio, 3),
            "magnitude": round(magnitude, 1),
            "mag": round(magnitude, 1),
            "impact": round(magnitude, 1),
            "start_line": start_line,
            "end_line": end_line,
            "start_idx": start_idx,
            "end_idx": end_idx,
            "hit_vector": hit_vector,
            "keyword_density": round(keyword_density, 3),
            "coding_loc": coding_loc,
            "token_mass": None if calls_only else get_token_mass(block),
        }
        if ctor_forms:
            sat["ctor_forms"] = ctor_forms
        if cpp_const_method:
            sat["is_const_method"] = True
        if cpp_const_recvs:
            sat["const_receivers"] = cpp_const_recvs
        if cpp_char_width:
            sat["cpp_char_width"] = cpp_char_width
        if cpp_arg0_kind:
            sat["cpp_arg0_kind"] = cpp_arg0_kind
        if char_widths_seen:
            filtered_cw = {c: char_widths_seen[c] for c in calls_out if c in char_widths_seen}
            if filtered_cw:
                sat["calls_out_char_widths"] = filtered_cw
        if arg0_kinds_seen:
            filtered_a0 = {c: arg0_kinds_seen[c] for c in calls_out if c in arg0_kinds_seen}
            if filtered_a0:
                sat["calls_out_arg0_kinds"] = filtered_a0
        if param_names_list:
            sat["param_names"] = param_names_list
        if expr_chains_seen:
            chains = {c: expr_chains_seen[c] for c in calls_out if c in expr_chains_seen}
            if chains:
                sat["calls_out_expr_chains"] = chains
        if receiver_text is not None and self.languages.get(self.primary_lang_id, {}).get("calls_out_receiver_types"):
            # #10124: a module bucket returns nothing, and a whole file is too long for the signature regex.
            # #10709: read the declaration before `_calls_out_rewrite` (kotlin blanks `fun f(): T {`'s `T`)
            ret_type = (
                None
                if name == "__global_context__"
                else extract_return_type(self.primary_lang_id, typing_text or receiver_text)
            )
            if ret_type:
                sat["return_type"] = ret_type
            receivers = {q for c in calls_out for q in qualifiers_seen.get(c, ()) if q and q != "<expr>"}
            call_assigns = extract_call_assigns(self.primary_lang_id, typing_text or receiver_text, receivers)
            if kt_scope_text:
                remaining = {
                    q[5:] if q.startswith("this.") else q
                    for q in receivers
                    if q not in call_assigns and q not in receiver_types
                }
                if remaining:
                    field_assigns = extract_call_assigns("kotlin", kt_scope_text, remaining)
                    for q in receivers:
                        if q in call_assigns or q in receiver_types:
                            continue
                        key = q[5:] if q.startswith("this.") else q
                        if key in field_assigns:
                            call_assigns[q] = field_assigns[key]
            if call_assigns:
                sat["calls_out_call_assigns"] = call_assigns
        if arity_range is not None and arity_range != (args_count, args_count, args_count):
            # [fewest, most, parameter count]: the count is the header's own, where the `args` metric misreads
            # a default with parentheses (`const Allocator& alloc = Allocator()`)
            sat["arity_range"] = list(arity_range)
        # #3642 (C8): _function_slice rescans this block without its nested
        # named units once it knows which units the slicer emitted.
        if calls_out and self._call_scans is not None:
            self._call_scans.append((sat, block, rules))
        decl_only = header_only - invoked
        if decl_only and self._nested_decl_candidates is not None:
            self._nested_decl_candidates.append((sat, decl_only))
        # #5699: a bare `f(` after the unit's own header that is not a nested declaration header
        if bare_self_hits and self.primary_lang_id in BARE_CALL_SKIPS_METHODS:
            self._bare_self_units.add((name, start_line))
            if self.primary_lang_id == "go" and _GO_RECEIVER_HEADER.match(block):
                self._receiver_units.add((name, start_line))
        if bare_self_hits and track_arities:
            self._overload_self_calls[(name, start_line)] = list(arities_seen.get(name, []))
            if self_arg_types := arg_types.get(name):
                self._overload_self_arg_types[(name, start_line)] = self_arg_types
        return sat, magnitude

    # Words before `name(` that make it a call, not a declaration's return type (`return f(x)`, `new T(x)`)
    _JAVA_CALL_PRECEDERS: ClassVar[frozenset[str]] = frozenset(
        {"return", "new", "throw", "else", "case", "yield", "assert", "do", "await"}
    )
    # #8161 (PR 5): C# and Kotlin words a call may follow (Kotlin's declaration word is `fun`, C#'s a type)
    _OVERLOAD_CALL_PRECEDERS: ClassVar[dict[str, frozenset[str]]] = {
        "csharp": frozenset(
            {"return", "new", "throw", "else", "case", "yield", "await", "is", "in", "when", "and", "or", "not"}
        ),
        "kotlin": frozenset(
            {"return", "throw", "else", "in", "is", "to", "as", "and", "or", "until", "downTo", "step", "by"}
        ),
        "cpp": frozenset(
            {
                "return",
                "new",
                "delete",
                "throw",
                "else",
                "case",
                "sizeof",
                "alignof",
                "decltype",
                "co_await",
                "co_return",
                "co_yield",
            }
        ),
    }

    def _java_call_arg_types(
        self, block: str, name: str, callees: list[str], arities_seen: dict[str, list[int]]
    ) -> tuple[dict[str, list[list[str]]], list[str] | None, tuple[int, int | None, int] | None, list[str] | None]:
        """#8161 (J1): (callee -> each distinct call site's argument types, the unit's parameter types, and -- C#
        and Kotlin, PR 5 -- the counts it accepts: (fewest, most or None for `params` / `vararg`, its count)).

        Read from the unit's own source with literals blanked to the same length (java_arg_types.mask_literals),
        so `'c'` stays a char and `"c"` a String. Sites are every `callee(` that is not a declaration (a word or
        `]` before it other than `return`, `new`, ..) and not the unit's own header; `this(` / `super(` are the
        constructor chains the call scan renamed. A callee with a site whose argument list cannot be read
        records nothing, so the resolver falls back to the counts.
        """
        lang = self.primary_lang_id
        typed = lang in overload_types.LANGS  # C# / Kotlin (core/overload_types.py); else Java's rules
        masked = java_mask_literals(block)
        if lang == "kotlin":
            masked = _KOTLIN_NOT_NULL_CALL.sub("  ", masked)  # #10124: same length, `f!!(` is a site of `f`
        sites_of = java_name_sites(masked)
        leaf = _UNIT_NAME_SEPARATORS.split(name)[-1]

        def sites(word: str) -> list[int]:
            # the one-pass index reads ASCII-led names; a Unicode one (combining marks, ZWJ) is searched literally
            if word.isascii():
                return sites_of.get(word, [])
            pattern = r"(?<![\w$])" + re.escape(word) + r"(?![\w$])(?=[ \t\r\n]*+[<(])"
            return [m.end() for m in re.finditer(pattern, masked)]

        header = next(iter(sites(leaf)), None)
        arity_range: tuple[int, int | None, int] | None = None
        p_names: list[str] | None = None
        if typed:
            read = overload_types.param_types(masked, header, lang)
            params, arity_range = (read[0], read[1]) if read is not None else (None, None)
            if lang in ("kotlin", "csharp"):
                p_names = overload_types.param_names(masked, header, lang)
        else:
            params = java_param_types(masked, header)
        if not any(arities_seen.get(c) for c in callees):
            return {}, params, arity_range, p_names
        local = overload_types.declared_value_types(masked, lang) if typed else java_value_types(masked)
        fields = self._java_field_values or {}
        preceders = self._OVERLOAD_CALL_PRECEDERS.get(lang, self._JAVA_CALL_PRECEDERS)
        out: dict[str, list[list[str]]] = {}
        for callee in callees:
            if not arities_seen.get(callee):
                continue
            words = [callee]
            if callee == leaf and leaf[:1].isupper():
                words.append("this")  # `this(...)` chains to a sibling constructor (#3772)
            seen: list[list[str]] = []
            readable = True
            for word in words:
                for end in sites(word):
                    if word == leaf and end == header:
                        continue
                    k = end - len(word) - 1
                    while k >= 0 and masked[k] in " \t\r\n":
                        k -= 1
                    if k >= 0 and (masked[k].isalnum() or masked[k] in "_$]"):
                        w = k
                        while w > 0 and (masked[w - 1].isalnum() or masked[w - 1] in "_$"):
                            w -= 1
                        if masked[w : k + 1] not in preceders:
                            continue  # `int f(` / `T[] f(` / `fun f(`: a declaration
                    types = (
                        overload_types.site_arg_types(masked, end, local, fields, lang)
                        if typed
                        else java_site_arg_types(masked, end, local, fields)
                    )
                    if types is None:
                        readable = False
                        break
                    if types not in seen:
                        seen.append(types)
                if not readable:
                    break
            if readable and seen:
                out[callee] = seen
        return out, params, arity_range, p_names

    def _export_declaration_offsets(self, code_stream: str) -> set[int]:
        """Start offsets of every function name this file DECLARES exported.

        #2774 built the singular form: `_visibility_export`'s group 1 is one
        exported name, and `_is_orphan` discounts that offset so an export
        statement stops reading as a call. #2823 adds the plural form for the
        languages whose export syntax names many functions in one construct:
        `_visibility_export_list`'s capture groups are REGIONS holding exported
        names -- a Haskell module header's parenthesised list, a Scheme
        `(export a b c)` clause -- and every name token inside a region is
        discounted.

        Both keys are honoured, and a language may declare either or both. The
        singular form records the group's own start offset verbatim, which is
        why it stays: assembly exports `.foo` and ruby exports `save!`, whose
        first and last characters the region tokenizer below does not treat as
        part of a name, so tokenizing those captures would record the wrong
        offset (`.foo` + 1) and silently stop discounting them.
        """
        offsets: set[int] = set()

        exact = self.primary_rules.get("_visibility_export")
        if exact is not None:
            offsets.update(m.start(1) for m in exact.finditer(code_stream) if m.group(1))

        listed = self.primary_rules.get("_visibility_export_list")
        if listed is not None:
            for m in listed.finditer(code_stream):
                for group in range(1, (m.re.groups or 0) + 1):
                    region = m.group(group)
                    if not region:
                        continue
                    base = m.start(group)
                    offsets.update(base + t.start() for t in _EXPORT_LIST_NAME.finditer(region))

        return offsets

    def _export_declared_names(self, code_stream: str) -> set[str]:
        """The NAME TEXT captured by this language's export-declaration
        rules (#2908 Phase 2, is_public source B) -- the sibling of
        `_export_declaration_offsets`, which records OFFSETS for
        `_is_orphan`'s discount test. `is_public` needs the names
        themselves: a unit is public via B iff its own name is in this set.

        Same two regex sites as `_export_declaration_offsets`: the singular
        `_visibility_export` group(1) text, and the plural
        `_visibility_export_list`'s regions via `_EXPORT_LIST_NAME.finditer`.
        Does not touch `_export_declaration_offsets` or `_is_orphan`.
        """
        names: set[str] = set()

        exact = self.primary_rules.get("_visibility_export")
        if exact is not None:
            names.update(m.group(1) for m in exact.finditer(code_stream) if m.group(1))

        listed = self.primary_rules.get("_visibility_export_list")
        if listed is not None:
            for m in listed.finditer(code_stream):
                for group in range(1, (m.re.groups or 0) + 1):
                    region = m.group(group)
                    if not region:
                        continue
                    names.update(t.group(0) for t in _EXPORT_LIST_NAME.finditer(region))

        return names

    @staticmethod
    def _is_orphan(
        code_stream: str,
        func: "FunctionNode",
        func_name: str,
        export_name_starts: frozenset[int] = frozenset(),
        occ_index: "dict[str, list[int]] | None" = None,
        fold_case: bool = False,
        extra_name_chars: str = "",
    ) -> bool:
        """Does `func_name` occur anywhere outside its own definition?

        #2727: the old test was `token_counts[func_name] <= 1` over the WHOLE
        code stream, so whether a function read as orphaned depended on how many
        times the language's syntax writes the name, not on whether anything
        calls it. Ada closes with `end Probe_Globals;`, LiveCode ends a handler
        by name, Haskell writes `probeGlobals :: Int -> Int` above the equation:
        the count is already 2 before anything calls it, and the function can
        never be orphaned. Measured across the language-crucible: livecode
        reported 3 orphans where the span-scoped test finds 127.

        Counting outside `[start_idx, end_idx)` is the fix, with one correction
        the issue's own fix shape missed. The span does NOT reliably contain the
        function's declaration -- shell's Mode-B spans start at the `{`, so a
        K&R `make_module()` on the previous line sits outside its own body, and
        ruby's spans are offset outright (66 of 132 sampled functions). Counting
        naively there makes the DECLARATION read as a reference and clears the
        flag: ruby fell 51 -> 44 orphans, html 5 -> 2, shell 8 -> 3, losing real
        ones. So when the span contains no occurrence of the name at all, the
        definition site is outside it by construction and exactly one outside
        occurrence is that declaration -- discount it. With the correction no
        language decreases; the crucible total moves 7397 -> 8385.

        #3198: `fold_case` and `extra_name_chars` carry the language's own
        lexical rules for what counts as an occurrence (see
        IDENTIFIER_CASE_INSENSITIVE). Both default off, so a language that
        declares neither is byte-identical to the pre-#3198 test.

        A recursive self-call stays inside the span, so a recursive-but-uncalled
        function still reads as unused. A call from anywhere else in the file is
        outside, and clears the flag exactly as before.

        #2774: `export_name_starts` holds the start offsets of the names
        captured by a language's `_visibility_export` rule -- `export -f foo`,
        `namespace export foo`, `Export-ModuleMember -Function foo`,
        `module_function :foo`, `global foo`. Naming a function in an export
        statement is a visibility declaration, not a use, and it is the ONE
        mention a library is guaranteed to make of a function it never calls
        itself, so counting it cleared the orphan flag on exactly the population
        the census exists to find: shell read 0 orphans per file with its export
        lines and 3 without. Only the captured name's own offset is discounted,
        never the whole line -- so a genuine call that happens to share a line
        with an export still counts.

        #2823: `_visibility_export_list` fills the same set from export
        constructs that name MANY functions at once -- Haskell's
        `module A (probeGlobals, probeTest, probeSafety) where`, Scheme's
        `(export probe-globals)`. Both languages read 0.25 unreferenced per
        corpus file against a 2.50 median before this: 12 of 13 probe functions
        cleared the flag on their own export declaration while nothing called
        them. See `_export_declaration_offsets`.
        """
        start_idx = func.get("start_idx", 0)
        end_idx = func.get("end_idx", start_idx)

        # #PERF fast path: when a whole-file word-token index is supplied and
        # the name is a single \w+ token, its occurrences are exactly the index
        # entries for that name -- read inside/outside the span by bisect
        # (O(log n)) instead of re-running finditer over the entire code_stream
        # (O(len(code_stream))) once per function. Semantically identical to the
        # fallback below; verified by an old-vs-new parity harness across real
        # files (incl. ruby/scheme/C++ special-name languages, which take the
        # fallback and are unaffected).
        if occ_index is not None and (
            _name_token_re(extra_name_chars).fullmatch(func_name)
            if (extra_name_chars or fold_case)
            else _INDEXABLE_NAME_RE.fullmatch(func_name)
        ):
            offsets = occ_index.get(func_name.casefold() if fold_case else func_name)
            if not offsets:
                # No maximal-word occurrence at all -> matches the fallback's
                # inside==outside==0 -> declaration discount -> orphan.
                return True
            lo = bisect.bisect_left(offsets, start_idx)
            hi = bisect.bisect_left(offsets, end_idx)
            inside = hi - lo
            outside = len(offsets) - inside
            if export_name_starts:
                # An occurrence named in an export statement is a visibility
                # declaration, not a use -- discount the ones outside the span,
                # exactly as the fallback's `not in export_name_starts` does.
                outside -= sum(1 for off in offsets[:lo] if off in export_name_starts)
                outside -= sum(1 for off in offsets[hi:] if off in export_name_starts)
            if inside == 0:
                outside -= 1  # the declaration itself, which fell outside the span
            return outside <= 0

        word = re.compile(_name_boundary_pattern_for(func_name, extra_name_chars), re.IGNORECASE if fold_case else 0)
        inside = outside = 0
        for m in word.finditer(code_stream):
            if start_idx <= m.start() < end_idx:
                inside += 1
            elif m.start() not in export_name_starts:
                outside += 1
        if inside == 0:
            outside -= 1  # the declaration itself, which fell outside the span
        return outside <= 0

    def _extract_name(self, raw_match: str) -> str:
        """
        Heuristic Token Normalizer.
        Safely extracts the functional identifier (function, class, or method name) from a raw
        regex capture block by isolating the last valid alphanumeric token before parameter boundaries.
        """
        match_strip = raw_match.strip()

        if match_strip.startswith('@"'):
            return match_strip

        # Tri-comparison manual verification (2026-08-31): groovy is currently the
        # only language whose func_start regex captures a quoted string as a whole
        # name (Spock feature methods: `def "invalidates cache upon change to X"()
        # { ... }` -- confirmed via a full LANGUAGE_DEFINITIONS scan, so this branch
        # can never fire for any other language today). Without this early return,
        # the generic word-extraction below (designed for ordinary identifiers) tore
        # a multi-word quoted description apart on spaces/quotes and kept only
        # `words[-1]` -- the description's LAST word -- discarding the rest of what
        # is semantically the method's whole real name, and risking silent
        # collisions between two different feature methods that happen to end their
        # descriptions in the same word. `tests/extraction/languages/test_groovy.py`
        # already asserts the regex's own captured group is the full quoted string
        # (quotes included) for exactly this shape -- this preserves that same value
        # through to the stored name instead of truncating it afterward.
        if len(match_strip) >= 2 and match_strip[0] in "\"'" and match_strip[-1] == match_strip[0]:
            return match_strip

        # #2767: a yaml step's name is free prose from an adjacent `name:` key
        # ("Install dependencies", "Run the test suite"), not an identifier. The
        # generic word-extraction below is built for identifiers and keeps only
        # `words[-1]`, which truncated those to `dependencies` and `suite` --
        # and would collide "Build the wheel" with "Publish the wheel" on
        # `wheel`, manufacturing exactly the false duplicates #1498's body_hash
        # guard exists to prevent. Same argument as the groovy branch above:
        # what the rule captured IS the whole name. An unnamed step captures the
        # bare keyword (`run`) instead and passes through this branch unchanged.
        if self.primary_lang_id == "yaml":
            return match_strip

        # #10128: a Scheme identifier may hold `* ? ! = < > ->`, and func_start captures it whole; the tokenizer
        # below recorded `set!` as `set` and `list->vector` as `vector`.
        if self.primary_lang_id == "scheme":
            return match_strip

        # #9965: an AGC label is the whole column-1 token. The tokenizer below strips the Objective-C
        # method sigil, turning `-1CHK` into `1CHK` and `-XTRANS` into a second `XTRANS`.
        if self.primary_lang_id == "agc_assembly":
            return match_strip

        # #9200: a Nim backticked operator proc (`+`, `==`, `[]`, `$`) keeps its backticks, as nim.py's
        # func_start documents. The identifier tokenizer below has no operator characters, so it named
        # these `Unknown_Block` (or truncated `[]` to a bare bracket pair).
        if self.primary_lang_id == "nim" and len(match_strip) >= 3 and match_strip[0] == match_strip[-1] == "`":
            return match_strip

        # #3772: a class-template qualifier (`Foo<A, B>::bar`) names the class `Foo`, as the compiler
        # reference does; the tokenizer below splits at `<`/`,`/`>` and kept only `::bar`.
        if self.primary_lang_id == "cpp" and "<" in match_strip:
            raw_match = match_strip = _CPP_TEMPLATE_QUALIFIER.sub("", match_strip)

        # 1.2 Python Decorator Stripping
        if "@" in match_strip and "def " in match_strip:
            match_strip = re.sub(r"(?:@[\w.]+(?:\([^)]*\))?\s+)+", "", match_strip)

        # 1. Objective-C Message Passing Normalization
        if match_strip.startswith("-") or match_strip.startswith("+"):
            clean_objc = re.sub(r"^[-+]\s*(?:\([^)]+\))?\s*", "", match_strip)
            clean_objc = clean_objc.split(":")[0].split("(")[0].split("{")[0].strip()
            words = [w for w in re.findall(r"[a-zA-Z0-9_.-]+", clean_objc) if w.strip("_-")]
            return words[0] if words else "Unknown_Block"

        # --- 1.5 Overloaded Operator Extraction (C++) ---
        # Safely extracts overloaded C++ operators before standard token truncation destroys the symbols.
        if "operator" in match_strip:
            # BUG FIX (#1263): this used to match just the bare `operator...`
            # token, discarding any class qualifier that came before it --
            # `Array::Iterator::operator*` collapsed to `operator*`, silently
            # colliding every same-symbol operator overload across every
            # class in a file into one function_data row. func_start's own
            # regex has supported capturing the qualified form since #813/
            # #821 (`TargetClass::operator=`); this normalizer just never
            # kept up, so the qualifier was captured then thrown away here.
            # Group 1 now grabs the optional `(Ident::)+` chain immediately
            # before the `operator` keyword and it's prefixed back on below.
            # #3641: a start inside a name, or just past `name::`, is the earlier start's (skipped: linear)
            op_match = re.search(
                r"(?:(?<!["
                + ID_START
                + r"])(?<!["
                + ID_START
                + r"]::)|(?<![\w:])(?=operator))((?:["
                + ID_START
                + r"]["
                + ID_CONTINUE
                + r"]*::)*)\b(operator\s*(?:\[\s*\]|\(\s*\)|(?:::)?["
                + ID_START
                + r"]["
                + ID_CONTINUE
                + r"]*(?:::["
                + ID_START
                + r"]["
                + ID_CONTINUE
                + r"]*)*(?:\s*\*+)?|[^a-zA-Z0-9_\s({]+))",
                match_strip,
            )
            if op_match:
                qualifier = op_match.group(1)
                op_str = op_match.group(2).strip()
                # If it's a symbolic operator (<<, ==, ++, ()), remove all spaces: 'operator <<' -> 'operator<<'
                if not re.search(r"[a-zA-Z]", op_str[8:]):
                    return qualifier + re.sub(r"\s+", "", op_str)
                else:  # It's a type cast like 'operator int', ensure single spacing standardization
                    return qualifier + re.sub(r"\s+", " ", op_str)

        # 2. C-Macro Signature Normalization
        clean = re.sub(r"\b(?:ARGS\d+|NOARGS)\b", "", raw_match)

        # ---> 2.5 Test Framework Signature Extraction <---
        # Extracts the actual test name from C++ testing frameworks (BOOST_AUTO_TEST_CASE or GTest's TEST)
        # preventing the engine from logging the macro name itself.
        macro_match = re.search(
            r"(?:BOOST_[A-Z_]+|TEST|TEST_F|TEST_CASE)\s*\(\s*([a-zA-Z0-9_]+)",
            match_strip,
        )
        if macro_match:
            return macro_match.group(1)

        # 3. Standard Token Truncation
        if "$(" in clean:
            # Variable Interpolation Preservation (Makefiles): Do not split variable names by parenthesis
            clean = clean.split(":")[0].strip()
        else:
            # ---> Namespace Resolution Preservation (C++/PHP) <---
            # DEFENSIVE ARCHITECTURE: Rather than utilizing expensive regex lookaheads to ignore
            # double-colons (::) while splitting on single colons (:) for type hints, we utilize
            # a high-speed O(N) string replacement to temporarily mask the namespace operator.
            clean = clean.replace("::", "__NAMESPACE_SCOPE__")

            # BUG FIX (2026-08-21, tri-comparison-ledger-sweep follow-up): a Cython Tempita
            # codegen placeholder in a cdef return type (`cdef {{memviewslice_name}}
            # *get_slice_from_memview(...)`, cython/MemoryView.pyx) isn't a real body-opening
            # brace, but the split("{") truncation below can't tell the difference -- it cut
            # the match down to just "cdef ", discarding the real name entirely (recorded as
            # the bogus function "cdef"). Strip the placeholder first so its own `{{`/`}}`
            # never reaches the brace-truncation step.
            clean = re.sub(r"\{\{[ \t]*[A-Za-z_]\w*[ \t]*\}\}", "", clean)

            # Truncate at parameter lists, body openings, or return type hints
            clean = clean.split("(")[0].split("{")[0].split(":")[0].strip()

            # Restore the namespace operator
            clean = clean.replace("__NAMESPACE_SCOPE__", "::")

        # Preserve quotes and spaces inside bracket notation (like JS dynamic properties)
        # to prevent findall from shattering the string literal inside the brackets.
        def _preserve_brackets(match):
            return match.group(0).replace(" ", "__SPACE__").replace('"', "__DQUOTE__").replace("'", "__SQUOTE__")

        clean = re.sub(r"\[[^\]]+\]", _preserve_brackets, clean)

        # Allow standard characters, plus Makefiles ($/%), and Scopes (:)
        # BUG FIX (#1263): `~` (C++/destructor marker) was missing from this
        # charset, so it acted as an unintended word-boundary -- a qualified
        # destructor like `EditorNode::~EditorNode` split into two tokens at
        # the tilde and `words[-1]` kept only the trailing `EditorNode`,
        # silently discarding the tilde and colliding the destructor's
        # function_data row with its own constructor's (`EditorNode::
        # EditorNode`). Adding it here keeps `~EditorNode`/`::~EditorNode`
        # intact as part of the same token as the class-name suffix.
        # BUG FIX (#1565): `'` (Haskell's idiomatic trailing-apostrophe/"prime"
        # naming convention, e.g. `convertWithOpts'`) was also missing --
        # func_start's own regex already captures the trailing prime intact,
        # but this token-extraction pass silently truncated it right back off,
        # so a primed function collided with (and got recorded under) its
        # unprimed sibling's name.
        # BUG FIX: `[` and `]` (TypeScript's computed properties like `[Symbol.asyncIterator]`)
        # were missing, causing them to be extracted as `Symbol.asyncIterator`, misaligning
        # with AST engines.
        # BUG FIX (#3520): the charset was ASCII-only, so a name holding a non-ASCII
        # letter split at it and `words[-1]` kept the tail -- navikt/DSF's PL/I
        # `OVERFØR_TIL_MAP: PROC;` was recorded as `R_TIL_MAP`, and every
        # `CALL OVERFØR_TIL_MAP` pointed at nothing. `\w` is Unicode-aware on a str
        # pattern (it still excludes punctuation such as Go assembly's `·`). The
        # mainframe languages also allow `@` and `#` in names; on Nordic EBCDIC code
        # pages those, with `$`, are the very bytes that display as Æ Ø Å.
        # #3814: `\w` has no combining marks, so a Devanagari / Tamil name (vowel signs,
        # viramas: Mn/Mc) or a decomposed `é` split at the mark -- ID_CONTINUE (UAX #31) keeps them.
        is_swift = self.primary_lang_id == "swift"
        national = "@#§£" if self.primary_lang_id in _NATIONAL_CHARACTER_LANGUAGES else ""  # §£: #3814
        # #3991: a Japanese COBOL word's full-width hyphen (U+FF0D / U+2212, identifiers.WIDE_HYPHENS) is
        # its `-`; without it a section name split there and `words[-1]` kept only the tail after the
        # hyphen. (Full-width digits are Nd, already ID_CONTINUE.)
        if self.primary_lang_id == "cobol":
            national += WIDE_HYPHENS
        pattern = (
            rf"[{ID_CONTINUE}./%$():~'\-\[\]=<>+!*&|^?]+" if is_swift else rf"[{ID_CONTINUE}{national}./%$():~'\-\[\]]+"
        )
        words = [w for w in re.findall(pattern, clean) if w.strip("_-:")]

        if not words:
            return "Unknown_Block"

        name = words[-1].replace("__SPACE__", " ").replace("__DQUOTE__", '"').replace("__SQUOTE__", "'")
        return name

    def _classify_function(self, name: str, block: str, rules: dict[str, Any]) -> str:
        tag_match = re.search(r"[\@](?:type|gal_type)[:\s]+(\w+)", block, re.IGNORECASE)
        if tag_match:
            return tag_match.group(1).lower()

        name_lower = name.lower()
        if any(v in name_lower for v in ["get", "fetch", "load", "read", "query", "select"]):
            return "io"
        if any(v in name_lower for v in ["set", "write", "save", "update", "delete", "post", "send", "put"]):
            return "mutation"
        if any(v in name_lower for v in ["on", "handle", "click", "submit", "route", "rupt", "task"]):
            return "event"
        if any(
            v in name_lower
            for v in [
                "calc",
                "compute",
                "parse",
                "transform",
                "map",
                "filter",
                "reduce",
                "tcf",
                "ccs",
            ]
        ):
            return "logic"
        if any(v in name_lower for v in ["is", "has", "validate", "check", "ensure"]):
            return "check"
        if any(v in name_lower for v in ["test", "assert", "mock", "stub"]):
            return "verification"

        danger_pattern = rules.get("high_risk_execution")
        io_pattern = rules.get("io")

        if danger_pattern and hasattr(danger_pattern, "search") and danger_pattern.search(block):
            return "high_risk_execution"
        if io_pattern and hasattr(io_pattern, "search") and io_pattern.search(block):
            return "io"

        return "standard"
