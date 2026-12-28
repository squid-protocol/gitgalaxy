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

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 14 | 0 | 8 | 6 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 14 | 0 | 9 | 5 | 0 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 12 | 0 | 7 | 5 | 0 |
| css | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V3 | 9 | 0 | 5 | 4 | 0 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 9 | 0 | 4 | 5 | 0 |
| javascript | 1 | V3 | 11 | 0 | 5 | 6 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 14 | 0 | 9 | 5 | 0 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 14 | 0 | 9 | 5 | 0 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 11 | 0 | 7 | 4 | 0 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 14 | 0 | 10 | 4 | 0 |
| rust | 1 | V3 | 10 | 0 | 6 | 4 | 0 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 14 | 0 | 9 | 5 | 0 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abs | 1 | . | . | . | . | . | . | . | . | . | . | . |
| arithmetic | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| array | . | 1 | 1 | . | 1 | 1 | 1 | . | 1 | 1 | 1 | . |
| bcmath | . | . | . | . | . | . | . | 1 | . | . | . | . |
| call | . | . | 3 | 2 | 2 | 1 | . | . | 2 | . | 1 | . |
| complex | 1 | 1 | . | . | . | . | . | . | . | 1 | . | . |
| condition | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| declaration | . | . | 1 | 1 | 1 | 1 | 1 | . | 1 | . | 1 | 1 |
| exp | 1 | . | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| formatting | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | . | 1 |
| gpu | . | . | . | . | . | 2 | . | . | . | . | . | 1 |
| hyperbolic | . | . | . | . | . | . | 1 | . | . | . | . | . |
| hypot | . | . | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| import | . | . | . | . | . | . | . | . | 3 | 2 | 3 | . |
| lambda | . | 1 | . | . | . | . | . | . | . | . | . | . |
| log | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| matrix | . | 1 | 2 | 1 | 1 | 1 | 1 | 1 | . | 1 | . | 1 |
| method | 1 | . | . | . | . | . | . | 1 | . | . | 1 | . |
| plotting | . | . | . | 1 | . | 1 | . | . | 1 | . | . | . |
| power | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| rendering | 1 | 1 | . | . | . | . | . | . | . | . | . | . |
| root | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| rounding | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| special | 1 | 1 | . | . | . | . | . | . | . | 1 | . | 1 |
| string | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| tensor | . | . | . | . | . | . | . | 1 | . | . | . | . |
| trig | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| type | . | . | 1 | . | . | . | . | . | . | . | . | . |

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

