# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
The `state_mutation` contract (#2765, docs/state_mutation_rule_contract.md), held
across every corpus language in one place.

    One hit is a statement that writes a new value into state that already
    exists: a re-assignment (plain, compound or ++), an in-place update of a
    container or structure, or a write through a mutable cell or reference.

The per-language strict suites keep their one positive/negative pair per signal;
this module pins the contract's corollaries, which are exactly the shapes the
46-language audit found the old rules disagreeing on:

  1. a declaration is not a write, even a mutable one, even with an initializer
  2. a type, modifier or annotation naming mutable state is not a write
  3. a read, a bind, a cast is not a write
  4. one statement is one hit, and a token another rule owns for the same
     construct is not a second signal

Each language lists (positives, negatives). A positive must match at least once;
a negative must not match at all. `COUNTS` pins corollary 4 (exact hit counts).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.metrics.statistical_auditor import StatisticalAuditor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune  # type: ignore
from _timing import assert_scales_linearly  # type: ignore


def _rule(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"]


# lang -> (positives, negatives)
CASES = {
    # --- corollary 1: a declaration is not a write ---------------------------------
    "c": (
        [
            "x = 5;",
            "*result = NULL;",
            "p->next = q;",
            "arr[i] = 0;",
            "items++;",
            "items--;",
            "for (i = 0; i < n; i++) {",
            "x += 2;",
        ],
        [
            "int x = 5;",
            "PyThreadState *tstate = _PyThreadState_GET();",
            'const char *note = "text";',
            'fprintf(fp, "------------\\n");',
            "if (x == 5)",
            "if (a != b)",
            "x <= y",
            "static const Type valid[] = {",
        ],
    ),
    "cpp": (
        ["x = 5;", "ip += 3;", "N = N->next();", "std::swap(a, b);", "v.push_back(x);", "*p = &x;"],
        [
            "int *p = &x;",
            "mutable int held;",
            "std::move(items);",
            "std::atomic<int> counter;",
            "if (a && b) {",
            "auto& r = x;",
        ],
    ),
    "objective-c": (
        ["counter = 1;", "self.value = 1;", "items++;", '[self setName:@"x"];'],
        ['NSString *note = @"text";', "NXRun * r = theRuns->runs;", "if (x == y)", "[self doSomething];"],
    ),
    "go": (
        [
            "items = 1",
            "x, y = y, x",
            "w.closeAfterReply = true",
            "n++",
            "ch <- v",
            "delete(m, k)",
            "atomic.AddInt32(&n, 1)",
            "x, _ = f()",
            "*(*uint32)(ptr) = bits",
            "*((*unsafe.Pointer)(s)) = regs.Ptrs[i]",
            "(*abi.Face)(unsafe.Pointer(&out)).Data = x",
            "getg().m.spinning = true",
            "q.tail.ptr().next = l.head",
            "b.docker.(*Mock).getImage = f",
        ],
        [
            'note := "text"',
            "var x = 5",
            "_ = shape",
            "if x == 5 {",
            "v := <-ch",
            "case <-ctx.Done():",
            "return <-errCh",
            "for range <-ch {",
            "Done() <-chan struct{}",
            "a, b := f(), g()",
            "if f(a) == b {",
        ],
    ),
    "rust": (
        [
            "x = 2;",
            "*p = 5;",
            "count += 1;",
            "v.push(x);",
            "cell.borrow_mut();",
            "self.len = 0;",
            "self.0.u64x2 = v;",
            "a.0 += 10;",
            "Some(end) => expr = end,",
            "Type::Ptr(t) => ty = &t.elem,",
            "*x.get_unchecked_mut(usize::from(i)) = b;",
            "world.resource_mut::<T>().0 = 43;",
            "(*node).next = None;",
            "self.push::<Ret, _>(x);",
        ],
        [
            "let mut x = 1;",
            "let x = 1;",
            "fn f(&mut self, v: &mut Vec<u8>) {",
            "Cell::new(0)",
            "RefCell::new(0)",
            "AtomicUsize::new(0)",
            '#[cfg(feature = "x")]',
            "match x { A => 1, }",
            "Some(x) => x == 1,",
            "if a.get(0) == b {",
            "let (a, b) = pair;",
        ],
    ),
    "kotlin": (
        ["count = 1", "this.field = value", "field = maxRequests", "list.add(x)", "i++"],
        [
            "var count = 0",
            "val count = 0",
            "val list: MutableList<Int> = mutableListOf()",
            "AtomicInteger(0)",
            "if (a == b)",
            "foo(\n    a = 1,\n    b = 2,\n)",
        ],
    ),
    "scala": (
        ["count = 1", "isErroneous = true", "buf += x", "map.put(k, v)"],
        [
            "var count = 0",
            "val count = 0",
            "import scala.collection.mutable.ArrayBuffer",
            "new AtomicInteger(0)",
            "x => x + 1",
            "case Foo => 1",
        ],
    ),
    "swift": (
        ["count = 1", "self.result = result", "headers[name] = value", "items.append(x)", "total += 1"],
        [
            "var count = 0",
            "let count = 0",
            "func f(_ x: inout Int)",
            "mutating func bump() {",
            "@State private var x = 0",
            "if a == b {",
            "foo(a: 1, b: 2)",
        ],
    ),
    "zig": (
        ["x = 1;", "i += 1;", "ptr.* = 5;", "self.len = 0;", "map_index &= mask;"],
        ["var x: i32 = 0;", "const x: i32 = 0;", "_ = self;", "if (a == b)", ".{ .a = 1 }"],
    ),
    "javascript": (
        [
            "x = 1;",
            "this.parser = parser;",
            "obj.count += 1;",
            "arr[i] = v;",
            "n++;",
            "list.push(x);",
            "this.setState({ a: 1 });",
            "module.exports = f;",
        ],
        [
            "let first = items;",
            "var second = items;",
            "const x = 1;",
            "const te = this.elements;",
            "this.register(fn);",
            "if (a === b) {",
            "<Foo bar={x} />",
            "const f = (x) => x + 1;",
        ],
    ),
    "typescript": (
        ["x = 1;", "ctx.contextualType = Type.v128;", "count++;", "myMap.set(1, 2);", "myRef.current = value;"],
        [
            "let x = 1;",
            "const x: number = 1;",
            'this.error("x");',
            "let module = this.module;",
            "type X = { a: number };",
            "if (a == b) {",
        ],
    ),
    "java": (
        [
            "this.count = 5;",
            "result = convert(result);",
            "i++;",
            "list.add(x);",
            "map.put(k, v);",
            "counter.incrementAndGet();",
        ],
        [
            "volatile int held;",
            "AtomicInteger counter;",
            "private final AtomicBoolean used = new AtomicBoolean();",
            "public void setResourceLoader(ResourceLoader r) {",
            "@Setter",
            "int x = 5;",
            "if (a == b)",
            "x -> x + 1",
        ],
    ),
    "csharp": (
        [
            "myField = 5;",
            "_termState = saveTerm;",
            "x = a << 2;",
            "list.Add(x);",
            "Mutate(ref items);",
            "Mutate(out items);",
            "count++;",
        ],
        [
            "int x = 5;",
            "var x = 5;",
            "public int X { get; set; }",
            "volatile int held;",
            "void F(ref int x, out int y) {",
            "F(out var result);",
            "oldSolution =>",
            "if (x == 5)",
        ],
    ),
    "dart": (
        ["_hasBeenAnnotated = true;", "index -= 1;", "list.add(1);", "setState(() {});", "notifyListeners();"],
        ['final note = "text";', "var x = 1;", "int x = 1;", "list.length;", "if (a == b)"],
    ),
    "groovy": (
        ["count = count + 1", "x = 5", "versionCode = 1", "list.add(x)", "n++"],
        ["def x = 5", "String s = 'x'", "count == expected", "@Setter", "x =~ /re/"],
    ),
    "lua": (
        ["x = 5", "counter = 1", "count = count + 1", "_G.x = nil", "t.field = 1", "table.insert(t, v)"],
        ["local a = {}", "local count = 0", "if x == 5 then", "  entry_type = core.MENU_ENTRY,", "table.concat(t)"],
    ),
    "perl": (
        [
            "push @arr, 1;",
            "push(@stack, $items);",
            "pop(@stack);",
            "$x = 1;",
            "$h{a} = 1;",
            "$obj->{name} = 'x';",
            "$n++;",
            "delete $h{a};",
        ],
        [
            'my $note = "text";',
            "my $self = shift;",
            "my ($items) = @_;",
            "our $VERSION = '1';",
            "if ($x == 1) { }",
            'DelCheck => q{"Can\'t delete"},',
        ],
    ),
    "php": (
        [
            "$x = 5;",
            "$this->count = 1;",
            "$tax_query[] = array();",
            "$n++;",
            "array_push($a, 1);",
            # #11125: in-place functions, destructuring, nested and dynamic targets
            "sort($a);",
            "\\ksort($a);",
            "list($a, $b) = $p;",
            "[$a, $b] = $p;",
            "[$k, $c[X]] = $o;",
            "$a[$b['k']] = 1;",
            "$this->{$c} = 1;",
            "return $x = f();",
            "if ($a) $x = null;",
            "$x = [];",
            "$x ??= [];",
        ],
        [
            "global $wpdb;",
            "if ($a == $b)",
            "$a === $b",
            "foreach ($arr as $k => $v)",
            "function f(&$x) {",
            # #11125: parameter defaults and property / static declarations
            "function f($a = 1, $b = null) {",
            "function f(?string $x = null) {",
            "    $priority = false,",
            "function f($t = array('a'), $q = '\\'') {",
            "private $x = [];",
            "protected ?string $basePath = null;",
            "static $a = null;",
            "$this->sort($a);",
            "Arr::sort($a);",
            "function sort($a) {",
            "unset($a['b']);",  # `cleanup`'s token (contract corollary 4)
            "function sort($k)",
        ],
    ),
    "ruby": (
        [
            "@x = 1",
            "@@count += 1",
            "arr.push(1)",
            "items.pop",
            "arr << x",
            'list << "s"',
            "hash.merge!(other)",
            "@memo ||= compute",
            # #2817: a plain local re-assignment now counts (was a negative before).
            "x = 1",
            "arr[0] = 1",
            # #11125: ivar / global / constant-receiver targets, compound, multiple, condition, block
            "@h[k] = v",
            "x ||= v",
            "x += 1",
            "a &&= b",
            "self[:k] ||= 1",
            "@request.env[h] = 1",
            "Const::X.attr = 1",
            "ENV['A'] = 1",
            "a, b = f",
            "*a, b = f",
            "$g = 1",
            "if x = f",
            "{ n += 1 }",
            "foo.each { |a| total += a }",
            "a.transform_values!(&:x)",
            "a.fill(0)",
        ],
        # `CONST = 1` is a constant assignment (freeze_hits, not flux); `=~`/`=>`/`==`
        # are not writes; a bare `def delete` is a declaration; heredoc/singleton open.
        [
            "class << self",
            "def delete",
            "<<~EOS",
            "arr.length",
            "CONST = 1",
            "x =~ /re/",
            "k => v",
            "def sort!(a)",
            "A::B = 1",
            "A::B ||= 1",
            "foo(a: 1)",
            "if a == b",
        ],
    ),
    "haskell": (
        ["modifyIORef ref (+1)", "writeIORef ref 0", "writeTVar tv x", "putMVar mv x", "modify (+1)"],
        [
            "counter :: IORef Int",
            "region :: IORef Int",
            "x <- readIORef ref",
            "d <- defaultUserDataDir",
            "newtype App = App (StateT S IO ())",
            "modifyIORefs",
        ],
    ),
    "python": (
        # #2817: a plain assignment statement is a write (corollary 1 fallback).
        ["self.value = 1", "items.append(1)", "global counter", "x = 1", "obj.attr = 1", 'd["k"] = 1'],
        # kwargs / default params have no space before `=`; annotated assignment is a
        # declaration-with-initializer; `==` is a comparison.
        ["print(self.value)", "x == 1", "foo(x=1)", "def f(x=1):", "x: int = 1"],
    ),
    "embedded_python": (
        # #2817: same plain-assignment arm as python. Hardware-toggle arm (corollaries
        # 3 & 4): `.value(arg)` and the no-arg `.on()/.off()/.high()/.low()/.toggle()`
        # imperative forms are writes; a `.value()` getter, an event-subscribe
        # `.on(evt, cb)`, and a `.value` read are not.
        ["x = 1", "obj.attr = 1", "led.value(1)", "global counter", "led.on()", "pin.toggle()"],
        [
            "led.value == 1",
            "x == 1",
            "foo(x=1)",
            "def f(x=1):",
            "x: int = 1",
            "if pin.value() == 0:",  # corollary 3: the value getter is a read
            "return sensor.value()",  # corollary 3: getter read, no assignment
            "emitter.on('evt', cb)",  # corollary 4: event subscription (events/listeners own it)
        ],
    ),
    # --- corollary 4: a token another rule owns is not a second signal ----------------
    "dockerfile": (
        ["RUN export COUNTER=1", 'export NOTE="text"'],
        ["ENV REGION=1", "ENV HOME_ZONE 2", "ARG SHAPE"],
    ),
    "matlab": (
        ["x = 5;", "data(1) = value;", "s.a.b = 5;"],
        ["clear scratch", "clearvars leftover", "if x == 1"],
    ),
    "m4": (
        ["pushdef([foo], [bar])", "m4_append([NOTE], [x])"],
        ["popdef([foo])", "m4_popdef([foo])", "AC_SUBST(FOO)"],
    ),
    "apex": (
        ["insert acc;", "update accounts;", "counter = 1;", "count++;", "acct.Description += 'x';", "list.add(x);"],
        ["delete acc;", "undelete acc;", "conn.clear();", "Integer x = 5;", "System.debug('hi');", "if (a == b)"],
    ),
    "sqlite": (
        [
            "UPDATE users SET status = 'inactive' WHERE id = 1;",
            "ALTER TABLE t RENAME TO u;",
            "REPLACE INTO t VALUES (1);",
            "INSERT INTO t VALUES (1) ON CONFLICT DO UPDATE SET x = 1;",
        ],
        [
            "SELECT * FROM users;",
            "project TEXT NOT NULL REFERENCES projects(project) ON UPDATE CASCADE,",
            "CREATE TABLE t (x SET);",
        ],
    ),
    # --- fallback family / anchoring fixes -------------------------------------------
    "cobol": (
        ["MOVE X TO Y.", "COMPUTE COUNTER-B = 2.", "ADD 1 TO X.", "STRING A DELIMITED BY SIZE INTO B."],
        ["END-STRING", "END-ADD.", "END-COMPUTE", "REPLACE ==A== BY ==B==.", "IF X > 0"],
    ),
    "assembly": (
        ["\txchg eax, ebx", "\tinc eax", "loop1: dec ecx", "    xadd [mem], eax"],
        ['.include "cpm65.inc"', "include 'LIB\\FASMARM.INC'", "\tmov eax, ebx"],
    ),
    "ada": (
        ["X := 5;", "Count := 1;", "Rec.Field := 2;", "Arr (I) := 3;"],
        ["X : Integer := 5;", "X : constant Integer := 5;", "X = 5", 'Note : String := "text";'],
    ),
    "fortran": (
        ["X = 1", "myvar = 5", "mystruct%field = 1", "      COUNTER = 1", "DO I = 1, N", "10    X = 2"],
        ["INTEGER :: X = 1", "CALL foo(x)", "KIND = 5", "LEN = 10", "      CALL foo(UNIT = 10)"],
    ),
    "abap": (
        [
            "MOVE lv_a TO lv_b.",
            "lv_note = 'text'.",
            "rv_bool = abap_true.",
            "lr_item = get_item( iv_path ).",
            "<ls_step>-flag = abap_false.",
        ],
        [
            "DATA lv_x TYPE i.",
            "DATA(lv_x) = get( ).",
            "IF lv_a = lv_b.",
            "    iv_path = lv_path",
            "    ii_log  = ii_log ).",
            "WHERE field = value",
        ],
    ),
    "shell": (
        ["x=5", "x+=1", "let x=1", "arr[0]=1"],
        ["declare x=1", "echo x", "echo x+=1", '[ "$a" == "$b" ]'],
    ),
    "yacc": (
        ["x = 5;", "$$ = $1;", "counter++;"],
        ["if (x == 5) { }", "char *ret = malloc(n);", "%define api.pure full"],
    ),
    "solidity": (
        ["balances[msg.sender] = amount;", "stack.push(items);", "count++;", "total += 1;"],
        [
            "payable(items);",
            "balances[msg.sender] == amount;",
            "uint256 proposalId = getProposalId(x);",
            "mapping(address account => bool) hasRole;",
        ],
    ),
    "scheme": (
        ["(set! x 5)", "(vector-set! v 0 2)", "(set-box! b 1)"],
        ["(+ x 1)", "(set-car! p 1)", "(define x 1)"],
    ),
}

# corollary 4: one statement is one hit
COUNTS = [
    ("sqlite", "UPDATE users SET status = 'inactive' WHERE id = 1;", 1),
    ("sqlite", "ALTER TABLE new_changes RENAME TO changes;", 1),
    ("go", "s = append(s, x)", 1),
    ("go", "for i = 0; i < n; i++ {", 1),  # go's paren-less for header is not a statement start; the `i++` is
    ("go", "*(*uint32)(ptr) = uint32(bits)", 1),
    ("rust", "Some(end) => expr = end,", 1),
    ("rust", "*a.get_unchecked_mut(i) = b;", 1),
    ("c", "for (i = 0; i < n; i++) {", 2),
    ("csharp", "Reduce(ref a, ref b, ref c);", 3),
    ("perl", "my $self = shift;", 0),
    ("dockerfile", "ENV REGION=1\nENV HOME_ZONE=2\nRUN export COUNTER=1", 1),
    # #2817: python / embedded_python / ruby plain-reassignment arm.
    ("python", "x = 1", 1),
    ("python", "count = count + 1", 1),
    ("python", "obj.attr = 1", 1),
    ("python", 'd["k"] = 1', 1),
    ("python", "foo(x=1)", 0),
    ("python", "def f(x=1):", 0),
    ("python", "x == 1", 0),
    ("python", "x: int = 1", 0),
    ("python", "x = 1\ny = 2", 2),  # one hit per statement
    ("python", "foo(\n    x = 1,\n)", 0),  # spaced kwarg on its own line, dropped by the comma guard
    ("python", "result = foo(\n    x=1,\n)", 1),  # the assignment counts, the kwarg does not
    ("embedded_python", "x = 1", 1),
    ("embedded_python", "led.value(1)", 1),
    ("embedded_python", "foo(x=1)", 0),
    # #2765 corollary 3/4: reading a getter into an assignment is ONE write (the
    # assignment), not two -- the `.value()` getter must not add a second hit.
    ("embedded_python", "val = self.pin.value()", 1),
    ("embedded_python", "if pin.value() == 0:", 0),
    ("embedded_python", "led.on()", 1),
    ("ruby", "x = 1", 1),
    ("ruby", "arr[0] = 1", 1),
    ("ruby", "CONST = 1", 0),  # constant assignment is freeze_hits, not flux
    ("ruby", "x == 1", 0),
    ("ruby", "def f(x = 1)", 0),  # default parameter is a declaration, not a statement
]

PAYLOADS = [
    "a" * 100000 + " =",
    "x = 1,\n" * 20000,
    "(" * 60000,
    "[" * 60000,
    "." * 60000,
    "-" * 100000,
    "a." * 50000,
    "$a" + "{x}" * 20000 + " =",
    "\t" * 50000 + "inc",
    # #11125: the Go / Rust call-result and match-arm targets
    "a(" * 30000,
    "a()" * 30000,
    "a::<" * 30000,
    "=> " * 30000,
    "=> a" + ".0" * 30000,
    "a" + "((b)" * 20000,
    # #11125: the PHP / Ruby nested-index, destructuring and target-list arms
    "$a" + "[b[c]" * 20000,
    "[$a" + "[b]" * 20000,
    "list(" * 20000,
    "for ($" * 20000,
    "a, " * 30000,
    "A::" * 30000,
    "a[b[" * 30000,
    "$a = " + " " * 100000,
    "$a" + "\xa0" * 100000,
    "if " * 30000,
]


@pytest.mark.parametrize("lang", sorted(CASES))
def test_state_mutation_contract_positive_and_negative(lang):
    rule = _rule(lang)
    positives, negatives = CASES[lang]
    for text in positives:
        assert rule.search(text), f"{lang}: contract positive did not match: {text!r}"
    for text in negatives:
        hits = [m.group(0) for m in rule.finditer(text)]
        assert not hits, f"{lang}: contract negative matched {hits!r} in {text!r}"


@pytest.mark.parametrize("lang,text,expected", COUNTS)
def test_state_mutation_one_statement_is_one_hit(lang, text, expected):
    assert len(_rule(lang).findall(text)) == expected


@pytest.mark.parametrize("lang", sorted(CASES))
def test_state_mutation_contract_rules_are_redos_immune(lang):
    rule = _rule(lang)
    for payload in PAYLOADS:
        assert_redos_immune(rule, payload, timeout_sec=3.0)


# #11125: the rule matches a plain `x = v`; the detector drops it when it is the first binding of `x` in its scope
# (corollary 1: a declaration is not a write). Each entry is (source, writes counted).
FIRST_BINDING = {
    "module first": ("x = 1\n", 0),
    "module rebind": ("x = 1\nx = 2\n", 1),
    "local first": ("def f():\n    x = 1\n", 0),
    "local is not the module's": ("x = 1\ndef f():\n    x = 2\n", 0),
    "parameter": ("def f(a, *b, c: int = 0, **d):\n    a = 1\n    b = 2\n    c = 3\n    d = 4\n", 4),
    "multi-line signature": ("def f(\n    a,\n    b=1,\n):\n    b = 2\n", 1),
    "async def": ("async def f(a):\n    a = 1\n", 1),
    "class body": ("class C:\n    x = 1\n    def f(self):\n        x = 2\n", 0),
    "after a nested def": ("def f():\n    x = 1\n    def g():\n        x = 2\n    x = 3\n", 1),
    "sibling defs": ("def f():\n    x = 1\ndef g():\n    x = 1\n", 0),
    "for target": ("for x, y in r:\n    pass\nx = 1\n", 1),
    "with target": ("with open(p) as fh:\n    pass\nfh = None\n", 1),
    "except target": ("try:\n    pass\nexcept E as e:\n    pass\ne = None\n", 1),
    "import": ("import os.path\nfrom a import (b, c as d)\nos = 1\nb = 1\nd = 1\n", 3),
    "def and class names": ("def f():\n    pass\nclass C:\n    pass\nf = w(f)\nC = w(C)\n", 2),
    "annotated then plain": ("x: int = 0\nx = 1\n", 1),
    "bare annotation binds nothing": ("x: int\nx = 1\n", 0),
    "augmented": ("x = 0\nx += 1\n", 1),
    "attribute and subscript": ("o.a = 1\nd[k] = 1\n", 2),
    "unpack first": ("a, b = 1, 2\n", 0),
    "unpack rebind": ("a = 0\na, b = b, 1\n", 1),
    "unpack into an object": ("a, o.b = 1, 2\n", 1),
    "chain first": ("a = b = 0\n", 0),
    "semicolons": ("x = 1; x = 2\n", 1),
    "one-line suite": ("if c: y = 0\ny = 1\n", 1),
    "walrus first": ("if (n := 1):\n    pass\n", 0),
    "walrus rebind": ("n = 0\nif (n := 1):\n    pass\n", 1),
    "global": ("def f():\n    global g\n    g = 1\n", 1),
    "nonlocal": ("def f():\n    n = 0\n    def g():\n        nonlocal n\n        n = 1\n", 1),
    "keyword argument on its own line": ("foo(\n    a = 1\n)\n", 0),
    "col-0 text in a docstring": ('def f(a):\n    """doc\nx = 1\n"""\n    a = 2\n', 1),
}


def _writes(lang: str, source: str) -> int:
    return StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(source, "")["equations"].get("state_mutation", 0)


@pytest.mark.parametrize("lang", ["python", "embedded_python"])
@pytest.mark.parametrize("name", sorted(FIRST_BINDING))
def test_state_mutation_python_first_binding_is_a_declaration(lang, name):
    source, expected = FIRST_BINDING[name]
    assert _writes(lang, source) == expected


def test_state_mutation_python_constants_module_stays_in_the_scan():
    """A module that only binds constants has no write, and is still code, not a data dump."""
    source = "".join(f"SETTING_{i} = {i}\n" for i in range(60))
    result = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(source, "")
    assert result["equations"].get("state_mutation", 0) == 0
    assert result["first_bindings"] == 60
    assert "first_bindings" not in result["mitigation_telemetry"]

    artifact = {
        "name": "settings.py",
        "path": "settings.py",
        "lang_id": "python",
        "coding_loc": 60,
        "total_loc": 60,
        "equations": result["equations"],
        "first_bindings": result["first_bindings"],
        "telemetry": {"identity_lock_tier": 1},
    }
    auditor = StatisticalAuditor(lang_defs=LANGUAGE_DEFINITIONS)
    kept, dropped = auditor.audit([dict(artifact)])
    assert [a["name"] for a in kept] == ["settings.py"] and not dropped
    del artifact["first_bindings"]
    kept, dropped = auditor.audit([artifact])
    assert not kept and "Zero-Density" in str(dropped)


def test_state_mutation_python_first_binding_scan_is_linear():
    assert_scales_linearly(
        lambda n: _writes("python", "def f(a):\n    x = (a,\n         1)\n    x = 2\n" * n), 300, 1200
    )


# #11125: the write forms the C / C++ / C# parser cells showed the rules missing, and their neighbours.
PARSER_CELL_WRITES = {
    "c-cast": ("c", "*(int *)p = v;", 1),
    "c-paren-member": ("c", "((T *)t)->f |= v;", 1),
    "c-paren-index": ("c", "(p)[0] = v;", 1),
    "c-pointer-sum": ("c", "*(f->data + f->size - 1) = 0x0F;", 1),
    "c-call-result": ("c", "MP_STATE_THREAD(x) -= v;", 1),
    "c-call-member": ("c", "f()->x = v;", 1),
    "c-after-paren": ("c", "if (a) x = 1;", 1),
    "c-after-else": ("c", "else x = 2;", 1),
    "c-after-case": ("c", "case 1: x = 2;", 1),
    "c-after-label": ("c", "retry: x = 1;", 1),
    "c-after-do": ("c", "do x = 1; while (0);", 1),
    "c-variable-named-override": ("c", "override = 1;", 1),
    "c-function-pointer-declaration": ("c", "void (*handler)(int) = NULL;", 0),
    "c-array-declaration": ("c", "int a[3] = {0};", 0),
    "c-designated-initializer": ("c", "struct s v = { .a = 1 };", 0),
    "c-declaring-macro": ("c", "DEFINE_THING(name) = { 0 };", 0),
    "cpp-qualified": ("cpp", "Logger::logger = init;", 1),
    "cpp-global-scope": ("cpp", "::g = 2;", 1),
    "cpp-qualified-definition": ("cpp", "int Foo::bar = 1;", 0),
    "cpp-arrow-mutator": ("cpp", "p->push_back(1);", 1),
    "cpp-stack-mutators": ("cpp", "s.push(1); s.pop();", 2),
    "cpp-pure-virtual": ("cpp", "virtual void f() const = 0;", 0),
    "cpp-defaulted-member": ("cpp", "Foo(Foo &&) noexcept = default;", 0),
    "cpp-deleted-constructor": ("cpp", "Foo() = delete;", 0),
    "csharp-expression-body": ("csharp", "set => _value = value;", 1),
    "csharp-return-coalesce": ("csharp", "return _cache ??= Build();", 1),
    "csharp-lambda-body": ("csharp", "Run(x => result = x);", 1),
    "csharp-after-paren": ("csharp", "if (a) x = 1;", 1),
    "csharp-after-case": ("csharp", "case 1: x = 2;", 1),
    "csharp-cast-target": ("csharp", "((Foo)o).A = 1;", 1),
    "csharp-call-result": ("csharp", "Foo().Bar = 1;", 1),
    "csharp-deconstruction": ("csharp", "(x, y) = (1, 2);", 1),
    "csharp-deconstruction-declaration": ("csharp", "(int x, int y) = Pair();", 0),
    "csharp-null-forgiving": ("csharp", "a!.b = 1;", 1),
    "csharp-sort": ("csharp", "span.Sort();", 1),
    "csharp-generic-mutator": ("csharp", "d.Add<int>(2);", 1),
    "csharp-object-initializer": ("csharp", "var o = new Foo { A = 1, B = 2 };", 0),
    "csharp-with-expression": ("csharp", "var p = q with { A = 1 };", 0),
    "csharp-block-statement": ("csharp", "{ x = 1; }", 1),
    "csharp-discard": ("csharp", "TryGet(out _);", 0),
}


@pytest.mark.parametrize(("lang", "source", "expected"), PARSER_CELL_WRITES.values(), ids=PARSER_CELL_WRITES.keys())
def test_state_mutation_parser_cell_forms(lang, source, expected):
    assert _writes(lang, source) == expected


@pytest.mark.parametrize(
    ("lang", "payload"),
    [
        ("c", "(" * 4000),
        ("c", "a((b) " * 1000),
        ("c", "x::" * 4000),
        ("c", ": a " * 4000),
        ("cpp", "->push " * 3000),
        ("csharp", "{ a.b " * 3000),
        ("csharp", "{ a = b " * 3000),
        ("csharp", "=> x(" * 3000),
        ("csharp", "(a," * 4000),
    ],
)
def test_state_mutation_parser_cell_rules_are_redos_immune(lang, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"], payload)


# The parser oracle counts the same sentence (#11125): a declaration, an initializer member and a discard are not writes.
ORACLE_WRITES = {
    "c": ("void M(int *p) { int x = 1; struct s v = { .a = 1 }; x = 2; *(p + 1) = 3; x++; (p)[0] += 1; }", 4),
    "cpp": ("void M(T* p) { auto x = 1; x = 2; p->push_back(1); s.pop(); std::swap(a, b); v.size(); }", 4),
    "csharp": (
        "class C { void M() { var o = new Foo { A = 1 }; var p = q with { A = 2 }; x = 1; x++; l.Add(1); "
        "F(ref a, out b); F(out var c); F(out _); d?.Sort(); } }",
        6,
    ),
}


@pytest.mark.parametrize("lang", ORACLE_WRITES)
def test_parser_oracle_counts_the_same_writes(lang):
    pytest.importorskip("tree_sitter_language_pack")  # the translator extra
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import family_oracle_ts

    source, expected = ORACLE_WRITES[lang]
    oracle = family_oracle_ts.get_oracle(lang)
    node = next(n for (name, _line), n in oracle.index(source).items() if name == "M")
    assert oracle.count(node)[0].get("mutation", 0) == expected
