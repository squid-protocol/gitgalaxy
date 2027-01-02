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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_RUBY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
    ruby_blank_lambda_params,
    ruby_blank_loop_do,
)
from .._tree_and_bytes import CHARSET_NAME, SETID_CALL

_NAME = r"[^\W\d][" + ID_CONTINUE + r"]*"
_PATH = _NAME + r"(?:::" + _NAME + r")*"
# #10123: the module `include` / `extend` names, as a constant. A generic argument list may follow
# (`include Enumerable(T)`); the lookahead refuses an expression that only starts with one (`include Foo.build`).
_CONSTANT = r"[A-Z][" + ID_CONTINUE + r"]{0,255}+"
_MIXIN = (
    r"(?:include|extend)(?:[ \t]++|[ \t]*+\([ \t]*+)"
    r"((?:::)?" + _CONSTANT + r"(?:::" + _CONSTANT + r"){0,15}+)(?![.\[:" + ID_CONTINUE + r"])"
)
# #10123: a generic receiver (`Box(Int32).new`, `Hash(String, Array(Int32)).new`, `A::Box(T)::new`) is a type, not a
# call to `Box` and not an expression: its argument list (one level of nesting, bounded) is blanked, so the
# receiver reads as the constant and the calls_out scan sees no `Box(`.
_GENERIC_RECEIVER = re.compile(
    r"(?<!["
    + ID_CONTINUE
    + r"])([A-Z]["
    + ID_CONTINUE
    + r"]{0,63})\(((?:[^()\n]|\([^()\n]{0,80}\)){1,160})\)(?=[ \t]*(?:\.|::))"
)


_TYPED_VARIABLE = re.compile(
    r"^([ \t]*[a-z_]["
    + ID_CONTINUE
    + r"]{0,80})(?:([ \t]+:[ \t]+[A-Z][^=\n]{0,120})(?==(?![=~>]))|(?=[ \t]+:[ \t]+[A-Z]))",
    re.M,
)


def _blank_type(m) -> str:
    """The declaration's name and blanks for its type when a value follows, blanks alone when none does."""
    return m.group(1) + " " * len(m.group(2)) if m.group(2) else " " * len(m.group(0))


def crystal_blank_generic_args(text: str) -> str:
    """Crystal's `_calls_out_rewrite` (#10123): same-length blanking of a generic receiver's `(...)` type arguments, the
    name moved to the end so it still touches the `.` or `::` after it."""
    # #12170: `limit : Int32 = 3` declares a typed variable; its name is no paren-less call. With a value only the type is
    # blanked, so `g : Greeter = Greeter.new` still reads as the binding `g = Greeter.new`.
    text = _TYPED_VARIABLE.sub(_blank_type, text)
    text = _GENERIC_RECEIVER.sub(lambda m: " " * (len(m.group(0)) - len(m.group(1))) + m.group(1), text)
    # #10123: `while a && b do`, the header's own `do`; `-> a, b {`, a lambda's parameter
    return ruby_blank_lambda_params(ruby_blank_loop_do(text))


