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
from .._tree_and_bytes import ARGS, SETID_OCTAL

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
            # #12170: `try` / `rescue` / `catch` and a handler's arm (`ArgumentError ->`, `e in KeyError ->`, `:exit, _ ->`) are safety's (branch contract C1).
            r"\b(?:if|unless|else|case|cond|with|for|receive)\b"
            r"|(?m:^)(?![ \t]*@)(?![ \t]*(?:[a-z_]\w{0,60}[ \t]+in[ \t]+[\[A-Z]|[A-Z][\w.]{0,100}[ \t]*->|:(?:exit|throw|error),))"
            r"(?![^\n]*\bfn\b)(?=[^\n]*->)"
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
            # #12170: `{:ok, x}` / `{:error, r}` count where a clause handles them (`->`, `<-`), not where one is built (C1); also a
            # read with a default, a changeset validation, an exit trap, a monitor and `binary_to_term(b, [:safe])`.
            r"\b(?:rescue|catch|after|with)\b|\bis_(?:nil|binary|integer|atom|map|list)\("
            r"|\{:(?:ok|error),[^{}\n]{0,80}+(?:\{[^{}\n]{0,80}+\}[^{}\n]{0,80}+)?\}[ \t]{0,8}+(?:when\b[^\n]{0,80}?)?(?:->|<-)"
            r"|\b(?:Map|Keyword)\.get\([^(),\n]{1,80},[^(),\n]{1,80},|\bvalidate_(?:required|format|length|number|inclusion|exclusion|change|confirmation|acceptance|subset)\b(?=[ \t]*\()"
            r"|\bProcess\.flag\([ \t]*:trap_exit,[ \t]*true|\bProcess\.monitor\b(?=[ \t]*\()"
            r"|(?<![\w:]):erlang\.binary_to_term\([^()\n]{1,120},[ \t]*\[[^\]\n]{0,60}:safe\b"
        ),
        "safety_bypasses": re.compile(
            # #12170: also a swallowed error (a catch-all handler or `{:error, _}` arm whose whole answer is a constant) and a
            # compiler check switched off; `binary_to_term(b, [:safe])` is safety's.
            r"\bString\.to_atom\(|\bBinary\.to_term\(|:erlang\.binary_to_term\((?![^)\n]*:safe\b)|\bCode\.(?:eval_string|eval_quoted)\("
            r"|@dialyzer[ \t]+\{:nowarn_function|@compile[ \t]+\{:no_warn_undefined|:ignore_module_conflict,[ \t]*true"
            r"|(?:\b(?:rescue|catch)\s{1,80}(?:_\w*|:exit,[ \t]*_\w*|_\w*,[ \t]*_\w*)|\{:error,[ \t]*_\w*\})[ \t]*->\s{0,80}"
            r"(?::ok|:error|nil|false|true|\[\]|%\{\}|\"\")(?=[ \t]*(?:\n|end\b|\Z))"
        ),
        "high_risk_execution": re.compile(
            # #12170: the call, not a capture (`&System.cmd/3`); also a process `exit(reason)`, `System.stop`, evaluated or compiled quoted code and a loaded NIF.
            r"\b(?:System\.(?:cmd|shell|halt|stop)|Code\.(?:eval_string|eval_quoted|eval_file|compile_string|compile_quoted)|Port\.open)\b(?!/\d)"
            r"|(?<![\w:]):os\.cmd\b(?!/\d)|(?<![\w:]):(?:erlang\.(?:load_nif|halt)|init\.stop)\("
            r"|(?<![\w.:@&])exit\((?!\))"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|\bFile\.rm_rf\b!?(?!/\d)|(?<![\w:]):file\.del_dir_r\b(?!/\d)|\bFile\.chmod!?\(" + ARGS + SETID_OCTAL
        ),
        "io": re.compile(
            # #12170: console writes are debug_prints' (ruling 2026-12-27), a close is cleanup's (2026-12-11), `Path` is string arithmetic and
            # `iodata_*` stays in memory; database (Ecto `Repo`) and HTTP client calls move data.
            r"\bFile\.(?!close\b)[a-z_]+|\b(?:Stream\.resource|Path\.wildcard|Port\.(?:open|command))\b"
            r"|\bIO\.(?:gets|getn|read|binread|stream|binstream)\b"
            r"|\bIO\.(?:puts|write|binwrite)\b[ \t]*+\(?+(?=[a-z_][\w.]{0,60}[ \t]*,)"
            r"|(?<![\w:]):(?:gen_tcp|gen_udp|file|ssl)\.(?!close\b)[a-z_]+|(?<![\w:]):httpc\.request\b"
            r"|\bRepo\.(?:insert|update|delete|insert_or_update|insert_all|update_all|delete_all|all|one|get|get_by|query|aggregate|exists\?|preload|stream|reload)(?:!|\b)"
            r"|\b(?:HTTPoison|Req|Tesla)\.(?:get|post|put|patch|delete|head|request)(?:!|\b)|\bFinch\.(?:request|stream)(?:!|\b)|\bPostgrex\.query(?:!|\b)"
        ),
        "api": re.compile(
            r"^[ \t]*(?:get|post|put|patch|delete|resources|live|forward|pipe_through)[ \t]+[\"':/]", re.M
        ),
        "state_mutation": re.compile(
            # #12170: the whole ETS write surface, `:atomics` / `:counters`, `:dets` and Mnesia writes. `:ets.new` creates a table and
            # `:ets.delete(tab)` destroys one (cleanup's): neither writes into a live one.
            r"\b(?:Agent\.(?:update|get_and_update|cast)|Process\.(?:put|delete)|Application\.(?:put_env|delete_env)|Repo\.(?:insert|update|delete)!?)\b"
            r"|(?<![\w:]):(?:ets\.(?:insert|insert_new|update_counter|update_element|delete_object|delete_all_objects|match_delete|select_delete|select_replace|take)"
            r"|persistent_term\.(?:put|erase)|dets\.(?:insert|insert_new|update_counter|delete_object|delete_all_objects)|mnesia\.(?:dirty_)?(?:write|delete)"
            r"|atomics\.(?:put|add|sub|add_get|sub_get|exchange|compare_exchange)|counters\.(?:add|sub|put))\b"
            r"|(?<![\w:]):d?ets\.delete\([^(),\n]{1,80}(?:\([^()\n]{0,80}\))?,"
        ),
        # dead_code: a commented-out definition or call, not prose that starts with the word.
        "dead_code": re.compile(r"^[ \t]*#[ \t]*(?:defp?|defmodule|IO\.inspect|IO\.puts)[ \t]+[\w.(\"]", re.M),
        "doc": re.compile(r"^[ \t]*@(?:doc|moduledoc|typedoc)[ \t]+(?:\"\"\"|~[sS]\"\"\"|\"|false)", re.M),
        "test": re.compile(
            # #12170: also fixtures (`on_exit`), the remaining ExUnit assertions, `flunk` and Mox test doubles (ruling 2026-12-28).
            r"^[ \t]*(?:describe|test|setup|setup_all)[ \t(]+[\"':]?|\buse[ \t]+(?:ExUnit\.Case|[A-Z]\w*\.(?:ConnCase|DataCase))"
            r"|\b(?:assert|refute|assert_receive|assert_received|refute_receive|refute_received|assert_raise|assert_in_delta|refute_in_delta)\b"
            r"|\b(?:on_exit|catch_exit|catch_error|catch_throw)\(|(?<![\w.:])flunk[ \t]*+[(\"]"
            r"|\bMox\.(?:defmock|expect|stub|stub_with|allow|verify|verify_on_exit!)|(?<![\w.:])(?:expect|stub)\([ \t]*[A-Z][\w.]{0,80},[ \t]*:\w",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170: `send(pid, msg)` is a plain message send, not a site (ruling 2026-12-26); an `alias` / `import` / `require` names a
            # module. A timer is a deliberate dual with thread_sleeps (2026-12-11).
            r"(?<!alias )(?<!import )(?<!require )(?<![.\w])(?:spawn(?:_link|_monitor)?(?!\w)|Task\.(?:async|async_stream|async_nolink|await|await_many|start|start_link|yield|yield_many|Supervisor)\b"
            r"|(?:GenServer|Agent|Supervisor|Registry|DynamicSupervisor|GenStage|Flow)\b)"
            r"|\bProcess\.send_after\b|(?<![\w:]):timer\.(?:send_after|send_interval|apply_after|apply_interval|apply_repeatedly|exit_after|kill_after)\b"
            r"|(?<![\w:]):(?:erlang\.(?:send_after|start_timer|spawn\w{0,12})|proc_lib\.(?:spawn|start)\w{0,12})\b"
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
        "scientific": re.compile(
            # #12170: `:math.floor` / `:math.ceil` are utilities, never sites (ruling 2026-12-28); `:rand` draws numbers.
            r"\b(?:Nx|Axon|Explorer|Scholar|Decimal)\b|(?<![\w:]):math\b(?!\.(?:floor|ceil)\b)|(?<![\w:]):rand\.[a-z]"
        ),
        "reflection_metaprogramming": re.compile(
            # #12170: `function_exported?(` never matched (a `\\b` after its `?`); also `Function.info`, `__info__` and quoted-code building.
            r"\b(?:quote|unquote|unquote_splicing|defmacrop?|__using__|__before_compile__|__CALLER__|Macro\.[a-z_]+"
            r"|Module\.(?:create|put_attribute|get_attribute|defines\?|definitions_in)|apply|Code\.(?:ensure_loaded|ensure_compiled|string_to_quoted|fetch_docs)"
            r"|Function\.(?:info|capture)|__info__)(?!\w)"
            r"|(?<!\w)(?:function|macro)_exported\?|(?<![\w:]):erlang\.(?:fun_info|make_fun)\b"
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
            # #12170: OTP `:gen_event` and the AMQP / Kafka client calls.
            r"\b(?:Phoenix\.PubSub|GenEvent|Registry\.dispatch|broadcast!?)\b|(?<![\w:]):telemetry\.execute\b"
            r"|(?<![\w:]):gen_event\.(?:start|start_link|notify|sync_notify)\b"
            r"|\bAMQP\.(?:Basic\.publish|Connection\.open|Channel\.open)\b|(?<![\w:]):brod\.produce\w{0,20}"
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
            # #12170: `Logger.log`, OpenTelemetry spans; `:telemetry.attach` registers a handler and records nothing (ruling 2026-12-27).
            r"\bLogger\.(?:debug|info|notice|warning|warn|error|critical|alert|emergency|log)\b|:telemetry\.(?:execute|span)\b"
            r"|\b(?:OpenTelemetry\.)?Tracer\.(?:with_span|start_span|set_attributes?|add_events?|record_exception|set_status|end_span)\b"
            r"|\bOpenTelemetry\.Span\.(?:set_attributes?|add_events?|record_exception|set_status|end_span)\b"
        ),
        "debug_prints": re.compile(
            # #12170: `IO.write` / `IO.binwrite` / `IO.warn`; a first argument that names a device or file (`IO.puts(file, x)`) is not the console.
            r"\bIO\.(?:inspect|warn)\b|\bIO\.(?:puts|write|binwrite)\b(?![ \t]*+\(?+[a-z_][\w.]{0,60}[ \t]*,)|\bdbg\(|\bIEx\.pry\b"
        ),
        "explicit_casts": re.compile(
            r"\b(?:String\.to_(?:integer|float|atom|existing_atom)|Integer\.parse|Float\.parse|to_string)\b"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w:]):binary\.(?:bin_to_list|list_to_bin)\b(?!/\d)|(?<![\w:]):unicode\.characters_to_(?:binary|list)\b(?!/\d)"
            r"|(?<![\w:]):erlang\.(?:binary_to_list|list_to_binary|iolist_to_binary)\b(?!/\d)|\b(?:IO\.(?:iodata|chardata)_to_\w{6,8}|List\.to_string)\b(?!/\d)|(?<!def )(?<!@spec )\bto_charlist\b(?=[ \t]*\()"
            # #12203: collection conversions (`new` with an argument or a piped one; an empty `Map.new()` builds), a struct to
            # a map, digits, ISO 8601 and version text, and the Kernel float-to-integer calls (`Float.round` stays a float)
            r"|(?<![\w.])(?:(?:Enum|Map|MapSet|Tuple)\.to_list|List\.to_(?:tuple|integer|float|atom|existing_atom)|Enum\.into"
            r"|Map\.from_struct|Integer\.(?:digits|undigits)|Version\.parse!?"
            r"|(?:Date|Time|DateTime|NaiveDateTime)\.from_iso8601!?)(?![\w?!])(?!/\d)"
            r"|\|>[ \t]*(?:Map|MapSet|Keyword)\.new\b(?!/\d)|(?<![\w.])(?:Map|MapSet|Keyword)\.new[ \t]*\([ \t]*(?=[^\s)])"
            r"|(?:\bKernel\.|(?<![\w.:&])(?<!def )(?<!defp )(?<!@spec ))(?:trunc|round|floor|ceil)[ \t]*(?=\()"
        ),
        "panics_and_aborts": re.compile(
            # #12170: also `reraise`, the `:erlang` raisers, `System.stop` and ExUnit `flunk`; the atom `:exit` and `Process.exit(pid, r)`
            # (another process) end nothing here.
            r"(?<![\w.:@&])(?:Kernel\.)?(?:raise|reraise|exit|throw)\b(?![:?!])|\bSystem\.(?:halt|stop)\b"
            r"|(?<![\w:]):(?:erlang\.(?:error|raise|exit|throw|halt)|init\.stop)\(|(?<![\w.:])flunk[ \t]*+[(\"]"
        ),
        "thread_sleeps": re.compile(
            # #12170: any argument, not only a digit; also the timers (ruling 2026-12-11).
            r"\bProcess\.(?:sleep|send_after)\b(?=[ \t]*\()|(?<![\w:]):erlang\.(?:send_after|start_timer)\("
            r"|(?<![\w:]):timer\.(?:sleep|send_after|send_interval|apply_after|apply_interval|apply_repeatedly|exit_after|kill_after)\("
        ),
        "bitwise_ops": re.compile(
            # #12170: also the complement `~~~`.
            r"\b(?:band|bor|bxor|bsl|bsr|bnot)\b|&&&|\|\|\||<<<|>>>|\^\^\^|~~~"
        ),
        "sync_locks": re.compile(
            r"\bRegistry\.lock\b|(?<![\w:]):(?:global\.(?:set_lock|trans)|sys\.suspend|pg\.join)\b"
        ),
        "immutability_locks": None,  # #11125 C4: elixir data is immutable by default; `defstruct` defines a type and `@enforce_keys` checks construction only (not updates). Stated absence.
        "cleanup": re.compile(
            # #12170: handle, socket, port and table releases, file removal, timer cancels (C6). `def terminate(` declares a teardown (C1),
            # `Process.exit(pid, r)` only stops work (C6), `Process.flag` traps exits, and the `after 5000 ->` of a `receive` is a timeout.
            r"\bon_exit\(|\bafter\b(?![ \t]*(?:\n\s{0,80})?[\w@:.()]{1,60}[ \t]*->)"
            r"|\b(?:File|Port|StringIO)\.close\b|\bFile\.(?:rm|rm_rf|rmdir)\b|\bProcess\.(?:cancel_timer|demonitor)\b"
            r"|(?<![\w:]):(?:gen_tcp|gen_udp|ssl|file|dets|disk_log|socket|zlib)\.close\b|(?<![\w:]):file\.(?:delete|del_dir|del_dir_r)\b"
            r"|(?<![\w:]):timer\.cancel\b|(?<![\w:]):erlang\.(?:cancel_timer|demonitor|port_close)\b|(?<![\w:]):ets\.delete\([^(),\n]{1,80}\)"
        ),
        "encapsulation": re.compile(r"\bdefp\b|\bdefmacrop\b|@moduledoc[ \t]+false"),
        "listeners": re.compile(
            # #12170: `:telemetry.attach` and a PubSub subscription.
            r"\bdef[ \t]+handle_(?:call|cast|info|event|continue)\(|\breceive[ \t]+do\b|(?<![\w:]):telemetry\.attach(?:_many)?\b|\bPubSub\.subscribe\b"
            # #12201: any qualified subscribe (PubSub, Endpoint, `:mnesia`, `:gproc_ps`), monitors, signal and exit
            # hooks, and handler adds. `:gen_event` adds are hook-ups, so not `events` (ruling 2026-12-29).
            r"|(?<!PubSub)\.subscribe(?:_\w{1,30})?\(|\bRegistry\.register\(|\bSystem\.(?:at_exit|trap_signal)\b"
            r"|(?<![\w:]):os\.set_signal\([ \t]*:\w{1,20},[ \t]*:handle\b"
            r"|(?<![\w:]):(?:gen_event|GenEvent)\.(?:add|add_sup|swap|swap_sup)_handler\b|\bGenEvent\.(?:add_handler|add_mon_handler)\("
            r"|(?<![\w:]):logger\.add_handler\(|\bLogger\.add_(?:handlers|backend)\(|(?<![\w:]):net_kernel\.monitor_nodes\b"
            r"|\b(?:Process|Node)\.monitor\(|(?<![\w:]):erlang\.(?:monitor|monitor_node|system_monitor)\([ \t]*[\w:{\[]"
            r"|(?<![\w:]):pg\.monitor(?:_scope)?\(|\bNotifications\.listen!?\(|\bBasic\.consume\("
            r"|(?<![\w:]):wxEvtHandler\.connect\("
        ),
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
            # #12170: a timer is thread_sleeps', and reading the epoch of an existing date is no site (rulings 2026-12-28).
            r"\b(?:DateTime|NaiveDateTime|Date|Time|Calendar)\.(?!to_unix\b|to_gregorian_seconds\b)[a-z_]+|~[UDNT]\["
            r"|:timer\.(?:tc|now_diff|seconds|minutes|hours|hms)\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Node\.(?:connect|spawn)|GRPC|Port\.open|System\.cmd|HTTPoison|Tesla|Finch|Req)\b|(?<![\w:]):(?:rpc\.call|gen_tcp)\b"
        ),
        "system_config_mutation": re.compile(
            r"(?:\b(?:System\.put_env|Application\.put_env|File\.(?:chmod|chown|rm_rf))|(?<![\w:]):os\.putenv)\b"
        ),
    },
}
