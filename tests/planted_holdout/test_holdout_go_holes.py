# ruff: noqa: S101
"""SOP-004 blind HOLDOUT for Go, the other 9 families (cleanup, concurrency, explicit_casts, generics, reflection,
state_mutation, sync_locks, telemetry, test). Same method, rulings and harness as test_holdout_go.py (read its docstring).

Written from the signal contracts and the Go specification before the Go rules, the first planted set, its issues or its
fixes were read. Every snippet parses with tree-sitter go (asserted below). Case tuple: (id, class, expected k, code).
"""

from __future__ import annotations

import pytest

LANGUAGE = "go"

CASES = {
    "cleanup": [
        (
            "cu1",
            "P1_close",
            1,
            r"""
func shut(f *os.File) {
    f.Close()
}
""",
        ),
        (
            "cu2",
            "P2_os_remove",
            1,
            r"""
func drop(p string) error {
    return os.Remove(p)
}
""",
        ),
        (
            "cu3",
            "P3_delete_map_entry",
            1,
            r"""
func forget(m map[string]int, k string) {
    delete(m, k)
}
""",
        ),
        (
            "cu4",
            "P4_close_channel",
            1,
            r"""
func finish(ch chan int) {
    close(ch)
}
""",
        ),
        (
            "cu5",
            "P5_defer_close",
            1,
            r"""
func body(resp *http.Response) {
    defer resp.Body.Close()
}
""",
        ),
        (
            "cu6",
            "P6_remove_all",
            1,
            r"""
func wipe(dir string) error {
    return os.RemoveAll(dir)
}
""",
        ),
        (
            "cu7",
            "P7_defer_cancel",
            1,
            r"""
func scoped(parent context.Context) {
    ctx, cancel := context.WithCancel(parent)
    defer cancel()
    _ = ctx
}
""",
        ),
        (
            "cu8",
            "P8_clear_builtin",
            1,
            r"""
func reset(m map[string]int) {
    clear(m)
}
""",
        ),
        (
            "cu9",
            "P9_close_and_remove",
            2,
            r"""
func discard(f *os.File, name string) {
    f.Close()
    os.Remove(name)
}
""",
        ),
        (
            "cu10",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // f.Close() and os.Remove(p)
    /* delete(m, k); close(ch) */
    return 1
}
""",
        ),
        (
            "cu11",
            "F2_string",
            0,
            r"""
func src() string {
    return "defer f.Close(); os.RemoveAll(d); delete(m, k)"
}
""",
        ),
        (
            "cu12",
            "F3_identifiers",
            0,
            r"""
func names() {
    closeEnough(1)
    deleted := true
    cfg.CloseTimeout = 3
    _ = deleted
}
""",
        ),
        (
            "cu13",
            "F4_deferred_unlock_is_sync",
            0,
            r"""
func guarded(mu *sync.Mutex) int {
    mu.Lock()
    defer mu.Unlock()
    return 1
}
""",
        ),
        (
            "cu14",
            "F5_acquire_not_release",
            0,
            r"""
func acquire(p string) (*os.File, error) {
    f, err := os.Open(p)
    if err != nil {
        return nil, err
    }
    return f, nil
}
""",
        ),
        (
            "cu15",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `defer f.Close(); close(ch)`
}
""",
        ),
        (
            "cu16",
            "F7_shadow_declaration",
            0,
            r"""
func Close(name string) string {
    return name
}
""",
        ),
        (
            "cu17",
            "M_mixed",
            3,
            r"""
func copyFile(src, dst string) error {
    in, err := os.Open(src)
    if err != nil {
        return err
    }
    defer in.Close()
    out, err := os.Create(dst)
    if err != nil {
        return err
    }
    defer out.Close()
    // on a short copy we os.Remove(dst) the partial file
    if _, err := io.Copy(out, in); err != nil {
        os.Remove(dst)
        return err
    }
    note := "defer closeAll()"
    _ = note
    return nil
}
""",
        ),
        (
            "cu18",
            "M_mixed",
            2,
            r"""
func (c *Cache) Evict(k string) {
    c.mu.Lock()
    defer c.mu.Unlock()
    if _, ok := c.m[k]; !ok {
        return
    }
    delete(c.m, k)
    c.size--
    if c.size == 0 {
        close(c.done)
    }
    c.evictions++
    c.lastKey = k
    log.Printf("evicted %s", k)
}
""",
        ),
        (
            "cu19",
            "M_mixed",
            2,
            r"""
func query(db *sql.DB, q string, timeout time.Duration) ([]string, error) {
    ctx, cancel := context.WithTimeout(context.Background(), timeout)
    defer cancel()
    rows, err := db.QueryContext(ctx, q)
    if err != nil {
        return nil, err
    }
    defer rows.Close()
    var out []string
    for rows.Next() {
        var s string
        if err := rows.Scan(&s); err != nil {
            return nil, err
        }
        out = append(out, s)
    }
    return out, rows.Err()
}
""",
        ),
    ],
    "concurrency": [
        (
            "co1",
            "P1_go_call",
            1,
            r"""
func start(ch chan int) {
    go worker(ch)
}
""",
        ),
        (
            "co2",
            "P2_go_literal",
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
            "co3",
            "P3_go_in_loop_and_after",
            2,
            r"""
func fan(n int, ch chan int) {
    for i := 0; i < n; i++ {
        go produce(i, ch)
    }
    go collect(ch)
}
""",
        ),
        (
            "co4",
            "P4_errgroup_go",
            1,
            r"""
func load(g *errgroup.Group, url string) {
    g.Go(func() error {
        return fetch(url)
    })
}
""",
        ),
        (
            "co5",
            "P5_wait",
            1,
            r"""
func join(wg *sync.WaitGroup) {
    wg.Wait()
}
""",
        ),
        (
            "co6",
            "P6_go_method",
            1,
            r"""
func (s *Server) Run() {
    go s.serve()
}
""",
        ),
        (
            "co7",
            "P7_two_on_one_line",
            2,
            r"""
func both() {
    go a(); go b()
}
""",
        ),
        (
            "co8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // go worker(ch)
    /* go func() { }() */
    return 1
}
""",
        ),
        (
            "co9",
            "F2_string",
            0,
            r"""
func src() string {
    return "go worker(ch); wg.Wait()"
}
""",
        ),
        (
            "co10",
            "F3_goto_and_labels",
            0,
            r"""
func jump(n int) int {
    if n > 0 {
        goto done
    }
    n = 1
done:
    return n
}
""",
        ),
        (
            "co11",
            "F4_identifiers",
            0,
            r"""
func names() {
    goroutines := 4
    gorilla.Mux()
    algo(goroutines)
}
""",
        ),
        (
            "co12",
            "F5_channel_types_only",
            0,
            r"""
func plumb() (chan int, <-chan bool) {
    a := make(chan int)
    b := make(<-chan bool)
    return a, b
}
""",
        ),
        (
            "co13",
            "F6_directive_and_import_path",
            0,
            r"""
import "github.com/x/go-foo"

//go:generate stringer -type=T
func use() {
    foo.Do()
}
""",
        ),
        (
            "co14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `go func() { wg.Wait() }()`
}
""",
        ),
        (
            "co15",
            "F8_sequential_call_and_defer",
            0,
            r"""
func seq(f func()) {
    defer f()
    f()
}
""",
        ),
        (
            "co16",
            "M_mixed",
            2,
            r"""
func fetchAll(urls []string) []string {
    results := make([]string, len(urls))
    var wg sync.WaitGroup
    for i, u := range urls {
        wg.Add(1)
        go func(i int, u string) {
            defer wg.Done()
            body, err := get(u)
            if err != nil {
                body = "error"
            }
            results[i] = body
        }(i, u)
    }
    // we do not use go statements for the sequential fallback
    wg.Wait()
    note := "go func() { }()"
    _ = note
    return results
}
""",
        ),
        (
            "co17",
            "M_mixed",
            3,
            r"""
func (p *Pool) Start(n int) {
    p.jobs = make(chan Job, 16)
    p.quit = make(chan struct{})
    for i := 0; i < n; i++ {
        go p.work(i)
    }
    go p.watch()
    // goto is not a goroutine
    if n == 0 {
        goto idle
    }
    p.running = true
idle:
    g := new(errgroup.Group)
    g.Go(func() error { return p.drain() })
}
""",
        ),
        (
            "co18",
            "M_mixed",
            3,
            r"""
func pipeline(in <-chan int) <-chan int {
    out := make(chan int)
    var wg sync.WaitGroup
    wg.Add(1)
    go func() {
        defer wg.Done()
        for v := range in {
            out <- v * 2
        }
    }()
    go func() {
        wg.Wait()
        close(out)
    }()
    return out
}
""",
        ),
    ],
    "explicit_casts": [
        (
            "ec1",
            "P1_int",
            1,
            r"""
func trunc(x float64) int {
    return int(x)
}
""",
        ),
        (
            "ec2",
            "P2_two_float64",
            2,
            r"""
func ratio(a, b int) float64 {
    return float64(a) / float64(b)
}
""",
        ),
        (
            "ec3",
            "P3_string_from_bytes",
            1,
            r"""
func text(bs []byte) string {
    return string(bs)
}
""",
        ),
        (
            "ec4",
            "P4_bytes_from_string",
            1,
            r"""
func raw(s string) []byte {
    return []byte(s)
}
""",
        ),
        (
            "ec5",
            "P5_narrowing",
            1,
            r"""
func low(n int) uint8 {
    return uint8(n)
}
""",
        ),
        (
            "ec6",
            "P6_pointer_conversion",
            1,
            r"""
func view(p *int32) *uint32 {
    return (*uint32)(p)
}
""",
        ),
        (
            "ec7",
            "P7_unsafe_pointer",
            1,
            r"""
func addr(x *int) uintptr {
    return uintptr(unsafe.Pointer(x))
}
""",
        ),
        (
            "ec8",
            "P8_runes",
            1,
            r"""
func chars(s string) []rune {
    return []rune(s)
}
""",
        ),
        (
            "ec9",
            "P9_duration",
            1,
            r"""
func secs(n int) time.Duration {
    return time.Duration(n) * time.Second
}
""",
        ),
        (
            "ec10",
            "F1_comment",
            0,
            r"""
func quiet(x int) int {
    // int(x) and float64(x)
    /* string(b) */
    return x
}
""",
        ),
        (
            "ec11",
            "F2_string",
            0,
            r"""
func src() string {
    return "float64(a) / float64(b) + int(x)"
}
""",
        ),
        (
            "ec12",
            "F3_identifiers",
            0,
            r"""
func names(x int) {
    printInt(x)
    pointX(x)
    convertString(x)
    stringer(x)
}
""",
        ),
        (
            "ec13",
            "F4_builtins",
            0,
            r"""
func build(xs []int) []int {
    out := make([]int, 0, len(xs))
    out = append(out, cap(xs))
    p := new(int)
    _ = p
    return out
}
""",
        ),
        (
            "ec14",
            "F5_type_declarations_and_params",
            0,
            r"""
type ID int

func lookup(n int, name string, ok bool) (float64, error) {
    var x int = 3
    _ = x
    return 0, nil
}
""",
        ),
        (
            "ec15",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `[]byte(s) + string(b)`
}
""",
        ),
        (
            "ec16",
            "F7_formatting_call",
            0,
            r"""
func fmtonly(x int) string {
    return fmt.Sprint(x)
}
""",
        ),
        (
            "ec17",
            "M_mixed",
            5,
            r"""
func stats(xs []int) (mean float64, hi int) {
    if len(xs) == 0 {
        return 0, 0
    }
    sum := 0
    for _, x := range xs {
        sum += x
        if x > hi {
            hi = x
        }
    }
    // float64(sum) is the cast we want; sum / len would truncate
    mean = float64(sum) / float64(len(xs))
    label := "int(mean)"
    _ = label
    bucket := int(mean) / 10
    hi = hi + int(uint8(bucket))
    return mean, hi
}
""",
        ),
        (
            "ec18",
            "M_mixed",
            1,
            r"""
func encode(s string, pad int) []byte {
    out := make([]byte, 0, len(s)+pad)
    for _, r := range s {
        if r < 128 {
            out = append(out, byte(r))
            continue
        }
        out = append(out, '?')
    }
    for len(out) < cap(out) {
        out = append(out, 0)
    }
    // string(out) would copy; we keep the bytes
    return out[:len(s)]
}
""",
        ),
        (
            "ec19",
            "M_mixed",
            3,
            r"""
func hex(b []byte) string {
    const digits = "0123456789abcdef"
    buf := make([]byte, len(b)*2)
    for i, v := range b {
        buf[i*2] = digits[v>>4]
        buf[i*2+1] = digits[v&0x0f]
    }
    n := len(buf)
    if n > 64 {
        n = 64
    }
    s := string(buf[:n])
    w := uint16(n)
    _ = w
    return s + strings.Repeat("=", int(w)%4)
}
""",
        ),
    ],
    "generics": [
        (
            "ge1",
            "P1_generic_func",
            1,
            r"""
func First[T any](xs []T) T {
    return xs[0]
}
""",
        ),
        (
            "ge2",
            "P2_generic_type",
            1,
            r"""
type Stack[T any] struct {
    items []T
}
""",
        ),
        (
            "ge3",
            "P3_instantiation",
            1,
            r"""
func build() *Stack[int] {
    return NewStack[int]()
}
""",
        ),
        (
            "ge4",
            "P4_two_type_params",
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
        (
            "ge5",
            "P5_declare_and_instantiate",
            2,
            r"""
type Pair[K comparable, V any] struct {
    Key K
    Val V
}

func mk() {
    p := Pair[string, int]{}
    _ = p
}
""",
        ),
        (
            "ge6",
            "P6_union_constraint",
            1,
            r"""
func Sum[N int | float64](xs []N) N {
    var t N
    for _, x := range xs {
        t += x
    }
    return t
}
""",
        ),
        (
            "ge7",
            "P7_explicit_call_instantiation",
            1,
            r"""
func big(a, b int) int {
    return Max[int](a, b)
}
""",
        ),
        (
            "ge8",
            "P8_generic_receiver",
            1,
            r"""
func (s *Stack[T]) Push(v T) {
    s.items = append(s.items, v)
}
""",
        ),
        (
            "ge9",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // func Map[T any](xs []T) []T
    /* type Box[T any] struct{} */
    return 1
}
""",
        ),
        (
            "ge10",
            "F2_string",
            0,
            r"""
func src() string {
    return "func Map[T any](xs []T) []T"
}
""",
        ),
        (
            "ge11",
            "F3_array_slice_map_types",
            0,
            r"""
func shapes() {
    var a [5]int
    var b []int
    var c map[string][]int
    _, _, _ = a, b, c
}
""",
        ),
        (
            "ge12",
            "F4_index_expressions",
            0,
            r"""
func pick(xs []int, m map[string][]int, i, j int, k string) int {
    return xs[i] + m[k][j] + xs[len(xs)-1]
}
""",
        ),
        (
            "ge13",
            "F5_slice_expressions_and_literals",
            0,
            r"""
func cut(s []int) []int {
    t := s[1:3]
    return append(t, []int{1, 2}...)
}
""",
        ),
        (
            "ge14",
            "F6_comparisons",
            0,
            r"""
func cmp(a, b, c, d int) bool {
    return a < b && c > d
}
""",
        ),
        (
            "ge15",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `type Set[T comparable] map[T]struct{}`
}
""",
        ),
        (
            "ge16",
            "M_mixed",
            5,
            r"""
