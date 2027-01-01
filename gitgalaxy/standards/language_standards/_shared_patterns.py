# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

import re

from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START, SMALL

# ------------------------------------------------------------------------------
# 3. UNIVERSAL DOMAIN SENSORS (Applied to ALL languages)
# Consumed by: detector.py (LogicSplicer)
# ------------------------------------------------------------------------------
# ==============================================================================
# GLOBAL LOCALIZATION DICTIONARIES (Cross-Cultural Tech Debt)
# Consumed by: All languages in LANGUAGE_DEFINITIONS
# ==============================================================================

# memory_alloc (#12170, ruling 2026-12-27): in a garbage-collected language only a request sized by an argument counts. A regex cannot
# tell `bytearray(4096)` (sized) from `bytearray(data)` (a copy of existing bytes), so the first argument must read as a size: a
# number, arithmetic, or a name that says so (`frame_len`, `pageSize`, `expectedRows`). Bounded; put straight after the `(`.
SIZED_ARG = (
    r"[ \t]*(?:\d[\d_]{0,20}(?:[ \t]*[*+<-][^)\n]{0,40})?[ \t]*[,)]"
    r"|(?:[A-Za-z_][\w.]{0,40}?)?(?:[Ss]ize|SIZE|[Ll]en|LEN|[Ll]ength|[Cc]ount|COUNT|[Cc]ap|[Cc]apacity|CAPACITY|[Bb]ytes|BYTES"
    r"|[Nn]um|[Tt]otal|[Ee]xpected|[Nn]eeded|[Nn]ext|[Tt]arget|[Ll]imit|[Cc]ols|[Rr]ows|[Ww]idth|[Hh]eight)\w{0,15}[ \t]*[,)*+/-]"
    r"|[A-Za-z_][\w.]{0,40}[ \t]*[*<][ \t]*[\w(])"
)

# --- 1. PLANNED DEBT (TODOs, WIPs, Promises) ---
_SPACED_PLANNED = (
    r"\b("
    # #7863: no `@todo` member: `\b` before `@` can't match after whitespace, and `TODO` (re.I) already counts `@todo`.
    r"TODO|WIP|STUB|IMPLEMENT|"  # English
    r"POR HACER|A IMPLEMENTAR|PENDIENTE|"  # Spanish
    r"A FAZER|PENDENTE|TAREFA|"  # Portuguese
    r"A FAIRE|A IMPLEMENTER|EN ATTENTE|"  # French
    r"ZU ERLEDIGEN|MACHEN|OFFEN|IMPLEMENTIEREN|"  # German
    r"СДЕЛАТЬ|ДОДЕЛАТЬ|ПЛАН|РЕАЛИЗОВАТЬ|"  # Russian
    r"DA FARE|DA IMPLEMENTARE|"  # Italian
    r"DO ZROBIENIA|DO POPRAWY|"  # Polish
    r"TE DOEN|NOG DOEN|"  # Dutch
    r"HARUS DIBUAT|UNTUK DIBUAT"  # Indonesian
    r")\b"
)
_DENSE_PLANNED = (
    r"(?:"
    r"待办|未完成|将来做|需要优化|暂未实现|"  # Mandarin
    r"後でやる|未実装|実装予定|"  # Japanese
    r"할일|할 일|미구현|나중에|"  # Korean
    r"करना है|बाद में|"  # Hindi (Devanagari)
    r"للقيام به|لاحقا|يجب عمله"  # Arabic
    r")"
)
# #2537: `-` is a regex word boundary, so the bare `\b(...)\b` alternations
# matched debt keywords EMBEDDED INSIDE hyphenated code identifiers -- COBOL
# data items (`HACK-LEVEL`, `BUG-COUNT`), COBOL/Lisp-family paragraph and
# symbol names (`PROBE-TODO`, `probe-todo`), css classes (`.bug-icon`) --
# inflating tech-debt scoring from ordinary code in exactly the hyphenated-
# identifier ecosystems (COBOL/JCL, Lisp, css) where debt measurement matters
# most. Python's `HACK_LEVEL` was inert only by tokenization luck (`_` is a
# word char, so `\bHACK\b` can't fire mid-identifier).
# THE GUARD: refuse a match glued to a hyphen-plus-alphanumeric on either
# side -- the shape of an identifier CONTINUING through the hyphen. Real
# comment markers keep counting, including hyphen-adjacent ones whose
# neighbor char is NOT alphanumeric: `-- TODO x` (Ada/Haskell/SQL comments),
# a glued `--TODO`, or a trailing `TODO--` (the char beside the hyphen is
# another `-`, not a letter/digit). Deliberately scoped to the SPACED
# (Latin/Cyrillic) alternation only: the DENSE CJK/RTL alternation has no
# hyphenated-identifier idiom to guard against.
_HYPHEN_IDENT_PRE = r"(?<![A-Za-z0-9]-)"
_HYPHEN_IDENT_POST = r"(?!-[A-Za-z0-9])"

GLOBAL_PLANNED_DEBT = re.compile(f"{_HYPHEN_IDENT_PRE}{_SPACED_PLANNED}{_HYPHEN_IDENT_POST}|{_DENSE_PLANNED}", re.I)


# --- 2. FRAGILE DEBT (Hacks, FIXMEs, Code Smells) ---
_SPACED_FRAGILE = (
    r"\b("
    r"HACK|FIXME|XXX|BUG|KLUDGE|UGLY|WTF|"  # English
    r"PARCHE|ARREGLAR|TRUCO|FEO|CHAPUZA|"  # Spanish (Chapuza = Shoddy fix)
    r"GAMBIARRA|CONSERTAR|REPARAR|FEIO|REMENDO|"  # Portuguese (Gambiarra = Duct-tape hack)
    r"BIDOUILLE|A CORRIGER|REPARER|MOCHE|"  # French (Bidouille = Hack)
    r"KAPUTT|REPARIEREN|PFUSCH|MÜLL|"  # German (Pfusch = Botch job)
    r"КОСТЫЛЬ|ИСПРАВИТЬ|УБРАТЬ|ФИКС|ГРЯЗНО|"  # Russian (Kostyl = Crutch/Workaround)
    r"SISTEMARE|PEZZA|ORRIBILE|DA FIXARE|"  # Italian (Pezza = Patch)
    r"OBEJŚCIE|TYMCZASOWE|NAPRAWIĆ|"  # Polish (Obejście = Workaround)
    r"FIXEN|TIJDELIJK|LELIJK|OPLOSSING|"  # Dutch
    r"PERBAIKI|SEMENTARA|JELEK"  # Indonesian
    r")\b"
)
_DENSE_FRAGILE = (
    r"(?:"
    r"修复|临时代码|黑客做法|丑陋|坑|写死|硬编码|"  # Mandarin
    r"修正|ハック|一時的|汚い|やばい|"  # Japanese
    r"수정|임시|꼼수|버그|"  # Korean
    r"जुगाड़|ठीक करना|अस्थाई|"  # Hindi (Jugaad = Hack/Workaround)
    r"مؤقت|إصلاح|ترقيع"  # Arabic (Tarqie = Patching/Hacking)
    r")"
)
# #2537: same hyphenated-identifier guard as GLOBAL_PLANNED_DEBT above.
GLOBAL_FRAGILE_DEBT = re.compile(f"{_HYPHEN_IDENT_PRE}{_SPACED_FRAGILE}{_HYPHEN_IDENT_POST}|{_DENSE_FRAGILE}", re.I)

# #11125: in C, C++ and Objective-C, `WTF` is also WebKit's library name: `WTF::`, `namespace WTF` and the
# `<wtf/...>` / `"wtf/..."` include path name code, they admit nothing. A plain `WTF` in a comment still counts.
_C_FAMILY_WTF = r'(?<!namespace )WTF(?![ \t]{0,4}::)(?!(?<=[<"]WTF)/)'
C_FAMILY_FRAGILE_DEBT = re.compile(GLOBAL_FRAGILE_DEBT.pattern.replace("|WTF|", f"|{_C_FAMILY_WTF}|", 1), re.I)


# --- 3. AI / LLM & ML SDK DETECTION (split by SIGNAL_SCHEMA category) ---
# Mirrors GLOBAL_PLANNED_DEBT/GLOBAL_FRAGILE_DEBT: compiled once here and
# referenced identically by every language block that wants it, instead of
# being hand-pasted per-language (see #322).
#
# #4137 / #4150: every AI/ML import-pack rule is anchored on the library's
# TOP-LEVEL package, not on any path segment that happens to share its name.
# The old shared shape `\b(?:import|require|from)\b.*?(?:{names})\b` (the name
# anywhere later on an import line) fired on
# `from airflow.providers.openai.hooks.openai import OpenAIHook` and
# `from airflow.providers.pinecone.hooks import PineconeHook` -- airflow-internal
# modules that never import the SDK -- on `from myproj.models.torch import Net`,
# and on JS/TS relative paths such as `from './openai/client'` or
# `require('../sklearn')`. The two families spell "the package" differently, so
# each gets its own builder; every rule uses the same two shapes:
#
# * Python (`_py_package_import`): the module right after `from` / each item
#   after `import` must BE the package, optionally followed by a submodule
#   (`from openai.types import X`). Anchored at a statement start (line start or
#   `;`), so `from airflow.providers import openai` and `from . import openai`
#   are not package imports. The anchor also excludes a doctest
#   `>>> import openai` / `... import openai` line: decided NOT to count it (#4250), as for
#   the general python `import` rule (#2875 C5); pinned by test_doctest_import_policy_4250. Pieces are adjacent-disjoint (`[\w.]+` / `[ \t]` /
#   `,`) and the item list is bounded, so there is no Rule-14 split ambiguity.
# * JS/TS (`_js_package_import`): the module SPECIFIER (the quoted string after
#   `from` / `import` / `require(` / `import(`) must name the package. A relative
#   (`./`, `../`), absolute or alias (`@/`, `~/`) path is never a package, so it
#   never matches.


def _py_package_import(packages: str) -> "re.Pattern[str]":
    return re.compile(
        r"(?:^|;)[ \t]*(?:"
        r"from[ \t]+(?:" + packages + r")(?!\w)[\w.]*[ \t]+import\b"
        r"|import[ \t]+(?:[\w.]+(?:[ \t]+as[ \t]+\w+)?[ \t]*,[ \t]*){0,16}(?:" + packages + r")(?!\w)"
        r")",
        re.M,
    )


def _js_package_import(packages: str) -> "re.Pattern[str]":
    return re.compile(r"\b(?:from|import|require)[ \t]*(?:\([ \t]*)?['\"`](?:" + packages + r")(?=['\"`/])")


# llm_api (#4137): `openai`, `anthropic`, or langchain's per-provider
# `langchain_openai` / `langchain_anthropic` distributions. JS/TS: the official
# `@openai/*` and `@anthropic-ai/*` scopes, or a scoped provider adapter
# `@scope/openai` / `@scope/anthropic` (`@ai-sdk/openai`, `@azure/openai`,
# `@langchain/anthropic`).
_LLM_API_PY_PACKAGES = r"openai|anthropic|langchain_openai|langchain_anthropic"
PY_LLM_API = _py_package_import(_LLM_API_PY_PACKAGES)
# `@anthropic-ai/tokenizer` runs locally and calls no hosted model, so it is not a site (#8862 reading 2).
_LLM_API_JS_PACKAGES = (
    r"openai|anthropic|@(?:openai|anthropic-ai)/(?!tokenizer(?![\w.-]))[\w.-]+|@[\w.-]+/(?:openai|anthropic)"
)
JS_LLM_API = _js_package_import(_LLM_API_JS_PACKAGES)

# llm_orchestrator (#4150): langchain and LlamaIndex. Every langchain
# distribution is the orchestration framework (`langchain_core`,
# `langchain_community`, ...), matching js/ts where the whole `@langchain/*`
# scope always counted; so the per-provider `langchain_openai` /
# `@langchain/openai` count here AND under llm_api. The bounded `_\w{1,64}`
# suffix is followed by `(?!\w)`, so it cannot split ambiguously.
# Agent frameworks that are not named langchain/llama_index count too (#4108): python `langgraph`, `crewai`, `autogen`,
# `haystack`, `semantic_kernel`, `dspy`, `pydantic_ai`, `smolagents`; npm Vercel's AI SDK (`ai`, `@ai-sdk/*`) and `@mastra/*`.
# The bare `ai` is safe only because the specifier must END at the name (or a `/`): `'ai-utils'`, `'./ai'` never match.
PY_LLM_ORCHESTRATOR = _py_package_import(
    r"langchain(?:_\w{1,64})?|llama_index|langgraph|crewai|autogen|haystack|semantic_kernel|dspy|pydantic_ai|smolagents"
)
JS_LLM_ORCHESTRATOR = _js_package_import(r"langchain|llamaindex|ai|@(?:langchain|llamaindex|ai-sdk|mastra)/[\w.-]+")
# llm_vector_store (#4150): Chroma and Pinecone (npm: `@pinecone-database/*`).
PY_LLM_VECTOR_STORE = _py_package_import(r"chromadb|pinecone")
JS_LLM_VECTOR_STORE = _js_package_import(r"chromadb|@pinecone-database/[\w.-]+")
# ml_traditional (#4150, #4252): scikit-learn and the gradient-boosting
# libraries (`xgboost`, `lightgbm`, `catboost`). There is no js/ts equivalent, so
# the javascript/typescript rule is the stated absence (None, #4251): a pattern
# for the literal specifier `'sklearn'` matched nothing real on npm.
PY_ML_TRADITIONAL = _py_package_import(r"sklearn|xgboost|lightgbm|catboost")
# dl_frameworks (#4150, #4252): TensorFlow, PyTorch, Keras and their companion
# distributions (`torchvision`, `torchaudio`, `torchtext`, `tensorflow_hub`,
# `tensorflow_datasets`, `tensorflow_text`), plus Hugging Face `transformers`.
# Each is a top-level package of its own: the `(?!\w)` anchor means `torch` never
# matches `torchvision`, so every companion is named. Generic names (`datasets`,
# `accelerate`, `peft`) are left out: they appear in non-ML code. On npm
# TensorFlow.js ships as the `@tensorflow/*` and `@tensorflow-models/*` scopes and
# Transformers.js as `@huggingface/transformers` / `@xenova/transformers`; the bare
# names are kept so a literal `from 'tensorflow'` still counts.
PY_DL_FRAMEWORKS = _py_package_import(
    r"tensorflow|torch|keras|transformers|torchvision|torchaudio|torchtext"
    r"|tensorflow_hub|tensorflow_datasets|tensorflow_text"
)
JS_DL_FRAMEWORKS = _js_package_import(
    r"tensorflow|torch|keras|transformers|@tensorflow(?:-models)?/[\w.-]+|@(?:huggingface|xenova)/transformers"
)

