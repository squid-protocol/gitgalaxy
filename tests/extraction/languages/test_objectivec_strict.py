"""objectivec strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# ==============================================================================
# OBJECTIVE-C: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #601)
# ==============================================================================
OBJC_RULES = LANGUAGE_DEFINITIONS["objective-c"]["rules"]

_OBJC_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", "if (x) { y(); }", "NSInteger total = a + b;"),
    ("structural_boundaries", "@interface Foo : NSObject", "@property (nonatomic) int x;"),
    ("safety", "@try { f(); } @catch (NSException *e) {}", "id result = compute();"),
    ("safety_bypasses", "__unsafe_unretained id x;", 'NSString *name = @"hi";'),
    ("high_risk_execution", "abort();", "NSInteger exitCode = 0;"),
    ("io", "NSData *d = [NSData dataWithContentsOfURL:url];", 'NSString *s = [NSString stringWithFormat:@"%d", x];'),
    ("state_mutation", "self.value = 1;", "[self doSomething];"),
    ("dead_code", "// if (debug) { doThing(); }", "// just a note"),
    ("doc", "/** A doc comment */", "/* internal note, not exported */"),
    ("test", "XCTAssertTrue(x);", "BOOL result = checkValue(x);"),
    ("concurrency", "dispatch_async(queue, ^{ });", "dispatch_barrier_async(queue, ^{ });"),
    ("ui_framework", "UIView *v = [[UIView alloc] init];", "NSObject *obj = [[NSObject alloc] init];"),
    ("closures", "^(int x) { return x + 1; }", "void (^completion)(BOOL success);"),
    ("globals", "[UIApplication sharedApplication];", "[UIApplication performSelector:@selector(x)];"),
    ("decorators", "@property (nonatomic, strong) NSString *name;", "@property NSString *name;"),
    ("generics", "NSArray<NSString *> *names;", "if (a < b) {"),
    (
        "comprehensions",
        "[arr enumerateObjectsUsingBlock:^(id obj, NSUInteger idx, BOOL *stop) {}];",
        "[arr objectAtIndex:0];",
    ),
    # `pow` is a site and `abs` is none in every language (ruling 2026-12-28, #12170)
    ("scientific", "double r = pow(x, 2.0);", "int r = abs(x);"),
    ("reflection_metaprogramming", "objc_msgSend(obj, sel);", "id obj = [MyClass new];"),
    ("ownership", "// @author Jane Doe", "// Reviewed by: Jane Doe"),
    ("planned_debt", "// TODO: refactor this", "// DONE: refactored, no further action"),
    ("fragile_debt", "// HACK: temporary workaround", "// NOTE: applied a clean, permanent fix"),
    ("spec_exposure", "// [SPEC-123] implements the contract", "// [TICKET-456] fix later"),
    ("ssr_boundaries", "WOResponse *r = [context response];", "NSHTTPURLResponse *r = [context response];"),
    (
        "events",
        "[center postNotificationName:n object:nil];",
        "[center addObserver:self selector:@selector(x) name:nil object:nil];",
    ),  # ruling 2026-12-29 (#12170)
    ("dependency_injection", "[factory initWithDependency:dep];", "[factory create:dep];"),
    ("macros", "#define MAX_SIZE 100", "#import <Foundation/Foundation.h>"),
    ("pointers", "SEL selector = @selector(foo);", "NSInteger total = a + b;"),
    ("memory_alloc", "id obj = [MyClass alloc];", "id obj = [MyClass instance];"),
    ("inline_asm", '__asm__ volatile ("nop");', "int x = 1;"),
    ("telemetry", 'os_log(OS_LOG_DEFAULT, "started");', 'NSLog(@"started");'),
    ("debug_prints", 'NSLog(@"debug value");', 'os_log(OS_LOG_DEFAULT, "debug value");'),
    ("explicit_casts", "(NSString *)obj", 'NSString *name = @"hello";'),
    ("panics_and_aborts", "@throw exception;", "NSException *exception = [NSException new];"),
    ("thread_sleeps", "sleep(1);", "NSInteger sleepDuration = 1;"),
    ("sync_locks", "@synchronized(self) { }", "NSLock *lock = [[NSLock alloc] init];"),
    ("immutability_locks", "const int x = 1;", "int x = 1;"),
    ("cleanup", "[obj release];", "[obj retain];"),
    ("encapsulation", "@private\nint _secret;", "@public\nint _secret;"),
    ("listeners", '[self addObserver:self forKeyPath:@"x"];', '[self removeObserver:self forKeyPath:@"x"];'),
    ("test_skip", 'XCTSkip("not ready");', "XCTAssertEqual(a, b);"),
    (
        "serialization_parsing",
        "[NSJSONSerialization JSONObjectWithData:data options:0 error:nil];",
        "[NSString stringWithUTF8String:bytes];",
    ),
    (
        "regex_execution",
        "NSRegularExpression *re = [NSRegularExpression regularExpressionWithPattern:p options:0 error:nil];",
        'NSString *s = [str componentsSeparatedByString:@","];',
    ),
    ("time_date_logic", "NSDate *now = [NSDate date];", "NSCalendar *cal = [NSCalendar currentCalendar];"),
    ("ipc_rpc_bridges", "NSTask *task = [[NSTask alloc] init];", "NSProcessInfo *info = [NSProcessInfo processInfo];"),
    # --- Issue #1072: signature keys with zero _SIMPLE_CASES coverage ---
    ("api", "@property (nonatomic, strong) NSString *name;", "static NSString *name;"),
    ("bitwise_ops", "NSUInteger mask = flags & 0x0F;", "if (a && b) {"),
    ("import", "#import <Foundation/Foundation.h>", "// #import <Foundation/Foundation.h>"),
    # --- Deep Adversarial Cases ---
    ("branch", "do {\n} while (x);", "@try\n{"),  # 2822 corollary 1
    ("branch", "else if (x) {", "something_else"),
    ("branch", "int x = a ? b : c;", 'NSString *url = @"https://try.example.com";'),
    ("branch", "case 2:", "@finally {"),  # 2822 corollary 1
    ("branch", "default:", "    goto label;"),  # 2822 corollary 3
    # #2773: a selector span only counts under a `-`/`+` method-declaration
    # lead -- on its own it is a message send, not a parameter surface.
    ("args", "- (void): (NSString *)name", "if (a) {"),
    ("args", "+ (void):(id<MyProto>)arg", "while (1) {"),
    ("args", "^(int a, int b) {", "catch (NSException *e) {"),
    ("args", "void my_func(int a, void (*cb)(int)) {", "sizeof(int);"),
    ("args", "- (void):(void(^)(BOOL, NSError *))completion", "__attribute__((unused))"),
    ("func_start", "- (void)doThing:(id)arg;", "void(^my_block)(void) = ^{"),
    ("func_start", "- (NSDictionary<NSString *, id> *)doThing {", "@interface Foo"),
    ("func_start", "+ (id<MyProto>)doThing {", "int x = 1;"),
    ("func_start", "static void (*my_func_ptr)(int) {", "struct Node {"),
    ("func_start", 'extern "C" void my_export_func(void);', "typedef int MyInt;"),
    ("class_start", "@interface MyClass // comment", "@interfaceFoo"),
    ("class_start", "@protocol MyProto {", "@implementationBar"),
    ("class_start", "@interface MyClass /* comment */", "my_struct"),
    ("class_start", "@interface MyClass: NSObject", "@class Foo;"),
    ("class_start", "@interface MyClass <P>", "int my_interface = 1;"),
    ("structural_boundaries", "@interface Foo : NSObject", "@interfaceFoo"),
    ("structural_boundaries", "__strong id obj = nil;", "my_strong_var"),
    ("structural_boundaries", "@synthesize prop = _prop;", "@synthesize_it"),
    ("structural_boundaries", "typedef int MyInt;", "my_typedef"),
    ("structural_boundaries", "struct Node {", "my_struct"),
]


@pytest.mark.parametrize("signature,positive,negative", _OBJC_SIMPLE_CASES)
def test_objectivec_signature_positive_and_negative(signature, positive, negative):
    pattern = OBJC_RULES[signature]
    assert pattern is not None, f"objective-c's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"objective-c {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"objective-c {signature!r} incorrectly matched an excluded/negative case: {negative!r}"
        )


def test_objectivec_args_control_flow_shield():
    """args must not hallucinate control-flow statements as method/function signatures."""
    pattern = OBJC_RULES["args"]
    assert pattern.search("- (void)doThing:(NSString *)name;")
    assert pattern.search("^(int x) { return x; }")
    assert pattern.search("myCFunction(int a, int b) {")
    # #2773: a bare call statement is not a declaration.
    assert not pattern.search("myCFunction(a, b);"), "args hallucinated on a call statement"
    assert not pattern.search("[self doThing:name];"), "args hallucinated on a message send"
    assert not pattern.search("if (x) {"), "args hallucinated on an if statement"
    assert not pattern.search("while (x) {"), "args hallucinated on a while statement"


def test_objectivec_args_redos_immunity():
    pattern = OBJC_RULES["args"]
    poison = "x" * 40000
    assert_redos_immune(pattern, poison, timeout_sec=3.0)


def test_objectivec_func_start_handles_vertical_method_signatures():
    """Regression guard for the documented 'Vertical Return Type Shield'."""
    pattern = OBJC_RULES["func_start"]
    assert pattern.search("- (void)doThing;")
    assert pattern.search("-\n(void)\ndoThing;")
    assert pattern.search("static int myCFunction(int a) {")


def test_objectivec_func_start_counts_interface_prototypes_11125():
    """The Objective-C residual of #11125 (AFURLRequestSerialization.m: 12 over the parser) is bodiless method prototypes
    in a private `@interface` block. The rule counts them today (the open bodiless-signature reading); this pins it, so
    an owner ruling that bodiless signatures are not a `func_start` changes it on purpose, in every language at once."""
    pattern = OBJC_RULES["func_start"]
    assert pattern.search("- (instancetype)initWithField:(id)field value:(id)value;")
    assert pattern.search("- (NSInteger)read:(uint8_t *)buffer\n         maxLength:(NSUInteger)length;")
    assert pattern.search("- (BOOL)transitionToNextPhase;")


def test_objectivec_class_start_captures_name():
    pattern = OBJC_RULES["class_start"]
    m = pattern.search("@interface MyClass : NSObject")
    assert m is not None
    assert m.group(1) == "MyClass"


@pytest.mark.parametrize(
    "src",
    [
        "@implementation MyClass",
        "@implementation MyClass : NSObject {",
        "@implementation MyClass (Cat)",
        "@interface MyClass (Cat)",
        "@interface MyClass ()",
        "@interface MyClass (Cat) <P>",
    ],
)
def test_objectivec_class_start_skips_implementation_category_extension_11125(src):
    assert OBJC_RULES["class_start"].search(src) is None


@pytest.mark.parametrize(
    "src,name",
    [
        ("@interface MyClass : NSObject", "MyClass"),
        ("@interface MyClass<T> : NSObject", "MyClass"),
        ("@protocol P <NSObject>", "P"),
        ("@protocol P\n- (void)m;\n@end", "P"),
        ("struct Point {\n int x;\n};", "Point"),
        ("typedef struct Node {\n int v;\n} Node;", "Node"),
        ("typedef enum Mode : NSInteger {\n A,\n} Mode;", "Mode"),
        ("union Val {\n int i;\n};", "Val"),
    ],
)
def test_objectivec_class_start_counts_declarations_11125(src, name):
    m = OBJC_RULES["class_start"].search(src)
    assert m is not None and m.group(m.lastindex) == name


@pytest.mark.parametrize(
    "src",
    [
        "struct Point *p;",
        "struct Point p = {0};",
        "struct Point;",
        "typedef struct { int x; } Point;",
        "enum { A, B };",
        "    struct Foo foo(int a) {",
    ],
)
def test_objectivec_class_start_skips_struct_use_and_unnamed_11125(src):
    assert OBJC_RULES["class_start"].search(src) is None


def test_objectivec_import_dependency_capture():
    dep_pattern = OBJC_RULES["_dependency_capture"]
    m = dep_pattern.search("#import <Foundation/Foundation.h>")
    assert m is not None
    assert "Foundation/Foundation.h" in m.groups()

    m2 = dep_pattern.search('#import "MyHeader.h"')
    assert m2 is not None
    assert "MyHeader.h" in m2.groups()


def test_objectivec_args_and_macros_no_false_collision():
    """
    Ambiguity check: args's control-flow exclusion list and macros's
    preprocessor-directive list share the literal "if", but args requires
    a bare `if` (excluded, not matched) while macros requires a `#if`
    preprocessor prefix -- neither can fire on the other's intended input.
    """
    args = OBJC_RULES["args"]
    macros = OBJC_RULES["macros"]
    assert macros.search("#if DEBUG")
    assert not macros.search("if (x) {"), "macros incorrectly matched a bare if statement"
    assert not args.search("if (x) {"), "args incorrectly matched a bare if statement as a function signature"


def test_objectivec_address_of_is_not_bitwise_8907():
    """`&foo` (address-of) is a pointer signal only; a binary `&` stays bitwise (#8907)."""
    bitwise = OBJC_RULES["bitwise_ops"]
    pointers = OBJC_RULES["pointers"]
    assert not bitwise.search("int *p = &a;")
    assert pointers.search("&foo"), "pointers no longer matches address-of syntax"
    assert bitwise.search("a & b"), "bitwise_ops failed on a real binary AND"
    assert not pointers.search("a & b"), "pointers incorrectly matched a spaced binary AND as address-of"


@pytest.mark.parametrize(
    "text",
    [
        "void (^blk)(void) = ^{ int x = 1; };",
        'NSString *(^b)(int) = ^NSString *(int i) { return @""; };',
        "[x foo:^{ }];",
        "dispatch_async(q, ^(void){ });",
        "return ^{ };",
        "int *p = &a;",
        "f(&a, &b);",
        "return &a;",
        "if (a && b) {",
    ],
)
def test_objectivec_bitwise_ops_rejects_unary_and_block_8907(text):
    assert not OBJC_RULES["bitwise_ops"].search(text)


@pytest.mark.parametrize(
    "text",
    ["a & b", "f(x) & m", "a[i] ^ b", "x ^ y", "x &= m;", "x ^= 1;", "a | b", "a << 2", "~a"],
)
def test_objectivec_bitwise_ops_accepts_binary_8907(text):
    assert OBJC_RULES["bitwise_ops"].search(text)


@pytest.mark.parametrize(
    "text",
    [
        "[NSThread sleepForTimeInterval:1.0];",
        "[NSThread sleepUntilDate:d];",
        "dispatch_after(t, q, ^{ });",
        "[self performSelector:@selector(go) withObject:nil afterDelay:1.0];",
    ],
)
def test_objectivec_thread_sleeps_foundation_forms_8907(text):
    assert OBJC_RULES["thread_sleeps"].search(text)


def test_objectivec_thread_sleeps_ignores_other_nsthread_8907():
    assert not OBJC_RULES["thread_sleeps"].search("[NSThread currentThread];")


_REPRO_8907 = """\
void blockCaret(void) { void (^blk)(void) = ^{ int x = 1; }; blk(); }
int addrOf(int a) { int *p = &a; return *p; }
void sleeper(void) { [NSThread sleepForTimeInterval:1.0]; }
"""


def _function_bodies_8907():
    from gitgalaxy.core.detector import StructuralExtractor

    funcs = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(_REPRO_8907, "")["functions"]
    return {f["name"]: _REPRO_8907[f["start_idx"] : f["end_idx"]] for f in funcs}


def test_objectivec_issue_8907_repros_per_function():
    """The issue's three repros, sliced as functions: block caret and address-of are not
    bitwise, the Foundation sleep is a thread sleep (#8907). The oracle's judgement call:
    dispatch_after / performSelector:afterDelay: stay in thread_sleeps (timeout-driven deferral)."""
    bodies = _function_bodies_8907()
    assert set(bodies) == {"blockCaret", "addrOf", "sleeper"}
    bitwise = OBJC_RULES["bitwise_ops"]
    sleeps = OBJC_RULES["thread_sleeps"]
    assert not bitwise.findall(bodies["blockCaret"])
    assert not bitwise.findall(bodies["addrOf"])
    assert len(sleeps.findall(bodies["sleeper"])) == 1


def test_objectivec_at_prefixed_directives_regression():
    """
    Regression test for a systemic bug found across 9 objective-c
    signatures: an `@`-prefixed directive (@try, @catch, @finally,
    @synchronized, @interface, @implementation, @protocol, @end,
    @synthesize, @dynamic, @class, @import, @throw, @private, @protected,
    @package, @author) was wrapped in a shared \\b(...)\\b group. \\b
    requires a word/non-word transition, but `@` is non-word, so the
    leading \\b could never match once `@` was preceded by anything else
    non-word (a space, a line start) -- which is how @-directives are
    always written. None of these ever actually matched real code.
    """
    r = OBJC_RULES
    # @try left branch in #2822 (corollary 1); safety below still owns it
    assert not r["branch"].search("@try { f(); }")
    assert r["safety"].search("@catch (NSException *e) {}")
    assert r["structural_boundaries"].search("@interface Foo : NSObject")
    assert r["structural_boundaries"].search("@end")
    assert r["concurrency"].search("@synchronized(self) { }")
    assert r["sync_locks"].search("@synchronized(self) { }")
    assert r["panics_and_aborts"].search("@throw exception;")
    assert r["encapsulation"].search("@private\nint x;")
    assert r["ownership"].search("@author Jane Doe")


def test_objectivec_trailing_colon_selector_regression():
    """
    Regression test for a related systemic bug: a colon-terminated Obj-C
    selector keyword (enumerateObjectsUsingBlock:, performSelector:,
    inject:, initWithDependency:, addObserver:, observeValueForKeyPath:,
    subscribeNext:) was wrapped with a trailing \\b after the literal `:`.
    `:` is non-word, so that \\b only worked when followed by ANOTHER
    non-word character -- true for a plain identifier argument, but false
    for the equally common `@selector(...)` argument form (since `@` is
    also non-word, no boundary exists between `:` and `@`).
    """
    r = OBJC_RULES
    assert r["comprehensions"].search("[arr enumerateObjectsUsingBlock:^(id o) {}];")
    assert r["safety_bypasses"].search("[obj performSelector:@selector(foo)];"), (
        "performSelector: followed by @selector(...) -- the most common real form -- still didn't match"
    )
    assert r["dependency_injection"].search("[factory inject:@selector(x)];")
    assert r["listeners"].search("[c addObserver:@selector(x)];")


def test_objectivec_globals_bracket_message_regression():
    """
    Regression test: `[UIApplication sharedApplication]` and
    `[NSWorkspace sharedWorkspace]` were wrapped in the shared \\b(...)\\b
    group. `[` and `]` are both non-word, so neither the leading nor
    trailing \\b could ever match once flanked by anything else non-word
    (a space, a semicolon, line start) -- meaning these two alternatives
    never actually matched real code.
    """
    pattern = OBJC_RULES["globals"]
    assert pattern.search("id app = [UIApplication sharedApplication];")
    assert pattern.search("id ws = [NSWorkspace sharedWorkspace];")


def test_objectivec_return_not_counted_as_branch_regression():
    """#2545: `return` must not phantom-count as a branch -- C, objc's own base
    language, doesn't count it either. Moved to structural_boundaries (not just
    deleted, since objc had no other rule tracking it)."""
    branch = OBJC_RULES["branch"]
    structural = OBJC_RULES["structural_boundaries"]

    assert not branch.search("return x;"), "bare return must not count as branch"
    assert not branch.search("- (int)f { return 1; }"), "return in a real method must not count as branch"
    assert branch.search("if (x) return 1;"), "the real if must still count as branch"
    assert len(branch.findall("if (x) return 1;")) == 1, "only the if should match, not the return"
    assert structural.search("return x;"), "return must now be tracked via structural_boundaries"
    # 2822 corollary 3: goto is an unconditional transfer, moved to
    # structural_boundaries exactly like return was.
    assert not branch.search("goto fail;")
    assert structural.search("goto fail;")


def test_objectivec_structural_boundaries_redos_immune_after_return_addition():
    assert_redos_immune(OBJC_RULES["structural_boundaries"], "return " * 20000, timeout_sec=3.0)


def test_objectivec_doc_block_and_line_marker_count_once_regression():
    """
    #2672: `/\\*\\*`/`/\\*!`/`///` and the doc tags (`@param`, `@brief`, ...)
    were independent alternatives, so one doc comment counted doc
    proportional to its tag density -- the #2658 shape. Off-corpus only
    (the rosetta corpus plants one of {marker, tag} for objective-c, so
    this does not move the corpus). Both block openers (standard and
    NeXT-style `/*!`) pair into a single bounded (0,15000 chars) non-greedy
    span; the line-marker form (`///`) now swallows the rest of its line so
    a tag on the same line as the marker is one hit.
    """
    doc = OBJC_RULES["doc"]

    block = "/**\n * @brief thing\n * @param x in\n */\n"
    assert len(doc.findall(block)) == 1, "a single /** doc block must count once, not once per tag"

    next_block = "/*!\n * @brief thing\n * @param x in\n */\n"
    assert len(doc.findall(next_block)) == 1, "a single /*! doc block must count once, not once per tag"

    one_line = "/// @param x in\n"
    assert len(doc.findall(one_line)) == 1, "a single `///` line with a tag must count once, not twice"

    two_blocks = "/*!\n * @brief one\n */\nvoid f();\n/*!\n * @brief two\n */\n"
    assert len(doc.findall(two_blocks)) == 2, "two separate doc blocks must still count as 2"


def test_objectivec_doc_bare_tag_outside_block_still_counts_regression():
    """#2672: a doc tag outside any doc comment must still count."""
    doc = OBJC_RULES["doc"]
    assert doc.search("@discussion leftover outside any doc block")
    assert doc.search("@brief leftover outside any doc block")


def test_objectivec_doc_block_redos_immune_regression():
    """#2672 ReDoS probes: unterminated `/**`, `/*!`, and a very long unterminated `///` line must fail closed quickly."""
    assert_redos_immune(OBJC_RULES["doc"], "/**" + "x" * 200000, timeout_sec=3.0)
    assert_redos_immune(OBJC_RULES["doc"], "/*!" + "x" * 200000, timeout_sec=3.0)
    assert_redos_immune(OBJC_RULES["doc"], "///" + "x" * 200000, timeout_sec=3.0)


def test_objectivec_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    A method declared in an `@interface` -- Objective-C's primary public
    surface -- was invisible to the C-level export macros.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = OBJC_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("- (void) linkTo:(Anchor *)destination;"), "@interface method declaration"
    assert api.search("+ (BOOL) follow;"), "class method declaration"
    assert api.search("extern int HTAccMgr;"), "extern declaration (kept)"

    # #2940 (contract corollary 3) REVERSES the earlier "@implementation method
    # body" exclusion: Objective-C has no method-level visibility, so a method
    # DEFINITION is the public-by-default marker the way C's column-0 function
    # declarator (#2907), matlab's column-0 `function` and abap's `FORM` are.
    assert api.search("- (void) doWork {"), "method definition (public by default, #2940)"
    assert api.search("- (int)probeGlobals:(int)env {"), "typed-selector definition (#2940)"

    # Not declarations -- must not match.
    assert not api.search("+ ((slotNumber/10)%3)* 40;"), "wrapped arithmetic continuation"
    assert not api.search("+ ((slotNumber/10)%3)* 40 {"), "arithmetic continuation before a block"
    assert not api.search("[self doWork];"), "message send is a reference, not a declaration"

    # ReDoS detonation on an unclosed method type cast.
    assert_redos_immune(api, "- (" + "a " * 40000, timeout_sec=3.0)


def test_objectivec_calls_out():
    from gitgalaxy.standards.language_standards.languages.objectivec import DEFINITION
    from _strict_harness import assert_redos_immune

    pattern = DEFINITION["rules"]["calls_out"]
    ignore_set = DEFINITION["rules"]["_calls_out_ignore"]

    # #5639: group 1 is a C call, group 2 a send's receiver, group 3 its selector, group 4 the selector of a
    # keyword send to a call receiver (`[f(x) a:1]`).
    assert pattern.groups == 4

    def callees(text):
        return [m.group(1) or m.group(3) or m.group(4) for m in pattern.finditer(text)]

    assert callees("[self probeBranch:argv]") == ["probeBranch"]
    assert callees("[self probeIo:argv]") == ["probeIo"]
    assert callees("[self probeRisk:argv]") == ["probeRisk"]
    assert callees("free(x)") == ["free"]
    assert callees("abort()") == ["abort"]
    assert callees("exit(payload)") == ["exit"]

    # #10128: `self` is a receiver (group 2), not an ignored name; as a selector `[Cls self]` it is a send.
    assert "self" not in ignore_set
    assert callees("[Cls self]") == ["self"]
    assert callees("[self foo]") == ["foo"]

    # Negatives
    assert callees("id x = condition ? self: other;") == []  # a ternary colon is not a send
    assert callees("goto fail;") == []

    # ReDoS check
    assert_redos_immune(pattern, "a" * 50000 + " (", timeout_sec=2.0)