// Cache[K, V] is a small LRU; the plain-looking lookups below are index expressions.
type Cache[K comparable, V any] struct {
    data  map[K]V
    order []K
    max   int
}

func NewCache[K comparable, V any](max int) *Cache[K, V] {
    return &Cache[K, V]{data: map[K]V{}, max: max}
}

func (c *Cache[K, V]) Get(k K) (V, bool) {
    v, ok := c.data[k]
    return v, ok
}
""",
        ),
        (
            "ge17",
            "M_mixed",
            2,
            r"""
func Filter[T any](xs []T, keep func(T) bool) []T {
    var out []T
    for _, x := range xs {
        if keep(x) {
            out = append(out, x)
        }
    }
    return out
}

func evens(xs []int) []int {
    first := xs[0]
    _ = first
    return Filter[int](xs, func(n int) bool {
        return n%2 == 0
    })
}
""",
        ),
        (
            "ge18",
            "M_mixed",
            1,
            r"""
func tally(words []string, m map[string]int) map[string]int {
    for _, w := range words {
        m[w]++
    }
    top := make([]string, 0, 3)
    for k, v := range m {
        if v > 2 && len(top) < 3 {
            top = append(top, k)
        }
    }
    sort.Strings(top)
    var arr [3]string
    copy(arr[:], top)
    return m
}