# hardware_bridge / cryptography (#4238): the last two import-anchored rules had the
# same `\b(?:import|require|from)\b.*?(?:names)\b` shape (library name ANYWHERE on
# an import line) and fired on `from myproj.crypto.utils import X`,
# `from .ssl_helpers import y`, `import { Foo } from './usb/driver'`. They now use the
# same builders as the AI/ML pack. Names are unchanged except the deliberate
# additions noted inline.
# python: `cryptography` and `OpenSSL` are added so `from cryptography import x509` and
# `from OpenSSL import crypto` (which the old rule caught only through the incidental
# `x509` / `crypto` tokens) still count; `socket.io` is
# dropped (not a python module name) and `webgl` kept as before.
# python's serial library is `pyserial`, imported as `serial` (#4108); `bleak` is its bluetooth-LE client.
# Peripheral-bus and single-board-computer libraries (#4108): `smbus`/`smbus2` (I2C), `spidev` (SPI), `RPi` (RPi.GPIO),
# `gpiozero`, `pigpio`. Each is a top-level package, so `(?!\w)` keeps `smbus_helpers` silent.
PY_HARDWARE_BRIDGE = _py_package_import(
    r"serialport|serial|pyserial|usb|bluetooth|bleak|websocket|printer|webgl|smbus2?|spidev|RPi|gpiozero|pigpio"
)
# scientific (#9479): anchored on the top-level package like the families above, so `airflow.providers.pandas`
# and `a.numpy` (someone else's module named like the library) stay silent.
# #12195 (owner rulings 2026-12-28): judged by function, not import. The standard library's math, cmath, random,
# statistics, decimal and fractions modules count, imported or called, as do numpy, scipy and matplotlib (the plotting
# library) calls and the builtin `pow(`. The utilities abs, round, min, max, floor, ceil and trunc are sites in no
# language: `math.floor` and `np.max` are not counted. `statistics` and `random` are also common variable names, so
# only their own functions count.
_PY_NP_UTILITIES = (
    r"abs|absolute|fabs|round|around|rint|fix|min|max|amin|amax|minimum|maximum|nanmin|nanmax|floor|ceil|trunc"
)
PY_SCIENTIFIC = re.compile(
    _py_package_import(
        r"numpy|pandas|scipy|matplotlib|opencv|cv2|math|cmath|random|statistics|decimal|fractions"
    ).pattern
    + r"|(?<![\w.])c?math\.(?!(?:fabs|floor|ceil|trunc)\b)[A-Za-z_]"
    + r"|(?<![\w.])(?:np|numpy)\.(?!(?:"
    + _PY_NP_UTILITIES
    + r")\b)[A-Za-z_]"
    + r"|(?<![\w.])(?:scipy|plt|pyplot|matplotlib)\.[A-Za-z_]"
    + r"|(?<![\w.])statistics\.(?:f?mean|geometric_mean|harmonic_mean|median\w{0,8}|mode|multimode|quantiles|p?stdev"
    + r"|p?variance|covariance|correlation|linear_regression|NormalDist|kde\w{0,8})\b"
    + r"|(?<![\w.])random\.(?:random|randint|randrange|randbytes|getrandbits|uniform|triangular|choices?|shuffle|sample|seed"
    + r"|gauss|normalvariate|lognormvariate|expovariate|vonmisesvariate|gammavariate|betavariate|paretovariate"
    + r"|weibullvariate|binomialvariate|Random|SystemRandom)\b"
    + r"|(?<![\w.])(?<!class )(?:decimal\.|fractions\.)?(?:Decimal|Fraction)[ \t]*\("
    + r"|(?<![\w.])(?<!def )pow[ \t]*\(",
    re.M,
)


def bare_math_call(names: str) -> str:
    """scientific (#12195, owner rulings 2026-12-28): a global math function (`sqrt`, `atan2`, `log10`) in its call form.

    Not a member call (`logger->log(`, `$x->log(`, `obj.log(`, `Foo::log(`), not a declaration (`fun log(`, `func log(`,
    `function log(`, `double log(double);`: a name or keyword before the blanks) and not a call whose first argument is a
    string literal (`log("connected")` is someone's logger; no math function takes text). The character before the blanks
    must be an operator or punctuation, or the line start, or the blanks follow an expression keyword (`return`, `if`,
    `guard`, `echo`, ...). Each lookbehind is fixed-width and fails at every blank but the first of a run, so the scan
    stays linear.
    """
    return (
        r"(?:(?<![\w.$ \t])(?<!->)(?<!::)[ \t]{0,64}"
        r"|\b(?:return|if|while|guard|else|case|in|try|await|throw|yield|echo|print|and|or|not)[ \t]{1,8})"
        r"(?:" + names + r")[ \t]*\((?![ \t]*[\"'])"
    )


# The JavaScript / TypeScript `Math` object (#12195): any member but the ruled-out utilities.
JS_MATH_CALL = r"(?<![\w.$])Math\.(?!(?:abs|round|min|max|floor|ceil|trunc)\b)[A-Za-z_]"
PY_CRYPTOGRAPHY = _py_package_import(
    r"cryptography|OpenSSL|crypto|bcrypt|x509|tls|ssl|jsonwebtoken|argon2|hashlib|hmac"
)
# js/ts: `node:`-prefixed builtins, `crypto-*` (`crypto-js`) and the `@serialport/*`,
# `@socket.io/*` and `@scope/x509` scoped packages all counted under the old
# anywhere-on-the-line shape, so they are named explicitly.
JS_HARDWARE_BRIDGE = _js_package_import(
    r"serialport|@serialport/[\w.-]+|usb|bluetooth|socket\.io(?:-client)?|@socket\.io/[\w.-]+|websocket|printer"
)
JS_CRYPTOGRAPHY = _js_package_import(
    r"(?:node:)?(?:crypto|tls)|crypto-[\w.-]+|bcrypt|ssl|jsonwebtoken|argon2|x509|@[\w.-]+/x509"
)

# A `<script>` whose `type` attribute is any of these carries NO executable logic
# -- a browser treats every `type` outside the JS-MIME / `module` / bare set as an
# inert data block and never runs it. Real corpus cases: reveal.js
# `text/template` slide samples (literal `function` text shown as a code listing),
# `x-shader/x-vertex` / `x-shader/x-fragment` GLSL sources, `math/tex` (MathJax),
# JSON `application/ld+json`. GitGalaxy's polyglot detector must not descend into
# them and its html `func_start` must not anchor a function-analog on them (#2492).
# The list is the denylist complement of tree_sitter_accuracy_audit.py's own
# `_EXECUTABLE_SCRIPT_TYPES` allowlist -- keep the two in sync.
_HTML_NONEXECUTABLE_SCRIPT_TYPES = (
    r"text/template|text/x-template|text/x-handlebars-template|text/html|"
    r"application/json|application/ld\+json|x-shader/x-[a-z]+|math/tex"
)
# Matches a `<script ...>` OPEN TAG carrying a non-executable `type`. Used by
# detector.py's Mode B slicer to drop such a match after `_build_brace_safe_stream`
# has blanked the quoted `type` value out of the stream `func_start` is matched
# against (so `func_start`'s own negative lookahead below can't see it there).
# `[^>]*` stays inside the tag (Rule 5 negated class); one unbounded quantifier.
HTML_NONEXECUTABLE_SCRIPT_TAG = re.compile(
    r"<script\b[^>]*?\btype[ \t\n\r\f]*=[ \t\n\r\f]*[\"']?(?:" + _HTML_NONEXECUTABLE_SCRIPT_TYPES + r")",
    re.IGNORECASE,
)

# ------------------------------------------------------------------------------
# 4. LANGUAGE DEFINITIONS (The Structural Signature Matrix)
# Consumed by: detector.py, language_lens.py, prism.py
# ------------------------------------------------------------------------------

# ------------------------------------------------------------------------------
# 5. STRUCTURAL INVOCATION PARADIGMS (Epic #3264)
# Consumed by: detector.py (calls_out_to extraction)
# ------------------------------------------------------------------------------

# C-Family / Algol-Family (name followed by optional space and open parenthesis)
CALLS_OUT_C_STYLE = re.compile(rf"\b([{ID_START}][{ID_CONTINUE}]*)\s*\(")

# #10128 (contract C1): a type written before Apple block syntax is no callee. C, C++ and Objective-C use this as
# `_calls_out_masked_blocks`, in two places. A block declarator, `void (^done)(int)`,
# `BOOL (^)(id)`: `(^`, at most four words (nullability, the declared name), one array bound, then `)(`. The words
# before the type go too (`typedef T (^`), or blanking `T` alone would leave `typedef (`, a new false call. A block
# literal's return type, `^BOOL(id x) {`: up to six type words, `*` and `<...>` after `^` (`^NSData * _Nonnull(id x) {`),
# a parameter list, then the body. A block passed to
# a call (`f(^{`, `f(^(int x){`, `f(^BOOL(id x){`) and an XOR with a call (`x ^ f(y)`) keep their names.
# A function-pointer declarator is the same shape with `*` (`int (*cmp)(const void *)`, `(int (*)(int))cb`,
# `typedef void (*cb_t)(int)`): its return type is no callee either. The `(*` needs a space before it, or
# `pick(*p)(x)` (a call whose result is called) would lose `pick`. A `__attribute__((...))` specifier and an
# `NS_*SWIFT*(...)` bridging macro are declaration metadata (the `*_AVAILABLE` family is Objective-C's own pattern).
BLOCK_SYNTAX_TYPE_NAME = re.compile(
    rf"(?<![{ID_CONTINUE}])(?:[{ID_START}][{ID_CONTINUE}]{{0,80}}\s+){{0,4}}[{ID_START}][{ID_CONTINUE}]{{0,80}}"
    rf"(?=(?:\s*\(\s*\^|[ \t]+\(\s*\*)(?:\s*[{ID_START}][{ID_CONTINUE}]*(?![{ID_CONTINUE}])){{0,4}}"
    r"(?:\s*\[[^\[\]()\n]{0,40}\])?\s*\)\s*\()"
    rf"|(?<=\^)(?:\s*(?:\*|<(?:[^<>(){{}};]|<[^<>(){{}};]{{0,60}}>){{0,80}}>"
    rf"|[{ID_START}][{ID_CONTINUE}]{{0,80}}(?![{ID_CONTINUE}]))){{1,6}}"
    r"(?=\s*\((?:[^(){};]|\([^(){};]*\)){0,200}\)\s*\{)"
    # a GCC/Clang attribute specifier and an Apple Swift-bridging attribute macro: declaration metadata, not calls
    rf"|(?<![{ID_CONTINUE}])__attribute__(?:__)?\s*\(\((?:[^()]|\([^()]*\)){{0,200}}\)\)"
    rf"|(?<![{ID_CONTINUE}])NS_[A-Z0-9_]{{0,40}}SWIFT[A-Z0-9_]{{0,40}}\s*\((?:[^()]|\([^()]*\)){{0,200}}\)"
)

# #10126: Lua also calls without parentheses when the one argument is a string or a table (`f"s"`, `f 'q'`,
# `f[[s]]`, `f{..}`, `o:m"x"`). The literal shield writes every Lua string, long ones included, as `""`. The
# paren-less form is read on the name's line only, and never after a reserved word (`return {`, `or ""`).
_LUA_RESERVED = (
    "and|break|do|else|elseif|end|false|for|function|goto|if|in|local|nil|not|or|repeat|return|then|true|until|while"
)
CALLS_OUT_LUA = re.compile(
    rf'\b(?!(?:{_LUA_RESERVED})\b(?![ \t]*\())([{ID_START}][{ID_CONTINUE}]*)(?:\s*\(|[ \t]*(?:""|\{{))'
)

# #3359 (contract C1): the C-style pattern for languages whose `@Name(...)` is a
# metadata annotation -- a declaration, never an invocation (java, kotlin, swift,
# dart, groovy, scala). NOT for python/typescript/javascript, where a decorator
# factory `@retry(3)` really is a call to `retry`. A dotted annotation
# (`@javax.annotation.Generated(`) still leaks its last segment, a known gap:
# the lookbehind is fixed-width on purpose (Rule 5). detector.py treats this
# pattern exactly like CALLS_OUT_C_STYLE (qualifier capture included).
CALLS_OUT_C_STYLE_NO_ANNOTATION = re.compile(rf"(?<!@)\b([{ID_START}][{ID_CONTINUE}]*)\s*\(")

