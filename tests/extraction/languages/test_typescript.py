"""
TypeScript extraction hardening (epic #813, issue #815). See
tests/extraction/how_to_harden_extraction.md for the methodology.

Covers all four extraction gauntlets for typescript in one file: func_start,
args, class_start, _dependency_capture. Migrated out of the four old
monolithic dict files (test_function_extraction_strict.py,
test_args_extraction_strict.py, test_class_extraction_strict.py,
test_dependency_extraction_strict.py) -- typescript's entries were removed
from those four when this file was added.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# tests/ has no __init__.py anywhere in this repo, so a dotted
# `tests.extraction._extraction_harness` import only works by accident
# locally (e.g. `python -m pytest` from the repo root happens to put the
# root on sys.path) and fails in CI, which invokes the `pytest` console
# script directly. Insert this file's parent (tests/extraction/) onto
# sys.path instead, so the harness imports as a plain top-level module.
_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from typing import Any

from _extraction_harness import (  # noqa: E402 # type: ignore
    assert_invalid_no_match,
    assert_pathological_dependency_match,
    assert_pathological_match,
    assert_redos_immune,
    assert_valid_dependency_match,
    assert_valid_match,
)

TS_RULES = LANGUAGE_DEFINITIONS["typescript"]["rules"]

# ==============================================================================
# FUNC_START (func_start)
# ==============================================================================
FUNCTION_CASES: dict[str, Any] = {
    "valid": [
        # Modern idiom (carried forward)
        ("public async TargetFunc<T>() {", "TargetFunc"),
        ("export const TargetFunc = (req): Res =>", "TargetFunc"),
        ("function TargetFunc<T, U>(", "TargetFunc"),
        # Syntax-era / feature coverage
        ("function* TargetFunc() {", "TargetFunc"),  # generator
        ("async function* TargetFunc() {", "TargetFunc"),  # async generator
        ("export default function TargetFunc() {}", "TargetFunc"),  # default export
        ("abstract class Foo {\n  abstract TargetFunc(): void;\n}", "TargetFunc"),  # abstract method, no body
        ("interface Foo {\n  TargetFunc(x: number): void;\n}", "TargetFunc"),  # interface method signature
        ("namespace Foo {\n  export function TargetFunc() {}\n}", "TargetFunc"),  # namespaced export
        ("function TargetFunc(this: Window, x: number) {", "TargetFunc"),  # explicit `this` parameter
        (
            "class Foo {\n  private readonly TargetFunc = (x: number) => x * 2;\n}",
            "TargetFunc",
        ),  # private readonly arrow class field
        (
            "@Component({ selector: 'app-root' })\nexport class AppComponent {\n  TargetFunc() {}\n}",
            "TargetFunc",
        ),  # decorated Angular component method
        (
            "export const TargetFunc: React.FC<Props> = ({ a, b }) => {",
            "TargetFunc",
        ),  # typed-arrow assignment with explicit type annotation (was a real bug, now fixed)
        # new issues fixed
        ("const _alt: Alt2<URI>['alt'] = (fa, that) => {", "_alt"),
        ("  isUnderTest: () => {", "isUnderTest"),
        ("  dispose() {", "dispose"),
        ("  [Symbol.asyncIterator]() {", "[Symbol.asyncIterator]"),
        ("this._emitManyFn = (items) => {", "_emitManyFn"),
        ("const predicate = (event) => {", "predicate"),
        # #1630: callback-typed parameters carry their own `(...)`, which used to
        # end the flat parameter-list class early and drop the whole signature
        (
            "constructor(transport: ConnectionTransport, onDisconnect: () => void) {",
            "constructor",
        ),  # constructor with a zero-arg callback parameter
        (
            "  constructor(private readonly onClose: (code: number) => void, retries: number) {",
            "constructor",
        ),  # parameter-property constructor, callback first
        (
            "addObjectListener(eventName: (string | symbol), handler: (...args: any[]) => void) {",
            "addObjectListener",
        ),  # method with a parenthesized type and a rest-args callback
        (
            "  subscribe(topic: string, listener: (payload: Message) => void): Unsubscribe {",
            "subscribe",
        ),  # method with a callback parameter and a return type
        (
            "  private retry(task: () => Promise<void>, onFail: (err: Error) => void): void {",
            "retry",
        ),  # modifier-prefixed method with two callback parameters
    ],
    "invalid": [
        "class TargetFunc implements Interface",
        "interface TargetFunc",
        "type Foo = (a: T) => R;",  # type alias -- was a real bug, now fixed
        "export type Foo = (a: T) => R;",
        "f: (...a: A) => B,",  # arrow function type annotation defined at the start of a line
        "class Foo {\n  @Input() TargetFunc: string;\n}",  # decorated field, not a method
        "type TargetFunc = () => void;",
        "if (this.TargetFunc as unknown as boolean) {",
        "with (shape) {",  # #2539: with-statement lookalike (invalid TS, but real in misrouted JS-ish text)
        # NOTE: string-literal lookalikes (`let query = "function Foo() {";`) are
        # NOT tested here as an invalid case -- func_start's own regex has no
        # way to know it's inside a string (that's Prism's/detector.py's job).
        # The real fix (matching against shielded code) lives in
        # detector.py's _slice_by_braces and is tested at that level in
        # test_detector.py::test_detector_js_ts_string_literal_no_longer_hallucinated_as_function.
    ],
    "pathological": [
        ("export \n default \n async \n function \n TargetFunc \n < \n T \n , \n U \n > \n (", "TargetFunc"),
        (
            "@Injectable()\n@Component({\n  selector: 'x',\n  template: '',\n})\nexport class Foo {\n  @HostListener('click')\n  TargetFunc() {}\n}",
            "TargetFunc",
        ),  # stacked class + method decorators
        (
            "function TargetFunc<T extends Record<string, number>>(x: T) {",
            "TargetFunc",
        ),  # one-level-nested generic bound (the established idiom's actual
        # supported depth -- see the known-limitation test below for why
        # this doesn't extend to 2+ levels)
        (
            "export \n const \n TargetFunc \n : \n React.FC<Props> \n = \n ( \n { \n a, \n b \n } \n ) \n => \n {",
            "TargetFunc",
        ),  # typed arrow assignment split across every plausible boundary
        (
            "async \n function \n * \n TargetFunc \n ( \n ) \n {",
            "TargetFunc",
        ),  # async generator split vertically
        (
            "public \n static \n readonly \n TargetFunc \n = \n async \n ( \n x: number \n ) \n : \n Promise<void> \n => \n {",
            "TargetFunc",
        ),  # deeply modifier-stacked static async arrow field
        (
            "export \n abstract \n class \n Foo \n { \n abstract \n TargetFunc \n ( \n x: number \n ) \n : \n void \n ; \n }",
            "TargetFunc",
        ),  # abstract method split vertically
        (
            "interface Foo {\n  TargetFunc<T extends unknown>(x: T): Promise<T[]>;\n}",
            "TargetFunc",
        ),  # generic interface method with generic return type
        (
            "class Foo {\n  #TargetFunc() {}\n}",
            "TargetFunc",
        ),  # private field method (ECMAScript private syntax)
        (
            "export default class {\n  TargetFunc() {}\n}",
            "TargetFunc",
        ),  # anonymous default-exported class with a method
    ],
}


@pytest.mark.parametrize("payload,expected_name", FUNCTION_CASES["valid"])
def test_typescript_func_start_valid(payload, expected_name):
    assert_valid_match(TS_RULES["func_start"], payload, expected_name, "typescript.func_start")


@pytest.mark.parametrize("payload", FUNCTION_CASES["invalid"])
def test_typescript_func_start_invalid(payload):
    assert_invalid_no_match(TS_RULES["func_start"], payload, "typescript.func_start")


@pytest.mark.parametrize("payload,expected_name", FUNCTION_CASES["pathological"])
def test_typescript_func_start_pathological(payload, expected_name):
    assert_pathological_match(TS_RULES["func_start"], payload, expected_name, "typescript.func_start")


@pytest.mark.parametrize(
    "payload",
    [
        "describe('parser', () => {",
        "$(document).ready(function() {",
        "jQuery.each(items, function() {",
    ],
)
def test_typescript_func_start_bare_call_with_inline_callback_does_not_match(payload):
    """
    #1630 widened the parameter-list class to allow nested parens. A bare call
    statement at line start whose argument is an inline callback (a test
    framework's `describe(...)` block, a jQuery-style `function() {` argument)
    ends in `() {` or `() => {` too, so it must still not read as a method
    definition. The nested group only absorbs a balanced inner `(...)`: here
    the `{` sits inside the call's still-open argument list, so the outer
    list never closes before it. (No `$` / `jQuery` name lookahead is involved:
    `$` and `jQuery` are ordinary names, see test_js_ts_dollar_jquery_member_forms_10124.py.)
    """
    assert_invalid_no_match(TS_RULES["func_start"], payload, "typescript.func_start")


def test_typescript_func_start_string_literal_lookalike_still_matches_at_regex_level():
    """
    Companion to the known-limitation test above: documents that func_start's
    OWN regex still matches a string-literal lookalike when tested in
    isolation (as this file does) -- the real fix for this lives in
    detector.py's _slice_by_braces (matching against shielded code), not in
    the regex itself, and is verified at that level, not here. See
    test_detector.py::test_detector_js_ts_string_literal_no_longer_hallucinated_as_function.
    """
    func_start = TS_RULES["func_start"]
    assert func_start.search('let query = "function Foo() {";'), (
        "documents current (expected, pipeline-level-fixed-elsewhere) regex behavior"
    )


def test_typescript_func_start_redos_immunity():
    """
    ReDoS sweep for the type-annotation-skip zone added to the assignment
    alternative (epic #813/#815): bounded to `{0,200}` and excludes `=`/`;`/
    `{`, so an unterminated `IDENT: <garbage>` payload must resolve linearly.
    """
    func_start = TS_RULES["func_start"]
    assert_redos_immune(func_start, "Foo: " + "a" * 100000, timeout_sec=3.0)
    assert func_start.search("const Foo: React.FC<Props> = (p) => {"), "sanity: real case still matches"


def test_typescript_func_start_known_limitation_function_type_annotation_with_own_arrow():
    """
    Documents a known, NOT-fixed limitation in the type-annotation-skip zone
    added for the React.FC-style fix above: the skip zone excludes `=` (so it
    can't cross the real assignment), but a function-TYPE annotation can
    contain its own `=>` (e.g. `const Foo: (x: number) => void = (x) => {`),
    whose `=` is the first character of that `=>`. The skip zone stops one
    character too early there, so the lookahead's subsequent `=`-search
    matches the type's own arrow instead of the real assignment, and the
    whole alternative fails to anchor to `Foo` (the engine then finds a
    later, unintended match instead -- e.g. anchoring to `void`). Excluding
    `=` more narrowly (allow it only as part of a literal `=>`) is possible
    but was judged not worth the added pattern complexity/risk for this
    pass -- recorded here rather than silently accepted so a future pass
    can decide deliberately, not rediscover it.
    """
    func_start = TS_RULES["func_start"]
    m = func_start.search("const Foo: (x: number) => void = (x) => {")
    assert m and m.group(0) != "Foo", "documents current (accepted) behavior: Foo itself is not what matches here"


def test_typescript_func_start_known_limitation_generic_nesting_beyond_one_level():
    """
    Documents a known, NOT-fixed limitation shared by every "Rule 11"
    one-level-nesting fix in this codebase: the idiom
    `<(?:[^<>]|<[^<>]*>)*>` handles exactly one level of self-nesting, not
    arbitrary depth. A 2+-level-nested generic bound
    (`Record<string, Array<Map<string, number>>>`, three levels deep) breaks
    the same way the original flat `<[^>]*>` broke on one level. True
    arbitrary-depth support would need real recursive matching, which
    Python's `re` module doesn't support without switching to the third-
    party `regex` package -- judged out of scope for this pass given how
    rare 3+-level-deep generic bounds are in real code relative to the
    1-level case this fix targets.
    """
    func_start = TS_RULES["func_start"]
    assert not func_start.search("function TargetFunc<T extends Record<string, Array<Map<string, number>>>>(x: T) {"), (
        "documents current (accepted) behavior: 2+-level nesting is not supported"
    )


# ==============================================================================
# ARGS (args)
# ==============================================================================
ARGS_CASES: dict[str, Any] = {
    "valid": [
        ("function TargetFunc<T>(val: T): T {", "TargetFunc"),
        ("public TargetFunc(private id: string) {", "TargetFunc"),
        ("constructor(private readonly logger: Logger, public id: string) {", None),
        ("function foo(a: Record<string, (x: number) => void>) {", None),  # nested-paren generic param (Rule 11)
        ("function foo({ a, b = 1, ...rest }: Props) {", None),  # destructured param w/ default and rest
        # #2773: the declaration shapes the new `{`-or-`:` anchor must keep.
        ("  select(index: number): void {", None),  # class method, body
        ("  select(index: number): void;", None),  # interface / overload signature
        ("  currentNode(position: number) {", None),  # method, no return type
        ("  get size(): number {", None),  # accessor
        ("  static create(name: string): Node {", None),
        ("  #privateMethod(a: string): void {", None),
        ("  [Symbol.iterator](): Iterator<T> {", None),
        # A constructor cannot have a return type, so a bodyless overload
        # signature terminates in a bare `;` -- named explicitly by the rule.
        ("\tconstructor(runner: () => void, timeout: number);", None),
        ("\tconstructor();", None),
        # Arrow parameter lists, with and without a return-type annotation.
        ("const f = (a: number, b: number) => a + b;", None),
        ("const g = (a: A): Either<E, B> => right(a);", None),
    ],
    "invalid": [
        "return TargetFunc<string>(val);",
        "catch (e: any) {",
        "with (shape) {",  # #2539: with-statement lookalike (statement shape: space before paren)
        # #2773: bare CALL STATEMENTS at line start. This shape used to match
        # -- 6133 of this arm's 9159 crucible-corpus hits were call sites, and
        # `describe(kit);`/`expect(kit);` in the keyword-rosetta shell were two
        # of them. A call consumes a parameter surface; it does not declare one.
        "TargetFunc(a, b);",
        "  describe(kit);",
        "  expect(kit);",
        "    super(kind, range);",
        "\t\tassert(false);",
        "  this._doSomething(value);",
        # The same call as the tail of a member chain or an operand.
        "  isThing(x) && isOther(y);",
        "  first(a), second(b);",
        # #2773: an over-reaching arrow arm used to score a parenthesised
        # EXPRESSION as a parameter list whenever a `=>` turned up later on the
        # line (384 crucible hits). Only a return-type annotation may sit
        # between a real parameter list and its `=>`.
        "  some((type as UnionType).types, t.foo);",
    ],
    "pathological": [
        (
            # NOTE: expected_name is None here (not "TargetFunc") deliberately --
            # args' own alternatives don't all reliably anchor to the enclosing
            # function name (e.g. a nested callback parameter's own `=>` can
            # win the leftmost-match race over the outer `function ... (`
            # alternative when the outer parameter list contains nested
            # parens). args' job is proving a parameter block is captured
            # without ReDoS, not name-anchoring -- the original monolithic
            # test suite this was migrated from never actually checked the
            # name for args either (this file's own `assert_pathological_match`
            # would otherwise now enforce that check where the old harness
            # silently didn't).
            "export \n function \n TargetFunc \n < \n T extends Record<string, any> \n > \n (\n  config: Partial<T>,\n  callback: (err: Error | null) => void\n) \n {",
            None,
        ),
        (
            "constructor(\n  @Inject(TOKEN) private readonly service: FooService,\n  @Optional() private bar?: BarService,\n) {",
            None,
        ),  # Angular DI-decorated constructor params, vertical
        (
            "function foo(\n  a: Map<string, Array<Record<string, number>>>,\n  b: (x: number, y: number) => Promise<void>,\n) {",
            None,
        ),  # deeply nested generic + function-type param, vertical
    ],
}


@pytest.mark.parametrize("payload,expected_name", ARGS_CASES["valid"])
def test_typescript_args_valid(payload, expected_name):
    assert_valid_match(TS_RULES["args"], payload, expected_name, "typescript.args")


@pytest.mark.parametrize("payload", ARGS_CASES["invalid"])
def test_typescript_args_invalid(payload):
    assert_invalid_no_match(TS_RULES["args"], payload, "typescript.args")


@pytest.mark.parametrize("payload,expected_name", ARGS_CASES["pathological"])
def test_typescript_args_pathological(payload, expected_name):
    assert_pathological_match(TS_RULES["args"], payload, expected_name, "typescript.args")


def test_typescript_with_statement_excluded_but_with_method_still_counts_regression():
    """
    Regression test for issue #2539 (TypeScript side). TypeScript duplicates
    javascript's func_start/args class-method branches with its own exclusion
    lists, and `with` was missing from both. Unlike javascript's plain
    exclusion-list add, `with` here joins the CONDITIONAL exclusion group
    (#2276 precedent: excluded only in the spaced statement shape
    `with (...)`), because `with` is a real, prominent method name in modern
    code (`Array.prototype.with` ES2023, Temporal's `.with()` -- ubiquitous
    in `.d.ts` files) that formatters always emit with zero space before the
    paren -- an unconditional exclusion would have permanently hidden those.
    """
    func_start = TS_RULES["func_start"]
    args = TS_RULES["args"]

    # Statement shape (space before paren) must NOT count.
    assert not func_start.search("with (shape) {"), "with-statement counted as func_start"
    assert not args.search("with (shape) {"), "with-statement counted as args"

    # Real `with` members (zero space, per every formatter) must STILL count.
    m = func_start.search("class Wrapper<T> {\n  with(index: number, value: T): Wrapper<T> {\n")
    assert m, "a real method named `with` must still count as func_start"
    dts = "interface PlainDate {\n  with(dateLike: PlainDateLike): PlainDate;\n}"
    assert func_start.search(dts), "a bodyless `.d.ts` signature named `with` must still count"
    assert args.search("  with(index: number, value: T): Wrapper<T> {"), (
        "a real method named `with` must still count for args"
    )


def test_typescript_args_bare_call_at_line_start_no_longer_matches():
    """
    #2773. `args` counts the parameters a callable DECLARES
    (docs/args_rule_contract.md), and until this fix the class-member arm was
    `^[ \\t]*IDENT(...)` with no declaration anchor at all -- equally the shape
    of a bare call statement. func_start carries the same ambiguity and keeps
    it (a func_start match is then validated by `_slice_by_braces`, which drops
    a call with no body); `args` has no such downstream validation for the
    FILE-level `struct_args` count, so the rule itself has to decide.

    What follows the parameter list is the discriminator: a declaration is
    followed by its body `{` or by a `:` return-type annotation, a call
    statement by `;`, `,`, `)`, `|`, `&` or `.`. Measured against a tree-sitter
    parse of language-crucible/data/typescript's own code stream, that anchor
    keeps 2900 of 3026 declarations and drops 6039 of 6133 call sites.
    """
    args = TS_RULES["args"]
    assert args.search("TargetFunc(a, b);") is None
    assert args.search("  describe(kit);") is None
    # A declaration's body brace or return-type annotation still matches.
    assert args.search("  TargetFunc(a: number, b: number) {") is not None
    assert args.search("  TargetFunc(a: number, b: number): void;") is not None


def test_typescript_args_bodyless_constructor_overload_still_matches():
    """
    #2773. A constructor is the one callable that cannot carry a return-type
    annotation, so a bodyless constructor overload signature ends in a bare `;`
    -- lexically identical to a call statement, and the only declaration shape
    the `{`-or-`:` anchor above cannot reach. All 125 declarations that anchor
    would otherwise drop on the crucible corpus are constructors, so the rule
    names `constructor` explicitly instead of accepting a bare `;` in general
    (which would readmit 4906 call statements).
    """
    args = TS_RULES["args"]
    assert args.search("\tconstructor(runner: () => void, timeout: number);") is not None
    assert args.search("  public constructor(uri: Uri);") is not None
    # ...but only for `constructor`: any other `;`-terminated member needs the
    # return-type annotation, and a `;`-terminated call still matches nothing.
    assert args.search("\tdispose(handle: number): void;") is not None
    assert args.search("\tdispose(handle);") is None
    assert args.search("\tconstructorish(a, b);") is None


def test_typescript_args_arrow_gap_is_bounded_to_a_return_type():
    """
    #2773. The arrow arm's gap between `)` and `=>` was `[^=;{]*` -- unbounded
    and newline-crossing, so any parenthesised expression matched as long as
    some `=>` turned up before the next `=`/`;`/`{`. On the crucible corpus
    that scored 384 casts, `if` conditions and grouped operands as parameter
    lists. Only a return-type annotation may legally sit there.

    Bounding it also RECOVERS real declarations: the over-long matches used to
    swallow arrow parameter lists that now match on their own (crucible
    typescript DECL 10326 -> 10975).
    """
    args = TS_RULES["args"]
    assert args.search("some((type as UnionType).types, t.foo);") is None
    assert args.search("if (!this._fired)\n  await helper.wait();") is None
    assert args.search("(a: A, b: B) => c") is not None
    assert args.search("(a: A): Either<E, B> => right(a)") is not None
    # A curried arrow's return type is a function type, so the annotation carries its
    # own parens -- the gap must step over them or this arm matches the INNER list.
    # fp-ts/Either.ts:1406, the shape that caught an over-strict first spelling.
    m = args.search(
        "export const tryCatchK =\n"
        "  <A extends ReadonlyArray<unknown>, B, E>(\n"
        "    f: (...a: A) => B,\n"
        "    onThrow: (error: unknown) => E\n"
        "  ): ((...a: A) => Either<E, B>) =>\n"
        "  (...a) =>\n"
    )
    assert m is not None
    assert "onThrow" in m.group(0), "matched the return type's inner list, not the real one"


# ==============================================================================
# CLASS_START (class_start)
# ==============================================================================
CLASS_CASES: dict[str, Any] = {
    "valid": [
        ("export class TargetEntity {", "TargetEntity"),
        ("export default abstract class TargetEntity", "TargetEntity"),
        ("enum TargetEntity {", "TargetEntity"),
        ("export abstract class TargetEntity<T> implements Bar<T>, Baz {", "TargetEntity"),
        ("@Injectable()\nexport class TargetEntity {", "TargetEntity"),  # decorated Angular service
        ("class TargetEntity extends Bar<Baz<Qux>> {", "TargetEntity"),  # nested generic in extends clause
        ("const enum TargetEntity {", "TargetEntity"),  # #1348: compile-time-only const enum
        ("export const enum TargetEntity {", "TargetEntity"),  # #1348: exported const enum
    ],
    "invalid": [
        "const a = class {}",
        "classyFunction()",
        "import { TargetEntity } from 'foo'",
        "type TargetEntity = { a: string };",
        "const TargetEntity = class {};",
    ],
    "pathological": [
        ("export \n default \n abstract \n class \n TargetEntity \n extends \n BaseEntity", "TargetEntity"),
        (
            "export \n class \n TargetEntity \n < \n T \n extends \n Comparable<T> \n > \n extends \n Base<T> \n implements \n Foo, \n Bar \n {",
            "TargetEntity",
        ),  # nested generic bound + extends + implements, vertically split (the real bug this fixed)
        (
            "@Entity()\n@Table({ name: 'targets' })\nexport class TargetEntity {",
            "TargetEntity",
        ),  # stacked class decorators (TypeORM-style)
    ],
}


@pytest.mark.parametrize("payload,expected_name", CLASS_CASES["valid"])
def test_typescript_class_start_valid(payload, expected_name):
    assert_valid_match(TS_RULES["class_start"], payload, expected_name, "typescript.class_start")


@pytest.mark.parametrize("payload", CLASS_CASES["invalid"])
def test_typescript_class_start_invalid(payload):
    assert_invalid_no_match(TS_RULES["class_start"], payload, "typescript.class_start")


@pytest.mark.parametrize("payload,expected_name", CLASS_CASES["pathological"])
def test_typescript_class_start_pathological(payload, expected_name):
    assert_pathological_match(TS_RULES["class_start"], payload, expected_name, "typescript.class_start")


def test_typescript_class_start_nested_generic_extends_regression():
    """
    Regression test for a real bug (epic #813/#815): the generic step-over
    between the class name and the extends/implements check was flat
    (`<[^>]*>`), truncating at the FIRST `>` -- a one-level-nested generic
    bound (`class Foo<T extends Comparable<T>> extends Bar {`, a realistic
    bounded-generic pattern) left a stray `>` unconsumed right before the
    real `extends` clause, silently losing the ENTIRE extends/implements
    capture (group 2) even though the class name itself (group 1) still
    matched fine -- an easy bug to miss since the primary capture looked
    correct.
    """
    old_pattern_group2_lost = TS_RULES["class_start"].groups == 2  # sanity the rule still has both groups
    assert old_pattern_group2_lost

    class_start = TS_RULES["class_start"]
    m = class_start.search("class Foo<T extends Comparable<T>> extends Bar {")
    assert m and m.group(1) == "Foo", "class name capture regressed"
    assert m.group(2) and "Bar" in m.group(2), "extends clause still lost behind a nested generic bound"


def test_typescript_class_start_redos_immunity():
    """ReDoS sweep for the widened one-level-nesting generic step-over."""
    class_start = TS_RULES["class_start"]
    assert_redos_immune(class_start, "class Foo<" + "a" * 100000, timeout_sec=3.0)
    assert class_start.search("class Foo<T extends Comparable<T>> extends Bar {")


# ==============================================================================
# DEPENDENCY (_dependency_capture)
# ==============================================================================
DEPENDENCY_CASES: dict[str, Any] = {
    "valid": [
        ('import type { Node } from "./ast/node";', "./ast/node"),
        ('export * from "../utils";', "../utils"),
        ('import * as fs from "fs";', "fs"),  # namespace import
        ('import Foo, { Bar, Baz } from "./foo";', "./foo"),  # default + named import
        ('const x = await import("./dynamic-module");', "./dynamic-module"),  # dynamic import()
        ('import "./side-effect-only";', "./side-effect-only"),  # side-effect-only import -- was a real bug, now fixed
        ('export { Foo } from "./foo";', "./foo"),  # re-export
    ],
    "invalid": [
        'let from_path = "x";',
        'let fromPath = "not/a/real/import";',
    ],
    "pathological": [
        (
            "import \n type \n { \n  ASTNode \n } \n from \n '@typescript-eslint/parser'",
            "@typescript-eslint/parser",
        ),
        (
            'import \n "./side-effect-only-vertical"',
            "./side-effect-only-vertical",
        ),  # the new bare-import alternative, vertically split
        (
            'export \n * \n from \n "../deeply/nested/relative/path"',
            "../deeply/nested/relative/path",
        ),
    ],
}


@pytest.mark.parametrize("payload,expected_path", DEPENDENCY_CASES["valid"])
def test_typescript_dependency_capture_valid(payload, expected_path):
    assert_valid_dependency_match(
        TS_RULES["_dependency_capture"], payload, expected_path, "typescript._dependency_capture"
    )


@pytest.mark.parametrize("payload", DEPENDENCY_CASES["invalid"])
def test_typescript_dependency_capture_invalid(payload):
    assert_invalid_no_match(TS_RULES["_dependency_capture"], payload, "typescript._dependency_capture")


@pytest.mark.parametrize("payload,expected_path", DEPENDENCY_CASES["pathological"])
def test_typescript_dependency_capture_pathological(payload, expected_path):
    assert_pathological_dependency_match(
        TS_RULES["_dependency_capture"], payload, expected_path, "typescript._dependency_capture"
    )


def test_typescript_dependency_capture_side_effect_import_regression():
    """
    Regression test for a real bug (epic #813/#815): side-effect-only
    imports (`import "./styles.css";`, extremely common for CSS/polyfill
    imports with no bound name) have no `from` keyword and no parens at all
    -- neither of the two original alternatives (the `from`-requiring one,
    the `require`/`import(...)`-parenthesized one) matched them, so this
    entire common import style produced zero dependency-graph edges.
    """
    old_pattern_group_count = 2  # the two original alternatives, before the fix added a third
    pattern = TS_RULES["_dependency_capture"]
    assert pattern.groups > old_pattern_group_count, "the new bare-import alternative's group should be present"

    m = pattern.search('import "./styles.css";')
    assert m and any(g and "./styles.css" in g for g in m.groups()), "side-effect-only import still not captured"

    # Real forms using the other two alternatives must still work.
    m2 = pattern.search('import { Foo } from "./foo";')
    assert m2 and any(g and "./foo" in g for g in m2.groups())


def test_typescript_dependency_capture_redos_immunity():
    """ReDoS sweep for the new bare-import alternative."""
    pattern = TS_RULES["_dependency_capture"]
    assert_redos_immune(pattern, 'import "' + "a" * 100000, timeout_sec=3.0)
    assert pattern.search('import "./real-path";')