type Set[T comparable] map[T]struct{}
""",
        ),
    ],
    "reflection_metaprogramming": [
        (
            "rf1",
            "P1_typeof",
            1,
            r"""
func name(x interface{}) string {
    return reflect.TypeOf(x).String()
}
""",
        ),
        (
            "rf2",
            "P2_set_field_chain",
            4,
            r"""
func setA(p interface{}) {
    reflect.ValueOf(p).Elem().FieldByName("A").SetInt(3)
}
""",
        ),
        (
            "rf3",
            "P3_deep_equal",
            1,
            r"""
func same(a, b interface{}) bool {
    return reflect.DeepEqual(a, b)
}
""",
        ),
        (
            "rf4",
            "P4_kind",
            1,
            r"""
func isStruct(v reflect.Value) bool {
    return v.Kind() == reflect.Struct
}
""",
        ),
        (
            "rf5",
            "P5_field_walk",
            3,
            r"""
func fields(x interface{}) int {
    t := reflect.TypeOf(x)
    n := 0
    for i := 0; i < t.NumField(); i++ {
        f := t.Field(i)
        _ = f
        n++
    }
    return n
}
""",
        ),
        (
            "rf6",
            "P6_aliased_import",
            2,
            r"""
import r "reflect"

func kindOf(x interface{}) r.Kind {
    return r.TypeOf(x).Kind()
}
""",
        ),
        (
            "rf7",
            "P7_method_by_name",
            3,
            r"""
