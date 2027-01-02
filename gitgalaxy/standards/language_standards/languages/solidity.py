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

from .._shared_patterns import CALLS_OUT_C_STYLE, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# `emit EventName(...)` and `revert Pkg.ErrorName(...)` emit events / revert with custom errors
# rather than calling a function; only the event/error name is blanked so argument calls stay.
_SOLIDITY_EVENT_OR_ERROR = re.compile(
    r"\b(?:emit|revert)[ \t]+(?:[A-Za-z_]\w*\.){0,4}(?P<pat>[A-Za-z_]\w*)(?=[ \t]*\()"
)
# `event Name(...)` / `error Name(...)` declare, they do not call (#10707: the contract-level unit sees them).
_SOLIDITY_EVENT_OR_ERROR_DECL = re.compile(r"\b(?:event|error)[ \t]++(?P<pat>[A-Za-z_]\w*+)(?=[ \t]*+\()")
# Solidity call options (`target.call{value: v, gas: g}(data)`): blank `{...}` (when it holds no
# nested call) to spaces so `CALLS_OUT_C_STYLE` sees `call   (data)` with its receiver intact.
_SOLIDITY_CALL_OPTIONS = re.compile(r"(?<=\w)\{[^{}()\n]{1,200}\}(?=[ \t]*\()")
_SOLIDITY_ASSEMBLY_START = re.compile(r"\bassembly\b[ \t]*(?:\"[^\"]*\"[ \t]*)?(?:\([^()\n]{0,120}\)[ \t]*)?\{")


