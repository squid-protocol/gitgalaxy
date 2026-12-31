<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `reflection_metaprogramming`

Child issue #12192 (epic #12170). Contract status `declared`; doc `docs/unplanted_family_contracts.md`.

> A site that inspects or alters a program's own structure at run time -- a reflection or introspection call, a dynamic attribute or member lookup or assignment, or a macro, quote or code-generation form -- in its own call or keyword form

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 98/110 (89%) | 43/110 (39%) | #12178 |
| 2026-12-29 | hidden | gemini-4-neon-high | 231/297 (77%) | 108/297 (36%) | 12484 |
| 2026-12-29 | hidden | gemini-helium-medium | 23/30 (76%) | 5/30 (16%) | 12524 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 8/9 | 1/4 | 13 | 13 | 18 | 8 | 2 |
| acs | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 5/5 | 2/4 | 12 | 9 | 13 | 8 | 3 |
| agc_assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 7/7 | 0/4 | 14 | 11 | 17 | 8 | 0 |
| assembly | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 4/4 | 0/4 | 11 | 8 | 9 | 10 | 0 |
| cobol | 2 | V4~ | 4/4 | 0/4 | 24 | 20 | 20 | 24 | 5 |
| cpp | 1 | V4~ | 3/6 | 0/4 | 12 | 10 | 13 | 9 | 2 |
| crystal | 3 | V4~ | 4/5 | 0/4 | 13 | 9 | 14 | 8 | 1 |
| csharp | 1 | V4~ | 8/10 | 0/4 | 14 | 14 | 19 | 9 | 1 |
| css | 3 | V0 | - | - | 4 | 4 | 0 | 8 | 0 |
| dart | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| db2_sql | 2 | V4~ | 5/6 | 0/4 | 23 | 20 | 27 | 16 | 7 |
| dockerfile | 3 | V0 | - | - | 4 | 4 | 0 | 8 | 0 |
| elixir | 3 | V4~ | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 5 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 3 |
| fortran | 3 | V0 | - | - | 4 | 4 | 0 | 8 | 2 |
| fsharp | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| go | 1 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| groovy | 3 | V4~ | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| haskell | 3 | V4~ | 6/9 | 0/4 | 14 | 13 | 19 | 8 | 3 |
| hcl | 3 | V3~ | - | - | 5 | 4 | 1 | 8 | 3 |
| hlasm | 2 | V4~ | 2/2 | 0/4 | 23 | 17 | 25 | 15 | 13 |
| html | 3 | V4~ | 4/7 | 0/4 | 11 | 11 | 14 | 8 | 6 |
| java | 1 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| javascript | 1 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| julia | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| kotlin | 1 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| livecode | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| lua | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 4 |
| m4 | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 3 |
| matlab | 3 | V4~ | 5/9 | 0/3 | 14 | 12 | 19 | 7 | 7 |
| nim | 3 | V4~ | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| objective-c | 3 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| ocaml | 3 | V4~ | 7/8 | 1/4 | 11 | 12 | 15 | 8 | 2 |
| perl | 3 | V4~ | 9/10 | 0/3 | 13 | 13 | 19 | 7 | 1 |
| php | 1 | V4~ | 9/10 | 1/4 | 14 | 14 | 20 | 8 | 0 |
| pli | 2 | V4~ | 5/8 | 0/4 | 24 | 23 | 31 | 16 | 9 |
| postgresql | 3 | V4~ | 5/6 | 0/4 | 12 | 10 | 14 | 8 | 4 |
| powershell | 3 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 2 |
| python | 1 | V4~ | 9/10 | 0/4 | 14 | 14 | 18 | 10 | 0 |
| r | 3 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| rexx | 2 | V4~ | 7/10 | 0/4 | 27 | 27 | 38 | 16 | 13 |
| ruby | 1 | V4~ | 8/10 | 0/4 | 14 | 14 | 16 | 12 | 0 |
| rust | 1 | V4~ | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| scala | 3 | V4~ | 10/10 | 1/4 | 14 | 14 | 20 | 8 | 1 |
| scheme | 3 | V4~ | 8/10 | 0/3 | 14 | 13 | 20 | 7 | 3 |
| shell | 3 | V4~ | 7/8 | 1/4 | 12 | 12 | 16 | 8 | 3 |
| solidity | 3 | V4~ | 5/6 | 0/4 | 12 | 10 | 14 | 8 | 1 |
| sqlite | 3 | V4~ | 3/3 | 0/3 | 12 | 6 | 11 | 7 | 0 |
| swift | 1 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| tcl | 3 | V4~ | 6/10 | 0/2 | 14 | 12 | 20 | 6 | 8 |
| typescript | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| yacc | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V3~ | - | - | 6 | 3 | 2 | 7 | 0 |
| zig | 3 | V4~ | 8/9 | 1/3 | 13 | 12 | 18 | 7 | 3 |
| zscript | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cobol | cpp | csharp | db2_sql | go | hlasm | java | javascript | kotlin | php | pli | python | rexx | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| address | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . |
| alter | . | . | . | . | . | . | 1 | . | . | . | . | . | . | 1 | . | . | . |
| assign | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| assignment | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| call | . | 1 | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . |
| catalog | . | . | . | . | 8 | . | . | . | . | . | . | . | . | . | . | . | . |
| constant | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| control | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| descriptor | . | . | . | . | 3 | . | . | . | . | . | . | . | . | . | . | . | . |
| dynamic_call | . | . | 2 | 4 | . | 3 | . | 4 | 4 | 4 | 5 | . | . | . | 3 | . | 2 |
| dynamic_define | . | . | . | 2 | . | 6 | . | 5 | 6 | 2 | 1 | . | 5 | . | 6 | . | 2 |
| dynamic_lookup | 4 | . | 5 | 8 | . | 6 | . | 7 | 5 | 8 | 5 | . | 7 | . | 9 | 2 | 9 |
| eval | . | . | . | . | 4 | . | . | . | . | . | . | . | . | 2 | . | . | . |
| introspect | 12 | . | 12 | 12 | . | 11 | . | 9 | 10 | 12 | 15 | . | 14 | . | 10 | 10 | 13 |
| introspection | . | 10 | . | . | 4 | . | 4 | . | . | . | . | 13 | . | 11 | . | . | . |
| length | . | 1 | . | . | 1 | . | 1 | . | . | . | . | 1 | . | 1 | . | . | . |
| loading | . | 1 | . | . | . | . | 2 | . | . | . | . | 2 | . | . | . | . | . |
| lookup | . | . | . | . | . | . | . | . | . | . | . | 1 | . | 2 | . | . | . |
| macro | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . |
| macro_codegen | 3 | . | 2 | 2 | . | . | . | 1 | . | 1 | 1 | . | 1 | . | . | 14 | 2 |
| modification | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . |
| mutation | . | . | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . |
| other | . | . | 1 | . | . | 2 | . | 2 | 3 | 1 | 1 | . | 1 | . | . | 1 | . |
| pointer | . | 1 | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . |
| preprocessor | . | 1 | . | . | . | . | 3 | . | . | . | . | 2 | . | . | . | . | . |
| query | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . | . |
| scope | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| size | . | 1 | . | . | 1 | . | . | . | . | . | . | 1 | . | 1 | . | . | . |
| trace | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| typecheck | . | . | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-reflection_metaprogramming-first-01` | first | macro_codegen | #define token-pasting macro | left alone (ruled: #12170, 2026-12-26: `macros`') |
| `c-reflection_metaprogramming-first-02` | first | dynamic_lookup | dlsym runtime symbol lookup | counted |
| `c-reflection_metaprogramming-first-03` | first | macro_codegen | _Generic type-generic selection | left alone (ruled: #12170, 2026-12-26: a compile-time feature) |
| `c-reflection_metaprogramming-first-04` | first | introspect | dladdr address symbol introspection | counted |
| `c-reflection_metaprogramming-first-05` | first | introspect | backtrace_symbols stack introspection | counted |
| `c-reflection_metaprogramming-first-06` | first | dynamic_lookup | g_object_set dynamic property write | counted |
| `c-reflection_metaprogramming-first-07` | first | introspect | g_type_name runtime type query | counted |
| `c-reflection_metaprogramming-first-08` | first | introspect | sizeof compile-time size query | left alone |
| `c-reflection_metaprogramming-first-09` | first | introspect | ordinary pointer type cast | left alone |
| `c-reflection_metaprogramming-first-10` | first | introspect | Dl_info library type declaration | left alone |
| `c-reflection_metaprogramming-first-11` | first | dynamic_lookup | hash table dictionary lookup | left alone |
| `c-reflection_metaprogramming-holdout-01` | holdout | introspect | dladdr symbol introspection | counted |
| `c-reflection_metaprogramming-holdout-02` | holdout | introspect | backtrace_symbols introspection | counted |
| `c-reflection_metaprogramming-holdout-03` | holdout | introspect | g_object_class_list_properties | counted |
| `c-reflection_metaprogramming-holdout-04` | holdout | dynamic_lookup | g_object_set_property | counted |
| `c-reflection_metaprogramming-holdout-05` | holdout | macro_codegen | preprocessor #define macro | left alone |
| `c-reflection_metaprogramming-holdout-06` | holdout | introspect | _Generic compile-time dispatch | left alone |
| `c-reflection_metaprogramming-holdout-07` | holdout | introspect | sizeof compile-time query | left alone |
| `c-reflection_metaprogramming-holdout-08` | holdout | introspect | offsetof compile-time query | left alone |

### cobol

| case | set | group | form | status |
|---|---|---|---|---|
| `cobol-reflection_metaprogramming-first-01` | first | introspection | MODULE-CALLER-ID intrinsic | counted |
| `cobol-reflection_metaprogramming-first-02` | first | introspection | MODULE-ID intrinsic | counted |
| `cobol-reflection_metaprogramming-first-03` | first | introspection | MODULE-SOURCE intrinsic | counted |
| `cobol-reflection_metaprogramming-first-04` | first | introspection | MODULE-PATH intrinsic | counted |
| `cobol-reflection_metaprogramming-first-05` | first | introspection | CEETBCK stack traceback | counted |
| `cobol-reflection_metaprogramming-first-06` | first | introspection | CEE3DMP runtime dump | missed |
| `cobol-reflection_metaprogramming-first-07` | first | constant | WHEN-COMPILED compile-time constant | left alone |
| `cobol-reflection_metaprogramming-first-08` | first | length | LENGTH OF attribute | left alone |
| `cobol-reflection_metaprogramming-first-09` | first | call | Dynamic CALL statement | left alone |
| `cobol-reflection_metaprogramming-first-10` | first | pointer | ADDRESS OF reference | left alone |
| `cobol-reflection_metaprogramming-holdout-01` | holdout | introspection | FUNCTION MODULE-ID | counted |
| `cobol-reflection_metaprogramming-holdout-02` | holdout | introspection | FUNCTION MODULE-CALLER-ID | counted |
| `cobol-reflection_metaprogramming-holdout-03` | holdout | introspection | FUNCTION MODULE-SOURCE | counted |
| `cobol-reflection_metaprogramming-holdout-04` | holdout | introspection | FUNCTION MODULE-PATH | counted |
| `cobol-reflection_metaprogramming-holdout-05` | holdout | preprocessor | COPY REPLACING | left alone |
| `cobol-reflection_metaprogramming-holdout-06` | holdout | control | ALTER statement | left alone |
| `cobol-reflection_metaprogramming-holdout-07` | holdout | loading | CANCEL statement | left alone |
| `cobol-reflection_metaprogramming-holdout-08` | holdout | size | FUNCTION LENGTH | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-reflection_metaprogramming-first-01` | first | introspect | typeid runtime type query | counted |
| `cpp-reflection_metaprogramming-first-02` | first | macro_codegen | #define token-pasting macro | left alone (ruled: #12170, 2026-12-26: `macros`') |
| `cpp-reflection_metaprogramming-first-03` | first | dynamic_lookup | dlsym runtime symbol lookup | counted |
| `cpp-reflection_metaprogramming-first-04` | first | dynamic_call | QMetaObject::invokeMethod dynamic call | counted |
| `cpp-reflection_metaprogramming-first-05` | first | dynamic_lookup | QObject::property dynamic lookup | counted |
| `cpp-reflection_metaprogramming-first-06` | first | introspect | dladdr address symbol introspection | counted |
| `cpp-reflection_metaprogramming-first-07` | first | introspect | abi::__cxa_demangle type demangling | counted |
| `cpp-reflection_metaprogramming-first-08` | first | introspect | std::any::type runtime type query | missed |
| `cpp-reflection_metaprogramming-first-09` | first | introspect | sizeof compile-time size query | left alone |
| `cpp-reflection_metaprogramming-first-10` | first | introspect | dynamic_cast type conversion | left alone |
| `cpp-reflection_metaprogramming-first-11` | first | dynamic_lookup | std::unordered_map key lookup | left alone |
| `cpp-reflection_metaprogramming-first-12` | first | other | attribute on local declaration | left alone |
| `cpp-reflection_metaprogramming-holdout-01` | holdout | introspect | typeid RTTI query | counted |
| `cpp-reflection_metaprogramming-holdout-02` | holdout | introspect | abi::__cxa_demangle call | counted |
| `cpp-reflection_metaprogramming-holdout-03` | holdout | introspect | std::any::type query | missed |
| `cpp-reflection_metaprogramming-holdout-04` | holdout | introspect | std::stacktrace::current call | counted |
| `cpp-reflection_metaprogramming-holdout-05` | holdout | dynamic_call | QMetaObject::invokeMethod call | counted |
| `cpp-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | QObject::setProperty call | counted |
| `cpp-reflection_metaprogramming-holdout-07` | holdout | introspect | decltype compile-time query | left alone |
| `cpp-reflection_metaprogramming-holdout-08` | holdout | macro_codegen | constexpr constant evaluation | left alone |
| `cpp-reflection_metaprogramming-holdout-09` | holdout | introspect | dynamic_cast type check | left alone |
| `cpp-reflection_metaprogramming-holdout-10` | holdout | dynamic_lookup | unordered_map lookup | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-reflection_metaprogramming-first-01` | first | introspect | Object.GetType runtime type inspection | counted |
| `csharp-reflection_metaprogramming-first-02` | first | dynamic_lookup | Type.GetProperty property metadata lookup | counted |
| `csharp-reflection_metaprogramming-first-03` | first | dynamic_lookup | Type.GetMethod method metadata lookup | counted |
| `csharp-reflection_metaprogramming-first-04` | first | dynamic_call | MethodBase.Invoke dynamic method call | counted |
| `csharp-reflection_metaprogramming-first-05` | first | dynamic_call | Activator.CreateInstance dynamic instantiation | counted |
| `csharp-reflection_metaprogramming-first-06` | first | dynamic_define | PropertyInfo.SetValue dynamic property write | counted |
| `csharp-reflection_metaprogramming-first-07` | first | introspect | MemberInfo.GetCustomAttributes attribute query | counted |
| `csharp-reflection_metaprogramming-first-08` | first | dynamic_lookup | dynamic keyword DLR member dispatch | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `csharp-reflection_metaprogramming-first-09` | first | macro_codegen | Expression.Lambda expression tree construction | counted |
| `csharp-reflection_metaprogramming-first-10` | first | macro_codegen | TypeBuilder.DefineMethod Reflection.Emit codegen | counted |
| `csharp-reflection_metaprogramming-first-11` | first | introspect | ordinary is type check | left alone |
| `csharp-reflection_metaprogramming-first-12` | first | introspect | compile-time sizeof query | left alone |
| `csharp-reflection_metaprogramming-first-13` | first | dynamic_lookup | Dictionary.TryGetValue lookup | left alone |
| `csharp-reflection_metaprogramming-first-14` | first | introspect | reflection type name declaration | left alone |
| `csharp-reflection_metaprogramming-holdout-01` | holdout | introspect | typeof operator type metadata | missed |
| `csharp-reflection_metaprogramming-holdout-02` | holdout | introspect | Object.GetType runtime type query | counted |
| `csharp-reflection_metaprogramming-holdout-03` | holdout | introspect | Type.GetType dynamic type resolution | counted |
| `csharp-reflection_metaprogramming-holdout-04` | holdout | dynamic_lookup | Type.GetProperty member lookup | counted |
| `csharp-reflection_metaprogramming-holdout-05` | holdout | dynamic_lookup | Type.GetMethod member lookup | counted |
| `csharp-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | PropertyInfo.SetValue dynamic assignment | counted |
| `csharp-reflection_metaprogramming-holdout-07` | holdout | dynamic_call | MethodInfo.Invoke reflective call | counted |
| `csharp-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | Activator.CreateInstance dynamic instantiation | counted |
| `csharp-reflection_metaprogramming-holdout-09` | holdout | introspect | MemberInfo.GetCustomAttributes query | counted |
| `csharp-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | DynamicMethod runtime IL generation | counted |
| `csharp-reflection_metaprogramming-holdout-11` | holdout | introspect | is pattern type check | left alone |
| `csharp-reflection_metaprogramming-holdout-12` | holdout | introspect | as safe cast | left alone |
| `csharp-reflection_metaprogramming-holdout-13` | holdout | introspect | compile-time sizeof query | left alone |
| `csharp-reflection_metaprogramming-holdout-14` | holdout | dynamic_lookup | Dictionary key lookup | left alone |

### db2_sql

| case | set | group | form | status |
|---|---|---|---|---|
| `db2_sql-reflection_metaprogramming-first-01` | first | catalog | SYSCAT.TABLES metadata query | counted |
| `db2_sql-reflection_metaprogramming-first-02` | first | catalog | SYSCAT.COLUMNS metadata query | counted |
| `db2_sql-reflection_metaprogramming-first-03` | first | catalog | SYSCAT.ROUTINES metadata query | counted |
| `db2_sql-reflection_metaprogramming-first-04` | first | catalog | SYSIBM.SYSPACKAGE metadata query | counted |
| `db2_sql-reflection_metaprogramming-first-05` | first | catalog | SYSCAT.TABDEP dependency query | counted |
| `db2_sql-reflection_metaprogramming-first-06` | first | descriptor | DESCRIBE OUTPUT descriptor | counted |
| `db2_sql-reflection_metaprogramming-first-07` | first | descriptor | GET DESCRIPTOR metadata read | counted |
| `db2_sql-reflection_metaprogramming-first-08` | first | descriptor | SET DESCRIPTOR metadata write | counted |
| `db2_sql-reflection_metaprogramming-first-09` | first | introspection | GET DIAGNOSTICS runtime info | counted |
| `db2_sql-reflection_metaprogramming-first-10` | first | eval | EXECUTE IMMEDIATE dynamic SQL | left alone |
| `db2_sql-reflection_metaprogramming-first-11` | first | eval | PREPARE dynamic SQL | left alone |
| `db2_sql-reflection_metaprogramming-first-12` | first | query | SELECT from application table | left alone |
| `db2_sql-reflection_metaprogramming-first-13` | first | length | LENGTH column function | left alone |
| `db2_sql-reflection_metaprogramming-holdout-01` | holdout | introspection | GET DIAGNOSTICS condition | counted |
| `db2_sql-reflection_metaprogramming-holdout-02` | holdout | introspection | DESCRIBE TABLE | counted |
| `db2_sql-reflection_metaprogramming-holdout-03` | holdout | catalog | SYSCAT.COLUMNS query | counted |
| `db2_sql-reflection_metaprogramming-holdout-04` | holdout | catalog | SYSCAT.ROUTINES query | counted |
| `db2_sql-reflection_metaprogramming-holdout-05` | holdout | catalog | SYSIBM.SYSTABLES query | counted |
| `db2_sql-reflection_metaprogramming-holdout-06` | holdout | introspection | ADMIN_GET_TAB_INFO function | missed |
| `db2_sql-reflection_metaprogramming-holdout-07` | holdout | eval | PREPARE statement | left alone |
| `db2_sql-reflection_metaprogramming-holdout-08` | holdout | eval | EXECUTE IMMEDIATE | left alone |
| `db2_sql-reflection_metaprogramming-holdout-09` | holdout | query | application table query | left alone |
| `db2_sql-reflection_metaprogramming-holdout-10` | holdout | size | LENGTH function | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-reflection_metaprogramming-first-01` | first | introspect | reflect.TypeOf runtime type inspection | counted |
| `go-reflection_metaprogramming-first-02` | first | introspect | reflect.ValueOf runtime value wrapper | counted |
| `go-reflection_metaprogramming-first-03` | first | dynamic_lookup | reflect.Value.FieldByName field lookup | counted |
| `go-reflection_metaprogramming-first-04` | first | dynamic_lookup | reflect.Value.MethodByName method lookup | counted |
| `go-reflection_metaprogramming-first-05` | first | dynamic_call | reflect.Value.Call dynamic invocation | counted |
| `go-reflection_metaprogramming-first-06` | first | dynamic_define | reflect.New dynamic allocation | counted |
| `go-reflection_metaprogramming-first-07` | first | dynamic_define | reflect.Value.Set dynamic assignment | counted |
| `go-reflection_metaprogramming-first-08` | first | other | reflect.Select dynamic channel select | counted |
| `go-reflection_metaprogramming-first-09` | first | dynamic_define | reflect.StructOf dynamic struct synthesis | counted |
| `go-reflection_metaprogramming-first-10` | first | dynamic_define | reflect.MakeFunc dynamic function synthesis | counted |
| `go-reflection_metaprogramming-first-11` | first | introspect | ordinary type assertion | left alone |
| `go-reflection_metaprogramming-first-12` | first | dynamic_lookup | map key lookup | left alone |
| `go-reflection_metaprogramming-first-13` | first | introspect | reflection type name declaration | left alone |
| `go-reflection_metaprogramming-first-14` | first | introspect | ordinary type switch | left alone |
| `go-reflection_metaprogramming-holdout-01` | holdout | introspect | reflect.TypeOf runtime type query | counted |
| `go-reflection_metaprogramming-holdout-02` | holdout | introspect | reflect.ValueOf value wrapper | counted |
| `go-reflection_metaprogramming-holdout-03` | holdout | introspect | reflect.Type.NumField field count | counted |
| `go-reflection_metaprogramming-holdout-04` | holdout | introspect | reflect.Type.Implements interface check | counted |
| `go-reflection_metaprogramming-holdout-05` | holdout | dynamic_lookup | reflect.Value.FieldByName lookup | counted |
| `go-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | reflect.Value.MethodByName lookup | counted |
| `go-reflection_metaprogramming-holdout-07` | holdout | dynamic_call | reflect.Value.Call dynamic call | counted |
| `go-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | reflect.New dynamic allocation | counted |
| `go-reflection_metaprogramming-holdout-09` | holdout | dynamic_define | reflect.MakeFunc function synthesis | counted |
| `go-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | reflect.StructOf dynamic struct definition | counted |
| `go-reflection_metaprogramming-holdout-11` | holdout | introspect | compile-time unsafe.Sizeof query | left alone |
| `go-reflection_metaprogramming-holdout-12` | holdout | introspect | interface type assertion | left alone |
| `go-reflection_metaprogramming-holdout-13` | holdout | dynamic_lookup | map key lookup | left alone |
| `go-reflection_metaprogramming-holdout-14` | holdout | other | reflection type declaration | left alone |

### hlasm

| case | set | group | form | status |
|---|---|---|---|---|
| `hlasm-reflection_metaprogramming-first-01` | first | modification | EX execute modified instruction | counted |
| `hlasm-reflection_metaprogramming-first-02` | first | modification | EXRL execute relative long | counted |
| `hlasm-reflection_metaprogramming-first-03` | first | introspection | CSVQUERY module introspection | counted |
| `hlasm-reflection_metaprogramming-first-04` | first | introspection | SNAPX runtime state dump | missed |
| `hlasm-reflection_metaprogramming-first-05` | first | introspection | CEETBCK stack traceback | counted |
| `hlasm-reflection_metaprogramming-first-06` | first | macro | MACRO definition block | left alone |
| `hlasm-reflection_metaprogramming-first-07` | first | macro | OPSYN opcode synonym | left alone |
| `hlasm-reflection_metaprogramming-first-08` | first | loading | LOAD dynamic module load | left alone |
| `hlasm-reflection_metaprogramming-first-09` | first | length | Length attribute reference | left alone |
| `hlasm-reflection_metaprogramming-holdout-01` | holdout | introspection | CSVQUERY module query | counted |
| `hlasm-reflection_metaprogramming-holdout-02` | holdout | alter | IDENTIFY entry alias | counted |
| `hlasm-reflection_metaprogramming-holdout-03` | holdout | preprocessor | AIF conditional assembly | left alone |
| `hlasm-reflection_metaprogramming-holdout-04` | holdout | preprocessor | OPSYN mnemonic alias | left alone |
| `hlasm-reflection_metaprogramming-holdout-05` | holdout | preprocessor | COPY member include | left alone |
| `hlasm-reflection_metaprogramming-holdout-06` | holdout | loading | LOAD dynamic module | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-reflection_metaprogramming-first-01` | first | introspect | Object.getClass runtime class inspection | counted |
| `java-reflection_metaprogramming-first-02` | first | dynamic_lookup | Class.getDeclaredMethod method lookup | counted |
| `java-reflection_metaprogramming-first-03` | first | dynamic_call | Method.invoke dynamic method call | counted |
| `java-reflection_metaprogramming-first-04` | first | dynamic_lookup | Class.getDeclaredField field lookup | counted |
| `java-reflection_metaprogramming-first-05` | first | dynamic_define | AccessibleObject.setAccessible access override | counted |
| `java-reflection_metaprogramming-first-06` | first | dynamic_define | Field.set dynamic field assignment | counted |
| `java-reflection_metaprogramming-first-07` | first | dynamic_call | Constructor.newInstance dynamic instantiation | counted |
| `java-reflection_metaprogramming-first-08` | first | introspect | Class.getDeclaredAnnotations annotation inspection | counted |
| `java-reflection_metaprogramming-first-09` | first | other | Proxy.newProxyInstance dynamic proxy | counted |
| `java-reflection_metaprogramming-first-10` | first | dynamic_define | Array.newInstance dynamic array creation | counted |
| `java-reflection_metaprogramming-first-11` | first | introspect | instanceof ordinary type check | left alone |
| `java-reflection_metaprogramming-first-12` | first | dynamic_lookup | Map.get dictionary lookup | left alone |
| `java-reflection_metaprogramming-first-13` | first | macro_codegen | ordinary annotation on declaration | left alone |
| `java-reflection_metaprogramming-first-14` | first | introspect | reflection type name declaration | left alone |
| `java-reflection_metaprogramming-holdout-01` | holdout | introspect | Class.forName dynamic class lookup | counted |
| `java-reflection_metaprogramming-holdout-02` | holdout | introspect | Object.getClass runtime type query | counted |
| `java-reflection_metaprogramming-holdout-03` | holdout | introspect | Class.getDeclaredFields field introspection | counted |
| `java-reflection_metaprogramming-holdout-04` | holdout | introspect | Class.getDeclaredAnnotations metadata query | counted |
| `java-reflection_metaprogramming-holdout-05` | holdout | dynamic_lookup | Class.getDeclaredMethod lookup | counted |
| `java-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | AccessibleObject.setAccessible access override | counted |
| `java-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | MethodHandles.lookup handle lookup | counted |
| `java-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | Method.invoke reflective call | counted |
| `java-reflection_metaprogramming-holdout-09` | holdout | dynamic_call | Constructor.newInstance dynamic instantiation | counted |
| `java-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | Proxy.newProxyInstance dynamic proxy | counted |
| `java-reflection_metaprogramming-holdout-11` | holdout | introspect | instanceof type check | left alone |
| `java-reflection_metaprogramming-holdout-12` | holdout | dynamic_lookup | Map key lookup | left alone |
| `java-reflection_metaprogramming-holdout-13` | holdout | other | reflection type declaration | left alone |
| `java-reflection_metaprogramming-holdout-14` | holdout | dynamic_define | ordinary annotation on declaration | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-reflection_metaprogramming-first-01` | first | dynamic_define | Object.defineProperty property mutation | counted |
| `javascript-reflection_metaprogramming-first-02` | first | introspect | Object.getPrototypeOf prototype inspection | counted |
| `javascript-reflection_metaprogramming-first-03` | first | other | Proxy runtime trap wrapper | counted |
| `javascript-reflection_metaprogramming-first-04` | first | introspect | Object.getOwnPropertyDescriptor metadata read | counted |
| `javascript-reflection_metaprogramming-first-05` | first | introspect | Object.getOwnPropertyNames member listing | counted |
| `javascript-reflection_metaprogramming-first-06` | first | dynamic_lookup | Reflect.get dynamic property read | counted |
| `javascript-reflection_metaprogramming-first-07` | first | dynamic_define | Reflect.set dynamic property write | counted |
| `javascript-reflection_metaprogramming-first-08` | first | dynamic_call | Reflect.apply dynamic function call | counted |
| `javascript-reflection_metaprogramming-first-09` | first | dynamic_define | Object.setPrototypeOf prototype reassignment | counted |
| `javascript-reflection_metaprogramming-first-10` | first | dynamic_call | Reflect.construct dynamic instantiation | counted |
| `javascript-reflection_metaprogramming-first-11` | first | introspect | instanceof ordinary type check | left alone |
| `javascript-reflection_metaprogramming-first-12` | first | dynamic_lookup | Map.get dictionary lookup | left alone |
| `javascript-reflection_metaprogramming-first-13` | first | introspect | Array.isArray ordinary type check | left alone |
| `javascript-reflection_metaprogramming-first-14` | first | other | plain object literal named proxyConfig | left alone |
| `javascript-reflection_metaprogramming-holdout-01` | holdout | dynamic_define | Proxy trap interception | counted |
| `javascript-reflection_metaprogramming-holdout-02` | holdout | dynamic_define | Object.defineProperty property definition | counted |
| `javascript-reflection_metaprogramming-holdout-03` | holdout | dynamic_define | Object.setPrototypeOf prototype mutation | counted |
| `javascript-reflection_metaprogramming-holdout-04` | holdout | introspect | Object.getPrototypeOf prototype lookup | counted |
| `javascript-reflection_metaprogramming-holdout-05` | holdout | introspect | Object.getOwnPropertyDescriptor inspection | counted |
| `javascript-reflection_metaprogramming-holdout-06` | holdout | introspect | Object.getOwnPropertyNames inspection | counted |
| `javascript-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | Reflect.get property lookup | counted |
| `javascript-reflection_metaprogramming-holdout-08` | holdout | dynamic_lookup | Reflect.set property assignment | counted |
| `javascript-reflection_metaprogramming-holdout-09` | holdout | dynamic_call | Reflect.apply dynamic invocation | counted |
| `javascript-reflection_metaprogramming-holdout-10` | holdout | dynamic_call | Reflect.construct dynamic instantiation | counted |
| `javascript-reflection_metaprogramming-holdout-11` | holdout | introspect | instanceof type check | left alone |
| `javascript-reflection_metaprogramming-holdout-12` | holdout | dynamic_lookup | Map key lookup | left alone |
| `javascript-reflection_metaprogramming-holdout-13` | holdout | introspect | Array.isArray type check | left alone |
| `javascript-reflection_metaprogramming-holdout-14` | holdout | other | variable named proxyEndpoint | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-reflection_metaprogramming-first-01` | first | introspect | ::class runtime class reference | counted |
| `kotlin-reflection_metaprogramming-first-02` | first | dynamic_lookup | Class.forName class lookup | counted |
| `kotlin-reflection_metaprogramming-first-03` | first | introspect | KClass.memberProperties listing | counted |
| `kotlin-reflection_metaprogramming-first-04` | first | dynamic_call | Method.invoke reflective call | counted |
| `kotlin-reflection_metaprogramming-first-05` | first | dynamic_lookup | Class.getDeclaredField lookup | counted |
| `kotlin-reflection_metaprogramming-first-06` | first | dynamic_lookup | Class.getDeclaredMethod lookup | counted |
| `kotlin-reflection_metaprogramming-first-07` | first | dynamic_call | KCallable.callBy dynamic invocation | counted |
| `kotlin-reflection_metaprogramming-first-08` | first | dynamic_lookup | Field.set reflective assignment | counted |
| `kotlin-reflection_metaprogramming-first-09` | first | introspect | KClass.annotations metadata query | counted |
| `kotlin-reflection_metaprogramming-first-10` | first | dynamic_define | Proxy.newProxyInstance dynamic proxy | counted |
| `kotlin-reflection_metaprogramming-first-11` | first | introspect | is ordinary type check | left alone |
| `kotlin-reflection_metaprogramming-first-12` | first | introspect | as? safe type cast | left alone |
| `kotlin-reflection_metaprogramming-first-13` | first | dynamic_lookup | Map index lookup | left alone |
| `kotlin-reflection_metaprogramming-first-14` | first | other | annotation on local declaration | left alone |
| `kotlin-reflection_metaprogramming-holdout-01` | holdout | introspect | runtime ::class reference | counted |
| `kotlin-reflection_metaprogramming-holdout-02` | holdout | introspect | KClass.declaredMemberProperties | counted |
| `kotlin-reflection_metaprogramming-holdout-03` | holdout | introspect | KClass.memberFunctions | counted |
| `kotlin-reflection_metaprogramming-holdout-04` | holdout | introspect | Class.getDeclaredMethods | counted |
| `kotlin-reflection_metaprogramming-holdout-05` | holdout | introspect | findAnnotation reflection query | counted |
| `kotlin-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | Class.forName dynamic lookup | counted |
| `kotlin-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | Field.get reflective read | counted |
| `kotlin-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | KCallable.callBy invocation | counted |
| `kotlin-reflection_metaprogramming-holdout-09` | holdout | dynamic_call | Method.invoke reflective call | counted |
| `kotlin-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | Proxy.newProxyInstance | counted |
| `kotlin-reflection_metaprogramming-holdout-11` | holdout | introspect | is operator type check | left alone |
| `kotlin-reflection_metaprogramming-holdout-12` | holdout | introspect | as? safe type cast | left alone |
| `kotlin-reflection_metaprogramming-holdout-13` | holdout | dynamic_lookup | Map index lookup | left alone |
| `kotlin-reflection_metaprogramming-holdout-14` | holdout | macro_codegen | annotation on declaration | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-reflection_metaprogramming-first-01` | first | introspect | ReflectionClass metadata inspection | counted |
| `php-reflection_metaprogramming-first-02` | first | dynamic_call | call_user_func_array dynamic dispatch | counted |
| `php-reflection_metaprogramming-first-03` | first | introspect | method_exists runtime check | counted |
| `php-reflection_metaprogramming-first-04` | first | dynamic_lookup | dynamic property access | counted |
| `php-reflection_metaprogramming-first-05` | first | dynamic_call | dynamic method invocation | counted |
| `php-reflection_metaprogramming-first-06` | first | dynamic_call | dynamic class instantiation | counted |
| `php-reflection_metaprogramming-first-07` | first | introspect | get_class runtime type query | counted |
| `php-reflection_metaprogramming-first-08` | first | introspect | property_exists runtime check | counted |
| `php-reflection_metaprogramming-first-09` | first | introspect | class_exists runtime check | counted |
| `php-reflection_metaprogramming-first-10` | first | introspect | get_object_vars property listing | counted |
| `php-reflection_metaprogramming-first-11` | first | introspect | instanceof type check | left alone |
| `php-reflection_metaprogramming-first-12` | first | dynamic_lookup | associative array lookup | left alone |
| `php-reflection_metaprogramming-first-13` | first | introspect | ordinary scalar type cast | left alone |
| `php-reflection_metaprogramming-first-14` | first | other | attribute on parameter declaration | left alone |
| `php-reflection_metaprogramming-holdout-01` | holdout | introspect | ReflectionClass instantiation | counted |
| `php-reflection_metaprogramming-holdout-02` | holdout | introspect | get_class_methods call | counted |
| `php-reflection_metaprogramming-holdout-03` | holdout | introspect | method_exists check | counted |
| `php-reflection_metaprogramming-holdout-04` | holdout | introspect | property_exists check | counted |
| `php-reflection_metaprogramming-holdout-05` | holdout | introspect | get_object_vars call | counted |
| `php-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | dynamic property access | counted |
| `php-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | variable variable lookup | counted |
| `php-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | call_user_func_array call | counted |
| `php-reflection_metaprogramming-holdout-09` | holdout | dynamic_call | dynamic method invocation | counted |
| `php-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | class_alias definition | counted |
| `php-reflection_metaprogramming-holdout-11` | holdout | introspect | instanceof type check | left alone |
| `php-reflection_metaprogramming-holdout-12` | holdout | dynamic_lookup | associative array lookup | left alone |
| `php-reflection_metaprogramming-holdout-13` | holdout | introspect | ReflectionClass type hint | left alone |
| `php-reflection_metaprogramming-holdout-14` | holdout | macro_codegen | attribute on declaration | left alone |