func call(x interface{}, name string) {
    v := reflect.ValueOf(x)
    m := v.MethodByName(name)
    m.Call(nil)
}
""",
        ),
        (
            "rf8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // reflect.TypeOf(x) and v.Elem()
    /* reflect.DeepEqual(a, b) */
    return 1
}
""",
        ),
        (
            "rf9",
            "F2_string",
            0,
            r"""
func src() string {
    return "reflect.ValueOf(x).Elem().FieldByName(n)"
}
""",
        ),
        (
            "rf10",
            "F3_identifiers",
            0,
            r"""
func names() {
    reflectance := 1
    typeOf := "x"
    myreflect.Do()
    _, _ = reflectance, typeOf
}
""",
        ),
        (
            "rf11",
            "F4_format_verb_and_json",
            0,
            r"""
func show(x interface{}) (string, error) {
    s := fmt.Sprintf("%T", x)
    b, err := json.Marshal(x)
    return s + string(b), err
}
""",
        ),
        (
            "rf12",
            "F5_string_field_funcs",
            0,
            r"""
func split(s string) []string {
    return strings.Fields(s)
}
""",
        ),
        (
            "rf13",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `reflect.TypeOf(x).NumField()`
}
""",
        ),
        (
            "rf14",
            "F7_shadow_declaration",
            0,
            r"""
func TypeOf(x int) int {
    return x
}
""",
        ),
        (
            "rf15",
            "F8_plain_length_ops",
            0,
            r"""
func size(xs []int, m map[string]int) int {
    return len(xs) + len(m) + cap(xs)
}
""",
        ),
        (
            "rf16",
            "M_mixed",
            7,
            r"""
// dump lists exported fields; fmt %T would not walk them.
func dump(x interface{}) []string {
    v := reflect.ValueOf(x)
    if v.Kind() == reflect.Ptr {
        v = v.Elem()
    }
    t := v.Type()
    var out []string
    for i := 0; i < t.NumField(); i++ {
        if t.Field(i).PkgPath != "" {
            continue
        }
        out = append(out, t.Field(i).Name)
    }
    msg := "reflect.TypeOf(x)"
    _ = msg
    return out
}
""",
        ),
        (
            "rf17",
            "M_mixed",
            10,
            r"""
func copyFields(dst, src interface{}) error {
    if dst == nil || src == nil {
        return errNil
    }
    d := reflect.ValueOf(dst).Elem()
    s := reflect.ValueOf(src)
    for i := 0; i < d.NumField(); i++ {
        name := d.Type().Field(i).Name
        sv := s.FieldByName(name)
        if !sv.IsValid() {
            continue
        }
        d.Field(i).Set(sv)
    }
    return nil
}
""",
        ),
        (
            "rf18",
            "M_mixed",
            2,
            r"""
func describe(x interface{}) string {
    switch v := x.(type) {
    case int:
        return "int"
    case string:
        return "string:" + v
    case []int:
        return "ints"
    }
    s := fmt.Sprintf("%T", x)
    _ = s
    // reflect.TypeOf(x) would be heavier
    t := reflect.TypeOf(x)
    return t.Name()
}
""",
        ),
    ],
    "state_mutation": [
        (
            "sm1",
            "P1_reassign",
            1,
            r"""
func reset() int {
    x := 1
    x = 5
    return x
}
""",
        ),
        (
            "sm2",
            "P2_increment",
            1,
            r"""
func bump(n int) int {
    n++
    return n
}
""",
        ),
        (
            "sm3",
            "P3_compound_in_range",
            1,
            r"""
func total(xs []int) int {
    sum := 0
    for _, v := range xs {
        sum += v
    }
    return sum
}
""",
        ),
        (
            "sm4",
            "P4_map_store",
            1,
            r"""
func put(m map[string]int, k string, v int) {
    m[k] = v
}
""",
        ),
        (
            "sm5",
            "P5_field_store",
            1,
            r"""
func rename(p *Person, n string) {
    p.Name = n
}
""",
        ),
        (
            "sm6",
            "P6_deref_store",
            1,
            r"""
func set(ptr *int) {
    *ptr = 3
}
""",
        ),
        (
            "sm7",
            "P7_swap",
            1,
            r"""
func swap(xs []int, i, j int) {
    xs[i], xs[j] = xs[j], xs[i]
}
""",
        ),
        (
            "sm8",
            "P8_append_assign",
            1,
            r"""
func add(s []int, x int) []int {
    s = append(s, x)
    return s
}
""",
        ),
        (
            "sm9",
            "P9_tuple_assign",
            1,
            r"""
func step(a, b int) (int, int) {
    a, b = b, a+b
    return a, b
}
""",
        ),
        (
            "sm10",
            "P10_decrement_and_shift_assign",
            2,
            r"""
func shrink(n, m int) int {
    n--
    m <<= 1
    return n + m
}
""",
        ),
        (
            "sm11",
            "F1_comment",
            0,
            r"""
func quiet(x int) int {
    // x = 5 and y++
    /* m[k] = v */
    return x
}
""",
        ),
        (
            "sm12",
            "F2_string",
            0,
            r"""
func src() string {
    return "x = 5; y++; m[k] = v"
}
""",
        ),
        (
            "sm13",
            "F3_declarations",
            0,
            r"""
func decl() int {
    x := 1
    var y int = 2
    const z = 3
    a, err := two()
    _ = err
    return x + y + z + a
}
""",
        ),
        (
            "sm14",
            "F4_comparisons",
            0,
            r"""
