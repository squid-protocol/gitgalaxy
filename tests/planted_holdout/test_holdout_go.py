# ruff: noqa: S101
"""SOP-004 blind HOLDOUT for Go, calibration-style families (13).

Written from `gitgalaxy/standards/signal_contracts.py` (the contract per family), `docs/branch_rule_contract.md`
and the Go specification, by an author who had NOT read the first planted set, its issues or the Go rules.
Every snippet parses with tree-sitter go (`tests/tools/family_oracle_ts.get_parser("go")`, `root_node.has_error` False;
asserted below). Owner rulings applied: `else if` = 2 (construct + arm), a loop form is a branch, reflection is one per
call, `defer mu.Unlock()` is sync_locks, one site per declaration/assertion statement, `args` = function-level arity.

Run: `python tests/tools/family_planted_runner.py --cases tests/planted_holdout/test_holdout_go.py
tests/planted_holdout/test_holdout_go_holes.py` (dry run). Companion: test_holdout_go_holes.py (the other 9 families).
Case tuple: (id, class, expected k, code). `M_mixed` = a realistic 15+ line function with exact k.
"""

from __future__ import annotations

import pytest

LANGUAGE = "go"

CASES = {
    "args": [
        (
            "ar1",
            "P1_minimal",
            2,
            r"""
func add(a int, b int) int {
    return a + b
}
""",
        ),
        (
            "ar2",
            "P2_grouped",
            3,
            r"""
func clamp(lo, hi, v int) int {
    if v < lo {
        return lo
    }
    if v > hi {
        return hi
    }
    return v
}
""",
        ),
        (
            "ar3",
            "P3_variadic",
            2,
            r"""
func sum(base int, xs ...int) int {
    total := base
    for _, x := range xs {
        total += x
    }
    return total
}
""",
        ),
        (
            "ar4",
            "P4_func_typed_param",
            3,
            r"""
func apply(f func(int, int) int, a, b int) int {
    return f(a, b)
}
""",
        ),
        (
            "ar5",
            "P5_two_functions",
            3,
            r"""
func first(x int) int {
    return x
}

func join(y, z string) string {
    return y + z
}
""",
        ),
        (
            "ar6",
            "P6_generic",
            2,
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
        (
            "ar7",
            "P7_blank_and_unnamed",
            3,
            r"""
func ignore(_ int, name string, _ bool) string {
    return name
}
""",
        ),
        (
            "ar8",
            "F1_zero_params_with_results",
            0,
            r"""
func load() (int, error) {
    return 0, nil
}
""",
        ),
        (
            "ar9",
            "F2_comment_signature",
            0,
            r"""
// func ghost(a, b int) is gone
/* func ghost2(c, d int) is gone too */
func quiet() {
    x := 1 // func inline(p, q int)
    _ = x
}
""",
        ),
        (
            "ar10",
            "F3_string_signature",
            0,
            r"""
func banner() string {
    return "func f(a, b int) {}"
}
""",
        ),
        (
            "ar11",
            "F4_call_arguments",
            0,
            r"""
func run() {
    helper(1, 2, 3)
    other(x, y)
}
""",
        ),
        (
            "ar12",
            "F5_named_results",
            0,
            r"""
func pair() (n int, s string) {
    n = 1
    s = "x"
    return
}
""",
        ),
        (
            "ar13",
            "F6_raw_string_signature",
            0,
            r"""
func template() string {
    return `func render(w io.Writer, rows []string) error`
}
""",
        ),
        (
            "ar14",
            "M_mixed",
            8,
            r"""
// normalize(v, lo, hi float64) maps v into [0, 1]; scale(v, f float64) multiplies.
func normalize(v, lo, hi float64) float64 {
    if hi == lo {
        return 0
    }
    return (v - lo) / (hi - lo)
}

func scale(v float64, factor float64) float64 {
    return v * factor
}

func clampAll(vals []float64, lo, hi float64) []float64 {
    out := make([]float64, len(vals))
    for i, v := range vals {
        out[i] = scale(normalize(v, lo, hi), 100)
    }
    return out
}
""",
        ),
        (
            "ar15",
            "M_mixed",
            4,
            r"""
func connect(host string, port int, timeout time.Duration, retries int) (*Conn, error) {
    addr := fmt.Sprintf("%s:%d", host, port)
    msg := "connect(host, port, timeout, retries)"
    var last error
    for attempt := 0; attempt <= retries; attempt++ {
        c, err := dial(addr, timeout)
        if err == nil {
            return c, nil
        }
        last = err
        log(msg, attempt)
    }
    if last == nil {
        last = errNoAttempt
    }
    return nil, last
}
""",
        ),
        (
            "ar16",
            "M_mixed",
            5,
            r"""
func render(w io.Writer, rows [][]string, widths ...int) error {
    for _, r := range rows {
        for i, cell := range r {
            if _, err := io.WriteString(w, pad(cell, widths[i])); err != nil {
                return err
            }
        }
        io.WriteString(w, newline())
    }
    return nil
}

func pad(s string, n int) string {
    for len(s) < n {
        s += " "
    }
    return s
}

func newline() string {
    return "\n"
}
""",
        ),
    ],
    "bitwise_ops": [
        (
            "bw1",
            "P1_and",
            1,
            r"""
func low(x, y int) int {
    return x & y
}
""",
        ),
        (
            "bw2",
            "P2_shift_or",
            3,
            r"""
func pack(x, y uint32) uint32 {
    return (x << 3) | (y >> 2)
}
""",
        ),
        (
            "bw3",
            "P3_and_not",
            1,
            r"""
func clear(x, mask uint8) uint8 {
    return x &^ mask
}
""",
        ),
        (
            "bw4",
            "P4_unary_complement",
            1,
            r"""
func invert(x uint16) uint16 {
    return ^x
}
""",
        ),
        (
            "bw5",
            "P5_compound_assign",
            4,
            r"""
func mix(x, y uint32) uint32 {
    x |= 1
    x <<= 2
    x &^= 4
    x ^= y
    return x
}
""",
        ),
        (
            "bw6",
            "P6_xor_in_hash",
            1,
            r"""
func hash(s string) uint32 {
    h := uint32(2166136261)
    for _, c := range []byte(s) {
        h = h ^ uint32(c)
    }
    return h
}
""",
        ),
        (
            "bw7",
            "F1_line_comment",
            0,
            r"""
func plain(x int) int {
    // x & y | z << 2 ^ w
    return x + 1 // mask &^ bits
}
""",
        ),
        (
            "bw8",
            "F2_block_comment",
            0,
            r"""
func plain2(x int) int {
    /* x & y
       | z << 2
       ^ w >> 1 */
    return x
}
""",
        ),
        (
            "bw9",
            "F3_string",
            0,
            r"""
func expr() string {
    return "a & b | c ^ d << 1 &^ e"
}
""",
        ),
        (
            "bw10",
            "F4_logical_ops",
            0,
            r"""
func both(a, b, c bool) bool {
    return a && b || c
}
""",
        ),
        (
            "bw11",
            "F5_address_of_and_channels",
            0,
            r"""
func wire(ch chan int, v int) *int {
    p := &v
    q := &Config{}
    _ = q
    ch <- v
    w := <-ch
    _ = w
    return p
}
""",
        ),
        (
            "bw12",
            "F6_raw_string",
            0,
            r"""
func rawExpr() string {
    return `x &^ y | z ^ w << 2`
}
""",
        ),
        (
            "bw13",
            "F7_rune_literals",
            0,
            r"""
func isOp(c rune) bool {
    return c == '&' || c == '|' || c == '^'
}
""",
        ),
        (
            "bw14",
            "F8_comparisons_and_arith",
            0,
            r"""
func cmp(a, b, c int) bool {
    return a < b && b >= c && a != c
}
""",
        ),
        (
            "bw15",
            "M_mixed",
            5,
            r"""
// Flags are packed as bits: a & b is read, a | b is write.
const (
    flagRead  = 1 << 0
    flagWrite = 1 << 1
)

func update(perm uint8, grant, revoke bool) uint8 {
    p := &perm
    if grant && !revoke {
        *p = *p | 0x03
    }
    if revoke {
        *p = *p &^ 0x01
    }
    note := "perm & 1 | 2"
    _ = note
    return perm ^ 0x80
}
""",
        ),
        (
            "bw16",
            "M_mixed",
            7,
            r"""
func crc(data []byte) uint32 {
    if len(data) == 0 {
        return 0
    }
    var c uint32 = ^uint32(0)
    for _, b := range data {
        c ^= uint32(b)
        for i := 0; i < 8; i++ {
            if c&1 == 1 {
                c = (c >> 1) ^ 0xEDB88320
            } else {
                c >>= 1
            }
        }
    }
    return ^c
}
""",
        ),
        (
            "bw17",
            "M_mixed",
            2,
            r"""
func split(v uint64) (hi, lo uint32, ok bool) {
    ready := v != 0 && v < 1000
    if !ready {
        return 0, 0, false
    }
    // hi = v >> 32 would be wrong for small v
    hi = uint32(v >> 32)
    lo = uint32(v)
    if lo == 0 {
        return hi, 0, false
    }
    mask := uint32(0xff)
    tag := "lo & mask"
    _ = tag
    return hi, lo & mask, true
}
""",
        ),
    ],
    "branch": [
        (
            "br1",
            "P1_if",
            1,
            r"""
func sign(x int) int {
    if x > 0 {
        return 1
    }
    return 0
}
""",
        ),
        (
            "br2",
            "P2_if_else_if_else",
            4,
            r"""
func grade(n int) string {
    if n >= 90 {
        return "A"
    } else if n >= 80 {
        return "B"
    } else {
        return "C"
    }
}
""",
        ),
        (
            "br3",
            "P3_switch_cases_default",
            4,
            r"""
func name(n int) string {
    switch n {
    case 1:
        return "one"
    case 2:
        return "two"
    default:
        return "many"
    }
}
""",
        ),
        (
            "br4",
            "P4_type_switch",
            3,
            r"""
func kind(x interface{}) string {
    switch v := x.(type) {
    case int:
        return "int"
    case string:
        return v
    }
    return ""
}
""",
        ),
        (
            "br5",
            "P5_loop_forms",
            3,
            r"""
func loops(xs []int, n int) int {
    total := 0
    for i := 0; i < n; i++ {
        total += i
    }
    for _, x := range xs {
        total += x
    }
    for total > 100 {
        total -= 10
    }
    return total
}
""",
        ),
        (
            "br6",
            "P6_select",
            4,
            r"""
func wait(ch chan int, done chan struct{}) int {
    select {
    case v := <-ch:
        return v
    case <-done:
        return -1
    default:
        return 0
    }
}
""",
        ),
        (
            "br7",
            "P7_if_with_init",
            1,
            r"""
func try(f func() error) bool {
    if err := f(); err != nil {
        return false
    }
    return true
}
""",
        ),
        (
            "br8",
            "P8_nested",
            3,
            r"""
func scan(rows [][]int) int {
    n := 0
    for _, r := range rows {
        for _, v := range r {
            if v > 0 {
                n++
            }
        }
    }
    return n
}
""",
        ),
        (
            "br9",
            "F1_line_comment",
            0,
            r"""
func quiet(x int) int {
    // if x else for switch case default select
    return x // else if again
}
""",
        ),
        (
            "br10",
            "F2_block_comment",
            0,
            r"""
func quiet2(x int) int {
    /* if x > 0 {
       } else {
       } for { switch { case true: } } */
    return x
}
""",
        ),
        (
            "br11",
            "F3_string",
            0,
            r"""
func code() string {
    return "if x { } else { } for { } switch y { case 1: default: }"
}
""",
        ),
        (
            "br12",
            "F4_identifiers",
            0,
            r"""
func names() int {
    ifCount := 1
    forward := 2
    format := 3
    elseValue := 4
    switched := 5
    caseNum := 6
    defaultValue := 7
    selectAll := 8
    return ifCount + forward + format + elseValue + switched + caseNum + defaultValue + selectAll
}
""",
        ),
        (
            "br13",
            "F5_non_branch_transfers",
            0,
            r"""
func jumps(xs []int) int {
    n := 0
    n++
    goto done
done:
    defer func() {}()
    return n
}
""",
        ),
        (
            "br14",
            "F6_raw_string_and_label",
            0,
            r"""
func tpl() string {
    return `{{if .A}}x{{else}}y{{end}} for switch case`
}
""",
        ),
        (
            "br15",
            "F7_struct_field_names",
            0,
            r"""
type Opts struct {
    Default string
    Case    int
    Select  bool
}

func get(o Opts) string {
    return o.Default
}
""",
        ),
        (
            "br16",
            "M_mixed",
            8,
            r"""
// classify counts small and large items; if the limit is zero, else we skip.
func classify(items []int, limit int) (small, large int) {
    for _, it := range items {
        if it < 0 {
            continue
        } else if it > limit {
            large++
        } else {
            small++
        }
        switch {
        case it == 0:
            small--
        default:
        }
    }
    label := "for switch if"
    _ = label
    return small, large
}
""",
        ),
        (
            "br17",
            "M_mixed",
            6,
            r"""
func dispatch(cmd string, args []string, ch chan string) error {
    switch cmd {
    case "get":
        if len(args) == 0 {
            return errMissing
        }
        ch <- args[0]
    case "put":
        for _, a := range args {
            ch <- a
        }
    default:
        return errUnknown
    }
    return nil
}
""",
        ),
        (
            "br18",
            "M_mixed",
            4,
            r"""
func firstEven(xs []int) (int, bool) {
    // goto and break are not decisions, nor is return
    for i := 0; i < len(xs); i++ {
        x := xs[i]
        if x%2 == 0 {
            return x, true
        }
        if x < 0 {
            break
        }
    }
    found := false
    if found {
        goto end
    }
end:
    return 0, false
}
""",
        ),
    ],
    "closures": [
        (
            "cl1",
            "P1_assigned",
            1,
            r"""
func mk() int {
    double := func(x int) int {
        return x * 2
    }
    return double(2)
}
""",
        ),
        (
            "cl2",
            "P2_immediately_invoked",
            1,
            r"""
func once() int {
    return func() int {
        return 42
    }()
}
""",
        ),
        (
            "cl3",
            "P3_go_literal",
            1,
            r"""
func spawn(ch chan int) {
    go func() {
        ch <- 1
    }()
}
""",
        ),
        (
            "cl4",
            "P4_defer_literal",
            1,
            r"""
func guarded() {
    defer func() {
        _ = recover()
    }()
}
""",
        ),
        (
            "cl5",
            "P5_callback_argument",
            1,
            r"""
func order(s []int) {
    sort.Slice(s, func(i, j int) bool {
        return s[i] < s[j]
    })
}
""",
        ),
        (
            "cl6",
            "P6_nested",
            2,
            r"""
func adder() func(int) func(int) int {
    return func(a int) func(int) int {
        return func(b int) int {
            return a + b
        }
    }
}
""",
        ),
        (
            "cl7",
            "P7_map_of_funcs",
            2,
            r"""
func table() map[string]func() int {
    return map[string]func() int{
        "a": func() int { return 1 },
        "b": func() int { return 2 },
    }
}
""",
        ),
        (
            "cl8",
            "F1_comment",
            0,
            r"""
func plain() int {
    // f := func(x int) int { return x }
    /* g := func() {} */
    return 1
}
""",
        ),
        (
            "cl9",
            "F2_string",
            0,
            r"""
func src() string {
    return "f := func(x int) int { return x }"
}
""",
        ),
        (
            "cl10",
            "F3_func_type_param",
            0,
            r"""
func apply(f func(int) int, x int) int {
    return f(x)
}
""",
        ),
        (
            "cl11",
            "F4_named_func_and_method",
            0,
            r"""
type S struct{}

func (s *S) Do(x int) int {
    return x
}

func helper(y int) int {
    return y
}
""",
        ),
        (
            "cl12",
            "F5_func_typed_var_and_decl",
            0,
            r"""
type Handler func(w int) error

var cb func(int)

func use(h Handler) {
    cb = nil
    _ = h
}
""",
        ),
        (
            "cl13",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `go func() { fmt.Println(1) }()`
}
""",
        ),
        (
            "cl14",
            "F7_interface_method_sig",
            0,
            r"""
type Runner interface {
    Run(f func() error) error
}

func use(r Runner) error {
    return r.Run(work)
}
""",
        ),
        (
            "cl15",
            "M_mixed",
            3,
            r"""
func pipeline(items []int, workers int) []int {
    out := make([]int, len(items))
    var wg sync.WaitGroup
    sem := make(chan struct{}, workers)
    for i, it := range items {
        wg.Add(1)
        go func(i, it int) {
            defer wg.Done()
            sem <- struct{}{}
            out[i] = transform(it)
            <-sem
        }(i, it)
    }
    wg.Wait()
    sort.Slice(out, func(a, b int) bool { return out[a] < out[b] })
    // keep := func(x int) bool { return x > 0 }
    return filter(out, func(x int) bool { return x > 0 })
}
""",
        ),
        (
            "cl16",
            "M_mixed",
            2,
            r"""
func retry(n int, op func() error) error {
    var err error
    for i := 0; i < n; i++ {
        if err = op(); err == nil {
            return nil
        }
    }
    msg := "retry: func() error { }"
    _ = msg
    cleanup := func() {
        reset()
    }
    defer cleanup()
    return wrap(err, func(e error) string { return e.Error() })
}
""",
        ),
        (
            "cl17",
            "M_mixed",
            1,
            r"""
type Cache struct {
    data map[string]int
}

func (c *Cache) Get(key string, load func(string) int) int {
    if v, ok := c.data[key]; ok {
        return v
    }
    v := load(key)
    c.data[key] = v
    return v
}

func lookup(c *Cache, k string) int {
    return c.Get(k, func(s string) int {
        return len(s)
    })
}
""",
        ),
    ],
    "debug_prints": [
        (
            "dp1",
            "P1_println",
            1,
            r"""
func show(x int) {
    fmt.Println(x)
}
""",
        ),
        (
            "dp2",
            "P2_printf",
            1,
            r"""
func show2(x int) {
    fmt.Printf("x=%d\n", x)
}
""",
        ),
        (
            "dp3",
            "P3_builtin_println",
            1,
            r"""
func trace(s string) {
    println("trace:", s)
}
""",
        ),
        (
            "dp4",
            "P4_fmt_print",
            1,
            r"""
func raw(s string) {
    fmt.Print(s)
}
""",
        ),
        (
            "dp5",
            "P5_two_on_one_line",
            2,
            r"""
func both(a, b string) {
    fmt.Print(a); fmt.Println(b)
}
""",
        ),
        (
            "dp6",
            "P6_aliased_import",
            1,
            r"""
import f "fmt"

func aliased(x int) {
    f.Println(x)
}
""",
        ),
        (
            "dp7",
            "P7_builtin_print",
            1,
            r"""
func dbg(n int) {
    print(n)
}
""",
        ),
        (
            "dp8",
            "F1_comment",
            0,
            r"""
func quiet(x int) int {
    // fmt.Println(x)
    /* fmt.Printf("%d", x) */
    return x
}
""",
        ),
        (
            "dp9",
            "F2_string",
            0,
            r"""
func src() string {
    return "fmt.Println(x); println(y)"
}
""",
        ),
        (
            "dp10",
            "F3_identifiers",
            0,
            r"""
func names(x int) {
    myPrintln(x)
    Printlnx(x)
    printer := 3
    _ = printer
}
""",
        ),
        (
            "dp11",
            "F4_sprintf_family",
            0,
            r"""
func fmtonly(x int) (string, error) {
    s := fmt.Sprintf("x=%d", x)
    e := fmt.Errorf("bad %d", x)
    return s, e
}
""",
        ),
        (
            "dp12",
            "F5_writer_target",
            0,
            r"""
func tobuf(x int) string {
    var buf bytes.Buffer
    fmt.Fprintf(&buf, "x=%d", x)
    fmt.Fprintln(&buf, "done")
    return buf.String()
}
""",
        ),
        (
            "dp13",
            "F6_logging_package",
            0,
            r"""
func logged(x int) {
    log.Printf("x=%d", x)
    log.Println("done")
}
""",
        ),
        (
            "dp14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `fmt.Println("hi")`
}
""",
        ),
        (
            "dp15",
            "F8_shadow_declaration",
            0,
            r"""
func Println(s string) string {
    return s + "\n"
}
""",
        ),
        (
            "dp16",
            "M_mixed",
            3,
            r"""
func process(items []string) int {
    count := 0
    for _, it := range items {
        // fmt.Println("item", it)
        if it == "" {
            continue
        }
        count++
        fmt.Printf("seen %s\n", it)
    }
    msg := fmt.Sprintf("total %d", count)
    fmt.Println(msg)
    note := "println(count)"
    _ = note
    println("debug", count)
    return count
}
""",
        ),
        (
            "dp17",
            "M_mixed",
            2,
            r"""
func dump(m map[string]int, w io.Writer) {
    if len(m) == 0 {
        return
    }
    keys := make([]string, 0, len(m))
    for k := range m {
        keys = append(keys, k)
    }
    sort.Strings(keys)
    for _, k := range keys {
        fmt.Fprintf(w, "%s=%d\n", k, m[k])
    }
    log.Printf("dumped %d keys", len(keys))
    fmt.Println("---")
    fmt.Print("end")
}
""",
        ),
        (
            "dp18",
            "M_mixed",
            4,
            r"""
/* debugging: fmt.Println(state) was here */
func step(state []int, i int) []int {
    if i < 0 || i >= len(state) {
        return state
    }
    println("step", i)
    state[i]++
    if state[i] > 3 {
        fmt.Println("overflow at", i)
        state[i] = 0
    }
    label := `fmt.Print("x")`
    _ = label
    fmt.Printf("%v\n", state)
    print(len(state))
    return state
}
""",
        ),
    ],
    "decorators": [
        (
            "de1",
            "P1_noinline",
            1,
            r"""
//go:noinline
func hot(x int) int {
    return x + 1
}
""",
        ),
        (
            "de2",
            "P2_generate",
            1,
            r"""
//go:generate stringer -type=Color
type Color int

func (c Color) Raw() int {
    return int(c)
}
""",
        ),
        (
            "de3",
            "P3_build_constraints",
            2,
            r"""
//go:build linux
// +build linux

package sys

func name() string {
    return "linux"
}
""",
        ),
        (
            "de4",
            "P4_embed",
            1,
            r"""
//go:embed hello.txt
var hello string

func greeting() string {
    return hello
}
""",
        ),
        (
            "de5",
            "P5_two_directives_stacked",
            2,
            r"""
//go:nosplit
//go:noescape
func copyBytes(dst, src *byte, n int)
""",
        ),
        (
            "de6",
            "P6_cgo_export",
            1,
            r"""
//export Add
func Add(a, b int) int {
    return a + b
}
""",
        ),
        (
            "de7",
            "P7_linkname",
            1,
            r"""
//go:linkname runtimeNano runtime.nanotime
func runtimeNano() int64
""",
        ),
        (
            "de8",
            "F1_space_after_slashes",
            0,
            r"""
// go:noinline is only a directive without the space
// go:generate neither
func ordinary(x int) int {
    return x
}
""",
        ),
        (
            "de9",
            "F2_block_comment",
            0,
            r"""
/* //go:noinline
   //go:generate echo hi */
func ordinary2(x int) int {
    return x
}
""",
        ),
        (
            "de10",
            "F3_string",
            0,
            r"""
func directive() string {
    return "//go:generate stringer -type=T"
}
""",
        ),
        (
            "de11",
            "F4_raw_string",
            0,
            r"""
func directive2() string {
    return `//go:embed secret.txt`
}
""",
        ),
        (
            "de12",
            "F5_identifier",
            0,
            r"""
func names() int {
    gogenerate := 1
    gobuild := 2
    noinline := 3
    return gogenerate + gobuild + noinline
}
""",
        ),
        (
            "de13",
            "F6_trailing_prose",
            0,
            r"""
func note(x int) int {
    // this is inlined by hand; do not use //go:noinline here
    return x * 2
}
""",
        ),
        (
            "de14",
            "F7_plain_doc_comment",
            0,
            r"""
// Total sums the values.
func Total(xs []int) int {
    n := 0
    for _, x := range xs {
        n += x
    }
    return n
}
""",
        ),
        (
            "de15",
            "M_mixed",
            3,
            r"""
//go:build !windows

package fast

import _ "embed"

//go:embed table.bin
var table []byte

// lookup finds the entry; it is not //go:noinline friendly
//
//go:nosplit
func lookup(i int) byte {
    if i < 0 || i >= len(table) {
        return 0
    }
    return table[i]
}

func label() string {
    return "//go:generate nothing"
}
""",
        ),
        (
            "de16",
            "M_mixed",
            4,
            r"""
//go:generate go run gen.go
//go:generate gofmt -w out.go

type Op int

const (
    Add Op = iota
    Sub
)

//go:noinline
func (o Op) Apply(a, b int) int {
    switch o {
    case Add:
        return a + b
    }
    return a - b
}

// go:noinline without the directive form
func helper() {}

//go:nosplit
func tiny() {}
""",
        ),
        (
            "de17",
            "M_mixed",
            2,
            r"""
/*
Package cache holds entries. Its build line is //go:build ignore here.
*/
package cache

//go:embed seed.json
var seed []byte

//go:noinline
func Get(k string) (string, bool) {
    // "//go:generate" would be wrong inside a body
    v, ok := store[k]
    if !ok {
        return "", false
    }
    return v, true
}
""",
        ),
    ],
    "doc": [
        (
            "dc1",
            "P1_function_doc",
            1,
            r"""
// Add returns the sum of a and b.
func Add(a, b int) int {
    return a + b
}
""",
        ),
        (
            "dc2",
            "P2_package_doc",
            1,
            r"""
// Package calc provides small arithmetic helpers.
package calc

func one() int {
    return 1
}
""",
        ),
        (
            "dc3",
            "P3_type_and_method_doc",
            2,
            r"""
// Counter counts events.
type Counter struct {
    n int
}

// Inc adds one to the counter.
func (c *Counter) Inc() {
    c.n++
}
""",
        ),
        (
            "dc4",
            "P4_block_comment_doc",
            1,
            r"""
/*
Parse reads a token stream and returns the parsed tree.
It never returns nil.
*/
func Parse(s string) *Tree {
    return &Tree{}
}
""",
        ),
        (
            "dc5",
            "P5_deprecated_paragraph",
            1,
            r"""
// Old computes the legacy value.
//
// Deprecated: use New instead.
func Old() int {
    return 0
}
""",
        ),
        (
            "dc6",
            "P6_const_group_doc",
            1,
            r"""
// Modes of operation.
const (
    ModeA = iota
    ModeB
)
""",
        ),
        (
            "dc7",
            "P7_var_doc",
            1,
            r"""
// ErrNotFound is returned when a key is missing.
var ErrNotFound = errors.New("not found")
""",
        ),
        (
            "dc8",
            "F1_comment_inside_body",
            0,
            r"""
func compute(x int) int {
    // double the input first
    y := x * 2
    // then add one
    return y + 1
}
""",
        ),
        (
            "dc9",
            "F2_trailing_comment",
            0,
            r"""
func trail(x int) int {
    y := x + 1 // add one
    return y   /* done */
}
""",
        ),
        (
            "dc10",
            "F3_detached_comment",
            0,
            r"""
// This comment is separated from the declaration by a blank line.

func detached() int {
    return 1
}
""",
        ),
        (
            "dc11",
            "F4_string_with_doc_form",
            0,
            r"""
func text() string {
    return "// Add returns the sum of a and b."
}
""",
        ),
        (
            "dc12",
            "F5_directive_comment",
            0,
            r"""
//go:noinline
func hot() int {
    return 1
}
""",
        ),
        (
            "dc13",
            "F6_todo_inside_body",
            0,
            r"""
func later(x int) int {
    // TODO: handle negative values
    // FIXME: overflow
    return x
}
""",
        ),
        (
            "dc14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `/* Add returns the sum. */`
}
""",
        ),
        (
            "dc15",
            "M_mixed",
            2,
            r"""
// Stack is a LIFO of ints.
type Stack struct {
    items []int
}

// Push appends v to the stack.
func (s *Stack) Push(v int) {
    s.items = append(s.items, v)
}

func (s *Stack) Pop() int {
    // an empty stack yields zero
    if len(s.items) == 0 {
        return 0
    }
    v := s.items[len(s.items)-1]
    s.items = s.items[:len(s.items)-1] // shrink
    return v
}
""",
        ),
        (
            "dc16",
            "M_mixed",
            3,
            r"""
// Package store keeps key/value pairs.
package store

// Get returns the value for k.
func Get(k string) (string, bool) {
    // direct lookup
    v, ok := data[k]
    return v, ok
}

/* Set stores v under k. */
func Set(k, v string) {
    data[k] = v
}

func internal() string {
    // not documented
    return "// Del removes k."
}
""",
        ),
        (
            "dc17",
            "M_mixed",
            2,
            r"""
// Config holds settings.
//
// Deprecated: use Options.
type Config struct {
    Name string
    Port int
}

var defaults = Config{Name: "x", Port: 80}

/*
Load reads a Config from disk.
*/
func Load(path string) (*Config, error) {
    // open the file first
    data, err := os.ReadFile(path)
    if err != nil {
        return nil, err
    }
    _ = data
    return &defaults, nil
}
""",
        ),
    ],
    "io": [
        (
            "io1",
            "P1_readfile",
            1,
            r"""
func load(path string) ([]byte, error) {
    data, err := os.ReadFile(path)
    return data, err
}
""",
        ),
        (
            "io2",
            "P2_writefile",
            1,
            r"""
func save(path string, b []byte) error {
    return os.WriteFile(path, b, 0644)
}
""",
        ),
        (
            "io3",
            "P3_http_get",
            1,
            r"""
func fetch(url string) (*http.Response, error) {
    return http.Get(url)
}
""",
        ),
        (
            "io4",
            "P4_net_dial",
            1,
            r"""
func connect(addr string) (net.Conn, error) {
    return net.Dial("tcp", addr)
}
""",
        ),
        (
            "io5",
            "P5_sql_query",
            1,
            r"""
func rows(db *sql.DB, q string) (*sql.Rows, error) {
    return db.Query(q)
}
""",
        ),
        (
            "io6",
            "P6_repeated",
            3,
            r"""
func merge(a, b, out string) error {
    x, _ := os.ReadFile(a)
    y, _ := os.ReadFile(b)
    return os.WriteFile(out, append(x, y...), 0600)
}
""",
        ),
        (
            "io7",
            "P7_open_and_create",
            2,
            r"""
func copyFile(src, dst string) error {
    in, err := os.Open(src)
    if err != nil {
        return err
    }
    out, err := os.Create(dst)
    if err != nil {
        return err
    }
    _, _ = in, out
    return nil
}
""",
        ),
        (
            "io8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // os.ReadFile(path)
    /* http.Get(url) and net.Dial("tcp", a) */
    return 1
}
""",
        ),
        (
            "io9",
            "F2_string",
            0,
            r"""
func src() string {
    return "os.ReadFile(p); os.WriteFile(p, b, 0644); http.Get(u)"
}
""",
        ),
        (
            "io10",
            "F3_identifiers",
            0,
            r"""
func names(p string) {
    readFileCached(p)
    myhttp.GetAll(p)
    writeFileLater := p
    _ = writeFileLater
}
""",
        ),
        (
            "io11",
            "F4_in_memory_readers_writers",
            0,
            r"""
func mem(s string) string {
    r := strings.NewReader(s)
    _ = r
    var buf bytes.Buffer
    buf.Write([]byte(s))
    buf.WriteString("x")
    var sb strings.Builder
    sb.WriteString(s)
    return sb.String() + buf.String()
}
""",
        ),
        (
            "io12",
            "F5_path_manipulation",
            0,
            r"""
func where(dir, name string) string {
    p := filepath.Join(dir, name)
    return filepath.Base(p) + filepath.Ext(p)
}
""",
        ),
        (
            "io13",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `os.Open("x"); net.Dial("tcp", ":80")`
}
""",
        ),
        (
            "io14",
            "F7_shadow_declaration",
            0,
            r"""
func ReadFile(name string) ([]byte, error) {
    return nil, nil
}
""",
        ),
        (
            "io15",
            "M_mixed",
            2,
            r"""
// loadConfig reads the file named by path; os.Open is not used here.
func loadConfig(path string) (*Config, error) {
    data, err := os.ReadFile(path)
    if err != nil {
        return nil, err
    }
    cfg := &Config{}
    if err := json.Unmarshal(data, cfg); err != nil {
        return nil, err
    }
    cfg.Name = strings.TrimSpace(cfg.Name)
    cfg.Path = filepath.Clean(path)
    note := "saved with os.WriteFile later"
    _ = note
    out, _ := json.Marshal(cfg)
    return cfg, os.WriteFile(path+".bak", out, 0600)
}
""",
        ),
        (
            "io16",
            "M_mixed",
            3,
            r"""
func download(url, dst string) error {
    resp, err := http.Get(url)
    if err != nil {
        return err
    }
    body, err := io.ReadAll(resp.Body)
    if err != nil {
        return err
    }
    if len(body) == 0 {
        return errEmpty
    }
    sum := fmt.Sprintf("%x", sha256.Sum256(body))
    _ = sum
    return os.WriteFile(dst, body, 0644)
}
""",
        ),
        (
            "io17",
            "M_mixed",
            2,
            r"""
func stage(src, dst string) error {
    // filepath.Join only builds a string
    full := filepath.Join(dst, filepath.Base(src))
    in, err := os.Open(src)
    if err != nil {
        return err
    }
    out, err := os.Create(full)
    if err != nil {
        return err
    }
    r := strings.NewReader("header")
    var buf bytes.Buffer
    buf.Write([]byte("x"))
    _, _, _ = in, out, r
    return nil
}
""",
        ),
    ],
    "panics_and_aborts": [
        (
            "pa1",
            "P1_panic",
            1,
            r"""
func must(ok bool) {
    if !ok {
        panic("invariant broken")
    }
}
""",
        ),
        (
            "pa2",
            "P2_os_exit",
            1,
            r"""
func quit() {
    os.Exit(2)
}
""",
        ),
        (
            "pa3",
            "P3_log_fatalf",
            1,
            r"""
func die(err error) {
    log.Fatalf("fatal: %v", err)
}
""",
        ),
        (
            "pa4",
            "P4_log_panicln",
            1,
            r"""
func boom() {
    log.Panicln("boom")
}
""",
        ),
        (
            "pa5",
            "P5_two_panics",
            2,
            r"""
func pick(n int) string {
    if n < 0 {
        panic("negative")
    }
    if n > 9 {
        panic("too big")
    }
    return "ok"
}
""",
        ),
        (
            "pa6",
            "P6_panic_with_call_arg",
            1,
            r"""
func bad(n int) {
    panic(fmt.Sprintf("bad value %d", n))
}
""",
        ),
        (
            "pa7",
            "P7_aliased_import",
            1,
            r"""
import o "os"

func leave() {
    o.Exit(1)
}
""",
        ),
        (
            "pa8",
            "P8_log_fatal_err",
            1,
            r"""
func check(err error) {
    if err != nil {
        log.Fatal(err)
    }
}
""",
        ),
        (
            "pa9",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // panic("x") and os.Exit(1)
    /* log.Fatal(err) */
    return 1
}
""",
        ),
        (
            "pa10",
            "F2_string",
            0,
            r"""
func src() string {
    return "panic(err); os.Exit(3); log.Fatalf(msg)"
}
""",
        ),
        (
            "pa11",
            "F3_recover_only",
            0,
            r"""
func safe(f func()) (err error) {
    defer func() {
        if r := recover(); r != nil {
            err = fmt.Errorf("recovered: %v", r)
        }
    }()
    f()
    return nil
}
""",
        ),
        (
            "pa12",
            "F4_returned_errors",
            0,
            r"""
func parse(s string) (int, error) {
    if s == "" {
        return 0, errors.New("empty")
    }
    return len(s), nil
}
""",
        ),
        (
            "pa13",
            "F5_identifiers",
            0,
            r"""
func names() {
    mypanic(1)
    panicked := true
    exitCode := 2
    _, _ = panicked, exitCode
    os.Getpid()
}
""",
        ),
        (
            "pa14",
            "F6_logging_not_fatal",
            0,
            r"""
func note(err error) {
    log.Printf("warn: %v", err)
    log.Println("continuing")
}
""",
        ),
        (
            "pa15",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `panic("x"); os.Exit(1)`
}
""",
        ),
        (
            "pa16",
            "M_mixed",
            2,
            r"""