# #3644 (contract C3): the C-style pattern for languages that write a type-argument
# list between a callee and its `(` -- C++ `static_cast<int>(`,
# `Object::cast_to<T>(`, `back_inserter<vector<wstring> >(`, TypeScript/C#
# `new Array<T>()`. The list is optional, opens right after the name (no blank,
# so a spaced comparison `a < b` never starts one), nests one level, stays on
# one line, holds no `( ) ; { } = | ! ?` or quote, and ends in `>` then `(`.
# Every quantifier is bounded and the two alternatives start on disjoint
# characters (Rules 1-3). detector.py treats it exactly like CALLS_OUT_C_STYLE.
#
# #6266: a function-pointer type argument is a third element of the list, `function_cast<int (*)(Node &, void *)>(cb)`,
# `reinterpret_cast<void (Foo::*)(int)>(p)`: `(`, a declarator holding `*` or `&`, `)`, then the parameter list.
# It starts on `(`, which the other two alternatives exclude, and its two runs are bounded.
#
# #6266: an unevaluated operand is a fourth element, `de::map<decltype(segments)>(sorted, f)`, `get<sizeof(int)>(b)`:
# the keyword, then a one-level parenthesised run. It begins with a literal keyword, so it is not a free-running run.
#
# #6266: the list may be empty, `DLList_Reverse<>(&head)` (every template argument deduced, eternity): `<>` then `(`.
# `a <> (b)` is no C++/TypeScript/C# comparison, and the list still opens right after the name.
#
# #10128: the list may wrap after a comma (`isa<ConstantOp,\n VariableOp>(op)`), at either level; the
# lookbehinds keep that line break disjoint from every other element. A C++ list may also be followed by
# an empty brace pair, `std::hash<T>{}(x)`: the temporary is built and called. A wrapped list is long
# (one dialect per line), so the list bound is 600 elements; it stays linear, one element per first char.
_GENERIC_ARG_CHAR = r"[^<>()\n;{}=|!?\"']"
_GENERIC_OPERAND = r"(?:decltype|sizeof|alignof|noexcept)[ \t]*\(" + _GENERIC_ARG_CHAR + r"{0,100}\)"
_GENERIC_FNPTR = r"\([ \t]*[^<>()\n;{}=|!?\"'*&]{0,100}[*&][ \t]*\)[ \t]*\(" + _GENERIC_ARG_CHAR + r"{0,200}\)"
_GENERIC_WRAP = r"(?:(?<=,)|(?<=,[ \t])|(?<=,\r))\n"
CALLS_OUT_C_STYLE_GENERIC = re.compile(
    rf"\b([{ID_START}][{ID_CONTINUE}]*)"
    r"(?:<(?:"
    + _GENERIC_ARG_CHAR
    + r"|"
    + _GENERIC_WRAP
    + r"|<(?:"
    + _GENERIC_ARG_CHAR
    + r"|"
    + _GENERIC_WRAP
    + r"){0,200}>|"
    + _GENERIC_FNPTR
    + r"|"
    + _GENERIC_OPERAND
    + r"){0,600}>(?:\{\})?[ \t]*)?"
    r"\s*\("
)

# #3641 (CALL-JS-017): JavaScript is CALLS_OUT_C_STYLE plus the optional call `run?.()`. No `\s*` after `?.`: the
# final one reads it, two in a row are quadratic.
# #10124: `$` is an identifier character in JS/TS (`$(`, `$$(`, `$emit(`, `a$b(`): it starts and continues a callee, and
# the lookbehind (not `\b`, which does not fire before `$`) anchors it.
CALLS_OUT_JAVASCRIPT = re.compile(rf"(?<![\w$])([{ID_START}$][{ID_CONTINUE}$]*)(?:\s*\?\.)?\s*\(")

# #4124 (contract C3): the generic-aware pattern for the JVM languages (java, kotlin, groovy).
# It adds the C1 `@Name(` annotation guard and accepts an empty list, the Java diamond
# `new ArrayList<>(`. Without it, `new HashMap<K, V>()`, `ArrayDeque<T>()` and
# `register<Copy>("x")` were missed. The list rules are CALLS_OUT_C_STYLE_GENERIC's.
# detector.py treats it exactly like CALLS_OUT_C_STYLE.
CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION = re.compile(
    rf"(?<!@)\b([{ID_START}][{ID_CONTINUE}]*)"
    r"(?:<(?:" + _GENERIC_ARG_CHAR + r"|<" + _GENERIC_ARG_CHAR + r"{0,200}>){0,200}>[ \t]*)?"
    r"\s*\("
)

# #3641 (CALL-TS-006): TypeScript is CALLS_OUT_C_STYLE_GENERIC plus the two postfix operators a call may carry,
# `run!()` (non-null assertion) and `run?.()`, in that order (`run!?.<T>()`). The `!` touches the name. A keyword
# before `!(` is a negation (`return!(x)`), never a callee; after a dot the same word is a property (`m.delete!(k)`).
# #10124: `run<T>?.()` is a call too. `run<T>!()` is none (TypeScript reads `(run < T) > !()`), so no `!` follows
# the list. The outer `\s*` reads the blanks after `>`: a second run beside it would be quadratic.
_TS_NEGATION_PREFIXES = "await|case|delete|do|else|in|instanceof|new|of|return|throw|typeof|void|yield"
# #10128: a spaced type keyword before a parenthesised type (`readonly (A | B)[]`, `T extends (infer U)`, `x is (A | B)`,
# `v satisfies (A)`) is never a callee; the unspaced `readonly(x)` and a member `o.is (x)` stay calls.
_TS_TYPE_KEYWORDS = "readonly|extends|is|satisfies"
CALLS_OUT_TYPESCRIPT = re.compile(
    rf"(?<![\w$])(?!(?<!\.)(?:(?:{_TS_NEGATION_PREFIXES})!|(?:{_TS_TYPE_KEYWORDS})[ \t]+\())([{ID_START}$][{ID_CONTINUE}$]*)"  # #10124: `$` is a name character
    r"!?(?:\s*\?\.)?"  # no `\s*` after `?.`: the final one reads it, two in a row are quadratic
    + r"(?:<(?:"
    + _GENERIC_ARG_CHAR
    + r"|<"
    + _GENERIC_ARG_CHAR
    + r"{0,200}>|"
    + _GENERIC_FNPTR
    + r"|"
    + _GENERIC_OPERAND
    + r"){0,200}>(?:\s*\?\.)?)?"
    r"\s*\("
)

# #6266: Kotlin's form of the #4124 pattern. A call may omit its parentheses when its last argument is a lambda
# (`ev.withKey { sc -> .. }`, `pool.submit { .. }`): the name follows a receiver dot and the `{` follows the name.
# Only the dotted form is read (a bare `name {` is `else {`, `class C {`, `init {`), and not the stdlib
# scope and iteration functions (`x.let { }`, `xs.map { }`, `x.apply { }`): by name they collide with a port's own
# `run()` or `map()`, and the engine cannot resolve a receiver's type. Their parenthesised form `x.let(f)` stays a call.
# Group 1 is the callee (the optional group 2, a zero-width "a dot comes before" mark, sits inside it), so detector.py
# reads it like the C-style family.
_KOTLIN_STDLIB_LAMBDA = "run|with|apply|let|also|takeIf|takeUnless|repeat|times|map|filter|forEach"
# #3641: `f!!(x)` calls `f`; after these keywords `!!(` is a double negation (a property after a dot).
_KOTLIN_NEGATION_PREFIXES = "else|in|return|throw"
# #10709: a receiver-less trailing lambda (`helper { 1 }`, `launch { .. }`) is a call as well. These words open a
# block and are never callees; the declaration positions that name a type before `{` (`class C {`, `: Base {`) are
# blanked by `kotlin_calls_out_rewrite`.
_KOTLIN_BLOCK_WORDS = "else|try|finally|do|when|init|catch|get|set|constructor|object|class|interface|if|for|while|by"
CALLS_OUT_KOTLIN = re.compile(
    rf"(?<!@)\b(?!(?<!\.)(?:{_KOTLIN_NEGATION_PREFIXES})!)((?P<lambda_ok>(?:(?<=\.)(?!(?:{_KOTLIN_STDLIB_LAMBDA})\b)|(?<![.\w])(?!(?:{_KOTLIN_STDLIB_LAMBDA}|{_KOTLIN_BLOCK_WORDS})\b)))?[{ID_START}][{ID_CONTINUE}]*)"
    r"(?:<(?:" + _GENERIC_ARG_CHAR + r"|<" + _GENERIC_ARG_CHAR + r"{0,200}>){0,200}>[ \t]*)?"
    r"(?:(?:!!)?\s*\(|(?(lambda_ok)[ \t]*\{|(?!)))"
)

# #10709: names in a declaration position (`class C {`, `object : Base {`, `fun f(): Int {`, `A, B {`) sit before a
# `{` without calling anything; same-length blanking keeps CALLS_OUT_KOTLIN's bare trailing lambda off them.
_KOTLIN_DECL_BEFORE_BRACE = re.compile(
    r"(?:\b(?:class|object|interface)[ \t]+|(?<![?:]):[ \t]*|,[ \t]*(?:\n[ \t]*)?)"
    r"((?:[\w]+\.)*[\w]+)(?=(?:<[^<>{}\n]{0,200}(?:<[^<>{}\n]{0,200}>[^<>{}\n]{0,200})*>)?\??[ \t]*\{)"
)


def kotlin_calls_out_rewrite(text: str) -> str:
    """Kotlin's `_calls_out_rewrite` (#10709): blank a type name that sits before a `{` in a declaration position."""
    return _KOTLIN_DECL_BEFORE_BRACE.sub(lambda m: m.group(0)[: m.start(1) - m.start()] + " " * len(m.group(1)), text)


# #12187 (ruling of 2026-12-28): a named infix call (`key to value`, `0 until n`, `x shouldBe y`) is a call of that
# name. Read as `operand name operand` on one line, on the literal-shielded text (a string is `""`). The name is no
# keyword, soft keyword or modifier; Kotlin's infix bitwise functions are operators, bitwise_ops' alone. A name before
# `(` or `{` is CALLS_OUT_KOTLIN's already. Group 1 is the callee.
_KOTLIN_HARD_WORD_LIST = (
    "as break class continue do else false for fun if in interface is null object package return super this throw "
    "true try typealias typeof val var when while"
)
_KOTLIN_SOFT_WORD_LIST = (
    "by catch constructor delegate dynamic field file finally get import init param property receiver set setparam "
    "value where actual abstract annotation companion const crossinline data enum expect external final infix inline "
    "inner internal lateinit noinline open operator out override private protected public reified sealed suspend "
    "tailrec vararg"
)
_KOTLIN_BITWISE_LIST = "and or xor shl shr ushr"
_KOTLIN_HARD_WORDS = frozenset(_KOTLIN_HARD_WORD_LIST.split())
_KOTLIN_BITWISE_INFIX = frozenset(_KOTLIN_BITWISE_LIST.split())
_KOTLIN_NOT_INFIX_NAMES = _KOTLIN_HARD_WORDS | _KOTLIN_BITWISE_INFIX | frozenset(_KOTLIN_SOFT_WORD_LIST.split())
# the words that are themselves a value, so an infix call may have them on either side
_KOTLIN_VALUE_WORDS = frozenset({"false", "null", "super", "this", "true"})
_KOTLIN_INFIX = re.compile(rf"(?<=[ \t])([{ID_START}][{ID_CONTINUE}]{{0,127}})[ \t]+")
_KOTLIN_INFIX_RIGHT = re.compile(rf"(?:([{ID_START}][{ID_CONTINUE}]{{0,127}})|[0-9\"']|-[0-9]|!(?![=!]))")


class _InfixMatch:
    """A `_KOTLIN_INFIX` hit, read by the detector like a `CALLS_OUT_KOTLIN` match. `operand_end` is where the
    left operand stops."""

    def __init__(self, match: re.Match[str], operand_end: int) -> None:
        self._match = match
        self.re = match.re
        self.operand_end = operand_end

    def start(self, group: int = 0) -> int:
        return self._match.start(group)

    def end(self, group: int = 0) -> int:
        return self._match.end(group)

    def group(self, group: int = 0) -> str:
        return self._match.group(group)


def kotlin_infix_calls(text: str) -> list[_InfixMatch]:
    """The named infix calls of a literal-shielded Kotlin unit, in text order."""
    found: list[_InfixMatch] = []
    names: set[int] = set()  # where the accepted infix names start: the word after one is its operand
    for m in _KOTLIN_INFIX.finditer(text):
        if m.group(1) in _KOTLIN_NOT_INFIX_NAMES:
            continue
        right = _KOTLIN_INFIX_RIGHT.match(text, m.end())
        if not right or (right.group(1) in _KOTLIN_HARD_WORDS - _KOTLIN_VALUE_WORDS - {"if", "object", "try", "when"}):
            continue
        end = m.start(1)
        while end and text[end - 1] in " \t":
            end -= 1
        if not end:
            continue
        last = text[end - 1]
        if last == "!":
            if text[max(0, end - 2) : end] != "!!":
                continue
        elif last in ')]}"':
            pass
        elif last.isalnum() or last == "_":
            start = end - 1
            while start and end - start < 128 and (text[start - 1].isalnum() or text[start - 1] == "_"):
                start -= 1
            # a keyword before the name makes it no operand; `@Name x` is an annotation
            word = text[start:end]
            if word in _KOTLIN_HARD_WORDS - _KOTLIN_VALUE_WORDS or (start and text[start - 1] == "@"):
                continue
            if start in names or word in _KOTLIN_BITWISE_INFIX:
                continue  # `0 until n step 2`, `a or mask shl 2`: `n` and `mask` are operands
        else:
            continue
        names.add(m.start(1))
        found.append(_InfixMatch(m, end))
    return found


# #6454: Dart's form of the C3 generic pattern. A Dart type argument may be nullable
# (`ValueNotifier<String?>(null)`, `Completer<T?>()`), so `?` is allowed inside the list; `:` is
# not (no Dart type-argument list holds one), which keeps a ternary `a<b ? c : d>(e)` out.
# Everything else is CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION's, bounds included.
# #3641: the null assertion `f!(x)` calls `f`; the `!` touches the name. A keyword before `!(` is a negation
# (`return!(x)`), never a callee; after a dot the same word is a member.
_DART_GENERIC_ARG_CHAR = r"[^<>()\n;{}=|!:\"']"
_DART_NEGATION_PREFIXES = "await|case|do|else|in|is|return|throw|when|yield"
CALLS_OUT_DART = re.compile(
    rf"(?<!@)\b(?!(?<!\.)(?:{_DART_NEGATION_PREFIXES})!)([{ID_START}][{ID_CONTINUE}]*)"
    r"!?(?:<(?:" + _DART_GENERIC_ARG_CHAR + r"|<" + _DART_GENERIC_ARG_CHAR + r"{0,200}>\??){0,200}>[ \t]*)?"
    r"\s*\("
)