func cmp(a, b int) bool {
    return a == b || a != b || a <= b || a >= b
}
""",
        ),
        (
            "sm15",
            "F5_struct_literal_and_range",
            0,
            r"""
func build(m map[string]int) Point {
    for k, v := range m {
        _, _ = k, v
    }
    return Point{X: 1, Y: 2}
}
""",
        ),
        (
            "sm16",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `n = n + 1; xs[i] = 0`
}
""",
        ),
        (
            "sm17",
            "F7_format_with_equals",
            0,
            r"""
func label(n int) string {
    return fmt.Sprintf("n=%d", n) + "a=b"
}
""",
        ),
        (
            "sm18",
            "M_mixed",
            4,
            r"""
type Counter struct {
    hits map[string]int
    last string
    n    int
}

func (c *Counter) Record(keys []string) int {
    seen := 0
    for _, k := range keys {
        if k == "" {
            continue
        }
        c.hits[k]++
        c.last = k
        seen += 1
    }
    // c.n = 0 is not run here
    c.n = c.n + seen
    note := "seen = 0"
    _ = note
    return c.n
}
""",
        ),
        (
            "sm19",
            "M_mixed",
            4,
            r"""
func fib(n int) []int {
    out := make([]int, 0, n)
    a, b := 0, 1
    for i := range n {
        out = append(out, a)
        a, b = b, a+b
        _ = i
    }
    total := 0
    for _, v := range out {
        total = total + v
    }
    msg := "total = x"
    _ = msg
    if total > 1000 {
        out = out[:len(out)-1]
    }
    return out
}
""",
        ),
        (
            "sm20",
            "M_mixed",
            3,
            r"""
func normalize(xs []float64) []float64 {
    lo, hi := xs[0], xs[0]
    for _, x := range xs {
        if x < lo {
            lo = x
        }
        if x > hi {
            hi = x
        }
    }
    span := hi - lo
    out := make([]float64, len(xs))
    for i, x := range xs {
        out[i] = (x - lo) / span
    }
    return out
}
""",
        ),
    ],
    "sync_locks": [
        (
            "sl1",
            "P1_lock",
            1,
            r"""
func enter(mu *sync.Mutex) {
    mu.Lock()
}
""",
        ),
        (
            "sl2",
            "P2_lock_defer_unlock",
            2,
            r"""
func guarded(mu *sync.Mutex) int {
    mu.Lock()
    defer mu.Unlock()
    return 1
}
""",
        ),
        (
            "sl3",
            "P3_rwlock_pair",
            2,
            r"""
func read(mu *sync.RWMutex) int {
    mu.RLock()
    v := 1
    mu.RUnlock()
    return v
}
""",
        ),
        (
            "sl4",
            "P4_atomic_add",
            1,
            r"""
func inc(n *int64) {
    atomic.AddInt64(n, 1)
}
""",
        ),
        (
            "sl5",
            "P5_compare_and_swap",
            1,
            r"""
func claim(flag *int32) bool {
    return atomic.CompareAndSwapInt32(flag, 0, 1)
}
""",
        ),
        (
            "sl6",
            "P6_trylock",
            1,
            r"""
func attempt(mu *sync.Mutex) bool {
    return mu.TryLock()
}
""",
        ),
        (
            "sl7",
            "P7_field_mutex",
            2,
            r"""
func (c *Cache) Size() int {
    c.mu.Lock()
    defer c.mu.Unlock()
    return len(c.m)
}
""",
        ),
        (
            "sl8",
            "P8_atomic_load_store",
            2,
            r"""
func swapFlag(p *uint32) uint32 {
    old := atomic.LoadUint32(p)
    atomic.StoreUint32(p, 1)
    return old
}
""",
        ),
        (
            "sl9",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // mu.Lock() and mu.Unlock()
    /* atomic.AddInt64(&n, 1) */
    return 1
}
""",
        ),
        (
            "sl10",
            "F2_string",
            0,
            r"""
func src() string {
    return "mu.Lock(); defer mu.Unlock(); atomic.AddInt32(&n, 1)"
}
""",
        ),
        (
            "sl11",
            "F3_identifiers",
            0,
            r"""
func names() {
    lockdown := 1
    unlockedCount := 2
    blocker := 3
    atomicity := 4
    _, _, _, _ = lockdown, unlockedCount, blocker, atomicity
}
""",
        ),
        (
            "sl12",
            "F4_deferred_close_is_cleanup",
            0,
            r"""
func open(p string) error {
    f, err := os.Open(p)
    if err != nil {
        return err
    }
    defer f.Close()
    return nil
}
""",
        ),
        (
            "sl13",
            "F5_waitgroup_is_concurrency",
            0,
            r"""
func join(wg *sync.WaitGroup) {
    wg.Wait()
}
""",
        ),
        (
            "sl14",
            "F6_raw_string",
            0,
            r"""
func tpl() string {
    return `mu.Lock(); mu.Unlock()`
}
""",
        ),
        (
            "sl15",
            "F7_shadow_declaration",
            0,
            r"""
func lock(name string) string {
    return name
}
""",
        ),
        (
            "sl16",
            "F8_plain_counter",
            0,
            r"""
func tick(n int) int {
    n++
    n += 2
    return n
}
""",
        ),
        (
            "sl17",
            "M_mixed",
            4,
            r"""
func (r *Registry) Put(k string, v int) {
    r.mu.Lock()
    if r.m == nil {
        r.m = map[string]int{}
    }
    r.m[k] = v
    r.mu.Unlock()
    atomic.AddInt64(&r.writes, 1)
    // r.mu.Lock() again would deadlock here
    note := "defer r.mu.Unlock()"
    _ = note
    log.Printf("put %s", k)
    r.notify(k)
    n := len(r.m)
    _ = n
    atomic.StoreInt64(&r.last, int64(n))
}
""",
        ),
        (
            "sl18",
            "M_mixed",
            2,
            r"""
func (c *Cache) Get(k string) (int, bool) {
    if k == "" {
        return 0, false
    }
    c.mu.RLock()
    defer c.mu.RUnlock()
    v, ok := c.m[k]
    if !ok {
        c.misses++
        return 0, false
    }
    c.hits++
    // the stats counters are guarded by the same lock; no atomics needed
    return v, true
}
""",
        ),
        (
            "sl19",
            "M_mixed",
            2,
            r"""
func nextID(counter *uint64) uint64 {
    return atomic.AddUint64(counter, 1)
}

func nextTwo(counter *uint64, mu *sync.Mutex) (uint64, uint64) {
    a := nextID(counter)
    b := a + 1
    // a lock would serialise callers needlessly
    unlocked := "mu.Unlock()"
    _ = unlocked
    _ = mu
    if b < a {
        b = 0
    }
    atomic.StoreUint64(counter, b)
    return a, b
}
""",
        ),
    ],
    "telemetry": [
        (
            "tl1",
            "P1_log_printf",
            1,
            r"""
func note(x int) {
    log.Printf("x=%d", x)
}
""",
        ),
        (
            "tl2",
            "P2_slog_info",
            1,
            r"""
func info(x int) {
    slog.Info("started", "x", x)
}
""",
        ),
        (
            "tl3",
            "P3_logger_error",
            1,
            r"""
func fail(logger *zap.Logger, err error) {
    logger.Error("failed", zap.Error(err))
}
""",
        ),
        (
            "tl4",
            "P4_log_println",
            1,
            r"""
func done() {
    log.Println("done")
}
""",
        ),
        (
            "tl5",
            "P5_trace_span",
            1,
            r"""
func op(ctx context.Context, tracer trace.Tracer) {
    _, span := tracer.Start(ctx, "op")
    _ = span
}
""",
        ),
        (
            "tl6",
            "P6_metric_counter",
            1,
            r"""
func hit(requests prometheus.Counter) {
    requests.Inc()
}
""",
        ),
        (
            "tl7",
            "P7_two_slog_calls",
            2,
            r"""
func report(err error) {
    slog.Warn("slow request")
    slog.Error("request failed", "err", err)
}
""",
        ),
        (
            "tl8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // log.Printf("x") and slog.Info("y")
    /* logger.Error("z") */
    return 1
}
""",
        ),
        (
            "tl9",
            "F2_string",
            0,
            r"""
func src() string {
    return "log.Printf(msg); slog.Info(msg)"
}
""",
        ),
        (
            "tl10",
            "F3_bare_prints",
            0,
            r"""
func show(x int) {
    fmt.Println(x)
    fmt.Printf("%d\n", x)
}
""",
        ),
        (
            "tl11",
            "F4_math_log",
            0,
            r"""
func ln(x float64) float64 {
    return math.Log(x) + math.Log2(x) + math.Log10(x)
}
""",
        ),
        (
            "tl12",
            "F5_identifiers",
            0,
            r"""
func names() {
    blog.Post()
    catalog.Print()
    logistic := 1
    _ = logistic
}
""",
        ),
        (
            "tl13",
            "F6_formatting_only",
            0,
            r"""
func msg(x int) (string, error) {
    s := fmt.Sprintf("x=%d", x)
    return s, fmt.Errorf("bad %d", x)
}
""",
        ),
        (
            "tl14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `log.Printf("x"); logger.Info("y")`
}
""",
        ),
        (
            "tl15",
            "F8_type_declaration",
            0,
            r"""