// mustParse aborts on bad input; recover is not a panic.
func mustParse(s string) int {
    n, err := strconv.Atoi(s)
    if err != nil {
        panic(err)
    }
    if n < 0 {
        log.Printf("negative %d", n)
        os.Exit(3)
    }
    defer func() {
        _ = recover()
    }()
    msg := "panic(n)"
    _ = msg
    return n
}
""",
        ),
        (
            "pa17",
            "M_mixed",
            3,
            r"""
func run(args []string) int {
    if len(args) < 2 {
        fmt.Fprintln(os.Stdout, "usage: tool <file>")
        return 2
    }
    cfg, err := load(args[1])
    if err != nil {
        log.Fatalf("load: %v", err)
    }
    if cfg == nil {
        panic("nil config")
    }
    if cfg.Name == "" {
        os.Exit(4)
    }
    return 0
}
""",
        ),
        (
            "pa18",
            "M_mixed",
            1,
            r"""
func lookup(m map[string]int, k string) int {
    v, ok := m[k]
    if !ok {
        return -1
    }
    exit := func(code int) int { return code }
    _ = exit
    // a real panic would use panic(...) here
    for i := 0; i < v; i++ {
        if i > 1000 {
            panic("runaway loop")
        }
    }
    return v
}
""",
        ),
    ],
    "regex_execution": [
        (
            "rx1",
            "P1_must_compile",
            1,
            r"""
