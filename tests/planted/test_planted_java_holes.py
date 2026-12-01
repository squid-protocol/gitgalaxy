# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Java: families that have a Java rule but NO parser score in the baseline (hole set).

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
    ("safety", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9777",
    ("safety", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9779",
    ("safety", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9781",
    ("safety", "f11"): "https://github.com/squid-protocol/gitgalaxy/issues/9783",
    ("safety", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9777",
    ("safety", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9777",
    (
        "safety",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9777; https://github.com/squid-protocol/gitgalaxy/issues/9781",
    ("cleanup", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9785",
    ("cleanup", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9785",
    ("cleanup", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9787",
    ("cleanup", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9788",
    ("cleanup", "p8"): "https://github.com/squid-protocol/gitgalaxy/issues/9787",
    (
        "cleanup",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9785; https://github.com/squid-protocol/gitgalaxy/issues/9787",
    (
        "cleanup",
        "m2",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9785; https://github.com/squid-protocol/gitgalaxy/issues/9788",
    (
        "cleanup",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9787; https://github.com/squid-protocol/gitgalaxy/issues/9788",
    ("state_mutation", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9789",
    ("state_mutation", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9789",
    (
        "state_mutation",
        "p10_oq",
    ): "owner-question: does StringBuilder.append count as a collection-mutator write into existing state?",
    ("state_mutation", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9789",
    (
        "state_mutation",
        "a1",
    ): "owner-question: does assigning fields in a constructor (this.x = x) write into state that already exists?",
    ("reflection_metaprogramming", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9791",
    ("reflection_metaprogramming", "p8"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("reflection_metaprogramming", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    ("generics", "p8_oq"): "owner-question: does the diamond `new ArrayList<>()` count as a generic instantiation?",
    (
        "concurrency",
        "p1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9762; https://github.com/squid-protocol/gitgalaxy/issues/9767",
    (
        "concurrency",
        "p2",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9762; https://github.com/squid-protocol/gitgalaxy/issues/9767",
    (
        "concurrency",
        "p6",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9762; https://github.com/squid-protocol/gitgalaxy/issues/9767",
    (
        "concurrency",
        "p7",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9762; https://github.com/squid-protocol/gitgalaxy/issues/9767",
    ("concurrency", "p8_oq"): "owner-question: is `new Thread(r).start()` one site or two",
    ("concurrency", "f5"): "https://github.com/squid-protocol/gitgalaxy/issues/9762",
    ("concurrency", "f6"): "https://github.com/squid-protocol/gitgalaxy/issues/9762",
    ("concurrency", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9767",
    (
        "concurrency",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9762; https://github.com/squid-protocol/gitgalaxy/issues/9767",
    ("sync_locks", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9769",
    (
        "sync_locks",
        "p2",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    (
        "sync_locks",
        "p3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("sync_locks", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("sync_locks", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("sync_locks", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9771",
    (
        "sync_locks",
        "p8",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("sync_locks", "p9_oq"): "owner-question: does constructing a lock (`new ReentrantLock()`) count as a site",
    ("sync_locks", "f8"): "https://github.com/squid-protocol/gitgalaxy/issues/9769",
    (
        "sync_locks",
        "m1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("sync_locks", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9771",
    (
        "sync_locks",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("events", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9772",
    ("events", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9774",
    ("events", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9775",
    ("events", "p5"): "https://github.com/squid-protocol/gitgalaxy/issues/9774",
    ("events", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9774",
    (
        "events",
        "p8_oq",
    ): "owner-question: does producer.send(new ProducerRecord(...)) count once or also the record construction",
    ("events", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9774",
    (
        "events",
        "m3",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9774; https://github.com/squid-protocol/gitgalaxy/issues/9775",
    ("listeners", "p1"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("listeners", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("listeners", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9778",
    ("listeners", "p4"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("listeners", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("listeners", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("listeners", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9778",
    ("listeners", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9776",
    ("explicit_casts", "p2"): "https://github.com/squid-protocol/gitgalaxy/issues/9780",
    ("explicit_casts", "p3"): "https://github.com/squid-protocol/gitgalaxy/issues/9780",
    ("explicit_casts", "p6"): "https://github.com/squid-protocol/gitgalaxy/issues/9782",
    ("explicit_casts", "p7"): "https://github.com/squid-protocol/gitgalaxy/issues/9782",
    ("explicit_casts", "p8"): "https://github.com/squid-protocol/gitgalaxy/issues/9782",
    (
        "explicit_casts",
        "p9_oq",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf) count as cast sites",
    ("explicit_casts", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9780",
    (
        "cleanup",
        "r1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9787; https://github.com/squid-protocol/gitgalaxy/issues/9788",
    ("reflection_metaprogramming", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9790",
    (
        "sync_locks",
        "r1",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9769; https://github.com/squid-protocol/gitgalaxy/issues/9771",
    ("events", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9774",
    ("explicit_casts", "r1"): "https://github.com/squid-protocol/gitgalaxy/issues/9780",
}

# Blind SOP-004 Java cases: safety, cleanup, state_mutation, reflection_metaprogramming, generics.
# Written from the family contracts and the Java language spec; every snippet parses with tree-sitter-java (checked by check_part.py).

# ---------------------------------------------------------------------------------------------------------------------
# safety: runtime assertion/validation call, handled-absence fallback, installed failure handler. Not finally/try-with-resources
# (cleanup's), not raising (panics), not graceful-shutdown hooks, not a type name such as Optional.
# ---------------------------------------------------------------------------------------------------------------------
CASES["safety"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        static void check(int n) {
            assert n > 0;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        class Account {
            private final String owner;
            private final String currency;
            private long cents;

            Account(String owner, String currency, long cents) {
                this.owner = Objects.requireNonNull(owner, "owner");
                this.currency = Objects.requireNonNull(currency, "currency");
                this.cents = cents;
            }

            long balance() {
                return cents;
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_fallback",
        2,
        r"""
        String describe(String name, Supplier<String> backup) {
            String label = Optional.ofNullable(name).orElse("anonymous");
            String other = Optional.ofNullable(name).orElseGet(() -> backup.get());
            return label + "/" + other;
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        1,
        r"""
        void register(List<Item> items) {
            items.forEach(i -> Objects.requireNonNull(i,
                    "item must not be null"));
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        void validate(int a, int b, int c) {
            assert a > 0; assert b > 0;
            int sum = a + b;
            assert c >= sum;
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        2,
        r"""
        void bind(Object x, Object y) {
            java.util.Objects.requireNonNull(x);
            com.google.common.base.Preconditions.checkNotNull(y);
        }
        """,
    ),
    C(
        "p7",
        "P7_failure_handler",
        1,
        r"""
        static void install(Logger log) {
            Thread.setDefaultUncaughtExceptionHandler((t, e) -> log.record(t.getName(), e));
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: does a plain try { } catch (E e) { } count 1 (region) or 2 (opener and typed handler)?
    C(
        "p8_oq",
        "P8_try_catch_pair",
        2,
        r"""
        int parse(String s) {
            try {
                return Integer.parseInt(s);
            } catch (NumberFormatException e) {
                return -1;
            }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run(int n) {
            // assert n > 0;
            int m = n * 2; // Objects.requireNonNull(m)
            // try { } catch (Exception e) { }
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void run(int n) {
            /*
             * assert n > 0;
             * Optional.ofNullable(n).orElse(3);
             * Thread.setDefaultUncaughtExceptionHandler(h);
             */
            int m = n * 2;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String hint() {
            String a = "assert n > 0; Objects.requireNonNull(x)";
            String b = "try { } catch (Exception e) // not a comment";
            char c = '"';
            return a + b + c + "orElse(1)";
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        class Retry {
            int tryCount = 0;
            boolean assertions = false;
            int orElseValue = 3;
            int entryPoint() {
                tryCount += orElseValue;
                return assertions ? tryCount : 0;
            }
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        class Holder {
            Optional<String> maybe;
            int fingerprint(String a, int b) {
                return Objects.hash(a, b) + (Objects.equals(a, "x") ? 1 : 0);
            }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void fail(int code) {
            if (code < 0) {
                throw new IllegalArgumentException("bad code");
            }
            System.exit(code);
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_textblock",
        0,
        r'''
        /**
         * Checks input. Uses {@code assert x > 0} and Objects.requireNonNull(x)
         * then falls back with Optional.orElse(0).
         */
        String doc() {
            return """
                assert x > 0;
                Objects.requireNonNull(x);
                try { } catch (Exception e) { }
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Checker {
            static boolean check(int x) {
                return x > 0;
            }
            boolean verify(int v) {
                boolean assertOk = check(v);
                return assertOk;
            }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        String msg() {
            return "try the thing, " +
                "assert that it worked, " +
                "then Objects.requireNonNull(it)";
        }
        """,
    ),
    C(
        "f10",
        "F10_graceful_shutdown",
        0,
        r"""
        void start(Service svc) {
            Runtime.getRuntime().addShutdownHook(new Thread(svc::stop));
        }
        """,
    ),
    C(
        "f11",
        "F11_try_with_resources",
        0,
        r"""
        String first(Path p) throws IOException {
            try (BufferedReader r = Files.newBufferedReader(p)) {
                return r.readLine();
            }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class OrderService {
            private final Repo repo;
            private final Clock clock;
            private int processed;

            OrderService(Repo repo, Clock clock) {
                this.repo = Objects.requireNonNull(repo, "repo");
                this.clock = clock;
            }

            /** Loads an order; assert and Objects.requireNonNull in this text are prose. */
            Order load(String id) {
                // assert id != null
                assert id.length() < 64;
                String note = "assert id != null";
                Optional<Order> found = repo.find(id);
                Order o = found.orElse(Order.EMPTY);
                processed++;
                if (o == null) {
                    throw new IllegalStateException(note);
                }
                return o;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Poller {
            private final Queue<String> inbox = new ArrayDeque<>();
            private volatile boolean running;

            void loop(Config cfg) {
                String host = Optional.ofNullable(cfg.host()).orElse("localhost");
                int port = cfg.port();
                /* assert port > 0 -- disabled for now */
                while (running) {
                    String next = inbox.poll();
                    if (next == null) {
                        continue;
                    }
                    System.out.println("poll " + host + ":" + port + " try " + next);
                    int tryNo = next.length();
                    Objects.requireNonNull(next, "msg");
                    handle(next, tryNo);
                }
            }

            void handle(String s, int n) { }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        public final class Boot {
            private static final Logger LOG = Logger.getLogger("boot");

            public static void main(String[] args) {
                Thread.setDefaultUncaughtExceptionHandler((t, e) -> LOG.severe(e.toString()));
                Runtime.getRuntime().addShutdownHook(new Thread(Boot::flush));
                String mode = Optional.ofNullable(System.getenv("MODE")).orElseGet(() -> "dev");
                assert mode.length() > 0 : "mode";
                // Objects.requireNonNull(mode) would be redundant here
                int attempts = 0;
                while (attempts < 3) {
                    attempts++;
                }
                Objects.requireNonNull(args);
                System.out.println("mode=" + mode + " assert=" + attempts);
            }

            private static void flush() { }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# cleanup: a close/free/delete/remove/clear call, the opener of a guaranteed-teardown region (finally, try-with-resources).
# A declaration of close() is not a site; a name is not a site.
# ---------------------------------------------------------------------------------------------------------------------
CASES["cleanup"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void done(Reader reader) throws IOException {
            reader.close();
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        String firstLine(Path path) throws IOException {
            String line;
            try (BufferedReader reader = Files.newBufferedReader(path)) {
                line = reader.readLine();
            }
            return line == null ? "" : line.trim();
        }
        """,
    ),
    C(
        "p3",
        "P3_finally_region",
        2,
        r"""
        void send(Connection conn, byte[] data) throws IOException {
            try {
                conn.write(data);
            } finally {
                conn.close();
            }
        }
        """,
    ),
    C(
        "p4",
        "P4_container_removal",
        3,
        r"""
        void evict(Map<String, Session> sessions, List<Session> recent, String id) {
            sessions.remove(id);
            recent.remove(0);
            sessions.clear();
        }
        """,
    ),
    C(
        "p5",
        "P5_external_state",
        2,
        r"""
        void purge(Path dir, File tmp) throws IOException {
            Files.deleteIfExists(dir.resolve("lock"));
            tmp.delete();
        }
        """,
    ),
    C(
        "p6",
        "P6_layout",
        1,
        r"""
        void shut(Socket socket) throws IOException {
            socket
                .close();
        }
        """,
    ),
    C(
        "p7",
        "P7_repeated_one_line",
        2,
        r"""
        void both(InputStream in, OutputStream out) throws IOException {
            in.close(); out.close();
        }
        """,
    ),
    C(
        "p8",
        "P8_iterator_remove",
        1,
        r"""
        void prune(Iterator<String> it) {
            while (it.hasNext()) {
                String s = it.next();
                if (s.isEmpty()) {
                    it.remove();
                }
            }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run(Reader r) {
            // r.close();
            int n = 1; // map.remove(key)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void run(Reader r) {
            /*
             * try { } finally { r.close(); }
             * Files.delete(p);
             */
            int n = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "call reader.close() then map.remove(k)";
            String b = "finally { x.delete(); } // still text";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        class Names {
            boolean closed;
            int removedCount;
            String deleteReason;
            int closeness(int unclosed) {
                return unclosed + removedCount;
            }
        }
        """,
    ),
    C(
        "f5",
        "F5_declaration",
        0,
        r"""
        class Pool implements AutoCloseable {
            private boolean open = true;
            @Override
            public void close() {
                open = false;
            }
            void remove(String key) { }
            void clear() { }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work(List<String> xs, Map<String, Integer> m) throws InterruptedException {
            xs.add("a");
            m.put("a", 1);
            Thread.sleep(10);
            System.out.println(xs.get(0));
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_textblock",
        0,
        r'''
        /**
         * Always call {@code reader.close()}; see also Files.delete(path).
         */
        String doc() {
            return """
                finally { conn.close(); }
                map.remove(key);
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        void shadow() {
            int close = 3;
            int remove = close + 1;
            boolean delete = remove > 2;
            System.out.println(delete);
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        String cmd() {
            return "rm -rf /tmp/x; " +
                "conn.close(); " +
                "files.delete(p)";
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        public class Spool {
            private final Map<String, Path> files = new HashMap<>();
            private final List<String> order = new ArrayList<>();

            void flushAll(String id) throws IOException {
                // reader.close() is done in the finally block below
                Path p = files.get(id);
                String label = "delete " + id;
                BufferedWriter w = Files.newBufferedWriter(p);
                try {
                    w.write(label);
                    w.newLine();
                } finally {
                    w.close();
                }
                files.remove(id);
                order.add(id);
                System.out.println("flushed " + id);
            }

            void close() {
                files.clear();
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Fetcher {
            private final HttpClient client;
            private int open;

            Fetcher(HttpClient client) {
                this.client = client;
            }

            /** Downloads to a temp file; close() and delete() appear here only as prose. */
            byte[] fetch(URI uri) throws IOException {
                Path tmp = Files.createTempFile("dl", ".bin");
                open++;
                try (InputStream in = uri.toURL().openStream()) {
                    Files.copy(in, tmp, StandardCopyOption.REPLACE_EXISTING);
                }
                byte[] data = Files.readAllBytes(tmp);
                Files.delete(tmp);
                open--;
                String msg = "removed " + tmp;
                System.out.println(msg);
                return data;
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        public class Cache {
            private final Map<String, byte[]> store = new LinkedHashMap<>();
            private final int limit;
            private long hits;

            Cache(int limit) {
                this.limit = limit;
            }

            void put(String key, byte[] value) {
                store.put(key, value);
                if (store.size() > limit) {
                    String eldest = store.keySet().iterator().next();
                    store.remove(eldest);
                }
            }

            void reset(Closeable backing, File spill) throws IOException {
                store.clear();
                backing.close();
                spill.delete();
                hits = 0;
                // store.remove(everything) was the old way
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# state_mutation: a statement that writes a new value into existing state (assignment, compound, ++, element store,
# collection mutator, write through a mutable cell). A declaration with an initializer is not a write.
# ---------------------------------------------------------------------------------------------------------------------
CASES["state_mutation"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void bump() {
            count = count + 1;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        3,
        r"""
        class Cart {
            private double total;
            private String owner;
            private int items;

            void add(double price, String who) {
                total += price;
                this.owner = who;
                items++;
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_element_store",
        2,
        r"""
        void fill(int[] buffer, int idx, int value) {
            buffer[idx] = value;
            buffer[idx + 1] = value * 2;
        }
        """,
    ),
    C(
        "p4",
        "P4_collection_mutators",
        3,
        r"""
        void record(List<String> names, Map<String, Integer> ages, String n) {
            names.add(n);
            ages.put(n, 30);
            names.set(0, "first");
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        2,
        r"""
        void swap(int a, int b) {
            lo = a; hi = b;
        }
        """,
    ),
    C(
        "p6",
        "P6_lambda_body",
        1,
        r"""
        void watch(Source src) {
            src.onValue(v -> {
                this.last = v;
            });
        }
        """,
    ),
    C(
        "p7",
        "P7_cell_write",
        2,
        r"""
        void publish(AtomicInteger counter, AtomicReference<String> ref) {
            counter.set(5);
            ref.set("ready");
        }
        """,
    ),
    C(
        "p8",
        "P8_compound_ops",
        3,
        r"""
        void scale(int n) {
            acc -= n;
            acc *= 2;
            mask |= 4;
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: is the update clause `i++` of a classic for header a statement-level write (counts 1)?
    C(
        "p9_oq",
        "P9_for_update",
        1,
        r"""
        void spin(int n) {
            for (int i = 0; i < n; i++) {
                System.out.println(i);
            }
        }
        """,
    ),
    # OWNER-QUESTION p10_oq: does StringBuilder.append (growing a builder in place) count as a collection-mutator write?
    C(
        "p10_oq",
        "P10_builder_append",
        1,
        r"""
        String join(StringBuilder sb, String piece) {
            sb.append(piece);
            return sb.toString();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run() {
            // count = count + 1;
            int a = 1; // total += a;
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
             * this.name = "x";
             * items.add(1);
             * n++;
             */
            int a = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String show() {
            String a = "x = 5; total += 1; n++";
            String b = "list.add(item); map.put(k, v)";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_declaration_with_init",
        0,
        r"""
        void init() {
            int x = 5;
            final String name = "n";
            double[] ws = new double[4];
            List<String> xs = new ArrayList<>();
            long big = 1L << 3;
        }
        """,
    ),
    C(
        "f5",
        "F5_comparison",
        0,
        r"""
        boolean test(int a, int b) {
            if (a == b || a != 3) {
                return a <= b && b >= 2;
            }
            return a < b;
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work(List<String> xs) throws InterruptedException {
            System.out.println(xs.get(0));
            Thread.sleep(5);
            Objects.requireNonNull(xs);
            xs.size();
        }
        """,
    ),
    C(
        "f7",
        "F7_type_declarations",
        0,
        r"""
        class Holder {
            private volatile int held;
            private AtomicInteger counter;
            private final Map<String, Integer> index;
            int read() {
                return this.held + counter.get();
            }
        }
        """,
    ),
    C(
        "f8",
        "F8_javadoc_textblock",
        0,
        r'''
        /**
         * Sets {@code x = 5} and calls list.add(x); then n++.
         */
        String doc() {
            return """
                x = 5;
                total += 1;
                """;
        }
        ''',
    ),
    C(
        "f9",
        "F9_shadowing",
        0,
        r"""
        int shadow() {
            int add = 1;
            int put = add + 1;
            int set = put * 2;
            return set;
        }
        """,
    ),
    C(
        "f10",
        "F10_line_splice",
        0,
        r"""
        String query() {
            return "x = 5; " +
                "total += 1; " +
                "list.add(y)";
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        public class Stats {
            private long sum;
            private long count;
            private double mean;
            private final List<Long> seen = new ArrayList<>();

            void accept(long sample) {
                // sum += sample would be wrong for overflow checks elsewhere
                long scaled = sample * 1000;
                String tag = "count = " + count;
                sum += scaled;
                count++;
                seen.add(scaled);
                if (count > 0) {
                    mean = (double) sum / count;
                }
                System.out.println(tag);
            }

            double mean() {
                return mean;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        public class Grid {
            private final int[][] cells = new int[8][8];
            private final int width = 8;
            private int live;

            void toggle(int x, int y) {
                int old = cells[y][x];
                /* cells[y][x] = 1 - old; -- the earlier version */
                cells[y][x] = 1 - old;
                if (old == 0) {
                    live++;
                } else {
                    live--;
                }
                boolean edge = x == 0 || x == width - 1;
                System.out.println(edge ? "edge" : "inner");
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        public class Registry {
            private final Map<String, Handler> handlers = new HashMap<>();
            private final Deque<String> log = new ArrayDeque<>();
            private Handler fallback;
            private int version;

            void install(String key, Handler h) {
                Handler prev = handlers.get(key);
                String note = "put " + key + " version = " + version;
                handlers.put(key, h);
                log.addLast(note);
                version += 1;
                if (prev == null && fallback == null) {
                    fallback = h;
                }
                // handlers.remove(key) intentionally not called
                boolean replaced = prev != null;
                System.out.println(replaced);
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# reflection_metaprogramming: a call that inspects or alters the program's structure at run time (java.lang.reflect,
# Class.forName, getClass, annotations lookup, proxies, method handles). Not a type name or a class-loader type.
# ---------------------------------------------------------------------------------------------------------------------
CASES["reflection_metaprogramming"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        Class<?> load(String name) throws ClassNotFoundException {
            return Class.forName(name);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        4,
        r"""
        Object call(Object target, String name) throws Exception {
            Class<?> type = target.getClass();
            Method m = type.getDeclaredMethod(name);
            m.setAccessible(true);
            return m.invoke(target);
        }
        """,
    ),
    C(
        "p3",
        "P3_field_access",
        4,
        r"""
        void poke(Object target) throws Exception {
            Field f = target.getClass().getDeclaredField("secret");
            f.setAccessible(true);
            f.set(target, "x");
        }
        """,
    ),
    C(
        "p4",
        "P4_proxy",
        1,
        r"""
        Runnable wrap(Runnable r, ClassLoader loader, InvocationHandler h) {
            return (Runnable) Proxy.newProxyInstance(
                    loader,
                    new Class<?>[] {Runnable.class},
                    h);
        }
        """,
    ),
    C(
        "p5",
        "P5_annotation_lookup",
        2,
        r"""
        String routeOf(Class<?> c) {
            Route r = c.getAnnotation(Route.class);
            Method[] all = c.getDeclaredMethods();
            return r == null ? "" : r.value() + all.length;
        }
        """,
    ),
    C(
        "p6",
        "P6_chained",
        3,
        r"""
        Object make(String cls) throws Exception {
            return Class.forName(cls).getDeclaredConstructor().newInstance();
        }
        """,
    ),
    C(
        "p7",
        "P7_method_handles",
        1,
        r"""
        MethodHandles.Lookup who() {
            return MethodHandles.lookup();
        }
        """,
    ),
    C(
        "p8",
        "P8_repeated_one_line",
        2,
        r"""
        void names(Object a, Object b) {
            String x = a.getClass().getName(); String y = b.getClass().getSimpleName();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run(Object o) {
            // Class.forName("x");
            int n = 1; // o.getClass().getDeclaredMethods()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void run(Object o) {
            /*
             * Method m = o.getClass().getMethod("go");
             * m.invoke(o);
             */
            int n = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String hint() {
            String a = "Class.forName(name).getDeclaredConstructor().newInstance()";
            String b = "m.setAccessible(true); m.invoke(o) // not a comment";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        class Names {
            String getClassName() { return "n"; }
            String myClassForName = "x";
            boolean classifier(int invokeCount) { return invokeCount > 0; }
            int reflections = 0;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        class Loaders {
            ClassLoader loader;
            URLClassLoader other;
            int size(List<String> names) {
                return names.size() + Objects.hash(names);
            }
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work(List<String> xs, Map<String, Integer> m) {
            xs.add("a");
            m.put("a", 1);
            System.out.println(xs.get(0));
            Objects.requireNonNull(m);
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_textblock",
        0,
        r'''
        /**
         * Uses {@link Class#forName(String)} and Method.invoke in the old version.
         */
        String doc() {
            return """
                Class.forName("x");
                field.setAccessible(true);
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        void shadow() {
            String forName = "x";
            int invoke = 3;
            boolean setAccessible = invoke > forName.length();
            System.out.println(setAccessible);
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        String cmd() {
            return "Class.forName(" +
                "x).getDeclaredMethod(" +
                "y).invoke(z)";
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class PluginLoader {
            private final Map<String, Plugin> plugins = new HashMap<>();
            private int loaded;

            Plugin load(String className) throws Exception {
                // Class.forName(className) is the slow path we avoid
                String label = "plugin " + className + " getDeclaredMethods";
                Class<?> type = Class.forName(className);
                Object instance = type.getDeclaredConstructor().newInstance();
                Plugin p = (Plugin) instance;
                plugins.put(label, p);
                loaded++;
                System.out.println(label);
                return p;
            }

            int count() {
                return loaded;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Dumper {
            private final StringBuilder out = new StringBuilder();

            String dump(Object o) throws IllegalAccessException {
                Class<?> c = o.getClass();
                /* c.getDeclaredMethods() was dumped too, once */
                for (Field f : c.getDeclaredFields()) {
                    out.append(f.getName());
                    out.append('=');
                    out.append(String.valueOf(f.getType()));
                    out.append(';');
                }
                String result = out.toString();
                return result;
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        public class Binder {
            private final Object target;

            Binder(Object target) {
                this.target = target;
            }

            void bindAll() throws Exception {
                Class<?> type = target.getClass();
                for (Method m : type.getMethods()) {
                    Subscribe s = m.getAnnotation(Subscribe.class);
                    if (s == null) {
                        continue;
                    }
                    m.invoke(target);
                }
                // invoke is only called for annotated methods
                String done = "bound via reflection.invoke";
                System.out.println(done);
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# generics: a type-parameter list on a declaration, or explicit type arguments on an instantiation.
# Comparison and shift operators are not generics; raw types are not.
# ---------------------------------------------------------------------------------------------------------------------
CASES["generics"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        class Box<T> {
            T value;
            T get() { return value; }
        }
        """,
    ),
    C(
        "p2",
        "P2_bounded",
        1,
        r"""
        interface Repo<K, V extends Number> {
            V find(K key);
            void store(K key, V value);
        }
        """,
    ),
    C(
        "p3",
        "P3_generic_method",
        1,
        r"""
        static <T extends Comparable> T max(T a, T b) {
            return a.compareTo(b) >= 0 ? a : b;
        }
        """,
    ),
    C(
        "p4",
        "P4_instantiation",
        2,
        r"""
        void build() {
            var names = new ArrayList<String>();
            var ages = new HashMap<String, Integer>();
            names.clear();
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        class Pair<A, B> {
            A first;
            B second;
            <R> R fold(R seed) {
                return seed;
            }
        }
        """,
    ),
    C(
        "p6",
        "P6_record_and_interface",
        2,
        r"""
        record Entry<K, V>(K key, V value) {}

        interface Fn<T, R> {
            R apply(T t);
        }
        """,
    ),
    C(
        "p7",
        "P7_multiline_list",
        1,
        r"""
        class Table<
                R extends Number,
                C extends Number,
                V> {
            V cell;
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: does the diamond `new ArrayList<>()` (empty type-argument list, inferred) count as a generic instantiation?
    C(
        "p8_oq",
        "P8_diamond",
        1,
        r"""
        void make() {
            var xs = new ArrayList<>();
            xs.clear();
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: does a parameterised type used in a declaration (List<String> names) count, or only declaring forms and `new`?
    C(
        "p9_oq",
        "P9_type_use",
        1,
        r"""
        int size(List<String> names) {
            return names.size();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void run() {
            // class Box<T> { }
            int n = 1; // new ArrayList<String>()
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
             * static <T> T id(T t) { return t; }
             * var m = new HashMap<String, Integer>();
             */
            int n = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String hint() {
            String a = "List<String> names = new ArrayList<String>();";
            String b = "class Box<T> {} // not a comment";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_comparison_operators",
        0,
        r"""
        boolean test(int a, int b, int c, int d) {
            if (a < b && c > d) {
                return (a << 2) > (b >> 1);
            }
            int e = a >>> 1;
            return a < b || e > c;
        }
        """,
    ),
    C(
        "f5",
        "F5_raw_types",
        0,
        r"""
        void legacy() {
            List raw = new ArrayList();
            Map m = new HashMap();
            raw.clear();
            m.clear();
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void work(int n) throws InterruptedException {
            Thread.sleep(5);
            System.out.println(n);
            assert n > 0;
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_textblock",
        0,
        r'''
        /**
         * A box of {@code T}; see Box<T> and List<String>.
         */
        String doc() {
            return """
                class Box<T> { }
                new ArrayList<String>();
                """;
        }
        ''',
    ),
    C(
        "f8",
        "F8_identifier",
        0,
        r"""
        class Names {
            int T = 3;
            int List = 4;
            int boxes(int Box) {
                return T + List + Box;
            }
        }
        """,
    ),
    C(
        "f9",
        "F9_line_splice",
        0,
        r"""
        String decl() {
            return "class Pair<A, B> " +
                "{ <R> R fold(R r) }; " +
                "new HashMap<String, Integer>()";
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        public class Cache<K, V> {
            private final Object[] keys;
            private final Object[] vals;
            private int size;

            Cache(int cap) {
                this.keys = new Object[cap];
                this.vals = new Object[cap];
            }

            // class Cache<K, V> was a Map wrapper before
            static <T> T firstNonNull(T a, T b) {
                return a != null ? a : b;
            }

            int load(int a, int b) {
                var seen = new HashSet<Integer>();
                seen.add(a);
                String note = "Map<String, Integer>";
                if (a < b && b > size) {
                    size = b;
                }
                System.out.println(note);
                return size;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        public class Pipeline {
            private int stages;

            interface Stage<I, O> {
                O run(I in);
            }

            int count(int a, int b) {
                /* Stage<String, Integer> s = null; -- removed */
                int total = 0;
                for (int i = a; i < b; i = i + 1) {
                    total = total + i;
                }
                var out = new LinkedList<Integer>();
                out.clear();
                stages = total >> 1;
                return stages > 10 ? stages : total;
            }
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        public class Registry {
            private final Object[] slots = new Object[8];
            private int used;

            static class Node<E> {
                E item;
            }

            <T extends Number> double sum(T a, T b) {
                return a.doubleValue() + b.doubleValue();
            }

            Object last() {
                Object found = null;
                int i = 0;
                while (i < used) {
                    found = slots[i];
                    i = i + 1;
                }
                // used > 0 is checked by the caller
                return found;
            }

            int size() {
                var keep = new TreeMap<String, Integer>();
                keep.clear();
                return used;
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# concurrency: a site that starts, schedules, awaits or hands off work to run concurrently with its caller.
# ---------------------------------------------------------------------------------------------------------------------
CASES["concurrency"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void go(ExecutorService pool, Runnable r) {
            pool.submit(r);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        List<String> loadAll(ExecutorService pool, List<String> names) {
            List<String> out = new ArrayList<>();
            for (String name : names) {
                if (name == null) {
                    continue;
                }
                out.add(name.trim());
            }
            pool.submit(() -> audit(out));
            CompletableFuture<Integer> size = CompletableFuture.supplyAsync(() -> out.size(), pool);
            out.add("count");
            return out;
        }
        """,
    ),
    C(
        "p3",
        "P3_scheduled",
        1,
        r"""
        void startHeartbeat(ScheduledExecutorService scheduler, Runnable beat) {
            scheduler.scheduleAtFixedRate(beat, 0, 5, TimeUnit.SECONDS);
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        1,
        r"""
        void fanOut(ExecutorService pool, List<Integer> items) {
            items.forEach(i -> pool.execute(() -> handle(i)));
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        void two(Executor ex, Runnable a, Runnable b) {
            ex.execute(a); ex.execute(b);
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified",
        1,
        r"""
        void warm(Runnable r) {
            java.util.concurrent.CompletableFuture.runAsync(r);
        }
        """,
    ),
    C(
        "p7",
        "P7_invoke_all",
        1,
        r"""
        List<Future<String>> runBatch(ExecutorService pool, List<Callable<String>> jobs) throws InterruptedException {
            return this.pool.invokeAll(jobs);
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: `new Thread(r).start()` -- is the constructor plus start() one site or two (k=1 guessed)?
    C(
        "p8_oq",
        "P8_thread_start",
        1,
        r"""
        void spawn(Runnable r) {
            new Thread(r).start();
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: does awaiting a result (`future.get()`) count as a concurrency site (k=1 guessed)?
    C(
        "p9_oq",
        "P9_await_get",
        1,
        r"""
        String await(Future<String> future) throws Exception {
            String v = future.get();
            return v;
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void idle(int n) {
            // pool.submit(task);
            int x = n + 1; // CompletableFuture.runAsync(() -> work());
            System.out.println(x);
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void idle2(int n) {
            /*
             * Used to be:
             *   executor.execute(job);
             *   scheduler.schedule(job, 5, TimeUnit.SECONDS);
             */
            int y = n * 2;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "pool.submit(task) and CompletableFuture.runAsync(r)";
            String b = "say \"executor.execute(r)\" // not a comment";
            return a + b; // done
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int tally(int[] values) {
            int submitted = 0;
            boolean asyncMode = false;
            int resubmitCount = 0;
            int threadCount = values.length;
            for (int v : values) {
                submitted += v;
            }
            return submitted + resubmitCount + threadCount;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void sync(Runnable worker, Callable<String> task) throws Exception {
            worker.run();
            String s = task.call();
            Runnable later = () -> work(s);
            later.toString();
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void guarded(Object lock, ReentrantLock rl) throws InterruptedException {
            synchronized (lock) {
                counter++;
            }
            rl.lock();
            Thread.sleep(10);
            rl.unlock();
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_or_textblock",
        0,
        r'''
        /**
         * Hands the work to {@code executor.submit(task)} in older versions.
         * See {@link CompletableFuture#runAsync(Runnable)}.
         */
        String doc() {
            String t = """
                pool.submit(job);
                new Thread(r).start();
                """;
            return t;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Job {
            void execute() {
                total++;
            }
            int total;
        }
        void runLocal(Job job) {
            job.execute();
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        Report build(ExecutorService pool, ScheduledExecutorService timer, List<Order> orders) {
            // pool.submit(old);  (kept for history)
            Report report = new Report();
            int submitted = 0;
            for (Order o : orders) {
                if (o.isEmpty()) {
                    continue;
                }
                report.add(o.total());
                submitted++;
            }
            pool.submit(() -> report.flush("orders"));
            CompletableFuture<Integer> count = CompletableFuture.supplyAsync(() -> orders.size(), pool);
            timer.schedule(() -> report.expire(), 30, TimeUnit.SECONDS);
            String note = "pool.execute(x)";
            report.setNote(note + submitted);
            return report;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        int crawl(Executor ex, Map<String, String> pages) {
            int fetched = 0;
            /* ex.execute(fake); */
            for (Map.Entry<String, String> e : pages.entrySet()) {
                String url = e.getKey();
                if (url.startsWith("http")) {
                    ex.execute(() -> fetch(url));
                    fetched++;
                } else {
                    fetched += parseLocal(e.getValue());
                }
            }
            Worker w = new Worker();
            w.run();
            ex.execute(() -> finish(fetched)); ex.execute(() -> cleanup());
            return fetched;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        1,
        r"""
        void process(Queue<String> queue, ExecutorService pool, Object lock) throws InterruptedException {
            String item;
            int handled = 0;
            while ((item = queue.poll()) != null) {
                synchronized (lock) {
                    handled++;
                }
                if (item.isEmpty()) {
                    continue;
                }
                transform(item);
                Thread.sleep(5);
            }
            // CompletableFuture.runAsync(this::flush);
            log("done " + handled);
            pool.submit(this::flush);
            int threadCount = handled;
            log("pool.submit(x) " + threadCount);
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# sync_locks: acquires, releases or wraps a mutual-exclusion or atomic-ordering primitive.
# ---------------------------------------------------------------------------------------------------------------------
CASES["sync_locks"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void bump(Object lock) {
            synchronized (lock) {
                counter++;
            }
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        int take(ReentrantLock lock, Deque<Integer> stack) {
            int result = -1;
            lock.lock();
            try {
                if (!stack.isEmpty()) {
                    result = stack.pop();
                }
            } finally {
                lock.unlock();
            }
            return result;
        }
        """,
    ),
    C(
        "p3",
        "P3_semaphore",
        2,
        r"""
        void limited(Semaphore sem, Runnable r) throws InterruptedException {
            sem.acquire();
            r.run();
            sem.release();
        }
        """,
    ),
    C(
        "p4",
        "P4_atomic_op",
        1,
        r"""
        int next(AtomicInteger seq) {
            return seq.incrementAndGet();
        }
        """,
    ),
    C(
        "p5",
        "P5_synchronized_method",
        1,
        r"""
        synchronized void add(int v) {
            total += v;
        }
        """,
    ),
    C(
        "p6",
        "P6_repeated",
        2,
        r"""
        boolean swap(AtomicBoolean flag) {
            return flag.compareAndSet(false, true) && flag.compareAndSet(true, false);
        }
        """,
    ),
    C(
        "p7",
        "P7_qualified_rw",
        2,
        r"""
        void readThenWrite(ReentrantReadWriteLock rw) {
            rw.readLock().lock();
            rw.readLock().unlock();
        }
        """,
    ),
    C(
        "p8",
        "P8_trylock",
        1,
        r"""
        boolean attempt(Lock lock) {
            return lock.tryLock();
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: is constructing a lock/atomic (`new ReentrantLock()`) a site, or only acquire/release/operations (k=1 guessed)?
    C(
        "p9_oq",
        "P9_construct_lock",
        1,
        r"""
        ReentrantLock make() {
            return new ReentrantLock();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void quiet() {
            // synchronized (this) { }
            int z = 0; // lock.lock(); counter.incrementAndGet();
            z++;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void quiet2() {
            /*
             * semaphore.acquire();
             * lock.unlock();
             * synchronized (this) {}
             */
            int z = 1;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String msg() {
            String a = "synchronized (lock) { lock.lock(); }";
            String b = "escaped \" quote then // sem.acquire()";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            int unlocked = 1;
            boolean lockedOut = false;
            int mutexCount = 2;
            String semaphoreName = "s";
            int blockedThreads = 3;
            return unlocked + mutexCount + blockedThreads;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void plain(Map<String, Integer> m, List<Integer> xs) {
            m.put("a", 1);
            xs.add(2);
            int total = 0;
            for (int x : xs) {
                total += x;
            }
            m.put("t", total);
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void other(ExecutorService pool, Runnable r) throws InterruptedException {
            pool.submit(r);
            new Thread(r).start();
            Thread.sleep(100);
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_or_textblock",
        0,
        r'''
        /**
         * Callers must hold {@code lock.lock()} first; see {@code synchronized}.
         */
        String doc() {
            String t = """
                synchronized (this) {
                    sem.acquire();
                }
                """;
            return t;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Door {
            boolean locked;
            void lock() {
                locked = true;
            }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        class Counter {
            private final ReentrantLock lock = null;
            private int value;
            // synchronized (this) is not used here
            int incrementAndRead() {
                int unlocked = 0;
                lock.lock();
                try {
                    value++;
                    unlocked = value;
                } finally {
                    lock.unlock();
                }
                String note = "lock.lock() done";
                log(note);
                return unlocked;
            }
            synchronized int peek() {
                return value;
            }
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        int drain(AtomicInteger pending, List<String> out, Object guard) {
            int n = 0;
            /* pending.incrementAndGet(); */
            for (int i = 0; i < 10; i++) {
                if (i % 2 == 0) {
                    out.add("even");
                    n++;
                }
            }
            int before = pending.getAndIncrement();
            synchronized (guard) {
                out.add("done");
            }
            String s = "synchronized (guard)";
            out.add(s);
            return before + n;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        void pump(Semaphore permits, BlockingQueue<String> q, ExecutorService pool) throws InterruptedException {
            int sent = 0;
            while (sent < 3) {
                String item = q.take();
                if (item.isEmpty()) {
                    continue;
                }
                permits.acquire();
                pool.submit(() -> send(item));
                sent++;
            }
            // permits.release() happens in send
            permits.release();
            Thread.sleep(1);
            log("sent " + sent);
            int mutexCount = sent;
            log("mutex " + mutexCount);
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# events: publishes into or wires up an event or message channel (emit/dispatch call, broker or bus client construction).
# ---------------------------------------------------------------------------------------------------------------------
CASES["events"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void announce(ApplicationEventPublisher publisher, OrderPlaced e) {
            publisher.publishEvent(e);
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        void place(Order order, ApplicationEventPublisher publisher, EventBus bus) {
            if (order.getLines().isEmpty()) {
                throw new IllegalArgumentException("empty");
            }
            order.setStatus("PLACED");
            repository.save(order);
            publisher.publishEvent(new OrderPlaced(order.getId()));
            auditTrail.append(order.getId());
            bus.post(new OrderAudit(order.getId()));
            metrics.touch();
        }
        """,
    ),
    C(
        "p3",
        "P3_message_template",
        1,
        r"""
        void notifyQueue(RabbitTemplate rabbitTemplate, String payload) {
            rabbitTemplate.convertAndSend("orders", "created", payload);
        }
        """,
    ),
    C(
        "p4",
        "P4_broker_client",
        1,
        r"""
        Producer<String, String> connect(Properties props) {
            return new KafkaProducer<>(props);
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        void both(EventBus bus, Evt a, Evt b) {
            bus.post(a); bus.post(b);
        }
        """,
    ),
    C(
        "p6",
        "P6_layout",
        1,
        r"""
        void each(EventBus bus, List<Evt> events) {
            events.forEach(e -> bus.post(e));
        }
        """,
    ),
    C(
        "p7",
        "P7_qualified",
        1,
        r"""
        void viaField(Evt e) {
            this.context.publishEvent(e);
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: does `producer.send(new ProducerRecord<>(...))` count once (the send), or also the record construction (k=1 guessed)?
    C(
        "p8_oq",
        "P8_producer_send",
        1,
        r"""
        void emit(Producer<String, String> producer, String v) {
            producer.send(new ProducerRecord<>("topic", v));
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void quiet(int n) {
            // publisher.publishEvent(e);
            int x = n; // bus.post(new Evt());
            x++;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void quiet2(int n) {
            /*
             * rabbitTemplate.convertAndSend("q", msg);
             * new KafkaProducer<>(props);
             */
            int y = n;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "publisher.publishEvent(e); bus.post(x);";
            String b = "an \"escaped\" // eventBus.post(e)";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names(List<String> posts) {
            int postal = 1;
            int publishedCount = 2;
            String eventName = "x";
            int dispatcherId = 3;
            return postal + publishedCount + dispatcherId + posts.size();
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void plain(List<String> xs, Map<String, String> m) {
            xs.add("a");
            m.put("k", "v");
            Event e = new Event("x");
            e.toString();
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void wire(JButton button, EventBus bus, ExecutorService pool) {
            button.addActionListener(ev -> refresh());
            bus.register(this);
            pool.submit(() -> refresh());
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_or_textblock",
        0,
        r'''
        /**
         * Publishes via {@code publisher.publishEvent(e)} in the service layer.
         */
        String doc() {
            String t = """
                bus.post(event);
                rabbitTemplate.convertAndSend("q", m);
                """;
            return t;
        }
        ''',
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        class Mailbox {
            List<String> items = new ArrayList<>();
            void post(String s) {
                items.add(s);
            }
        }
        void use(Mailbox box) {
            box.items.size();
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        void checkout(Cart cart, ApplicationEventPublisher publisher, EventBus bus) {
            // publisher.publishEvent(draft);
            double total = 0;
            for (Item it : cart.items()) {
                if (it.quantity() <= 0) {
                    continue;
                }
                total += it.price() * it.quantity();
            }
            cart.setTotal(total);
            repository.save(cart);
            publisher.publishEvent(new CartClosed(cart.id(), total));
            String label = "bus.post(CartClosed)";
            audit.record(label);
            bus.post(new CartAudit(cart.id()));
            int postedCount = 1;
            audit.count(postedCount);
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        void sync(KafkaTemplate<String, String> kt, List<String> rows) {
            int sent = 0;
            /* rabbitTemplate.convertAndSend("x", row); */
            for (String row : rows) {
                if (row == null || row.isEmpty()) {
                    continue;
                }
                sent++;
            }
            kt.send("rows", String.valueOf(sent));
            button.addActionListener(e -> log("hit"));
            log("done");
            int publishers = sent;
            log("publishers " + publishers);
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        Producer<String, String> boot(Properties props, EventBus bus, Registry reg) {
            props.put("acks", "all");
            Producer<String, String> p = new KafkaProducer<>(props);
            reg.add(p);
            if (reg.size() > 5) {
                reg.trim();
            }
            // bus.post(oldEvent);
            bus.post(new Started());
            for (int i = 0; i < 2; i++) {
                reg.touch(i);
            }
            bus.post(new Ready(reg.size()));
            String s = "new KafkaProducer<>(props)";
            reg.label(s);
            return p;
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# listeners: a registration to receive from an external broadcast (listener, subscription or handler-binding call).
# ---------------------------------------------------------------------------------------------------------------------
CASES["listeners"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        void wire(JButton button) {
            button.addActionListener(e -> refresh());
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        void init(JFrame frame, JButton ok, JTextField name) {
            frame.setTitle("Editor");
            frame.setLayout(new BorderLayout());
            frame.add(ok, BorderLayout.SOUTH);
            frame.add(name, BorderLayout.NORTH);
            ok.addActionListener(e -> save(name.getText()));
            name.addKeyListener(new KeyAdapter() {
                public void keyReleased(KeyEvent e) {
                    validate(name.getText());
                }
            });
            frame.pack();
        }
        """,
    ),
    C(
        "p3",
        "P3_bus_register",
        1,
        r"""
        void join(EventBus bus) {
            bus.register(this);
        }
        """,
    ),
    C(
        "p4",
        "P4_property_change",
        1,
        r"""
        void watch(Model model, PropertyChangeListener l) {
            model.addPropertyChangeListener(l);
        }
        """,
    ),
    C(
        "p5",
        "P5_subscribe",
        1,
        r"""
        Disposable follow(Flux<String> source) {
            return source.subscribe(s -> handle(s));
        }
        """,
    ),
    C(
        "p6",
        "P6_repeated",
        2,
        r"""
        void both(Component c, MouseListener m, KeyListener k) {
            c.addMouseListener(m); c.addKeyListener(k);
        }
        """,
    ),
    C(
        "p7",
        "P7_qualified",
        1,
        r"""
        void hook() {
            this.panel.getButton().addActionListener(this::onClick);
        }
        """,
    ),
    # OWNER-QUESTION p8_oq: is a `@EventListener` annotation a handler-binding "call" site (k=1 guessed)?
    C(
        "p8_oq",
        "P8_annotation_binding",
        1,
        r"""
        @EventListener
        void onOrder(OrderPlaced e) {
            handle(e);
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void quiet(int n) {
            // button.addActionListener(l);
            int x = n; // bus.register(this);
            x++;
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void quiet2(int n) {
            /*
             * source.subscribe(handler);
             * c.addMouseListener(m);
             */
            int y = n;
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "button.addActionListener(l); bus.register(this);";
            String b = "say \"x.subscribe(y)\" // end";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        int names() {
            int listenerCount = 1;
            boolean subscribed = true;
            String registerName = "r";
            int subscriberId = 4;
            return listenerCount + subscriberId;
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        void teardown(JButton button, ActionListener l) {
            button.removeActionListener(l);
            ActionListener[] all = button.getActionListeners();
            log("left " + all.length);
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        void send(EventBus bus, ApplicationEventPublisher pub, ExecutorService pool) {
            bus.post(new Evt());
            pub.publishEvent(new Evt());
            pool.submit(() -> work());
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_or_textblock",
        0,
        r'''
        /**
         * Call {@code button.addActionListener(l)} before showing the frame.
         */
        String doc() {
            String t = """
                bus.register(this);
                source.subscribe(h);
                """;
            return t;
        }
        ''',
    ),
    C(
        "f8",
        "F8_declaration_only",
        0,
        r"""
        class SaveListener implements ActionListener {
            public void actionPerformed(ActionEvent e) {
                save();
            }
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        void build(JFrame frame, JButton ok, JButton cancel, JTextField name) {
            // ok.addActionListener(old);
            frame.setLayout(new FlowLayout());
            for (Component c : List.of(ok, cancel, name)) {
                frame.add(c);
            }
            if (name.getText().isEmpty()) {
                name.setText("untitled");
            }
            ok.addActionListener(e -> save(name.getText()));
            cancel.removeActionListener(null);
            cancel.addActionListener(e -> frame.dispose());
            String hint = "name.addKeyListener(k)";
            name.setToolTipText(hint);
            int listenerCount = 2;
            frame.setName("frame" + listenerCount);
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        void start(EventBus bus, ApplicationEventPublisher pub, Config cfg) {
            int attempts = 0;
            /* bus.register(legacy); */
            while (attempts < 3 && !cfg.ready()) {
                cfg.reload();
                attempts++;
            }
            pub.publishEvent(new Started(attempts));
            bus.post(new Ready());
            bus.register(this);
            log("registered");
            if (cfg.verbose()) {
                log("attempts " + attempts);
            }
            String s = "bus.register(that)";
            log(s);
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        void attach(Flux<String> flux, Model model, Component c, PropertyChangeListener pcl, MouseListener ml) {
            int events = 0;
            flux.subscribe(s -> log(s));
            events++;
            // model.addPropertyChangeListener(skipped);
            if (events > 0) {
                model.addPropertyChangeListener(pcl);
                events++;
            }
            c.addMouseListener(ml);
            if (events > 2) {
                log("all attached");
            } else {
                log("partial");
            }
            String subscribedTo = "flux.subscribe(x)";
            log(subscribedTo + events);
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# explicit_casts: a site that converts a value's type explicitly -- a cast expression, a conversion call or a cast keyword.
# ---------------------------------------------------------------------------------------------------------------------
CASES["explicit_casts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        int trunc(double d) {
            return (int) d;
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        String describe(Map<String, Object> props, double ratio) {
            Object raw = props.get("name");
            if (raw == null) {
                return "none";
            }
            String name = (String) raw;
            int pct = (int) (ratio * 100);
            StringBuilder sb = new StringBuilder();
            sb.append(name);
            sb.append(':');
            sb.append(pct);
            return sb.toString();
        }
        """,
    ),
    C(
        "p3",
        "P3_narrowing",
        1,
        r"""
        byte low(int v) {
            return (byte) (v >> 8);
        }
        """,
    ),
    C(
        "p4",
        "P4_repeated",
        2,
        r"""
        long mul(int a, int b) {
            return (long) a * (long) b;
        }
        """,
    ),
    C(
        "p5",
        "P5_cast_then_call",
        1,
        r"""
        void greet(Object o) {
            ((Person) o).sayHello();
        }
        """,
    ),
    C(
        "p6",
        "P6_generic_cast",
        1,
        r"""
        Map<String, Object> asMap(Object raw) {
            return (Map<String, Object>) raw;
        }
        """,
    ),
    C(
        "p7",
        "P7_array_cast",
        1,
        r"""
        int[] ints(Object o) {
            return (int[]) o;
        }
        """,
    ),
    C(
        "p8",
        "P8_intersection_cast",
        1,
        r"""
        Runnable job() {
            return (Runnable & Serializable) () -> work();
        }
        """,
    ),
    # OWNER-QUESTION p9_oq: do conversion calls such as `Integer.parseInt(s)` / `String.valueOf(x)` count as cast sites (k=2 guessed)?
    C(
        "p9_oq",
        "P9_conversion_call",
        2,
        r"""
        int conv(String s, long n) {
            int a = Integer.parseInt(s);
            String t = String.valueOf(n);
            return a + t.length();
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        void quiet(Object o) {
            // int n = (int) o;
            Object p = o; // (String) p
            p.hashCode();
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        void quiet2(Object o) {
            /*
             * long m = (long) o;
             * var s = (String) o;
             */
            o.hashCode();
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        String help() {
            String a = "int n = (int) value;";
            String b = "say \"(String) x\" // end";
            return a + b;
        }
        """,
    ),
    C(
        "f4",
        "F4_parenthesised_name",
        0,
        r"""
        int sum(int a, int b) {
            int c = (a) + b;
            int d = (a) - b;
            int e = (c) * (d);
            return (e);
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        boolean check(Object o) {
            if (o instanceof String s) {
                return s.isEmpty();
            }
            BiFunction<Integer, Integer, Integer> f = (x, y) -> x + y;
            return f.apply(1, 2) > 0;
        }
        """,
    ),
    C(
        "f6",
        "F6_declaration_params",
        0,
        r"""
        void store(int count, String label, double[] weights) {
            for (int i = 0; i < count; i++) {
                weights[i] = 1.0;
            }
            log(label);
        }
        """,
    ),
    C(
        "f7",
        "F7_javadoc_or_textblock",
        0,
        r'''
        /**
         * Callers do {@code (int) value} themselves.
         */
        String doc() {
            String t = """
                int n = (int) d;
                Foo f = (Foo) o;
                """;
            return t;
        }
        ''',
    ),
    C(
        "f8",
        "F8_widening_and_calls",
        0,
        r"""
        double widen(int i) {
            double d = i;
            long l = i;
            return compute(d) + helper(l);
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        Summary summarize(List<Object> rows, double scale) {
            // int ignored = (int) rows.size();
            Summary s = new Summary();
            int count = 0;
            for (Object row : rows) {
                if (row == null) {
                    continue;
                }
                Record r = (Record) row;
                s.add(r.value());
                count++;
            }
            int scaled = (int) (count * scale);
            s.setScaled(scaled);
            long big = (long) count * 1000L;
            s.setBig(big);
            String label = "(int) count";
            s.setLabel(label);
            return s;
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        byte[] pack(int id, long stamp, String name) {
            /* (byte) id was wrong here */
            byte[] out = new byte[12 + name.length()];
            out[0] = (byte) id;
            for (int i = 0; i < 8; i++) {
                out[1 + i] = (byte) (stamp >>> (8 * i));
            }
            for (int i = 0; i < name.length(); i++) {
                out[9 + i] = (byte) name.charAt(i);
            }
            int total = (out.length);
            if (total > 1024) {
                throw new IllegalStateException("too big");
            }
            return out;
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        1,
        r"""
        void handle(Object msg, List<String> log) {
            if (msg instanceof Number n) {
                log.add("number " + n.intValue());
                return;
            }
            // String s = (String) msg;
            int length = 0;
            if (msg != null) {
                length = msg.toString().length();
            }
            log.add("len " + length);
            Handler h = (Handler) registry.lookup(msg.getClass());
            h.run((length), 1);
            log.add("done");
            String text = "(Handler) registry";
            log.add(text);
        }
        """,
    ),
]

ADDED.setdefault("state_mutation", []).append(
    C(
        "a1",
        "A_ctor_field_init",
        0,
        r"""
        class Point {
            private final int x;
            private final int y;
            Point(int x, int y) {
                this.x = x;
                this.y = y;
            }
        }
        """,
    )
)

# no cases added after the run for the D families

ADDED.setdefault("safety", []).append(
    C(
        "r1",
        "R_multi_catch",
        2,
        r"""
void load() {
    try {
        read();
    } catch (IOException | IllegalStateException e) {
        recover();
    }
}
""",
    )
)
ADDED.setdefault("cleanup", []).append(
    C(
        "r1",
        "R_deleteIfExists_remove2",
        2,
        r"""
void drop(Path p, Map<String, Integer> m) throws IOException {
    Files.deleteIfExists(p);
    m.remove("k", 1);
}
""",
    )
)
ADDED.setdefault("state_mutation", []).append(
    C(
        "r1",
        "R_annotation_element_fakeout",
        0,
        r"""
@SuppressWarnings(value = "unchecked")
@Size(min = 1, max = 5)
String name() {
    return null;
}
@Retention(retention = RUNTIME)
int size() {
    return 0;
}
""",
    )
)
ADDED.setdefault("reflection_metaprogramming", []).append(
    C(
        "r1",
        "R_array_reflect",
        2,
        r"""
Object grow(int n, Object arr) {
    Object o = Array.newInstance(String.class, n);
    int len = Array.getLength(arr);
    return o;
}
""",
    )
)
ADDED.setdefault("generics", []).append(
    C(
        "r1",
        "R_explicit_type_witness",
        2,
        r"""
void f() {
    List<String> a = Collections.<String>emptyList();
}
""",
    )
)
ADDED.setdefault("concurrency", []).append(
    C(
        "r1",
        "R_completable_async",
        2,
        r"""
void go() {
    CompletableFuture.runAsync(this::tick);
    CompletableFuture.supplyAsync(() -> 1);
}
""",
    )
)
ADDED.setdefault("sync_locks", []).append(
    C(
        "r1",
        "R_lock_interruptibly",
        2,
        r"""
void work(ReentrantLock lock) throws InterruptedException {
    lock.lockInterruptibly();
    lock.unlock();
}
""",
    )
)
ADDED.setdefault("events", []).append(
    C(
        "r1",
        "R_dispatch_event",
        1,
        r"""
void fire(Component button, AWTEvent ev) {
    button.dispatchEvent(ev);
}
""",
    )
)
ADDED.setdefault("listeners", []).append(
    C(
        "r1",
        "R_unregister_fakeout",
        0,
        r"""
void stop(Bus bus, Button b, Observable o, ActionListener l) {
    bus.unregister(this);
    b.removeActionListener(l);
    o.deleteObserver(null);
}
""",
    )
)
ADDED.setdefault("explicit_casts", []).append(
    C(
        "r1",
        "R_chained_and_paren_cast",
        3,
        r"""
void f(Object x, char ch) {
    int v = (int) (long) x;
    char c = (char) (ch + 1);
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
