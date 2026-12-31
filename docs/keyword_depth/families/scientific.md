<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `scientific`

Child issue #12195 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call into, or an import of, a numeric, scientific or rendering library facility -- a math function, a linear-algebra or matrix type, an array, plotting or GPU library -- in its qualified, typed or call form

Owner rulings:

- 2026-12-28 (#12170, PR #12413): a machine primitive type name (Rust `f32` / `f64`, Swift `Double` / `Float`, C `_Float16`, `complex`, a bare `I`) is not a site; a library numeric, matrix or array type is (the contract's typed form).
- 2026-12-28 (#12170, PR #12413): judged by function, not by import: power, root, exponential, logarithm, trigonometric, hyperbolic and special functions are sites in every language, Python's builtin `pow` included; the utilities `abs`, `round`, `min`, `max`, `floor`, `ceil` and `trunc` are sites in no language.
- 2026-12-28 (#12170, PR #12413): a collection aggregate (`.average()`, LINQ `Average` / `Sum`, `reduce`) is comprehensions'; a library statistics call (`statistics.mean`, `np.mean`) stays a site.
- 2026-12-28 (#12170, PR #12413): libraries counted besides the standard library: up to two dominant ones per job the contract names (elementary math, linear algebra and arrays, plotting, GPU), in the form of telemetry's 2026-12-27 ruling; Python's plotting library is matplotlib.
- 2026-12-28 (#12170, PR #12413): a linear-algebra call vectorized_math also names (`np.dot`, `matmul`, `einsum`) is a site of each.
- 2026-12-28 (#12170, PR #12413): integer bit-manipulation library calls (popcount, rotate, leading or trailing zeros: Go `bits.*`, C++ `std::popcount`, Rust `count_ones`, Java `Integer.bitCount`) are neither scientific nor bitwise_ops.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12195, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 38/98 (38%) | - | 12413 |
| 2026-12-28 | hidden | gemini-4-neon-high | 73/84 (86%) | 35/84 (41%) | 12418 |
| 2026-12-29 | hidden | claude-opus | 10/10 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 289/305 (94%) | 174/305 (57%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 7/9 | 0/3 | 14 | 12 | 19 | 7 | 3 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 6/6 | 0/4 | 13 | 10 | 15 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/9 | 0/4 | 14 | 13 | 14 | 13 | 0 |
| cobol | 2 | V4~ | 10/10 | 0/4 | 28 | 28 | 40 | 16 | 0 |
| cpp | 1 | V4 | 7/8 | 0/4 | 14 | 12 | 16 | 10 | 0 |
| crystal | 3 | V4~ | 7/8 | 0/2 | 13 | 10 | 17 | 6 | 1 |
| csharp | 1 | V4 | 7/8 | 0/4 | 12 | 12 | 15 | 9 | 1 |
| css | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| dart | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 3 |
| db2_sql | 2 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| dockerfile | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| elixir | 3 | V4~ | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 6/7 | 0/4 | 13 | 11 | 16 | 8 | 2 |
| fortran | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| fsharp | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| go | 1 | V4 | 3/4 | 0/4 | 9 | 8 | 9 | 8 | 1 |
| groovy | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| haskell | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| hlasm | 2 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| html | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 3 |
| java | 1 | V4 | 3/5 | 0/4 | 9 | 9 | 9 | 9 | 2 |
| javascript | 1 | V4 | 5/6 | 0/4 | 11 | 10 | 10 | 11 | 0 |
| julia | 3 | V4~ | 9/9 | 1/3 | 14 | 12 | 19 | 7 | 1 |
| kotlin | 1 | V4 | 8/9 | 0/4 | 14 | 13 | 18 | 9 | 1 |
| livecode | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| lua | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 3 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 1 |
| matlab | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| nim | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 1 |
| objective-c | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| ocaml | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 1 |
| perl | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| php | 1 | V4 | 7/8 | 0/4 | 14 | 12 | 17 | 9 | 1 |
| pli | 2 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| postgresql | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| powershell | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| python | 1 | V4 | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| r | 3 | V4~ | 9/9 | 0/2 | 14 | 11 | 19 | 6 | 0 |
| rexx | 2 | V4~ | 1/1 | 0/4 | 5 | 5 | 2 | 8 | 0 |
| ruby | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| rust | 1 | V4 | 4/4 | 0/4 | 10 | 8 | 10 | 8 | 0 |
| scala | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| scheme | 3 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| shell | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 2 |
| solidity | 3 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 1 |
| sqlite | 3 | V4~ | 10/10 | 0/4 | 13 | 14 | 19 | 8 | 0 |
| swift | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 17 | 9 | 0 |
| tcl | 3 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 1 |
| typescript | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| zig | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abs | 1 | . | . | . | . | . | . | . | . | . | . | . |
| arithmetic | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| array | . | 2 | 1 | . | 1 | 2 | 2 | . | 2 | 2 | 2 | . |
| bcmath | . | . | . | . | . | . | . | 1 | . | . | . | . |
| block | . | . | . | . | . | . | . | . | . | 1 | . | . |
| call | 1 | 1 | 3 | 2 | 2 | 1 | 1 | 1 | 3 | 1 | 1 | 1 |
| complex | 1 | 1 | 1 | 1 | . | . | . | . | 1 | 2 | . | . |
| condition | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| conversion | . | . | . | . | . | . | . | 1 | . | . | . | . |
| declaration | . | . | 1 | 1 | 1 | 1 | 1 | . | 1 | . | 1 | 1 |
| definition | . | . | . | . | . | . | 1 | . | . | . | . | 1 |
| exp | 2 | . | . | . | . | . | 2 | 2 | . | 1 | . | 2 |
| extension | . | . | . | . | . | . | 1 | . | . | . | . | . |
| format | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| formatting | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | . | 1 |
| fromimport | . | . | . | . | . | . | . | . | 1 | . | . | . |
| gpu | . | . | . | 1 | 1 | 3 | . | . | . | . | . | 1 |
| hyperbolic | . | . | . | . | . | . | 1 | . | . | . | . | . |
| hypot | . | . | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| import | 3 | 2 | . | . | . | . | 3 | 2 | 4 | 5 | 3 | 1 |
| lambda | . | 1 | . | . | . | . | . | . | . | . | . | . |
| linear | . | . | 1 | . | . | . | . | . | . | . | . | . |
| log | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| math | . | . | 1 | 1 | 1 | 1 | . | . | . | . | . | . |
| mathf | . | . | 1 | . | . | . | . | . | . | . | . | . |
| matrix | . | 2 | 3 | 2 | 2 | 2 | 1 | 2 | . | 2 | 1 | 2 |
| method | 1 | . | . | . | . | . | . | 1 | . | . | 2 | 1 |
| plotting | . | . | 1 | 1 | . | 2 | . | . | 2 | . | . | . |
| power | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| qualified | . | . | . | . | . | . | 1 | . | . | . | 1 | . |
| quaternion | . | . | 1 | . | . | . | . | . | . | . | . | . |
| render | 1 | 1 | . | . | . | . | . | . | . | . | . | . |
| rendering | 1 | 1 | . | . | 1 | 1 | . | . | . | . | . | . |
| return | 1 | 1 | . | . | . | . | . | 1 | . | . | . | 1 |
| root | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| rounding | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| special | 1 | 1 | . | . | . | . | . | . | . | 1 | . | 1 |
| stats | . | . | . | . | . | . | . | . | 1 | . | . | . |
| strictmath | . | . | . | . | 1 | . | . | . | . | . | . | . |
| string | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 2 |
| tensor | . | . | . | . | . | . | . | 1 | . | . | . | . |
| trig | 2 | 1 | . | . | . | . | 2 | 2 | . | 1 | . | 2 |
| type | 1 | 1 | 1 | . | . | . | . | . | . | . | . | . |
| userdef | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| vector | . | . | 1 | . | . | . | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-scientific-first-01` | first | root | sqrt call | counted |
| `c-scientific-first-02` | first | trig | atan2 call | counted |
| `c-scientific-first-03` | first | log | log10 call in condition | counted |
| `c-scientific-first-04` | first | exp | exp call | counted |
| `c-scientific-first-05` | first | power | pow call | counted |
| `c-scientific-first-06` | first | rounding | ceil call | left alone (ruled: owner ruling 2026-12-28 (#12170): utility ceil is not a scientific site in any language) |
| `c-scientific-first-07` | first | abs | fabs call in condition | left alone (ruled: owner ruling 2026-12-28 (#12170): utility abs (fabs) is not a scientific site in any language) |
| `c-scientific-first-08` | first | complex | C99 cabs complex magnitude call | counted |
| `c-scientific-first-09` | first | rendering | OpenGL glDrawArrays call | counted |
| `c-scientific-first-10` | first | special | GSL Bessel special function call | counted |
| `c-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `c-scientific-first-12` | first | string | math words in string literal | left alone |
| `c-scientific-first-13` | first | formatting | number formatting with snprintf | left alone |
| `c-scientific-first-14` | first | method | logger callback named log | left alone |
| `c-scientific-holdout-01` | holdout | import | math.h header include | counted |
| `c-scientific-holdout-02` | holdout | call | sqrt function call | counted |
| `c-scientific-holdout-03` | holdout | condition | fabs call in condition | left alone (ruled: owner ruling 2026-12-28 (#12170): abs/round/min/max/floor/ceil/trunc are scientific sites in no language) |
| `c-scientific-holdout-04` | holdout | trig | two-argument atan2 call | counted |
| `c-scientific-holdout-05` | holdout | exp | exponential call with expression | counted |
| `c-scientific-holdout-06` | holdout | type | C99 complex numeric type | left alone (ruled: owner ruling 2026-12-28 (#12170): a machine primitive type name (C complex) is not a site) |
| `c-scientific-holdout-07` | holdout | return | floor call in return | left alone (ruled: owner ruling 2026-12-28 (#12170): abs/round/min/max/floor/ceil/trunc are scientific sites in no language) |
| `c-scientific-holdout-08` | holdout | import | GSL linear algebra header | counted |
| `c-scientific-holdout-09` | holdout | render | OpenGL indexed draw call | counted |
| `c-scientific-holdout-10` | holdout | arithmetic | ordinary integer arithmetic | left alone |
| `c-scientific-holdout-11` | holdout | import | unrelated string header include | left alone |
| `c-scientific-holdout-12` | holdout | string | math word in string literal | left alone |
| `c-scientific-holdout-13` | holdout | format | floating-point snprintf formatting | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-scientific-first-01` | first | root | std::sqrt call | counted |
| `cpp-scientific-first-02` | first | trig | std::atan2 call | counted |
| `cpp-scientific-first-03` | first | log | std::log10 call in condition | counted |
| `cpp-scientific-first-04` | first | rounding | std::ceil call | left alone (ruled: owner ruling 2026-12-28 (#12170): utility ceil is not a scientific site in any language) |
| `cpp-scientific-first-05` | first | power | std::pow call | counted |
| `cpp-scientific-first-06` | first | special | std::erfc special function call | counted |
| `cpp-scientific-first-07` | first | complex | std::complex type declaration | counted |
| `cpp-scientific-first-08` | first | array | std::valarray numeric array | counted |
| `cpp-scientific-first-09` | first | matrix | Eigen matrix type | counted |
| `cpp-scientific-first-10` | first | rendering | GLM perspective projection call | counted |
| `cpp-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `cpp-scientific-first-12` | first | lambda | user-defined lambda named log | left alone |
| `cpp-scientific-first-13` | first | string | math words in string literal | left alone |
| `cpp-scientific-first-14` | first | formatting | number string formatting | left alone |
| `cpp-scientific-holdout-01` | holdout | import | cmath header include | counted |
| `cpp-scientific-holdout-02` | holdout | call | qualified std math call | counted |
| `cpp-scientific-holdout-03` | holdout | condition | std math call in condition | left alone (ruled: owner ruling 2026-12-28 (#12170): abs/round/min/max/floor/ceil/trunc are scientific sites in no language) |
| `cpp-scientific-holdout-04` | holdout | return | two-argument std trig return | counted |
| `cpp-scientific-holdout-05` | holdout | type | std complex number type | counted |
| `cpp-scientific-holdout-06` | holdout | array | std valarray numeric container | counted |
| `cpp-scientific-holdout-07` | holdout | matrix | Eigen matrix declaration | counted |
| `cpp-scientific-holdout-08` | holdout | render | OpenGL draw call | counted |
| `cpp-scientific-holdout-09` | holdout | arithmetic | ordinary integer arithmetic | left alone |
| `cpp-scientific-holdout-10` | holdout | import | unrelated header include | left alone |
| `cpp-scientific-holdout-11` | holdout | string | math word inside string | left alone |
| `cpp-scientific-holdout-12` | holdout | format | number string formatting | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-scientific-first-01` | first | call | System.Math static call | counted |
| `csharp-scientific-first-02` | first | call | System.MathF single-precision call | counted |
| `csharp-scientific-first-03` | first | condition | Math call inside conditional | left alone (ruled: owner ruling 2026-12-28 (#12170): utility abs is not a scientific site in any language) |
| `csharp-scientific-first-04` | first | matrix | System.Numerics Matrix4x4 call | counted |
| `csharp-scientific-first-05` | first | call | System.Numerics Complex call | counted |
| `csharp-scientific-first-06` | first | type | System.Numerics Quaternion typed variable | counted |
| `csharp-scientific-first-07` | first | matrix | MathNet.Numerics dense matrix creation | counted |
| `csharp-scientific-first-08` | first | array | TorchSharp tensor linspace call | counted |
| `csharp-scientific-first-09` | first | arithmetic | ordinary integer arithmetic | left alone |
| `csharp-scientific-first-10` | first | declaration | user-defined math-named local function | left alone |
| `csharp-scientific-first-11` | first | string | math names inside string literal | left alone |
| `csharp-scientific-first-12` | first | formatting | number string formatting | left alone |
| `csharp-scientific-holdout-01` | holdout | math | System.Math Atan2 call | counted |
| `csharp-scientific-holdout-02` | holdout | mathf | System.MathF Sin single-precision call | counted |
| `csharp-scientific-holdout-03` | holdout | complex | System.Numerics.Complex polar call | counted |
| `csharp-scientific-holdout-04` | holdout | matrix | System.Numerics.Matrix4x4 rotation call | counted |
| `csharp-scientific-holdout-05` | holdout | vector | System.Numerics.Vector3 Normalize call | counted |
| `csharp-scientific-holdout-06` | holdout | quaternion | System.Numerics.Quaternion creation call | counted |
| `csharp-scientific-holdout-07` | holdout | linear | Math.NET DenseMatrix identity creation | counted |
| `csharp-scientific-holdout-08` | holdout | plotting | ScottPlot Plot instance creation | missed |
| `csharp-scientific-holdout-09` | holdout | arithmetic | plain integer arithmetic | left alone |
| `csharp-scientific-holdout-10` | holdout | userdef | user-defined local function named Sqrt | left alone |
| `csharp-scientific-holdout-11` | holdout | string | math phrase inside string literal | left alone |
| `csharp-scientific-holdout-12` | holdout | format | ToString fixed-point numeric format | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-scientific-first-01` | first | call | stdlib math package call | counted |
| `go-scientific-first-02` | first | condition | math predicate in conditional | counted |
| `go-scientific-first-03` | first | call | stdlib complex math call | counted |
| `go-scientific-first-04` | first | matrix | Gonum dense matrix allocation | counted |
| `go-scientific-first-05` | first | plotting | Gonum line plotter creation | counted |
| `go-scientific-first-06` | first | arithmetic | ordinary integer arithmetic | left alone |
| `go-scientific-first-07` | first | declaration | user-defined math-named function | left alone |
| `go-scientific-first-08` | first | string | math names inside string literal | left alone |
| `go-scientific-first-09` | first | formatting | number string formatting | left alone |
| `go-scientific-holdout-01` | holdout | math | stdlib math Hypot call | counted |
| `go-scientific-holdout-02` | holdout | complex | stdlib math/cmplx Abs call | counted |
| `go-scientific-holdout-03` | holdout | matrix | Gonum dense matrix creation | counted |
| `go-scientific-holdout-04` | holdout | gpu | OpenGL ClearColor rendering call | missed |
| `go-scientific-holdout-05` | holdout | arithmetic | plain integer arithmetic | left alone |
| `go-scientific-holdout-06` | holdout | userdef | user-defined closure named sqrt | left alone |
| `go-scientific-holdout-07` | holdout | string | math phrase inside string literal | left alone |
| `go-scientific-holdout-08` | holdout | format | fmt.Sprintf numeric formatting | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-scientific-first-01` | first | call | java.lang.Math static call | counted |
| `java-scientific-first-02` | first | call | StrictMath static call | counted |
| `java-scientific-first-03` | first | condition | Math call inside branch | left alone (ruled: owner ruling 2026-12-28 (#12170): utility abs is not a scientific site in any language) |
| `java-scientific-first-04` | first | matrix | Commons Math real matrix creation | counted |
| `java-scientific-first-05` | first | array | ND4J linspace array creation | counted |
| `java-scientific-first-06` | first | arithmetic | ordinary integer arithmetic | left alone |
| `java-scientific-first-07` | first | declaration | user-defined math-named method | left alone |
| `java-scientific-first-08` | first | string | math names inside string literal | left alone |
| `java-scientific-first-09` | first | formatting | number string formatting | left alone |
| `java-scientific-holdout-01` | holdout | math | java.lang.Math hypot call | counted |
| `java-scientific-holdout-02` | holdout | strictmath | StrictMath log1p call | counted |
| `java-scientific-holdout-03` | holdout | rendering | AffineTransform rotation matrix call | missed |
| `java-scientific-holdout-04` | holdout | matrix | Commons Math identity matrix creation | counted |
| `java-scientific-holdout-05` | holdout | gpu | LWJGL OpenGL glDrawArrays call | missed |
| `java-scientific-holdout-06` | holdout | arithmetic | plain integer arithmetic | left alone |
| `java-scientific-holdout-07` | holdout | userdef | user-defined local method named sqrt | left alone |
| `java-scientific-holdout-08` | holdout | string | math phrase inside string literal | left alone |
| `java-scientific-holdout-09` | holdout | format | String.format numeric formatting | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-scientific-first-01` | first | call | Math static function call | counted |
| `javascript-scientific-first-02` | first | condition | Math call inside condition | left alone (ruled: owner ruling 2026-12-28 (#12170): utility abs is not a scientific site in any language) |
| `javascript-scientific-first-03` | first | array | Float64Array typed array allocation | counted |
| `javascript-scientific-first-04` | first | gpu | WebGL rendering context acquisition | counted |
| `javascript-scientific-first-05` | first | gpu | WebGPU adapter request call | counted |
| `javascript-scientific-first-06` | first | matrix | Three.js Matrix4 constructor | counted |
| `javascript-scientific-first-07` | first | plotting | Plotly chart rendering call | left alone (ruled: owner ruling 2026-12-28 (#12170): Plotly is not one of JavaScript's two dominant plotting libraries (d3, Chart.js)) |
| `javascript-scientific-first-08` | first | arithmetic | ordinary integer arithmetic | left alone |
| `javascript-scientific-first-09` | first | declaration | user-defined math-named function | left alone |
| `javascript-scientific-first-10` | first | string | math names inside string literal | left alone |
| `javascript-scientific-first-11` | first | formatting | number string formatting | left alone |
| `javascript-scientific-holdout-01` | holdout | math | standard Math hypot call | counted |
| `javascript-scientific-holdout-02` | holdout | array | Float64Array typed array construction | counted |
| `javascript-scientific-holdout-03` | holdout | rendering | WebGL2 rendering context call | counted |
| `javascript-scientific-holdout-04` | holdout | gpu | WebGPU adapter request call | counted |
| `javascript-scientific-holdout-05` | holdout | matrix | Three.js Matrix4 construction | counted |
| `javascript-scientific-holdout-06` | holdout | plotting | Plotly newPlot rendering call | left alone (ruled: owner ruling 2026-12-28 (#12170): JavaScript's two counted plotting libraries are d3 and Chart.js; Plotly is not one) |
| `javascript-scientific-holdout-07` | holdout | arithmetic | plain integer arithmetic | left alone |
| `javascript-scientific-holdout-08` | holdout | userdef | user-defined function named cos | left alone |
| `javascript-scientific-holdout-09` | holdout | string | math phrase inside string literal | left alone |
| `javascript-scientific-holdout-10` | holdout | format | number toFixed string formatting | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-scientific-first-01` | first | root | kotlin.math.sqrt call | counted |
| `kotlin-scientific-first-02` | first | trig | kotlin.math.atan2 call | counted |
| `kotlin-scientific-first-03` | first | log | kotlin.math.log10 in condition | counted |
| `kotlin-scientific-first-04` | first | exp | kotlin.math.exp call | counted |
| `kotlin-scientific-first-05` | first | rounding | kotlin.math.ceil call | left alone (ruled: owner ruling 2026-12-28 (#12170): utility ceil is not a scientific site in any language) |
| `kotlin-scientific-first-06` | first | hypot | kotlin.math.hypot call | counted |
| `kotlin-scientific-first-07` | first | hyperbolic | kotlin.math.tanh call | counted |
| `kotlin-scientific-first-08` | first | power | JVM Math.pow call | counted |
| `kotlin-scientific-first-09` | first | array | Multik ndarray zeros call | counted |
| `kotlin-scientific-first-10` | first | matrix | Commons Math real matrix creation | counted |
| `kotlin-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `kotlin-scientific-first-12` | first | declaration | local function named log | left alone |
| `kotlin-scientific-first-13` | first | string | math words in string literal | left alone |
| `kotlin-scientific-first-14` | first | formatting | number string formatting | left alone |
| `kotlin-scientific-holdout-01` | holdout | import | kotlin.math function import | counted |
| `kotlin-scientific-holdout-02` | holdout | call | stdlib sqrt call | counted |
| `kotlin-scientific-holdout-03` | holdout | condition | stdlib ln call in condition | counted |
| `kotlin-scientific-holdout-04` | holdout | trig | two-argument atan2 call | counted |
| `kotlin-scientific-holdout-05` | holdout | exp | exponential call with expression | counted |
| `kotlin-scientific-holdout-06` | holdout | extension | Double pow extension call | counted |
| `kotlin-scientific-holdout-07` | holdout | qualified | qualified JVM Math hypot call | counted |
| `kotlin-scientific-holdout-08` | holdout | import | Multik ndarray import | missed |
| `kotlin-scientific-holdout-09` | holdout | array | Multik ndarray construction | counted |
| `kotlin-scientific-holdout-10` | holdout | arithmetic | ordinary integer arithmetic | left alone |
| `kotlin-scientific-holdout-11` | holdout | definition | user-defined function named cos | left alone |
| `kotlin-scientific-holdout-12` | holdout | import | unrelated File import | left alone |
| `kotlin-scientific-holdout-13` | holdout | format | String.format number formatting | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-scientific-first-01` | first | root | sqrt call | counted |
| `php-scientific-first-02` | first | trig | atan2 call | counted |
| `php-scientific-first-03` | first | log | log10 call in condition | counted |
| `php-scientific-first-04` | first | exp | exp call | counted |
| `php-scientific-first-05` | first | power | pow call | counted |
| `php-scientific-first-06` | first | rounding | ceil call | left alone (ruled: owner ruling 2026-12-28 (#12170): utility ceil is not a scientific site in any language) |
| `php-scientific-first-07` | first | hypot | hypot call | counted |
| `php-scientific-first-08` | first | bcmath | BCMath bcsqrt call | counted |
| `php-scientific-first-09` | first | matrix | MathPHP MatrixFactory call | counted |
| `php-scientific-first-10` | first | tensor | Rubix Tensor Matrix creation | counted |
| `php-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `php-scientific-first-12` | first | string | math words in string literal | left alone |
| `php-scientific-first-13` | first | formatting | number_format string formatting | left alone |
| `php-scientific-first-14` | first | method | logger method named log | left alone |
| `php-scientific-holdout-01` | holdout | call | builtin sqrt call | counted |
| `php-scientific-holdout-02` | holdout | condition | builtin log call in condition | counted |
| `php-scientific-holdout-03` | holdout | trig | two-argument atan2 call | counted |
| `php-scientific-holdout-04` | holdout | exp | exponential call with expression | counted |
| `php-scientific-holdout-05` | holdout | return | pow call in return statement | counted |
| `php-scientific-holdout-06` | holdout | conversion | deg2rad angle conversion call | counted |
| `php-scientific-holdout-07` | holdout | import | MathPHP matrix factory import | counted |
| `php-scientific-holdout-08` | holdout | matrix | MathPHP matrix construction | missed |
| `php-scientific-holdout-09` | holdout | arithmetic | ordinary arithmetic | left alone |
| `php-scientific-holdout-10` | holdout | import | unrelated DateTimeImmutable import | left alone |
| `php-scientific-holdout-11` | holdout | string | math word in string | left alone |
| `php-scientific-holdout-12` | holdout | format | number_format string formatting | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-scientific-first-01` | first | import | stdlib math module import | counted |
| `python-scientific-first-02` | first | import | from-import of stdlib math function | counted |
| `python-scientific-first-03` | first | call | qualified stdlib math call | counted |
| `python-scientific-first-04` | first | condition | math predicate in conditional | counted |
| `python-scientific-first-05` | first | call | complex math stdlib call | counted |
| `python-scientific-first-06` | first | array | NumPy array generation call | counted |
| `python-scientific-first-07` | first | plotting | Matplotlib plot call | counted |
| `python-scientific-first-08` | first | arithmetic | ordinary integer arithmetic | left alone |
| `python-scientific-first-09` | first | declaration | user-defined math-named function | left alone |
| `python-scientific-first-10` | first | string | math names inside string literal | left alone |
| `python-scientific-first-11` | first | import | unrelated stdlib module import | left alone |
| `python-scientific-holdout-01` | holdout | import | math module import | counted |
| `python-scientific-holdout-02` | holdout | fromimport | from cmath function import | counted |
| `python-scientific-holdout-03` | holdout | call | qualified math hypot call | counted |
| `python-scientific-holdout-04` | holdout | complex | complex polar conversion call | counted |
| `python-scientific-holdout-05` | holdout | stats | statistics standard deviation call | counted |
| `python-scientific-holdout-06` | holdout | array | NumPy linspace array creation | counted |
| `python-scientific-holdout-07` | holdout | plotting | Matplotlib line plot call | counted |
| `python-scientific-holdout-08` | holdout | arithmetic | plain integer arithmetic | left alone |
| `python-scientific-holdout-09` | holdout | userdef | user-defined function named sqrt | left alone |
| `python-scientific-holdout-10` | holdout | string | math phrase inside string literal | left alone |
| `python-scientific-holdout-11` | holdout | format | f-string numeric formatting | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-scientific-first-01` | first | root | Math.sqrt call | counted |
| `ruby-scientific-first-02` | first | trig | Math.atan2 call | counted |
| `ruby-scientific-first-03` | first | log | Math.log2 call in guard | counted |
| `ruby-scientific-first-04` | first | exp | Math.exp call | counted |
| `ruby-scientific-first-05` | first | special | Math.erf error function call | counted |
| `ruby-scientific-first-06` | first | hypot | Math.hypot call | counted |
| `ruby-scientific-first-07` | first | complex | Complex constructor call | counted |
| `ruby-scientific-first-08` | first | import | require matrix library | counted |
| `ruby-scientific-first-09` | first | matrix | Matrix.identity call | counted |
| `ruby-scientific-first-10` | first | array | Numo::NArray zeros allocation | counted |
| `ruby-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `ruby-scientific-first-12` | first | import | import of unrelated json library | left alone |
| `ruby-scientific-first-13` | first | string | math words in string literal | left alone |
| `ruby-scientific-first-14` | first | formatting | number string formatting | left alone |
| `ruby-scientific-holdout-01` | holdout | import | stdlib matrix require | counted |
| `ruby-scientific-holdout-02` | holdout | call | Math module sqrt call | counted |
| `ruby-scientific-holdout-03` | holdout | condition | Math call in conditional | counted |
| `ruby-scientific-holdout-04` | holdout | block | Math call inside map block | counted |
| `ruby-scientific-holdout-05` | holdout | matrix | stdlib Matrix literal constructor | counted |
| `ruby-scientific-holdout-06` | holdout | complex | Complex number constructor | counted |
| `ruby-scientific-holdout-07` | holdout | import | Numo NArray require | counted |
| `ruby-scientific-holdout-08` | holdout | array | Numo DFloat array creation | counted |
| `ruby-scientific-holdout-09` | holdout | arithmetic | ordinary arithmetic | left alone |
| `ruby-scientific-holdout-10` | holdout | import | unrelated json require | left alone |
| `ruby-scientific-holdout-11` | holdout | string | math word in string | left alone |
| `ruby-scientific-holdout-12` | holdout | format | number string formatting | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-scientific-first-01` | first | import | stdlib math constant import | counted |
| `rust-scientific-first-02` | first | method | float method math call | counted |
| `rust-scientific-first-03` | first | call | qualified f64 math function call | counted |
| `rust-scientific-first-04` | first | condition | float math method in conditional | counted |
| `rust-scientific-first-05` | first | import | nalgebra matrix type import | counted |
| `rust-scientific-first-06` | first | array | ndarray linspace array call | counted |
| `rust-scientific-first-07` | first | arithmetic | ordinary integer arithmetic | left alone |
| `rust-scientific-first-08` | first | declaration | user-defined math-named function | left alone |
| `rust-scientific-first-09` | first | string | math names inside string literal | left alone |
| `rust-scientific-first-10` | first | import | unrelated stdlib collection import | left alone |
| `rust-scientific-holdout-01` | holdout | qualified | qualified f64 sqrt associated call | counted |
| `rust-scientific-holdout-02` | holdout | method | typed f64 sin method call | counted |
| `rust-scientific-holdout-03` | holdout | matrix | nalgebra Matrix4 identity construction | counted |
| `rust-scientific-holdout-04` | holdout | array | ndarray Array2 zeros allocation | counted |
| `rust-scientific-holdout-05` | holdout | arithmetic | plain integer arithmetic | left alone |
| `rust-scientific-holdout-06` | holdout | userdef | user-defined local fn named sqrt | left alone |
| `rust-scientific-holdout-07` | holdout | string | math phrase inside string literal | left alone |
| `rust-scientific-holdout-08` | holdout | format | format macro numeric formatting | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-scientific-first-01` | first | root | FloatingPoint.squareRoot method call | counted |
| `swift-scientific-first-02` | first | trig | atan2 call | counted |
| `swift-scientific-first-03` | first | log | log10 call in condition | counted |
| `swift-scientific-first-04` | first | exp | exp call | counted |
| `swift-scientific-first-05` | first | power | pow call | counted |
| `swift-scientific-first-06` | first | rounding | ceil call | left alone (ruled: owner ruling 2026-12-28 (#12170): utility ceil is not a scientific site in any language) |
| `swift-scientific-first-07` | first | hypot | hypot call | counted |
| `swift-scientific-first-08` | first | special | erfc special function call | counted |
| `swift-scientific-first-09` | first | matrix | simd 4x4 matrix initializer | counted |
| `swift-scientific-first-10` | first | gpu | Metal default GPU device call | counted |
| `swift-scientific-first-11` | first | arithmetic | ordinary integer arithmetic | left alone |
| `swift-scientific-first-12` | first | declaration | nested function named log | left alone |
| `swift-scientific-first-13` | first | string | math words in string literal | left alone |
| `swift-scientific-first-14` | first | formatting | number string formatting | left alone |
| `swift-scientific-holdout-01` | holdout | method | FloatingPoint squareRoot method | counted |
| `swift-scientific-holdout-02` | holdout | call | sqrt math function call | counted |
| `swift-scientific-holdout-03` | holdout | condition | log call inside condition | counted |
| `swift-scientific-holdout-04` | holdout | trig | two-argument atan2 call | counted |
| `swift-scientific-holdout-05` | holdout | exp | exponential call with expression | counted |
| `swift-scientific-holdout-06` | holdout | return | pow call in return statement | counted |
| `swift-scientific-holdout-07` | holdout | import | Accelerate framework import | counted |
| `swift-scientific-holdout-08` | holdout | matrix | simd 4x4 matrix construction | counted |
| `swift-scientific-holdout-09` | holdout | arithmetic | ordinary integer arithmetic | left alone |
| `swift-scientific-holdout-10` | holdout | definition | user-defined function named sin | left alone |
| `swift-scientific-holdout-11` | holdout | string | math word in string literal | left alone |
| `swift-scientific-holdout-12` | holdout | format | String number formatting | left alone |


971 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/scientific.json`.
