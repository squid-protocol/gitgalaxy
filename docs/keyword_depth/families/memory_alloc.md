<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `memory_alloc`

Child issue #12208 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that requests memory from the runtime or the heap explicitly -- an allocator call, an explicit object or buffer construction, a manual resize -- at its invocation

Owner rulings:

- 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request counts (new byte[n], make([]T, n), Vec::with_capacity, ByteBuffer.allocate); constructing an ordinary object (new Foo() in Java or C#, a Python class call) is not a site. malloc-family calls and C++ new always count.
- 2026-12-27 (#12170): raw object allocation without a size is not a site (Python object.__new__, Ruby Class#allocate, PHP newInstanceWithoutConstructor, Go reflect.New, Python array.array built from values), by the garbage-collected-language ruling above. C++ std::make_unique and std::make_shared are sites: C++ is not garbage-collected and they wrap new.

Group taxonomy: not yet fixed (V1).

## Rounds

None yet.

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| crystal | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| javascript | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| pli | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| r | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| rust | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| scala | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