# A method name: an identifier with an optional `=` / `?` / `!`, or an operator method (`def [](i)`, `def <=>(o)`).
_METHOD = r"(" + _NAME + r"[=!?]?|\[\]=?\??|<<|>>|<=>|===?|!=|=~|!~|<=?|>=?|\*\*|[+\-*/%&|^~!])"
_PARAMS = (
    r"\((?:(?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
    r"|\((?:[^()\'\"]|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|\([^()\n]*\))*\))*\)"
)
_MODS = r"(?:(?:private|protected)[ \t]+)?"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Crystal 1.x (macros, annotations, lib/fun C bindings, fibers and channels)",
        "last_updated": "2026-10-20",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [".cr"],
    "exact_matches": [],
    # `shard.yml` / `shard.lock` anchor a Crystal project (the shards package manager's manifest and lockfile).
    "discriminators": ["shard.yml", "shard.lock"],
    "shebangs": ["crystal"],
    # `#` line comments only (no `=begin` / `=end` block); `#{}` interpolation is shielded with the strings.
    "lexical_family": "line_exclusive",
    # `require "./x"` names a file beside the requiring one (ruby's #3553 shape).
    "imports_resolve_from_importer_dir": True,
    # `require "./d/*"` / `"./d/**"`: the compiler requires every `.cr` file the glob names (#10123).
    "imports_expand_globs": True,
    # #10123: a captured constant (`include Util::Helpers`) names util/helpers.cr, when that file declares it.
    "imports_name_modules_by_constant": True,
    # #10715: with no such file, `include N::M` names the one file declaring the full path `N::M`.
    "imports_name_modules_by_declaration": True,
    "calls_out_receiver_types": True,  # #10123: `g = Foo.new; g.hello`
    # #10123: a `require` / `include` inside literal text is no import. Read from the raw source: the comment
    # strip can cut a `#` inside a literal and leave it unclosed
    "imports_skip_literal_text": "crystal",
    "import_capture_raw": True,
    "rules": {
        # #10123: these families are exempt from the default string mask; a `def` or `class` written in a heredoc,
        # a string or a `%` literal declares nothing
        "_scope_filters": {
            "func_start": "outside_literals",
            "class_start": "outside_literals",
            "args": "outside_literals",
        },
        "calls_out": CALLS_OUT_RUBY,
        "_calls_out_rewrite": crystal_blank_generic_args,  # #10123: `Box(Int32).new` is a type, no call
        # Crystal keywords the shared ruby pattern's own keyword list lacks: never calls.
        "_calls_out_ignore": frozenset(
            {
                "elsif",
                "abstract",
                "annotation",
                "as",
                "enum",
                "fun",
                "lib",
                "macro",
                "private",
                "protected",
                "require",
                "select",
                "struct",
                "uninitialized",
                "with",
                "yield",
                "typeof",
                "sizeof",
                "instance_sizeof",
                "pointerof",
                "include",
                "extend",
                "getter",
                "setter",
                "property",
                "class_getter",
                "class_setter",
                "class_property",
                "raise",
                "super",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: decisions, `case` / `when` / `in`, loops and the `?:` ternary (a `foo?` method name is not one).
        "branch": re.compile(
            r"\b(?:if|unless|elsif|else|case|when|in|while|until|select)\b|(?<![" + ID_CONTINUE + r"])\?(?=[ \t])"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # args: group 1 is a `def` / `macro` parameter list (type restrictions and `Hash(K, V)` generics nest inside
        # it), group 2 block parameters (`do |a, b|`, `{ |x| }`), group 3 a proc literal's list (`->(x : Int32) { }`).
        "args": re.compile(
            r"\b(?:def|macro)[ \t]+(?:(?:" + _PATH + r"|self)\.)?" + _METHOD + r"[ \t]*(" + _PARAMS + r")"
            r"|\A(?![ \t]*\b(?:def|macro)\b)[\s\S]*?(?:\bdo[ \t]*\|([^|]*)\||\{[ \t]*\|([^|]*)\|)"
            r"|->[ \t]*(" + _PARAMS + r")"
        ),
        "structural_boundaries": re.compile(
            r"\b(?:class|struct|module|enum|lib|annotation|def|macro|fun|yield|return|next|break|require|include|extend"
            r"|alias|begin|abstract)\b"
        ),
        # func_start: a `def` or `macro` (optionally `private` / `protected`, `self.` or `Type.` qualified). An
        # `abstract def` has no body and does not start a unit; an indented `fun` inside a `lib` is a bodiless C declaration, not a unit.
        "func_start": re.compile(
            r"^[ \t]*"
            + _MODS
            + r"(?:def|macro)[ \t]+(?:(?:"
            + _PATH
            + r"|self)\.[ \t]*)?"
            + _METHOD
            + r"(?=[ \t\n(]|$)"
            # A COLUMN-0 `fun name(...) ... end` is a top-level C-callable body (#5623).
            r"|^fun[ \t]+" + _METHOD + r"(?=[ \t\n(]|$)",
            re.M,
        ),
        # class_start: class / struct / module / enum / lib / annotation, optionally `abstract` / `private`.
        # Group 1 is the (namespaced) name; a `class << self` is not a named declaration.
        "class_start": re.compile(
            r"^[ \t]*(?:(?:abstract|private)[ \t]+)*(?:class|struct|module|enum|lib|annotation)[ \t]+(?:::)?("
            + _PATH
            + r")",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(  # #12170: a `?` ends no word, so `is_a?` and `responds_to?` never matched before a `(`; `fetch(key, default)`
            # and `fetch(key) { .. }` name the value to use when the key is absent, as ruby's.
            r"&\.|\b(?:rescue|ensure|try)\b|\b(?:is_a|responds_to)\?|\.as\?"
            r"|\.fetch[ \t]*\((?:[^()\n]|\([^()\n]*\)){1,120}(?:,|\)[ \t]*(?:\{|do\b))"
        ),
        # safety_bypasses (Unsafe Constructs: nil assertions, unsafe_* escapes): a nilable asserted away, and the `unsafe_*` / `uninitialized` escapes.
        "safety_bypasses": re.compile(
            r"\bnot_nil!|\b(?:unsafe_as|unsafe_fetch|unsafe_chr|unsafe_shl|unsafe_shr|uninitialized)\b"
            # #12170: a pointer read as another type (ruling 2026-12-28), and a swallowed error, as ruby's (#12190).
            r"|\.as\([ \t]*(?:Pointer\(|[A-Z][\w:]{0,80}\*)|\brescue[ \t]+nil\b"
            r"|(?<![^\n])[ \t]*+rescue\b[^\n]{0,120}\n(?:[ \t]*\n){0,4}(?:[ \t]*nil[ \t]*\n)?[ \t]*end\b"
        ),
        "high_risk_execution": re.compile(
            r"\b(?:abort|exit|system|Process\.(?:run|exec|fork|kill|new))\b|(?<!\$)`[^`\n]+`|%x[\[({]"
            # #12170: the string mask drops a match that starts at the backtick, so this one starts before it.
            r"|(?:[=(,]|\b(?:return|if|unless|puts))[ \t]*`[^`\n]+`"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?:(?<=FileUtils\.)|(?<![\w.:@]))(?<!def )(?:rm_rf|rm_r)\b(?=[ \t]*\(|[ \t]+[\w\"@\[])|" + SETID_CALL
        ),
        "io": re.compile(
            # #12170: path arithmetic on a name, an in-memory buffer and an error class move no data, and a console write is
            # debug_prints' (ruling 2026-12-27).
            r"\b(?:File(?!\.(?:join|basename|dirname|extname|expand_path|match\?)|::\w{0,40}Error)|Dir|IO(?!::(?:Memory|\w{0,40}Error))"
            r"|FileUtils|Socket|TCPSocket|TCPServer|UDPSocket|UNIXSocket|HTTP::(?:Client|Server)|STDIN|DB)\b"
            # Reads and writes on an open file, a datagram sent, a query run.
            r"|\.(?:read|write|read_fully|read_line|gets_to_end|write_bytes|read_bytes)[ \t]*\("
            r"|\b\w{0,40}(?:sock|socket)\.(?:send|receive)\b|\b(?:db|conn|connection|tx|database)\.(?:query|query_all|query_one\??"
            r"|query_each|exec|scalar)\b"
        ),
        # api: a column-0 `fun` (a C-callable export) and the web frameworks' route macros.
        "api": re.compile(r"^fun[ \t]+[a-z_]|^[ \t]*(?:get|post|put|patch|delete)[ \t]+[\"']", re.M),
        "state_mutation": re.compile(
            # #11125: an assignment starts a statement, a condition (`if x = v`, `&& (x = v)`) or a
            # brace block; its target is a name, a list of names, or a member / item (a constant's too).
            r"(?:(?:^|;|\b(?:if|elsif|unless|while|until|case)\b)(?:[ \t]*\()?|(?:&&|\|\||\?)[ \t]*\(|\{[ \t]*\|[^|\n]{0,60}\|)"
            r"[ \t]*(?:@{0,2}[a-z_]["
            + ID_CONTINUE
            + r"]*|[A-Z]["
            + ID_CONTINUE
            + r"]*(?=[.\[]))(?:\.@{0,2}["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{0,80}\]|[ \t]*,[ \t]*[a-z_]["
            + ID_CONTINUE
            + r"]*)*[ \t]+(?:&[-+*]|[-+*/|&^]|\|\||&&|<<|>>)?=(?![=~>])"
            r"|@@?[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*(?:&[-+*]|\+|-|\*|/|\|\||&&)?=(?![=~>])"
            r"|\.(?:push|pop|shift|unshift|delete|delete_at|delete_if|clear|concat|insert|replace|add|<<)\b(?![?!])"
            r"|[ \t]<<[ \t]"
            r"|\b(?:map!|select!|reject!|sort!|sort_by!|uniq!|compact!|flatten!|reverse!|shuffle!|rotate!|reject!)",
            re.M,
        ),
        # #7207: a statement's shape (`(...)`, an assignment, a bare `def name` / `class Name [< Base]`, a comparison or
        # method call after `if|unless|while`, a quoted or dotted `puts` argument), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|class|struct|module|if|unless|while|puts|p",
                marker=r"#",
                extra=r"(?<=def)[ \t]+[\w.?!]+[ \t]*(?m:$)"
                r"|(?:(?<=class)|(?<=struct)|(?<=module))[ \t]+[A-Z]\w*(?:::\w+)*(?:[ \t]*<[ \t]*[A-Z][\w:(),]*)?[ \t]*(?m:$)"
                r"|(?:(?<=if)|(?<=unless)|(?<=while))[ \t]+[^\n]{0,300}?(?:[<>]|==|!=|&&|\|\||\w\.\w+\?)"
                r"|(?:(?<=puts)|(?<=p))[ \t]+(?:[\"'@:]|\w+\.\w)",
            ),
            re.M,
        ),
        # doc: Crystal's `crystal doc` markdown comment conventions (a fenced `crystal` example, a section label).
        "doc": re.compile(
            r"^[ \t]*#[ \t]*(?:```crystal|(?:Returns|Raises|Yields|Params|Example|Examples)[ \t]*:)", re.M
        ),
        "test": re.compile(
            r"\b(?:describe|context)[ \t(]+(?:[\"']|[A-Z])"
            r"|\bit[ \t(]+[\"']"
            r"|\.should(?:_not)?\b"
            r"|\bexpect_raises\b"
            r"|\b(?:before|after)_(?:each|all)\b"
            r"|\brequire[ \t]+\"spec\""
            # #12170: a stubbed request (test doubles, ruling 2026-12-28).
            r"|\bWebMock\.stub\b"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(  # #12170: starting, scheduling or awaiting work. A channel's construction, send and receive are no site (ruling
            # 2026-12-26), `Mutex` and `Atomic` are sync_locks'; `select` is one, as is waiting with no limit (ruling 2026-12-11).
            r"(?<!def )(?<!self\.)(?<!Process\.)\bspawn\b(?![ \t]*[=:,.)])|\b(?:Fiber|Thread)\.(?:new|yield)\b|\bFiber::ExecutionContext\b"
            r"|\bfuture[ \t]*(?:\{|do\b)|\blazy[ \t]*(?:\{|do\b)|^[ \t]*(?:\w{1,40}[ \t]*=[ \t]*)?select[ \t]*$"
            r"|(?:[tT]hread|[wW]orker)\w{0,20}\.join\b|(?:\bwg|[wW]ait_?[gG]roup)\w{0,20}\.wait\b|\bTasker\.(?:in|at|every|cron)\b",
            re.M,
        ),
        "ui_framework": re.compile(r"\b(?:Gtk|Gdk|Glimmer|Crystal::UI|ECR\.embed|embed_ecr)\b"),
        "closures": re.compile(r"\bdo\b|\{[ \t]*\|[^|\n]*\||->[ \t]*(?:\([^)\n]*\)[ \t]*)?\{|&\.[a-z_]"),
        "globals": re.compile(r"\b(?:ENV|ARGV|ARGF|PROGRAM_NAME|STDIN|STDOUT|STDERR)\b|\$[~?]"),
        # decorators: annotations, `@[Link("c")]`, `@[Flags]`.
        "decorators": re.compile(r"@\[[A-Z][^\]\n]{0,200}\]"),
        "generics": re.compile(
            r"\b(?:Array|Hash|Set|Slice|StaticArray|Pointer|Tuple|NamedTuple|Channel|Deque|Range|Proc|Enumerable|Iterator"
            r"|Indexable|Comparable)\((?:[^()\n]|\([^()\n]*\)){1,100}\)"
            r"|\b(?:class|struct|module)[ \t]+[A-Z][\w:]*\([A-Z]\w*(?:,[ \t]*[A-Z]\w*)*\)"
        ),
        "comprehensions": re.compile(
            r"\.(?:map|select|reject|reduce|inject|flat_map|each_with_object|partition|group_by|sum|compact_map)\b"
            r"(?:[ \t]*\{|\s*do|\()"
        ),
        # #12170: min and max are utilities (ruling 2026-12-28); num.cr is the array library.
        "scientific": re.compile(
            r"\bMath\b(?!\.(?:min|max)\b)|\b(?:Complex|BigDecimal|BigInt|BigFloat|BigRational|Random)\b"
            r"|\bTensor(?:\(|\.)|\brequire[ \t]+\"(?:complex|big|num)\""
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto): macro expansion
        # (`{% %}` / `{{ }}`), the hook macros and `@type` introspection.
        "reflection_metaprogramming": re.compile(
            r"\{%|\{\{|\b(?:method_missing|macro_missing|inherited|included|extended|finished|forward_missing_to)\b"
            # #12170: `x.class` asks an object for its class at run time; `typeof` is a type the compiler reads.
            r"|@type\b|\.(?:instance_vars|annotation|methods)\b|responds_to\?"
            r"|(?<![\w.:@])@?[a-z_]\w{0,60}(?:\.[a-z_]\w{0,60}){0,4}\.class\b"
        ),
        "import": re.compile(r"^[ \t]*require[ \t]+\"", re.M),
        # Group 1: a `require` path. Group 2: a mixed-in module. One leading anchor serves both.
        "_dependency_capture": re.compile(r"^[ \t]*(?:require[ \t]+\"([^\"\n]+)\"|" + _MIXIN + r")", re.M),
        "ownership": re.compile(
            r"^[ \t]*#+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$"
            r"|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "ssr_boundaries": re.compile(
            r"\b(?:Kemal|Amber::Controller|Lucky::Action|ATH::Controller|ART::Controller|Grip::Controllers"
            r"|HTTP::Server::Context)\b"
        ),
        "events": re.compile(
            r"\b(?:publish|broadcast|EventHandler|EventEmitter)\b"
            # #12170: broker clients, an AMQP publish, an event dispatcher's dispatch.
            r"|\b(?:AMQP|NATS|MQTT)::Client\.(?:new|start)\b|\bbasic_publish\b|[dD]ispatcher\.dispatch\b"
        ),
        "dependency_injection": re.compile(r"\bADI::Register\b|@\[ADI::|\bAthena::DependencyInjection\b|\binject\b"),
        # macros: a `macro` definition and the stdlib's declaration macros (`getter`, `record`, `delegate`).
        "macros": re.compile(
            r"^[ \t]*(?:(?:private|protected)[ \t]+)?(?:macro[ \t]|(?:class_)?(?:getter|setter|property)[!?]?[ \t]"
            r"|record[ \t]|delegate[ \t]|forward_missing_to[ \t]|def_(?:equals|hash|clone|equals_and_hash)\b)",
            re.M,
        ),
        # pointers: `Pointer`, `pointerof`, `to_unsafe` and the `T*` type suffix (not a product or a splat).
        # `Pointer.malloc` is memory_alloc's (#11125).
        "pointers": re.compile(
            r"\bPointer\b(?!(?:\([^()\n]{0,80}\))?\.malloc\b)|\b(?:pointerof|to_unsafe)\b"
            r"|(?<![\w.])[A-Z]\w{0,80}\*{1,3}(?=[ \t]{0,8}(?:->|[,)\]|=\n#.]|\Z))"
        ),
        "memory_alloc": re.compile(
            r"\b(?:Pointer\.malloc|Slice\.malloc|GC\.[a-z_]+|LibC\.(?:malloc|calloc|realloc|free))\b|\.realloc\("
        ),
        "inline_asm": re.compile(r"\basm[ \t]*\("),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            r"\b(?:Log|logger|log)\.(?:trace|debug|info|notice|warn|error|fatal)\b"
            # #12170: getting or configuring a logger records nothing (ruling 2026-12-27, #12194). OpenTelemetry's spans.
            r"|\bLog\.for\([^()\n]{0,80}\)\.(?:trace|debug|info|notice|warn|error|fatal)\b"
            r"|\.(?:in_span|start_span|add_event)\b|\bspan\.set_attribute\b"
        ),
        "debug_prints": re.compile(
            # #12170: ruby's form: `file.puts` writes a file, `p` is often a name, `STDERR.puts` is the console.
            r"(?<![\w.:@$|&])(?<!def )(?:puts|print|printf|pp|p)(?!\w)"
            r"(?=\(|[ \t]*$|[ \t]+(?![=.,;)\]}|&?+*/<>%-]|:[ \t]|(?:if|unless|and|or|then|do|end|rescue|while|until)\b)\S)"
            r"|\bSTD(?:OUT|ERR)\.(?:puts|print|printf|write|<<)|\bSTD(?:OUT|ERR)[ \t]+<<|\bp!|\bpp!",
            re.M,
        ),
        "explicit_casts": re.compile(
            r"\.as\??\(|\.unsafe_as\(|\.to_(?:i8|i16|i32|i64|u8|u16|u32|u64|f32|f64|[ifusc])\b[!?]?"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            # #12203: collection, symbol, character and big-number conversions, on a receiver or as `&.` (`def x.to_a` declares)
            r"|(?<!def self)\.(?:to_(?:a|h|set|sym|big_[idfr])|ord|chr)(?![\w?!]|[ \t]*=(?![=~]))"
            # #12203: a number or a set built from another value, and the text parses that are no serialization
            r"|\b(?:U?Int(?:8|16|32|64|128)|Float(?:32|64)|Big(?:Int|Decimal|Float|Rational))\.new\b(?=[ \t]*\([ \t]*[^ \t)])"
            r"|\bSet(?:\([^()\n]{0,60}\))?\.new[ \t]*\([ \t]*(?![ \t\d)]|initial_capacity)"
            r"|\bTime\.parse(?:_utc|_local|_rfc2822|_rfc3339|_iso8601)?!?[ \t]*\(|\b(?:URI|UUID|SemanticVersion)\.parse\??[ \t]*\("
            r"|\b[A-Z]\w*\.from_value\??[ \t]*\("
            r"|\bString\.new[ \t]*\([ \t]*(?![ \t)])|(?<=\")\.to_slice\b|(?<![\d.)])(?<=\w)\.bytes\b(?![ \t]*(?:\(|=))|\.encode[ \t]{0,8}\(?[ \t]{0,8}"
            + CHARSET_NAME
        ),
        "panics_and_aborts": re.compile(
            r"\b(?:raise|abort|exit)\b|\bunreachable!"
            # #12170: Spec's `fail`, which raises.
            r"|(?<![\w.:])(?<!def )fail(?=\(|[ \t]+\")"
        ),
        "thread_sleeps": re.compile(
            # #12170: any argument, not only a digit; a timeout arm of a `select`; the Tasker shard's timers.
            r"(?<![\w.@$:])(?<!def[ \t])sleep(?:\(|[ \t]+(?![=:]|do\b)[\w(@$:.\[-])|\bwhen[ \t]+timeout\b"
            r"|\bLibC\.(?:nano|u)?sleep\b|\bTasker\.(?:in|at|every|cron)\b"
        ),
        "bitwise_ops": re.compile(
            r"\^|(?<![=!])~|>>|&<<|[ \t]&[ \t]"
            # #12170: `|` between values, not a type union (`String | Nil`) or a block's parameters; `<<` with an integer
            # literal beside it, not an append; the compound assignments (ruling 2026-12-28).
            r"|(?<=[\w)\]])[ \t]+\|[ \t]+(?=[a-z_@(0-9])|(?<![\w.])\d\w*[ \t]*<<(?![<=~-])|(?<=[\w)\]])[ \t]+<<[ \t]+\d"
            r"|(?<=[ \t])(?:&|\||<<)=(?=[ \t])"
        ),
        "sync_locks": re.compile(
            # #12170: the lock calls; a lock's type or its construction is no site (rulings 2026-12-26).
            r"\.(?:synchronize|lock|unlock|try_lock|compare_and_set|lock_shared|unlock_shared)\b|\bAtomic(?:\.fence\b|::Ops\b)"
            r"|(?:[aA]tomic|[sS]em(?:aphore)?)\w{0,30}\.(?:add|sub|and|or|xor|swap|set|get|lazy_set|lazy_get|acquire|release)\b"
        ),
        "immutability_locks": None,  # #11125: crystal has no `freeze`, `const` or `final`; `record` declares a type (C2, as java's `record`), and a capitalised constant is a name (C3). Stated absence.
        "cleanup": re.compile(
            r"\bat_exit\b|\.(?:close|shutdown|dispose|cleanup)\b(?![ \t]*=[^=])"
            # #12170: declaring `finalize` releases nothing (contract C1). An `ensure` region, a block that closes what it opened,
            # files and directories removed, memory freed: ruby's forms.
            r"|^[ \t]*ensure[ \t]*(?:;|$)|\.(?:close_read|close_write|unlink)\b"
            r"|\bFile\.delete\??|\bFileUtils\.rm\w*|\bDir\.delete\b|\b(?:LibC|GC)\.free\b"
            r"|\b[A-Z][\w:]{0,60}\.open\b[^\n{|]{0,200}?(?:\bdo|\{)[ \t]*\|",
            re.M,
        ),
        "encapsulation": re.compile(r"\b(?:private|protected)\b"),
        "listeners": re.compile(r"\.(?:subscribe|on)\(|\bSignal::[A-Z]+\.trap\b|\bat_exit\b"),
        "test_skip": re.compile(r"\bpending(?:!|[ \t(]+[\"'])"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Crystal specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:Kemal::(?:BasicAuth|Session)|basic_auth|Authentic|Authorizable|Crypto::Bcrypt|JWT\.(?:encode|decode)"
            r"|require_sign_in)\b|\bauthenticate!"
        ),
        "serialization_parsing": re.compile(
            r"\b(?:JSON|YAML|XML|CSV|INI|MessagePack)(?:\.(?:parse|parse_raw|build|from_\w+)|::(?:Serializable|Any|PullParser|Builder))\b"
            r"|\.(?:to|from)_(?:json|yaml|msgpack)\b"
        ),
        "regex_execution": re.compile(r"\bRegex\b|\.(?:match|match!|scan|gsub|sub|matches\?)\b|=~|!~"),
        "time_date_logic": re.compile(
            r"\b(?:Time\.(?:utc|local|now|monotonic|measure|instant)|Time::(?:Span|Format|Location))\b"
            r"|\.(?:milliseconds|seconds|minutes|hours|days)\b"
        ),
        # ipc_rpc_bridges: child processes, sockets and the C FFI (`@[Link]`).
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Process\.(?:run|new|exec|fork)|HTTP::(?:Client|WebSocket)|TCPSocket|UNIXSocket|UDPSocket|GRPC|AMQP)\b"
            r"|\bsystem[ \t]*\(|%x\{|@\[Link\b"
        ),
        "system_config_mutation": re.compile(
            r"\bENV\[[^\]\n]{1,100}\][ \t]*=(?![=~])|\bDir\.cd\b|\bENV\.(?:delete|clear)\b|\bFile\.(?:chmod|chown)\b"
            r"|\bProcess\.chroot\b"
        ),
    },
}
