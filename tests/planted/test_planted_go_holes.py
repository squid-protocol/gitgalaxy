# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Go: families that have a Go rule but NO parser score in the baseline.

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Same shape and rules as tests/planted/test_planted_go.py: every snippet parses with the tree-sitter Go grammar
(`get_parser("go")` of tests/tools/family_oracle_ts.py, `root_node.has_error` is False; checked below); Go's compiler is not
required. Each case is (id, class, k, code): `k` is the exact number of the family's constructs the contract says the snippet holds.
Snippets are scored through Prism(...).split_streams() + StructuralExtractor(...).splice() reading `equations[family]`.
`CASES` is the blind set (committed before the rule was read). `ADDED` holds cases written after seeing results or by the
independent review (reported separately). `XFAIL` maps (family, case id) to the issue (or owner-question note) for engine misses.
Go's real forms only: `//` and `/* */` comments, interpreted "..." strings, raw `...` strings, rune literals, labels, `:=`.
String literals are masked by default for go (#9628): a keyword inside a string is a hit of zero.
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


LANGUAGE = "go"

CASES: dict[str, list[tuple[str, str, int, str]]] = {}
ADDED: dict[str, list[tuple[str, str, int, str]]] = {}
_ISSUES = "https://github.com/squid-protocol/gitgalaxy/issues/"


def _u(*numbers: int) -> str:
    return "; ".join(f"{_ISSUES}{n}" for n in numbers)


_Q1 = (
    "owner-question: is delete(m, k) cleanup's or state_mutation's (cleanup C5 gives js/ts .delete to state_mutation)?"
)
XFAIL: dict[tuple[str, str], str] = {
    ("cleanup", "a1"): _u(9817),
    ("reflection_metaprogramming", "a1"): _u(9820),
    ("generics", "a1"): _u(9823),
    ("telemetry", "a1"): _u(9827),
    ("test", "a1"): _u(9861),
    ("concurrency", "p5"): _u(9816),
    ("concurrency", "m3"): _u(9816),
    ("cleanup", "p2"): _u(9817),
    ("cleanup", "p6"): _u(9817),
    ("cleanup", "p3"): _u(9818),
    ("cleanup", "p4"): _u(9818) + "; " + _Q1,
    ("cleanup", "m2"): _Q1,
    ("cleanup", "m3"): _u(9817, 9818) + "; " + _Q1,
    ("cleanup", "f8"): _u(9811),
    ("sync_locks", "p6"): _u(9819),
    ("sync_locks", "f8"): _u(9811),
    ("reflection_metaprogramming", "p1"): _u(9820),
    ("reflection_metaprogramming", "p6"): _u(9821),
    ("reflection_metaprogramming", "m3"): _u(9821),
    ("generics", "p5"): _u(9822),
    ("generics", "p4"): _u(9823),
    ("generics", "p6"): _u(9823),
    ("generics", "m1"): _u(9823),
    ("generics", "m3"): _u(9823),
    ("generics", "f8"): _u(9824),
    ("explicit_casts", "p6"): _u(9825),
    ("explicit_casts", "p7"): _u(9825),
    ("explicit_casts", "m3"): _u(9825),
    ("telemetry", "p1"): _u(9826),
    ("telemetry", "p6"): _u(9826),
    ("telemetry", "p3"): _u(9827),
    ("telemetry", "m1"): _u(9827, 9828),
    ("telemetry", "p4"): _u(9828),
    ("telemetry", "p5"): _u(9828),
    ("telemetry", "m2"): _u(9828),
    ("telemetry", "m3"): _u(9826, 9828),
    ("test", "p7"): _u(9829),
}

# ---------------------------------------------------------------------------------------------------------------------
# concurrency: a site that starts, schedules or hands off work to run concurrently: a `go` statement, an errgroup Go call.
# Not a plain call, a defer, a channel receive, goto, or the word in an identifier.
# ---------------------------------------------------------------------------------------------------------------------
CASES["concurrency"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func start() {
            go worker()
        }
        """,
    ),
    C(
        "p2",
        "P2_goroutine_literal",
        1,
        r"""
        func fetchAll(urls []string, results Sink) {
            for _, u := range urls {
                body := download(u)
                results.Put(body)
            }
            go func() {
                results.Done()
            }()
        }
        """,
    ),
    C(
        "p3",
        "P3_method_goroutine",
        1,
        r"""
        func (s *Server) accept(ln net.Listener) {
            conn, err := ln.Accept()
            if err != nil {
                return
            }
            go s.serve(conn)
        }
        """,
    ),
    C(
        "p4",
        "P4_two_on_one_line",
        2,
        r"""
        func boot() {
            go a(); go b()
        }
        """,
    ),
    C(
        "p5",
        "P5_errgroup",
        1,
        r"""
        func syncAll(ctx context.Context, jobs []Job) error {
            g, ctx := errgroup.WithContext(ctx)
            g.Go(func() error {
                return jobs[0].Run(ctx)
            })
            return nil
        }
        """,
    ),
    C(
        "p6",
        "P6_nested_in_select",
        2,
        r"""
        func dispatch(jobs []Job) {
            for _, j := range jobs {
                if j.Urgent {
                    go handle(j)
                } else {
                    go idle()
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
        func quiet() {
            // go worker()
            run() // go func() { x() }()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func quiet() {
            /*
               go worker()
               g.Go(func() error { return nil })
            */
            run()
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "go worker() // go func() {}()"
            b := `g.Go(func() error { return nil })`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(g *Gopher) int {
            goroutines := 1
            gofmt := 2
            logo := 3
            ago := 4
            return goroutines + gofmt + logo + ago + g.goCount
        }
        """,
    ),
    C(
        "f5",
        "F5_calls_that_stay_in_line",
        0,
        r"""
        func inline(src Source, done Signal) int {
            defer cleanup()
            worker()
            v := src.Next()
            done.Wait()
            goto end
        end:
            return v
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(mu *Locker) {
            mu.Lock()
            time.Sleep(time.Second)
            mu.Unlock()
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func main() {
            go worker()
            go func() { work() }()
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        type Group struct{}

        func (g *Group) Go(f func() error) {
            _ = f()
        }

        func Go(f func()) {
            f()
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func crawl(start string, depth int) []string {
            // go crawl(next, depth-1) was the old recursive form
            seen := map[string]bool{start: true}
            results := newSink(16)
            var out []string
            for _, link := range links(start) {
                if seen[link] {
                    continue
                }
                seen[link] = true
                go fetch(link, results)
            }
            go func() {
                time.Sleep(time.Second)
                results.Done()
            }()
            note := "go fetch(link, results)"
            _ = note
            go monitor(len(seen))
            for _, r := range results.All() {
                out = append(out, r)
            }
            return out
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        func (p *Pool) Submit(job Job) error {
            if p.closed {
                return errors.New("pool closed")
            }
            goroutines := p.active
            p.active = goroutines + 1
            defer p.release()
            if p.queue.TryPut(job) {
                return nil
            }
            p.dropped++
            /* go p.overflow(job) is disabled */
            go p.spill(job)
            return nil
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func fanOut(ctx context.Context, items []Item) error {
            g, ctx := errgroup.WithContext(ctx)
            results := make([]string, len(items))
            for i, it := range items {
                i, it := i, it
                g.Go(func() error {
                    results[i] = process(ctx, it)
                    return nil
                })
            }
            go watchdog(ctx)
            go func() {
                <-ctx.Done()
                cleanup()
            }()
            summary := "go summary()"
            _ = summary
            go report(results)
            return nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# cleanup: a site that destroys state or releases a held resource: Close(), the close builtin, delete, clear, a defer opener.
# Not a declaration of a Close method, Unlock (sync_locks'), or an identifier.
# ---------------------------------------------------------------------------------------------------------------------
CASES["cleanup"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func shut(f *os.File) {
            f.Close()
        }
        """,
    ),
    C(
        "p2",
        "P2_defer_opener",
        1,
        r"""
        func work() {
            defer finish()
            step1()
            step2()
        }
        """,
    ),
    C(
        "p3",
        "P3_close_builtin",
        1,
        r"""
        func produce(n int) <-chan int {
            ch := make(chan int)
            go func() {
                for i := range n {
                    ch <- i
                }
                close(ch)
            }()
            return ch
        }
        """,
    ),
    C(
        "p4",
        "P4_delete_and_clear",
        2,
        r"""
        func evict(cache map[string]int, key string) {
            delete(cache, key)
            if len(cache) > 100 {
                clear(cache)
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func closeBoth(a, b io.Closer) {
            a.Close(); b.Close()
        }
        """,
    ),
    C(
        "p6",
        "P6_defer_literal",
        1,
        r"""
        func guarded(conn *Conn) error {
            defer func() {
                report()
            }()
            return conn.Send()
        }
        """,
    ),
    C(
        "p7",
        "P7_defer_close_one_statement",
        1,
        r"""
        func read(name string) (string, error) {
            f, err := os.Open(name)
            if err != nil {
                return "", err
            }
            defer f.Close()
            b, err := io.ReadAll(f)
            return string(b), err
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(f *os.File) {
            // f.Close()
            use(f) // defer f.Close()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(f *os.File) {
            /*
               close(ch)
               delete(m, k)
               defer cleanup()
            */
            use(f)
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "f.Close() // defer cleanup()"
            b := `close(ch); delete(m, k)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(s *Stream) bool {
            closed := s.Closed()
            isClosed := closed
            deleteCount := 1
            cleanup := 2
            closer := 3
            return isClosed && deleteCount+cleanup+closer > 0
        }
        """,
    ),
    C(
        "f5",
        "F5_unlock_is_sync_locks",
        0,
        r"""
        func release(mu *Locker, wg *Waiter) {
            mu.Unlock()
            wg.Done()
            r := recover()
            _ = r
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others() {
            go worker()
            time.Sleep(time.Second)
            fmt.Println("x")
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func read() {
            f, _ := os.Open("x")
            defer f.Close()
            close(ch)
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_declaration_of_close",
        0,
        r"""
        func (c *Conn) Close() error {
            c.open = false
            return nil
        }

        func (c *Conn) Reset() {
            c.open = true
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func archive(src, dst string) error {
            // defer in.Close() used to live here
            in, err := os.Open(src)
            if err != nil {
                return err
            }
            out, err := os.Create(dst)
            if err != nil {
                in.Close()
                return err
            }
            note := "out.Close()"
            _ = note
            if _, err := io.Copy(out, in); err != nil {
                out.Close()
                return err
            }
            closed := true
            _ = closed
            return in.Close()
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        func (c *Cache) Sweep(now int64) int {
            removed := 0
            c.mu.Lock()
            for k, e := range c.items {
                if e.expires < now {
                    delete(c.items, k)
                    removed++
                }
            }
            c.mu.Unlock()
            msg := "delete(c.items, k)"
            _ = msg
            /* clear(c.items) when empty */
            if len(c.items) == 0 {
                c.items = make(map[string]entry)
            }
            return removed
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        func pipeline(in <-chan int) <-chan int {
            out := make(chan int)
            done := make(chan struct{})
            defer finish()
            go func() {
                for v := range in {
                    out <- v * 2
                }
                close(out)
            }()
            tmp := map[int]bool{1: true}
            delete(tmp, 1)
            text := "close(out)"
            _ = text
            return out
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# sync_locks: acquire, release or wrap a mutual-exclusion or atomic-ordering primitive: Lock / Unlock / RLock / RUnlock /
# TryLock, sync/atomic operations. Not a WaitGroup, a channel, or the word in an identifier.
# ---------------------------------------------------------------------------------------------------------------------
CASES["sync_locks"] = [
    C(
        "p1",
        "P1_lock_unlock",
        2,
        r"""
        func (c *Counter) Inc() {
            c.mu.Lock()
            c.n++
            c.mu.Unlock()
        }
        """,
    ),
    C(
        "p2",
        "P2_defer_unlock",
        2,
        r"""
        func (c *Cache) Get(k string) (string, bool) {
            c.mu.Lock()
            defer c.mu.Unlock()
            v, ok := c.items[k]
            return v, ok
        }
        """,
    ),
    C(
        "p3",
        "P3_read_write_lock",
        2,
        r"""
        func (c *Cache) Peek(k string) string {
            c.rw.RLock()
            v := c.items[k]
            c.rw.RUnlock()
            return v
        }
        """,
    ),
    C(
        "p4",
        "P4_atomic_operations",
        3,
        r"""
        func bump(n *int64, flag *int32) int64 {
            atomic.AddInt64(n, 1)
            if atomic.CompareAndSwapInt32(flag, 0, 1) {
                return 0
            }
            return atomic.LoadInt64(n)
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func both(a, b *Gate) {
            a.Lock(); b.Lock()
        }
        """,
    ),
    C(
        "p6",
        "P6_try_lock",
        1,
        r"""
        func (j *Job) tryStart() bool {
            if j.mu.TryLock() {
                return true
            }
            return false
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(c *Counter) {
            // c.mu.Lock()
            c.n++ // c.mu.Unlock()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(c *Counter) {
            /*
               c.mu.Lock()
               atomic.AddInt64(&c.n, 1)
               c.mu.Unlock()
            */
            c.n++
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "mu.Lock() // mu.Unlock()"
            b := `atomic.AddInt64(&n, 1)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(s *State) int {
            lockCount := 1
            unlocked := true
            isLocked := !unlocked
            blockSize := 4
            mutexName := "m"
            if isLocked {
                lockCount++
            }
            return lockCount + blockSize + len(mutexName) + s.atomicity
        }
        """,
    ),
    C(
        "f5",
        "F5_waits_and_channels",
        0,
        r"""
        func join(wg *Waiter, done chan struct{}, ctx context.Context) {
            wg.Wait()
            wg.Done()
            <-done
            <-ctx.Done()
            close(done)
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others() {
            go worker()
            time.Sleep(time.Second)
            defer cleanup()
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func (c *Counter) Inc() {
            c.mu.Lock()
            defer c.mu.Unlock()
            atomic.AddInt64(&c.n, 1)
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        type Gate struct{ open bool }

        func (g *Gate) Lock() {
            g.open = false
        }

        func (g *Gate) Unlock() {
            g.open = true
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func (b *Bank) Transfer(from, to string, amt int) error {
            // b.mu.Lock() is held for the whole move
            b.mu.Lock()
            defer b.mu.Unlock()
            src, ok := b.accounts[from]
            if !ok {
                return errors.New("no such account")
            }
            dst := b.accounts[to]
            note := "mu.Unlock()"
            _ = note
            lockCount := 0
            if src.balance < amt {
                return errors.New("insufficient")
            }
            src.balance -= amt
            dst.balance += amt
            atomic.AddInt64(&b.moved, int64(amt))
            lockCount++
            _ = lockCount
            return nil
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        func (s *Stats) Snapshot() map[string]int {
            s.rw.RLock()
            out := make(map[string]int, len(s.counts))
            for k, v := range s.counts {
                out[k] = v
            }
            s.rw.RUnlock()
            /* s.rw.Lock() would block writers */
            wg := s.pending
            wg.Wait()
            var total int64
            total = atomic.LoadInt64(&s.total)
            out["total"] = int(total)
            return out
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        func (q *Queue) Pop() (int, bool) {
            q.mu.Lock()
            if len(q.items) == 0 {
                q.mu.Unlock()
                return 0, false
            }
            v := q.items[0]
            q.items = q.items[1:]
            hint := "q.mu.Unlock()"
            _ = hint
            unlocked := true
            _ = unlocked
            q.mu.Unlock()
            return v, true
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# state_mutation: a statement that writes a new value into state that already exists: reassignment (plain, compound, ++/--),
# an element, field or pointer write, a tuple assignment (one statement, one hit), `s = append(s, x)` (one hit). Not a
# declaration (`:=`, var, const), a comparison, a keyed literal field, or a blank-identifier discard.
# ---------------------------------------------------------------------------------------------------------------------
CASES["state_mutation"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func reset(n int) int {
            n = 5
            return n
        }
        """,
    ),
    C(
        "p2",
        "P2_compound_and_incdec",
        3,
        r"""
        func tally(xs []int) (int, int) {
            total := 0
            count := 0
            for _, x := range xs {
                total += x
                count++
            }
            total = total * 2
            return total, count
        }
        """,
    ),
    C(
        "p3",
        "P3_element_writes",
        2,
        r"""
        func fill(m map[string]int, arr []int) {
            m["a"] = 1
            arr[0] = 0
        }
        """,
    ),
    C(
        "p4",
        "P4_field_and_pointer",
        2,
        r"""
        func update(p *Point, q *int) {
            p.X = 10
            *q = 20
        }
        """,
    ),
    C(
        "p5",
        "P5_slice_reassign",
        2,
        r"""
        func push(s []int, v int) []int {
            s = append(s, v)
            s = s[1:]
            return s
        }
        """,
    ),
    C(
        "p6",
        "P6_tuple_assignment",
        2,
        r"""
        func reverse(s []int) {
            i, j := 0, len(s)-1
            for i < j {
                s[i], s[j] = s[j], s[i]
                i, j = i+1, j-1
            }
        }
        """,
    ),
    C(
        "p7",
        "P7_two_on_one_line",
        2,
        r"""
        func step(a, b int) (int, int) {
            a++; b--
            return a, b
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(x int) int {
            // x = 5
            y := x // y++
            return y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(x int) int {
            /*
               x += 1
               m["a"] = 2
               p.X = 3
            */
            return x
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "x = 5; n++; m[k] = v // p.X = 1"
            b := `total += 1`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_keyed_literal",
        0,
        r"""
        func build() Config {
            return Config{
                Name: "x",
                Port: 8080,
                Tags: map[string]string{"a": "b"},
            }
        }
        """,
    ),
    C(
        "f5",
        "F5_comparisons",
        0,
        r"""
        func cmp(a, b int, p *Point) bool {
            return a == b || a != b || a <= b || a >= b || p.X == 1
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(s string) {
            time.Sleep(time.Second)
            fmt.Println(s)
            go worker()
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        x = 5
        total += x
        s = append(s, v)
        count++
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_declarations",
        0,
        r"""
        func declare() int {
            x := 5
            var y = 6
            var z int
            const w = 7
            a, b := 1, 2
            _ = z
            return x + y + w + a + b
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        func (c *Counter) Observe(v int) {
            // c.n = 0 would reset the counter, so it is left out
            if v < 0 {
                return
            }
            c.n++
            c.sum += v
            note := "c.max = v"
            _ = note
            if v > c.max {
                c.max = v
            }
            same := v == c.last
            _ = same
            c.hist[v%10] = c.n
            snapshot := Counter{n: c.n, sum: c.sum}
            _ = snapshot
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func merge(dst map[string]int, srcs []map[string]int) int {
            added := 0
            total := 0
            for _, src := range srcs {
                for k, v := range src {
                    if _, ok := dst[k]; !ok {
                        dst[k] = v
                        added++
                    }
                    check := v == 0
                    _ = check
                }
            }
            /* total = total + added */
            label := "dst[k] = v"
            _ = label
            return added + total
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func parse(data []byte) (int, error) {
            pos := 0
            lines := 0
            var buf []byte
            for pos < len(data) {
                c := data[pos]
                pos++
                if c == '\n' {
                    lines++
                    continue
                }
                buf = append(buf, c)
            }
            msg := "pos = 0"
            if len(buf) == 0 {
                return 0, errors.New(msg)
            }
            buf[0] = ' '
            return lines, nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# reflection_metaprogramming: a call that inspects or alters the program's own structure at run time: the reflect package
# (TypeOf, ValueOf, DeepEqual, New, and the Value / Type methods). Not a type assertion, a type switch or %T formatting.
# ---------------------------------------------------------------------------------------------------------------------
CASES["reflection_metaprogramming"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func kind(x any) reflect.Type {
            return reflect.TypeOf(x)
        }
        """,
    ),
    C(
        "p2",
        "P2_valueof_and_typeof",
        2,
        r"""
        func describe(x any) string {
            rv := reflect.ValueOf(x)
            rt := reflect.TypeOf(x)
            if x == nil {
                return ""
            }
            return fmt.Sprint(rv, rt)
        }
        """,
    ),
    C(
        "p3",
        "P3_deepequal",
        1,
        r"""
        func same(a, b []int) bool {
            return reflect.DeepEqual(a, b)
        }
        """,
    ),
    C(
        "p4",
        "P4_constructor_multiline",
        2,
        r"""
        func clone(proto any) any {
            inst := reflect.New(
                reflect.TypeOf(proto),
            )
            return inst
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func sameType(a, b any) bool {
            return reflect.TypeOf(a) == reflect.TypeOf(b)
        }
        """,
    ),
    C(
        "p6",
        "P6_value_methods",
        4,
        r"""
        func fill(v reflect.Value) int {
            f := v.FieldByName("ID")
            if f.CanSet() {
                f.SetInt(7)
            }
            return v.NumField()
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(x any) any {
            // t := reflect.TypeOf(x)
            y := x // reflect.ValueOf(y)
            return y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(x any) any {
            /*
               reflect.DeepEqual(a, b)
               v.FieldByName("x")
            */
            return x
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "reflect.TypeOf(x) // reflect.ValueOf(y)"
            b := `reflect.DeepEqual(a, b)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(r *Registry) int {
            reflection := 1
            reflector := 2
            typeOf := 3
            valueOf := 4
            return reflection + reflector + typeOf + valueOf + r.kinds
        }
        """,
    ),
    C(
        "f5",
        "F5_assertions_and_type_switch",
        0,
        r"""
        func inspect(v any) string {
            if s, ok := v.(string); ok {
                return s
            }
            switch x := v.(type) {
            case int:
                return strconv.Itoa(x)
            }
            return fmt.Sprintf("%T", v)
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(s string) {
            time.Sleep(time.Second)
            go worker()
            fmt.Println(s)
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        t := reflect.TypeOf(x)
        v := reflect.ValueOf(x)
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        type valueOf struct{ v any }

        func TypeOf(x any) string {
            return "unknown"
        }

        func DeepEqual(a, b int) bool {
            return a == b
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        1,
        r"""
        func fieldNames(x any) []string {
            // reflect.TypeOf(x) is called once below
            t := reflect.TypeOf(x)
            if t == nil {
                return nil
            }
            var out []string
            for i := 0; i < 3; i++ {
                out = append(out, strconv.Itoa(i))
            }
            note := "reflect.ValueOf(x)"
            out = append(out, note)
            reflection := len(out)
            _ = reflection
            if s, ok := x.(string); ok {
                out = append(out, s)
            }
            return out
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func equalAll(items [][]int) bool {
            if len(items) < 2 {
                return true
            }
            first := items[0]
            for _, it := range items[1:] {
                if !reflect.DeepEqual(first, it) {
                    return false
                }
            }
            /* reflect.ValueOf(first) is not needed */
            typeOf := 0
            _ = typeOf
            label := `reflect.TypeOf(first)`
            _ = label
            return reflect.DeepEqual(first, items[len(items)-1])
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        5,
        r"""
        func setDefaults(cfg any) {
            v := reflect.ValueOf(cfg).Elem()
            for i := 0; i < v.NumField(); i++ {
                f := v.Field(i)
                if f.IsZero() {
                    continue
                }
            }
            msg := "v.FieldByName(name)"
            _ = msg
            kind := 0
            _ = kind
            fmt.Println(kind)
            fmt.Println(len(msg))
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# generics: a type-parameter list on a declaration or an instantiation (Go 1.18 square-bracket form). Not an index, an
# array or slice type, a map type, or `any` / `comparable` used as plain types.
# ---------------------------------------------------------------------------------------------------------------------
CASES["generics"] = [
    C(
        "p1",
        "P1_generic_func",
        1,
        r"""
        func First[T any](xs []T) T {
            return xs[0]
        }
        """,
    ),
    C(
        "p2",
        "P2_generic_type",
        1,
        r"""
        type Stack[T any] struct {
            items []T
        }
        """,
    ),
    C(
        "p3",
        "P3_multi_param_constraints",
        1,
        r"""
        func Map[T, U any](xs []T, f func(T) U) []U {
            out := make([]U, 0, len(xs))
            for _, x := range xs {
                out = append(out, f(x))
            }
            return out
        }
        """,
    ),
    C(
        "p4",
        "P4_explicit_instantiation",
        2,
        r"""
        func use() {
            s := Stack[int]{}
            out := Map[int, string]([]int{1, 2}, strconv.Itoa)
            _, _ = s, out
        }
        """,
    ),
    C(
        "p5",
        "P5_constraint_interface",
        2,
        r"""
        type Number interface {
            ~int | ~int64 | ~float64
        }

        func Sum[N Number](xs []N) N {
            var s N
            for _, x := range xs {
                s += x
            }
            return s
        }

        func Max[N Number](a, b N) N {
            if a > b {
                return a
            }
            return b
        }
        """,
    ),
    C(
        "p6",
        "P6_generic_type_with_constraint",
        4,
        r"""
        type Pair[K comparable, V any] struct {
            Key K
            Val V
        }

        func NewPair[K comparable, V any](k K, v V) Pair[K, V] {
            return Pair[K, V]{Key: k, Val: v}
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func plain(xs []int) int {
            // func First[T any](xs []T) T
            return xs[0] // Stack[int]{}
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func plain(xs []int) int {
            /*
               type Pair[K comparable, V any] struct{}
               Map[int, string](xs, f)
            */
            return xs[0]
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "func First[T any](xs []T) T // Stack[int]"
            b := `type Pair[K comparable, V any] struct{}`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Config) int {
            anyValue := 1
            comparableCount := 2
            generic := 3
            typeParam := 4
            return anyValue + comparableCount + generic + typeParam + c.constraints
        }
        """,
    ),
    C(
        "f5",
        "F5_index_array_map_types",
        0,
        r"""
        func shapes(xs []int, m map[string][]int, grid [3][3]int, i, j int) int {
            a := xs[i]
            b := m["k"][j]
            c := grid[i][j]
            d := make([]string, 3)
            e := [5]int{1, 2, 3}
            f := xs[i:j]
            return a + b + c + len(d) + e[0] + len(f)
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(xs []int) {
            sort.Ints(xs)
            go worker()
            time.Sleep(time.Second)
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func Map[T, U any](xs []T, f func(T) U) []U { return nil }
        type Stack[T any] struct{ items []T }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_non_generic_lookalikes",
        0,
        r"""
        func Map(xs []int, f func(int) string) []string {
            var v any = xs
            var cmp comparable_ = 0
            _, _ = v, cmp
            return nil
        }

        type Stack struct {
            items []int
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        // Filter keeps the elements for which keep is true; Filter[T any] in prose.
        func Filter[T any](xs []T, keep func(T) bool) []T {
            var out []T
            for _, x := range xs {
                if keep(x) {
                    out = append(out, x)
                }
            }
            return out
        }

        func evens(nums []int) []int {
            note := "Filter[int]"
            _ = note
            return Filter[int](nums, func(n int) bool { return n%2 == 0 })
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        func histogram(words []string, buckets [4]int) map[int][]string {
            out := make(map[int][]string)
            for _, w := range words {
                n := len(w)
                idx := buckets[n%4]
                out[idx] = append(out[idx], w)
            }
            /* type Bag[T any] struct is not used here */
            top := words[0:2]
            _ = top
            fmt.Println(len(top))
            return out
        }

        type Set[T comparable] map[T]struct{}
        """,
    ),
    C(
        "m3",
        "M_mixed",
        6,
        r"""
        type Cache[K comparable, V any] struct {
            items map[K]V
            order []K
        }

        func NewCache[K comparable, V any](n int) *Cache[K, V] {
            return &Cache[K, V]{items: make(map[K]V, n)}
        }

        func (c *Cache[K, V]) Get(k K) (V, bool) {
            v, ok := c.items[k]
            return v, ok
        }

        func (c *Cache[K, V]) Len() int {
            return len(c.items)
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# explicit_casts: a site that converts a value's type explicitly: a Go conversion T(x) (numeric, string, []byte, named and
# qualified types, unsafe.Pointer). Not a function call, a type name in a declaration, or a composite literal.
# ---------------------------------------------------------------------------------------------------------------------
CASES["explicit_casts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func toInt(x float64) int {
            return int(x)
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic_mean",
        2,
        r"""
        func mean(xs []int) float64 {
            sum := 0
            for _, x := range xs {
                sum += x
            }
            return float64(sum) / float64(len(xs))
        }
        """,
    ),
    C(
        "p3",
        "P3_string_and_bytes",
        2,
        r"""
        func roundTrip(s string, b []byte) (string, []byte) {
            return string(b), []byte(s)
        }
        """,
    ),
    C(
        "p4",
        "P4_nested",
        2,
        r"""
        func widen(x uint32) int64 {
            return int64(uint64(x))
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func add8(a, b int) uint8 {
            return uint8(a) + uint8(b)
        }
        """,
    ),
    C(
        "p6",
        "P6_qualified_types",
        2,
        r"""
        func wait(n int, raw []byte) (time.Duration, net.IP) {
            return time.Duration(n), net.IP(raw)
        }
        """,
    ),
    C(
        "p7",
        "P7_unsafe_pointer",
        2,
        r"""
        func addr(p *int) uintptr {
            return uintptr(unsafe.Pointer(p))
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func plain(x int) int {
            // y := int(x)
            return x // float64(x)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func plain(x int) int {
            /*
               string(b)
               uint8(a) + uint8(b)
            */
            return x
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "int(x) // float64(y)"
            b := `string(b) []byte(s)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Config) int {
            intValue := 1
            float64Count := 2
            stringer := 3
            uint8s := 4
            return intValue + float64Count + stringer + uint8s + c.int8Count
        }
        """,
    ),
    C(
        "f5",
        "F5_calls_and_declarations",
        0,
        r"""
        func shapes(n int, name string, ratio float64) string {
            xs := make([]int, 0, n)
            xs = append(xs, len(name))
            p := new(int)
            _ = p
            ys := []byte{1, 2, 3}
            m := map[string]int{"a": 1}
            return format(xs, ys, m, ratio)
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(s string) {
            time.Sleep(time.Second)
            go worker()
            fmt.Println(s)
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        n := int(x)
        s := string(b)
        f := float64(n)
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        func toInt(x any) int {
            return 0
        }

        func stringOf(b []byte) string {
            return ""
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func percent(done, total int) string {
            // float64(done) / float64(total) would be a ratio
            if total == 0 {
                return "n/a"
            }
            ratio := float64(done) * 100 / float64(total)
            note := "int(ratio)"
            _ = note
            whole := make([]int, 1)
            whole[0] = len(note)
            label := strconv.Itoa(int(ratio))
            _ = label
            if done > total {
                return "over"
            }
            return label + "%"
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func checksum(data []byte, seed uint32) uint32 {
            sum := seed
            for _, b := range data {
                sum = sum*31 + uint32(b)
            }
            /* uint8(sum) is not taken here */
            count := len(data)
            label := "string(data)"
            _ = label
            if count > 0 {
                sum = sum / uint32(count)
            }
            if sum == 0 {
                sum = 1
            }
            return sum
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func fromWire(raw []byte, scale float64) (string, int64, time.Duration) {
            name := string(raw[:4])
            n := int64(binary.BigEndian.Uint32(raw[4:8]))
            doc := "[]byte(name)"
            _ = doc
            ms := time.Duration(float64(n) * scale)
            keep := len(name) > 0
            if !keep {
                return "", 0, 0
            }
            if n < 0 {
                n = 0
            }
            if ms < 0 {
                ms = 0
            }
            return name, n, ms
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# telemetry: a call that records a log line, metric or trace through a logging or observability framework: the log and slog
# packages, a logger's Info / Error methods, a metric's Inc / Observe, a span's methods. Not a bare fmt print (debug_prints).
# ---------------------------------------------------------------------------------------------------------------------
CASES["telemetry"] = [
    C(
        "p1",
        "P1_log_package",
        1,
        r"""
        func started() {
            log.Println("server started")
        }
        """,
    ),
    C(
        "p2",
        "P2_slog",
        1,
        r"""
        func listen(port int) {
            addr := ":" + strconv.Itoa(port)
            slog.Info("listening", "addr", addr)
            serve(addr)
        }
        """,
    ),
    C(
        "p3",
        "P3_logger_method",
        1,
        r"""
        func (s *Service) fail(err error) {
            s.logger.Errorf("request failed: %v", err)
        }
        """,
    ),
    C(
        "p4",
        "P4_metrics",
        2,
        r"""
        func record(d time.Duration) {
            requests.Inc()
            latency.Observe(d.Seconds())
        }
        """,
    ),
    C(
        "p5",
        "P5_tracing",
        2,
        r"""
        func handle(ctx context.Context) {
            ctx, span := tracer.Start(ctx, "handle")
            work(ctx)
            span.End()
        }
        """,
    ),
    C(
        "p6",
        "P6_two_on_one_line",
        2,
        r"""
        func pair(a, b string) {
            log.Print(a); log.Print(b)
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func quiet(x int) int {
            // log.Println(x)
            return x // slog.Info("x")
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func quiet(x int) int {
            /*
               logger.Errorf("bad %d", x)
               requests.Inc()
            */
            return x
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "log.Println(x) // slog.Info(y)"
            b := `span.End(); requests.Inc()`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Config) int {
            logLevel := 1
            catalog := 2
            analogy := 3
            epilogue := 4
            return logLevel + catalog + analogy + epilogue + c.blogPosts
        }
        """,
    ),
    C(
        "f5",
        "F5_plain_prints_and_errors",
        0,
        r"""
        func plain(w io.Writer, n int) error {
            fmt.Println("n =", n)
            fmt.Fprintf(w, "n=%d\n", n)
            return errors.New("plain")
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others() {
            go worker()
            time.Sleep(time.Second)
            mu.Lock()
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func main() {
            log.Println("hi")
            slog.Info("x")
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        type Logger struct{}

        func (l *Logger) Info(msg string) {}

        func logf(format string, args ...any) {}
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func importRows(rows []Row) (int, error) {
            // log.Println(len(rows)) was here before slog
            slog.Info("import started", "rows", len(rows))
            ok := 0
            for _, r := range rows {
                if err := store(r); err != nil {
                    logger.Warnf("skip row %d: %v", r.ID, err)
                    continue
                }
                ok++
            }
            fmt.Println("imported", ok)
            note := "log.Printf(done)"
            _ = note
            imported.Inc()
            return ok, nil
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
            ctx, span := tracer.Start(r.Context(), "serve")
            defer span.End()
            logCount := 1
            _ = logCount
            /* s.logger.Info("request") is too chatty */
            body, err := io.ReadAll(r.Body)
            if err != nil {
                http.Error(w, "bad body", 400)
                return
            }
            fmt.Fprintf(w, "%d bytes", len(body))
            s.handle(ctx, body)
            s.count = len(body)
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        func worker(jobs <-chan Job) {
            for j := range jobs {
                start := time.Now()
                err := j.Run()
                elapsed := time.Since(start)
                jobDuration.Observe(elapsed.Seconds())
                if err != nil {
                    log.Printf("job %s failed: %v", j.ID, err)
                    jobErrors.Inc()
                    continue
                }
                fmt.Println("done", j.ID)
            }
            msg := "slog.Info(done)"
            _ = msg
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# test: a site that engages the testing framework: a Test / Benchmark / TestMain declaration (one site per declaration),
# t.Run, and a testify assert / require call. Not a lookalike name without the framework, and not a plain runtime check.
# ---------------------------------------------------------------------------------------------------------------------
CASES["test"] = [
    C(
        "p1",
        "P1_test_declaration",
        1,
        r"""
        func TestAdd(t *testing.T) {
            got := add(1, 2)
            _ = got
        }
        """,
    ),
    C(
        "p2",
        "P2_subtests",
        3,
        r"""
        func TestSign(t *testing.T) {
            t.Run("negative", func(t *testing.T) {
                sign(-1)
            })
            t.Run("positive", func(t *testing.T) {
                sign(1)
            })
        }
        """,
    ),
    C(
        "p3",
        "P3_testify_assertions",
        4,
        r"""
        func TestParse(t *testing.T) {
            n, err := parse("7")
            require.NoError(t, err)
            assert.Equal(t, 7, n)
            assert.True(t, n > 0)
        }
        """,
    ),
    C(
        "p4",
        "P4_benchmark",
        1,
        r"""
        func BenchmarkAdd(b *testing.B) {
            for i := 0; i < b.N; i++ {
                add(1, 2)
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        3,
        r"""
        func TestPair(t *testing.T) {
            assert.Equal(t, 1, a()); assert.Equal(t, 2, b())
        }
        """,
    ),
    C(
        "p6",
        "P6_test_main",
        1,
        r"""
        func TestMain(m *testing.M) {
            setup()
            code := m.Run()
            teardown()
            _ = code
        }
        """,
    ),
    C(
        "p7",
        "P7_framework_named_in_helper",
        1,
        r"""
        func newTempDir(tb testing.TB) string {
            return "/tmp/x"
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func helper(x int) int {
            // func TestAdd(t *testing.T) { assert.Equal(t, 1, x) }
            return x // require.NoError(t, err)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func helper(x int) int {
            /*
               func TestAdd(t *testing.T) {
                   t.Run("x", nil)
               }
            */
            return x
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "func TestAdd(t *testing.T) // assert.Equal(t, 1, 1)"
            b := `t.Run("x", func(t *testing.T) {})`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Config) int {
            testCount := 1
            latest := 2
            contest := 3
            assertion := 4
            return testCount + latest + contest + assertion + c.attest
        }
        """,
    ),
    C(
        "f5",
        "F5_test_prefixed_non_test",
        0,
        r"""
        func Testament(name string) string {
            return "last will of " + name
        }

        func Testimonial(n int) int {
            if n < 0 {
                return 0
            }
            return n
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others() {
            go worker()
            time.Sleep(time.Second)
            fmt.Println("x")
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func sample() string {
            return `
        func TestAdd(t *testing.T) {
            assert.Equal(t, 3, add(1, 2))
            t.Run("x", func(t *testing.T) {})
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_user_helper_declaration",
        0,
        r"""
        func assertEqual(a, b int) bool {
            return a == b
        }

        func checkFixture(n int) int {
            return n
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        func TestTransfer(t *testing.T) {
            // assert.Equal(t, 0, 1) was the first draft
            bank := newBank()
            err := bank.Transfer("a", "b", 10)
            require.NoError(t, err)
            note := "func TestOther(t *testing.T)"
            _ = note
            assert.Equal(t, 90, bank.Balance("a"))
            testCount := 2
            _ = testCount
            t.Run("insufficient", func(t *testing.T) {
                err := bank.Transfer("a", "b", 1000)
                _ = err
            })
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func BenchmarkSum(b *testing.B) {
            xs := make([]int, 100)
            for i := range xs {
                xs[i] = i
            }
            /* assert.Equal(t, 1, 1) is not for benchmarks */
            xs[0] = 1
            for i := 0; i < b.N; i++ {
                sum(xs)
            }
            latest := sum(xs)
            _ = latest
            note := "t.Run(x)"
            _ = note
            assert.NotZero(b, latest)
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        1,
        r"""
        func Testament(n int) int {
            // func TestX(t *testing.T) is how tests are named
            total := 0
            for i := 0; i < n; i++ {
                total += i
            }
            doc := "require.NoError(t, err)"
            _ = doc
            if total < 0 {
                return 0
            }
            return total
        }

        func TestTotal(t *testing.T) {
            _ = Testament(3)
        }
        """,
    ),
]


# Cases added after the first run (independent blind review): reported as added_after_run, not in the headline score.
ADDED.setdefault("concurrency", []).append(
    C(
        "a1",
        "A_go_in_switch",
        2,
        r"""
func route(kind int) {
    switch kind {
    case 1:
        go handle()
    default:
        go idle()
    }
}
""",
    )
)
ADDED.setdefault("cleanup", []).append(
    C(
        "a1",
        "A_defer_cancel",
        1,
        r"""
func run(ctx context.Context) {
    ctx, cancel := context.WithCancel(ctx)
    defer cancel()
    use(ctx)
}
""",
    )
)
ADDED.setdefault("sync_locks", []).append(
    C(
        "a1",
        "A_atomic_store_swap",
        2,
        r"""
func swap(p *int32) {
    atomic.StoreInt32(p, 1)
    atomic.SwapInt32(p, 2)
}
""",
    )
)
ADDED.setdefault("state_mutation", []).append(
    C(
        "a1",
        "A_shift_xor_mod_assign",
        3,
        r"""
func mix(x uint32) uint32 {
    x <<= 3
    x ^= 0xff
    x %= 7
    return x
}
""",
    )
)
ADDED.setdefault("reflection_metaprogramming", []).append(
    C(
        "a1",
        "A_reflect_builders",
        4,
        r"""
func build(t reflect.Type) reflect.Value {
    s := reflect.MakeSlice(reflect.SliceOf(t), 0, 4)
    return reflect.Append(s, reflect.Zero(t))
}
""",
    )
)
ADDED.setdefault("generics", []).append(
    C(
        "a1",
        "A_instantiated_types",
        2,
        r"""
func mk() {
    var s Set[string]
    m := map[string]Stack[int]{}
    _, _ = s, m
}
""",
    )
)
ADDED.setdefault("explicit_casts", []).append(
    C(
        "a1",
        "A_builtin_calls",
        0,
        r"""
func builtins(xs []int) int {
    n := len(xs)
    c := cap(xs)
    m := max(n, c)
    return min(m, 3)
}
""",
    )
)
ADDED.setdefault("telemetry", []).append(
    C(
        "a1",
        "A_zap_logger_chain",
        2,
        r"""
func boot(l *zap.Logger) {
    l.Info("up")
    l.With(zap.String("k", "v")).Warn("hot")
}
""",
    )
)
ADDED.setdefault("test", []).append(
    C(
        "a1",
        "A_test_prefix_no_testing_param",
        0,
        r"""
func TestConnection(host string) bool {
    return host != ""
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
    """Every snippet parses with the tree-sitter Go grammar (the language's own parser; no syntax error node)."""
    assert not get_parser("go").parse(code.encode("utf-8")).root_node.has_error


@pytest.mark.parametrize("fam,cid,k,code", _params())
def test_planted_count(fam, cid, k, code):
    assert run_snippet(LANGUAGE, fam, code) == k