# #3377: Ruby calls without parentheses. `name(` alone found a third of Ruby's
# calls: idiomatic Ruby writes `obj.to_s`, `xs.each do`, `puts x`, and method
# names end in `?`/`!` (`key?(k)`, `command! "brew"`). Group 1 is the callee,
# `?`/`!` included (never the `!=`/`=~` operators, nor a `name?:` hash label),
# so detector.py runs it exactly like CALLS_OUT_C_STYLE (qualifier capture, C5
# header check). A name is a call when it:
#   - follows a receiver dot (`obj.name`, `obj&.name`, `"".name`, a leading-dot
#     chain line) or `Mod::name` (lowercase, so never a constant);
#   - is a non-keyword followed by `(` (`name(`, `name?(`), or ends in `?`/`!`
#     (`quiet?`, `fetch!`): a local variable never does, so it is always a call;
#   - opens a statement as a command with an argument (`puts x`, `raise Foo`,
#     `command! ""`): a lowercase non-keyword, blanks, then an argument start,
#     and not a modifier (`value if cond`) -- no `?` suffix there, so a ternary
#     `ready ? a : b` is not a call;
#   - #3641 (CALL-RB-045 / 060): is a bare name given only a block (`run do`,
#     `wrap { }`), which a local variable cannot take. Statement or argument
#     position only: before `{` that is a line start, `; { = ( | & , [ << =>`,
#     or a word, `?` or `:` followed by a blank (`puts wrap { }`, #10123: braces
#     bind to the nearest name) -- so `-> x {`, `%w{`, `\u{` and `of {` are out,
#     as are the macros `{%` / `{{`; before `do` a
#     line start, `;`, `{` or an assignment `=` (so `while x do` is out). `loop`,
#     `previous_def` and `sig` are not counted this way.
# A bare word with no dot, paren, argument or block (`foo`) is never matched: without
# a symbol table Ruby cannot tell a local variable from a call (issue #3377).
# #3814: every name class is UAX #31 (a receiver `பெயர்.save` ends in a virama, not `\w`); the
# cheap `(?<=\.)` runs first so the wide class is only tried after a dot.
_RUBY_KEYWORD = (
    r"(?:alias|and|begin|break|case|class|def|defined\?|do|else|elsif|end|ensure|false|for|if|in|module"
    r"|next|nil|not|or|redo|rescue|retry|return|self|super|then|true|undef|unless|until|when|while|yield)"
    r"(?![" + ID_CONTINUE + r"?!])"
)
_RUBY_CALLEE = rf"[{ID_START}][{ID_CONTINUE}]*(?:[?!](?![=~:]))?"
# #3641: words that take a block but are not a call to a method of the project (Kernel#loop,
# Crystal's `previous_def`, a `super`, and Sorbet's `sig`, which types the NEXT method from a
# class body; counted, it was charged to an endless `def x = y` above it, whose span runs on).
_RUBY_NOT_A_BLOCK_CALL = r"(?!(?:loop|previous_def|sig)(?![" + ID_CONTINUE + r"?!]))"
# #10123 (CALL-RB-060): more places a bare `name do` opens a call on one line, beyond a line start, `;`, `{`, `(`, `&&`,
# `||` and `=`: after a statement word (`then`, `do`, `else`, `begin`, `ensure`, `and`, `or`, `not`; whole word, a blank
# follows, not a method or variable `x.do`), and after the closing `|x|` of a block's parameters, which the match
# consumes (`do |x| wrap do`). The words are single lookbehinds: Python takes no alternation of unequal widths.
_RUBY_NOT_WORD_START = r"(?<![" + ID_CONTINUE + r".:@$])"
_RUBY_DO_AFTER = (
    "".join(
        r"|(?<=" + _RUBY_NOT_WORD_START + w + r")(?=[ \t])"
        for w in ("then", "do", "else", "begin", "ensure", "and", "or", "not")
    )
    + r"|(?:"
    + _RUBY_NOT_WORD_START
    + r"do|\{)[ \t]*\|[^|\n]{0,100}\|"
)
# `&.name` after a space, line break, `(` or `,` is Crystal's block shorthand (`map(&.name)`) or a leading safe-nav.
# #10123: a call split from its receiver by a line-ending dot (`g.` / `hello`, `g&.` / `hello`). The gap is the line
# break, blank or shielded-comment lines and the next indentation. Crystal heredocs and `<<~'TAG'` bodies are still read
# as code, so a name followed by two more bare words (prose after a full stop, never valid Ruby) is refused.
_RUBY_LINE_GAP = r"(?:[ \t]{0,80}\n){1,16}[ \t]{0,200}"
_RUBY_PROSE_WORD = r"[ \t]{1,8}(?!(?:if|unless|while|until|rescue|and|or|then|do|in)\b)[a-z]\w{0,63}(?![\w:(.\[?!=])"
_RUBY_AFTER_DOT = _RUBY_LINE_GAP + r"(?=[a-z_])(?![a-z_]\w{0,63}[?!]?(?:" + _RUBY_PROSE_WORD + r"){2})"
# #10128: a command call need not open its line: `x = f y`, `a; f y`, `{ f y }`, `each { |p| f p }`, `then f y`. Two
# bare words there are never valid Ruby otherwise. `\x01` ends a marked attribute write (`a.x = f y`). The argument
# starts are narrower than at a line start: `%` and `[` are out, so a block body `n % 2` or `h [0]` is no call.
# `uninitialized` is Crystal's `x = uninitialized Int32`, not a call.
_RUBY_INNER_COMMAND = (
    # a `{` or `;` that delimits a `%w{...}` / `%q;...;` literal opens no statement
    r"(?:(?<=[;{\x01])(?<!%[{;])(?<!%[wWiIqQxrs][{;])|(?<=(?<![=<>!~])=)"
    + _RUBY_DO_AFTER
    + r")[ \t]*(?!"
    + _RUBY_KEYWORD
    + r")(?!uninitialized[ \t])(?=[a-z_]["
    + ID_CONTINUE
    + r"]*!?[ \t]+(?!(?:if|unless|while|until|rescue|and|or|then|else|elsif|end|do|in)\b)(?:["
    + ID_START
    + r"0-9\"'@$]|:[\"A-Za-z_]))"
)
CALLS_OUT_RUBY = re.compile(
    r"(?:(?<=\.)(?<=["
    + ID_CONTINUE
    + r")\]}?!\"'`]\.)|(?<=&\.)(?<=["
    + ID_CONTINUE
    + r")\]}?!\"'`]&\.)|(?<=[ \t\n]\.)|(?<=[ \t\n(,]&\.)|(?<=\A\.)|(?<=::)(?<=["
    + ID_CONTINUE
    + r"]::)(?=[a-z_])"
    r"|(?<=\.)(?:(?<=["
    + ID_CONTINUE
    + r")\]}?!\"'`]\.)|(?<=["
    + ID_CONTINUE
    + r")\]}?!\"'`]&\.))"
    + _RUBY_AFTER_DOT
    + r"|(?<![@$.:])\b(?!"
    + _RUBY_KEYWORD
    + r")(?="
    + _RUBY_CALLEE
    + r"[ \t]*\(|["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]*[?!](?![=~:]))"
    r"|^[ \t]*(?!" + _RUBY_KEYWORD + r")(?=[a-z_][" + ID_CONTINUE + r"]*!?[ \t]+"
    r"(?!(?:if|unless|while|until|rescue|and|or|then|do|in)\b)[" + ID_CONTINUE + r":\"'@$\[%])"
    # #10123: a bare `new` (no parens, no arguments): in a singleton method it constructs the class
    r"|(?<![@$.:|" + ID_CONTINUE + r"])(?=new(?![" + ID_CONTINUE + r"?!:=]|[ \t]*=(?![=~>])))"
    # #12170 (owner 2026-12-28): `super`, `super(x)` and a bare `super` call the superclass's method
    r"|(?<![@$.:" + ID_CONTINUE + r"])(?=super(?![?!:" + ID_CONTINUE + r"]))"
    # #3641: a bare name given only a block
    r"|(?:^|(?<=[;{=(|&,\[])|(?<=<<)|(?<==>)|(?<=["
    + ID_CONTINUE
    + r"?!:])(?=[ \t]))[ \t]*(?!"
    + _RUBY_KEYWORD
    + r")"
    + _RUBY_NOT_A_BLOCK_CALL
    + r"(?=[a-z_]["
    + ID_CONTINUE
    + r"]*[ \t]*\{(?![%{]))"
    r"|(?:^|(?<=[;{(])|(?<=&&)|(?<=\|\|)|(?<=(?<![=<>!~])=)"
    + _RUBY_DO_AFTER
    + r")[ \t]*(?!"
    + _RUBY_KEYWORD
    + r")"
    + _RUBY_NOT_A_BLOCK_CALL
    + r"(?=[a-z_]["
    + ID_CONTINUE
    + r"]*[ \t]+do(?!["
    + ID_CONTINUE
    + r"?!:]))"
    # #10128: a command call with an argument, opening a statement inside a line
    r"|"
    + _RUBY_INNER_COMMAND
    + r")"
    # #10123: `name=` only where `ruby_open_writers` marked an attribute write; no other source carries the mark
    + r"("
    + _RUBY_CALLEE
    + r"(?:=(?=\x01))?)",
    re.M,
)

# #10123: `recv.name = v` calls `name=`; `recv.name ||= v` (and `+=` ...) calls `name`, then `name=`.
_RUBY_ATTR = rf"[{ID_START}][{ID_CONTINUE}]*"
_RUBY_PLAIN_WRITE = re.compile(rf"(?<!\.)\.((?:{_RUBY_LINE_GAP})?)({_RUBY_ATTR})([ \t]*)=(?![=~>\x01])")
# The compound form repeats the receiver, so only a plain chain (`a`, `@a`, `self`, `a.b`, `A::B.c`) is taken.
_RUBY_COMPOUND_OP = r"[ \t]*(?:\|\||&&|\*\*|<<|>>|[-+*/%|&^])="
_RUBY_COMPOUND_WRITE = re.compile(
    rf"(?<![{ID_CONTINUE}@$.:)\]}}])"
    rf"((?:@@?|\$)?{_RUBY_ATTR}(?:(?:&?\.|::){_RUBY_ATTR})*?)(&?\.)((?:{_RUBY_LINE_GAP})?)({_RUBY_ATTR})"
    + _RUBY_COMPOUND_OP
)
# Any other receiver (`f(1).a`, `x[0].a`, a leading-dot line) cannot be repeated: the writer gets an anonymous `()`.
_RUBY_COMPLEX_COMPOUND = re.compile(rf"(?<!\.)(&?\.)((?:{_RUBY_LINE_GAP})?)({_RUBY_ATTR})" + _RUBY_COMPOUND_OP)

# #10123: writes with no `=` of their own after the name: `a.x, *b.y = ...`, `rescue => a.x`, `for a.x in`.
# One target: an optional `(` / splat, a name, then member, index and argument trailers, each opened by its own character.
_RUBY_TARGET = (
    rf"(?:\([ \t]{{0,8}}){{0,3}}\*?(?:::)?(?:@@?|\$)?{_RUBY_ATTR}"
    rf"(?:(?:&?\.|::){_RUBY_ATTR}[?!]?|\[[^\[\]\n]{{0,80}}\]|\([^()\n]{{0,80}}\)){{0,12}}"
    r"(?:[ \t]{0,8}\)){0,3}"
)
_RUBY_NEXT_TARGET = rf"[ \t]{{0,40}},[ \t]{{0,40}}{_RUBY_TARGET}"
# A multiple assignment opens a statement: a line, or after `;`, `{ |x|`, `then`, `do |x|` or `else`.
_RUBY_MULTI_WRITE = re.compile(
    rf"((?:^|;|\{{|(?<![{ID_CONTINUE}.:])(?:then|do|else)(?![{ID_CONTINUE}?!:]))"
    r"(?:[ \t]{0,40}\|[^|\n]{0,100}\|)?[ \t]{0,200})"
    rf"({_RUBY_TARGET}(?=[ \t]{{0,40}},)(?:{_RUBY_NEXT_TARGET}){{0,16}}(?:[ \t]{{0,40}},)?)"
    r"(?=[ \t]{0,40}=(?![=~>]))",
    re.M,
)
_RUBY_FOR_WRITE = re.compile(
    rf"(^[ \t]{{0,200}}for[ \t]{{1,8}})({_RUBY_TARGET}(?:{_RUBY_NEXT_TARGET}){{0,16}})"
    rf"(?=[ \t]{{1,8}}in(?![{ID_CONTINUE}]))",
    re.M,
)
_RUBY_RESCUE_WRITE = re.compile(
    rf"(^[ \t]{{0,200}}rescue(?![{ID_CONTINUE}?!:])[^\n;]{{0,200}}?=>[ \t]{{0,40}})({_RUBY_TARGET})"
    rf"(?=[ \t]{{0,40}}(?:;|$|then(?![{ID_CONTINUE}])))",
    re.M,
)
_RUBY_TARGET_ONE = re.compile(_RUBY_TARGET)
# The target's own name, when it is a member (`a.b`, not `a[0]`, `a` or `a.b?`).
_RUBY_TARGET_MEMBER = re.compile(rf"\.(?:{_RUBY_LINE_GAP})?{_RUBY_ATTR}(?=(?:[ \t]{{0,8}}\)){{0,3}}\Z)")
# `def self.name = expr` is an endless method's head, not a write.
_RUBY_DEF_HEAD = re.compile(rf"(?<![{ID_CONTINUE}])def[ \t]+{_RUBY_ATTR}$")


# #10123: the head of a `define_method` body, at the start of that unit's own text. The call there makes the unit;
# it is not a call the unit's body makes.
_RUBY_DEFINE_METHOD_SELF = re.compile(
    r"\A[ \t]*(?:self\.)?define(?:_singleton)?_method(?=[ \t]*(?:\([ \t]*)?"
    rf"(?::{_RUBY_ATTR}[?!=]?|:?([\"'])[^\"'\n]{{0,200}}\1)[ \t]*(?:\)[ \t]*)?(?:\{{|do\b))"
)


