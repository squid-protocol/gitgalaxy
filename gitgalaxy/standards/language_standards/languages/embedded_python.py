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

from .._shared_patterns import (
    CALLS_OUT_C_STYLE,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    PY_CRYPTOGRAPHY,
    commented_keyword_statement,
)
from .python import (
    _PY_BITWISE_OPS,
    _PY_BYTES_TEXT,
    _PY_CONCURRENCY,
    _PY_CONVERSION_CALL,
    _PY_EXC_HANDLER,
    _PY_NONFINITE,
    _PY_OPT_OUTS,
    _PY_PROCESS_TYPES,
    _PY_RAW_SUPPRESSIONS,
    _PY_RISK,
    _PY_TEST_SKIPS,
    PY_IPC_BRIDGES,
)

# #9597: a comma-list lvalue (`a, b = b, a`, `a, *rest = x`, `(a, b) =`, `[a, b] =`, `x, = f()`) is one write.
# One level of brackets, line-local (`_line_gates`); the mandatory comma between items keeps it linear.
_NAME = r"[A-Za-z_]\w*"
_TARGET = r"\*?" + _NAME + r"(?:\." + _NAME + r"|\[[^\]\n]{0,80}\])*"
_WRAPPED = r"[(\[][ \t]*" + _TARGET + r"(?:[ \t]*,[ \t]*" + _TARGET + r"){0,40}(?:[ \t]*,)?[ \t]*[)\]]"
_ITEM = r"(?:" + _TARGET + r"|" + _WRAPPED + r")"
_UNPACK_LVALUE = (
    r"(?:" + _ITEM + r"(?:[ \t]*,[ \t]*" + _ITEM + r"){1,40}(?:[ \t]*,)?|" + _WRAPPED + r"|" + _ITEM + r"[ \t]*,)"
)

