"""#12170: forms the first keyword-depth set showed missing or wrongly counted in the typed languages.

FOUND: one site each, read by the real detector inside a small function. LEFT_ALONE: a lookalike that must count nothing.
"""

import pytest

from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "typescript": "function f() {\n%s\n}\n",
    "dart": "void f() {\n%s\n}\n",
    "scala": "object A {\n  def f(): Unit = {\n%s\n  }\n}\n",
    "groovy": "def f() {\n%s\n}\n",
    "objective-c": "void f(void) {\n%s\n}\n",
    "zig": "fn f() void {\n%s\n}\n",
}

FOUND = {
    "typescript": [
        ("safety_bypasses", "let port!: number;"),
        ("io", "const sock = net.createConnection(8080);"),
        ("comprehensions", "const last = rows.findLast((r) => r.ok);"),
        ("scientific", "const y = Math.sin(angle);"),
        ("explicit_casts", "const label = total.toString();"),
        ("memory_alloc", "const cells = new Array<number>(rows * 4);"),
        ("panics_and_aborts", "process.exit(2);"),
        ("state_mutation", "view.setUint16(0, port);"),
    ],
    "dart": [
        ("safety", "final n = user?.name;"),
        ("cleanup", "await socket.close();"),
        ("comprehensions", "final ok = rows.every((r) => r.done);"),
        ("explicit_casts", "final n = int.parse(text);"),
        ("panics_and_aborts", "exit(3);"),
        ("scientific", "final y = sin(angle);"),
    ],
    "scala": [
        ("bitwise_ops", "flags |= mask"),
        ("cleanup", "Using(open(path)) { in => copy(in) }"),
        ("comprehensions", "rows.foreach { r => send(r) }"),
        ("concurrency", "val job = Future { load(id) }"),
        ("explicit_casts", "val n = text.toIntOption"),
        ("high_risk_execution", "sys.exit(4)"),
        ("memory_alloc", "val cells = new Array[Byte](size * 2)"),
        ("panics_and_aborts", "???"),
        ("regex_execution", 'val clean = line.replaceAll("[0-9]+", "")'),
        ("safety", "val port = conf.getOrElse(80)"),
        ("scientific", "val y = math.sqrt(x)"),
        ("telemetry", 'auditLogger.log(Level.INFO, "saved")'),
        ("test_skip", 'cancel("no network")'),
        ("thread_sleeps", "latch.await(5, TimeUnit.SECONDS)"),
        ("ui_framework", 'val b = new JButton("Save")'),
    ],
    "groovy": [
        ("bitwise_ops", "def low = word & 0x0F"),
        ("bitwise_ops", "flags |= READ_BIT"),
        ("bitwise_ops", "def both = READ_BIT | WRITE_BIT"),
        ("cleanup", "conn.disconnect()"),
        ("comprehensions", "def names = users.collectMany { it.names }"),
        ("concurrency", "pool.submit { load(id) }"),
        ("events", "changes.firePropertyChange('name', a, b)"),
        ("explicit_casts", "def n = text.toInteger()"),
        ("high_risk_execution", "def p = new ProcessBuilder('ls').start()"),
        ("io", "def rows = sql.rows('SELECT 1')"),
        ("listeners", "button.actionPerformed = { save() }"),
        ("panics_and_aborts", "Runtime.runtime.halt(2)"),
        ("reflection_metaprogramming", 'def v = order."$field"'),
        ("safety", "def city = user?.city"),
        ("safety", "def port = given ?: 80"),
        ("ssr_boundaries", "render(view: 'home', model: [a: 1])"),
        ("state_mutation", "buffer.putInt(7)"),
        ("telemetry", "span.addEvent('retry')"),
        ("test", "shouldFail(IOException) { open() }"),
        ("test_skip", "Assumptions.assumeTrue(ready)"),
        ("thread_sleeps", "latch.await(5, TimeUnit.SECONDS)"),
        ("ui_framework", "def b = new JButton('Save')"),
    ],
    "objective-c": [
        ("cleanup", "CFRelease(key);"),
        ("comprehensions", "[map enumerateKeysAndObjectsUsingBlock:visit];"),
        ("concurrency", "dispatch_apply(n, queue, work);"),
        ("debug_prints", 'puts("ready");'),
        ("events", "[center postNotificationName:kDone object:nil];"),
        ("explicit_casts", "int n = [text integerValue];"),
        ("explicit_casts", "CFStringRef s = (__bridge CFStringRef)name;"),
        ("explicit_casts", "[box put:(NSString *)value];"),
        ("high_risk_execution", 'FILE *p = popen(cmd, "r");'),
        ("io", "[data writeToFile:path atomically:YES];"),
        ("listeners", "[button addTarget:self action:tap forControlEvents:mask];"),
        ("memory_alloc", "NSMutableArray *rows = [NSMutableArray arrayWithCapacity:count];"),
        ("panics_and_aborts", '[NSException raise:kBad format:@"bad"];'),
        ("reflection_metaprogramming", "Class c = NSClassFromString(name);"),
        ("regex_execution", "n = [digits numberOfMatchesInString:text options:0 range:all];"),
        ("safety", "NSString *host = given ?: fallback;"),
        ("safety_bypasses", "uint8_t *raw = (uint8_t *)packet;"),
        ("scientific", "double y = pow(x, 2.0);"),
        ("telemetry", 'os_log_error(log, "failed");'),
        ("test_skip", 'XCTSkipIf(offline, @"no network");'),
        ("thread_sleeps", "ok = [cond waitUntilDate:limit];"),
        ("ui_framework", "[panel addSubview:label];"),
    ],
    "zig": [
        ("bitwise_ops", "flags |= mask;"),
        ("cleanup", "file.close();"),
        ("concurrency", "worker.join();"),
        ("debug_prints", 'std.io.getStdErr().writeAll("bad");'),
        ("explicit_casts", "const n: f32 = @floatFromInt(count);"),
        ("high_risk_execution", 'var lib = std.DynLib.open("a.so");'),
        ("io", "file.readAll(&buf);"),
        ("memory_alloc", "const b = gpa.dupe(u8, name);"),
        ("panics_and_aborts", "std.process.exit(1);"),
        ("reflection_metaprogramming", "const v = @field(conf, name);"),
        ("safety", "const r = @addWithOverflow(a, b);"),
        ("safety_bypasses", "const p = conf.port.?;"),
        ("state_mutation", "jobs.append(job);"),
        ("sync_locks", "table.lockShared();"),
        ("sync_locks", "const old = hits.fetchAdd(1, .monotonic);"),
        ("telemetry", 'log.warn("slow", .{});'),
        ("test_skip", "return error.SkipZigTest;"),
        ("thread_sleeps", "std.Thread.sleep(100);"),
        ("time_date_logic", "const t = std.time.timestamp();"),
    ],
}