func digits() *regexp.Regexp {
    return regexp.MustCompile(`^\d+$`)
}
""",
        ),
        (
            "rx2",
            "P2_package_match",
            1,
            r"""
func isHex(s string) bool {
    ok, _ := regexp.MatchString("^[0-9a-f]+$", s)
    return ok
}
""",
        ),
        (
            "rx3",
            "P3_method_replace",
            1,
            r"""
func dash(re *regexp.Regexp, s string) string {
    return re.ReplaceAllString(s, "-")
}
""",
        ),
        (
            "rx4",
            "P4_compile_and_find_all",
            2,
            r"""
func words(s string) ([]string, error) {
    re, err := regexp.Compile(`\w+`)
    if err != nil {
        return nil, err
    }
    return re.FindAllString(s, -1), nil
}
""",
        ),
        (
            "rx5",
            "P5_split",
            1,
            r"""
func cut(re *regexp.Regexp, s string) []string {
    return re.Split(s, -1)
}
""",
        ),
        (
            "rx6",
            "P6_posix",
            1,
            r"""
func posix() *regexp.Regexp {
    return regexp.MustCompilePOSIX(`a+b`)
}
""",
        ),
        (
            "rx7",
            "P7_submatch",
            1,
            r"""
func version(re *regexp.Regexp, s string) []string {
    return re.FindStringSubmatch(s)
}
""",
        ),
        (
            "rx8",
            "P8_match_string_method",
            1,
            r"""
