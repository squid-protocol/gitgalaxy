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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# An Elixir name: lowercase or `_` start, then word characters, with an optional `?` / `!` suffix.
_FN = r"[a-z_][" + ID_CONTINUE + r"]*[?!]?"
# The `.{Bar, Baz}` of a multi-alias.
_MULTI = r"(?:\.[ \t]*\{[^{}]{1,2000}\})"
# A module alias: `Foo`, `Foo.Bar.Baz`.
_MOD = r"[A-Z][" + ID_CONTINUE + r"]*(?:\.[A-Z][" + ID_CONTINUE + r"]*)*"

_SIGIL_BLANK = "".join(
    r"|~(?:[A-Z]+|[a-z])" + o + look + "[^" + c + r"]{0,20000}" + c
    for o, c, look in (
        (r"\(", r"\)", ""),
        (r"\[", r"\]", ""),
        (r"\{", r"\}", ""),
        ("<", ">", ""),
        (r"\|", r"\|", ""),
        ("/", "/", ""),
        # A quote delimiter must not eat the first two quotes of a `~S"""` heredoc (the heredoc alternative owns it).
        ('"', '"', '(?!"")'),
        ("'", "'", "(?!'')"),
    )
)

# #10700: the words that open a form or a declaration, never a function being called.
_CALLS_OUT_KEYWORDS = frozenset(
    {
        "if", "unless", "case", "cond", "with", "for", "fn", "receive", "try", "quote", "unquote",
        "unquote_splicing", "def", "defp", "defmacro", "defmacrop", "defguard", "defguardp", "defmodule",
        "defstruct", "defimpl", "defprotocol", "defdelegate", "defexception", "defoverridable", "defcallback",
        "import", "alias", "require", "use", "when", "and", "or", "not", "in", "do", "else", "end", "after",
        "rescue", "catch", "super", "raise", "reraise", "throw",
    }
)  # fmt: skip

# A bare name before `(` (not after `.`, `:`, `@`, `&` or a name character), or the name after `Mod.` / `var.`.
# The `?` / `!` suffix belongs to the name. Four more spellings name a callee: `apply(Mod, :fun, args)` (the atom),
# a pipe into a name with no parentheses (`x |> step`, `x |> Mod.step`), and, through the rewrite below, a capture
# (`&step/1`, `&Mod.step/1`). Alternatives, one group each: apply, bare, remote, pipe.
_NAME = r"[a-z_][" + ID_CONTINUE + r"]*[?!]?"
CALLS_OUT_ELIXIR = re.compile(
    r"(?<!["
    + ID_CONTINUE
    + r".:@&?!\x01])apply\([ \t\n]*[A-Z_]["
    + ID_CONTINUE
    + r".]*[ \t\n]*,[ \t\n]*:("
    + _NAME
    + r")"
    r"|(?<![" + ID_CONTINUE + r".:@&?!\x01])(" + _NAME + r")(?=\()"
    r"|(?<=[" + ID_CONTINUE + r"]\.)(" + _NAME + r")(?=\()"
    r"|\|>[ \t]*+(?:[A-Z][" + ID_CONTINUE + r"]*+\.)*+(" + _NAME + r")(?![" + ID_CONTINUE + r"?!.(:\x01])"
)

# `@spec` / `@callback` / `@type` ... name types, never calls: blank the attribute and its more-indented continuation
# lines, keeping every line break.
_TYPE_ATTR = re.compile(
    r"^([ \t]*)@(?:spec|callback|macrocallback|type|typep|opaque)\b[^\n]*(?:\n(?:\1[ \t]+[^\n]*|[ \t]*))*", re.M
)