# #10123: a loop header's own `do` (`while a && b do`) is optional syntax, not a block: blank it so the condition's
# last operand is not read as `name do` after `&&`, `||`, `and`, `or` or `not`.
_RUBY_LOOP_HEAD_DO = re.compile(
    r"^([ \t]*(?:while|until|for)(?![" + ID_CONTINUE + r"?!:])[^\n]{0,300}?[ \t])do(?![" + ID_CONTINUE + r"?!:])", re.M
)


def ruby_blank_loop_do(text: str) -> str:
    """Same-length blanking of the `do` that ends a `while` / `until` / `for` header line."""
    return _RUBY_LOOP_HEAD_DO.sub(lambda m: m.group(1) + "  ", text)


# #10123: a paren-less stabby lambda's last parameter sits before its body's `{` (`-> a, b {`) and is no call.
# one earlier parameter, with any default. The default starts on a non-name character: the name and the rest must not
# be able to split the same text two ways, or the repeat below backtracks exponentially.
_RUBY_LAMBDA_PARAM = rf"[*&]{{0,2}}{_RUBY_ATTR}(?:[^,{{}}()\n;{ID_CONTINUE}][^,{{}}()\n;]{{0,60}})?,[ \t]*"
_RUBY_LAMBDA_LAST = re.compile(
    rf"(->[ \t]*(?![({{ \t])(?:{_RUBY_LAMBDA_PARAM}){{0,20}}[*&]{{0,2}})({_RUBY_ATTR})(?=[ \t]*\{{)"
)


def ruby_blank_lambda_params(text: str) -> str:
    """Same-length blanking of the parameter a paren-less `->` puts right before its `{`."""
    return _RUBY_LAMBDA_LAST.sub(lambda m: m.group(1) + " " * len(m.group(2)), text)


def ruby_open_writers(text: str) -> str:
    """Ruby's `_calls_out_rewrite` (#10123): mark attribute writes so CALLS_OUT_RUBY reads `name=`, and blank a
    `define_method` unit's own head.

    Runs on shielded text. Lines are never added or removed; a line may grow, and Ruby reads no offset
    from the text before the rewrite. `==`, `=~`, `=>`, `<=`, `>=` and `!=` are not writes.
    """

    def plain(m: re.Match[str]) -> str:
        line_start = text.rfind("\n", 0, m.start()) + 1
        if _RUBY_DEF_HEAD.search(text, max(line_start, m.start() - 120), m.start()):
            return m.group(0)
        return f".{m.group(1)}{m.group(2)}=\x01{m.group(3)}"

    def mark(target: re.Match[str]) -> str:
        member = _RUBY_TARGET_MEMBER.search(target[0])
        return target[0] if member is None else f"{target[0][: member.end()]}=\x01{target[0][member.end() :]}"

    def targets(m: re.Match[str]) -> str:
        # A line after `,`, `(`, `[` or `\` continues an argument list: its last `=` is that argument's own.
        if not m[1].startswith((";", "{", "then", "do", "else")):
            before = text[max(0, m.start() - 200) : m.start()].rstrip()
            if before.endswith((",", "(", "[", "\\")):
                return m[0]
        return m[1] + _RUBY_TARGET_ONE.sub(mark, m[2])

    text = _RUBY_DEFINE_METHOD_SELF.sub("", text)
    text = ruby_blank_lambda_params(ruby_blank_loop_do(text))
    for writes in (_RUBY_MULTI_WRITE, _RUBY_FOR_WRITE, _RUBY_RESCUE_WRITE):
        text = writes.sub(targets, text)
    text = _RUBY_COMPOUND_WRITE.sub(lambda m: f"{m[1]}{m[2]}{m[3]}{m[4]};{m[1]}{m[2]}{m[4]}=\x01", text)
    text = _RUBY_COMPLEX_COMPOUND.sub(lambda m: f"{m[1]}{m[2]}{m[3]};().{m[3]}=\x01", text)
    return _RUBY_PLAIN_WRITE.sub(plain, text)


# #6433: Perl calls without parentheses. `name(` alone missed `$obj->method`, `shift`,
# `blessed $x`, `delete $h->{k}` and `plan tests => 4`. Group 1 is the callee, so
# detector.py runs it exactly like CALLS_OUT_C_STYLE (qualifier capture, C5 header
# check). A name is a call when it:
#   - follows `->` (`$o->save`, `$class->SUPER::new`): a method call, parens or not;
#   - is followed by `(` and no sigil precedes it (`$x(` is a variable);
#   - is a unary/list built-in written bare (`shift`, `delete $h->{k}`, `keys %h`),
#     unless it is a hash key (`{shift}`, `shift =>`);
#   - opens a statement, or follows `=`, `(`, `!`, `,`, `&&`, `||` or `return`, with an
#     argument start after blanks (`$ @ \ " '`, a heredoc `<<`, or `word =>`):
#     `blessed $x`, `plan tests => 4`, `my $v = fetch $k;`. Keywords and word
#     operators are excluded.
# A bare word with no `->`, paren or argument (`foo`) is never matched: without a
# symbol table Perl cannot tell a bareword from a call. Quantifiers are bounded or run
# over characters their neighbours cannot start with.
_PERL_NAME = rf"[{ID_START}][{ID_CONTINUE}]*"
_PERL_KEYWORD = (
    r"(?:my|our|local|state|sub|use|no|package|require|return|if|elsif|else|unless|while|until|for|foreach"
    r"|do|eval|and|or|not|xor|x|lt|gt|le|ge|eq|ne|cmp|last|next|redo|goto|when|given|default|continue)"
    rf"(?![{ID_CONTINUE}])"
)
# #6433 slice 6: no-argument and optional-argument built-ins (`time`, `wantarray`, `fork`, `eof FH`); the
# `sub` guard keeps a definition (`sub wait {`) from reading as a call.
_PERL_BUILTIN = (
    r"(?<!sub )(?<!sub\t)"
    r"(?:shift|pop|delete|defined|exists|ref|scalar|lc|uc|lcfirst|ucfirst|length|chomp|chop|chr|ord|int|abs|hex"
    r"|oct|sqrt|log|exp|sin|cos|keys|values|each|caller|undef|rmdir|readlink|chdir|quotemeta|sleep|rand|srand"
    r"|exit|localtime|gmtime|close|readdir|closedir|stat|lstat|umask|fc|lock|select"
    r"|time|times|wait|wantarray|fork|getppid|getlogin|eof|pos|study|fileno|readline|chroot|rewinddir|telldir"
    # #6433 slice 7: list operators whose first argument is another call or a bare list (`reverse sort @l`,
    # `warn sprintf(...)`, `join defined $x ? ...`), which `_PERL_ARG` cannot see.
    r"|reverse|pack|unpack|splice|unshift|sprintf|printf|print|say|warn|die|join|push|index|rindex|substr)"
    rf"(?![{ID_CONTINUE}])(?![ \t]*=>)(?!\}})"
)
# #6433: a block (`first { $_ > 0 } @l`, `bless {}, $c`), a `%hash`, a `qq{..}` string, or an
# upper-case file handle (`print OUT $x`) also opens an argument list.
_PERL_ARG = (
    rf"(?:[$@\\\"']|%[{ID_START}$]|<<[\"'A-Z_~]|{_PERL_NAME}[ \t]*=>|q[qwx]?[{{(\[<]"
    # #10128: the block may hold one level of hash subscripts, `first { $seen{$_} } @l`.
    r"|\{(?:[^{}\n]|\{[^{}\n]{0,100}\}){0,200}\}[ \t]*[@$(,]|[A-Z][A-Z0-9_]*[ \t]+[$\"'@]"
    # #6433: `open FH, ...` (a bareword handle then a comma) and `open my $fh, ...`.
    r"|[A-Z][A-Z0-9_]*[ \t]*,|my[ \t]+[$@%]"
    # #6433 slice 5: a digit-first argument, `plan 4;`, `skip 3, 'why';`, `fetch -1;`.
    r"|-?[0-9]"
    # #6433 slice 7: the argument is itself a call, `return subtest name(@args) => sub {..}`, `ok defined($x)`.
    r"|[a-z_][a-z0-9_]*[ \t]*\()"
)
_PERL_NOT_CALL = rf"(?:map|grep|sort)(?![{ID_CONTINUE}])"
# #6433: quote-like and repetition operators take a parenthesised operand: `m(..)`, `s(a)(b)`, `tr(a)(b)`,
# `y(a)(b)`, `"-" x ($n - 1)`. Operators, never calls (the `->` form is a method and stays).
_PERL_OP_WORD = rf"(?:m|s|tr|y|x)(?![{ID_CONTINUE}])"
CALLS_OUT_PERL = re.compile(
    # #10128: a qualified method, `->SUPER::new`, `->UNIVERSAL::can`, calls its last segment.
    rf"(?:(?<=->)(?:{_PERL_NAME}::){{0,6}}"
    # #11127: the `&` sigil calls with no parentheses (`&helper;`, `goto &helper`) where a statement or an
    # expression starts; after an operand it is bit-and, and `\\&helper` / `defined &helper` call nothing.
    rf"|(?:^|(?<=[;{{}}(=,?:!])|(?<==>)|(?<=&&)|(?<=\|\|)|(?<![$@%&{ID_CONTINUE}>:-])(?:return|goto|or|and|not|if|unless)(?=[ \t]))"
    rf"[ \t]*+&(?:{_PERL_NAME}::){{0,6}}(?={_PERL_NAME})"
    rf"|(?<![$@%{ID_CONTINUE}>-])(?!{_PERL_OP_WORD})(?={_PERL_NAME}[ \t]*\()"
    rf"|(?<![$@%&{ID_CONTINUE}>:-])(?={_PERL_BUILTIN})"
    rf"|(?<![$@%&{ID_CONTINUE}>:-])(?=(?:print|printf|say)(?![{ID_CONTINUE}])[ \t]+(?:[A-Z][A-Z0-9_]*|\{{[^{{}}\n]{{0,100}}\}})[ \t]+[a-z0-9$\"'@])"
    rf"|(?<![$@%&{ID_CONTINUE}>:-])(?=split(?![{ID_CONTINUE}])[ \t]*/)"
    # #6433: an indirect-object constructor, `new Foo;` / `new Foo($x)`, and a qualified command, `Foo::bar $x;`.
    rf"|(?<![$@%&{ID_CONTINUE}>:-])(?=new[ \t]+[{ID_START}][{ID_CONTINUE}:]*[ \t]*[;,)(])"
    rf"|(?:^[ \t]*|(?<==[ \t]))(?:{_PERL_NAME}::){{1,6}}(?={_PERL_NAME}[ \t]+{_PERL_ARG})"
    rf"|(?:^[ \t]*|(?<==[ \t])|(?<=\()|(?<=\[)|(?<=!)|(?<=,[ \t])|(?<=&&[ \t])|(?<=\|\|[ \t])|(?<=return[ \t])"
    # #6433: after a block opener, a statement end, `?`, `.`, a file handle or a `{$fh}` block.
    r"|(?<=[{;?.][ \t])|(?<=[A-Z]{2}[ \t])|(?<=\}[ \t])"
    # #10128: a statement modifier or condition opens one too, `return 1 if blessed $x;`.
    rf"|(?<![$@%&{ID_CONTINUE}>:-])(?:or|and|xor|not|if|unless|while|until|elsif)[ \t]+)"
    rf"(?!{_PERL_KEYWORD})(?!{_PERL_NOT_CALL})(?={_PERL_NAME}[ \t]+{_PERL_ARG}))"
    rf"({_PERL_NAME})",
    re.M,
)

# #3643 (contracts C3, and C3's 2026-09-25 pattern amendment): rust's own calls_out.
# Group 1 is the callee, so detector.py treats it like CALLS_OUT_C_STYLE (qualifier,
# C5 header check). Three shapes the C-style pattern gets wrong:
#   - a macro is a call to its name: `format!(`, `vec![`, `quote!{` (never
#     `macro_rules! name {`, whose `!` is not followed by the delimiter);
#   - a turbofish sits between the name and `(`: `collect::<Vec<_>>()`,
#     `query::<&A>()` -- two nesting levels, one line, no `( ) { }` or quote inside;
#   - a tuple-struct PATTERN is not a call: `Data::Struct(x) =>`, `Ok(t) =>`,
#     `Some(1) | None =>`, `if let Some(x) =`, `let Wrapper(inner) = w;`. The name is
#     capitalised (a variant or tuple struct; a guard's `if valid(x) =>` is a real
#     call and stays), its balanced one-line argument list is followed -- after any
#     closing `)`/`]` of an enclosing pattern, `Err(X::Gone(e)) =>` -- by `=>`, a
#     pattern `|`, a binding `=` (never `==`, `=>`'s own `=` or `||`/`|=`), or a
#     match guard's `if` (an expression never puts `if` after a call: no postfix `if`).
#     Only the `|` may sit on the next line, as a multi-line arm writes it
#     (`Type::Array(_)\n| Type::Tuple(_) =>`).
# Every quantifier is bounded or runs over characters its neighbours cannot start
# with (Rules 1-3); the pattern check runs only at a capitalised word start.
# #3814: the pattern's name continues through combining marks (UAX #31).
# #6454: a generic argument is a plain character, `->` (`Box<dyn Fn(u8) -> u8>`), a one-line `(..)` group (a tuple
# type) or `{..}` group (a const-generic block), or a nested `<..>`, four levels deep. The alternatives start with
# disjoint characters (a `-` is plain only when no `>` follows), so the bounded runs cannot backtrack against each other.
_RUST_GENERIC_FLAT = r"[^<>(){}\n\"-]|-(?!>)|->|" + r"\([^()\n\"]{0,100}\)|" + r"\{[^{}\n\"]{0,60}\}"