func has(re *regexp.Regexp, s string) bool {
    return re.MatchString(s)
}
""",
        ),
        (
            "rx9",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // regexp.MustCompile(`a+`)
    /* re.FindAllString(s, -1) */
    return 1
}
""",
        ),
        (
            "rx10",
            "F2_string",
            0,
            r"""
func src() string {
    return "regexp.MatchString(p, s); re.ReplaceAllString(s, x)"
}
""",
        ),
        (
            "rx11",
            "F3_plain_string_funcs",
            0,
            r"""
func plain(s string) []string {
    s = strings.Replace(s, "a", "b", -1)
    _ = strings.Contains(s, "x")
    return strings.Split(s, ",")
}
""",
        ),
        (
            "rx12",
            "F4_glob_match",
            0,
            r"""
func glob(name string) bool {
    ok, _ := filepath.Match("*.go", name)
    return ok
}
""",
        ),
        (
            "rx13",
            "F5_pattern_text_only",
            0,
            r"""
const pattern = `^\d{3}-\d{4}$`

func describe() string {
    return pattern
}
""",
        ),
        (
            "rx14",
            "F6_identifiers",
            0,
            r"""
func names() {
    regexpCache := map[string]int{}
    myregexp.Do()
    compiledPatterns := 3
    _, _ = regexpCache, compiledPatterns
}
""",
        ),
        (
            "rx15",
            "F7_shadow_declaration",
            0,
            r"""
func Compile(s string) string {
    return s
}
""",
        ),
        (
            "rx16",
            "M_mixed",
            4,
            r"""
var emailRe = regexp.MustCompile(`^[^@]+@[^@]+$`)

func validate(addr string) (string, bool) {
    // regexp.MatchString would recompile every call
    addr = strings.TrimSpace(addr)
    if !emailRe.MatchString(addr) {
        return "", false
    }
    parts := strings.Split(addr, "@")
    dots := regexp.MustCompile(`\.+`)
    clean := dots.ReplaceAllString(parts[1], ".")
    label := "re.Split(x, -1)"
    _ = label
    return parts[0] + "@" + clean, true
}
""",
        ),
        (
            "rx17",
            "M_mixed",
            2,
            r"""
func parseLine(line string) (key, val string, ok bool) {
    line = strings.TrimSpace(line)
    if len(line) > 4096 {
        return "", "", false
    }
    if line == "" || strings.HasPrefix(line, "#") {
        return "", "", false
    }
    re := regexp.MustCompile(`^(\w+)\s*=\s*(.*)$`)
    m := re.FindStringSubmatch(line)
    if m == nil {
        parts := strings.Split(line, "=")
        return parts[0], "", false
    }
    return m[1], m[2], true
}
""",
        ),
        (
            "rx18",
            "M_mixed",
            4,
            r"""
func scrub(logs []string, secret *regexp.Regexp) []string {
    if len(logs) == 0 {
        return nil
    }
    out := make([]string, 0, len(logs))
    ws := regexp.MustCompile(`\s+`)
    for _, l := range logs {
        if secret.MatchString(l) {
            l = secret.ReplaceAllString(l, "***")
        }
        l = ws.ReplaceAllString(l, " ")
        out = append(out, l)
    }
    _ = filepath.Base("x")
    return out
}
""",
        ),
    ],
    "short_circuit": [
        (
            "sc1",
            "P1_and",
            1,
            r"""
func both(a, b bool) bool {
    return a && b
}
""",
        ),
        (
            "sc2",
            "P2_or",
            1,
            r"""
func either(a, b bool) bool {
    return a || b
}
""",
        ),
        (
            "sc3",
            "P3_chain",
            2,
            r"""
func mix(a, b, c bool) bool {
    return a && b || c
}
""",
        ),
        (
            "sc4",
            "P4_multiline",
            2,
            r"""
func ready(a, b, c bool) bool {
    return a &&
        b &&
        c
}
""",
        ),
        (
            "sc5",
            "P5_in_if",
            1,
            r"""
func bad(err error, x *int) bool {
    if err != nil || x == nil {
        return true
    }
    return false
}
""",
        ),
        (
            "sc6",
            "P6_nested_parens",
            3,
            r"""
func quad(a, b, c, d bool) bool {
    return (a && b) || (c && d)
}
""",
        ),
        (
            "sc7",
            "P7_in_for_condition",
            1,
            r"""
func drain(i, n int, ok bool) int {
    for i < n && ok {
        i++
    }
    return i
}
""",
        ),
        (
            "sc8",
            "P8_triple_or",
            2,
            r"""
func any3(a, b, c bool) bool {
    return a || b || c
}
""",
        ),
        (
            "sc9",
            "F1_comment",
            0,
            r"""
func quiet(a bool) bool {
    // a && b || c
    /* a || b && c */
    return a
}
""",
        ),
        (
            "sc10",
            "F2_string",
            0,
            r"""
func src() string {
    return "a && b || c"
}
""",
        ),
        (
            "sc11",
            "F3_bitwise",
            0,
            r"""
func bits(a, b, c int) int {
    return a & b | c
}
""",
        ),
        (
            "sc12",
            "F4_address_of",
            0,
            r"""
func ptrs(v int) *int {
    p := &v
    q := &Config{}
    _ = q
    return p
}
""",
        ),
        (
            "sc13",
            "F5_rune_and_raw",
            0,
            r"""
func ops() (rune, string) {
    return '&', `a && b || c`
}
""",
        ),
        (
            "sc14",
            "F6_channel_ops",
            0,
            r"""
func chans(ch chan int) int {
    ch <- 1
    return <-ch
}
""",
        ),
        (
            "sc15",
            "F7_and_not",
            0,
            r"""
func clearBits(x, m uint8) uint8 {
    return x &^ m
}
""",
        ),
        (
            "sc16",
            "M_mixed",
            3,
            r"""
func admit(u *User, req *Request) bool {
    // u != nil && u.Active is the fast path
    if u == nil || !u.Active {
        return false
    }
    flags := u.Flags & req.Mask
    if flags != 0 && req.Level >= u.Level {
        return true
    }
    note := "a && b || c"
    _ = note
    for i := 0; i < len(req.Tags) && i < 8; i++ {
        if req.Tags[i] == u.Role {
            return true
        }
    }
    return false
}
""",
        ),
        (
            "sc17",
            "M_mixed",
            3,
            r"""
func inRange(x, lo, hi int, strict bool) bool {
    p := &x
    q := *p
    if strict {
        return q > lo && q < hi
    }
    return q >= lo && q <= hi || q == 0
}

func mask(v, m uint32) uint32 {
    // an empty mask keeps every bit
    if m == 0 {
        return v
    }
    return v & m
}
""",
        ),
        (
            "sc18",
            "M_mixed",
            5,
            r"""
func valid(cfg *Config) error {
    if cfg == nil || cfg.Name == "" {
        return errBad
    }
    ok := cfg.Port > 0 && cfg.Port < 65536
    if !ok || (cfg.TLS && cfg.Cert == "") {
        return errBad
    }
    switch {
    case cfg.Retries < 0 || cfg.Retries > 10:
        return errBad
    }
    /* cfg.A && cfg.B */
    return nil
}
""",
        ),
    ],
    "thread_sleeps": [
        (
            "ts1",
            "P1_second",
            1,
            r"""
func pause() {
    time.Sleep(time.Second)
}
""",
        ),
        (
            "ts2",
            "P2_scaled",
            1,
            r"""
func nap() {
    time.Sleep(100 * time.Millisecond)
}
""",
        ),
        (
            "ts3",
            "P3_in_loop",
            1,
            r"""
func poll(ready func() bool) {
    for !ready() {
        time.Sleep(10 * time.Millisecond)
    }
}
""",
        ),
        (
            "ts4",
            "P4_aliased_import",
            1,
            r"""
import t "time"

func snooze() {
    t.Sleep(5)
}
""",
        ),
        (
            "ts5",
            "P5_two_sleeps",
            2,
            r"""
func twice() {
    time.Sleep(time.Second)
    time.Sleep(2 * time.Second)
}
""",
        ),
        (
            "ts6",
            "P6_after_channel",
            1,
            r"""
func wait(d time.Duration) {
    <-time.After(d)
}
""",
        ),
        (
            "ts7",
            "P7_after_func",
            1,
            r"""
func later(d time.Duration, f func()) {
    time.AfterFunc(d, f)
}
""",
        ),
        (
            "ts8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // time.Sleep(time.Second)
    /* time.Sleep(5) */
    return 1
}
""",
        ),
        (
            "ts9",
            "F2_string",
            0,
            r"""
func src() string {
    return "time.Sleep(time.Second)"
}
""",
        ),
        (
            "ts10",
            "F3_clock_read",
            0,
            r"""
func stamp() time.Time {
    return time.Now()
}
""",
        ),
        (
            "ts11",
            "F4_duration_value_only",
            0,
            r"""
func timeout() time.Duration {
    d := 5 * time.Second
    return d
}
""",
        ),
        (
            "ts12",
            "F5_identifiers",
            0,
            r"""
func names() {
    sleepMs := 5
    mySleep(sleepMs)
    sleeper := 1
    _ = sleeper
}
""",
        ),
        (
            "ts13",
            "F6_other_waits",
            0,
            r"""
func join(wg *sync.WaitGroup, ctx context.Context) {
    runtime.Gosched()
    wg.Wait()
    <-ctx.Done()
}
""",
        ),
        (
            "ts14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `time.Sleep(10)`
}
""",
        ),
        (
            "ts15",
            "F8_shadow_declaration",
            0,
            r"""
func Sleep(d int) int {
    return d
}
""",
        ),
        (
            "ts16",
            "M_mixed",
            2,
            r"""
func retry(op func() error, tries int) error {
    var err error
    delay := 50 * time.Millisecond
    for i := 0; i < tries; i++ {
        if err = op(); err == nil {
            return nil
        }
        // time.Sleep(delay) would go here in the sync version
        log.Printf("retry %d", i)
        time.Sleep(delay)
        delay *= 2
    }
    msg := "time.Sleep(forever)"
    _ = msg
    time.Sleep(time.Second)
    return err
}
""",
        ),
        (
            "ts17",
            "M_mixed",
            2,
            r"""
func heartbeat(stop chan struct{}, beat func()) {
    started := time.Now()
    for {
        select {
        case <-stop:
            return
        case <-time.After(time.Second):
            beat()
        }
        if time.Since(started) > time.Hour {
            return
        }
        time.Sleep(time.Millisecond)
    }
}
""",
        ),
        (
            "ts18",
            "M_mixed",
            3,
            r"""
func backoff(n int) time.Duration {
    d := time.Duration(n) * time.Second
    if d > time.Minute {
        d = time.Minute
    }
    return d
}

func waitFor(check func() bool) bool {
    for i := 0; i < 5; i++ {
        if check() {
            return true
        }
        time.Sleep(backoff(i))
    }
    // timer.After(backoff(9)) is a different API
    time.AfterFunc(time.Second, func() {})
    <-time.After(time.Millisecond)
    return false
}
""",
        ),
    ],
    "time_date_logic": [
        (
            "td1",
            "P1_now",
            1,
            r"""
func stamp() time.Time {
    return time.Now()
}
""",
        ),
        (
            "td2",
            "P2_since",
            1,
            r"""
func elapsed(start time.Time) time.Duration {
    return time.Since(start)
}
""",
        ),
        (
            "td3",
            "P3_format",
            1,
            r"""
func day(t time.Time) string {
    return t.Format("2006-01-02")
}
""",
        ),
        (
            "td4",
            "P4_parse",
            1,
            r"""
func read(s string) (time.Time, error) {
    return time.Parse(time.RFC3339, s)
}
""",
        ),
        (
            "td5",
            "P5_add_duration",
            1,
            r"""
func tomorrow(t time.Time) time.Time {
    return t.Add(24 * time.Hour)
}
""",
        ),
        (
            "td6",
            "P6_date_and_utc",
            2,
            r"""
func epoch() time.Time {
    d := time.Date(1970, time.January, 1, 0, 0, 0, 0, time.UTC)
    return d.UTC()
}
""",
        ),
        (
            "td7",
            "P7_chain",
            3,
            r"""
func inAnHour() string {
    return time.Now().Add(time.Hour).Format(time.Kitchen)
}
""",
        ),
        (
            "td8",
            "P8_sub_and_unix",
            3,
            r"""
func gap(a, b int64) time.Duration {
    return time.Unix(a, 0).Sub(time.Unix(b, 0))
}
""",
        ),
        (
            "td9",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // time.Now() and t.Format("x")
    /* time.Since(start) */
    return 1
}
""",
        ),
        (
            "td10",
            "F2_string",
            0,
            r"""
func src() string {
    return "time.Now().Add(time.Hour)"
}
""",
        ),
        (
            "td11",
            "F3_sleep_belongs_elsewhere",
            0,
            r"""
func pause() {
    time.Sleep(time.Second)
}
""",
        ),
        (
            "td12",
            "F4_identifiers",
            0,
            r"""
func names() {
    timeout := 3
    nowPlaying()
    uptime := 5
    _, _ = timeout, uptime
}
""",
        ),
        (
            "td13",
            "F5_duration_type_only",
            0,
            r"""
func wait(d time.Duration, t time.Time) (time.Duration, time.Time) {
    return d, t
}
""",
        ),
        (
            "td14",
            "F6_non_time_format",
            0,
            r"""
func label(n int) string {
    s := fmt.Sprintf("n=%d", n)
    return strings.ToUpper(s)
}
""",
        ),
        (
            "td15",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `time.Date(2020, 1, 1, 0, 0, 0, 0, time.UTC)`
}
""",
        ),
        (
            "td16",
            "F8_shadow_declaration",
            0,
            r"""
func Now() int {
    return 0
}
""",
        ),
        (
            "td17",
            "M_mixed",
            4,
            r"""
type Entry struct {
    Created time.Time
    Name    string
}

func newEntry(name string) *Entry {
    return &Entry{Created: time.Now(), Name: name}
}

func (e *Entry) Age() time.Duration {
    return time.Since(e.Created)
}

func (e *Entry) Label() string {
    // time.Now() would make this impure
    s := e.Created.Format("Jan 2")
    t := e.Created.Add(time.Hour)
    _ = t
    return e.Name + " " + s
}
""",
        ),
        (
            "td18",
            "M_mixed",
            3,
            r"""
func deadline(base time.Time, days int) time.Time {
    if days < 0 {
        days = 0
    }
    // clamp the offset to one year
    if days > 365 {
        days = 365
    }
    d := base.AddDate(0, 0, days)
    if d.Weekday() == time.Saturday {
        d = d.Add(48 * time.Hour)
    }
    msg := "time.Now().Format(x)"
    _ = msg
    return d
}
""",
        ),
        (
            "td19",
            "M_mixed",
            3,
            r"""
func report(start time.Time, n int) string {
    if n <= 0 {
        return ""
    }
    var parts []string
    total := 0
    for i := 0; i < n; i++ {
        parts = append(parts, strconv.Itoa(i))
        total += len(parts[i])
    }
    took := time.Since(start)
    time.Sleep(time.Millisecond)
    out := strings.Join(parts, ",")
    return fmt.Sprintf("%s (%d bytes) in %v at %s", out, total, took, time.Now().Format("15:04"))
}
""",
        ),
    ],
}