# A call on a variable (`mod.help(x)`, `socket.assigns.fun(x)`): the module is only known at run time, so the name
# is marked with `\x01` and the call names no target. A module (`Helper.help(`) and `__MODULE__` start uppercase.
_VARIABLE_RECEIVER = re.compile(
    r"(?<!["
    + ID_CONTINUE
    + r".:@&])(?!__[A-Z])[a-z_]["
    + ID_CONTINUE
    + r"]*(?:\.[a-z_]["
    + ID_CONTINUE
    + r"]*)*\.(?=[a-z_])"
)


# `&step/1` and `&Mod.step/1` capture a function: read as the call `step(1` (same length), so the name is a callee.
_CAPTURE = re.compile(r"(?<![&" + ID_CONTINUE + r"])&((?:[A-Z][" + ID_CONTINUE + r"]*+\.)*+" + _NAME + r")/(\d++)")


def _call_names(text: str, skip: str = "") -> list[str]:
    """The callees a run of Elixir code names, in order, one each (the keywords and `skip` left out)."""
    found: list[str] = []
    for m in CALLS_OUT_ELIXIR.finditer(_elixir_calls_out_rewrite(text)):
        name = next((g for g in m.groups() if g), "")
        if name and name != skip and name not in _CALLS_OUT_KEYWORDS and name not in found:
            found.append(name)
    return found


# A comment, a heredoc or a string (a `~S` / `~R` sigil takes no interpolation: its opener is left to the match).
_LITERAL = re.compile(r'#[^\n]*|(~[A-Z])?(?:"""[\s\S]*?"""|(?<!\\)"(?:[^"\\\n]|\\.){0,2000}")')
_DOC_ATTR = re.compile(r"@\w+\Z")  # matched against the stripped text before a literal
_INDENT = re.compile(r"[ \t]*")
_DEFDELEGATE = re.compile(r"defdelegate[ \t]+[a-z_][" + ID_CONTINUE + r"]*[?!]?(?:\([^)\n]{0,2000}\))?")
_DELEGATE_TO = re.compile(r"\bto:[ \t]*(__MODULE__|[A-Z][\w.]*)")
_DELEGATE_AS = re.compile(r":?\bas:[ \t]*:(" + _NAME + r")")


def _holes(literal: str) -> list[str]:
    """The `#{...}` interpolation bodies of a string literal (an escaped `\\#{` is text)."""
    out: list[str] = []
    i = 0
    while (i := literal.find("#{", i)) != -1:
        if i and literal[i - 1] == "\\":
            i += 2
            continue
        depth, j = 1, i + 2
        while j < len(literal) and depth:
            depth += (literal[j] == "{") - (literal[j] == "}")
            j += 1
        out.append(literal[i + 2 : j - 1 if depth == 0 else j])
        i = j
    return out


_OWN_MODULE = re.compile(r"^[ \t]*defmodule[ \t]+(" + _MOD + r")", re.M)


def _same_name_modules(code: str, start: int, end: int, own: str, delegate_to: str) -> list[str]:
    """The modules (other than the enclosing one) a unit calls `own` on: its `defdelegate ... to:` target, and each
    `Mod.own(` in its code (a string or a comment names no call)."""
    found = [delegate_to] if delegate_to else []
    if not own:
        return found
    body = _LITERAL.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), code[start:end])
    enclosing = None
    for m in _OWN_MODULE.finditer(code, 0, start):
        enclosing = m.group(1)
    for m in re.finditer(r"(?<![\w.])(" + _MOD + r")\." + re.escape(own) + r"\(", body):
        mod = m.group(1)
        if mod != enclosing and mod not in found:
            found.append(mod)
    return [m for m in found if m != enclosing]