type Logger struct {
    level int
}

func (l *Logger) Level() int {
    return l.level
}
""",
        ),
        (
            "tl16",
            "M_mixed",
            3,
            r"""
func handle(w http.ResponseWriter, r *http.Request) {
    start := time.Now()
    // log.Printf here would double count; we log once at the end
    id := r.URL.Query().Get("id")
    if id == "" {
        slog.Warn("missing id", "path", r.URL.Path)
        http.Error(w, "bad request", 400)
        return
    }
    data, err := load(id)
    if err != nil {
        slog.Error("load failed", "id", id, "err", err)
        http.Error(w, "oops", 500)
        return
    }
    fmt.Fprintf(w, "%s", data)
    msg := "slog.Info(done)"
    _ = msg
    log.Printf("served %s in %v", id, time.Since(start))
}
""",
        ),
        (
            "tl17",
            "M_mixed",
            2,
            r"""
func worker(jobs <-chan Job, done prometheus.Counter, logger *zap.Logger) {
    count := 0
    for j := range jobs {
        count++
        res, err := j.Run()
        if err != nil {
            logger.Warn("job failed", zap.String("id", j.ID))
            continue
        }
        fmt.Println("result", res)
        done.Inc()
        sum := math.Log(float64(res))
        _ = sum
    }
    fmt.Printf("worker exit\n")
}
""",
        ),
        (
            "tl18",
            "M_mixed",
            4,
            r"""
func bootstrap(cfg *Config) error {
    log.Println("starting", cfg.Name)
    if cfg.Debug {
        slog.Debug("debug on")
    }
    ctx, span := tracer.Start(context.Background(), "bootstrap")
    _ = span
    if err := init(ctx, cfg); err != nil {
        log.Printf("init failed: %v", err)
        return err
    }
    cfg.Started = true
    println("ready")
    return nil
}
""",
        ),
    ],
    "test": [
        (
            "tt1",
            "P1_test_func",
            1,
            r"""
func TestAdd(t *testing.T) {
    _ = add(1, 2)
}
""",
        ),
        (
            "tt2",
            "P2_test_with_errorf",
            2,
            r"""
func TestSub(t *testing.T) {
    if got := sub(3, 1); got != 2 {
        t.Errorf("sub = %d", got)
    }
}
""",
        ),
        (
            "tt3",
            "P3_benchmark",
            1,
            r"""
func BenchmarkAdd(b *testing.B) {
    for i := 0; i < b.N; i++ {
        _ = add(1, 2)
    }
}
""",
        ),
        (
            "tt4",
            "P4_testify",
            3,
            r"""