ADDED: dict[str, list[tuple[str, str, int, str]]] = {
    "args": [
        (
            "ar_multiline",
            "P_multiline_trailing_comma",
            3,
            "\nfunc send(\n    to string,\n    body []byte,\n    opts map[string]int,\n) error {\n    _ = to\n    return nil\n}\n",
        )
    ],
    "bitwise_ops": [
        ("bw_typeset_union", "F_type_set_union", 0, "\nfunc Sum[N ~int | ~float64](a, b N) N {\n    return a + b\n}\n")
    ],
    "branch": [
        (
            "br_switch_init_fallthrough",
            "P_switch_init_multi_case",
            3,
            "\nfunc bucket(n int) int {\n    switch r := n % 4; r {\n    case 0, 1:\n        n++\n        fallthrough\n    case 2:\n        n *= 2\n    }\n    return n\n}\n",
        )
    ],
    "closures": [
        (
            "cl_method_value",
            "F_method_value_and_expression",
            0,
            "\ntype S struct{ n int }\n\nfunc (s *S) Do(x int) int {\n    return x + s.n\n}\n\nfunc bind(s *S) int {\n    f := s.Do\n    g := (*S).Do\n    h := strings.ToUpper\n    _ = h\n    return f(1) + g(s, 2)\n}\n",
        )
    ],
    "debug_prints": [
        (
            "dp_defer_print",
            "P_deferred_print",
            2,
            '\nfunc finish(name string, n int) {\n    defer fmt.Println("done", name)\n    defer fmt.Printf("n=%d\\n", n)\n}\n',
        )
    ],
    "decorators": [
        (
            "de_trailing_directive",
            "F_trailing_directive",
            0,
            "\nfunc inc(n int) int {\n    m := n + 1 //go:noinline\n    return m\n}\n",
        )
    ],
    "doc": [
        (
            "dc_interface_doc",
            "P_interface_doc",
            1,
            "\n// Shape is anything with an area.\ntype Shape interface {\n    Area() float64\n}\n\nfunc unit() float64 {\n    return 1\n}\n",
        )
    ],
    "io": [
        (
            "io_readdir_openfile",
            "P_readdir_openfile",
            2,
            "\nfunc scan(dir, logPath string) error {\n    ents, err := os.ReadDir(dir)\n    if err != nil {\n        return err\n    }\n    f, err := os.OpenFile(logPath, os.O_APPEND|os.O_WRONLY, 0644)\n    if err != nil {\n        return err\n    }\n    _, _ = ents, f\n    return nil\n}\n",
        )
    ],
    "panics_and_aborts": [
        (
            "pa_repanic",
            "P_repanic_in_deferred",
            1,
            "\nfunc guard(f func()) {\n    defer func() {\n        if r := recover(); r != nil {\n            panic(r)\n        }\n    }()\n    f()\n}\n",
        )
    ],
    "regex_execution": [
        (
            "rx_bytes_methods",
            "P_byte_slice_methods",
            2,
            "\nfunc probe(re *regexp.Regexp, b []byte) (bool, []int) {\n    ok := re.Match(b)\n    return ok, re.FindIndex(b)\n}\n",
        )
    ],
    "short_circuit": [
        (
            "sc_switch_case",
            "P_in_switch_case",
            2,
            '\nfunc sign(x, y int) string {\n    switch {\n    case x > 0 && y > 0:\n        return "pp"\n    case x < 0 || y < 0:\n        return "n"\n    }\n    return "z"\n}\n',
        )
    ],
    "thread_sleeps": [
        (
            "ts_in_goroutine",
            "P_sleep_in_goroutine",
            1,
            "\nfunc later(d time.Duration, f func()) {\n    go func() {\n        time.Sleep(d)\n        f()\n    }()\n}\n",
        )
    ],
    "time_date_logic": [
        (
            "td_zone",
            "P_timezone_calls",
            2,
            "\nfunc zone(t time.Time, name string) time.Time {\n    loc, err := time.LoadLocation(name)\n    if err != nil {\n        return t\n    }\n    return t.In(loc)\n}\n",
        )
    ],
}
XFAIL: dict[tuple[str, str], str] = {
    ("closures", "cl6"): "https://github.com/squid-protocol/gitgalaxy/issues/9916",
    ("decorators", "de3"): "https://github.com/squid-protocol/gitgalaxy/issues/9917",
    ("decorators", "de6"): "https://github.com/squid-protocol/gitgalaxy/issues/9917",
    ("io", "io5"): "https://github.com/squid-protocol/gitgalaxy/issues/9918",
    ("regex_execution", "rx6"): "https://github.com/squid-protocol/gitgalaxy/issues/9919",
    ("regex_execution", "rx_bytes_methods"): "https://github.com/squid-protocol/gitgalaxy/issues/9919",
    (
        "time_date_logic",
        "td6",
    ): "already-known: https://github.com/squid-protocol/gitgalaxy/issues/9815 (closed; fix covers a closed method list and function-local bindings: UTC/Weekday and field receivers like e.Created.Format stay uncounted)",
    (
        "time_date_logic",
        "td17",
    ): "already-known: https://github.com/squid-protocol/gitgalaxy/issues/9815 (closed; fix covers a closed method list and function-local bindings: UTC/Weekday and field receivers like e.Created.Format stay uncounted)",
    (
        "time_date_logic",
        "td18",
    ): "already-known: https://github.com/squid-protocol/gitgalaxy/issues/9815 (closed; fix covers a closed method list and function-local bindings: UTC/Weekday and field receivers like e.Created.Format stay uncounted)",
}


