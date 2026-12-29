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

from .._shared_patterns import (
    CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)
from .java import _JVM_SYNC_CALLS, _JVM_UNSAFE_CALLS

# #12190: IDE, Sonar and CodeNarc suppressions are comments, counted from the raw text; the other arms consume strings
# and comments.
_GROOVY_RAW_SUPPRESSIONS = (
    r"(?P<hit>(?://|/\*)[ \t]*+(?:noinspection\b|NOSONAR\b|(?i:codenarc)-disable\b|CodeNarc[ \t]{1,4}disable\b))[^\n]*"
    r"|\"\"\"(?s:.*?)(?:\"\"\"|\Z)|'''(?s:.*?)(?:'''|\Z)"
    r"|\"(?:\\.|[^\"\\\n])*+\"?|'(?:\\.|[^'\\\n])*+'?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)

DEFINITION: dict[str, Any] = {
    "raw_directive_rules": {"safety_bypasses": re.compile(_GROOVY_RAW_SUPPRESSIONS)},
    "_meta": {
        "target_version": "Groovy 4.0 / Gradle 8+",
        "last_updated": "2026-03-12",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA
    "extensions": [".groovy", ".gradle", ".gvy", ".gy", ".gsh"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES
    "exact_matches": ["Jenkinsfile"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION
    "discriminators": [
        "build.gradle",
        "settings.gradle",
        "gradle.properties",
        "pom.xml",
        ".java",
    ],
    # EXECUTION SIGNATURES
    "shebangs": ["groovy"],
    # LEXICAL FAMILY
    # #11127: `import a.b.C` is .../a/b/C.groovy (or C.java), so a candidate must end in a/b/C even when it
    # is the only C: `org.junit.Assert` never binds a local x/Assert.groovy (network_risk_sensor.py).
    "import_path_mirrors_module_path": True,
    # #11127: `import static a.b.C.member` and a nested `a.b.Outer.Inner` name something inside a class
    # file; when the full name resolves to nothing the resolver retries the enclosing class.
    "imports_may_name_member": True,
    "lexical_family": "standard_block",
    # #3641: group 2 of `_dependency_capture` is a `.groovy` path a script loads from its own
    # directory (`loadScript(new File("${scriptDir}/x.groovy"))`), recorded as `./x.groovy`. A `./`
    # or `../` token is never a package.
    # #10126: groups 4 to 6 are the same thing spelled through an untyped file variable, Gradle's
    # `apply from:` and Jenkins' `load`.
    "module_path_capture_group": (2, 4, 5, 6),
    "local_import_prefixes": ("./", "../"),
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,  # #3359 C1 annotation guard; #4124 `X<T>(`
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "throw",  # #3645: a keyword here; a real function in go/matlab/haskell
                "this",
                "in",
                # #3361: statement keywords here (`assert(x)`, a constructor's
                # `super(x)`); they left the global set because C's assert macro
                # and Python's super() ARE calls.
                "assert",
                "super",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # #8912: the `?` of the safe-navigation `?.` (and safe index `?[`) is a
        # null guard on a member access, not a ternary: only a `?` not followed
        # by `.` / `[` counts (ternary `a ? b : c`; Elvis `?:` counts once).
        "branch": re.compile(r"\b(if|else|switch|case|default|for|while|in)\b|\?(?![.\[])"),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Captures standard method arguments and Groovy closures (x, y ->)
        # CRITICAL FIX: Anchored the parenthesis capture to method signatures so it
        # doesn't hallucinate every standard method call or if-statement in the file.
        # QUADRATIC BLOWUP FIX: the closure form's bare-identifier branch
        # (`[a-zA-Z_$][\w_$]*` with no \b anchor) got retried at every
        # position in a long `->`-less line -- O(n^2) (same bug found and
        # fixed in javascript's args). Bounded to {0,100}.
        # BUG FIX: the return-type stepper required an uppercase first
        # char, so lowercase primitive/void return types (`void foo()`,
        # `int add()`) never matched at all. It also excluded `,`, so
        # multi-param generic return types (`Map<String, Integer> foo()`)
        # broke after the first type param. Added a primitive-keyword
        # alternative and `,` to the class (same technique already used
        # by C#'s func_start for this exact bug class).
        # NESTED-DELIMITER FIX: the flat `[^)]*` param-list matcher broke
        # on one-level-nested calls in default values (`int y =
        # Math.max(3, 4)`), truncating at the inner `)`. Swapped for a
        # bounded one-level-nesting form.
        # BUG FIX (ambiguity sweep): despite the "CRITICAL FIX" comment's
        # claim, this had no exclusion for control-flow keywords at all,
        # so `if (x) {`, `while (x) {`, `switch (x) {`, `for (i in ...) {`,
        # `catch (Exception e) {`, and `synchronized(lock) {` were all
        # hallucinated as method parameter blocks (the condition
        # misread as an argument list). Added the same style of negative
        # lookahead func_start already uses.
        # #1209: parameter-list span wrapped in its own capture group in
        # both branches (was only reachable via group(0), the whole match
        # including the modifier/return-type/name prefix, or for
        # closures the leading "{") so detector.py's counter isolates
        # just the real parameter text -- the whole-match fallback
        # overcounted every zero/one-arg signature by +1 the same way
        # Python's did (#1199). Name group added to branch 1 too, purely
        # so existing extraction tests keep passing.
        # BUG FIX (#2782): the modifier run is `{0,10}` and the return-type run
        # `{0,3}` -- BOTH able to match zero times -- and neither branch checked
        # what FOLLOWED the parameter list, so the whole first alternative
        # degenerated to `^[ \t]*IDENT(...)`, which is equally the shape of a bare
        # call statement. Every call written on its own line (`close(conn)`,
        # `assertEquals(kit, kit)`, `implementation project(':lib')`,
        # `outputContains(output2)`) was counted as a declared parameter surface.
        # Per docs/args_rule_contract.md, `args` matches the parameters a callable
        # DECLARES; a call site CONSUMES a parameter surface, it does not publish
        # one. `args` has no downstream validator (unlike `func_start`, whose
        # `_slice_by_braces` pass re-checks every match for a real body), so the
        # anchor has to live in the regex itself.
        # Fixed by splitting the declaration form into the two shapes Groovy
        # actually has, each with its own anchor (the same four-shape menu #2773
        # used for typescript/objective-c):
        #   arm 1 (BODIED): keeps the fully-optional modifier/return-type prefix --
        #     Groovy really does declare `def entry(argv) {` and bare constructors
        #     `MyClass(Project project) {` with no prefix at all -- and anchors on
        #     the `{` that opens the body instead, via a LOOKAHEAD so group(0) still
        #     ends at the closing `)` (test_groovy_args_nested_paren_default_value_
        #     regression asserts that exact span). An optional `throws` clause is
        #     allowed between the two, as func_start's own branch 2 already does.
        #   arm 2 (BODYLESS): interface methods, `@Managed` model-rule interfaces and
        #     `abstract` property getters have no body for a `{` lookahead to reach
        #     (`Call<JiraVersion> getVersion(@Path("id") String id);`,
        #     `abstract DirectoryProperty getClasspath()`, `int getAge()`). Their
        #     terminator is `;` or nothing at all, which is exactly a bare call's
        #     terminator too -- so, as in typescript (where readmitting a bare `;`
        #     brought back thousands of call statements), the construct is named
        #     explicitly instead: this arm makes the DECLARATION TYPE mandatory and
        #     restricts it to a primitive keyword, `def`, or an uppercase-initial
        #     type name. That is what separates a real bodyless declaration from
        #     Groovy's paren-less-call DSL sugar, whose receiver is always a
        #     lowercase property name (`implementation project(':lib')`,
        #     `storePassword getReleaseKeystorePassword()`, `raw _("Dismiss")`,
        #     `srcDir file("src/json-shade/java")`) -- the same false-positive class
        #     func_start met in #2558/#2676. The `{0,2}` trailing token run keeps the
        #     multi-param generic return type working (`Map<String,` + `Integer>` are
        #     two space-separated tokens; see the return-type comment above).
        # The closure arm (`x, y ->`) is unchanged.
        # STRING-LITERAL FIX (same change): both declaration arms now check what
        # follows the parameter list, so the list has to close on the signature's
        # OWN `)`. The flat `[^()]` body stopped at any `)` inside a default value's
        # string literal (`def foo(String a = "default), with, commas") {`, the
        # pathological case in test_groovy.py) and the lookahead then failed on the
        # remaining `, ...) {`. Added quote-delimited alternatives (and dropped the
        # quotes from the plain class) so a string literal is consumed whole. The
        # alternatives have disjoint first characters, so this stays linear -- the
        # existing assert_redos_immune cases plus a 20k-quote payload all run in
        # <50 ms. The closure arm's list is untouched.
        # Measured (code stream, coding_analysis raw counts):
        #   keyword-rosetta/data/groovy: args 19 -> 13 against func_start 13 (the
        #     6 removals are exactly the 6 call sites the issue lists, and 13 is the
        #     value SPEC.md plants -- no corpus authoring change needed).
        #   language-crucible/data/groovy (306 files): args 2193 -> 1012 against
        #     func_start 883 (a/f 2.48 -> 1.15). The new set is a strict SUBSET of
        #     the old one (0 additions); of the 1172 removals, 1165 are call
        #     statements and 7 are `def (a, b) = ...` multiple-assignment
        #     destructuring, which declares locals, not parameters.
        "args": re.compile(
            # arm 1: bodied declaration -- anchored on the `{` that opens the body.
            r"^[ \t]*(?:(?:public|private|protected|static|final|def|abstract|@[A-Za-z0-9_.]+(?:\([^)]*\))?)[ \t\n]+){0,10}"
            r"(?:(?:(?:void|int|long|short|byte|char|float|double|boolean)(?:\[\])?|["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"<>\[\]?,\.]*)[ \t]+){0,3}"
            r"(?!(?:if|for|while|switch|catch|synchronized)\b)"
            r"(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*|\"[^\"]*\"|'[^']*')[ \t\n]*(\((?:[^()\"']|\"[^\"]*\"|'[^']*'|\([^()]*\))*\))"
            r"(?=[ \t\n]*(?:throws[ \t\n]+[\w.,<>$ \t\n]{0,200})?\{)"
            # arm 2: bodyless declaration (interface / abstract) -- no `{` to anchor
            # on, so the declaration type is mandatory and must be a primitive,
            # `def`, or an uppercase-initial type.
            r"|^[ \t]*(?:(?:public|private|protected|static|final|abstract|synchronized|native|transient|@[A-Za-z0-9_.]+(?:\([^)]*\))?)[ \t\n]+){0,10}"
            r"(?:(?:void|int|long|short|byte|char|float|double|boolean)(?:\[\])?|def|[A-Z][a-zA-Z0-9_<>\[\]?,\.]*)[ \t]+"
            r"(?:[" + ID_START + r"][" + ID_CONTINUE + r"<>\[\]?,\.]*[ \t]+){0,2}"
            r"(?!(?:if|for|while|switch|catch|synchronized)\b)"
            r"(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*|\"[^\"]*\"|'[^']*')[ \t\n]*(\((?:[^()\"']|\"[^\"]*\"|'[^']*'|\([^()]*\))*\))"
            r"(?=[ \t]*(?:throws[ \t\n]+[\w.,<>$ \t\n]{0,200})?[ \t]*(?:;|$))"
            # arm 3: closure parameter list (`{ x, y ->`), unchanged.
            r"|(?:\{[ \t\n]*)?(\((?:[^()]|\([^()]*\))*\)|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]{0,100}|)[ \t\n]*->",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        "structural_boundaries": re.compile(
            r"\b(def|class|interface|trait|enum|record|import|package|extends|implements|return|yield|sealed|permits|non-sealed)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # HIGHLY TUNED: Uses Negative Lookahead to explicitly ignore Gradle DSL keywords (implementation, api, task)
        # Uses Positive Lookahead (?=[ \t]*\() to stop exactly at the function name without consuming punctuation.
        # BUG FIX: same return-type stepper bug as `args` above -- lowercase
        # primitive/void return types and multi-param generic return types
        # (`Map<String, Integer> foo()`) never matched. See `args` comment.
        # BUG FIX (ambiguity sweep): `synchronized` was missing from the
        # exclusion list, so a synchronized block (`synchronized(lock) {
        # ... }`) had the identical `identifier(...) {` shape as a real
        # method and was misclassified as a method declaration named
        # "synchronized". Confirmed pre-existing (not introduced by the
        # return-type fix above); added to the exclusion list alongside
        # the other control-flow-shaped keywords.
        # #1221: func_start used to have one unified branch whose
        # annotation/modifier prefix, generic bound, and return-type
        # were all independently optional -- so a bare call statement
        # (`next();`, zero prefix tokens) satisfied the exact same
        # shape as a real signature, since (like csharp/apex before
        # their own #789/#1221 fixes) this branch never verified a
        # trailing `{`/`;` terminator either, deferring entirely to
        # the pipeline's post-hoc brace search. Unlike apex (whose
        # func_start has NO legitimate zero-prefix case, so a simple
        # prefix-presence gate sufficed) groovy also has to keep
        # matching a genuinely bare constructor shape with no
        # modifier/return-type at all (`MyClass(String arg) {`,
        # covered by test_groovy.py) *and* a fully-prefixed signature
        # with no terminator at all (`abstract Map<String, Integer>
        # calculateTotals(List<Item> items)`, covered by
        # test_groovy_strict.py's deep-signature sweep) -- so neither
        # "always require closure" (javascript's/java's fix shape) nor
        # "always require a prefix" (apex's) works alone here. Split
        # instead: branch 1 requires >=1 prefix token (merging
        # modifier/annotation/generic-bound/return-type into one
        # alternation so "at least one of any kind" is expressible as
        # a single `{1,18}` repeat) and keeps the original lenient,
        # no-terminator-required lookahead; branch 2 requires
        # PRECISELY ZERO prefix tokens and, in exchange, must close
        # its (non-nested, same bound as `args`) parameter list and
        # reach a real `{` -- `next();` has neither a prefix nor a
        # closing `{`, so it satisfies neither branch.
        # BUG FIX (tri-comparison manual verification, 2026-08-31): "def" added to
        # both branches' exclusion lookahead. Spock feature methods routinely use a
        # quoted description as the method's own name (`def "invalidates cache upon
        # change to X"() { ... }`); detector.py's brace-safety pass (needed to keep
        # string content from corrupting brace-depth counting) correctly blanks that
        # quoted span to same-length whitespace before this regex ever runs against
        # it -- but with the name gone, branch 2 (zero-prefix) then matched the bare
        # "def" keyword itself as if IT were the function's own name (nothing in its
        # exclusion list stopped it, and "def" immediately followed by the
        # now-blanked-then-real `() {` satisfies branch 2's shape exactly), so every
        # quoted-description method was misnamed literally "def" instead of being
        # silently missed. Real Groovy code can never have "def" alone (with no name
        # at all after it) as a legitimate declaration, so this costs no real
        # coverage. Confirmed via a 188-file corpus scan: after this fix, the
        # remaining "def"-named entries in the named function list dropped to zero.
        # BUG FIX (#2558): branch 1 (the >=1-prefix-token branch) treats any bare
        # identifier as a plausible type/modifier prefix, so a paren-less
        # single-argument builder call -- `raw _("Dismiss")`, Groovy's
        # optional-parens sugar for `raw(_("Dismiss"))` -- gets misread as a
        # declaration: "raw" satisfies the bare-identifier prefix, then "_"
        # immediately followed by "(" satisfies branch 1's lenient lookahead. A
        # real declaration is never named "_" in this engine's corpora, so
        # excluding it costs no coverage (same reasoning as "def" above).
        # Full-corpus scan (language-crucible groovy/, 305 files): 964 -> 961
        # branch-1 matches, all 3 removals this shape, nothing else affected.
        # BUG FIX (#2676): branch 1's bare-identifier prefix alternative had no
        # keyword guard, so a statement keyword (new/return/throw/assert/yield)
        # satisfies the prefix and the *next* identifier is captured as the
        # "function name" -- `throw new IllegalArgumentException(msg)` misreads as
        # a declaration, same for `return foo(x)` and the paren-less-call-with-
        # `new`-argument shape. Guarded the same way the name capture already is.
        # Full-corpus scan (language-crucible groovy/, 305 files): 968 -> 885
        # (-83) branch-1 matches, all genuine non-declarations; rosetta stays 13.
        "func_start": re.compile(
            r"^[ \t]*(?:"
            r"(?:(?:public|private|protected|static|final|def|abstract|@[A-Za-z0-9_.]+(?:\([^)]*\))?|<[^>]{0,100}(?:<[^>]{0,100}>[^>]{0,100}){0,5}>|(?:void|int|long|short|byte|char|float|double|boolean)(?:\[\])?|(?!(?:new|return|throw|assert|yield)[ \t\n])["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"<>\[\]?,\.]*)[ \t\n]+){1,18}"
            r"(?!(?:if|for|while|switch|catch|synchronized|new|return|class|interface|enum|trait|def|implementation|testImplementation|api|compileOnly|runtimeOnly|classpath|dependency|from|file|mavenCentral|plugins|dependencies|repositories|task|project|allprojects|subprojects|ext|_)\b)"
            r"([" + ID_START + r"$][" + ID_CONTINUE + r"$]*|\"[^\"]*\"|'[^']*')(?=[ \t\n]*\()"
            r"|"
            r"(?!(?:if|for|while|switch|catch|synchronized|new|return|class|interface|enum|trait|def|implementation|testImplementation|api|compileOnly|runtimeOnly|classpath|dependency|from|file|mavenCentral|plugins|dependencies|repositories|task|project|allprojects|subprojects|ext|_)\b)"
            r"(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*|\"[^\"]*\"|'[^']*')(?=[ \t\n]*\((?![^)]*\b["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*:(?!:))[^)]*\)[ \t\n]*(?:throws[ \t\n]+[\w.,<> \t\n]+)?[ \t\n]*\{)"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": re.compile(
            r"^[ \t]*(?:(?:public|private|protected|static|final|abstract|sealed|non-sealed|@[A-Za-z0-9_.]+(?:\([^)]*\))?)[ \t\n]+){0,10}"
            # BUG FIX (tri-comparison manual verification, 2026-08-31): the name
            # portion had no capturing group at all (pattern.groups == 0), so
            # detector.py's _resolve_class_start_match could never extract a real
            # name and silently fell back to "Anonymous_Class" for every single
            # match -- class *existence* was detected correctly (struct_class_start
            # counts were right), but the named class list was 100% synthetic
            # placeholders. Confirmed the only language in
            # _CLASS_START_NAMED_EXTRACTION_LANGS with this defect (checked all 36).
            r"(?:class|interface|trait|enum|record)\s+([" + ID_START + r"$][" + ID_CONTINUE + r"$]*)",
            re.M,
        ),
        # --- PHASE 2: RISK ENGINE (Structural Integrity) ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # C1: Optional is a type name; @Immutable is not runtime validation (twin of java.py).
        "safety": re.compile(r"\b(try|catch|finally|assert|instanceof)\b|@(?:Valid|Validated|NotNull|NonNull)"),
        # 7. safety_bypasses (Unsafe Constructs: null, broad or empty catches, unchecked casts, suppressions)
        # #12190: a null comparison (== null, != null, case null) is the guard, not the bypass (#10796's Java ruling).
        "safety_bypasses": re.compile(
            r"\bcatch\s*\([^()]{1,160}\)\s*\{\s*\}"
            r"|\([A-Z][\w.]{0,80}<(?![ \t]*\?[ \t]*>)(?:[^<>()\n;]|<[^<>()\n;]{0,80}>){1,120}>(?:\[\])*\)\s*(?!->)(?=[A-Za-z_$(])"
            r"|(?<![=!]=)(?<![=!]= )(?<!\bcase )\bnull\b(?![ \t]*[=!]=)"
            r"|catch\s*\(\s*(?:Exception|Throwable)\b|@SuppressWarnings|@SneakyThrows|@SafeVarargs\b|\.get\(\)|\bIOUtils\.closeQuietly[ \t]*\("
            r"|\bTypeCheckingMode\.SKIP\b|@(?:groovy\.transform\.)?CompileDynamic\b"
            r"|\.orElseThrow\s*\(\s*\)|\.setAccessible\s*\(\s*true\b|\.accessible[ \t]*=[ \t]*true\b|\.reinterpret\s*\("
            r"|" + _JVM_UNSAFE_CALLS
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # #2878 contract C2: bare `execute` was retrofit's `.execute().body()` and `void execute()`;
        # the GDK process spawn is `.execute()` on a string or list literal. Eval.me/GroovyShell
        # run text as code (C1b).
        "high_risk_execution": re.compile(
            r"\b(?:System\.exit|Runtime\.getRuntime\(\)\.(?:exec|halt)|Eval\.(?:me|x|xy|xyz)|GroovyShell)\s*\(|(?:\"|\'|\])\.execute\s*\("
        ),
        # 9. io (I/O & Network Boundaries)
        "io": re.compile(
            # #2841 contract C1: lowercase file/copy/sync/uri/url matched
            # ordinary identifiers and strings; the type names and Gradle's
            # file(...) call form are the io constructs.
            r"\b(File|Files|Paths|FileReader|FileWriter|Socket|Connection|ResultSet)\b|\bfile\s*\("
        ),
        # 10. api (Public / Exported Surface)
        # Groovy classes/methods are implicitly public by default, making the whole file highly exposed.
        # BUG FIX #2730 (api contract): a bare `\bpublic\b` counted the
        # access modifier ANYWHERE in the code stream -- inside a string
        # literal, a `switch` case, a dotted name -- not only where it
        # declares something. The alternatives below anchor it to the
        # declaration it modifies, per docs/api_rule_contract.md ("a
        # declaration that makes a named function or type visible outside
        # this file"). Every quantifier is bounded (Rule 5) and the modifier
        # stepper is `{0,5}`, not `*`, so the `[ \t\n]+`-separated
        # alternation cannot nest unboundedly (the ReDoS shape swift's `open`
        # alternative was already written against).
        # Measured: 16 crucible matches before, 12 after -- the four dropped
        # were prose and string literals ("Could not open the public key
        # ring.", `accepted-public-api-changes.json`, a `website/public/3.x`
        # path). Groovy declarations are implicitly public, so this rule's
        # own docstring still holds: the explicit modifier is the exception,
        # not the measure.
        "api": re.compile(
            r"\bpublic[ \t\n]+"
            r"(?:(?:static|final|abstract|synchronized|native|strictfp|transient|volatile|@[\w.]+(?:\([^)\n]{0,200}\))?)[ \t\n]+){0,5}"
            r"(?:class|interface|trait|enum|@interface|void\b|def\b"
            r"|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$.]*(?:[ \t\n]*<(?:[^<>]|<[^<>]*>){0,200}>)?(?:\[[ \t\n]*\])*[ \t\n]+["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*[({=;,]"
            r"|[" + ID_START + r"$][" + ID_CONTINUE + r"$]*[ \t\n]*\()"
            r"|@(RestController|Controller|Service|Component|Bean|RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping)\b"
        ),
        # 11. flux (State Mutation)
        # BUG FIX: the trailing bare `=` matched the first `=` of `==`,
        # miscounting every equality comparison (`result == expected`) as
        # an assignment. Added a negative lookahead to exclude `==`.
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `@Setter`/`@Data` generate accessors (corollary 2). `=~`/`==~` are regex
            # operators, not writes.
            r"(?:^|[;{}])[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>|\*\*|\?)?=(?![=~>])(?![^\n(]{0,300},[ \t]*$)"
            r"|[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
            r"|\.(?:add|addAll|put|putAll|remove|clear|push|pop|set)[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # Tuned to catch dead Gradle definitions and Groovy logic.
        # BUG FIX (Rule 12): groovy is `standard_block` (both `//` and
        # `/* */`), but this only ever fired on `//` -- every block-
        # commented-out construct (`/* class Foo {} */`) silently never
        # matched.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a Gradle dependency `implementation 'g:a:v'`, a bare
        # `class Name [extends ...]` or a dotted `import a.b.C`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|class|void|if|for|while|import|implementation|compile|api|testImplementation",
                extra=r"(?:(?<=implementation)|(?<=compile)|(?<=api)|(?<=testImplementation))[ \t]+['\"][^\n'\"]{1,200}['\"][ \t]*(?m:$)"
                r"|(?<=class)[ \t]+[A-Z]\w*(?:[ \t]+(?:extends|implements)\b[^\n]{0,200})?[ \t]*(?m:$)"
                r"|(?<=import)[ \t]+(?:static[ \t]+)?\w+(?:\.[\w*]+)+[ \t]*(?m:$)",
            )
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: pair `/**` with its closing `*/` into one bounded
        # (0,15000 chars) non-greedy span so a groovydoc block counts once,
        # not once per tag inside it (the #2658 shape). Bare tags stay last
        # so a tag outside any doc block still counts.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@param|@return|@throws|@deprecated|@see"
        ),
        # 14. test (Testing & Assertions)
        # Integrates Spock Framework keywords (given:, when:, then:, expect:) alongside JUnit.
        # BUG FIX (Rule 5): `^\s*` matches newlines in re.M mode, so the
        # Spock-label anchor could stretch across blank lines. Bounded to
        # `[ \t]*` (same-line whitespace only).
        "test": re.compile(
            # #2853 contract C1: `assert\w{1,40}\(` (was `\w*`) keeps `assertEquals(`
            # but drops groovy's parenthesized power-assert `assert(cond)` -- a
            # runtime guard, safety's. Spock block labels are untouched. Bounded so
            # a long `\w` run with no `(` can't catastrophically backtrack.
            r"@(?:Test|Before|After|BeforeEach|AfterEach|Mock)|assert\w{1,40}\s*\(|^[ \t]*(?:given|when|then|expect|setup|cleanup|where):",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(
            r"\b(synchronized|Thread|Runnable|Future|ExecutorService|Promise|Atomic["
            + ID_CONTINUE
            + r"]+|task)\b|@(?:Async|Scheduled)"
        ),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(r"\b(SwingBuilder|JFrame|JPanel|ModelAndView|ModelMap|Model|UIComponent)\b"),
        # 17. closures (Closures / Anonymous Functions)
        # REDOS FIX: `[\w\s,]+` followed by a separate trailing `\s*`
        # let both consume the same whitespace run -- an unclosed `{`
        # followed by thousands of spaces caused catastrophic
        # backtracking (confirmed hang at n=2000). Collapsed into one
        # bounded, non-overlapping class before the required `->`
        # (same technique as kotlin's closures fix).
        # BUG FIX: idiomatic paren-less trailing closures (`list.each {
        # it }`, `.collect { it * 2 }`) have no `->` at all and never
        # matched either alternative, missing Groovy's single most
        # common closure shape. Added a dot-method-call-into-brace form.
        "closures": re.compile(
            r"\.[" + ID_CONTINUE + r"]+[ \t]*\{|\{[ \t\n]*[" + ID_START + r"][" + ID_CONTINUE + r" \t\n,]{0,150}?->|->"
        ),
        # 18. globals (Global / Shared State)
        "globals": re.compile(r"\b(System\.getProperty|System\.getenv|project\.ext)\b|@Value"),
        # 19. decorators (Decorators / Annotations)
        # NESTED-DELIMITER FIX (Rule 11): the flat `[^)]*` broke on one-
        # level-nested annotation args (`@Grab(..., version=resolve())`),
        # truncating at the inner `)`. Swapped for a bounded
        # one-level-nesting form.
        "decorators": re.compile(r"^[ \t]*@[\w.]+(?:\((?:[^()]|\([^()]*\))*\))?", re.M),
        # 20. generics (Generics / Type Parameters)
        # NESTED-DELIMITER FIX (Rule 11): the flat `[^>]*` broke on one-
        # level-nested generics (`Map<String, List<Id>>`), truncating at
        # the first `>` and leaving the real closing `>` unconsumed.
        # Swapped for a bounded one-level-nesting form.
        "generics": re.compile(r"<\s*[A-Z?][^<>]{0,100}(?:<[^<>]{0,100}>[^<>]{0,100})*>"),
        # 21. comprehensions (Iterators / Comprehensions)
        # BUG FIX: required a literal `(` right after the method name,
        # but Groovy's idiomatic call form for these is a paren-less
        # trailing closure (`list.each { it }`, `.collect { it * 2 }`)
        # -- the far more common shape never matched at all.
        "comprehensions": re.compile(
            r"\.(?:collect|find|findAll|grep|inject|each|eachWithIndex|map|filter|reduce)[ \t]*[({]"
        ),
        # 22. scientific (Numerical / Compute Libraries)
        "scientific": re.compile(r"\b(Math\.|BigDecimal|BigInteger|Random|SecureRandom)\b"),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto).
        # Groovy's highly dynamic Meta-Object Protocol (MOP).
        "reflection_metaprogramming": re.compile(
            r"\b(invokeMethod|getProperty|setProperty|methodMissing|propertyMissing|ExpandoMetaClass|metaClass)\b"
        ),
        # 24. import (Dependency Inclusions)
        # #3641: C1, a loader call is the statement: `loadScript(new File(..))` / `runScript(f)`.
        # `def loadScript(f)` and a typed parameter list are declarations, not loads.
        "import": re.compile(
            r"^[ \t]*import\s+(?:static[ \t]+)?[\w.]+;?"
            r"|(?<![\w$.])(?<!def )(?:loadScript|runScript)[ \t]*\([ \t]*"
            r"(?:new[ \t]+File\b|[A-Za-z_]\w{0,128}[ \t]*[),.])"
            # #10126: Gradle's `apply from:` and Jenkins' `load 'x.groovy'` statements
            r"|^[ \t]*apply(?:[ \t]*\([ \t]*|[ \t]+)from[ \t]*:"
            r"|^[ \t]*(?:(?:def[ \t]+)?\w{1,128}[ \t]*=[ \t]*)?"
            r"load(?:[ \t]*\([ \t]*|[ \t]+)[\"'][^\"'\n]{1,300}\.groovy[\"']",
            re.M,
        ),
        # BUG FIX: this key was entirely absent (not `None`), so Groovy
        # imports never fed the dependency graph at all -- unlike every
        # other JVM-family language here (e.g. java), which pairs
        # `import` with a `_dependency_capture` group. Groovy imports
        # follow the identical syntax, so this was a coverage gap, not
        # an intentional Strict-Feature-Parity `None`.
        "_dependency_capture": re.compile(
            r"^[ \t]*import[ \t\n\\]+(?:static[ \t\n\\]+)?(["
            + ID_CONTINUE
            + r"*]+(?:[ \t\n]*\.[ \t\n]*["
            + ID_CONTINUE
            + r"*]+)*)[ \t]*;?"
            # #3641: group 2, a script loaded by its file path (DBB build scripts): a literal
            # `new File(..)` handed to loadScript / runScript / evaluate, or kept in a `File x =`
            # for a later load. `scriptDir` is the loading script's own directory; a path built
            # from any other variable (a `$` left in it) is not resolvable and draws nothing.
            r"|(?:\b(?:loadScript|runScript|evaluate)(?:[ \t]*\([ \t]*|[ \t]+)"
            r"|\bFile[ \t]+\w{1,128}[ \t]*=[ \t]*)"
            r"new[ \t]+File[ \t]*\([ \t]*(?:scriptDir[ \t]*,[ \t]*)?"
            r"[\"'](?:\$\{scriptDir\}/|\$scriptDir/)?"
            r"([^\"'$\n]{1,300}?\.groovy)[\"'][ \t]*\)"
            # #10126: groups 3 (the variable) and 4 (its path), `def f = new File(..)` that a loader
            # takes later in the file; a File that is never loaded draws nothing.
            r"|^[ \t]*(?:@Field[ \t]+)?(?:(?:def|final)[ \t]+)?([" + ID_CONTINUE + r"]{1,128})[ \t]*=[ \t]*"
            r"new[ \t]+File[ \t]*\([ \t]*(?:scriptDir[ \t]*,[ \t]*)?"
            r"[\"'](?:\$\{scriptDir\}/|\$scriptDir/)?"
            r"([^\"'$\n]{1,300}?\.groovy)[\"'][ \t]*\)"
            r"(?=[\s\S]{0,4000}?\b(?:loadScript|runScript|evaluate)(?:[ \t]*\([ \t]*|[ \t]+)"
            r"\3(?![" + ID_CONTINUE + r"]))"
            # #10126: group 5, a Gradle script plugin; `$rootDir`, a URL or a variable draws nothing
            r"|^[ \t]*apply(?:[ \t]*\([ \t]*|[ \t]+)from[ \t]*:[ \t]*(?:(?:project\.)?file[ \t]*\([ \t]*)?"
            r"[\"'](?:\$\{projectDir\}/|\$projectDir/)?"
            r"([^\"'$:\n]{1,300}?\.(?:gradle|groovy))[\"'](?![ \t]*\+)"
            # #10126: group 6, a Jenkins `load 'x.groovy'` step with a literal path
            r"|^[ \t]*(?:(?:def[ \t]+)?[" + ID_CONTINUE + r"]{1,128}[ \t]*=[ \t]*)?"
            r"load(?:[ \t]*\([ \t]*|[ \t]+)[\"']([^\"'$:\n]{1,300}?\.groovy)[\"'](?![ \t]*\+)",
            re.M,
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 keyed lines join @author
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # QUADRATIC BLOWUP FIX: `\d+` and the trailing `[^\]]*` both
        # greedily match digits with no closing `]` ever present, so an
        # unclosed `[SPEC-11111...` tag backtracks by re-scanning an
        # ever-shrinking suffix -- O(n^2) (confirmed ~4x slowdown per
        # input-size doubling; same bug class already fixed for shell
        # and sqlite's spec_exposure elsewhere in this file). Bounded to
        # {0,300}; real spec/audit tags don't get remotely that long.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # BUG FIX: `@ResponseBody` is `@`-prefixed -- the shared leading
        # \b could only fire when a word char immediately preceded the
        # `@`, never true for how annotations are actually written.
        # Never matched at all.
        "ssr_boundaries": re.compile(
            r"\b(?:MarkupBuilder|StreamingMarkupBuilder|TemplateEngine|HttpServletRequest|HttpServletResponse)\b"
            r"|@ResponseBody"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # BUG FIX: `@EventListener` is `@`-prefixed -- same bug.
        "events": re.compile(r"\b(?:ApplicationEvent|ApplicationListener|publishEvent)\b|@EventListener"),
        # 33. dependency_injection (Dependency Injection / IoC)
        # Heavily captures Gradle plugin and dependency architecture.
        # BUG FIX: 7 of the 10 alternatives are `@`-prefixed Spring
        # annotations -- same bug, at scale.
        # BUG FIX (Rule 9): `plugins\s*\{` and `dependencies\s*\{` both
        # end on `{`, a non-word char, so the shared trailing `\b` could
        # never fire (no word/non-word transition between `{` and
        # whatever follows it) -- `plugins {` / `dependencies {` never
        # matched at all, the two most common Gradle DSL entry points.
        "dependency_injection": re.compile(
            r"\bapply\s+plugin\b|\bplugins\s*\{|\bdependencies\s*\{"
            r"|@Autowired|@Inject|@Component|@Service|@Repository|@Bean|@Configuration"
        ),
        # 34. macros
        "macros": None,
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": None,
        # 36. memory_alloc
        "memory_alloc": None,
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        # #12194 (ruling 2026-12-27): logger annotations (`@Slf4j`, `@Log4j2`, `@Log`) record nothing.
        "telemetry": re.compile(r"\b(log|logger|LOGGER|LoggerFactory)\.(?:info|error|warn|warning|debug|trace)\b"),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        # BUG FIX: `\.printStackTrace\(\)` ends on `)` (non-word), so
        # the shared trailing \b could never fire. Never matched.
        "debug_prints": re.compile(
            r"\b(?:println|print|printf|System\.out\.print|System\.err\.print)\b|\.printStackTrace\(\)"
        ),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\bas\s+["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|\(\s*(?:int|long|short|byte|char|float|double|boolean|["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*)\s*\)\s*[a-zA-Z_$]"
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(r"\b(throw|System\.exit|GradleException)\b"),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(r"\b(Thread\.sleep|sleep)\b"),
        # 43. bitwise_ops (Bitwise Operations)
        # EXCLUDES `<<` and `>>` because Groovy heavily overloads `<<` for list/stream appending.
        # #8912: `=~` / `==~` (regex find / match) and the `~/.../` pattern
        # operator are regex operators, not bit operations.
        "bitwise_ops": re.compile(r"\^|(?<![=~])~(?![ \t]*/)"),
        # 44. sync_locks (Resource Management & Stability)
        # #12170: calls and regions, not a lock's name, type or creation (owner ruling 2026-12-26).
        "sync_locks": re.compile(
            r"\bsynchronized\b|@Synchronized\b|\.[ \t]*withLock\b|(?:[lL]atch|[cC]ond(?:ition)?|[bB]arrier)\w{0,40}\.[ \t]*await[ \t]*\("
            r"|(?:[sS]em(?:aphore)?|[pP]ermits?|[mM]utex)\w{0,40}\.[ \t]*release[ \t]*\(|" + _JVM_SYNC_CALLS
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # BUG FIX: `@Immutable` is `@`-prefixed -- same leading-\b bug.
        # #11125: `final` on a class or method locks a hierarchy, not data (C2). `def (a, b) =` is still a binding.
        "immutability_locks": re.compile(
            r"\bfinal\b(?![ \t]+(?:(?:static|synchronized|native|strictfp|abstract|public|protected|private)[ \t]+){0,4}"
            r"(?:(?:class|interface|trait|record)\b|(?:<[^;(){}=\n]{0,120}>[ \t]*)?"
            r"(?:[\w.$]+(?:<[^;(){}=\n]{0,120}>)?(?:\[\])*[ \t]+)?(?!def\b)[\w$]+[ \t]*\())"
            r"|@Immutable"
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(r"\b(close|dispose|shutdown)\b\s*\("),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|protected)\b"),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"\b(addListener|on[" + CAPITAL + r"][" + ID_CONTINUE + r"]*|subscribe)\b"),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"@(?:Ignore|Disabled|PendingFeature)\b"),
        # #3171 (see c.py, python.py): the mutator-call arm binds `[ \t]*\(`, not
        # `\s*\(`, so the rule is provably line-local (zero match movement on the
        # crucible + rosetta corpora); eligibility is re-proven at cache build.
        "_line_gates": ("state_mutation",),
    },
}