def _rust_generic_run(depth: int) -> str:
    inner = _RUST_GENERIC_FLAT
    if depth:
        inner += r"|<" + _rust_generic_run(depth - 1) + r">"
    return r"(?:" + inner + r"){0,200}"


_RUST_TURBOFISH = r"::<(?=[^>\n])" + _rust_generic_run(4) + r">"
_RUST_BALANCED_ARGS = r"\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,200}\)){0,200}\)){0,200}\)"
_RUST_PATTERN_TAIL = r"(?:[ \t]{0,8}[)\]]){0,8}(?:[ \t]{0,8}(?:=>|=(?![=>])|if\b)|\s{0,16}\|(?![|=]))"
CALLS_OUT_RUST = re.compile(
    r"\b(?![A-Z][" + ID_CONTINUE + r"]{0,63}[ \t]{0,8}" + _RUST_BALANCED_ARGS + _RUST_PATTERN_TAIL + r")"
    rf"([{ID_START}][{ID_CONTINUE}]*)"
    r"(?=![ \t]{0,8}[(\[{]|(?:" + _RUST_TURBOFISH + r")?\s*\()"
)

# #3645 (contract C3): Go writes a conversion to a pointer or qualified type in
# parentheses -- `(*gcBgMarkWorkerNode)(nodep)`, `(*uintptr)(unsafe.Pointer(p))`,
# `(*unsafe.Pointer)(p)` -- and a conversion is a call. `\b(name)\s*\(` cannot see
# the `)` between the type and its `(`. The first lookahead captures the callee (group 1,
# so detector.py treats this like CALLS_OUT_C_STYLE; `pkg` becomes the qualifier)
# either after a `(`/`(*`/`(pkg.` prefix or at the match start, and only where a
# word starts (`(?<!\w)`: never re-scanned from inside one). The prefix form
# needs `name)(`, the plain form `name(` -- and leaves its `(` unconsumed, so in
# `return (*m)(p)` the conversion's `(` is still there to open a prefix. The prefix
# also takes `**T` and an array type, `(*[2]Timeval)(p)`. A `(` that closes a call
# (`h(next)(w)`, a call of the returned func) is no prefix: the `(` may not follow a
# name, `)` or `]`. Every quantifier is bounded or runs over disjoint characters
# (Rules 1-3).
_GO_CONVERSION_PREFIX = (
    r"(?<![\w)\]])\(\*{0,2}(?:\[[^\]\n]{0,64}\])?(?:[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}\.)?"
)
# #5634: a generic instantiation call, `F[*T](x)`, `Map[int, string](xs)`, `New[pkg.T]()`, sits between
# the name and `(` as `[type args]`. `fns[i](x)` (an index, then a call of the element) is the same
# shape, so the bracket must READ as type arguments: a pointer, slice, map, func or predeclared type
# first, a `,` between two, or a qualified `pkg.T`. One level of nested `[...]`; bounded, disjoint.
# #12187: so do `struct{}` / `interface{}` (not followed by `{` or `(`, which makes it a value),
# `<-chan T`, `[N]T` and `Name[int]`. A bare `f[T](x)` needs file evidence: `go_blank_type_args`.
_GO_TYPE_ARG_BODY = r"[^\[\]\n]{0,64}(?:\[[^\[\]\n]{0,64}\][^\[\]\n]{0,64}){0,2}"
_GO_PREDECLARED_TYPE = (
    r"(?:u?int(?:8|16|32|64)?|uintptr|float(?:32|64)|complex(?:64|128)|string|bool|byte|rune|error|any|comparable)\b"
)
_GO_TYPE_ARGS = (
    r"\[(?:[*]|\[\]|map(?=\[)|func\b|chan\b|<-[ \t]?chan\b|"
    r"(?:struct|interface)[ \t]?\{[^{}\n]{0,64}\}(?![ \t]{0,4}[{(])|"
    r"\[[0-9A-Za-z_]{1,32}\](?=[*\[A-Za-z_])|"
    + _GO_PREDECLARED_TYPE
    + r"|[^\[\]\n,]{1,64},|["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]{0,63}\.["
    + ID_START
    + r"]|["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]{0,63}\[(?="
    + _GO_PREDECLARED_TYPE
    + r"\])"
    + _GO_PREDECLARED_TYPE
    + r"\])"
    + _GO_TYPE_ARG_BODY
    + r"\]"
)
CALLS_OUT_GO = re.compile(
    r"(?=(?:" + _GO_CONVERSION_PREFIX + r")?(?<!\w)([" + ID_START + r"][" + ID_CONTINUE + r"]*))"
    r"(?:"
    + _GO_CONVERSION_PREFIX
    + r"["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]{0,63}\)\(|\b["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]*(?=(?:"
    + _GO_TYPE_ARGS
    + r")?\s*\())"
)


# #12187: `f[T](x)` with a bare name reads the same as `fns[i](x)` (index, then call the element).
# A type cannot be an index and a function cannot be indexed, so the bracket is blanked (and the
# callee read) only on evidence from the file: the name is a type parameter of the unit or a type
# declared in the file, or the callee is a generic func declared there.
_GO_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}"
_GO_DECLARED_TYPE_RE = re.compile(r"^[ \t]{0,8}type[ \t]{1,8}(" + _GO_NAME + r")", re.MULTILINE)
_GO_TYPE_GROUP_RE = re.compile(r"^[ \t]{0,8}type[ \t]{0,8}\($", re.MULTILINE)
_GO_GROUP_MEMBER_RE = re.compile(r"[ \t]{0,8}(" + _GO_NAME + r")")
_GO_GENERIC_FUNC_RE = re.compile(r"^func[ \t]{1,8}(" + _GO_NAME + r")\[", re.MULTILINE)
_GO_INDEXED_CALL_RE = re.compile(
    r"(?<![" + ID_CONTINUE + r"])(" + _GO_NAME + r")(\[" + _GO_TYPE_ARG_BODY + r"\])(?=[ \t]{0,4}\()"
)
_GO_BARE_TYPE_ARG_RE = re.compile(r"\[(" + _GO_NAME + r")(?:\[" + _GO_TYPE_ARG_BODY + r"\])?\]")
_GO_FUNC_PARAMS_RE = re.compile(r"\bfunc[ \t]{1,8}" + _GO_NAME + r"\[([^\[\]\n]{0,200})\]")
_GO_RECEIVER_PARAMS_RE = re.compile(
    r"\bfunc[ \t]{0,8}\([ \t]{0,8}(?:" + _GO_NAME + r"[ \t]{1,8})?\*?" + _GO_NAME + r"\[([^\[\]\n]{0,200})\]"
)


def go_file_generics(code: str) -> tuple[frozenset[str], frozenset[str]]:
    """The type names and the generic func names a Go file declares (`code` has no literals or comments)."""
    types = set(_GO_DECLARED_TYPE_RE.findall(code))
    for group in _GO_TYPE_GROUP_RE.finditer(code):
        depth = 0
        pos = group.end() + 1
        while pos < len(code):
            end = code.find("\n", pos)
            end = len(code) if end < 0 else end
            line = code[pos:end]
            if depth == 0:
                if line.lstrip().startswith(")"):
                    break
                member = _GO_GROUP_MEMBER_RE.match(line)
                if member:
                    types.add(member.group(1))
            depth += line.count("{") - line.count("}")
            pos = end + 1
    return frozenset(types), frozenset(_GO_GENERIC_FUNC_RE.findall(code))


def _go_type_params(block: str) -> set[str]:
    """The type parameters of the func or method whose header opens `block`."""
    header = block.partition("\n")[0]
    found = _GO_FUNC_PARAMS_RE.search(header) or _GO_RECEIVER_PARAMS_RE.search(header)
    if not found:
        return set()
    # `K, V comparable`: the name is the first word of each comma part
    return {part.split()[0] for part in found.group(1).split(",") if part.split()}


def _go_is_variable(name: str, block: str) -> bool:
    """Whether the unit binds `name` as a value, which hides a file-level type or func of that name."""
    word = re.escape(name)
    if re.search(rf"(?<![\w.]){word}(?:[ \t]{{0,4}},[ \t]{{0,4}}\w{{1,64}}){{0,8}}[ \t]{{0,4}}:=", block):
        return True
    if re.search(rf"\b(?:var|const)[ \t]{{1,8}}{word}\b", block):
        return True
    header = block.partition("{")[0]
    param = rf"[(,][ \t]{{0,4}}{word}(?:[ \t]{{0,4}},[ \t]{{0,4}}\w{{1,64}}){{0,8}}[ \t]{{1,8}}[A-Za-z_*\[]"
    return re.search(param, header) is not None


def go_blank_type_args(block: str, types: frozenset[str], funcs: frozenset[str]) -> str:
    """`block` with the `[..]` of each call that the evidence shows to be generic blanked, same length."""
    if "[" not in block:
        return block
    params = _go_type_params(block)
    spans: list[tuple[int, int]] = []
    for call in _GO_INDEXED_CALL_RE.finditer(block):
        callee = call.group(1)
        before = block[max(0, call.start() - 8) : call.start()]
        if callee == "map" or before.rstrip().endswith("func"):
            continue
        arg = _GO_BARE_TYPE_ARG_RE.fullmatch(call.group(2))
        name = arg.group(1) if arg else ""
        if (
            name in params
            or (name in types and not _go_is_variable(name, block))
            or (callee in funcs and not before.endswith(".") and not _go_is_variable(callee, block))
        ):
            spans.append(call.span(2))
    for start, end in reversed(spans):
        block = block[:start] + " " * (end - start) + block[end:]
    return block


# Python calls: same-line `[ \t]*\(` (a newline starts a new statement in Python,
# so `False\n\n(l, rl) = ...` or `m1\n(a, b) = ...` is not a call) and a `class `
# lookbehind so nested `class Model(BaseModel):` inside a function body is not
# captured as a call to `Model`. Group 1 is the callee, so detector.py treats it
# like CALLS_OUT_C_STYLE (qualifier capture, C5 header drop, nested-unit blanking).
CALLS_OUT_PYTHON = re.compile(rf"(?<!\bclass )(?<!\bclass\t)\b([{ID_START}][{ID_CONTINUE}]*)[ \t]*\(")

# Swift calls: `@Name(` is an attribute (C1), generic `<T>` arguments may sit before `(` or `{`,
# and trailing-closure calls omit `(` after a receiver dot (`queue.async { ... }`,
# `mutableState.write { ... }`, `xs.map { ... }`). Only dotted trailing closures are matched so
# `if cond {`, `else {`, `class C {`, `switch x {`, `do {`, `catch {` are never calls.
# #3641: `f?(x)` and `f!(x)` call an optional closure; the operator touches both the name and the `(`, so a spaced
# ternary is not read. Before `?(` / `!(` a keyword is `try?(`, `as!(` or a negation, and `init?(` is a failable
# initializer's declaration; after a dot the same word is a member.
_SWIFT_POSTFIX_KEYWORDS = "as|await|case|else|guard|if|in|init|is|return|throw|try|where|while|yield"
# #10709 (CALL-SW-007): a receiver-less trailing closure (`helper { }`, `withAnimation { }`, `Task { }`) is a call as
# well. These words open a block and are never callees; control-flow and declaration headers (`if x {`, `class C {`,
# `var body: some View {`) have their `{` blanked by swift's `_calls_out_rewrite`, so a name before them is not read.
_SWIFT_BLOCK_WORDS = (
    "else|do|defer|repeat|get|set|willSet|didSet|catch|init|deinit|switch|if|while|guard|for|in|where|class|struct|"
    "enum|extension|protocol|actor|some|any|try|await|return|throw|throws|rethrows|case|default|subscript|func|var|let|"
    "is|as|lazy|unsafe"
)
CALLS_OUT_SWIFT = re.compile(
    rf"(?<!@)\b(?!(?<!\.)(?:{_SWIFT_POSTFIX_KEYWORDS})[?!]\()((?P<closure_ok>(?:(?<=\.)|(?<![.\w])(?!(?:{_SWIFT_BLOCK_WORDS})\b)))?[{ID_START}][{ID_CONTINUE}]*)"
    r"(?:<(?:" + _GENERIC_ARG_CHAR + r"|<" + _GENERIC_ARG_CHAR + r"{0,200}>){0,200}>[ \t]*)?"
    r"(?:(?:[?!]|\s*)\(|(?(closure_ok)[ \t]*\{|(?!)))"
)

# Scala calls: `@Name(` is an annotation (C1); bracket type arguments `f[A, B](...)` sit between
# the name and `(`; and `new pkg.Type[T]` without `(` is a constructor call (C3).
# #3641: a method whose argument is a block needs no `(` (`xs.foreach { .. }`, `x.map[T] { case .. }`): the name
# follows a receiver dot (or, #10126, has none) and the `{` follows on its line. `match`, `type`, `this` and `super`
# are keywords there;
# dotted TYPE names before a template body are blanked by scala's `_calls_out_rewrite`.
_SCALA_TYPE_ARGS = r"\[(?:[^\[\]\n()]|\[[^\[\]\n()]{0,80}\]|\([^()\n]{0,80}\)){1,160}\]"
_SCALA_NEW_PREFIX = r"\bnew[ \t]+(?:[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}\.){0,4}"
# #10126: a receiver-less block argument (`synchronized { .. }`, `intercept[E] { .. }`). Keywords are excluded
# here; scala's `_calls_out_rewrite` blanks a name whose position is not an expression (a declaration, a type, infix).
_SCALA_NOT_BARE = (
    "abstract|case|catch|class|def|derives|do|else|enum|export|extends|extension|false|final|finally|for|forSome|given|if|"
    "implicit|import|lazy|match|new|null|object|override|package|private|protected|return|sealed|super|then|this|throw|"
    "trait|true|try|type|using|val|var|while|with|yield"
)
CALLS_OUT_SCALA = re.compile(
    r"(?=(?:" + _SCALA_NEW_PREFIX + r")?(?<!@)\b([" + ID_START + r"][" + ID_CONTINUE + r"]*))"
    r"(?:"
    + _SCALA_NEW_PREFIX
    + r"["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"]{0,63}(?:"
    + _SCALA_TYPE_ARGS
    + r")?(?![ \t]*\()"
    r"|(?<!@)\b[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:" + _SCALA_TYPE_ARGS + r")?\s*\("
    r"|(?<=\.)(?!(?:match|type|this|super)\b)[" + ID_START + r"][" + ID_CONTINUE + r"]*"
    r"(?:" + _SCALA_TYPE_ARGS + r")?[ \t]*\{"
    r"|(?<![.@$`'#\w])(?!(?:" + _SCALA_NOT_BARE + r")\b)[" + ID_START + r"][" + ID_CONTINUE + r"]*"
    r"(?:" + _SCALA_TYPE_ARGS + r")?[ \t]*\{"
    r")"
)

