# ruff: noqa: S101, ARG001
"""SOP-004 HOLDOUT case set for java (the families without a parser oracle), `docs/agents/planted-holdout-java.md`.

A brand-new, independent blind set written from the family contracts (`gitgalaxy/standards/signal_contracts.py`, `STREAM_CONTRACT`)
and the Java language specification, WITHOUT having seen the first planted set (tests/planted/test_planted_java*.py), its issues or its
fixes. Same module shape as the runner expects: `LANGUAGE`, `CASES`, `ADDED`, `XFAIL`.

Every snippet is real Java wrapped in a class (or interface) and parses with tree-sitter java (`tests/tools/family_oracle_ts.get_parser("java")`,
`root_node.has_error` False; `test_snippets_parse`). Comment forms are Java's own (`//`, `/* */`, `/** */`); strings are `"..."`, text blocks
and char literals. Owner rulings applied: a ternary counts once; every loop form is a branch; `else if` counts two (construct + arm);
`do ... while` counts once at `do`; `args` is the function-level arity.

Run: PYTHONPATH=<ts124>:<worktree> python tests/tools/family_planted_runner.py --cases tests/planted_holdout/test_holdout_java_holes.py ...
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
    ("concurrency", "a4"): "https://github.com/squid-protocol/gitgalaxy/issues/9945",
    ("concurrency", "a5"): "https://github.com/squid-protocol/gitgalaxy/issues/9945",
    ("concurrency", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9945",
    (
        "concurrency",
        "a7",
    ): "owner-question: does awaiting a result (CompletableFuture.join / Future.get) count as a concurrency site? (already open in the first set)",
    ("events", "a3"): "https://github.com/squid-protocol/gitgalaxy/issues/9946",
    ("events", "m1"): "https://github.com/squid-protocol/gitgalaxy/issues/9946",
    ("events", "a6"): "https://github.com/squid-protocol/gitgalaxy/issues/9947",
    ("events", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9947",
    ("events", "r_events"): "https://github.com/squid-protocol/gitgalaxy/issues/9947",
    (
        "events",
        "a4",
    ): "owner-question: does producer.send(new ProducerRecord(...)) count once or also the record construction? (already open in the first set)",
    (
        "events",
        "m2",
    ): "owner-question: does producer.send(new ProducerRecord(...)) count once or also the record construction? (already open in the first set)",
    (
        "generics",
        "m1",
    ): "owner-question: a generic method declaration whose parameter has a parameterised type (<K, V> K f(Map<K, V> m)): one site or two?",
    ("listeners", "a5"): "https://github.com/squid-protocol/gitgalaxy/issues/9948",
    ("listeners", "a6"): "https://github.com/squid-protocol/gitgalaxy/issues/9948",
    ("listeners", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9948",
    ("reflection_metaprogramming", "m3"): "https://github.com/squid-protocol/gitgalaxy/issues/9949",
    ("safety", "a8"): "https://github.com/squid-protocol/gitgalaxy/issues/9950",
    ("safety", "a9"): "https://github.com/squid-protocol/gitgalaxy/issues/9950",
    ("safety", "m2"): "https://github.com/squid-protocol/gitgalaxy/issues/9950",
    ("safety", "r_safety"): "https://github.com/squid-protocol/gitgalaxy/issues/9950",
    (
        "explicit_casts",
        "a5",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
    (
        "explicit_casts",
        "a6",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
    (
        "explicit_casts",
        "a10",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
    (
        "explicit_casts",
        "m1",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
    (
        "explicit_casts",
        "m2",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
    (
        "explicit_casts",
        "m3",
    ): "owner-question: do conversion calls (Integer.parseInt, String.valueOf, Double.parseDouble) count as cast sites? (already open in the first set: explicit_casts conversion-call owner question)",
}

# ---------------------------------------------------------------------------------------------- cleanup
CASES["cleanup"] = [
    (
        "a1",
        "P1_minimal_close",
        1,
        w(r"""
        void f(Closeable c) throws IOException { c.close(); }
    """),
    ),
    (
        "a2",
        "P3_finally_region",
        1,
        w(r"""
        void f() {
            try {
                run();
            } finally {
                done();
            }
        }
    """),
    ),
    (
        "a3",
        "P3_try_with_resources",
        1,
        w(r"""
        void f() throws IOException {
            try (InputStream in = open()) {
                use(in);
            }
        }
    """),
    ),
    (
        "a4",
        "P3_map_remove",
        1,
        w(r"""
        void f(Map<String, String> m, String key) { m.remove(key); }
    """),
    ),
    (
        "a5",
        "P3_list_clear",
        1,
        w(r"""
        void f(List<String> xs) { xs.clear(); }
    """),
    ),
    (
        "a6",
        "P6_files_delete_if_exists",
        1,
        w(r"""
        void f(Path p) throws IOException { Files.deleteIfExists(p); }
    """),
    ),
    (
        "a7",
        "P3_file_delete",
        1,
        w(r"""
        boolean f(File file) { return file.delete(); }
    """),
    ),
    (
        "a8",
        "P3_executor_shutdown",
        1,
        w(r"""
        void f(ExecutorService ex) { ex.shutdown(); }
    """),
    ),
    (
        "a9",
        "P5_three_closes",
        3,
        w(r"""
        void f(Closeable a, Closeable b, Closeable c) throws IOException {
            a.close(); b.close();
            c.close();
        }
    """),
    ),
    (
        "a10",
        "P4_iterator_remove",
        1,
        w(r"""
        void f(Iterator<String> it) {
            if (it.hasNext()) {
                if (it.next().isEmpty()) {
                    it.remove();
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
        void f() {
            // c.close(); map.remove(k); list.clear();
            int a = 1; // Files.delete(p)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* try (var r = open()) { } finally { r.close(); } */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "c.close(); map.remove(k); file.delete()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f(Conn c) {
            boolean isClosed = c.closed();
            int closeTime = 5;
            int removedCount = 0;
            boolean cleanupDone = true;
            return closeTime + removedCount + (isClosed || cleanupDone ? 1 : 0);
        }
    """),
    ),
    (
        "f5",
        "F5_declarations_of_teardown",
        0,
        w(r"""
        static class Res implements AutoCloseable {
            @Override
            public void close() throws IOException { }
            void clear() { }
            void dispose() { }
        }
    """),
    ),
    (
        "f6",
        "F6_non_removing_container_calls",
        0,
        w(r"""
        void f(List<String> xs, Map<String, Integer> m) {
            xs.add("a");
            String s = xs.get(0);
            m.put(s, 1);
            boolean has = xs.contains("b");
            use(s.trim(), has);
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
                try (var r = open()) { r.close(); }
                files.delete(p);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_type_names_and_user_methods",
        0,
        w(r"""
        void f(AutoCloseable c, Handle h) {
            boolean e = closeEnough(1, 2);
            use(c, h, e);
        }
    """),
    ),
    (
        "m1",
        M,
        4,
        w(r"""
        static int sweep(Map<String, Session> sessions, long now, Path dir) throws IOException {
            int removed = 0;
            // sessions.clear() would drop the live ones too
            Iterator<Map.Entry<String, Session>> it = sessions.entrySet().iterator();
            while (it.hasNext()) {
                Map.Entry<String, Session> e = it.next();
                if (e.getValue().expired(now)) {
                    e.getValue().close();
                    it.remove();
                    removed++;
                }
            }
            String note = "Files.delete(dir)";
            if (removed == 0) {
                return 0;
            }
            try (DirectoryStream<Path> ds = Files.newDirectoryStream(dir)) {
                for (Path p : ds) {
                    if (p.toString().endsWith(".tmp")) {
                        Files.delete(p);
                    }
                }
            }
            return removed + note.length();
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        void run(Supplier<Conn> pool, List<String> queue) throws Exception {
            Conn c = pool.get();
            boolean ok = false;
            try {
                for (String q : queue) {
                    c.exec(q);
                }
                ok = true;
            } catch (SQLException e) {
                log(e);
            } finally {
                c.close();
            }
            // queue.clear() happens in the caller
            String closeNote = "conn.close()";
            int closeTime = 0;
            if (ok) {
                queue.clear();
            }
            use(closeNote, closeTime);
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        static class Buf implements AutoCloseable {
            private final List<byte[]> chunks = new ArrayList<>();
            private int drained;

            void add(byte[] b) { chunks.add(b); }

            @Override
            public void close() { }

            int drain(Map<Integer, byte[]> out) {
                int n = 0;
                for (byte[] c : chunks) {
                    out.put(n++, c);
                }
                chunks.clear();
                out.remove(-1);
                drained += n;
                return n;
            }

            void reset() { chunks.clear(); }
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- concurrency
CASES["concurrency"] = [
    (
        "a1",
        "P1_submit",
        1,
        w(r"""
        Future<?> f(ExecutorService ex, Runnable r) { return ex.submit(r); }
    """),
    ),
    (
        "a2",
        "P3_completable_future_async",
        1,
        w(r"""
        CompletableFuture<Integer> f() { return CompletableFuture.supplyAsync(() -> 1); }
    """),
    ),
    (
        "a3",
        "P3_execute",
        1,
        w(r"""
        void f(Executor ex, Runnable r) { ex.execute(r); }
    """),
    ),
    (
        "a4",
        "P3_thread_start",
        1,
        w(r"""
        void f(Thread t) { t.start(); }
    """),
    ),
    (
        "a5",
        "P3_thread_constructor",
        1,
        w(r"""
        Thread f(Runnable r) { return new Thread(r); }
    """),
    ),
    (
        "a6",
        "P3_timer_submission",
        1,
        w(r"""
        void f(ScheduledExecutorService s, Runnable r) { s.scheduleAtFixedRate(r, 0, 1, TimeUnit.SECONDS); }
    """),
    ),
    (
        "a7",
        "P3_await_join",
        1,
        w(r"""
        Object f(CompletableFuture<Object> fut) { return fut.join(); }
    """),
    ),
    (
        "a8",
        "P3_invoke_all",
        1,
        w(r"""
        List<Future<Integer>> f(ExecutorService ex, List<Callable<Integer>> jobs) throws InterruptedException {
            return ex.invokeAll(jobs);
        }
    """),
    ),
    (
        "a9",
        "P6_virtual_thread",
        1,
        w(r"""
        Thread f(Runnable r) { return Thread.startVirtualThread(r); }
    """),
    ),
    (
        "a10",
        "P5_two_submits",
        2,
        w(r"""
        void f(ExecutorService ex, Runnable a, Runnable b) { ex.submit(a); ex.submit(b); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // ex.submit(r); new Thread(r).start(); CompletableFuture.runAsync(r)
            int a = 1; // fut.join()
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* ex.execute(r);
               scheduler.schedule(r, 1, SECONDS); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "ex.submit(r) new Thread(r) t.start()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier_keywords_of_other_languages",
        0,
        w(r"""
        int f() {
            boolean async = true;
            int await = 1;
            int asyncCount = 2;
            String submitted = "s";
            return await + asyncCount + submitted.length() + (async ? 1 : 0);
        }
    """),
    ),
    (
        "f5",
        "F5_definitions_not_submissions",
        0,
        w(r"""
        void f(ExecutorService ex) {
            Runnable r = () -> { };
            Callable<Integer> c = () -> 1;
            boolean down = ex.isShutdown();
            String n = Thread.currentThread().getName();
            use(r, c, down, n);
        }
    """),
    ),
    (
        "f6",
        "F6_other_family_locks_sleep",
        0,
        w(r"""
        void f(Lock lock, Object guard) throws InterruptedException {
            lock.lock();
            synchronized (guard) { Thread.sleep(5); }
            lock.unlock();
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
                executor.submit(task);
                new Thread(r).start();
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_names",
        0,
        w(r"""
        int f(Job job) {
            String startTime = job.startedAt();
            int threadCount = 4;
            runLater(job);
            return startTime.length() + threadCount;
        }
    """),
    ),
    (
        "m1",
        M,
        2,
        w(r"""
        List<Integer> fanOut(ExecutorService ex, List<Callable<Integer>> jobs, List<String> notes) {
            List<Future<Integer>> fs = new ArrayList<>();
            for (Callable<Integer> j : jobs) {
                fs.add(ex.submit(j));
            }
            // ex.invokeAll(jobs) would also work but waits for the slowest
            List<Integer> out = new ArrayList<>();
            for (Future<Integer> f : fs) {
                out.add(f.isDone() ? 1 : 0);
            }
            String label = "new Thread(r).start()";
            Runnable note = () -> notes.add(label);
            CompletableFuture.runAsync(note);
            if (out.isEmpty()) {
                notes.add("empty");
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
        void start(Runnable r, Thread t, int n) {
            boolean async = n > 1;
            String startTime = "now";
            Thread worker = new Thread(r, "w-" + n);
            worker.setDaemon(true);
            worker.start();
            // t.start() is done by the owner
            String msg = "executor.submit(r)";
            Runnable done = () -> log(msg);
            if (async) {
                pool.execute(done);
            }
            int awaitMillis = 5;
            use(t, startTime, awaitMillis);
            if (n > 100) {
                log("many");
            }
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        void arm(ScheduledExecutorService s, Runnable tick, Runnable gc) {
            Thread current = Thread.currentThread();
            String owner = current.getName();
            s.scheduleAtFixedRate(tick, 0, 1, TimeUnit.SECONDS);
            s.schedule(gc, 10, TimeUnit.SECONDS);
            // s.submit(tick) is not used: it would run only once
            boolean running = !s.isShutdown();
            if (!running) {
                return;
            }
            int submitted = 2;
            log(owner, submitted);
            CompletableFuture<Void> f = CompletableFuture.runAsync(gc);
            if (f.isDone()) {
                log("already done");
            }
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- events
CASES["events"] = [
    (
        "a1",
        "P1_bus_post",
        1,
        w(r"""
        void f(EventBus bus, Ev e) { bus.post(e); }
    """),
    ),
    (
        "a2",
        "P3_publish_event",
        1,
        w(r"""
        void f(ApplicationEventPublisher publisher, Ev e) { publisher.publishEvent(e); }
    """),
    ),
    (
        "a3",
        "P3_fire_property_change",
        1,
        w(r"""
        void f(PropertyChangeSupport support, int a, int b) { support.firePropertyChange("x", a, b); }
    """),
    ),
    (
        "a4",
        "P3_broker_send",
        1,
        w(r"""
        void f(KafkaProducer<String, String> producer, String v) { producer.send(new ProducerRecord<>("t", v)); }
    """),
    ),
    (
        "a5",
        "P3_dispatch_event",
        1,
        w(r"""
        void f(EventDispatcher dispatcher, Ev e) { dispatcher.dispatchEvent(e); }
    """),
    ),
    (
        "a6",
        "P3_bus_construction",
        1,
        w(r"""
        EventBus make() { EventBus bus = new EventBus("main"); return bus; }
    """),
    ),
    (
        "a7",
        "P3_jms_send",
        1,
        w(r"""
        void f(JmsTemplate jms, String msg) { jms.convertAndSend("q", msg); }
    """),
    ),
    (
        "a8",
        "P5_two_posts",
        2,
        w(r"""
        void f(EventBus bus, Ev a, Ev b) { bus.post(a); bus.post(b); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // bus.post(e); publisher.publishEvent(e)
            int a = 1; // support.firePropertyChange("x", 1, 2)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* producer.send(record);
               dispatcher.dispatchEvent(e); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "bus.post(e) publisher.publishEvent(e)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f(Item item) {
            int postId = item.id();
            String eventName = item.name();
            long publishedAt = 5L;
            int dispatchCount = 2;
            return postId + eventName.length() + dispatchCount + 1;
        }
    """),
    ),
    (
        "f5",
        "F5_receiving_side_declarations",
        0,
        w(r"""
        static class MyEvent extends java.util.EventObject {
            MyEvent(Object source) { super(source); }
        }
        void onEvent(MyEvent e) { handled(e.getSource()); }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        void f(ExecutorService ex, List<String> xs, Runnable r) {
            ex.submit(r);
            xs.add("a");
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
                bus.post(event);
                publisher.publishEvent(event);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_names",
        0,
        w(r"""
        int f(Map<String, Integer> dispatchTable, String k) {
            int v = postprocess(dispatchTable.get(k));
            return v;
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        void onOrder(Order o) {
            if (o == null) {
                return;
            }
            // bus.post(o) is done by the caller of the transaction
            String topic = "orders.created";
            OrderEvent ev = new OrderEvent(o.id(), topic);
            support.firePropertyChange("order", null, o);
            bus.post(ev);
            int postId = o.id();
            String eventName = ev.name();
            if (o.total() > 1000) {
                publisher.publishEvent(new BigOrder(o));
            }
            audit.add(eventName + postId);
            seen++;
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        void flush(Map<String, String> batch, Properties props) {
            KafkaProducer<String, String> producer = new KafkaProducer<>(props);
            int sent = 0;
            for (Map.Entry<String, String> e : batch.entrySet()) {
                producer.send(new ProducerRecord<>("t", e.getKey(), e.getValue()));
                sent++;
            }
            // producer.flush() is the caller's job
            String note = "bus.post(x)";
            metrics.put("sent", sent);
            if (sent == 0) {
                log(note);
            }
            batch.clear();
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        static class Hub {
            private final EventBus bus = new EventBus("hub");
            private int handled;
            private int relayed;

            void onEvent(Event e) { handled++; }

            void relay(Event e) {
                if (e.source() == this) {
                    return;
                }
                bus.post(e);
                relayed++;
            }

            void relayAll(List<Event> es) {
                for (Event e : es) { bus.post(e); }
            }
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- explicit_casts
CASES["explicit_casts"] = [
    (
        "a1",
        "P1_primitive_narrowing",
        1,
        w(r"""
        int f(double d) { return (int) d; }
    """),
    ),
    (
        "a2",
        "P3_reference_downcast",
        1,
        w(r"""
        String f(Object o) { return (String) o; }
    """),
    ),
    (
        "a3",
        "P3_generic_cast",
        1,
        w(r"""
        List<String> f(Object o) { return (List<String>) o; }
    """),
    ),
    (
        "a4",
        "P4_cast_then_divide",
        1,
        w(r"""
        double f(int a, int b) { return (double) a / b; }
    """),
    ),
    (
        "a5",
        "P3_parse_call",
        1,
        w(r"""
        int f(String s) { return Integer.parseInt(s); }
    """),
    ),
    (
        "a6",
        "P3_value_of_call",
        1,
        w(r"""
        String f(int x) { return String.valueOf(x); }
    """),
    ),
    (
        "a7",
        "P3_byte_cast",
        1,
        w(r"""
        byte f(int x) { return (byte) x; }
    """),
    ),
    (
        "a8",
        "P3_intersection_cast",
        1,
        w(r"""
        Object f() { return (Runnable & java.io.Serializable) () -> { }; }
    """),
    ),
    (
        "a9",
        "P5_double_cast",
        2,
        w(r"""
        int f(Object o) { return (int) (long) o; }
    """),
    ),
    (
        "a10",
        "P6_double_parse",
        1,
        w(r"""
        double f(String s) { return Double.parseDouble(s); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        int f(double d) {
            // return (int) d;
            return 0; // (String) o
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* int x = (int) d; Integer.parseInt(s); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "(int) d and (String) o and Integer.parseInt(s)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int castle = 1;
            int toInt = 2;
            int parsed = castle + toInt;
            return parsed;
        }
    """),
    ),
    (
        "f5",
        "F5_grouping_and_type_test",
        0,
        w(r"""
        int f(int a, int b, int c, Object o) {
            int v = (a + b) * c;
            boolean t = o instanceof String;
            return (v);
        }
    """),
    ),
    (
        "f6",
        "F6_implicit_widening_and_math",
        0,
        w(r"""
        long f(int i) {
            long l = i;
            double d = l;
            return Math.max(l, 0L);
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
                int x = (int) d;
                String s = (String) o;
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_lambda_parens_and_generics",
        0,
        w(r"""
        Function<Integer, Integer> f() {
            List<String> xs = new ArrayList<>();
            use(xs);
            return (a) -> a;
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static int bucket(String raw, Object hint, double scale) {
            // (int) raw would not compile; parse first
            int base = Integer.parseInt(raw.trim());
            int total = base + 1;
            long wide = total;
            String label = "(int) scale";
            if (hint instanceof Integer) {
                total += (Integer) hint;
            }
            int scaled = (int) (total * scale);
            Map<String, Integer> m = new HashMap<>();
            m.put(label, scaled);
            if (wide > Integer.MAX_VALUE) {
                return -1;
            }
            return m.get(label) + (scaled > 0 ? 1 : 0);
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        List<String> names(Object raw, int limit) {
            List<String> out = new ArrayList<>();
            if (!(raw instanceof Collection)) {
                return out;
            }
            Collection<?> c = (Collection<?>) raw;
            int n = 0;
            for (Object o : c) {
                if (n++ >= limit) {
                    break;
                }
                out.add(String.valueOf(o));
            }
            // (String) o is unsafe for non-strings
            long total = out.size();
            int small = (int) total;
            out.add("n=" + small);
            return out;
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        static byte[] encode(int[] xs, double gain) {
            byte[] out = new byte[xs.length];
            for (int i = 0; i < xs.length; i++) {
                int v = (int) (xs[i] * gain);
                out[i] = (byte) v;
            }
            String tag = "(byte) v";
            int hex = Integer.parseInt("7f", 16);
            boolean ok = (out.length > 0);
            int sum = (hex + out.length) * 2;
            if (ok && sum > 0) {
                log(tag);
            }
            return out;
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- generics
CASES["generics"] = [
    (
        "a1",
        "P1_generic_class",
        1,
        w(r"""
        static class Box<T> { T v; }
    """),
    ),
    (
        "a2",
        "P3_generic_method",
        1,
        w(r"""
        <T> T id(T x) { return x; }
    """),
    ),
    (
        "a3",
        "P2_parameterised_field_with_diamond",
        1,
        w(r"""
        private final Map<String, Integer> m = new HashMap<>();
    """),
    ),
    (
        "a4",
        "P3_wildcard",
        1,
        w(r"""
        List<? extends Number> xs;
    """),
    ),
    (
        "a5",
        "P3_generic_interface",
        1,
        w(r"""
        interface Repo<T, ID> { T find(ID id); }
    """),
    ),
    (
        "a6",
        "P3_bounded_type_parameter",
        1,
        w(r"""
        <T extends Comparable<T>> T max(T a, T b) { return a.compareTo(b) >= 0 ? a : b; }
    """),
    ),
    (
        "a7",
        "P3_class_of_wildcard",
        1,
        w(r"""
        Class<?> c = String.class;
    """),
    ),
    (
        "a8",
        "P4_local_declaration",
        1,
        w(r"""
        void f() {
            Optional<String> o = Optional.empty();
            use(o);
        }
    """),
    ),
    (
        "a9",
        "P5_three_statements",
        3,
        w(r"""
        void f() {
            List<String> a = new ArrayList<>();
            Set<Integer> b = new HashSet<>();
            Deque<Long> c = new ArrayDeque<>();
            use(a, b, c);
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // List<String> xs = new ArrayList<>();
            int a = 1; // Map<String, Integer> m
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* class Box<T> { } <T> T id(T x) */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "List<String> and Map<K, V> and <T extends Number>"; }
    """),
    ),
    (
        "f4",
        "F4_comparisons_and_shifts",
        0,
        w(r"""
        int f(int a, int b, int c, int d) {
            boolean r = a < b && c > d;
            int s = a << 2;
            int t = b >> 1;
            int u = c >>> 3;
            return r ? s + t + u : 0;
        }
    """),
    ),
    (
        "f5",
        "F5_raw_types_and_arrays",
        0,
        w(r"""
        void f() {
            List xs = new ArrayList();
            int[] a = new int[3];
            String[][] g = new String[2][2];
            use(xs, a, g);
        }
    """),
    ),
    (
        "f6",
        "F6_call_with_comparison_arguments",
        0,
        w(r"""
        void f(int a, int b, int c, int d) {
            check(a < b, c > d);
            for (int i = 0; i < a; i++) { use(i); }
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
                Map<String, List<Integer>> m = new HashMap<>();
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_identifiers_named_like_type_params",
        0,
        w(r"""
        int f() {
            int T = 1;
            int V = 2;
            int listOf = T + V;
            return listOf;
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static <K, V extends Comparable<V>> K argMax(Map<K, V> m) {
            K best = null;
            V bestV = null;
            List<K> ties = new ArrayList<>();
            Comparator<V> cmp = Comparator.naturalOrder();
            // Map<String, Integer> would be the common instantiation
            for (var e : m.entrySet()) {
                if (bestV == null || cmp.compare(e.getValue(), bestV) > 0) {
                    best = e.getKey();
                    bestV = e.getValue();
                    ties.clear();
                } else if (cmp.compare(e.getValue(), bestV) == 0) {
                    ties.add(e.getKey());
                }
            }
            return best;
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        static class Cache<K, V> {
            private final Map<K, V> store = new LinkedHashMap<>();
            private final int cap = 8;
            private int misses;

            V get(K k) {
                V v = store.get(k);
                if (v == null) {
                    misses++;
                }
                return v;
            }

            void put(K k, V v) {
                if (store.size() >= cap) {
                    var oldest = store.keySet().iterator().next();
                    store.remove(oldest);
                }
                store.put(k, v);
            }
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        static int count(int[] xs, int lo, int hi) {
            int n = 0;
            for (int i = 0; i < xs.length; i++) {
                if (xs[i] > lo && xs[i] < hi) {
                    n++;
                }
            }
            List<Integer> hits = new ArrayList<>();
            Map<String, List<Integer>> byRange = new HashMap<>();
            byRange.put("r", hits);
            int shifted = n << 2;
            int back = shifted >> 1;
            String t = "List<String>";
            check(lo < hi, hi > lo);
            return back + t.length();
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- listeners
CASES["listeners"] = [
    (
        "a1",
        "P1_add_action_listener",
        1,
        w(r"""
        void f(JButton button) { button.addActionListener(e -> run()); }
    """),
    ),
    (
        "a2",
        "P3_property_change",
        1,
        w(r"""
        void f(PropertyChangeSupport pcs, PropertyChangeListener l) { pcs.addPropertyChangeListener(l); }
    """),
    ),
    (
        "a3",
        "P3_bus_register",
        1,
        w(r"""
        void f(EventBus bus) { bus.register(this); }
    """),
    ),
    (
        "a4",
        "P3_anonymous_adapter",
        1,
        w(r"""
        void f(Component c) { c.addMouseListener(new MouseAdapter() { }); }
    """),
    ),
    (
        "a5",
        "P3_observer",
        1,
        w(r"""
        void f(Observable observable, Observer o) { observable.addObserver(o); }
    """),
    ),
    (
        "a6",
        "P3_set_on_click",
        1,
        w(r"""
        void f(View view) { view.setOnClickListener(v -> go()); }
    """),
    ),
    (
        "a7",
        "P3_reactive_subscribe",
        1,
        w(r"""
        void f(Flux<String> flux) { flux.subscribe(x -> use(x)); }
    """),
    ),
    (
        "a8",
        "P3_consumer_subscribe",
        1,
        w(r"""
        void f(KafkaConsumer<String, String> consumer) { consumer.subscribe(List.of("t")); }
    """),
    ),
    (
        "a9",
        "P5_two_registrations",
        2,
        w(r"""
        void f(Component a, KeyListener k, FocusListener fl) { a.addKeyListener(k); a.addFocusListener(fl); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // button.addActionListener(l); bus.register(this)
            int a = 1; // flux.subscribe(x -> use(x))
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* c.addMouseListener(m);
               view.setOnClickListener(l); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "button.addActionListener(l) bus.register(this)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f(List<String> listeners) {
            int listenerCount = listeners.size();
            String subscriberName = "s";
            return listenerCount + subscriberName.length();
        }
    """),
    ),
    (
        "f5",
        "F5_deregistration_and_queries",
        0,
        w(r"""
        void f(JButton b, ActionListener l) {
            b.removeActionListener(l);
            ActionListener[] all = b.getActionListeners();
            use(all);
        }
    """),
    ),
    (
        "f6",
        "F6_handler_declarations",
        0,
        w(r"""
        static class L implements ActionListener {
            @Override
            public void actionPerformed(ActionEvent e) { handled(e); }
        }
        void onClick(View v) { go(); }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                button.addActionListener(e -> run());
                flux.subscribe(x -> use(x));
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_other_family_and_names",
        0,
        w(r"""
        void f(EventBus bus, Ev e, Registry listenerRegistry) {
            bus.post(e);
            fireListeners();
            int n = listenerRegistry.size();
            use(n);
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        void wire(JButton ok, JButton cancel, JTextField name) {
            ok.setEnabled(false);
            ok.addActionListener(e -> save(name.getText()));
            cancel.addActionListener(e -> close());
            // name.addKeyListener(k) was removed with the shortcut work
            String hint = "addActionListener";
            name.getDocument().addDocumentListener(new DocListener(ok));
            for (ActionListener l : cancel.getActionListeners()) {
                cancel.removeActionListener(l);
            }
            int listenerCount = cancel.getActionListeners().length;
            if (listenerCount > 0) {
                log(hint);
            }
        }
    """),
    ),
    (
        "m2",
        M,
        2,
        w(r"""
        void start(Flux<Msg> flux, Consumer<String> sink, EventBus bus) {
            flux.filter(m -> m.ok()).subscribe(m -> sink.accept(m.text()));
            bus.register(this);
            String subscriberName = "main";
            // flux.subscribe(x -> { }) twice would double-deliver
            int count = 0;
            for (int i = 0; i < 3; i++) {
                count += i;
            }
            if (count > 2) {
                bus.post(new Started(subscriberName));
            }
            log(subscriberName, count);
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        void init(Component c, PropertyChangeSupport pcs, Observer o, Observable ob) {
            c.addMouseListener(new MouseAdapter() { });
            pcs.addPropertyChangeListener(evt -> repaint());
            ob.addObserver(o);
            c.removeMouseListener(old);
            String doc = "view.addKeyListener(k)";
            int size = c.getMouseListeners().length;
            if (size > 4) {
                log(doc);
            }
            for (MouseListener m : c.getMouseListeners()) {
                use(m);
            }
            repaint();
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- reflection_metaprogramming
CASES["reflection_metaprogramming"] = [
    (
        "a1",
        "P1_class_for_name",
        1,
        w(r"""
        Class<?> f(String n) throws Exception { return Class.forName(n); }
    """),
    ),
    (
        "a2",
        "P3_get_class",
        1,
        w(r"""
        Class<?> f(Object o) { return o.getClass(); }
    """),
    ),
    (
        "a3",
        "P3_get_declared_method",
        1,
        w(r"""
        Method f(Class<?> c) throws Exception { return c.getDeclaredMethod("run"); }
    """),
    ),
    (
        "a4",
        "P3_method_invoke",
        1,
        w(r"""
        Object f(Method m, Object target, Object[] args) throws Exception { return m.invoke(target, args); }
    """),
    ),
    (
        "a5",
        "P3_set_accessible",
        1,
        w(r"""
        void f(Field field) { field.setAccessible(true); }
    """),
    ),
    (
        "a6",
        "P5_two_calls_in_one_chain",
        2,
        w(r"""
        Object f(Class<?> c) throws Exception { return c.getDeclaredConstructor().newInstance(); }
    """),
    ),
    (
        "a7",
        "P6_proxy",
        1,
        w(r"""
        Object f(ClassLoader cl, Class<?>[] ifaces, InvocationHandler h) {
            return Proxy.newProxyInstance(cl, ifaces, h);
        }
    """),
    ),
    (
        "a8",
        "P3_method_handles",
        1,
        w(r"""
        MethodHandles.Lookup f() { return MethodHandles.lookup(); }
    """),
    ),
    (
        "a9",
        "P3_declared_fields",
        1,
        w(r"""
        Field[] f(Class<?> c) { return c.getDeclaredFields(); }
    """),
    ),
    (
        "a10",
        "P3_get_annotation",
        1,
        w(r"""
        Deprecated f(Class<?> c) { return c.getAnnotation(Deprecated.class); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // Class.forName(n); m.invoke(o); f.setAccessible(true)
            int a = 1; // o.getClass()
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* c.getDeclaredMethod("run");
               Proxy.newProxyInstance(cl, i, h); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "Class.forName(n) and m.invoke(o) and o.getClass()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f(String className) {
            String classLoaderName = "x";
            int invokeCount = 1;
            return className.length() + classLoaderName.length() + invokeCount;
        }
    """),
    ),
    (
        "f5",
        "F5_lookalike_apis",
        0,
        w(r"""
        void f(HttpServletRequest req) throws Exception {
            Charset cs = Charset.forName("UTF-8");
            String verb = req.getMethod();
            DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
            SwingUtilities.invokeLater(() -> use(cs, verb, dbf));
        }
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        boolean f(Object o, List<String> xs) {
            boolean t = o instanceof String;
            String s = xs.get(0);
            return t && s.isEmpty();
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
                Class.forName(name).getDeclaredConstructor().newInstance();
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_string_splice",
        0,
        w(r"""
        String f() { return "Class" + /* x */ ".forName" + "(n)"; }
    """),
    ),
    (
        "m1",
        M,
        4,
        w(r"""
        static Object make(String cls, Object... args) throws Exception {
            Class<?> c = Class.forName(cls);
            // c.getDeclaredConstructor() is the safe form for private constructors
            Constructor<?> k = c.getDeclaredConstructors()[0];
            k.setAccessible(true);
            String className = cls.trim();
            Charset cs = Charset.forName("UTF-8");
            if (className.isEmpty()) {
                return null;
            }
            Object o = k.newInstance(args);
            log(className, cs);
            return o;
        }
    """),
    ),
    (
        "m2",
        M,
        7,
        w(r"""
        void dump(Object o, StringBuilder sb) throws Exception {
            for (Field f : o.getClass().getDeclaredFields()) {
                f.setAccessible(true);
                sb.append(f).append('=');
                sb.append(f.get(o)).append('\n');
            }
            String label = "o.getClass().getName()";
            Method m = o.getClass().getMethod("toString");
            sb.append(m.invoke(o));
            sb.append(label);
            if (sb.length() > 4096) {
                sb.setLength(4096);
            }
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        String route(HttpServletRequest req, Map<String, Handler> hs, Loader loader) {
            String verb = req.getMethod();
            Charset cs = Charset.forName("UTF-8");
            DocumentBuilderFactory f = DocumentBuilderFactory.newInstance();
            Handler h = hs.get(verb);
            if (h == null) {
                SwingUtilities.invokeLater(() -> warn(verb));
                return "405";
            }
            // Class.forName(...) is used by the plugin loader only
            Object plugin = loader.load(verb);
            Class<?>[] ifs = plugin.getClass().getInterfaces();
            use(cs, f);
            return ifs.length > 0 ? "200" : "500";
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- safety
CASES["safety"] = [
    (
        "a1",
        "P1_require_non_null",
        1,
        w(r"""
        void f(Object x) { Objects.requireNonNull(x); }
    """),
    ),
    (
        "a2",
        "P2_try_and_typed_handler",
        2,
        w(r"""
        void f() {
            try {
                run();
            } catch (IOException e) {
                log(e);
            }
        }
    """),
    ),
    (
        "a3",
        "P3_assert",
        1,
        w(r"""
        void f(int n) { assert n > 0; }
    """),
    ),
    (
        "a4",
        "P3_validation_call",
        1,
        w(r"""
        void f(int n) { Preconditions.checkArgument(n > 0, "n"); }
    """),
    ),
    (
        "a5",
        "P3_installed_failure_handler",
        1,
        w(r"""
        void f(Thread.UncaughtExceptionHandler h) { Thread.setDefaultUncaughtExceptionHandler(h); }
    """),
    ),
    (
        "a6",
        "P3_handled_absence_or_else",
        1,
        w(r"""
        String f(Optional<String> o) { return o.orElse("d"); }
    """),
    ),
    (
        "a7",
        "P3_try_finally_only_opener",
        1,
        w(r"""
        void f() {
            try {
                run();
            } finally {
                done();
            }
        }
    """),
    ),
    (
        "a8",
        "P3_get_or_default",
        1,
        w(r"""
        int f(Map<String, Integer> m, String k) { return m.getOrDefault(k, 0); }
    """),
    ),
    (
        "a9",
        "P3_require_non_null_else",
        1,
        w(r"""
        String f(String a, String b) { return Objects.requireNonNullElse(a, b); }
    """),
    ),
    (
        "a10",
        "P4_multi_catch",
        2,
        w(r"""
        void f() {
            try {
                run();
            } catch (IOException | IllegalStateException e) {
                log(e);
            }
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // try { run(); } catch (Exception e) { }
            int a = 1; // Objects.requireNonNull(a)
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* assert x > 0; o.orElse(d); catch (IOException e) */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "try { } catch (Exception e) { } assert x; requireNonNull(y)"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            int retry = 1;
            int tryCount = 2;
            boolean isTry = false;
            int entry = retry + tryCount;
            int catchAll = entry;
            return catchAll + (isTry ? 1 : 0);
        }
    """),
    ),
    (
        "f5",
        "F5_throws_throw_and_null_check",
        0,
        w(r"""
        void f(Object x) throws IOException {
            if (x == null) {
                throw new IllegalArgumentException("x");
            }
            run();
        }
    """),
    ),
    (
        "f6",
        "F6_try_with_resources_no_handler",
        0,
        w(r"""
        void f() throws IOException {
            try (InputStream in = open()) {
                use(in);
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
                try { run(); } catch (IOException e) { }
                assert n > 0;
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_types_and_constructors_only",
        0,
        w(r"""
        Optional<String> f(String s) {
            Exception e = new IllegalStateException("x");
            Optional<String> a = Optional.of(s);
            use(e, a);
            return Optional.empty();
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static int parse(String s, int dflt) {
            Objects.requireNonNull(s, "s");
            int retry = 0;
            // try { } catch (Exception e) { } was here before
            try {
                return Integer.parseInt(s.trim());
            } catch (NumberFormatException e) {
                retry++;
            } finally {
                counters.add(retry);
            }
            String note = "catch (Exception e)";
            if (s.isEmpty()) {
                throw new IllegalArgumentException(note);
            }
            int entry = retry + 1;
            counters.add(entry);
            return dflt;
        }
    """),
    ),
    (
        "m2",
        M,
        3,
        w(r"""
        String read(Path p, Map<String, String> cfg) {
            String enc = cfg.getOrDefault("enc", "UTF-8");
            assert p != null : "path";
            // a try-with-resources only releases; it does not handle a failure
            try (BufferedReader r = Files.newBufferedReader(p)) {
                String first = r.readLine();
                String second = r.readLine();
                if (first == null) {
                    return "";
                }
                return first + (second == null ? "" : second);
            } catch (IOException e) {
                return enc;
            }
        }
    """),
    ),
    (
        "m3",
        M,
        2,
        w(r"""
        void install(Thread t, Config c) {
            Thread.setDefaultUncaughtExceptionHandler((th, ex) -> log(ex));
            Optional<String> mode = Optional.empty();
            String m = mode.orElse("fast");
            if (m == null) {
                throw new IllegalStateException();
            }
            // Objects.requireNonNull(t) is the caller's job
            int tryCount = 0;
            while (tryCount < 3) {
                tryCount++;
            }
            use(t, c, m);
            log("installed");
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- state_mutation
CASES["state_mutation"] = [
    (
        "a1",
        "P1_field_assignment",
        1,
        w(r"""
        int count;
        void f() { count = 5; }
    """),
    ),
    (
        "a2",
        "P3_compound_assignment",
        1,
        w(r"""
        void f(int x) { x += 1; use(x); }
    """),
    ),
    (
        "a3",
        "P3_increment",
        1,
        w(r"""
        int n;
        void f() { n++; }
    """),
    ),
    (
        "a4",
        "P3_array_element",
        1,
        w(r"""
        void f(int[] a, int i) { a[i] = 3; }
    """),
    ),
    (
        "a5",
        "P3_this_field",
        1,
        w(r"""
        String name;
        void f(String name) { this.name = name; }
    """),
    ),
    (
        "a6",
        "P6_list_add",
        1,
        w(r"""
        void f(List<String> xs, String x) { xs.add(x); }
    """),
    ),
    (
        "a7",
        "P6_map_put",
        1,
        w(r"""
        void f(Map<String, Integer> m, String k) { m.put(k, 1); }
    """),
    ),
    (
        "a8",
        "P6_list_set",
        1,
        w(r"""
        void f(List<String> xs, String v) { xs.set(0, v); }
    """),
    ),
    (
        "a9",
        "P6_atomic_cell_set",
        1,
        w(r"""
        void f(AtomicInteger counter) { counter.set(5); }
    """),
    ),
    (
        "a10",
        "P5_three_statements",
        3,
        w(r"""
        int a, b, c;
        void f() { a = 1; b = 2; c++; }
    """),
    ),
    (
        "a11",
        "P6_add_all",
        1,
        w(r"""
        void f(List<String> xs, List<String> more) { xs.addAll(more); }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // x = 5; n++; list.add(1); m.put(k, v)
            int a = 1; // y += 2
            use(a);
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* count = 5; a[i] = 3; this.name = name; */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "x = 5; n++; xs.add(1); m.put(k, v)"; }
    """),
    ),
    (
        "f4",
        "F4_declarations_with_initialisers",
        0,
        w(r"""
        void f() {
            int x = 5;
            final String s = "a";
            List<String> xs = new ArrayList<>();
            var y = compute();
            AtomicInteger c = new AtomicInteger();
            use(x, s, xs, y, c);
        }
    """),
    ),
    (
        "f5",
        "F5_comparisons_and_reads",
        0,
        w(r"""
        boolean f(List<String> xs, Map<String, Integer> m, int a, int b) {
            boolean e = a == b || a != b || a <= b || a >= b;
            String s = xs.get(0);
            boolean has = xs.contains(s) && m.containsKey(s);
            return e && has && s.length() > 0 && m.get(s) == 1;
        }
    """),
    ),
    (
        "f6",
        "F6_field_declarations_and_annotation_args",
        0,
        w(r"""
        private int count = 0;
        private final String label = "l";
        @SuppressWarnings(value = "unused")
        void f() { }
    """),
    ),
    (
        "f7",
        "F7_text_block",
        0,
        w(r'''
        String f() {
            return """
                x = 5;
                list.add(y);
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_immutable_factories_and_returns",
        0,
        w(r"""
        List<String> f(int x) {
            List<String> a = List.of("a", "b");
            Map<String, Integer> m = Map.of("k", x);
            use(m);
            return a;
        }
    """),
    ),
    (
        "m1",
        M,
        4,
        w(r"""
        int tally(List<String> words, Map<String, Integer> freq) {
            int total = 0;
            String last = null;
            for (String w : words) {
                if (w.isEmpty()) {
                    continue;
                }
                Integer n = freq.get(w);
                if (n == null) {
                    freq.put(w, 1);
                } else {
                    freq.put(w, n + 1);
                }
                total++;
                last = w;
            }
            String msg = "total = 5";
            // freq.clear() is left to the caller
            boolean same = total == words.size();
            return same ? total + msg.length() + (last == null ? 0 : 1) : -1;
        }
    """),
    ),
    (
        "m2",
        M,
        4,
        w(r"""
        int count;

        void fill(List<Integer> out, int[] src, int n) {
            int limit = Math.min(n, src.length);
            int i = 0;
            final int step = 1;
            while (i < limit) {
                out.add(src[i]);
                i += step;
            }
            int[] copy = new int[limit];
            copy[0] = limit;
            String s = "out.add(1)";
            boolean full = out.size() >= limit;
            if (full) {
                count = limit;
            }
            log(s, copy);
        }
    """),
    ),
    (
        "m3",
        M,
        4,
        w(r"""
        static class Conf {
            private String host = "h";
            private int port = 80;

            Conf host(String h) { this.host = h; return this; }

            Conf port(int p) { this.port = p; return this; }

            boolean valid() { return port > 0 && !host.isEmpty(); }

            void reset() {
                host = "h";
                port = 80;
            }

            String show() { return host + ":" + port; }
        }
    """),
    ),
]

# ---------------------------------------------------------------------------------------------- sync_locks
CASES["sync_locks"] = [
    (
        "a1",
        "P1_synchronized_block",
        1,
        w(r"""
        int n;
        void f() { synchronized (this) { n++; } }
    """),
    ),
    (
        "a2",
        "P3_synchronized_method",
        1,
        w(r"""
        int n;
        public synchronized void inc() { n++; }
    """),
    ),
    (
        "a3",
        "P3_lock",
        1,
        w(r"""
        void f(Lock lock) { lock.lock(); }
    """),
    ),
    (
        "a4",
        "P3_unlock",
        1,
        w(r"""
        void f(Lock lock) { lock.unlock(); }
    """),
    ),
    (
        "a5",
        "P3_try_lock",
        1,
        w(r"""
        boolean f(Lock lock) { return lock.tryLock(); }
    """),
    ),
    (
        "a6",
        "P3_atomic_increment",
        1,
        w(r"""
        int f(AtomicInteger a) { return a.incrementAndGet(); }
    """),
    ),
    (
        "a7",
        "P3_compare_and_set",
        1,
        w(r"""
        boolean f(AtomicInteger a) { return a.compareAndSet(0, 1); }
    """),
    ),
    (
        "a8",
        "P3_semaphore_acquire",
        1,
        w(r"""
        void f(Semaphore sem) throws InterruptedException { sem.acquire(); }
    """),
    ),
    (
        "a9",
        "P3_semaphore_release",
        1,
        w(r"""
        void f(Semaphore sem) { sem.release(); }
    """),
    ),
    (
        "a10",
        "P5_lock_unlock_pair",
        2,
        w(r"""
        int n;
        void f(Lock lock) {
            lock.lock();
            try {
                n++;
            } finally {
                lock.unlock();
            }
        }
    """),
    ),
    (
        "f1",
        "F1_line_comment",
        0,
        w(r"""
        void f() {
            // synchronized (this) { } lock.lock(); lock.unlock();
            int a = 1; // sem.acquire()
        }
    """),
    ),
    (
        "f2",
        "F2_block_comment",
        0,
        w(r"""
        void f() {
            /* a.incrementAndGet(); a.compareAndSet(0, 1); */
        }
    """),
    ),
    (
        "f3",
        "F3_string",
        0,
        w(r"""
        String f() { return "synchronized lock.lock() sem.release()"; }
    """),
    ),
    (
        "f4",
        "F4_identifier",
        0,
        w(r"""
        int f() {
            String lockName = "l";
            int unlockedCount = 2;
            boolean blocked = false;
            int atomicity = 1;
            return lockName.length() + unlockedCount + atomicity + (blocked ? 1 : 0);
        }
    """),
    ),
    (
        "f5",
        "F5_declarations_only",
        0,
        w(r"""
        private final Lock lock = null;
        private final Object mutex = new Object();
        private volatile int flag;
        private Semaphore permits;
    """),
    ),
    (
        "f6",
        "F6_other_family",
        0,
        w(r"""
        void f(ExecutorService ex, Runnable r) throws InterruptedException {
            Thread.sleep(5);
            ex.submit(r);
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
                synchronized (this) { n++; }
                lock.lock();
                """;
        }
    '''),
    ),
    (
        "f8",
        "F8_shadowing_user_methods",
        0,
        w(r"""
        boolean f(Door door, Bike bike) {
            boolean a = door.isLocked();
            String s = bike.lockStatus();
            return a && s != null;
        }
    """),
    ),
    (
        "m1",
        M,
        3,
        w(r"""
        static class Account {
            private final Lock lock = new ReentrantLock();
            private long cents;
            private int lockedCount;

            void deposit(long d) {
                lock.lock();
                try {
                    cents += d;
                } finally {
                    lock.unlock();
                }
            }

            synchronized long peek() {
                return cents;
            }

            boolean isLocked() { return lockedCount > 0; }
        }
    """),
    ),
    (
        "m2",
        M,
        4,
        w(r"""
        int next(AtomicInteger seq, Semaphore sem, Object guard) throws InterruptedException {
            int lockedCount = 0;
            sem.acquire();
            try {
                synchronized (guard) {
                    lockedCount++;
                }
                // guard.notifyAll() is left to the producer
                int v = seq.incrementAndGet();
                if (v > 1000) {
                    log("wrapped");
                }
                return v + lockedCount;
            } finally {
                sem.release();
            }
        }
    """),
    ),
    (
        "m3",
        M,
        3,
        w(r"""
        boolean claim(AtomicBoolean flag, Function<String, Lock> lockFor, String id) {
            String note = "lock.lock()";
            if (!flag.compareAndSet(false, true)) {
                return false;
            }
            Lock l = lockFor.apply(id);
            boolean done = false;
            if (l.tryLock()) {
                try {
                    done = process(id);
                } finally {
                    l.unlock();
                }
            }
            // flag.set(false) is done by the caller
            log(note, done);
            return done;
        }
    """),
    ),
]


# Cases added after the blind run (one per family, from the independent blind reviewer); reported separately, never in the headline.
ADDED["cleanup"] = [
    (
        "r_cleanup",
        "P7_remove_if",
        1,
        "class T {\n    void f(java.util.List<String> xs) {\n        xs.removeIf(x -> x == null);\n    }\n}\n",
    )
]
ADDED["concurrency"] = [
    (
        "r_concurrency",
        "P7_schedule_with_fixed_delay",
        1,
        "class T {\n    void f(java.util.concurrent.ScheduledExecutorService ex, Runnable r) {\n        ex.scheduleWithFixedDelay(r, 0, 1, java.util.concurrent.TimeUnit.SECONDS);\n    }\n}\n",
    )
]
ADDED["events"] = [
    (
        "r_events",
        "P7_kafka_producer_construction",
        1,
        "class T {\n    Object f(java.util.Properties props) {\n        return new org.apache.kafka.clients.producer.KafkaProducer<String, String>(props);\n    }\n}\n",
    )
]
ADDED["explicit_casts"] = [
    (
        "r_explicit_casts",
        "P7_array_type_cast",
        1,
        "class T {\n    int f(Object o) {\n        int[] a = (int[]) o;\n        return a.length;\n    }\n}\n",
    )
]
ADDED["generics"] = [("r_generics", "P7_generic_record", 1, "class T {\n    record Pair<A, B>(A a, B b) { }\n}\n")]
ADDED["listeners"] = [
    (
        "r_listeners",
        "P7_add_window_listener",
        1,
        "class T {\n    void f(javax.swing.JFrame w, java.awt.event.WindowListener l) {\n        w.addWindowListener(l);\n    }\n}\n",
    )
]
ADDED["reflection_metaprogramming"] = [
    (
        "r_reflection",
        "P7_constructor_newinstance",
        2,
        "class T {\n    Object f(Class<?> c) throws Exception {\n        return c.getDeclaredConstructor().newInstance();\n    }\n}\n",
    )
]
ADDED["safety"] = [
    (
        "r_safety",
        "P7_check_index",
        1,
        "class T {\n    int f(int i, int n) {\n        return java.util.Objects.checkIndex(i, n);\n    }\n}\n",
    )
]
ADDED["state_mutation"] = [
    (
        "r_state_mutation",
        "P7_deque_mutators",
        2,
        "class T {\n    void f(java.util.ArrayDeque<Integer> d) {\n        d.addFirst(1);\n        d.push(2);\n    }\n}\n",
    )
]
ADDED["sync_locks"] = [
    (
        "r_sync_locks",
        "P7_lock_interruptibly",
        2,
        "class T {\n    void f(java.util.concurrent.locks.ReentrantLock lock) throws InterruptedException {\n        lock.lockInterruptibly();\n        lock.unlock();\n    }\n}\n",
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
        assert all(c[2] >= 1 and c[3].count("\n") >= 15 for c in mixed), fam