func TestParse(t *testing.T) {
    v, err := parse("3")
    require.NoError(t, err)
    assert.Equal(t, 3, v)
}
""",
        ),
        (
            "tt5",
            "P5_subtests",
            3,
            r"""
func TestTable(t *testing.T) {
    for _, tc := range cases {
        t.Run(tc.name, runCase)
    }
    if len(cases) == 0 {
        t.Errorf("no cases")
    }
}
""",
        ),
        (
            "tt6",
            "P6_testmain",
            1,
            r"""
func TestMain(m *testing.M) {
    code := m.Run()
    os.Exit(code)
}
""",
        ),
        (
            "tt7",
            "P7_fatal_and_error",
            3,
            r"""
func TestLoad(t *testing.T) {
    v, err := load()
    if err != nil {
        t.Fatal(err)
    }
    if v == 0 {
        t.Error("zero")
    }
}
""",
        ),
        (
            "tt8",
            "F1_comment",
            0,
            r"""
func quiet() int {
    // func TestX(t *testing.T) { t.Errorf("x") }
    /* assert.Equal(t, 1, 1) */
    return 1
}
""",
        ),
        (
            "tt9",
            "F2_string",
            0,
            r"""
func src() string {
    return "func TestX(t *testing.T) { t.Fatal(err) }"
}
""",
        ),
        (
            "tt10",
            "F3_lowercase_after_test",
            0,
            r"""
func Testament() string {
    return "last will"
}

func testHelper(x int) int {
    return x
}
""",
        ),
        (
            "tt11",
            "F4_errorf_outside_tests",
            0,
            r"""
func fail(x int) error {
    return fmt.Errorf("bad %d", x)
}
""",
        ),
        (
            "tt12",
            "F5_identifiers",
            0,
            r"""
func names() {
    testdata := 1
    assertion := true
    contest.Run()
    _, _ = testdata, assertion
}
""",
        ),
        (
            "tt13",
            "F6_variable_named_t",
            0,
            r"""
func clock() time.Time {
    t := time.Now()
    return t
}
""",
        ),
        (
            "tt14",
            "F7_raw_string",
            0,
            r"""
func tpl() string {
    return `func TestX(t *testing.T) { assert.True(t, ok) }`
}
""",
        ),
        (
            "tt15",
            "F8_log_fatal",
            0,
            r"""
func must(err error) {
    if err != nil {
        log.Fatal(err)
    }
}
""",
        ),
        (
            "tt16",
            "M_mixed",
            4,
            r"""
func TestNormalize(t *testing.T) {
    in := []string{" a ", "b", ""}
    got := normalize(in)
    if len(got) != 2 {
        t.Fatalf("len = %d", len(got))
    }
    // t.Errorf would continue; Fatalf stops the test
    for i, want := range []string{"a", "b"} {
        if got[i] != want {
            t.Errorf("got[%d] = %q", i, got[i])
        }
    }
    msg := "assert.Equal(t, a, b)"
    _ = msg
    err := fmt.Errorf("unused %d", len(in))
    _ = err
    assert.Equal(t, "a", got[0])
}
""",
        ),
        (
            "tt17",
            "M_mixed",
            3,
            r"""
func BenchmarkSort(b *testing.B) {
    data := make([]int, 1000)
    for i := range data {
        data[i] = 1000 - i
    }
    b.ResetTimer()
    for i := 0; i < b.N; i++ {
        cp := append([]int(nil), data...)
        sort.Ints(cp)
    }
    log.Println("done")
}

func sorted(xs []int) bool {
    return sort.IntsAreSorted(xs)
}

func TestSorted(t *testing.T) {
    require.True(t, sorted([]int{1, 2}))
}
""",
        ),
        (
            "tt18",
            "M_mixed",
            2,
            r"""
func Testimony(x int) int {
    return x * 2
}

