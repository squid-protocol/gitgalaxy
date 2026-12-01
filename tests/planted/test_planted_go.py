# ruff: noqa: S101, ARG001
"""SOP-004 planted-construct case sets for Go: the thirteen families that already have a parser score (calibration).

Protocol: docs/agents/planted-test-protocol.md (SOP-004-v1). Every snippet parses with the tree-sitter Go grammar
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


_Q1 = "owner-question: args unit -- equations['args'] counts parameter lists (func f() reads 1), the per-function arity counts parameters (the parser oracle's unit)"
_Q2 = "owner-question: does `else if` count as one arm (like elif) or two (else + if)? engine reads 2 per else-if"
_Q3 = "owner-question: is runtime.Goexit() a panic/abort site (it ends the goroutine)?"
XFAIL: dict[tuple[str, str], str] = {
    ("args", "a1"): _Q1,
    ("closures", "a1"): _u(9805),
    ("decorators", "a1"): _u(9806),
    ("panics_and_aborts", "a1"): _u(9812),
    ("regex_execution", "a1"): _u(9813),
    ("time_date_logic", "a1"): _u(9815),
    ("args", "p1"): _Q1,
    ("args", "p2"): _Q1,
    ("args", "p3"): _Q1,
    ("args", "p4"): _Q1,
    ("args", "p5"): _Q1,
    ("args", "f1"): _Q1,
    ("args", "f2"): _Q1,
    ("args", "f4"): _Q1,
    ("args", "f5"): _Q1,
    ("args", "f6"): _Q1,
    ("args", "m1"): _Q1,
    ("args", "m2"): _Q1,
    ("args", "m3"): _Q1,
    ("args", "f3"): _u(9830) + "; " + _Q1,
    ("args", "f7"): _u(9830) + "; " + _Q1,
    ("branch", "p7"): _Q2,
    ("bitwise_ops", "p4"): _u(9804),
    ("closures", "p1"): _u(9805),
    ("closures", "p4"): _u(9805),
    ("closures", "p6"): _u(9805),
    ("debug_prints", "p6"): _u(9810),
    ("debug_prints", "f8"): _u(9811),
    ("decorators", "p1"): _u(9806),
    ("decorators", "p2"): _u(9806),
    ("decorators", "p3"): _u(9806),
    ("decorators", "p4"): _u(9806),
    ("decorators", "p5"): _u(9806),
    ("decorators", "m1"): _u(9806),
    ("decorators", "m2"): _u(9806),
    ("decorators", "m3"): _u(9806),
    ("doc", "p2"): _u(9807),
    ("doc", "f1"): _u(9807),
    ("doc", "f2"): _u(9807),
    ("doc", "f4"): _u(9807),
    ("doc", "f5"): _u(9807),
    ("doc", "f6"): _u(9807),
    ("doc", "m1"): _u(9807),
    ("doc", "m2"): _u(9807),
    ("doc", "m3"): _u(9807),
    ("doc", "p3"): _u(9808),
    ("doc", "f7"): _u(9809),
    ("io", "p6"): _u(9810),
    ("panics_and_aborts", "p3"): _u(9812),
    ("panics_and_aborts", "m2"): _u(9812),
    ("panics_and_aborts", "p6"): _u(9812) + "; " + _Q3,
    ("regex_execution", "p4"): _u(9813),
    ("regex_execution", "p6"): _u(9813),
    ("regex_execution", "m1"): _u(9813),
    ("regex_execution", "m2"): _u(9813),
    ("regex_execution", "m3"): _u(9813),
    ("thread_sleeps", "p7"): _u(9810),
    ("thread_sleeps", "f5"): _u(9814),
    ("thread_sleeps", "m2"): _u(9814),
    ("time_date_logic", "p4"): _u(9815),
    ("time_date_logic", "p7"): _u(9815),
    ("time_date_logic", "m2"): _u(9815),
    ("time_date_logic", "m3"): _u(9815),
}

# ---------------------------------------------------------------------------------------------------------------------
# args: the parameters a callable declares (one per declared name; a receiver, results and type parameters are not parameters;
# a call's arguments are not declarations).
# ---------------------------------------------------------------------------------------------------------------------
CASES["args"] = [
    C(
        "p1",
        "P1_minimal",
        2,
        r"""
        func add(a int, b int) int {
            return a + b
        }
        """,
    ),
    C(
        "p2",
        "P2_grouped_names",
        4,
        r"""
        func Scale(x, y, z float64, factor float64) (float64, float64, float64) {
            return x * factor, y * factor, z * factor
        }
        """,
    ),
    C(
        "p3",
        "P3_variadic",
        2,
        r"""
        func Join(sep string, parts ...string) string {
            out := ""
            for i, p := range parts {
                if i > 0 {
                    out += sep
                }
                out += p
            }
            return out
        }
        """,
    ),
    C(
        "p4",
        "P4_method_multiline",
        3,
        r"""
        func (c *Client) Do(
            ctx context.Context,
            method string,
            url string,
        ) error {
            return c.send(method, url)
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        5,
        r"""
        func clamp(v, lo, hi int) int {
            if v < lo {
                return lo
            }
            if v > hi {
                return hi
            }
            return v
        }

        func isEven(n int) bool {
            return n%2 == 0
        }

        var isOdd = func(n int) bool {
            return n%2 == 1
        }
        """,
    ),
    C(
        "p6",
        "P6_generic",
        1,
        r"""
        func Keys[K comparable, V any](m map[K]V) []K {
            out := make([]K, 0, len(m))
            for k := range m {
                out = append(out, k)
            }
            return out
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func run() {
            // func hidden(a int, b int) was removed
            total := 0 // compute(total, 1, 2)
            fmt.Println(total)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func run() {
            /*
               func old(a, b int, c string) error
               func older(x int)
            */
            start()
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func usage() string {
            a := "func f(a int, b string) // not a comment"
            b := `func g(x, y int)`
            c := 'f'
            return a + b + string(c)
        }
        """,
    ),
    C(
        "f4",
        "F4_call_arguments",
        0,
        r"""
        func run() {
            a, b, c := 1, 2, 3
            result := compute(a, b, c)
            report(result, a, b)
            fmt.Println(result, a, b, c)
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        func pair() (int, error) {
            return 0, nil
        }

        func named() (n int, err error) {
            return
        }

        func Zero[T any]() T {
            var z T
            return z
        }
        """,
    ),
    C(
        "f6",
        "F6_other_declarations",
        0,
        r"""
        type Point struct {
            X, Y int
            Label string
        }

        func origin() Point {
            var lo, hi int
            const a, b = 1, 2
            return Point{X: lo + a, Y: hi + b}
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func template() string {
            return `
        func generated(a int, b int) int {
            return a + b
        }
        // func commented(x, y int)
        `
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        5,
        r"""
        // Handle forwards a request and retries on failure.
        func (s *Server) Handle(ctx context.Context, req *Request, retries int) (*Response, error) {
            var last error
            report := func(code int, msg string) {
                s.log.Printf("code=%d msg=%s", code, msg)
            }
            for attempt := 0; attempt < retries; attempt++ {
                resp, err := s.client.Do(ctx, req, attempt)
                if err == nil {
                    return resp, nil
                }
                last = err
                report(500, err.Error())
            }
            // func fallback(a, b int) is only mentioned here
            note := "func retry(a int, b int)"
            s.log.Println(note)
            return nil, fmt.Errorf("giving up after %d tries: %w", retries, last)
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        7,
        r"""
        func merge(dst, src map[string]int, overwrite bool) map[string]int {
            out := make(map[string]int, len(dst)+len(src))
            apply := func(k string, v int) {
                if _, seen := out[k]; seen && !overwrite {
                    return
                }
                out[k] = v
            }
            for k, v := range dst {
                apply(k, v)
            }
            for k, v := range src {
                apply(k, v)
            }
            return out
        }

        func (m *Merger) size(kind string, depth int) int {
            return len(kind) + depth
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        type Handler interface{ Serve() }

        /*
           func wrap(h Handler, name string) Handler
        */
        func Logging(next Handler, label string, verbose bool) Handler {
            prefix := "func(w, r) " + label
            _ = prefix
            return nil
        }

        func main() {
            h := Logging(nil, "root", true)
            serve(h, ":8080")
            fmt.Println(h)
            fmt.Println("done")
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# bitwise_ops: shift, and, or, xor, unary complement between value operands (compound assignment forms count once each).
# ---------------------------------------------------------------------------------------------------------------------
CASES["bitwise_ops"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func low(x uint32) uint32 {
            return x & 0xFF
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        7,
        r"""
        func pack(r, g, b uint32) uint32 {
            r = r & 0xFF
            g = g & 0xFF
            b = b & 0xFF
            return (r << 16) | (g << 8) | b
        }
        """,
    ),
    C(
        "p3",
        "P3_rare_forms",
        3,
        r"""
        func rare(x, y uint32) (uint32, uint32, uint32) {
            a := x ^ y
            b := ^x
            c := y >> 3
            return a, b, c
        }
        """,
    ),
    C(
        "p4",
        "P4_compound_assign",
        5,
        r"""
        func update(flags, mask uint8) uint8 {
            flags |= mask
            flags &= ^uint8(1)
            flags <<= 2
            flags ^= 0x80
            return flags
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        func twice(a, b, c uint64) uint64 {
            return a ^ b ^ c
        }
        """,
    ),
    C(
        "p6",
        "P6_bit_test",
        4,
        r"""
        func bit(x uint64, n uint) (bool, uint64) {
            on := (x>>n)&1 == 1
            mask := ^(uint64(1) << n)
            return on, mask
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func noop(x int) int {
            // x << 2 | 1
            y := x // & mask
            return y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func noop(x int) int {
            /*
               a & b ^ c << 1
               ^x | y >> 2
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
            s := "a & b << 2 | c ^ d >> 1 // not a comment"
            r := `x &^ y | ^z`
            c := '|'
            return s + r + string(c)
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(st *State) int {
            shiftLeft := 1
            bitand := 2
            orMask := 3
            return shiftLeft + bitand + orMask + st.xorCount
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        func near(ch chan int, p *int, ok bool) int {
            q := *p % 7
            r := q / 2
            s := &r
            v := <-ch
            if ok && v > 0 || !ok {
                ch <- v
            }
            return *s + v
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(a int) int {
            if a > 0 {
                time.Sleep(time.Second)
            }
            fmt.Println(a)
            return a*2 + 1 - 3/4
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func doc() string {
            return `
        mask := x & 0xFF
        shifted := x << 2
        merged := a | b ^ c
        flipped := ^x
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_type_set",
        0,
        r"""
        type Integer interface {
            ~int | ~int8 | ~int16 | ~int32 | ~int64
        }

        func Max[T Integer](a, b T) T {
            if a > b {
                return a
            }
            return b
        }
        """,
    ),
    C(
        "f9",
        "F9_shadowing",
        0,
        r"""
        func xor(a, b bool) bool {
            return a != b
        }

        func shift(items []int, by int) []int {
            return append(items[by:], items[:by]...)
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        4,
        r"""
        func checksum(data []byte, seed uint32) (uint32, int) {
            // acc & 0xFF is kept below
            acc := seed
            width := 8
            mask := uint32(0xFFFF)
            for _, b := range data {
                acc = (acc << 1) ^ uint32(b)
                acc = acc & mask
            }
            label := "a|b"
            size := 0
            total := int(acc % 255)
            if total > width && label != "" {
                size = total
            }
            stats.Record(1)
            stats.Record(2)
            return acc | mask, size
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func pickFlags(opts, defaults uint8) (uint8, string, uint8) {
            enabled := uint8(0)
            names := []string{"a", "b"}
            // enabled |= 1 << 3   (old code)
            for _, name := range names {
                if name == "a" {
                    enabled = enabled + 1
                }
            }
            has := enabled & 0x1
            note := "set & unset"
            shift := defaults * defaults
            stats.Record(1)
            stats.Record(2)
            stats.Record(3)
            p := &enabled
            return has, note, shift ^ *p
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        7,
        r"""
        func rgb565(r, g, b uint8) (uint16, string) {
            /* The text x >> 3 is just prose. */
            red := uint16(r >> 3)
            green := uint16(g >> 2)
            blue := uint16(b >> 3)
            out := (red << 11) | (green << 5)
            out = out | blue
            msg := fmt.Sprintf("packed %04x & done", out)
            bitOr := 0
            stats.Record(1)
            stats.Record(2)
            stats.Record(3)
            stats.Record(bitOr)
            return out, msg
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# branch: an if / else arm, a switch / select and its case and default arms, a loop form. Not goto, break, continue, return,
# defer, recover, && / || (short_circuit's), nor handlers.
# ---------------------------------------------------------------------------------------------------------------------
CASES["branch"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func sign(x int) int {
            if x < 0 {
                return -1
            }
            return 1
        }
        """,
    ),
    C(
        "p2",
        "P2_if_else",
        2,
        r"""
        func label(n int) string {
            var s string
            if n > 0 {
                s = "pos"
            } else {
                s = "non-pos"
            }
            s = strings.ToUpper(s)
            return s
        }
        """,
    ),
    C(
        "p3",
        "P3_switch",
        4,
        r"""
        func handle(cmd string) int {
            switch cmd {
            case "go":
                return 1
            case "stop":
                return 2
            default:
                return 0
            }
        }
        """,
    ),
    C(
        "p4",
        "P4_loop_forms",
        4,
        r"""
        func loops(xs []int, ch chan int, limit int) int {
            total := 0
            for i := 0; i < len(xs); i++ {
                total += xs[i]
            }
            for _, x := range xs {
                total += x
            }
            for total < limit {
                total *= 2
            }
            for {
                v := <-ch
                total += v
                return total
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_select",
        5,
        r"""
        func pump(ctx context.Context, in <-chan int, out chan<- int) {
            select {
            case <-ctx.Done():
                return
            case v := <-in:
                out <- v
            case out <- 0:
                return
            default:
                runtime.Gosched()
            }
        }
        """,
    ),
    C(
        "p6",
        "P6_type_switch",
        4,
        r"""
        func describe(v any) string {
            switch x := v.(type) {
            case int:
                return strconv.Itoa(x)
            case string:
                return x
            default:
                return "?"
            }
        }
        """,
    ),
    C(
        "p7",
        "P7_else_if_chain",
        4,
        r"""
        func bucket(total int) string {
            status := "tiny"
            if total > 1000 {
                status = "large"
            } else if total > 100 {
                status = "medium"
            } else if total > 10 {
                status = "small"
            } else {
                status = "tiny"
            }
            return status
        }
        """,
    ),
    C(
        "p8",
        "P8_layout",
        4,
        r"""
        func lookup(m map[string]int, k string) (int, error) {
            if v, ok := m[k]; ok {
                if v > 0 {
                    if v > 100 {
                        return 100, nil
                    }
                    return v, nil
                }
            }
            err := check(k)
            if err != nil { return 0, err }
            return 0, nil
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func noop(x int) int {
            // if x > 0 { } else { }
            y := x // switch for case default
            return y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func noop(x int) int {
            /*
               if x > 0 {
               } else {
               }
               for { select { case <-c: } }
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
            a := "if x { y } else { z } // for switch case"
            b := `for { select { default: } }`
            c := 'i'
            return a + b + string(c)
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(opts *Options) int {
            iffy := 1
            ifs := 2
            format := 3
            forecast := 4
            elseValue := 5
            switchOver := 6
            caseFold := 7
            selection := 8
            return iffy + ifs + format + forecast + elseValue + switchOver + caseFold + selection + opts.Default
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        func near(a, b bool, f func()) int {
            n := 0
            defer f()
            go notify(n)
            ok := a && b || !a
            _ = ok
            goto done
        done:
            r := recover()
            _ = r
            return n
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(a int) {
            time.Sleep(time.Second)
            fmt.Println(a)
            panic("boom")
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func doc() string {
            return `
        if x > 0 {
            return 1
        } else {
            switch y { case 1: default: }
        }
        for i := range xs {}
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        func iff(c bool, a, b int) int {
            return a - b
        }

        func switchTo(mode string) string {
            forEach := mode
            return forEach
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        6,
        r"""
        // classify buckets an order; the words if and else here are prose.
        func classify(order *Order) string {
            status := "new"
            switch {
            case order.Total > 1000:
                status = "large"
            case order.Total > 100:
                status = "medium"
            default:
                status = "small"
            }
            for _, item := range order.Items {
                if item.Backordered {
                    status = "waiting"
                }
            }
            note := "else if x { y }"
            order.Status = status
            return status + note
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        5,
        r"""
        func worker(ctx context.Context, jobs <-chan Job, out chan<- Result) {
            // for ever and ever: select between cancel and work
            for {
                select {
                case <-ctx.Done():
                    return
                case j, ok := <-jobs:
                    if !ok {
                        return
                    }
                    res := run(j)
                    out <- res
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
        func parse(tokens []string) (int, error) {
            total := 0
            for i := 0; i < len(tokens); i++ {
                t := tokens[i]
                if t == "" || t == "#" {
                    continue
                }
                n, err := strconv.Atoi(t)
                if err != nil {
                    goto bad
                }
                total += n
            }
            return total, nil
        bad:
            return 0, errors.New("else: bad token for if")
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# closures: the `func(...) {...}` literal at the point it is defined. Not a named function, a method, a func type or a func-typed
# parameter or variable declaration.
# ---------------------------------------------------------------------------------------------------------------------
CASES["closures"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func double() func(int) int {
            return func(x int) int { return x * 2 }
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        1,
        r"""
        func sortByAge(people []Person) {
            sort.Slice(people, func(i, j int) bool {
                return people[i].Age < people[j].Age
            })
            for _, p := range people {
                total += p.Age
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_go_defer_literals",
        3,
        r"""
        func run(wg *sync.WaitGroup, mu *sync.Mutex) {
            go func() {
                defer wg.Done()
                work()
            }()
            defer func() {
                cleanup()
            }()
            func() {
                prepare()
            }()
        }
        """,
    ),
    C(
        "p4",
        "P4_nested",
        2,
        r"""
        func counter() func() int {
            n := 0
            return func() int {
                inc := func() { n++ }
                inc()
                return n
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func pipeline(xs []int) []int {
            return apply(xs, func(a int) int { return a + 1 }, func(a int) int { return a * 2 })
        }
        """,
    ),
    C(
        "p6",
        "P6_in_composite",
        2,
        r"""
        func table() map[string]func(int, int) int {
            return map[string]func(int, int) int{
                "add": func(a, b int) int { return a + b },
                "sub": func(a, b int) int { return a - b },
            }
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func run() {
            // f := func(x int) int { return x }
            start() // go func() { work() }()
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func run() {
            /*
               handler := func(w http.ResponseWriter, r *http.Request) {
               }
            */
            start()
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "f := func(x int) int { return x }"
            b := `go func() { work() }()`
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
            funcs := 1
            myfunc := 2
            funcName := 3
            callbacks := 4
            return funcs + myfunc + funcName + callbacks + r.funcCount
        }
        """,
    ),
    C(
        "f5",
        "F5_named_and_types",
        0,
        r"""
        type Op func(int) int

        type Server struct {
            hook func(string) error
        }

        func apply(x int, f func(int) int) int {
            return f(x)
        }

        func (s *Server) Run() error {
            var cb func()
            cb = nil
            _ = cb
            return s.hook("x")
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func run(wg *sync.WaitGroup) {
            go worker(wg)
            defer cleanup()
            time.Sleep(time.Second)
            fmt.Println("started")
        }
        """,
    ),
    C(
        "f7",
        "F7_raw_string",
        0,
        r"""
        func snippet() string {
            return `
        handler := func(w http.ResponseWriter, r *http.Request) {
            go func() { work() }()
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        func lambda(x int) int {
            return x
        }

        func closure(v int) int {
            return lambda(v) + 1
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        // Serve registers handlers; func(w, r) in this comment is prose.
        func Serve(mux *http.ServeMux, store *Store) {
            mux.HandleFunc("/ping", func(w http.ResponseWriter, r *http.Request) {
                fmt.Fprintln(w, "pong")
            })
            mux.HandleFunc("/items", store.List)
            var cleanupHook func()
            note := "go func() { x }()"
            go func() {
                store.Refresh(note)
            }()
            defer func() {
                if cleanupHook != nil {
                    cleanupHook()
                }
            }()
            store.Ready()
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func retry(n int, op func() error) error {
            var err error
            wrap := func(e error) error {
                return fmt.Errorf("attempt failed: %w", e)
            }
            for i := 0; i < n; i++ {
                if err = op(); err == nil {
                    return nil
                }
                err = wrap(err)
                time.Sleep(time.Duration(i) * time.Millisecond)
            }
            report := func(e error) { log.Println(e) }
            report(err)
            return err
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func build(items []Item) []string {
            out := make([]string, 0, len(items))
            keep := func(i Item) bool { return i.Active }
            name := func(i Item) string {
                return strings.TrimSpace(i.Name)
            }
            for _, it := range items {
                if keep(it) {
                    out = append(out, name(it))
                }
            }
            sort.Slice(out, func(i, j int) bool { return out[i] < out[j] })
            // func(x) is not a literal here
            sort.SliceStable(out, func(i, j int) bool {
                return len(out[i]) < len(out[j])
            })
            return out
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# debug_prints: a print call to the console for a developer: fmt.Print / Printf / Println, the builtin print / println. Not output
# addressed to a writer (Fprintf, Sprintf) and not logging (telemetry).
# ---------------------------------------------------------------------------------------------------------------------
CASES["debug_prints"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func hello() {
            fmt.Println("hello")
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        func sum(xs []int) int {
            total := 0
            for _, x := range xs {
                total += x
                fmt.Printf("running total=%d\n", total)
            }
            fmt.Printf("final total=%d\n", total)
            return total
        }
        """,
    ),
    C(
        "p3",
        "P3_builtin_print",
        2,
        r"""
        func trace(x, y int) {
            println(x)
            print(y)
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        3,
        r"""
        func dump(items []string, debug bool) {
            if debug {
                fmt.Println(
                    "items:",
                    items,
                )
            }
            show := func(s string) { fmt.Print(s) }
            show("x")
            for i := range items { fmt.Println(i) }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func pair(a, b string) {
            fmt.Print(a); fmt.Print(b)
        }
        """,
    ),
    C(
        "p6",
        "P6_aliased_import",
        1,
        r"""
        import f "fmt"

        func show(x int) {
            f.Println(x)
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func quiet(x int) int {
            // fmt.Println(x)
            y := x // println(y)
            return y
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
               fmt.Printf("x=%d\n", x)
               println(x)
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
            a := "fmt.Println(x) // println(y)"
            b := `fmt.Printf("%d", 1)`
            c := "say \"fmt.Print(x)\" then // comment"
            return a + b + c
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(r *Report) int {
            printCount := 1
            sprintf := 2
            printer := 3
            fmtPrintln := 4
            return printCount + sprintf + printer + fmtPrintln + r.printed
        }
        """,
    ),
    C(
        "f5",
        "F5_writer_and_format",
        0,
        r"""
        func render(w io.Writer, buf *bytes.Buffer, n int) string {
            fmt.Fprintf(w, "n=%d\n", n)
            fmt.Fprintln(buf, "line")
            s := fmt.Sprintf("n=%d", n)
            t := fmt.Sprint(n)
            e := fmt.Errorf("bad %d", n)
            return s + t + e.Error()
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(a int) {
            log.Printf("a=%d", a)
            time.Sleep(time.Second)
            if a > 0 {
                panic("boom")
            }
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
            fmt.Println("hello")
            println("x")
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
        func println(s string) string {
            return s + "\n"
        }

        type Printer struct{}

        func (p *Printer) Print(s string) string {
            return s
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func process(items []Item, verbose bool) (int, error) {
            // fmt.Println("processing") was here before
            count := 0
            for _, it := range items {
                if it.Skip {
                    continue
                }
                if verbose {
                    fmt.Printf("item %s\n", it.Name)
                }
                count++
            }
            msg := fmt.Sprintf("processed %d", count)
            log.Println(msg)
            fmt.Println(msg)
            note := "println(count)"
            println(count)
            return count, errors.New(note)
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func report(w io.Writer, stats map[string]int) {
            keys := make([]string, 0, len(stats))
            for k := range stats {
                keys = append(keys, k)
            }
            sort.Strings(keys)
            for _, k := range keys {
                fmt.Fprintf(w, "%s=%d\n", k, stats[k])
            }
            /* fmt.Println("debug") */
            fmt.Println("keys:", keys)
            summary := "fmt.Print(done)"
            fmt.Fprintln(w, summary)
            print(len(keys))
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func debugWalk(root *Node, depth int) {
            if root == nil {
                return
            }
            indent := strings.Repeat("  ", depth)
            fmt.Printf("%s%s\n", indent, root.Name)
            printCount := 0
            for _, c := range root.Children {
                debugWalk(c, depth+1)
                printCount++
            }
            // println(printCount) disabled
            fmt.Println(
                "children:", printCount,
            )
            if depth == 0 {
                fmt.Print("done\n")
                println("end")
            }
            label := "fmt.Println(root)"
            _ = label
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# decorators: Go's attribute syntax on a declaration is the directive line (`//go:noinline`, `//go:generate ...`, `//go:embed`)
# directly above it. A spaced `// go:x`, a trailing `x //go:y`, a directive inside a block comment or a string is not one.
# ---------------------------------------------------------------------------------------------------------------------
CASES["decorators"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        //go:noinline
        func add(a, b int) int {
            return a + b
        }
        """,
    ),
    C(
        "p2",
        "P2_generate_above_type",
        1,
        r"""
        //go:generate stringer -type=Color
        type Color int

        const (
            Red Color = iota
            Green
            Blue
        )
        """,
    ),
    C(
        "p3",
        "P3_stacked",
        2,
        r"""
        //go:nosplit
        //go:noinline
        func spin(n int) int {
            total := 0
            for i := 0; i < n; i++ {
                total += i
            }
            return total
        }
        """,
    ),
    C(
        "p4",
        "P4_embed_above_var",
        1,
        r"""
        import _ "embed"

        //go:embed assets/banner.txt
        var banner string

        func Banner() string {
            return banner
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        3,
        r"""
        //go:noinline
        func a() int { return 1 }

        //go:nosplit
        func b() int { return 2 }

        //go:norace
        func (s *Store) c() int {
            return s.n
        }
        """,
    ),
    C(
        "f1",
        "F1_spaced_comment",
        0,
        r"""
        // go:noinline
        func add(a, b int) int {
            // go:generate stringer
            return a + b
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        /*
        //go:noinline
        //go:generate stringer -type=T
        */
        func add(a, b int) int {
            return a + b
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "//go:noinline"
            b := `//go:generate stringer -type=T`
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
            gogenerate := 1
            goBuild := 2
            noinline := 3
            return gogenerate + goBuild + noinline + c.goEmbed
        }
        """,
    ),
    C(
        "f5",
        "F5_trailing_directive",
        0,
        r"""
        func add(a, b int) int {
            total := a + b //go:noinline
            return total
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        // Add returns the sum of a and b.
        func Add(a, b int) int {
            defer cleanup()
            return a + b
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
        //go:noinline
        func add(a, b int) int { return a + b }
        //go:generate stringer
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing",
        0,
        r"""
        func generate() int {
            return 1
        }

        func noinline() int {
            return generate()
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        // Hash mixes a seed into a key.
        //
        //go:noinline
        func Hash(key uint64, seed uint64) uint64 {
            h := key ^ seed
            h ^= h >> 33
            h *= 0xff51afd7ed558ccd
            h ^= h >> 33
            note := "//go:nosplit"
            _ = note
            // go:generate is only prose here
            return h
        }

        //go:nosplit
        func tiny(x int) int { return x + 1 }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        type Cache struct {
            mu    sync.Mutex
            items map[string]string
        }

        func NewCache() *Cache {
            return &Cache{items: make(map[string]string)}
        }

        //go:noinline
        func (c *Cache) Get(k string) (string, bool) {
            c.mu.Lock()
            defer c.mu.Unlock()
            v, ok := c.items[k]
            return v, ok
        }

        // Put stores a value.
        func (c *Cache) Put(k, v string) {
            c.items[k] = v
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        3,
        r"""
        //go:generate go run gen.go
        type Table struct {
            rows []Row
        }

        //go:noinline
        func (t *Table) Len() int {
            return len(t.rows)
        }

        func (t *Table) Add(r Row) {
            t.rows = append(t.rows, r)
            x := 1 //go:nosplit
            _ = x
        }

        //go:nosplit
        func (t *Table) Reset() {
            t.rows = nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# doc: a comment block in Go's documentation form: the comment directly above a declaration (package, func, method, type,
# var, const). One hit per documented declaration. Not a trailing comment, a comment inside a body, a comment detached by a
# blank line, or one below.
# ---------------------------------------------------------------------------------------------------------------------
CASES["doc"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        // Add returns the sum of a and b.
        func Add(a, b int) int {
            return a + b
        }
        """,
    ),
    C(
        "p2",
        "P2_multiline_block",
        1,
        r"""
        // Scale multiplies every element of xs by factor.
        //
        // It returns a new slice and never modifies xs.
        // An empty xs yields an empty result.
        func Scale(xs []float64, factor float64) []float64 {
            out := make([]float64, len(xs))
            for i, x := range xs {
                out[i] = x * factor
            }
            return out
        }
        """,
    ),
    C(
        "p3",
        "P3_slash_star",
        1,
        r"""
        /*
        Point is a position on the integer grid.
        Its zero value is the origin.
        */
        type Point struct {
            X, Y int
        }
        """,
    ),
    C(
        "p4",
        "P4_several_declarations",
        3,
        r"""
        // Pi is the ratio of a circle's circumference to its diameter.
        const Pi = 3.14159

        // Stack is a last-in first-out list of ints.
        type Stack struct {
            items []int
        }

        // Push adds v to the top of the stack.
        func (s *Stack) Push(v int) {
            s.items = append(s.items, v)
        }
        """,
    ),
    C(
        "p5",
        "P5_package_doc",
        1,
        r"""
        // Package geometry holds small planar shapes.
        package geometry

        func Area(w, h float64) float64 {
            return w * h
        }
        """,
    ),
    C(
        "p6",
        "P6_deprecated_notice",
        1,
        r"""
        // Deprecated: use NewClient instead.
        func Dial(addr string) (*Client, error) {
            return NewClient(addr)
        }
        """,
    ),
    C(
        "f1",
        "F1_trailing_comment",
        0,
        r"""
        func total(xs []int) int {
            sum := 0 // the running sum
            for _, x := range xs {
                sum += x // add each element
            }
            return sum
        }
        """,
    ),
    C(
        "f2",
        "F2_comment_in_body",
        0,
        r"""
        func total(xs []int) int {
            // start from zero
            sum := 0
            /* walk the slice */
            for _, x := range xs {
                // accumulate
                sum += x
            }
            return sum
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func banner() string {
            a := "// Add returns the sum of a and b."
            b := `/* Package x does y. */`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_detached_by_blank_line",
        0,
        r"""
        // Copyright 2024 The Authors. All rights reserved.
        // Use of this source code is governed by a BSD-style license.

        func helper() int {
            return 1
        }
        """,
    ),
    C(
        "f5",
        "F5_comment_below",
        0,
        r"""
        func helper() int {
            return 1
        }
        // helper is used by the tests.
        // It is documented after the fact.
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func helper(x int) int {
            // TODO: handle negative values
            // FIXME: overflow on large x
            return x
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
        // Add returns the sum of a and b.
        func Add(a, b int) int { return a + b }
        `
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        // Cache holds computed values.
        type Cache struct {
            items map[string]int // key to value
        }

        // Get returns the stored value for k and whether it was present.
        func (c *Cache) Get(k string) (int, bool) {
            // look the key up
            v, ok := c.items[k]
            return v, ok
        }

        func (c *Cache) size() int {
            n := len(c.items) // number of entries
            return n
        }
        // size is unexported and documented below it.
        """,
    ),
    C(
        "m2",
        "M_mixed",
        3,
        r"""
        // Package queue provides a small FIFO.
        package queue

        // Queue is a first-in first-out list.
        type Queue struct {
            data []int
        }

        // Pop removes and returns the oldest element.
        func (q *Queue) Pop() int {
            v := q.data[0] // oldest
            q.data = q.data[1:]
            return v
        }

        /* internal helper, no doc form above it: */

        func (q *Queue) reset() {
            q.data = nil
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        1,
        r"""
        // Version is the build version.
        var Version = "dev"

        func parse(s string) (int, error) {
            // strip spaces first
            s = strings.TrimSpace(s)
            n, err := strconv.Atoi(s) // may fail
            if err != nil {
                return 0, err
            }
            note := "// Parse converts s to an int."
            _ = note
            if n > 1000 {
                n = 1000
            }
            return n, nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# io: an operation that moves data between the program and a system outside it (file, socket, device, terminal). Not in-memory
# buffers, path arithmetic or formatting; a close is cleanup's.
# ---------------------------------------------------------------------------------------------------------------------
CASES["io"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func load(path string) ([]byte, error) {
            return os.ReadFile(path)
        }
        """,
    ),
    C(
        "p2",
        "P2_idiomatic",
        2,
        r"""
        func copyFile(in, out string) error {
            data, err := os.ReadFile(in)
            if err != nil {
                return err
            }
            return os.WriteFile(out, data, 0o644)
        }
        """,
    ),
    C(
        "p3",
        "P3_network",
        2,
        r"""
        func fetch(url, addr string) error {
            resp, err := http.Get(url)
            if err != nil {
                return err
            }
            _ = resp
            conn, err := net.Dial("tcp", addr)
            _ = conn
            return err
        }
        """,
    ),
    C(
        "p4",
        "P4_filesystem_calls",
        3,
        r"""
        func prune(dir, old string) error {
            if _, err := os.Stat(old); err != nil {
                return err
            }
            if err := os.MkdirAll(dir, 0o755); err != nil {
                return err
            }
            return os.Remove(old)
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated",
        2,
        r"""
        func twice(a, b string) {
            x, _ := os.Open(a); y, _ := os.Open(b)
            _, _ = x, y
        }
        """,
    ),
    C(
        "p6",
        "P6_aliased_import",
        1,
        r"""
        import fs "os"

        func read(p string) ([]byte, error) {
            return fs.ReadFile(p)
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(p string) string {
            // data, _ := os.ReadFile(p)
            q := p // os.Open(q)
            return q
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(p string) string {
            /*
               os.WriteFile(p, nil, 0o644)
               http.Get("http://x")
            */
            return p
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "os.ReadFile(path) // http.Get(url)"
            b := `net.Dial("tcp", addr)`
            c := "open \"os.Create(x)\" now"
            return a + b + c
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(d *Door, cfg *Config) int {
            osReadFile := 1
            fileName := 2
            openCount := 3
            return osReadFile + fileName + openCount + cfg.Create + d.state
        }
        """,
    ),
    C(
        "f5",
        "F5_in_memory_near_miss",
        0,
        r"""
        func inMemory(a, b string) string {
            var buf bytes.Buffer
            buf.WriteString(a)
            r := strings.NewReader(b)
            _ = r
            p := filepath.Join(a, b)
            base := path.Base(p)
            parts := strings.Split(base, "/")
            return buf.String() + strings.Join(parts, ",")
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
            re := regexp.MustCompile(`^a+$`)
            if !re.MatchString(s) {
                panic("bad")
            }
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
        func load(path string) ([]byte, error) {
            return os.ReadFile(path)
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
        func (d *Door) Open() {
            d.state = "open"
        }

        func ReadFile(name string) string {
            return name
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func importConfig(dir, name string) (*Config, error) {
            // os.ReadFile(path) is what the old code did
            full := filepath.Join(dir, name)
            raw, err := os.ReadFile(full)
            if err != nil {
                return nil, err
            }
            var buf bytes.Buffer
            buf.Write(raw)
            hint := "os.Open(full)"
            cfg := &Config{Source: hint}
            if err := json.Unmarshal(buf.Bytes(), cfg); err != nil {
                return nil, err
            }
            out, err := os.Create(full + ".bak")
            if err != nil {
                return nil, err
            }
            defer out.Close()
            _ = out
            return cfg, os.Remove(full + ".tmp")
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func probe(host string, port int) (bool, error) {
            addr := host + ":" + strconv.Itoa(port)
            doc := `net.Dial("tcp", addr) is what we do below`
            _ = doc
            conn, err := net.DialTimeout("tcp", addr, 0)
            if err != nil {
                return false, err
            }
            conn.Close()
            parts := strings.Split(addr, ":")
            seen := make(map[string]bool)
            for _, p := range parts {
                seen[p] = true
            }
            // http.Get(url) intentionally not used
            resp, err := http.Get("http://" + addr)
            if err != nil {
                return false, err
            }
            _ = resp
            return len(seen) > 0, nil
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func snapshot(src, dst string, files []string) error {
            if err := os.MkdirAll(dst, 0o755); err != nil {
                return err
            }
            for _, f := range files {
                name := filepath.Base(f)
                data, err := os.ReadFile(filepath.Join(src, f))
                if err != nil {
                    return err
                }
                target := filepath.Join(dst, name)
                if err := os.WriteFile(target, data, 0o600); err != nil {
                    return err
                }
            }
            msg := "os.Rename(src, dst)"
            _ = msg
            return os.RemoveAll(src)
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# panics_and_aborts: a statement that ends the execution context by raising or aborting: panic(...), os.Exit, log.Fatal* /
# log.Panic*, runtime.Goexit. Not recover, error returns, or an assert.
# ---------------------------------------------------------------------------------------------------------------------
CASES["panics_and_aborts"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func must(ok bool) {
            if !ok {
                panic("not ok")
            }
        }
        """,
    ),
    C(
        "p2",
        "P2_process_exit",
        1,
        r"""
        func main() {
            if err := run(); err != nil {
                fmt.Println(err)
                os.Exit(1)
            }
        }
        """,
    ),
    C(
        "p3",
        "P3_log_fatal",
        2,
        r"""
        func boot(cfg *Config) {
            if cfg == nil {
                log.Fatal("no config")
            }
            if cfg.Port == 0 {
                log.Fatalf("bad port %d", cfg.Port)
            }
        }
        """,
    ),
    C(
        "p4",
        "P4_layout",
        2,
        r"""
        func check(a, b int) {
            if a < 0 {
                panic(fmt.Sprintf(
                    "negative a: %d",
                    a,
                ))
            }
            fail := func() { panic("b too large") }
            if b > 100 { fail() }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func guard(a, b bool) {
            if a { panic("a") }; if b { panic("b") }
        }
        """,
    ),
    C(
        "p6",
        "P6_log_panic_goexit",
        2,
        r"""
        func stop(n int) {
            if n > 3 {
                log.Panicf("too many: %d", n)
            }
            runtime.Goexit()
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func calm(x int) int {
            // panic("never")
            y := x // os.Exit(1)
            return y
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func calm(x int) int {
            /*
               panic("x")
               log.Fatal(err)
               os.Exit(2)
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
            a := "panic(\"boom\") // os.Exit(1)"
            b := `log.Fatal(err)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(s *Stats) int {
            panicCount := 1
            exitCode := 3
            isPanic := false
            if isPanic {
                exitCode++
            }
            return panicCount + exitCode + s.fatalErrors
        }
        """,
    ),
    C(
        "f5",
        "F5_near_miss",
        0,
        r"""
        func safeRun(f func()) (err error) {
            defer func() {
                if r := recover(); r != nil {
                    err = fmt.Errorf("recovered: %v", r)
                }
            }()
            f()
            return errors.New("not a panic")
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
            log.Println(s)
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
            panic("boom")
            os.Exit(1)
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
        func exit(code int) int {
            return code
        }

        func run() int {
            exit := false
            if exit {
                return 1
            }
            return 0
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        func mustParse(s string) int {
            // panic("bad") is the old behaviour
            s = strings.TrimSpace(s)
            n, err := strconv.Atoi(s)
            if err != nil {
                panic(err)
            }
            msg := "os.Exit(3)"
            if n > 1000 {
                n = 1000
            }
            if n < 0 {
                log.Println("negative", msg)
                os.Exit(3)
            }
            return n
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func serve(cfg *Config) error {
            panicOnError := cfg.Strict
            if cfg.Addr == "" {
                return errors.New("no address")
            }
            defer func() {
                if r := recover(); r != nil {
                    log.Printf("recovered: %v", r)
                    panic(r)
                }
            }()
            ln, err := net.Listen("tcp", cfg.Addr)
            if err != nil {
                if panicOnError {
                    log.Fatalf("listen: %v", err)
                }
                return err
            }
            /* os.Exit(0) after shutdown, disabled */
            return handle(ln)
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        2,
        r"""
        func validate(items []Item) {
            seen := map[string]bool{}
            for _, it := range items {
                if it.ID == "" {
                    panic("empty id")
                }
                if seen[it.ID] {
                    fmt.Println("duplicate", it.ID)
                    continue
                }
                seen[it.ID] = true
            }
            label := "panic(done)"
            _ = label
            if len(seen) == 0 {
                os.Exit(2)
            }
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# regex_execution: a site that evaluates a regular expression: regexp.MustCompile / Compile / MatchString, and a compiled
# expression's match, replace, find or split method.
# ---------------------------------------------------------------------------------------------------------------------
CASES["regex_execution"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func digits() *regexp.Regexp {
            return regexp.MustCompile("^[0-9]+$")
        }
        """,
    ),
    C(
        "p2",
        "P2_compile_then_match",
        2,
        r"""
        func valid(s string) bool {
            re := regexp.MustCompile(`^[a-z]+@[a-z]+\.com$`)
            return re.MatchString(s)
        }
        """,
    ),
    C(
        "p3",
        "P3_package_level_forms",
        2,
        r"""
        func check(pat, s string) (bool, error) {
            if _, err := regexp.Compile(pat); err != nil {
                return false, err
            }
            return regexp.MatchString(pat, s)
        }
        """,
    ),
    C(
        "p4",
        "P4_replace_and_split",
        3,
        r"""
        func clean(s string) []string {
            re := regexp.MustCompile(`\s+`)
            s = re.ReplaceAllString(s, " ")
            return re.Split(s, -1)
        }
        """,
    ),
    C(
        "p5",
        "P5_package_var_block",
        2,
        r"""
        var (
            reID   = regexp.MustCompile(`^[0-9a-f]{8}$`)
            reName = regexp.MustCompile(`^[A-Za-z ]+$`)
        )
        """,
    ),
    C(
        "p6",
        "P6_find_family",
        4,
        r"""
        func extract(re *regexp.Regexp, s string) {
            parts := re.FindStringSubmatch(s)
            idx := re.FindAllStringIndex(s, -1)
            fixed := re.ReplaceAllStringFunc(s, strings.ToUpper)
            ok := re.MatchString(s)
            fmt.Println(parts, idx, fixed, ok)
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(s string) string {
            // re := regexp.MustCompile("^a+$")
            t := s // re.MatchString(t)
            return t
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle(s string) string {
            /*
               re := regexp.MustCompile(`\d+`)
               re.ReplaceAllString(s, "")
            */
            return s
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "regexp.MustCompile(`x`) // re.MatchString(s)"
            b := `re.FindAllString(s, -1)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(m *Matcher) int {
            regexpCount := 1
            matchString := 2
            reSplitter := 3
            return regexpCount + matchString + reSplitter + m.regexps
        }
        """,
    ),
    C(
        "f5",
        "F5_plain_string_ops",
        0,
        r"""
        func plain(s string) []string {
            if strings.Contains(s, "a") && strings.HasPrefix(s, "b") {
                s = strings.Replace(s, "a", "b", -1)
            }
            ok, _ := filepath.Match("*.go", s)
            _ = ok
            return strings.Split(strings.TrimSpace(s), ",")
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
            data, _ := os.ReadFile(s)
            fmt.Println(string(data))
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
        re := regexp.MustCompile("^a+$")
        ok := re.MatchString(s)
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        type Matcher struct{ prefix string }

        func (m *Matcher) MatchString(s string) bool {
            return strings.HasPrefix(s, m.prefix)
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        func parseLine(line string) (string, int, error) {
            // re := regexp.MustCompile("x") was replaced below
            re := regexp.MustCompile(`^(\w+)=(\d+)$`)
            m := re.FindStringSubmatch(line)
            if m == nil {
                return "", 0, errors.New("regexp.MustCompile failed to match")
            }
            n, err := strconv.Atoi(m[2])
            if err != nil {
                return "", 0, err
            }
            key := strings.TrimSpace(m[1])
            if strings.HasPrefix(key, "#") {
                return "", 0, nil
            }
            return key, n, nil
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func normalize(items []string) []string {
            space := regexp.MustCompile(`\s+`)
            out := make([]string, 0, len(items))
            for _, it := range items {
                it = strings.TrimSpace(it)
                it = strings.ToLower(it)
                if it == "" {
                    continue
                }
                out = append(out, space.ReplaceAllString(it, "-"))
            }
            doc := "re.ReplaceAllString(x, y) is documented elsewhere"
            _ = doc
            sort.Strings(out)
            return out
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        var reVersion = regexp.MustCompile(`^v(\d+)\.(\d+)$`)

        func compare(a, b string) (int, error) {
            ma := reVersion.FindStringSubmatch(a)
            mb := reVersion.FindStringSubmatch(b)
            if ma == nil || mb == nil {
                return 0, errors.New("bad version")
            }
            if !reVersion.MatchString(a) {
                return 0, nil
            }
            x, _ := strconv.Atoi(ma[1])
            y, _ := strconv.Atoi(mb[1])
            // regexp.Compile is not used here
            if x != y {
                return x - y, nil
            }
            return 0, nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# short_circuit: `&&` and `||` (each operator one hit). Not bitwise & and |, address-of, channel operators, negation, or the
# `|` of a type-set union.
# ---------------------------------------------------------------------------------------------------------------------
CASES["short_circuit"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func both(a, b bool) bool {
            return a && b
        }
        """,
    ),
    C(
        "p2",
        "P2_or",
        1,
        r"""
        func either(a, b bool) bool {
            return a || b
        }
        """,
    ),
    C(
        "p3",
        "P3_idiomatic_guard",
        2,
        r"""
        func usable(c *Conn, force bool) bool {
            if c != nil && c.open || force {
                c.touch()
                return true
            }
            return false
        }
        """,
    ),
    C(
        "p4",
        "P4_split_across_lines",
        2,
        r"""
        func ready(a, b, c bool) bool {
            return a &&
                b &&
                c
        }
        """,
    ),
    C(
        "p5",
        "P5_repeated_one_line",
        3,
        r"""
        func mix(a, b, c, d bool) bool {
            return a && b && c || d
        }
        """,
    ),
    C(
        "p6",
        "P6_in_loop_condition",
        1,
        r"""
        func scan(s string) int {
            i := 0
            for i < len(s) && s[i] != ' ' {
                i++
            }
            return i
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func plain(a, b bool) bool {
            // return a && b || c
            c := a // && b
            return c
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func plain(a bool) bool {
            /*
               if a && b || c {
               }
            */
            return a
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "a && b || c // not a comment"
            b := `x && y`
            c := '&'
            return a + b + string(c)
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(s *State) bool {
            and := true
            or := false
            andOr := and != or
            orElse := 2
            return andOr
        }
        """,
    ),
    C(
        "f5",
        "F5_bitwise_and_pointers",
        0,
        r"""
        func near(x, y int, ch chan int, p *int) int {
            a := x & y
            b := x | y
            q := &a
            v := <-ch
            ch <- b
            return *q + v + *p
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others(a int) {
            if a > 0 {
                time.Sleep(time.Second)
            }
            fmt.Println(!(a > 3))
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
        if a && b || c {
            return a && b
        }
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_type_union",
        0,
        r"""
        type Number interface {
            ~int | ~int64 | ~float64
        }

        func Sum[T Number](xs []T) T {
            var s T
            for _, x := range xs {
                s += x
            }
            return s
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        func accept(r *Request, user *User) (bool, error) {
            // r != nil && user != nil is checked below
            if r == nil || user == nil {
                return false, errors.New("missing")
            }
            mask := r.Flags & 0x3
            note := "a && b || c"
            if user.Admin && mask != 0 {
                log.Println(note)
                return true, nil
            }
            allowed := !user.Banned
            if allowed {
                return r.Public, nil
            }
            return false, nil
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func nextToken(s string, i int) (string, int) {
            for i < len(s) && s[i] == ' ' {
                i++
            }
            start := i
            for i < len(s) {
                if s[i] == ' ' {
                    break
                }
                i++
            }
            ch := '|'
            tok := s[start:i]
            _ = ch
            if tok == "" || start == i {
                return "", i
            }
            return tok + "&&", i
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func validate(u *User, opts *Options) error {
            if u == nil {
                return errors.New("nil user")
            }
            ok := u.Name != "" && u.Age > 0
            /* ok = ok && u.Email != "" */
            if !ok || opts == nil {
                return errors.New("invalid")
            }
            flags := u.Flags | opts.Flags
            if flags&1 == 1 {
                return nil
            }
            if opts.Strict && (u.Age < 18 || u.Banned) {
                return errors.New("strict")
            }
            return nil
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# thread_sleeps: a call that blocks the thread or schedules a forced delay: time.Sleep, time.After, time.Tick, time.NewTimer,
# time.NewTicker, time.AfterFunc. Not a WaitGroup wait, a channel receive, a yield or a duration constant.
# ---------------------------------------------------------------------------------------------------------------------
CASES["thread_sleeps"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func pause() {
            time.Sleep(time.Second)
        }
        """,
    ),
    C(
        "p2",
        "P2_retry_backoff",
        1,
        r"""
        func retry(op func() error, tries int) error {
            var err error
            backoff := 10 * time.Millisecond
            for i := 0; i < tries; i++ {
                if err = op(); err == nil {
                    return nil
                }
                time.Sleep(backoff)
                backoff *= 2
            }
            return err
        }
        """,
    ),
    C(
        "p3",
        "P3_timer_channel",
        1,
        r"""
        func wait(d time.Duration) {
            <-time.After(d)
        }
        """,
    ),
    C(
        "p4",
        "P4_timer_and_ticker",
        2,
        r"""
        func schedule(d time.Duration, done chan bool) {
            timer := time.NewTimer(d)
            ticker := time.NewTicker(d)
            select {
            case <-timer.C:
            case <-ticker.C:
            case <-done:
            }
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func nap(a, b time.Duration) {
            time.Sleep(a); time.Sleep(b)
        }
        """,
    ),
    C(
        "p6",
        "P6_deferred_call",
        1,
        r"""
        func later(d time.Duration, f func()) *time.Timer {
            return time.AfterFunc(d, f)
        }
        """,
    ),
    C(
        "p7",
        "P7_aliased_import",
        1,
        r"""
        import t "time"

        func nap() {
            t.Sleep(5 * t.Second)
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle() {
            // time.Sleep(time.Second)
            start() // time.After(d)
        }
        """,
    ),
    C(
        "f2",
        "F2_block_comment",
        0,
        r"""
        func idle() {
            /*
               time.Sleep(10 * time.Second)
               <-time.After(d)
            */
            start()
        }
        """,
    ),
    C(
        "f3",
        "F3_string",
        0,
        r"""
        func text() string {
            a := "time.Sleep(time.Second) // time.After(d)"
            b := `ticker := time.NewTicker(d)`
            return a + b
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Config, s *Sched) int {
            sleepMs := 1
            sleeper := 2
            afterFunc := 3
            return sleepMs + sleeper + afterFunc + c.Sleep + s.after
        }
        """,
    ),
    C(
        "f5",
        "F5_waits_that_do_not_sleep",
        0,
        r"""
        func join(wg *sync.WaitGroup, ctx context.Context, done chan struct{}) {
            wg.Wait()
            <-done
            <-ctx.Done()
            runtime.Gosched()
        }
        """,
    ),
    C(
        "f6",
        "F6_other_family",
        0,
        r"""
        func others() {
            now := time.Now()
            fmt.Println(now)
            re := regexp.MustCompile("a")
            _ = re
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
        func pause() {
            time.Sleep(time.Second)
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
        func Sleep(d int) int {
            return d
        }

        type Timer struct{ d int }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        2,
        r"""
        func poll(check func() bool, limit int) bool {
            // time.Sleep(time.Second) was too coarse
            for i := 0; i < limit; i++ {
                if check() {
                    return true
                }
                time.Sleep(50 * time.Millisecond)
            }
            note := "time.After(d)"
            _ = note
            deadline := make(chan bool, 1)
            go func() {
                <-time.After(time.Second)
                deadline <- true
            }()
            return <-deadline
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        1,
        r"""
        func drain(ch chan int, wg *sync.WaitGroup) []int {
            var out []int
            sleepBudget := 3
            for v := range ch {
                out = append(out, v)
                sleepBudget--
                if sleepBudget == 0 {
                    break
                }
            }
            wg.Wait()
            runtime.Gosched()
            /* time.Sleep(d) removed */
            timer := time.NewTimer(time.Second)
            <-timer.C
            return out
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func heartbeat(stop chan bool, interval time.Duration) {
            ticker := time.NewTicker(interval)
            defer ticker.Stop()
            for {
                select {
                case <-stop:
                    return
                case <-ticker.C:
                    send()
                }
            }
        }

        func settle() {
            time.Sleep(time.Second)
            time.Sleep(2 * time.Second)
            msg := "time.Sleep(3)"
            _ = msg
            <-time.After(time.Minute)
        }
        """,
    ),
]

# ---------------------------------------------------------------------------------------------------------------------
# time_date_logic: a site that instantiates or computes with a clock or calendar value at its invocation: time.Now, Since, Until,
# Unix, Date, Parse, ParseDuration, LoadLocation, Duration(...), and a Format / In / Add / Sub call. Not a type name in a
# signature, and not time.Sleep or a timer (thread_sleeps').
# ---------------------------------------------------------------------------------------------------------------------
CASES["time_date_logic"] = [
    C(
        "p1",
        "P1_minimal",
        1,
        r"""
        func stamp() time.Time {
            return time.Now()
        }
        """,
    ),
    C(
        "p2",
        "P2_elapsed",
        2,
        r"""
        func measure(work func()) int64 {
            start := time.Now()
            work()
            elapsed := time.Since(start)
            return elapsed.Milliseconds()
        }
        """,
    ),
    C(
        "p3",
        "P3_calendar_constructor",
        1,
        r"""
        func newYear(y int) time.Time {
            return time.Date(y, time.January, 1, 0, 0, 0, 0, time.UTC)
        }
        """,
    ),
    C(
        "p4",
        "P4_format_and_zone",
        3,
        r"""
        func render(t time.Time) (string, error) {
            loc, err := time.LoadLocation("America/Detroit")
            if err != nil {
                return "", err
            }
            local := t.In(loc)
            return local.Format(time.RFC3339), nil
        }
        """,
    ),
    C(
        "p5",
        "P5_two_on_one_line",
        2,
        r"""
        func window() (time.Time, time.Time) {
            a, b := time.Now(), time.Now()
            return a, b
        }
        """,
    ),
    C(
        "p6",
        "P6_parse",
        2,
        r"""
        func parse(layout, s, d string) (time.Time, time.Duration, error) {
            t, err := time.Parse(layout, s)
            if err != nil {
                return t, 0, err
            }
            dur, err := time.ParseDuration(d)
            return t, dur, err
        }
        """,
    ),
    C(
        "p7",
        "P7_duration_arithmetic",
        3,
        r"""
        func deadline(start time.Time, n int, other time.Time) (time.Time, time.Duration) {
            end := start.Add(time.Duration(n))
            gap := end.Sub(other)
            return end, gap
        }
        """,
    ),
    C(
        "f1",
        "F1_line_comment",
        0,
        r"""
        func idle(x int) int {
            // now := time.Now()
            y := x // time.Since(start)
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
               t := time.Date(2024, 1, 1, 0, 0, 0, 0, time.UTC)
               s := t.Format("2006-01-02")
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
            a := "time.Now() // time.Since(start)"
            b := `t.Format(time.RFC3339)`
            c := "layout 2006-01-02 15:04:05"
            return a + b + c
        }
        """,
    ),
    C(
        "f4",
        "F4_identifier",
        0,
        r"""
        func names(c *Clock) int {
            timeNow := 1
            currentTime := 2
            nowFn := 3
            return timeNow + currentTime + nowFn + c.sinceBoot
        }
        """,
    ),
    C(
        "f5",
        "F5_type_names_only",
        0,
        r"""
        type Event struct {
            At      time.Time
            Timeout time.Duration
        }

        func within(e Event, limit time.Duration, zone *time.Location) bool {
            return e.Timeout > 0 && zone != nil && limit > 0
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
            re := regexp.MustCompile(s)
            fmt.Println(re)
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
        start := time.Now()
        elapsed := time.Since(start)
        `
        }
        """,
    ),
    C(
        "f8",
        "F8_shadowing_declaration",
        0,
        r"""
        func now() int {
            return 42
        }

        func since(a, b int) int {
            return a - b
        }
        """,
    ),
    C(
        "m1",
        "M_mixed",
        3,
        r"""
        func runJob(job *Job) (time.Duration, error) {
            // start := time.Now() is taken by the caller in the old code
            start := time.Now()
            if err := job.Run(); err != nil {
                return 0, err
            }
            note := "time.Since(start)"
            job.Log(note)
            took := time.Since(start)
            job.Finished = time.Now()
            job.Attempts++
            if job.Attempts > 3 {
                job.Log("many attempts")
            }
            return took, nil
        }
        """,
    ),
    C(
        "m2",
        "M_mixed",
        2,
        r"""
        func nextRun(last time.Time, every time.Duration, zone string) (time.Time, error) {
            loc, err := time.LoadLocation(zone)
            if err != nil {
                return time.Time{}, err
            }
            hint := "t.Format(layout)"
            _ = hint
            // time.Now().Add(every) would drift
            next := last.In(loc)
            if every <= 0 {
                return next, errors.New("bad interval")
            }
            time.Sleep(0)
            return next, nil
        }
        """,
    ),
    C(
        "m3",
        "M_mixed",
        4,
        r"""
        func age(born string) (int, error) {
            birth, err := time.Parse("2006-01-02", born)
            if err != nil {
                return 0, err
            }
            now := time.Now()
            years := int(now.Sub(birth).Hours() / 8766)
            if years < 0 {
                years = 0
            }
            label := "time.Unix(0, 0)"
            _ = label
            stamp := time.Unix(0, 0)
            _ = stamp
            return years, nil
        }
        """,
    ),
]


# Cases added after the first run (independent blind review): reported as added_after_run, not in the headline score.
ADDED.setdefault("args", []).append(
    C(
        "a1",
        "A_generic_receiver",
        0,
        r"""
func (s *Stack[T]) Len() int {
    return len(s.items)
}
""",
    )
)
ADDED.setdefault("bitwise_ops", []).append(
    C(
        "a1",
        "A_const_complement_shift",
        2,
        r"""
func maxInt() uint {
    return ^uint(0) >> 1
}
""",
    )
)
ADDED.setdefault("branch", []).append(
    C(
        "a1",
        "A_range_over_int",
        1,
        r"""
func rep() {
    for range 3 {
        tick()
    }
}
""",
    )
)
ADDED.setdefault("closures", []).append(
    C(
        "a1",
        "A_literals_in_slice",
        2,
        r"""
func fns() []func() {
    return []func(){func() { a() }, func() { b() }}
}
""",
    )
)
ADDED.setdefault("debug_prints", []).append(
    C(
        "a1",
        "A_go_defer_print",
        2,
        r"""
func d() {
    defer fmt.Println("done")
    go fmt.Print("x")
}
""",
    )
)
ADDED.setdefault("decorators", []).append(
    C(
        "a1",
        "A_embed_in_var_group",
        1,
        r"""
var (
    //go:embed a.txt
    a string
)
""",
    )
)
ADDED.setdefault("doc", []).append(
    C(
        "a1",
        "A_generic_type_doc",
        1,
        r"""
// Set is a collection of unique values.
type Set[T comparable] map[T]struct{}
""",
    )
)
ADDED.setdefault("io", []).append(
    C(
        "a1",
        "A_rename_and_readdir",
        2,
        r"""
func ls(dir, a, b string) ([]os.DirEntry, error) {
    if err := os.Rename(a, b); err != nil {
        return nil, err
    }
    return os.ReadDir(dir)
}
""",
    )
)
ADDED.setdefault("panics_and_aborts", []).append(
    C(
        "a1",
        "A_log_fatalln_panicln",
        2,
        r"""
func die(err error) {
    if err != nil {
        log.Fatalln(err)
    }
    log.Panicln("x")
}
""",
    )
)
ADDED.setdefault("regex_execution", []).append(
    C(
        "a1",
        "A_compile_and_find_chained",
        2,
        r"""
func f(s string) string {
    return regexp.MustCompile("a+").FindString(s)
}
""",
    )
)
ADDED.setdefault("short_circuit", []).append(
    C(
        "a1",
        "A_nested_parenthesised",
        3,
        r"""
func g(a, b, c, d bool) bool {
    return (a || b) && (c || d)
}
""",
    )
)
ADDED.setdefault("thread_sleeps", []).append(
    C(
        "a1",
        "A_after_in_select_case",
        1,
        r"""
func sel(done bool) {
    select {
    case <-time.After(time.Second):
    }
}
""",
    )
)
ADDED.setdefault("time_date_logic", []).append(
    C(
        "a1",
        "A_adddate_and_until",
        2,
        r"""
func nextMonth(t time.Time) (time.Time, time.Duration) {
    n := t.AddDate(0, 1, 0)
    return n, time.Until(n)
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