# ---------------------------------------------------------------------------------------------------------------------
# harness (self-contained: every holdout file carries its own copy, pytest loads each file on its own)
# ---------------------------------------------------------------------------------------------------------------------
_ALL = {fam: list(cases) + list(ADDED.get(fam, [])) for fam, cases in CASES.items()}


def _params(with_xfail: bool):
    out = []
    for fam, cases in _ALL.items():
        for c in cases:
            reason = XFAIL.get((fam, c[0])) if with_xfail else None
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            out.append(pytest.param(fam, c, id=f"{fam}-{c[0]}", marks=marks))
    return out


@pytest.mark.parametrize(("family", "case"), _params(True))
def test_case(family, case):
    from tests.tools import family_planted_runner as fpr

    assert fpr.run_snippet(LANGUAGE, family, case[3]) == case[2]


@pytest.mark.parametrize("family", sorted(CASES))
def test_set_shape(family):
    """>= 5 plant forms, >= 5 fake-out classes, >= 3 mixed functions of 15+ lines (SOP-004 section 2)."""
    cases = CASES[family]
    plants = [c for c in cases if c[2] >= 1 and c[1] != "M_mixed"]
    fakes = {c[1] for c in cases if c[2] == 0}
    mixed = [c for c in cases if c[1] == "M_mixed"]
    assert len(plants) >= 5
    assert len(fakes) >= 5
    assert len(mixed) >= 3
    assert all(len(c[3].strip().splitlines()) >= 15 and c[2] >= 1 for c in mixed)
    assert len({c[0] for c in _ALL[family]}) == len(_ALL[family])


@pytest.mark.parametrize(("family", "case"), _params(False))
def test_snippet_parses_with_tree_sitter_go(family, case):
    """Every snippet is real Go: tree-sitter go reports no error node."""
    from tests.tools.family_oracle_ts import get_parser

    tree = get_parser("go").parse(case[3].encode("utf-8"))
    assert not tree.root_node.has_error, f"{family}/{case[0]} does not parse as Go"