def _elixir_file_calls(code: str, sats: list[Any]) -> None:
    """The callees the string shield and the declaration hide (#10700): the calls inside a string's `#{...}`, and
    the function a `defdelegate` hands its call to (`as:` names it, else its own name). Each unit's span only."""
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        callees = sat.setdefault("calls_out_to", [])
        own = str(sat.get("name", ""))
        found: list[str] = []
        for m in _LITERAL.finditer(code, start, end):
            text = m.group(0)
            if text[0] == "#" or m.group(1) or "#{" not in text:
                continue
            if _DOC_ATTR.match(code[code.rfind("\n", 0, m.start()) + 1 : m.start()].strip()):
                continue  # `@doc """` text, not the code of the function above it
            for hole in _holes(text):
                found += _call_names(hole, own)
        blank = _INDENT.match(code, start, end)
        delegate_to = ""
        head = _DEFDELEGATE.match(code, blank.end() if blank else start, end)
        if head:
            rest = code[head.end() : min(end, head.end() + 400)]
            rest = re.split(r"\n[ \t]*(?:@|def|end\b)", rest, maxsplit=1)[0]
            target = _DELEGATE_TO.search(rest)
            if target:
                if target.group(1) != "__MODULE__" and not _DELEGATE_AS.search(rest):
                    delegate_to = target.group(1)
                as_name = _DELEGATE_AS.search(rest)
                callee = as_name.group(1) if as_name else own
                found.append(callee)
        for name in found:
            if name not in callees:
                callees.append(name)
        # A function that hands its call to the same name in ANOTHER module (`defdelegate help(x), to: Helper`,
        # `def get(id), do: Repo.get(id)`): the detector drops a callee spelled like its unit as recursion, so name it
        # here with the module as qualifier, which the resolver reads as the file that module lives in.
        for module in _same_name_modules(code, start, end, own, delegate_to):
            if own not in callees:
                callees.append(own)
            quals = sat.setdefault("calls_out_qualifiers", {}).setdefault(own, [])
            if module not in quals:
                quals.append(module)


