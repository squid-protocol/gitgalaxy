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
    CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    commented_keyword_statement,
)

# #7207: what may follow a bare declaration name on a commented-out Apex line, up to the end of the line.
_APEX_DECL_TAIL = r"(?:[ \t]+(?:extends|implements|on)\b[^\n]{0,200})?[ \t]*(?m:$)"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Salesforce Apex 24.2 (API v62.0+)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Salesforce classes and database triggers.
    "extensions": [".cls", ".trigger"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Apex code lives and executes on the Salesforce platform; no extensionless configurations exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: .cls is highly contested. Salesforce metadata XMLs and SFDX configs act as absolute gravity anchors.
    "discriminators": [
        ".cls-meta.xml",
        ".trigger-meta.xml",
        "sfdx-project.json",
        "package.xml",
    ],
    # EXECUTION SIGNATURES: Executed exclusively on the Salesforce platform; no shebangs exist.
    "shebangs": [],
    # Rationale: Uses standard '//' for lines and '/*' '*/' for block-level Commented / Non-Executable Text.
    "lexical_family": "standard_block",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). Apex identifiers are
    # case-insensitive. Measured: no crucible or keyword-rosetta unit moves. TOP LEVEL, never
    # inside `rules` (#2806).
    "identifier_case": "insensitive",
    # #10715: `Type.forName('helper')` loads Helper.cls, and `'Outer.Inner'` the outer class's file.
    # TOP LEVEL, never inside `rules` (#2806).
    "case_insensitive_imports": True,
    "imports_name_inner_classes": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            "branch": "outside_literals",
            "short_circuit": "outside_literals",
            "reflection_metaprogramming": "outside_literals+typed_receiver",
        },
        # #12170: `record.get(name)` / `record.put(name, v)` reach a field by its run-time name only on an SObject; the same
        # words on a Map are a plain read and a write.
        "_typed_receivers": {"reflection_metaprogramming": {"r_sobject": ("SObject",)}},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE_GENERIC_NO_ANNOTATION,  # #12170: `new List<String>()` calls List, as java's rule
        "_calls_out_ignore": frozenset({"throw"}),  # #3645: `throw` is a keyword here
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes switch on/when and DML try-catch.
        # #2545: `return` removed -- was phantom-counting every early-return method as a
        # branch with no real decision point (java, apex's own JVM-family sibling, doesn't
        # count it either). Already tracked under `structural_boundaries` below, so this is
        # a pure de-duplication. Corpus impact: apex branch 19 (planted 3, +280%) -> exact.
        "branch": re.compile(
            r"\b(if|else|switch\s+on|when|for|while|do)\b|\?\?|\?(?!\.)",  # #12170: `?.` is safety's, not a ternary
            re.I,
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments). Captures method parameters and trigger event signatures.
        # #1209: parameter-list span wrapped in its own capture group in
        # both alternatives (was only reachable via group(0), the whole
        # match including the decorator/modifier/return-type/name prefix,
        # or for triggers the "trigger name on object" prefix) so
        # detector.py's counter isolates just "(...)" -- the whole-match
        # fallback overcounted every zero/one-arg signature by +1 the same
        # way Python's did (#1199). Name groups added too, purely so
        # existing extraction tests keep passing.
        "args": re.compile(
            # #1963: `new` is a reserved instantiation keyword, never a real return
            # type/modifier -- excluded from the optional prefix-consuming group so a
            # line-leading `new ClassName(...)` constructor-call argument (common in
            # multi-line SObject-builder calls) can't be parsed as "return type = new,
            # name = ClassName". Mirrors csharp's own GHOST ARGS SHIELD, which already
            # excludes `new` from its equivalent prefix group.
            # #2783: the return-type group's trailing `?` is GONE -- it made the whole
            # prefix optional, and since the annotation and modifier runs are both
            # zero-allowed the method arm degenerated to `^[ \t]*IDENT(...)`, which is
            # exactly the shape of a bare call statement. `args` matches the parameters a
            # callable DECLARES (docs/args_rule_contract.md); a call site consumes a
            # parameter surface, it does not publish one -- so `isAccessible(value);`,
            # `probeRisk(argv);` and `return (Double) x.get('total');` all scored as
            # declared parameter lists. Unlike groovy (#2782) Apex has no `def`:
            # every method declaration carries an explicit return type (`void` included),
            # and a constructor carries the class name in that position (`public Foo(x)`
            # backtracks to return-type=`public`, name=`Foo`, so constructors are kept).
            # A `(?=[ \t\n]*\{)` body-terminator lookahead -- javascript's anchor, and the
            # other shape #2773 used -- was rejected because it cannot reach Apex's
            # bodiless interface and `abstract` method declarations, and relaxing it to
            # `[{;]` would re-admit `foo(x);` calls verbatim. Mandatory return type is what
            # `java` ("Standard Methods MUST have a return type") and `csharp` -- the same
            # C-family rule, same shape -- already do. `args` has NO downstream validator,
            # so this arm has to be right on its own; the `func_start` sibling below keeps
            # its `?` because #1221's gating lookahead already demands one of the three
            # prefixes AND `_slice_by_braces` re-checks every match for a real body.
            # `return` joins `new` in the return-type slot's exclusion (csharp branch 1
            # excludes both, plus if/for/while/switch/yield/delegate/event): no Apex
            # declaration can return a type named `return`, but `return doWork(x);` is a
            # call whose two tokens otherwise satisfy "type name(...)" exactly.
            # NOT fixed here and still counted: a SOQL clause inside `[...]` whose shape is
            # `KEYWORD FUNC(arg)` -- `SELECT SUM(Amount) total` reads as type=`SELECT`,
            # name=`SUM`. That is a different defect (a whole sub-language being scanned as
            # Apex statements, which wants a scope filter, not a keyword list); 1 hit in
            # language-crucible, 0 in keyword-rosetta, unchanged by this commit.
            r"^[ \t]*(?:@[\w.]+\b(?:\s*\((?:[^)(]|\([^)(]*\))*\))?\s*){0,5}"
            r"(?:(?:public|private|global|protected|static|override|virtual|abstract|testMethod)\s+){0,5}"
            r"(?:(?!(?:new|return)\b)[a-zA-Z_][\w.]*(?:\s*<(?:[^<>]|<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)*>)?(?:\s*\[\s*\])*\s+)(?!(?:class|interface|enum|if|for|while|switch|catch)\b)([a-zA-Z_]\w*)\s*(\([^)]*\))|"
            r"^[ \t]*trigger\s+([a-zA-Z_]\w*)\s+on\s+[a-zA-Z_]\w*\s*(\([^)]*\))|"
            # #2783 branch 3 (constructors): an Apex constructor legally carries NO access
            # modifier (`MyClass(Integer x) {`, default private), which is the one real
            # declaration shape the mandatory return type above cannot reach -- it is
            # lexically identical to a bare call. Anchored the way `java`/`csharp` anchor
            # their own Branch 2 ("Constructors lack return types, so they MUST be anchored
            # to `:` or `{`"): on the body `{` that FOLLOWS the parameter list. A call
            # statement is followed by `;`, never `{`, so this cannot re-admit the shape
            # branch 1 just stopped matching. Placed LAST so the method and trigger arms
            # keep their capture-group indices (`_calculate_block_metrics` reads
            # `group(lastindex)`, and this arm likewise ends on its parameter-list group).
            r"^[ \t]*(?:@[\w.]+\b(?:\s*\((?:[^)(]|\([^)(]*\))*\))?\s*){0,5}"
            r"(?:(?:public|private|global|protected|static|override|virtual|abstract|testMethod)\s+){0,5}"
            r"(?!(?:new|return|class|interface|enum|if|else|for|while|do|switch|catch|try|finally)\b)"
            r"([a-zA-Z_]\w*)\s*(\([^)]*\))(?=[ \t\n]*\{)",
            re.M | re.I,
        ),
        # 3. structural_boundaries (Structural Keywords): structural boundaries. EXCLUDES access modifiers and sharing keywords.
        "structural_boundaries": re.compile(
            r"\b(class|interface|trigger|enum|final|transient|implements|extends|virtual|abstract|return|break|continue)\b",
            re.I,
        ),
        # 4. func_start (Executable Logic Anchors)
        # ReDoS clamped to {0,5}. Strict capture groups and lookaheads for both Methods and Triggers.
        "func_start": re.compile(
            # #1221: the method branch used to have no requirement that
            # ANY of the annotation/modifier/return-type prefixes
            # actually be present -- all three are individually
            # optional/zero-allowed, so a bare call statement
            # (`next();`) with none of them satisfied the rest of the
            # branch identically to a real signature, since this
            # branch (like csharp's/apex's siblings) never verifies a
            # trailing `{`/`;` terminator either (that's left entirely
            # to the pipeline's own post-hoc brace search, same
            # historical shape #789 diagnosed for csharp). A real Apex
            # method/constructor always carries at least one of an
            # annotation, a modifier, or a return type before its name
            # (a bare call statement carries none of the three) -- so
            # gate the whole branch on seeing at least one of those
            # three shapes before letting the existing (unchanged)
            # optional-repeat groups consume them. Mirrors this same
            # regex's own `args` sibling ("GHOST ARGS SHIELD") pattern
            # of demanding structural proof before treating text as a
            # definition rather than an invocation.
            #
            # #1963: `new` is a reserved instantiation keyword, never a real return
            # type/modifier -- excluded from both the initial gating lookahead's
            # bare-identifier alternative and the optional prefix-consuming group so a
            # line-leading `new ClassName(...)` constructor-call argument (common in
            # multi-line SObject-builder calls) can't satisfy the #1221 gate as
            # "return type = new, name = ClassName". Mirrors csharp's own GHOST ARGS
            # SHIELD, which already excludes `new` from its equivalent prefix group.
            #
            # #11122: `return`, `throw` and `else` are statement keywords, never a return type or a
            # method name: `return foo(x);` read as "return type = return, name = foo" (the oracle
            # parser: 0 methods there). Excluded from the gate, the type and the name.
            r"^[ \t]*(?=@|(?:public|private|global|protected|static|override|virtual|abstract|testMethod)\b|(?!(?:new|return|throw|else)\b)[a-zA-Z_][\w.]*[ \t\n]+)"
            r"(?:@[\w.]+\b(?:\s*\((?:[^)(]|\([^)(]*\))*\))?\s*){0,5}"
            r"(?:(?:public|private|global|protected|static|override|virtual|abstract|testMethod)\s+){0,5}"
            r"(?:(?!(?:new|return|throw|else)\b)[a-zA-Z_][\w.]*(?:\s*<(?:[^<>]|<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)*>)?(?:\s*\[\s*\])*\s+)?(?!(?:class|interface|enum|if|for|while|switch|catch|return|throw)\b)([a-zA-Z_]\w*)(?=\s*\()|"
            r"^[ \t]*trigger\s+([a-zA-Z_]\w*)(?=\s+on\b)",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # ReDoS clamped. Strict capture group and positive lookahead applied.
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+\b(?:\s*\((?:[^)(]|\([^)(]*\))*\))?\s*){0,5}"
            r"(?:(?:public|private|global|virtual|abstract|with\s+sharing|without\s+sharing|inherited\s+sharing)\s+){0,5}"
            r"(?:class|interface|enum)\s+([a-zA-Z_]\w*)(?=\s+implements|\s+extends|\s*\{|\n|$)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards). Sharing rules, FLS checks, and null-safe navigation.
        "safety": re.compile(
            r"\b(with\s+sharing|inherited\s+sharing|isAccessible|isCreateable|isUpdateable|isDeletable|StripInaccessible|try|catch|LIMIT\s+\d+|Security\.stripInaccessible)\b|\?\."
            # #12170: java's `instanceof`; the `??` fallback; a DML result's own status check; an installed failure handler
            r"|\binstanceof\b|\?\?|\.[ \t]*isSuccess[ \t]*\(|\bSystem\.attachFinalizer[ \t]*\(",
            re.I,
        ),
        # #12170: `finally` opens a guaranteed-teardown region and is cleanup's (java's #9783 owner ruling).
        # 7. safety_bypasses (Unsafe Constructs: safety (without sharing, raw casting))
        # BUG FIX: `@SuppressWarnings` is `@`-prefixed -- the shared
        # leading \b could only fire when a word char immediately
        # preceded the `@`, never true for how annotations are actually
        # written. Never matched at all.
        "safety_bypasses": re.compile(
            r"\b(?:without\s+sharing|Database\.query(?!\s*\(.*?WITH\s+SECURITY_ENFORCED))\b"
            # #12170: `if (ready) run();` is a condition, not a cast; a cast to a generic type is one
            r"|@SuppressWarnings|(?<!\bif)(?<!\bif )(?<!\bwhile)(?<!\bwhile )\(\s*[A-Z_]\w*\s*\)\s*[a-z_]\w*"
            r"|\(\s*(?:Map|List|Set|Iterable|Iterator|Database\.Batchable)\s*<(?:[^<>()\n;]|<[^<>()\n;]{0,80}>){1,120}>\s*\)\s*(?=[a-z_(])"
            # #12170: an empty handler, system-mode DML and SOQL (sharing and field security off), a duplicate-rule override,
            # and the two siblings of Database.query (#2878 C6)
            r"|\bcatch\s*\([^()]{1,160}\)\s*\{\s*\}|\bAccessLevel\.SYSTEM_MODE\b|\bWITH\s+SYSTEM_MODE\b"
            r"|\b(?:insert|update|upsert|merge|delete|undelete)[ \t]+as[ \t]+system\b|\.allowSave\s*=\s*true\b"
            r"|\b(?:Search\.query|Database\.countQuery)\s*\(",
            re.I,
        ),
        # 8. danger: High-Risk Execution. Dynamic SOQL, mass deletion, and hardcoded IDs.
        # #2878 contract: C6 Database.query is safety_bypasses' alone (batch4 dual retired);
        # C4/C5 `delete` is single-record DML, `undelete` restores, a hard-coded ID is not a
        # site; emptyRecycleBin (whole-store, C4), abortJob (termination, C1) are this signal's.
        "high_risk_execution": re.compile(
            r"\b(emptyRecycleBin|abortJob|purgeOldAsyncJobs)\b"
            # #12170: a formula built and evaluated from text; a flow launched by its run-time name
            r"|\bFormula\.builder\s*\(|\bFlow\.Interview\.createInterview\s*\(",
            re.I,
        ),
        # 9. io: I/O & Network Boundaries. SOQL/SOSL queries, HTTP callouts, and batch boundaries.
        "io": re.compile(
            # #12170: the operation, not the type name (`HttpRequest req = new HttpRequest()` moves nothing; #8868): the callout
            # is `.send(req)`. A DML statement and the Database methods write the store the bracketed SOQL reads, as ABAP's
            # UPDATE does (io C3); also dynamic queries, the platform cache and outbound mail.
            r"\[\s*(?:SELECT|FIND)\b[^\]]*\]|\b(Database\.executeBatch|HTLoad|HTGet|ENQUIRE)\b"
            r"|\.\s*send\s*\(\s*[a-z_]|(?<![^\n])[ \t]*(?:insert|update|upsert|merge)[ \t]+(?:as[ \t]+(?:user|system)[ \t]+)?[a-z_(\[]"
            r"|\bDatabase\.(?:insert|update|upsert|merge)(?:Immediate|Async)?\s*\(|\bDatabase\.(?:query|queryWithBinds|countQuery)\s*\("
            r"|\bDatabase\.getQueryLocator\s*\((?!\s*\[)|\bSearch\.query\s*\(|\bMessaging\.sendEmail\w{0,20}\s*\("
            r"|\bCache\.(?:Org|Session)\.(?:get|put|remove|contains)\s*\(",
            re.I,
        ),
        # ipc_rpc_bridges (#12597): the SOAP call a generated stub makes. An HTTP `send` is io's.
        "ipc_rpc_bridges": re.compile(r"\bWebServiceCallout\s*\.\s*(?:invoke|beginInvoke)\s*\(", re.I),
        # 10. api (Public / Exported Surface). Exposed global interfaces, REST resources, and UI hooks.
        "api": re.compile(
            r"\b(global|webservice)\b|@(?:RestResource|HttpGet|HttpPost|HttpPut|HttpDelete|HttpPatch|AuraEnabled|InvocableMethod|RemoteAction)\b",
            re.I,
        ),
        # 11. flux: State Mutation. State mutation (DML operations and standard assignments).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # nor is the last line of a `new T(\n F = v)` field list (the line before ends in `,` / `(`),
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # A DML statement writes the database. `delete`/`undelete` are the
            # `high_risk_execution` rule's tokens and `.clear(` is `cleanup`'s (corollary 4).
            # Line anchors are spelled as lookarounds, `(?<![^\n])` for a line start and `(?![^\n])`
            # for a line end: CodeQL reads `^` / `$` in this pattern as unmatchable.
            r"(?<![^\n])[ \t]*(?:insert|update|upsert|merge)[ \t]+[a-z_(\[]|\bDatabase\.(?:insert|update|upsert|merge)\s*\("
            r"|(?:(?<![,(]\n)(?<![^\n])|[;{}])[ \t]*[a-z_]\w*(?:\.[a-z_]\w*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*(?:[-+*/%&|^]|<<|>>>?)?=(?![=>])(?![^\n(]{0,300},[ \t]*(?![^\n]))"
            r"|[\w)\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[A-Za-z_(*]"
            r"|\.(?:add|addAll|remove|removeAll|retainAll|put|putAll|set|sort)\s*\(",
            re.I | re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural code or queries.
        # #7207: a statement's shape (`;{}`, `(...)`, an assignment, a bare `[public|private] class Name [extends ...]`,
        # a SOQL query with its `FROM`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "class|trigger|public|private|if|for|while|System\\.debug|insert|update",
                extra=r"(?:(?<=class)|(?<=trigger))[ \t]+(?-i:[A-Z])\w*"
                + _APEX_DECL_TAIL
                + r"|(?:(?<=public)|(?<=private))[ \t]+(?:(?:static|virtual|abstract|with[ \t]+sharing|without[ \t]+sharing)[ \t]+)*"
                r"class[ \t]+(?-i:[A-Z])\w*" + _APEX_DECL_TAIL,
            )
            + r"|(?<![/*])(?://|/\*)[ \t]*\[[ \t]*SELECT\b[^\]\n]{0,300}\bFROM\b",
            re.I | re.M,
        ),
        # 13. doc: Structured Documentation. ApexDoc annotations and metadata blocks.
        # #2672: block form first (`/** ... */`, bounded/non-greedy, identical shape to
        # #2658's python fix) so a whole ApexDoc comment -- markers plus every tag inside
        # it -- counts once, not once per marker plus once per tag. `@author` removed from
        # the bare-tag fallback entirely: it's owned by `ownership` (the #2659 shape); see
        # that rule's own comment for the companion colon-optional relaxation this required.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|@description|@param|@return|@date|@example", re.I
        ),
        # 14. test: Testing & Assertions. Salesforce test execution and assertion markers.
        "test": re.compile(
            r"@isTest|@TestSetup|@TestVisible|\b(?:Test\.startTest|Test\.stopTest|System\.assert|Assert\.(?:isTrue|isNotNull|areEqual)|Test\.setMock)\b"
            # #12170: `System.assertEquals` (the `\b` above stopped at `System.assert`), the rest of the Assert class, the legacy
            # `testMethod` modifier, fixtures, stubs (ruling 2026-12-28) and the framework's own check
            r"|\bSystem\.assert(?:Not)?Equals\b|\bAssert\.(?:isFalse|isNull|areNotEqual|isInstanceOfType|isNotInstanceOfType|fail)\b"
            r"|\btestMethod\b|\bTest\.(?:loadData|createStub|isRunningTest|setFixedSearchResults|setCurrentPage|getEventBus)\b",
            re.I,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Asynchronous Apex (Future, Queueable, Batch).
        "concurrency": re.compile(
            # #12170: the call that hands work off, not an interface a class implements (`implements Queueable` starts nothing)
            r"@future|\b(System\.enqueueJob|Database\.executeBatch|System\.schedule|System\.scheduleBatch)\b"
            r"|\bnew\s+Continuation\s*\(",
            re.I,
        ),
        # 16. ui_framework: UI / View Components. Visualforce and LWC bridge components.
        "ui_framework": re.compile(
            r"\b(ApexPages|PageReference|StandardController|Dom\.Document|SGML|HyperText|WorldWideWeb|BrowserView)\b",
            re.I,
        ),
        # 17. closures: Closures / Anonymous Functions. (Apex lacks true anonymous closures).
        "closures": None,
        # 18. globals: Global / Shared State. Custom Settings, Organization data, and User context.
        # QUADRATIC BLOWUP FIX: the two `\w+` prefixes before the
        # required-but-often-absent `__c.getInstance`/`__mdt.getInstance`
        # suffixes were unbounded with no preceding \b anchor -- O(n^2)
        # on a long run of word characters with neither suffix present.
        # Bounded to {1,100}; real custom-object/metadata-type names
        # don't get remotely that long.
        "globals": re.compile(
            r"\b(UserInfo|System\.Label|Organization|Cache\.Org|Cache\.Session)\b|\w{1,100}__c\.getInstance\b|\w{1,100}__mdt\.getInstance\b",
            re.I,
        ),
        # 19. decorators: Decorators / Annotations. Execution context annotations.
        # auth_middleware (#12593): a custom-permission check, the describe CRUD / field-level permission queries,
        # stripInaccessible, a query or DML run with the user's permissions enforced, and Site's sign-on and
        # password calls.
        "auth_middleware": re.compile(
            r"\bFeatureManagement\.checkPermission[ \t]*\("
            r"|\.is(?:Accessible|Createable|Updateable|Deletable|Undeletable)[ \t]*\([ \t]*\)"
            r"|\bSecurity\.stripInaccessible[ \t]*\("
            r"|\bWITH[ \t\n]{1,80}(?:SECURITY_ENFORCED|USER_MODE)\b"
            r"|\bAccessLevel\.USER_MODE\b"
            r"|\bSite\.(?:login|validatePassword|changePassword)[ \t]*\(",
            re.I,
        ),
        "decorators": re.compile(r"@[a-z_]\w*(?:\([^)]*\))?", re.I),
        # 20. generics: Generics / Type Parameters. Parameterized collections (List, Map, Set).
        "generics": re.compile(r"\b(?:List|Set|Map|Iterable|Iterator)\s*<\s*[a-z_][^>]*>", re.I),
        # 21. comprehensions: Iterators / Comprehensions. Inline SOQL for-loops act as mappers.
        "comprehensions": re.compile(r"\bfor\s*\([^)]+:\s*\[\s*SELECT[^\]]+\]\s*\)", re.I),
        # 22. scientific: Numerical / Compute Libraries. Standard numerical and currency math.
        "scientific": re.compile(
            # #12170 (rulings 2026-12-28): the Math members but the utilities, as java's rule; `Decimal` is a primitive type
            r"\bMath\.(?!(?:abs|round|roundToLong|rint|min|max|floor|ceil|mod|signum)\b)[a-z]|\b(?:setScale|setRoundingMode)\b",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). Dynamic SOQL, Reflection, and Describe calls.
        "reflection_metaprogramming": re.compile(
            r"\b(Database\.query|Type\.forName|Schema\.getGlobalDescribe|Schema\.describeSObjects|SObject\.put|SObject\.get|JSON\.deserializeUntyped)\b"
            # #12170: the instance forms (as java's #9790): construction and describe through a type held in a variable, and a
            # field reached by name on a receiver the file declares an SObject
            r"|\.[ \t]*(?:newInstance|getDescribe|getSObjectType|newSObject|getPopulatedFieldsAsMap)[ \t]*\("
            r"|\b(?P<r_sobject>[a-z_]\w*)[ \t]*\.[ \t]*(?:get|put|getSObject|getSObjects|putSObject)[ \t]*\(",
            re.I,
        ),
        # 24. import: Dependency Inclusions.
        # Apex lacks a native import keyword. Cross-package dependencies are established via
        # reflection (Type.forName) or explicitly namespaced static invocations.
        # #2671: the whole pattern was compiled with re.IGNORECASE (needed so
        # `Type.forName`/`TYPE.FORNAME` both match), which also neutralised the `[A-Z]`
        # guard meant to isolate a genuine type reference (lowercase receiver, capitalised
        # member) -- under re.I, `[A-Z]` matches any letter, so the alternative degraded to
        # "any word.word" and every ordinary method call (foo.bar, conn.clear, Logger.info)
        # counted as an import. `(?-i:...)` locally turns case-insensitivity back OFF for
        # just the member-name class, so the guard actually guards while `Type.forName` and
        # the namespace-exclusion lookahead stay case-insensitive as before.
        # #2875 contract C3: a qualified `Receiver.Member` is a reference, not a binding
        # (apex has no import statement; every class in the org is visible). The
        # dynamic loader `Type.forName(` is the language's one load form. #2671 scoped
        # the reference arm's guard; the contract retires the arm.
        "import": re.compile(r"\bType[ \t]*\.[ \t]*forName[ \t]*\(", re.I),
        "_dependency_capture": re.compile(
            r"\bType\s*\.\s*forName\s*\(\s*(?:(?:''|\"\"|null)[ \t\n]*,[ \t\n]*)?['\"]([^'\"]+)['\"](?:[ \t\n]*,[ \t\n]*['\"]([^'\"]+)['\"])?\s*\)",
            re.I,
        ),
        # 25. ownership: Authorship indicators.
        # #2672: `@author` requiring a colon (`@author:\s+`) meant idiomatic, colon-less
        # ApexDoc (`@author Joe`) was never claimed by ownership at all -- it was
        # doc-only (before this fix, double-counted there too). Now that `doc` drops
        # `@author` entirely (see that rule's comment), the bare form would be lost with
        # nowhere left to count it. Relaxed to colon-optional for just the `@author`
        # alternative; the remaining prose-risky alternatives (Author|Created by|
        # Maintainer|Copyright|Tim Berners-Lee) stay colon-required so ordinary prose
        # ("the Author of this module") still can't false-positive.
        # #2882 contract: C2 `Copyright:` out; a person's name is not a rule (C1)
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags and architecture specs.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]|\b(?:WorldWideWeb|RFC|W3C|CERN|TBL|ENQUIRE)\b",
            re.I,
        ),
        # 31. ssr_boundaries: View Horizon. REST and Visualforce response handlers.
        "ssr_boundaries": re.compile(
            r"\b(RestContext\.request|RestContext\.response|RestRequest|RestResponse|renderAs)\b",
            re.I,
        ),
        # 32. events: Pub/Sub Network. Platform Events and Trigger context.
        "events": re.compile(
            r"\b(EventBus\.publish|PlatformEvent)\b|trigger\s+[a-zA-Z_]\w+\s+on\s+[a-zA-Z_]\w+Event__e",
            re.I,
        ),
        # 33. dependency_injection: Inversion of Control. Mocking and injection frameworks.
        "dependency_injection": re.compile(
            r"\b(fflib_ApexMocks|fflib_SObjectUnitOfWork|Injector|di_Injector|Application\.Service|Type\.newInstance)\b",
            re.I,
        ),
        # 34. macros: Preprocessor Hooks. (Apex lacks a preprocessor).
        "macros": None,
        # 35. pointers: Memory Map. (Apex is fully managed with no pointers).
        "pointers": None,
        # 36. memory_alloc: Manual Memory Management. Heap observations.
        # #12170 (ruling 2026-12-27): Apex is garbage-collected, so only a sized request (`new String[n]`) counts, not an
        # ordinary object; `Limits.getHeapSize()` reads a figure and requests nothing.
        "memory_alloc": re.compile(r"\bnew\s+[a-z_][\w.]{0,100}(?:<[^<>\n]{1,100}>)?\s*\[\s*[\w.]", re.I),
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # serialization_parsing (#12594): System.JSON's encode / decode / parser / generator calls, the DOM and XML stream
        # writers' output calls and HttpResponse's XML parse.
        "serialization_parsing": re.compile(
            r"(?<![\w.])(?:System\.)?JSON\.(?:serialize|serializePretty|deserialize|deserializeStrict|deserializeUntyped"
            r"|createParser|createGenerator)\s*\("
            r"|\.\s*(?:toXmlString|getXmlString|getBodyDocument)\s*\(",
            re.I,
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics (Structured logs).
        "telemetry": re.compile(
            r"\b(Logger|Log|AppLog|NebulaLogger)\.(?:info|error|warn|debug|trace|fine|finer|finest|exception|newEntry)\b|\binsert\s+new\s+Log__c\b",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        "debug_prints": re.compile(r"\b(System\.debug)\b", re.I),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit type coercion.
        "explicit_casts": re.compile(
            r"(?<!\bif)(?<!\bif )(?<!\bwhile)(?<!\bwhile )"
            r"\(\s*(?:[A-Z]\w*|int|Id|String|Decimal|Boolean|Double|Long|Blob|Date|Datetime|Time)\s*\)\s*[a-zA-Z_$]"
            # #12170: a cast to a generic, array or qualified type (java's #9780), and the conversion calls (ruling 2026-12-28)
            r"|\((?:[A-Z]\w*\.)*[A-Z]\w*(?:<(?:[^<>()\n;]|<[^<>()\n;]{0,80}>){1,120}>|\[\])\)\s*(?=[a-zA-Z_$(])"
            r"|\((?:[A-Z]\w*\.){1,4}[A-Z]\w*\)\s*(?=[a-zA-Z_$(])"
            r"|\b(?i:String|Integer|Long|Double|Decimal|Boolean|Date|Datetime|Id|Blob)\.(?i:valueOf(?:Gmt)?)\s*\("
            # #12203: the value methods, a collection built from another (an empty `new List<T>()` builds), text and characters,
            # and the encodings. `JSON.serialize` / `deserialize` is serialization. Apex names are case-insensitive
            r"|\.(?i:toString|intValue|longValue|doubleValue)[ \t]*\([ \t]*\)"
            r"|\b(?i:new)[ \t]+(?i:List|Set|Map)[ \t]*<(?:[^<>()\n;]|<[^<>()\n;]{0,80}>){1,120}>[ \t]*\((?![ \t]*\))"
            r"|\b(?i:String\.fromCharArray)[ \t]*\(|\.(?i:getChars|codePointAt)[ \t]*\("
            r"|\b(?i:EncodingUtil\.(?:base64Encode|base64Decode|convertToHex|convertFromHex))[ \t]*\("
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort) Aborting execution or rollback.
        "panics_and_aborts": re.compile(
            # #12170: `Assert.fail` stops the running test (ruling 2026-12-11), as java's
            r"\b(throw|Database\.rollback|purgeOldAsyncJobs|Assert\.fail)\b",
            re.I,
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) (Apex has no native sleep/delay).
        "thread_sleeps": None,
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(
            # #12170: `>>` closing two type lists (`Map<Id, List<Id>>()`) is no shift; the operand test is java's
            r"(?<!&)&(?!&)|(?<!\|)\|(?!\|)|<<|(?:(?<=[\s)\]])>>>?|(?<=\w)>>>?(?=\w))|\^|~"
        ),
        # 44. sync_locks (Resource Management & Stability) Row-level SOQL locking.
        "sync_locks": re.compile(r"\bFOR\s+UPDATE\b", re.I),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability (constants).
        "immutability_locks": re.compile(r"\b(static\s+final|final|const)\b", re.I),
        # 46. cleanup (Resource Cleanup / Teardown) Recycle bin management.
        "cleanup": re.compile(
            # #12170: the opener of a guaranteed-teardown region (java's #9783), and a deleted record (external state the
            # program owns: #2878 C4 and #2843 hand `delete` DML to this family)
            r"\b(Database\.rollback|clear)\s*\(|\bfinally\b|\bDatabase\.delete(?:Immediate|Async)?\s*\("
            r"|(?<![^\n])[ \t]*delete[ \t]+(?:as[ \t]+(?:user|system)[ \t]+)?[a-z_(\[]",
            re.I,
        ),  # #2878 C6: emptyRecycleBin is high_risk_execution\'s
        # #12595: java's arms that Apex has: `Pattern.compile` / `matches`, a Matcher's `find()` / `lookingAt()` / `matches()`, and
        # the String / Matcher methods that take a regular expression. Built and run are two sites (owner Q3, 2026-12-02).
        "regex_execution": re.compile(
            r"\.[ \t]*(?:replaceAll|replaceFirst|split|lookingAt)[ \t]*\("
            r"|\.[ \t]*find[ \t]*\([ \t]*\)"
            r"|\bPattern\.(?:compile|matches)\b|(?<![\w.])[a-z_]\w*\.matches\([ \t]*\)",
            re.I,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(private|protected)\b", re.I),
        # 48. listeners (Event Listeners / Observers) Triggers listening for events.
        "listeners": re.compile(r"^[ \t]*trigger\s+[a-z_]\w*\s+on\b", re.I | re.M),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX: `@SuppressWarnings` is `@`-prefixed -- same
        # leading-\b bug as safety_bypasses above.
        "test_skip": re.compile(r"@SuppressWarnings", re.I),
    },
}
