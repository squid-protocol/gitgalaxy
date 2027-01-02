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
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import CALLS_OUT_FSHARP, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement
from .._tree_and_bytes import DOTNET_BYTES_TEXT, DOTNET_TREE_DELETE

_NAME = r"([" + ID_START + r"][" + ID_CONTINUE + r"']*)"
_MODS = (
    r"(?:(?:rec|inline|private|internal|public|mutable)[ \t]+)*(?!(?:rec|inline|private|internal|public|mutable)[ \t])"
)
_GENERIC = r"(?:<[^>\n]{0,200}>)?"
# What opens a named, parameterised unit: `let` / `and` (module functions and local helpers; a capitalised
# `and` name is a type's `and Foo(x) =`, never a function, but `let ACCEPTED x =` is one, #9200) or a `member` / `override` / `default`
# (an optional self identifier, `this.`, steps over; `member val` is a field, not a method).
_UNIT_PREFIX = (
    r"(?:(?:let[ \t]+"
    + _MODS
    + r"|and[ \t]+"
    + _MODS
    + r"(?!["
    + CAPITAL
    + r"]))"
    + r"|(?:static[ \t]+)?(?:member|override|default)[ \t]+(?!val\b)"
    + _MODS
    + r"(?:["
    + ID_START
    + r"]["
    + ID_CONTINUE
    + r"']*\.)?)"
)
_DOTTED = r"[" + ID_START + r"][" + ID_CONTINUE + r"'.]*"
_TRIVIA = r"(?:[ \t]|//[^\n]*)*"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "F# 9 (nullness, computation expressions, units of measure, active patterns)",
        "last_updated": "2026-10-19",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # Source, signature files and F# Interactive scripts. ".fs" is also a GLSL fragment shader and a Forth
    # file, so it is listed in extensions_needing_discriminator below and in COLLISION_FREQUENCIES
    # (_lens_config.py): F# owns it only on proof.
    "extensions": [".fs", ".fsi", ".fsx"],
    # Claims ".fs" only on content proof (internal_discriminator, tried at Tier 2). It is neither a lexical nor a
    # gravity candidate for it, so a GLSL or Forth ".fs" stays unmapped exactly as before (#5622's precedent).
    "extensions_needing_discriminator": [".fs"],
    "exact_matches": [],
    # ".fsproj" is the project manifest that anchors an F# ecosystem (csharp's ".csproj" precedent).
    "discriminators": [".fsi", ".fsx", ".fsproj"],
    # COLLISION RESOLUTION ONLY, for ".fs": declarations GLSL and Forth never write. A column-0 `module X` /
    # `namespace X`, an `open A.B`, a `let name args =` binding, `match ... with`, a `type T =` header, an
    # attribute line, or the pipe / reverse-pipe operators. `: name ... ;` (Forth) and `void main()` (GLSL)
    # match none of them.
    "internal_discriminator": re.compile(
        r"^(?:module|namespace)[ \t]+(?:rec[ \t]+|private[ \t]+|internal[ \t]+|public[ \t]+)*[A-Za-z_][\w.]*[ \t]*(?:=[ \t]*)?\r?$"
        r"|^[ \t]*open[ \t]+(?:type[ \t]+)?[A-Z][\w.]*[ \t]*\r?$"
        r"|^[ \t]*let[ \t]+(?:(?:rec|inline|private|internal|public|mutable)[ \t]+)*[a-z_][\w']*[^\n=;]{0,200}="
        r"|^[ \t]*match[ \t][^\n]{1,200}[ \t]with[ \t]*\r?$"
        r"|^[ \t]*type[ \t]+(?:private[ \t]+|internal[ \t]+)?[A-Za-z_][\w']*(?:<[^>\n]{0,100}>)?[^\n=]{0,100}=[ \t]*\r?$"
        r"|^[ \t]*\[<[A-Z]\w*[^\n]{0,100}>\]"
        r"|[ \t]\|>[ \t]|[ \t]<\|[ \t]",
        re.M,
    ),
    "shebangs": [],
    # F# uses `//` line comments and nested `(* *)` blocks: the `recursive_block_fsharp` family (#9558).
    "lexical_family": "recursive_block_fsharp",
    # #10126: `open` names a declared module, never a file (core/fsharp_modules.py).
    "imports_follow_fsharp_declarations": True,
    "rules": {
        "calls_out": CALLS_OUT_FSHARP,
        # Keywords that a `(` or an argument can follow: never calls.
        "_calls_out_ignore": frozenset(
            {
                "if",
                "elif",
                "then",
                "else",
                "match",
                "with",
                "when",
                "while",
                "for",
                "to",
                "downto",
                "do",
                "in",
                "of",
                "let",
                "use",
                "fun",
                "function",
                "type",
                "new",
                "member",
                "override",
                "default",
                "abstract",
                "static",
                "inherit",
                "yield",
                "return",
                "lazy",
                "assert",
                "upcast",
                "downcast",
                "and",
                "or",
                "not",
                "begin",
                "end",
                "try",
                "finally",
                "exception",
                "module",
                "namespace",
                "open",
                "val",
                "mutable",
                "interface",
                "rec",
                "extern",
                "delegate",
                "struct",
                "class",
                "base",
                "global",
                "inline",
                "private",
                "internal",
                "public",
                "null",
                "true",
                "false",
            }
        ),
        # A keyword, `->` or `|` inside a string literal is not a decision.
        "_scope_filters": {"branch": "outside_literals"},
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: if/elif, match, guards, loops, and match ARMS (a leading `|` whose line carries the arrow;
        # a union case `| A of int` has none, so a type declaration is not counted as a decision).
        "branch": re.compile(r"\b(?:if|elif|match|when|for|while)\b|^[ \t]*\|(?![|\]}])[^\n]*->", re.M),
        # #12592: `&&` / `||`, each a whole operator token (so not `&&&`, `|||`, `||>`, `<||` or `[||]`). Not the
        # address-of `&&x` (see `safety_bypasses`), nor an operator passed as a value, `(&&)`.
        "short_circuit": re.compile(
            r"(?<![!%&*+\-./<=>?@^|~$:])"
            r"(?:&&(?<![(=,;\[]&&)(?<![(=,;\[] &&)(?<!<-&&)(?<!<- &&)|(?<!\[)\|\||(?<=\[)\|\|(?!\]))"
            r"(?![!%&*+\-./<=>?@^|~$:}])(?![ \t]{0,4}\))"
        ),
        # args: group 1 is a parenthesised, comma-separated parameter list (`member x.Add(a, b)`,
        # `let f(a, b) =`), counted by commas; group 2 is a curried list (`let f a (b: int) =`,
        # `member _.Run x y =`), routed to the shared pattern-list counter (a parenthesised pattern is one).
        "args": re.compile(
            r"^[ \t]*"
            + _UNIT_PREFIX
            + _NAME
            + _GENERIC
            + r"\(((?:[^()\n]|\([^()\n]*\))*)\)"
            + r"|^[ \t]*"
            + _UNIT_PREFIX
            + _NAME
            + _GENERIC
            + r"[ \t]+((?:\([^()\n]+\)|[^\s=:|()]+)(?:[ \t]+(?:\([^()\n]+\)|[^\s=:|()]+))*)[ \t]*(?::[^=\n]*)?=(?!=)",
            re.M,
        ),
        "_args_bare_body_groups": {2},
        "_args_pattern_list_groups": {4},
        "structural_boundaries": re.compile(
            r"\b(?:module|namespace|type|let|in|and|do|begin|end|then|of|with|exception|inherit|interface|class|struct)\b"
        ),
        # func_start: a `let` / `let rec` / `let inline` / `and` binding, or a `member` / `override` / `default`,
        # that takes at least one parameter (a bare `let x = 1` and `member val` are values; a `let x : int = 3`
        # annotation and a property's `with get` are not parameter lists). A capitalised `and` name is a
        # type's primary constructor (a capitalised `let` is a function). A parameter list that starts on the next, indented line (`let f\n    (x: int) =`, Fantomas style, #9200) is seen; operator names (`let (+) a b`) are not.
        "func_start": re.compile(
            r"^[ \t]*"
            + _UNIT_PREFIX
            + _NAME
            + r"(?="
            + _GENERIC
            + r"(?![ \t]+with\b)(?:\(|[ \t]+[^\s=:|]|[ \t]*\r?\n[ \t]+\())",
            re.M,
        ),
        # class_start: `type` (record, union, class, interface, abbreviation), `module`, `namespace`,
        # `exception`, and the `and` of a mutually recursive type group.
        "class_start": re.compile(
            r"^[ \t]*(?:(?:type|module|namespace|exception)[ \t]+(?:rec[ \t]+|private[ \t]+|internal[ \t]+|public[ \t]+|inline[ \t]+)*"
            r"|and[ \t]+(?=[" + CAPITAL + r"]))" + r"(" + _DOTTED + r")",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # safety (Defensive Checks: assert/try/guards): try, the handled-absence arm (`None ->`) and the Option / Result / TryX combinators.
        "safety": re.compile(
            # #12170: also `assert` (C1 in every language, ruling 2026-12-28), `isNull`, `defaultArg`, overflow-checked `Checked.` arithmetic, the
            # handled-failure arm `Error e ->` and an unhandled-exception hook.
            r"\b(?:try|TryParse|TryGetValue|tryParse|tryFind|tryHead|tryItem|tryPick|isNull|defaultArg|"
            r"Option\.(?:defaultValue|defaultWith|bind|map|orElse|ofObj)|Result\.(?:bind|map|mapError|defaultValue|defaultWith))\b"
            r"|\bNone[ \t]*->|\bError[ \t]+(?:[a-z_][\w']{0,60}|\([^()\n]{0,120}\))[ \t]*->|\bassert(?=[ \t]*[(\w])|\bChecked\.\w|\bUnhandledException\.Add"
        ),
        # safety_bypasses (Unsafe Constructs: partial accessors, warning suppression): partial accessors, a defaulted null and warning suppression.
        "safety_bypasses": re.compile(
            # #12170: also `.Value` on an option-named receiver, a raw-memory reinterpretation (ruling 2026-12-28), a handler that drops every
            # exception (`with _ -> ()`) and an `Error _ -> ()` arm.
            r"\b(?:Option\.get|List\.(?:head|tail|last|item|exactlyOne)|Seq\.(?:head|last|item|exactlyOne)"
            r"|Array\.(?:head|last|exactlyOne)|Unchecked\.defaultof)\b|^[ \t]*#nowarn\b"
            r"|(?:(?<=[oO]pt)|(?<=[oO]ption)|\bmaybe\w*+)\.Value\b"
            r"|\bUnsafe\.(?:As|AsRef|AsPointer|Add|Read|Write)|\bMemoryMarshal\.[A-Z]\w*|\bNativePtr\.(?:ofNativeInt|ofVoidPtr|ofILSigPtr)\b"
            r"|\bwith\s{1,40}+(?:\|[ \t]*+)?_\w*+[ \t]*+->\s{0,40}+(?:\(\)|None\b|null\b|false\b|\"\")|\bError[ \t]++_\w*+[ \t]*+->\s{0,40}+\(\)",
            re.M,
        ),
        # high_risk_execution: forceful aborts of the process.
        "high_risk_execution": re.compile(
            # #12170: `exit` applied, not passed as a value (C2); also `FailFast`, a program started, an assembly or native library loaded, and an F#
            # script evaluated.
            r"\b(?:Environment\.(?:Exit|FailFast)|failwith|failwithf|Process\.Start|Assembly\.(?:Load|LoadFrom|LoadFile|UnsafeLoadFrom)"
            r"|NativeLibrary\.(?:Load|TryLoad)|(?:EvalInteraction|EvalExpression|EvalScript)(?:NonThrowing)?)\b"
            r"|(?<![\w.'])exit(?=[ \t]*\(|[ \t]+[\d\-a-z])(?![ \t]+(?:in|then|with|and|of|do|else)\b)"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|" + DOTNET_TREE_DELETE + r"|\bShell\.(?:cleanDirs?|deleteDirs?|CleanDirs?|DeleteDirs?|rm_rf)\b"
        ),
        "io": re.compile(
            # #12170: `stdout` / `stderr` are the console, debug_prints' alone (ruling 2026-12-27); reading the console stays. Also writer, HTTP
            # and database calls and memory-mapped files.
            r"\b(?:File|Directory)\.[A-Z]\w*|\b(?:StreamReader|StreamWriter|FileStream|BinaryReader|BinaryWriter"
            r"|HttpClient|WebClient|TcpClient|TcpListener|Socket|SqlConnection|NpgsqlConnection|stdin)\b"
            r"|\bConsole\.(?:ReadLine|ReadKey|Read|In|OpenStandardInput)\b|\bMemoryMappedFile\.[A-Z]\w*"
            r"|\b\w{0,40}(?:[wW]riter|[sS]tream)\.(?:Write|WriteLine|Flush)(?:Async)?[ \t]*\(|\.(?:ReadToEnd|ReadLine|ReadToEndAsync|ReadLineAsync)[ \t]*\("
            r"|\.(?:GetStringAsync|GetByteArrayAsync|GetStreamAsync|GetAsync|PostAsync|PutAsync|PatchAsync|DeleteAsync|SendAsync|PostAsJsonAsync|GetFromJsonAsync)[ \t]*[(<]"
            r"|\.(?:ExecuteNonQuery|ExecuteReader|ExecuteScalar)(?:Async)?[ \t]*\("
        ),
        # api: file-level `module` / `namespace` headers, and `val` declarations of a signature file.
        "api": re.compile(
            r"^(?:module|namespace)[ \t]+(?:rec[ \t]+)?"
            + _DOTTED
            + r"|^[ \t]*val[ \t]+(?:(?:inline|mutable|private|internal|public)[ \t]+)*"
            r"[" + ID_START + r"][" + ID_CONTINUE + r"']*[ \t]*:",
            re.M,
        ),
        # state_mutation: a statement that writes into existing state: `x <- v`, `this.X <- v`, `a.[i] <- v`,
        # a ref cell's `x := v`. A `let mutable` declaration is not a write.
        # #11125: `<-` and `:=` write wherever the statement starts (after `->`, `then`, `;`), and are no other token;
        # a longer operator that only contains them is not one.
        "state_mutation": re.compile(
            # #12170: also atomic writes, an in-place container or builder call that stands as a statement (alone or piped to `ignore`; an immutable
            # `Map.Add` returns its result), and the array and buffer writers. `x.Click.Add(fun ..)` subscribes, a metric `counter.Add` records.
            r"(?<![<\-|~!?])(?:<-(?![-<=>|])|:=(?!=))|\b(?:incr|decr)\b"
            r"|\bInterlocked\.(?:Increment|Decrement|Add|Exchange|CompareExchange|And|Or)\b"
            r"|\bArray\.(?:Sort|Reverse|Clear|Fill|Copy|Resize|fill|blit|set|sortInPlace\w{0,6})\b|\bBuffer\.(?:BlockCopy|MemoryCopy)\b"
            r"|(?:(?<![^\n])|(?<=->)|(?<=\bthen)|(?<=\bdo)|(?<=;))[ \t]*+(?!\w{0,60}(?:[cC]ounter|[hH]istogram)\.)[a-z_]\w{0,60}(?:\.\w{1,60}){0,6}(?<!UnhandledException)"
            r"\.(?:Add|AddRange|TryAdd|Clear|Remove|RemoveAt|RemoveAll|Insert|Enqueue|Dequeue|TryDequeue|Push|Pop|Append|AppendLine|AppendFormat|Sort|Reverse|UnionWith|ExceptWith)[ \t]*\((?![ \t]*fun\b)(?=(?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,80}\)){0,120}\)){0,160}\)?[ \t]*(?:$|;|\|>[ \t]*ignore\b|//))",
            re.M,
        ),
        # #7207: a statement's shape (`(...)`, an assignment, `if .. then`, `match .. with`, `printfn "..."`, a trailing `=`
        # after `let`/`type`/`module Name`, a dotted or capitalised `open Ns`), not just the keyword; `///` is a doc line.
        "dead_code": re.compile(
            commented_keyword_statement(
                "let|type|module|open|member|printfn|match|if",
                block=False,
                extra=r"(?<=if)[^\n]{0,300}?[ \t]then[ \t]*(?m:$)"
                r"|(?<=match)[^\n]{0,300}?[ \t]with[ \t]*(?m:$)"
                r'|(?<=printfn)[ \t]+"'
                r"|(?<=let)[^\n]{0,300}?=[ \t]*(?m:$)"
                r"|(?:(?<=type)|(?<=module))[ \t]+[A-Z]\w*(?:<[^>\n]{0,100}>)?[ \t]*=?[ \t]*(?m:$)"
                r"|(?<=open)[ \t]+[A-Z]\w*(?:\.\w+)*[ \t]*(?m:$)",
            ),
            re.M,
        ),
        # doc: XML doc comments and the `(** *)` doc block.
        "doc": re.compile(r"^[ \t]*///|\(\*\*(?=[ \t\r\n])", re.M),
        "test": re.compile(
            # #12170: also the framework's `open` line, fixture attributes, FsUnit's `should`, Unquote and Moq doubles (ruling 2026-12-28).
            r"\[<(?:Fact|Theory|Test|TestCase|TestFixture|Property|SetUp|TearDown|OneTimeSetUp|OneTimeTearDown|TestMethod|TestClass|TestInitialize|TestCleanup|Tests)\b[^\]\n]*>\]"
            r"|\b(?:testCase|testList|testProperty|testAsync|testTask|testSequenced|failtestf?|Expect\.[a-z]\w*|Assert\.[A-Z]\w*|FsCheck)\b|\bCheck\.Quick"
            r"|^[ \t]*open[ \t]+(?:Xunit|Expecto|NUnit\.Framework|FsUnit|Swensen\.Unquote|Moq|NSubstitute)\b|\|>[ \t]*should\b|(?<![\w.'])test[ \t]*<@|\bMock<|\bMock\.Of\b",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170: a sleep blocks its own thread (thread_sleeps') and an atomic or a semaphore is sync_locks' (reading of 2026-12-26). A timer is a
            # deliberate dual with thread_sleeps (2026-12-11).
            r"\b(?:async|task|backgroundTask)[ \t]*\{|\b(?:MailboxProcessor|Async\.[A-Z]\w*|Task\.[A-Z]\w*"
            r"|Parallel\.[A-Z]\w*|Thread(?!\.(?:Sleep|SpinWait|CurrentThread|MemoryBarrier)\b)|ThreadPool)\b|(?<!\w)(?:PeriodicTimer|Timer)[ \t]*\("
        ),
        "ui_framework": re.compile(
            r"\b(?:Elmish|Feliz|Fabulous|Bolero|FuncUI|Avalonia|ReactDOM|System\.Windows\.Forms|Giraffe\.ViewEngine)\b"
        ),
        # closures: `fun x -> ...`, `function | ...` and the F# 8 `_.Prop` shorthand.
        "closures": re.compile(r"\bfun\b(?=[^\n]{0,200}->)|\bfunction\b|\(_\.[" + ID_START + r"]"),
        "globals": re.compile(
            r"^let[ \t]+(?:(?:private|internal)[ \t]+)?mutable\b"
            r"|\bEnvironment\.(?:GetEnvironmentVariables?|GetCommandLineArgs|CurrentDirectory)\b|\bfsi\.CommandLineArgs\b",
            re.M,
        ),
        "decorators": re.compile(r"\[<[A-Za-z_][^\]\n]{0,200}>\]"),
        # generics: type variables (`'T`, `^T`); a character literal `'a'` is excluded by the closing quote.
        "generics": re.compile(
            r"(?<!["
            + ID_CONTINUE
            + r"'])'[A-Za-z_]["
            + ID_CONTINUE
            + r"]*(?!["
            + ID_CONTINUE
            + r"'])|\^[A-Z]["
            + ID_CONTINUE
            + r"]*\b"
        ),
        "comprehensions": re.compile(
            r"\[\|?[ \t]*(?:for|yield)\b|\bseq[ \t]*\{|\b(?:List|Seq|Array)\.(?:map|collect|choose|filter)\b|\|>"
        ),
        "scientific": re.compile(
            # #12170: not the utilities `Math.Abs`, `Round`, `Min`, `Max`, `Floor`, `Ceiling`, `Truncate` (ruling 2026-12-28); also Random, BigInteger,
            # the System.Numerics types and Plotly.NET.
            r"\b(?:MathNet|MathF?\.(?!(?:Abs|Round|Min|Max|Floor|Ceiling|Truncate|Clamp|Sign|DivRem)\b)[A-Z]\w*|Complex|Matrix|Vector|Numerics|BigInteger|Random"
            r"|Vector[234]|Matrix3x2|Matrix4x4|Quaternion|Plotly|sin|cos|tan|exp|sqrt|log|log10|sinh|cosh|tanh|atan2?|asin|acos)\b"
        ),
        "reflection_metaprogramming": re.compile(
            # #12170: member lookups, invocations and dynamic reads and writes; the namespace names `Reflection` and `Quotations` on an `open` line are
            # import's.
            r"\b(?:typeof|typedefof|nameof|GetType|Activator\.CreateInstance|FSharpType|FSharpValue"
            r"|ReflectedDefinition|MakeGenericType|MakeGenericMethod)\b|<@@?|@@?>"
            r"|\.(?:GetMethods?|GetProperties|GetProperty|GetFields?|GetConstructors?|GetMembers?|GetInterfaces|GetCustomAttributes?|GetGenericArguments|GetGenericTypeDefinition"
            r"|IsAssignableFrom|IsSubclassOf|IsInstanceOfType|InvokeMember|CreateDelegate)[ \t]*[(<]|\bAssembly\.Get\w{1,30}"
            r"|\b\w{0,30}(?:[mM]ethod(?:Info)?|[cC]tor|[cC]onstructor|\bmi)\.Invoke[ \t]*\(|\b\w{0,30}(?:[pP]rop|[pP]roperty|[fF]ield|Info|\bpi|\bfi)\.(?:Get|Set)Value[ \t]*\("
        ),
        "import": re.compile(r"^[ \t]*open[ \t]+(?:type[ \t]+)?" + _DOTTED, re.M),
        "_dependency_capture": re.compile(r"^[ \t]*open[ \t]+(?:type[ \t]+)?(" + _DOTTED + r")", re.M),
        "ownership": re.compile(
            r"^[ \t]*(?:///?|\(\*+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*\))[ \t]*)?$"
            r"|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*\))[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:spec-[0-9]+|audit|rfc)\]", re.I),
        "ssr_boundaries": re.compile(
            r"\b(?:Giraffe|Saturn|Suave|Falco|Bolero|HttpHandler|HttpContext|WebPart|WebHostBuilder|routef?)\b"
        ),
        "events": re.compile(
            # #12170: also raising an event, `DelegateEvent`, and the RabbitMQ and Kafka client calls.
            r"\b(?:(?:Event|Observable)(?!\.(?:add|subscribe)\b)|IEvent|DelegateEvent|IObservable|RemoveHandler|CLIEvent|MailboxProcessor|ProducerBuilder|ConsumerBuilder)\b"
            r"|\.(?:Trigger|BasicPublish|BasicPublishAsync|ProduceAsync)\b"
        ),
        "dependency_injection": re.compile(
            r"\b(?:IServiceProvider|AddSingleton|AddScoped|AddTransient|GetRequiredService|GetService|ServiceCollection|IOptions|Autofac)\b"
        ),
        # macros: F# has no macros; the preprocessor and script directives are its compile-time surface.
        "macros": re.compile(r"^[ \t]*#(?:if|else|elif|endif|nowarn|warnon|light|r|load|I|time)\b", re.M),
        # pointers: native addresses: the pointer and native-int types, `fixed`, the address-of `&&x` (where an
        # expression starts; elsewhere `&&` is boolean), and the `Marshal` calls that take or give an address.
        # `byref` / `inref` / `outref` are managed references; `stackalloc` is memory_alloc's (#11125).
        "pointers": re.compile(
            r"\b(?:nativeptr|NativePtr|nativeint|unativeint|voidptr|IntPtr|UIntPtr|fixed)\b"
            r"|\bMarshal\.(?:Read\w*|Write\w*|PtrToString\w*|PtrToStructure|StructureToPtr|Copy"
            r"|GetFunctionPointerForDelegate|GetDelegateForFunctionPointer|UnsafeAddrOfPinnedArrayElement)\b"
            r"|(?:(?<=[(=,;\[])|(?<=<-))[ \t]{0,8}&&(?=[A-Za-z_])"
        ),
        "memory_alloc": re.compile(
            # #12170: releasing memory is cleanup's alone (ruling 2026-12-29).
            r"\b(?:stackalloc|Marshal\.(?:AllocHGlobal|AllocCoTaskMem|ReAllocHGlobal|ReAllocCoTaskMem)|NativeMemory\.(?!Free|AlignedFree)[A-Z]\w*"
            r"|ArrayPool|Array\.zeroCreate|GC\.Collect)\b"
        ),
        # inline_asm: FSharp.Core's inline IL, `(# "ldlen" arr : int #)`.
        "inline_asm": re.compile(r"\(#[ \t]*\"[^\"\n]{0,200}\""),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27), not the type names `ILogger`, `TelemetryClient` and `ActivitySource`. Also a meter's
            # instruments and an Activity's spans, tags and events.
            r"\b(?:Log\.(?:Information|Warning|Error|Debug|Verbose|Fatal)|[lL]ogger\.Log\w*|LogInformation|LogWarning|LogError|LogDebug|LogCritical|LogTrace)\b"
            r"|\b_?logger\.(?:Information|Warning|Error|Debug|Verbose|Fatal)\b"
            r"|\.(?:StartActivity|SetTag|AddTag|AddEvent|TrackEvent|TrackMetric|TrackException|TrackTrace|TrackDependency|TrackRequest)[ \t]*\("
            r"|\b\w{0,40}(?:[cC]ounter|[hH]istogram)\.(?:Add|Record)[ \t]*\("
        ),
        "debug_prints": re.compile(
            # #12170: also the console's two stream handles, by either spelling.
            r"\b(?:printfn|printf|eprintfn|eprintf|dprintfn|Console\.(?:(?:Error|Out)\.)?Write(?:Line)?|Debug\.Write(?:Line)?|Trace\.Write\w*)\b"
            r"|\bfprintfn?[ \t]+(?:stderr|stdout)\b|(?<![\w.])(?:stderr|stdout)\.Write(?:Line)?\b"
        ),
        "explicit_casts": re.compile(
            # #12170: also a reinterpretation, a site of both families (ruling 2026-12-28).
            r"\b(?:unbox|downcast|upcast|box)\b|:\?>|:>"
            r"|\b(?:int|int8|int16|int32|int64|uint8|uint16|uint32|uint64|float|float32|double|single|decimal|byte|sbyte|char|nativeint|unativeint|bigint)[ \t]*\("
            r"|\bUnsafe\.As\b|\bMemoryMarshal\.(?:Cast|AsBytes|Read)\b|\bNativePtr\.(?:ofNativeInt|ofVoidPtr)\b"
            # #12203: a conversion function applied without parentheses (`int x`, `string n`) or piped to (`|> int`). After
            # `:` or `of`, or before a postfix type name (`int list`), the word is a type and not a call.
            r"|(?<![\w'.:`<])(?<!: )(?<!of )(?:int|int16|int32|int64|uint16|uint32|uint64|float|float32|double|single|decimal|byte|sbyte|char|string|bigint)"
            r"[ \t]+(?!(?:list|option|voption|array|seq|ref|lazy|set|when|and|with|then|else|in|of|is|as|or)\b)(?=[\w\"$@(])"
            r"|(?:\|>|>>|<<|<\||\b(?:List|Seq|Array)\.map)[ \t]*(?:int|int64|float|decimal|byte|char|string)\b(?![ \t]*[.(\[<])"
            r"|\benum<[^<>\n]{1,60}>"
            # #12203: collection conversions, .NET parse and Convert calls, and ToString().
            r"|\b(?:List|Seq|Array|Set|Map)\.(?:toList|toArray|toSeq|ofList|ofArray|ofSeq)\b"
            r"|\b(?:Int16|Int32|Int64|UInt16|UInt32|UInt64|Byte|Char|Single|Double|Decimal|Boolean|DateTime|DateTimeOffset|TimeSpan|Guid|Enum|Version)"
            r"\.(?:Try)?Parse(?:Exact)?\b"
            r"|\bConvert\.(?:To\w{1,30}|FromBase64\w{0,20}|ChangeType)\b"
            # `override this.ToString() =` defines the method.
            r"|(?<!override this)(?<!override x)(?<!member this)(?<!member x)\.ToString[ \t]*\([ \t]*\)"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|" + DOTNET_BYTES_TEXT
        ),
        "panics_and_aborts": re.compile(
            # #12170: also `FailFast` and a test's own failure call.
            r"\b(?:failwithf?|raise|reraise|invalidOp|invalidArg|nullArg|exit|Environment\.(?:Exit|FailFast)|Assert\.Fail|failtestf?)\b"
        ),
        "thread_sleeps": re.compile(
            # #12170: also the timers (ruling 2026-12-11), a wait with a time limit and a deferred cancel.
            r"\b(?:Thread\.Sleep|Async\.Sleep|Task\.Delay|Thread\.SpinWait)\b|(?<!\w)(?:PeriodicTimer|Timer)[ \t]*\(|\.CancelAfter[ \t]*\("
            r"|\.WaitOne[ \t]*\((?![ \t]*\))|\bMonitor\.Wait[ \t]*\([^(),\n]{1,80},"
        ),
        "bitwise_ops": re.compile(r"&&&|\|\|\||\^\^\^|~~~|<<<|>>>"),
        "sync_locks": re.compile(
            # #12170: calls and the `lock` expression; a lock's type or construction is no site (rulings 2026-12-26). `.Wait` /
            # `.Release` also belong to tasks and handles, so they need the primitive's name in the receiver.
            r"\b(?:Monitor\.(?:Enter|Exit|TryEnter|Wait|Pulse|PulseAll)|Interlocked\.[A-Z]\w*|Volatile\.(?:Read|Write)"
            r"|Thread\.(?:MemoryBarrier|VolatileRead|VolatileWrite)|WaitHandle\.(?:WaitAll|WaitAny|SignalAndWait))\b"
            r"|\.(?:(?:Try)?Enter(?:Read|Write|UpgradeableRead)Lock|Exit(?:Read|Write|UpgradeableRead)Lock|ReleaseMutex"
            r"|WaitOne|SignalAndWait)[ \t]*\("
            # The receiver name ends with the primitive's word at a word or camel-case boundary (`dbLock`, not `clock`).
            r"|(?:(?<![a-zA-Z])(?:sem|semaphore|mutex|lock|gate|throttle|latch|barrier|event|signal)"
            r"|Sem|Semaphore|Mutex|Lock|Gate|Throttle|Latch|Barrier|Event|Signal)(?:Slim|_?[0-9]{1,3})?"
            r"\.(?:Wait|WaitAsync|Release|Set|Reset|Signal|AddCount)[ \t]*\("
            r"|[sS]pin\w{0,30}\.(?:Enter|TryEnter|Exit)[ \t]*\("
            r"|\block[ \t]*(?:\(|[" + ID_START + r"])"
        ),
        # immutability_locks: bindings are immutable by default (the ambient guarantee has no site); the explicit
        # forms are `[<Literal>]`, `[<IsReadOnly>]` and the read-only collection interfaces.
        "immutability_locks": re.compile(r"\[<(?:Literal|IsReadOnly)>\]|\bIReadOnly[A-Za-z]+\b"),
        "cleanup": re.compile(
            # #12170: also file and directory removal and the unmanaged frees.
            r"\b(?:use|using|finally|IDisposable)\b|\.(?:Dispose|Close|DisposeAsync)\b|\b(?:File|Directory)\.Delete\b"
            r"|\bMarshal\.(?:FreeHGlobal|FreeCoTaskMem|FreeBSTR)\b|\bNativeMemory\.(?:Free|AlignedFree)\b|\bNativeLibrary\.Free\b"
        ),
        "encapsulation": re.compile(r"\b(?:private|internal)\b"),
        # #12201: `ObserveOn` / `SubscribeOn` pick a scheduler and `RemoveHandler` unhooks: none registers. A bare
        # `.Add` counts only with a lambda or on an event-named member (`list.Add(x)` is a collection).
        "listeners": re.compile(
            r"\b(?:AddHandler|Subscribe|addEventListener)\b|\b(?:Event|Observable)\.(?:add|subscribe)\b"
            r"|\.Add[ \t]{0,4}\([ \t]{0,4}fun\b"
            r"|\.(?:Click|Elapsed|Tick|[A-Z]\w{0,40}(?:Changed|Clicked|Press|Pressed|Received|Completed|Exit|Closed|Closing|Opened|Exception))\.Add\b"
            r"|\.add_[A-Z]\w{0,40}[ \t]{0,4}\(|\bPosixSignalRegistration\.Create\b"
            r"|(?:\bct|[Tt]oken)\.(?:Unsafe)?Register[ \t]{0,4}\("
            r"|\.On(?:<[^<>\n]{1,80}>)?[ \t]{0,4}\([ \t]{0,4}\""
            r"|\.on[a-z]{3,30}[ \t]{0,4}<-[ \t]{0,4}(?!null\b)(?=[^ \t\n])"
        ),
        "test_skip": re.compile(r"\[<Ignore\b|\bSkip[ \t]*=|\b(?:ptestCase|ptestList|ptestProperty|ptestAsync)\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (F# specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:requiresAuthentication|requiresRole|requiresRoleOf|mustBeAdmin|authorize|JwtBearer|UseAuthentication"
            r"|UseAuthorization|SignInAsync|SignOutAsync|ClaimsPrincipal|PasswordHasher|Rfc2898DeriveBytes|BCrypt)\b"
            r"|\[<Authorize\b"
        ),
        "serialization_parsing": re.compile(
            r"\b(?:JsonSerializer|JsonConvert|JsonProvider|CsvProvider|XmlProvider|XmlSerializer|BinaryFormatter"
            r"|Thoth\.Json|System\.Text\.Json|Newtonsoft\.Json|MessagePack|Decode\.fromString|JsonValue|XDocument)\b"
        ),
        "regex_execution": re.compile(r"\b(?:Regex|RegularExpressions|MatchCollection)\b"),
        "time_date_logic": re.compile(
            r"\b(?:DateTime|DateTimeOffset|TimeSpan|TimeZoneInfo|Stopwatch|DateOnly|TimeOnly|NodaTime)\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Process\.Start|ProcessStartInfo|NamedPipeServerStream|NamedPipeClientStream|WebSocket|ClientWebSocket"
            r"|DllImport|Grpc|SignalR|HubConnection|RabbitMQ|Kafka)\b"
        ),
        "system_config_mutation": re.compile(
            r"\b(?:Environment\.SetEnvironmentVariable|Directory\.SetCurrentDirectory|Registry\.SetValue|RegistryKey\.SetValue)\b"
        ),
    },
}