# #11127: Scala's named infix call (`this plus 1`, `xs map f`), Kotlin's reading above with Scala's words: a name
# between two operands on one line of the literal-shielded text. Left out: a symbolic operator (`a ++ b`), a postfix
# call, an operand on another line, a case pattern, a type after `:`, and a line with an XML closing tag.
_SCALA_VALUE_WORDS = frozenset({"false", "null", "super", "this", "true"})
_SCALA_HARD_WORDS = frozenset(_SCALA_NOT_BARE.split("|")) | {"throw"}
# soft keywords and modifiers: never the infix name, though each may be an operand
_SCALA_NOT_INFIX_NAMES = _SCALA_HARD_WORDS | {
    "as",
    "end",
    "infix",
    "inline",
    "macro",
    "opaque",
    "open",
    "transparent",
    "_",
}
_SCALA_NOT_RIGHT_WORDS = _SCALA_HARD_WORDS - _SCALA_VALUE_WORDS - {"if", "new"}


def _scala_closes_header(text: str, end: int) -> bool:
    """True when the `)` or `}` before `end` closes an `if` / `while` / `for` header, so a statement starts here."""
    depth = 0
    for at in range(end - 1, max(-1, end - 257), -1):
        if text[at] in ")}":
            depth += 1
        elif text[at] in "({":
            depth -= 1
            if not depth:
                words = text[max(0, at - 8) : at].split()
                return bool(words) and words[-1] in ("if", "while", "for")
    return False


def scala_infix_calls(text: str) -> list[_InfixMatch]:
    """The named infix calls of a literal-shielded Scala unit, in text order."""
    found: list[_InfixMatch] = []
    names: set[int] = set()  # where the accepted infix names start: the word after one is its operand
    chain_from = -1  # where the last accepted call's right operand starts
    for m in _KOTLIN_INFIX.finditer(text):
        if m.group(1) in _SCALA_NOT_INFIX_NAMES:
            continue
        right = _KOTLIN_INFIX_RIGHT.match(text, m.end())
        if not right or right.group(1) in _SCALA_NOT_RIGHT_WORDS:
            continue
        end = m.start(1)
        while end and text[end - 1] in " \t":
            end -= 1
        if not end:
            continue
        last = text[end - 1]
        start = end - 1
        if last.isalnum() or last == "_":
            while start and end - start < 128 and (text[start - 1].isalnum() or text[start - 1] == "_"):
                start -= 1
            word = text[start:end]
            if word in _SCALA_HARD_WORDS - _SCALA_VALUE_WORDS or (start and text[start - 1] == "@"):
                continue
            if start in names:
                continue  # `a f b g c`: `b` is an operand
            before = text[max(0, start - 8) : start].rstrip(" \t")
            if before.endswith(":") and not before.endswith("::"):
                continue  # `def f: A Or B` names a type
        elif last not in ')]}"' or (last in ")}" and _scala_closes_header(text, end)):
            continue
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", m.end())
        head = text[line_start : m.start(1)]
        case_at = head.rfind("case ")
        if case_at >= 0 and "=>" not in head[case_at:] and " if " not in head[case_at:]:
            continue  # `case x Cons y =>` is a pattern; a guard (`if a f b`) is not
        if "</" in text[line_start : line_end if line_end >= 0 else len(text)]:
            continue  # XML literal text is prose
        names.add(m.start(1))
        # `a f b g c` is `(a f b).g(c)`: `g`'s receiver is the first call's result, never `b`. An operand end of 0
        # gives the detector no receiver text, so the qualifier is an expression
        between = text[chain_from : m.start(1)] if chain_from >= line_start else "\n"
        chained = not any(c in between for c in "\n;{=,") and between.count("(") == between.count(")")
        chain_from = m.end()
        found.append(_InfixMatch(m, 0 if chained else end))
    return found


# PHP calls: C-style `name(` plus paren-less constructor calls `new Foo` / `new \Ns\Foo`
# (excluding anonymous `new class { ... }`). Bare `match(...)` (PHP 8.0 match expression) is
# excluded while `$obj->match(...)` / `Cls::match(...)` method calls stay captured. Group 1 is
# the callee, so detector.py treats it like CALLS_OUT_C_STYLE (qualifier capture, C5 header drop,
# `_php_new_self`).
_PHP_NEW_PREFIX = r"\bnew[ \t]+\\?(?:[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}\\){0,8}(?!class\b)"
CALLS_OUT_PHP = re.compile(
    r"(?=(?:" + _PHP_NEW_PREFIX + r")?\b([" + ID_START + r"][" + ID_CONTINUE + r"]*))"
    r"(?:" + _PHP_NEW_PREFIX + r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,63}(?![ \t]*\()"
    r"|\b(?!(?<!->)(?<!::)match\s*\()[" + ID_START + r"][" + ID_CONTINUE + r"]*\s*\("
    r")"
)

# #10126: F# applies a function without parentheses. Beside `name(` this reads: the right operand of `|>` / `||>` /
# `|||>`; the head of an expression before `<|`; a function WITH an argument after a bang keyword; and plain
# juxtaposition (`f a b`), where `f` starts an expression and an argument follows it on the same line. Group 1 is the
# last segment of the callee, so detector.py treats it like CALLS_OUT_C_STYLE. Every repetition is bounded.
_FS_NAME = rf"(?!_(?![{ID_CONTINUE}']))[{ID_START}][{ID_CONTINUE}']{{0,127}}"
_FS_QUAL = rf"(?:{_FS_NAME}\.){{0,8}}"
_FS_END = rf"(?![{ID_CONTINUE}'.])"
_FS_OP = r"!$%&*+\-./<=>?@^|~:"
_FS_PIPE = rf"(?<![{_FS_OP}])\|{{1,3}}>(?![{_FS_OP}])[ \t]*(?:\r?\n[ \t]*)?"
_FS_BANG = (
    rf"(?<![{ID_CONTINUE}'])(?:(?:do|return|yield|match)![ \t]+"
    r"|(?:let|use|and)![ \t]+[^=\n]{1,100}=[ \t]*(?:\r?\n[ \t]*)?)"
)
# Where an expression starts: the line, `=` (not `<=` / `>=`), `(`, `[`, `;`, `->`, `then`, `else`.
_FS_HEAD = r"(?:^|(?<=(?<![<>!])=)|(?<=[(\[;])|(?<=->)|(?<=\bthen)|(?<=\belse))[ \t]*"
# An argument, not the keyword that closes the expression. `{` is left out: `return! task { .. }` is a builder.
_FS_ARGUMENT = rf"""(?!(?:with|then|else|in|do|when|and|or)(?![{ID_CONTINUE}']))[{ID_CONTINUE}"'(\[@$]"""
# Juxtaposition. Word operators and `of` / `to` follow a value, so they are never its argument.
_FS_INFIX_WORD = rf"(?:as|of|to|downto|mod|land|lor|lxor|lsl|lsr|asr)(?![{ID_CONTINUE}'])"
_FS_LITERAL = r"""["(\[0-9]|'[^'\n]{1,6}'|[$@]{1,2}["]"""
# `@` and `$` are operators unless they open a string.
_FS_ANY_ARGUMENT = rf"""(?!{_FS_INFIX_WORD}|[$@](?![$@]?"))(?={_FS_ARGUMENT})"""
# A type (`int -> string list`) and a match arm without its bar (`Some x ->`) look like applications.
_FS_NOT_TYPE_OR_PATTERN = (
    rf"(?!(?:int|int64|string|bool|unit|obj|float|byte|char|decimal|exn|[{CAPITAL}][{ID_CONTINUE}']{{0,127}})"
    rf"[ \t]+(?:list|option|seq|array|voption|ref)(?![{ID_CONTINUE}'(.]))"
    rf"(?![{CAPITAL}][{ID_CONTINUE}']{{0,127}}[ \t]+[{SMALL}][{ID_CONTINUE}']{{0,127}}[ \t]*->)"
)
_FS_CALLEE = rf"{_FS_QUAL}{_FS_NOT_TYPE_OR_PATTERN}{_FS_NAME}{_FS_END}[ \t]+"
# After `(`, `[` or `;` a capitalised name with a bare identifier is a pattern (`(Some x)`): it needs a literal.
_FS_JUXTAPOSED = (
    rf"(?:^|(?<=(?<![<>!])=)|(?<=->)|(?<=\bthen)|(?<=\belse))[ \t]*{_FS_CALLEE}{_FS_ANY_ARGUMENT}"
    rf"|(?<=[(\[;])[ \t]*(?:{_FS_QUAL}(?=[{SMALL}]){_FS_CALLEE}{_FS_ANY_ARGUMENT}|{_FS_CALLEE}(?={_FS_LITERAL}))"
)
CALLS_OUT_FSHARP = re.compile(
    rf"(?=(?:{_FS_PIPE}|{_FS_BANG}|{_FS_HEAD})?{_FS_QUAL}({_FS_NAME}))"
    rf"(?:{_FS_PIPE}{_FS_QUAL}{_FS_NAME}{_FS_END}"
    rf"|{_FS_BANG}{_FS_QUAL}{_FS_NAME}{_FS_END}[ \t]+(?={_FS_ARGUMENT})"
    rf"|{_FS_HEAD}{_FS_QUAL}{_FS_NAME}{_FS_END}[ \t]*<\|{{1,3}}(?![{_FS_OP}])"
    rf"|\b[{ID_START}][{ID_CONTINUE}]*\s*\("
    rf"|{_FS_JUXTAPOSED})",
    re.M,
)

# #10702: OCaml applies a function by juxtaposition (`f x`, `M.f ~l:x`), through `|>` and through `@@`. A callee is a
# lowercase value name behind an optional module path (a capitalised name is a constructor: `Some x`); group 1 is its
# last segment, so detector.py treats it like CALLS_OUT_C_STYLE. A head is where an expression starts: the line, `=`,
# `(`, `[`, `;`, `,`, `->`, `<-`, `@@`, or a keyword that opens one. Every repetition is bounded. The first argument may
# sit on the next line, indented (`Util.helper\n    1`).
_ML_KEYWORDS = (
    "and|as|assert|begin|class|constraint|do|done|downto|else|end|exception|external|for|fun|function|functor|if"
    "|in|include|inherit|initializer|lazy|let|match|method|module|mutable|new|nonrec|object|of|open|or|private|rec"
    "|sig|struct|then|to|try|type|val|virtual|when|while|with|mod|land|lor|lxor|lsl|lsr|asr"
)
_ML_NAME = rf"(?!(?:{_ML_KEYWORDS})(?![{ID_CONTINUE}']))(?!_(?![{ID_CONTINUE}']))[{SMALL}][{ID_CONTINUE}']{{0,127}}"
_ML_QUAL = rf"(?:[{CAPITAL}][{ID_CONTINUE}']{{0,127}}\.){{0,8}}"
_ML_END = rf"(?![{ID_CONTINUE}'.])"
_ML_OP = r"!$%&*+\-./<=>?@^|~:"
_ML_PIPE = rf"(?<![{_ML_OP}])\|>(?![{_ML_OP}])[ \t]*"
_ML_HEAD = (
    r"(?:(?:^|(?<=[(\[;,])|(?<=->)|(?<=<-)|(?<=@@)|(?<=(?<![<>!])=))[ \t]*"
    r"|(?:(?<=\bin)|(?<=\bthen)|(?<=\belse)|(?<=\bbegin)|(?<=\bdo))[ \t]+)"
)
_ML_NOT_ARG = (
    r"(?!(?:with|then|else|in|do|done|to|downto|and|or|of|as|mod|land|lor|lxor|lsl|lsr|asr|when|end|if|match|let"
    r"|fun|function|try)(?![\w']))"
)
_ML_ARGUMENT = rf"""{_ML_NOT_ARG}(?:[{ID_CONTINUE}"'(~?`{{]|\[(?![@%])|!(?!=))"""
# A type (`int list`) after `=` or `->` looks like an application.
_ML_NOT_TYPE = rf"(?![{ID_CONTINUE}']+[ \t]+(?:list|option|array|ref|seq|lazy_t)(?![{ID_CONTINUE}'.]))"
CALLS_OUT_OCAML = re.compile(
    rf"(?=(?:{_ML_PIPE}|{_ML_HEAD})?{_ML_QUAL}({_ML_NAME}))"
    rf"(?:{_ML_PIPE}{_ML_QUAL}{_ML_NAME}{_ML_END}"
    rf"|{_ML_HEAD}{_ML_QUAL}{_ML_NOT_TYPE}{_ML_NAME}{_ML_END}[ \t]*@@(?![{_ML_OP}])"
    rf"|{_ML_HEAD}{_ML_QUAL}{_ML_NOT_TYPE}{_ML_NAME}{_ML_END}(?:[ \t]+|[ \t]*\r?\n[ \t]{{1,80}})(?={_ML_ARGUMENT}))",
    re.M,
)

