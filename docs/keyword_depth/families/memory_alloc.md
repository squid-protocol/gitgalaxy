<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `memory_alloc`

Child issue #12208 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that requests memory from the runtime or the heap explicitly -- an allocator call, an explicit object or buffer construction, a manual resize -- at its invocation

Owner rulings:

- 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request counts (new byte[n], make([]T, n), Vec::with_capacity, ByteBuffer.allocate); constructing an ordinary object (new Foo() in Java or C#, a Python class call) is not a site. malloc-family calls and C++ new always count.
- 2026-12-27 (#12170): raw object allocation without a size is not a site (Python object.__new__, Ruby Class#allocate, PHP newInstanceWithoutConstructor, Go reflect.New, Python array.array built from values), by the garbage-collected-language ruling above. C++ std::make_unique and std::make_shared are sites: C++ is not garbage-collected and they wrap new.
- 2026-12-29 (#12170): releasing storage (COBOL FREE, EXEC CICS FREEMAIN) is cleanup's alone: this family counts requests.

Group taxonomy: fixed 2026-12-30 by churn worker for #12208.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 36/110 (32%) | - | 12293 |
| 2026-12-27 | hidden | gemini-4-neon-high | 87/114 (76%) | 35/114 (30%) | 12293 |
| 2026-12-29 | hidden | claude-opus | 7/7 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 59/61 (96%) | 22/61 (36%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| cobol | 2 | V4~ | 7/7 | 0/4 | 27 | 21 | 33 | 15 | 1 |
| cpp | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 7/10 | 0/4 | 14 | 14 | 16 | 12 | 0 |
| dart | 3 | V4~ | 3/3 | 0/3 | 11 | 6 | 10 | 7 | 0 |
| db2_sql | 2 | V1 | - | - | 4 | 3 | 0 | 7 | 2 |
| dockerfile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 7/10 | 0/4 | 13 | 14 | 13 | 14 | 0 |
| groovy | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V4~ | 9/9 | 0/2 | 14 | 11 | 19 | 6 | 0 |
| java | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 18 | 10 | 1 |
| javascript | 1 | V4 | 6/9 | 0/4 | 13 | 13 | 14 | 12 | 0 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 5/10 | 0/4 | 11 | 14 | 12 | 13 | 1 |
| pli | 2 | V4~ | 10/10 | 0/4 | 12 | 14 | 18 | 8 | 0 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | 5/9 | 0/4 | 13 | 13 | 12 | 14 | 2 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4 | 5/10 | 0/4 | 12 | 14 | 12 | 14 | 0 |
| rust | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| scala | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| typescript | 3 | V4~ | 7/8 | 0/4 | 12 | 12 | 16 | 8 | 1 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| aligned | 4 | 1 | . | . | . | . | . | . | . | . | . | 1 |
| allocate | . | . | . | . | . | . | . | . | . | 1 | . | . |
| allocator | 4 | 3 | 3 | 6 | 4 | 3 | . | 2 | 4 | 3 | 5 | 2 |
| anon | . | . | . | . | . | . | . | 1 | . | . | . | . |
| arc | . | . | . | . | . | . | . | . | . | . | 1 | . |
| arena | . | . | . | . | 1 | . | . | . | . | . | . | . |
| array | . | 2 | 2 | . | 2 | 1 | 2 | 2 | . | 2 | . | 2 |
| arraybuffer | . | . | . | . | . | 1 | . | . | . | . | . | . |
| arrayliteral | . | . | . | . | . | 1 | . | . | . | . | . | . |
| box | . | . | . | . | . | . | . | . | . | . | 1 | . |
| buffer | . | . | 1 | 3 | 2 | 3 | 5 | 3 | 5 | 4 | 3 | 3 |
| capacity | . | . | 1 | . | 1 | . | . | . | . | . | . | . |
| chan | . | . | . | 1 | . | . | . | . | . | . | . | . |
| cleanup | 3 | 4 | 4 | 2 | 5 | 2 | 3 | 4 | 3 | 2 | 3 | 4 |
| collection | . | . | . | . | . | . | 2 | . | . | . | . | . |
| constructor | . | . | 2 | . | 1 | 2 | . | . | 1 | . | . | . |
| contiguous | . | . | . | . | . | . | . | . | . | . | . | 1 |
| ctypes | . | . | . | . | . | . | . | . | 1 | . | . | . |
| data | . | . | . | . | . | . | . | . | . | . | . | 1 |
| direct | . | . | . | . | 1 | . | 2 | . | . | . | . | . |
| duplicate | 1 | . | . | . | . | . | . | . | . | . | . | . |
| ffi | . | . | . | . | . | . | . | 1 | . | 1 | . | . |
| gc | . | . | 1 | . | . | . | . | . | . | . | . | . |
| grow | . | . | . | 1 | . | . | . | . | . | . | . | . |
| heap | 4 | 2 | . | . | . | . | . | . | . | . | . | . |
| import | . | . | . | . | . | . | . | . | 1 | . | . | . |
| iobuffer | . | . | . | . | . | . | . | . | . | 1 | . | . |
| literal | . | . | 2 | 3 | 2 | 3 | 5 | 4 | 3 | 6 | 2 | 3 |
| macro | . | . | . | . | . | . | . | . | . | . | 1 | . |
| malloc | . | 1 | . | . | . | . | . | . | . | 1 | . | 1 |
| managed | . | . | . | . | . | . | . | . | . | . | . | 1 |
| map | . | . | . | 1 | . | . | . | . | . | . | 1 | . |
| mapping | 1 | . | . | . | . | . | . | . | . | . | . | . |
| memory | 1 | . | . | . | . | . | . | . | . | . | . | . |
| mmap | 1 | . | . | 1 | . | . | . | . | 1 | . | . | . |
| native | . | . | 1 | . | . | . | 2 | . | . | . | . | . |
| ndarray | . | . | . | . | . | . | . | . | 1 | . | . | . |
| netty | . | . | . | . | 1 | . | . | . | . | . | . | . |
| new | . | . | 1 | 1 | 1 | 1 | . | 1 | . | . | . | . |
| nio | . | . | . | . | . | . | 1 | . | . | . | . | . |
| nodebuffer | . | . | . | . | . | 1 | . | . | . | . | . | . |
| object | . | . | . | . | . | 1 | . | 1 | 1 | 3 | . | . |
| objectliteral | . | . | . | . | . | 1 | . | . | . | . | . | . |
| operator | . | 1 | . | . | . | . | . | . | . | . | . | . |
| pointer | 2 | 2 | 1 | 2 | . | . | . | . | . | . | 2 | 1 |
| pool | . | . | 1 | . | . | . | . | . | . | . | . | . |
| raw | . | . | . | . | . | . | . | . | . | . | . | 1 |
| realloc | . | . | 1 | . | . | . | . | . | . | . | 1 | . |
| reflect | . | . | 1 | 1 | 1 | . | . | . | . | . | . | . |
| reflection | . | . | . | . | . | . | . | 1 | . | . | . | . |
| reserve | . | 2 | . | . | . | . | 1 | 1 | . | . | 1 | 2 |
| resize | 3 | 4 | 4 | 3 | 4 | 2 | 3 | 3 | 2 | 2 | 4 | 2 |
| scalar | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | . | . |
| sharedbuffer | . | . | . | . | . | 1 | . | . | . | . | . | . |
| shm | . | . | . | . | . | . | . | 1 | . | . | . | . |
| shmem | . | . | . | . | . | . | . | . | 1 | . | . | . |
| slice | . | . | . | 1 | . | . | . | . | . | . | . | . |
| smartptr | . | 4 | . | . | . | . | . | . | . | . | . | . |
| stack | 2 | 2 | . | . | . | . | . | . | . | . | 1 | . |
| stream | . | . | . | . | . | . | . | . | 1 | . | . | . |
| string | . | . | . | . | . | . | . | . | . | . | 1 | . |
| typedarray | . | . | . | . | . | 1 | . | . | . | . | . | . |
| unmanaged | . | . | 1 | . | . | . | . | . | . | . | . | . |
| unsafe | . | . | . | . | 1 | . | . | . | . | . | . | 1 |
| vec | . | . | . | . | . | . | . | . | . | . | 1 | . |
| wasm | . | . | . | . | . | 1 | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-memory_alloc-holdout-01` | holdout | allocator | malloc heap allocation | counted |
| `c-memory_alloc-holdout-02` | holdout | allocator | calloc zeroed allocation | counted |
| `c-memory_alloc-holdout-03` | holdout | resize | realloc buffer resize | counted |
| `c-memory_alloc-holdout-04` | holdout | aligned | aligned_alloc call | counted |
| `c-memory_alloc-holdout-05` | holdout | aligned | posix_memalign allocation | counted |
| `c-memory_alloc-holdout-06` | holdout | duplicate | strdup heap string copy | counted |
| `c-memory_alloc-holdout-07` | holdout | mmap | mmap anonymous allocation | counted |
| `c-memory_alloc-holdout-08` | holdout | allocator | GLib g_malloc allocation | missed |
| `c-memory_alloc-holdout-09` | holdout | allocator | GLib g_new0 typed allocation | missed |
| `c-memory_alloc-holdout-10` | holdout | cleanup | free release call | left alone |
| `c-memory_alloc-holdout-11` | holdout | cleanup | munmap release call | left alone |
| `c-memory_alloc-holdout-12` | holdout | stack | stack array declaration | left alone |
| `c-memory_alloc-holdout-13` | holdout | pointer | null pointer declaration | left alone |
| `c-memory_alloc-first-01` | first | heap | malloc heap allocation | counted |
| `c-memory_alloc-first-02` | first | heap | calloc zeroed allocation | counted |
| `c-memory_alloc-first-03` | first | resize | realloc buffer resize | counted |
| `c-memory_alloc-first-04` | first | resize | reallocarray safe array resize | counted |
| `c-memory_alloc-first-05` | first | aligned | aligned_alloc C11 allocation | counted |
| `c-memory_alloc-first-06` | first | aligned | posix_memalign aligned allocation | counted |
| `c-memory_alloc-first-07` | first | mapping | mmap anonymous memory mapping | counted |
| `c-memory_alloc-first-08` | first | heap | GLib g_malloc0 zeroed allocation | missed |
| `c-memory_alloc-first-09` | first | heap | OpenSSL OPENSSL_malloc allocation | missed |
| `c-memory_alloc-first-10` | first | cleanup | free memory release | left alone |
| `c-memory_alloc-first-11` | first | stack | stack array declaration | left alone |
| `c-memory_alloc-first-12` | first | pointer | null pointer declaration | left alone |
| `c-memory_alloc-first-13` | first | memory | memset buffer zeroing | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-memory_alloc-holdout-01` | holdout | heap | new object expression | counted |
| `cpp-memory_alloc-holdout-02` | holdout | array | new array expression | counted |
| `cpp-memory_alloc-holdout-03` | holdout | smartptr | std::make_unique allocation | counted |
| `cpp-memory_alloc-holdout-04` | holdout | smartptr | std::make_shared allocation | counted |
| `cpp-memory_alloc-holdout-05` | holdout | reserve | vector reserve capacity | counted |
| `cpp-memory_alloc-holdout-06` | holdout | resize | vector resize buffer | counted |
| `cpp-memory_alloc-holdout-07` | holdout | allocator | std::malloc call | counted |
| `cpp-memory_alloc-holdout-08` | holdout | allocator | std::calloc zeroed allocation | counted |
| `cpp-memory_alloc-holdout-09` | holdout | resize | std::realloc resize | counted |
| `cpp-memory_alloc-holdout-10` | holdout | aligned | std::aligned_alloc call | counted |
| `cpp-memory_alloc-holdout-11` | holdout | cleanup | delete object expression | left alone |
| `cpp-memory_alloc-holdout-12` | holdout | cleanup | std::free release call | left alone |
| `cpp-memory_alloc-holdout-13` | holdout | pointer | null pointer declaration | left alone |
| `cpp-memory_alloc-holdout-14` | holdout | stack | stack scalar literal | left alone |
| `cpp-memory_alloc-first-01` | first | heap | new object allocation | counted |
| `cpp-memory_alloc-first-02` | first | array | new[] array allocation | counted |
| `cpp-memory_alloc-first-03` | first | smartptr | std::make_unique heap allocation | counted |
| `cpp-memory_alloc-first-04` | first | smartptr | std::make_shared heap allocation | counted |
| `cpp-memory_alloc-first-05` | first | reserve | vector::reserve capacity allocation | counted |
| `cpp-memory_alloc-first-06` | first | resize | vector::resize buffer resize | counted |
| `cpp-memory_alloc-first-07` | first | operator | global operator new allocation | counted |
| `cpp-memory_alloc-first-08` | first | allocator | std::allocator_traits::allocate call | counted |
| `cpp-memory_alloc-first-09` | first | malloc | std::malloc heap allocation | counted |
| `cpp-memory_alloc-first-10` | first | resize | std::realloc buffer resize | counted |
| `cpp-memory_alloc-first-11` | first | cleanup | delete object release | left alone |
| `cpp-memory_alloc-first-12` | first | cleanup | delete[] array release | left alone |
| `cpp-memory_alloc-first-13` | first | stack | stack array declaration | left alone |
| `cpp-memory_alloc-first-14` | first | pointer | null pointer declaration | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-memory_alloc-holdout-01` | holdout | constructor | new object instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `csharp-memory_alloc-holdout-02` | holdout | array | new array allocation | counted |
| `csharp-memory_alloc-holdout-03` | holdout | allocator | GC.AllocateUninitializedArray | counted |
| `csharp-memory_alloc-holdout-04` | holdout | resize | Array.Resize manual resize | counted |
| `csharp-memory_alloc-holdout-05` | holdout | resize | List.EnsureCapacity resize | counted |
| `csharp-memory_alloc-holdout-06` | holdout | allocator | Marshal.AllocHGlobal unmanaged allocation | counted |
| `csharp-memory_alloc-holdout-07` | holdout | resize | Marshal.ReAllocHGlobal resize | counted |
| `csharp-memory_alloc-holdout-08` | holdout | buffer | ArrayPool.Rent buffer allocation | counted |
| `csharp-memory_alloc-holdout-09` | holdout | allocator | Array.CreateInstance allocation | counted |
| `csharp-memory_alloc-holdout-10` | holdout | constructor | Activator.CreateInstance allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `csharp-memory_alloc-holdout-11` | holdout | literal | primitive integer literal | left alone |
| `csharp-memory_alloc-holdout-12` | holdout | literal | string literal assignment | left alone |
| `csharp-memory_alloc-holdout-13` | holdout | cleanup | Marshal.FreeHGlobal release | left alone |
| `csharp-memory_alloc-holdout-14` | holdout | cleanup | ArrayPool.Return release | left alone |
| `csharp-memory_alloc-first-01` | first | new | new object construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `csharp-memory_alloc-first-02` | first | array | new byte array allocation | counted |
| `csharp-memory_alloc-first-03` | first | resize | Array.Resize manual array resize | counted |
| `csharp-memory_alloc-first-04` | first | capacity | EnsureCapacity manual list resize | counted |
| `csharp-memory_alloc-first-05` | first | pool | ArrayPool buffer rent allocation | counted |
| `csharp-memory_alloc-first-06` | first | unmanaged | Marshal.AllocHGlobal unmanaged allocation | counted |
| `csharp-memory_alloc-first-07` | first | native | NativeMemory.Alloc heap allocator call | counted |
| `csharp-memory_alloc-first-08` | first | realloc | NativeMemory.Realloc manual resize | counted |
| `csharp-memory_alloc-first-09` | first | gc | GC.AllocateUninitializedArray allocation | counted |
| `csharp-memory_alloc-first-10` | first | reflect | Activator.CreateInstance dynamic allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `csharp-memory_alloc-first-11` | first | scalar | stack primitive variable literal | left alone |
| `csharp-memory_alloc-first-12` | first | cleanup | Marshal.FreeHGlobal memory release | left alone |
| `csharp-memory_alloc-first-13` | first | cleanup | ArrayPool Return buffer release | left alone |
| `csharp-memory_alloc-first-14` | first | pointer | pointer declaration without allocation | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-memory_alloc-holdout-01` | holdout | allocator | make slice allocation | counted |
| `go-memory_alloc-holdout-02` | holdout | allocator | make map allocation | counted |
| `go-memory_alloc-holdout-03` | holdout | allocator | make channel allocation | counted |
| `go-memory_alloc-holdout-04` | holdout | allocator | new object allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `go-memory_alloc-holdout-05` | holdout | buffer | bytes.NewBuffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): a buffer that wraps existing bytes is not a sized request, so it is no memory_alloc site) |
| `go-memory_alloc-holdout-06` | holdout | resize | Builder.Grow manual resize | counted |
| `go-memory_alloc-holdout-07` | holdout | resize | slices.Grow manual resize | counted |
| `go-memory_alloc-holdout-08` | holdout | buffer | bufio.NewReaderSize buffer allocation | counted |
| `go-memory_alloc-holdout-09` | holdout | allocator | syscall.Mmap allocation | counted |
| `go-memory_alloc-holdout-10` | holdout | allocator | reflect.New allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `go-memory_alloc-holdout-11` | holdout | literal | stack integer literal | left alone |
| `go-memory_alloc-holdout-12` | holdout | pointer | pointer declaration without allocation | left alone |
| `go-memory_alloc-holdout-13` | holdout | literal | slice composite literal | left alone |
| `go-memory_alloc-holdout-14` | holdout | cleanup | syscall.Munmap release | left alone |
| `go-memory_alloc-first-01` | first | slice | make slice buffer allocation | counted |
| `go-memory_alloc-first-02` | first | map | make sized map allocation | counted |
| `go-memory_alloc-first-03` | first | chan | make buffered channel allocation | counted |
| `go-memory_alloc-first-04` | first | new | built-in new allocator call | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `go-memory_alloc-first-05` | first | buffer | bytes.NewBuffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): a buffer that wraps existing bytes is not a sized request, so it is no memory_alloc site) |
| `go-memory_alloc-first-06` | first | resize | bytes.Buffer Grow manual resize | counted |
| `go-memory_alloc-first-07` | first | grow | slices.Grow manual slice resize | counted |
| `go-memory_alloc-first-08` | first | reflect | reflect.New dynamic heap allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `go-memory_alloc-first-09` | first | mmap | syscall.Mmap memory region allocation | counted |
| `go-memory_alloc-first-10` | first | scalar | stack variable plain literal | left alone |
| `go-memory_alloc-first-11` | first | pointer | pointer declaration without allocation | left alone |
| `go-memory_alloc-first-12` | first | cleanup | syscall.Munmap memory release | left alone |
| `go-memory_alloc-first-13` | first | literal | plain slice literal | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-memory_alloc-holdout-01` | holdout | constructor | new object instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `java-memory_alloc-holdout-02` | holdout | array | new primitive array allocation | counted |
| `java-memory_alloc-holdout-03` | holdout | buffer | ByteBuffer.allocate heap buffer | counted |
| `java-memory_alloc-holdout-04` | holdout | allocator | ByteBuffer.allocateDirect off-heap buffer | counted |
| `java-memory_alloc-holdout-05` | holdout | resize | Arrays.copyOf resize | counted |
| `java-memory_alloc-holdout-06` | holdout | resize | ArrayList.ensureCapacity resize | counted |
| `java-memory_alloc-holdout-07` | holdout | allocator | reflective Array.newInstance | counted |
| `java-memory_alloc-holdout-08` | holdout | allocator | FFM Arena.allocate | counted |
| `java-memory_alloc-holdout-09` | holdout | allocator | Unsafe.allocateMemory | counted |
| `java-memory_alloc-holdout-10` | holdout | resize | Unsafe.reallocateMemory resize | counted |
| `java-memory_alloc-holdout-11` | holdout | literal | primitive integer literal | left alone |
| `java-memory_alloc-holdout-12` | holdout | literal | string literal assignment | left alone |
| `java-memory_alloc-holdout-13` | holdout | cleanup | Unsafe.freeMemory release | left alone |
| `java-memory_alloc-holdout-14` | holdout | cleanup | collection clear release | left alone |
| `java-memory_alloc-first-01` | first | new | new object construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `java-memory_alloc-first-02` | first | array | new primitive array allocation | counted |
| `java-memory_alloc-first-03` | first | buffer | ByteBuffer heap allocation | counted |
| `java-memory_alloc-first-04` | first | direct | ByteBuffer off-heap direct allocation | counted |
| `java-memory_alloc-first-05` | first | resize | Arrays.copyOf array resize | counted |
| `java-memory_alloc-first-06` | first | reflect | Array.newInstance reflective allocation | counted |
| `java-memory_alloc-first-07` | first | capacity | ensureCapacity manual buffer resize | counted |
| `java-memory_alloc-first-08` | first | arena | Arena off-heap segment allocation | counted |
| `java-memory_alloc-first-09` | first | unsafe | Unsafe raw off-heap allocation | counted |
| `java-memory_alloc-first-10` | first | netty | Netty Unpooled buffer allocation | missed |
| `java-memory_alloc-first-11` | first | scalar | stack primitive variable literal | left alone |
| `java-memory_alloc-first-12` | first | cleanup | Unsafe raw memory free | left alone |
| `java-memory_alloc-first-13` | first | cleanup | collection clear release call | left alone |
| `java-memory_alloc-first-14` | first | cleanup | garbage collection trigger | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-memory_alloc-holdout-01` | holdout | constructor | new class instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `javascript-memory_alloc-holdout-02` | holdout | buffer | ArrayBuffer allocation | counted |
| `javascript-memory_alloc-holdout-03` | holdout | buffer | TypedArray buffer allocation | counted |
| `javascript-memory_alloc-holdout-04` | holdout | buffer | SharedArrayBuffer allocation | counted |
| `javascript-memory_alloc-holdout-05` | holdout | allocator | WebAssembly.Memory allocation | counted |
| `javascript-memory_alloc-holdout-06` | holdout | resize | WebAssembly memory grow | counted |
| `javascript-memory_alloc-holdout-07` | holdout | allocator | Node Buffer.alloc | counted |
| `javascript-memory_alloc-holdout-08` | holdout | constructor | sized Array construction | counted |
| `javascript-memory_alloc-holdout-09` | holdout | allocator | Object.create allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `javascript-memory_alloc-holdout-10` | holdout | literal | plain object literal | left alone |
| `javascript-memory_alloc-holdout-11` | holdout | literal | plain array literal | left alone |
| `javascript-memory_alloc-holdout-12` | holdout | literal | primitive number literal | left alone |
| `javascript-memory_alloc-holdout-13` | holdout | cleanup | collection clear release | left alone |
| `javascript-memory_alloc-first-01` | first | new | new operator object construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `javascript-memory_alloc-first-02` | first | arraybuffer | ArrayBuffer allocation | counted |
| `javascript-memory_alloc-first-03` | first | sharedbuffer | SharedArrayBuffer allocation | counted |
| `javascript-memory_alloc-first-04` | first | typedarray | Uint8Array buffer allocation | counted |
| `javascript-memory_alloc-first-05` | first | array | sized Array construction | counted |
| `javascript-memory_alloc-first-06` | first | object | Object.create heap object construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `javascript-memory_alloc-first-07` | first | nodebuffer | Node Buffer.alloc allocation | counted |
| `javascript-memory_alloc-first-08` | first | wasm | WebAssembly.Memory linear allocation | counted |
| `javascript-memory_alloc-first-09` | first | resize | ArrayBuffer manual resize | counted |
| `javascript-memory_alloc-first-10` | first | objectliteral | plain object literal | left alone |
| `javascript-memory_alloc-first-11` | first | arrayliteral | plain array literal | left alone |
| `javascript-memory_alloc-first-12` | first | scalar | plain numeric literal | left alone |
| `javascript-memory_alloc-first-13` | first | cleanup | collection clear release call | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-memory_alloc-holdout-01` | holdout | array | ByteArray buffer construction | counted |
| `kotlin-memory_alloc-holdout-02` | holdout | collection | ArrayList sized construction | counted |
| `kotlin-memory_alloc-holdout-03` | holdout | buffer | StringBuilder sized construction | counted |
| `kotlin-memory_alloc-holdout-04` | holdout | nio | ByteBuffer heap allocation | counted |
| `kotlin-memory_alloc-holdout-05` | holdout | direct | ByteBuffer direct allocation | counted |
| `kotlin-memory_alloc-holdout-06` | holdout | reserve | ArrayList ensureCapacity resize | counted |
| `kotlin-memory_alloc-holdout-07` | holdout | resize | ByteArray copyOf resize | counted |
| `kotlin-memory_alloc-holdout-08` | holdout | native | nativeHeap allocArray call | counted |
| `kotlin-memory_alloc-holdout-09` | holdout | literal | plain scalar variable | left alone |
| `kotlin-memory_alloc-holdout-10` | holdout | literal | emptyList singleton | left alone |
| `kotlin-memory_alloc-holdout-11` | holdout | cleanup | nativeHeap free release | left alone |
| `kotlin-memory_alloc-holdout-12` | holdout | cleanup | buffer clear call | left alone |
| `kotlin-memory_alloc-first-01` | first | buffer | ByteArray buffer allocation | counted |
| `kotlin-memory_alloc-first-02` | first | array | sized Array construction | counted |
| `kotlin-memory_alloc-first-03` | first | buffer | ByteBuffer.allocate heap buffer | counted |
| `kotlin-memory_alloc-first-04` | first | direct | ByteBuffer.allocateDirect off-heap buffer | counted |
| `kotlin-memory_alloc-first-05` | first | collection | ArrayList capacity construction | counted |
| `kotlin-memory_alloc-first-06` | first | resize | ArrayList.ensureCapacity manual resize | counted |
| `kotlin-memory_alloc-first-07` | first | buffer | StringBuilder capacity construction | counted |
| `kotlin-memory_alloc-first-08` | first | resize | Array.copyOf manual resize | counted |
| `kotlin-memory_alloc-first-09` | first | native | Kotlin/Native nativeHeap.allocArray | counted |
| `kotlin-memory_alloc-first-10` | first | buffer | Netty Unpooled.buffer allocation | missed |
| `kotlin-memory_alloc-first-11` | first | literal | ordinary listOf collection literal | left alone |
| `kotlin-memory_alloc-first-12` | first | literal | ordinary mapOf collection literal | left alone |
| `kotlin-memory_alloc-first-13` | first | literal | plain primitive literal | left alone |
| `kotlin-memory_alloc-first-14` | first | cleanup | nativeHeap.free memory release | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-memory_alloc-holdout-01` | holdout | object | new object instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `php-memory_alloc-holdout-02` | holdout | buffer | SplFixedArray buffer construction | counted |
| `php-memory_alloc-holdout-03` | holdout | resize | SplFixedArray setSize resize | counted |
| `php-memory_alloc-holdout-04` | holdout | allocator | FFI::new native allocation | counted |
| `php-memory_alloc-holdout-05` | holdout | array | array_fill sized construction | counted |
| `php-memory_alloc-holdout-06` | holdout | resize | array_pad manual resize | counted |
| `php-memory_alloc-holdout-07` | holdout | buffer | imagecreatetruecolor buffer | missed |
| `php-memory_alloc-holdout-08` | holdout | shm | shmop_open shared memory | counted |
| `php-memory_alloc-holdout-09` | holdout | allocator | newInstanceWithoutConstructor | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `php-memory_alloc-holdout-10` | holdout | reserve | Ds Vector allocate capacity | counted |
| `php-memory_alloc-holdout-11` | holdout | literal | ordinary array literal | left alone |
| `php-memory_alloc-holdout-12` | holdout | literal | plain scalar variable | left alone |
| `php-memory_alloc-holdout-13` | holdout | cleanup | unset variable release | left alone |
| `php-memory_alloc-holdout-14` | holdout | cleanup | FFI::free release call | left alone |
| `php-memory_alloc-first-01` | first | new | new object instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `php-memory_alloc-first-02` | first | anon | anonymous class instantiation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `php-memory_alloc-first-03` | first | buffer | SplFixedArray fixed buffer allocation | counted |
| `php-memory_alloc-first-04` | first | resize | SplFixedArray::setSize manual resize | counted |
| `php-memory_alloc-first-05` | first | ffi | FFI::new native buffer allocation | counted |
| `php-memory_alloc-first-06` | first | reflection | ReflectionClass raw object allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `php-memory_alloc-first-07` | first | array | array_fill pre-sized array allocation | counted |
| `php-memory_alloc-first-08` | first | literal | ordinary array literal | left alone |
| `php-memory_alloc-first-09` | first | cleanup | unset variable release | left alone |
| `php-memory_alloc-first-10` | first | cleanup | FFI::free native memory release | left alone |
| `php-memory_alloc-first-11` | first | literal | plain scalar literal assignment | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-memory_alloc-holdout-01` | holdout | buffer | bytearray buffer allocation | counted |
| `python-memory_alloc-holdout-02` | holdout | buffer | typed array construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `python-memory_alloc-holdout-03` | holdout | buffer | BytesIO buffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): a buffer that wraps existing bytes is not a sized request, so it is no memory_alloc site) |
| `python-memory_alloc-holdout-04` | holdout | allocator | anonymous mmap allocation | counted |
| `python-memory_alloc-holdout-05` | holdout | allocator | ctypes string buffer allocation | counted |
| `python-memory_alloc-holdout-06` | holdout | resize | ctypes buffer resize | counted |
| `python-memory_alloc-holdout-07` | holdout | allocator | shared memory block allocation | counted |
| `python-memory_alloc-holdout-08` | holdout | constructor | object.__new__ allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `python-memory_alloc-holdout-09` | holdout | allocator | NumPy empty array allocation | missed |
| `python-memory_alloc-holdout-10` | holdout | literal | ordinary dict literal | left alone |
| `python-memory_alloc-holdout-11` | holdout | literal | plain integer literal | left alone |
| `python-memory_alloc-holdout-12` | holdout | cleanup | garbage collection release | left alone |
| `python-memory_alloc-holdout-13` | holdout | import | allocator import statement | left alone |
| `python-memory_alloc-first-01` | first | buffer | bytearray buffer allocation | counted |
| `python-memory_alloc-first-02` | first | buffer | typed array buffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `python-memory_alloc-first-03` | first | mmap | anonymous mmap allocation | counted |
| `python-memory_alloc-first-04` | first | ctypes | ctypes string buffer allocation | counted |
| `python-memory_alloc-first-05` | first | resize | ctypes manual buffer resize | counted |
| `python-memory_alloc-first-06` | first | stream | in-memory BytesIO buffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): a buffer that wraps existing bytes is not a sized request, so it is no memory_alloc site) |
| `python-memory_alloc-first-07` | first | shmem | shared memory block allocation | counted |
| `python-memory_alloc-first-08` | first | object | explicit object.__new__ allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `python-memory_alloc-first-09` | first | ndarray | NumPy uninitialized array allocation | missed |
| `python-memory_alloc-first-10` | first | literal | plain list literal | left alone |
| `python-memory_alloc-first-11` | first | scalar | plain integer literal assignment | left alone |
| `python-memory_alloc-first-12` | first | cleanup | garbage collector release call | left alone |
| `python-memory_alloc-first-13` | first | cleanup | buffer clear release call | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-memory_alloc-holdout-01` | holdout | object | Class.new object construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-holdout-02` | holdout | array | Array.new sized construction | counted |
| `ruby-memory_alloc-holdout-03` | holdout | buffer | String.new capacity preallocation | counted |
| `ruby-memory_alloc-holdout-04` | holdout | object | Hash.new explicit construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-holdout-05` | holdout | allocator | Class.allocate heap allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-holdout-06` | holdout | buffer | IO::Buffer.new buffer allocation | counted |
| `ruby-memory_alloc-holdout-07` | holdout | resize | IO::Buffer resize call | counted |
| `ruby-memory_alloc-holdout-08` | holdout | buffer | StringIO.new buffer construction | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-holdout-09` | holdout | allocator | Fiddle::Pointer.malloc call | counted |
| `ruby-memory_alloc-holdout-10` | holdout | allocator | FFI::MemoryPointer.new allocation | counted |
| `ruby-memory_alloc-holdout-11` | holdout | literal | ordinary array literal | left alone |
| `ruby-memory_alloc-holdout-12` | holdout | literal | ordinary hash literal | left alone |
| `ruby-memory_alloc-holdout-13` | holdout | literal | plain scalar literal | left alone |
| `ruby-memory_alloc-holdout-14` | holdout | cleanup | Fiddle.free release call | left alone |
| `ruby-memory_alloc-first-01` | first | object | explicit object construction via new | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-first-02` | first | array | Array.new sized allocation | counted |
| `ruby-memory_alloc-first-03` | first | buffer | String.new pre-allocated capacity | counted |
| `ruby-memory_alloc-first-04` | first | iobuffer | IO::Buffer.new memory allocation | counted |
| `ruby-memory_alloc-first-05` | first | resize | IO::Buffer#resize manual resize | counted |
| `ruby-memory_alloc-first-06` | first | allocate | Class#allocate raw object allocation | left alone (ruled: owner ruling 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request is a memory_alloc site; plain object construction and unsized raw-object allocation are not) |
| `ruby-memory_alloc-first-07` | first | malloc | Fiddle::Pointer.malloc heap allocation | counted |
| `ruby-memory_alloc-first-08` | first | ffi | FFI::MemoryPointer heap buffer allocation | counted |
| `ruby-memory_alloc-first-09` | first | literal | ordinary array literal | left alone |
| `ruby-memory_alloc-first-10` | first | literal | ordinary hash literal | left alone |
| `ruby-memory_alloc-first-11` | first | cleanup | IO::Buffer#free memory release | left alone |
| `ruby-memory_alloc-first-12` | first | literal | plain string literal | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-memory_alloc-holdout-01` | holdout | allocator | Box::new heap allocation | counted |
| `rust-memory_alloc-holdout-02` | holdout | allocator | Arc::new atomic heap allocation | counted |
| `rust-memory_alloc-holdout-03` | holdout | allocator | Rc::new ref-counted allocation | counted |
| `rust-memory_alloc-holdout-04` | holdout | buffer | Vec::with_capacity allocation | counted |
| `rust-memory_alloc-holdout-05` | holdout | buffer | vec! macro buffer allocation | counted |
| `rust-memory_alloc-holdout-06` | holdout | buffer | HashMap::with_capacity allocation | counted |
| `rust-memory_alloc-holdout-07` | holdout | resize | Vec::reserve manual resize | counted |
| `rust-memory_alloc-holdout-08` | holdout | resize | Vec::resize manual resize | counted |
| `rust-memory_alloc-holdout-09` | holdout | allocator | std::alloc::alloc raw allocation | counted |
| `rust-memory_alloc-holdout-10` | holdout | resize | std::alloc::realloc resize | counted |
| `rust-memory_alloc-holdout-11` | holdout | literal | stack array literal | left alone |
| `rust-memory_alloc-holdout-12` | holdout | literal | stack scalar literal | left alone |
| `rust-memory_alloc-holdout-13` | holdout | cleanup | std::alloc::dealloc release | left alone |
| `rust-memory_alloc-holdout-14` | holdout | pointer | null pointer declaration without allocation | left alone |
| `rust-memory_alloc-first-01` | first | box | Box::new heap allocation | counted |
| `rust-memory_alloc-first-02` | first | vec | Vec::with_capacity heap allocation | counted |
| `rust-memory_alloc-first-03` | first | macro | vec! macro heap buffer allocation | counted |
| `rust-memory_alloc-first-04` | first | string | String::with_capacity heap allocation | counted |
| `rust-memory_alloc-first-05` | first | arc | Arc::new shared heap allocation | counted |
| `rust-memory_alloc-first-06` | first | map | HashMap::with_capacity allocation | counted |
| `rust-memory_alloc-first-07` | first | reserve | Vec reserve manual capacity growth | counted |
| `rust-memory_alloc-first-08` | first | resize | Vec manual resize | counted |
| `rust-memory_alloc-first-09` | first | allocator | std::alloc::alloc global allocator call | counted |
| `rust-memory_alloc-first-10` | first | realloc | std::alloc::realloc manual reallocation | counted |
| `rust-memory_alloc-first-11` | first | stack | stack fixed array literal | left alone |
| `rust-memory_alloc-first-12` | first | cleanup | std::alloc::dealloc memory free | left alone |
| `rust-memory_alloc-first-13` | first | cleanup | explicit drop memory release | left alone |
| `rust-memory_alloc-first-14` | first | pointer | raw pointer declaration without allocation | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-memory_alloc-holdout-01` | holdout | allocator | UnsafeMutablePointer allocate | counted |
| `swift-memory_alloc-holdout-02` | holdout | aligned | UnsafeMutableRawPointer allocate | counted |
| `swift-memory_alloc-holdout-03` | holdout | buffer | UnsafeMutableBufferPointer allocate | counted |
| `swift-memory_alloc-holdout-04` | holdout | reserve | Array reserveCapacity call | counted |
| `swift-memory_alloc-holdout-05` | holdout | buffer | Data capacity buffer construction | counted |
| `swift-memory_alloc-holdout-06` | holdout | array | Array repeating count allocation | counted |
| `swift-memory_alloc-holdout-07` | holdout | contiguous | ContiguousArray sized buffer | counted |
| `swift-memory_alloc-holdout-08` | holdout | allocator | C stdlib malloc call | counted |
| `swift-memory_alloc-holdout-09` | holdout | resize | C stdlib realloc call | counted |
| `swift-memory_alloc-holdout-10` | holdout | literal | ordinary array literal | left alone |
| `swift-memory_alloc-holdout-11` | holdout | literal | ordinary dictionary literal | left alone |
| `swift-memory_alloc-holdout-12` | holdout | cleanup | pointer deallocate release | left alone |
| `swift-memory_alloc-holdout-13` | holdout | cleanup | C stdlib free release | left alone |
| `swift-memory_alloc-first-01` | first | unsafe | UnsafeMutablePointer.allocate heap allocation | counted |
| `swift-memory_alloc-first-02` | first | raw | UnsafeMutableRawPointer.allocate aligned allocation | counted |
| `swift-memory_alloc-first-03` | first | buffer | UnsafeMutableBufferPointer.allocate buffer | counted |
| `swift-memory_alloc-first-04` | first | managed | ManagedBuffer.create tail-allocated buffer | counted |
| `swift-memory_alloc-first-05` | first | reserve | Array.reserveCapacity manual reservation | counted |
| `swift-memory_alloc-first-06` | first | data | Data capacity buffer construction | counted |
| `swift-memory_alloc-first-07` | first | array | Array repeating sized construction | counted |
| `swift-memory_alloc-first-08` | first | malloc | malloc C heap allocation | counted |
| `swift-memory_alloc-first-09` | first | resize | realloc buffer resize | counted |
| `swift-memory_alloc-first-10` | first | cleanup | deallocate memory release | left alone |
| `swift-memory_alloc-first-11` | first | cleanup | free memory release | left alone |
| `swift-memory_alloc-first-12` | first | literal | ordinary array literal | left alone |
| `swift-memory_alloc-first-13` | first | pointer | pointer declaration without allocation | left alone |


224 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/memory_alloc.json`.
