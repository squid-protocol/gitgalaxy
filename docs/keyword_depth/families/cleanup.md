<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `cleanup`

Child issue #12188 (epic #12170). Contract status `stated`; doc `docs/cleanup_rule_contract.md`.

> A SITE THAT EXPLICITLY DESTROYS STATE OR RELEASES A HELD RESOURCE -- a deallocation or finalization call, a handle or connection close, removal of external state the program owns, or the opener of a guaranteed-teardown region -- in call or statement form.

Owner rulings:

- 2026-12-11 (#8863): closing a file, socket or connection is cleanup, never io.
- 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS DELETE, IEHPROGM SCRATCH / UNCATLG, TSO DELETE / FREE.

Group taxonomy: fixed 2026-12-28 by churn worker for #12188.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 124/143 (86%) | 54/143 (37%) | #12175 |
| 2026-12-28 | first | gemini-4-neon-high | 44/49 (89%) | - | #12442 |
| 2026-12-28 | hidden | gemini-4-neon-high | 49/49 (100%) | 47/49 (95%) | #12442 |
| 2026-12-29 | hidden | claude-opus | 11/16 (68%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 219/251 (87%) | 94/251 (37%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 4/5 | 0/2 | 12 | 7 | 13 | 6 | 1 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 9/9 | 0/3 | 11 | 12 | 16 | 7 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 3/5 | 0/4 | 7 | 9 | 8 | 8 | 4 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | family | - | 13 | 17 | 22 | 8 | 0 |
| clist | 2 | V4~ | 4/6 | 0/3 | 12 | 9 | 14 | 7 | 2 |
| cobol | 2 | V4~ | 7/8 | 0/3 | 27 | 19 | 33 | 13 | 3 |
| cpp | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 0 |
| crystal | 3 | V4~ | 3/4 | 0/4 | 11 | 8 | 11 | 8 | 1 |
| csharp | 1 | V4~ | 10/10 | 0/4 | 27 | 31 | 41 | 17 | 0 |
| dart | 3 | V4~ | 6/7 | 1/3 | 10 | 10 | 13 | 7 | 3 |
| db2_sql | 2 | V4~ | 3/4 | 0/3 | 9 | 7 | 9 | 7 | 1 |
| dockerfile | 3 | V4~ | 5/5 | 0/3 | 11 | 8 | 12 | 7 | 0 |
| easytrieve | 2 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V4~ | 8/8 | 0/2 | 13 | 10 | 17 | 6 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 7/7 | 0/3 | 12 | 10 | 15 | 7 | 0 |
| fortran | 3 | V4~ | 4/4 | 0/3 | 9 | 7 | 9 | 7 | 0 |
| fsharp | 3 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| go | 1 | V4~ | 10/10 | 0/4 | 27 | 31 | 39 | 19 | 0 |
| groovy | 3 | V4~ | 5/7 | 0/4 | 11 | 11 | 14 | 8 | 2 |
| haskell | 3 | V4~ | 6/7 | 0/3 | 13 | 10 | 16 | 7 | 1 |
| hcl | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 2 |
| hlasm | 2 | V4~ | 8/8 | 0/3 | 12 | 11 | 16 | 7 | 0 |
| html | 3 | V4~ | 5/7 | 0/3 | 10 | 10 | 13 | 7 | 3 |
| java | 1 | V4~ | 10/10 | 1/4 | 27 | 31 | 40 | 18 | 1 |
| javascript | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 0 |
| jcl | 2 | V4~ | 5/6 | 0/3 | 25 | 23 | 33 | 15 | 6 |
| julia | 3 | V4~ | 5/6 | 1/2 | 13 | 8 | 15 | 6 | 3 |
| kotlin | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 0 |
| livecode | 3 | V4~ | 5/6 | 0/3 | 13 | 9 | 15 | 7 | 1 |
| lua | 3 | V4~ | 3/3 | 1/2 | 11 | 5 | 10 | 6 | 1 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 5/6 | 0/4 | 12 | 10 | 14 | 8 | 2 |
| matlab | 3 | V4~ | 7/7 | 1/4 | 12 | 11 | 15 | 8 | 1 |
| nim | 3 | V4~ | 7/7 | 1/2 | 11 | 9 | 14 | 6 | 1 |
| objective-c | 3 | V4~ | 7/8 | 0/4 | 13 | 12 | 17 | 8 | 1 |
| ocaml | 3 | V4~ | 6/6 | 0/2 | 11 | 8 | 13 | 6 | 0 |
| perl | 3 | V4~ | 5/5 | 0/3 | 14 | 8 | 15 | 7 | 0 |
| php | 1 | V4~ | family | - | 13 | 17 | 23 | 7 | 0 |
| pli | 2 | V4~ | 5/6 | 0/3 | 13 | 9 | 15 | 7 | 1 |
| postgresql | 3 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 2 |
| powershell | 3 | V4~ | 4/6 | 0/3 | 13 | 9 | 15 | 7 | 2 |
| python | 1 | V4~ | 10/10 | 0/4 | 27 | 31 | 41 | 17 | 0 |
| r | 3 | V4~ | 5/5 | 0/4 | 14 | 9 | 15 | 8 | 0 |
| rexx | 2 | V4~ | 9/10 | 0/4 | 12 | 14 | 18 | 8 | 1 |
| ruby | 1 | V4~ | family | - | 13 | 17 | 23 | 7 | 0 |
| rust | 1 | V4~ | 9/9 | 0/4 | 26 | 29 | 37 | 18 | 0 |
| scala | 3 | V4~ | 4/5 | 0/3 | 10 | 8 | 11 | 7 | 1 |
| scheme | 3 | V4~ | 3/5 | 0/4 | 11 | 9 | 12 | 8 | 2 |
| shell | 3 | V4~ | 1/2 | 0/2 | 12 | 4 | 10 | 6 | 1 |
| solidity | 3 | V4~ | 1/1 | 0/4 | 6 | 5 | 3 | 8 | 1 |
| sqlite | 3 | V4~ | 3/5 | 0/4 | 9 | 9 | 10 | 8 | 2 |
| swift | 1 | V4~ | family | - | 13 | 17 | 21 | 9 | 1 |
| tcl | 3 | V4~ | 6/6 | 0/3 | 12 | 9 | 14 | 7 | 0 |
| typescript | 3 | V4~ | 7/7 | 0/3 | 11 | 10 | 14 | 7 | 0 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 6/8 | 0/4 | 10 | 12 | 14 | 8 | 3 |
| zig | 3 | V4~ | 9/9 | 0/3 | 12 | 12 | 17 | 7 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| close | 11 | 4 | 11 | 15 | 13 | 7 | 6 | 12 | 13 | 8 | 6 | 2 |
| deallocate | 7 | 11 | 15 | 9 | 9 | 4 | 2 | 4 | 9 | 2 | 17 | 6 |
| delete_external | 6 | 4 | 11 | 13 | 12 | 8 | 8 | 6 | 13 | 9 | 13 | 7 |
| finalize_or_cancel | 6 | 9 | 10 | 17 | 18 | 7 | 8 | 6 | 13 | 3 | 15 | 11 |
| teardown_region | . | 2 | 11 | 4 | 6 | 4 | 6 | 2 | 10 | 8 | 4 | 4 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-cleanup-first-01` | first | deallocate | free memory deallocation | counted |
| `c-cleanup-first-02` | first | close | fclose stream close | counted |
| `c-cleanup-first-03` | first | close | POSIX close descriptor | counted |
| `c-cleanup-first-04` | first | delete_external | unlink file removal | counted |
| `c-cleanup-first-05` | first | close | closedir directory close | counted |
| `c-cleanup-first-06` | first | deallocate | munmap memory unmap | counted |
| `c-cleanup-first-07` | first | delete_external | rmdir directory removal | counted |
| `c-cleanup-first-08` | first | close | pclose pipe close | counted |
| `c-cleanup-first-09` | first | deallocate | freeaddrinfo deallocation | counted |
| `c-cleanup-first-10` | first | finalize_or_cancel | curl_easy_cleanup | counted |
| `c-cleanup-first-11` | first | finalize_or_cancel | process exit call | left alone |
| `c-cleanup-first-12` | first | delete_external | linked list node unlink | left alone |
| `c-cleanup-first-13` | first | deallocate | cleanup callback typedef | left alone |
| `c-cleanup-holdout-01` | holdout | deallocate | free | counted |
| `c-cleanup-holdout-02` | holdout | deallocate | munmap | counted |
| `c-cleanup-holdout-03` | holdout | close | fclose | counted |
| `c-cleanup-holdout-04` | holdout | close | POSIX close | counted |
| `c-cleanup-holdout-05` | holdout | close | closedir | counted |
| `c-cleanup-holdout-06` | holdout | close | pclose | counted |
| `c-cleanup-holdout-07` | holdout | close | dlclose | counted |
| `c-cleanup-holdout-08` | holdout | delete_external | unlink | counted |
| `c-cleanup-holdout-09` | holdout | delete_external | rmdir | counted |
| `c-cleanup-holdout-10` | holdout | delete_external | shm_unlink | counted |
| `c-cleanup-holdout-11` | holdout | close | sqlite3_close | counted |
| `c-cleanup-holdout-12` | holdout | finalize_or_cancel | curl_easy_cleanup | counted |
| `c-cleanup-holdout-13` | holdout | finalize_or_cancel | exit process termination | left alone |
| `c-cleanup-holdout-14` | holdout | finalize_or_cancel | pthread_cancel | left alone |
| `c-cleanup-holdout-15` | holdout | finalize_or_cancel | kill signal to child | left alone |
| `c-cleanup-holdout-16` | holdout | deallocate | TAILQ_REMOVE list entry | left alone |
| `c-cleanup-holdout-17` | holdout | close | teardown callback pointer declaration | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-cleanup-first-01` | first | deallocate | delete operator | counted |
| `cpp-cleanup-first-02` | first | close | fstream close | counted |
| `cpp-cleanup-first-03` | first | deallocate | smart pointer reset | counted |
| `cpp-cleanup-first-04` | first | delete_external | filesystem remove | counted |
| `cpp-cleanup-first-05` | first | deallocate | array delete operator | counted |
| `cpp-cleanup-first-06` | first | deallocate | std::free call | counted |
| `cpp-cleanup-first-07` | first | close | std::fclose call | counted |
| `cpp-cleanup-first-08` | first | finalize_or_cancel | explicit destructor call | counted |
| `cpp-cleanup-first-09` | first | finalize_or_cancel | stop_source request_stop | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `cpp-cleanup-first-10` | first | teardown_region | absl::MakeCleanup scope guard | counted |
| `cpp-cleanup-first-11` | first | finalize_or_cancel | local destructor declaration | left alone |
| `cpp-cleanup-first-12` | first | finalize_or_cancel | process exit call | left alone |
| `cpp-cleanup-first-13` | first | delete_external | map erase entry | left alone |
| `cpp-cleanup-holdout-01` | holdout | deallocate | delete expression | counted |
| `cpp-cleanup-holdout-02` | holdout | deallocate | array delete[] expression | counted |
| `cpp-cleanup-holdout-03` | holdout | deallocate | global operator delete | counted |
| `cpp-cleanup-holdout-04` | holdout | deallocate | std::free call | counted |
| `cpp-cleanup-holdout-05` | holdout | deallocate | std::allocator_traits::deallocate | counted |
| `cpp-cleanup-holdout-06` | holdout | deallocate | std::unique_ptr::reset | counted |
| `cpp-cleanup-holdout-07` | holdout | finalize_or_cancel | explicit destructor call | counted |
| `cpp-cleanup-holdout-08` | holdout | finalize_or_cancel | std::destroy_at | counted |
| `cpp-cleanup-holdout-09` | holdout | close | std::ofstream::close | counted |
| `cpp-cleanup-holdout-10` | holdout | close | std::fclose | counted |
| `cpp-cleanup-holdout-11` | holdout | delete_external | std::filesystem::remove_all | counted |
| `cpp-cleanup-holdout-12` | holdout | teardown_region | absl::MakeCleanup scope guard | counted |
| `cpp-cleanup-holdout-13` | holdout | finalize_or_cancel | destructor declaration | left alone |
| `cpp-cleanup-holdout-14` | holdout | finalize_or_cancel | std::exit process termination | left alone |
| `cpp-cleanup-holdout-15` | holdout | delete_external | std::unordered_map::erase | left alone |
| `cpp-cleanup-holdout-16` | holdout | deallocate | std::vector::pop_back | left alone |
| `cpp-cleanup-holdout-17` | holdout | finalize_or_cancel | std::stop_source::request_stop | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-cleanup-first-01` | first | teardown_region | using statement block | counted |
| `csharp-cleanup-first-02` | first | close | IDisposable Dispose call | counted |
| `csharp-cleanup-first-03` | first | teardown_region | try finally block | counted |
| `csharp-cleanup-first-04` | first | teardown_region | await using declaration | counted |
| `csharp-cleanup-first-05` | first | close | resource Close call | counted |
| `csharp-cleanup-first-06` | first | finalize_or_cancel | CancellationTokenSource Cancel | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `csharp-cleanup-first-07` | first | delete_external | File.Delete removal | counted |
| `csharp-cleanup-first-08` | first | delete_external | Directory.Delete removal | counted |
| `csharp-cleanup-first-09` | first | close | Socket Shutdown call | counted |
| `csharp-cleanup-first-10` | first | deallocate | Marshal.FreeHGlobal deallocation | counted |
| `csharp-cleanup-first-11` | first | delete_external | Dictionary Remove entry | left alone |
| `csharp-cleanup-first-12` | first | finalize_or_cancel | Environment.Exit termination | left alone |
| `csharp-cleanup-first-13` | first | deallocate | GCSettings LatencyMode config | left alone |
| `csharp-cleanup-holdout-01` | holdout | teardown_region | using block statement | counted |
| `csharp-cleanup-holdout-02` | holdout | teardown_region | using var declaration | counted |
| `csharp-cleanup-holdout-03` | holdout | teardown_region | await using declaration | counted |
| `csharp-cleanup-holdout-04` | holdout | teardown_region | try-finally block | counted |
| `csharp-cleanup-holdout-05` | holdout | deallocate | IDisposable.Dispose call | counted |
| `csharp-cleanup-holdout-06` | holdout | deallocate | IAsyncDisposable.DisposeAsync | counted |
| `csharp-cleanup-holdout-07` | holdout | close | Connection.Close call | counted |
| `csharp-cleanup-holdout-08` | holdout | close | Socket.Shutdown | counted |
| `csharp-cleanup-holdout-09` | holdout | delete_external | File.Delete | counted |
| `csharp-cleanup-holdout-10` | holdout | delete_external | Directory.Delete recursive | counted |
| `csharp-cleanup-holdout-11` | holdout | deallocate | Marshal.FreeHGlobal | counted |
| `csharp-cleanup-holdout-12` | holdout | deallocate | NativeMemory.Free | counted |
| `csharp-cleanup-holdout-13` | holdout | deallocate | Dispose function declaration | left alone |
| `csharp-cleanup-holdout-14` | holdout | finalize_or_cancel | Environment.Exit termination | left alone |
| `csharp-cleanup-holdout-15` | holdout | delete_external | Dictionary.Remove entry | left alone |
| `csharp-cleanup-holdout-16` | holdout | finalize_or_cancel | CancellationTokenSource.Cancel | left alone |
| `csharp-cleanup-holdout-17` | holdout | deallocate | GCSettings.LatencyMode configuration | left alone |
| `csharp-cleanup-first-14` | first | close | Stream.Close call | counted |
| `csharp-cleanup-first-15` | first | close | Socket.Shutdown | counted |
| `csharp-cleanup-first-16` | first | deallocate | Marshal.FreeHGlobal | counted |
| `csharp-cleanup-first-17` | first | deallocate | GCHandle.Free | counted |
| `csharp-cleanup-first-18` | first | delete_external | File.Delete | counted |
| `csharp-cleanup-first-19` | first | delete_external | Directory.Delete recursive | counted |
| `csharp-cleanup-first-20` | first | finalize_or_cancel | IDisposable.Dispose call | counted |
| `csharp-cleanup-first-21` | first | finalize_or_cancel | event unsubscribe operator | counted |
| `csharp-cleanup-first-22` | first | teardown_region | using statement block | counted |
| `csharp-cleanup-first-23` | first | teardown_region | await using declaration | counted |
| `csharp-cleanup-first-24` | first | finalize_or_cancel | CancellationTokenSource.Cancel | left alone |
| `csharp-cleanup-first-25` | first | delete_external | Dictionary.Remove entry | left alone |
| `csharp-cleanup-first-26` | first | deallocate | GC.GetTotalMemory query | left alone |
| `csharp-cleanup-first-27` | first | close | ReaderWriterLockSlim.ExitWriteLock | left alone |
| `csharp-cleanup-holdout-18` | holdout | teardown_region | using block statement | counted |
| `csharp-cleanup-holdout-19` | holdout | teardown_region | await using declaration | counted |
| `csharp-cleanup-holdout-20` | holdout | close | TcpClient.Close method call | counted |
| `csharp-cleanup-holdout-21` | holdout | close | Socket.Shutdown connection close | counted |
| `csharp-cleanup-holdout-22` | holdout | finalize_or_cancel | IDisposable.Dispose method call | counted |
| `csharp-cleanup-holdout-23` | holdout | finalize_or_cancel | IAsyncDisposable.DisposeAsync call | counted |
| `csharp-cleanup-holdout-24` | holdout | deallocate | Marshal.FreeHGlobal unmanaged free | counted |
| `csharp-cleanup-holdout-25` | holdout | deallocate | GCHandle.Free pin handle release | counted |
| `csharp-cleanup-holdout-26` | holdout | delete_external | File.Delete file removal | counted |
| `csharp-cleanup-holdout-27` | holdout | delete_external | Directory.Delete recursive removal | counted |
| `csharp-cleanup-holdout-28` | holdout | finalize_or_cancel | CancellationTokenSource.Cancel call | left alone |
| `csharp-cleanup-holdout-29` | holdout | close | SemaphoreSlim.Release lock release | left alone |
| `csharp-cleanup-holdout-30` | holdout | deallocate | List.Clear container clearing | left alone |
| `csharp-cleanup-holdout-31` | holdout | deallocate | GC.GetTotalMemory GC query | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-cleanup-first-01` | first | close | Closer Close call | counted |
| `go-cleanup-first-02` | first | teardown_region | defer teardown statement | counted |
| `go-cleanup-first-03` | first | finalize_or_cancel | context CancelFunc call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `go-cleanup-first-04` | first | delete_external | os.Remove file deletion | counted |
| `go-cleanup-first-05` | first | delete_external | os.RemoveAll directory removal | counted |
| `go-cleanup-first-06` | first | close | builtin close channel | counted |
| `go-cleanup-first-07` | first | finalize_or_cancel | Ticker Stop call | counted |
| `go-cleanup-first-08` | first | finalize_or_cancel | http.Server Shutdown call | counted |
| `go-cleanup-first-09` | first | finalize_or_cancel | Process Kill call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `go-cleanup-first-10` | first | finalize_or_cancel | runtime.SetFinalizer registration | left alone (ruled: contract C4: registering a finalizer is not releasing) |
| `go-cleanup-first-11` | first | delete_external | delete map entry | left alone |
| `go-cleanup-first-12` | first | finalize_or_cancel | os.Exit process termination | left alone |
| `go-cleanup-first-13` | first | deallocate | debug.SetGCPercent GC config | left alone |
| `go-cleanup-holdout-01` | holdout | teardown_region | defer statement | counted |
| `go-cleanup-holdout-02` | holdout | close | io.Closer.Close call | counted |
| `go-cleanup-holdout-03` | holdout | close | builtin close channel | counted |
| `go-cleanup-holdout-04` | holdout | close | syscall.Close file descriptor | counted |
| `go-cleanup-holdout-05` | holdout | close | TCPConn.CloseWrite | counted |
| `go-cleanup-holdout-06` | holdout | close | http.Transport.CloseIdleConnections | counted |
| `go-cleanup-holdout-07` | holdout | delete_external | os.Remove file deletion | counted |
| `go-cleanup-holdout-08` | holdout | delete_external | os.RemoveAll directory removal | counted |
| `go-cleanup-holdout-09` | holdout | delete_external | syscall.Rmdir empty directory removal | counted |
| `go-cleanup-holdout-10` | holdout | deallocate | syscall.Munmap unmap region | counted |
| `go-cleanup-holdout-11` | holdout | deallocate | cgo C.free heap deallocation | counted |
| `go-cleanup-holdout-12` | holdout | finalize_or_cancel | http.Server.Shutdown | counted |
| `go-cleanup-holdout-13` | holdout | close | close closure declaration | left alone |
| `go-cleanup-holdout-14` | holdout | finalize_or_cancel | os.Exit process termination | left alone |
| `go-cleanup-holdout-15` | holdout | delete_external | builtin delete map entry | left alone |
| `go-cleanup-holdout-16` | holdout | finalize_or_cancel | Process.Kill work termination | left alone |
| `go-cleanup-holdout-17` | holdout | deallocate | debug.SetGCPercent configuration | left alone |
| `go-cleanup-first-14` | first | close | io.Closer Close call | counted |
| `go-cleanup-first-15` | first | close | syscall.Close file descriptor | counted |
| `go-cleanup-first-16` | first | close | http.Transport.CloseIdleConnections | counted |
| `go-cleanup-first-17` | first | deallocate | syscall.Munmap unmap | counted |
| `go-cleanup-first-18` | first | deallocate | cgo C.free | counted |
| `go-cleanup-first-19` | first | delete_external | os.Remove file | counted |
| `go-cleanup-first-20` | first | delete_external | os.RemoveAll directory tree | counted |
| `go-cleanup-first-21` | first | finalize_or_cancel | time.Ticker.Stop | counted |
| `go-cleanup-first-22` | first | finalize_or_cancel | http.Server.Shutdown | counted |
| `go-cleanup-first-23` | first | teardown_region | defer statement | counted |
| `go-cleanup-first-24` | first | delete_external | builtin delete map entry | left alone |
| `go-cleanup-first-25` | first | finalize_or_cancel | runtime.SetFinalizer registration | left alone |
| `go-cleanup-first-26` | first | close | sync.Mutex.Unlock | left alone |
| `go-cleanup-first-27` | first | finalize_or_cancel | os.Process.Kill | left alone |
| `go-cleanup-holdout-18` | holdout | teardown_region | defer resource close statement | counted |
| `go-cleanup-holdout-19` | holdout | close | io.Closer Close method call | counted |
| `go-cleanup-holdout-20` | holdout | close | builtin channel close call | counted |
| `go-cleanup-holdout-21` | holdout | close | syscall.Close file descriptor call | counted |
| `go-cleanup-holdout-22` | holdout | deallocate | syscall.Munmap memory unmap call | counted |
| `go-cleanup-holdout-23` | holdout | deallocate | C.free cgo memory deallocation | counted |
| `go-cleanup-holdout-24` | holdout | delete_external | os.Remove file deletion call | counted |
| `go-cleanup-holdout-25` | holdout | delete_external | os.RemoveAll recursive delete call | counted |
| `go-cleanup-holdout-26` | holdout | finalize_or_cancel | time.Ticker.Stop timer cancellation | counted |
| `go-cleanup-holdout-27` | holdout | finalize_or_cancel | signal.Stop signal unsubscribe call | counted |
| `go-cleanup-holdout-28` | holdout | finalize_or_cancel | runtime.SetFinalizer registration | left alone |
| `go-cleanup-holdout-29` | holdout | delete_external | builtin map delete call | left alone |
| `go-cleanup-holdout-30` | holdout | finalize_or_cancel | Process.Kill subprocess termination | left alone |
| `go-cleanup-holdout-31` | holdout | deallocate | debug.SetGCPercent GC configuration | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-cleanup-first-01` | first | teardown_region | try-with-resources block | counted |
| `java-cleanup-first-02` | first | close | Closeable close call | counted |
| `java-cleanup-first-03` | first | teardown_region | try finally block | counted |
| `java-cleanup-first-04` | first | delete_external | Files.deleteIfExists removal | counted |
| `java-cleanup-first-05` | first | finalize_or_cancel | ExecutorService shutdown call | counted |
| `java-cleanup-first-06` | first | finalize_or_cancel | Future cancel call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `java-cleanup-first-07` | first | close | Socket shutdownOutput call | counted |
| `java-cleanup-first-08` | first | finalize_or_cancel | Process destroy call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `java-cleanup-first-09` | first | finalize_or_cancel | Cleaner register finalizer | counted |
| `java-cleanup-first-10` | first | deallocate | Netty ReferenceCountUtil release | counted |
| `java-cleanup-first-11` | first | delete_external | Map remove entry | left alone |
| `java-cleanup-first-12` | first | finalize_or_cancel | System.exit termination | left alone |
| `java-cleanup-first-13` | first | close | close method declaration | left alone |
| `java-cleanup-holdout-01` | holdout | teardown_region | try-with-resources statement | counted |
| `java-cleanup-holdout-02` | holdout | teardown_region | try-finally block | counted |
| `java-cleanup-holdout-03` | holdout | close | AutoCloseable.close call | counted |
| `java-cleanup-holdout-04` | holdout | close | HttpURLConnection.disconnect | counted |
| `java-cleanup-holdout-05` | holdout | close | Socket.shutdownOutput | counted |
| `java-cleanup-holdout-06` | holdout | delete_external | Files.deleteIfExists | counted |
| `java-cleanup-holdout-07` | holdout | delete_external | Preferences.removeNode | counted |
| `java-cleanup-holdout-08` | holdout | delete_external | Commons IO FileUtils.deleteDirectory | counted |
| `java-cleanup-holdout-09` | holdout | finalize_or_cancel | Cleaner.Cleanable.clean | counted |
| `java-cleanup-holdout-10` | holdout | deallocate | Graphics.dispose | counted |
| `java-cleanup-holdout-11` | holdout | deallocate | Inflater.end native release | counted |
| `java-cleanup-holdout-12` | holdout | deallocate | Netty ReferenceCountUtil.release | counted |
| `java-cleanup-holdout-13` | holdout | close | AutoCloseable.close declaration | left alone |
| `java-cleanup-holdout-14` | holdout | finalize_or_cancel | System.exit process exit | left alone |
| `java-cleanup-holdout-15` | holdout | delete_external | Map.remove entry removal | left alone |
| `java-cleanup-holdout-16` | holdout | finalize_or_cancel | Future.cancel task cancellation | left alone |
| `java-cleanup-holdout-17` | holdout | finalize_or_cancel | Process.destroyForcibly work kill | left alone |
| `java-cleanup-first-14` | first | close | AutoCloseable close call | counted |
| `java-cleanup-first-15` | first | close | HttpURLConnection.disconnect | counted |
| `java-cleanup-first-16` | first | deallocate | Deflater.end native release | counted |
| `java-cleanup-first-17` | first | deallocate | Netty ReferenceCountUtil.release | counted |
| `java-cleanup-first-18` | first | delete_external | Files.deleteIfExists | counted |
| `java-cleanup-first-19` | first | delete_external | File.delete | counted |
| `java-cleanup-first-20` | first | finalize_or_cancel | Timer.cancel | counted |
| `java-cleanup-first-21` | first | finalize_or_cancel | SSLSession.invalidate | counted |
| `java-cleanup-first-22` | first | finalize_or_cancel | removePropertyChangeListener | counted |
| `java-cleanup-first-23` | first | teardown_region | try-with-resources statement | counted |
| `java-cleanup-first-24` | first | finalize_or_cancel | Future.cancel | left alone |
| `java-cleanup-first-25` | first | finalize_or_cancel | Cleaner.register | left alone |
| `java-cleanup-first-26` | first | delete_external | Map.remove entry | left alone |
| `java-cleanup-first-27` | first | deallocate | Semaphore.release | left alone |
| `java-cleanup-holdout-18` | holdout | teardown_region | try-with-resources statement | counted |
| `java-cleanup-holdout-19` | holdout | close | Closeable close method call | counted |
| `java-cleanup-holdout-20` | holdout | close | SocketChannel shutdownOutput call | counted |
| `java-cleanup-holdout-21` | holdout | close | HttpURLConnection disconnect call | counted |
| `java-cleanup-holdout-22` | holdout | deallocate | Inflater.end native buffer release | counted |
| `java-cleanup-holdout-23` | holdout | deallocate | Graphics2D.dispose resource release | counted |
| `java-cleanup-holdout-24` | holdout | delete_external | Files.deleteIfExists file removal | counted |
| `java-cleanup-holdout-25` | holdout | delete_external | FileUtils.deleteDirectory call | counted |
| `java-cleanup-holdout-26` | holdout | finalize_or_cancel | SSLSession.invalidate session teardown | counted |
| `java-cleanup-holdout-27` | holdout | finalize_or_cancel | Timer.cancel timer teardown | counted |
| `java-cleanup-holdout-28` | holdout | close | AutoCloseable close implementation | left alone |
| `java-cleanup-holdout-29` | holdout | finalize_or_cancel | Future.cancel work cancellation | left alone |
| `java-cleanup-holdout-30` | holdout | finalize_or_cancel | Cleaner.register finalizer registration | false hit |
| `java-cleanup-holdout-31` | holdout | delete_external | Map.remove entry removal | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-cleanup-first-01` | first | teardown_region | try finally block | counted |
| `javascript-cleanup-first-02` | first | close | resource close call | counted |
| `javascript-cleanup-first-03` | first | finalize_or_cancel | clearTimeout timer cancel | counted |
| `javascript-cleanup-first-04` | first | finalize_or_cancel | removeEventListener detach | counted |
| `javascript-cleanup-first-05` | first | finalize_or_cancel | AbortController abort call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `javascript-cleanup-first-06` | first | delete_external | fs.unlinkSync file deletion | counted |
| `javascript-cleanup-first-07` | first | delete_external | localStorage removeItem | counted |
| `javascript-cleanup-first-08` | first | deallocate | stream destroy call | counted |
| `javascript-cleanup-first-09` | first | close | observer disconnect call | counted |
| `javascript-cleanup-first-10` | first | deallocate | URL.revokeObjectURL release | counted |
| `javascript-cleanup-first-11` | first | delete_external | delete object property | left alone |
| `javascript-cleanup-first-12` | first | finalize_or_cancel | process.exit termination | left alone |
| `javascript-cleanup-first-13` | first | close | function close declaration | left alone |
| `javascript-cleanup-holdout-01` | holdout | teardown_region | try-finally block | counted |
| `javascript-cleanup-holdout-02` | holdout | teardown_region | using declaration block | counted |
| `javascript-cleanup-holdout-03` | holdout | teardown_region | await using declaration block | counted |
| `javascript-cleanup-holdout-04` | holdout | close | WebSocket.close call | counted |
| `javascript-cleanup-holdout-05` | holdout | close | fs.closeSync file descriptor | counted |
| `javascript-cleanup-holdout-06` | holdout | close | pg Pool.end teardown | counted |
| `javascript-cleanup-holdout-07` | holdout | delete_external | fs.promises.unlink file deletion | counted |
| `javascript-cleanup-holdout-08` | holdout | delete_external | fs.promises.rm recursive removal | counted |
| `javascript-cleanup-holdout-09` | holdout | delete_external | localStorage.removeItem | counted |
| `javascript-cleanup-holdout-10` | holdout | delete_external | indexedDB.deleteDatabase | counted |
| `javascript-cleanup-holdout-11` | holdout | deallocate | net.Socket.destroy call | counted |
| `javascript-cleanup-holdout-12` | holdout | deallocate | URL.revokeObjectURL | counted |
| `javascript-cleanup-holdout-13` | holdout | close | close function declaration | left alone |
| `javascript-cleanup-holdout-14` | holdout | finalize_or_cancel | process.exit termination | left alone |
| `javascript-cleanup-holdout-15` | holdout | delete_external | Map.delete entry removal | left alone |
| `javascript-cleanup-holdout-16` | holdout | finalize_or_cancel | AbortController.abort cancellation | left alone |
| `javascript-cleanup-holdout-17` | holdout | finalize_or_cancel | ChildProcess.kill work kill | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-cleanup-first-01` | first | teardown_region | Closeable.use block | counted |
| `kotlin-cleanup-first-02` | first | close | Closeable.close | counted |
| `kotlin-cleanup-first-03` | first | teardown_region | try finally block | counted |
| `kotlin-cleanup-first-04` | first | delete_external | File.delete | counted |
| `kotlin-cleanup-first-05` | first | delete_external | File.deleteRecursively | counted |
| `kotlin-cleanup-first-06` | first | finalize_or_cancel | Coroutine Job.cancel | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `kotlin-cleanup-first-07` | first | teardown_region | File.useLines block | counted |
| `kotlin-cleanup-first-08` | first | delete_external | Files.deleteIfExists | counted |
| `kotlin-cleanup-first-09` | first | finalize_or_cancel | ExecutorService.shutdown | counted |
| `kotlin-cleanup-first-10` | first | close | HttpURLConnection.disconnect | counted |
| `kotlin-cleanup-first-11` | first | delete_external | MutableMap.remove entry | left alone |
| `kotlin-cleanup-first-12` | first | finalize_or_cancel | exitProcess termination | left alone |
| `kotlin-cleanup-first-13` | first | close | local close function declaration | left alone |
| `kotlin-cleanup-holdout-01` | holdout | teardown_region | Closeable.use | counted |
| `kotlin-cleanup-holdout-02` | holdout | teardown_region | File.useLines | counted |
| `kotlin-cleanup-holdout-03` | holdout | teardown_region | try/finally block | counted |
| `kotlin-cleanup-holdout-04` | holdout | close | Closeable.close | counted |
| `kotlin-cleanup-holdout-05` | holdout | close | HttpURLConnection.disconnect | counted |
| `kotlin-cleanup-holdout-06` | holdout | finalize_or_cancel | Socket.shutdownOutput | counted |
| `kotlin-cleanup-holdout-07` | holdout | finalize_or_cancel | Deflater.end | counted |
| `kotlin-cleanup-holdout-08` | holdout | delete_external | File.delete | counted |
| `kotlin-cleanup-holdout-09` | holdout | delete_external | File.deleteRecursively | counted |
| `kotlin-cleanup-holdout-10` | holdout | delete_external | Files.deleteIfExists | counted |
| `kotlin-cleanup-holdout-11` | holdout | deallocate | Bitmap.recycle | counted |
| `kotlin-cleanup-holdout-12` | holdout | finalize_or_cancel | Disposable.dispose | counted |
| `kotlin-cleanup-holdout-13` | holdout | close | local fun close declaration | left alone |
| `kotlin-cleanup-holdout-14` | holdout | finalize_or_cancel | exitProcess termination | left alone |
| `kotlin-cleanup-holdout-15` | holdout | delete_external | MutableMap.remove | left alone |
| `kotlin-cleanup-holdout-16` | holdout | finalize_or_cancel | Job.cancel | left alone |
| `kotlin-cleanup-holdout-17` | holdout | deallocate | System.gc | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-cleanup-first-01` | first | close | fclose file close | counted |
| `php-cleanup-first-02` | first | delete_external | unlink file removal | counted |
| `php-cleanup-first-03` | first | teardown_region | try finally block | counted |
| `php-cleanup-first-04` | first | close | curl_close handle close | counted |
| `php-cleanup-first-05` | first | deallocate | unset variable destruction | counted |
| `php-cleanup-first-06` | first | delete_external | rmdir directory removal | counted |
| `php-cleanup-first-07` | first | close | PDOStatement closeCursor | counted |
| `php-cleanup-first-08` | first | finalize_or_cancel | session_destroy | counted |
| `php-cleanup-first-09` | first | close | mysqli_close connection close | counted |
| `php-cleanup-first-10` | first | close | closedir directory close | counted |
| `php-cleanup-first-11` | first | delete_external | unset array entry | left alone |
| `php-cleanup-first-12` | first | finalize_or_cancel | exit process termination | left alone |
| `php-cleanup-first-13` | first | deallocate | gc_disable configuration | left alone |
| `php-cleanup-holdout-01` | holdout | teardown_region | try/finally block | counted |
| `php-cleanup-holdout-02` | holdout | close | fclose | counted |
| `php-cleanup-holdout-03` | holdout | close | closedir | counted |
| `php-cleanup-holdout-04` | holdout | close | proc_close | counted |
| `php-cleanup-holdout-05` | holdout | close | pclose | counted |
| `php-cleanup-holdout-06` | holdout | close | curl_close | counted |
| `php-cleanup-holdout-07` | holdout | close | socket_close | counted |
| `php-cleanup-holdout-08` | holdout | close | PDOStatement::closeCursor | counted |
| `php-cleanup-holdout-09` | holdout | deallocate | mysqli_free_result | counted |
| `php-cleanup-holdout-10` | holdout | delete_external | unlink | counted |
| `php-cleanup-holdout-11` | holdout | delete_external | rmdir | counted |
| `php-cleanup-holdout-12` | holdout | finalize_or_cancel | session_destroy | counted |
| `php-cleanup-holdout-13` | holdout | finalize_or_cancel | __destruct declaration | left alone |
| `php-cleanup-holdout-14` | holdout | finalize_or_cancel | exit process termination | left alone |
| `php-cleanup-holdout-15` | holdout | delete_external | unset array element | left alone |
| `php-cleanup-holdout-16` | holdout | finalize_or_cancel | posix_kill | left alone |
| `php-cleanup-holdout-17` | holdout | deallocate | gc_collect_cycles | counted (ruled: contract C4: an actual collection is a site) |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-cleanup-first-01` | first | teardown_region | with context manager | counted |
| `python-cleanup-first-02` | first | close | object close call | counted |
| `python-cleanup-first-03` | first | teardown_region | try finally block | counted |
| `python-cleanup-first-04` | first | delete_external | os.remove file deletion | counted |
| `python-cleanup-first-05` | first | delete_external | shutil.rmtree directory removal | counted |
| `python-cleanup-first-06` | first | teardown_region | async with context manager | counted |
| `python-cleanup-first-07` | first | deallocate | del reference unbind | counted |
| `python-cleanup-first-08` | first | finalize_or_cancel | task cancel call | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `python-cleanup-first-09` | first | finalize_or_cancel | executor shutdown call | counted |
| `python-cleanup-first-10` | first | delete_external | TemporaryDirectory cleanup call | counted |
| `python-cleanup-first-11` | first | delete_external | dict pop entry removal | left alone |
| `python-cleanup-first-12` | first | finalize_or_cancel | sys.exit process termination | left alone |
| `python-cleanup-first-13` | first | close | def close declaration | left alone |
| `python-cleanup-holdout-01` | holdout | teardown_region | with statement | counted |
| `python-cleanup-holdout-02` | holdout | teardown_region | async with statement | counted |
| `python-cleanup-holdout-03` | holdout | teardown_region | try-finally block | counted |
| `python-cleanup-holdout-04` | holdout | close | close method call | counted |
| `python-cleanup-holdout-05` | holdout | close | os.close file descriptor | counted |
| `python-cleanup-holdout-06` | holdout | close | socket.shutdown call | counted |
| `python-cleanup-holdout-07` | holdout | delete_external | os.remove file deletion | counted |
| `python-cleanup-holdout-08` | holdout | delete_external | shutil.rmtree directory removal | counted |
| `python-cleanup-holdout-09` | holdout | delete_external | SharedMemory.unlink call | counted |
| `python-cleanup-holdout-10` | holdout | delete_external | TemporaryDirectory.cleanup call | counted |
| `python-cleanup-holdout-11` | holdout | deallocate | memoryview.release call | counted |
| `python-cleanup-holdout-12` | holdout | close | SQLAlchemy Engine.dispose | counted |
| `python-cleanup-holdout-13` | holdout | deallocate | __del__ method declaration | left alone |
| `python-cleanup-holdout-14` | holdout | finalize_or_cancel | sys.exit process exit | left alone |
| `python-cleanup-holdout-15` | holdout | delete_external | del dictionary entry | left alone |
| `python-cleanup-holdout-16` | holdout | finalize_or_cancel | asyncio Task.cancel | left alone |
| `python-cleanup-holdout-17` | holdout | deallocate | gc.set_threshold configuration | left alone |
| `python-cleanup-first-14` | first | close | file stream close | counted |
| `python-cleanup-first-15` | first | close | os.close file descriptor | counted |
| `python-cleanup-first-16` | first | deallocate | del variable binding | counted |
| `python-cleanup-first-17` | first | deallocate | memoryview.release buffer | counted |
| `python-cleanup-first-18` | first | delete_external | pathlib Path.unlink | counted |
| `python-cleanup-first-19` | first | delete_external | shutil.rmtree directory tree | counted |
| `python-cleanup-first-20` | first | finalize_or_cancel | threading.Timer cancel | counted |
| `python-cleanup-first-21` | first | finalize_or_cancel | logging.shutdown finalization | counted |
| `python-cleanup-first-22` | first | teardown_region | with statement | counted |
| `python-cleanup-first-23` | first | teardown_region | async with statement | counted |
| `python-cleanup-first-24` | first | deallocate | del dict entry | left alone |
| `python-cleanup-first-25` | first | finalize_or_cancel | asyncio task cancel | left alone |
| `python-cleanup-first-26` | first | finalize_or_cancel | weakref.finalize registration | left alone |
| `python-cleanup-first-27` | first | close | close method definition | left alone |
| `python-cleanup-holdout-18` | holdout | teardown_region | with context manager statement | counted |
| `python-cleanup-holdout-19` | holdout | teardown_region | async with context manager statement | counted |
| `python-cleanup-holdout-20` | holdout | close | socket close method call | counted |
| `python-cleanup-holdout-21` | holdout | close | os.close file descriptor call | counted |
| `python-cleanup-holdout-22` | holdout | close | socket shutdown call | counted |
| `python-cleanup-holdout-23` | holdout | deallocate | del variable statement | counted |
| `python-cleanup-holdout-24` | holdout | delete_external | Path.unlink file removal call | counted |
| `python-cleanup-holdout-25` | holdout | delete_external | shutil.rmtree recursive delete call | counted |
| `python-cleanup-holdout-26` | holdout | finalize_or_cancel | threading.Timer cancel call | counted |
| `python-cleanup-holdout-27` | holdout | finalize_or_cancel | logging.shutdown handler teardown | counted |
| `python-cleanup-holdout-28` | holdout | close | close method definition | left alone |
| `python-cleanup-holdout-29` | holdout | deallocate | del dict item statement | left alone |
| `python-cleanup-holdout-30` | holdout | finalize_or_cancel | asyncio task cancel call | left alone |
| `python-cleanup-holdout-31` | holdout | finalize_or_cancel | weakref.finalize registration | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-cleanup-first-01` | first | teardown_region | File.open block | counted |
| `ruby-cleanup-first-02` | first | close | IO#close | counted |
| `ruby-cleanup-first-03` | first | teardown_region | begin ensure block | counted |
| `ruby-cleanup-first-04` | first | delete_external | File.delete | counted |
| `ruby-cleanup-first-05` | first | delete_external | FileUtils.rm_rf | counted |
| `ruby-cleanup-first-06` | first | teardown_region | Dir.mktmpdir block | counted |
| `ruby-cleanup-first-07` | first | teardown_region | Tempfile.create block | counted |
| `ruby-cleanup-first-08` | first | delete_external | Tempfile#unlink | counted |
| `ruby-cleanup-first-09` | first | close | IO#close_write | counted |
| `ruby-cleanup-first-10` | first | delete_external | Dir.rmdir | counted |
| `ruby-cleanup-first-11` | first | delete_external | Hash#delete entry | left alone |
| `ruby-cleanup-first-12` | first | deallocate | GC.disable configuration | left alone |
| `ruby-cleanup-first-13` | first | close | close method declaration | left alone |
| `ruby-cleanup-holdout-01` | holdout | teardown_region | begin/ensure block | counted |
| `ruby-cleanup-holdout-02` | holdout | teardown_region | File.open with block | counted |
| `ruby-cleanup-holdout-03` | holdout | teardown_region | Dir.mktmpdir with block | counted |
| `ruby-cleanup-holdout-04` | holdout | teardown_region | IO.popen with block | counted |
| `ruby-cleanup-holdout-05` | holdout | close | IO#close | counted |
| `ruby-cleanup-holdout-06` | holdout | close | IO#close_write | counted |
| `ruby-cleanup-holdout-07` | holdout | close | Net::HTTP#finish | counted |
| `ruby-cleanup-holdout-08` | holdout | finalize_or_cancel | Socket#shutdown | counted |
| `ruby-cleanup-holdout-09` | holdout | delete_external | File.delete | counted |
| `ruby-cleanup-holdout-10` | holdout | delete_external | Dir.rmdir | counted |
| `ruby-cleanup-holdout-11` | holdout | delete_external | FileUtils.rm_rf | counted |
| `ruby-cleanup-holdout-12` | holdout | close | ActiveRecord connection_pool disconnect! | counted |
| `ruby-cleanup-holdout-13` | holdout | close | def close method declaration | left alone |
| `ruby-cleanup-holdout-14` | holdout | finalize_or_cancel | Kernel#exit process termination | left alone |
| `ruby-cleanup-holdout-15` | holdout | delete_external | Hash#delete | left alone |
| `ruby-cleanup-holdout-16` | holdout | finalize_or_cancel | Process.kill | left alone |
| `ruby-cleanup-holdout-17` | holdout | deallocate | GC.start | counted (ruled: contract C4: an actual collection is a site) |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-cleanup-first-01` | first | deallocate | std::mem::drop call | counted |
| `rust-cleanup-first-02` | first | delete_external | fs::remove_file deletion | counted |
| `rust-cleanup-first-03` | first | delete_external | fs::remove_dir_all removal | counted |
| `rust-cleanup-first-04` | first | close | TcpStream shutdown call | counted |
| `rust-cleanup-first-05` | first | finalize_or_cancel | Child process kill | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `rust-cleanup-first-06` | first | finalize_or_cancel | tokio JoinHandle abort | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `rust-cleanup-first-07` | first | deallocate | ManuallyDrop::drop call | counted |
| `rust-cleanup-first-08` | first | deallocate | std::alloc::dealloc call | counted |
| `rust-cleanup-first-09` | first | deallocate | ptr::drop_in_place call | counted |
| `rust-cleanup-first-10` | first | teardown_region | scopeguard defer macro | counted |
| `rust-cleanup-first-11` | first | delete_external | HashMap remove entry | left alone |
| `rust-cleanup-first-12` | first | finalize_or_cancel | process::exit termination | left alone |
| `rust-cleanup-first-13` | first | deallocate | impl Drop declaration | left alone |
| `rust-cleanup-holdout-01` | holdout | deallocate | std::mem::drop call | counted |
| `rust-cleanup-holdout-02` | holdout | deallocate | std::ptr::drop_in_place | counted |
| `rust-cleanup-holdout-03` | holdout | deallocate | std::alloc::dealloc | counted |
| `rust-cleanup-holdout-04` | holdout | deallocate | ManuallyDrop::drop | counted |
| `rust-cleanup-holdout-05` | holdout | deallocate | MaybeUninit::assume_init_drop | counted |
| `rust-cleanup-holdout-06` | holdout | delete_external | std::fs::remove_file | counted |
| `rust-cleanup-holdout-07` | holdout | delete_external | std::fs::remove_dir_all | counted |
| `rust-cleanup-holdout-08` | holdout | delete_external | std::fs::remove_dir | counted |
| `rust-cleanup-holdout-09` | holdout | close | TcpStream::shutdown | counted |
| `rust-cleanup-holdout-10` | holdout | teardown_region | scopeguard::defer! macro | counted |
| `rust-cleanup-holdout-11` | holdout | deallocate | libc::free deallocation | counted |
| `rust-cleanup-holdout-12` | holdout | deallocate | Drop::drop implementation | left alone |
| `rust-cleanup-holdout-13` | holdout | finalize_or_cancel | std::process::exit | left alone |
| `rust-cleanup-holdout-14` | holdout | delete_external | HashMap::remove entry | left alone |
| `rust-cleanup-holdout-15` | holdout | finalize_or_cancel | Child::kill process termination | left alone |
| `rust-cleanup-holdout-16` | holdout | deallocate | std::mem::forget leak | left alone |
| `rust-cleanup-first-14` | first | close | TcpStream::shutdown | counted |
| `rust-cleanup-first-15` | first | close | libc::close file descriptor | counted |
| `rust-cleanup-first-16` | first | deallocate | std::mem::drop | counted |
| `rust-cleanup-first-17` | first | deallocate | std::alloc::dealloc | counted |
| `rust-cleanup-first-18` | first | delete_external | fs::remove_file | counted |
| `rust-cleanup-first-19` | first | delete_external | fs::remove_dir_all | counted |
| `rust-cleanup-first-20` | first | finalize_or_cancel | ptr::drop_in_place | counted |
| `rust-cleanup-first-21` | first | finalize_or_cancel | ManuallyDrop::drop | counted |
| `rust-cleanup-first-22` | first | teardown_region | scopeguard::defer macro | counted |
| `rust-cleanup-first-23` | first | finalize_or_cancel | impl Drop definition | left alone |
| `rust-cleanup-first-24` | first | delete_external | HashMap::remove entry | left alone |
| `rust-cleanup-first-25` | first | finalize_or_cancel | Child::kill process | left alone |
| `rust-cleanup-first-26` | first | finalize_or_cancel | std::process::exit | left alone |
| `rust-cleanup-holdout-17` | holdout | teardown_region | scopeguard::defer macro region | counted |
| `rust-cleanup-holdout-18` | holdout | close | TcpStream::shutdown socket close | counted |
| `rust-cleanup-holdout-19` | holdout | close | libc::close file descriptor call | counted |
| `rust-cleanup-holdout-20` | holdout | deallocate | std::mem::drop explicit drop call | counted |
| `rust-cleanup-holdout-21` | holdout | deallocate | std::alloc::dealloc heap free | counted |
| `rust-cleanup-holdout-22` | holdout | delete_external | std::fs::remove_file call | counted |
| `rust-cleanup-holdout-23` | holdout | delete_external | std::fs::remove_dir_all call | counted |
| `rust-cleanup-holdout-24` | holdout | finalize_or_cancel | std::ptr::drop_in_place call | counted |
| `rust-cleanup-holdout-25` | holdout | finalize_or_cancel | ManuallyDrop::drop destructor call | counted |
| `rust-cleanup-holdout-26` | holdout | finalize_or_cancel | Drop trait implementation | left alone |
| `rust-cleanup-holdout-27` | holdout | finalize_or_cancel | Child::kill process termination | left alone |
| `rust-cleanup-holdout-28` | holdout | delete_external | HashMap::remove entry removal | left alone |
| `rust-cleanup-holdout-29` | holdout | finalize_or_cancel | std::process::exit process exit | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-cleanup-first-01` | first | teardown_region | defer statement | counted |
| `swift-cleanup-first-02` | first | delete_external | FileManager.removeItem | counted |
| `swift-cleanup-first-03` | first | finalize_or_cancel | Task.cancel | left alone (ruled: owner ruling 2026-12-26: stopping work without releasing a resource is not cleanup) |
| `swift-cleanup-first-04` | first | close | FileHandle.close | counted |
| `swift-cleanup-first-05` | first | finalize_or_cancel | Timer.invalidate | counted |
| `swift-cleanup-first-06` | first | deallocate | UnsafeMutablePointer.deallocate | counted |
| `swift-cleanup-first-07` | first | delete_external | UserDefaults.removeObject | counted |
| `swift-cleanup-first-08` | first | finalize_or_cancel | URLSession.invalidateAndCancel | counted |
| `swift-cleanup-first-09` | first | finalize_or_cancel | UnsafeMutablePointer.deinitialize | counted |
| `swift-cleanup-first-10` | first | deallocate | Unmanaged.release | counted |
| `swift-cleanup-first-11` | first | delete_external | Dictionary.removeValue | left alone |
| `swift-cleanup-first-12` | first | finalize_or_cancel | class deinit declaration | left alone |
| `swift-cleanup-first-13` | first | finalize_or_cancel | process exit call | left alone |
| `swift-cleanup-holdout-01` | holdout | teardown_region | defer block | counted |
| `swift-cleanup-holdout-02` | holdout | teardown_region | autoreleasepool | counted |
| `swift-cleanup-holdout-03` | holdout | teardown_region | withUnsafeTemporaryAllocation | missed |
| `swift-cleanup-holdout-04` | holdout | deallocate | UnsafeMutablePointer.deallocate | counted |
| `swift-cleanup-holdout-05` | holdout | finalize_or_cancel | UnsafeMutablePointer.deinitialize | counted |
| `swift-cleanup-holdout-06` | holdout | deallocate | Unmanaged.release | counted |
| `swift-cleanup-holdout-07` | holdout | close | FileHandle.close | counted |
| `swift-cleanup-holdout-08` | holdout | finalize_or_cancel | URLSession.finishTasksAndInvalidate | counted |
| `swift-cleanup-holdout-09` | holdout | delete_external | FileManager.removeItem | counted |
| `swift-cleanup-holdout-10` | holdout | delete_external | UserDefaults.removeObject | counted |
| `swift-cleanup-holdout-11` | holdout | delete_external | SecItemDelete | counted |
| `swift-cleanup-holdout-12` | holdout | deallocate | Darwin/Glibc free | counted |
| `swift-cleanup-holdout-13` | holdout | finalize_or_cancel | deinit declaration | left alone |
| `swift-cleanup-holdout-14` | holdout | finalize_or_cancel | exit process termination | left alone |
| `swift-cleanup-holdout-15` | holdout | delete_external | Dictionary.removeValue | left alone |
| `swift-cleanup-holdout-16` | holdout | finalize_or_cancel | Task.cancel | left alone |
| `swift-cleanup-holdout-17` | holdout | deallocate | Array.removeFirst | left alone |


903 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/cleanup.json`.