### pli

| case | set | group | form | status |
|---|---|---|---|---|
| `pli-reflection_metaprogramming-first-01` | first | introspection | PROCNAME builtin | counted |
| `pli-reflection_metaprogramming-first-02` | first | introspection | PACKAGENAME builtin | counted |
| `pli-reflection_metaprogramming-first-03` | first | introspection | SOURCEFILE builtin | counted |
| `pli-reflection_metaprogramming-first-04` | first | introspection | SOURCELINE builtin | counted |
| `pli-reflection_metaprogramming-first-05` | first | introspection | ONLOC builtin | counted |
| `pli-reflection_metaprogramming-first-06` | first | introspection | PLIDUMP runtime dump | missed |
| `pli-reflection_metaprogramming-first-07` | first | preprocessor | %INCLUDE preprocessor statement | left alone |
| `pli-reflection_metaprogramming-first-08` | first | loading | FETCH module load | left alone |
| `pli-reflection_metaprogramming-first-09` | first | length | STORAGE size builtin | left alone |
| `pli-reflection_metaprogramming-first-10` | first | pointer | ADDR pointer builtin | left alone |
| `pli-reflection_metaprogramming-holdout-01` | holdout | introspection | ONLOC built-in | counted |
| `pli-reflection_metaprogramming-holdout-02` | holdout | introspection | PROCEDURENAME built-in | counted |
| `pli-reflection_metaprogramming-holdout-03` | holdout | introspection | PACKAGENAME built-in | counted |
| `pli-reflection_metaprogramming-holdout-04` | holdout | introspection | SOURCEFILE built-in | counted |
| `pli-reflection_metaprogramming-holdout-05` | holdout | introspection | SOURCELINE built-in | counted |
| `pli-reflection_metaprogramming-holdout-06` | holdout | introspection | ONFIELD built-in | missed |
| `pli-reflection_metaprogramming-holdout-07` | holdout | lookup | GET DATA | missed |
| `pli-reflection_metaprogramming-holdout-08` | holdout | introspection | PUT DATA | missed |
| `pli-reflection_metaprogramming-holdout-09` | holdout | preprocessor | preprocessor %INCLUDE | left alone |
| `pli-reflection_metaprogramming-holdout-10` | holdout | loading | FETCH statement | left alone |
| `pli-reflection_metaprogramming-holdout-11` | holdout | address | ADDR built-in | left alone |
| `pli-reflection_metaprogramming-holdout-12` | holdout | size | STORAGE built-in | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-reflection_metaprogramming-first-01` | first | dynamic_lookup | getattr dynamic attribute read | counted |
| `python-reflection_metaprogramming-first-02` | first | dynamic_define | setattr dynamic attribute write | counted |
| `python-reflection_metaprogramming-first-03` | first | introspect | hasattr attribute existence check | left alone (ruled: #12170, 2026-12-26: `safety`'s) |
| `python-reflection_metaprogramming-first-04` | first | dynamic_define | delattr dynamic attribute deletion | counted |
| `python-reflection_metaprogramming-first-05` | first | introspect | inspect.signature callable inspection | counted |
| `python-reflection_metaprogramming-first-06` | first | introspect | typing.get_type_hints annotation inspection | counted |
| `python-reflection_metaprogramming-first-07` | first | introspect | dir member listing | counted |
| `python-reflection_metaprogramming-first-08` | first | dynamic_lookup | globals symbol table lookup | left alone (ruled: #12170, 2026-12-26: `globals`') |
| `python-reflection_metaprogramming-first-09` | first | dynamic_define | three-argument type class synthesis | counted |
| `python-reflection_metaprogramming-first-10` | first | introspect | inspect.stack call frame inspection | counted |
| `python-reflection_metaprogramming-first-11` | first | introspect | isinstance ordinary type check | left alone |
| `python-reflection_metaprogramming-first-12` | first | dynamic_lookup | dictionary lookup | left alone |
| `python-reflection_metaprogramming-first-13` | first | macro_codegen | ordinary function decorator | left alone |
| `python-reflection_metaprogramming-first-14` | first | introspect | reflection module import | left alone |
| `python-reflection_metaprogramming-holdout-01` | holdout | dynamic_lookup | getattr dynamic attribute lookup | counted |
| `python-reflection_metaprogramming-holdout-02` | holdout | dynamic_lookup | setattr dynamic attribute assignment | counted |
| `python-reflection_metaprogramming-holdout-03` | holdout | dynamic_lookup | delattr dynamic attribute deletion | counted |
| `python-reflection_metaprogramming-holdout-04` | holdout | introspect | vars object namespace inspection | counted |
| `python-reflection_metaprogramming-holdout-05` | holdout | introspect | dir attribute listing | counted |
| `python-reflection_metaprogramming-holdout-06` | holdout | introspect | inspect.signature callable introspection | counted |
| `python-reflection_metaprogramming-holdout-07` | holdout | introspect | inspect.getmembers object introspection | counted |
| `python-reflection_metaprogramming-holdout-08` | holdout | introspect | typing.get_type_hints annotation inspection | counted |
| `python-reflection_metaprogramming-holdout-09` | holdout | introspect | __subclasses__ hierarchy inspection | counted |
| `python-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | three-argument type class creation | counted |
| `python-reflection_metaprogramming-holdout-11` | holdout | introspect | isinstance type check | left alone |
| `python-reflection_metaprogramming-holdout-12` | holdout | dynamic_lookup | dictionary key lookup | left alone |
| `python-reflection_metaprogramming-holdout-13` | holdout | other | import of reflection module | left alone |
| `python-reflection_metaprogramming-holdout-14` | holdout | dynamic_define | ordinary decorator on function | left alone |