def _elixir_calls_out_rewrite(text: str) -> str:
    """`_calls_out_rewrite`: blank a type attribute, so `@spec run(integer) :: :ok` calls nothing, and mark the
    name called on a variable. Line breaks are kept."""
    text = _TYPE_ATTR.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    text = _CAPTURE.sub(lambda m: " " + m.group(1) + "(" + m.group(2), text)
    return _VARIABLE_RECEIVER.sub(lambda m: m.group(0) + "\x01", text)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Elixir 1.x (modules, protocols, macros, GenServer/OTP behaviours, Phoenix/Ecto)",
        "last_updated": "2026-11-05",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [".ex", ".exs"],
    "exact_matches": [],
    # `mix.exs` / `mix.lock` anchor an Elixir project (the Mix build tool's project file and lockfile).
    "discriminators": ["mix.exs", "mix.lock"],
    "shebangs": ["elixir"],
    # `#` line comments only; `@doc` / `@moduledoc` heredocs are string literals, shielded with the strings.
    "lexical_family": "line_exclusive",
    # #6572: a `"""` / `'''` heredoc (@moduledoc, @doc, ~S sigils) is text: its `use`/`alias` example lines are no
    # imports. Lazy with a fixed terminator, so linear; single-line strings are left alone (a stray quote in a
    # `#` comment must not pair with a later one and blank real imports).
    # A delimited sigil (`~S(..)`, `~s|..|`, `~r{..}`, `~w[..]`, `~s<..>`, `~r/../`, `~s".."`, `~s'..'`, `~MAT(..)`) is text too; its body runs to the
    # first closer, capped so an unterminated opener cannot rescan to EOF (linear, #7792).
    # An ordinary `"..."` string is blanked too (a multi-line one can hold line-start `use` text). A `#` comment is
    # consumed first so a stray `"` in it cannot open a string; escapes are honoured; bounded, so linear. A nested
    # `"#{"x"}"` interpolation may misalign within the cap.
    # #6572: `MyApp.Accounts.User` is lib/my_app/accounts/user.ex;.
    "import_module_names_snake_path": True,
    "import_capture_blank": r'"""[\s\S]*?"""'
    + "|"
    + r"'''[\s\S]*?'''"
    + _SIGIL_BLANK
    + r"|#[^\n]*"
    + r'|"(?:[^"\\]|\\[\s\S]){0,20000}"'
    # #10715: `open` is an escaped quote outside a literal: it never opens one, so an unclosed quote is read once.
    + r'|(?P<open>\\")',
    "rules": {
        # #11122: a `defmodule` / `def` in a `@moduledoc` / `@doc` heredoc (a usage example) declares nothing; these two
        # families are exempt from the default string mask, so the filter is named here (ruby's #10123 precedent)
        "_scope_filters": {
            "func_start": "outside_literals",
            "class_start": "outside_literals",
        },
        # #10700: a parenthesised call, bare or `Mod.fun(`; paren-less calls, captures and `apply` come later.
        "calls_out": CALLS_OUT_ELIXIR,
        "_calls_out_rewrite": _elixir_calls_out_rewrite,
        "_calls_out_ignore": _CALLS_OUT_KEYWORDS,
        "_calls_out_file_pass": _elixir_file_calls,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # #8922: `->` counts once per arm line; the arrow of an `fn` line and of an `@spec` type is no arm-opener.
        "branch": re.compile(
            r"\b(?:if|unless|else|case|cond|with|for|try|rescue|catch|receive)\b"
            r"|(?m:^)(?![ \t]*@)(?![^\n]*\bfn\b)(?=[^\n]*->)"
        ),
        # `&&` is the short-circuit AND; `&&&` is bitwise AND.
        "short_circuit": re.compile(r"(?<!&)&&(?!&)|\|\||\band\b|\bor\b"),
        # args: group 1 is the parenthesised parameter list of a `def` / `defp` / `defmacro` / `defmacrop`.
        "args": re.compile(
            r"\b(?:def|defp|defmacro|defmacrop|defguard|defguardp|defdelegate)[ \t]+"
            + _FN
            + r"[ \t]*\(([^)\n]{0,2000})\)"
        ),
        "structural_boundaries": re.compile(
            r"\b(?:defmodule|defprotocol|defimpl|def|defp|defmacro|defmacrop|defguard|defguardp|defstruct|defdelegate"
            r"|import|alias|require|use|end)\b"
        ),
        # func_start: a function, private function, macro or guard clause head. Clauses of one function each match.
        "func_start": re.compile(
            r"^[ \t]*(?:def|defp|defmacro|defmacrop|defguard|defguardp|defdelegate)[ \t]+(?:unquote\()?("
            + _FN
            + r")(?=[ \t(,]|$)",
            re.M,
        ),
        # class_start: a module, protocol or protocol implementation. Group 1 is the module name.
        "class_start": re.compile(
            r"^[ \t]*(?:defmodule|defprotocol|defimpl)[ \t]+(" + _MOD + r")",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(
            r"\b(?:rescue|catch|after|with)\b|\{:ok,|\{:error,|\bis_(?:nil|binary|integer|atom|map|list)\("
        ),
        "safety_bypasses": re.compile(
            r"\bString\.to_atom\(|\bBinary\.to_term\(|:erlang\.binary_to_term\(|\bCode\.(?:eval_string|eval_quoted)\("
            r"|@dialyzer[ \t]+\{:nowarn_function"
        ),
        "high_risk_execution": re.compile(
            r"\b(?:System\.(?:cmd|shell|halt)|Code\.(?:eval_string|eval_file|compile_string)|Port\.open)\b|(?<![\w:]):os\.cmd\b"
        ),
        "io": re.compile(r"\b(?:File|IO|Path|Port|Stream\.resource)\.[a-z_]+|(?<![\w:]):(?:gen_tcp|gen_udp|file)\."),
        "api": re.compile(
            r"^[ \t]*(?:get|post|put|patch|delete|resources|live|forward|pipe_through)[ \t]+[\"':/]", re.M
        ),
        "state_mutation": re.compile(
            r"\b(?:Agent\.(?:update|get_and_update|cast)|Process\.put|Application\.put_env|Repo\.(?:insert|update|delete)!?)\b"
            r"|(?<![\w:]):(?:ets\.(?:insert|delete|update_counter|new)|persistent_term\.put)\b"
        ),
        # dead_code: a commented-out definition or call, not prose that starts with the word.
        "dead_code": re.compile(r"^[ \t]*#[ \t]*(?:defp?|defmodule|IO\.inspect|IO\.puts)[ \t]+[\w.(\"]", re.M),
        "doc": re.compile(r"^[ \t]*@(?:doc|moduledoc|typedoc)[ \t]+(?:\"\"\"|~[sS]\"\"\"|\"|false)", re.M),
        "test": re.compile(
            r"^[ \t]*(?:describe|test|setup|setup_all)[ \t(]+[\"':]?|\buse[ \t]+(?:ExUnit\.Case|[A-Z]\w*\.(?:ConnCase|DataCase))"
            r"|\b(?:assert|refute|assert_receive|assert_raise)\b",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            r"\b(?:spawn(?:_link|_monitor)?|Task\.(?:async|await|Supervisor)|GenServer|Agent|Supervisor|Registry"
            r"|DynamicSupervisor|GenStage|Flow)\b|\bsend\("
        ),
        "ui_framework": re.compile(
            r"\b(?:Phoenix\.(?:LiveView|Component|HTML)|LiveView|Phoenix\.LiveComponent|Scenic)\b"
        ),
        "closures": re.compile(r"\bfn\b|&\(|&[A-Za-z_.]+/\d+|&\d"),
        "globals": re.compile(
            r"\b(?:System\.get_env|Application\.(?:get_env|fetch_env!?))\b|(?<![\w:]):persistent_term\b|@[a-z_]+[ \t]+[^\n]"
        ),
        "decorators": re.compile(
            r"^[ \t]*@(?:impl|spec|callback|behaviour|type|typep|opaque|derive|deprecated)\b", re.M
        ),
        "generics": re.compile(
            r"^[ \t]*@(?:spec|callback|type|typep|opaque)[ \t][^\n]*\b(?:list|map|keyword|tuple)\(", re.M
        ),
        "comprehensions": re.compile(r"\bfor[ \t]+[a-z_][\w]*[ \t]*<-|\bEnum\.(?:map|filter|reduce|flat_map|reject)\b"),
        "scientific": re.compile(r"\b(?:Nx|Axon|Explorer|Scholar|Decimal)\b|(?<![\w:]):math\b"),
        "reflection_metaprogramming": re.compile(
            r"\b(?:quote|unquote|unquote_splicing|defmacrop?|__using__|__before_compile__|__CALLER__|Macro\.[a-z_]+"
            r"|Module\.(?:create|put_attribute|get_attribute)|apply|function_exported\?|Code\.ensure_loaded\??)\b"
        ),
        "import": re.compile(r"^[ \t]*(?:import|alias|require|use)[ \t]+(?:[A-Z:]|__MODULE__)", re.M),
        # Group 1 is the module, or the whole `Foo.{Bar, Baz}` of a multi-alias (the importer expands it, #10700);
        # `__MODULE__.Child` is read as the enclosing module's child (galaxyscope).
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:import|alias|require|use)[ \t]+("
            r"__MODULE__\.(?:" + _MOD + _MULTI + r"?|\{[^{}]{1,2000}\})"
            r"|" + _MOD + _MULTI + r"?)",
            re.M,
        ),
        "ownership": re.compile(
            r"^[ \t]*#+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # #8862: a tag is `[spec` / `[audit` as a whole word; `[SPECIAL_X]`, `[spec, ret]` and `[Spec=%v]` are code or
        # log text the second (code-stream) pass also reads, not a traceability tag.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d{1,10}|(?:spec|audit)(?!\w)(?![ \t]*[,=]))[^\]]{0,300}\]", re.I
        ),
        "ssr_boundaries": re.compile(
            r"\b(?:Phoenix\.(?:Controller|Endpoint|Router)|Plug\.(?:Router|Conn|Builder)|use[ \t]+Phoenix\.LiveView)\b"
        ),
        "events": re.compile(
            r"\b(?:Phoenix\.PubSub|GenEvent|Registry\.dispatch|broadcast!?)\b|(?<![\w:]):telemetry\.execute\b"
        ),
        "dependency_injection": re.compile(
            r"\bApplication\.(?:get_env|compile_env)\b|\bMox\.(?:defmock|expect|stub)\b"
        ),
        "macros": re.compile(r"^[ \t]*defmacrop?[ \t]", re.M),
        "pointers": None,
        "memory_alloc": None,
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            r"\bLogger\.(?:debug|info|notice|warning|warn|error|critical|alert|emergency)\b|:telemetry\."
        ),
        "debug_prints": re.compile(r"\bIO\.(?:inspect|puts)\b|\bdbg\(|\bIEx\.pry\b"),
        "explicit_casts": re.compile(
            r"\b(?:String\.to_(?:integer|float|atom|existing_atom)|Integer\.parse|Float\.parse|to_string)\b"
        ),
        "panics_and_aborts": re.compile(r"\b(?:raise|exit|throw)\b|\bSystem\.halt\b"),
        "thread_sleeps": re.compile(r"(?:\bProcess\.sleep|(?<![\w:]):timer\.sleep)\([ \t]*[0-9_]+"),
        "bitwise_ops": re.compile(r"\b(?:band|bor|bxor|bsl|bsr|bnot)\b|&&&|\|\|\||<<<|>>>|\^\^\^"),
        "sync_locks": re.compile(
            r"\bRegistry\.lock\b|(?<![\w:]):(?:global\.(?:set_lock|trans)|sys\.suspend|pg\.join)\b"
        ),
        "immutability_locks": None,  # #11125 C4: elixir data is immutable by default; `defstruct` defines a type and `@enforce_keys` checks construction only (not updates). Stated absence.
        "cleanup": re.compile(r"\bdef[ \t]+terminate\(|\bon_exit\(|\bProcess\.(?:flag|exit)\b|\bafter\b"),
        "encapsulation": re.compile(r"\bdefp\b|\bdefmacrop\b|@moduledoc[ \t]+false"),
        "listeners": re.compile(r"\bdef[ \t]+handle_(?:call|cast|info|event|continue)\(|\breceive[ \t]+do\b"),
        "test_skip": re.compile(r"^[ \t]*@(?:tag[ \t]+:skip|moduletag[ \t]+:skip)\b", re.M),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Elixir specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:Guardian|Pow|Bcrypt|Argon2|Pbkdf2|Plug\.BasicAuth|Phoenix\.Token|require_authenticated)\b"
        ),
        "serialization_parsing": re.compile(
            r"\b(?:Jason|Poison|Jsonrs|Phoenix\.Param|YamlElixir|CSV|Floki|SweetXml)\.[a-z_]+!?"
        ),
        "regex_execution": re.compile(r"\bRegex\.[a-z_]+|~r[/|({\[]|=~"),
        "time_date_logic": re.compile(
            r"\b(?:DateTime|NaiveDateTime|Date|Time|Calendar)\.[a-z_]+|~[UDNT]\[|:timer\.[a-z_]+"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Node\.(?:connect|spawn)|GRPC|Port\.open|System\.cmd|HTTPoison|Tesla|Finch|Req)\b|(?<![\w:]):(?:rpc\.call|gen_tcp)\b"
        ),
        "system_config_mutation": re.compile(
            r"(?:\b(?:System\.put_env|Application\.put_env|File\.(?:chmod|chown|rm_rf))|(?<![\w:]):os\.putenv)\b"
        ),
    },
}