# #11125: a statement may follow a one-line compound header (`else: total = 0`, `with lock: n += 1`). The header
# runs to its first `:`, so one that holds a colon itself (`if x[1:]:`) is not read.
_HEADER = r"(?:(?:try|else|finally|except|(?:if|elif|while|with|for|except)\b[^:\n]{1,200}):[ \t]*)?"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Embedded Python (MicroPython / CircuitPython / Bare-Metal)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Python suffixes and pre-compiled MicroPython bytecode (.mpy).
    # #12190: the lint and type-checker pragmas are comments, counted from the raw text (python twin, #9607).
    "raw_directive_rules": {"safety_bypasses": re.compile(_PY_RAW_SUPPRESSIONS)},
    "extensions": [".py", ".mpy"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: The strict execution entry points for microcontroller boot sequences.
    "exact_matches": ["boot.py"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, boot sequence files, and the MicroPython package installer (mip) configs.
    "discriminators": ["boot.py", "mip.json", "upip"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for embedded discovery and cross-compilation.
    "shebangs": ["micropython", "mpy-cross"],
    # Instantly claims any .py file utilizing embedded electronics networking or GPIO libraries
    #
    # #3132: the hardware-library list alone only reaches a firmware project's
    # driver layer. Its telemetry/protocol/support modules import nothing from
    # it, so they fell through to ecosystem gravity and locked to `python`
    # (7 of 14 files in the crucible's meow_turtle project). Two additions,
    # both MicroPython-exclusive, so precision is unchanged:
    #   * the `micropython` module itself -- `micropython.const()` /
    #     `@micropython.native` is the language's own API and has no CPython
    #     counterpart;
    #   * the `u`-prefixed standard library (`utime`, `ujson`, `ubinascii`,
    #     `uasyncio`, ...), which is MicroPython's reduced-stdlib naming
    #     convention. CPython ships none of these, so the bare `u` prefix is
    #     safe to anchor -- but it is enumerated rather than matched as
    #     `u\w+` so an ordinary local module (`utils`, `ui`) cannot trip it.
    "internal_discriminator": re.compile(
        r"^[ \t]*(?:import|from)\s+(?:"
        r"machine|board|microcontroller|busio|digitalio|analogio|usb_hid|neopixel|rp2|esp32|pyb|wifi|socketpool"
        r"|micropython"
        r"|utime|ujson|uos|ubinascii|usocket|ussl|uselect|uasyncio|uctypes|uerrno|uhashlib|uheapq|uio|urandom"
        r"|ure|ustruct|uzlib|ucollections|ubluetooth|ucryptolib|umqtt"
        r")\b",
        re.M,
    ),
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Uses '#' for line-level literature; multi-line literature
    # (docstrings) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "line_exclusive",
    # Local receiver types for the call resolver (`app = FastAPI()` -> `app.post()`
    # is FastAPI.post). A top-level helper flag, not a `rules` pattern (#2806).
    "calls_out_receiver_types": True,
    # The code a module runs at import (`app = FastAPI()`, `@app.post(...)`) becomes a
    # `__global_context__` bucket, as in Mode D, so its calls are recorded.
    "module_level_unit": True,
    # Decorator edges: a decorated function -> each decorator applied to it.
    "decorator_edges": True,
    # Reference edges: a function -> each function it uses as a value (a callback).
    "reference_edges": True,
    # #3545/#3544: imports resolve by Python's own module rule (see python.py).
    "package_init_file": "__init__.py",
    # `_dependency_capture` groups (dots, names...) of `from <dots> import a, b` (see python.py).
    "relative_import_groups": (1, 2, 3),
    # IMP-PY-025: import syntax inside a string literal is text, never an edge.
    "imports_skip_string_literals": True,
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "in",
                "not",
                "and",
                "or",
                "elif",
                "is",
                "yield",
                "lambda",
                "del",
                "with",
                "raise",
                "from",
                "as",
                "else",
                # #3361: `assert` is a statement keyword here; it left the global
                # set because C's assert macro IS a call.
                "assert",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. EXCLUDES raise (Error Exits).
        "branch": re.compile(
            r"\b(?:if|elif|for|while)\b|\belse\b(?=[ \t]*:)"  # #9624: ternary `else` is not a decision
            # #8034: `match`/`case` are soft keywords: count only the statement (line start, a subject,
            # a `:` on the line), never `re.match(...)`, `x.case`, `match = ...` or `match.group(1)`.
            + r"|(?m:^[ \t]*(?:match|case)\b(?![ \t]*[=:.,)\]])(?=[^\n]*:))"
        ),
        "short_circuit": re.compile(r"\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks of functions/lambdas. Bounded negation to prevent ReDoS.
        # #1199: the parameter list is now captured in its own group
        # (group 1 for def/lambda-with-parens, group 2 for bare
        # lambda params) instead of only ever being reachable via
        # group(0), which used to include the "def name"/"lambda"
        # keyword prefix -- that prefix supplied a spurious extra
        # whitespace-split token that overcounted every zero/one-arg
        # signature by +1 downstream in detector.py's args-counter.
        # Group 1's body also steps over one level of nested parens
        # (the same bounded one-level-nesting idiom RULE 11 already
        # uses for square brackets above) so a default value that's
        # itself a call, e.g. `def f(x=foo(1, 2), y=3):`, doesn't
        # truncate the capture at the default's own closing paren and
        # silently drop every parameter after it.
        "args": re.compile(
            r"(?:async[ \t]+)?def[ \t]+(\w+)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))|\blambda\b[ \t]*([^:]*):",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: _private (encapsulation) and Final (Immutability).
        "structural_boundaries": re.compile(
            r"\b(def|class|return|import|from|as|with|pass|continue|break|yield|await|assert|del|global|nonlocal|type)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # ONLY executable logic blocks. EXCLUDES classes. Steps safely over hardware decorators.
        "func_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]+){0,5}(?:async[ \t]+)?def[ \t]+(\w+)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t]*\(",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]+){0,5}class[ \t]+([a-zA-Z_]\w*)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?(?:[ \t]*\(([^)]*)\))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # Hardware watchdogs and standard Python safety checks.
        # C3 twin-parity with python (#2852 lesson). Fixes b.py: bare except x2 → 0.
        # #9625: `finally` is owned by `cleanup` (python twin); `try` counts once.
        "safety": re.compile(
            r"\b(try|assert|machine\.WDT|isinstance|issubclass|hasattr|alloc_emergency_exception_buf)\b|\bexcept\s+(?!(?:Base)?Exception\b)[A-Za-z_]\w*"
            # #12186: the python twin's non-finite checks and asyncio loop handler.
            + "|"
            + _PY_NONFINITE
            + "|"
            + _PY_EXC_HANDLER
        ),
        # 7. safety_bypasses (Unsafe Constructs: swallowed errors, wildcard imports, blocking sleeps)
        # Bare excepts and blocking the event loop (detrimental in embedded async).
        # #8010: `pass` counts only as `except ...: pass` (the python twin); a bare `pass` is structural.
        "safety_bypasses": re.compile(
            r"except\b[^\n:]*:[ \t]*(?:\n[ \t]*)?pass\b|except\s*[:\n]|except\s+(?:Base)?Exception|from\s+[\w.]+\s+import\s+\*|\btime\.sleep(?:_ms|_us)?\b"
            + _PY_OPT_OUTS,
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Hardware resets and raw memory pokes. EXCLUDES TODO (debt) and print (print_hits).
        # #2878 contract C1a: the os-level exits join (python twin parity).
        # #12189: python's vocabulary (`_PY_RISK`) plus the `machine` calls.
        "high_risk_execution": re.compile(
            r"\b(machine\.reset|machine\.deepsleep|machine\.bootloader|machine\.disable_irq)\b|" + _PY_RISK
        ),
        "_scope_filters": {
            "high_risk_execution": "outside_literals+typed_receiver",
            "bitwise_ops": "outside_literals+python_bitwise_per_operator",
        },
        "_typed_receivers": {"high_risk_execution": {"r_proc": _PY_PROCESS_TYPES}},
        # 9. io (I/O & Network Boundaries)
        # Hardware Peripherals (I2C, SPI, UART, Pin) and Networking.
        "io": re.compile(
            r"\b(open|Pin|I2C|SPI|UART|ADC|PWM|RTC|SDCard|I2S|WLAN|LAN|socket|usocket|uos\.mount|aiohttp)\b"
        ),
        # 10. api (Public / Exported Surface)
        # Implicit public defaults (undercased root defs) + explicit exports.
        "api": re.compile(
            r"^[ \t]*(?:async[ \t]+)?def\s+[^_]\w+|^[ \t]*class\s+[^_]\w+|^__all__[ \t]*=",
            re.M,
        ),
        # 11. flux (State Mutation)
        # State mutation including hardware value toggling.
        "state_mutation": re.compile(
            # #2817: count a plain assignment statement (`x = v`, `obj.attr = v`,
            # `d[k] = v`) as a write -- see python.py for the space-before-`=` black
            # anchor, the `==`/kwarg/default/annotated exclusions, and why re.M.
            #
            # Hardware-toggle arm (#2765 contract corollaries 3 & 4): a call by
            # itself is not a write -- a read is not a write, and a token another
            # rule owns is not a second signal.
            #   * `.value(` is BOTH getter and setter in MicroPython/CircuitPython:
            #     `pin.value(1)` writes, `pin.value()` reads. Require a non-empty
            #     argument so the getter (`if pin.value() == 0`, `x = pin.value()`)
            #     is not miscounted -- the `x = ...` case still counts once via the
            #     assignment arm above, not twice.
            #   * `.on()/.off()/.high()/.low()/.toggle()` are the no-arg imperative
            #     write forms; require empty parens so a parameterised `.on(evt, cb)`
            #     -- an event SUBSCRIPTION owned by `events`/`listeners` -- does not
            #     read as a mutation.
            # #9596: an augmented assignment (`x += 1`, `d[k] |= v`, `x **= 2`, no-space `x+=1`) rewrites existing state
            # too. Only `=` needs the space anchor (kwarg `x=1`); an operator-prefixed `=` is never a kwarg.
            r"(?:^|;)[ \t]*"
            + _HEADER
            + r"(?:"
            + _UNPACK_LVALUE
            + r"[ \t]+=|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]\n]{0,80}\])*(?:[ \t]+=|[ \t]*(?:\*\*|//|<<|>>|[-+*/%@&|^])=))(?![=])(?![^\n(]{0,300},[ \t]*(?=\n|\Z))"
            r"|\bglobal\b|\bnonlocal\b|\b(?:self|cls)\.\w+[ \t]*=(?!=)|:=|(?:\.\w+)?(?<!\bos)\.(?:append|appendleft|extend|update|setdefault|pop|popleft|popitem|remove|discard|add|insert|clear|sort|reverse)\s*\("
            r"|\bdel[ \t]+[\w.]{1,100}[ \t]*\["  # #12170: python twin
            r"|\.value\s*\(\s*[^)\s]|\.(?:on|off|high|low|toggle)\s*\(\s*\)"
            # #12191: peripheral setters (PWM, ADC, DAC). With no argument they are getters.
            r"|\.(?:duty|duty_u16|duty_ns|freq|atten|width|write_u16)[ \t]*\([ \t]*[^)\s]",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: a statement's shape (`(...)`, an assignment, a trailing `:`, or `import a.b [as c]`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|class|import|if|for|while|try|print|machine\\.Pin",
                marker="#",
                extra=r"[^\n]{0,400}:[ \t]*(?m:$)|[ \t]+[\w.]+(?:[ \t]+as[ \t]+\w+)?[ \t]*(?m:$)",
            )
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2658: Match full docstring span as a single bounded body so
        # """ counts as doc=1, not 2. Unterminated delimiters fail safely.
        "doc": re.compile(
            r'"""[\s\S]{0,15000}?"""|\'\'\'[\s\S]{0,15000}?\'\'\'|:param|:return|:raises|:type|#\s*Pin[ \t]*=|#\s*GPIO'
        ),
        # 14. test (Testing & Assertions)
        # BUG FIX: `test_` was wrapped inside the shared `\b(...)\b` group.
        # `_` is a word character, so the trailing `\b` after `test_` demands
        # a NON-word character immediately follow -- never true for the
        # standard pytest convention (`test_login`, `test_parse_url`), where
        # more word characters always continue the name. Only a bare,
        # standalone trailing "test_" (unrealistic) ever matched. Anchored
        # as `def[ \t]+test_` instead (matches python's own fix for the
        # identical trap), dropping the trailing `\b` so it fires on the
        # realistic `def test_<name>` shape.
        # #2852 contract C1: the assert statement is the runtime guard -- safety's hit (#2626 applied to the twin)
        # #9623: an import line naming a framework, and a dotted chain (`unittest.mock`), are one site each (as python)
        "test": re.compile(
            r"(?m:^)[ \t]*(?:from|import)[ \t]+[^\n]{0,300}?\b(?:unittest|pytest|setUp|tearDown|Mock)\b[^\n]{0,300}"
            r"|\b(?:unittest|pytest|setUp|tearDown|Mock)(?!\w)(?:\.\w{1,60}){0,6}"
            r"|def[ \t]+test_"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            # #12170: as `python`, plus MicroPython's own thread start and hardware timer. `Lock` / `allocate_lock` are `sync_locks`'.
            _PY_CONCURRENCY
            + r"|\bstart_new_thread[ \t]*\(|\bTimer\.init\b|\b(?:tim|timer)\w{0,10}\.init[ \t]*\(|\buasyncio\.(?:run|gather|wait_for)[ \t]*\("
        ),
        # 16. ui_framework (UI / View Components)
        # Framebuffers and embedded OLED/TFT drivers.
        "ui_framework": re.compile(
            r"\b(framebuf|ssd1306|st7789|ili9341|epaper|lvgl|display|text|fill|pixel|show|scroll)\b"
        ),
        # 17. closures (Closures / Anonymous Functions)
        "closures": re.compile(r"\blambda\b"),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract: the twin of python's rule -- `global x` anchored to the
            # statement, `locals()` out (corollary 5), `sys.argv` in.
            r"^[ \t]*global[ \t]+[A-Za-z_]|\bglobals\(\)|\b(?:sys\.path|sys\.modules|sys\.argv|os\.environ)\b",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        # Generic decorators. (Specific ASM/Viper optimizations moved to Metaprogramming/inline_asm).
        "decorators": re.compile(
            r"^[ \t]*@(?!(?:micropython\.viper|micropython\.asm|micropython\.native))[\w.]+",
            re.M,
        ),
        # 20. generics (Generics / Type Parameters)
        # QUADRATIC BLOWUP FIX: `[^\]]*` was unbounded. On a run of
        # repeated unclosed openers (e.g. "List[List[List[..."), each
        # "List[" occurrence is a fresh search start; at every one the
        # engine greedily consumes to end-of-string then backtracks
        # character-by-character looking for a "]" that never appears,
        # O(n) work per start position across O(n) start positions, for
        # O(n^2) total. Confirmed empirically (~4x runtime per size
        # doubling at n=2000/4000/8000/16000 on a "List[" * n payload).
        # Bounded to {0,300}; real generic parameter lists don't get
        # remotely that long. Post-fix scaling is linear (~2x/doubling).
        "generics": re.compile(
            r"\b(?:List|Dict|Set|Tuple|Optional|Union|Any|Callable|Sequence|Iterable)\[[^\]]{0,300}\]"
            # PEP 695 declaration-site type-parameter lists (#9609).
            r"|\b(?:def|class)[ \t]+\w+[ \t]*\[[^\]]{1,200}\]|^[ \t]*type[ \t]+\w+[ \t]*\[[^\]]{1,200}\][ \t]*=",
            re.M,
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # QUADRATIC BLOWUP FIX: the 3 negated-class quantifiers were
        # unbounded -- on a long run of unclosed brackets/braces/parens
        # (e.g. "((((((..."), each opening char is tried as a match
        # start, and each attempt scans to the end of the string looking
        # for "for" + closer, for O(n^2) total. Bounded to {0,500}; real
        # comprehensions don't get remotely that long.
        "comprehensions": re.compile(
            r"\[[^\]]{0,500}\bfor\b[^\]]{0,500}\]|\{[^}]{0,500}\bfor\b[^}]{0,500}\}|\([^)]{0,500}\bfor\b[^)]{0,500}\)"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        # Math, complex arrays, and ulab (MicroPython's NumPy). #12195: `abs` is a utility, a site in no language (owner
        # ruling 2026-12-28).
        "scientific": re.compile(
            r"\b(math|cmath|ulab|numpy|ndarray|struct\.pack|struct\.unpack|bin|hex|oct|sin|cos|tan)\b"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # High Cognitive Load: Dunder methods and Viper/Native emitters.
        "reflection_metaprogramming": re.compile(
            r"__(?:getattr|setattr|new|call|dict|dir|import)__|@micropython\.(?:viper|native)\b|\b(?:getattr|setattr|hasattr)\b"
        ),
        # 24. import (Dependency Inclusions)
        # #2875 contract: twin parity with python -- the loader calls join the anchored
        # statement form (a `from`/`import` after `;` counts, as in python).
        "import": re.compile(
            r"(?:^|;)[ \t]*(?:import|from)[ \t]+[\w.]+|\b__import__[ \t]*\(|\bimportlib\.import_module[ \t]*\(", re.M
        ),
        # python parity: `from . import a` names the submodule a, so the dots (group 1) and the names
        # (group 2 parenthesized, group 3 on one line) are captured together; `import a, b` keeps both.
        # Line-start anchored, so prose and `.. directive` lines are not read.
        "_dependency_capture": re.compile(
            r"^[ \t]*from[ \t]+(\.{1,16})[ \t]+import\b[ \t]*(?:\(([\w \t\n,]{1,4000})\)|([A-Za-z_][\w \t,]{0,1000}))|"
            r"^[ \t]*from[ \t]+([\w.]+)(?=[ \t]+(?:import\b|\\))|"
            r"^[ \t]*import[ \t]+([\w.]+(?:[ \t]*,[ \t]*[\w.]+)*)",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 python parity: __author__, `.. moduleauthor::`, `:author:` docinfo, keyed lines; `owner: T` annotations are not tags
        "ownership": re.compile(
            r"(?m)^[ \t]*__author__[ \t]*=[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*\.\.[ \t]+(?:module|section)author::[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:#+|:)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # QUADRATIC BLOWUP FIX: the SPEC alternative's `\d+` was
        # unbounded and directly precedes `[^\]]*`, an ALSO-unbounded
        # class whose character set overlaps it (digits satisfy both).
        # On a long run of digits with no closing "]" (e.g.
        # "[SPEC-" + "1" * n), `\d+` greedily consumes them all, then
        # backtracks one digit at a time while `[^\]]*` re-consumes the
        # released digit and re-fails to find "]" -- classic adjacent
        # overlapping-quantifier O(n^2). Confirmed empirically (~4x
        # runtime per size doubling at n=2000/4000/8000/16000). Bounded
        # `\d+` to `\d{1,10}` (no realistic ticket ID needs more digits)
        # and `[^\]]*` to `{0,300}`; post-fix scaling is immeasurably
        # fast even at n=32000.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # Lightweight web servers (Microdot, Picoweb).
        # BUG FIX: `@app\.get`/`@app\.post` are `@`-prefixed -- the
        # shared leading \b could only fire when a word char
        # immediately preceded the `@`, never true for how route
        # decorators are actually written. Never matched at all.
        "ssr_boundaries": re.compile(
            r"\b(?:microdot|picoweb|MicroWebSrv|tinyweb|render_template|Response)\b|@app\.get|@app\.post"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # Hardware interrupts and async event flags.
        "events": re.compile(
            r"\b(irq|Pin\.irq|Timer\.irq|machine\.enable_irq|trigger|set_callback|Event\.set|schedule)\b"
        ),
        # 33. dependency_injection
        "dependency_injection": None,  # MicroPython strictly follows imperative wiring due to RAM limits.
        # 34. macros
        # MicroPython's const() acts as a compile-time macro.
        "macros": re.compile(r"\bconst\s*\([^)]+\)"),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        # Pointer manipulation enabled by Viper/uctypes.
        "pointers": re.compile(
            r"\b(uctypes\.addressof|uctypes\.bytearray_at|ptr8|ptr16|ptr32|machine\.mem8|machine\.mem16|machine\.mem32)\b"
        ),
        # 36. memory_alloc
        "memory_alloc": re.compile(r"\b(bytearray|memoryview|alloc_emergency_exception_buf)\b"),
        # 37. inline_asm (The Bare Metal)
        "inline_asm": re.compile(r"@(?:micropython\.asm_thumb|micropython\.asm_xtensa|rp2\.asm_pio)\b"),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(logging|logger|ulogging|syslog)\.(?:info|error|warn|warning|debug|trace|critical|exception)\b"
            # #8863: `import lib.logging as log` / `self._log.warn(..)` receivers
            r"|\b_?log\.(?:info|error|warn|warning|debug|trace|critical|exception)\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(r"\b(print|input)\s*\("),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\b(int|str|float|list|dict|set|tuple|bool|bytes|cast)\b\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|"
            + _PY_BYTES_TEXT
            # #12203: conversion calls
            + r"|"
            + _PY_CONVERSION_CALL
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(r"\b(raise|quit|exit|sys\.exit|abort)\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(r"\b(time\.sleep|asyncio\.sleep|Thread\.join)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": _PY_BITWISE_OPS,  # #12200: the python twin
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: the python twin; creating a lock (`_thread.allocate_lock()`) is not a site (owner ruling 2026-12-26).
            r"(?<![pP]ool)\.acquire[ \t]*\(|(?<![vV]iew)\.release[ \t]*\([ \t]*\)|\bfcntl\.(?:flock|lockf)[ \t]*\(|\bfcntl\.fcntl[ \t]*\([^()\n]{0,120}\bF_(?:OFD_)?SETLK|\bmsvcrt\.locking[ \t]*\(|\.notify_all[ \t]*\("
            r"|\bwith[ \t]+(?:[\w.]{0,100}[._])?(?:r?lock|mutex|sem|semaphore|cond|condition|\w{0,60}(?:Lock|Mutex|Semaphore|Condition))\d{0,3}(?:_\w{1,40})?(?:\[[^\]\n]{0,80}\]|\([^()\n]{0,120}\))?[ \t]*(?:[:,]|as\b)"
            r"|(?:[eE]vent|[cC]ond(?:ition)?|[bB]arrier|[lL]atch|\bcv|_cv|not_empty|not_full)\w{0,20}\.(?:wait|wait_for|notify)[ \t]*\(|[eE]vent\w{0,20}\.set[ \t]*\([ \t]*\)"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # #11125: the frozen types count at their call, not as a type name (python twin: `x: frozenset[str]`, `isinstance(x, frozenset)`).
        "immutability_locks": re.compile(
            r"\b(?:Final|immutable)\b|\b(?:frozenset|mappingproxy|MappingProxyType)(?=[ \t]*\()"
            r"|\bdataclass[ \t]*\([^()]{0,300}?\bfrozen[ \t]*=[ \t]*True\b"
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"\b(?<!def )(close|__exit__|del|gc\.collect|cleanup)\b\s*\(|\bfinally\s*:"  # #9625 python twin
            # #12170: the twin's `with` region and file removal, and MicroPython's own peripheral release `.deinit()`
            r"|\bwith\s+[\w.]+\s*(?:\(|:|\bas\b)|\bos\.(?:remove|unlink|rmdir)[ \t]*\(|\.deinit[ \t]*\("
            r"|\bdel\s+(?![\w.]{1,100}[ \t]*\[)[\w.]"  # #12170: `del x`; `del d[k]` is a write (C5b)
            # #12188 python twin: MicroPython's `uos` removal, async close, a radio's disconnect, C6 timer cancel
            r"|\buos\.(?:remove|unlink|rmdir)[ \t]*\(|(?<!def )\baclose[ \t]*\(|\.disconnect[ \t]*\("
            r"|(?:[tT]imer|[sS]ubscription)\w{0,40}\.cancel[ \t]*\("
        ),  # #2888 C1: `def close(self):` declares (python twin)
        # 47. encapsulation (Private Scope: private/static/_name)
        # #2766: declaration-position only (python twin parity) -- the bare-word form
        # counted every usage of a private name.
        "encapsulation": re.compile(
            # dunders are the public protocol surface, excluded (python twin parity).
            r"^[ \t]*(?:async[ \t]+)?def[ \t]+(?!__\w+__[ \t]*\()_\w+"
            r"|^[ \t]*class[ \t]+(?!__\w+__\b)_\w+"
            r"|^(?!__\w+__[ \t]*=)_[a-zA-Z_]\w*[ \t]*=(?!=)"
            r"|self\.(?!__\w+__[ \t]*=)_\w+[ \t]*=(?!=)",
            re.M,
        ),
        # 48. listeners (Event Listeners / Observers)
        # Waiting for state broadcast via hardware IRQs or event listeners.
        "listeners": re.compile(r"\.irq\(|handler=|callback="),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(pytest\.mark\.skip|unittest\.skip)\b" + _PY_TEST_SKIPS),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Embedded Python Specifics) ---
        # auth_middleware (#3004): contract-level absence. Single-tenant
        # microcontroller target: no OS identity, no session, no auth framework.
        "auth_middleware": None,
        # cryptography (#4108): the same import pack as python (`import hashlib` in boot.py);
        # the dialect never carried it. hardware_bridge stays unowned: machine.Pin/I2C ride on `io` (#2898).
        "cryptography": PY_CRYPTOGRAPHY,
        "serialization_parsing": re.compile(r"\b(?:u?json\.(?:loads?|dumps?)|ustruct\.pack|ustruct\.unpack)\b"),
        "regex_execution": re.compile(r"\b(ure\.compile|ure\.search|ure\.match|ure\.sub)\b"),
        "time_date_logic": re.compile(r"\b(utime\.sleep_ms|utime\.ticks_ms|utime\.ticks_diff|machine\.RTC)\b"),
        # #2898: the peripheral handles (machine.Pin/I2C/UART, network.WLAN, busio.I2C)
        # removed -- io's tokens (its rule already counts them). A socket is the one
        # genuine process/host boundary this dialect has.
        "ipc_rpc_bridges": re.compile(
            PY_IPC_BRIDGES
            # #12204: MicroPython / CircuitPython sockets and pools, uasyncio streams, ffi, ESP-NOW peers and websockets
            + r"|\busocket\.socket\b|\bsocketpool\.SocketPool[ \t]*\(|\bpool\.socket[ \t]*\("
            r"|\buasyncio\.(?:open_connection|start_server)[ \t]*\(|\bffi\.(?:open|func)[ \t]*\("
            r"|\b(?:aio)?espnow\.(?:AIO)?ESPNow[ \t]*\(|\b(?:espnow|esp_now|enow)\.a?send[ \t]*\("
            r"|\buwebsockets\.(?:client\.)?connect[ \t]*\("
        ),
        # system_config_mutation (#3084): contract-level absence. same surface
        # as python: stdlib winreg exists but crucible incidence is 0; host
        # config is otherwise file I/O or subprocess (their owners').
        "system_config_mutation": None,
    },
}
