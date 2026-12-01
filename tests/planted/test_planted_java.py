# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Java: the families that already have a baseline parser cell (calibration).

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Every snippet parses with the tree-sitter Java grammar
(`family_oracle_ts.get_parser("java")`, snippet wrapped in `class W { ... }`, `root_node.has_error` False; checked below).
Each case is (id, class, k, code): `k` is the exact number of the family's constructs the contract says the snippet holds.
Snippets are scored through Prism(...).split_streams() + StructuralExtractor(...).splice() reading `equations[family]`.
`CASES` is the blind set (committed before the rule was read). `ADDED` holds cases written after seeing results or by the
independent review (reported separately). `XFAIL` maps (family, case id) to the issue (or owner-question note) for engine misses.
Java's real forms only: `//` and `/* */` comments, `/** */` javadoc, string literals, text blocks, char literals.
String literals are masked for java (PR #9628): a keyword inside a string is a hit of zero.
"""

from __future__ import annotations

import os
import sys
import textwrap

import pytest

_TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "tools")
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from family_oracle_ts import get_parser  # noqa: E402
from family_planted_runner import run_snippet  # noqa: E402


def C(cid: str, cls: str, k: int, code: str) -> tuple[str, str, int, str]:
    return (cid, cls, k, textwrap.dedent(code).lstrip("\n"))


LANGUAGE = "java"

CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}


XFAIL: dict[tuple[str, str], str] = {
    (
        "args",
        "p1",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p2",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p3",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p4",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p5",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p7",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "p10_oq",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f1",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f2",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f4",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f5",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f6",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f7",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "m1",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "m2",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "m3",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9784; owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    (
        "args",
        "f8",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9786; owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    ("bitwise_ops", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9792",
    ("bitwise_ops", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9793",
    ("bitwise_ops", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9794",
    ("branch", "p11_oq"): "owner-question: does a do-while loop count once (loop) or twice (do and while)?",
    ("branch", "f7"): "https://github.com/squid-protocol/gitgalaxy/issues/9795",
    ("branch", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9796",
    ("closures", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9797",
    ("closures", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9797",
    ("closures", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9797",
    ("closures", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9797",
    ("closures", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9798",
    ("closures", "f3"): "https://github.com/squid-protocol/gitgalaxy/issues/9799",
    ("closures", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9799",
    ("closures", "p9_oq"): "owner-question: does a method reference (String::length) open an anonymous callable?",
    ("closures", "p10_oq"): "owner-question: does an anonymous inner class count as an inline callback?",
    ("debug_prints", "p8"): "https://github.com/squid-protocol/gitgalaxy/issues/9802",
    ("decorators", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9801",
    ("decorators", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9800",
    ("decorators", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9800",
    (
        "decorators",
        "p10_oq",
    ): "owner-question: does a type-use annotation inside a type argument (List<@NonNull String>) count as a declaration attribute?",
    ("decorators", "f7_oq"): "owner-question: is the @interface declaration of an annotation type a decorator hit?",
    ("branch", "a1"): "https://github.com/squid-protocol/gitgalaxy/issues/9796",
    ("doc", "f1"): "https://github.com/squid-protocol/gitgalaxy/issues/9770",
    (
        "doc",
        "f2",
    ): "owner-question: does a bare @tag inside a plain /* */ block (not /**) count as a tagged documentation block?",
    ("doc", "f3"): "https://github.com/squid-protocol/gitgalaxy/issues/9640",
    ("doc", "f4"): "https://github.com/squid-protocol/gitgalaxy/issues/9640",
    ("doc", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9773",
    ("doc", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9640",
    ("doc", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9640",
    ("panics_and_aborts", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9766",
    ("panics_and_aborts", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9768",
    ("panics_and_aborts", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9768",
    ("regex_execution", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("regex_execution", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("regex_execution", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    (
        "regex_execution",
        "p8_oq",
    ): "owner-question: does Matcher.find()/matcher() on an already-compiled Pattern count as a second regex site?",
    ("regex_execution", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("regex_execution", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("regex_execution", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("thread_sleeps", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    ("thread_sleeps", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    ("thread_sleeps", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    (
        "thread_sleeps",
        "p8_oq",
    ): "owner-question: does a timed Future.get(timeout, unit) block count as a thread sleep (timed wait)?",
    ("thread_sleeps", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    ("thread_sleeps", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    ("thread_sleeps", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
    ("time_date_logic", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9765",
    (
        "time_date_logic",
        "p8_oq",
    ): "owner-question: in LocalDate.now().plusDays(3).format(f), is it one site (the clock read) or one per chained arithmetic/format call?",
    ("time_date_logic", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9765",
    (
        "args",
        "r1",
    ): "owner-question: args counts one hit per declared parameter list (engine, zero-parameter signatures count) or one per declared parameter (contract: 'the parameters a callable declares')?",
    ("closures", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9797",
    ("decorators", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9800",
    ("doc", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9773",
    ("regex_execution", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9763",
    ("thread_sleeps", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9764",
}

# ---------------------------------------------------------------------------------------------------------------------
# args: the parameters a callable declares (one hit per declared parameter). Not a call site, catch/for-each variable,
# cast, condition, local or field declaration.
# ---------------------------------------------------------------------------------------------------------------------
CASES["args"] = [
    C(
        "p1",
        "P1_minimal",
        2,
        r"""
        int add(int a, int b) {
            return a + b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        public Invoice createInvoice(Customer customer, List<LineItem> items, String currency, boolean taxable) {
            Invoice inv = new Invoice(customer);
            for (LineItem li : items) {
                inv.add(li);
            }
            inv.setCurrency(currency);
            if (taxable) {
                inv.applyTax();
            }
            return inv;
        }
        """,
    ),
    C(
        "p3",
        "P3_ctor_varargs",
        5,
        r"""
        class User {
            private final String name;
            User(String name, int age, boolean admin) {
                this.name = name;
            }
            static String join(String sep, String... parts) {
                return String.join(sep, parts);
            }
        }
        """,
    ),
    C(
        "p4",
        "P4_layout_multiline",
        3,
        r"""
        void configure(
                final int retries,
                @NonNull String endpoint,
                Map<String, List<Integer>> limits) {
            apply(retries);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        6,
        r"""
        class Shapes {
            double zero() { return 0; }
            double one(double a) { return a; }
            double two(double a, double b) { return a * b; }
            double three(double a, double b, double c) { return a * b * c; }
        }
        """,
    ),
    C(
        "p6",
        "P6_interface_abstract",
        4,
        r"""
        interface Store {
            int size();
            void put(String key, int value);
            Integer get(String key);
            default boolean has(String key) {
                return get(key) != null;
            }
        }
        """,
    ),
    C(
        "p7",
        "P7_generic_main",
        3,
        r"""
        class App {
            static <T extends Comparable<T>> T max(T a, T b) {
                return a.compareTo(b) >= 0 ? a : b;
            }
            public static void main(String[] args) {
                System.exit(0);
            }
        }
        """,
    ),
    C(
        "p8",
        "P8_nested_class",
        2,
        r"""
        void run(Runnable r) {
            class Inner {
                void set(int v) {
                    r.run();
                }
            }
            new Inner().set(1);
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: do a lambda's parameters count as a callable's declared parameters?
    C(
        "p9_oq",
        "P9_lambda_params",
        2,
        r"""
        void go() {
            BinaryOperator<Integer> plus = (a, b) -> a + b;
        }
        """,
    ),
    # OWNER-QUESTION p10_oq: do record components (the canonical constructor's parameters) count?
    C(
        "p10_oq",
        "P10_record_components",
        2,
        r"""
        record Point(int x, int y) {
        }
        """,
    ),
    C(
        "f1",
        "F1_call_site",
        0,
        r"""
        void run() {
            int a = 1;
            int b = 2;
            process(a, b, 3);
            this.add(1, 2);
            int m = Math.max(a, b);
            Thread t = new Thread(() -> { }, "worker");
        }
        """,
    ),
    C(
        "f2",
        "F2_line_comment",
        0,
        r"""
        void helper() {
            // void other(int a, int b)
            int x = 1; // static int sum(int p, int q)
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r'''
        String sig() {
            String s = "void helper(int a, int b)";
            String t = """
                public int f(String x, long y) { return 0; }
                """;
            return s + t;
        }
        ''',
    ),
    C(
        "f4",
        "F4_block_comment",
        0,
        r"""
        /*
         * int combine(int first, int second)
         * void legacy(String a)
         */
        void helper() {
            /* old: boolean test(Object o, int n) */
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss_nonparam_parens",
        0,
        r"""
        void scan() throws Exception {
            List<String> names = load();
            try (Reader r = open()) {
                r.read();
            } catch (IOException | RuntimeException e) {
                log(e);
            }
            for (String s : names) {
                int n = (int) s.length();
                if (n > 3 && (n % 2) == 0) { n--; }
                while (n > 0) { n--; }
            }
            synchronized (this) { }
        }
        """,
    ),
    C(
        "f6",
        "F6_declarations",
        0,
        r"""
        class Holder {
            private final Map<String, Integer> counts = new HashMap<>();
            static final int LIMIT = 10, FLOOR = 1;
            void reset() {
                int a = 1, b = 2;
                String s;
                List<String> xs = new ArrayList<>();
                int[] arr = {1, 2, 3};
            }
        }
        """,
    ),
    C(
        "f7",
        "F7_annotation_args_javadoc",
        0,
        r"""
        class Web {
            /**
             * @param id the identifier
             * @param name the name
             */
            @RequestMapping(value = "/x", method = GET)
            @SuppressWarnings({"unchecked", "rawtypes"})
            void handle() { }
        }
        """,
    ),
    C(
        "f8",
        "F8_ctor_and_method_ref",
        0,
        r"""
        class Child extends Base {
            Child() {
                super(1, "x");
            }
            Supplier<String> name() {
                return this::toString;
            }
            Base make() {
                return new Base(2, "y");
            }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        6,
        r"""
        public class OrderService {
            private final Repo repo;
            public OrderService(Repo repo) {
                this.repo = repo;
            }
            public Order place(String customerId, List<String> skus, int qty) {
                Objects.requireNonNull(customerId, "customerId");
                Order order = new Order(customerId, qty);
                for (String sku : skus) {
                    order.add(lookup(sku, qty));
                }
                try {
                    repo.save(order);
                } catch (RuntimeException ex) {
                    log("failed", ex);
                }
                return order;
            }
            private Item lookup(String sku, int qty) {
                return repo.find(sku).withQty(qty);
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        5,
        r"""
        public final class Strings {
            private Strings() { }
            public static String join(String sep, Object... parts) {
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < parts.length; i++) {
                    if (i > 0) sb.append(sep);
                    sb.append(String.valueOf(parts[i]));
                }
                return sb.toString();
            }
            /** @param s text @param n times */
            public static String repeat(String s, int n) {
                return s.repeat(Math.max(n, 0));
            }
            public static boolean isBlank(CharSequence cs) {
                return cs == null || cs.toString().trim().isEmpty();
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        7,
        r"""
        interface Handler {
            void handle(Event event, Context ctx);
        }
        class Dispatcher {
            private final Map<String, Handler> table = new HashMap<>();
            void register(String name, Handler h) {
                table.put(name, h);
            }
            boolean dispatch(String name, Event e) {
                Handler h = table.get(name);
                if (h == null) {
                    return false;
                }
                h.handle(e, new Context(name, e));
                return true;
            }
            int size() {
                return table.size();
            }
            public static void main(String[] args) {
                new Dispatcher().dispatch("x", null);
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# bitwise_ops: shift, and, or, xor, unary complement applied between value operands.
# ---------------------------------------------------------------------------------------------------------------------
CASES["bitwise_ops"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        int f(int a, int b) {
            return a & b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic_flags",
        6,
        r"""
        final class Flags {
            static final int BOLD = 1 << 0;
            static final int ITALIC = 1 << 1;
            static boolean has(int style, int flag) {
                return (style & flag) != 0;
            }
            static int with(int style, int flag) {
                return style | flag;
            }
            static int without(int style, int flag) {
                return style & ~flag;
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_unsigned_shift_complement",
        3,
        r"""
        int g(int h, int x, int y) {
            int a = h >>> 16;
            int b = x >> 3;
            int c = ~y;
            return a + b + c;
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        4,
        r"""
        int pick(int[] arr, int i, int a, int b, int c) {
            int v = (a
                    | b
                    | c);
            IntUnaryOperator odd = x -> x & 1;
            return arr[i & 3] + v + odd.applyAsInt(i);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        5,
        r"""
        int mix(int a, int b, int c, int d, int x) {
            int r = a & b | c ^ d;
            int s = x << 1 << 2;
            return r + s;
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified_operands",
        3,
        r"""
        int parity(int x, byte b) {
            int p = Integer.bitCount(x) & 1;
            int u = (byte) (b & 0xFF);
            long m = Long.MAX_VALUE >>> 1;
            return p + u + (int) m;
        }
        """,
    ),
    C(
        "p7",
        "P7_typed_operands",
        3,
        r"""
        void convert(char ch, int x) {
            long m = 0xFFL << 8;
            char c = (char) (ch | 0x20);
            byte b = (byte) ~x;
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: does `&` between two boolean operands (non-short-circuit logical and) count as bitwise?
    C(
        "p8_oq",
        "P8_boolean_and",
        1,
        r"""
        boolean both(boolean a, boolean b) {
            boolean ok = a & b;
            return ok;
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: do compound assignments (`|=`, `<<=`) count as bitwise operators?
    C(
        "p9_oq",
        "P9_compound_assign",
        2,
        r"""
        int build(int flags) {
            flags |= 4;
            flags <<= 1;
            return flags;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        int plain(int a) {
            // return a & b | c ^ d;
            return a + 1; // x << 2 and ~y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        int plain(int a) {
            /*
             * mask = a & 0xFF;
             * v = a >>> 3 ^ ~a;
             */
            return a + 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r'''
        String describe() {
            String s = "a | b ^ c & d << 2 >> 1 >>> 3 ~e";
            String t = """
                mask = x & y | z
                """;
            return s + t;
        }
        ''',
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            int and = 1;
            int or = 2;
            int xor = 3;
            int shiftLeft = 4;
            int notMask = 5;
            return and + or + xor + shiftLeft + notMask;
        }
        """,
    ),
    C(
        "f5",
        "F5_generics_and_type_bounds",
        0,
        r"""
        class Box<T extends Number & Comparable<T>> {
            Map<String, Map<String, List<String>>> deep = new HashMap<>();
            List<List<Integer>> grid = new ArrayList<>();
            Runnable job = (Runnable & Serializable) () -> { };
        }
        """,
    ),
    C(
        "f6",
        "F6_short_circuit_and_relational",
        0,
        r"""
        boolean check(int a, int b, Object o) {
            boolean x = a > 0 && b > 0;
            boolean y = a != b || a <= b;
            boolean z = !x && o instanceof String;
            a++;
            b--;
            return x || y || z;
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc",
        0,
        r"""
        /**
         * Returns {@code a & b} or {@code a | b}; see {@code x << 2}.
         * @param a the first value
         */
        int doc(int a) {
            return a + 2;
        }
        """,
    ),
    C(
        "f8",
        "F8_char_literals",
        0,
        r"""
        void chars() {
            char a = '&';
            char b = '|';
            char c = '^';
            char d = '~';
            char e = '<';
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        8,
        r"""
        static int mix(int h, int len, byte[] data) {
            int out = h ^ len;
            for (int i = 0; i < data.length; i++) {
                int b = data[i] & 0xFF;
                out = (out << 5) - out + b;
            }
            out = out ^ (out >>> 16);
            String note = "a | b ^ c";
            // out & mask
            int mask = ~(1 << 4);
            boolean ok = out != 0 && len > 0 || data.length == 0;
            if (!ok) {
                return 0;
            }
            return out & mask;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        8,
        r"""
        final class Perms {
            static final int READ = 1 << 0;
            static final int WRITE = 1 << 1;
            static final int EXEC = 1 << 2;
            static boolean can(int perms, int want) {
                return (perms & want) == want;
            }
            static int grant(int perms, int add) {
                return perms | add;
            }
            static int revoke(int perms, int drop) {
                return perms & ~drop;
            }
            static String show(int p) {
                String r = "r|w|x";
                // READ | WRITE
                return (can(p, READ) && can(p, WRITE)) ? "rw" : r;
            }
            static int toggle(int p, int bit) {
                return p ^ bit;
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        static long pack(int hi, int lo, Map<String, List<Integer>> extras) {
            Map<String, Map<String, List<Integer>>> deep = new HashMap<>();
            long out = ((long) hi << 32) | (lo & 0xFFFFFFFFL);
            if (extras != null && !extras.isEmpty()) {
                out = out ^ extras.size();
            }
            /* out | 1 */
            byte[] raw = new byte[8];
            for (int i = 0; i < 8; i++) {
                raw[i] = (byte) (out >> (8 * i));
            }
            char c = '|';
            long tag = 7;
            String label = "tag " + tag + " out " + out;
            return out;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# branch: a keyword or operator that opens a runtime choice (if, else arm, switch, case/default arm, loop, ternary).
# Not try/catch/finally/throw/assert/return/break/continue, not && or ||, not a generic wildcard.
# ---------------------------------------------------------------------------------------------------------------------
CASES["branch"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        int sign(int x) {
            if (x < 0) {
                return -1;
            }
            return 1;
        }
        """,
    ),
    C(
        "p2",
        "P2_if_else_nested",
        4,
        r"""
        String classify(Order order) {
            double total = order.total();
            String status;
            if (total > 1000) {
                status = "large";
            } else {
                if (total > 100) {
                    status = "medium";
                } else {
                    status = "small";
                }
            }
            order.setStatus(status);
            return status;
        }
        """,
    ),
    C(
        "p3",
        "P3_switch_colon",
        4,
        r"""
        String name(char c) {
            switch (c) {
                case 'a':
                    return "alpha";
                case 'b':
                    return "beta";
                default:
                    return "other";
            }
        }
        """,
    ),
    C(
        "p4",
        "P4_switch_arrow_expression",
        4,
        r"""
        int weight(Day day) {
            int n = switch (day) {
                case MON, TUE -> 1;
                case WED -> 2;
                default -> 0;
            };
            return n;
        }
        """,
    ),
    C(
        "p5",
        "P5_ternary_nested",
        2,
        r"""
        int rank(boolean a, boolean b) {
            return a ? (b ? 1 : 2) : 3;
        }
        """,
    ),
    C(
        "p6",
        "P6_loops",
        3,
        r"""
        int total(int[] xs, List<Integer> ys) {
            int t = 0;
            for (int i = 0; i < xs.length; i++) {
                t += xs[i];
            }
            for (int y : ys) {
                t += y;
            }
            int n = 3;
            while (n > 0) {
                n--;
            }
            return t;
        }
        """,
    ),
    C(
        "p7",
        "P7_repeated",
        3,
        r"""
        List<String> checks(boolean a, boolean b, boolean c) {
            List<String> out = new ArrayList<>();
            if (a) out.add("a");
            if (b) out.add("b");
            if (c) out.add("c");
            return out;
        }
        """,
    ),
    C(
        "p8",
        "P8_inside_lambda",
        1,
        r"""
        void count(List<Integer> xs) {
            int[] cnt = new int[1];
            xs.forEach(v -> {
                if (v > 0) cnt[0]++;
            });
        }
        """,
    ),
    C(
        "p9",
        "P9_infinite_loops",
        3,
        r"""
        void spin(Queue<Task> q, Flag done) {
            for (;;) {
                if (done.isSet()) {
                    break;
                }
            }
            while (true) {
                q.poll();
                break;
            }
        }
        """,
    ),
    # OWNER-QUESTION p10_oq: does `else if` count as else + if (two hits) or one arm; and does do-while's `while` count?
    C(
        "p10_oq",
        "P10_else_if_chain",
        4,
        r"""
        int band(int n) {
            if (n > 100) {
                return 3;
            } else if (n > 10) {
                return 2;
            } else {
                return 1;
            }
        }
        """,
    ),
    # OWNER-QUESTION p11_oq: a do-while loop is one loop (the `do`/`while` pair counts once)?
    C(
        "p11_oq",
        "P11_do_while",
        1,
        r"""
        void drain(Queue<String> q) {
            do {
                q.poll();
            } while (!q.isEmpty());
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        int one() {
            // if (x) { } else { } while (y) for (;;)
            return 1; // switch (z) { case 1: default: }
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        int one() {
            /*
             * if (a) {
             * } else {
             * }
             * switch (b) { case 1: break; default: }
             */
            return 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string_and_text_block",
        0,
        r'''
        String msg() {
            String s = "if (a) { } else while (b) for case default ? :";
            String t = """
                if (x) {
                } else {
                }
                int y = ok ? 1 : 2;
                """;
            return s + t;
        }
        ''',
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            int ifCount = 1;
            int elseValue = 2;
            int forEachCount = 3;
            int caseId = 4;
            int whileX = 5;
            int switchState = 6;
            int defaultValue = 7;
            return ifCount + elseValue + forEachCount + caseId + whileX + switchState + defaultValue;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss_handlers",
        0,
        r"""
        void guard(Resource r) {
            try {
                r.open();
                assert r.isOpen() : "must be open";
            } catch (IllegalStateException e) {
                throw new RuntimeException(e);
            } finally {
                r.close();
            }
            outer: {
                break outer;
            }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        boolean both(boolean a, boolean b, boolean c, List<?> any, Map<?, String> m) {
            boolean x = a && b || c;
            boolean y = !a && (b || c);
            return x || y;
        }
        """,
    ),
    C(
        "f7",
        "F7_interface_default_method",
        0,
        r"""
        interface Greeter {
            String name();
            default String greet() {
                return "hi " + name();
            }
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Rules {
            static int when(int a) { return a; }
            static int unless(int a) { return -a; }
            int run(int v) {
                int elseBranch = when(v);
                return unless(elseBranch);
            }
        }
        """,
    ),
    C(
        "f9",
        "F9_javadoc",
        0,
        r"""
        /**
         * Chooses the arm: {@code if (a) { } else { }} or {@code switch (x) { case 1: }}.
         * Uses {@code cond ? a : b} and a while loop in the prose.
         */
        int pick(int a) {
            return a;
        }
        """,
    ),
    C(
        "f10",
        "F10_char_and_split_string",
        0,
        r"""
        String pieces() {
            char q = '?';
            char c = ':';
            String s = "if (a) " +
                "else while (b) " +
                "? x : y";
            return s + q + c;
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        static double shippingCost(Order order, boolean express) {
            // if the order is empty there is nothing to ship
            double base = 0.0;
            if (order.items().isEmpty()) {
                return base;
            }
            for (Item item : order.items()) {
                base += item.weightKg() * 1.5;
            }
            String note = "if heavy else free";
            try {
                validate(order);
            } catch (IllegalStateException ex) {
                throw new IllegalArgumentException("bad order", ex);
            } finally {
                audit(order);
            }
            return express ? base * 2 : base;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        6,
        r"""
        static String describe(int code, List<String> tags) {
            StringBuilder sb = new StringBuilder();
            switch (code) {
                case 200:
                    sb.append("ok");
                    break;
                case 404:
                    sb.append("missing");
                    break;
                default:
                    sb.append("other");
            }
            int i = 0;
            while (i < tags.size()) {
                String t = tags.get(i++);
                if (t == null || t.isEmpty()) {
                    continue;
                }
                sb.append(',').append(t);
            }
            assert sb.length() > 0 : "empty";
            return sb.toString();
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        static int score(Player p) {
            int base = p.level() * 10;
            if (p.isBanned()) {
                return 0;
            } else {
                base += 5;
            }
            /* for each bonus while active */
            for (Bonus b : p.bonuses()) {
                base += b.value();
            }
            String label = "if win then else lose";
            int tier = base > 100 ? 3 : base > 50 ? 2 : 1;
            try {
                audit(p, tier);
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
            return tier * base;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# closures: the syntax that opens an anonymous callable (a lambda `->`) at the point it is defined.
# ---------------------------------------------------------------------------------------------------------------------
CASES["closures"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void go() {
            Runnable r = () -> { };
        }
        """,
    ),
    C(
        "p2",
        "P2_stream_chain",
        2,
        r"""
        List<String> shout(List<String> names) {
            return names.stream()
                .filter(n -> n.length() > 3)
                .map(n -> n.toUpperCase())
                .collect(Collectors.toList());
        }
        """,
    ),
    C(
        "p3",
        "P3_typed_params",
        1,
        r"""
        void go() {
            BinaryOperator<Integer> plus = (Integer a, Integer b) -> a + b;
        }
        """,
    ),
    C(
        "p4",
        "P4_nested_curried",
        2,
        r"""
        Function<Integer, Function<Integer, Integer>> adder() {
            return x -> y -> x + y;
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        void go() {
            Comparator<String> c = (a, b) -> a.compareTo(b); Function<Integer, Integer> f = x -> x + 1;
            Supplier<List<String>> s = () -> {
                return new ArrayList<>();
            };
        }
        """,
    ),
    C(
        "p6",
        "P6_cast_target",
        1,
        r"""
        Object make() {
            Object o = (Runnable) () -> { };
            return o;
        }
        """,
    ),
    C(
        "p7",
        "P7_block_body_argument",
        1,
        r"""
        void submit(ExecutorService pool, Job job) {
            pool.submit(() -> {
                job.run();
                job.close();
            });
        }
        """,
    ),
    C(
        "p8",
        "P8_returns_lambda",
        1,
        r"""
        Predicate<String> notBlank() {
            return s -> s != null && !s.isBlank();
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: does a method reference (`String::length`) open an anonymous callable?
    C(
        "p9_oq",
        "P9_method_reference",
        1,
        r"""
        List<Integer> lens(List<String> xs) {
            return xs.stream().map(String::length).collect(Collectors.toList());
        }
        """,
    ),
    # OWNER-QUESTION p10_oq: does an anonymous inner class (`new Runnable() { ... }`) count as an inline callback?
    C(
        "p10_oq",
        "P10_anonymous_class",
        1,
        r"""
        Runnable task() {
            return new Runnable() {
                public void run() { }
            };
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        int one() {
            // Runnable r = () -> { };
            return 1; // x -> x + 1
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        int one() {
            /*
             * list.forEach(v -> use(v));
             * Supplier<String> s = () -> "x";
             */
            return 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string_and_text_block",
        0,
        r'''
        String help() {
            String a = "usage: x -> y";
            String b = """
                map(x -> x * 2) is a lambda
                () -> { }
                """;
            return a + b;
        }
        ''',
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            int lambda = 1;
            int arrow = 2;
            int minusGreater = 3;
            int arrowCount = lambdaOf(lambda);
            return lambda + arrow + minusGreater + arrowCount;
        }
        """,
    ),
    C(
        "f5",
        "F5_switch_arrow_near_miss",
        0,
        r"""
        String label(int code) {
            switch (code) {
                case 0 -> System.gc();
                default -> { }
            }
            return switch (code) {
                case 1 -> "one";
                case 2 -> "two";
                default -> "many";
            };
        }
        """,
    ),
    C(
        "f6",
        "F6_decrement_compare",
        0,
        r"""
        void countdown(int n) {
            while (n-- > 0) {
                use(n);
            }
            int a = n - 1;
            boolean b = n > 1;
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc",
        0,
        r"""
        /**
         * Applies {@code x -> x + 1} to every item and then {@code () -> done}.
         * @param xs the items
         */
        void apply(List<Integer> xs) { }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_user_methods",
        0,
        r"""
        class Mapper {
            <T> List<T> map(List<T> xs, UnaryOperator<T> f) { return xs; }
            <T> List<T> filter(List<T> xs, Predicate<T> p) { return xs; }
            int run(Object fn) {
                return fn.hashCode();
            }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        static List<String> topNames(List<User> users, int limit) {
            Comparator<User> byScore = (a, b) -> Integer.compare(b.score(), a.score());
            List<String> out = users.stream()
                .filter(u -> u.active())
                .sorted(byScore)
                .limit(limit)
                .map(u -> u.name().trim())
                .collect(Collectors.toList());
            // lambda x -> y is not used here
            String help = "usage: x -> y";
            switch (limit) {
                case 0 -> out.clear();
                default -> { }
            }
            Runnable done = () -> report(out.size());
            done.run();
            return out;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        static void fanOut(ExecutorService pool, List<Job> jobs) throws InterruptedException {
            CountDownLatch latch = new CountDownLatch(jobs.size());
            for (Job job : jobs) {
                pool.submit(() -> {
                    try {
                        job.run();
                    } finally {
                        latch.countDown();
                    }
                });
            }
            Map<String, Integer> counts = new HashMap<>();
            // x -> y
            jobs.forEach(j -> counts.merge(j.kind(), 1, (x, y) -> x + y));
            int n = 5;
            while (n-- > 0) {
                latch.await(1, TimeUnit.SECONDS);
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r'''
        static int apply(Map<String, Integer> prices, String key) {
            Supplier<Integer> fallback = () -> -1;
            BiFunction<Integer, Integer, Integer> plus = (a, b) -> a + b;
            Function<Integer, Function<Integer, Integer>> curried = a -> b -> a * b;
            int base = Optional.ofNullable(prices.get(key)).orElseGet(fallback);
            String doc = """
                map(x -> x) is a lambda in text
                """;
            int[] arr = {1, 2, 3};
            int total = 0;
            for (int v : arr) {
                total = plus.apply(total, v);
            }
            // note: () -> {} unused
            return base > 0 ? curried.apply(base).apply(total) : fallback.get();
        }
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# debug_prints: a site that writes text to the console / a diagnostic stream for a developer. Not file or writer output,
# not structured logging (telemetry), not formatting that does not write.
# ---------------------------------------------------------------------------------------------------------------------
CASES["debug_prints"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void hello() {
            System.out.println("hi");
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        int sum(int[] xs) {
            int total = 0;
            for (int x : xs) {
                total += x;
            }
            System.out.println("total = " + total);
            if (total < 0) {
                System.out.printf("negative total %d%n", total);
            }
            return total;
        }
        """,
    ),
    C(
        "p3",
        "P3_stderr_and_print",
        3,
        r"""
        void warn(String msg) {
            System.err.println("warning: " + msg);
            System.err.print("again: ");
            System.out.print(msg);
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        2,
        r"""
        void show(List<String> xs, int n) {
            System.out.println(
                "n = " + n
                    + " first = " + xs.get(0));
            xs.forEach(v -> System.out.println(v));
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        void pair(int a, int b) {
            System.out.print(a); System.out.print(b);
            System.out.println(a + b);
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        1,
        r"""
        void fq() {
            java.lang.System.out.println("fully qualified");
        }
        """,
    ),
    C(
        "p7",
        "P7_empty_println",
        1,
        r"""
        void blank() {
            System.out.println();
        }
        """,
    ),
    C(
        "p8",
        "P8_format",
        2,
        r"""
        void table(String name, double v) {
            System.out.format("%s=%.2f%n", name, v);
            System.err.printf("%s done%n", name);
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: does e.printStackTrace() (writes a trace to stderr) count as a debug print site?
    C(
        "p9_oq",
        "P9_print_stack_trace",
        1,
        r"""
        void risky() {
            try {
                work();
            } catch (Exception e) {
                e.printStackTrace();
            }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        int one() {
            // System.out.println("debug");
            return 1; // System.err.printf("x")
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        int one() {
            /*
             * System.out.println("a");
             * System.err.print("b");
             */
            return 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string_and_text_block",
        0,
        r'''
        String snippet() {
            String s = "System.out.println(x);";
            String t = """
                System.err.printf("%d", n);
                """;
            return s + t;
        }
        ''',
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            String printlnLabel = "x";
            int sysout = 1;
            boolean isSystemOut = false;
            int printCount = 2;
            return sysout + printCount + printlnLabel.length();
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss_no_output",
        0,
        r"""
        String build(int n) {
            String a = String.format("%d rows", n);
            StringBuilder sb = new StringBuilder();
            sb.append(a);
            String home = System.getenv("HOME");
            String sep = System.lineSeparator();
            return sb.toString() + home + sep;
        }
        """,
    ),
    C(
        "f6",
        "F6_structured_logging",
        0,
        r"""
        void track(Logger log, int id) {
            log.info("processing {}", id);
            log.error("failed {}", id);
            logger.debug("trace");
        }
        """,
    ),
    C(
        "f7",
        "F7_file_writer_output",
        0,
        r"""
        void save(PrintWriter file, String line) {
            file.println(line);
            file.printf("%s%n", line);
            file.flush();
        }
        """,
    ),
    C(
        "f8",
        "F8_javadoc",
        0,
        r"""
        /**
         * Writes with {@code System.out.println(x)} or {@code System.err.print(y)} in the old version.
         */
        void quiet() { }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        static void report(List<Row> rows, PrintWriter file) {
            System.out.println("rows: " + rows.size());
            for (Row r : rows) {
                file.println(r.toCsv());
                logger.info("row {}", r.id());
                if (r.bad()) {
                    System.err.printf("bad row %d%n", r.id());
                }
            }
            // System.out.println("done");
            String msg = "System.out.println(rows)";
            /* System.err.println(msg); */
            String line = String.format("%d rows", rows.size());
            System.out.print(line);
            System.out.println();
            file.flush();
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        static int fib(int n) {
            System.out.println("fib(" + n + ")");
            if (n < 2) {
                return n;
            }
            int a = 0;
            int b = 1;
            for (int i = 2; i <= n; i++) {
                int t = a + b;
                a = b;
                b = t;
                if (DEBUG) System.out.println(i + ":" + b);
            }
            Logger log = Logger.getLogger("fib");
            log.fine("computed");
            String out = "System.out.print(a)";
            System.err.println(out);
            return b;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r'''
        static void dump(Map<String, Integer> m) {
            m.forEach((k, v) -> System.out.println(k + "=" + v));
            List<String> names = new ArrayList<>(m.keySet());
            Collections.sort(names);
            System.out.printf(
                "%d keys%n",
                names.size());
            String banner = """
                System.out.println("hello")
                """;
            int printed = 0;
            // println count
            for (String n : names) {
                printed++;
            }
            System.out.println(banner + printed);
        }
        ''',
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# decorators: an annotation attached to the declaration it precedes (one hit per annotation).
# ---------------------------------------------------------------------------------------------------------------------
CASES["decorators"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        class A {
            @Override
            public String toString() {
                return "a";
            }
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic_spring",
        4,
        r"""
        @Service
        public class UserService {
            @Autowired
            private UserRepo repo;
            @Transactional
            public User find(long id) {
                return repo.findById(id);
            }
            @Override
            public String toString() {
                return "UserService";
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_annotation_with_args",
        2,
        r"""
        class B {
            @SuppressWarnings({"unchecked", "rawtypes"})
            void a() { }
            @Deprecated(since = "9", forRemoval = true)
            void b() { }
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        3,
        r"""
        class C {
            @Override @Deprecated
            public void a() { }
            @Retry(
                times = 3,
                delay = 10)
            public void b() { }
        }
        """,
    ),
    C(
        "p5",
        "P5_stacked",
        3,
        r"""
        class D {
            @Test
            @DisplayName("works")
            @Tag("fast")
            void works() { }
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified_name",
        2,
        r"""
        class E {
            @java.lang.Override
            public int hashCode() { return 1; }
            @javax.annotation.Nullable
            String name;
        }
        """,
    ),
    C(
        "p7",
        "P7_parameter_annotations",
        2,
        r"""
        class F {
            void put(@NonNull String key, @Nullable String value) { }
        }
        """,
    ),
    C(
        "p8",
        "P8_class_and_field",
        4,
        r"""
        @Entity
        @Table(name = "accounts")
        class Account {
            @Id
            private long id;
            @Column(name = "n")
            String n;
        }
        """,
    ),
    C(
        "p9",
        "P9_local_variable",
        1,
        r"""
        void g() {
            @SuppressWarnings("unused")
            int x = 0;
        }
        """,
    ),
    # OWNER-QUESTION p10_oq: does a type-use annotation inside a type argument (List<@NonNull String>) count as a declaration attribute?
    C(
        "p10_oq",
        "P10_type_use",
        1,
        r"""
        class G {
            List<@NonNull String> names;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        class H {
            // @Override
            void a() { } // @Deprecated
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        class H {
            /* @Deprecated
               @SuppressWarnings("x") */
            void a() { }
        }
        """,
    ),
    C(
        "f3",
        "F3_string_and_text_block",
        0,
        r'''
        class I {
            String mail = "user@example.com";
            String code = "@Override";
            String block = """
                @Entity
                @Test
                """;
        }
        ''',
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        class J {
            String Override = "x";
            int deprecatedCount = 0;
            boolean testFlag;
            class Deprecated { }
        }
        """,
    ),
    C(
        "f5",
        "F5_javadoc_tags",
        0,
        r"""
        class K {
            /**
             * Looks up a value.
             * @param key the key
             * @return the value
             * @throws IllegalStateException when closed
             * @deprecated use {@link #lookup(String)}
             */
            String find(String key) { return key; }
        }
        """,
    ),
    C(
        "f6",
        "F6_char_literal",
        0,
        r"""
        class L {
            char at = '@';
            char[] marks = {'@', '#'};
        }
        """,
    ),
    # OWNER-QUESTION f7_oq: is the `@interface` declaration of an annotation type a decorator hit (it is not an attached annotation)?
    C(
        "f7_oq",
        "F7_annotation_type_declaration",
        0,
        r"""
        @interface Marker {
            String value();
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        9,
        r"""
        @RestController
        @RequestMapping("/orders")
        public class OrderController {
            @Autowired
            private OrderService service;
            @GetMapping("/{id}")
            public Order get(@PathVariable long id) {
                // @Deprecated old route
                return service.find(id);
            }
            @PostMapping
            @ResponseStatus(HttpStatus.CREATED)
            public Order create(@RequestBody Order o) {
                String mail = "ops@example.com";
                return service.save(o);
            }
            @Override
            public String toString() {
                return "OrderController";
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        4,
        r"""
        public class Account implements Comparable<Account> {
            private long cents;
            /**
             * @param other the other account
             * @return the order
             */
            @Override
            public int compareTo(Account other) {
                return Long.compare(cents, other.cents);
            }
            @SuppressWarnings("unused")
            private void legacy() { }
            @Deprecated(since = "2.0",
                        forRemoval = true)
            public long getCents() { return cents; }
            @Override
            public boolean equals(Object o) {
                char at = '@';
                return o instanceof Account a && a.cents == cents;
            }
            // @Override hashCode intentionally missing
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        7,
        r"""
        class ParserTest {
            @BeforeEach
            void setUp() { }
            @Test
            @DisplayName("parses empty")
            void empty() {
                assertEquals("", parse(""));
            }
            @ParameterizedTest
            @ValueSource(strings = {"a@b", "c"})
            void many(String s) {
                String t = "@Test";
                assertNotNull(parse(s));
            }
            @Disabled("flaky")
            @Test
            void flaky() { }
            // @Test void commented() {}
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# doc: a structured documentation comment block (/** ... */), read from the comment surface. Not plain // or /* */ comments.
# ---------------------------------------------------------------------------------------------------------------------
CASES["doc"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        class A {
            /** Returns the answer. */
            int answer() { return 42; }
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        /**
         * Computes shipping costs for an order.
         */
        public class ShippingCalculator {
            private final double ratePerKg;

            public ShippingCalculator(double ratePerKg) {
                this.ratePerKg = ratePerKg;
            }

            /**
             * Price for a parcel.
             *
             * @param weightKg parcel weight in kilograms
             * @return the price in euros
             */
            public double price(double weightKg) {
                return weightKg * ratePerKg;
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_inline_tags",
        1,
        r"""
        class Registry {
            /**
             * Looks up an entry, see {@link #find(String)} and {@code null} handling.
             *
             * @param key the lookup key
             * @throws IllegalArgumentException when {@code key} is blank
             * @deprecated use {@link #find(String)} instead
             */
            @Deprecated
            Object get(String key) { return null; }
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        3,
        r"""
        class Outer {
            /** The retry limit. */
            static final int LIMIT = 3;

            /** Runs the job. */
            @SuppressWarnings("unused")
            void run() {}

            /**
             * A nested helper.
             */
            static class Helper {
                void go() {}
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        interface Store {
            /** Reads a value. */
            String read(String k);
            /** Writes a value. */
            void write(String k, String v);
            /** Removes a value. */
            void remove(String k);
        }
        """,
    ),
    C(
        "p6",
        "P6_same_line",
        2,
        r"""
        class Point {
            /** x coordinate */ int x; /** y coordinate */ int y;
        }
        """,
    ),
    C(
        "p7",
        "P7_enum_constants",
        2,
        r"""
        enum Level {
            /** Lowest level. */
            LOW,
            /** Highest level. */
            HIGH
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        class A {
            // Returns the answer.
            int answer() { return 42; } // see /** not a doc */ here
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        class A {
            /*
             * Plain block comment with star lines.
             * @param x looks like a tag but is not in a doc block
             */
            int answer(int x) { return x; }
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        class A {
            String banner() {
                String s = "/** Not a doc comment */";
                char c = '*';
                return s + c; // trailing note
            }
        }
        """,
    ),
    C(
        "f4",
        "F4_text_block",
        0,
        r'''
        class A {
            String template() {
                return """
                    /**
                     * Generated header.
                     * @author nobody
                     */
                    class Gen {}
                    """;
            }
        }
        ''',
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        class A {
            /**/
            int answer() { return 42; }
            /* */ int other() { return 1; }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        class A {
            // TODO: handle overflow
            // FIXME: this is a hack
            /* HACK: temporary workaround */
            int add(int a, int b) { return a + b; }
        }
        """,
    ),
    C(
        "f7",
        "F7_license_header",
        0,
        r"""
        /*
         * Copyright 2024 Example Corp.
         * Licensed under the Apache License, Version 2.0.
         */
        class A {
            int answer() { return 42; }
        }
        """,
    ),
    C(
        "f8",
        "F9_line_splice",
        0,
        r"""
        class A {
            int answer() {
                int x = 1; // note ends with a backslash \
                return x + 41;
            }
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: a /** */ block that documents nothing (dangling inside a method body) -- does it count as a doc form?
    C(
        "p8_oq",
        "P8_dangling",
        1,
        r"""
        class A {
            int answer() {
                /** scratch note inside the body */
                int x = 41;
                return x + 1;
            }
        }
        """,
    ),
    # OWNER-QUESTION f9_oq: JDK 23 Markdown documentation comments (///) -- structured doc form or plain line comment?
    C(
        "f9_oq",
        "F10_markdown_doc",
        1,
        r"""
        class A {
            /// Returns the answer.
            ///
            /// @return 42
            int answer() { return 42; }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        /**
         * Parses and validates user records.
         */
        public class RecordParser {
            // internal counter, not documented
            private int seen;

            /* scratch: remove after the migration */
            private final String sep = "/** not a doc */";

            /**
             * Splits one line into fields.
             *
             * @param line a raw input line
             * @return the fields, never null
             */
            public String[] fields(String line) {
                seen++; // count it
                return line.split(sep);
            }

            /** Total lines seen so far. */
            public int seen() {
                return seen;
            }

            // TODO: add a reset method
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r'''
        public class Templates {
            /*
             * Not a doc block: plain explanatory comment.
             */
            private static final String HEADER = """
                /**
                 * Generated.
                 */
                """;

            /**
             * Renders the header with a title.
             *
             * @param title the title text
             */
            public String render(String title) {
                // join pieces
                String body = HEADER + title;
                return body.trim();
            }

            /** Version string for the template set. */
            public static String version() {
                return "v1"; // bump on change
            }

            /**/
            private void unused() {}
        }
        ''',
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        public interface Cache<K, V> {
            /**
             * Fetches a value.
             * @param key the key
             * @return the value or null
             */
            V get(K key);

            // writes are best effort
            /** Stores a value. */
            void put(K key, V value);

            /* eviction hook, see policy */
            default void evict(K key) {
                // nothing by default
            }

            /**
             * Number of cached entries.
             */
            int size();

            /**
             * Empties the cache.
             * @since 2.0
             */
            void clear();
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# io: an operation that moves data between the program and a system outside its runtime (file, stream, socket, store).
# ---------------------------------------------------------------------------------------------------------------------
CASES["io"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        String load(java.nio.file.Path p) throws java.io.IOException {
            return java.nio.file.Files.readString(p);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        void rewrite(Path in, Path out) throws IOException {
            List<String> lines = Files.readAllLines(in);
            List<String> kept = new ArrayList<>();
            for (String line : lines) {
                if (!line.isBlank()) {
                    kept.add(line.strip());
                }
            }
            Files.write(out, kept);
        }
        """,
    ),
    C(
        "p3",
        "P3_socket",
        1,
        r"""
        Socket connect(String host, int port) throws IOException {
            Socket s = new Socket(host, port);
            s.setSoTimeout(500);
            return s;
        }
        """,
    ),
    C(
        "p4",
        "P4_stream_in_lambda",
        1,
        r"""
        long countLines(Path p) {
            Supplier<Long> work = () -> {
                try {
                    return Files.lines(p).count();
                } catch (IOException e) {
                    return -1L;
                }
            };
            return work.get();
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        void copyAll(Path a, Path b, Path c) throws IOException {
            byte[] x = Files.readAllBytes(a);
            Files.write(b, x);
            Files.write(c, x);
        }
        """,
    ),
    C(
        "p6",
        "P6_constructor_stream",
        1,
        r"""
        InputStream open(String name) throws FileNotFoundException {
            InputStream in = new FileInputStream(name);
            return in;
        }
        """,
    ),
    C(
        "p7",
        "P7_jdbc",
        1,
        r"""
        Connection db(String url) throws SQLException {
            return DriverManager.getConnection(url);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void noop() {
            // Files.readString(p) would be too slow here
            int x = 1; // new Socket(host, 80)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void noop() {
            /*
             * Files.write(out, data);
             * new FileInputStream("x");
             */
            int x = 2;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "Files.readString(p) and new FileReader(f)";
            char slash = '/';
            return a + slash + "new Socket(h, 1)"; // not a socket
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int bookkeeping(int fileCount, int readerIndex) {
            int socketLimit = fileCount + readerIndex;
            int readAllLinesTotal = socketLimit * 2;
            return readAllLinesTotal;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        String describe(String name) {
            java.io.File f = new java.io.File(name);
            Path p = Path.of(name);
            Path q = Paths.get(name, "child");
            return f.getName() + p + q;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void pause() throws InterruptedException {
            Thread.sleep(250);
            Pattern p = Pattern.compile("a+");
            System.out.println(p);
        }
        """,
    ),
    C(
        "f7",
        "F7_text_block",
        0,
        r'''
        String doc() {
            return """
                Files.readString(path);
                new Socket("host", 80);
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Ring {
            private int pos;
            void read() { pos++; }
            void write() { pos--; }
            int position() { return pos; }
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: reading the process terminal (System.in via Scanner) -- is that io or only debug_prints' output side?
    C(
        "p8_oq",
        "P8_terminal_input",
        1,
        r"""
        String ask() {
            Scanner sc = new Scanner(System.in);
            return sc.nextLine();
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class ConfigStore {
            private final Path dir;
            private final Map<String, String> cache = new HashMap<>();

            public ConfigStore(Path dir) {
                this.dir = dir;
            }

            // reads a config file; Files.readString is documented elsewhere
            public String get(String name) throws IOException {
                String hit = cache.get(name);
                if (hit != null) {
                    return hit;
                }
                String text = Files.readString(dir.resolve(name));
                cache.put(name, text);
                return text;
            }

            public void save(String name, String body) throws IOException {
                Path target = dir.resolve(name);
                Files.writeString(target, body);
                cache.put(name, body);
            }

            public byte[] raw(String name) throws IOException {
                int fileCount = cache.size();
                return Files.readAllBytes(dir.resolve(name + fileCount));
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Pinger {
            private final String host;
            private final int port;
            private int socketRetries = 3;

            public Pinger(String host, int port) {
                this.host = host;
                this.port = port;
            }

            public boolean ping() {
                // new Socket(host, port) is the real probe below
                for (int i = 0; i < socketRetries; i++) {
                    try {
                        Socket s = new Socket(host, port);
                        s.close();
                        return true;
                    } catch (IOException e) {
                        Thread.yield();
                    }
                }
                return false;
            }

            public String label() {
                return "ping " + host + ":" + port + " via new Socket()";
            }

            public byte[] banner(Path p) throws IOException {
                return Files.readAllBytes(p);
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        public class ReportJob {
            private final List<String> rows = new ArrayList<>();

            public void load(Path in) throws IOException {
                /* new FileReader(in) -- the old way, kept for reference */
                List<String> all = Files.readAllLines(in);
                for (String line : all) {
                    rows.add(line);
                }
            }

            public void export(Path out) throws IOException {
                String joined = String.join("\n", rows);
                Files.writeString(out, joined);
            }

            public void upload(String host) throws IOException {
                Socket s = new Socket(host, 9000);
                s.setSoTimeout(1000);
                s.close();
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# panics_and_aborts: a statement that ends the execution context by raising or aborting (throw, process exit).
# ---------------------------------------------------------------------------------------------------------------------
CASES["panics_and_aborts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void fail() {
            throw new IllegalStateException("boom");
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        int parsePort(String s) {
            if (s == null) {
                throw new IllegalArgumentException("missing port");
            }
            int p = Integer.parseInt(s.trim());
            if (p < 1 || p > 65535) {
                throw new IllegalArgumentException("bad port: " + p);
            }
            return p;
        }
        """,
    ),
    C(
        "p3",
        "P3_system_exit",
        1,
        r"""
        void die(int code) {
            System.exit(code);
        }
        """,
    ),
    C(
        "p4",
        "P4_runtime_halt",
        2,
        r"""
        void hardStop() {
            Runtime.getRuntime().halt(2);
        }
        void softStop() {
            Runtime.getRuntime().exit(1);
        }
        """,
    ),
    C(
        "p5",
        "P5_rethrow_and_lambda",
        2,
        r"""
        void wrap(Runnable r) {
            try {
                r.run();
            } catch (RuntimeException e) {
                throw e;
            }
            Supplier<Integer> s = () -> { throw new UnsupportedOperationException(); };
        }
        """,
    ),
    C(
        "p6",
        "P6_switch_default",
        1,
        r"""
        String name(int d) {
            return switch (d) {
                case 1 -> "one";
                case 2 -> "two";
                default -> throw new IllegalArgumentException("day " + d);
            };
        }
        """,
    ),
    C(
        "p7",
        "P7_one_line_two",
        2,
        r"""
        void both(boolean a) {
            if (a) throw new Error("a"); else throw new Error("b");
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void ok() {
            // throw new IllegalStateException("never");
            int x = 1; // System.exit(0)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void ok() {
            /* throw new Error();
               System.exit(1);
               Runtime.getRuntime().halt(1); */
            int x = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String msg() {
            String a = "throw new RuntimeException() then System.exit(1)";
            char q = '"';
            return a + q + "halt"; // plain text
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int codes(int exitCode, Throwable throwable) {
            int throwCount = exitCode + 1;
            int haltedAt = throwCount;
            return haltedAt;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void read(java.io.File f) throws java.io.IOException, InterruptedException {
            try {
                assert f != null : "file required";
                f.getName();
            } catch (RuntimeException e) {
                f.getPath();
            } finally {
                f.length();
            }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void wait1() throws InterruptedException {
            Thread.sleep(10);
            System.out.println("done");
            Objects.requireNonNull(this);
        }
        """,
    ),
    C(
        "f7",
        "F7_text_block",
        0,
        r'''
        String snippet() {
            return """
                if (bad) {
                    throw new Error("x");
                }
                System.exit(2);
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Session {
            private boolean open = true;
            void exit() { open = false; }
            void halt() { open = false; }
            boolean isOpen() { return open; }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class Withdrawals {
            private long balance;
            private final int exitCode = 3;

            public void withdraw(long amount) {
                // throw here if the amount is not positive
                if (amount <= 0) {
                    throw new IllegalArgumentException("amount must be positive");
                }
                if (amount > balance) {
                    throw new IllegalStateException("insufficient funds: " + balance);
                }
                balance -= amount;
            }

            public void audit(String log) throws java.io.IOException {
                try {
                    assert balance >= 0;
                    log.trim();
                } catch (RuntimeException e) {
                    log.length();
                }
            }

            public void shutdownIfBroken() {
                if (balance < 0) {
                    System.exit(exitCode);
                }
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Loader {
            private final String name;

            public Loader(String name) {
                this.name = name;
            }

            public String load(int attempt) throws Exception {
                /* throw new Exception("old") was replaced */
                if (attempt > 3) {
                    throw new Exception("gave up on " + name);
                }
                String note = "System.exit(1) is not called here";
                try {
                    return note + attempt;
                } finally {
                    attempt++;
                }
            }

            public void abort(boolean fatal) {
                int throwLevel = fatal ? 2 : 1;
                if (fatal) {
                    Runtime.getRuntime().halt(throwLevel);
                }
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        public class Dispatcher {
            interface Handler { void handle(String m); }

            private final Map<String, Handler> handlers = new HashMap<>();

            public void register(String key, Handler h) {
                if (handlers.containsKey(key)) {
                    throw new IllegalStateException("duplicate " + key);
                }
                handlers.put(key, h);
            }

            public void dispatch(String key, String msg) {
                Handler h = handlers.get(key);
                Runnable fallback = () -> { throw new NoSuchElementException(key); };
                if (h == null) {
                    fallback.run();
                    return;
                }
                h.handle(msg);
            }

            public void terminate() {
                // graceful path first
                handlers.clear();
                System.exit(0);
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# regex_execution: a site that evaluates a regular expression (match, substitution, split, regex compile).
# ---------------------------------------------------------------------------------------------------------------------
CASES["regex_execution"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        boolean isNumber(String s) {
            return s.matches("[0-9]+");
        }
        """,
    ),
    C(
        "p2",
        "P2_pattern_compile",
        1,
        r"""
        Pattern build(String word) {
            Pattern p = Pattern.compile("\\b" + word + "\\b");
            return p;
        }
        """,
    ),
    C(
        "p3",
        "P3_replace_all",
        1,
        r"""
        String squeeze(String s) {
            return s.replaceAll("\\s+", " ");
        }
        """,
    ),
    C(
        "p4",
        "P4_split",
        1,
        r"""
        String[] cells(String line) {
            return line.split("\\s*,\\s*");
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        String clean(String s) {
            String a = s.replaceFirst("^\\s+", "");
            String b = a.replaceAll("[\\r\\n]+", "");
            return b.replaceAll("\\t", " ");
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        1,
        r"""
        boolean ok(String s) {
            return java.util.regex.Pattern.matches("[a-z]+", s);
        }
        """,
    ),
    C(
        "p7",
        "P7_in_lambda",
        1,
        r"""
        List<String> keep(List<String> xs) {
            return xs.stream().filter(x -> x.matches("a.*")).toList();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void noop(String s) {
            // s.matches("[0-9]+") would reject spaces
            int n = s.length(); // Pattern.compile("x")
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void noop(String s) {
            /*
             * s.replaceAll("a", "b");
             * Pattern.compile("x");
             */
            int n = s.length();
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String usage() {
            String a = "use s.matches(re) or Pattern.compile(re) or s.split(re)";
            return a + "replaceAll"; // plain
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int tally(int matchesFound, int splitter) {
            int patternCount = matchesFound + splitter;
            int replaceAllTotal = patternCount * 2;
            return replaceAllTotal;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        String swap(String s) {
            String a = s.replace("a", "b");
            boolean c = s.contains("x") || s.startsWith("y");
            String d = s.substring(1);
            return a + c + d + s.indexOf("z");
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work() throws InterruptedException {
            Thread.sleep(5);
            long t = System.currentTimeMillis();
            System.out.println(t);
        }
        """,
    ),
    C(
        "f7",
        "F7_text_block",
        0,
        r'''
        String sample() {
            return """
                String t = s.replaceAll("a+", "b");
                Pattern p = Pattern.compile("x");
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Matcher2 {
            boolean matches(String s) { return s.isEmpty(); }
            String replaceAll(String s) { return s; }
            String[] split(String s) { return new String[] { s }; }
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: Matcher.find()/matcher(...) after a compile -- do they count as separate regex evaluation sites?
    C(
        "p8_oq",
        "P8_matcher_find",
        2,
        r"""
        boolean has(String s) {
            Pattern p = Pattern.compile("ab+");
            Matcher m = p.matcher(s);
            return m.find();
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class LogParser {
            private final Pattern level = Pattern.compile("^(INFO|WARN|ERROR)");
            private int lines;

            public String[] fields(String line) {
                lines++;
                // split on tabs; line.split("\\t") is the regex form
                return line.split("\\t");
            }

            public boolean isError(String line) {
                String upper = line.toUpperCase();
                return upper.startsWith("ERROR") || upper.contains("FATAL");
            }

            public String mask(String line) {
                String note = "replaceAll(digits) next";
                int matchesSeen = lines;
                return line.replaceAll("[0-9]", "#") + note + matchesSeen;
            }

            public int count() {
                return lines;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Slugger {
            public String slug(String title) {
                String lower = title.toLowerCase();
                String trimmed = lower.trim();
                /* the old version used replaceAll("[^a-z]", "-") twice */
                String dashed = trimmed.replace(' ', '-');
                String clean = dashed.replaceAll("[^a-z0-9-]", "");
                return clean;
            }

            public boolean valid(String slug) {
                int splitAt = slug.indexOf('-');
                if (splitAt < 0) {
                    return false;
                }
                return slug.matches("[a-z0-9]+(-[a-z0-9]+)*");
            }

            public String quote(String raw) {
                return "pattern: " + raw + " via Pattern.compile";
            }

            public int length(String s) {
                return s.length();
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        public class Tokenizer {
            private static final String SEP = ",";
            private final List<String> out = new ArrayList<>();

            public List<String> run(String text) {
                for (String part : text.split(";")) {
                    out.add(part.strip());
                }
                return out;
            }

            public boolean looksLikeId(String s) {
                // Pattern.matches would also work here
                return java.util.regex.Pattern.matches("[A-Za-z_][A-Za-z0-9_]*", s);
            }

            public String join() {
                String joined = String.join(SEP, out);
                return joined.replaceFirst(",$", "");
            }

            public int size() {
                return out.size();
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# short_circuit: a boolean operator whose right operand is evaluated only when the left does not decide (&&, ||).
# ---------------------------------------------------------------------------------------------------------------------
CASES["short_circuit"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        boolean both(boolean a, boolean b) {
            return a && b;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        boolean eligible(User u, int minAge) {
            if (u != null && u.age() >= minAge) {
                return u.active() || u.isAdmin();
            }
            return u == null || u.banned();
        }
        """,
    ),
    C(
        "p3",
        "P3_or",
        1,
        r"""
        boolean either(boolean a, boolean b) {
            return a || b;
        }
        """,
    ),
    C(
        "p4",
        "P4_multiline",
        2,
        r"""
        boolean ready(Job j) {
            return j != null
                && j.queue() != null
                && j.queue().isEmpty();
        }
        """,
    ),
    C(
        "p5",
        "P5_chain_same_line",
        3,
        r"""
        boolean wide(int a, int b, int c, int d, int e) {
            return a < b && b < c && c < d || e == 0;
        }
        """,
    ),
    C(
        "p6",
        "P6_in_lambda_and_loop",
        2,
        r"""
        int firstEven(List<Integer> xs) {
            Predicate<Integer> p = x -> x != null && x % 2 == 0;
            int i = 0;
            while (i < xs.size() && !p.test(xs.get(i))) {
                i++;
            }
            return i;
        }
        """,
    ),
    C(
        "p7",
        "P7_instanceof_pattern",
        1,
        r"""
        boolean isShort(Object o) {
            return o instanceof String s && s.length() < 4;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        boolean pick(boolean a) {
            // a && b || c is the old condition
            return a; // && never evaluated
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        boolean pick(boolean a) {
            /*
             * if (a && b) { ... }
             * if (a || b) { ... }
             */
            return a;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String show(boolean a) {
            String s = "a && b || c";
            char amp = '&';
            return s + amp + a; // no operators
        }
        """,
    ),
    C(
        "f4",
        "F4_bitwise",
        0,
        r"""
        int mix(int a, int b) {
            int c = a & b;
            int d = a | b;
            boolean e = (a > 0) & (b > 0);
            boolean f = (a > 0) | (b > 0);
            boolean g = (a > 0) ^ (b > 0);
            c &= d;
            c |= a;
            return c;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        int choose(boolean a, int x, int y) {
            boolean n = !a;
            int z = a ? x : y;
            if (n) {
                return z;
            }
            return a == true ? 1 : 0;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        int other(List<String> xs) {
            int total = 0;
            for (String s : xs) {
                switch (s.length()) {
                    case 1: total += 1; break;
                    default: total += 2;
                }
            }
            return total << 1;
        }
        """,
    ),
    C(
        "f7",
        "F7_type_bound_ampersand",
        0,
        r"""
        class Box<T extends Comparable<T> & java.io.Serializable> {
            T max(T a, T b) {
                return a.compareTo(b) >= 0 ? a : b;
            }
        }
        """,
    ),
    C(
        "f8",
        "F8_text_block",
        0,
        r'''
        String snippet() {
            return """
                if (a && b || c) {
                    run();
                }
                """;
        }
        ''',
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        public class AccessPolicy {
            private final Set<String> admins = new HashSet<>();
            private final Set<String> banned = new HashSet<>();

            public boolean canEdit(String user, Doc doc) {
                // user != null && doc != null was the old check
                if (user == null || doc == null) {
                    return false;
                }
                if (banned.contains(user)) {
                    return false;
                }
                return admins.contains(user) || doc.owner().equals(user);
            }

            public int flags(boolean read, boolean write) {
                int bits = (read ? 1 : 0) | (write ? 2 : 0);
                return bits & 3;
            }

            public boolean open(Doc doc, String user) {
                String note = "visible && !hidden";
                return doc.visible() && !doc.hidden() && note.length() > 0;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        public class RangeCheck {
            public boolean inside(int x, int lo, int hi) {
                return x >= lo && x <= hi;
            }

            public boolean outside(int x, int lo, int hi) {
                /* x < lo || x > hi, written the long way below */
                boolean below = x < lo;
                boolean above = x > hi;
                return below | above;
            }

            public int clamp(int x, int lo, int hi) {
                if (x < lo) {
                    return lo;
                }
                return x > hi ? hi : x;
            }

            public boolean nonEmpty(String s) {
                return s != null && !s.isEmpty() && s.charAt(0) != '&';
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        public class Poller {
            private int tries;
            private volatile boolean stopped;

            public boolean step(Queue<String> q) {
                tries++;
                // loop while !stopped && tries < 10
                while (!stopped) {
                    if (tries > 10) {
                        return false;
                    }
                    String m = q.poll();
                    if (m == null) {
                        continue;
                    }
                    return m.length() > 0;
                }
                return false;
            }

            public boolean shouldRetry(int code, boolean idempotent) {
                int masked = code & 0xFF;
                return masked >= 500 && idempotent || masked == 429;
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# thread_sleeps: a call that blocks the current thread or schedules a forced delay (sleep, timed wait, timed deferral).
# ---------------------------------------------------------------------------------------------------------------------
CASES["thread_sleeps"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void pause() throws InterruptedException {
            Thread.sleep(500);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        boolean waitFor(Supplier<Boolean> cond, int tries) throws InterruptedException {
            for (int i = 0; i < tries; i++) {
                if (cond.get()) {
                    return true;
                }
                Thread.sleep(100);
            }
            return false;
        }
        """,
    ),
    C(
        "p3",
        "P3_timeunit_sleep",
        1,
        r"""
        void nap() throws InterruptedException {
            TimeUnit.SECONDS.sleep(2);
        }
        """,
    ),
    C(
        "p4",
        "P4_timed_wait",
        1,
        r"""
        synchronized void idle(long ms) throws InterruptedException {
            this.wait(ms);
        }
        """,
    ),
    C(
        "p5",
        "P5_park_nanos",
        1,
        r"""
        void spin() {
            LockSupport.parkNanos(1_000_000L);
        }
        """,
    ),
    C(
        "p6",
        "P6_scheduled_deferral",
        1,
        r"""
        void later(ScheduledExecutorService ses, Runnable r) {
            ses.schedule(r, 5, TimeUnit.SECONDS);
        }
        """,
    ),
    C(
        "p7",
        "P7_repeated_qualified",
        3,
        r"""
        void backoff() throws InterruptedException {
            java.lang.Thread.sleep(10);
            Thread.sleep(20);
            java.util.concurrent.TimeUnit.MILLISECONDS.sleep(30);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run() {
            // Thread.sleep(1000) removed, it slowed the tests
            int x = 1; // TimeUnit.SECONDS.sleep(1)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void run() {
            /*
             * Thread.sleep(50);
             * this.wait(100);
             */
            int x = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String hint() {
            String s = "call Thread.sleep(5) or TimeUnit.SECONDS.sleep(1)";
            return s + "wait(100)"; // text only
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int budget(int sleepMs, int waitTotal) {
            int sleeper = sleepMs + waitTotal;
            int delayedBy = sleeper * 2;
            return delayedBy;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void cooperate(Thread t) {
            Thread.yield();
            Thread.onSpinWait();
            t.interrupt();
            t.start();
            String n = Thread.currentThread().getName();
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        long stamp() {
            long t = System.currentTimeMillis();
            Duration d = Duration.ofSeconds(5);
            System.out.println(d);
            return t;
        }
        """,
    ),
    C(
        "f7",
        "F7_text_block",
        0,
        r'''
        String snippet() {
            return """
                try {
                    Thread.sleep(1000);
                } catch (InterruptedException e) { }
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Napper {
            private int sleepSeconds = 5;
            void sleep(int ms) { sleepSeconds = ms; }
            int get() { return sleepSeconds; }
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: a timed Future.get(timeout, unit) / latch.await(timeout, unit) -- is that a "timed wait" thread block?
    C(
        "p8_oq",
        "P8_timed_future_get",
        1,
        r"""
        String fetch(Future<String> f) throws Exception {
            return f.get(3, TimeUnit.SECONDS);
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class Retrier {
            private final int max;
            private final int sleepMs;

            public Retrier(int max, int sleepMs) {
                this.max = max;
                this.sleepMs = sleepMs;
            }

            public <T> T call(Callable<T> c) throws Exception {
                Exception last = null;
                for (int i = 0; i < max; i++) {
                    try {
                        return c.call();
                    } catch (Exception e) {
                        last = e;
                        // Thread.sleep(sleepMs) would block the caller twice
                        Thread.sleep(sleepMs);
                    }
                }
                throw last;
            }

            public void cooldown() throws InterruptedException {
                TimeUnit.MILLISECONDS.sleep(sleepMs * 2L);
                Thread.yield();
            }

            public void defer(ScheduledExecutorService ses, Runnable r) {
                ses.schedule(r, sleepMs, TimeUnit.MILLISECONDS);
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Mailbox {
            private final Deque<String> items = new ArrayDeque<>();

            public synchronized String take(long timeoutMs) throws InterruptedException {
                long waitTotal = 0;
                while (items.isEmpty()) {
                    if (waitTotal >= timeoutMs) {
                        return null;
                    }
                    this.wait(50);
                    waitTotal += 50;
                }
                return items.removeFirst();
            }

            public synchronized void put(String s) {
                items.addLast(s);
                notifyAll();
            }

            public String describe() {
                String hint = "uses wait(50) and Thread.sleep";
                Thread t = Thread.currentThread();
                return hint + t.getName();
            }

            public void settle() throws InterruptedException {
                Thread.sleep(25);
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        public class Heartbeat implements Runnable {
            private volatile boolean running = true;
            private final long periodMs;
            private int beats;

            public Heartbeat(long periodMs) {
                this.periodMs = periodMs;
            }

            @Override
            public void run() {
                while (running) {
                    beats++;
                    try {
                        Thread.sleep(periodMs);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                }
            }

            public void stop() {
                running = false;
            }

            public void awaitBeat() {
                LockSupport.parkNanos(periodMs * 1_000_000L);
            }

            public int beats() {
                return beats; // not a sleep, just a counter
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# time_date_logic: a site that instantiates or computes with a clock or calendar value (now/date constructors, durations,
# formatting, time zones).
# ---------------------------------------------------------------------------------------------------------------------
CASES["time_date_logic"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        long stamp() {
            return System.currentTimeMillis();
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        boolean expired(Instant issued, Duration ttl) {
            Instant now = Instant.now();
            Duration age = Duration.between(issued, now);
            return age.compareTo(ttl) > 0;
        }
        """,
    ),
    C(
        "p3",
        "P3_legacy_date",
        1,
        r"""
        Date today() {
            return new Date();
        }
        """,
    ),
    C(
        "p4",
        "P4_formatter",
        1,
        r"""
        DateTimeFormatter iso() {
            return DateTimeFormatter.ofPattern("yyyy-MM-dd");
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        void times() {
            LocalDate a = LocalDate.now();
            LocalTime b = LocalTime.now();
            long c = System.nanoTime();
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified_zone",
        1,
        r"""
        java.time.ZoneId zone() {
            return java.time.ZoneId.of("Europe/Paris");
        }
        """,
    ),
    C(
        "p7",
        "P7_calendar",
        1,
        r"""
        Calendar cal() {
            return Calendar.getInstance();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void noop() {
            // LocalDate.now() is read once at startup
            int x = 1; // System.currentTimeMillis()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void noop() {
            /*
             * Instant.now();
             * new Date();
             */
            int x = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String hint() {
            String s = "use LocalDate.now() or System.currentTimeMillis()";
            return s + "new Date()"; // text only
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int fields(int timeout, int dateCount) {
            int nowhere = timeout + dateCount;
            int updateTime = nowhere * 2;
            int datetime = updateTime;
            return datetime;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        long scale(Duration d, long millis) {
            long secondsPerDay = 86400;
            int daysInWeek = 7;
            return millis * secondsPerDay * daysInWeek;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work() throws InterruptedException {
            Thread.sleep(5);
            System.out.println("tick");
            String s = String.valueOf(3);
        }
        """,
    ),
    C(
        "f7",
        "F7_text_block",
        0,
        r'''
        String snippet() {
            return """
                LocalDate d = LocalDate.now();
                long t = System.currentTimeMillis();
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Stopwatch {
            private int ticks;
            int now() { return ticks; }
            void tick() { ticks++; }
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: a chained LocalDate.now().plusDays(3).format(f) -- one site per call in the chain, or one per statement?
    C(
        "p8_oq",
        "P8_chained_calls",
        3,
        r"""
        String soon(DateTimeFormatter f) {
            return LocalDate.now().plusDays(3).format(f);
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class TokenIssuer {
            private final Duration ttl;
            private final Map<String, Instant> issued = new HashMap<>();
            private int timeoutCount;

            public TokenIssuer(Duration ttl) {
                this.ttl = ttl;
            }

            public String issue(String user) {
                // Instant.now() is taken once per call
                Instant at = Instant.now();
                issued.put(user, at);
                return user + ":" + at.toEpochMilli();
            }

            public boolean valid(String user) {
                Instant at = issued.get(user);
                if (at == null) {
                    timeoutCount++;
                    return false;
                }
                return Duration.between(at, Instant.now()).compareTo(ttl) < 0;
            }

            public String note() {
                return "new Date() is not used; timeouts: " + timeoutCount;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Report {
            private final List<String> lines = new ArrayList<>();
            private final int dateCount = 3;

            public void add(String s) {
                lines.add(s);
            }

            public String header() {
                /* LocalDateTime.now() used to go here */
                SimpleDateFormat fmt = new SimpleDateFormat("yyyy-MM-dd HH:mm");
                String stamp = fmt.format(new Date());
                return "Report " + stamp + " (" + dateCount + " days)";
            }

            public int size() {
                return lines.size();
            }

            public long elapsedMillis(long startMillis, long endMillis) {
                long delta = endMillis - startMillis;
                return delta < 0 ? 0 : delta;
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        public class Scheduler {
            private final ZoneId zone;
            private final Map<String, LocalDateTime> next = new HashMap<>();

            public Scheduler(String zoneName) {
                this.zone = ZoneId.of(zoneName);
            }

            public void plan(String job, int hours) {
                // base time is the wall clock in our zone
                LocalDateTime base = LocalDateTime.now(zone);
                next.put(job, base);
            }

            public boolean due(String job) {
                LocalDateTime at = next.get(job);
                return at != null && !at.isAfter(LocalDateTime.of(2030, 1, 1, 0, 0));
            }

            public int pending() {
                return next.size();
            }
        }
        """,
    ),
]

ADDED.setdefault("branch", []).append(
    C(
        "a1",
        "A_switch_expression_yield",
        3,
        r"""
        int weight(int n) {
            return switch (n) {
                case 1:
                    yield 10;
                default:
                    yield 20;
            };
        }
        """,
    )
)


ADDED.setdefault("args", []).append(
    C(
        "r1",
        "R_enum_constant_body",
        4,
        r"""
enum Op {
    ADD {
        int apply(int a, int b) { return a + b; }
    };
    abstract int apply(int a, int b);
}
""",
    )
)
ADDED.setdefault("bitwise_ops", []).append(
    C(
        "r1",
        "R_field_init_and_index",
        5,
        r"""
static final int MASK = ~0xFF;
static final int[] TABLE = new int[1 << 3];
int mix(int[] a, int[] b, int i, int j) {
    int x = a[i & 3] ^ b[j | 1];
    return x;
}
""",
    )
)
ADDED.setdefault("branch", []).append(
    C(
        "r1",
        "R_wildcard_fakeout",
        0,
        r"""
double sum(List<? extends Number> xs) {
    double t = 0;
    return t;
}
void fill(List<? super Integer> out, Map<String, ?> m) {
    out.add(1);
}
""",
    )
)
ADDED.setdefault("closures", []).append(
    C(
        "r1",
        "R_lambda_in_ternary",
        2,
        r"""
Comparator<String> pick(boolean asc) {
    Comparator<String> c = asc ? (a, b) -> a.compareTo(b) : (a, b) -> b.compareTo(a);
    return c;
}
""",
    )
)
ADDED.setdefault("debug_prints", []).append(
    C(
        "r1",
        "R_static_init_and_switch_arrow",
        3,
        r"""
static {
    System.out.println("init");
}
void report(int n) {
    switch (n) {
        case 1 -> System.out.println("one");
        default -> System.err.println("other");
    }
}
""",
    )
)
ADDED.setdefault("decorators", []).append(
    C(
        "r1",
        "R_enum_constant_and_record_component",
        3,
        r"""
enum Mode {
    @Deprecated OLD,
    NEW
}
record Range(@NotNull String name, @Min(0) int lo) {
}
""",
    )
)
ADDED.setdefault("doc", []).append(
    C(
        "r1",
        "R_empty_comment_fakeout",
        0,
        r"""
void run() {
    /**/
    int x = 1;
    /* * not a doc comment * */
    int y = x + 1;
    /*
     * plain block
     */
}
""",
    )
)
ADDED.setdefault("io", []).append(
    C(
        "r1",
        "R_in_memory_streams_fakeout",
        0,
        r"""
byte[] copy(byte[] data) {
    StringWriter sw = new StringWriter();
    StringReader sr = new StringReader("abc");
    ByteArrayInputStream in = new ByteArrayInputStream(data);
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    return out.toByteArray();
}
""",
    )
)
ADDED.setdefault("panics_and_aborts", []).append(
    C(
        "r1",
        "R_switch_arrow_throw",
        2,
        r"""
int code(int n) {
    return switch (n) {
        case 0 -> 10;
        case 1 -> throw new IllegalStateException();
        default -> throw new IllegalArgumentException();
    };
}
""",
    )
)
ADDED.setdefault("regex_execution", []).append(
    C(
        "r1",
        "R_replaceFirst_matches_static",
        3,
        r"""
boolean check(String s) {
    String t = s.replaceFirst("a", "b");
    boolean ok = t.matches("[a-z]+");
    return ok && Pattern.matches("b+", t);
}
""",
    )
)
ADDED.setdefault("short_circuit", []).append(
    C(
        "r1",
        "R_conditions_field_return",
        5,
        r"""
static final boolean B = A && !C;
int scan(int n, boolean done, boolean x, boolean y, boolean z) {
    for (int i = 0; i < n && !done; i++) {
        n--;
    }
    while (x || y) {
        x = false;
    }
    return (x || y && z) ? 1 : 0;
}
""",
    )
)
ADDED.setdefault("thread_sleeps", []).append(
    C(
        "r1",
        "R_sleep_duration_timed_join",
        2,
        r"""
void pause(Thread t) throws InterruptedException {
    Thread.sleep(Duration.ofMillis(5));
    t.join(100);
}
""",
    )
)
ADDED.setdefault("time_date_logic", []).append(
    C(
        "r1",
        "R_millis_nanotime",
        2,
        r"""
long elapsed() {
    long a = System.currentTimeMillis();
    long b = System.nanoTime();
    return b - a;
}
""",
    )
)


# ---------------------------------------------------------------------------------------------------------------------
# Tests: shape rules of the protocol, then one parametrised run per case through the real pipeline.
# ---------------------------------------------------------------------------------------------------------------------
def _params(with_marks=True):
    out = []
    for fam, cases in list(CASES.items()) + list(ADDED.items()):
        for cid, _cls, k, code in cases:
            marks = []
            reason = XFAIL.get((fam, cid))
            if reason and with_marks:
                marks.append(pytest.mark.xfail(strict=True, reason=reason))
            out.append(pytest.param(fam, cid, k, code, id=f"{fam}-{cid}", marks=marks))
    return out


@pytest.mark.parametrize("fam", sorted(CASES))
def test_case_set_shape(fam):
    cases = CASES[fam]
    plants = [c for c in cases if c[2] >= 1 and c[1] != "M_mixed"]
    fakes = [c for c in cases if c[2] == 0]
    mixed = [c for c in cases if c[1] == "M_mixed"]
    assert len({c[1] for c in plants}) >= 5 and len({c[1] for c in fakes}) >= 5 and len(mixed) >= 3
    assert all(c[3].count("\n") >= 15 and c[2] >= 1 for c in mixed)
    assert len({c[0] for c in cases + ADDED.get(fam, [])}) == len(cases) + len(ADDED.get(fam, []))


@pytest.mark.parametrize("fam,cid,k,code", _params(False))
def test_snippet_parses(fam, cid, k, code):
    tree = get_parser("java").parse(("class W {\n" + code + "\n}").encode("utf-8"))
    assert not tree.root_node.has_error


@pytest.mark.parametrize("fam,cid,k,code", _params())
def test_planted_count(fam, cid, k, code):
    assert run_snippet(LANGUAGE, fam, code) == k