### rexx

| case | set | group | form | status |
|---|---|---|---|---|
| `rexx-reflection_metaprogramming-first-01` | first | lookup | VALUE dynamic variable lookup | counted |
| `rexx-reflection_metaprogramming-first-02` | first | assignment | VALUE dynamic variable assignment | counted |
| `rexx-reflection_metaprogramming-first-03` | first | introspection | SYMBOL variable state check | counted |
| `rexx-reflection_metaprogramming-first-04` | first | introspection | PARSE SOURCE introspection | counted |
| `rexx-reflection_metaprogramming-first-05` | first | introspection | SOURCELINE source retrieval | counted |
| `rexx-reflection_metaprogramming-first-06` | first | mutation | DROP indirect variable list | counted |
| `rexx-reflection_metaprogramming-first-07` | first | mutation | PROCEDURE EXPOSE indirect list | counted |
| `rexx-reflection_metaprogramming-first-08` | first | introspection | TRACE mode query and set | missed |
| `rexx-reflection_metaprogramming-first-09` | first | introspection | ADDRESS current environment query | missed |
| `rexx-reflection_metaprogramming-first-10` | first | introspection | PARSE VERSION introspection | missed |
| `rexx-reflection_metaprogramming-first-11` | first | eval | INTERPRET dynamic execution | left alone |
| `rexx-reflection_metaprogramming-first-12` | first | typecheck | DATATYPE value check | left alone |
| `rexx-reflection_metaprogramming-first-13` | first | call | CALL external routine | left alone |
| `rexx-reflection_metaprogramming-first-14` | first | length | LENGTH string builtin | left alone |
| `rexx-reflection_metaprogramming-holdout-01` | holdout | lookup | VALUE lookup | counted |
| `rexx-reflection_metaprogramming-holdout-02` | holdout | assign | VALUE assignment | counted |
| `rexx-reflection_metaprogramming-holdout-03` | holdout | introspection | SYMBOL check | counted |
| `rexx-reflection_metaprogramming-holdout-04` | holdout | introspection | SOURCELINE call | counted |
| `rexx-reflection_metaprogramming-holdout-05` | holdout | introspection | PARSE SOURCE | counted |
| `rexx-reflection_metaprogramming-holdout-06` | holdout | introspection | PARSE VERSION | missed |
| `rexx-reflection_metaprogramming-holdout-07` | holdout | introspection | CONDITION call | missed |
| `rexx-reflection_metaprogramming-holdout-08` | holdout | trace | TRACE control | missed |
| `rexx-reflection_metaprogramming-holdout-09` | holdout | alter | DROP indirect variable | counted |
| `rexx-reflection_metaprogramming-holdout-10` | holdout | scope | PROCEDURE EXPOSE indirect | counted |
| `rexx-reflection_metaprogramming-holdout-11` | holdout | eval | INTERPRET statement | left alone |
| `rexx-reflection_metaprogramming-holdout-12` | holdout | typecheck | DATATYPE test | left alone |
| `rexx-reflection_metaprogramming-holdout-13` | holdout | size | LENGTH call | left alone |
| `rexx-reflection_metaprogramming-holdout-14` | holdout | call | ordinary CALL | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-reflection_metaprogramming-first-01` | first | dynamic_call | Object#public_send dynamic call | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `ruby-reflection_metaprogramming-first-02` | first | dynamic_define | Module#define_method dynamic definition | counted |
| `ruby-reflection_metaprogramming-first-03` | first | dynamic_lookup | Module#const_get constant lookup | counted |
| `ruby-reflection_metaprogramming-first-04` | first | introspect | Object#respond_to? method check | counted |
| `ruby-reflection_metaprogramming-first-05` | first | dynamic_lookup | Object#instance_variable_get lookup | counted |
| `ruby-reflection_metaprogramming-first-06` | first | dynamic_define | Module#class_eval class evaluation | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `ruby-reflection_metaprogramming-first-07` | first | dynamic_call | BasicObject#instance_eval receiver eval | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `ruby-reflection_metaprogramming-first-08` | first | dynamic_lookup | Object#method bound lookup | counted |
| `ruby-reflection_metaprogramming-first-09` | first | dynamic_define | Module#const_set constant binding | counted |
| `ruby-reflection_metaprogramming-first-10` | first | introspect | Object#public_methods listing | counted |
| `ruby-reflection_metaprogramming-first-11` | first | introspect | Object#is_a? type check | left alone |
| `ruby-reflection_metaprogramming-first-12` | first | dynamic_lookup | Hash#fetch dictionary lookup | left alone |
| `ruby-reflection_metaprogramming-first-13` | first | introspect | require introspection library | left alone |
| `ruby-reflection_metaprogramming-first-14` | first | introspect | String#bytesize length query | left alone |
| `ruby-reflection_metaprogramming-holdout-01` | holdout | introspect | Object#respond_to? check | counted |
| `ruby-reflection_metaprogramming-holdout-02` | holdout | introspect | Object#methods listing | counted |
| `ruby-reflection_metaprogramming-holdout-03` | holdout | introspect | Object#instance_variables | counted |
| `ruby-reflection_metaprogramming-holdout-04` | holdout | introspect | ObjectSpace.each_object | counted |
| `ruby-reflection_metaprogramming-holdout-05` | holdout | dynamic_lookup | instance_variable_get | counted |
| `ruby-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | instance_variable_set | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `ruby-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | Module#const_get lookup | counted |
| `ruby-reflection_metaprogramming-holdout-08` | holdout | dynamic_lookup | Object#method lookup | counted |
| `ruby-reflection_metaprogramming-holdout-09` | holdout | dynamic_define | Module#define_method | counted |
| `ruby-reflection_metaprogramming-holdout-10` | holdout | dynamic_define | Module#const_set | counted |
| `ruby-reflection_metaprogramming-holdout-11` | holdout | dynamic_call | Object#public_send | left alone |
| `ruby-reflection_metaprogramming-holdout-12` | holdout | dynamic_define | Module#class_eval | left alone |
| `ruby-reflection_metaprogramming-holdout-13` | holdout | introspect | Object#is_a? type check | left alone |
| `ruby-reflection_metaprogramming-holdout-14` | holdout | dynamic_lookup | Hash#fetch lookup | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-reflection_metaprogramming-first-01` | first | macro_codegen | macro_rules declarative macro definition | counted |
| `rust-reflection_metaprogramming-first-02` | first | introspect | std::any::TypeId::of type identity query | counted |
| `rust-reflection_metaprogramming-first-03` | first | introspect | std::any::type_name type name inspection | counted |
| `rust-reflection_metaprogramming-first-04` | first | introspect | Any::type_id dynamic runtime type check | counted |
| `rust-reflection_metaprogramming-first-05` | first | macro_codegen | quote! token stream code generation | counted |
| `rust-reflection_metaprogramming-first-06` | first | macro_codegen | syn::parse_macro_input AST parsing macro | counted |
| `rust-reflection_metaprogramming-first-07` | first | macro_codegen | proc_macro_derive procedural macro definition | counted |
| `rust-reflection_metaprogramming-first-08` | first | macro_codegen | stringify! token-to-string macro | counted |
| `rust-reflection_metaprogramming-first-09` | first | introspect | module_path! module structure introspection | counted |
| `rust-reflection_metaprogramming-first-10` | first | introspect | compile-time size_of query | left alone |
| `rust-reflection_metaprogramming-first-11` | first | introspect | ordinary as numeric cast | left alone |
| `rust-reflection_metaprogramming-first-12` | first | dynamic_lookup | HashMap lookup | left alone |
| `rust-reflection_metaprogramming-first-13` | first | macro_codegen | ordinary attribute on declaration | left alone |
| `rust-reflection_metaprogramming-holdout-01` | holdout | introspect | std::any::TypeId::of type identity | counted |
| `rust-reflection_metaprogramming-holdout-02` | holdout | introspect | std::any::type_name type name query | counted |
| `rust-reflection_metaprogramming-holdout-03` | holdout | macro_codegen | stringify! token stringification macro | counted |
| `rust-reflection_metaprogramming-holdout-04` | holdout | macro_codegen | macro_rules! declarative macro definition | counted |
| `rust-reflection_metaprogramming-holdout-05` | holdout | macro_codegen | proc_macro function-like macro definition | counted |
| `rust-reflection_metaprogramming-holdout-06` | holdout | macro_codegen | proc_macro_derive macro definition | counted |
| `rust-reflection_metaprogramming-holdout-07` | holdout | macro_codegen | proc_macro_attribute macro definition | counted |
| `rust-reflection_metaprogramming-holdout-08` | holdout | macro_codegen | include! generated source inclusion | missed |
| `rust-reflection_metaprogramming-holdout-09` | holdout | macro_codegen | quote! token quasiquotation | counted |
| `rust-reflection_metaprogramming-holdout-10` | holdout | macro_codegen | syn::parse_macro_input! AST parsing macro | counted |
| `rust-reflection_metaprogramming-holdout-11` | holdout | introspect | compile-time size_of query | left alone |
| `rust-reflection_metaprogramming-holdout-12` | holdout | dynamic_lookup | HashMap key lookup | left alone |
| `rust-reflection_metaprogramming-holdout-13` | holdout | introspect | primitive as cast | left alone |
| `rust-reflection_metaprogramming-holdout-14` | holdout | other | ordinary inline attribute | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-reflection_metaprogramming-first-01` | first | introspect | Mirror runtime reflection | counted |
| `swift-reflection_metaprogramming-first-02` | first | introspect | type(of:) dynamic type query | counted |
| `swift-reflection_metaprogramming-first-03` | first | dynamic_lookup | KVC value(forKey:) lookup | counted |
| `swift-reflection_metaprogramming-first-04` | first | dynamic_lookup | KVC setValue(_:forKey:) assignment | counted |
| `swift-reflection_metaprogramming-first-05` | first | dynamic_lookup | NSClassFromString class lookup | counted |
| `swift-reflection_metaprogramming-first-06` | first | introspect | responds(to:) selector check | counted |
| `swift-reflection_metaprogramming-first-07` | first | dynamic_call | perform(_:with:) dynamic dispatch | counted |
| `swift-reflection_metaprogramming-first-08` | first | macro_codegen | macro code-generation declaration | counted |
| `swift-reflection_metaprogramming-first-09` | first | dynamic_lookup | dlsym runtime symbol lookup | counted |
| `swift-reflection_metaprogramming-first-10` | first | dynamic_define | method_exchangeImplementations swizzling | counted |
| `swift-reflection_metaprogramming-first-11` | first | introspect | is ordinary type check | left alone |
| `swift-reflection_metaprogramming-first-12` | first | introspect | as? conditional type cast | left alone |
| `swift-reflection_metaprogramming-first-13` | first | introspect | MemoryLayout.size compile-time query | left alone |
| `swift-reflection_metaprogramming-first-14` | first | dynamic_lookup | Dictionary subscript lookup | left alone |
| `swift-reflection_metaprogramming-holdout-01` | holdout | introspect | Mirror reflection | counted |
| `swift-reflection_metaprogramming-holdout-02` | holdout | introspect | type(of:) runtime query | counted |
| `swift-reflection_metaprogramming-holdout-03` | holdout | introspect | NSStringFromClass call | counted |
| `swift-reflection_metaprogramming-holdout-04` | holdout | introspect | class_copyPropertyList | counted |
| `swift-reflection_metaprogramming-holdout-05` | holdout | dynamic_lookup | NSClassFromString lookup | counted |
| `swift-reflection_metaprogramming-holdout-06` | holdout | dynamic_lookup | KVC value(forKey:) | counted |
| `swift-reflection_metaprogramming-holdout-07` | holdout | dynamic_lookup | KVC setValue(_:forKey:) | counted |
| `swift-reflection_metaprogramming-holdout-08` | holdout | dynamic_call | NSObject.perform selector | counted |
| `swift-reflection_metaprogramming-holdout-09` | holdout | dynamic_define | method_exchangeImplementations | counted |
| `swift-reflection_metaprogramming-holdout-10` | holdout | macro_codegen | #Predicate macro expansion | missed |
| `swift-reflection_metaprogramming-holdout-11` | holdout | introspect | is operator type check | left alone |
| `swift-reflection_metaprogramming-holdout-12` | holdout | introspect | as? safe type cast | left alone |
| `swift-reflection_metaprogramming-holdout-13` | holdout | introspect | MemoryLayout compile-time size | left alone |
| `swift-reflection_metaprogramming-holdout-14` | holdout | dynamic_lookup | Dictionary key lookup | left alone |


951 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/reflection_metaprogramming.json`.