# #10704: Nim calls with `f(x)` and, without parentheses, as a command call `f x, y` / `m.f x` (an identifier, number,
# string or char literal on the same line, after blanks). A reserved word is never a callee, and a word operator
# (`and`, `in`, `of`, `as` ...) after a name is no argument, so `for i in xs`, `x and y`, `import util` and
# `of Foo` draw nothing. The name must not follow a `'`, which would read `a'b` as a call.
_NIM_RESERVED = (
    "addr|and|as|asm|bind|block|break|case|cast|concept|const|continue|converter|defer|discard|distinct|div|do|elif"
    "|else|end|enum|except|export|finally|for|from|func|if|import|in|include|interface|is|isnot|iterator|let|macro"
    "|method|mixin|mod|nil|not|notin|object|of|or|out|proc|ptr|raise|ref|return|shl|shr|static|template|try|tuple"
    "|type|using|var|when|while|xor|yield"
)
CALLS_OUT_NIM = re.compile(
    rf"(?<![{ID_CONTINUE}'])(?!(?:{_NIM_RESERVED})(?![{ID_CONTINUE}]))([{ID_START}][{ID_CONTINUE}]*)"
    rf"(?:[ \t]*\(|[ \t]+(?=(?!(?:{_NIM_RESERVED})(?![{ID_CONTINUE}]))[{ID_START}0-9\"'@]))"
)

# #10705: R calls `name(` and `pkg::name(`. A name behind `$` or `@` is a member (`x$f(`), and a language
# keyword before `(` (`function(`, `if (`) is syntax; group 1 is the callee, as in CALLS_OUT_C_STYLE.
CALLS_OUT_R = re.compile(
    rf"(?<![{ID_CONTINUE}.$@])(?!(?:function|if|for|while|repeat|switch|return|else|in)[ \t]*\()"
    rf"((?:[{ID_START}]|\.(?![0-9]))[{ID_CONTINUE}.]{{0,127}})[ \t]*\("
)

# The invocation patterns detector.py treats as the C-style family: group 1 is
# the callee, the receiver chain before it is its qualifier (#3329), and a
# capture on a nested `func_start` header is a declaration (#3360).
QUALIFIED_CALLS_OUT_PATTERNS = (
    CALLS_OUT_C_STYLE,
    CALLS_OUT_C_STYLE_NO_ANNOTATION,
    CALLS_OUT_C_STYLE_GENERIC,
    CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,
    CALLS_OUT_TYPESCRIPT,
    CALLS_OUT_JAVASCRIPT,
    CALLS_OUT_DART,
    CALLS_OUT_KOTLIN,
    CALLS_OUT_SWIFT,
    CALLS_OUT_SCALA,
    CALLS_OUT_RUBY,
    CALLS_OUT_PERL,
    CALLS_OUT_PHP,
    CALLS_OUT_RUST,
    CALLS_OUT_GO,
    CALLS_OUT_PYTHON,
    CALLS_OUT_LUA,
    CALLS_OUT_NIM,
    CALLS_OUT_FSHARP,
    CALLS_OUT_OCAML,
    CALLS_OUT_R,
)

# Unsupported / AST-Required (Shell, Markup, Data, Config)
# Mapped to None to officially declare intentional blindness rather than extracting garbage.
CALLS_OUT_UNSUPPORTED = None

# Verb-invocation family (FORTRAN, PL/I, REXX, DB2 SQL, assembly): `CALL name`.
# Deliberately NOT cobol's paradigm: PERFORM is cobol-only, and `GO\s+TO` would
# capture numeric statement labels (FORTRAN `GO TO 100`), so cobol keeps its
# language-local rule. Charset admits `$#@` (mainframe identifiers) and `-`.
# #3520: the FIRST character may be any Unicode letter or a national character too
# (`[^\W\d]` = a letter or `_`): navikt/DSF writes `CALL ÅPNE_DATABASE`, which an
# ASCII-only first character skipped entirely.
CALLS_OUT_CALL_VERB = re.compile(r"(?i)\bCALL\s+['\"]?((?:[^\W\d]|[$#@])[\w$#@-]*)")

# Lisp family (scheme): the callee is the first symbol after an open paren.
# Charset includes lisp identifier punctuation (probe-branch, null?, set!).
# #3814: the letters and digits are UAX #31's (`probe-नाम`), the punctuation stays.
# #5640: `/ . : ~ $ % & ^` too, the set scheme's func_start already names with (`bytevector-copy/range` was read
# as the call `bytevector-copy`).
# #10128: `@` is a subsequent too (R7RS 7.1.1): `literal@?` was read as the call `literal`.
CALLS_OUT_LISP_FAMILY = re.compile(r"\(\s*([" + ID_START + r"][" + ID_CONTINUE + r"!?*<>=+/.:~$%&^@-]*)")

# Command-position family (tcl, powershell, livecode): the callee is the first
# word on a statement line. Charset covers tcl `ns::proc` interior colons and
# PS `Verb-Noun`; a leading-`::` fully-qualified tcl call is a known recall gap
# (the first character must be a letter/underscore for precision).
# Consumers MUST pair this with a `calls_out_ignore` set of the language's
# statement keywords, since those also appear in command position.
# #3814: UAX #31 letters, digits and marks (`Get-नाम`). The trailing `\b` became what it meant
# here -- the name ends on a name character and no name character follows -- in the same class,
# so a name is never cut after a combining mark.
CALLS_OUT_COMMAND_POSITION = re.compile(
    r"(?m)^[ \t]*([" + ID_START + r"][" + ID_CONTINUE + r":-]*)(?<=[" + ID_CONTINUE + r"])(?![" + ID_CONTINUE + r"])"
)

# #4171: dead_code in a `;`-terminated C-family language -- a commented-out STATEMENT, not only a keyword-led line:
# a call, an assignment, or a declaration, ending in `;` (prose rarely does). A capitalised type needs an
# initializer (`// Load data;` stays prose); a primitive or inferred type may stand alone (`// int x;`).
# Each alternative is bounded by the line (no `\n`), so the pattern stays linear. Placed after a comment marker.
COMMENTED_STATEMENT = (
    r"(?:[A-Za-z_$][\w$]*(?:(?:\.|->|::)[A-Za-z_$][\w$]*)*\([^\n;]*\)"
    r"|[A-Za-z_$][\w$]*(?:(?:\.|->)[A-Za-z_$][\w$]*|\[[^\n\]]*\])*[ \t]*[-+*/%&|^]?=(?!=)[^\n;]+"
    r"|[A-Z][\w$]*(?:<[^\n>;]*>)?(?:\[\])*[ \t]+[a-z_$][\w$]*[ \t]*=(?!=)[^\n;]+"
    r"|(?:int|long|short|byte|char|boolean|bool|float|double|var|let|const|auto|string|unsigned)"
    r"(?:\[\])*[ \t]+[a-z_$][\w$]*[ \t]*(?:=(?!=)[^\n;]+)?"
    r")[ \t]*;"
)
COMMENTED_STATEMENT_C_FAMILY = r"(?<![/*])(?://|/\*)[ \t]*" + COMMENTED_STATEMENT  # (not a `///` doc line)


# #7207: a comment led by a statement keyword is commented-out code only when the rest of the line has a statement's
# shape: it ends in `;` `{` `}` or a `(...)` group (an optional `*/` after it), or it holds an assignment
# (`x = 1`, `x += 1`, `x := 1`). `// return value is ignored` and `// if the user cancels, we retry` are prose.
# Every alternative is bounded by the line and by 400 chars, so the pattern stays linear. Placed after a comment marker.
_KEYWORD_STATEMENT_SHAPE = (
    r"(?=[^\n]{0,400}[;{}][ \t]*(?:\*/[ \t]*)?(?m:$)"
    r"|[^\n(]{0,400}\([^\n]{0,400}\)[ \t]*(?:\*/[ \t]*)?(?m:$)"
    r"|[^\n]{0,400}?[\w\]][ \t]*(?:[-+*/%&|^:])?=(?![=>])[ \t]*[^\s=])"
)


# Statement shape for `return` in a language whose statements always end in `;`: the line ends in `;`
# (`/* return x; */`), or the keyword directly returns a call (`// return foo(x)`, #7207). Prose such as
# `/* return the position after %time{} */` (it ends in `{}`, which the general shape accepts) is neither.
_SEMICOLON_END = (
    r"(?=[^\n]{0,400};[ \t]*(?:\*/[ \t]*)?(?m:$)"
    r"|[ \t]+[A-Za-z_$][\w$.>-]{0,100}\([^\n]{0,400}\)[ \t]*;?[ \t]*(?:\*/[ \t]*)?(?m:$))"
)


def commented_keyword_statement(
    keywords: str,
    block: bool = True,
    marker: str | None = None,
    extra: str = "",
    paren_keywords: str = "",
    semicolon_keywords: str = "",
) -> str:
    """Pattern source: a comment marker, one of `keywords`, then a statement-shaped rest of the line.

    `marker` replaces the default `//` / `/*` (a regex, e.g. `#` or `--`); `extra` is one more shape alternative
    (a lookahead branch, anchored at the text after the keyword) for a language whose statements end in neither
    `;{}` nor `(...)` nor an assignment (Python's trailing `:`, a shell command's quoted argument).

    Two stricter keyword classes, for languages whose grammar allows them (comment-extraction Wave A: on curl,
    39 of 48 `dead_code` hits were prose such as `/* for offsetof() */` and `/* if a request ... (on a file) */`):
    `paren_keywords` must be followed directly by `(` (`if (`, `while(`), which holds where a control keyword's
    condition is always parenthesised; `semicolon_keywords` must end the line in `;`, which holds where every
    statement does. A keyword listed in either is matched only in that stricter form.
    """
    shape = _KEYWORD_STATEMENT_SHAPE[:-1] + "|" + extra + ")" if extra else _KEYWORD_STATEMENT_SHAPE
    if marker is None:
        marker = r"(?<![/*])" + (r"(?://|/\*)" if block else "//")
    arms = [r"(?:" + keywords + r")\b" + shape]
    if paren_keywords:
        arms.append(r"(?:" + paren_keywords + r")[ \t]*(?=\()" + shape)
    if semicolon_keywords:
        arms.append(r"(?:" + semicolon_keywords + r")\b" + _SEMICOLON_END)
    return marker + r"[ \t]*(?:" + "|".join(arms) + r")"


# ------------------------------------------------------------------------------
# #5461: C/C++ function-defining macros (`CCMD(map) {`, `DEFINE_ACTION_FUNCTION(AActor, A_Look) {`,
# `TEST(Suite, Name) {`, odamex `FUNC(LS_Door_Open) {`). Pattern SOURCE (an alternative of `func_start`; the macro's name lands in group 2 and the detector's `lastindex` read
# picks it up). Name rule: the only argument; of several, the second (`Class, name` /
# `Type, name` / `Suite, Name`), except the `C_MACRO_FIRST_ARG_NAMES` macros, which name the first. Anchors: an ALL-CAPS macro of 3+ chars at column 0 whose
# argument list holds plain identifiers (no nested call, no operators) and is followed by `{`.
# Column 0, not "after indentation": an indented `MACRO(x) {` sits inside a body, where it is a
# statement macro (godot `OPCODE(OPCODE_JUMP) {` = `case`, `OPCODE_WHILE(true) {` = `while`).
# Excluded: control-flow shouts, `BEGIN`/`END`, and class-like macros (`DE_PIMPL`, `*NAMESPACE*`) and `*MODULE` binders (`NB_MODULE(name, m)`: `m` is a variable).
# The `#define` lookup (odamex FUNC) lives in `detector._slice_by_braces`: a macro whose in-file define is not a signature is dropped.
# ------------------------------------------------------------------------------
# The identifier is not always the second argument. These macros name the FIRST (`DEFINE_PROPERTY(name, Type, Class)`,
# `DEFINE_MAP_OPTION(name, true)`): the exact names only, so `DEFINE_CLASS_PROPERTY_PREFIX(prefix, name, Type, Class)`
# and `DEFINE_PROPERTYKEY` keep the general rule (`;`-terminated, so the latter never reaches the `{`).
# `DEFINE_CLASS_PROPERTY*` is exempt from the class-like exclusion below: it defines a property, not a class.
C_MACRO_FIRST_ARG_NAMES = r"DEFINE_(?:(?:CLASS|INFO)_)?PROPERTY|DEFINE_MAP_OPTION"


def _c_macro_func_start(name_open: str) -> str:
    return (
        r"^(?!(?!DEFINE_CLASS_PROPERTY)[A-Z0-9_]{0,40}(?:PIMPL|NAMESPACE|CLASS|STRUCT|ENUM|TEMPLATE|UNION|MODULE)|"
        r"(?:IF|FOR|WHILE|SWITCH|ELSE|DO|BEGIN|END|ASSERT|CASE|RETURN)\b)"
        rf"(?:(?:{C_MACRO_FIRST_ARG_NAMES})[ \t]*\([ \t]*"
        rf"|(?!(?:{C_MACRO_FIRST_ARG_NAMES})[ \t]*\()[A-Z][A-Z0-9_]{{2,}}[ \t]*\([ \t]*"
        rf"(?:[{ID_START}][{ID_CONTINUE}]{{0,60}}[ \t]*,[ \t]*)?)"
        rf"{name_open}[{ID_START}][{ID_CONTINUE}]{{0,100}})[ \t]*"
        r"(?:,[^()\n;{}]{0,200})?\)[ \t\n]{0,200}\{"
    )


# The capturing form is the SECOND alternative of `func_start` (so the generic branch keeps group 1); `_GUARD` is
# the same shape without a group, for a rule whose generic branch would otherwise name the macro itself (C++).
C_MACRO_FUNC_START_SOURCE = _c_macro_func_start("(")
C_MACRO_FUNC_START_GUARD = _c_macro_func_start("(?:")

# Rust raw string r"..." / r#"..."# / br"..." / cr#"..."# (any hash count): no escapes, so a `"` or `\` inside is text
# and a `//` or `{` inside is not code. Try it before the plain string alternative, or the wrong quotes pair up and the
# braces inside leak into the slicer (#10128, #10791). Shared by the Prism and the detector's two literal shields.
RUST_RAW_STRING_PATTERN = r'(?<![\w#])[bc]?r(?P<hashes>#*)"(?:(?!"(?P=hashes))(?s:.)){0,100000}"(?P=hashes)'