LEFT_ALONE = {
    "typescript": [
        ("branch", "const n = user?.name;"),
        ("scientific", "const y = Math.max(a, b);"),
        ("regex_execution", 'const parts = line.split(",");'),
    ],
    "dart": [
        ("safety", "String? name;"),
        ("concurrency", "Future<int> pending;"),
        ("time_date_logic", "final next = lastUpdate.add(step);"),
    ],
    "scala": [
        ("concurrency", "type Lookup = Future[Account]"),
        ("panics_and_aborts", "val exit = 3"),
        ("reflection_metaprogramming", 'info(s"size ${rows.size}")'),
        ("scientific", "val y = math.max(a, b)"),
        ("test_skip", "val rest = rows.skip(3)"),
        ("bitwise_ops", "val x: Int | String = load()"),
        ("memory_alloc", "val m = new HashMap[String, Int]()"),
    ],
    "groovy": [
        ("bitwise_ops", "low | high | total"),
        ("bitwise_ops", "names << other"),
        ("concurrency", "action.execute(project)"),
        ("debug_prints", "csvWriter.println(row)"),
        ("listeners", "def onFailed = { e -> save(e) }"),
        ("reflection_metaprogramming", "if (project.hasProperty('fast')) { go() }"),
        ("scientific", "def y = Math.max(a, b)"),
    ],
    "objective-c": [
        ("concurrency", "[NSThread sleepForTimeInterval:1];"),
        ("debug_prints", 'fprintf(report, "%d", n);'),
        ("explicit_casts", "if (failed) return;"),
        ("high_risk_execution", "void (*done)(int) = &exit;"),
        ("scientific", "int d = abs(n);"),
        ("time_date_logic", "NSTimer *t = poller;"),
    ],
    "zig": [
        ("concurrency", "const Thread = std.Thread;"),
        ("io", "const p = std.fs.path.join(a, parts);"),
        ("memory_alloc", "allocator.free(buf);"),
        ("scientific", "const x: f64 = 0.5;"),
        ("sync_locks", "var m: std.Thread.Mutex = .{};"),
        ("telemetry", "const log = std.log.scoped(.db);"),
        ("test_skip", "std.testing.expectError(error.Bad, parse(x));"),
    ],
}


def _flat(table):
    return [(lang, family, code) for lang, rows in table.items() for family, code in rows]


def _added(lang, family, code):
    return run_snippet(lang, family, WRAP[lang] % code) - run_snippet(lang, family, WRAP[lang] % "")


@pytest.mark.parametrize("lang,family,code", _flat(FOUND))
def test_form_is_found(lang, family, code):
    assert _added(lang, family, code) >= 1


@pytest.mark.parametrize("lang,family,code", _flat(LEFT_ALONE))
def test_lookalike_is_left_alone(lang, family, code):
    assert _added(lang, family, code) == 0


# A method line's own types are a declaration: `- (NSString *)name` and `foo:(int)x {` cast nothing.
def test_objc_method_signature_is_no_cast():
    code = "@implementation A\n- (NSString *)nameFor:(int)key\n               in:(NSDictionary *)map {\n  return nil;\n}\n@end\n"
    assert run_snippet("objective-c", "explicit_casts", code) == 0
    assert run_snippet("objective-c", "safety_bypasses", code) == 0