func TestDouble(t *testing.T) {
    cases := map[int]int{1: 2, 2: 4}
    for in, want := range cases {
        if Testimony(in) != want {
            t.Errorf("Testimony(%d) != %d", in, want)
        }
    }
    // plain loop, no assertion library
    t2 := time.Now()
    _ = t2
}
""",
        ),
    ],
}

ADDED: dict[str, list[tuple[str, str, int, str]]] = {
    "cleanup": [
        (
            "cu_close_in_defer_closure",
            "P_close_in_deferred_closure",
            1,
            "\nfunc closeLater(f *os.File) {\n    defer func() {\n        _ = f.Close()\n    }()\n}\n",
        )
    ],
    "concurrency": [
        (
            "co_go_generic_call",
            "P_go_generic_instantiation",
            1,
            "\nfunc fanout[T any](ch chan T) {\n    go drain[T](ch)\n}\n",
        )
    ],
    "explicit_casts": [
        (
            "ec_named_type",
            "P_named_type_conversion",
            2,
            "\ntype Celsius float64\n\ntype Handler func(int) int\n\nfunc conv(f float64, fn func(int) int) (Celsius, Handler) {\n    return Celsius(f * 9 / 5), Handler(fn)\n}\n",
        )
    ],
    "generics": [
        (
            "ge_constraint_iface",
            "P_constraint_interface_plus_func",
            1,
            "\ntype Number interface {\n    ~int | ~float64\n}\n\nfunc Total[T Number](xs ...T) T {\n    var t T\n    for _, x := range xs {\n        t += x\n    }\n    return t\n}\n",
        )
    ],
    "reflection_metaprogramming": [
        (
            "rf_type_assertion",
            "F_comma_ok_type_assertion",
            0,
            '\nfunc str(x interface{}) string {\n    if s, ok := x.(fmt.Stringer); ok {\n        return s.String()\n    }\n    return ""\n}\n',
        )
    ],
    "state_mutation": [
        (
            "sm_if_init_assign",
            "P_assign_in_if_init",
            1,
            "\nfunc try(op func() error) error {\n    var err error\n    if err = op(); err != nil {\n        return err\n    }\n    return nil\n}\n",
        )
    ],
    "sync_locks": [
        (
            "sl_atomic_type_methods",
            "P_atomic_typed_methods",
            2,
            "\nfunc (c *Counter) Hit() int64 {\n    c.hits.Add(1)\n    return c.hits.Load()\n}\n",
        )
    ],
    "telemetry": [
        (
            "tl_observe_sugar",
            "P_histogram_and_sugared_logger",
            2,
            '\nfunc observe(latency prometheus.Histogram, sugar *zap.SugaredLogger, d time.Duration) {\n    latency.Observe(d.Seconds())\n    sugar.Infow("observed", "seconds", d.Seconds())\n}\n',
        )
    ],
    "test": [("tt_fuzz_decl", "P_fuzz_declaration", 1, "\nfunc FuzzParseRoundTrip(f *testing.F) {\n    _ = f\n}\n")],
}
XFAIL: dict[tuple[str, str], str] = {
    ("cleanup", "cu2"): "https://github.com/squid-protocol/gitgalaxy/issues/9920",
    (
        "cleanup",
        "cu3",
    ): "owner-question: delete(m, k) is cleanup's by the contract text (removal of an entry from a live container) but state_mutation's container-mutator token by #2888 C5; which family owns it?",
    ("cleanup", "cu6"): "https://github.com/squid-protocol/gitgalaxy/issues/9920",
    ("cleanup", "cu9"): "https://github.com/squid-protocol/gitgalaxy/issues/9920",
    ("cleanup", "cu17"): "https://github.com/squid-protocol/gitgalaxy/issues/9920",
    (
        "cleanup",
        "cu18",
    ): "owner-question: delete(m, k) is cleanup's by the contract text (removal of an entry from a live container) but state_mutation's container-mutator token by #2888 C5; which family owns it?",
    (
        "cleanup",
        "cu_close_in_defer_closure",
    ): "owner-question: does a Close inside a deferred closure count 2 (the defer opener plus the Close call) or 1 (one site)?",
    ("concurrency", "co1"): "https://github.com/squid-protocol/gitgalaxy/issues/9922",
    ("concurrency", "co2"): "https://github.com/squid-protocol/gitgalaxy/issues/9922",
    ("concurrency", "co3"): "https://github.com/squid-protocol/gitgalaxy/issues/9922",
    (
        "concurrency",
        "co4",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9922 (type name errgroup.Group, see also https://github.com/squid-protocol/gitgalaxy/issues/9816)",
    ("concurrency", "co5"): "https://github.com/squid-protocol/gitgalaxy/issues/9921",
    ("concurrency", "co12"): "https://github.com/squid-protocol/gitgalaxy/issues/9922",
    ("concurrency", "co16"): "https://github.com/squid-protocol/gitgalaxy/issues/9921",
    (
        "concurrency",
        "co17",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9921 and https://github.com/squid-protocol/gitgalaxy/issues/9922",
    (
        "concurrency",
        "co18",
    ): "https://github.com/squid-protocol/gitgalaxy/issues/9921 and https://github.com/squid-protocol/gitgalaxy/issues/9922",
    ("concurrency", "co_go_generic_call"): "https://github.com/squid-protocol/gitgalaxy/issues/9922",
    ("explicit_casts", "ec6"): "https://github.com/squid-protocol/gitgalaxy/issues/9923",
    ("explicit_casts", "ec7"): "bad-case: uintptr(unsafe.Pointer(x)) holds two conversions, expected count should be 2",
    (
        "explicit_casts",
        "ec_named_type",
    ): "owner-question: Celsius(f) is syntactically a call; is a conversion to a user-defined type expected without type resolution?",
    (
        "generics",
        "ge3",
    ): "bad-case: the return type *Stack[int] is a second instantiation site, expected count should be 2",
    (
        "reflection_metaprogramming",
        "rf1",
    ): "bad-case: .String() on the reflect.Type is a second reflection call, expected count should be 2",
    (
        "reflection_metaprogramming",
        "rf6",
    ): "already-known: https://github.com/squid-protocol/gitgalaxy/issues/9810 (closed; reflect is outside the fixed alias-package list)",
    ("state_mutation", "sm15"): "https://github.com/squid-protocol/gitgalaxy/issues/9924",
    ("state_mutation", "sm_if_init_assign"): "https://github.com/squid-protocol/gitgalaxy/issues/9925",
    (
        "sync_locks",
        "sl1",
    ): "owner-question: is the sync.Mutex TYPE named in a parameter list a site ('a mutex ... in its own invocation form') or only calls?",
    (
        "sync_locks",
        "sl2",
    ): "owner-question: is the sync.Mutex TYPE named in a parameter list a site ('a mutex ... in its own invocation form') or only calls?",
    (
        "sync_locks",
        "sl3",
    ): "owner-question: is the sync.Mutex TYPE named in a parameter list a site ('a mutex ... in its own invocation form') or only calls?",
    (
        "sync_locks",
        "sl6",
    ): "owner-question: is the sync.Mutex TYPE named in a parameter list a site ('a mutex ... in its own invocation form') or only calls?",
    (
        "sync_locks",
        "sl19",
    ): "owner-question: is the sync.Mutex TYPE named in a parameter list a site ('a mutex ... in its own invocation form') or only calls?",
    ("sync_locks", "sl_atomic_type_methods"): "https://github.com/squid-protocol/gitgalaxy/issues/9929",
    ("telemetry", "tl3"): "https://github.com/squid-protocol/gitgalaxy/issues/9926",
    ("test", "tt2"): "https://github.com/squid-protocol/gitgalaxy/issues/9927",
    ("test", "tt5"): "https://github.com/squid-protocol/gitgalaxy/issues/9927",
    ("test", "tt7"): "https://github.com/squid-protocol/gitgalaxy/issues/9927",
    ("test", "tt16"): "https://github.com/squid-protocol/gitgalaxy/issues/9927",
    ("test", "tt18"): "https://github.com/squid-protocol/gitgalaxy/issues/9927",
    ("test", "tt12"): "https://github.com/squid-protocol/gitgalaxy/issues/9928",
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
