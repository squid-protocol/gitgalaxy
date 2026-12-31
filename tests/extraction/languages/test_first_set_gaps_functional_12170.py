"""#12170: forms the 2026-12-28 blind first sets found missing (or wrongly counted) in elixir, erlang, haskell, ocaml, fsharp and nim, each
settled by its family's contract or a ruling. Snippets are written for this file, not taken from the sets."""

import pytest

from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "elixir": ("defmodule Shop do\n  def run() do\n", "\n  end\nend\n", "    "),
    "erlang": ("-module(shop).\n\nrun() ->\n", ".\n", "    "),
    "haskell": ("run :: IO ()\nrun = do\n", "\n", "  "),
    "ocaml": ("let run () =\n", "\n", "  "),
    "fsharp": ("let run () =\n", "\n", "    "),
    "nim": ("proc run() =\n", "\n", "  "),
}

FOUND = [
    # --- elixir ---
    ("elixir", "bitwise_ops", "~~~flags"),
    ("elixir", "cleanup", ":gen_tcp.close(listener)"),
    ("elixir", "cleanup", "File.rm(lockfile)"),
    ("elixir", "cleanup", ":ets.delete(table)"),
    ("elixir", "concurrency", "Task.async_stream(ids, &load/1)"),
    ("elixir", "concurrency", "Process.send_after(self(), :tick, delay)"),
    ("elixir", "debug_prints", 'IO.write("loading")'),
    ("elixir", "events", ":gen_event.notify(bus, :closed)"),
    ("elixir", "high_risk_execution", "Code.eval_quoted(ast)"),
    ("elixir", "high_risk_execution", "exit(:normal)"),
    ("elixir", "io", "Repo.insert!(order)"),
    ("elixir", "io", "IO.puts(device, line)"),
    ("elixir", "panics_and_aborts", "reraise e, __STACKTRACE__"),
    ("elixir", "reflection_metaprogramming", "function_exported?(mod, :init, 1)"),
    ("elixir", "safety", "Keyword.get(opts, :retries, 3)"),
    ("elixir", "safety", "Process.flag(:trap_exit, true)"),
    ("elixir", "safety", "case load(id) do\n  {:error, reason} -> stop(reason)\nend"),
    ("elixir", "safety_bypasses", "try do\n  sync(x)\nrescue\n  _ -> nil\nend"),
    ("elixir", "scientific", ":rand.uniform(6)"),
    ("elixir", "state_mutation", ":ets.delete(table, key)"),
    ("elixir", "state_mutation", ":counters.add(ref, 1, 1)"),
    ("elixir", "telemetry", "Logger.log(level, msg)"),
    ("elixir", "test", "on_exit(fn -> stop(pid) end)"),
    ("elixir", "thread_sleeps", "Process.sleep(backoff)"),
    ("elixir", "thread_sleeps", ":timer.send_interval(period, :poll)"),
    # --- erlang ---
    ("erlang", "branch", "maybe\n    {ok, A} ?= load(1),\n    A\nend"),
    ("erlang", "cleanup", "dets:close(Tab)"),
    ("erlang", "cleanup", "file:delete(Path)"),
    ("erlang", "concurrency", "timer:apply_after(Delay, m, f, [])"),
    ("erlang", "debug_prints", 'io:put_chars("ready")'),
    ("erlang", "debug_prints", "io:format(Fmt, Args)"),
    ("erlang", "events", "brod:produce_sync(C, T, P, K, V)"),
    ("erlang", "high_risk_execution", "erlang:load_nif(Path, 0)"),
    ("erlang", "high_risk_execution", "halt(1)"),
    ("erlang", "io", "file:list_dir(Dir)"),
    ("erlang", "io", 'io:format(Fd, "~p~n", [X])'),
    ("erlang", "panics_and_aborts", "throw(bad_row)"),
    ("erlang", "panics_and_aborts", "exit({shutdown, Reason})"),
    ("erlang", "reflection_metaprogramming", "erlang:fun_info(F, arity)"),
    ("erlang", "safety", "maps:get(port, Opts, 80)"),
    ("erlang", "safety", "erlang:monitor(process, Pid)"),
    ("erlang", "safety_bypasses", "_ = catch flush(Buf)"),
    ("erlang", "safety_bypasses", "try flush(Buf)\ncatch\n    _:_ -> ok\nend"),
    ("erlang", "state_mutation", "atomics:put(Ref, 1, 0)"),
    ("erlang", "telemetry", "otel_span:set_attribute(Span, Key, Val)"),
    ("erlang", "thread_sleeps", "timer:sleep(Backoff)"),
    # --- haskell ---
    ("haskell", "bitwise_ops", "print (w .>>. 3)"),
    ("haskell", "cleanup", "removeFile lockPath"),
    ("haskell", "concurrency", "tid <- forkFinally worker report"),
    ("haskell", "debug_prints", "hPutStrLn stderr msg"),
    ("haskell", "debug_prints", 'let y = trace "step" x'),
    ("haskell", "events", "publishMsg chan ex key msg"),
    ("haskell", "high_risk_execution", 'callCommand "sync"'),
    ("haskell", "io", "names <- listDirectory root"),
    ("haskell", "io", 'rows <- query_ conn "SELECT 1"'),
    ("haskell", "panics_and_aborts", "exitWith (ExitFailure 3)"),
    ("haskell", "panics_and_aborts", "undefined"),
    ("haskell", "reflection_metaprogramming", "print (typeOf value)"),
    ("haskell", "safety", "case parse raw of\n  Left err -> report err\n  Right v -> use v"),
    ("haskell", "safety", "print (assert (n > 0) n)"),
    ("haskell", "safety_bypasses", "print (V.unsafeIndex v 0)"),
    ("haskell", "safety_bypasses", "let q = castPtr p"),
    ("haskell", "explicit_casts", "let q = castPtr p"),
    ("haskell", "scientific", "print (sqrt area)"),
    ("haskell", "state_mutation", "MV.write cells i v"),
    ("haskell", "telemetry", 'logInfoN "started"'),
    ("haskell", "test", "parse bad `shouldThrow` anyException"),
    ("haskell", "thread_sleeps", "r <- timeout 500000 (fetch conn)"),
    # --- ocaml ---
    ("ocaml", "cleanup", "Sys.remove path"),
    ("ocaml", "debug_prints", "print_int count"),
    ("ocaml", "debug_prints", 'output_string stderr "late"'),
    ("ocaml", "events", "Kafka.produce topic part msg"),
    ("ocaml", "high_risk_execution", "exit 2"),
    ("ocaml", "io", "Sys.readdir root"),
    ("ocaml", "panics_and_aborts", "Printexc.raise_with_backtrace e bt"),
    ("ocaml", "safety", "assert (n > 0)"),
    ("ocaml", "safety", "match load p with\n| Ok v -> use v\n| Error e -> report e"),
    ("ocaml", "safety_bypasses", "Result.get_ok (parse raw)"),
    ("ocaml", "safety_bypasses", "try flush b with _ -> ()"),
    ("ocaml", "scientific", "let d = sqrt area in d"),
    ("ocaml", "scientific", "Random.int 6"),
    ("ocaml", "state_mutation", "Queue.push job jobs"),
    ("ocaml", "telemetry", 'Log.Global.info "up"'),
    ("ocaml", "test", '"adds" >:: fun _ -> check ()'),
    ("ocaml", "thread_sleeps", "Unix.sleepf backoff"),
    # --- fsharp ---
    ("fsharp", "cleanup", "File.Delete(path)"),
    ("fsharp", "cleanup", "Marshal.FreeHGlobal(buf)"),
    ("fsharp", "concurrency", "let t = new Timer(cb, null, 0, 50)"),
    ("fsharp", "debug_prints", "Console.Error.WriteLine(msg)"),
    ("fsharp", "events", "changed.Trigger(args)"),
    ("fsharp", "high_risk_execution", 'Process.Start("git", "gc") |> ignore'),
    ("fsharp", "high_risk_execution", "exit 1"),
    ("fsharp", "io", "let line = Console.ReadLine()"),
    ("fsharp", "io", "cmd.ExecuteNonQuery() |> ignore"),
    ("fsharp", "reflection_metaprogramming", 'let m = t.GetMethod("Run")'),
    ("fsharp", "safety", "assert (n > 0)"),
    ("fsharp", "safety", "if isNull row then skip ()"),
    ("fsharp", "safety_bypasses", "try flush b with _ -> ()"),
    ("fsharp", "safety_bypasses", "Unsafe.As<Header>(raw)"),
    ("fsharp", "scientific", "let n = Random.Shared.Next(6)"),
    ("fsharp", "state_mutation", "rows.Add(row)"),
    ("fsharp", "state_mutation", "seen.Add(key) |> ignore"),
    ("fsharp", "telemetry", "latencyHistogram.Record(ms)"),
    ("fsharp", "test", "total |> should equal 3"),
    ("fsharp", "thread_sleeps", "cts.CancelAfter(500)"),
    # --- nim ---
    ("nim", "bitwise_ops", "let low = word and 0x0F"),
    ("nim", "cleanup", "removeFile(lockPath)"),
    ("nim", "debug_prints", 'stderr.writeLine("late")'),
    ("nim", "events", 'bus.emit("closed", args)'),
    ("nim", "high_risk_execution", "quit(2)"),
    ("nim", "io", "let f = open(path, fmRead)"),
    ("nim", "io", 'let rows = db.getAllRows(sql"SELECT 1")'),
    ("nim", "panics_and_aborts", "exitnow(3)"),
    ("nim", "reflection_metaprogramming", "for k, v in fieldPairs(row): show(k)"),
    ("nim", "safety", "let n = limits.getOrDefault(key, 1)"),
    ("nim", "safety_bypasses", "let k = found.get()"),
    ("nim", "safety_bypasses", "try:\n  flush(b)\nexcept IOError:\n  discard"),
    ("nim", "scientific", "let y = cos(theta)"),
    ("nim", "state_mutation", "tries = tries + 1"),
    ("nim", "state_mutation", "del(jobs, i)"),
    ("nim", "state_mutation", "count = total + 1"),  # #11125: Nim declares every name, so a plain `=` is a write
    ("nim", "telemetry", 'logging.error("late")'),
    ("nim", "test", "setup:\n  var db = fresh()"),
    ("nim", "thread_sleeps", "sleep(backoffMs)"),
]
LEFT_ALONE = [
    ("elixir", "branch", "try do\n  sync(x)\nrescue\n  ArgumentError -> :bad\nend"),  # branch C1
    ("elixir", "cleanup", "Process.exit(pid, :kill)"),  # cleanup C6
    ("elixir", "cleanup", "receive do\n  :go -> :ok\nafter\n  500 -> :late\nend"),
    ("elixir", "concurrency", "send(pid, :go)"),  # ruling 2026-12-26
    ("elixir", "high_risk_execution", "f = &System.cmd/3"),
    ("elixir", "io", 'IO.puts("ready")'),  # ruling 2026-12-27
    ("elixir", "io", 'Path.join(root, "a")'),
    ("elixir", "panics_and_aborts", "Process.exit(pid, :kill)"),
    ("elixir", "safety", "{:error, :late}"),  # safety C1
    ("elixir", "safety_bypasses", ":erlang.binary_to_term(bin, [:safe])"),
    ("elixir", "scientific", ":math.floor(x)"),  # ruling 2026-12-28
    ("elixir", "state_mutation", ":ets.delete(table)"),
    ("elixir", "time_date_logic", ":timer.send_after(500, :tick)"),  # ruling 2026-12-28
    ("erlang", "branch", "try load(1)\ncatch\n    error:badarg -> none\nend"),
    ("erlang", "concurrency", "Pid ! go"),
    ("erlang", "debug_prints", 'io:format(Fd, "~p~n", [X])'),
    ("erlang", "io", "file:close(Fd)"),
    ("erlang", "panics_and_aborts", 'logger:error("late")'),
    ("erlang", "panics_and_aborts", "exit(Pid, kill)"),
    ("erlang", "safety", "{error, late}"),
    ("erlang", "state_mutation", "maps:put(k, 1, M)"),
    ("erlang", "telemetry", "logger:set_primary_config(level, info)"),
    ("haskell", "bitwise_ops", "print (rotateL w 3)"),  # ruling 2026-12-28
    ("haskell", "concurrency", "threadDelay 500"),
    ("haskell", "high_risk_execution", "let run' = callProcess"),
    ("haskell", "io", "putStrLn msg"),
    ("haskell", "safety_bypasses", 'error "no rows"'),  # ruling 2026-12-27
    ("ocaml", "branch", "try load p with Not_found -> 0"),
    ("ocaml", "cleanup", "Gc.finalise release h"),
    ("ocaml", "concurrency", "Mutex.lock m"),
    ("ocaml", "high_risk_execution", "let f = Sys.command in f"),
    ("ocaml", "io", 'output_string stdout "x"'),
    ("ocaml", "safety", "assert false"),
    ("ocaml", "scientific", "Float.abs x"),
    ("ocaml", "telemetry", "Logs.set_level (Some Logs.Info)"),
    ("fsharp", "concurrency", "Thread.Sleep(5)"),
    ("fsharp", "high_risk_execution", "let f = exit"),
    ("fsharp", "io", 'stderr.WriteLine("x")'),
    ("fsharp", "memory_alloc", "Marshal.FreeHGlobal(buf)"),  # ruling 2026-12-29
    ("fsharp", "scientific", "let d = Math.Abs(a - b)"),
    ("fsharp", "state_mutation", "let next = lookup.Add(key, v)"),
    ("fsharp", "state_mutation", "button.Click.Add(fun _ -> close ())"),
    ("fsharp", "telemetry", "let log : ILogger = make ()"),
    ("nim", "bitwise_ops", "let n = countSetBits(x)"),
    ("nim", "bitwise_ops", "let ok = ready and 0 < n"),
    ("nim", "concurrency", "var f: Future[int]"),
    ("nim", "high_risk_execution", "let f = execShellCmd"),
    ("nim", "io", "stdout.writeLine(x)"),
    ("nim", "safety", "var o: Option[int]"),
    ("nim", "scientific", "let n = math.floor(x)"),
    ("nim", "short_circuit", "let low = word and 0x0F"),
    ("nim", "state_mutation", "var\n  count = total + 1"),
    ("nim", "telemetry", "addHandler(newConsoleLogger())"),
]
COLUMN_0 = [
    ("erlang", "scientific", "-import(math, [pow/2]).\n"),
    ("erlang", "test", '-include_lib("eunit/include/eunit.hrl").\n'),
    ("erlang", "test", "init_per_testcase(_Case, Config) ->\n    Config.\n"),
    ("haskell", "test", "import Test.Hspec\n"),
    ("fsharp", "test", "open Xunit\n"),
]


def _gain(lang: str, family: str, code: str) -> int:
    head, tail, indent = WRAP[lang]
    body = "\n".join(indent + line for line in code.split("\n"))
    return run_snippet(lang, family, head + body + tail) - run_snippet(lang, family, head + tail)


@pytest.mark.parametrize(("lang", "family", "code"), FOUND, ids=lambda v: v[:40])
def test_form_is_found(lang, family, code):
    assert _gain(lang, family, code) > 0


@pytest.mark.parametrize(("lang", "family", "code"), LEFT_ALONE, ids=lambda v: v[:40])
def test_lookalike_is_left_alone(lang, family, code):
    assert _gain(lang, family, code) == 0


@pytest.mark.parametrize(("lang", "family", "code"), COLUMN_0, ids=lambda v: v[:40])
def test_file_level_form_is_found(lang, family, code):
    assert run_snippet(lang, family, code) > 0


def test_a_haskell_import_list_records_no_log_line():
    assert run_snippet("haskell", "telemetry", "import Control.Monad.Logger (MonadLogger, logInfoN)\n") == 0
