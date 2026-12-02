# ruff: noqa: S101, ARG001
"""SOP-004 HOLDOUT case set for java (calibration-style families), `docs/agents/planted-holdout-java.md`.

A brand-new, independent blind set written from the family contracts (`gitgalaxy/standards/signal_contracts.py`, `STREAM_CONTRACT`)
and the Java language specification, WITHOUT having seen the first planted set (tests/planted/test_planted_java*.py), its issues or its
fixes. Same module shape as the runner expects: `LANGUAGE`, `CASES`, `ADDED`, `XFAIL`.

Every snippet is real Java wrapped in a class (or interface) and parses with tree-sitter java (`tests/tools/family_oracle_ts.get_parser("java")`,
`root_node.has_error` False; `test_snippets_parse`). Comment forms are Java's own (`//`, `/* */`, `/** */`); strings are `"..."`, text blocks
and char literals. Owner rulings applied: a ternary counts once; every loop form is a branch; `else if` counts two (construct + arm);
`do ... while` counts once at `do`; `args` is the function-level arity.

Run: PYTHONPATH=<ts124>:<worktree> python tests/tools/family_planted_runner.py --cases tests/planted_holdout/test_holdout_java.py ...
`XFAIL` maps (family, case id) to why a case is a strict xfail (issue URL, `bad-case: ...` or `owner-question: ...`).
"""

from __future__ import annotations

import textwrap

import pytest

from tests.tools import family_planted_runner as fpr
from tests.tools.family_oracle_ts import get_parser

LANGUAGE = "java"
M = "M_mixed"


def w(body: str, kind: str = "class") -> str:
    """Wrap a body in a one-type compilation unit (class by default, `interface` for abstract signatures)."""
    return f"{kind} T {{\n" + textwrap.dedent(body).strip("\n") + "\n}\n"


CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}
XFAIL: dict[tuple[str, str], str] = {
    ("args", "a2"): "https://github.com/squid-protocol/gitgalaxy/issues/9938",
    ("doc", "f3"): "https://github.com/squid-protocol/gitgalaxy/issues/9939",
    ("doc", "f7"): "https://github.com/squid-protocol/gitgalaxy/issues/9939",
    ("doc", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9939",
    ("doc", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9940",
    ("io", "a4"): "https://github.com/squid-protocol/gitgalaxy/issues/9941",
    ("io", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9941",
    (
        "regex_execution",
        "a7",
    ): "owner-question: does Matcher.find() on a compiled Pattern count as a regex site beside Pattern.compile? (already open in the first set)",
    (
        "regex_execution",
        "m1",
    ): "owner-question: does Matcher.find() on a compiled Pattern count as a regex site beside Pattern.compile? (already open in the first set)",
    ("thread_sleeps", "a8"): "https://github.com/squid-protocol/gitgalaxy/issues/9942",
    ("thread_sleeps", "r_thread_sleeps"): "https://github.com/squid-protocol/gitgalaxy/issues/9942",
    ("time_date_logic", "a10"): "https://github.com/squid-protocol/gitgalaxy/issues/9943",
    ("time_date_logic", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9943",
    ("time_date_logic", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9944",
    (
        "time_date_logic",
        "f8",
    ): "bad-case: TimeUnit.SECONDS.toMillis(2) is a duration conversion the contract (duration arithmetic) arguably counts, so k=0 is wrong; the bare-constant half is issue https://github.com/squid-protocol/gitgalaxy/issues/9944",
}

# ---------------------------------------------------------------------------------------------- args
CASES["args"] = [
    (
        "a1",
        "P1_minimal",
        2,
        w(r"""
        int add(int a, int b) { return a + b; }
    """),
    ),
    (
        "a2",
        "P2_idiomatic",
        2,
        w(r"""
        public static Map<String, List<Integer>> group(Map<String, List<Integer>> src, int limit) {
            Map<String, List<Integer>> out = new HashMap<>();
            for (Map.Entry<String, List<Integer>> e : src.entrySet()) {
                List<Integer> v = e.getValue();
                out.put(e.getKey(), v.subList(0, Math.min(limit, v.size())));
            }
            return out;
        }
    """),
    ),
    (
        "a3",
        "P3_varargs",
        2,
        w(r"""
        static int sum(int base, int... xs) {
            int t = base;
            for (int x : xs) { t += x; }
            return t;
        }
    """),
    ),
    (
        "a4",
        "P3_final_annotated",
        3,
        w(r"""
        void log(final String tag, @Nullable Object payload, final int level) { }
    """),
    ),
    (
        "a5",
        "P4_multiline_signature",
        4,
        w(r"""
        public Report build(
                String title,
                List<String> rows,
                boolean header,
                int width) {
            return null;
        }
    """),
    ),
    (
        "a6",
        "P5_repeated",
        4,
        w(r"""
        int sq(int x) { return x * x; }
        String join(String a, String b, String c) { return a + b + c; }
    """),
    ),
    (
        "a7",
        "P6_generic_method",
        2,
        w(r"""
        <T extends Comparable<T>> T max(T a, T b) {
            return a.compareTo(b) >= 0 ? a : b;
        }
    """),
    ),
    (
        "a8",
        "P4_interface_abstract",
        4,
        w(
            r"""
        int compare(String a, String b);
        default int reversed(String a, String b) { return compare(b, a); }
    """,
            "interface",
        ),
    ),
    (
        "a9",
        "P4_array_params_throws",
        4,
        w(r"""
        void copy(byte[] src, int off, byte[] dst, int len) throws java.io.IOException { }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        int total() {
            // int helper(int a, int b)
            return 0; // call(a, b)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void run() {
            /* void old(int a,
               int b) { } */
            /** @param x the x  @param y the y */
            int z = 0;
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String sig() { return "void f(int a, int b)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int count() {
            int args = 3;
            int argsCount = args + 1;
            return argsCount;
        }
    """),
    ),
    (
        "f5",
        "F5_calls_casts_conditions",
        0,
        w(r"""
        int calc() {
            int v = compute(1, 2, 3);
            long w = (long) (v + 1);
            if (v > w) { v = Math.max(v, 1); }
            return v;
        }
    """),
    ),
    (
        "f6",
        "F6_annotation_arguments",
        0,
        w(r"""
        @SuppressWarnings({"unchecked", "rawtypes"})
        void build() { Object p = new java.awt.Point(1, 2); }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String doc() {
            return """
                void f(int a, int b) { }
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing",
        0,
        w(r"""
        String[] args() { return new String[0]; }
        int n() { return args().length; }
    """),
    ),
    (
        "f9",
        "F9_splice",
        0,
        w(r"""
        String s() {
            String t = "x" + /* int a, */ "y"; // (int p, int q)
            return t;
        }
    """),
    ),
    (
        "m1",
        M,
        2,
        w(r"""
        int process(List<String> lines, int limit) {
            int total = 0;
            // parse(a, b) is only mentioned here
            for (String line : lines) {
                if (line.isEmpty()) {
                    continue;
                }
                int v = Integer.parseInt(line.trim(), 10);
                total += Math.min(v, limit);
                if (total > 10_000) {
                    break;
                }
            }
            String note = "process(lines, limit)";
            return total + note.length();
        }
    """),
    ),
    (
        "m2",
        M,
        5,
        w(r"""
        void start(String host, int port) {
            this.host = host;
            this.port = port;
            connect(host, port, 30);
        }

        boolean stop() {
            // stop(now, force) would be a different signature
            return closed;
        }

        private void retry(int n, long delay, Runnable r) {
            for (int i = 0; i < n; i++) {
                r.run();
                pause(delay);
            }
        }
    """),
    ),
    (
        "m3",
        M,
        1,
        w(r"""
        String describe() {
            StringBuilder sb = new StringBuilder();
            sb.append(format("a", "b", "c"));
            /* static double mean(double[] xs) is documented elsewhere */
            sb.append(String.valueOf(3).length());
            int n = (int) Math.round(2.5);
            if (n > 1) {
                sb.append(n);
            }
            return sb.toString();
        }

        static double mean(double[] xs) {
            double s = 0;
            for (double x : xs) { s += x; }
            return xs.length == 0 ? 0 : s / xs.length;
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- bitwise_ops
CASES["bitwise_ops"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        int f(int a, int b) { return a & b; }
    """),
    ),
    (
        "a2",
        "P2_idiomatic_flag_test",
        1,
        w(r"""
        static final int MASK = 0xFF00;
        boolean has(int flags) {
            return (flags & MASK) != 0;
        }
    """),
    ),
    (
        "a3",
        "P3_unsigned_shift",
        1,
        w(r"""
        int top(int h) { return h >>> 24; }
    """),
    ),
    (
        "a4",
        "P3_unary_complement",
        1,
        w(r"""
        int inv(int bit) { return ~bit; }
    """),
    ),
    (
        "a5",
        "P4_compound_assign",
        2,
        w(r"""
        void set(int[] a, int i) {
            a[i] |= 1 << 3;
        }
    """),
    ),
    (
        "a6",
        "P5_repeated",
        4,
        w(r"""
        int pack(int a, int b, int c) {
            return (a << 8) | (b << 16) | c;
        }
    """),
    ),
    (
        "a7",
        "P4_xor_assign_shift",
        2,
        w(r"""
        int mix(int h) {
            h ^= h >>> 16;
            return h;
        }
    """),
    ),
    (
        "a8",
        "P6_qualified_operand",
        1,
        w(r"""
        boolean enabled(Config cfg) { return (cfg.flags ^ Config.DEFAULT) == 0; }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        int f(int a) {
            // a & b | c ^ d << 2
            return a; // ~a >> 1
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        int f(int a) {
            /* mask = a & 0xFF;
               x |= y << 3; */
            return a;
        }
    """),
    ),
    (
        "f3",
        "F3_string_and_char",
        0,
        w(r"""
        String f() {
            char amp = '&';
            return "a & b | c ^ d << 2 >> 1 ~e" + amp;
        }
    """),
    ),
    (
        "f4",
        "F4_logical_operators",
        0,
        w(r"""
        boolean f(boolean a, boolean b, int n) {
            return a && b || !a && n >= 0 && n <= 9 && n != 5;
        }
    """),
    ),
    (
        "f5",
        "F5_generic_closers",
        0,
        w(r"""
        Map<String, List<Integer>> m = new HashMap<String, List<Integer>>();
        Map<String, Map<String, List<Integer>>> deep = new HashMap<>();
        <T extends Comparable<T> & java.io.Serializable> T pick(T a, T b) { return a; }
    """),
    ),
    (
        "f6",
        "F6_multi_catch_union",
        0,
        w(r"""
        void f() {
            try {
                run();
            } catch (IllegalStateException | IllegalArgumentException e) {
                handle(e);
            }
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                x = a & b;
                y = c << 2 | d;
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_names",
        0,
        w(r"""
        int and(int a) { return a; }
        int or(int a) { return a; }
        int shift(int a) { return and(a) + or(a); }
    """),
    ),
    (
        "f9",
        "F9_arrow_and_incdec",
        0,
        w(r"""
        void f(List<Integer> xs) {
            int i = 10;
            while (i --> 0) { xs.forEach(x -> use(x)); }
        }
    """),
    ),
    (
        "m1",
        M,
        4,
        w(r"""
        static int checksum(byte[] data) {
            int h = 17;
            int len = data.length;
            if (len == 0) {
                return h;
            }
            for (byte b : data) {
                // fold each byte in; & 0xff is not applied twice
                h = h * 31 + (b & 0xff);
                if (h < 0 && data.length > 0) {
                    h = -h;
                }
            }
            String label = "h << 3 | 1";
            h ^= (h >>> 7);
            return label.isEmpty() ? h : h << 1;
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        long encode(int hi, int lo, Map<String, Long> cache) {
            if (hi < 0 || lo < 0) {
                throw new IllegalArgumentException("negative");
            }
            Map<String, List<Integer>> seen = new HashMap<>();
            seen.computeIfAbsent("k", k -> new ArrayList<>()).add(hi);
            String key = hi + ":" + lo;
            Long hit = cache.get(key);
            if (hit != null) {
                return hit;
            }
            /* ((long) hi << 32) | lo is the classic form */
            long packed = ((long) hi << 32) | lo;
            cache.put(key, packed);
            return packed;
        }
    """),
    ),
    (
        "m3",
        M,
        1,
        w(r"""
        boolean isSet(long mask, int pos, List<Boolean> log) {
            boolean ok = pos >= 0 && pos < 64;
            if (!ok) {
                log.add(false);
                return false;
            }
            // (mask >> pos) & 1 is the usual spelling
            char c = '|';
            if (c == pos) {
                log.add(null);
            }
            int guard = log.size();
            if (guard > 1000) {
                log.clear();
            }
            boolean r = (mask & 1L) != 0;
            log.add(r);
            return r;
        }
    """),
    ),
]
# ---------------------------------------------------------------------------------------------- branch
CASES["branch"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        int f(int x) { if (x > 0) return 1; return 0; }
    """),
    ),
    (
        "a2",
        "P2_if_elseif_else",
        4,
        w(r"""
        String grade(int s) {
            String g;
            if (s >= 90) {
                g = "A";
            } else if (s >= 80) {
                g = "B";
            } else {
                g = "C";
            }
            return g;
        }
    """),
    ),
    (
        "a3",
        "P3_ternary",
        1,
        w(r"""
        int max(int a, int b) { return a > b ? a : b; }
    """),
    ),
    (
        "a4",
        "P3_four_loop_forms",
        4,
        w(r"""
        int loops(int[] xs, List<Integer> ys) {
            int n = 0;
            for (int i = 0; i < xs.length; i++) { n += xs[i]; }
            for (int y : ys) { n += y; }
            while (n > 100) { n /= 2; }
            do { n++; } while (n < 3);
            return n;
        }
    """),
    ),
    (
        "a5",
        "P5_nested_ternary",
        2,
        w(r"""
        int pick(boolean a, boolean b) { return a ? 1 : b ? 2 : 3; }
    """),
    ),
    (
        "a6",
        "P4_one_line_nested_if",
        2,
        w(r"""
        void go(boolean a, boolean b) { if (a) if (b) run(); }
    """),
    ),
    (
        "a7",
        "P3_switch_statement",
        4,
        w(r"""
        void route(int m) {
            switch (m) {
                case 1: a(); break;
                case 2: b(); break;
                default: c();
            }
        }
    """),
    ),
    (
        "a8",
        "P3_switch_expression",
        4,
        w(r"""
        String name(int d) {
            return switch (d) {
                case 1 -> "mon";
                case 2 -> "tue";
                default -> "other";
            };
        }
    """),
    ),
    (
        "a9",
        "P4_ternary_in_lambda",
        1,
        w(r"""
        List<Integer> fix(List<Integer> xs) {
            return xs.stream().map(x -> x == null ? 0 : x).toList();
        }
    """),
    ),
    (
        "a10",
        "P4_deep_nesting",
        2,
        w(r"""
        void deep(int[][] g) {
            for (int[] row : g) {
                int j = 0;
                while (j < row.length) {
                    row[j] = -row[j];
                    j++;
                }
            }
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        int f(int x) {
            // if (x) { } else while (y) for (;;) do { } while (z);
            return x; // x ? a : b
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        int f(int x) {
            /* do { x++; } while (x < 3);
               switch (x) { case 1: break; default: } */
            return x;
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "if (a) { } else { } while (b) for (;;) a ? b : c"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f(List<Integer> xs) {
            int iffy = 1;
            int elseValue = 2;
            int whileCount = 3;
            xs.forEach(this::use);
            doWork();
            int caseId = switchTo(iffy);
            return iffy + elseValue + whileCount + caseId;
        }
    """),
    ),
    (
        "f5",
        "F5_near_miss_try_assert_label",
        0,
        w(r"""
        int f(int n) {
            outer:
            {
                try {
                    assert n >= 0 : "neg";
                    run();
                } catch (RuntimeException e) {
                    throw new IllegalStateException(e);
                } finally {
                    done();
                }
                break outer;
            }
            return n;
        }
    """),
    ),
    (
        "f6",
        "F6_other_family_logic_generics",
        0,
        w(r"""
        boolean f(boolean a, boolean b, int n, List<?> xs, Map<? extends Number, ? super Integer> m) {
            return a && b || !a && n >= 0 || (n & 1) == 0;
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                if (x) { y(); } else { z(); }
                while (true) { a = b ? c : d; }
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_methods",
        0,
        w(r"""
        Object choose(Object a, Object b) { return a; }
        Object then(Object a) { return a; }
        Object otherwise(Object a) { return a; }
        Object f(Object x) { return then(choose(x, otherwise(x))); }
    """),
    ),
    (
        "f9",
        "F9_string_concat_splice",
        0,
        w(r"""
        String f(String name) {
            return "if (" + name + /* else */ ") { while (x) }"
                + " for";
        }
    """),
    ),
    (
        "m1",
        M,
        8,
        w(r"""
        static String classify(List<Integer> xs, int limit) {
            StringBuilder out = new StringBuilder();
            // if the list is empty there is nothing to do
            if (xs == null || xs.isEmpty()) {
                return "none";
            }
            for (int x : xs) {
                if (x > limit) {
                    out.append("big");
                } else if (x < 0) {
                    out.append("neg");
                } else {
                    out.append(x % 2 == 0 ? "even" : "odd");
                }
            }
            int i = 0;
            while (i < 3) {
                out.append('.');
                i++;
            }
            try {
                out.append(Integer.parseInt("7"));
            } catch (NumberFormatException e) {
                out.append("?");
            }
            return out.toString();
        }
    """),
    ),
    (
        "m2",
        M,
        5,
        w(r"""
        int drain(Queue<String> q, Set<String> seen) {
            int n = 0;
            String s;
            do {
                s = q.poll();
                if (s != null && seen.add(s)) {
                    n++;
                }
            } while (s != null);
            for (String t : seen) {
                if (t.startsWith("else if")) {
                    n--;
                }
            }
            assert n >= 0 : "negative count";
            return n > 0 ? n : -1;
        }
    """),
    ),
    (
        "m3",
        M,
        5,
        w(r"""
        static double score(Map<String, Integer> m, String key, boolean strict) {
            Objects.requireNonNull(m);
            if (!m.containsKey(key)) {
                if (strict) {
                    throw new IllegalArgumentException("missing: if " + key);
                }
                return 0;
            }
            double s = 0;
            for (String k : m.keySet()) {
                if (k.equals(key)) {
                    continue;
                }
                s += m.get(k) > 10 ? 2 : 1;
            }
            // else branch intentionally absent
            return s;
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- closures
CASES["closures"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        Function<Integer, Integer> inc = x -> x + 1;
    """),
    ),
    (
        "a2",
        "P2_two_params",
        1,
        w(r"""
        BinaryOperator<Integer> add = (a, b) -> a + b;
    """),
    ),
    (
        "a3",
        "P3_block_body",
        1,
        w(r"""
        void run() {
            Runnable r = () -> {
                System.out.println("tick");
            };
            r.run();
        }
    """),
    ),
    (
        "a4",
        "P5_two_on_one_line",
        2,
        w(r"""
        long count(List<Integer> xs) { return xs.stream().map(x -> x * 2).filter(y -> y > 3).count(); }
    """),
    ),
    (
        "a5",
        "P4_curried",
        2,
        w(r"""
        Function<Integer, Function<Integer, Integer>> add = a -> b -> a + b;
    """),
    ),
    (
        "a6",
        "P3_typed_params",
        1,
        w(r"""
        Comparator<String> byLen = (String a, String b) -> a.length() - b.length();
    """),
    ),
    (
        "a7",
        "P4_lambda_as_argument",
        1,
        w(r"""
        void spawn() { new Thread(() -> work()).start(); }
    """),
    ),
    (
        "a8",
        "P4_multiline_chain",
        3,
        w(r"""
        List<String> names(List<Person> ps) {
            return ps.stream()
                .filter(p -> p.age() > 18)
                .sorted((a, b) -> a.name().compareTo(b.name()))
                .map(p -> p.name())
                .toList();
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // x -> x + 1
            int a = 1; // (a, b) -> a + b
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Runnable r = () -> { run(); };
               list.forEach(x -> use(x)); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "x -> x + 1 and (a, b) -> a"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int lambda = 1;
            int closure = 2;
            int arrow = lambda + closure;
            return arrow;
        }
    """),
    ),
    (
        "f5",
        "F5_switch_arrow",
        0,
        w(r"""
        String f(int n) {
            switch (n) {
                case 1 -> run();
                case 2 -> stop();
                default -> idle();
            }
            return "x";
        }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        int f(int a, int b) { return a > b ? a & b : a | b; }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                list.forEach(x -> use(x));
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_methods",
        0,
        w(r"""
        int apply(int a) { return a; }
        int call(int a) { return apply(a); }
    """),
    ),
    (
        "f9",
        "F9_decrement_greater_than",
        0,
        w(r"""
        void f() {
            int i = 5;
            while (i --> 0) { use(i); }
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static List<String> names(List<Person> ps, int minAge) {
            // p -> p.age is the shape of the filter below
            List<String> out = ps.stream()
                    .filter(p -> p.age() >= minAge)
                    .sorted((a, b) -> a.name().compareTo(b.name()))
                    .map(p -> p.name().trim())
                    .collect(Collectors.toList());
            String arrow = "x -> y";
            int level = out.size();
            String size = switch (level) {
                case 0 -> "none";
                case 1 -> "one";
                default -> "many";
            };
            out.add(arrow + size);
            return out;
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        void schedule(ExecutorService ex, List<Job> jobs) {
            int i = 10;
            while (i --> 0) {
                jobs.add(new Job(i));
            }
            for (Job j : jobs) {
                ex.submit(() -> j.run());
            }
            jobs.removeIf(j -> j.done());
            /* the old style used an anonymous class: new Runnable() { ... } */
            Runnable r = () -> {
                for (Job j : jobs) { j.cancel(); }
            };
            r.run();
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        Map<String, Integer> count(List<String> words) {
            Map<String, Integer> m = new TreeMap<>();
            words.forEach(w -> m.merge(w, 1, (x, y) -> x + y));
            m.entrySet().removeIf(e -> e.getValue() < 2);
            char dash = '-';
            String note = "w -> w";
            if (m.isEmpty()) {
                m.put(note + dash, 0);
            }
            int total = 0;
            for (int v : m.values()) {
                total += v;
            }
            m.put("total", total);
            return m;
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- debug_prints
CASES["debug_prints"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        void f() { System.out.println("hi"); }
    """),
    ),
    (
        "a2",
        "P3_print",
        1,
        w(r"""
        void f(int x) { System.out.print(x); }
    """),
    ),
    (
        "a3",
        "P3_printf",
        1,
        w(r"""
        void f(int n) { System.out.printf("%d%n", n); }
    """),
    ),
    (
        "a4",
        "P3_stderr",
        1,
        w(r"""
        void f(String msg) { System.err.println(msg); }
    """),
    ),
    (
        "a5",
        "P3_printStackTrace",
        1,
        w(r"""
        void f() {
            try {
                run();
            } catch (Exception e) {
                e.printStackTrace();
            }
        }
    """),
    ),
    (
        "a6",
        "P3_format",
        1,
        w(r"""
        void f(String s) { System.out.format("%s%n", s); }
    """),
    ),
    (
        "a7",
        "P5_three_sites_two_on_one_line",
        3,
        w(r"""
        void f(int a, int b) {
            System.out.print(a); System.out.print(b);
            System.out.println();
        }
    """),
    ),
    (
        "a8",
        "P4_inside_lambda",
        1,
        w(r"""
        void f(List<Integer> xs) { xs.forEach(x -> System.out.println(x)); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // System.out.println("debug");
            int a = 1; // System.err.print(a)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* e.printStackTrace();
               System.out.printf("%d", 1); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "System.out.println(x) and e.printStackTrace()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int printCount = 0;
            String println = "x";
            boolean isPrinting = false;
            printCount++;
            return printCount + println.length();
        }
    """),
    ),
    (
        "f5",
        "F5_writer_addressed",
        0,
        w(r"""
        void f(java.io.Writer w) {
            java.io.PrintWriter out = new java.io.PrintWriter(w);
            out.println("report");
            out.printf("%d%n", 3);
            out.flush();
        }
    """),
    ),
    (
        "f6",
        "F6_other_family_logging_format",
        0,
        w(r"""
        void f(int n) {
            log.info("n = {}", n);
            logger.debug("done");
            String s = String.format("%d", n);
            use(s);
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                System.out.println("x");
                e.printStackTrace();
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_printer",
        0,
        w(r"""
        void f(Printer p, Document d) {
            p.print(d);
            p.printAll();
            queue.printJob(d);
        }
    """),
    ),
    (
        "f9",
        "F9_string_concat_splice",
        0,
        w(r"""
        String f() { return "System.out" + /* x */ ".println" + "(1)"; }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static int run(List<String> args) {
            // System.out.println is deliberately not used for results
            java.io.PrintWriter out = new java.io.PrintWriter(System.out, true);
            int n = 0;
            for (String a : args) {
                if (a.isEmpty()) {
                    System.err.println("empty argument");
                    continue;
                }
                log.info("arg {}", a);
                out.println(a);
                n++;
            }
            try {
                validate(n);
            } catch (IllegalStateException e) {
                e.printStackTrace();
            }
            System.out.printf("%d args%n", n);
            return n;
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        void dump(Map<String, Integer> m, boolean verbose) {
            String banner = "System.out.println(m)";
            for (Map.Entry<String, Integer> e : m.entrySet()) {
                String line = e.getKey() + "=" + e.getValue();
                if (verbose) {
                    System.out.println(line);
                } else {
                    logger.debug(line);
                }
            }
            java.io.StringWriter sw = new java.io.StringWriter();
            new Throwable().printStackTrace(new java.io.PrintWriter(sw));
            System.out.print(banner.length());
            System.out.print('\n');
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        static void report(List<Double> xs) {
            double sum = 0;
            for (double x : xs) { sum += x; }
            System.out.println("sum=" + sum);
            // System.out.println("debug " + sum);
            Printer p = new Printer();
            p.print("sum");
            String s = String.format("%.2f", sum);
            System.out.println(s);
            if (xs.size() > 100) { System.err.println("large"); }
            double max = Double.NEGATIVE_INFINITY;
            for (double x : xs) {
                if (x > max) { max = x; }
            }
            history.add(max);
        }
    """),
    ),
]
# ---------------------------------------------------------------------------------------------- decorators
CASES["decorators"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        @Override
        public String toString() { return "x"; }
    """),
    ),
    (
        "a2",
        "P5_stacked",
        2,
        w(r"""
        @Deprecated
        @SuppressWarnings("unchecked")
        void f() { }
    """),
    ),
    (
        "a3",
        "P3_with_named_arguments",
        1,
        w(r"""
        @Deprecated(since = "9", forRemoval = true)
        void old() { }
    """),
    ),
    (
        "a4",
        "P2_class_and_field",
        3,
        w(r"""
        @Entity
        @Table(name = "t")
        static class Row {
            @Id long id;
        }
    """),
    ),
    (
        "a5",
        "P4_parameter_annotations",
        2,
        w(r"""
        void f(@NonNull String s, @Nullable String t) { }
    """),
    ),
    (
        "a6",
        "P6_qualified_name",
        1,
        w(r"""
        @javax.annotation.Nullable
        String get() { return null; }
    """),
    ),
    (
        "a7",
        "P3_array_value",
        1,
        w(r"""
        @SuppressWarnings({"unchecked", "rawtypes"})
        void g() { }
    """),
    ),
    (
        "a8",
        "P5_two_test_methods",
        3,
        w(r"""
        @Test void works() { }
        @Test @Disabled void skips() { }
    """),
    ),
    (
        "a9",
        "P4_local_variable",
        1,
        w(r"""
        void f() {
            @SuppressWarnings("unused") int y = 1;
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // @Override @Deprecated
            int a = 1; // @Test
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* @SuppressWarnings("x")
               @Entity */
        }
    """),
    ),
    (
        "f3",
        "F3_string_and_char",
        0,
        w(r"""
        String f() {
            char at = '@';
            return "user@example.com @Test " + at;
        }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int override = 1;
            String deprecated = "no";
            return override + deprecated.length();
        }
    """),
    ),
    (
        "f5",
        "F5_javadoc_tags",
        0,
        w(r"""
        /**
         * Adds numbers.
         * @param a first
         * @param b second
         * @return the sum
         * @deprecated use plus
         */
        int add(int a, int b) { return a + b; }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        int f(List<String> xs) { return xs.stream().map(x -> x.length()).reduce(0, (a, b) -> a & b); }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                @Override
                @Test void x() { }
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_names",
        0,
        w(r"""
        int Test() { return 1; }
        int Override() { return Test(); }
    """),
    ),
    (
        "m1",
        M,
        5,
        w(r"""
        @SuppressWarnings("unused")
        static class Cache {
            @Nullable private String last;
            private int hits;

            /** Returns the cached value. */
            @Override
            public String toString() {
                // @Deprecated old form
                return "user@host" + last;
            }

            @Deprecated(since = "2")
            public void reset(@NonNull String why) {
                last = null;
                hits = 0;
                log(why);
            }
        }
    """),
    ),
    (
        "m2",
        M,
        5,
        w(r"""
        @ExtendWith(MockitoExtension.class)
        static class ServiceTest {
            @Mock Repo repo;
            @InjectMocks Service svc;

            @BeforeEach
            void setUp() { svc = new Service(repo); }

            @Test
            void loads() {
                String addr = "dev@example.com";
                when(repo.find(addr)).thenReturn(null);
                assertNull(svc.load(addr));
            }

            // @Test void commented() { }
            /* @Disabled */
            void helper() { }
        }
    """),
    ),
    (
        "m3",
        M,
        7,
        w(
            r"""
        // Retrofit-style client; @DELETE is not implemented yet
        // Each call below maps to one endpoint of the users service.
        @GET("/users")
        List<User> list(@Query("q") String q);

        @POST("/users")
        @Headers("Accept: application/json")
        User create(@Body User u);

        @GET("/users/{id}")
        User get(@Path("id") long id);

        /** Mail address helper. @return the address */
        default String contact() { return "ops@example.com"; }

        // Ordinary helper without any annotation on it.
        default String describe(User u) {
            String name = u.name();
            return name == null ? "anonymous" : name.trim();
        }
    """,
            "interface",
        ),
    ),
]

# ---------------------------------------------------------------------------------------------- doc
CASES["doc"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        /** Adds two numbers. */
        int add(int a, int b) { return a + b; }
    """),
    ),
    (
        "a2",
        "P2_javadoc_tags",
        1,
        w(r"""
        /**
         * Divides a by b.
         *
         * @param a the numerator
         * @param b the denominator
         * @return the quotient
         * @throws ArithmeticException when b is zero
         */
        int div(int a, int b) { return a / b; }
    """),
    ),
    (
        "a3",
        "P5_class_and_method",
        2,
        w(r"""
        /** A tiny counter. */
        static class Counter {
            int n;
            /** Increments and returns the count. */
            int next() { return ++n; }
        }
    """),
    ),
    (
        "a4",
        "P4_doc_then_annotation",
        1,
        w(r"""
        /** The textual form. */
        @Override
        public String toString() { return "t"; }
    """),
    ),
    (
        "a5",
        "P3_html_and_inline_tags",
        1,
        w(r"""
        /** <p>Parses {@code text} into a {@link Number}; see <a href="x">here</a>. */
        Number parse(String text) { return 0; }
    """),
    ),
    (
        "a6",
        "P4_field_doc",
        1,
        w(r"""
        /** The display name. */
        private String name;
    """),
    ),
    (
        "a7",
        "P5_three_methods",
        3,
        w(r"""
        /** First. */
        void a() { }
        /** Second. */
        void b() { }
        /** Third. */
        void c() { }
    """),
    ),
    (
        "a8",
        "P4_blank_lines_inside",
        1,
        w(r"""
        /**
         * Opens the gate.
         *
         * <p>Long description follows.
         *
         */
        void open() { }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        // Adds two numbers.
        int add(int a, int b) { return a + b; }
    """),
    ),
    (
        "f2",
        "F2_plain_block_comment",
        0,
        w(r"""
        /* Adds two numbers.
         * Not documentation. */
        int add(int a, int b) { return a + b; }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "/** Adds two numbers. */"; }
    """),
    ),
    (
        "f4",
        "F4_empty_block",
        0,
        w(r"""
        /**/
        void f() { }
    """),
    ),
    (
        "f5",
        "F5_commented_out_doc",
        0,
        w(r"""
        // /** Adds two numbers. */
        /* a /** b */
        void f() { }
    """),
    ),
    (
        "f6",
        "F6_license_and_tag_lines",
        0,
        w(r"""
        /* Copyright 2024 Example Corp. */
        // @param x is not a tag here
        void f(int x) { }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                /**
                 * Documented in a text block.
                 */
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_identifiers",
        0,
        w(r"""
        String doc = "d";
        String javadoc = doc + "j";
        int docCount() { return javadoc.length(); }
    """),
    ),
    (
        "m1",
        M,
        2,
        w(r"""
        /** Utility for names. */
        static class Names {
            /** Trims and lowercases. @param s input */
            static String norm(String s) { return s.trim().toLowerCase(); }

            // Joins two names.
            static String join(String a, String b) {
                /* not documentation */
                String sep = "/** sep */";
                return a + sep + b;
            }

            /*
             * Also not a doc comment.
             */
            static int len(String s) { return s.length(); }
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        /** A repository of widgets. */
        interface Repo {
            /** Finds one widget.
             * @param id the key
             */
            Widget find(long id);

            // implementation note: cached
            Widget cached(long id);

            /** Removes one widget. */
            void drop(long id);

            /* internal */
            void sweep();

            // Counts widgets without loading them.
            int size();
            boolean isEmpty();
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        /**
         * Account balance holder.
         * Thread-safe.
         */
        static class Balance {
            /** current amount */
            private long cents;

            // adjust by delta
            void add(long d) { cents += d; }

            /**
             * Reads the amount.
             * @return cents
             */
            long get() { return cents; }

            /**/
            void reset() { cents = 0; }
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- io
CASES["io"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        byte[] load(String p) throws IOException { return Files.readAllBytes(Path.of(p)); }
    """),
    ),
    (
        "a2",
        "P3_write",
        1,
        w(r"""
        void save(String s) throws IOException { Files.writeString(Path.of("a.txt"), s); }
    """),
    ),
    (
        "a3",
        "P3_socket",
        1,
        w(r"""
        void ping(String host) throws IOException {
            try (Socket s = new Socket(host, 80)) {
                use(s);
            }
        }
    """),
    ),
    (
        "a4",
        "P3_http_client",
        1,
        w(r"""
        String get(HttpClient client, HttpRequest req) throws Exception {
            HttpResponse<String> r = client.send(req, HttpResponse.BodyHandlers.ofString());
            return r.body();
        }
    """),
    ),
    (
        "a5",
        "P2_read_all_lines",
        1,
        w(r"""
        int count(Path p) throws IOException {
            List<String> ls = Files.readAllLines(p);
            int n = 0;
            for (String l : ls) { if (!l.isBlank()) { n++; } }
            return n;
        }
    """),
    ),
    (
        "a6",
        "P3_file_writer",
        1,
        w(r"""
        void touch(String name) throws IOException { FileWriter fw = new FileWriter(name); use(fw); }
    """),
    ),
    (
        "a7",
        "P3_copy",
        1,
        w(r"""
        void backup(Path a, Path b) throws IOException { Files.copy(a, b); }
    """),
    ),
    (
        "a8",
        "P6_url_stream",
        1,
        w(r"""
        InputStream open(URL url) throws IOException { return url.openStream(); }
    """),
    ),
    (
        "a9",
        "P5_repeated",
        3,
        w(r"""
        String merge(Path a, Path b, Path c) throws IOException {
            String x = Files.readString(a); String y = Files.readString(b);
            Files.writeString(c, x + y);
            return x + y;
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // Files.readAllBytes(p); new FileReader("x");
            int a = 1; // Files.copy(a, b)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Files.writeString(p, s);
               new Socket(h, 1); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "Files.readAllBytes(p) new FileInputStream(f)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int readerCount = 1;
            int writeCount = 2;
            String fileName = "a.txt";
            return readerCount + writeCount + fileName.length();
        }
    """),
    ),
    (
        "f5",
        "F5_in_memory_streams",
        0,
        w(r"""
        String f(byte[] b, String s) throws IOException {
            InputStream in = new ByteArrayInputStream(b);
            Reader r = new StringReader(s);
            StringWriter sw = new StringWriter();
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            bos.write(1);
            return sw.toString() + in + r;
        }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        void f(Path base) throws Exception {
            Path p = Path.of("a").resolve("b");
            Thread.sleep(5);
            String s = String.format("%s", p.getFileName());
            use(s);
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                Files.readAllLines(p);
                new FileWriter("x");
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_types",
        0,
        w(r"""
        void f(Registry registry, Settings config) {
            Object o = registry.load();
            String p = config.getPath();
            use(o, p);
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static int copyLines(Path src, Path dst, String prefix) throws IOException {
            // Files.readAllLines is avoided for huge files in production
            int n = 0;
            List<String> out = new ArrayList<>();
            for (String line : Files.readAllLines(src)) {
                if (line.isBlank()) {
                    continue;
                }
                out.add(prefix + line);
                n++;
            }
            StringWriter buf = new StringWriter();
            buf.write("total=" + n);
            Files.write(dst, out);
            String note = "Files.delete(dst)";
            Files.writeString(dst.resolveSibling("note.txt"), note);
            return n;
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        String fetch(HttpClient client, URI uri, String fallback) throws Exception {
            HttpRequest req = HttpRequest.newBuilder(uri).build();
            if (uri.getHost() == null) {
                return fallback;
            }
            // client.sendAsync(req, handler) is not used here
            HttpResponse<String> r = client.send(req, HttpResponse.BodyHandlers.ofString());
            if (r.statusCode() != 200) {
                return fallback;
            }
            String label = "uri.toURL().openStream()";
            try (InputStream in = uri.toURL().openStream()) {
                use(in, label);
            }
            return r.body();
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        static Properties load(String name, Path out) throws IOException {
            Properties p = new Properties();
            Path path = Path.of(System.getProperty("user.home"), name);
            String text = "key=value";
            BufferedReader mem = new BufferedReader(new StringReader(text));
            InputStream in = new FileInputStream(path.toFile());
            use(in);
            // Files.delete(path) is deliberately not called
            try (BufferedWriter w = Files.newBufferedWriter(out)) {
                use(w, mem);
            }
            byte[] raw = Files.readAllBytes(out);
            p.put("size", String.valueOf(raw.length));
            return p;
        }
    """),
    ),
]
# ---------------------------------------------------------------------------------------------- panics_and_aborts
CASES["panics_and_aborts"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        void f() { throw new IllegalStateException("bad"); }
    """),
    ),
    (
        "a2",
        "P3_system_exit",
        1,
        w(r"""
        void f() { System.exit(1); }
    """),
    ),
    (
        "a3",
        "P3_runtime_halt",
        1,
        w(r"""
        void f() { Runtime.getRuntime().halt(2); }
    """),
    ),
    (
        "a4",
        "P4_rethrow",
        1,
        w(r"""
        void f() throws IOException {
            try {
                read();
            } catch (IOException e) {
                cleanup();
                throw e;
            }
        }
    """),
    ),
    (
        "a5",
        "P5_two_throws",
        2,
        w(r"""
        void f(boolean a, boolean b) {
            if (a) throw new IllegalArgumentException("a");
            if (b) throw new UnsupportedOperationException("b");
        }
    """),
    ),
    (
        "a6",
        "P4_throw_in_lambda",
        1,
        w(r"""
        Supplier<String> s = () -> { throw new UnsupportedOperationException(); };
    """),
    ),
    (
        "a7",
        "P4_throw_cast",
        1,
        w(r"""
        void f(Exception e) { throw (RuntimeException) e.getCause(); }
    """),
    ),
    (
        "a8",
        "P3_runtime_exit",
        1,
        w(r"""
        void f() { Runtime.getRuntime().exit(3); }
    """),
    ),
    (
        "a9",
        "P4_else_throw",
        1,
        w(r"""
        int f(int x) {
            if (x > 0) return x;
            else throw new ArithmeticException("neg");
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // throw new IllegalStateException();
            int a = 1; // System.exit(1)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Runtime.getRuntime().halt(1);
               throw e; */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "throw new Exception(); System.exit(0);"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            Throwable throwable = null;
            int exitCode = 0;
            boolean exited = false;
            rethrow(throwable);
            return exitCode;
        }
    """),
    ),
    (
        "f5",
        "F5_throws_clause_and_catch",
        0,
        w(r"""
        void f() throws IOException, InterruptedException {
            try {
                run();
            } catch (RuntimeException e) {
                log(e);
            }
        }
    """),
    ),
    (
        "f6",
        "F6_constructed_not_thrown",
        0,
        w(r"""
        Exception f() {
            Exception e = new IllegalStateException("kept");
            assert e != null : "never";
            return e;
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                throw new Error();
                System.exit(1);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_exit",
        0,
        w(r"""
        void f(Menu menu) {
            menu.exit();
            Thread.currentThread().interrupt();
        }
    """),
    ),
    (
        "f9",
        "F9_string_splice",
        0,
        w(r"""
        String f() { return "System" + /* x */ ".exit" + "(1)"; }
    """),
    ),
    (
        "m1",
        M,
        4,
        w(r"""
        static void check(Config c) {
            if (c == null) {
                throw new IllegalArgumentException("config is null");
            }
            // throw new IllegalStateException() was the old behaviour
            if (c.port() < 0 || c.port() > 65535) {
                throw new IllegalArgumentException("port out of range: " + c.port());
            }
            try {
                c.validate();
            } catch (ConfigException e) {
                log.error("invalid", e);
                throw e;
            }
            String msg = "System.exit(2)";
            if (c.fatal()) {
                System.exit(2);
            }
        }
    """),
    ),
    (
        "m2",
        M,
        1,
        w(r"""
        int parse(String s, int[] counts) throws NumberFormatException {
            Exception last = new RuntimeException("never thrown");
            for (int i = 0; i < 3; i++) {
                try {
                    return Integer.parseInt(s);
                } catch (NumberFormatException e) {
                    if (s.isEmpty()) {
                        return 0;
                    }
                    if (i == 2) {
                        throw new IllegalArgumentException("bad: " + s, e);
                    }
                } finally {
                    counts[0]++;
                }
            }
            menu.exit();
            return last.hashCode();
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        void abort(String why, int code) {
            log.error("aborting: {}", why);
            flush();
            Runnable last = () -> { throw new IllegalStateException(why); };
            if (code == 0) {
                last.run();
                return;
            }
            // Runtime.getRuntime().halt(code) skips shutdown hooks
            if (code > 100) {
                Runtime.getRuntime().halt(code);
            }
            menu.exit();
            System.exit(code);
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- regex_execution
CASES["regex_execution"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        Pattern p = Pattern.compile("a+");
    """),
    ),
    (
        "a2",
        "P3_string_matches",
        1,
        w(r"""
        boolean ok(String s) { return s.matches("[a-z]+"); }
    """),
    ),
    (
        "a3",
        "P3_replaceAll",
        1,
        w(r"""
        String t(String s) { return s.replaceAll("\\s+", " "); }
    """),
    ),
    (
        "a4",
        "P3_replaceFirst",
        1,
        w(r"""
        String t(String s) { return s.replaceFirst("^x", ""); }
    """),
    ),
    (
        "a5",
        "P3_split",
        1,
        w(r"""
        String[] parts(String line) { return line.split(",\\s*"); }
    """),
    ),
    (
        "a6",
        "P6_static_matches",
        1,
        w(r"""
        boolean digits(String s) { return Pattern.matches("\\d+", s); }
    """),
    ),
    (
        "a7",
        "P4_matcher_find_loop",
        1,
        w(r"""
        int count(Matcher m) {
            int n = 0;
            while (m.find()) { n++; }
            return n;
        }
    """),
    ),
    (
        "a8",
        "P5_chained_two",
        2,
        w(r"""
        String t(String s) { return s.replaceAll("a", "b").replaceFirst("c", "d"); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // Pattern.compile("a+"); s.matches("x"); s.split(",")
            int a = 1; // s.replaceAll("a", "b")
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Pattern p = Pattern.compile("x");
               while (m.find()) { } */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "Pattern.compile(x) s.replaceAll(a, b) s.split(,)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        Optional<String> f(List<String> xs, boolean isMatches) {
            int matchesCount = isMatches ? 1 : 0;
            Optional<String> first = xs.stream().findFirst();
            return matchesCount > 0 ? first : Optional.empty();
        }
    """),
    ),
    (
        "f5",
        "F5_literal_string_ops",
        0,
        w(r"""
        String f(String s) {
            String a = s.replace("a", "b");
            boolean c = s.contains("x") || s.startsWith("y") || s.equals("z");
            int i = s.indexOf("q");
            return String.join(",", a, String.valueOf(c), String.valueOf(i));
        }
    """),
    ),
    (
        "f6",
        "F6_types_and_flags_only",
        0,
        w(r"""
        int f() {
            Matcher m = null;
            Pattern p = null;
            int flags = Pattern.CASE_INSENSITIVE;
            StringTokenizer st = new StringTokenizer("a,b", ",");
            return flags + st.countTokens();
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                Pattern.compile("a+").matcher(s).matches();
                s.replaceAll("x", "y");
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_classes",
        0,
        w(r"""
        Object f(String src) {
            Charset cs = Charset.forName("UTF-8");
            Object o = Compiler.compile(src);
            return cs.name() + o;
        }
    """),
    ),
    (
        "f9",
        "F9_string_splice",
        0,
        w(r"""
        String f() { return "Pattern" + /* x */ ".compile" + "(a)"; }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static List<String> tokens(String text) {
            List<String> out = new ArrayList<>();
            // text.split("\\s+") is tempting, but we also need positions
            Pattern word = Pattern.compile("[A-Za-z']+");
            Matcher m = word.matcher(text);
            while (m.find()) {
                out.add(m.group());
            }
            String cleaned = text.replace("--", " ");
            if (cleaned.contains("\n")) {
                for (String line : cleaned.split("\n")) {
                    out.add(line.trim());
                }
            }
            return out;
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        boolean validate(String email, String zip) {
            if (email == null || zip == null) {
                return false;
            }
            String pat = "Pattern.compile(x)";
            boolean a = email.matches("[^@]+@[^@]+");
            boolean b = Pattern.matches("\\d{5}", zip);
            Optional<String> first = Stream.of(email, zip).findFirst();
            String t = zip.replaceAll("\\D", "");
            boolean c = t.equals(zip) && first.isPresent();
            if (!c) {
                counters.merge("bad-zip", 1, Integer::sum);
            }
            int digits = t.length();
            return a && b && c && pat.length() > 0 && digits == 5;
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        String slug(String title) {
            String s = title.trim().toLowerCase();
            s = s.replace(' ', '-');
            s = s.replaceAll("[^a-z0-9-]", "");
            s = s.replaceFirst("^-+", "");
            int i = s.indexOf("--");
            while (i >= 0) {
                s = s.replace("--", "-");
                i = s.indexOf("--");
            }
            // StringTokenizer is not a regex tool
            StringTokenizer st = new StringTokenizer(s, "-");
            int parts = st.countTokens();
            if (parts > 12) {
                s = s.substring(0, Math.min(s.length(), 80));
            }
            return st.hasMoreTokens() ? s : "n-a";
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- short_circuit
CASES["short_circuit"] = [
    (
        "a1",
        "P1_minimal_and",
        1,
        w(r"""
        boolean f(boolean a, boolean b) { return a && b; }
    """),
    ),
    (
        "a2",
        "P3_or",
        1,
        w(r"""
        boolean f(boolean a, boolean b) { return a || b; }
    """),
    ),
    (
        "a3",
        "P5_mixed_two",
        2,
        w(r"""
        boolean f(boolean a, boolean b, boolean c) { return a && b || c; }
    """),
    ),
    (
        "a4",
        "P5_chain_of_four",
        4,
        w(r"""
        boolean f(boolean a, boolean b, boolean c, boolean d, boolean e) { return a && b && c && d && e; }
    """),
    ),
    (
        "a5",
        "P4_loop_condition",
        1,
        w(r"""
        int f(int[] xs, int n) {
            int i = 0;
            while (i < n && xs[i] != 0) { i++; }
            return i;
        }
    """),
    ),
    (
        "a6",
        "P6_pattern_instanceof",
        1,
        w(r"""
        boolean f(Object o) { return o instanceof String s && s.isEmpty(); }
    """),
    ),
    (
        "a7",
        "P4_multiline",
        2,
        w(r"""
        boolean f(Object a, Object b, boolean c) {
            return a != null
                && b != null
                || c;
        }
    """),
    ),
    (
        "a8",
        "P4_in_lambda",
        1,
        w(r"""
        void f(List<Integer> xs) { xs.removeIf(x -> x == null || x < 0); }
    """),
    ),
    (
        "a9",
        "P4_ternary_condition",
        1,
        w(r"""
        int f(boolean a, boolean b) { return a && b ? 1 : 2; }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        boolean f(boolean a) {
            // a && b || c
            return a; // x && y
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        boolean f(boolean a) {
            /* if (a && b) { } while (c || d) { } */
            return a;
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "a && b || c"; }
    """),
    ),
    (
        "f4",
        "F4_bitwise_operators",
        0,
        w(r"""
        int f(int a, int b, int c) { return a & b | c; }
    """),
    ),
    (
        "f5",
        "F5_intersection_bound",
        0,
        w(r"""
        <T extends Number & Comparable<T>> T f(T a, T b) { return a.compareTo(b) > 0 ? a : b; }
    """),
    ),
    (
        "f6",
        "F6_multi_catch_union",
        0,
        w(r"""
        void f() {
            try {
                run();
            } catch (IOException | InterruptedException e) {
                log(e);
            }
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                if (a && b || c) { }
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_identifiers_and_or",
        0,
        w(r"""
        int f() {
            int and = 1;
            int or = 2;
            int andOr = and + or;
            return andOr;
        }
    """),
    ),
    (
        "f9",
        "F9_negation_xor_compare",
        0,
        w(r"""
        boolean f(boolean a, boolean b, int n) { return !a ^ b; }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static boolean valid(String s, int min, int max) {
            // s != null && !s.isEmpty() is checked first
            if (s == null || s.isEmpty()) {
                return false;
            }
            int n = s.length();
            boolean ok = n >= min && n <= max;
            int flags = (n & 1) | 2;
            String label = "a && b || c";
            for (int i = 0; i < n; i++) {
                char c = s.charAt(i);
                if (!(Character.isLetter(c) || c == '_')) {
                    ok = false;
                }
            }
            return ok ? flags > 0 : false;
        }
    """),
    ),
    (
        "m2",
        M,
        5,
        w(r"""
        boolean allow(User u, Resource r, Set<String> roles) {
            if (u == null || r == null) {
                return false;
            }
            boolean owner = u.id().equals(r.ownerId());
            boolean admin = roles.contains("admin") || roles.contains("root");
            int bits = u.flags() & 0x3;
            String reason = owner ? "owner" : "other";
            audit.record(u.id(), r.id(), reason);
            // owner || admin would also work, but we log the reason
            if (owner && !r.locked() || admin && r.shared()) {
                return bits != 0;
            }
            return false;
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        Optional<String> pick(List<String> xs, Predicate<String> keep, int limit) {
            Iterator<String> it = xs.iterator();
            int seen = 0;
            while (it.hasNext() && seen < limit) {
                String s = it.next();
                seen++;
                if (s != null && keep.test(s)) {
                    return Optional.of(s);
                }
            }
            try {
                run();
            } catch (IOException | RuntimeException e) {
                log(e);
            }
            int mask = limit & 0xF | 1;
            return Optional.empty();
        }
    """),
    ),
]
# ---------------------------------------------------------------------------------------------- thread_sleeps
CASES["thread_sleeps"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        void f() throws InterruptedException { Thread.sleep(100); }
    """),
    ),
    (
        "a2",
        "P3_timeunit_sleep",
        1,
        w(r"""
        void f() throws InterruptedException { TimeUnit.SECONDS.sleep(1); }
    """),
    ),
    (
        "a3",
        "P3_duration_sleep",
        1,
        w(r"""
        void f() throws InterruptedException { Thread.sleep(Duration.ofMillis(5)); }
    """),
    ),
    (
        "a4",
        "P3_park_nanos",
        1,
        w(r"""
        void f() { LockSupport.parkNanos(1_000_000L); }
    """),
    ),
    (
        "a5",
        "P3_timed_object_wait",
        1,
        w(r"""
        void f(Object lock) throws InterruptedException {
            synchronized (lock) {
                lock.wait(500);
            }
        }
    """),
    ),
    (
        "a6",
        "P3_timed_join",
        1,
        w(r"""
        void f(Thread t) throws InterruptedException { t.join(500); }
    """),
    ),
    (
        "a7",
        "P4_sleep_in_retry_loop",
        1,
        w(r"""
        boolean f(Service svc) throws InterruptedException {
            for (int i = 0; i < 5; i++) {
                if (svc.ready()) { return true; }
                Thread.sleep(200);
            }
            return false;
        }
    """),
    ),
    (
        "a8",
        "P3_latch_timed_await",
        1,
        w(r"""
        boolean f(CountDownLatch latch) throws InterruptedException {
            return latch.await(2, TimeUnit.SECONDS);
        }
    """),
    ),
    (
        "a9",
        "P5_two_on_one_line",
        2,
        w(r"""
        void f() throws InterruptedException { Thread.sleep(10); Thread.sleep(20); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // Thread.sleep(100);
            int a = 1; // TimeUnit.SECONDS.sleep(1)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Thread.sleep(5); lock.wait(10); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "Thread.sleep(100) TimeUnit.SECONDS.sleep(1)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int sleepTime = 5;
            boolean sleeping = false;
            int waitCount = 2;
            return sleepTime + waitCount + (sleeping ? 1 : 0);
        }
    """),
    ),
    (
        "f5",
        "F5_non_blocking_thread_calls",
        0,
        w(r"""
        String f() {
            Thread.yield();
            Thread.onSpinWait();
            return Thread.currentThread().getName();
        }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        void f(Runnable r) {
            new Thread(r).start();
            Duration d = Duration.ofSeconds(5);
            long ms = TimeUnit.SECONDS.toMillis(2);
            use(d, ms);
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                Thread.sleep(250);
                lock.wait(10);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_methods",
        0,
        w(r"""
        void f(Backoff backoff) {
            mySleep(10);
            backoff.sleepFor(5);
        }
    """),
    ),
    (
        "f9",
        "F9_string_splice",
        0,
        w(r"""
        String f() { return "Thread" + /* x */ ".sleep" + "(1)"; }
    """),
    ),
    (
        "m1",
        M,
        2,
        w(r"""
        boolean waitReady(Service svc, int tries) throws InterruptedException {
            long t0 = System.currentTimeMillis();
            for (int i = 0; i < tries; i++) {
                if (svc.ready()) {
                    return true;
                }
                // Thread.sleep(1000) would block the caller for too long
                Thread.sleep(100L * (i + 1));
            }
            String msg = "Thread.sleep(5)";
            Thread.yield();
            if (System.currentTimeMillis() - t0 > 5000) {
                svc.log(msg);
            }
            TimeUnit.MILLISECONDS.sleep(50);
            return svc.ready();
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        void poll(Queue<Job> q, Object lock, Thread worker) throws InterruptedException {
            while (!stop) {
                Job j = q.poll();
                if (j == null) {
                    synchronized (lock) {
                        lock.wait(250);
                    }
                    continue;
                }
                j.run();
                backoff.sleepFor(5);
                int waitCount = 0;
            }
            worker.join(1000);
            LockSupport.parkNanos(10_000);
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        static void pace(int rate, Clock clock) throws InterruptedException {
            long gap = 1000L / rate;
            long last = clock.millis();
            String s = "/* sleeping */";
            while (true) {
                long now = clock.millis();
                if (now - last >= gap) {
                    break;
                }
                Thread.sleep(1);
            }
            Duration pause = Duration.ofMillis(gap);
            Thread.sleep(pause);
            mySleep(10);
            long ms = TimeUnit.SECONDS.toMillis(2);
            use(s, ms);
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- time_date_logic
CASES["time_date_logic"] = [
    (
        "a1",
        "P1_minimal",
        1,
        w(r"""
        void f() { Instant t = Instant.now(); use(t); }
    """),
    ),
    (
        "a2",
        "P3_local_date_of",
        1,
        w(r"""
        LocalDate f() { LocalDate d = LocalDate.of(2020, 1, 1); return d; }
    """),
    ),
    (
        "a3",
        "P3_new_date",
        1,
        w(r"""
        Date f() { Date d = new Date(); return d; }
    """),
    ),
    (
        "a4",
        "P3_current_millis",
        1,
        w(r"""
        long f() { long t = System.currentTimeMillis(); return t; }
    """),
    ),
    (
        "a5",
        "P3_nano_time",
        1,
        w(r"""
        long f() { long t = System.nanoTime(); return t; }
    """),
    ),
    (
        "a6",
        "P3_duration",
        1,
        w(r"""
        Duration f() { Duration d = Duration.ofMinutes(5); return d; }
    """),
    ),
    (
        "a7",
        "P3_formatter",
        1,
        w(r"""
        DateTimeFormatter f() { DateTimeFormatter fm = DateTimeFormatter.ofPattern("yyyy-MM-dd"); return fm; }
    """),
    ),
    (
        "a8",
        "P3_zone",
        1,
        w(r"""
        ZoneId f() { ZoneId z = ZoneId.of("UTC"); return z; }
    """),
    ),
    (
        "a9",
        "P3_calendar",
        1,
        w(r"""
        Calendar f() { Calendar c = Calendar.getInstance(); return c; }
    """),
    ),
    (
        "a10",
        "P6_arithmetic_on_value",
        1,
        w(r"""
        LocalDate f(LocalDate d) { LocalDate n = d.plusDays(3); return n; }
    """),
    ),
    (
        "a11",
        "P6_chrono_between",
        1,
        w(r"""
        long f(LocalDate a, LocalDate b) { long days = ChronoUnit.DAYS.between(a, b); return days; }
    """),
    ),
    (
        "a12",
        "P5_two_statements",
        2,
        w(r"""
        long f() {
            long a = System.currentTimeMillis();
            long b = System.currentTimeMillis();
            return b - a;
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // Instant.now(); new Date(); System.currentTimeMillis();
            int a = 1; // LocalDate.of(2020, 1, 1)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* Duration.ofMinutes(5); ZoneId.of("UTC"); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "Instant.now() System.nanoTime() new Date()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int nowPlaying = 1;
            String dateString = "d";
            long timestamp = 5L;
            return nowPlaying + dateString.length() + 1;
        }
    """),
    ),
    (
        "f5",
        "F5_types_only",
        0,
        w(r"""
        void f(Duration d, Instant when) {
            LocalDate x = null;
            Date y = null;
            use(x, y, d, when);
        }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        void f() throws InterruptedException {
            Thread.sleep(5);
            String s = String.format("%d", 1);
            long m = Math.abs(-3L);
            use(s, m);
        }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                Instant.now();
                LocalDate.of(2020, 1, 1);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_units_constants",
        0,
        w(r"""
        TimeUnit f() {
            long ms = TimeUnit.SECONDS.toMillis(2);
            use(ms);
            return TimeUnit.SECONDS;
        }
    """),
    ),
    (
        "f9",
        "F9_string_splice",
        0,
        w(r"""
        String f() { return "Instant" + /* x */ ".now" + "()"; }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static String age(LocalDate born, Clock clock) {
            // LocalDate.now() is not used: the clock is injected
            LocalDate today = LocalDate.now(clock);
            long years = ChronoUnit.YEARS.between(born, today);
            String label = "Instant.now()";
            String nowPlaying = "none";
            Duration d = null;
            if (years < 0) {
                return nowPlaying;
            }
            LocalDate next = born.plusYears(years + 1);
            use(d);
            StringBuilder sb = new StringBuilder(label);
            sb.append(' ').append(years);
            sb.append(' ').append(next);
            return sb.toString();
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        long elapsed(Runnable r) {
            long t0 = System.nanoTime();
            r.run();
            long t1 = System.nanoTime();
            String fmt = "yyyy-MM-dd";
            Thread.yield();
            // System.currentTimeMillis() has coarser resolution
            TimeUnit unit = TimeUnit.NANOSECONDS;
            long ms = unit.toMillis(t1 - t0);
            if (ms > 1000) {
                logger.warn("slow: {} {}", ms, fmt);
            }
            slowest = Math.max(slowest, ms);
            samples.add(ms);
            return ms;
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        String stamp(int seconds) {
            DateTimeFormatter f = DateTimeFormatter.ofPattern("HH:mm:ss");
            Date d = new Date();
            ZoneId zone = ZoneId.of("UTC");
            String s = "ZoneId.systemDefault()";
            Instant ignored = null;
            if (seconds < 0) {
                return s;
            }
            // Calendar.getInstance() is avoided
            StringBuilder sb = new StringBuilder();
            sb.append(f).append(d).append(zone).append(ignored);
            sb.append(' ').append(seconds);
            sb.append(' ').append(s.length());
            return sb.toString();
        }
    """),
    ),
]


# Cases added after the blind run (one per family, from the independent blind reviewer); reported separately, never in the headline.
ADDED["args"] = [
    ("r_args", "P7_constructors", 3, "class T {\n    T(int a) { }\n    T(int a, String b) { this(a); }\n}\n")
]
ADDED["bitwise_ops"] = [
    (
        "r_bitwise_ops",
        "F10_intersection_bound",
        0,
        "class T {\n    <N extends Number & Comparable<N>> N max(N a, N b) { return a.compareTo(b) > 0 ? a : b; }\n}\n",
    )
]
ADDED["branch"] = [
    (
        "r_branch",
        "F10_wildcards",
        0,
        "class T {\n    int f(Class<?> c, java.util.List<? super Integer> l) { return 0; }\n}\n",
    )
]
ADDED["closures"] = [
    (
        "r_closures",
        "P7_var_params",
        1,
        "class T {\n    int f() {\n        java.util.function.BinaryOperator<Integer> op = (var a, var b) -> a + b;\n        return op.apply(1, 2);\n    }\n}\n",
    )
]
ADDED["debug_prints"] = [
    (
        "r_debug_prints",
        "F10_stream_reference_only",
        0,
        "class T {\n    void f(java.io.PrintStream ps) {\n        System.setOut(ps);\n        java.io.PrintStream cur = System.out;\n        java.io.PrintStream err = System.err;\n    }\n}\n",
    )
]
ADDED["decorators"] = [("r_decorators", "P7_enum_constant", 1, "class T {\n    enum E { @Deprecated A, B }\n}\n")]
ADDED["doc"] = [
    (
        "r_doc",
        "P7_enum_constant_doc",
        1,
        "class T {\n    enum E {\n        /** The first value. */\n        A,\n        B\n    }\n}\n",
    )
]
ADDED["io"] = [
    (
        "r_io",
        "P7_files_read_write_string",
        2,
        "class T {\n    void f(java.nio.file.Path p) throws java.io.IOException {\n        String s = java.nio.file.Files.readString(p);\n        java.nio.file.Files.writeString(p, s);\n    }\n}\n",
    )
]
ADDED["panics_and_aborts"] = [
    (
        "r_panics",
        "P7_throw_in_switch_arm",
        1,
        'class T {\n    int f(int x) {\n        return switch (x) {\n            case 1 -> 10;\n            default -> throw new IllegalArgumentException("bad");\n        };\n    }\n}\n',
    )
]
ADDED["regex_execution"] = [
    (
        "r_regex",
        "F10_quote_helpers",
        0,
        "class T {\n    String f(String s) {\n        String a = java.util.regex.Pattern.quote(s);\n        String b = java.util.regex.Matcher.quoteReplacement(s);\n        return a + b;\n    }\n}\n",
    )
]
ADDED["short_circuit"] = [
    (
        "r_short_circuit",
        "P7_in_assert",
        1,
        "class T {\n    void f(Object a, int b) {\n        assert a != null && b > 0;\n    }\n}\n",
    )
]
ADDED["thread_sleeps"] = [
    (
        "r_thread_sleeps",
        "P7_timeunit_timed_join_wait",
        2,
        "class T {\n    void f(Thread t, Object o) throws InterruptedException {\n        java.util.concurrent.TimeUnit.MILLISECONDS.timedJoin(t, 5);\n        java.util.concurrent.TimeUnit.MILLISECONDS.timedWait(o, 5);\n    }\n}\n",
    )
]
ADDED["time_date_logic"] = [
    (
        "r_time_date_logic",
        "P7_clock_factory",
        1,
        "class T {\n    java.time.Clock f() { return java.time.Clock.systemUTC(); }\n}\n",
    )
]


# ---------------------------------------------------------------------------------------------- the suite
def _params():
    out = []
    for fam, cases in [*CASES.items(), *ADDED.items()]:
        for cid, cls, k, code in cases:
            reason = XFAIL.get((fam, cid))
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            out.append(pytest.param(fam, cid, cls, k, code, id=f"{fam}-{cid}", marks=marks))
    return out


@pytest.mark.parametrize(("fam", "cid", "cls", "k", "code"), _params())
def test_case_through_the_real_pipeline(fam, cid, cls, k, code):
    assert fpr.run_snippet(LANGUAGE, fam, code) == k


def test_snippets_parse_with_tree_sitter_java():
    parser = get_parser("java")
    bad = [
        f"{fam}-{cid}"
        for fam, cases in list(CASES.items()) + list(ADDED.items())
        for cid, _cls, _k, code in cases
        if parser.parse(code.encode("utf-8")).root_node.has_error
    ]
    assert not bad, bad


def test_protocol_shape_per_family():
    for fam, cases in CASES.items():
        ids = [c[0] for c in cases]
        assert len(ids) == len(set(ids)), fam
        plants = [c for c in cases if c[2] >= 1 and c[1] != M]
        fakes = [c for c in cases if c[2] == 0]
        mixed = [c for c in cases if c[1] == M]
        assert len(plants) >= 5, fam
        assert len({c[1] for c in plants}) >= 5, fam
        assert len(fakes) >= 5, fam
        assert len({c[1] for c in fakes}) >= 5, fam
        assert len(mixed) >= 3, fam
        assert all(c[2] >= 1 and len([ln for ln in c[3].splitlines()[1:-1] if ln.strip()]) >= 15 for c in mixed), fam