def _blank_solidity_assembly(text: str) -> str:
    """Blank inline Yul `assembly { ... }` blocks (preserving newlines) because Yul EVM opcodes
    (`mload`, `add`, `call`, `staticcall`, `invalid`, ...) are inline assembly, not Solidity calls."""
    if "assembly" not in text:
        return text
    out: list[str] | None = None
    pos = 0
    n = len(text)
    while (m := _SOLIDITY_ASSEMBLY_START.search(text, pos)) is not None:
        brace = m.end() - 1
        depth = 0
        j = brace
        while j < n:
            ch = text[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
        if out is None:
            out = list(text)
        for k in range(brace + 1, min(j - 1, n)):
            if out[k] != "\n":
                out[k] = " "
        pos = j
    return text if out is None else "".join(out)


def _blank_solidity_non_calls(text: str) -> str:
    def _blank(m: "re.Match[str]") -> str:
        raw = m.group(0)
        lo, hi = m.start("pat") - m.start(), m.end("pat") - m.start()
        return raw[:lo] + " " * (hi - lo) + raw[hi:]

    text = _blank_solidity_assembly(text)
    text = _SOLIDITY_EVENT_OR_ERROR.sub(_blank, text)
    text = _SOLIDITY_EVENT_OR_ERROR_DECL.sub(_blank, text)
    if "{" in text:
        text = _SOLIDITY_CALL_OPTIONS.sub(lambda m: " " * len(m.group(0)), text)
    return text


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Solidity 0.8.20+ (Smart Contracts / Foundry / Hardhat)",
        "last_updated": "2026-04-01",
        "blueprint_version": "",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Solidity contracts and library files.
    "extensions": [".sol"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Solidity compiles to EVM bytecode; no extensionless scripts exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Hardhat, Truffle, and Foundry configurations acting as gravitational anchors.
    "discriminators": [
        "hardhat.config.js",
        "hardhat.config.ts",
        "truffle-config.js",
        "foundry.toml",
        "remappings.txt",
    ],
    # EXECUTION SIGNATURES: Smart contracts are compiled; no shebangs exist.
    "shebangs": [],
    # UPGRADED: Maps to Family 1 (Standard C-Style)
    # Rationale: Solidity strictly adheres to C-style line (//) and block (/* */) comments.
    "lexical_family": "standard_block",
    # #3660: `import "./x.sol"` / `"../x.sol"` is resolved from the importing file's
    # directory only (solc's own rule); one naming no scanned file draws no import
    # edge. TOP LEVEL, never inside `rules` (#2806).
    "relative_imports_are_exact": True,
    # #10718: any other path with a directory is read as written (remappings, a project
    # root, a package in the repository), never searched for by file name.
    "imports_follow_solidity_paths": True,
    # #10715: an `import` after a `;` inside a string is text. Comments are stripped before the capture.
    # TOP LEVEL, never inside `rules` (#2806).
    # The closing quote is optional so an unclosed one is read once, not once per later quote.
    "import_skip_literal_spans": r"\"(?:[^\"\\\n]|\\.)*+\"?|'(?:[^'\\\n]|\\.)*+'?",
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        "_calls_out_rewrite": _blank_solidity_non_calls,
        # #3359 (contract C2): keywords, special forms, and primitive type casts / `type(T)`, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "returns",
                "assembly",
                "override",
                "mapping",
                "emit",
                "revert",
                "address",
                "bool",
                "string",
                "bytes",
                "payable",
                "type",
                "uint",
                "int",
                *(f"bytes{i}" for i in range(1, 33)),
                *(f"uint{i}" for i in range(8, 257, 8)),
                *(f"int{i}" for i in range(8, 257, 8)),
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: Decisions that split flow. Includes Solidity 0.6+ try/catch.
        # #2545: `return` removed -- was phantom-counting every early-return function as a
        # branch with no real decision point. No checked sibling language counts bare
        # `return` as branch. Moved to `structural_boundaries` below instead, matching the
        # java/c/rust/go/csharp/kotlin/apex/powershell/zig convention -- not just deleted,
        # since solidity had no other rule tracking it. Corpus impact: solidity branch 19
        # (planted 3, +280%) -> exact.
        # #12170: Yul's switch counts as C's does: the head and each arm.
        "branch": re.compile(
            r"\b(if|else|for|while|do)\b|\?|\b(?:switch|case)[ \t]+[^\s;{}][^;{}\n]{0,120}(?=\{|\n)|\bdefault[ \t]*\{"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments). Captures parameters for functions, errors, events, and modifiers.
        # Bounded `{0,50}` to prevent ReDoS on massive tuple returns or complex signatures.
        # #1209: parameter-list span wrapped in its own capture group in
        # both alternatives (was only reachable via group(0), the whole
        # match including the "function"/"modifier"/name prefix) so
        # detector.py's counter isolates just "(...)" -- the whole-match
        # fallback overcounted every zero/one-arg signature by +1 the same
        # way Python's did (#1199). Name group added to the first
        # alternative too, purely so existing extraction tests keep
        # passing.
        "args": re.compile(
            r"\b(?:function|modifier|error|event)\s+([a-zA-Z_]\w*\s*)?(\([^)]{0,500}\))|\b(?:constructor|fallback|receive)\s*(\([^)]{0,500}\))"
        ),
        # 3. structural_boundaries (Structural Keywords). Structural boundaries defining scope and data definitions.
        # #2545: `return` added here (moved out of `branch` above) -- matches the
        # java/c/rust/go/csharp/kotlin/apex/powershell/zig convention of tracking `return`
        # as a structural boundary, not a branch.
        "structural_boundaries": re.compile(
            r"\b(pragma|import|contract|interface|library|struct|enum|type|mapping|address|uint\d*|int\d*|bytes\d*|bool|string|return|break|continue|try|catch)\b"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic (Functions, Modifiers, Constructors, fallback / receive).
        # #11122: an `error X(...)` or `event X(...)` declaration opens no executable block (func_start contract: "opens an
        # executable block of logic under its own name"), so neither counts; `args` still reads their parameter lists.
        # LOOKAHEAD MANDATE APPLIED: Stops exactly at the identifier name before the parenthesis.
        "func_start": re.compile(
            r"^[ \t]*(?:function|modifier)\s+([a-zA-Z_]\w*)(?=\s*\()|^[ \t]*(constructor|fallback|receive)(?=\s*\()",
            re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines structural entities (Contracts, Interfaces, Libraries, and struct / enum type declarations, class_start contract C1, #11125).
        "class_start": re.compile(
            r"^[ \t]*(?:abstract\s+)?(?:contract|interface|library|struct|enum)\s+([a-zA-Z_]\w*)(?=\s*(?:is|\{))",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards). Assertions and defensive modifier usage.
        "safety": re.compile(
            # #12170: `revert` raises, so it is panics_and_aborts' (safety contract C2)
            r"\b(require|assert|modifier|nonReentrant|onlyOwner)\b"
            # #12170: the guarded external call and its handlers, the success flag of a low-level call, OpenZeppelin's checked
            # transfer and cast libraries
            r"|\btry[ \t]+[A-Za-z_]|\bcatch\b(?=[ \t]*(?:\{|\(|[A-Z]\w{0,20}[ \t]*\())"
            r"|\bif[ \t]{0,8}\([ \t]{0,8}(?:![ \t]{0,8})?(?:ok|success)\b"
            r"|\.safe(?:Transfer(?:From|ETH)?|(?:Increase|Decrease)Allowance|Approve|Mint)[ \t]*\(|\bforceApprove[ \t]*\("
            r"|\bSafeCast\.to[UI]\w{1,12}[ \t]*\(|\.to(?:Ui|I)nt\d{1,3}[ \t]*\([ \t]*\)"
        ),
        # 7. safety_bypasses (Unsafe Constructs: unchecked, assembly, delegatecall)
        "safety_bypasses": re.compile(
            r"\b(unchecked|assembly|delegatecall)\b"
            # #12170: OpenZeppelin's bounds-check skip, and a handler that swallows the failure
            r"|\.unsafe(?:Access|MemoryAccess|SetLength)[ \t]*\(|\bcatch[ \t]{0,8}(?:\w{0,20}[ \t]{0,8}\([^()\n]{0,80}\)[ \t]{0,8})?\{\s{0,200}\}"
        ),
        # 8. danger: High-Risk Execution. Contract destruction and absolute value termination.
        # #2878 contract C1c: delegatecall runs foreign code in this contract's storage.
        "high_risk_execution": re.compile(r"\b(selfdestruct|suicide|delegatecall)\b"),
        # 9. io: I/O & Network Boundaries. EVM blockchains are closed systems. (Cross-contract calls are mapped as API/Generics).
        "io": None,
        # 10. api (Public / Exported Surface). Exposed boundaries to external wallets or contracts.
        "api": re.compile(r"\b(external|public)\b"),
        # 11. flux: State Mutation. State mutation. Captures array mutators, payable states, and explicit assignment.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `payable(x)` is a cast (corollary 3); `.push(`/`.pop(` write a storage array.
            # Line anchors are spelled as lookarounds, `(?<![^\n])` for a line start and `(?![^\n])`
            # for a line end: CodeQL reads `^` / `$` in this pattern as unmatchable.
            r"(?:(?<![^\n])|[;{}(),])[ \t]*\**[A-Za-z_]\w*(?:(?:\.|->)[A-Za-z_]\w*|\[[^\]\n]{0,80}\]|\([^()\n]{0,80}\)\.[A-Za-z_]\w*)*"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=>])(?![^\n(]{0,300},[ \t]*(?![^\n]))"
            # A tuple assignment, `(a, , b) = f()`: a tuple of declarations has a type before each name.
            r"|(?:(?<![^\n])|[;{}])[ \t]*\([ \t]*(?:(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]\n]{0,80}\])*[ \t]*)?,[ \t]*){0,8}"
            r"(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]\n]{0,80}\])*[ \t]*)?\)[ \t]*=(?![=>])"
            # Yul (`assembly`): `x := y` and `a, b := f()` write; `let x := y` declares.
            r"|(?:(?<![^\n])|[{}])[ \t]*(?:[A-Za-z_][\w.]*[ \t]*,[ \t]*){0,8}[A-Za-z_][\w.]*[ \t]*:="
            r"|[\w)\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[A-Za-z_(*]"
            r"|\.(?:push|pop)\s*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out execution flow or structural definitions.
        # #7207: a statement's shape (`function f() ... {`, `require(...)`, `uint256 x = 1;`, `contract A is B`),
        # not just the keyword: `// address the issue later` and `// if the call fails` are prose.
        "dead_code": re.compile(
            commented_keyword_statement(
                r"function|contract|if|require|uint\d*|address",
                block=False,
                extra=r"(?<=contract)[ \t]+[A-Z]\w{0,64}[ \t]+is[ \t]+[^\n]{1,100}(?m:$)",
            )
        ),
        # 13. doc: Structured Documentation. NatSpec (Ethereum Natural Specification Format).
        # BUG FIX #2672: `/**`, `///` and the NatSpec tags (`@param`,
        # `@notice`, ...) were independent alternatives, so one NatSpec
        # comment counted doc=2. Block form first (bounded 0,15000 chars
        # non-greedy span, the #2658 shape), then the line-marker form so
        # `/// @param x` is one hit per line, not two; bare tags stay last
        # so a tag outside any doc comment still counts.
        # #2882 contract C4: doc counts the block, not the author tag -- the bare `@author` tag is ownership's alone.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|@(?:param|return|dev|notice|custom|title)"
        ),
        # 14. test: Testing & Assertions. Foundry/Forge testing hooks and assertions.
        "test": re.compile(
            r"\b(?:setUp|test[A-Za-z0-9_]*|assertEq|assertTrue|assertFalse|assertGt|assertLt|vm\.expectRevert)\b"
            # #12170: the other forge-std assertions, expectations and call stubs (ruling 2026-12-28: test doubles are sites), the
            # framework imported, and a contract that inherits it
            r"|\bassert(?:NotEq|Ge|Le|ApproxEq(?:Abs|Rel)|EqDecimal)[ \t]*\("
            r"|\bvm\.(?:expect(?:Emit|Call|Partial\w{1,10}|Safe\w{1,20})|mockCall(?:s|Revert)?|mockFunction|clearMockedCalls|assume)\b"
            r"|\bimport\b[^;\n]{0,200}[\"'](?:forge-std|ds-test)/|\bcontract[ \t]+\w{1,100}[ \t]+is[ \t]+(?:[\w, \t]{0,200}[ ,\t])?(?:Test|DSTest)\b"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. EVM execution is strictly synchronous per transaction.
        "concurrency": None,
        # 16. ui_framework: UI / View Components. Solidity has no UI rendering capacity.
        "ui_framework": None,
        # 17. closures: Closures / Anonymous Functions. Solidity lacks native closures/lambdas.
        "closures": None,
        # 18. globals: Global / Shared State. Global transaction, block, and message state context variables.
        "globals": re.compile(
            r"\b(msg\.(?:sender|value|data|sig)|block\.(?:timestamp|number|chainid|coinbase|difficulty)|tx\.(?:gasprice|origin))\b"
        ),
        # 19. decorators: Decorators / Annotations. Modifiers act structurally similar to decorators.
        "decorators": None,  # Modifiers are inline in Solidity, not on preceding lines.
        # 20. generics: Generics / Type Parameters. Parameterized K/V associations.
        # Deeply supports nested mapping structures across vertical lines.
        # BUG FIX (ReDoS): the nested `[^)]+` was unbounded. Confirmed
        # quadratic scaling (0.18s/0.72s/2.86s/11.4s for n=5k/10k/20k/40k
        # -- ~4x per doubling) against a malformed/adversarial run of
        # `mapping(mapping(uint => ` tokens with no closing paren: at
        # each of the ~n candidate start positions where the outer
        # `mapping(` matches, the inner alternative's unbounded
        # `[^)]+` scans to the end of the string and fails, backtracking
        # across the whole remaining length -- O(n) work at each of
        # O(n) positions. Bounded to `{1,200}`, matching this same fix
        # shape used elsewhere in the sweep (fortran/php/shell/apex/
        # embedded_python) for "unbounded class immediately followed by
        # an often-absent literal suffix" ReDoS.
        "generics": re.compile(
            r"\bmapping\s*\([ \t\n]*[a-zA-Z0-9_]+\s*=>\s*(?:mapping\s*\([^)]{1,200}\)|[a-zA-Z0-9_]+)[ \t\n]*\)"
        ),
        # 21. comprehensions: Iterators / Comprehensions. Solidity lacks native comprehensions.
        "comprehensions": None,
        # 22. scientific: Numerical / Compute Libraries. Cryptographic hashing and elliptic curve recovery.
        "scientific": re.compile(
            r"\b(keccak256|sha256|ripemd160|ecrecover|addmod|mulmod)\b"
            # #12170 (rulings 2026-12-28): roots, powers and logarithms, by function; the two dominant math libraries are
            # OpenZeppelin's Math and PRBMath, and PRBMath's fixed-point types are the typed form
            r"|\b(?:Math|SignedMath|PRBMath\w{0,12}|FixedPointMathLib)\.(?:sqrt|cbrt|log2|log10|log256|ln|exp|exp2|pow|powu|powWad|expWad|lnWad|modExp|gm)[ \t]*\("
            r"|\b(?:UD60x18|SD59x18|UD2x18|SD1x18)[ \t]+(?:(?:public|private|internal|constant|immutable)[ \t]+){0,3}[A-Za-z_]"
            r"|\bimport\b[^;\n]{0,200}[\"'][^\"'\n]{0,200}(?:utils/math/(?:Signed)?Math\.sol|prb[-/]math\b|PRBMath)"
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Low-level assembly injections and fallback routers.
        "reflection_metaprogramming": re.compile(
            r"\b(fallback|receive|assembly|delegatecall|call|staticcall)\b"
            # #12170: a type's own name, interface id or bytecode, a function's selector, an account's code
            r"|\btype[ \t]*\([^()\n]{1,100}\)\.(?:name|interfaceId|creationCode|runtimeCode)\b|\.selector\b|\bmsg\.sig\b"
            r"|\.code(?:hash)?\b(?![ \t]*(?:=(?!=)|\())|\bextcode(?:size|hash|copy)[ \t]*\("
        ),
        # 24. import: Dependency Inclusions. Resolving dependencies across files.
        "import": re.compile(
            r"(?:^|(?<=[;}]))[ \t]*import\s+(?:(?:\{[^}]+\}|\*\s+as\s+[a-zA-Z_]\w*)\s+from\s+)?[\"'][^\"']+[\"'](?:\s+as\s+[a-zA-Z_]\w*)?;",
            re.M,
        ),
        # 24b. _dependency_capture: Graph resolution extracting exactly ONE path string.
        "_dependency_capture": re.compile(
            r"(?:^|(?<=[;}]))[ \t]*import\s+(?:(?:\{[^}]+\}|\*\s+as\s+[a-zA-Z_]\w*)\s+from\s+)?[\"']([^\"']+)[\"'](?:\s+as\s+[a-zA-Z_]\w*)?;",
            re.M,
        ),
        # 25. ownership: Authorship indicators. Strictly targets SPDX license tags and authorship notes.
        # #2882 contract: C2 the SPDX license identifier is not who is responsible (the open cell, 4 vs 1) and its alternative had no group (C3); natspec @author and keyed lines
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- 🌌 PHASE 4: EXTENDED DIMENSIONS (Specialized Sub-Equations) ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 28. private_info: Hardcoded credentials or private keys. Requires assignment.
        "hardcoded_secrets": re.compile(r"\b(private_key|secret|mnemonic|api_key)\b[ \t]*[:=]", re.I),
        # 29. spec_exposure: Map vs. Territory. ERC/EIP standards and audit tags.
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|audit)[^\]]{0,300}\]|\b(ERC-\d+|EIP-\d+)\b", re.I),
        # 31. ssr_boundaries: View Horizon.
        "ssr_boundaries": None,
        # 32. events: Pub/Sub Network. Logging state to the blockchain EVM logs.
        "events": re.compile(
            # #12170: `event X(..)` declares and publishes nothing (the contract's call form); Yul's log opcodes publish
            r"\bemit\b|\blog[0-4][ \t]*\("
        ),
        # 33. dependency_injection: Inversion of Control.
        "dependency_injection": None,
        # 34. macros: Preprocessor Hooks. (Solidity lacks macros).
        "macros": None,
        # 35. pointers
        "pointers": None,  # #12095: `memory` / `storage` / `calldata` are data-location keywords, not address syntax. Stated absence.
        # 36. memory_alloc: Explicit heap generation inside arrays or structs.
        "memory_alloc": re.compile(r"\b(new)\b"),
        # 37. inline_asm: Bare Metal Yul integration.
        # #12132: with its flags `("memory-safe")` or dialect `"evmasm"`.
        "inline_asm": re.compile(r"\bassembly\s*+(?:\([^()\n]{0,80}\)\s*+|\"[^\"\n]{0,40}\"\s*+)?\{"),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics. #12170: solidity has no logging framework (events are events'). Stated absence.
        "telemetry": None,
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output. #12170: Hardhat's / Foundry's `console.log`
        # is a bare console print (telemetry's contract sentence; debug_prints ruling 2026-12-27).
        "debug_prints": re.compile(r"\bconsole2?\.log[a-zA-Z0-9_]*\b"),
        # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #12203: `new bytes(n)` allocates; `payable(x)` / `bool(x)` cast; SafeCast / Strings / user value types convert
            r"(?<!new )\b(address|payable|bool|uint\d*|int\d*|bytes\d*)\s*\("
            r"|\.to(?:U?[Ii]nt\d{1,3}|String|HexString|ChecksumHexString)[ \t]*\("
            r"|\b[A-Z]\w*\.(?:wrap|unwrap)[ \t]*\("
            # `IERC20(token)`: a contract cast, not a declaration, event, error or base-constructor call
            r"|(?<![\w.])(?<!function )(?<!event )(?<!error )(?<!emit )(?<!revert )(?<!new )(?<!is )I[A-Z]\w*[ \t]*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w.])string[ \t]*\((?![ \t]*\))"
        ),
        # 41. panics_and_aborts (Error Exits: revert) Aborting transaction state.
        "panics_and_aborts": re.compile(r"\b(revert)\b|\binvalid[ \t]*\([ \t]*\)"),  # #12170: Yul's abort opcode
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) (EVM cannot sleep).
        "thread_sleeps": None,
        # 43. bitwise_ops (Bitwise Operations) Bitwise operations for gas optimization.
        "bitwise_ops": re.compile(r"<<|>>|\^|~|(?<!&)&(?!&)|(?<!\|)\|(?!\|)"),
        # 44. sync_locks (Resource Management & Stability)
        # #12132: the EVM runs one thread; `nonReentrant` refuses a re-entrant call and is `safety`'s. Stated absence.
        "sync_locks": None,
        # 45. immutability_locks (Immutability (const/readonly/final)) Gas-saving immutability constraints.
        "immutability_locks": re.compile(
            r"\b(constant|immutable)\b"
        ),  # #2772 C2: view/pure are purity annotations on functions, not locks on data
        # 46. cleanup (Resource Cleanup / Teardown) Deleting state variables to claim gas refunds.
        "cleanup": re.compile(r"\b(delete)\b"),
        # 47. encapsulation Access limitation to prevent external calls.
        "encapsulation": re.compile(r"\b(private|internal)\b"),
        # 48. listeners (Event Listeners / Observers) (Contracts cannot actively listen asynchronously).
        "listeners": None,
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": None,
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Solidity Specifics) ---
        # auth_middleware (#3004): OpenZeppelin AccessControl -- the role
        # modifier, query, grant and revoke calls (solidity's GRANT/REVOKE
        # analogue). `onlyOwner` stays safety's (owned there before this key)
        # and `require(msg.sender == ...)` is safety's require.
        "auth_middleware": re.compile(r"\b(?:onlyRole|hasRole|grantRole|revokeRole|renounceRole|_checkRole)[ \t]*\("),
        "serialization_parsing": re.compile(r"\b(abi\.encode|abi\.encodePacked|abi\.decode)\b"),
        "regex_execution": None,  # #12095: solidity has no regex; `keccak256(abi.encodePacked` is a hash. Stated absence.
        "time_date_logic": re.compile(r"\b(block\.timestamp|now|\d+\s+(?:days|weeks|years|hours|minutes))\b"),
        # BUG FIX: `.call{value:` and `emit\s+[A-Z]` were both inside the
        # shared \b(...)\b wrapper.
        # - `.call{value:` ends on `:` (non-word), so the trailing \b
        #   could only fire when a word char immediately followed --
        #   never true for the idiomatic spaced form
        #   `target.call{value: amount}(...)`, which is how this is
        #   always written in real Solidity.
        # - `emit\s+[A-Z]` only ever consumed a SINGLE uppercase letter
        #   (the char class has no `+`/`*`), so for any real
        #   multi-character event name (`emit Transfer(...)`) the char
        #   right after the matched letter is another word char --
        #   word-to-word is not a \b transition, so the trailing \b
        #   failed for every event name longer than one letter, which
        #   is effectively all of them.
        "ipc_rpc_bridges": re.compile(
            # #2898: `emit Event(` removed -- events' token (its rule already counts
            # emit); what stays are genuine cross-contract call boundaries.
            r"\b(?:delegatecall|staticcall|selfdestruct)\b|\.call\{value:"
        ),
        # system_config_mutation (#3084): contract-level absence. on-chain
        # execution; there is no host to configure -- contract storage writes
        # are state_mutation's.
        "system_config_mutation": None,
    },
}
